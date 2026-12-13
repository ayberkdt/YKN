//! Deterministic, read-only hypotheses from versioned method contracts.
//! No similarity score or shared citation establishes scientific support.
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use ykn_domain::Record;

fn ports<'a>(r: &'a Record, side: &str) -> impl Iterator<Item = &'a Value> {
    r.meta["contract"][side].as_array().into_iter().flatten()
}
fn label(x: &Value) -> Option<&str> {
    x.as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 256)
}

fn dimensions(a: &Value, b: &Value) -> Option<BTreeSet<&'static str>> {
    let mut unknown = BTreeSet::new();
    for k in ["unit", "frame"] {
        match (label(&a[k]), label(&b[k])) {
            (Some(x), Some(y)) if x != y => return None,
            (Some(_), Some(_)) => {}
            _ => {
                unknown.insert(k);
            }
        }
    }
    match (a["shape"].as_array(), b["shape"].as_array()) {
        (Some(x), Some(y)) => {
            if x.len() != y.len() {
                return None;
            }
            for (i, j) in x.iter().zip(y) {
                match (i.as_u64(), j.as_u64()) {
                    (Some(l), Some(r)) if l != r => return None,
                    (Some(_), Some(_)) => {}
                    _ => {
                        unknown.insert("shape");
                    }
                }
            }
        }
        _ => {
            unknown.insert("shape");
        }
    }
    Some(unknown)
}

fn features(r: &Record) -> BTreeSet<String> {
    let mut keys = BTreeSet::new();
    for side in ["inputs", "outputs"] {
        for p in ports(r, side) {
            if let Some(s) = label(&p["semantic"]) {
                keys.insert(format!("port:{s}"));
            }
        }
    }
    keys
}

fn suggest(a: &Record, b: &Record, out: &mut Vec<Value>) {
    let ca = &a.meta["contract"];
    let cb = &b.meta["contract"];
    let mut matches = BTreeSet::new();
    let mut unknown = BTreeSet::new();
    'outputs: for output in ports(a, "outputs") {
        let Some(semantic) = label(&output["semantic"]) else {
            continue;
        };
        for input in ports(b, "inputs") {
            if label(&input["semantic"]) != Some(semantic) {
                continue;
            }
            let Some(unresolved) = dimensions(output, input) else {
                continue;
            };
            matches.insert((
                semantic,
                label(&output["name"]),
                label(&input["name"]),
                unresolved,
            ));
            if matches.len() > 64 {
                break 'outputs;
            }
        }
    }
    let emit = |kind: &str, basis: Value| {
        json!({
            "from":a.key(),"from_project":a.project,"to":b.key(),"to_project":b.project,
            "relation":kind,"basis":basis,"status":"review_required"
        })
    };
    if !matches.is_empty() {
        let partial = matches.len() > 64;
        let reasoning=matches.into_iter().take(64).map(|(semantic,output,input,unresolved)|
            json!({"semantic":semantic,"output":output,"input":input,"unknown":unresolved})).collect::<Vec<_>>();
        let mut item = emit("output_to_input", json!(reasoning));
        item["basis_truncated"] = json!(partial);
        out.push(item);
    }
    // Emit symmetric relations once, in the same order for either seed.
    if a.key() > b.key() {
        return;
    }
    let mut shared = BTreeSet::new();
    for left in ports(a, "outputs") {
        let Some(s) = label(&left["semantic"]) else {
            continue;
        };
        for right in ports(b, "outputs") {
            if label(&right["semantic"]) != Some(s) {
                continue;
            }
            if let Some(pending) = dimensions(left, right) {
                unknown.extend(pending);
                shared.insert(s);
            }
        }
    }
    if shared.is_empty() {
        return;
    }
    if let Some(op) = label(&ca["operation"]).filter(|s| Some(*s) == label(&cb["operation"])) {
        out.push(emit(
            "alternative_method",
            json!({"operation":op,"outputs":shared,"unknown":unknown}),
        ));
    } else {
        out.push(emit(
            "shared_quantity",
            json!({"outputs":shared,"unknown":unknown}),
        ));
    }
    let refs = |r: &Record| {
        ports(r, "citations")
            .filter_map(|c| {
                Some((
                    label(&c["reference_id"])?.to_string(),
                    label(&c["locator"])?.to_string(),
                ))
            })
            .collect::<BTreeSet<_>>()
    };
    let common = refs(a).intersection(&refs(b)).cloned().collect::<Vec<_>>();
    if !common.is_empty() {
        out.push(emit(
            "shared_basis",
            json!({"citations":common,"outputs":shared}),
        ));
    }
}

/// An inverted index avoids a Cartesian product of unrelated contracts.
/// Stop at a deterministic work bound and explicitly flag incomplete runs.
pub fn discover(rows: &[Record], project: &str, seed: Option<&str>, limit: usize) -> Value {
    let mut index = BTreeMap::<String, Vec<usize>>::new();
    let features: Vec<_> = rows.iter().map(features).collect();
    for (i, keys) in features.iter().enumerate() {
        for key in keys {
            index.entry(key.clone()).or_default().push(i);
        }
    }
    let mut out = Vec::new();
    let mut checked = 0;
    let mut truncated = false;
    'scan: for (i, a) in rows.iter().enumerate() {
        if a.project.as_str() != project || seed.is_some_and(|key| key != a.key()) {
            continue;
        }
        let candidates = features[i]
            .iter()
            .flat_map(|k| index[k].iter().copied())
            .collect::<BTreeSet<_>>();
        for j in candidates {
            let b = &rows[j];
            if i == j
                || (seed.is_none() && b.project.as_str() == project && j < i)
                || a.links.iter().any(|l| l.target == b.key())
                || b.links.iter().any(|l| l.target == a.key())
            {
                continue;
            }
            if checked >= 50_000 {
                truncated = true;
                break 'scan;
            }
            checked += 1;
            suggest(a, b, &mut out);
            suggest(b, a, &mut out);
            if out.len() > limit {
                truncated = true;
                break 'scan;
            }
        }
    }
    out.truncate(limit);
    json!({"items":out,"checked_pairs":checked,"methods":rows.len(),"truncated":truncated,
        "coverage":if truncated {"partial"} else {"declared_only"},"engine":"contract-relations/1"})
}
