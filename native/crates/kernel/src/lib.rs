#![forbid(unsafe_code)]
pub mod discovery;
pub mod scope;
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
    /// Explain one record. Under `release`, a passing applicable evidence is
    /// `applicable` only when its key is in `trusted`; any other passing
    /// evidence is `unverified_trust`. The kernel does not verify trust: the
    /// caller (the Python API, which holds the attestation key) decides which
    /// keys to pass. An empty set trusts nothing.
    pub fn explain(&self, id: &str, policy: &str, trusted: &BTreeSet<String>) -> Result<Value> {
        let k = self.resolve(id)?;
        let c = self.closure(&k);
        let row = &self.rows[&k];
        let mut details =
            json!({"key":k,"record":row,"closure":c.pins,"stale":c.stale,"gaps":c.gaps});
        if row.kind == "claim" {
            let mut candidates = Vec::new();
            // passes that count, by their place, with the scopes they state
            let mut places: Vec<(usize, &Value)> = Vec::new();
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
                } else if ev.meta["outcome"] == "fail" {
                    // One failing case in the target refutes the claim: where the
                    // record failed decides, not what it covers (ADR-0022).
                    match scope::refutes(&row.meta["scope"], &ev.meta["scope"]) {
                        Ok(scope::Coverage::True) => "applicable",
                        Ok(scope::Coverage::False) => "out_of_scope",
                        _ => "scope_unknown",
                    }
                } else if ev.meta["kind"] == "independent_numerical_test"
                    && scope::ranged(&ev.meta["scope"])
                {
                    // A test covers the values it ran, and which ones is not
                    // recorded: the pass shows none of the range (ADR-0033).
                    "untested_range"
                } else if policy == "release"
                    && ev.meta["kind"] == "independent_numerical_test"
                    && ev.meta["outcome"] == "pass"
                    && !states_sharing(&ev.meta["oracle"])
                {
                    // Nothing says what its oracle shares with the tested code, so
                    // the record does not show its independence (ADR-0023).
                    "undeclared_dependencies"
                } else if scope::names_no_case(
                    &ev.meta["kind"],
                    &ev.meta["scope"],
                    &row.meta["scope"],
                ) {
                    // Nobody said for which cases, neither claim nor record (ADR-0041).
                    "scope_unknown"
                } else {
                    // The reference applicability. A missing claim revision was
                    // already `stale` above (stricter than Python's `unknown`).
                    match scope::applicability(
                        &ev.meta["scope"],
                        &row.meta["scope"],
                        ev.meta["subject_revision"].as_str(),
                        row.meta["subject_revision"].as_str(),
                    ) {
                        Ok("applicable")
                            if policy == "release"
                                && ev.meta["outcome"] == "pass"
                                && !trusted.contains(edge) =>
                        {
                            "unverified_trust"
                        }
                        Ok("applicable") => "applicable",
                        Ok("out_of_scope") => "out_of_scope",
                        Ok("stale") => "stale",
                        // `unknown` coverage and a malformed scope never apply.
                        _ => "scope_unknown",
                    }
                };
                if ev.meta["outcome"] == "pass"
                    && matches!(status, "applicable" | "out_of_scope" | "scope_unknown")
                    && scope::validate_scope(&ev.meta["scope"]).is_ok()
                    && (policy != "release" || trusted.contains(edge))
                {
                    places.push((candidates.len(), &ev.meta["scope"]));
                }
                candidates.push(json!({"id":edge,"kind":ev.meta["kind"],"outcome":ev.meta["outcome"],"applicability":status,"disputed":ev.meta["disputed"]==true}));
            }
            let covering = covering_parts(&row.meta["scope"], &places, &mut candidates)?;
            details["evidence"] = json!(candidates);
            details["decision"] =
                decide_in_parts(&row.meta["requirement"], &candidates, &covering)?;
            details["policy"] = json!(policy);
            details["policy_digest"] = json!(digest(
                format!(
                    "ykn-local/5:{policy}:{}",
                    include_str!("recurrence.json").replace("\r\n", "\n")
                )
                .as_bytes()
            ));
        }
        Ok(details)
    }
}

/// Whether an oracle is named and says what it shares with the tested code; an empty list
/// states that it shares nothing.
fn states_sharing(oracle: &Value) -> bool {
    oracle["kind"].as_str().is_some_and(|kind| kind != "none")
        && oracle["shared_dependencies"].is_array()
}

