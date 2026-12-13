"""Bounded reasoning over declared method contracts (ROADMAP, external review P2).

Three questions are answered from the catalog alone; nothing is imported, run
or proved, and no answer is evidence (provenance/02_contracts.md):

* :func:`assumptions` -- which conditions a set of methods rests on (for a
  recorded result: the methods of its lineage). Conditions are joined by id;
  each lists the methods that declare it, its kind, how it is assessed and its
  check under the caller's ``known`` assertions. A method with no complete
  contract is listed under ``undeclared``: its assumptions are unknown, never
  empty.
* :func:`alternatives` -- whether an assumption can be dropped: the methods of
  the same ``operation`` that do not declare the condition, each with its match
  class under ``known``. Another route is not an equivalent route; the
  contracts are compared with ``method compare``.
* :func:`compose` -- whether the outputs of one method can feed the inputs of
  another. A pair is formed by equal ``semantic``; ``unit``, ``frame``,
  ``dtype`` and ``shape`` then give ``pass`` (equal), ``unknown`` (absent on a
  side, or two different symbolic axes) or ``fail`` (different). The composite
  rests on the conditions of both methods; one condition id declared with two
  kinds is a conflict.

The fourth question, what evidence is still missing for a claim, is answered by
:func:`ykn.evidence.support.obligations` and appears in ``evidence audit``.
Condition logic keeps the explicit unknown (:mod:`ykn.contracts.logic`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.enums import Check
from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.catalog.constraints import Solver
from ykn.catalog.constraints import check as check_constraints
from ykn.catalog.constraints import collect as collect_constraints
from ykn.catalog.query import QueryError, classify
from ykn.catalog.questions import ASSESSMENT_OF_KIND
from ykn.contracts.checkers import parse_assertion
from ykn.contracts.logic import all_of
from ykn.contracts.spec import Condition, MethodSpec, Port

__all__ = [
    "MAX_METHODS",
    "MAX_RULES",
    "RULES_SCHEMA_VERSION",
    "Rules",
    "alternatives",
    "assumptions",
    "compose",
    "parse_rules",
    "propagate",
]

#: Most methods one :func:`assumptions` call takes.
MAX_METHODS: Final = 256

_PORT_FIELDS: Final = ("unit", "frame", "dtype")

RULES_SCHEMA_VERSION: Final = "1"
#: Most rules one rules document holds.
MAX_RULES: Final = 512
_COND: Final = re.compile(r"^[AC]\.[a-z][a-z0-9_]*$")


@dataclass(frozen=True, slots=True)
class Rules:
    """Relations between conditions, as stated by a person (data, not evidence).

    ``implies`` holds ``(a, b, reason)``: whenever ``a`` holds, ``b`` holds.
    ``excludes`` holds ``(a, b, reason)``: ``a`` and ``b`` never hold together.
    """

    implies: tuple[tuple[str, str, str], ...] = ()
    excludes: tuple[tuple[str, str, str], ...] = ()


def parse_rules(document: object) -> Rules:
    """A checked :class:`Rules`; raises :class:`QueryError` (``bad_rules``) with every problem.

    Format: ``{"schema_version": "1", "rules": [{"kind": "implies", "if": A, "then": B,
    "reason": TEXT}, {"kind": "excludes", "a": A, "b": B, "reason": TEXT}]}``.
    """
    problems: list[str] = []
    implies: list[tuple[str, str, str]] = []
    excludes: list[tuple[str, str, str]] = []
    if not isinstance(document, Mapping) or set(document) != {"schema_version", "rules"}:
        raise QueryError("a rules document has exactly schema_version and rules", kind="bad_rules")
    if document["schema_version"] != RULES_SCHEMA_VERSION:
        problems.append(f"schema_version must be {RULES_SCHEMA_VERSION!r}")
    items = document["rules"]
    if not isinstance(items, list) or len(items) > MAX_RULES:
        raise QueryError(f"rules is a list of at most {MAX_RULES} rules", kind="bad_rules")
    for i, item in enumerate(items):
        fields = (
            {"kind", "if", "then", "reason"}
            if isinstance(item, Mapping) and item.get("kind") == "implies"
            else {"kind", "a", "b", "reason"}
        )
        if not isinstance(item, Mapping) or set(item) != fields:
            problems.append(
                f"rules[{i}]: implies takes if, then, reason; excludes takes a, b, reason"
            )
            continue
        ends = (item["if"], item["then"]) if item["kind"] == "implies" else (item["a"], item["b"])
        if item["kind"] not in {"implies", "excludes"}:
            problems.append(f"rules[{i}].kind: implies or excludes")
        elif not all(isinstance(c, str) and _COND.fullmatch(c) for c in ends):
            problems.append(f"rules[{i}]: condition ids such as A.gaussian")
        elif ends[0] == ends[1]:
            problems.append(f"rules[{i}]: a rule relates two different conditions")
        elif not isinstance(item["reason"], str) or not 0 < len(item["reason"]) <= 500:
            problems.append(f"rules[{i}].reason: 1 to 500 characters")
        else:
            target = implies if item["kind"] == "implies" else excludes
            target.append((ends[0], ends[1], item["reason"]))
    if problems:
        raise QueryError("; ".join(problems)[:2000], kind="bad_rules")
    return Rules(tuple(implies), tuple(excludes))


def _implied(rules: Rules, start: Iterable[str]) -> dict[str, tuple[str, str]]:
    """Every condition reached from ``start`` through ``implies``: id -> (source, reason)."""
    found: dict[str, tuple[str, str]] = {}
    queue = list(start)
    seen = set(queue)
    while queue:
        current = queue.pop(0)
        for a, b, reason in rules.implies:
            if a == current and b not in seen:
                seen.add(b)
                found[b] = (current, reason)
                queue.append(b)
    return found


def propagate(
    rules: Rules, checks: Mapping[str, str]
) -> tuple[dict[str, tuple[str, str]], list[dict[str, str]]]:
    """Propagate ``pass``/``fail`` through the rules to a fixed point.

    ``a implies b``: ``a`` pass gives ``b`` pass, ``b`` fail gives ``a`` fail.
    ``a excludes b``: either pass gives the other fail. ``unknown`` and
    ``not_applicable`` propagate nothing. Returns the derived checks (id ->
    (check, reason)) and the inconsistencies: a condition that would be both
    ``pass`` and ``fail``. Asserted checks are never overwritten.
    """
    state = {c: v for c, v in checks.items() if v in {"pass", "fail"}}
    derived: dict[str, tuple[str, str]] = {}
    clashes: dict[str, dict[str, str]] = {}

    def settle(cid: str, value: str, why: str) -> bool:
        current = state.get(cid)
        if current is None:
            state[cid] = value
            derived[cid] = (value, why)
            return True
        if current != value and cid not in clashes:
            clashes[cid] = {"condition_id": cid, "pass_and_fail": why}
        return False

    changed = True
    while changed:
        changed = False
        for a, b, reason in rules.implies:
            if state.get(a) == "pass":
                changed |= settle(b, "pass", f"{a} implies {b}: {reason}")
            if state.get(b) == "fail":
                changed |= settle(a, "fail", f"{a} implies {b}, and {b} fails: {reason}")
        for a, b, reason in rules.excludes:
            if state.get(a) == "pass":
                changed |= settle(b, "fail", f"{a} excludes {b}: {reason}")
            if state.get(b) == "pass":
                changed |= settle(a, "fail", f"{b} excludes {a}: {reason}")
    return derived, sorted(clashes.values(), key=lambda c: c["condition_id"])


def _entry(catalog: Catalog, method_id: str) -> Mapping[str, Any]:
    entry = catalog.method(method_id)
    if entry is None:
        raise QueryError(f"no method {method_id!r} in the catalog", kind="unknown_method")
    return entry


def _spec(entry: Mapping[str, Any]) -> MethodSpec | None:
    if not entry.get("complete"):
        return None
    try:
        return MethodSpec.from_dict(entry["spec"])
    except SchemaError:
        return None


def _check(condition_id: str, known: Mapping[str, Any]) -> tuple[str, str]:
    if condition_id not in known:
        return Check.UNKNOWN.value, "not asserted"
    result = parse_assertion(condition_id, known[condition_id])
    return result.check.value, result.reason


def assumptions(
    catalog: Catalog,
    method_ids: Iterable[str],
    known: Mapping[str, Any] | None = None,
    rules: Rules | None = None,
    solver: Solver | None = None,
) -> dict[str, Any]:
    """The conditions the given methods rest on, joined by condition id.

    Quantitative ``constraints`` declared on those conditions (ADR-0013) are
    checked together (:func:`ykn.catalog.constraints.check`, with ``solver``
    for constraints over several variables). When they cannot hold together,
    ``review_required`` is true and the status cannot be ``pass``; it is not
    ``fail``, because a constraint is a declaration, not a fact.

    With ``rules``, conditions implied by those rested on are added under
    ``implied`` (they must hold too), two rested-on or implied conditions that
    exclude each other are listed under ``contradictions`` (the combination
    cannot hold, so the status is ``fail``), and the ``known`` checks are
    propagated through the rules; a check reached both ways is listed under
    ``inconsistent`` and keeps the status from being ``pass``.
    """
    known = dict(known or {})
    rules = rules or Rules()
    wanted = sorted(set(method_ids))
    if len(wanted) > MAX_METHODS:
        raise QueryError(f"at most {MAX_METHODS} methods", kind="bad_arguments")
    joined: dict[str, dict[str, Any]] = {}
    undeclared: list[dict[str, str]] = []
    declared: list[Condition] = []
    for method_id in wanted:
        entry = catalog.method(method_id)
        spec = None if entry is None else _spec(entry)
        if spec is None:
            why = "not in the catalog" if entry is None else "incomplete or invalid contract"
            undeclared.append({"method_id": method_id, "reason": why})
            continue
        declared.extend(spec.conditions)
        for condition in spec.conditions:
            row = joined.setdefault(
                condition.id,
                {"condition_id": condition.id, "kinds": set(), "methods": [], "descriptions": {}},
            )
            row["kinds"].add(condition.kind.value)
            row["methods"].append(method_id)
            row["descriptions"][method_id] = condition.description
    implied = _implied(rules, joined)
    asserted = {cid: _check(cid, known) for cid in [*joined, *implied]}
    asserted.update({cid: _check(cid, known) for cid in known if cid not in asserted})
    derived, inconsistent = propagate(rules, {c: v for c, (v, _) in asserted.items()})

    def state(cid: str) -> tuple[str, str]:
        check, reason = asserted[cid]
        if check == Check.UNKNOWN.value and cid in derived:
            return derived[cid]
        return check, reason

    rows = []
    for cid, row in sorted(joined.items()):
        check, reason = state(cid)
        kinds = sorted(row["kinds"])
        rows.append(
            {
                "condition_id": cid,
                "kinds": kinds,
                "assessment": sorted({ASSESSMENT_OF_KIND[k].value for k in kinds}),
                "methods": row["methods"],
                "descriptions": dict(sorted(row["descriptions"].items())),
                "check": check,
                "reason": reason,
                "conflict": len(kinds) > 1,
            }
        )
    implied_rows = []
    for cid, (source, why) in sorted(implied.items()):
        if cid in joined:
            continue
        check, reason = state(cid)
        implied_rows.append(
            {"condition_id": cid, "from": source, "rule": why, "check": check, "reason": reason}
        )
    held = set(joined) | set(implied)
    contradictions = [
        {"a": a, "b": b, "reason": why} for a, b, why in rules.excludes if a in held and b in held
    ]
    checks = [Check(r["check"]) for r in [*rows, *implied_rows]]
    overall = all_of(checks) if checks else Check.NOT_APPLICABLE
    quantitative = check_constraints(collect_constraints(declared), solver)
    review = quantitative["status"] == "unsat"
    if contradictions:
        overall = Check.FAIL
    elif (undeclared or inconsistent or review) and overall is not Check.FAIL:
        overall = Check.UNKNOWN
    return {
        "methods": wanted,
        "conditions": rows,
        "implied": implied_rows,
        "contradictions": contradictions,
        "inconsistent": inconsistent,
        "undeclared": undeclared,
        "constraints": quantitative,
        "review_required": review,
        "status": overall.value,
        "note": "declared assumptions and stated rules only; a pass here is an assertion, "
        "not evidence",
    }


def alternatives(
    catalog: Catalog,
    method_id: str,
    without: str,
    known: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Methods of the same operation that do not rest on the condition ``without``."""
    known = dict(known or {})
    entry = _entry(catalog, method_id)
    spec = entry["spec"]
    operation = spec.get("operation")
    declared = {c.get("id") for c in spec.get("conditions") or [] if isinstance(c, dict)}
    if without not in declared:
        raise QueryError(f"{method_id} does not declare {without!r}", kind="unknown_condition")
    routes: list[dict[str, Any]] = []
    still: list[str] = []
    for other in catalog.methods():
        other_id = other["method_id"]
        if other_id == method_id or other["spec"].get("operation") != operation:
            continue
        conditions = other["spec"].get("conditions")
        ids = {c.get("id") for c in conditions or [] if isinstance(c, dict)}
        if not other.get("complete"):
            routes.append(
                {
                    "method_id": other_id,
                    "status": "conditional",
                    "unknown": ["contract:incomplete"],
                    "failed": [],
                }
            )
            continue
        if without in ids:
            still.append(other_id)
            continue
        status, checks, _ = classify(other, {}, known)
        routes.append(
            {
                "method_id": other_id,
                "status": status.value,
                "unknown": sorted(c for c, v in checks if v is Check.UNKNOWN),
                "failed": sorted(c for c, v in checks if v is Check.FAIL),
            }
        )
    order = {"compatible": 0, "conditional": 1, "incompatible": 2}
    routes.sort(key=lambda r: (order.get(r["status"], 3), r["method_id"]))
    return {
        "method_id": method_id,
        "operation": operation,
        "without": without,
        "alternatives": routes,
        "also_assume_it": sorted(still),
        "note": "another route is not an equivalent route; compare the contracts",
    }


