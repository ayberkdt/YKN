#![forbid(unsafe_code)]
pub mod discovery;
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use ykn_domain::{digest, invalid, Error, Record, Result};

type Pins = BTreeSet<String>;
pub struct Graph<'a> {
    rows: &'a BTreeMap<String, Record>,
    current: &'a BTreeMap<String, String>,
    corrupt: &'a Pins,
    reverse: BTreeMap<String, Pins>,
}
pub struct Closure {
    pub pins: Pins,
    pub gaps: Pins,
    pub stale: Pins,
}

fn hard(r: &str) -> bool {
    !matches!(r, "related_to" | "candidate_for")
}

// A record cannot authorize its own mapping. Registered mathematical
// targets are checked against the Lean source and bridge at build time.
fn aligned(claim: &Record, evidence: &Record) -> Result<bool> {
    let mapping: Value = serde_json::from_str(include_str!("recurrence.json"))?;
    let scope =
        json!({"theorem":{"set":[mapping["theorem"]]},"toolchain":{"set":[mapping["toolchain"]]}});
    Ok(
        claim.key() == mapping["claim_pin"].as_str().unwrap_or_default()
            && claim.text == mapping["claim_text"].as_str().unwrap_or_default()
            && claim.links.is_empty()
            && claim.meta
                == json!({"scope":scope,"binding":mapping,
        "subject_revision":mapping["source_sha256"],"requirement":{"kind":"formal_proof"}})
            && evidence.meta["binding"] == mapping
            && evidence.meta["scope"] == scope,
    )
}
impl<'a> Graph<'a> {
    pub fn new(
        rows: &'a BTreeMap<String, Record>,
        current: &'a BTreeMap<String, String>,
        corrupt: &'a Pins,
    ) -> Self {
        let mut reverse = BTreeMap::<String, Pins>::new();
        for (pin, r) in rows {
            for link in &r.links {
                if hard(&link.relation) {
                    reverse
                        .entry(link.target.clone())
                        .or_default()
                        .insert(pin.clone());
                }
            }
        }
        Self {
            rows,
            current,
            corrupt,
            reverse,
        }
    }
    pub fn resolve(&self, id: &str) -> Result<String> {
        self.current
            .get(id)
            .cloned()
            .or_else(|| self.rows.get(id).map(Record::key))
            .ok_or_else(|| Error::Invalid(format!("unknown record {id}")))
    }
    pub fn impact(&self, changed: &str) -> Result<Pins> {
        let key = self.resolve(changed)?;
        let mut queue = VecDeque::from([key.clone()]);
        let mut seen = Pins::from([key.clone()]);
        while let Some(p) = queue.pop_front() {
            for dst in self.reverse.get(&p).into_iter().flatten() {
                if seen.insert(dst.clone()) {
                    queue.push_back(dst.clone());
                }
            }
        }
        seen.remove(&key);
        Ok(seen)
    }
    /// Context navigation also follows declared questions and attempts.
    /// These links never participate in scientific support.
    pub fn context_neighbors(&self, key: &str) -> Pins {
        let Some(row) = self.rows.get(key) else {
            return Pins::new();
        };
        let mut pins: Pins = row
            .links
            .iter()
            .filter(|e| matches!(e.relation.as_str(), "related_to" | "goal"))
            .map(|e| e.target.clone())
            .collect();
        for src in self.reverse.get(key).into_iter().flatten() {
            let r = &self.rows[src];
            if matches!(r.kind.as_str(), "claim" | "attempt")
                && self.current.get(r.id.as_str()) == Some(src)
            {
                pins.insert(src.clone());
            }
        }
        pins
    }
    // Iterative DFS. An edge into the active path cannot justify a conclusion.
    pub fn closure(&self, key: &str) -> Closure {
        let (mut pins, mut gaps, mut stale, mut active) =
            (Pins::new(), Pins::new(), Pins::new(), Pins::new());
        let mut stack = vec![(key.to_owned(), false)];
        while let Some((k, exit)) = stack.pop() {
            if exit {
                active.remove(&k);
                continue;
            }
            if active.contains(&k) {
                gaps.insert(format!("cycle:{k}"));
                continue;
            }
            let Some(row) = self.rows.get(&k) else {
                gaps.insert(format!("missing:{k}"));
                continue;
            };
            if !pins.insert(k.clone()) {
                continue;
            }
            if self.current.get(row.id.as_str()) != Some(&k) {
                stale.insert(k.clone());
            }
            if self.corrupt.contains(&k) {
                gaps.insert(format!("artifact:{k}"));
            }
            if matches!(row.kind.as_str(), "question" | "conjecture")
                || row.meta["gaps"].as_array().is_some_and(|g| !g.is_empty())
            {
                gaps.insert(format!("open:{k}"));
            }
            active.insert(k.clone());
            stack.push((k, true));
            for link in
                row.links.iter().rev().filter(|l| {
                    hard(&l.relation) && !(row.kind == "attempt" && l.relation == "goal")
                })
            {
                stack.push((link.target.clone(), false));
            }
        }
        Closure { pins, gaps, stale }
    }
    pub fn explain(&self, id: &str, policy: &str) -> Result<Value> {
        let k = self.resolve(id)?;
        let c = self.closure(&k);
        let row = &self.rows[&k];
        let mut details =
            json!({"key":k,"record":row,"closure":c.pins,"stale":c.stale,"gaps":c.gaps});
        if row.kind == "claim" {
            let mut candidates = Vec::new();
            for edge in self.reverse.get(&k).into_iter().flatten() {
                let ev = &self.rows[edge];
                if ev.kind != "evidence"
                    || !ev.links.iter().any(|x| {
                        x.target == k && matches!(x.relation.as_str(), "supports" | "challenges")
                    })
                {
                    continue;
                }
                let trace = self.closure(edge);
                let status = if !trace.stale.is_empty() {
                    "stale"
                } else if !trace.gaps.is_empty() || ev.artifact.is_none() {
                    "incomplete"
                } else if trace
                    .pins
                    .iter()
                    .any(|p| p != &k && self.rows[p].kind == "claim")
                {
                    // A link to a second claim alone cannot establish that
                    // prerequisite. Do not infer support across claim chains.
                    "unresolved_prerequisite"
                } else if ev.meta["revoked"] == true {
                    "revoked"
                } else if ev.meta["kind"] == "formal_proof"
                    && ev.meta["outcome"] == "pass"
                    && !aligned(row, ev)?
                {
                    "alignment_required"
                } else if !row.meta["subject_revision"].is_string()
                    || ev.meta["subject_revision"] != row.meta["subject_revision"]
                {
                    "stale"
                } else if ev.meta["applicability"] != "applicable" {
                    "unknown"
                } else if !covers(&ev.meta["scope"], &row.meta["scope"]) {
                    "scope_unknown"
                } else if policy == "release" && ev.meta["outcome"] == "pass" {
                    "unverified_trust"
                } else {
                    "applicable"
                };
                candidates.push(json!({"id":edge,"kind":ev.meta["kind"],"outcome":ev.meta["outcome"],"applicability":status,"disputed":ev.meta["disputed"]==true}));
            }
            details["evidence"] = json!(candidates);
            details["decision"] = decide(&row.meta["requirement"], &candidates)?;
            details["policy"] = json!(policy);
            details["policy_digest"] = json!(digest(
                format!(
                    "ykn-local/2:{policy}:{}",
                    include_str!("recurrence.json").replace("\r\n", "\n")
                )
                .as_bytes()
            ));
        }
        Ok(details)
    }
}