/// The parts of a claim's target by the counted passes that cover each, as
/// places in `candidates`; a pass that holds some parts and not the whole target
/// is marked `partial` (ADR-0032). Empty when nothing has to be cut or the target
/// is too large.
fn covering_parts(
    target: &Value,
    places: &[(usize, &Value)],
    candidates: &mut [Value],
) -> Result<Vec<Vec<usize>>> {
    let stated = target.as_object().is_some_and(|t| !t.is_empty());
    if !stated || places.iter().all(|(i, _)| applicable(&candidates[*i])) {
        return Ok(Vec::new());
    }
    let scopes: Vec<&Value> = places.iter().map(|(_, scope)| *scope).collect();
    let Some(found) = scope::parts(target, &scopes)? else {
        return Ok(Vec::new());
    };
    let covering: Vec<Vec<usize>> = found
        .into_iter()
        .map(|by| by.into_iter().map(|i| places[i].0).collect())
        .collect();
    for place in covering.iter().flatten() {
        if !applicable(&candidates[*place]) {
            candidates[*place]["applicability"] = json!("partial");
        }
    }
    Ok(covering)
}

/// Deepest requirement nesting accepted; the root is level 1, as in
/// `ykn.evidence.support.MAX_DEPTH`.
pub const MAX_DEPTH: usize = 32;

fn validate_requirement(req: &Value, depth: usize) -> Result<()> {
    if depth > MAX_DEPTH {
        return invalid("requirements nest too deeply");
    }
    let Some(map) = req.as_object().filter(|m| m.len() == 1) else {
        return invalid("one requirement form required");
    };
    if let Some(kind) = map.get("kind") {
        return match kind.as_str() {
            Some(k) if !k.is_empty() => Ok(()),
            _ => invalid("requirement kind is a nonempty string"),
        };
    }
    for op in ["all_of", "any_of"] {
        if let Some(parts) = map.get(op) {
            let Some(parts) = parts.as_array().filter(|a| !a.is_empty()) else {
                return invalid("invalid or empty requirement");
            };
            for part in parts {
                validate_requirement(part, depth + 1)?;
            }
            return Ok(());
        }
    }
    invalid("unknown requirement form")
}

fn parts(req: &Value) -> &[Value] {
    req["all_of"]
        .as_array()
        .or_else(|| req["any_of"].as_array())
        .map(Vec::as_slice)
        .unwrap_or_default()
}

// The kinds of the unmet leaves (the `missing` field of the native API).
fn unmet(req: &Value, passed: &Pins) -> Pins {
    if let Some(kind) = req["kind"].as_str() {
        return if passed.contains(kind) {
            Pins::new()
        } else {
            Pins::from([kind.into()])
        };
    }
    let mut out = Pins::new();
    let mut met = false;
    for part in parts(req) {
        let miss = unmet(part, passed);
        met |= miss.is_empty();
        out.extend(miss);
    }
    if req.get("any_of").is_some() && met {
        out.clear();
    }
    out
}

fn applicable(item: &Value) -> bool {
    item["applicability"] == "applicable"
}

// A record whose place relative to the target is not known; `scope_unknown`
// is this kernel's name for scopes that cannot be compared.
fn placeless(item: &Value) -> bool {
    matches!(
        item["applicability"].as_str(),
        Some("unknown" | "scope_unknown")
    )
}

// Python's str() for the values a reason quotes. Floats and containers keep
// their JSON text, which differs from Python's repr.
fn py_str(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => "None".into(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        other => other.to_string(),
    }
}

// Python truthiness of an optional JSON value.
fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

