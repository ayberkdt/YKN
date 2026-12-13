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

    // The tests below pin the CURRENT Rust behaviour. Where it differs from
    // src/ykn/evidence/scope.py or support.py, the test says so; the Python
    // side answers "true"/"false"/"unknown" and raises ValueError on malformed
    // input, the Rust side answers a plain bool and never raises.

    #[test]
    fn set_and_points_cover_by_exact_membership() {
        let have = json!({"t":{"set":["a","b",3]}});
        assert!(covers(&have, &json!({"t":{"points":["a"]}})));
        assert!(covers(&have, &json!({"t":{"set":["b",3]}})));
        assert!(!covers(&have, &json!({"t":{"set":["a","c"]}})));
        // A string never equals a number.
        assert!(!covers(&have, &json!({"t":{"set":["3"]}})));
        // Only integers, strings and booleans are discrete; floats are not covered.
        let floats = json!({"t":{"set":[1.5]}});
        assert!(!covers(&floats, &floats));
        // Python raises ValueError for a boolean member; Rust accepts it.
        let flags = json!({"t":{"set":[true]}});
        assert!(covers(&flags, &flags));
    }

    #[test]
    fn interval_evidence_covers_integer_points_and_enclosed_intervals() {
        let have = json!({"n":{"interval":[0,10]}});
        assert!(covers(&have, &json!({"n":{"interval":[2,4]}})));
        assert!(covers(&have, &json!({"n":{"interval":[0,10]}})));
        assert!(!covers(&have, &json!({"n":{"interval":[2,11]}})));
        assert!(covers(&have, &json!({"n":{"set":[0,5,10]}})));
        assert!(!covers(&have, &json!({"n":{"set":[11]}})));
        assert!(!covers(&have, &json!({"n":{"set":["5"]}})));
        // Python accepts float bounds; Rust reads integer bounds only.
        assert!(!covers(&have, &json!({"n":{"interval":[0.5,1.5]}})));
    }

    #[test]
    fn any_covers_everything_but_is_never_covered_by_less() {
        let all = json!({"n":{"any":true}});
        assert!(covers(&all, &json!({"n":{"set":[1]}})));
        assert!(covers(&all, &json!({"n":{"interval":[1,2]}})));
        assert!(covers(&all, &all));
        assert!(!covers(&json!({"n":{"set":[1]}}), &all));
        assert!(!covers(&json!({"n":{"interval":[1,2]}}), &all));
    }

    #[test]
    fn malformed_constraints_are_not_covered() {
        let have = json!({"n":{"set":[1]}});
        assert!(!covers(&have, &json!({"n":{"set":[1],"points":[1]}})));
        assert!(!covers(&json!({"n":{"set":[1],"points":[1]}}), &have));
        assert!(!covers(&have, &json!({"n":[1]})));
        assert!(!covers(&json!([1]), &json!({"n":{"set":[1]}})));
        assert!(!covers(&have, &json!({"n":{"set":[1,[2]]}})));
        assert!(!covers(&have, &json!({"n":{"interval":[1]}})));
    }

    #[test]
    fn covers_differs_from_python_scope_contains() {
        // Python: "true" (evidence 'any' covers a request that is silent).
        assert!(!covers(&json!({"n":{"any":true}}), &json!({})));
        // Python: "true" (two dimension sets need not be equal; a missing
        // request dimension is "unknown" and an extra one "false"). Rust
        // requires the same dimension names on both sides.
        let have = json!({"n":{"set":[1]},"m":{"set":[2]}});
        assert!(!covers(&have, &json!({"n":{"set":[1]}})));
        // Python: "true" (a degenerate interval [3, 3] is a point).
        assert!(!covers(
            &json!({"n":{"set":[3]}}),
            &json!({"n":{"interval":[3,3]}})
        ));
        // Python supports version_range and quantity constraints; Rust covers none.
        let versions = json!({"v":{"version_range":["1.0","2.0"]}});
        assert!(!covers(&versions, &versions));
        let quantity = json!({"q":{"quantity":{"interval":[0,1],"unit":"m"}}});
        assert!(!covers(&quantity, &quantity));
    }

    fn passed(kind: &str) -> Value {
        json!({"kind":kind,"outcome":"pass","applicability":"applicable"})
    }

    #[test]
    fn decide_derives_the_four_statuses() -> Result<()> {
        let req = json!({"kind":"a"});
        let out = decide(&req, &[])?;
        assert_eq!(out["status"], "unsupported");
        assert_eq!(out["missing"], json!(["a"]));
        let out = decide(&req, &[passed("a")])?;
        assert_eq!(out["status"], "supported");
        assert_eq!(out["missing"], json!([]));
        let fail = json!({"kind":"b","outcome":"fail","applicability":"applicable"});
        assert_eq!(
            decide(&req, std::slice::from_ref(&fail))?["status"],
            "contradicted"
        );
        assert_eq!(
            decide(&req, &[passed("a"), fail])?["status"],
            "review_required"
        );
        Ok(())
    }

    #[test]
    fn decide_counts_only_applicable_records() -> Result<()> {
        let req = json!({"kind":"a"});
        for applicability in ["stale", "out_of_scope", "unknown"] {
            let item = json!({"kind":"a","outcome":"pass","applicability":applicability});
            assert_eq!(decide(&req, &[item])?["status"], "unsupported");
            let item = json!({"kind":"a","outcome":"fail","applicability":applicability});
            assert_eq!(decide(&req, &[item])?["status"], "unsupported");
        }
        // Not applicable: even an invalid outcome is skipped before validation
        // (Python's claim_status reads the outcome of every record it keeps).
        let odd = json!({"kind":"a","outcome":"bogus","applicability":"stale"});
        assert_eq!(decide(&req, &[odd])?["status"], "unsupported");
        for outcome in ["inconclusive", "not_run"] {
            let item = json!({"kind":"a","outcome":outcome,"applicability":"applicable"});
            assert_eq!(decide(&req, &[item])?["status"], "unsupported");
        }
        let bogus = json!({"kind":"a","outcome":"bogus","applicability":"applicable"});
        assert!(decide(&req, &[bogus]).is_err());
        let nameless = json!({"kind":"","outcome":"pass","applicability":"applicable"});
        assert!(decide(&req, &[nameless]).is_err());
        Ok(())
    }

    #[test]
    fn a_disputed_pass_needs_review_only_when_it_completes_the_requirement() -> Result<()> {
        let mut disputed = passed("a");
        disputed["disputed"] = json!(true);
        assert_eq!(
            decide(&json!({"kind":"a"}), std::slice::from_ref(&disputed))?["status"],
            "review_required"
        );
        let both = json!({"all_of":[{"kind":"a"},{"kind":"b"}]});
        assert_eq!(decide(&both, &[disputed])?["status"], "unsupported");
        Ok(())
    }

    #[test]
    fn decide_rejects_malformed_requirements() {
        let item = [passed("a")];
        for req in [
            json!({}),
            json!({"kind":""}),
            json!({"kind":1}),
            json!({"kind":"a","all_of":[{"kind":"a"}]}),
            json!({"all_of":[]}),
            json!({"any_of":[]}),
            json!({"all_of":{"kind":"a"}}),
            json!({"none_of":[{"kind":"a"}]}),
            json!([{"kind":"a"}]),
        ] {
            assert!(decide(&req, &item).is_err(), "{req}");
        }
    }

    #[test]
    fn requirement_depth_limit_differs_from_python_by_one_level() {
        let nested = |wrappers: usize| {
            (0..wrappers).fold(json!({"kind":"a"}), |inner, _| json!({"all_of":[inner]}))
        };
        let item = [passed("a")];
        // Rust counts depth from 0 and rejects beyond 32, so 32 wrappers pass.
        // Python's validate_requirement counts from 1: 31 wrappers pass, 32 fail.
        assert!(decide(&nested(32), &item).is_ok());
        assert!(decide(&nested(33), &item).is_err());
    }

    fn record(id: &str, rev: u32, kind: &str, links: Value) -> Record {
        serde_json::from_value(json!({
            "id":id,"rev":rev,"kind":kind,"project":"p","text":"t","locator":"l","links":links
        }))
        .unwrap()
    }
    fn rows(list: Vec<Record>) -> BTreeMap<String, Record> {
        list.into_iter().map(|r| (r.key(), r)).collect()
    }
    fn current(pairs: &[(&str, &str)]) -> BTreeMap<String, String> {
        pairs
            .iter()
            .map(|(id, key)| (id.to_string(), key.to_string()))
            .collect()
    }
    fn set(items: &[&str]) -> BTreeSet<String> {
        items.iter().map(|s| s.to_string()).collect()
    }
    fn link(relation: &str, target: &str) -> Value {
        json!({"relation":relation,"target":target})
    }

    #[test]
    fn closure_marks_superseded_revisions_as_stale() {
        let rows = rows(vec![
            record("c", 1, "claim", json!([link("uses", "e@1")])),
            record("e", 1, "evidence", json!([])),
            record("e", 2, "evidence", json!([])),
        ]);
        let current = current(&[("c", "c@1"), ("e", "e@2")]);
        let corrupt = BTreeSet::new();
        let closure = Graph::new(&rows, &current, &corrupt).closure("c@1");
        assert_eq!(closure.pins, set(&["c@1", "e@1"]));
        assert_eq!(closure.stale, set(&["e@1"]));
        assert!(closure.gaps.is_empty());
    }

    #[test]
    fn closure_reports_missing_cyclic_open_and_corrupt_records() {
        let rows = rows(vec![
            record(
                "a",
                1,
                "claim",
                json!([link("uses", "b@1"), link("uses", "zz@1")]),
            ),
            record("b", 1, "source", json!([link("uses", "a@1")])),
            record("q", 1, "question", json!([])),
            record("k", 1, "conjecture", json!([])),
            record("x", 1, "source", json!([])),
            record(
                "t",
                1,
                "claim",
                json!([link("uses", "q@1"), link("uses", "x@1")]),
            ),
        ]);
        let current = current(&[("a", "a@1"), ("b", "b@1"), ("q", "q@1"), ("k", "k@1")]);
        let corrupt = set(&["x@1"]);
        let graph = Graph::new(&rows, &current, &corrupt);
        assert_eq!(
            graph.closure("a@1").gaps,
            set(&["cycle:a@1", "missing:zz@1"])
        );
        assert_eq!(graph.closure("k@1").gaps, set(&["open:k@1"]));
        let t = graph.closure("t@1");
        assert_eq!(t.gaps, set(&["open:q@1", "artifact:x@1"]));
        // x@1 and t@1 are not in `current`, so they are also stale.
        assert_eq!(t.stale, set(&["t@1", "x@1"]));
    }

    #[test]
    fn closure_ignores_soft_links_and_an_attempts_goal() {
        let rows = rows(vec![
            record(
                "a",
                1,
                "attempt",
                json!([
                    link("goal", "q@1"),
                    link("uses", "e@1"),
                    link("related_to", "r@1")
                ]),
            ),
            record(
                "c",
                1,
                "claim",
                json!([link("candidate_for", "q@1"), link("goal", "q@1")]),
            ),
            record("q", 1, "question", json!([])),
            record("e", 1, "evidence", json!([])),
            record("r", 1, "source", json!([])),
        ]);
        let current = current(&[("a", "a@1"), ("c", "c@1"), ("q", "q@1"), ("e", "e@1")]);
        let corrupt = BTreeSet::new();
        let graph = Graph::new(&rows, &current, &corrupt);
        let attempt = graph.closure("a@1");
        assert_eq!(attempt.pins, set(&["a@1", "e@1"]));
        assert!(attempt.gaps.is_empty());
        // For a claim, `goal` is a hard link; `candidate_for` is not.
        assert_eq!(graph.closure("c@1").pins, set(&["c@1", "q@1"]));
    }

    #[test]
    fn impact_follows_hard_links_backwards_and_terminates_on_cycles() -> Result<()> {
        let rows = rows(vec![
            record("e", 1, "evidence", json!([link("uses", "d@1")])),
            record(
                "c",
                1,
                "claim",
                json!([link("uses", "e@1"), link("related_to", "z@1")]),
            ),
            record("d", 1, "source", json!([link("uses", "c@1")])),
            record("z", 1, "source", json!([])),
        ]);
        let current = current(&[("c", "c@1"), ("d", "d@1"), ("e", "e@1"), ("z", "z@1")]);
        let corrupt = BTreeSet::new();
        let graph = Graph::new(&rows, &current, &corrupt);
        // c -> e -> d -> c is a cycle; the changed record itself is excluded.
        assert_eq!(graph.impact("e@1")?, set(&["c@1", "d@1"]));
        // A soft link does not propagate impact.
        assert!(graph.impact("z@1")?.is_empty());
        // An id resolves to its current revision; an unknown record is an error.
        assert_eq!(graph.resolve("c")?, "c@1");
        assert!(graph.impact("nope@1").is_err());
        Ok(())
    }
}
