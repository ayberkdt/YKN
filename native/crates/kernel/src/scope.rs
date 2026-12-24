//! Conservative scope containment, ported from `src/ykn/_core/scope.py`.
//!
//! The Python module is the reference (ADR-0009); `native/tests/parity`
//! holds the cases both implementations are tested against. A scope maps a
//! dimension name to one constraint: `any`, `set`, `interval`, `points`,
//! `version_range` or `quantity` (provenance/04_evidence.md, "Kapsam cebiri").
//! The answer is three-valued and malformed input is an error, never a wider
//! answer. A decimal string such as `"0.1"` is a number in `points` and at the
//! end of a range, and text in a `set` (ADR-0042).
use serde_json::{json, Map, Value};
use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

/// Whether the evidence scope covers every case the request asks about.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Coverage {
    True,
    False,
    Unknown,
}

impl Coverage {
    pub fn as_str(self) -> &'static str {
        match self {
            Coverage::True => "true",
            Coverage::False => "false",
            Coverage::Unknown => "unknown",
        }
    }
    /// Only `True` is coverage; `Unknown` never is.
    pub fn covered(self) -> bool {
        self == Coverage::True
    }
}

/// A malformed scope. `InvalidUnit` is the diagnostic `SE4008` of the reference.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ScopeError {
    Invalid(String),
    InvalidUnit(String),
}

impl fmt::Display for ScopeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ScopeError::Invalid(why) => write!(f, "invalid scope: {why}"),
            ScopeError::InvalidUnit(unit) => write!(f, "invalid unit {unit}"),
        }
    }
}

impl std::error::Error for ScopeError {}

impl From<ScopeError> for ykn_domain::Error {
    fn from(e: ScopeError) -> Self {
        ykn_domain::Error::Invalid(e.to_string())
    }
}

type Answer<T> = Result<T, ScopeError>;

fn bad<T>(why: &str) -> Answer<T> {
    Err(ScopeError::Invalid(why.into()))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Kind {
    Any,
    Set,
    Interval,
    Points,
    VersionRange,
    Quantity,
}

const KINDS: [(&str, Kind); 6] = [
    ("any", Kind::Any),
    ("set", Kind::Set),
    ("interval", Kind::Interval),
    ("points", Kind::Points),
    ("version_range", Kind::VersionRange),
    ("quantity", Kind::Quantity),
];
const MAX_UNIT: usize = 40;

/// A finite number, compared exactly. A float is the number it is written as,
/// by the shortest digits that give it back (`0.1` is one tenth), as in the
/// reference. JSON booleans are not numbers here (Python's `True == 1` is
/// excluded by the reference).
#[derive(Clone, Debug, PartialEq, Eq)]
enum Num {
    Int(i128),
    /// `0.d1d2… × 10^power`, the digits without a zero at either end. Every
    /// number that is no integer of at most 38 digits, and only those.
    Decimal {
        negative: bool,
        power: i32,
        digits: Vec<u8>,
    },
}

/// The number that a JSON number or a decimal string (`DECIMAL_PATTERN` of the
/// reference: a point or an exponent, no sign but a minus) writes.
fn num(v: &Value) -> Option<Num> {
    match v {
        Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                Some(Num::Int(i.into()))
            } else if let Some(u) = n.as_u64() {
                Some(Num::Int(u.into()))
            } else {
                n.as_f64()
                    .filter(|f| f.is_finite())
                    .and_then(|f| decimal(&format!("{f:e}")))
            }
        }
        Value::String(text) => decimal(text),
        _ => None,
    }
}

