"""Numbers with pi in them, reckoned with exactly (ADR-0045).

pi solves no equation between polynomials with whole coefficients (Lindemann, 1882). So a quotient
of two such polynomials in pi is 0 only when the upper one is 0 itself, two quotients are equal
only when they are the same one, and the sign of a quotient shows as soon as pi is known to enough
digits. That is all that an example needs that has pi in it: in one where pi is 2 a circle has no
area that anybody knows.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction
from itertools import zip_longest
from math import gcd, lcm
from typing import Final

from ykn._core.numbers import pi_between
from ykn.theory.polynomials import Polynomial, digits, whole_root

__all__ = ["PI", "OfPi", "Plain", "circular", "of_polynomial", "root_of", "sign_of"]

#: With so many bits of pi a number has a sign, or it counts as too close to 0 to be used.
_MOST_BITS: Final = 1 << 14

#: The coefficients of 1, pi, pi^2 and so on, without zeros at the end.
_Powers = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class OfPi:
    """A quotient of two polynomials in pi that is no fraction; made by :func:`circular`.

    The two have no common factor and the last coefficient below is positive, so equal numbers
    are written in the same way.
    """

    top: _Powers
    below: _Powers = (1,)

    def __add__(self, other: Plain | int) -> Plain:
        top, below = _parts(other)
        above = _sum(_times(self.top, below), _times(top, self.below))
        return circular(above, _times(self.below, below))

    __radd__ = __add__

    def __neg__(self) -> OfPi:
        return OfPi(tuple(-c for c in self.top), self.below)

    def __sub__(self, other: Plain | int) -> Plain:
        return self + -other

    def __rsub__(self, other: Fraction | int) -> Plain:
        return -self + other

    def __mul__(self, other: Plain | int) -> Plain:
        top, below = _parts(other)
        return circular(_times(self.top, top), _times(self.below, below))

    __rmul__ = __mul__

    def __truediv__(self, other: Plain | int) -> Plain:
        top, below = _parts(other)
        return circular(_times(self.top, below), _times(self.below, top))

    def __rtruediv__(self, other: Fraction | int) -> Plain:
        top, below = _parts(other)
        return circular(_times(top, self.below), _times(below, self.top))

    def __pow__(self, power: int) -> Plain:
        out: Plain = Fraction(1)
        for _ in range(abs(power)):
            out = out * self
        return out if power >= 0 else 1 / out

    def between(self, bits: int) -> tuple[Fraction, Fraction]:
        """Two fractions, at most ``2**-bits`` apart, with the number between them.

        :class:`ArithmeticError` where that needs more bits of pi than anybody asks for.
        """
        known = 64
        while known <= _MOST_BITS:
            above, below = _enclosed(self.top, known), _enclosed(self.below, known)
            if below[0] > 0 or below[1] < 0:
                ends = [a / b for a in above for b in below]
                if (max(ends) - min(ends)) * (1 << bits) <= 1:
                    return min(ends), max(ends)
            known *= 2
        raise ArithmeticError(f"{_MOST_BITS} bits of pi are not enough")

    def __str__(self) -> str:
        if self.below == (1,):
            return _written(self.top)
        above = _written(self.top)
        above = f"({above})" if _terms(self.top) > 1 else above
        below = _written(self.below)
        whole = _terms(self.below) == 1 and (len(self.below) == 1 or self.below[-1] == 1)
        return f"{above}/{below if whole else f'({below})'}"


#: What the numbers of an example are, but for roots.
Plain = Fraction | OfPi


def circular(top: Sequence[int], below: Sequence[int] = (1,)) -> Plain:
    """The quotient of two polynomials in pi, as a fraction when it is one."""
    above, under = _cut(top), _cut(below)
    if not under:
        raise ZeroDivisionError("division by 0")
    if not above:
        return Fraction(0)
    if len(above) > 1 and len(under) > 1 and len(shared := _shared(above, under)) > 1:
        above, under = _over(above, shared), _over(under, shared)
    size = gcd(*above, *under) * (1 if under[-1] > 0 else -1)
    above, under = tuple(c // size for c in above), tuple(c // size for c in under)
    if len(above) == 1 and len(under) == 1:
        return Fraction(above[0], under[0])
    return OfPi(above, under)


PI: Final = OfPi((0, 1))


def of_polynomial(polynomial: Polynomial) -> Plain:
    """A polynomial in which pi is the only name."""
    scale = lcm(*(c.denominator for c in polynomial.terms.values()))
    powers = {sum(p for _, p in m): int(c * scale) for m, c in polynomial.terms.items()}
    return circular([powers.get(k, 0) for k in range(max(powers, default=0) + 1)], (scale,))


def sign_of(number: Plain) -> str:
    """``positive``, ``negative`` or ``zero``; ``any`` for a number too close to 0 to be told."""
    if isinstance(number, Fraction):
        return "zero" if not number else "positive" if number > 0 else "negative"
    bits = 32
    with suppress(ArithmeticError):
        while True:  # it is not 0, so somewhere it lies apart from it
            low, high = number.between(bits)
            if low > 0 or high < 0:
                return "positive" if low > 0 else "negative"
            bits *= 2
    return "any"


def root_of(number: OfPi, power: int) -> Plain | None:
    """The positive number whose power this is, if it is a multiple of a power of pi."""
    if _terms(number.top) > 1 or _terms(number.below) > 1:
        return None
    up, down = len(number.top) - 1, len(number.below) - 1
    above, below = whole_root(number.top[-1], power), whole_root(number.below[-1], power)
    if up % power or down % power or above is None or below is None:
        return None
    return circular([0] * (up // power) + [above], [0] * (down // power) + [below])


# --- polynomials in one name ----------------------------------------------------------------


def _parts(number: Plain | int) -> tuple[_Powers, _Powers]:
    if isinstance(number, OfPi):
        return number.top, number.below
    return _cut((number.numerator,)), (number.denominator,)


def _cut(powers: Sequence[int]) -> _Powers:
    end = len(powers)
    while end and not powers[end - 1]:
        end -= 1
    return tuple(powers[:end])


def _sum(one: _Powers, two: _Powers) -> _Powers:
    return _cut([a + b for a, b in zip_longest(one, two, fillvalue=0)])


def _times(one: _Powers, two: _Powers) -> _Powers:
    out = [0] * max(len(one) + len(two) - 1, 0)
    for i, a in enumerate(one):
        for k, b in enumerate(two):
            out[i + k] += a * b
    return _cut(out)


def _divided(one: _Powers, two: _Powers) -> tuple[_Powers, _Powers]:
    """The quotient and the rest, both times some whole number."""
    quotient, rest = [0] * max(len(one) - len(two) + 1, 0), list(one)
    while len(rest := list(_cut(rest))) >= len(two):
        size = gcd(rest[-1], two[-1])
        scale, take, shift = two[-1] // size, rest[-1] // size, len(rest) - len(two)
        quotient, rest = [c * scale for c in quotient], [c * scale for c in rest]
        quotient[shift] += take
        for k, c in enumerate(two):
            rest[k + shift] -= take * c
    return tuple(quotient), _whole(tuple(rest))


def _whole(powers: _Powers) -> _Powers:
    size = gcd(*powers)
    return tuple(c // size for c in powers) if size else powers


def _shared(one: _Powers, two: _Powers) -> _Powers:
    """The largest polynomial that divides both, by Euclid's algorithm."""
    while two:
        one, two = two, _divided(one, two)[1]
    return _whole(one)