def _same(a: object, b: object) -> str:
    if a is None or b is None:
        return Check.UNKNOWN.value
    return Check.PASS.value if a == b else Check.FAIL.value


def _shape(a: Sequence[str | int], b: Sequence[str | int]) -> str:
    if len(a) != len(b):
        return Check.FAIL.value
    out = []
    for x, y in zip(a, b, strict=True):
        if x == y:
            out.append(Check.PASS)
        elif isinstance(x, int) and isinstance(y, int):
            out.append(Check.FAIL)
        else:
            out.append(Check.UNKNOWN)  # a symbolic axis may take the other's size
    return all_of(out).value if out else Check.PASS.value


def _pair(source: Port, target: Port) -> dict[str, Any]:
    checks = {name: _same(getattr(source, name), getattr(target, name)) for name in _PORT_FIELDS}
    checks["shape"] = _shape(source.shape, target.shape)
    status = all_of([Check(v) for v in checks.values()])
    return {
        "output": source.name,
        "input": target.name,
        "semantic": target.semantic,
        "checks": checks,
        "status": status.value,
    }


def compose(catalog: Catalog, first: str, second: str) -> dict[str, Any]:
    """Can the outputs of ``first`` feed the inputs of ``second``?"""
    specs = []
    for method_id in (first, second):
        spec = _spec(_entry(catalog, method_id))
        if spec is None:
            raise QueryError(
                f"{method_id} has no complete contract; its ports are unknown",
                kind="incomplete_contract",
            )
        specs.append(spec)
    a, b = specs
    pairs = [
        _pair(out, inp) for inp in b.inputs for out in a.outputs if out.semantic == inp.semantic
    ]
    fed = {p["input"] for p in pairs if p["status"] == Check.PASS.value}
    maybe = {p["input"] for p in pairs if p["status"] == Check.UNKNOWN.value} - fed
    external = [i.name for i in b.inputs if i.name not in {p["input"] for p in pairs}]
    if not pairs:
        status = "no_connection"
    elif fed:
        status = "compatible" if not maybe else "conditional"
    elif maybe:
        status = "conditional"
    else:
        status = "incompatible"
    kinds: dict[str, set[str]] = {}
    for spec in specs:
        for condition in spec.conditions:
            kinds.setdefault(condition.id, set()).add(condition.kind.value)
    return {
        "first": first,
        "second": second,
        "status": status,
        "pairs": pairs,
        "inputs_fed": sorted(fed),
        "inputs_unsettled": sorted(maybe),
        "inputs_external": external,
        "conditions": sorted(kinds),
        "condition_conflicts": sorted(c for c, k in kinds.items() if len(k) > 1),
        "note": "ports and conditions as declared; the composite rests on both methods' "
        "conditions; nothing was run",
    }