fn decimal(text: &str) -> Option<Num> {
    let (negative, body) = match text.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, text),
    };
    let (mantissa, exponent) = match body.split_once('e') {
        Some((mantissa, exponent)) => (mantissa, Some(exponent)),
        None => (body, None),
    };
    let (whole, fraction) = match mantissa.split_once('.') {
        Some((whole, fraction)) => (whole, Some(fraction)),
        None => (mantissa, None),
    };
    let digits = |part: &str, most: usize| {
        (1..=most).contains(&part.len()) && part.bytes().all(|b| b.is_ascii_digit())
    };
    let power = match exponent {
        None if fraction.is_none() => return None, // digits alone are text
        None => 0,
        Some(e) if digits(e.strip_prefix('-').unwrap_or(e), 3) => e.parse::<i32>().ok()?,
        Some(_) => return None,
    };
    let leading_zero = whole.len() > 1 && whole.starts_with('0');
    if !digits(whole, 20) || leading_zero || fraction.is_some_and(|f| !digits(f, 40)) {
        return None;
    }
    let written = whole.to_owned() + fraction.unwrap_or_default();
    let kept = written.trim_start_matches('0');
    let shift = i32::try_from(written.len() - kept.len()).ok()?;
    let power = i32::try_from(whole.len()).ok()? - shift + power;
    let kept = kept.trim_end_matches('0');
    if kept.is_empty() {
        return Some(Num::Int(0));
    }
    let zeros = usize::try_from(power)
        .ok()
        .and_then(|p| p.checked_sub(kept.len()));
    if let Some(zeros) = zeros.filter(|_| power <= 38) {
        let found: i128 = (kept.to_owned() + &"0".repeat(zeros)).parse().ok()?;
        return Some(Num::Int(if negative { -found } else { found }));
    }
    Some(Num::Decimal {
        negative,
        power,
        digits: kept.bytes().collect(),
    })
}

impl Num {
    /// The sign, the power of ten and the digits, as [`Num::Decimal`] has them.
    fn parts(&self) -> (i8, i32, Vec<u8>) {
        match self {
            Num::Int(0) => (0, 0, Vec::new()),
            Num::Int(i) => {
                let text = i.unsigned_abs().to_string();
                // an i128 has at most 39 digits
                let power = i32::try_from(text.len()).unwrap_or(i32::MAX);
                let digits = text.trim_end_matches('0').bytes().collect();
                (if *i < 0 { -1 } else { 1 }, power, digits)
            }
            Num::Decimal {
                negative,
                power,
                digits,
            } => (if *negative { -1 } else { 1 }, *power, digits.clone()),
        }
    }
}

fn cmp(a: &Num, b: &Num) -> Ordering {
    if let (Num::Int(x), Num::Int(y)) = (a, b) {
        return x.cmp(y);
    }
    let ((sign, power, digits), (other_sign, other_power, others)) = (a.parts(), b.parts());
    let size = power.cmp(&other_power).then_with(|| digits.cmp(&others));
    sign.cmp(&other_sign)
        .then(if sign < 0 { size.reverse() } else { size })
}

fn le(a: &Num, b: &Num) -> bool {
    cmp(a, b) != Ordering::Greater
}

fn interval(v: &Value, what: &str) -> Answer<(Num, Num)> {
    let pair = match v.as_array().map(Vec::as_slice) {
        Some([lo, hi]) => num(lo).zip(num(hi)),
        _ => None,
    };
    let Some((lo, hi)) = pair else {
        return bad(&format!("{what} is a pair of finite numbers"));
    };
    if !le(&lo, &hi) {
        return bad(&format!("{what} bounds are ordered"));
    }
    Ok((lo, hi))
}

/// The comparable form of a release version `N(.N)*` (at most ten parts of
/// one to nine decimal digits), trailing zeros removed; `None` otherwise.
pub fn parse_version(v: &Value) -> Option<Vec<u64>> {
    let text = v.as_str()?;
    let mut parts = Vec::new();
    for part in text.split('.') {
        if part.is_empty() || part.len() > 9 || !part.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        parts.push(part.parse().ok()?);
    }
    if parts.len() > 10 {
        return None;
    }
    while parts.len() > 1 && parts.last() == Some(&0) {
        parts.pop();
    }
    Some(parts)
}

