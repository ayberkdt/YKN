"""A bound over a whole box: the box is divided where the bound is worst, until it is sharp.

The bound of a small box is close to the best that this way of counting can give, that of a large
one is not: enclosures of what depends on the same input overestimate. So the box with the worst
bound is halved again and again. The answer holds for every float in the box at any time; more work
only makes it smaller. The work is counted in boxes, never in seconds, so the same question has the
same answer on every machine.
"""

from __future__ import annotations

import heapq
import math
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ykn._core.patience import go_on
from ykn.rounding.bound import ACCURACY, Bounder, Box, Elsewhere, Local
from ykn.rounding.intervals import ZERO, Interval, Undecided, absolute, hull
from ykn.rounding.program import Program

__all__ = ["BOXES", "Bound", "Open", "prove", "unreachable"]

#: How many boxes are looked at when nothing else is asked for.
BOXES: Final = 2000
_NEAR_THE_MIDDLE: Final = 0.5123456789012345


@dataclass(frozen=True, slots=True)
class Open:
    """A box in which no bound was found, and why."""

    box: dict[str, Interval]
    reason: str


@dataclass(frozen=True, slots=True)
class Bound:
    """What was proven for every point of a box."""

    #: The result of the floats is never farther from the exact one than this; infinite when open.
    error: float
    #: The same in proportion to the exact result; infinite where that may be 0.
    relative: float
    #: Every exact result, and every one computed, lies in here.
    value: Interval
    #: Where the bound is reached: the box with the worst one.
    worst: dict[str, Interval]
    #: The share of each step in the bound there.
    parts: tuple[float, ...]
    boxes: int
    #: What the bound would be if the boxes were divided for ever, seen from inside.
    floor: float
    #: Boxes that stayed without an answer; the bound holds outside them.
    open: tuple[Open, ...] = ()
    #: No point of the box goes the way that the tests of the program describe.
    empty: bool = False


def prove(
    program: Program,
    box: Box,
    *,
    accuracy: Mapping[str, float] = ACCURACY,
    errors: Mapping[str, float] | None = None,
    rounded: bool = False,
    relative: bool = False,
    boxes: int = BOXES,
    enough: float = 1.02,
) -> Bound:
    """The best bound that ``boxes`` boxes give; stops when dividing on cannot improve it much.

    ``relative`` says which bound is made sharp; the other is reported as it comes out. ``errors``
    and ``rounded`` say how exact the inputs are (:class:`~ykn.rounding.bound.Bounder`).
    """
    bounder = Bounder(program, accuracy, errors, rounded)
    names = bounder.program.inputs
    whole = {name: box[name] for name in names}
    size = {name: box[name][1] - box[name][0] for name in names}
    count = 0
    floor = 0.0
    heap: list[tuple[float, int, dict[str, Interval], Local | str]] = []
    done: list[tuple[dict[str, Interval], Local | str]] = []

    def look(part: dict[str, Interval]) -> None:
        nonlocal count
        count += 1
        try:
            found: Local | str = bounder.on(part)
        except Undecided as exc:
            found = str(exc)
        except Elsewhere:
            return
        rank = math.inf if isinstance(found, str) else _rank(found, relative)
        heapq.heappush(heap, (-rank, count, part, found))

    look(whole)
    while heap:
        go_on()
        rank, _, part, found = heap[0]
        if not isinstance(found, str) and rank != -math.inf:
            floor = max(floor, _inside(bounder, part, relative))
            if -rank <= enough * floor:
                break
        if count + 2 > boxes:
            break
        side = _side_to_halve(part, size, found)
        if side is None:  # a single point, or two neighbours: nothing is left to divide
            heapq.heappop(heap)
            done.append((part, found))
            continue
        heapq.heappop(heap)
        low, high = part[side]
        middle = low + (high - low) / 2
        look({**part, side: (low, middle)})
        look({**part, side: (middle, high)})
    done.extend((part, found) for _, _, part, found in heap)
    return _together(done, count, floor, relative)