// This local policy supports exact finite sets and integer enclosures.
// Unsupported dimensions are never interpreted as universal coverage.
fn covers(ev: &Value, request: &Value) -> bool {
    let (Some(a), Some(b)) = (ev.as_object(), request.as_object()) else {
        return false;
    };
    !b.is_empty()
        && a.len() == b.len()
        && b.iter().all(|(key, v)| {
            let Some(e) = a.get(key) else { return false };
            if e.as_object().map(|x| x.len()) != Some(1)
                || v.as_object().map(|x| x.len()) != Some(1)
            {
                return false;
            }
            let discrete = |x: &Value| x.is_i64() || x.is_string() || x.is_boolean();
            let interval = |x: &Value| -> Option<(i64, i64)> {
                let [lo, hi] = x["interval"].as_array()?.as_slice() else {
                    return None;
                };
                let p = (lo.as_i64()?, hi.as_i64()?);
                (p.0 <= p.1).then_some(p)
            };
            if let Some(want) = v["set"].as_array().or_else(|| v["points"].as_array()) {
                if want.is_empty() || !want.iter().all(discrete) {
                    return false;
                }
                if let Some(given) = e["set"].as_array().or_else(|| e["points"].as_array()) {
                    return given.iter().all(discrete) && want.iter().all(|w| given.contains(w));
                }
                if let Some((l, h)) = interval(e) {
                    return want
                        .iter()
                        .all(|x| x.as_i64().is_some_and(|i| l <= i && i <= h));
                }
                return e["any"] == true;
            }
            if let Some((u, w)) = interval(v) {
                return e["any"] == true || interval(e).is_some_and(|(l, h)| l <= u && w <= h);
            }
            e["any"] == true && v["any"] == true
        })
}

