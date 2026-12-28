"""Inputs at which a function is looked at: random numbers that go one way through it.

What is asked of them is that a person can check one by hand, that they lie where the source or
somebody else says that inputs lie, and that the same question gets the same numbers again.
"""

from __future__ import annotations

import decimal
import random
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Final

from ykn.reading.formula import Notation
from ykn.reading.function import Way
from ykn.rounding.program import Step, more_steps
from ykn.theory.notation import Node

__all__ = ["TURNED", "Range", "constant", "draw", "numbers_in", "ranges"]

_DIGITS: Final = 40

#: Between which numbers something lies; ``None`` for an end that nobody knows.
Range = tuple[Fraction | None, Fraction | None]
#: The relation that is left when the two sides change places.
TURNED: Final = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "!=": "!="}


def ranges(
    notation: Notation, known: Iterable[tuple[Node, str, Node]], way: Way
) -> dict[str, Range]:
    """The numbers between which an input lies, as far as single comparisons say so.

    ``known`` are comparisons in the names of ``notation``; the conditions of the way count too.
    The inputs go by the names that they have in the source.
    """
    back = {name: notation.steps[i].name for i, name in notation.symbols.items()}
    low: dict[str, Fraction] = {}
    high: dict[str, Fraction] = {}

    def add(name: str, relation: str, value: Fraction) -> None:
        if relation in (">", ">=", "="):
            above = value if relation == "=" else _short(value, up=True)
            low[name] = max(low.get(name, above), above)
        if relation in ("<", "<=", "="):
            below = value if relation == "=" else _short(value, up=False)
            high[name] = min(high.get(name, below), below)

    for left, said, right in known:
        for a, b, relation in ((left, right, said), (right, left, TURNED[said])):
            value = constant(b)
            if a.kind == "name" and a.text in back and value is not None:
                add(back[a.text], relation, value)
    steps = notation.steps
    fixed = numbers_in(steps) if way.conditions else {}
    for condition in way.conditions:
        test = condition.test
        if test.relation == "=" and not test.holds:
            continue
        relation = "=" if test.relation == "=" else "<" if test.holds else ">="
        for i, j, turned in ((test.left, test.right, False), (test.right, test.left, True)):
            if j not in fixed or i in fixed:
                continue
            name, value, again = _of_input(steps, i, Fraction(fixed[j]), fixed)
            if name:
                add(name, TURNED[relation] if turned != again else relation, value)
    return {n: (low.get(n), high.get(n)) for n in {*low, *high}}


def _short(value: Fraction, *, up: bool) -> Fraction:
    """A number with six digits at most, on the side of ``value`` that is asked for."""
    if not value:
        return value
    with decimal.localcontext(decimal.Context(prec=_DIGITS)):
        exact = Decimal(value.numerator) / Decimal(value.denominator)
    if len(exact.normalize().as_tuple().digits) <= 6:
        return value
    way = decimal.ROUND_CEILING if up else decimal.ROUND_FLOOR
    return Fraction(decimal.Context(prec=4, rounding=way).plus(exact))


def _of_input(
    steps: Sequence[Step], i: int, value: Fraction, fixed: Mapping[int, Decimal]
) -> tuple[str, Fraction, bool]:
    """Which input has which value where a step has ``value``, and whether less becomes more.

    Only for what is an input times, plus or minus a number: ``P/psi - 1``. Else the name is empty.
    """
    turned = False
    while steps[i].op != "input":
        step = steps[i]
        if step.op not in ("multiply", "divide", "add", "subtract", "negate"):
            return "", value, turned
        if step.op == "negate":
            i, value, turned = step.args[0], -value, not turned
            continue
        one, two = step.args
        if (one in fixed) == (two in fixed) or (step.op == "divide" and one in fixed):
            return "", value, turned
        number, i = (Fraction(fixed[one]), two) if one in fixed else (Fraction(fixed[two]), one)
        match step.op:
            case "add":
                value -= number
            case "subtract":
                value = number - value if one in fixed else value + number
                turned ^= one in fixed
            case _ if not number:
                return "", value, turned
            case _:
                value = value / number if step.op == "multiply" else value * number
                turned ^= number < 0
    return steps[i].name, value.limit_denominator(10**12), turned


#: The steps of the function that was looked at last, and what comes next about them. The same
#: question is asked for each way through a function and each of its formulas.
_LAST: Final[list[tuple[Sequence[Step], dict[int, Decimal]]]] = []


def numbers_in(steps: Sequence[Step]) -> Mapping[int, Decimal]:
    """The steps that are the same number at every input, with that number."""
    for known_steps, known in _LAST:
        if known_steps is steps:
            return known
    found = _numbers_in(steps)
    _LAST[:] = [(steps, found)]
    return found


def _numbers_in(steps: Sequence[Step]) -> dict[int, Decimal]:
    fixed: set[int] = set()
    for i, step in enumerate(steps):
        if step.op in ("number", "constant") or (step.args and fixed.issuperset(step.args)):
            fixed.add(i)
    known: dict[int, Decimal] = {}
    for i in sorted(fixed):
        try:
            more_steps(steps, [i], {}, _DIGITS, known)
        except (ArithmeticError, ValueError, LookupError):
            continue
    return known


def constant(node: Node) -> Fraction | None:
    """The value of a formula without names, for the few kinds of them that limits have."""
    if node.kind == "number":
        return Fraction(node.text)
    parts = [constant(part) for part in node.parts]
    if None in parts or not parts:
        return None
    match node.kind, [part for part in parts if part is not None]:
        case "negate", [inner]:
            return -inner
        case "over", [top, bottom] if bottom:
            return top / bottom
        case "times", [one, two]:
            return one * two
        case "power", [base]:
            return base**node.power
    return None


def draw(
    pick: random.Random,
    between: Range | None,
    *,
    positive: float = 0.6,
    most: int = 2,
    small: bool = False,
) -> Fraction:
    """A number with three digits: short enough to be checked by hand.

    It lies below ``10**most``, unless ``between`` says where it lies. With ``small`` it is as
    often a small number as a large one: ``exp(-319*x)`` is nothing for an ``x`` of 0.1.
    """
    low, high = between or (None, None)
    if low is not None and high is not None:
        return low + (high - low) * Fraction(pick.randint(0, 1000), 1000)
    size = Fraction(pick.randint(1, 999), pick.choice((10, 100, 1000)))
    if most > 2 and pick.random() < 0.6:  # numbers as large as those that the source asks about
        power = pick.randint(1, most - 2)
        size *= Fraction(10) ** (-power if small and pick.random() < 0.5 else power)
    if low is not None:
        return low + size
    if high is not None:
        return high - size
    return size if pick.random() < positive else -size