// Symbols of 1–12 ASCII letters with an optional exponent `^?-?[0-9]{1,2}`,
// at most eight of them joined by `.`, `*` or `/`; or the unit `1`.
fn unit_ok(unit: &str) -> bool {
    if unit == "1" {
        return true;
    }
    let b = unit.as_bytes();
    let mut i = 0;
    let mut terms = 0;
    loop {
        let start = i;
        while i < b.len() && b[i].is_ascii_alphabetic() {
            i += 1;
        }
        if !(1..=12).contains(&(i - start)) {
            return false;
        }
        if i < b.len() && matches!(b[i], b'^' | b'-' | b'0'..=b'9') {
            if b[i] == b'^' {
                i += 1;
            }
            if i < b.len() && b[i] == b'-' {
                i += 1;
            }
            let digits = i;
            while i < b.len() && b[i].is_ascii_digit() {
                i += 1;
            }
            if !(1..=2).contains(&(i - digits)) {
                return false;
            }
        }
        terms += 1;
        if i == b.len() {
            return terms <= 8;
        }
        if !matches!(b[i], b'.' | b'*' | b'/') {
            return false;
        }
        i += 1;
    }
}

fn scalar(v: &Value) -> bool {
    v.is_string() || num(v).is_some()
}

fn constraint_kind(c: &Value) -> Answer<Kind> {
    let Some(map) = c.as_object() else {
        return bad("a constraint is a mapping");
    };
    let found = if map.len() == 1 {
        KINDS.iter().find(|(name, _)| map.contains_key(*name))
    } else {
        None
    };
    let Some(&(name, kind)) = found else {
        return bad("a constraint has exactly one kind");
    };
    let value = &map[name];
    match kind {
        Kind::Any => {
            if value != &Value::Bool(true) {
                return bad("'any' admits only the value true; omit the dimension otherwise");
            }
        }
        Kind::Interval => {
            interval(value, "an interval")?;
        }
        Kind::VersionRange => {
            let Some([low, high]) = value.as_array().map(Vec::as_slice) else {
                return bad("a version_range is a pair [lowest, above] of versions");
            };
            let Some(lo) = parse_version(low) else {
                return bad("version_range lower bound is not a release version");
            };
            if !high.is_null() {
                let Some(hi) = parse_version(high) else {
                    return bad("version_range upper bound is not a release version");
                };
                if lo >= hi {
                    return bad("version_range is empty: the lower bound is not below the upper");
                }
            }
        }
        Kind::Quantity => {
            let Some(q) = value.as_object() else {
                return bad("a quantity is {'interval': [lo, hi], 'unit': unit}");
            };
            if q.len() != 2 || !q.contains_key("interval") || !q.contains_key("unit") {
                return bad("a quantity is {'interval': [lo, hi], 'unit': unit}");
            }
            interval(&q["interval"], "a quantity interval")?;
            let unit = &q["unit"];
            let valid = unit
                .as_str()
                .is_some_and(|u| u.chars().count() <= MAX_UNIT && unit_ok(u));
            if !valid {
                return Err(ScopeError::InvalidUnit(unit.to_string()));
            }
        }
        Kind::Set | Kind::Points => match value.as_array() {
            Some(items) if !items.is_empty() => {
                if !items.iter().all(scalar) {
                    return bad(&format!("'{name}' holds strings and finite numbers only"));
                }
            }
            _ => return bad(&format!("'{name}' is a nonempty list of values")),
        },
    }
    Ok(kind)
}

fn validate(scope: &Value) -> Answer<&Map<String, Value>> {
    let Some(map) = scope.as_object() else {
        return bad("a scope is a mapping from dimension names to constraints");
    };
    for (name, constraint) in map {
        if name.is_empty() {
            return bad("a dimension name is a nonempty string");
        }
        constraint_kind(constraint)?;
    }
    Ok(map)
}

/// Raise unless `scope` maps nonempty names to well-formed constraints.
pub fn validate_scope(scope: &Value) -> Result<(), ScopeError> {
    validate(scope).map(|_| ())
}