def unreachable(program: Program, box: Box, *, boxes: int = 256) -> bool:
    """Whether no point of the box goes the way that the tests of the program describe.

    ``True`` is certain, for floats and for what the steps mean. ``False`` says that a point goes
    this way, or that so many boxes did not settle it.
    """
    bounder = Bounder(program)
    whole = {name: box[name] for name in bounder.program.inputs}
    size = {name: high - low for name, (low, high) in whole.items()}
    parts, count = deque([whole]), 1
    while parts:
        go_on()
        part = parts.popleft()
        pulls = bounder.reaches(part)
        if pulls is None:
            continue
        side = _strongest(part, size, pulls)
        if side is None or count + 2 > boxes or bounder.reaches(_point(part)) is not None:
            return False
        low, high = part[side]
        middle = low + (high - low) / 2
        parts += [{**part, side: (low, middle)}, {**part, side: (middle, high)}]
        count += 2
    return True


def _strongest(
    part: dict[str, Interval], size: Mapping[str, float], effects: Mapping[str, float]
) -> str | None:
    """The side with the largest effect, or ``None`` for a point.

    The length of a side in proportion to the whole box counts a little too, so that no side stays
    long for ever because the result does not follow it.
    """
    lengths = {
        name: (high - low) / size[name]
        for name, (low, high) in part.items()
        if low < low + (high - low) / 2 < high
    }
    if not lengths:
        return None
    length, effect = sum(lengths.values()), sum(effects.get(name, 0.0) for name in lengths)
    if not 0.0 < effect < math.inf:
        effect = math.inf
    return max(
        lengths,
        key=lambda name: effects.get(name, 0.0) / effect + 0.1 * lengths[name] / length,
    )


def _point(part: dict[str, Interval]) -> dict[str, Interval]:
    """A point near the middle, not on it: a middle is often a short number."""
    out = {}
    for name, (low, high) in part.items():
        middle = min(low + (high - low) * _NEAR_THE_MIDDLE, high)
        out[name] = (middle, middle)
    return out


def _rank(found: Local, relative: bool) -> float:
    return found.relative if relative else found.error


def _inside(bounder: Bounder, part: dict[str, Interval], relative: bool) -> float:
    """The bound at one point: no division makes the bound of the box smaller than that.

    The point lies near the middle, not on it: a middle is often a short number, with which floats
    make no errors at all.
    """
    try:
        return _rank(bounder.on(_point(part)), relative)
    except (Undecided, Elsewhere):
        return 0.0


def _side_to_halve(
    part: dict[str, Interval], size: Mapping[str, float], found: Local | str
) -> str | None:
    """The side along which the result changes most, as far as that is known."""
    effects = {}
    if not isinstance(found, str):
        for name, (low, high) in part.items():
            effects[name] = found.follows.get(name, 0.0) * (high - low)
    return _strongest(part, size, effects)


def _together(
    parts: list[tuple[dict[str, Interval], Local | str]], count: int, floor: float, relative: bool
) -> Bound:
    solved = [(part, found) for part, found in parts if not isinstance(found, str)]
    unsolved = tuple(Open(part, found) for part, found in parts if isinstance(found, str))
    if not parts:
        return Bound(0.0, 0.0, ZERO, {}, (), count, 0.0, empty=True)
    if not solved:
        anything = (-math.inf, math.inf)
        return Bound(math.inf, math.inf, anything, unsolved[0].box, (), count, floor, unsolved)
    value = solved[0][1].value
    for _, found in solved[1:]:
        value = hull(value, found.value)
    worst = max(solved, key=lambda pair: _rank(pair[1], relative))
    error = max(found.error for _, found in solved)
    ratio = max(found.relative for _, found in solved)
    least = absolute(value)[0]
    if error == 0.0:
        ratio = 0.0
    elif least > 0.0:
        ratio = min(ratio, math.nextafter(error / least, math.inf))
    return Bound(
        math.inf if unsolved else error,
        math.inf if unsolved else ratio,
        value,
        worst[0],
        worst[1].parts,
        count,
        floor,
        unsolved,
    )
