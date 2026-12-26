"""Small quantities: what holds up to a power that is dropped (ADR-0045).

Much of physics is said to an order: for a small ``e``, ``(1 + e)^2`` is ``1 + 2*e``. A theory
says so with an assumption of the kind ``truncation``, ``e^2 = 0``. Between numbers that equation
would make ``e`` zero, and then everything else that was said about it. It is a rule for
reckoning: whatever contains ``e^2`` is left out.

Three things are different then:

- nothing is divided by ``e``: ``e*x = e*y`` says only that ``x`` and ``y`` differ by something
  small. The same holds for everything that is 0 where ``e`` is, so the signs that a theory
  states are taken to hold there as well;
- a power of the result shows nothing: ``f^2 = 0`` holds for every ``f`` that is as small as ``e``;
- an example is no list of numbers but of expansions, such as ``a = 1 + e``. :class:`Kept` is
  their arithmetic; :mod:`ykn.theory.models` looks for examples.

What was left out is not lost. A derivation says with which factor it enters the result
(:func:`ykn.theory.needs.corrections`), so the error is known exactly.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from fractions import Fraction

from ykn.theory.polynomials import ONE, ZERO, Monomial, Polynomial, constant, name, whole_root

__all__ = ["Expansion", "Kept"]

#: A value: a polynomial in small quantities. pi stands in it as pi.
Expansion = Polynomial


class Kept:
    """Arithmetic of polynomials in small quantities in which some products are dropped."""

    def __init__(self, dropped: Iterable[Monomial]) -> None:
        self.dropped = tuple(dropped)
        self.small = frozenset(n for monomial in self.dropped for n, _ in monomial)
        #: Whether some power of every small quantity is dropped, so that expansions end.
        self.finite = self.small <= {m[0][0] for m in self.dropped if len(m) == 1}

    def cut(self, value: Polynomial) -> Polynomial:
        """Without the terms that are dropped."""
        return Polynomial(
            {
                monomial: c
                for monomial, c in value.terms.items()
                if not any(_divides(own, monomial) for own in self.dropped)
            }
        )

    def leading(self, polynomial: Polynomial) -> Polynomial:
        """What is left where the small quantities are 0."""
        return polynomial.at(dict.fromkeys(self.small, 0)) if self.small else polynomial

    def value(self, polynomial: Polynomial, values: Mapping[str, Expansion]) -> Expansion:
        """The polynomial with expansions in the place of the names; a small one is its own."""
        total = ZERO
        for monomial, coefficient in polynomial.terms.items():
            term = constant(coefficient)
            for quantity, power in monomial:
                own = values[quantity] if quantity in values else name(quantity)
                for _ in range(power):
                    term = self.cut(term * own)
            total = total + term
        return total

    def over(self, above: Expansion, below: Expansion) -> Expansion | None:
        """The quotient, or ``None`` when ``below`` is small itself or has pi in front."""
        lead = self.leading(below).constant()
        if not lead or not self.finite:
            return None
        first = Fraction(lead)
        rest = ONE - below * (1 / first)  # 1/(1 - r) = 1 + r + r^2 + ...
        total = term = ONE
        while term := self.cut(term * rest):
            total = total + term
        return self.cut(above * total) * (1 / first)

    def root(self, value: Expansion, power: int) -> Expansion | None:
        """The expansion whose power this is, if it begins with a fraction that is not 0."""
        if power == 1 or not value:
            return value
        lead = self.leading(value).constant()
        if not lead:
            return None
        first = Fraction(lead)
        size = abs(first)
        above, below = whole_root(size.numerator, power), whole_root(size.denominator, power)
        if not above or not below or (first < 0 and power % 2 == 0) or not self.finite:
            return None
        rest = value * (1 / first) - ONE  # (1 + r)^q = 1 + q r + q (q - 1)/2 r^2 + ...
        total = term = ONE
        number, exponent, count = Fraction(1), Fraction(1, power), 0
        while term := self.cut(term * rest):
            number = number * (exponent - count) / (count + 1)
            total, count = total + term * number, count + 1
        return total * Fraction(above if first > 0 else -above, below)


def _divides(one: Monomial, two: Monomial) -> bool:
    powers = dict(two)
    return all(powers.get(n, 0) >= p for n, p in one)