/// What a value of a `set` or of `points` is compared by (`value_key` of the
/// reference). Numbers compare by value (1 == 1.0), and text never equals a
/// number: `"1"` is not 1. A string of a `set` is text whatever it reads like.
#[derive(Debug, PartialEq, Eq)]
enum Key {
    Number(Num),
    Text(String),
}

fn key(v: &Value, kind: Kind) -> Option<Key> {
    match v.as_str() {
        Some(text) if kind == Kind::Set => Some(Key::Text(text.to_owned())),
        text => num(v)
            .map(Key::Number)
            .or_else(|| text.map(|t| Key::Text(t.to_owned()))),
    }
}

fn keys(c: &Value, kind: Kind) -> Vec<Key> {
    listed(c, kind)
        .iter()
        .filter_map(|v| key(v, kind))
        .collect()
}

/// The numbers that the texts among `keys` write. A set holds them as text, so
/// they show no case; a failure must not be missed for that.
fn read(keys: &[Key]) -> Vec<Key> {
    keys.iter()
        .filter_map(|k| match k {
            Key::Text(text) => decimal(text).map(Key::Number),
            Key::Number(_) => None,
        })
        .collect()
}

fn in_versions(value: &Value, low: &Value, high: &Value) -> Option<bool> {
    let version = parse_version(value)?;
    let lo = parse_version(low)?;
    if version < lo {
        return Some(false);
    }
    Some(match parse_version(high) {
        None => true,
        Some(hi) => version < hi,
    })
}

fn array(c: &Value, key: &str) -> Vec<Value> {
    c[key].as_array().cloned().unwrap_or_default()
}

fn pair(c: &Value) -> (Num, Num) {
    // Only called on validated intervals.
    let p = c.as_array().map(Vec::as_slice).unwrap_or_default();
    match p {
        [lo, hi] => (
            num(lo).unwrap_or(Num::Int(0)),
            num(hi).unwrap_or(Num::Int(0)),
        ),
        _ => (Num::Int(0), Num::Int(0)),
    }
}

fn within(outer: &(Num, Num), inner: &(Num, Num)) -> Coverage {
    if le(&outer.0, &inner.0) && le(&inner.1, &outer.1) {
        Coverage::True
    } else {
        Coverage::False
    }
}

