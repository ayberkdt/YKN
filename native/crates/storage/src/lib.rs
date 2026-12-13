#![forbid(unsafe_code)]
use rusqlite::{params, Connection, OpenFlags, OptionalExtension, TransactionBehavior};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{Read, Write},
    path::{Path, PathBuf},
};
use ykn_domain::{digest, hex_id, invalid, Error, Record, Result};

fn sql(e: rusqlite::Error) -> Error {
    Error::Storage(e.to_string())
}
const MAX_BLOB: u64 = 16 * 1024 * 1024;

pub struct Store {
    conn: Connection,
    cas: PathBuf,
}
fn check_path(path: &Path) -> Result<()> {
    if let Ok(meta) = path.symlink_metadata() {
        if meta.is_symlink() {
            return invalid("symlink in workspace");
        }
        #[cfg(windows)]
        {
            use std::os::windows::fs::MetadataExt;
            if meta.file_attributes() & 0x400 != 0 {
                return invalid("reparse point in workspace");
            }
        }
    }
    Ok(())
}
fn verify(cas: &Path, hash: &str) -> Result<bool> {
    let path = cas.join(hex_id(hash)?);
    check_path(&path)?;
    if !path.is_file() {
        return Ok(false);
    }
    let mut file = fs::File::open(path)?.take(MAX_BLOB + 1);
    let mut sha = Sha256::new();
    let n = std::io::copy(&mut file, &mut sha)?;
    Ok(n <= MAX_BLOB && format!("sha256:{:x}", sha.finalize()) == hash)
}
impl Store {
    pub fn open(root: &Path, create: bool) -> Result<Self> {
        check_path(root)?;
        let db = root.join("memory.sqlite3");
        let cas = root.join("objects");
        for p in [
            &db,
            &cas,
            &root.join("memory.sqlite3-wal"),
            &root.join("memory.sqlite3-shm"),
        ] {
            check_path(p)?
        }
        if create {
            fs::create_dir_all(&cas)?;
        }
        if !cas.is_dir() || (!create && !db.is_file()) {
            return invalid("workspace not initialized");
        }
        let mut flags = OpenFlags::SQLITE_OPEN_READ_WRITE | OpenFlags::SQLITE_OPEN_NO_MUTEX;
        if create {
            flags |= OpenFlags::SQLITE_OPEN_CREATE;
        }
        let mut conn = Connection::open_with_flags(db, flags).map_err(sql)?;
        conn.busy_timeout(std::time::Duration::from_secs(5))
            .map_err(sql)?;
        conn.execute_batch(
            "PRAGMA foreign_keys=ON; PRAGMA trusted_schema=OFF; PRAGMA synchronous=FULL;",
        )
        .map_err(sql)?;
        if create {
            conn.execute_batch("PRAGMA journal_mode=WAL;")
                .map_err(sql)?;
        }
        let tx = conn
            .transaction_with_behavior(if create {
                TransactionBehavior::Immediate
            } else {
                TransactionBehavior::Deferred
            })
            .map_err(sql)?;
        let version: i64 = tx
            .query_row("PRAGMA user_version", [], |r| r.get(0))
            .map_err(sql)?;
        match version {
            0 if create => tx.execute_batch(include_str!("schema.sql")).map_err(sql)?,
            1 => {}
            _ => return invalid("unsupported workspace schema"),
        }
        tx.commit().map_err(sql)?;
        Ok(Self { conn, cas })
    }
    pub fn put(&self, mut source: impl Read) -> Result<String> {
        let mut f = tempfile::NamedTempFile::new_in(&self.cas)?;
        let mut sha = Sha256::new();
        let mut buf = [0u8; 65536];
        let mut total = 0;
        loop {
            let n = source.read(&mut buf)?;
            if n == 0 {
                break;
            }
            total += n as u64;
            if total > MAX_BLOB {
                return invalid("artifact exceeds 16 MiB");
            }
            f.write_all(&buf[..n])?;
            sha.update(&buf[..n]);
        }
        f.as_file().sync_all()?;
        let hash = format!("sha256:{:x}", sha.finalize());
        let path = self.cas.join(hex_id(&hash)?);
        check_path(&path)?;
        if let Err(e) = f.persist_noclobber(&path) {
            if e.error.kind() != std::io::ErrorKind::AlreadyExists {
                return Err(e.error.into());
            }
        }
        if !verify(&self.cas, &hash)? {
            return Err(Error::Integrity(hash));
        }
        #[cfg(unix)]
        fs::File::open(&self.cas)?.sync_all()?;
        Ok(hash)
    }
    pub fn stage(&mut self, records: Vec<Record>, dry: bool) -> Result<Value> {
        if records.is_empty() || records.len() > 10000 {
            return invalid("batch size");
        }
        let tx = self
            .conn
            .transaction_with_behavior(if dry {
                TransactionBehavior::Deferred
            } else {
                TransactionBehavior::Immediate
            })
            .map_err(sql)?;
        let mut summary = BTreeMap::<String, String>::new();
        for mut rec in records {
            let body = rec.canonical()?;
            let pid = digest(body.as_bytes());
            let existing:Option<Option<String>>=tx.query_row("SELECT b.action FROM proposals p LEFT JOIN batches b ON p.decision=b.seq WHERE p.pid=?",[&pid],|r|r.get(0)).optional().map_err(sql)?;
            let state = match existing {
                Some(Some(s)) => s,
                Some(None) => "queued".into(),
                None => {
                    if !dry {
                        if let Some(ref h) = rec.artifact {
                            if !verify(&self.cas, h)? {
                                return Err(Error::Integrity(h.clone()));
                            }
                        }
                        tx.execute(
                            "INSERT INTO proposals(pid,body) VALUES(?,?)",
                            params![pid, body],
                        )
                        .map_err(sql)?;
                    }
                    "new".into()
                }
            };
            summary.insert(pid, state);
        }
        tx.commit().map_err(sql)?;
        Ok(json!({"proposals":summary,"dry_run":dry}))
    }
    pub fn queue(&self) -> Result<Value> {
        let mut q = self
            .conn
            .prepare("SELECT pid,body FROM proposals WHERE decision IS NULL ORDER BY pid")
            .map_err(sql)?;
        let mut queue = Vec::new();
        let mut rows = q.query([]).map_err(sql)?;
        while let Some(r) = rows.next().map_err(sql)? {
            let pid: String = r.get(0).map_err(sql)?;
            let body: String = r.get(1).map_err(sql)?;
            if digest(body.as_bytes()) != pid {
                return Err(Error::Integrity(pid));
            }
            queue.push(json!({"pid":pid,"record":serde_json::from_str::<Record>(&body)?}));
        }
        Ok(json!(queue))
    }
    pub fn review(
        &mut self,
        mut ids: Vec<String>,
        key: &str,
        actor: &str,
        accept: bool,
        recorded: Option<i64>,
    ) -> Result<Value> {
        if ids.is_empty()
            || ids.len() > 10000
            || key.trim().is_empty()
            || key.len() > 256
            || actor.trim().is_empty()
            || actor.len() > 128
        {
            return invalid("review arguments");
        }
        ids.sort();
        ids.dedup();
        let action = if accept { "accept" } else { "reject" };
        let fingerprint = digest(&serde_json::to_vec(&(actor, action, &ids))?);
        let tx = self
            .conn
            .transaction_with_behavior(TransactionBehavior::Immediate)
            .map_err(sql)?;
        if let Some((seq, fp)) = tx
            .query_row(
                "SELECT seq,fingerprint FROM batches WHERE request_id=?",
                [key],
                |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)),
            )
            .optional()
            .map_err(sql)?
        {
            if fp != fingerprint {
                return Err(Error::Conflict("idempotency key reused".into()));
            }
            return Ok(json!({"seq":seq,"action":action,"ids":ids}));
        }
        tx.execute("INSERT INTO batches(actor,request_id,recorded_at,fingerprint,action) VALUES(?,?,coalesce(?,unixepoch()),?,?)",params![actor,key,recorded,fingerprint,action]).map_err(sql)?;
        let seq = tx.last_insert_rowid();
        let mut pending = BTreeMap::new();
        for pid in &ids {
            let body: String = tx
                .query_row(
                    "SELECT body FROM proposals WHERE pid=? AND decision IS NULL",
                    [pid],
                    |r| r.get(0),
                )
                .optional()
                .map_err(sql)?
                .ok_or_else(|| Error::Conflict("not queued".into()))?;
            if digest(body.as_bytes()) != *pid {
                return Err(Error::Integrity(pid.clone()));
            }
            tx.execute(
                "UPDATE proposals SET decision=? WHERE pid=?",
                params![seq, pid],
            )
            .map_err(sql)?;
            if !accept {
                continue;
            }
            let rec: Record = serde_json::from_str(&body)?;
            if let Some(ref h) = rec.artifact {
                if !verify(&self.cas, h)? {
                    return Err(Error::Integrity(h.clone()));
                }
            }
            if pending
                .insert((rec.id.clone(), rec.rev), (rec, pid))
                .is_some()
            {
                return Err(Error::Conflict("duplicate revision".into()));
            }
        }
        for (r, pid) in pending.values() {
            let id = r.id.as_str();
            let current:Option<(u32,String,String)>=tx.query_row("SELECT rev,kind,project FROM revisions WHERE entity=? ORDER BY rev DESC LIMIT 1",[id],|x|Ok((x.get(0)?,x.get(1)?,x.get(2)?))).optional().map_err(sql)?;
            let parent = match current {
                Some((v, k, p))
                    if v.checked_add(1) == Some(r.rev)
                        && k == r.kind
                        && p == r.project.as_str() =>
                {
                    Some(format!("{id}@{v}"))
                }
                None if r.rev == 1 => None,
                _ => {
                    return Err(Error::Conflict(format!(
                        "wrong parent or kind for {}",
                        r.key()
                    )))
                }
            };
            tx.execute(
                "INSERT INTO revisions VALUES(?,?,?,?,?,?,?, ?,?)",
                params![
                    r.key(),
                    id,
                    r.rev,
                    r.kind,
                    r.project.as_str(),
                    seq,
                    pid,
                    parent,
                    r.artifact
                ],
            )
            .map_err(sql)?;
            tx.execute(
                "INSERT INTO search(pin,text) VALUES(?,?)",
                params![r.key(), format!("{id} {} {}", r.text, r.locator)],
            )
            .map_err(sql)?;
        }
        for (r, _) in pending.values() {
            for edge in &r.links {
                let info: Option<(String, String)> = tx
                    .query_row(
                        "SELECT project,kind FROM revisions WHERE pin=?",
                        [&edge.target],
                        |s| Ok((s.get(0)?, s.get(1)?)),
                    )
                    .optional()
                    .map_err(sql)?;
                let Some((project, kind)) = info else {
                    return invalid("missing pinned dependency");
                };
                if edge.relation == "candidate_for" && r.meta["engine"] == "contract-relations/1" {
                    let current: bool = tx
                        .query_row(
                            "SELECT NOT EXISTS(SELECT 1 FROM revisions old JOIN revisions n
                           ON n.entity=old.entity AND n.rev>old.rev WHERE old.pin=?)",
                            [&edge.target],
                            |row| row.get(0),
                        )
                        .map_err(sql)?;
                    if !current {
                        return Err(Error::Conflict("stale discovery candidate".into()));
                    }
                }
                if project != edge.project.as_ref().unwrap_or(&r.project).as_str()
                    || (matches!(edge.relation.as_str(), "supports" | "challenges")
                        && kind != "claim")
                {
                    return invalid("invalid link target");
                }
                tx.execute(
                    "INSERT INTO edges VALUES(?,?,?)",
                    params![r.key(), edge.relation, edge.target],
                )
                .map_err(sql)?;
            }
        }
        tx.commit().map_err(sql)?;
        Ok(json!({"seq":seq,"action":action,"ids":ids}))
    }
}
pub struct Snapshot {
    pub seq: i64,
    pub rows: BTreeMap<String, Record>,
    pub current: BTreeMap<String, String>,
    pub order: BTreeMap<String, i64>,
    pub corrupt: BTreeSet<String>,
}
impl Store {
    // Revisions and edges are append-only. Every subquery of a read must
    // use this same watermark even if a concurrent writer commits.
    pub fn sequence(&self, at: Option<i64>) -> Result<i64> {
        let latest: i64 = self
            .conn
            .query_row("SELECT coalesce(max(seq),0) FROM batches", [], |r| r.get(0))
            .map_err(sql)?;
        let seq = at.unwrap_or(latest);
        if !(0..=latest).contains(&seq) {
            return invalid("snapshot out of range");
        }
        Ok(seq)
    }
    pub fn resolve(&self, project: &str, key: &str, seq: i64) -> Result<String> {
        let query = if key.contains('@') {
            "SELECT pin FROM revisions WHERE pin=? AND project=? AND seq<=?"
        } else {
            "SELECT pin FROM revisions WHERE entity=? AND project=? AND seq<=? ORDER BY rev DESC LIMIT 1"
        };
        let pin: String = self
            .conn
            .query_row(query, params![key, project, seq], |r| r.get(0))
            .optional()
            .map_err(sql)?
            .ok_or_else(|| Error::Invalid(format!("unknown record {key}")))?;
        Ok(pin)
    }
    pub fn affected(
        &self,
        project: &str,
        key: &str,
        seq: i64,
        projects: &BTreeSet<String>,
    ) -> Result<Value> {
        let pin = self.resolve(project, key, seq)?;
        // UNION also terminates walks through cycles. Keep relation filtering
        // aligned with Graph::impact, the full-snapshot algorithm.
        let mut q = self.conn.prepare(IMPACT_SQL).map_err(sql)?;
        let affected = q
            .query_map(params![pin, serde_json::to_string(projects)?, seq], |r| {
                r.get(0)
            })
            .map_err(sql)?
            .collect::<rusqlite::Result<Vec<String>>>()
            .map_err(sql)?;
        Ok(
            json!({"snapshot":seq,"changed":pin,"affected":affected,"projects":projects,"action":"review","executed":false}),
        )
    }
    /// Resolve a repository-relative name against declared method attachments.
    /// Never open a path supplied by a record or a query.
    pub fn affected_file(
        &self,
        project: &str,
        name: &str,
        seq: i64,
        projects: &BTreeSet<String>,
    ) -> Result<Value> {
        if name.is_empty()
            || name.len() > 4096
            || name.contains([':', '\\'])
            || name.chars().any(char::is_control)
            || name.split('/').any(|p| matches!(p, "" | "." | ".."))
        {
            return invalid("expected a project-relative file");
        }
        let mut q = self
            .conn
            .prepare(
                "SELECT r.pin FROM revisions r JOIN proposals p USING(pid)
             WHERE r.project=?1 AND r.kind='method' AND r.seq<=?2
             AND NOT EXISTS (SELECT 1 FROM revisions n
                WHERE n.entity=r.entity AND n.rev>r.rev AND n.seq<=?2)
             AND (json_extract(p.body,'$.locator')=?3
                  OR instr(json_extract(p.body,'$.locator'),?3||':')=1
                  OR EXISTS (SELECT 1 FROM json_each(p.body,'$.meta.dependencies') j
                             WHERE j.key=?3))
             ORDER BY r.pin",
            )
            .map_err(sql)?;
        let methods = q
            .query_map(params![project, seq, name], |r| r.get(0))
            .map_err(sql)?
            .collect::<rusqlite::Result<Vec<String>>>()
            .map_err(sql)?;
        let mut affected = BTreeSet::new();
        for pin in &methods {
            affected.insert(pin.clone());
            let result = self.affected(project, pin, seq, projects)?;
            affected.extend(serde_json::from_value::<Vec<String>>(
                result["affected"].clone(),
            )?);
        }
        Ok(
            json!({"snapshot":seq,"file":name,"methods":methods,"affected":affected,"projects":projects,
            "coverage":if methods.is_empty() {"partial"} else {"declared_only"},
            "action":"review","executed":false}),
        )
    }
    pub fn methods(&self, projects: &BTreeSet<String>, seq: i64) -> Result<Vec<Record>> {
        let mut q=self.conn.prepare(
            "SELECT r.pin,r.project,p.body,p.pid FROM revisions r JOIN proposals p USING(pid)
             WHERE r.kind='method' AND r.seq<=?1 AND r.project IN (SELECT value FROM json_each(?2))
             AND NOT EXISTS (SELECT 1 FROM revisions n WHERE n.entity=r.entity AND n.rev>r.rev AND n.seq<=?1)
             ORDER BY r.pin").map_err(sql)?;
        let mut result = q
            .query(params![seq, serde_json::to_string(projects)?])
            .map_err(sql)?;
        let mut records = Vec::new();
        let mut bytes = 0;
        while let Some(row) = result.next().map_err(sql)? {
            let pin: String = row.get(0).map_err(sql)?;
            let body: String = row.get(2).map_err(sql)?;
            bytes += body.len();
            if bytes > 64 * 1024 * 1024 || records.len() >= 10000 {
                return invalid("discovery capacity exceeded");
            }
            let rec: Record = serde_json::from_str(&body)?;
            if rec.key() != pin
                || rec.project.as_str() != row.get::<_, String>(1).map_err(sql)?
                || rec.kind != "method"
                || digest(body.as_bytes()) != row.get::<_, String>(3).map_err(sql)?
            {
                return Err(Error::Integrity(pin));
            }
            let contract = &rec.meta["contract"];
            if !contract.is_object() {
                continue;
            }
            if contract
                .get("method_id")
                .is_some_and(|id| id != rec.id.as_str())
            {
                return invalid("contract method ID mismatch");
            }
            if ["inputs", "outputs", "citations"]
                .iter()
                .any(|k| contract[*k].as_array().is_some_and(|v| v.len() > 128))
            {
                return invalid("contract too large for discovery");
            }
            records.push(rec);
        }
        Ok(records)
    }
    pub fn notes(&self, project: &str, seq: i64) -> Result<Value> {
        let mut q = self.conn.prepare(
            "SELECT r.pin,p.body,p.pid FROM revisions r JOIN proposals p USING(pid)
             WHERE r.project=?1 AND r.seq<=?2 AND json_type(p.body,'$.meta.statement')='text'
              AND r.entity IN (json_extract(p.body,'$.meta.id'),'note:'||json_extract(p.body,'$.meta.id'))
             ORDER BY r.entity,r.rev").map_err(sql)?;
        let mut result = q.query(params![project, seq]).map_err(sql)?;
        let mut notes = Vec::new();
        while let Some(row) = result.next().map_err(sql)? {
            let body: String = row.get(1).map_err(sql)?;
            let rec: Record = serde_json::from_str(&body)?;
            if rec.key() != row.get::<_, String>(0).map_err(sql)?
                || rec.project.as_str() != project
                || digest(body.as_bytes()) != row.get::<_, String>(2).map_err(sql)?
                || rec.meta["kind"] != rec.kind
                || rec.meta["rev"] != rec.rev
                || rec.meta["statement"] != rec.text
            {
                return Err(Error::Integrity(rec.key()));
            }
            notes.push(rec.meta);
        }
        Ok(json!({"items":notes,"snapshot":seq}))
    }
    pub fn resume_keys(&self, project: &str, seq: i64, limit: i64) -> Result<Vec<String>> {
        let mut q = self.conn.prepare(
            "SELECT pin FROM revisions r WHERE project=?1 AND seq<=?2
             AND kind IN ('decision','attempt','task','run','question','conjecture')
             AND NOT EXISTS(SELECT 1 FROM revisions n WHERE n.entity=r.entity AND n.rev>r.rev AND n.seq<=?2)
             ORDER BY seq DESC,entity LIMIT ?3").map_err(sql)?;
        let pins = q
            .query_map(params![project, seq, limit], |r| r.get(0))
            .map_err(sql)?
            .collect::<rusqlite::Result<Vec<_>>>()
            .map_err(sql)?;
        Ok(pins)
    }

    /// Load only reachable records. Current heads come from the watermark,
    /// never from the subset visited by this walk.
    pub fn focus(
        &mut self,
        projects: &BTreeSet<String>,
        seeds: &[String],
        seq: i64,
        context: bool,
    ) -> Result<Snapshot> {
        let tx = self.conn.transaction().map_err(sql)?;
        let mut snap = Snapshot {
            seq,
            rows: BTreeMap::new(),
            current: BTreeMap::new(),
            order: BTreeMap::new(),
            corrupt: BTreeSet::new(),
        };
        let mut read = tx.prepare(
            "SELECT p.body,p.pid,r.seq,r.project,
              (SELECT n.pin FROM revisions n WHERE n.entity=r.entity AND n.seq<=?2 ORDER BY n.rev DESC LIMIT 1)
             FROM revisions r JOIN proposals p USING(pid)
             WHERE r.pin=?1 AND r.seq<=?2 AND r.project IN (SELECT value FROM json_each(?3))"
        ).map_err(sql)?;
        let mut incoming = tx.prepare(
            "SELECT e.src FROM edges e INDEXED BY incoming CROSS JOIN revisions r ON r.pin=e.src
             WHERE e.dst=?1 AND r.seq<=?2 AND +r.project IN (SELECT value FROM json_each(?3))
              AND ((r.kind='evidence' AND e.relation IN ('supports','challenges'))
                OR (?4 AND r.kind IN ('claim','attempt') AND e.relation NOT IN ('related_to','candidate_for')
                 AND NOT EXISTS (SELECT 1 FROM revisions n WHERE n.entity=r.entity AND n.rev>r.rev AND n.seq<=?2)))"
        ).map_err(sql)?;
        let scope = serde_json::to_string(projects)?;
        let mut pending: BTreeSet<_> = seeds.iter().cloned().collect();
        let mut visited = BTreeSet::new();
        let mut checked = BTreeMap::new();
        while let Some(pin) = pending.pop_first() {
            if !visited.insert(pin.clone()) {
                continue;
            }
            let mut result = read.query(params![pin, seq, scope]).map_err(sql)?;
            let Some(row) = result.next().map_err(sql)? else {
                continue;
            };
            let body: String = row.get(0).map_err(sql)?;
            let r: Record = serde_json::from_str(&body)?;
            if r.key() != pin
                || r.project.as_str() != row.get::<_, String>(3).map_err(sql)?
                || digest(body.as_bytes()) != row.get::<_, String>(1).map_err(sql)?
            {
                return Err(Error::Integrity(pin));
            }
            if let Some(hash) = &r.artifact {
                if !checked.contains_key(hash) {
                    checked.insert(hash.clone(), verify(&self.cas, hash)?);
                }
                if !checked[hash]
                    || (r.kind == "evidence"
                        && !evidence_matches(&r, &self.cas.join(hex_id(hash)?))?)
                {
                    snap.corrupt.insert(pin.clone());
                }
            }
            for link in &r.links {
                if link.relation != "candidate_for"
                    && (context
                        || (link.relation != "related_to"
                            && !(r.kind == "attempt" && link.relation == "goal")))
                    && link
                        .project
                        .as_ref()
                        .is_none_or(|id| projects.contains(id.as_str()))
                {
                    pending.insert(link.target.clone());
                }
            }
            if context || r.kind == "claim" {
                let mut edges = incoming
                    .query(params![pin, seq, scope, context])
                    .map_err(sql)?;
                while let Some(edge) = edges.next().map_err(sql)? {
                    pending.insert(edge.get(0).map_err(sql)?);
                }
            }
            snap.current
                .insert(r.id.as_str().to_string(), row.get(4).map_err(sql)?);
            snap.order.insert(pin.clone(), row.get(2).map_err(sql)?);
            snap.rows.insert(pin, r);
        }
        Ok(snap)
    }
    pub fn search(&self, project: &str, text: &str, at: i64, limit: i64) -> Result<Vec<String>> {
        let terms: Vec<_> = text
            .split_whitespace()
            .map(|s| format!("\"{}\"", s.replace('"', "\"\"")))
            .collect();
        if terms.is_empty() || terms.len() > 32 || text.len() > 1024 || !(1..=201).contains(&limit)
        {
            return invalid("search terms or limit");
        }
        let mut q=self.conn.prepare("SELECT r.pin FROM search JOIN revisions r ON r.pin=search.pin
     WHERE search MATCH ? AND r.project=? AND r.seq<=? AND NOT EXISTS(SELECT 1 FROM revisions n WHERE n.entity=r.entity AND n.rev>r.rev AND n.seq<=?)
     ORDER BY r.pin LIMIT ?").map_err(sql)?;
        let result = q
            .query_map(params![terms.join(" AND "), project, at, at, limit], |r| {
                r.get(0)
            })
            .map_err(sql)?
            .collect::<rusqlite::Result<Vec<_>>>()
            .map_err(sql)?;
        Ok(result)
    }
    pub fn reindex(&mut self) -> Result<()> {
        let tx = self
            .conn
            .transaction_with_behavior(TransactionBehavior::Immediate)
            .map_err(sql)?;
        tx.execute("DELETE FROM search", []).map_err(sql)?;
        tx.execute("INSERT INTO search(pin,text) SELECT r.pin, r.entity||' '||json_extract(p.body,'$.text')||' '||json_extract(p.body,'$.locator') FROM proposals p JOIN revisions r USING(pid)",[]).map_err(sql)?;
        tx.commit().map_err(sql)
    }
    pub fn doctor(&self) -> Result<Value> {
        let check: String = self
            .conn
            .query_row("PRAGMA integrity_check", [], |r| r.get(0))
            .map_err(sql)?;
        let fk: i64 = self
            .conn
            .query_row("SELECT count(*) FROM pragma_foreign_key_check", [], |r| {
                r.get(0)
            })
            .map_err(sql)?;
        let mut bad = BTreeSet::new();
        let mut q = self
            .conn
            .prepare("SELECT pid,body FROM proposals")
            .map_err(sql)?;
        let mut rows = q.query([]).map_err(sql)?;
        let mut count = 0;
        while let Some(row) = rows.next().map_err(sql)? {
            count += 1;
            let pid: String = row.get(0).map_err(sql)?;
            let body: String = row.get(1).map_err(sql)?;
            if digest(body.as_bytes()) != pid {
                bad.insert(pid);
                continue;
            }
            if let Some(h) = serde_json::from_str::<Record>(&body)?.artifact {
                if !verify(&self.cas, &h)? {
                    bad.insert(h);
                }
            }
        }
        let mismatch:i64=self.conn.query_row(
            "WITH indexed AS (SELECT pin, min(text) AS text, count(*) AS n FROM search GROUP BY pin)
             SELECT count(*) FROM indexed s FULL JOIN revisions r USING(pin)
             LEFT JOIN proposals p ON p.pid=r.pid
             WHERE r.pin IS NULL OR s.pin IS NULL OR s.n<>1
             OR s.text IS NOT (r.entity||' '||json_extract(p.body,'$.text')||' '||json_extract(p.body,'$.locator'))",
            [],|r|r.get(0)).map_err(sql)?;
        let edges: i64 = self
            .conn
            .query_row(
                "WITH declared AS (
                SELECT r.pin AS src,json_extract(j.value,'$.relation') AS relation,
                       json_extract(j.value,'$.target') AS dst
                FROM revisions r JOIN proposals p USING(pid),json_each(p.body,'$.links') j
            ) SELECT count(*) FROM declared d FULL JOIN edges e USING(src,relation,dst)
              WHERE e.src IS NULL OR d.src IS NULL",
                [],
                |r| r.get(0),
            )
            .map_err(sql)?;
        Ok(
            json!({"ok":check=="ok" && fk==0 && bad.is_empty() && mismatch==0 && edges==0,"integrity":check,"foreign_keys":fk,"invalid":bad,"proposals":count,"index_mismatch":mismatch,"edge_mismatch":edges}),
        )
    }
    pub fn dump(&mut self) -> Result<Value> {
        let tx = self.conn.transaction().map_err(sql)?;
        let mut batches = Vec::new();
        let mut q=tx.prepare("SELECT seq,request_id,actor,action,recorded_at,fingerprint FROM batches ORDER BY seq").map_err(sql)?;
        let mut rows = q.query([]).map_err(sql)?;
        while let Some(r) = rows.next().map_err(sql)? {
            batches.push(json!({"seq":r.get::<_,i64>(0).map_err(sql)?,"key":r.get::<_,String>(1).map_err(sql)?,"actor":r.get::<_,String>(2).map_err(sql)?,"action":r.get::<_,String>(3).map_err(sql)?,"recorded_at":r.get::<_,i64>(4).map_err(sql)?,"fingerprint":r.get::<_,String>(5).map_err(sql)?}));
        }
        let mut records = Vec::new();
        let mut q = tx
            .prepare("SELECT pid,body,decision FROM proposals ORDER BY pid")
            .map_err(sql)?;
        let mut rows = q.query([]).map_err(sql)?;
        while let Some(r) = rows.next().map_err(sql)? {
            let body: String = r.get(1).map_err(sql)?;
            let pid: String = r.get(0).map_err(sql)?;
            if digest(body.as_bytes()) != pid {
                return Err(Error::Integrity(pid));
            }
            records.push(json!({"pid":pid,"record":serde_json::from_str::<Record>(&body)?,"seq":r.get::<_,Option<i64>>(2).map_err(sql)?}));
        }
        Ok(json!({"schema_version":1,"batches":batches,"records":records}))
    }
}
impl Store {
    pub fn lookup(&mut self, project: &str, keys: &[String], at: Option<i64>) -> Result<Value> {
        if keys.is_empty() || keys.len() > 512 {
            return invalid("between 1 and 512 keys");
        }
        let seq = self.sequence(at)?;
        let tx = self.conn.transaction().map_err(sql)?;
        let mut found = Vec::new();
        for k in keys {
            let mut q=tx.prepare_cached(if k.contains('@'){
                "SELECT p.body,p.pid FROM revisions r JOIN proposals p USING(pid) WHERE r.project=? AND r.seq<=? AND r.pin=?"
            }else{
                "SELECT p.body,p.pid FROM revisions r JOIN proposals p USING(pid) WHERE r.project=? AND r.seq<=? AND r.entity=? ORDER BY rev DESC LIMIT 1"
            }).map_err(sql)?;
            let item = q
                .query_row(params![project, seq, k], |r| {
                    Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?))
                })
                .optional()
                .map_err(sql)?;
            if let Some((body, pid)) = item {
                if digest(body.as_bytes()) != pid {
                    return Err(Error::Integrity(pid));
                }
                let rec: Record = serde_json::from_str(&body)?;
                if rec.project.as_str() != project || (rec.key() != *k && rec.id.as_str() != k) {
                    return Err(Error::Integrity(pid));
                }
                found.push(json!({"record":rec,"digest":pid}));
            } else {
                found.push(Value::Null)
            }
        }
        Ok(json!({"snapshot":seq,"items":found}))
    }
}
fn evidence_matches(rec: &Record, path: &Path) -> Result<bool> {
    let Ok(doc) = serde_json::from_reader::<_, Value>(fs::File::open(path)?.take(MAX_BLOB + 1))
    else {
        return Ok(false);
    };
    let Some(claim) = doc["claim_id"].as_str() else {
        return Ok(false);
    };
    let targets: Vec<_> = rec
        .links
        .iter()
        .filter(|l| matches!(l.relation.as_str(), "supports" | "challenges"))
        .collect();
    if !(targets.len() == 1
        && ykn_domain::pin(&targets[0].target)?.0 == claim
        && doc["executed_at"]
            .as_str()
            .is_some_and(|s| !s.trim().is_empty())
        && doc["oracle"].is_object()
        && doc["subject_revision"]
            .as_str()
            .is_some_and(|s| hex_id(s).is_ok())
        && [
            "kind",
            "outcome",
            "scope",
            "subject_revision",
            "oracle",
            "executed_at",
        ]
        .iter()
        .all(|k| doc[k] == rec.meta[k]))
    {
        return Ok(false);
    }
    let target = targets[0];
    if doc["schema"] == "ykn-pytest-artifact/1" {
        if rec.meta.get("binding").is_some() && doc["kind"] == "formal_proof" {
            return Ok(false);
        }
        return Ok(match doc["outcome"].as_str() {
            Some("pass") => {
                targets[0].relation == "supports"
                    && ["setup", "call", "teardown"]
                        .iter()
                        .all(|p| doc["phases"][p]["outcome"] == "passed")
            }
            Some("fail") => {
                targets[0].relation == "challenges"
                    && ["setup", "call", "teardown"]
                        .iter()
                        .any(|p| doc["phases"][p]["outcome"] == "failed")
            }
            _ => false,
        });
    }
    if doc["claim_pin"] != target.target || doc["kind"].as_str().is_none_or(str::is_empty) {
        return Ok(false);
    }
    let pass = doc["outcome"] == "pass" && target.relation == "supports";
    let fail = doc["outcome"] == "fail" && target.relation == "challenges";
    match doc["schema"].as_str() {
        Some("ykn-lean-artifact/1" | "ykn-lean-artifact/2") => {
            // Verify a local proof receipt. Reading an artifact never runs Lean.
            let (Some(theorem), Some(source), Some(version)) = (
                doc["theorem"].as_str(),
                doc["source"].as_str(),
                doc["toolchain"].as_str(),
            ) else {
                return Ok(false);
            };
            let bound = if doc["schema"] == "ykn-lean-artifact/2" {
                let mapping = &doc["binding"];
                mapping.is_object()
                    && *mapping == rec.meta["binding"]
                    && mapping["claim_pin"] == doc["claim_pin"]
                    && mapping["theorem"] == theorem
                    && mapping["toolchain"] == version
                    && mapping["source_sha256"] == doc["subject_revision"]
                    && doc["bridge_source"]
                        .as_str()
                        .is_some_and(|s| mapping["bridge_sha256"] == digest(s.as_bytes()))
                    && mapping["bridge"].as_str().is_some_and(|b| {
                        doc["bridge_stdout"] == format!("'{b}' does not depend on any axioms")
                    })
            } else {
                rec.meta.get("binding").is_none()
            };
            Ok(bound
                && pass
                && doc["kind"] == "formal_proof"
                && doc["exit_code"] == 0
                && !source.is_empty()
                && doc["subject_revision"] == digest(source.as_bytes())
                && !theorem.is_empty()
                && source
                    .split(|ch: char| !ch.is_alphanumeric() && ch != '_')
                    .all(|word| !matches!(word, "sorry" | "admit" | "sorryAx"))
                && theorem
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b"._".contains(&b))
                && version.starts_with("leanprover/lean4:v")
                && doc["scope"]
                    == json!({"theorem":{"set":[theorem]},"toolchain":{"set":[version]}})
                && doc["axioms"] == json!([])
                && doc["stdout"] == format!("'{theorem}' does not depend on any axioms"))
        }
        Some("ykn-study-artifact/1") => {
            let Some(checks) = doc["checks"].as_array() else {
                return Ok(false);
            };
            if !matches!(
                doc["kind"].as_str(),
                Some(
                    "benchmark"
                        | "convergence_study"
                        | "experimental_validation"
                        | "independent_numerical_test"
                )
            ) || doc["protocol"].as_str().is_none_or(|s| s.trim().is_empty())
                || checks.is_empty()
                || !checks.iter().all(|c| {
                    c["criterion"]
                        .as_str()
                        .is_some_and(|s| !s.trim().is_empty())
                        && c["observed"].as_str().is_some_and(|s| !s.trim().is_empty())
                        && c["passed"].is_boolean()
                })
            {
                return Ok(false);
            }
            let all_pass = checks.iter().all(|c| c["passed"] == true);
            Ok((pass && all_pass) || (fail && !all_pass))
        }
        _ => Ok(false),
    }
}
// Drive each recursive step by the small frontier. Unary + on the TEXT
// project column prevents a per-pin scan of all rows of the same project.
const IMPACT_SQL: &str = "WITH RECURSIVE walk(pin) AS (
    VALUES(?1)
    UNION
    SELECT e.src FROM walk w
    CROSS JOIN edges e INDEXED BY incoming ON e.dst=w.pin
    CROSS JOIN revisions r ON r.pin=e.src
    WHERE +r.project IN (SELECT value FROM json_each(?2))
      AND r.seq<=?3 AND e.relation NOT IN ('related_to','candidate_for')
) SELECT pin FROM walk WHERE pin<>?1 ORDER BY pin";

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn impact_uses_point_lookups_in_bundled_sqlite() -> Result<()> {
        let root = tempfile::tempdir()?;
        let store = Store::open(root.path(), true)?;
        let plan = |query: &str| -> Result<String> {
            let mut q = store
                .conn
                .prepare(&format!("EXPLAIN QUERY PLAN {query}"))
                .map_err(sql)?;
            let steps = q
                .query_map(params!["a@1", "p", 1], |row| row.get(3))
                .map_err(sql)?
                .collect::<rusqlite::Result<Vec<String>>>()
                .map_err(sql)?;
            Ok(steps.join("\n"))
        };
        let steps = plan(IMPACT_SQL)?;
        assert!(
            steps.contains("incoming (dst=?)") && steps.contains("(pin=?)"),
            "{steps}"
        );
        Ok(())
    }
}
