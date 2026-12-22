#![forbid(unsafe_code)]
use serde_json::{json, Value};
use std::{collections::BTreeSet, path::Path};
use ykn_domain::{invalid, Error, Id, Result};
use ykn_kernel::{decide_in_parts, Graph};
use ykn_storage::Store;

fn text<'a>(v: &'a Value, k: &str) -> Result<&'a str> {
    v[k].as_str()
        .ok_or_else(|| Error::Invalid(format!("missing or invalid {k}")))
}
fn number(v: &Value, k: &str, default: i64) -> Result<i64> {
    if v.get(k).is_none() {
        Ok(default)
    } else {
        v[k].as_i64()
            .ok_or_else(|| Error::Invalid(format!("invalid {k}")))
    }
}
fn dispatch(path: &Path, v: &Value) -> Result<Value> {
    let op = text(v, "op")?;
    if op == "evaluate" {
        let rows = v["cases"]
            .as_array()
            .ok_or_else(|| Error::Invalid("cases".into()))?;
        let mut results = Vec::new();
        for row in rows {
            let covering = match row.get("parts") {
                None => Vec::new(),
                Some(parts) => serde_json::from_value(parts.clone())?,
            };
            results.push(decide_in_parts(
                &row["requirement"],
                row["evidence"]
                    .as_array()
                    .ok_or_else(|| Error::Invalid("evidence".into()))?,
                &covering,
            )?);
        }
        return Ok(json!(results));
    }
    let mut db = Store::open(path, op == "init")?;
    match op {
        "init" => return Ok(json!({"schema_version":1})),
        "stage" => {
            return db.stage(
                serde_json::from_value(v["records"].clone())?,
                !matches!(v.get("dry_run"), Some(Value::Bool(false))),
            )
        }
        "queue" => return Ok(json!({"items":db.queue()?})),
        "review" => {
            let accept = match text(v, "action")? {
                "accept" => true,
                "reject" => false,
                _ => return invalid("action"),
            };
            return db.review(
                serde_json::from_value(v["ids"].clone())?,
                text(v, "key")?,
                text(v, "actor")?,
                accept,
                None,
            );
        }
        "doctor" => return db.doctor(),
        "dump" => return db.dump(),
        "reindex" => {
            db.reindex()?;
            return db.doctor();
        }
        "replay" => {
            // Only a fresh, private restore target can be populated.
            if db.dump()?["records"] != json!([]) {
                return invalid("restore needs an empty workspace");
            }
            let archive = &v["archive"];
            if archive["schema_version"] != 1 {
                return invalid("archive schema");
            }
            let records = archive["records"]
                .as_array()
                .ok_or_else(|| Error::Invalid("records".into()))?;
            for batch in records.chunks(1000) {
                db.stage(
                    batch
                        .iter()
                        .map(|x| serde_json::from_value(x["record"].clone()))
                        .collect::<std::result::Result<_, _>>()?,
                    false,
                )?;
            }
            for b in archive["batches"]
                .as_array()
                .ok_or_else(|| Error::Invalid("batches".into()))?
            {
                let ids = records
                    .iter()
                    .filter(|r| r["seq"] == b["seq"])
                    .map(|r| text(r, "pid").map(str::to_owned))
                    .collect::<Result<Vec<_>>>()?;
                db.review(
                    ids,
                    text(b, "key")?,
                    text(b, "actor")?,
                    text(b, "action")? == "accept",
                    Some(number(b, "recorded_at", -1)?),
                )?;
            }
            if &db.dump()? != archive {
                return Err(Error::Integrity("archive replay mismatch".into()));
            }
            return db.doctor();
        }
        _ => {}
    }
    let project = text(v, "project")?;
    Id::try_from(project.to_string())?;
    let at = match v.get("as_of_seq") {
        None | Some(Value::Null) => None,
        Some(_) => Some(number(v, "as_of_seq", -1)?),
    };
    let policy = match v.get("policy") {
        None => "development",
        Some(_) => text(v, "policy")?,
    };
    if !matches!(policy, "release" | "development") {
        return invalid("policy");
    }
    // Evidence keys the caller has verified (the Python API checks the
    // attestation). The service never verifies trust itself; an absent field
    // trusts nothing, and a request from outside the process
    // (`request_untrusted`, the `ykn-cli` binary) may not name any.
    let trusted: BTreeSet<String> = match v.get("trusted") {
        None | Some(Value::Null) => BTreeSet::new(),
        Some(t) => serde_json::from_value::<Vec<String>>(t.clone())
            .map_err(|_| Error::Invalid("trusted".into()))?
            .into_iter()
            .collect(),
    };
    if op == "lookup" {
        return db.lookup(
            project,
            &serde_json::from_value::<Vec<String>>(v["keys"].clone())?,
            at,
        );
    }
    let limit = number(v, "limit", 20)?;
    if !(1..=200).contains(&limit) {
        return invalid("limit");
    }
    let mut projects = BTreeSet::from([project.to_string()]);
    if let Some(extra) = v.get("include_projects") {
        for id in serde_json::from_value::<Vec<Id>>(extra.clone())? {
            projects.insert(id.as_str().into());
        }
    }
    let seq = db.sequence(at)?;
    if op == "discover" {
        let rows = db.methods(&projects, seq)?;
        let key = v
            .get("key")
            .map(|_| db.resolve(project, text(v, "key")?, seq))
            .transpose()?;
        if key
            .as_ref()
            .is_some_and(|k| !rows.iter().any(|r| &r.key() == k))
        {
            return invalid("discovery requires a current method contract at this snapshot");
        }
        let mut report =
            ykn_kernel::discovery::discover(&rows, project, key.as_deref(), limit as usize);
        report["snapshot"] = json!(seq);
        report["projects"] = json!(projects);
        return Ok(report);
    }
    if op == "notes" {
        return db.notes(project, seq);
    }
    if op == "impact" {
        return db.affected(project, text(v, "key")?, seq, &projects);
    }
    if op == "impact_file" {
        return db.affected_file(project, text(v, "key")?, seq, &projects);
    }
    if op == "search" {
        let mut keys = db.search(project, text(v, "query")?, seq, limit + 1)?;
        let truncated = keys.len() > limit as usize;
        keys.truncate(limit as usize);
        let mut items = Vec::new();
        if !keys.is_empty() {
            let found = db.lookup(project, &keys, Some(seq))?;
            for i in 0..keys.len() {
                items.push(found["items"][i]["record"].clone());
            }
        }
        return Ok(
            json!({"items":items,"engine":"fts5","limit":limit,"snapshot":seq,"truncated":truncated}),
        );
    }
    let mut keys = match op {
        "explain" => vec![db.resolve(project, text(v, "key")?, seq)?],
        "resume" => db.resume_keys(project, seq, limit + 1)?,
        "ask" if v.get("key").is_some() => vec![db.resolve(project, text(v, "key")?, seq)?],
        "ask" => db.search(project, text(v, "query")?, seq, limit + 1)?,
        _ => return invalid("unknown operation"),
    };
    let mut gaps = BTreeSet::new();
    if keys.len() > limit as usize {
        gaps.insert(
            if op == "resume" {
                "resume truncated"
            } else {
                "search truncated"
            }
            .to_string(),
        );
        keys.truncate(limit as usize);
    }
    let s = db.focus(&projects, &keys, seq, op != "explain")?;
    let graph = Graph::new(&s.rows, &s.current, &s.corrupt);
    let mut answer = match op {
        "explain" => graph.explain(&keys[0], policy, &trusted)?,
        "resume" | "ask" => {
            let budget = number(v, "max_tokens", 1800)?;
            if !(1..=1_000_000).contains(&budget) {
                return invalid("max_tokens");
            }
            if keys.is_empty() {
                gaps.insert("no matches".to_string());
            }
            let mut seen = BTreeSet::new();
            let mut scheduled: BTreeSet<_> = keys.iter().cloned().collect();
            let mut index = 0;
            while index < keys.len() {
                let k = keys[index].clone();
                index += 1;
                if !s.rows.contains_key(&k) {
                    gaps.insert(format!("missing:{k}"));
                    continue;
                }
                if !seen.contains(&k) {
                    let c = graph.closure(&k);
                    gaps.extend(c.gaps);
                    for p in c.stale {
                        gaps.insert(format!("stale:{p}"));
                    }
                    seen.extend(c.pins.iter().cloned());
                    keys.extend(c.pins.into_iter().filter(|p| scheduled.insert(p.clone())));
                }
                keys.extend(
                    graph
                        .context_neighbors(&k)
                        .into_iter()
                        .filter(|p| scheduled.insert(p.clone())),
                );
                if s.rows[&k].kind == "claim" {
                    let report = graph.explain(&k, policy, &trusted)?;
                    if report["decision"]["status"] != "supported" {
                        gaps.insert(format!(
                            "{}:{}",
                            report["decision"]["status"].as_str().unwrap_or("unknown"),
                            k
                        ));
                    }
                    for e in report["evidence"].as_array().into_iter().flatten() {
                        let key = text(e, "id")?.to_owned();
                        if scheduled.insert(key.clone()) {
                            keys.push(key);
                        }
                    }
                }
            }
            let mut unique = BTreeSet::new();
            let mut items = Vec::new();
            let mut omitted = Vec::new();
            let mut used = 0;
            for pin in keys {
                if !unique.insert(pin.clone()) {
                    continue;
                }
                let Some(r) = s.rows.get(&pin) else { continue };
                let mut entry = json!({"key":pin,"project":r.project,"links":r.links,"kind":r.kind,"text":r.text,"locator":r.locator,"artifact":r.artifact,"seq":s.order[&pin]});
                if r.kind == "claim" {
                    entry["decision"] = graph.explain(&pin, policy, &trusted)?["decision"].clone();
                    entry["scope"] = r.meta["scope"].clone();
                }
                if matches!(r.kind.as_str(), "evidence" | "attempt" | "run") {
                    entry["outcome"] = r.meta["outcome"].clone();
                }
                let cost = token_estimate(serde_json::to_vec(&entry)?.len());
                if used + cost > budget {
                    omitted.push(pin)
                } else {
                    used += cost;
                    items.push(entry);
                }
            }
            json!({"items":items,"omitted":omitted,"gaps":gaps,"policy":policy,
                "coverage":if omitted.is_empty()&&gaps.is_empty(){"complete"}else{"partial"},
                "max_tokens":budget,"token_estimate":used,"estimator":"items_utf8_div4","query":v.get("query").or(v.get("key"))})
        }
        _ => return invalid("unknown operation"),
    };
    answer["snapshot"] = json!(s.seq);
    answer["projects"] = json!(projects);
    answer["loaded_records"] = json!(s.rows.len());
    Ok(answer)
}
/// `ceil(bytes / 4)`, the estimator `items_utf8_div4` that `ykn.memory.bundle` documents.
fn token_estimate(bytes: usize) -> i64 {
    (bytes as i64 + 3) / 4
}
fn encode(result: Result<Value>) -> String {
    match result {
        Ok(value) => json!({"ok":true,"value":value}).to_string(),
        Err(e) => {
            let code = match e {
                Error::Invalid(_) | Error::Json(_) => 2,
                Error::Conflict(_) => 3,
                Error::Integrity(_) => 4,
                Error::Storage(_) | Error::Io(_) => 5,
            };
            json!({"ok":false,"code":code,"error":e.to_string()}).to_string()
        }
    }
}
/// Reply code for a Rust panic caught at the Python boundary. The codes 2-5 are
/// taken by `encode`; this one tells Python that a bug, not bad input, stopped the call.
const PANIC_CODE: i32 = 6;
/// Run `f`; if it panics, return the usual `{"ok":false,"code":..,"error":..}`
/// reply with code 6 and an `internal_panic:` message instead of unwinding into
/// pyo3, where it would surface as `PanicException` (a `BaseException`).
pub fn guarded<F: FnOnce() -> String>(f: F) -> String {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(f)).unwrap_or_else(|payload| {
        let detail = payload
            .downcast_ref::<&str>()
            .map(|s| (*s).to_string())
            .or_else(|| payload.downcast_ref::<String>().cloned())
            .unwrap_or_else(|| "non-string panic payload".to_string());
        let error = format!("internal_panic: {detail}");
        json!({"ok":false,"code":PANIC_CODE,"error":error}).to_string()
    })
}
pub fn request(root: &str, body: &str) -> String {
    encode(if body.len() > 64 * 1024 * 1024 {
        invalid("request exceeds 64 MiB")
    } else {
        serde_json::from_str(body)
            .map_err(Error::from)
            .and_then(|v| dispatch(Path::new(root), &v))
    })
}
/// A request from outside the trust boundary, such as the `ykn-cli` binary:
/// the same as [`request`], except that it may not name `trusted` evidence.
/// Only the Python API, which verifies attestations with the key it holds,
/// passes that list; a caller that could set it would turn any passing
/// evidence into attested evidence under the release policy.
pub fn request_untrusted(root: &str, body: &str) -> String {
    if body.len() <= 64 * 1024 * 1024 {
        if let Ok(value) = serde_json::from_str::<Value>(body) {
            if value.get("trusted").is_some_and(|t| !t.is_null()) {
                return encode(invalid::<Value>(
                    "trusted: only the Python API, which verifies attestations, may name trusted evidence",
                ));
            }
        }
    }
    request(root, body)
}
pub fn put(root: &str, bytes: &[u8]) -> String {
    encode(
        Store::open(Path::new(root), false)
            .and_then(|db| db.put(bytes))
            .map(Value::String),
    )
}
pub fn exit_code(reply: &str) -> Option<i32> {
    let value = serde_json::from_str::<Value>(reply).ok()?;
    if value["value"]["ok"] == false || value["value"]["coverage"] == "partial" {
        return Some(4);
    }
    value["code"].as_i64().map(|n| n as i32)
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn indexed_impact_matches_recomputed_graph_across_revisions() -> Result<()> {
        let root = tempfile::tempdir()?;
        let mut store = Store::open(root.path(), true)?;
        for revision in 1..=3 {
            let rows = (0..32)
                .map(|i| {
                    let j = (i + 1) % 32;
                    let relation = if revision == 1 || i % 4 != 0 {
                        "uses"
                    } else {
                        "related_to"
                    };
                    serde_json::from_value(json!({
                        "id":format!("id{i}"),"project":"p","rev":revision,"kind":"source",
                        "text":"sample","locator":"file","links":[
                            {"target":format!("id{j}@{revision}"),"relation":relation},
                            {"target":format!("id{}@1",(i+3)%32),"relation":"candidate_for"}
                        ]
                    }))
                })
                .collect::<serde_json::Result<Vec<_>>>()?;
            let staged = store.stage(rows, false)?;
            let ids = staged["proposals"]
                .as_object()
                .unwrap()
                .keys()
                .cloned()
                .collect();
            store.review(ids, &format!("commit{revision}"), "test", true, None)?;
        }
        for seq in 1..=3 {
            let projects = BTreeSet::from(["p".to_string()]);
            let seeds = (1..=seq)
                .flat_map(|v| (0..32).map(move |i| format!("id{i}@{v}")))
                .collect::<Vec<_>>();
            let s = store.focus(&projects, &seeds, seq, true)?;
            let graph = Graph::new(&s.rows, &s.current, &s.corrupt);
            for key in s.current.keys().chain(s.rows.keys()) {
                let indexed = store.affected("p", key, seq, &projects)?;
                assert_eq!(indexed["affected"], json!(graph.impact(key)?));
                assert_eq!(indexed["changed"], graph.resolve(key)?);
                assert!(store.affected("other", key, seq, &projects).is_err());
            }
        }
        Ok(())
    }

    #[test]
    fn token_estimate_is_ceil_of_bytes_over_four() {
        for (bytes, tokens) in [(0, 0), (1, 1), (4, 1), (5, 2), (8, 2), (9, 3)] {
            assert_eq!(token_estimate(bytes), tokens, "{bytes} bytes");
        }
    }

    #[test]
    fn a_panic_becomes_a_coded_error_reply() {
        let reply = guarded(|| panic!("boom"));
        let value: Value = serde_json::from_str(&reply).unwrap();
        assert_eq!(value["ok"], false);
        assert_eq!(value["code"], 6);
        assert_eq!(value["error"], "internal_panic: boom");
        assert_eq!(exit_code(&reply), Some(6));
        let formatted = guarded(|| panic!("{}", String::from("formatted")));
        assert!(formatted.contains("internal_panic: formatted"));
        assert_eq!(guarded(|| "unchanged".to_string()), "unchanged");
    }

    #[test]
    fn an_outside_request_cannot_name_trusted_evidence() {
        let root = tempfile::tempdir().unwrap();
        let path = root.path().to_str().unwrap();
        let forged = r#"{"project":"p","op":"explain","key":"claim:x","policy":"release","trusted":["evidence:e"]}"#;
        let reply = request_untrusted(path, forged);
        assert_eq!(exit_code(&reply), Some(2));
        assert!(reply.contains("only the Python API"));
        assert_eq!(root.path().read_dir().unwrap().count(), 0);
        // without the field, or with null, the request goes through as before
        let plain =
            r#"{"project":"p","op":"explain","key":"claim:x","policy":"release","trusted":null}"#;
        assert!(!request_untrusted(path, plain).contains("only the Python API"));
    }

    #[test]
    fn malformed_input_does_not_initialize_storage() {
        let root = tempfile::tempdir().unwrap();
        for body in ["{", "[]", r#"{"op":"evaluate","cases":null}"#] {
            assert_eq!(
                exit_code(&request(root.path().to_str().unwrap(), body)),
                Some(2)
            );
        }
        assert_eq!(root.path().read_dir().unwrap().count(), 0);
    }
}