fn dimension(ev: Option<&Value>, req: Option<&Value>) -> Answer<Coverage> {
    use Coverage::{False, True, Unknown};
    let ev_kind = ev.map(constraint_kind).transpose()?;
    let req_kind = req.map(constraint_kind).transpose()?;
    let (Some(ev), Some(ev_kind)) = (ev, ev_kind) else {
        return Ok(Unknown); // the evidence is silent on this dimension
    };
    if ev_kind == Kind::Any {
        return Ok(True);
    }
    let (Some(req), Some(req_kind)) = (req, req_kind) else {
        return Ok(Unknown); // the request did not restrict what the evidence restricts
    };
    if req_kind == Kind::Any {
        return Ok(False);
    }
    if ev_kind == Kind::Quantity || req_kind == Kind::Quantity {
        if ev_kind != req_kind || ev["quantity"]["unit"] != req["quantity"]["unit"] {
            return Ok(Unknown); // different domains; no unit conversion is attempted
        }
        return Ok(within(
            &pair(&ev["quantity"]["interval"]),
            &pair(&req["quantity"]["interval"]),
        ));
    }
    if req_kind == Kind::VersionRange {
        return Ok(match ev_kind {
            Kind::VersionRange => {
                let [a, b] = [&ev["version_range"][0], &ev["version_range"][1]];
                let [lo, hi] = [&req["version_range"][0], &req["version_range"][1]];
                let low_ok = parse_version(a) <= parse_version(lo);
                let high_ok =
                    b.is_null() || (!hi.is_null() && parse_version(hi) <= parse_version(b));
                if low_ok && high_ok {
                    True
                } else {
                    False
                }
            }
            Kind::Interval => Unknown, // numbers and versions are different domains
            _ => False,                // discrete evidence never covers a range of versions
        });
    }
    if req_kind == Kind::Interval {
        let (lo, hi) = pair(&req["interval"]);
        return Ok(match ev_kind {
            Kind::Interval => within(&pair(&ev["interval"]), &(lo, hi)),
            Kind::VersionRange => Unknown,
            _ if lo == hi => hit(keys(ev, ev_kind).contains(&Key::Number(lo))),
            _ => False, // discrete evidence never covers a continuous interval
        });
    }
    let wanted = listed(req, req_kind);
    Ok(match ev_kind {
        Kind::Interval => {
            let (a, b) = pair(&ev["interval"]);
            let mut inside = true;
            for k in keys(req, req_kind) {
                let Key::Number(v) = k else {
                    return Ok(Unknown); // text against numbers
                };
                inside &= le(&a, &v) && le(&v, &b);
            }
            hit(inside)
        }
        Kind::VersionRange => {
            let (low, high) = (&ev["version_range"][0], &ev["version_range"][1]);
            let answers: Vec<Option<bool>> =
                wanted.iter().map(|v| in_versions(v, low, high)).collect();
            if answers.contains(&Some(false)) {
                False
            } else if answers.iter().all(|a| *a == Some(true)) {
                True
            } else {
                Unknown
            }
        }
        _ => {
            let given = keys(ev, ev_kind);
            hit(keys(req, req_kind).iter().all(|k| given.contains(k)))
        }
    })
}

/// `True` if the evidence scope covers the request on every dimension,
/// `False` if it fails on one, `Unknown` otherwise. A dimension the evidence
/// does not mention is `Unknown`: silence is not coverage.
pub fn contains(evidence: &Value, request: &Value) -> Result<Coverage, ScopeError> {
    let ev = validate(evidence)?;
    let req = validate(request)?;
    let names: BTreeSet<&String> = ev.keys().chain(req.keys()).collect();
    let mut all_true = true;
    for name in names {
        match dimension(ev.get(name), req.get(name))? {
            Coverage::False => return Ok(Coverage::False),
            Coverage::Unknown => all_true = false,
            Coverage::True => {}
        }
    }
    Ok(if all_true {
        Coverage::True
    } else {
        Coverage::Unknown
    })
}

/// Most cells one target is cut into, and most cell visits, before [`parts`]
/// gives up (`ykn.evidence.regions`).
const MAX_CELLS: usize = 65_536;
const MAX_WORK: usize = 2_000_000;

