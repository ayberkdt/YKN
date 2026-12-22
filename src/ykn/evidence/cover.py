"""From values at points to a range: the ``cover`` study (ADR-0035).

A test at points shows its claim at those points and nowhere between them (SSS-PRV-006). A
bound on how fast the tested quantity can change closes the gap. Let ``m(x)`` be a *margin*,
how far the property is from failing at ``x`` (negative where it is broken), and let

    |m(x) - m(y)| <= sum_k L_k |x_k - y_k|        for all x, y in the box

with the declared *slopes* ``L_k``. A margin ``m(p)`` found at ``p`` then keeps the property
at every ``x`` with ``sum_k L_k |x_k - p_k| <= m(p)``: the inequality with which Lipschitz
optimization bounds a value it has not seen (Malherbe and Vayatis, arXiv:1703.02628, section
3.1), read from below and with one slope per dimension. When these neighbourhoods leave no
point of the box out, the property holds in the whole box.

The audit decides the covering in exact arithmetic from the recorded points and margins:

- each coordinate is multiplied by its slope, so that every neighbourhood is a ball of the
  1-norm with the margin as its radius, and all numbers become integers;
- in one dimension the balls are closed intervals and are swept from the low end;
- in more dimensions the box is halved along its longest scaled side until each piece lies in
  one ball. A piece whose centre lies in no ball is a hole. A covering with no slack at all
  may stay undecided; the study is then not verified, never assumed.

The margins are floating-point results, so the study also states ``evaluation_error``, a
bound on ``|computed - exact|`` (``0`` says that they are exact). It is taken off every
margin, and only a margin below ``-evaluation_error`` is a counterexample.

What the audit cannot decide is whether the slopes and that bound are right. The study says in
``slope_basis`` where the slopes come from; without it, or without ``evaluation_error``, the
verdict is ``conditional``. The points can refute them, and have to try: in every dimension two
points must differ in that dimension alone, and two margins further apart than the slopes and
the evaluation error allow make the study fail. Every pair is compared up to 300 points, above
that each point with its nearest ones in every dimension.

Fields: ``statement``, ``box`` (name to ``[low, high]``), ``slopes`` (name to a number, zero
for a dimension the margin does not depend on), ``slope_basis``, ``evaluation_error`` and
``points``, each with ``at`` (name to value) and ``margin`` (``null`` when it was not a finite
number, which counts as a failure).

:func:`refinement` chooses the points: the centre of the box, both ends of every dimension
through it, and then the centres of the pieces of the box, halved in the same way and the
large ones first, until the margin at the centre of each piece reaches its corners.

Pure and standard-library only.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections import deque
from collections.abc import Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.studybase import ASSUMPTIONS, Invalid, number, rows, text

__all__ = ["MAX_POINTS", "judge_cover", "refinement"]

#: Most points of one study.
MAX_POINTS: Final = 4096
_MAX_AXES: Final = 8
#: Most pieces the box is halved into, and most comparisons of a piece with a ball.
_MAX_PIECES: Final = 100_000
_MAX_CHECKS: Final = 1_000_000
#: Halvings of one side that stay exact in the integers of the audit.
_HALVINGS: Final = 60
#: Up to this many points every pair is compared with the slopes, above it near ones.
_ALL_PAIRS: Final = 300
_NEIGHBOURS: Final = 6
#: Counterexamples listed in the values, worst first.
_LISTED: Final = 5

Box = tuple[tuple[Fraction, Fraction], ...]


def _longest(sides: Iterable[Fraction | int]) -> int:
    """The index of the longest side, the first one of equals."""
    listed = list(sides)
    return listed.index(max(listed))


def _halves(box: Sequence[tuple[Any, Any]], axis: int, middle: Any) -> tuple[Any, Any]:
    low, high = box[axis]
    left, right = list(box), list(box)
    left[axis], right[axis] = (low, middle), (middle, high)
    return tuple(left), tuple(right)


def _read_box(box: object, slopes: object) -> tuple[list[str], Box, list[Fraction]]:
    """The names in order, the ends and the slopes, as the exact values of the numbers."""
    if not isinstance(box, Mapping) or not 1 <= len(box) <= _MAX_AXES:
        raise Invalid(f"box must name 1 to {_MAX_AXES} ranges")
    if not isinstance(slopes, Mapping) or set(slopes) != set(box):
        raise Invalid("slopes must give one number for every range of the box")
    names, sides, rates = [], [], []
    for name in sorted(box):
        ends = box[name]
        if not isinstance(ends, list | tuple) or len(ends) != 2:
            raise Invalid(f"box.{name} must be [low, high]")
        low, high = (Fraction(number(end, f"box.{name}")) for end in ends)
        rate = Fraction(number(slopes[name], f"slopes.{name}"))
        if low >= high:
            raise Invalid(f"box.{name} must have low < high")
        if rate < 0:
            raise Invalid(f"slopes.{name} must not be negative")
        names.append(name)
        sides.append((low, high))
        rates.append(rate)
    return names, tuple(sides), rates


def refinement(
    box: Mapping[str, Any], slopes: Mapping[str, Any], evaluation_error: float
) -> Generator[dict[str, float], float, int]:
    """The points at which the margin has to be known, given the margins so far.

    Yields a point and is sent its margin. Returns how many points it asked for once their
    neighbourhoods cover the box. It never ends where the margin stays too small: the caller
    sets a limit.
    """
    names, whole, rates = _read_box(box, slopes)
    error = Fraction(number(evaluation_error, "evaluation_error"))
    waiting = deque([whole])
    asked = 0
    while waiting:
        piece = waiting.popleft()
        point = [min(max(float((low + high) / 2), float(low)), float(high)) for low, high in piece]
        margin = yield dict(zip(names, point, strict=True))
        asked += 1
        if piece is whole:  # the ends test the slopes, and a property often fails at one first
            for name, ends in zip(names, whole, strict=True):
                for end in ends:
                    yield {**dict(zip(names, point, strict=True)), name: float(end)}
                    asked += 1
        corner = sum(
            rate * max(Fraction(x) - low, high - Fraction(x))
            for rate, (low, high), x in zip(rates, piece, point, strict=True)
        )
        if math.isfinite(margin) and Fraction(margin) - error >= corner:
            continue
        axis = _longest(rate * (high - low) for rate, (low, high) in zip(rates, piece, strict=True))
        low, high = piece[axis]
        waiting.extend(_halves(piece, axis, (low + high) / 2))
    return asked


@dataclass(frozen=True)
class _Scaled:
    """The study in integers: coordinates times slopes, and margins less the error."""

    box: tuple[tuple[int, int], ...]
    centres: list[tuple[int, ...]]
    reach: list[int]
    unit: Fraction  # what one integer step is worth


def _scaled(
    box: Box,
    rates: Sequence[Fraction],
    points: Sequence[Sequence[Fraction]],
    reach: Sequence[Fraction],
) -> _Scaled:
    sides = [(rate * low, rate * high) for rate, (low, high) in zip(rates, box, strict=True)]
    centres = [[rate * x for rate, x in zip(rates, point, strict=True)] for point in points]
    every = itertools.chain(*sides, *centres, reach)
    # a float is an integer over a power of two, so the largest denominator clears them all
    scale = max(value.denominator for value in every) << _HALVINGS

    def whole(value: Fraction) -> int:
        return int(value * scale)

    return _Scaled(
        tuple((whole(low), whole(high)) for low, high in sides),
        [tuple(whole(x) for x in centre) for centre in centres],
        [whole(r) for r in reach],
        Fraction(1, scale),
    )


def _swept(found: _Scaled) -> int | None:
    """One dimension: the middle of the first gap between the intervals, or ``None``."""
    ((low, high),) = found.box
    reached = low - 1  # nothing is held yet, not even the low end
    for left, right in sorted(
        (c - r, c + r) for (c,), r in zip(found.centres, found.reach, strict=True) if r >= 0
    ):
        if left > max(reached, low):
            return (max(reached, low) + min(left, high)) // 2
        if right >= low:
            reached = max(reached, right)
        if reached >= high:
            return None
    return (max(reached, low) + high) // 2


class _Undecided(Exception):
    """The covering has too little slack to be decided within the limits."""


def _uncovered(found: _Scaled) -> tuple[int, ...] | None:
    """A scaled point of the box that no ball holds, or ``None``; may raise ``_Undecided``."""
    if len(found.box) == 1:
        hole = _swept(found)
        return None if hole is None else (hole,)
    # how deep a point lies in its best ball changes by at most the distance, so the piece that
    # may hold the least deep point comes first: a hole is found before places without slack
    serial = itertools.count()
    waiting = [(0, next(serial), found.box, [i for i, r in enumerate(found.reach) if r >= 0])]
    pieces = checks = 0
    while waiting:
        _, _, piece, near = heapq.heappop(waiting)
        pieces += 1
        checks += len(near)
        if pieces > _MAX_PIECES or checks > _MAX_CHECKS:
            raise _Undecided
        middle = tuple((low + high) // 2 for low, high in piece)
        kept, depth = [], -1
        for i in near:
            reach = found.reach[i]
            nearest = farthest = away = 0
            for (low, high), c, m in zip(piece, found.centres[i], middle, strict=True):
                nearest += max(low - c, c - high, 0)
                farthest += max(c - low, high - c)
                away += abs(m - c)
            if farthest <= reach:
                break
            if nearest <= reach:
                kept.append(i)
                depth = max(depth, reach - away)
        else:
            if depth < 0:
                return middle
            axis = _longest(high - low for low, high in piece)
            low, high = piece[axis]
            if high - low < 2:
                raise _Undecided
            least = depth - sum(high - m for (_, high), m in zip(piece, middle, strict=True))
            for half in _halves(piece, axis, middle[axis]):
                heapq.heappush(waiting, (least, next(serial), half, kept))
    return None


def _steepest(found: _Scaled, slack: Fraction) -> tuple[float, tuple[int, int] | None]:
    """The largest share of the slopes that two margins use, and a pair that breaks them."""
    count = len(found.centres)
    pairs: Iterable[tuple[int, int]]
    if count <= _ALL_PAIRS:
        pairs = itertools.combinations(range(count), 2)
    else:
        near: set[tuple[int, int]] = set()
        for axis in range(len(found.box)):
            order = sorted(range(count), key=lambda i: found.centres[i][axis])
            for place, i in enumerate(order):
                near.update(
                    (min(i, j), max(i, j)) for j in order[place + 1 : place + 1 + _NEIGHBOURS]
                )
        pairs = sorted(near)
    allowance = slack / found.unit
    worst = 0.0
    for i, j in pairs:
        apart = sum(abs(a - b) for a, b in zip(found.centres[i], found.centres[j], strict=True))
        excess = abs(found.reach[i] - found.reach[j]) - allowance
        if excess > apart:
            return (float(excess / apart) if apart else math.inf), (i, j)
        if apart:
            worst = max(worst, float(excess / apart))
    return worst, None


def _untested(names: Sequence[str], points: Sequence[Sequence[Fraction]]) -> list[str]:
    """The dimensions in which no two points differ alone: nothing could refute their slopes."""
    out = []
    for axis, name in enumerate(names):
        lines: dict[tuple[Fraction, ...], set[Fraction]] = {}
        for point in points:
            lines.setdefault((*point[:axis], *point[axis + 1 :]), set()).add(point[axis])
        if all(len(values) < 2 for values in lines.values()):
            out.append(name)
    return out


def _said(point: Mapping[str, float]) -> str:
    return ", ".join(f"{name} = {value:.6g}" for name, value in point.items())


def judge_cover(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Why the points do not show the property in the whole box, and the computed values."""
    statement = text(study, "statement")
    names, box, rates = _read_box(study.get("box"), study.get("slopes"))
    unstated = []
    if study.get("slope_basis") is None:
        unstated.append("slope_basis does not say where the bounds on the slopes come from")
    else:
        text(study, "slope_basis")
    if study.get("evaluation_error") is None:
        unstated.append("evaluation_error does not say how exact the computed margins are")
    error = Fraction(number(study.get("evaluation_error") or 0, "evaluation_error"))
    if error < 0:
        raise Invalid("evaluation_error must not be negative")
    given = rows(study, "points", {"at", "margin"})
    if len(given) > MAX_POINTS:
        raise Invalid(f"points must be at most {MAX_POINTS}")
    points: list[list[Fraction]] = []
    margins: list[Fraction | None] = []
    for index, row in enumerate(given):
        at, margin = row["at"], row["margin"]
        if not isinstance(at, Mapping) or set(at) != set(names):
            raise Invalid(f"points[{index}].at must give a value for {', '.join(names)}")
        point = [Fraction(number(at[name], f"points[{index}].at.{name}")) for name in names]
        if any(not low <= x <= high for x, (low, high) in zip(point, box, strict=True)):
            raise Invalid(f"points[{index}] lies outside the box, where no slope is stated")
        points.append(point)
        margins.append(
            None if margin is None else Fraction(number(margin, f"points[{index}].margin"))
        )

    def place(index: int) -> dict[str, float]:
        return {name: float(x) for name, x in zip(names, points[index], strict=True)}

    def size(index: int) -> float:
        margin = margins[index]
        return -math.inf if margin is None else float(margin)

    order = sorted(range(len(points)), key=lambda i: (size(i), i))
    broken = [i for i in order if (m := margins[i]) is None or m < -error]
    values: dict[str, Any] = {
        "statement": statement,
        "box": {n: [float(low), float(high)] for n, (low, high) in zip(names, box, strict=True)},
        "slopes": {name: float(rate) for name, rate in zip(names, rates, strict=True)},
        "slope_basis": study.get("slope_basis"),
        "evaluation_error": float(error),
        "points": len(points),
        "min_margin": None if margins[order[0]] is None else size(order[0]),
        "at": place(order[0]),
        "counterexamples": [
            {"point": place(i), "margin": None if margins[i] is None else size(i)}
            for i in broken[:_LISTED]
        ],
        "largest_slope_use": None,
        "covered": None,
        "uncovered_at": None,
        ASSUMPTIONS: unstated,
    }
    if broken:
        worst = margins[broken[0]]
        return [
            f"the property fails at {len(broken)} of {len(points)} points, worst at "
            f"{_said(place(broken[0]))} (margin "
            f"{'not a finite number' if worst is None else format(float(worst), '.6g')})"
        ], values
    found = _scaled(box, rates, points, [m - error for m in margins if m is not None])
    used, pair = _steepest(found, 2 * error)
    values["largest_slope_use"] = used if math.isfinite(used) else None
    if pair is not None:
        first, second = (_said(place(i)) for i in pair)
        return [
            f"the margins at {first} and at {second} are further apart than the slopes and the "
            "evaluation error allow, so one of these is wrong"
        ], values
    if untested := _untested(names, points):
        return [
            f"nothing tests the slope of {', '.join(untested)}: no two points differ in that "
            "dimension alone (take both ends of its range)"
        ], values
    try:
        hole = _uncovered(found)
    except _Undecided:
        return [
            "whether the neighbourhoods of the points cover the box could not be decided within "
            "the limits of the audit: add points where the margin is small"
        ], values
    values["covered"] = hole is None
    if hole is None:
        return [], values
    values["uncovered_at"] = {
        # with a slope of zero every value of the dimension is alike
        name: float(h * found.unit / rate) if rate else float((low + high) / 2)
        for name, h, rate, (low, high) in zip(names, hole, rates, box, strict=True)
    }
    return [
        f"{_said(values['uncovered_at'])} lies in the neighbourhood of no point: with these "
        "slopes the margins do not reach it"
    ], values
