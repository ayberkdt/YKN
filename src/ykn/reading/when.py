"""The conditions of a way in few words: ``0.875 < x < 1`` for eleven comparisons with a table.

A function that looks something up asks one question after the other, and the way to its last answer
has met them all. What is compared more than once with a number is written once, with the range that
is left of it. Nothing is worked out here but the order of numbers.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Final

__all__ = ["Bound", "in_few_words"]


@dataclass(frozen=True, slots=True)
class Bound:
    """A comparison with a number: ``inside sign number``, and how the number is written."""

    inside: str
    sign: str
    number: Fraction
    written: str


#: For each sign: whether it bounds from above, and whether the number itself is left out.
_ENDS: Final = {"<": (True, True), "<=": (True, False), ">": (False, True), ">=": (False, False)}


@dataclass(slots=True)
class _Range:
    """What is left of the numbers for one expression."""

    inside: str
    texts: list[str] = field(default_factory=list)
    low: Bound | None = None
    high: Bound | None = None
    same: dict[Fraction, Bound] = field(default_factory=dict)
    apart: dict[Fraction, Bound] = field(default_factory=dict)

    def add(self, bound: Bound, text: str) -> None:
        self.texts.append(text)
        if bound.sign == "=":
            self.same[bound.number] = bound
        elif bound.sign == "!=":
            self.apart[bound.number] = bound
        else:
            above, strict = _ENDS[bound.sign]
            own = self.high if above else self.low
            nearer = own is None or (
                strict if own.number == bound.number else (bound.number < own.number) == above
            )
            if nearer and above:
                self.high = bound
            elif nearer:
                self.low = bound

    def holds(self, number: Fraction) -> bool:
        """Whether the ends leave this number in."""
        low, high = self.low, self.high
        above = low is None or low.number < number or (low.number, low.sign) == (number, ">=")
        below = high is None or number < high.number or (high.number, high.sign) == (number, "<=")
        return above and below

    def said(self) -> list[str]:
        if len(self.texts) == 1:
            return self.texts
        if self.same:
            one, *others = self.same.values()
            if self.holds(one.number) and one.number not in self.apart and not others:
                return [f"{self.inside} = {one.written}"]
            return self.texts  # nothing goes this way; that is said by the comparisons themselves
        low, high = self.low, self.high
        if low is not None and low.number in self.apart:
            low = Bound(low.inside, ">", low.number, low.written)
        if high is not None and high.number in self.apart:
            high = Bound(high.inside, "<", high.number, high.written)
        if low is not None and high is not None:
            closed = low.sign == ">=" and high.sign == "<="
            if low.number > high.number or (low.number == high.number and not closed):
                return self.texts
        out = []
        if low is not None and high is not None and low.number == high.number:
            out.append(f"{self.inside} = {low.written}")
        elif low is not None and high is not None:
            sign = {">": "<", ">=": "<="}[low.sign]
            out.append(f"{low.written} {sign} {self.inside} {high.sign} {high.written}")
        elif low is not None or high is not None:
            end = low or high
            assert end is not None
            out.append(f"{self.inside} {end.sign} {end.written}")
        ends = {end.number for end in (low, high) if end is not None}
        inside = [b for n, b in sorted(self.apart.items()) if self.holds(n) and n not in ends]
        return out + [f"{self.inside} != {b.written}" for b in inside]


def in_few_words(conditions: Iterable[tuple[str, Bound | None]]) -> str:
    """The comparisons of a way, each with its text, joined with ``and``."""
    order: list[Sequence[str] | _Range] = []
    ranges: dict[str, _Range] = {}
    for text, bound in conditions:
        if bound is None:
            order.append([text])
            continue
        if bound.inside not in ranges:
            ranges[bound.inside] = _Range(bound.inside)
            order.append(ranges[bound.inside])
        ranges[bound.inside].add(bound, text)
    parts = (own.said() if isinstance(own, _Range) else own for own in order)
    return " and ".join(text for part in parts for text in part)