// Port of `ykn.evidence.support._satisfied`: every branch is evaluated.
fn satisfied(req: &Value, evidence: &[Value]) -> Result<(bool, Vec<String>)> {
    if let Some(kind) = req["kind"].as_str() {
        let same: Vec<&Value> = evidence.iter().filter(|e| e["kind"] == kind).collect();
        if same.iter().any(|e| applicable(e) && e["outcome"] == "pass") {
            return Ok((true, Vec::new()));
        }
        if same.is_empty() {
            return Ok((false, vec![format!("{kind}: missing")]));
        }
        let mut states = BTreeSet::new();
        for e in same {
            let Some(outcome) = e.get("outcome") else {
                return invalid("evidence outcome missing");
            };
            states.insert(format!(
                "{}/{}",
                py_str(outcome),
                py_str(&e["applicability"])
            ));
        }
        let states: Vec<String> = states.into_iter().collect();
        return Ok((false, vec![format!("{kind}: {}", states.join(", "))]));
    }
    let mut all = true;
    let mut any = false;
    let mut missing = Vec::new();
    for part in parts(req) {
        let (ok, miss) = satisfied(part, evidence)?;
        all &= ok;
        any |= ok;
        missing.extend(miss);
    }
    let ok = if req.get("any_of").is_some() {
        any
    } else {
        all
    };
    if ok {
        missing.clear();
    }
    Ok((ok, missing))
}

const MAY_LIE: &str = "fail that may lie in the target";

// Port of `ykn.evidence.support.met_in_parts`: every part of the target has all
// the requirement asks for, from the passes that cover the part.
fn met_in_parts(req: &Value, evidence: &[Value], covering: &[Vec<usize>]) -> Result<bool> {
    for part in covering {
        let mut kinds = Pins::new();
        for place in part {
            let Some(item) = evidence.get(*place) else {
                return invalid("a part names no evidence record");
            };
            if item["outcome"] == "pass" {
                kinds.extend(item["kind"].as_str().map(String::from));
            }
        }
        if !unmet(req, &kinds).is_empty() {
            return Ok(false);
        }
    }
    Ok(!covering.is_empty())
}

/// Derive `support` as `ykn.evidence.support.claim_status` does.
///
/// Returns `status`, `reasons` (the descriptions of the reference, in its
/// order) and `missing` (the kinds of the unmet leaves, kept for the native
/// API). A record is an object with `kind` and `applicability`; an applicable
/// one also needs a nonempty string `kind` (stricter than the reference) and
/// an `outcome`. An outcome other than `pass` or `fail` counts as neither.
pub fn decide(req: &Value, evidence: &[Value]) -> Result<Value> {
    decide_in_parts(req, evidence, &[])
}

/// [`decide`] for a target cut into parts (ADR-0032): `covering` lists, for each
/// part, the places of the records that cover it. The parts are asked only when
/// no record of the whole target meets the requirement.
pub fn decide_in_parts(req: &Value, evidence: &[Value], covering: &[Vec<usize>]) -> Result<Value> {
    validate_requirement(req, 1)?;
    for item in evidence {
        let Some(map) = item.as_object() else {
            return invalid("evidence record is an object");
        };
        if !map.contains_key("kind") || !map.contains_key("applicability") {
            return invalid("evidence kind or applicability missing");
        }
        if applicable(item)
            && (item["kind"].as_str().is_none_or(str::is_empty) || !map.contains_key("outcome"))
        {
            return invalid("evidence kind or outcome");
        }
    }
    let (whole, mut missing) = satisfied(req, evidence)?;
    let joined = !whole && met_in_parts(req, evidence, covering)?;
    let ok = whole || joined;
    if joined {
        missing.clear();
    }
    let counts = |e: &Value| applicable(e) || (joined && e["applicability"] == "partial");
    let kinds = |outcome: &str, only_disputed: bool| -> Vec<String> {
        let mut out: Vec<String> = evidence
            .iter()
            .filter(|e| counts(e) && e["outcome"] == outcome)
            .filter(|e| !only_disputed || truthy(e.get("disputed")))
            .filter_map(|e| e["kind"].as_str().map(String::from))
            .collect();
        out.sort();
        out
    };
    let said = |kinds: Vec<String>, what: &str| -> Vec<String> {
        kinds.into_iter().map(|k| format!("{k}: {what}")).collect()
    };
    let refuted = kinds("fail", false);
    let disputed = kinds("pass", true);
    // A failure that may lie in the target never contradicts the claim, but
    // the claim is not supported until someone finds out where it failed.
    let mut possible: Vec<String> = evidence
        .iter()
        .filter(|e| placeless(e) && e["outcome"] == "fail")
        .map(|e| py_str(&e["kind"]))
        .collect();
    possible.sort();
    let (status, reasons) = if !refuted.is_empty() && ok {
        ("review_required", said(refuted, "applicable fail"))
    } else if !refuted.is_empty() {
        let mut reasons = said(refuted, "applicable fail");
        reasons.extend(missing);
        ("contradicted", reasons)
    } else if ok && !(possible.is_empty() && disputed.is_empty()) {
        let mut reasons = said(possible, MAY_LIE);
        reasons.extend(said(disputed, "disputed pass"));
        ("review_required", reasons)
    } else if ok {
        ("supported", Vec::new())
    } else {
        // an unmet leaf already lists its own fail/unknown records
        let listed: BTreeSet<String> = missing
            .iter()
            .filter_map(|line| line.split_once(": ").map(|(k, _)| k.to_string()))
            .collect();
        possible.retain(|k| !listed.contains(k));
        let mut reasons = said(possible, MAY_LIE);
        reasons.extend(missing);
        ("unsupported", reasons)
    };
    let passed: Pins = evidence
        .iter()
        .filter(|e| applicable(e) && e["outcome"] == "pass")
        .filter_map(|e| e["kind"].as_str().map(String::from))
        .collect();
    let left = if joined {
        Pins::new()
    } else {
        unmet(req, &passed)
    };
    Ok(json!({"status":status,"missing":left,"reasons":reasons}))
}
#[cfg(test)]
mod tests {
    use super::*;