fn satisfies(req: &Value, passed: &Pins, depth: usize) -> Result<Pins> {
    if depth > 32 || req.as_object().map(|m| m.len()) != Some(1) {
        return invalid("one requirement form required");
    }
    if let Some(kind) = req["kind"].as_str().filter(|k| !k.is_empty()) {
        return Ok(if passed.contains(kind) {
            Pins::new()
        } else {
            Pins::from([kind.into()])
        });
    }
    for op in ["all_of", "any_of"] {
        if let Some(parts) = req[op].as_array().filter(|a| !a.is_empty()) {
            let mut unmet = Pins::new();
            let mut any = false;
            for part in parts {
                let miss = satisfies(part, passed, depth + 1)?;
                any |= miss.is_empty();
                unmet.extend(miss);
            }
            if op == "any_of" && any {
                unmet.clear();
            }
            return Ok(unmet);
        }
    }
    invalid("invalid or empty requirement")
}
pub fn decide(req: &Value, evidence: &[Value]) -> Result<Value> {
    let mut passed = Pins::new();
    let mut negative = false;
    let mut disputed = false;
    for item in evidence {
        if item["applicability"] != "applicable" {
            continue;
        }
        let Some(k) = item["kind"].as_str().filter(|s| !s.is_empty()) else {
            return invalid("evidence kind");
        };
        match item["outcome"].as_str() {
            Some("fail") => negative = true,
            Some("pass") => {
                passed.insert(k.to_string());
                disputed |= item["disputed"] == true;
            }
            Some("inconclusive" | "not_run") => {}
            _ => return invalid("evidence outcome"),
        }
    }
    let missing = satisfies(req, &passed, 0)?;
    let status = match (missing.is_empty(), negative, disputed) {
        (true, true, _) | (true, _, true) => "review_required",
        (false, true, _) => "contradicted",
        (true, _, _) => "supported",
        _ => "unsupported",
    };
    Ok(json!({"status":status,"missing":missing}))
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn incomplete_scope_is_not_universal() {
        let scope = json!({"n":{"interval":[2,4]}});
        assert!(covers(&scope, &json!({"n":{"points":[2,4]}})));
        assert!(!covers(&scope, &json!({"n":{"points":[1,4]}})));
        assert!(!covers(&scope, &json!({"n":{"set":[]}})));
        assert!(!covers(&scope, &json!({"n":{"interval":[4,2]}})));
        assert!(!covers(&scope, &json!({})));
        assert!(!covers(&json!({}), &json!({})));
        assert!(!covers(&scope, &json!({"n":{"any":true}})));
        assert!(!covers(&scope, &json!({"m":{"set":[2]}})));
    }

    #[test]
    fn nested_requirements_keep_counterevidence() -> Result<()> {
        let req = json!({"all_of":[{"kind":"a"},{"any_of":[{"kind":"b"},{"kind":"c"}]}]});
        let pass = |k: &str| json!({"kind":k,"outcome":"pass","applicability":"applicable"});
        assert_eq!(decide(&req, &[pass("a")])?["status"], "unsupported");
        assert_eq!(
            decide(&req, &[pass("a"), pass("c")])?["status"],
            "supported"
        );
        let fail = json!({"kind":"b","outcome":"fail","applicability":"applicable"});
        assert_eq!(
            decide(&req, &[pass("a"), pass("c"), fail])?["status"],
            "review_required"
        );
        Ok(())
    }
}