// The pieces of one target dimension, each as a request for that dimension.
// Every bound and listed number of the records is a breakpoint, so a record
// covers a piece whole or not at all; the open interval between two breakpoints
// is asked as the closed one, which a record covers exactly when it covers the
// open one, because only a range can cover either.
fn pieces(target: &Value, records: &[Option<&Value>]) -> Answer<Vec<Value>> {
    let kind = constraint_kind(target)?;
    let same_unit = |r: &Value| r["quantity"]["unit"] == target["quantity"]["unit"];
    let wrap = |lo: &Value, hi: &Value| match kind {
        Kind::Quantity => {
            json!({"quantity":{"interval":[lo, hi],"unit":target["quantity"]["unit"]}})
        }
        _ => json!({"interval":[lo, hi]}),
    };
    let ends = match kind {
        Kind::Any => return Ok(vec![target.clone()]),
        Kind::Set | Kind::Points => {
            let name = if kind == Kind::Set { "set" } else { "points" };
            let mut seen: Vec<Option<Key>> = Vec::new();
            let mut out = Vec::new();
            for v in listed(target, kind) {
                let own = key(&v, kind);
                if !seen.contains(&own) {
                    seen.push(own);
                    out.push(json!({ name: [v] }));
                }
            }
            return Ok(out);
        }
        Kind::VersionRange => {
            let (low, high) = (&target["version_range"][0], &target["version_range"][1]);
            let (first, last) = (parse_version(low), parse_version(high));
            let mut cuts: BTreeMap<Vec<u64>, Value> = BTreeMap::new();
            for record in records.iter().flatten() {
                if constraint_kind(record)? != Kind::VersionRange {
                    continue;
                }
                for bound in array(record, "version_range") {
                    let Some(v) = parse_version(&bound) else {
                        continue; // no upper end
                    };
                    let below = high.is_null() || Some(&v) < last.as_ref();
                    if Some(&v) > first.as_ref() && below {
                        cuts.insert(v, bound);
                    }
                }
            }
            let mut bounds = vec![low.clone()];
            bounds.extend(cuts.into_values());
            bounds.push(high.clone());
            return Ok(bounds
                .windows(2)
                .map(|w| json!({"version_range":[w[0], w[1]]}))
                .collect());
        }
        Kind::Quantity => array(&target["quantity"], "interval"),
        Kind::Interval => array(target, "interval"),
    };
    let (lo, hi) = pair(&Value::Array(ends.clone()));
    let mut cuts = ends;
    for record in records.iter().flatten() {
        let found = constraint_kind(record)?;
        cuts.extend(match (kind, found) {
            (Kind::Quantity, Kind::Quantity) if same_unit(record) => {
                array(&record["quantity"], "interval")
            }
            (Kind::Interval, Kind::Interval) => array(record, "interval"),
            (Kind::Interval, Kind::Points) => listed(record, found),
            // a decimal string of a set is text
            (Kind::Interval, Kind::Set) => {
                let mut out = listed(record, found);
                out.retain(Value::is_number);
                out
            }
            _ => Vec::new(),
        });
    }
    let mut points: Vec<(Num, Value)> = cuts
        .into_iter()
        .filter_map(|v| num(&v).map(|n| (n, v)))
        .filter(|(n, _)| le(&lo, n) && le(n, &hi))
        .collect();
    points.sort_by(|a, b| cmp(&a.0, &b.0));
    points.dedup_by(|a, b| a.0 == b.0);
    let mut out = Vec::new();
    for (i, (_, p)) in points.iter().enumerate() {
        out.push(wrap(p, p));
        if let Some((_, next)) = points.get(i + 1) {
            out.push(wrap(p, next));
        }
    }
    Ok(out)
}

/// The target cut into parts by which of `scopes` cover them: the distinct sets
/// of indices, each in order, an empty one for what none covers (ADR-0032,
/// `ykn.evidence.regions.parts`). `None` when the target is too large to cut.
pub fn parts(
    target: &Value,
    scopes: &[&Value],
) -> Result<Option<BTreeSet<Vec<usize>>>, ScopeError> {
    let target = validate(target)?;
    let mut known = Vec::new();
    for (index, scope) in scopes.iter().enumerate() {
        let scope = validate(scope)?;
        // a scope that restricts what the target leaves open covers no case for sure
        let mut fits = true;
        for (name, constraint) in scope {
            fits &= target.contains_key(name) || constraint_kind(constraint)? == Kind::Any;
        }
        if fits {
            known.push((index, scope));
        }
    }
    // for every dimension, for every piece, the known scopes that cover it
    let mut axes: Vec<Vec<BTreeSet<usize>>> = Vec::new();
    let mut cells = 1usize;
    for (name, constraint) in target {
        let records: Vec<Option<&Value>> = known.iter().map(|(_, s)| s.get(name)).collect();
        let mut axis = Vec::new();
        for piece in pieces(constraint, &records)? {
            let mut by = BTreeSet::new();
            for ((index, _), record) in known.iter().zip(&records) {
                if dimension(*record, Some(&piece))? == Coverage::True {
                    by.insert(*index);
                }
            }
            axis.push(by);
        }
        cells = cells.saturating_mul(axis.len());
        axes.push(axis);
    }
    let work = known.iter().fold(0usize, |sum, (index, _)| {
        let held = axes.iter().fold(1usize, |size, axis| {
            size.saturating_mul(axis.iter().filter(|by| by.contains(index)).count())
        });
        sum.saturating_add(held)
    });
    if cells > MAX_CELLS || work > MAX_WORK {
        return Ok(None);
    }
    // a cell is one piece of every dimension, covered by the scopes that cover each
    let everyone: BTreeSet<usize> = known.iter().map(|(index, _)| *index).collect();
    let mut out = BTreeSet::from([everyone.into_iter().collect::<Vec<usize>>()]);
    for axis in axes {
        out = out
            .iter()
            .flat_map(|held| {
                axis.iter()
                    .map(move |by| held.iter().copied().filter(|i| by.contains(i)).collect())
            })
            .collect();
    }
    Ok(Some(out))
}