def _over(powers: _Powers, by: _Powers) -> _Powers:
    """An exact quotient. Both have no common number in them, so neither has the quotient."""
    size = gcd(*powers)
    return tuple(c * size for c in _signed(_whole(_divided(powers, by)[0]), powers, by))


def _signed(quotient: _Powers, powers: _Powers, by: _Powers) -> _Powers:
    same = (quotient[-1] > 0) == ((powers[-1] > 0) == (by[-1] > 0))
    return quotient if same else tuple(-c for c in quotient)


def _enclosed(powers: _Powers, bits: int) -> tuple[Fraction, Fraction]:
    """Two fractions with the value of the polynomial between them."""
    low, high = pi_between(bits)
    least = most = Fraction(0)
    for k, c in enumerate(powers):
        ends = (c * low**k, c * high**k)
        least, most = least + min(ends), most + max(ends)
    return least, most


def _terms(powers: _Powers) -> int:
    return sum(map(bool, powers))


def _written(powers: _Powers) -> str:
    out = ""
    for power in range(len(powers) - 1, -1, -1):
        if not (c := powers[power]):
            continue
        name = "" if not power else "pi" if power == 1 else f"pi^{power}"
        size = "" if abs(c) == 1 and name else digits(abs(c))
        text = "*".join(filter(None, (size, name)))
        sign = "-" if c < 0 else "+"
        out += f" {sign} {text}" if out else ("-" if sign == "-" else "") + text
    return out
