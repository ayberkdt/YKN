//! The native kernel answers the shared parity tables exactly as the Python
//! reference does (ADR-0009). The tables hold the answers of
//! `src/ykn/evidence/scope.py` and `support.py`; `tests/unit/test_native_parity.py`
//! checks the same files against Python.
use serde_json::{json, Value};
use ykn_kernel::decide;
use ykn_kernel::scope::{applicability, contains, refutes, ScopeError};

const SCOPE: &str = include_str!("../../../tests/parity/scope_cases.json");
const DECISION: &str = include_str!("../../../tests/parity/decision_cases.json");

fn cases(text: &str) -> Vec<Value> {
    let doc: Value = serde_json::from_str(text).expect("parity table is JSON");
    doc["cases"].as_array().expect("cases").clone()
}

fn scope_answer(case: &Value) -> Value {
    let (ev, req) = (&case["evidence"], &case["request"]);
    let answer = match case["op"].as_str() {
        Some("contains") => contains(ev, req).map(|c| c.as_str()),
        // the request is the claim's target, the evidence the failing record
        Some("refutes") => refutes(req, ev).map(|c| c.as_str()),
        Some("applicability") => applicability(
            ev,
            req,
            case["evidence_revision"].as_str(),
            case["subject_revision"].as_str(),
        ),
        other => panic!("unknown op {other:?}"),
    };
    match answer {
        Ok(value) => json!({"expected": value}),
        Err(ScopeError::Invalid(_)) => json!({"raises": "ValueError"}),
        Err(ScopeError::InvalidUnit(_)) => json!({"raises": "InvalidUnit"}),
    }
}

fn recorded(case: &Value) -> Value {
    let keys: Vec<&str> = ["expected", "raises"]
        .into_iter()
        .filter(|k| case.get(*k).is_some())
        .collect();
    assert_eq!(keys.len(), 1, "{}", case["id"]);
    json!({ keys[0]: case[keys[0]] })
}

#[test]
fn scope_table_matches_the_reference() {
    let all = cases(SCOPE);
    assert!(all.len() >= 60);
    let failed: Vec<String> = all
        .iter()
        .filter_map(|case| {
            let (got, want) = (scope_answer(case), recorded(case));
            (got != want).then(|| format!("{}: got {got}, want {want}", case["id"]))
        })
        .collect();
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

#[test]
fn decision_table_matches_the_reference() {
    let all = cases(DECISION);
    assert!(all.len() >= 40);
    let failed: Vec<String> = all
        .iter()
        .filter_map(|case| {
            let evidence = case["evidence"].as_array().expect("evidence list");
            let got = match decide(&case["requirement"], evidence) {
                Ok(out) => {
                    json!({"expected": {"status": out["status"], "reasons": out["reasons"]}})
                }
                // The reference raises ValueError, KeyError or TypeError; the
                // native kernel has one error class for all three.
                Err(_) => json!({"raises": case["raises"]}),
            };
            let want = recorded(case);
            (got != want).then(|| format!("{}: got {got}, want {want}", case["id"]))
        })
        .collect();
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}
