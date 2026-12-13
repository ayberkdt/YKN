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

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn._core.enums import Check
from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.catalog.query import QueryError, classify
from ykn.catalog.questions import ASSESSMENT_OF_KIND
from ykn.contracts.checkers import parse_assertion
from ykn.contracts.logic import all_of
from ykn.contracts.spec import MethodSpec, Port

__all__ = ["MAX_METHODS", "alternatives", "assumptions", "compose"]

#: Most methods one :func:`assumptions` call takes.
MAX_METHODS: Final = 256

_PORT_FIELDS: Final = ("unit", "frame", "dtype")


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
    catalog: Catalog, method_ids: Iterable[str], known: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """The conditions the given methods rest on, joined by condition id."""
    known = dict(known or {})
    wanted = sorted(set(method_ids))
    if len(wanted) > MAX_METHODS:
        raise QueryError(f"at most {MAX_METHODS} methods", kind="bad_arguments")
    joined: dict[str, dict[str, Any]] = {}
    undeclared: list[dict[str, str]] = []
    for method_id in wanted:
        entry = catalog.method(method_id)
        spec = None if entry is None else _spec(entry)
        if spec is None:
            why = "not in the catalog" if entry is None else "incomplete or invalid contract"
            undeclared.append({"method_id": method_id, "reason": why})
            continue
        for condition in spec.conditions:
            row = joined.setdefault(
                condition.id,
                {"condition_id": condition.id, "kinds": set(), "methods": [], "descriptions": {}},
            )
            row["kinds"].add(condition.kind.value)
            row["methods"].append(method_id)
            row["descriptions"][method_id] = condition.description
    rows = []
    for cid, row in sorted(joined.items()):
        check, reason = _check(cid, known)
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
    overall = all_of([Check(r["check"]) for r in rows]) if rows else Check.NOT_APPLICABLE
    if undeclared and overall is not Check.FAIL:
        overall = Check.UNKNOWN
    return {
        "methods": wanted,
        "conditions": rows,
        "undeclared": undeclared,
        "status": overall.value,
        "note": "declared assumptions only; a pass here is an assertion, not evidence",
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
