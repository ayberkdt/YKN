"""What came of one way to understand an equation, at every input that was tried (ADR-0055)."""

from __future__ import annotations

import decimal
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Final

from ykn.reading.books import Formula
from ykn.reading.compare import told_apart
from ykn.reading.formula import number_text
from ykn.reading.meanings import CONTEXT, UNSEEN, Meaning, Point
from ykn.reading.names import Thing
from ykn.reading.question import Question
from ykn.theory.notation import Node

__all__ = ["FEW", "HOLDS", "NEAR", "NO_VALUE", "ORDER", "SAME", "Tried", "apart", "joined"]

#: Two values that agree to this are the same number: a constant in floats has sixteen digits.
SAME: Final = Decimal("1e-12")
#: Two values that agree to this differ by what a constant loses when it is written shorter.
NEAR: Final = Decimal("0.01")
#: With fewer inputs than this at which both sides have a value, others are looked for.
FEW: Final = 5
#: What can be said of an equation; of two answers the later one counts.
ORDER: Final = ("open", "aside", "differs", "partly", "units", "near", "same")
#: What holds, if only for the units or the digits of a constant.
HOLDS: Final = ("units", "near", "same")
#: What is said where both sides are 0, where a formula divides by zero or takes the root of a
#: negative number, and where it is meant for other inputs than those of a way.
BOTH_ZERO: Final = "both sides are 0 at every input that was tried"
NO_VALUE: Final = "no input was found at which both have a value"
NOT_HERE: Final = "no input was found that goes this way and for which it is meant"
#: What stands for the quotient of two numbers that is too large to be one.
_FAR: Final = Decimal("1e9999")


