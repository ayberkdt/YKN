"""How far what a function returns can be from the formula that it computes.

The function is read once more, now with every loop followed to its end, and
:func:`ykn.rounding.search.prove` bounds the rounding error for all inputs within given ranges.
Next to the bound stands the largest error at points drawn at random: the bound is a proof, the
other shows how sharp it is.
"""

from __future__ import annotations

import math
import random
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Final

from ykn.catalog.calls import CallIndex
from ykn.reading.function import Reading, Result, Way
from ykn.reading.interpreter import Interpreter
from ykn.rounding import BOXES, Bound, Program, exactly, prove, run
from ykn.rounding.bound import wrong_here
from ykn.rounding.intervals import Interval, of
from ykn.rounding.program import LIBRARY

__all__ = ["Accuracy", "accuracy", "box_of", "default_points", "library_functions"]

_SAMPLES: Final = 200


@dataclass(frozen=True, slots=True)
class Accuracy:
    """The bound of one result on one way."""

    result: Result
    way: Way
    bound: Bound
    #: The largest error at random points, and how many of them were tried.
    seen: float
    tried: int
    #: For every comparison of computed values: how near to its turn floats can go the other way.
    turns: tuple[tuple[str, int, float], ...]

    @property
    def digits(self) -> int | None:
        """Correct digits that every result has; ``None`` where the result may be 0."""
        ratio = self.bound.relative
        if not 0 < ratio < 1:
            return 17 if ratio == 0 else None
        return max(0, math.floor(-math.log10(ratio) - math.log10(2)))


def box_of(
    reading: Reading, ranges: Mapping[str, tuple[Fraction, Fraction]]
) -> dict[str, Interval]:
    """The box of the inputs, by the names of the source; :class:`LookupError` names what lacks.

    A range is given for the name in the formula or in the source. An end that is no float is
    moved to the next one outside.
    """
    out: dict[str, Interval] = {}
    given = dict(ranges)
    missing = []
    for name, own in reading.inputs:
        found = given.pop(name, None) or given.pop(own, None)
        if found is None:
            missing.append(name)
            continue
        low, high = found
        out[own] = (of(low)[0], of(high)[1])
    if given:
        names = ", ".join(name for name, _ in reading.inputs) or "none"
        raise LookupError(f"{next(iter(given))} is no input of {reading.name}; its inputs: {names}")
    if missing:
        raise LookupError(f"say between which numbers {', '.join(missing)} can lie")
    return out


def default_points(reading: Reading, index: CallIndex) -> dict[str, tuple[Fraction, Fraction]]:
    """The inputs whose default is a number, each as a range that is this number."""
    names = {name for name, _ in reading.inputs}
    found = Interpreter(index).default_numbers(reading.symbol)
    return {name: (value, value) for name, value in found.items() if name in names}


def accuracy(
    reading: Reading,
    box: Mapping[str, Interval],
    *,
    boxes: int = BOXES,
    only: Collection[str] | None = None,
) -> list[Accuracy]:
    """The bounds of every result on every way that some point of the box goes.

    ``reading`` has to be made with ``inline``; :class:`LookupError` names a function that is not
    looked into and that a result depends on. ``only`` has the names of the results that are
    asked for.
    """
    reasons = dict(reading.apart)
    out = []
    for way in reading.returning():
        turns = _turns(reading, way, box, max(boxes // 10, 20))
        for result in way.results:
            if only is not None and result.name not in only:
                continue
            program = reading.program(way, result.step)
            for step in program.needed().steps:
                if step.op == "call":
                    why = f": {reasons[step.name]}" if step.name in reasons else ""
                    raise LookupError(f"nothing is known about the result of {step.name}{why}")
                if wrong := wrong_here(step.op):
                    raise LookupError(wrong)
            # Where the result may be 0, only the error itself has a bound worth looking for.
            first = prove(program, box, boxes=min(boxes, 64))
            if first.empty:
                break
            zero = first.value[0] <= 0.0 <= first.value[1]
            bound = prove(program, box, boxes=boxes, relative=not zero)
            if math.isinf(bound.error) and not zero:
                bound = prove(program, box, boxes=boxes)
            seen, tried = _seen(program, box)
            out.append(Accuracy(result, way, bound, seen, tried, turns))
    return out


def _turns(
    reading: Reading, way: Way, box: Mapping[str, Interval], boxes: int
) -> tuple[tuple[str, int, float], ...]:
    """The comparisons that floats can decide otherwise than exact numbers, and how near to it."""
    out = []
    for condition in way.conditions:
        gap = prove(reading.program(way, 0).gap(condition.test), box, boxes=boxes)
        if gap.error > 0.0:
            out.append((condition.text, condition.line, gap.error))
    return tuple(out)


def _seen(program: Program, box: Mapping[str, Interval]) -> tuple[float, int]:
    pick = random.Random(1)
    needed = program.needed()
    worst, tried = 0.0, 0
    tests = [
        (
            Program(needed.steps, t.left).needed(),
            t.relation,
            Program(needed.steps, t.right).needed(),
            t.holds,
        )
        for t in needed.tests
    ]
    for _ in range(_SAMPLES):
        point = {name: pick.uniform(*box[name]) for name in needed.inputs}
        try:
            for left, relation, right, holds in tests:
                a, b = run(left, point), run(right, point)
                if (a < b if relation == "<" else a == b) != holds:
                    break
            else:
                found = run(needed, point)
                worst = max(worst, abs(float(Decimal(found) - exactly(needed, point))))
                tried += 1
        except (ArithmeticError, ValueError):
            continue
    return worst, tried


def library_functions(reading: Reading, way: Way, result: Result) -> list[str]:
    """The functions of the C library that a result goes through."""
    steps = reading.program(way, result.step).needed().steps
    found = {step.op for step in steps if step.op in LIBRARY}
    names = {"power": "pow", "raise": "pow"}
    return sorted({names.get(op, op) for op in found})
