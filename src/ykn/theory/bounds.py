"""How wrong a result can be when its assumptions are somewhat wrong (ADR-0045).

The proof of an equation says exactly what each assumption contributes when it is off
(:func:`ykn.theory.needs.corrections`): ``left - right = sum of factor * d(assumption)``. When a
theory states how far each assumption can be off (``off_by``) and between which values the
quantities lie (``between``), the sum has a bound, and :func:`bound` works it out. A power that is
dropped needs no ``off_by``: it is as large as it is.

The arithmetic is exact: intervals of fractions, no rounding. The bound is safe and it can be
wider than necessary, because an interval forgets that a quantity that occurs twice has one value.
Cutting the ranges into pieces brings it closer. The numbers are put into the formulas as they are
stated, so there is no bound for a distance in kilometres beside a ``mu`` in ``m^3/s^2``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.formulas import Formula, Ratio
from ykn.theory.needs import Correction
from ykn.theory.polynomials import Polynomial
from ykn.theory.proofs import Key
from ykn.theory.units import mixed

__all__ = ["Bound", "Share", "bound", "largest", "ranges"]

#: Into how many boxes the ranges are cut.
PIECES: Final = 512

Interval = tuple[Fraction, Fraction]
Box = Mapping[str, Interval]


@dataclass(frozen=True, slots=True)
class Share:
    """What one assumption can add to the error of the result."""

    key: str
    off_by: Fraction
    most: Fraction


@dataclass(frozen=True, slots=True)
class Bound:
    """How far the two sides of a result can be apart in the stated ranges."""

    #: The largest difference; ``None`` while something is not stated.
    most: Fraction | None
    shares: tuple[Share, ...]
    #: What has to be stated for a bound of the whole.
    lacking: tuple[str, ...] = ()


def _product(one: Interval, two: Interval) -> Interval:
    ends = [a * b for a in one for b in two]
    return min(ends), max(ends)


def _power(base: Interval, power: int) -> Interval:
    low, high = base[0] ** power, base[1] ** power
    if power % 2 == 0 and base[0] < 0 < base[1]:
        return Fraction(0), max(low, high)
    return min(low, high), max(low, high)


def _range(polynomial: Polynomial, box: Box) -> Interval:
    low = high = Fraction(0)
    for monomial, coefficient in polynomial.terms.items():
        own = (Fraction(coefficient), Fraction(coefficient))
        for quantity, power in monomial:
            own = _product(own, _power(box[quantity], power))
        low, high = low + own[0], high + own[1]
    return low, high


def _size(value: Ratio, box: Box) -> Fraction | None:
    """The largest absolute value in a box, or ``None`` when the bottom can be 0 there."""
    below: Interval = (Fraction(1), Fraction(1))
    for factor, power in value.below:
        below = _product(below, _power(_range(factor, box), power))
    if below[0] <= 0 <= below[1]:
        return None
    top = _range(value.top, box)
    return max(abs(t) for t in top) / min(abs(b) for b in below)


def largest(value: Ratio, box: Box, pieces: int = PIECES) -> Fraction | None:
    """A number that the absolute value does not exceed anywhere in the box.

    The box is halved where the bound is largest, along its widest side, until there are
    ``pieces`` boxes. ``None`` when a bottom that can be 0 is left.
    """
    boxes: list[tuple[Fraction | None, Box]] = [(_size(value, box), box)]
    while len(boxes) < pieces:
        boxes.sort(key=lambda b: (b[0] is not None, -(b[0] or 0)))
        _, worst = boxes[0]
        names = [n for n, (low, high) in worst.items() if low < high and n in _names(value)]
        if not names:
            break
        widest = max(names, key=lambda n: _width(worst[n]))
        low, high = worst[widest]
        middle = (low + high) / 2
        boxes = boxes[1:]
        for part in ((low, middle), (middle, high)):
            smaller = {**worst, widest: part}
            boxes.append((_size(value, smaller), smaller))
    sizes = [size for size, _ in boxes]
    return None if None in sizes else max(s for s in sizes if s is not None)


def _names(value: Ratio) -> frozenset[str]:
    return value.top.names() | value.bottom().names()


def _width(interval: Interval) -> Fraction:
    size = max(abs(interval[0]), abs(interval[1]))
    return (interval[1] - interval[0]) / size


def ranges(theory: Theory) -> dict[str, Interval]:
    """The stated ranges, and those of the quantities that a definition gives from them."""
    box = {q.name: q.between for q in theory.quantities.values() if q.between is not None}
    waiting = [
        own
        for a in theory.assumptions.values()
        if a.basis == "definition"
        for _, own in a.formula.each
    ]
    while waiting:
        ready = [f for f in waiting if f.left.text in box or f.right.names() <= box.keys()]
        if not ready:
            break
        waiting = [f for f in waiting if f not in ready]
        for formula in ready:
            value = theory.reader.value(formula.right)
            if formula.left.text in box or not _names(value) <= box.keys():
                continue  # stated, or a function whose range is not worked out
            below = _range(value.bottom(), box)
            if not below[0] <= 0 <= below[1]:
                over = _product(_range(value.top, box), (1 / below[1], 1 / below[0]))
                box[formula.left.text] = over
    return box


def bound(theory: Theory, goal: Formula, corrections: Sequence[Correction]) -> Bound:
    """The bound for a result, or for the assumptions that say enough, and what is not stated."""
    box = ranges(theory)
    formulas = {a.name: a.formula for a in theory.assumptions.values() if a.basis == "definition"}
    for own in corrections:
        said = theory.assumptions.get(own.origin) or theory.results[own.origin]
        formulas[own.origin] = said.formula
    lacking = [f"one system of units: {text}" for text in mixed(theory, formulas)]
    lacking += [f"one system of units: it {text[1:]}" for text in mixed(theory, {"": goal})]
    if lacking:
        return Bound(None, (), tuple(lacking))
    shares: list[Share] = []
    for own in corrections:
        key = Key.of(own.key)  # how far something is off says nothing about how that changes
        assumption = None if key.along or key.times else theory.assumptions.get(own.origin)
        off_by = assumption.off_by if assumption is not None else None
        about = _names(own.factor)
        if assumption is not None and assumption.basis == "truncation":
            about |= assumption.formula.zero.names()
        elif off_by is None:
            lacking.append(f"off_by of {own.key}")
            continue
        unknown = sorted(n for n in about if n not in box)
        lacking += [f"between of {n}" for n in unknown]
        if unknown:
            continue
        if off_by is None and assumption is not None:  # what is dropped is as large as it is
            off_by = max(map(abs, _range(assumption.formula.zero, box)))
        assert off_by is not None
        most = largest(own.factor, box) if off_by else Fraction(0)
        if most is None:
            lacking.append(f"a narrower range: the factor of {own.key} divides by 0 in this one")
        else:
            shares.append(Share(own.key, off_by, most * off_by))
    shares.sort(key=lambda s: (-s.most, s.key))
    most = None if lacking else sum((s.most for s in shares), Fraction(0))
    return Bound(most, tuple(shares), tuple(dict.fromkeys(lacking)))