@dataclass(slots=True)
class Tried:
    """An equation, understood in one way, and what came out for it."""

    #: The equation, in the reading that was tried.
    formula: Formula | None = None
    verdict: str = "open"
    note: str = ""
    #: The input that is shown, and the two values there.
    at: tuple[tuple[str, str], ...] = ()
    values: tuple[str, str] | None = None
    #: The name that kept it open, and whether it is an argument that is not given.
    open: str = ""
    left_out: bool = False

    # What it speaks of:

    #: Whether what is returned has a part in it.
    about: bool = False
    #: Whether a name was understood by what the docstring says about an argument.
    described: bool = False
    #: A name that the code does not have, and that was taken for what is returned.
    supposed: str = ""
    #: Whether the code has several quantities by one of the names.
    several: bool = False
    #: The steps of the code that the equation was held against, and the others that it speaks of.
    against: list[int] = field(default_factory=list)
    rests: set[int] = field(default_factory=set)
    #: Those of them that it names as a function and what that is applied to: ``J_1(a*r)``.
    answered: set[int] = field(default_factory=set)
    #: The argument on its left. What the code works out is then on its right.
    given: str = ""
    #: The equations that explained its names.
    explains: dict[str, set[Formula]] = field(default_factory=dict)
    #: Names that an equation explains which cannot be compared, taken as the code has them.
    unsaid: tuple[str, ...] = ()
    #: How it is asked in the names of the code, if it has only such.
    asks: Question | None = None
    #: Which reading was tried, and what its names were taken for: to ask the same of another input.
    pick: Mapping[str, int] = field(default_factory=dict)
    bound: Mapping[str, tuple[Thing, Fraction]] = field(default_factory=dict)

    # What came out:

    #: The inputs at which both sides have a value, and how far they are apart there.
    used: list[Point] = field(default_factory=list)
    gaps: list[Decimal] = field(default_factory=list)
    #: The smallest share that a part of the formula had there.
    least: list[Decimal] = field(default_factory=list)
    #: The code divided by the formula, where that is not 0.
    ratios: list[Decimal] = field(default_factory=list)
    #: Whether both sides were 0 at every input.
    nothing: bool = True
    #: The input that shows best that the two differ, and by how much they do there.
    shown: tuple[Point, Decimal] | None = None
    #: The parts of sums in the formula with their largest share, and what was never seen.
    shares: dict[int, tuple[Decimal, Node]] = field(default_factory=dict)
    unseen: tuple[str, ...] = ()
    #: Whether it is only near at some of the inputs, and at others not even that.
    roughly: bool = False
    #: Whether two angles differed by half a turn, which ``atan`` leaves open.
    turned: bool = False
    #: Whether at some input no number could make the left side what the right one is, and such an
    #: input that the docstring has itself.
    signed: bool = False
    impossible: Point | None = None

    @property
    def points(self) -> int:
        return len(self.used)

    @property
    def same(self) -> list[Point]:
        """The inputs at which the two are the same number."""
        return [point for point, gap in zip(self.used, self.gaps, strict=True) if gap <= SAME]

    @property
    def near(self) -> int:
        """At how many inputs the two are as good as the same."""
        return sum(gap <= NEAR for gap in self.gaps)

    @property
    def in_step(self) -> bool:
        """Whether one of the two is the other times the same number at every input."""
        full = len(self.ratios) == self.points > 2
        return full and all(apart(ratio, self.ratios[0]) <= SAME for ratio in self.ratios)

    @property
    def comparable(self) -> bool:
        """Whether the two are of the same size at most of the inputs, as if one had a slip."""
        close = sum(1 for ratio in self.ratios if Decimal(1) / 30 < abs(ratio) < 30)
        return 4 * close >= 3 * self.points > 6

    def seen(self, most: Decimal) -> list[Point]:
        """The inputs at which the two are no further apart, and every part counts for more."""
        every = zip(self.used, self.gaps, self.least, strict=True)
        return [p for p, gap, share in every if gap <= most and share >= max(most, UNSEEN)]

    def add(
        self, point: Point, code: Decimal, said: Decimal, gap: Decimal, meaning: Meaning
    ) -> None:
        """What came out at one input."""
        self.used.append(point)
        self.gaps.append(gap)
        self.least.append(min((share for share, _ in meaning.weighed.values()), default=Decimal(1)))
        self.nothing &= not code and not said
        self.against = meaning.against
        self.about |= meaning.asked
        self.described |= meaning.described
        self.supposed = self.supposed or meaning.supposed
        self.rests |= meaning.rests
        self.answered |= meaning.answered
        for name, own in meaning.explains.items():
            self.explains.setdefault(name, set()).update(own)
        _largest(self.shares, meaning.weighed)
        if gap > SAME and (self.shown is None or _tells_more(point, gap, *self.shown)):
            self.values, self.shown = told_apart(code, said), (point, gap)
        if said:
            with decimal.localcontext(CONTEXT):
                try:
                    self.ratios.append(code / said)
                except decimal.Overflow:
                    self.ratios.append(_FAR)


def _largest(out: dict[int, tuple[Decimal, Node]], new: Mapping[int, tuple[Decimal, Node]]) -> None:
    for key, one in new.items():
        if key not in out or one[0] > out[key][0]:
            out[key] = one


def _tells_more(new: Point, gap: Decimal, old: Point, old_gap: Decimal) -> bool:
    """Whether an input shows better than another one that the two differ.

    By more than the digits of a constant, with few negative numbers, and with short ones.
    """

    def worth(point: Point, by: Decimal) -> tuple[bool, int, int]:
        numbers = point.given.values()
        size = sum(len(number_text(value)) for value in numbers)
        return by > NEAR, -sum(value < 0 for value in numbers), -size

    return worth(new, gap) > worth(old, old_gap)


def apart(code: Decimal, said: Decimal) -> Decimal:
    """How far two numbers are from each other, as a part of the larger one."""
    size = max(abs(code), abs(said))
    with decimal.localcontext(CONTEXT):
        return abs(code - said) / size if size else Decimal(0)


def joined(*texts: str) -> str:
    """Notes one after the other, each of them once."""
    parts = [part for text in texts if text for part in text.split("; ")]
    return "; ".join(dict.fromkeys(parts))
