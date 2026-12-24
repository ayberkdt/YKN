"""Exact coverage of a target scope by the union of several evidence scopes (ADR-0021).

:func:`ykn.evidence.scope.contains` asks whether *one* evidence scope covers a request.
Two records over ``e in [0, 0.5]`` and ``e in [0.5, 0.9]`` together cover ``[0, 0.9]``,
but neither does alone; two records over ``[0, 0.3]`` and ``[0.6, 0.9]`` leave the hole
``(0.3, 0.6)``. :func:`union_coverage` decides such questions exactly, without sampling:

1. Each dimension of the target is cut into *pieces* at every bound and listed value any
   record states inside it. An ``interval`` (or a ``quantity`` interval) becomes its
   breakpoints, each a single-point piece, and the open intervals between them; a
   ``version_range`` becomes half-open ranges between consecutive version bounds; a
   ``set`` or ``points`` dimension becomes its listed values; ``any`` stays whole.
2. A record covers a piece (``true``), misses it (``false``) or cannot be compared with it
   (``unknown``), by the rules of :mod:`ykn.evidence.scope`: a record silent on a dimension
   is ``unknown``, tested points never cover an open piece, units are never converted, a
   version range and a number are different domains.
3. A cell (one piece per dimension) is covered when one record covers every piece of it.
   Records are combined only cell by cell, so a union never covers more than its members.

Because every bound is a breakpoint, a record covers an open piece either entirely or not
at all, and the decision is exact for closed intervals, listed values and version ranges.
:func:`parts` keeps, for every cell, which records cover it: a requirement that asks for
several kinds of evidence is decided part by part (ADR-0032).
Numbers are compared as the binary floats they are; no arithmetic is done on them.
Past :data:`MAX_CELLS` cells (or :data:`MAX_WORK` cell visits) the answer is ``unknown``:
a high-dimensional target is not decided by guessing (no convex hull, no sampling).

:func:`meets` answers whether a record's scope and the target share any case; the
scoped assurance profile uses it to tell a failure inside the target from one under
another operating condition. :func:`refutes` asks more: whether the *failing case* of a
record lies in the target (ADR-0022). A record that ran ``n = 1, 10, 100`` and failed says
that one of the three failed, not which.

Pure and standard-library only.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn.evidence.scope import (
    Scope,
    constraint_kind,
    contains,
    ends,
    number,
    parse_version,
    validate_scope,
    value_key,
)

__all__ = [
    "MAX_CELLS",
    "MAX_REGIONS",
    "MAX_WORK",
    "meets",
    "parts",
    "refutes",
    "region_text",
    "union_coverage",
]

#: Most cells one target is cut into before the answer is ``unknown``.
MAX_CELLS: Final = 65_536
#: Most cell visits (records times cells they touch) before the answer is ``unknown``.
MAX_WORK: Final = 2_000_000
#: Most uncovered or unknown regions listed in an answer (the counts are always exact).
MAX_REGIONS: Final = 16

_TRUE, _UNKNOWN, _FALSE = 2, 1, 0

# A piece is a tagged tuple:
#   ("point", x)                 the single number x
#   ("open", a, b)               the open interval (a, b), a < b
#   ("value", v)                 one listed value of a set or points dimension
#   ("versions", lo, hi)         versions lo <= v < hi; hi None means no upper end
#   ("any",)                     the whole dimension
Piece = tuple[Any, ...]


def _numbers_of(constraint: Mapping[str, Any], kind: str) -> list[Any]:
    """The listed values of a constraint that are numbers, as they are written."""
    return [v for v in constraint[kind] if not isinstance(value_key(v, kind), str)]


def _numbers_in(constraint: Mapping[str, Any] | None) -> list[Any]:
    """Bounds and listed numbers a record states on a numeric dimension, as they are written."""
    if constraint is None:
        return []
    kind = constraint_kind(constraint)
    if kind == "interval":
        return [constraint["interval"][0], constraint["interval"][1]]
    if kind == "quantity":
        return [constraint["quantity"]["interval"][0], constraint["quantity"]["interval"][1]]
    return _numbers_of(constraint, kind) if kind in ("points", "set") else []


def _numeric_pieces(bounds: Sequence[Any], cuts: Sequence[Any]) -> list[Piece]:
    lo, hi = ends(bounds)
    at: dict[Any, Any] = {lo: bounds[0]}  # each number once, as the first that states it does
    at.setdefault(hi, bounds[1])
    for cut in cuts:
        if lo < (value := number(cut)) < hi:
            at.setdefault(value, cut)
    points = [at[value] for value in sorted(at)]
    pieces: list[Piece] = []
    for index, point in enumerate(points):
        pieces.append(("point", point))
        if index + 1 < len(points):
            pieces.append(("open", point, points[index + 1]))
    return pieces


def _version_pieces(low: str, high: str | None, cuts: list[str]) -> list[Piece]:
    lo = parse_version(low)
    hi = None if high is None else parse_version(high)
    assert lo is not None
    inner = {}
    for cut in cuts:
        parsed = parse_version(cut)
        if parsed is not None and lo < parsed and (hi is None or parsed < hi):
            inner[parsed] = cut
    bounds = [low, *(inner[k] for k in sorted(inner))]
    return [
        ("versions", bounds[i], bounds[i + 1] if i + 1 < len(bounds) else high)
        for i in range(len(bounds))
    ]


def _pieces(target: Mapping[str, Any], records: Sequence[Mapping[str, Any] | None]) -> list[Piece]:
    """The pieces of one target dimension, cut at what the records state about it."""
    kind = constraint_kind(target)
    if kind == "any":
        return [("any",)]
    if kind in ("set", "points"):
        once: dict[Any, Any] = {}
        for value in target[kind]:
            once.setdefault(value_key(value, kind), value)
        return [("value", value) for value in once.values()]
    if kind == "version_range":
        low, high = target["version_range"]
        cuts = [
            bound
            for record in records
            if record is not None and constraint_kind(record) == "version_range"
            for bound in record["version_range"]
            if bound is not None
        ]
        return _version_pieces(low, high, cuts)
    if kind == "quantity":
        unit = target["quantity"]["unit"]
        cuts = [
            n
            for record in records
            if record is not None
            and constraint_kind(record) == "quantity"
            and record["quantity"]["unit"] == unit
            for n in _numbers_in(record)
        ]
        return _numeric_pieces(target["quantity"]["interval"], cuts)
    cuts = [
        n
        for record in records
        if record is not None and constraint_kind(record) in ("interval", "points", "set")
        for n in _numbers_in(record)
    ]
    return _numeric_pieces(target["interval"], cuts)


def _numeric_cover(piece: Piece, record: Mapping[str, Any], kind: str) -> int:
    if kind in ("interval", "quantity"):
        a, b = ends(record["interval"] if kind == "interval" else record["quantity"]["interval"])
        low, high = ends(piece[1:] if piece[0] == "open" else (piece[1], piece[1]))
        return _TRUE if a <= low and high <= b else _FALSE
    if piece[0] == "open":
        return _FALSE  # tested points never cover an interval
    return _TRUE if number(piece[1]) in {value_key(v, kind) for v in record[kind]} else _FALSE


def _covers(
    target_kind: str, target: Mapping[str, Any], piece: Piece, record: Mapping[str, Any] | None
) -> int:
    """Whether a record's constraint on one dimension covers one piece of the target."""
    if record is None:
        return _UNKNOWN  # silence is not coverage
    kind = constraint_kind(record)
    if kind == "any":
        return _TRUE
    if target_kind == "any":
        return _FALSE  # a restricted record never covers the whole dimension
    if target_kind in ("set", "points"):
        verdict = contains({"d": record}, {"d": {target_kind: [piece[1]]}})
        return {"true": _TRUE, "false": _FALSE}.get(verdict, _UNKNOWN)
    if target_kind == "version_range":
        if kind == "version_range":
            a, b = record["version_range"]
            low, high = piece[1], piece[2]
            low_ok = parse_version(a) <= parse_version(low)  # type: ignore[operator]
            if b is None:
                return _TRUE if low_ok else _FALSE
            high_ok = high is not None and parse_version(high) <= parse_version(b)  # type: ignore[operator]
            return _TRUE if low_ok and high_ok else _FALSE
        if kind in ("interval", "quantity"):
            return _UNKNOWN  # numbers and versions are different domains
        return _FALSE  # listed versions never cover a range of versions
    if target_kind == "quantity":
        if kind != "quantity" or record["quantity"]["unit"] != target["quantity"]["unit"]:
            return _UNKNOWN  # a unitless constraint, or another unit: never converted
        return _numeric_cover(piece, record, kind)
    # target interval
    if kind in ("version_range", "quantity"):
        return _UNKNOWN
    return _numeric_cover(piece, record, kind)


