"""Polynomials with rational coefficients, exact (ADR-0045).

A polynomial is a sum of terms: a coefficient times a product of named quantities. Nothing is
rounded, and two polynomials are equal exactly when they are the same function. This is the
arithmetic in which a proof is written down and checked (:mod:`ykn.theory.proof`); the search
for a proof works on packed numbers (:mod:`ykn.theory.basis`) and is not trusted.

Names are any text without a space: a quantity (``m1``), its rate of change (``v'``) or a
function of quantities (``cos(nu)``) is one name here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from fractions import Fraction
from functools import reduce
from heapq import heapify, heappop, heappush
from math import gcd, lcm
from typing import Final

from ykn._core.patience import go_on

__all__ = [
    "MAX_DIGITS",
    "MAX_WORK",
    "ONE",
    "ZERO",
    "Monomial",
    "Number",
    "Polynomial",
    "TooLarge",
    "constant",
    "digits",
    "lengthy",
    "name",
    "whole_root",
]

#: ``(("a", 3), ("mu", 1))`` is ``a^3 mu``: names in order, exponents of at least 1.
Monomial = tuple[tuple[str, int], ...]
#: A coefficient. Whole numbers stay whole, because arithmetic with them is quicker.
Number = int | Fraction

#: Most products of two terms in one multiplication. Formulas and proofs come from the project
#: that is audited, and a short text can ask for a very long product.
MAX_WORK: Final = 4_000_000


#: Most digits above and below the line of a number in a formula, and of one that is written.
#: Python itself writes no whole number of more than 4300 digits.
MAX_DIGITS: Final = 1000
_MAX_WRITTEN: Final = 4000


class TooLarge(ArithmeticError):
    """A product of polynomials with more terms than are multiplied here, or a number with more
    digits than are written."""


def lengthy(value: Number, most: int = MAX_DIGITS) -> bool:
    """Whether a number has more than so many digits, above or below the line."""
    size = max(abs(value.numerator), value.denominator)
    # 10^n has more than 3.3219 n bits, so the exact question is asked for few numbers
    return size.bit_length() > most * 3.3219 and size >= 10**most


def digits(value: Number) -> str:
    """The text of a number; :class:`TooLarge` where nobody could read it."""
    if lengthy(value, _MAX_WRITTEN):
        raise TooLarge(f"a number with more than {_MAX_WRITTEN} digits")
    return str(value)


def _times(one: Monomial, two: Monomial) -> Monomial:
    if not one or not two:
        return one or two
    powers = dict(one)
    for quantity, power in two:
        powers[quantity] = powers.get(quantity, 0) + power
    return tuple(sorted(powers.items()))


def _by_size(monomial: Monomial) -> tuple[int, list[tuple[str, int]]]:
    """Higher degree first, then by name."""
    return -sum(power for _, power in monomial), [(n, -p) for n, p in monomial]


class Polynomial:
    """An immutable polynomial; build one from :func:`name`, :func:`constant`, ``+ - * **``."""

    __slots__ = ("_hash", "_primitive", "terms")

    terms: Mapping[Monomial, Number]

    def __init__(self, terms: Mapping[Monomial, Number] | None = None) -> None:
        self.terms = {m: c for m, c in (terms or {}).items() if c}
        self._hash: int | None = None
        self._primitive: tuple[Fraction, Polynomial] | None = None

    # --- arithmetic -----------------------------------------------------------------------

    def __add__(self, other: Polynomial) -> Polynomial:
        terms = dict(self.terms)
        for monomial, coefficient in other.terms.items():
            terms[monomial] = terms.get(monomial, 0) + coefficient
        return Polynomial(terms)

    def __neg__(self) -> Polynomial:
        return Polynomial({m: -c for m, c in self.terms.items()})

    def __sub__(self, other: Polynomial) -> Polynomial:
        return self + -other

    def __mul__(self, other: Polynomial | Number) -> Polynomial:
        if not isinstance(other, Polynomial):
            return Polynomial({m: c * other for m, c in self.terms.items()})
        if len(self.terms) * len(other.terms) > MAX_WORK:
            raise TooLarge(f"a product of {len(self.terms)} and {len(other.terms)} terms")
        terms: dict[Monomial, Number] = {}
        for one, a in self.terms.items():
            go_on()
            for two, b in other.terms.items():
                product = _times(one, two)
                terms[product] = terms.get(product, 0) + a * b
        return Polynomial(terms)

    __rmul__ = __mul__

    def __pow__(self, power: int) -> Polynomial:
        if power < 0:
            raise ValueError("a negative power is not a polynomial")
        out, square = ONE, self
        while power:
            if power & 1:
                out = out * square
            power >>= 1
            square = square * square if power else square
        return out

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Polynomial) and self.terms == other.terms

    def __hash__(self) -> int:
        if self._hash is None:
            self._hash = hash(frozenset(self.terms.items()))
        return self._hash

    def __bool__(self) -> bool:
        return bool(self.terms)

    # --- questions ------------------------------------------------------------------------

    def names(self) -> frozenset[str]:
        return frozenset(n for monomial in self.terms for n, _ in monomial)

    def degree(self, quantity: str | None = None) -> int:
        """The highest power, of all quantities together or of one; 0 for a constant."""
        powers = (
            sum(p for n, p in monomial if quantity is None or n == quantity)
            for monomial in self.terms
        )
        return max(powers, default=0)

    def constant(self) -> Number | None:
        """The number this is, or ``None`` when a quantity is in it."""
        if not self.terms:
            return 0
        return self.terms.get(()) if len(self.terms) == 1 else None

    def at(self, values: Mapping[str, Number]) -> Polynomial:
        """With numbers in the place of the named quantities, the others left as they are."""
        terms: dict[Monomial, Number] = {}
        for monomial, coefficient in self.terms.items():
            left = []
            for quantity, power in monomial:
                if quantity in values:
                    coefficient *= values[quantity] ** power
                else:
                    left.append((quantity, power))
            key = tuple(left)
            terms[key] = terms.get(key, 0) + coefficient
        return Polynomial(terms)

    def with_(self, parts: Mapping[str, Polynomial]) -> Polynomial:
        """With a polynomial in the place of each named quantity."""
        out = ZERO
        for monomial, coefficient in self.terms.items():
            kept = tuple((n, p) for n, p in monomial if n not in parts)
            term = Polynomial({kept: coefficient})
            for quantity, power in monomial:
                if quantity in parts:
                    term = term * parts[quantity] ** power
            out = out + term
        return out

    def derivative(self, quantity: str) -> Polynomial:
        terms: dict[Monomial, Number] = {}
        for monomial, coefficient in self.terms.items():
            powers = dict(monomial)
            if power := powers.pop(quantity, 0):
                if power > 1:
                    powers[quantity] = power - 1
                key = tuple(sorted(powers.items()))
                terms[key] = terms.get(key, 0) + coefficient * power
        return Polynomial(terms)

    def common(self) -> Monomial:
        """The largest monomial that divides every term."""
        if not self.terms:
            return ()
        return reduce(_shared, self.terms)

    def over(self, monomial: Monomial) -> Polynomial:
        """Divided by a monomial that divides every term."""
        less = dict(monomial)
        terms = {}
        for own, coefficient in self.terms.items():
            powers = {n: p - less.get(n, 0) for n, p in own}
            if any(p < 0 for p in powers.values()) or set(less) - set(powers):
                raise ArithmeticError("the monomial does not divide every term")
            terms[tuple((n, p) for n, p in powers.items() if p)] = coefficient
        return Polynomial(terms)

    def divided(self, by: Polynomial) -> Polynomial | None:
        """The quotient when ``by`` divides this exactly, else ``None``."""
        if not by:
            raise ZeroDivisionError("division by the polynomial 0")
        if len(by.terms) == 1:
            ((monomial, coefficient),) = by.terms.items()
            shared = dict(self.common())
            if self and any(shared.get(n, 0) < p for n, p in monomial):
                return None
            return self.over(monomial) * (1 / Fraction(coefficient))
        order = sorted(self.names() | by.names())

        def rank(monomial: Monomial) -> tuple[int, ...]:
            """Exponents with the sign turned, so that the largest monomial is the smallest."""
            powers = dict(monomial)
            return tuple(-powers.get(n, 0) for n in order)

        divisor = sorted((rank(m), c) for m, c in by.terms.items())
        (head, first), tail = divisor[0], divisor[1:]
        rest = {rank(m): c for m, c in self.terms.items()}
        waiting = list(rest)
        heapify(waiting)
        quotient = {}
        while waiting:
            top = heappop(waiting)
            coefficient = rest.pop(top, 0)
            if not coefficient:
                continue
            shift = tuple(a - b for a, b in zip(top, head, strict=True))
            if any(e > 0 for e in shift):
                return None
            take = _over(coefficient, first)
            quotient[shift] = take
            for own, c in tail:
                place = tuple(a + b for a, b in zip(shift, own, strict=True))
                if place not in rest:
                    heappush(waiting, place)
                rest[place] = rest.get(place, 0) - take * c
        return Polynomial(
            {
                tuple((n, -e) for n, e in zip(order, powers, strict=True) if e): c
                for powers, c in quotient.items()
            }
        )

    def primitive(self) -> tuple[Fraction, Polynomial]:
        """``(c, p)`` with this equal to ``c * p``: whole numbers without a common factor.

        The sign is chosen so that the first term as written (:meth:`ordered`) is positive.
        """
        if not self.terms:
            return Fraction(1), self
        if self._primitive is not None:
            return self._primitive
        coefficients = list(self.terms.values())
        below = lcm(*(c.denominator for c in coefficients))
        above = gcd(*(int(c * below) for c in coefficients))
        if self.ordered()[0][1] < 0:
            above = -above
        whole = Polynomial({m: int(c * below) // above for m, c in self.terms.items()})
        whole._primitive = Fraction(1), whole
        self._primitive = Fraction(above, below), whole
        return self._primitive

    def ordered(self) -> list[tuple[Monomial, Number]]:
        """The terms in the order in which they are written: high powers first, then by name."""
        return sorted(self.terms.items(), key=lambda term: _by_size(term[0]))

    def __str__(self) -> str:
        return _written(self.ordered()) if self.terms else "0"

    def ascending(self) -> str:
        """The terms from the lowest power up, as an expansion is written."""
        return _written(sorted(self.ordered(), key=lambda t: sum(p for _, p in t[0]))) or "0"

    def __repr__(self) -> str:
        return f"<{self}>"


def _shared(one: Monomial, two: Monomial) -> Monomial:
    other = dict(two)
    return tuple((n, min(p, other[n])) for n, p in one if n in other)


def _product(monomial: Monomial) -> str:
    return "*".join(n if p == 1 else f"{n}^{p}" for n, p in monomial)


def _over(above: Number, below: Number) -> Number:
    out = Fraction(above) / below
    return out.numerator if out.denominator == 1 else out


def _written(terms: Iterable[tuple[Monomial, Number]]) -> str:
    out = ""
    for monomial, coefficient in terms:
        size = coefficient if coefficient > 0 else -coefficient
        text = _product(monomial)
        if size.denominator != 1 and text:  # 3/2*x reads as it is meant
            text = f"{digits(size)}*{text}"
        elif size != 1 or not text:
            text = f"{digits(size)}*{text}" if text else digits(size)
        sign = "-" if coefficient < 0 else "+"
        out += f" {sign} {text}" if out else ("-" if sign == "-" else "") + text
    return out


ZERO: Final = Polynomial()
ONE: Final = Polynomial({(): 1})


def constant(value: Number) -> Polynomial:
    return Polynomial({(): value})


def name(quantity: str) -> Polynomial:
    return Polynomial({((quantity, 1),): 1})


def whole_root(value: int, k: int) -> int | None:
    """The whole number whose ``k``-th power is ``value``, which is at least 0."""
    low, high = 0, 1 << (value.bit_length() // k + 1)
    while low < high:
        middle = (low + high) // 2
        if middle**k < value:
            low = middle + 1
        else:
            high = middle
    return low if low**k == value else None
