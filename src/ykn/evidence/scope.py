"""Conservative scope containment (provenance/04_evidence.md, "Kapsam cebiri").

A scope maps a dimension name to exactly one constraint:

==================================================  ====================================
constraint                                          meaning
==================================================  ====================================
``{"any": true}``                                   every value of the dimension
``{"set": [...]}``                                  exact discrete membership
``{"interval": [lo, hi]}``                          closed numeric interval, backed by a
                                                    theorem or a verified enclosure
``{"points": [...]}``                               tested points; never covers a
                                                    continuous interval
``{"version_range": [lo, hi]}``                     release versions ``lo <= v < hi``;
                                                    ``hi`` may be ``null`` (no upper end)
``{"quantity": {"interval": [lo, hi], "unit": u}}``  closed interval in unit ``u``
==================================================  ====================================

:func:`contains` answers whether the evidence scope covers every case the
request asks about, as ``"true"``, ``"false"`` or ``"unknown"``. Malformed
input is never widened: it raises :class:`ValueError` (a malformed unit raises
the subclass :class:`InvalidUnit`, diagnostic ``SE4008``).

Version ranges (added in P3.2). A version is a release segment
``N(.N)*`` of decimal integers, compared numerically with trailing zeros
ignored (``1.2 == 1.2.0``); pre-release, post-release and local versions are
not expressible and a bound written that way is rejected. A requested value
that is not such a version gives ``unknown``. A discrete constraint never
covers a version range, a version range and a numeric interval are different
domains (``unknown``), and so are a version range and a quantity.

Quantities (added in P3.3 for the invalid-unit diagnostic). Units are compared
as written: no conversion is attempted, so ``m`` against ``km`` is ``unknown``,
never a guessed answer. A unit follows a small grammar of symbols, ``^`` and
signed integer exponents joined by ``.``, ``*`` or ``/`` (``m``, ``m/s^2``,
``kg.m^2``, ``1``); anything else is an invalid unit.

Ported from ``prototypes/scope.py`` (ROADMAP P3.2).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

__all__ = [
    "KINDS",
    "UNIT_PATTERN",
    "VERSION_PATTERN",
    "InvalidUnit",
    "Scope",
    "applicability",
    "constraint_kind",
    "contains",
    "parse_version",
    "range_of",
    "scenario_text",
    "validate_scope",
]

Scope = Mapping[str, Mapping[str, Any]]

#: Constraint kinds, in the order of the table above.
KINDS: Final = ("any", "set", "interval", "points", "version_range", "quantity")

#: A release version: decimal integers joined by dots.
VERSION_PATTERN: Final = r"^[0-9]{1,9}(\.[0-9]{1,9}){0,9}$"
#: A unit: symbols with optional integer exponents joined by ``.``, ``*`` or ``/``; or ``1``.
UNIT_PATTERN: Final = (
    r"^(1|[A-Za-z]{1,12}(\^?-?[0-9]{1,2})?([./*][A-Za-z]{1,12}(\^?-?[0-9]{1,2})?){0,7})$"
)

_VERSION: Final = re.compile(VERSION_PATTERN)
_UNIT: Final = re.compile(UNIT_PATTERN)
_MAX_UNIT: Final = 40


class InvalidUnit(ValueError):
    """A quantity constraint names a unit outside the unit grammar (``SE4008``)."""


def _numeric(values: Sequence[Any]) -> bool:
    """Finite int or float. ``bool`` is excluded (``True == 1``), and so are NaN and

    infinities, which JSON cannot carry and for which equality is not meaningful here.
    """
    return all(
        isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in values
    )


def parse_version(text: object) -> tuple[int, ...] | None:
    """The comparable form of a release version, or ``None`` if ``text`` is not one."""
    if not isinstance(text, str) or _VERSION.fullmatch(text) is None:
        return None
    parts = [int(p) for p in text.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _interval(value: object, what: str) -> tuple[float, float]:
    if not isinstance(value, list | tuple) or len(value) != 2 or not _numeric(list(value)):
        raise ValueError(f"{what} is a pair of finite numbers")
    if not value[0] <= value[1]:
        raise ValueError(f"{what} bounds are ordered")
    return value[0], value[1]


def constraint_kind(constraint: object) -> str:
    """Validate one constraint and return its kind; malformed input is never widened."""
    if not isinstance(constraint, Mapping):
        raise ValueError(f"a constraint is a mapping: {constraint!r}")
    kinds = [k for k in KINDS if k in constraint]
    if len(kinds) != 1 or len(constraint) != 1:
        raise ValueError(f"a constraint has exactly one kind: {constraint!r}")
    kind = kinds[0]
    value = constraint[kind]
    if kind == "any":
        if value is not True:
            raise ValueError("'any' admits only the value true; omit the dimension otherwise")
    elif kind == "interval":
        _interval(value, "an interval")
    elif kind == "version_range":
        if not isinstance(value, list | tuple) or len(value) != 2:
            raise ValueError("a version_range is a pair [lowest, above] of versions")
        low, high = value
        if parse_version(low) is None:
            raise ValueError(f"version_range lower bound is not a release version: {low!r}")
        if high is not None:
            if parse_version(high) is None:
                raise ValueError(f"version_range upper bound is not a release version: {high!r}")
            if not parse_version(low) < parse_version(high):  # type: ignore[operator]
                raise ValueError("version_range is empty: the lower bound is not below the upper")
    elif kind == "quantity":
        if not isinstance(value, Mapping) or set(value) != {"interval", "unit"}:
            raise ValueError("a quantity is {'interval': [lo, hi], 'unit': unit}")
        _interval(value["interval"], "a quantity interval")
        unit = value["unit"]
        if not isinstance(unit, str) or len(unit) > _MAX_UNIT or _UNIT.fullmatch(unit) is None:
            raise InvalidUnit(f"invalid unit {unit!r}")
    elif not isinstance(value, list | tuple) or not value:
        raise ValueError(f"'{kind}' is a nonempty list of values")
    elif not all(isinstance(v, str) or _numeric([v]) for v in value):
        raise ValueError(f"'{kind}' holds strings and finite numbers only")
    return kind


def range_of(constraint: Mapping[str, Any]) -> list[Any] | None:
    """The ends of a constraint that no tested value covers, or ``None``.

    That is a ``quantity`` or an ``interval`` of more than one value (:func:`contains`).
    """
    if "quantity" in constraint:
        return list(constraint["quantity"]["interval"])
    if "interval" in constraint and constraint["interval"][0] < constraint["interval"][1]:
        return list(constraint["interval"])
    return None


def scenario_text(scope: Mapping[str, Any]) -> str:
    """A scope in one line: ``n=3, x interval [0, 9]``, or ``(whole scope)`` when it is empty."""
    if not scope:
        return "(whole scope)"
    parts = []
    for name, constraint in scope.items():
        kind, value = next(iter(constraint.items()))
        if kind in ("set", "points") and isinstance(value, list | tuple) and len(value) == 1:
            parts.append(f"{name}={value[0]}")
        else:
            parts.append(f"{name} {kind} {json.dumps(value)}")
    return ", ".join(parts)


def validate_scope(scope: object) -> None:
    """Raise :class:`ValueError` unless ``scope`` maps names to well-formed constraints."""
    if not isinstance(scope, Mapping):
        raise ValueError("a scope is a mapping from dimension names to constraints")
    for name, constraint in scope.items():
        if not isinstance(name, str) or not name:
            raise ValueError(f"a dimension name is a nonempty string: {name!r}")
        constraint_kind(constraint)


def _member(value: object, values: Sequence[Any]) -> bool:
    # Numbers compare by value (1 == 1.0); a string never equals a number.
    if isinstance(value, str):
        return any(isinstance(v, str) and v == value for v in values)
    return any(not isinstance(v, str) and v == value for v in values)


def _in_versions(value: object, low: str, high: str | None) -> bool | None:
    version = parse_version(value)
    if version is None:
        return None
    lo = parse_version(low)
    assert lo is not None
    if version < lo:
        return False
    return high is None or version < parse_version(high)  # type: ignore[operator]


def _dimension(ev: Mapping[str, Any] | None, req: Mapping[str, Any] | None) -> str:
    ev_kind = None if ev is None else constraint_kind(ev)  # both sides are validated first
    req_kind = None if req is None else constraint_kind(req)
    if ev is None or ev_kind is None:
        return "unknown"  # the evidence is silent on this dimension
    if ev_kind == "any":
        return "true"
    if req is None or req_kind is None:
        return "unknown"  # the request did not restrict what the evidence restricts
    if req_kind == "any":
        return "false"
    if ev_kind == "quantity" or req_kind == "quantity":
        if ev_kind != req_kind:
            return "unknown"  # a unitless constraint and a quantity: different domains
        if ev["quantity"]["unit"] != req["quantity"]["unit"]:
            return "unknown"  # no unit conversion is attempted
        a, b = ev["quantity"]["interval"]
        lo, hi = req["quantity"]["interval"]
        return "true" if a <= lo and hi <= b else "false"
    if req_kind == "version_range":
        if ev_kind == "version_range":
            a, b = ev["version_range"]
            lo, hi = req["version_range"]
            low_ok = parse_version(a) <= parse_version(lo)  # type: ignore[operator]
            if b is None:
                return "true" if low_ok else "false"
            high_ok = hi is not None and parse_version(hi) <= parse_version(b)  # type: ignore[operator]
            return "true" if low_ok and high_ok else "false"
        if ev_kind == "interval":
            return "unknown"  # numbers and versions are different domains
        return "false"  # discrete evidence never covers a range of versions
    if req_kind == "interval":
        lo, hi = req["interval"]
        if ev_kind == "interval":
            a, b = ev["interval"]
            return "true" if a <= lo and hi <= b else "false"
        if ev_kind == "version_range":
            return "unknown"
        if lo == hi:
            return "true" if _member(lo, ev[ev_kind]) else "false"
        return "false"  # discrete evidence never covers a continuous interval
    wanted = list(req[req_kind])
    if ev_kind == "interval":
        if not _numeric(wanted):
            return "unknown"
        a, b = ev["interval"]
        return "true" if all(a <= v <= b for v in wanted) else "false"
    if ev_kind == "version_range":
        low, high = ev["version_range"]
        answers = [_in_versions(v, low, high) for v in wanted]
        if False in answers:
            return "false"
        return "true" if all(a is True for a in answers) else "unknown"
    return "true" if all(_member(v, ev[ev_kind]) for v in wanted) else "false"


def contains(evidence: Scope, request: Scope) -> str:
    """``"true"`` if the evidence scope covers the request on every dimension,

    ``"false"`` if it fails on one, ``"unknown"`` otherwise. A dimension the
    evidence does not mention is ``unknown``: silence is not coverage.
    """
    validate_scope(evidence)
    validate_scope(request)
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
    evidence_scope: Scope,
    request_scope: Scope,
    *,
    evidence_revision: str | None,
    subject_revision: str | None,
) -> str:
    """Revision mismatch dominates: stale evidence is never applicable.

    A revision that is not known on either side (``None``) cannot be compared;
    such evidence is ``unknown``, never ``applicable``.
    """
    if evidence_revision is None or subject_revision is None:
        validate_scope(evidence_scope)
        validate_scope(request_scope)
        return "unknown"
    if evidence_revision != subject_revision:
        return "stale"
    return {"true": "applicable", "false": "out_of_scope", "unknown": "unknown"}[
        contains(evidence_scope, request_scope)
    ]