/// Kinds of evidence whose record is about the cases it names; the others are
/// about the statement itself (`ykn.evidence.records.CASE_KINDS`).
const CASE_KINDS: [&str; 6] = [
    "benchmark",
    "certified_numeric_bound",
    "code_test",
    "convergence_study",
    "experimental_validation",
    "independent_numerical_test",
];

/// Whether neither a record of cases nor the claim it is for says which cases
/// are meant (ADR-0041): two empty scopes contradict each other nowhere, and that
/// is no coverage.
pub fn names_no_case(kind: &Value, record: &Value, target: &Value) -> bool {
    let empty = |scope: &Value| scope.as_object().is_some_and(Map::is_empty);
    kind.as_str().is_some_and(|k| CASE_KINDS.contains(&k)) && empty(record) && empty(target)
}

/// Whether a scope states a range of numbers: `interval` or `quantity`.
pub fn ranged(scope: &Value) -> bool {
    scope.as_object().is_some_and(|dimensions| {
        dimensions
            .values()
            .any(|c| c.get("interval").is_some() || c.get("quantity").is_some())
    })
}

fn listed(c: &Value, kind: Kind) -> Vec<Value> {
    array(c, if kind == Kind::Set { "set" } else { "points" })
}

fn overlap(x: &(Num, Num), y: &(Num, Num)) -> Coverage {
    hit(le(&x.0, &y.1) && le(&y.0, &x.1))
}

fn hit(found: bool) -> Coverage {
    if found {
        Coverage::True
    } else {
        Coverage::False
    }
}

