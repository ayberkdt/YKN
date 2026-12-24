"""Conservative scope containment (provenance/04_evidence.md, "Kapsam cebiri").

The module is in the lowest layer because contracts, claims and evidence all state scopes
(ADR-0041). The evidence layer offers it as :mod:`ykn.evidence.scope`.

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

Decimals (ADR-0042). A record holds no binary floating point number (ADR-0004), so a number
that is not an integer is a decimal string with a point or an exponent: ``"0.1"``,
``"1.5e-7"``. In ``points`` and as the end of a range such a string is the number it writes,
exactly. In a ``set`` it is text, because ``"1.1"`` and ``"1.10"`` may be versions, and a string
of digits alone is text everywhere. A float is the number that it is written as: ``0.1`` is one
tenth. :func:`plain` writes the floats of an author the way a record does.

Ported from ``prototypes/scope.py`` (ROADMAP P3.2).
"""

from __future__ import annotations

import json
import math
import numbers
import re
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

__all__ = [
    "DECIMAL_PATTERN",
    "KINDS",
    "MAX_DIMENSIONS",
    "MAX_LISTED",
    "MAX_NAME",
    "UNIT_PATTERN",
    "VERSION_PATTERN",
    "InvalidUnit",
    "Scope",
    "applicability",
    "constraint_kind",
    "contains",
    "ends",
    "number",
    "parse_version",
    "plain",
    "range_of",
    "scenario_text",
    "too_large",
    "validate_scope",
    "value_key",
    "written",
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

#: A number that is no JSON integer, as a record writes it: it has a point or an exponent.
DECIMAL_PATTERN: Final = r"^-?(0|[1-9][0-9]{0,19})(\.[0-9]{1,40}(e-?[0-9]{1,3})?|e-?[0-9]{1,3})$"

#: What a scope in a record, a claim or a contract may hold (``schemas/evidence.schema.json``).
MAX_DIMENSIONS: Final = 32
MAX_NAME: Final = 80
MAX_LISTED: Final[Mapping[str, int]] = {"set": 256, "points": 4096}

_VERSION: Final = re.compile(VERSION_PATTERN)
_UNIT: Final = re.compile(UNIT_PATTERN)
_DECIMAL: Final = re.compile(DECIMAL_PATTERN)
_MAX_UNIT: Final = 40
#: An integral float below this is written as an integer, a larger one as a decimal: ``"1e22"``.
_WHOLE: Final = 10**16


class InvalidUnit(ValueError):
    """A quantity constraint names a unit outside the unit grammar (``SE4008``)."""


def number(value: object) -> int | Fraction | None:
    """The number that ``value`` is or writes, exactly, or ``None`` for anything else.

    ``bool`` is excluded (``True == 1``), and so are NaN and the infinities, which JSON cannot
    carry and for which equality is not meaningful here.
    """
    if isinstance(value, int):
        return None if isinstance(value, bool) else value
    if isinstance(value, float):
        exact = Fraction(float.__repr__(value)) if math.isfinite(value) else None
    elif isinstance(value, str) and _DECIMAL.fullmatch(value) is not None:
        exact = Fraction(value)
    else:
        exact = None
    return exact.numerator if exact is not None and exact.denominator == 1 else exact


def written(value: Any) -> Any:
    """``value`` as a record writes it: a float as a JSON integer or a decimal string.

    The digits are the shortest that give the float back, so ``0.1`` is ``"0.1"``. A decimal
    string gets the same spelling, and a number of another library is a number too. Any other
    value is returned as it is.
    """
    if isinstance(value, numbers.Real) and not isinstance(value, int | float | numbers.Rational):
        value = float(value)
    if isinstance(value, numbers.Integral) and not isinstance(value, int):
        return int(value)
    if isinstance(value, float) and math.isfinite(value):
        exact = Decimal(float.__repr__(value))
    elif isinstance(value, str) and _DECIMAL.fullmatch(value) is not None:
        exact = Decimal(value)
    else:
        return value
    if abs(exact) < _WHOLE and exact == int(exact):
        return int(exact)
    sign, digits, exponent = exact.as_tuple()
    assert isinstance(exponent, int)
    text = "".join(map(str, digits)).lstrip("0")
    kept = text.rstrip("0")
    exponent += len(text) - len(kept)
    power = len(kept) + exponent - 1  # the exponent of the scientific notation
    head = "-" if sign else ""
    if not -5 < power < 16:
        rest = f".{kept[1:]}" if len(kept) > 1 else ""
        return f"{head}{kept[0]}{rest}e{power}"
    if power < 0:
        return f"{head}0.{'0' * (-power - 1)}{kept}"
    return f"{head}{kept[: power + 1]}.{kept[power + 1 :]}"


def plain(scope: Mapping[str, Any]) -> dict[str, Any]:
    """``scope`` with the numbers of its author written as a record writes them.

    Floats become integers or decimal strings, and decimal strings of ``points`` and of a range
    get the spelling of :func:`written`. A ``set`` of numbers that has a float among them becomes
    ``points``, which lists cases just as well and keeps them numbers. What is malformed stays
    so, for :func:`validate_scope` to refuse.
    """
    return {name: _plain(constraint) for name, constraint in scope.items()}


def _plain(constraint: Any) -> Any:
    if not isinstance(constraint, Mapping) or len(constraint) != 1:
        return constraint
    ((kind, value),) = constraint.items()
    if kind == "quantity" and isinstance(value, Mapping):
        return {kind: {**value, **_plain({k: v for k, v in value.items() if k == "interval"})}}
    if kind not in ("points", "interval", "set") or not isinstance(value, list | tuple):
        return constraint
    if kind == "set":
        kept = [v if isinstance(v, str) else written(v) for v in value]
        texts = any(isinstance(v, str) for v in value)
        return {kind if texts or not any(isinstance(v, str) for v in kept) else "points": kept}
    return {kind: [written(v) for v in value]}


def _numbers(values: Sequence[Any]) -> list[int | Fraction] | None:
    """The numbers of ``values``, or ``None`` when one of them is none."""
    found = [number(v) for v in values]
    return None if None in found else [n for n in found if n is not None]


def parse_version(text: object) -> tuple[int, ...] | None:
    """The comparable form of a release version, or ``None`` if ``text`` is not one."""
    if not isinstance(text, str) or _VERSION.fullmatch(text) is None:
        return None
    parts = [int(p) for p in text.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _interval(value: object, what: str) -> None:
    found = _numbers(value) if isinstance(value, list | tuple) and len(value) == 2 else None
    if found is None:
        raise ValueError(f"{what} is a pair of finite numbers")
    if not found[0] <= found[1]:
        raise ValueError(f"{what} bounds are ordered")


def ends(pair: Sequence[Any]) -> tuple[Any, Any]:
    """The bounds of a validated interval as numbers to compare."""
    low, high = pair
    return number(low), number(high)


def _within(outer: Sequence[Any], inner: Sequence[Any]) -> bool:
    """Whether one validated pair of bounds lies in another."""
    (a, b), (low, high) = ends(outer), ends(inner)
    return bool(a <= low and high <= b)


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
    elif not all(isinstance(v, str) or number(v) is not None for v in value):
        raise ValueError(f"'{kind}' holds strings and finite numbers only")
    return kind


def range_of(constraint: Mapping[str, Any]) -> list[Any] | None:
    """The ends of a constraint that no tested value covers, or ``None``.

    That is a ``quantity`` or an ``interval`` of more than one value (:func:`contains`).
    """
    if "quantity" in constraint:
        return list(constraint["quantity"]["interval"])
    if "interval" in constraint:
        low, high = ends(constraint["interval"])
        return None if low == high else list(constraint["interval"])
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


def too_large(scope: Scope) -> str | None:
    """Which limit a well-formed scope passes, or ``None``."""
    if len(scope) > MAX_DIMENSIONS:
        return f"a scope has at most {MAX_DIMENSIONS} dimensions"
    for name, constraint in scope.items():
        if len(name) > MAX_NAME:
            return f"a dimension name has at most {MAX_NAME} characters"
        for kind, most in MAX_LISTED.items():
            if len(constraint.get(kind, ())) > most:
                return f"'{kind}' lists at most {most} values: {name}"
    return None


def value_key(value: Any, kind: str) -> int | Fraction | str | None:
    """What a value listed by ``kind`` (``set`` or ``points``) is compared by.

    A number, or else a text: numbers compare by value (``1 == 1.0``), and text never equals a
    number. A string of a ``set`` is text whatever it reads like (module docstring).
    """
    found = None if kind == "set" and isinstance(value, str) else number(value)
    return found if found is not None else value if isinstance(value, str) else None


def _covers(ev: Mapping[str, Any], kind: str, wanted: Iterable[int | Fraction | str | None]) -> str:
    """Whether the values that a constraint lists hold all of ``wanted``."""
    held = {value_key(v, kind) for v in ev[kind]}
    return "true" if held.issuperset(wanted) else "false"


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
        inside = _within(ev["quantity"]["interval"], req["quantity"]["interval"])
        return "true" if inside else "false"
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
            return "true" if _within(ev["interval"], (lo, hi)) else "false"
        if ev_kind == "version_range":
            return "unknown"
        if number(lo) == number(hi):
            return _covers(ev, ev_kind, [number(lo)])
        return "false"  # discrete evidence never covers a continuous interval
    wanted = list(req[req_kind])
    if ev_kind == "interval":
        if any(isinstance(value_key(v, req_kind), str) for v in wanted):
            return "unknown"  # text against numbers
        return "true" if all(_within(ev["interval"], (v, v)) for v in wanted) else "false"
    if ev_kind == "version_range":
        low, high = ev["version_range"]
        answers = [_in_versions(v, low, high) for v in wanted]
        if False in answers:
            return "false"
        return "true" if all(a is True for a in answers) else "unknown"
    return _covers(ev, ev_kind, [value_key(v, req_kind) for v in wanted])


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