    use scope::{contains, Coverage, ScopeError};

    fn cover(ev: Value, req: Value) -> Coverage {
        contains(&ev, &req).expect("well-formed scopes")
    }

    #[test]
    fn incomplete_scope_is_not_universal() {
        let scope = json!({"n":{"interval":[2,4]}});
        assert_eq!(
            cover(scope.clone(), json!({"n":{"points":[2,4]}})),
            Coverage::True
        );
        assert_eq!(
            cover(scope.clone(), json!({"n":{"points":[1,4]}})),
            Coverage::False
        );
        assert_eq!(cover(scope.clone(), json!({})), Coverage::Unknown);
        assert_eq!(
            cover(scope.clone(), json!({"n":{"any":true}})),
            Coverage::False
        );
        assert_eq!(
            cover(scope.clone(), json!({"m":{"set":[2]}})),
            Coverage::Unknown
        );
        assert!(contains(&scope, &json!({"n":{"set":[]}})).is_err());
        assert!(contains(&scope, &json!({"n":{"interval":[4,2]}})).is_err());
        // Only `True` is coverage.
        assert!(!Coverage::Unknown.covered() && !Coverage::False.covered());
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

    fn trust_graph() -> (BTreeMap<String, Record>, BTreeMap<String, String>) {
        let scope = json!({"n":{"set":[2]}});
        let sha = "sha256:".to_owned() + &"1".repeat(64);
        let claim = json!({"id":"c","rev":1,"kind":"claim","project":"default","text":"t",
            "locator":"l","meta":{"scope":scope,"subject_revision":sha,
            "requirement":{"kind":"code_test"}}});
        let ev = |id: &str, outcome: &str, relation: &str| {
            json!({"id":id,"rev":1,"kind":"evidence","project":"default","text":"t",
            "locator":"l","artifact":"sha256:".to_owned() + &"2".repeat(64),
            "links":[{"relation":relation,"target":"c@1"}],
            "meta":{"scope":scope,"subject_revision":sha,"outcome":outcome,
            "kind":"code_test","applicability":"applicable"}})
        };
        let mut rows = BTreeMap::new();
        for v in [
            claim,
            ev("p", "pass", "supports"),
            ev("q", "pass", "supports"),
        ] {
            let r: Record = serde_json::from_value(v).expect("record");
            rows.insert(r.key(), r);
        }
        let current = rows
            .values()
            .map(|r| (r.id.as_str().to_owned(), r.key()))
            .collect();
        (rows, current)
    }

    fn status(report: &Value, id: &str) -> String {
        report["evidence"]
            .as_array()
            .and_then(|a| a.iter().find(|e| e["id"] == id))
            .and_then(|e| e["applicability"].as_str())
            .expect("evidence listed")
            .to_owned()
    }

    #[test]
    fn trusted_keys_lift_unverified_trust_only_under_release() -> Result<()> {
        let (rows, current) = trust_graph();
        let corrupt = Pins::new();
        let g = Graph::new(&rows, &current, &corrupt);
        let none = Pins::new();
        let one = Pins::from(["p@1".to_owned()]);
        let r = g.explain("c", "release", &none)?;
        assert_eq!(status(&r, "p@1"), "unverified_trust");
        assert_eq!(r["decision"]["status"], "unsupported");
        let r = g.explain("c", "release", &one)?;
        assert_eq!(status(&r, "p@1"), "applicable");
        // A key that is not in the set stays untrusted.
        assert_eq!(status(&r, "q@1"), "unverified_trust");
        assert_eq!(r["decision"]["status"], "supported");
        // Development ignores the set.
        for t in [&none, &one] {
            let r = g.explain("c", "development", t)?;
            assert_eq!(status(&r, "p@1"), "applicable");
            assert_eq!(status(&r, "q@1"), "applicable");
        }
        Ok(())
    }

    #[test]
    fn trust_does_not_touch_failing_or_non_applicable_evidence() -> Result<()> {
        let (mut rows, current) = trust_graph();
        rows.get_mut("p@1").expect("p").meta["outcome"] = json!("fail");
        rows.get_mut("q@1").expect("q").meta["applicability"] = json!("unknown");
        let corrupt = Pins::new();
        let g = Graph::new(&rows, &current, &corrupt);
        let all = Pins::from(["p@1".to_owned(), "q@1".to_owned()]);
        let r = g.explain("c", "release", &all)?;
        assert_eq!(status(&r, "p@1"), "applicable");
        assert_eq!(r["evidence"][0]["outcome"], "fail");
        assert_eq!(status(&r, "q@1"), "unknown");
        Ok(())
    }

    // ADR-0022: before it, a failure at one point of an interval was
    // `out_of_scope` and the claim stayed `supported`.
    #[test]
    fn a_counterexample_inside_the_target_is_never_out_of_scope() -> Result<()> {
        let (mut rows, current) = trust_graph();
        let whole = json!({"n":{"interval":[0,9]}});
        rows.get_mut("c@1").expect("c").meta["scope"] = whole.clone();
        rows.get_mut("p@1").expect("p").meta["scope"] = whole;
        let q = rows.get_mut("q@1").expect("q");
        q.meta["outcome"] = json!("fail");
        let corrupt = Pins::new();
        for (scope, state, support) in [
            (json!({"n":{"points":[5]}}), "applicable", "review_required"),
            (json!({"n":{"points":[12]}}), "out_of_scope", "supported"),
            (
                json!({"n":{"points":[5,12]}}),
                "scope_unknown",
                "review_required",
            ),
            (json!({}), "scope_unknown", "review_required"),
        ] {
            rows.get_mut("q@1").expect("q").meta["scope"] = scope;
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "development", &Pins::new())?;
            assert_eq!(status(&r, "p@1"), "applicable");
            assert_eq!(status(&r, "q@1"), state);
            assert_eq!(r["decision"]["status"], support);
        }
        Ok(())
    }