def _describe(name: str, piece: Piece) -> dict[str, Any]:
    tag = piece[0]
    if tag == "point":
        return {name: {"point": piece[1]}}
    if tag == "open":
        return {name: {"open_interval": [piece[1], piece[2]]}}
    if tag == "value":
        return {name: {"value": piece[1]}}
    if tag == "versions":
        return {name: {"versions_from": piece[1], "below": piece[2]}}
    return {name: {"any": True}}


def _cell_text(names: Sequence[str], cell: Sequence[Piece]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, piece in zip(names, cell, strict=True):
        out.update(_describe(name, piece))
    return out


def region_text(region: Mapping[str, Any]) -> str:
    """A region of an answer in words: ``x in (3, 5]``, ``backend = jax``, ``x = 4, y = 1``."""
    said = []
    for name in sorted(region):
        piece = region[name]
        tag = next(iter(piece))  # the ends of an interval and of versions come after it
        value = piece[tag]
        if tag == "interval":
            left, right = piece["closed"]
            text = f"in {'[' if left else '('}{value[0]}, {value[1]}{']' if right else ')'}"
        elif tag == "open_interval":
            text = f"in ({value[0]}, {value[1]})"
        elif tag == "versions_from":
            below = piece["below"]
            text = f"at version {value} or later" + (f" and below {below}" if below else "")
        else:
            text = "at any value" if tag == "any" else f"= {value}"
        said.append(f"{name} {text}")
    return ", ".join(said) or "every case"


def _joined(name: str, pieces: list[Piece], flags: list[bool]) -> list[dict[str, Any]]:
    """Runs of adjacent flagged numeric pieces of one dimension, as interval regions."""
    out: list[dict[str, Any]] = []
    index = 0
    while index < len(pieces):
        if not flags[index]:
            index += 1
            continue
        start = index
        while index + 1 < len(pieces) and flags[index + 1]:
            index += 1
        first, last = pieces[start], pieces[index]
        if first[0] == "point" and last[0] == "point" and start == index:
            out.append({name: {"point": first[1]}})
        else:
            lo = first[1]
            hi = last[2] if last[0] == "open" else last[1]
            out.append(
                {
                    name: {
                        "interval": [lo, hi],
                        "closed": [first[0] == "point", last[0] == "point"],
                    }
                }
            )
        index += 1
    return out


def union_coverage(target: Scope, scopes: Sequence[Scope]) -> dict[str, Any]:
    """Whether the union of ``scopes`` covers ``target``, decided exactly (module docstring).

    Returns ``decision`` (``"true"``, ``"false"`` or ``"unknown"``), the number of cells
    ``covered``, ``uncovered`` and ``unknown`` out of ``cells``, up to
    :data:`MAX_REGIONS` ``uncovered_regions`` and ``unknown_regions`` (adjacent pieces of a
    one-dimensional target joined into intervals whose ``closed`` flags say which ends
    belong to them), and ``limit``: a reason when the target was too large to decide,
    else ``None``. ``"false"`` means some cell is covered by no record and no cell is
    unknown. Malformed scopes raise :class:`ValueError`, as in :mod:`ykn.evidence.scope`.
    """
    validate_scope(target)
    for scope in scopes:
        validate_scope(scope)
    names = sorted(target)
    usable: list[Scope] = []
    vague: list[Scope] = []  # restrict a dimension the target leaves open: unknown at best
    for scope in scopes:
        extra = [n for n in scope if n not in target and constraint_kind(scope[n]) != "any"]
        (vague if extra else usable).append(scope)
    axes = [_pieces(target[name], [s.get(name) for s in usable + vague]) for name in names]
    cells = 1
    for axis in axes:
        cells *= len(axis)
    empty = {
        "covered": 0,
        "uncovered": 0,
        "unknown": cells,
        "cells": cells,
        "uncovered_regions": [],
        "unknown_regions": [],
    }
    if cells > MAX_CELLS:
        return {
            "decision": "unknown",
            **empty,
            "limit": f"the target splits into {cells} cells, more than {MAX_CELLS}",
        }
    kinds = [constraint_kind(target[name]) for name in names]
    covered: set[tuple[int, ...]] = set()
    maybe: set[tuple[int, ...]] = set()
    work = 0
    for scope, cap in [(s, _TRUE) for s in usable] + [(s, _UNKNOWN) for s in vague]:
        status = [
            [min(cap, _covers(kind, target[name], piece, scope.get(name))) for piece in axis]
            for name, kind, axis in zip(names, kinds, axes, strict=True)
        ]
        sure = [[i for i, s in enumerate(row) if s == _TRUE] for row in status]
        some = [[i for i, s in enumerate(row) if s >= _UNKNOWN] for row in status]
        # a vague record is capped as a whole: with a target of no dimension it has no piece
        # to cap, and its one cell would otherwise count as covered
        passes = ((sure, covered), (some, maybe)) if cap == _TRUE else ((some, maybe),)
        for found, into in passes:
            size = 1
            for row in found:
                size *= len(row)
            work += size
            if work > MAX_WORK:
                return {
                    "decision": "unknown",
                    **empty,
                    "limit": f"deciding the union needs more than {MAX_WORK} cell visits",
                }
            into.update(itertools.product(*found))
    maybe -= covered
    every = list(itertools.product(*(range(len(a)) for a in axes)))
    holes = [c for c in every if c not in covered and c not in maybe]
    unsure = [c for c in every if c in maybe]
    if len(names) == 1 and kinds[0] in ("interval", "quantity"):
        axis = axes[0]
        hole_set, unsure_set = set(holes), set(unsure)
        hole_regions = _joined(names[0], axis, [(i,) in hole_set for i in range(len(axis))])
        unsure_regions = _joined(names[0], axis, [(i,) in unsure_set for i in range(len(axis))])
    else:
        hole_regions = [_cell_text(names, [axes[d][i] for d, i in enumerate(c)]) for c in holes]
        unsure_regions = [_cell_text(names, [axes[d][i] for d, i in enumerate(c)]) for c in unsure]
    decision = "true" if not holes and not unsure else ("unknown" if unsure else "false")
    return {
        "decision": decision,
        "covered": len(covered),
        "uncovered": len(holes),
        "unknown": len(unsure),
        "cells": cells,
        "uncovered_regions": hole_regions[:MAX_REGIONS],
        "unknown_regions": unsure_regions[:MAX_REGIONS],
        "limit": None,
    }


def parts(target: Scope, scopes: Sequence[Scope]) -> dict[str, Any]:
    """The target cut into parts by which of ``scopes`` cover them (ADR-0032).

    Every case of the target lies in exactly one part, and each scope covers a part either
    whole or, for all this function can tell, not at all: a scope that only may cover a case
    (it is silent on a dimension, or states one the target leaves open) is not listed there.
    Returns ``parts``, each with ``by`` (the indices of the scopes that cover it, in order;
    empty for what none covers), its number of ``cells`` and up to :data:`MAX_REGIONS`
    ``regions``, and ``limit``: a reason when the target was too large to cut (``parts`` is
    then empty), else ``None``. Malformed scopes raise :class:`ValueError`.
    """
    validate_scope(target)
    for scope in scopes:
        validate_scope(scope)
    names = sorted(target)
    kinds = [constraint_kind(target[name]) for name in names]
    fit = [
        not any(n not in target and constraint_kind(scope[n]) != "any" for n in scope)
        for scope in scopes
    ]
    known = [scope for scope, ok in zip(scopes, fit, strict=True) if ok]
    axes = [_pieces(target[name], [s.get(name) for s in known]) for name in names]
    cells = 1
    for axis in axes:
        cells *= len(axis)
    if cells > MAX_CELLS:
        limit = f"the target splits into {cells} cells, more than {MAX_CELLS}"
        return {"parts": [], "limit": limit}
    by: dict[tuple[int, ...], list[int]] = {}
    work = 0
    for index, (scope, ok) in enumerate(zip(scopes, fit, strict=True)):
        if not ok:
            continue
        sure = [
            [
                i
                for i, piece in enumerate(axis)
                if _covers(kind, target[name], piece, scope.get(name)) == _TRUE
            ]
            for name, kind, axis in zip(names, kinds, axes, strict=True)
        ]
        size = 1
        for row in sure:
            size *= len(row)
        work += size
        if work > MAX_WORK:
            limit = f"cutting the target needs more than {MAX_WORK} cell visits"
            return {"parts": [], "limit": limit}
        for cell in itertools.product(*sure):
            by.setdefault(cell, []).append(index)
    groups: dict[tuple[int, ...], list[tuple[int, ...]]] = {}
    for cell in itertools.product(*(range(len(a)) for a in axes)):
        groups.setdefault(tuple(by.get(cell, ())), []).append(cell)
    line = len(names) == 1 and kinds[0] in ("interval", "quantity")
    out = []
    for covering, members in groups.items():
        if line:
            inside = set(members)
            regions = _joined(names[0], axes[0], [(i,) in inside for i in range(len(axes[0]))])
        else:
            regions = [
                _cell_text(names, [axes[d][i] for d, i in enumerate(cell)])
                for cell in members[:MAX_REGIONS]
            ]
        out.append({"by": list(covering), "cells": len(members), "regions": regions[:MAX_REGIONS]})
    return {"parts": out, "limit": None}


def _meets_dimension(target: Mapping[str, Any] | None, record: Mapping[str, Any] | None) -> str:
    """Whether a record's constraint and the target's share a value on one dimension."""
    if target is None:
        return "true"  # the target leaves the dimension open: every record value is in it
    if record is None:
        return "unknown"  # where the record ran is not stated
    tk, rk = constraint_kind(target), constraint_kind(record)
    if tk == "any" or rk == "any":
        return "true"
    numeric = ("interval", "points", "set")
    if tk == "quantity" or rk == "quantity":
        if tk != rk or target["quantity"]["unit"] != record["quantity"]["unit"]:
            return "unknown"
        (a, b), (c, d) = ends(target["quantity"]["interval"]), ends(record["quantity"]["interval"])
        return "true" if a <= d and c <= b else "false"
    if tk == "version_range" or rk == "version_range":
        if tk == rk:
            (a, b), (c, d) = target["version_range"], record["version_range"]
            pa, pb, pc, pd = (None if v is None else parse_version(v) for v in (a, b, c, d))
            below_b = pb is None or pc < pb  # type: ignore[operator]
            below_d = pd is None or pa < pd  # type: ignore[operator]
            return "true" if below_b and below_d else "false"
        listed = record if rk != "version_range" else target
        ranged = target if tk == "version_range" else record
        kind = constraint_kind(listed)
        if kind not in ("set", "points"):
            return "unknown"
        low, high = ranged["version_range"]
        parsed = [parse_version(v) for v in listed[kind]]
        if any(p is None for p in parsed):
            return "unknown"
        lo, hi = parse_version(low), None if high is None else parse_version(high)
        hit = any(lo <= p and (hi is None or p < hi) for p in parsed)  # type: ignore[operator]
        return "true" if hit else "false"
    if tk in numeric and rk in numeric:
        if tk == "interval" and rk == "interval":
            (a, b), (c, d) = ends(target["interval"]), ends(record["interval"])
            return "true" if a <= d and c <= b else "false"
        if tk == "interval" or rk == "interval":
            ranged = target if tk == "interval" else record
            listed = record if tk == "interval" else target
            lo, hi = ends(ranged["interval"])
            kind = constraint_kind(listed)
            keys = [value_key(v, kind) for v in listed[kind]]
            if any(lo <= key <= hi for key in keys if not isinstance(key, str)):
                return "true"
            return "unknown" if any(lo <= n <= hi for n in _read(keys)) else "false"
        here, there = ({value_key(v, k) for v in c[k]} for c, k in ((target, tk), (record, rk)))
        if here & there:
            return "true"
        return "unknown" if _read(here) & there or here & _read(there) else "false"
    return "unknown"


def _read(keys: Iterable[Any]) -> set[Any]:
    """The numbers that the texts among ``keys`` write.

    A set holds them as text, so they show no case. A failure must not be missed for that.
    """
    return {number(key) for key in keys if isinstance(key, str)} - {None}


def meets(target: Scope, scope: Scope) -> str:
    """``"true"`` if ``scope`` and ``target`` share a case, ``"false"`` if they cannot,
    ``"unknown"`` when it cannot be decided (a dimension the record does not state, another
    unit, numbers against versions). Malformed scopes raise :class:`ValueError`.
    """
    validate_scope(target)
    validate_scope(scope)
    answers = [
        _meets_dimension(target.get(n), scope.get(n)) for n in sorted(set(target) | set(scope))
    ]
    if "false" in answers:
        return "false"
    return "true" if all(a == "true" for a in answers) else "unknown"


def refutes(target: Scope, scope: Scope) -> str:
    """Whether a failure recorded over ``scope`` is a failure inside ``target`` (ADR-0022).

    A claim is a statement about every case of its target, so one failing case in it refutes
    the claim. A failing record says that some case of its scope failed, not which one:

    - ``"true"`` when every case it ran lies in the target (wherever it failed, it failed
      inside), or when its scope contains the whole target (the rule for every record before
      ADR-0022, kept for a record over more than the target);
    - ``"false"`` when its scope and the target share no case (:func:`meets`);
    - ``"unknown"`` otherwise: the two overlap only in part, or a dimension of the target is
      not stated, is in another unit or is in another domain.

    A dimension the target leaves open holds every value. Malformed scopes raise
    :class:`ValueError`.
    """
    if meets(target, scope) == "false":
        return "false"
    if contains(scope, target) == "true":
        return "true"
    inside = all(
        name in scope and contains({name: constraint}, {name: scope[name]}) == "true"
        for name, constraint in target.items()
    )
    return "true" if inside else "unknown"
