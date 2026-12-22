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
  side, or a symbolic output axis against a fixed size) or ``fail``
  (different). Each matched input is judged on its best pair and one failing
  input makes the whole answer ``incompatible``. The composite rests on the
  conditions of both methods; one condition id defined two ways, or
  constraints that cannot hold together, need review.

The fourth question, what evidence is still missing for a claim, is answered by
:func:`ykn.evidence.support.obligations` and appears in ``evidence audit``.
Condition logic keeps the explicit unknown (:mod:`ykn.contracts.logic`).
"""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.enums import Check
from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.catalog.constraints import Solver, check_conditions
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


def declared_conditions(entry: Mapping[str, Any]) -> tuple[Condition, ...] | None:
    """The conditions a catalog entry declares; ``None`` when it has no complete contract."""
    spec = _spec(entry)
    return None if spec is None else tuple(spec.conditions)


def _definition(condition: Condition) -> dict[str, object]:
    """What two declarations of one condition id must agree on (the wording may differ)."""
    return {
        "kind": condition.kind.value,
        "checker": condition.checker,
        "constraints": frozenset(str(c) for c in condition.constraints),
        "variables": frozenset((n, v.quantity, v.unit, v.domain) for n, v in condition.variables),
    }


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
    checked together (:func:`ykn.catalog.constraints.check_conditions`, with
    ``solver`` for constraints over several variables). When they cannot hold
    together, may not (``possible_conflict``) or are declared inconsistently
    (``problems``), ``review_required`` is true; when they are not decided the
    status cannot be ``pass`` either. It is not ``fail``, because a constraint
    is a declaration, not a fact. One condition id declared by two methods
    with a different kind, checker, constraints or variables is a ``conflict``
    on its row (``differs_in``) and also needs review.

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
                {
                    "condition_id": condition.id,
                    "kinds": set(),
                    "methods": [],
                    "descriptions": {},
                    "definitions": {},
                },
            )
            row["kinds"].add(condition.kind.value)
            for name, value in _definition(condition).items():
                row["definitions"].setdefault(name, set()).add(value)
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
        differ = sorted(n for n, values in row["definitions"].items() if len(values) > 1)
        rows.append(
            {
                "condition_id": cid,
                "kinds": kinds,
                "assessment": sorted({ASSESSMENT_OF_KIND[k].value for k in kinds}),
                "methods": row["methods"],
                "descriptions": dict(sorted(row["descriptions"].items())),
                "check": check,
                "reason": reason,
                "conflict": bool(differ),
                "differs_in": differ,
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
    quantitative = check_conditions(declared, solver)
    review = (
        quantitative["status"] == "unsat"
        or bool(quantitative["possible_conflict"] or quantitative["problems"])
        or any(r["conflict"] for r in rows)
    )
    undecided = quantitative["status"] == "unknown"
    if contradictions:
        overall = Check.FAIL
    elif (undeclared or inconsistent or review or undecided) and overall is not Check.FAIL:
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
        "note": "another route is not an equivalent route; a method that does not declare "
        "the condition is not shown to be free of it; compare the contracts",
    }


def _same(a: object, b: object) -> str:
    if a is None or b is None:
        return Check.UNKNOWN.value
    return Check.PASS.value if a == b else Check.FAIL.value


def _shape(a: Sequence[str | int], b: Sequence[str | int]) -> tuple[str, dict[str, str | int]]:
    """The shape check of an output ``a`` feeding an input ``b``, and the
    sizes the input's symbolic axes take.

    A symbolic axis of the input takes whatever size the output has there
    (``pass``); the names of two methods' symbols mean nothing to each other.
    A symbol repeated in the input (``[n, n]``, a square matrix) takes one
    size: two different fixed sizes fail, two output axes that may differ are
    ``unknown``. A fixed input size against a symbolic output axis is
    ``unknown``.
    """
    if len(a) != len(b):
        return Check.FAIL.value, {}
    out = []
    bound: dict[str, str | int] = {}
    for x, y in zip(a, b, strict=True):
        if isinstance(y, str):
            size = x if isinstance(x, int) else f"out:{x}"
            held = bound.setdefault(y, size)
            if held == size:
                out.append(Check.PASS)
            elif isinstance(held, int) and isinstance(size, int):
                out.append(Check.FAIL)
            else:
                out.append(Check.UNKNOWN)
        elif isinstance(x, int):
            out.append(Check.PASS if x == y else Check.FAIL)
        else:
            out.append(Check.UNKNOWN)  # the output's symbolic axis may take this size
    return (all_of(out).value if out else Check.PASS.value), bound


def _pair(source: Port, target: Port) -> dict[str, Any]:
    checks = {name: _same(getattr(source, name), getattr(target, name)) for name in _PORT_FIELDS}
    checks["shape"], bound = _shape(source.shape, target.shape)
    status = all_of([Check(v) for v in checks.values()])
    return {
        "output": source.name,
        "input": target.name,
        "semantic": target.semantic,
        "checks": checks,
        "status": status.value,
        "_bound": bound,
    }


_RANK: Final = {Check.PASS.value: 0, Check.UNKNOWN.value: 1, Check.FAIL.value: 2}
#: Most assignments of outputs to inputs :func:`compose` tries (then: best match per input).
MAX_ASSIGNMENTS: Final = 4096


def _bind(chosen: Sequence[dict[str, Any]]) -> None:
    """Make the input symbols one size across inputs: a symbol bound to two
    different fixed sizes fails, to two output axes that may differ is unknown."""
    sizes: dict[str, set[str | int]] = {}
    for pair in chosen:
        for symbol, size in pair["_bound"].items():
            sizes.setdefault(symbol, set()).add(size)
    for pair in chosen:
        for symbol in pair["_bound"]:
            seen = sizes[symbol]
            if len(seen) < 2:
                continue
            fixed = {s for s in seen if isinstance(s, int)}
            verdict = Check.FAIL if len(fixed) > 1 else Check.UNKNOWN
            pair["checks"]["shape"] = all_of([Check(pair["checks"]["shape"]), verdict]).value
            pair.setdefault("unbound", []).append(symbol)
        pair["status"] = all_of([Check(v) for v in pair["checks"].values()]).value


def _assign(pairs: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], str]:
    """The output each matched input takes, judged with the symbols bound jointly.

    Every assignment (one candidate output per input) is tried, up to
    :data:`MAX_ASSIGNMENTS`; the best has the fewest failing inputs, then the
    fewest unsettled ones, then the smallest output names: never the order in
    which the outputs were declared. Candidates of one input with the same
    checks and the same symbol sizes are one candidate (the smallest name).
    Above the limit each input keeps its own best match (``"per_input"``);
    that can miss a joint assignment that works, so a failure that comes only
    from the symbols across inputs is reported ``unknown``, never ``fail``.
    """
    candidates: dict[str, list[dict[str, Any]]] = {}
    for pair in pairs:
        candidates.setdefault(pair["input"], []).append(pair)
    names = sorted(candidates)
    for name in names:
        ordered = sorted(candidates[name], key=lambda p: (_RANK[p["status"]], p["output"]))
        kinds: dict[str, dict[str, Any]] = {}
        for pair in ordered:  # alike candidates: one is enough to decide
            key = json.dumps([pair["checks"], pair["_bound"]], sort_keys=True, default=str)
            kinds.setdefault(key, pair)
        candidates[name] = list(kinds.values())
    total = 1
    for name in names:
        total *= len(candidates[name])

    def judged(choice: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        copies = [{**p, "checks": dict(p["checks"]), "_origin": p} for p in choice]
        _bind(copies)
        return {c["input"]: c for c in copies}

    def score(found: dict[str, dict[str, Any]]) -> tuple[int, int, tuple[str, ...]]:
        ranks = [_RANK[p["status"]] for p in found.values()]
        return (ranks.count(2), ranks.count(1), tuple(found[n]["output"] for n in names))

    if total > MAX_ASSIGNMENTS:
        found = judged([candidates[n][0] for n in names])
        for pair in found.values():
            if pair["status"] == Check.FAIL.value and pair["_origin"]["status"] != Check.FAIL.value:
                # the clash is between this choice and the others; another choice may fit
                pair["checks"]["shape"] = all_of(
                    [Check(pair["_origin"]["checks"]["shape"]), Check.UNKNOWN]
                ).value
                pair["status"] = all_of([Check(v) for v in pair["checks"].values()]).value
                pair["unsettled_by"] = "assignment_search_limit"
        return found, "per_input"
    best = None
    for choice in itertools.product(*(candidates[n] for n in names)):
        found = judged(choice)
        if best is None or score(found) < score(best):
            best = found
    return (best or {}), "exhaustive"


def compose(
    catalog: Catalog, first: str, second: str, solver: Solver | None = None
) -> dict[str, Any]:
    """Can the outputs of ``first`` feed the inputs of ``second``?

    Each input of ``second`` that an output of ``first`` matches by
    ``semantic`` is judged on its best match: ``compatible`` needs every such
    input to pass; one input that fails makes the composition
    ``incompatible`` (a partial connection is never reported as a valid
    one). Inputs no output matches are ``inputs_external`` and make the
    answer ``partial``. The composite rests on the conditions of both
    methods: a condition id the two define differently, or constraints that
    cannot (or may not) hold together, need review and keep the status from
    ``compatible``.
    """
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
    best, searched = _assign(pairs)
    verdict = {name: pair["status"] for name, pair in best.items()}
    chosen_ids = {id(p["_origin"]): p for p in best.values()}
    pairs = [chosen_ids.get(id(p), p) for p in pairs]
    for pair in pairs:
        pair["chosen"] = id(pair) in {id(c) for c in best.values()}
        pair.pop("_bound", None)
        pair.pop("_origin", None)
    fed = {i for i, v in verdict.items() if v == Check.PASS.value}
    maybe = {i for i, v in verdict.items() if v == Check.UNKNOWN.value}
    failed = {i for i, v in verdict.items() if v == Check.FAIL.value}
    external = [i.name for i in b.inputs if i.name not in verdict]
    definitions: dict[str, dict[str, set[object]]] = {}
    for spec in specs:
        for condition in spec.conditions:
            row = definitions.setdefault(condition.id, {})
            for name, value in _definition(condition).items():
                row.setdefault(name, set()).add(value)
    conflicts = sorted(c for c, row in definitions.items() if any(len(v) > 1 for v in row.values()))
    quantitative = check_conditions([*a.conditions, *b.conditions], solver)
    review = bool(
        conflicts
        or quantitative["status"] == "unsat"
        or quantitative["possible_conflict"]
        or quantitative["problems"]
    )
    if not pairs:
        status = "no_connection"
    elif failed:
        status = "incompatible"
    elif maybe or review or quantitative["status"] == "unknown":
        status = "conditional"
    else:
        status = "compatible"
    return {
        "first": first,
        "second": second,
        "status": status,
        "partial": bool(pairs) and bool(external),
        "pairs": pairs,
        "inputs_fed": sorted(fed),
        "inputs_unsettled": sorted(maybe),
        "inputs_failed": sorted(failed),
        "inputs_external": external,
        "chosen": {name: pair["output"] for name, pair in sorted(best.items())},
        "assignment_search": searched,
        "conditions": sorted(definitions),
        "condition_conflicts": conflicts,
        "constraints": quantitative,
        "review_required": review,
        "note": "ports and conditions as declared; the status is about the matched inputs "
        "and the declared conditions, not the whole workflow; nothing was run",
    }