// Port of `ykn.evidence.regions._meets_dimension`.
fn meets_dimension(target: Option<&Value>, record: Option<&Value>) -> Answer<Coverage> {
    use Coverage::{True, Unknown};
    let Some(target) = target else {
        return Ok(True); // the target leaves the dimension open
    };
    let Some(record) = record else {
        return Ok(Unknown); // where the record ran is not stated
    };
    let (tk, rk) = (constraint_kind(target)?, constraint_kind(record)?);
    if tk == Kind::Any || rk == Kind::Any {
        return Ok(True);
    }
    if tk == Kind::Quantity || rk == Kind::Quantity {
        if tk != rk || target["quantity"]["unit"] != record["quantity"]["unit"] {
            return Ok(Unknown);
        }
        return Ok(overlap(
            &pair(&target["quantity"]["interval"]),
            &pair(&record["quantity"]["interval"]),
        ));
    }
    if tk == Kind::VersionRange && rk == Kind::VersionRange {
        let (t, r) = (&target["version_range"], &record["version_range"]);
        let below =
            |low: &Value, high: &Value| high.is_null() || parse_version(low) < parse_version(high);
        return Ok(hit(below(&r[0], &t[1]) && below(&t[0], &r[1])));
    }
    if tk == Kind::VersionRange || rk == Kind::VersionRange {
        let (range, other, kind) = if tk == Kind::VersionRange {
            (&target["version_range"], record, rk)
        } else {
            (&record["version_range"], target, tk)
        };
        if !matches!(kind, Kind::Set | Kind::Points) {
            return Ok(Unknown); // numbers and versions are different domains
        }
        let answers: Vec<Option<bool>> = listed(other, kind)
            .iter()
            .map(|v| in_versions(v, &range[0], &range[1]))
            .collect();
        if answers.contains(&None) {
            return Ok(Unknown);
        }
        return Ok(hit(answers.contains(&Some(true))));
    }
    if tk == Kind::Interval && rk == Kind::Interval {
        return Ok(overlap(
            &pair(&target["interval"]),
            &pair(&record["interval"]),
        ));
    }
    if tk == Kind::Interval || rk == Kind::Interval {
        let (range, other, kind) = if tk == Kind::Interval {
            (pair(&target["interval"]), record, rk)
        } else {
            (pair(&record["interval"]), target, tk)
        };
        let inside = |k: &Key| matches!(k, Key::Number(v) if le(&range.0, v) && le(v, &range.1));
        let found = keys(other, kind);
        if found.iter().any(inside) {
            return Ok(True);
        }
        return Ok(if read(&found).iter().any(inside) {
            Unknown
        } else {
            Coverage::False
        });
    }
    let (here, there) = (keys(target, tk), keys(record, rk));
    if here.iter().any(|k| there.contains(k)) {
        return Ok(True);
    }
    let maybe = read(&here).iter().any(|k| there.contains(k))
        || read(&there).iter().any(|k| here.contains(k));
    Ok(if maybe { Unknown } else { Coverage::False })
}

/// `True` if the two scopes share a case, `False` if they cannot, `Unknown`
/// when it cannot be decided (`ykn.evidence.regions.meets`).
pub fn meets(target: &Value, record: &Value) -> Result<Coverage, ScopeError> {
    let t = validate(target)?;
    let r = validate(record)?;
    let names: BTreeSet<&String> = t.keys().chain(r.keys()).collect();
    let mut all_true = true;
    for name in names {
        match meets_dimension(t.get(name), r.get(name))? {
            Coverage::False => return Ok(Coverage::False),
            Coverage::Unknown => all_true = false,
            Coverage::True => {}
        }
    }
    Ok(if all_true {
        Coverage::True
    } else {
        Coverage::Unknown
    })
}

/// Whether a failure recorded over `record` is a failure inside `target`
/// (`ykn.evidence.regions.refutes`, ADR-0022). One failing case in its target
/// refutes a claim, so a failing record is judged by where it lies, not by
/// what it covers.
pub fn refutes(target: &Value, record: &Value) -> Result<Coverage, ScopeError> {
    if meets(target, record)? == Coverage::False {
        return Ok(Coverage::False);
    }
    if contains(record, target)?.covered() {
        return Ok(Coverage::True);
    }
    let (t, r) = (validate(target)?, validate(record)?);
    for (name, constraint) in t {
        match r.get(name) {
            Some(ran) if dimension(Some(constraint), Some(ran))?.covered() => {}
            _ => return Ok(Coverage::Unknown),
        }
    }
    Ok(Coverage::True)
}

/// The reference `applicability`: a revision mismatch dominates and makes the
/// evidence `stale`; a revision unknown on either side gives `unknown`, never
/// `applicable`. The native workspace adds its own, stricter staleness on top
/// (see `Graph::explain`).
pub fn applicability(
    evidence: &Value,
    request: &Value,
    evidence_revision: Option<&str>,
    subject_revision: Option<&str>,
) -> Result<&'static str, ScopeError> {
    let (Some(e), Some(s)) = (evidence_revision, subject_revision) else {
        validate(evidence)?;
        validate(request)?;
        return Ok("unknown");
    };
    if e != s {
        return Ok("stale");
    }
    Ok(match contains(evidence, request)? {
        Coverage::True => "applicable",
        Coverage::False => "out_of_scope",
        Coverage::Unknown => "unknown",
    })
}