    // ADR-0023: an independent test has to say what its oracle shares with the tested code.
    // Development counts it all the same, as the Python audit does with a warning.
    #[test]
    fn an_independent_test_without_a_declaration_is_not_counted_for_a_release() -> Result<()> {
        let (mut rows, current) = trust_graph();
        rows.remove("q@1");
        let kind = json!("independent_numerical_test");
        rows.get_mut("c@1").expect("c").meta["requirement"] = json!({"kind":kind});
        rows.get_mut("p@1").expect("p").meta["kind"] = kind;
        let corrupt = Pins::new();
        let trusted = Pins::from(["p@1".to_owned()]);
        for (oracle, states) in [
            (json!(null), false),
            (json!({"kind":"none"}), false),
            (json!({"kind":"none","shared_dependencies":[]}), false),
            (json!({"kind":"hand_derivation"}), false),
            (
                json!({"kind":"hand_derivation","shared_dependencies":null}),
                false,
            ),
            (
                json!({"kind":"hand_derivation","shared_dependencies":[]}),
                true,
            ),
            (
                json!({"kind":"independent_implementation","shared_dependencies":["lapack"]}),
                true,
            ),
        ] {
            let p = rows.get_mut("p@1").expect("p");
            p.meta["oracle"] = oracle;
            p.meta["outcome"] = json!("pass");
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "release", &trusted)?;
            let (state, support) = if states {
                ("applicable", "supported")
            } else {
                ("undeclared_dependencies", "unsupported")
            };
            assert_eq!(status(&r, "p@1"), state);
            assert_eq!(r["decision"]["status"], support);
            let r = g.explain("c", "development", &Pins::new())?;
            assert_eq!(status(&r, "p@1"), "applicable");
            // a failure counts whatever the record says about its oracle (ADR-0022)
            rows.get_mut("p@1").expect("p").meta["outcome"] = json!("fail");
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "release", &trusted)?;
            assert_eq!(r["decision"]["status"], "contradicted");
        }
        // the rule is about independent tests alone
        for (key, field) in [("c@1", "requirement"), ("p@1", "kind")] {
            let kind = json!("code_test");
            rows.get_mut(key).expect(key).meta[field] = if field == "kind" {
                kind
            } else {
                json!({"kind":kind})
            };
        }
        let p = rows.get_mut("p@1").expect("p");
        p.meta["oracle"] = json!({"kind":"none"});
        p.meta["outcome"] = json!("pass");
        let g = Graph::new(&rows, &current, &corrupt);
        let r = g.explain("c", "release", &trusted)?;
        assert_eq!(status(&r, "p@1"), "applicable");
        Ok(())
    }

    // ADR-0041: a claim that does not say for which cases it holds is not shown by a
    // test that does not say it either. A review is about the statement itself.
    #[test]
    fn a_test_does_not_show_a_claim_that_names_no_case() -> Result<()> {
        let (mut rows, current) = trust_graph();
        rows.remove("q@1");
        let one = json!({"n":{"points":[2]}});
        let corrupt = Pins::new();
        for (kind, target, ran, state, support) in [
            (
                "code_test",
                json!({}),
                json!({}),
                "scope_unknown",
                "unsupported",
            ),
            (
                "benchmark",
                json!({}),
                json!({}),
                "scope_unknown",
                "unsupported",
            ),
            (
                "code_test",
                json!({}),
                one.clone(),
                "scope_unknown",
                "unsupported",
            ),
            (
                "code_test",
                one.clone(),
                json!({}),
                "scope_unknown",
                "unsupported",
            ),
            ("code_test", one.clone(), one, "applicable", "supported"),
            (
                "source_text_review",
                json!({}),
                json!({}),
                "applicable",
                "supported",
            ),
        ] {
            let c = rows.get_mut("c@1").expect("c");
            c.meta["scope"] = target;
            c.meta["requirement"] = json!({"kind":kind});
            let p = rows.get_mut("p@1").expect("p");
            p.meta["scope"] = ran;
            p.meta["kind"] = json!(kind);
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "development", &Pins::new())?;
            assert_eq!(status(&r, "p@1"), state, "{kind}");
            assert_eq!(r["decision"]["status"], support, "{kind}");
        }
        // a failure refutes a claim that sets itself no limit, wherever it lies
        rows.get_mut("c@1").expect("c").meta["requirement"] = json!({"kind":"code_test"});
        let p = rows.get_mut("p@1").expect("p");
        p.meta["kind"] = json!("code_test");
        p.meta["outcome"] = json!("fail");
        let g = Graph::new(&rows, &current, &corrupt);
        let r = g.explain("c", "development", &Pins::new())?;
        assert_eq!(r["decision"]["status"], "contradicted");
        Ok(())
    }

    // ADR-0033: a test covers the values it ran, so a range in its scope shows
    // nothing; a failure somewhere in the range still counts.
    #[test]
    fn a_range_stated_by_an_independent_test_is_not_counted() -> Result<()> {
        let (mut rows, current) = trust_graph();
        rows.remove("q@1");
        rows.get_mut("c@1").expect("c").meta["requirement"] =
            json!({"kind":"independent_numerical_test"});
        rows.get_mut("c@1").expect("c").meta["scope"] = json!({"n":{"interval":[0, 9]}});
        let p = rows.get_mut("p@1").expect("p");
        p.meta["kind"] = json!("independent_numerical_test");
        p.meta["scope"] = json!({"n":{"interval":[0, 9]}});
        let corrupt = Pins::new();
        for (outcome, state, support) in [
            ("pass", "untested_range", "unsupported"),
            ("fail", "applicable", "contradicted"),
        ] {
            rows.get_mut("p@1").expect("p").meta["outcome"] = json!(outcome);
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "development", &Pins::new())?;
            assert_eq!(status(&r, "p@1"), state);
            assert_eq!(r["decision"]["status"], support);
        }
        Ok(())
    }

    // ADR-0032: two records that each hold one case of the target show the claim
    // together; under `release` both have to be trusted.
    #[test]
    fn records_of_the_parts_support_the_whole_together() -> Result<()> {
        let (mut rows, current) = trust_graph();
        let scope = |rows: &mut BTreeMap<String, Record>, key: &str, points: Value| {
            rows.get_mut(key).expect("a row").meta["scope"] = json!({"n":{"points":points}});
        };
        scope(&mut rows, "c@1", json!([1, 2]));
        scope(&mut rows, "p@1", json!([1]));
        scope(&mut rows, "q@1", json!([2]));
        let corrupt = Pins::new();
        let both = Pins::from(["p@1".to_owned(), "q@1".to_owned()]);
        {
            let g = Graph::new(&rows, &current, &corrupt);
            let r = g.explain("c", "development", &Pins::new())?;
            assert_eq!(status(&r, "p@1"), "partial");
            assert_eq!(status(&r, "q@1"), "partial");
            assert_eq!(r["decision"]["status"], "supported");
            assert_eq!(r["decision"]["missing"], json!([]));
            assert_eq!(
                g.explain("c", "release", &both)?["decision"]["status"],
                "supported"
            );
            let one = Pins::from(["p@1".to_owned()]);
            let r = g.explain("c", "release", &one)?;
            assert_eq!(status(&r, "p@1"), "partial");
            assert_eq!(status(&r, "q@1"), "out_of_scope");
            assert_eq!(r["decision"]["status"], "unsupported");
        }
        scope(&mut rows, "c@1", json!([1, 2, 3]));
        let g = Graph::new(&rows, &current, &corrupt);
        let r = g.explain("c", "development", &Pins::new())?;
        assert_eq!(r["decision"]["status"], "unsupported");
        assert_eq!(r["decision"]["reasons"], json!(["code_test: pass/partial"]));
        Ok(())
    }

    // The shared table in native/tests/parity (tests/parity.rs) is the full
    // comparison with src/ykn/evidence/scope.py; these are the short cases.

    #[test]
    fn set_and_points_cover_by_exact_membership() {
        let have = json!({"t":{"set":["a","b",3]}});
        assert_eq!(
            cover(have.clone(), json!({"t":{"points":["a"]}})),
            Coverage::True
        );
        assert_eq!(
            cover(have.clone(), json!({"t":{"set":["b",3.0]}})),
            Coverage::True
        );
        assert_eq!(
            cover(have.clone(), json!({"t":{"set":["a","c"]}})),
            Coverage::False
        );
        // A string never equals a number.
        assert_eq!(cover(have, json!({"t":{"set":["3"]}})), Coverage::False);
        let floats = json!({"t":{"set":[1.5]}});
        assert_eq!(cover(floats.clone(), floats), Coverage::True);
        // A boolean is not a number (Python's True == 1 is excluded).
        let flags = json!({"t":{"set":[true]}});
        assert!(contains(&flags, &flags).is_err());
    }

    #[test]
    fn interval_evidence_covers_points_and_enclosed_intervals() {
        let have = json!({"n":{"interval":[0,10]}});
        assert_eq!(
            cover(have.clone(), json!({"n":{"interval":[2,4]}})),
            Coverage::True
        );
        assert_eq!(
            cover(have.clone(), json!({"n":{"interval":[2,11]}})),
            Coverage::False
        );
        assert_eq!(
            cover(have.clone(), json!({"n":{"set":[0,5,10]}})),
            Coverage::True
        );
        assert_eq!(
            cover(have.clone(), json!({"n":{"set":[11]}})),
            Coverage::False
        );
        assert_eq!(
            cover(have.clone(), json!({"n":{"set":["5"]}})),
            Coverage::Unknown
        );
        assert_eq!(
            cover(have, json!({"n":{"interval":[0.5,1.5]}})),
            Coverage::True
        );
        // Tested points never cover a continuous interval, but a point does.
        let points = json!({"n":{"points":[2,3,6]}});
        assert_eq!(
            cover(points.clone(), json!({"n":{"interval":[2,6]}})),
            Coverage::False
        );
        assert_eq!(
            cover(points, json!({"n":{"interval":[3,3]}})),
            Coverage::True
        );
    }

    #[test]
    fn any_covers_everything_but_is_never_covered_by_less() {
        let all = json!({"n":{"any":true}});
        assert_eq!(cover(all.clone(), json!({"n":{"set":[1]}})), Coverage::True);
        assert_eq!(cover(all.clone(), json!({})), Coverage::True);
        assert_eq!(cover(all.clone(), all.clone()), Coverage::True);
        assert_eq!(cover(json!({"n":{"set":[1]}}), all), Coverage::False);
        assert_eq!(
            cover(json!({}), json!({"n":{"set":[1]}})),
            Coverage::Unknown
        );
    }

    #[test]
    fn malformed_constraints_are_errors() {
        let have = json!({"n":{"set":[1]}});
        for bad in [
            json!({"n":{"set":[1],"points":[1]}}),
            json!({"n":[1]}),
            json!([1]),
            json!({"n":{"set":[1,[2]]}}),
            json!({"n":{"interval":[1]}}),
            json!({"n":{"any":false}}),
            json!({"":{"any":true}}),
        ] {
            assert!(
                matches!(contains(&have, &bad), Err(ScopeError::Invalid(_))),
                "{bad}"
            );
            assert!(
                matches!(contains(&bad, &have), Err(ScopeError::Invalid(_))),
                "{bad}"
            );
        }
        let unit = json!({"q":{"quantity":{"interval":[0,1],"unit":"m s"}}});
        assert!(matches!(
            contains(&unit, &unit),
            Err(ScopeError::InvalidUnit(_))
        ));
    }

    #[test]
    fn versions_and_quantities_follow_the_reference() {
        let versions = json!({"v":{"version_range":["1.0","2.0"]}});
        assert_eq!(cover(versions.clone(), versions.clone()), Coverage::True);
        assert_eq!(
            cover(versions.clone(), json!({"v":{"set":["2"]}})),
            Coverage::False
        );
        assert_eq!(
            cover(versions, json!({"v":{"set":["1.5rc1"]}})),
            Coverage::Unknown
        );
        let metres = json!({"q":{"quantity":{"interval":[0,1],"unit":"m"}}});
        let km = json!({"q":{"quantity":{"interval":[0,1],"unit":"km"}}});
        assert_eq!(cover(metres.clone(), metres.clone()), Coverage::True);
        assert_eq!(cover(km, metres), Coverage::Unknown);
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
        assert_eq!(out["reasons"], json!(["a: missing"]));
        let out = decide(&req, &[passed("a")])?;
        assert_eq!(out["status"], "supported");
        assert_eq!(out["missing"], json!([]));
        let fail = json!({"kind":"b","outcome":"fail","applicability":"applicable"});
        assert_eq!(
            decide(&req, std::slice::from_ref(&fail))?["status"],
            "contradicted"
        );
        let out = decide(&req, &[passed("a"), fail])?;
        assert_eq!(out["status"], "review_required");
        // `missing` keeps the unmet kinds; `reasons` names the applicable fail.
        assert_eq!(out["missing"], json!([]));
        assert_eq!(out["reasons"], json!(["b: applicable fail"]));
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
        // An outcome other than pass or fail counts as neither, as in
        // support.py; it is reported, not rejected.
        for outcome in ["inconclusive", "not_run", "bogus"] {
            let item = json!({"kind":"a","outcome":outcome,"applicability":"applicable"});
            let out = decide(&req, &[item])?;
            assert_eq!(out["status"], "unsupported");
            assert_eq!(out["reasons"], json!([format!("a: {outcome}/applicable")]));
        }
        // Stricter than the reference: an applicable record names a kind.
        let nameless = json!({"kind":"","outcome":"pass","applicability":"applicable"});
        assert!(decide(&req, &[nameless]).is_err());
        let unlabelled = json!({"kind":"a","outcome":"pass"});
        assert!(decide(&req, &[unlabelled]).is_err());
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
    fn requirement_depth_limit_matches_python() {
        let nested = |wrappers: usize| {
            (0..wrappers).fold(json!({"kind":"a"}), |inner, _| json!({"all_of":[inner]}))
        };
        let item = [passed("a")];
        // The root is level 1 and MAX_DEPTH = 32 levels: 31 wrappers pass.
        assert!(decide(&nested(MAX_DEPTH - 1), &item).is_ok());
        assert!(decide(&nested(MAX_DEPTH), &item).is_err());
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
