"""Conservative scope containment. See provenance/04_evidence.md.

A scope maps a dimension name to one constraint:
  {"any": True}            every value
  {"set": [...]}           exact discrete membership
  {"interval": [lo, hi]}   closed numeric interval backed by a theorem or enclosure
  {"points": [...]}        tested points; never covers a continuous interval

``contains(evidence, request)`` answers: does the evidence scope cover every
case the request asks about? The answer is "true", "false" or "unknown".
"""

from __future__ import annotations

import math
from typing import Any

Scope = dict[str, dict[str, Any]]


def _kind(constraint: dict[str, Any]) -> str:
    """Validate one constraint and return its kind; malformed input is never widened."""
    if not isinstance(constraint, dict):
        raise ValueError(f"a constraint is a mapping: {constraint!r}")  # noqa: TRY004 - one error type
    kinds = [k for k in ("any", "set", "interval", "points") if k in constraint]
    if len(kinds) != 1 or len(constraint) != 1:
        raise ValueError(f"a constraint has exactly one kind: {constraint!r}")
    kind, value = kinds[0], constraint[kinds[0]]
    if kind == "any":
        if value is not True:
            raise ValueError("'any' admits only the value true; omit the dimension otherwise")
    elif kind == "interval":
        if not isinstance(value, (list, tuple)) or len(value) != 2 or not _numeric(list(value)):
            raise ValueError("an interval is a pair of finite numbers")
        if not value[0] <= value[1]:
            raise ValueError("interval bounds are ordered")
    elif not isinstance(value, (list, tuple)) or not value:
        raise ValueError(f"'{kind}' is a nonempty list of values")
    elif not all(isinstance(v, str) or _numeric([v]) for v in value):
        raise ValueError(f"'{kind}' holds strings and finite numbers only")
    return kind


def _numeric(values: list[Any]) -> bool:
    """Finite int or float. bool is excluded (True == 1), and so are NaN and infinities,

    which JSON cannot carry and for which equality or ordering is not meaningful here.
    """
    return all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values
    )


def _dimension(ev: dict[str, Any] | None, req: dict[str, Any] | None) -> str:
    ev_kind = None if ev is None else _kind(ev)  # both sides are validated before any answer
    req_kind = None if req is None else _kind(req)
    if ev is None or ev_kind is None:
        return "unknown"  # the evidence is silent on this dimension
    if ev_kind == "any":
        return "true"
    if req is None or req_kind is None:
        return "unknown"  # the request did not restrict what the evidence restricts
    if req_kind == "any":
        return "false"
    if req_kind == "interval":
        lo, hi = req["interval"]
        if ev_kind == "interval":
            a, b = ev["interval"]
            return "true" if a <= lo and hi <= b else "false"
        if lo == hi:
            return "true" if lo in ev[ev_kind] else "false"
        return "false"  # discrete evidence never covers a continuous interval
    wanted = list(req[req_kind])
    if ev_kind == "interval":
        if not _numeric(wanted):
            return "unknown"
        a, b = ev["interval"]
        return "true" if all(a <= v <= b for v in wanted) else "false"
    return "true" if all(v in ev[ev_kind] for v in wanted) else "false"


def contains(evidence: Scope, request: Scope) -> str:
    results = [
        _dimension(evidence.get(name), request.get(name))
        for name in sorted(set(evidence) | set(request))
    ]
    if "false" in results:
        return "false"
    if all(r == "true" for r in results):
        return "true"
    return "unknown"


def applicability(
    evidence_scope: Scope, request_scope: Scope, *, evidence_revision: str, subject_revision: str
) -> str:
    """Revision mismatch dominates: stale evidence is never applicable."""
    if evidence_revision != subject_revision:
        return "stale"
    return {"true": "applicable", "false": "out_of_scope", "unknown": "unknown"}[
        contains(evidence_scope, request_scope)
    ]
