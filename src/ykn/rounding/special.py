"""The error function, the gamma function and the cube root in as many digits as are asked for.

``math`` has them, and code about probabilities is full of the first two. How near a C library
comes to their values is not known here, so there is no bound for the rounding of what is computed
with them; these decimals serve to compare two formulas.

``erf`` is summed from a series whose terms are all positive, ``erfc`` far out by its continued
fraction, and ``lgamma`` by Stirling's series after a shift to an argument at which the terms fall
below the last digit. The tests compare all of them with mpmath.
"""

from __future__ import annotations

import decimal
from collections.abc import Callable, Mapping
from decimal import Decimal
from fractions import Fraction
from functools import cache
from math import comb
from typing import Final

from ykn.rounding.functions import near, pi

__all__ = ["SPECIAL", "special"]


@cache
def _pi(digits: int) -> Decimal:
    bits = digits * 4
    with decimal.localcontext(decimal.Context(prec=digits + 5)):
        return Decimal(pi(bits)) / Decimal(1 << bits)


def _wide(digits: int) -> decimal.Context:
    return decimal.Context(prec=digits, Emin=-999999, Emax=999999)


def _erf(x: Decimal, digits: int) -> Decimal:
    if x < 0:
        return -_erf(-x, digits)
    if x > 40:  # erfc(40) is below 10**-690
        return 1 - _erfc(x, digits) if digits > 600 else Decimal(1)
    with decimal.localcontext(_wide(digits + 10)):
        term = total = x
        square, n = 2 * x * x, 1
        while term and term.adjusted() > total.adjusted() - digits - 8:
            n += 2
            term = term * square / n
            total += term
        return 2 * total * (-x * x).exp() / _pi(digits + 10).sqrt()


def _erfc(x: Decimal, digits: int) -> Decimal:
    if x < 9:
        # what 1 - erf(x) loses to cancellation is known: about x^2/ln(10) digits
        more = digits + 10 + (int(x * x / 2) if x > 0 else 0)
        with decimal.localcontext(_wide(more)):
            return 1 - _erf(x, more)
    with decimal.localcontext(_wide(digits + 10)):
        depth, square = 40 + 4 * digits, x * x
        inside = Decimal(0)
        for k in range(depth, 0, -1):
            half = Decimal(k) / 2
            inside = half / ((square if k % 2 == 0 else Decimal(1)) + inside)
        # erfc(x) = x exp(-x^2)/sqrt(pi) / (x^2 + (1/2)/(1 + 1/(x^2 + (3/2)/(1 + ...))))
        return x * (-square).exp() / _pi(digits + 10).sqrt() / (square + inside)


@cache
def _bernoulli(count: int) -> tuple[Fraction, ...]:
    """The Bernoulli numbers up to the one with this number."""
    out = [Fraction(1)]
    for n in range(1, count + 1):
        out.append(-sum((comb(n + 1, k) * b for k, b in enumerate(out)), Fraction(0)) / (n + 1))
    return tuple(out)


def _log_gamma(x: Decimal, digits: int) -> Decimal:
    """``log(gamma(x))`` for ``x > 0``."""
    if x in (1, 2):
        return Decimal(0)
    with decimal.localcontext(_wide(digits + 20)):
        far, product = x, Decimal(1)
        while far < digits:
            product *= far
            far += 1
        total = (far - Decimal("0.5")) * far.ln() - far + (2 * _pi(digits + 20)).ln() / 2
        numbers = _bernoulli(2 * (digits // 2 + 4))
        power = far
        for n in range(2, len(numbers), 2):
            b = numbers[n] / (n * (n - 1))
            term = Decimal(b.numerator) / Decimal(b.denominator) / power
            total += term
            if term.adjusted() < -digits - 12:
                break
            power *= far * far
        return total - product.ln()


def _sine_of_pi(x: Decimal, digits: int) -> Decimal:
    """``sin(pi x)``, exactly 0 for whole numbers."""
    rest = x - x.to_integral_value(decimal.ROUND_FLOOR)
    n, s = near("sin", Fraction(_pi(digits) * rest), digits * 4) if rest else (0, 0)
    value = Decimal(n) / Decimal(1 << s) if s >= 0 else Decimal(n << -s)
    return value if (x - rest) % 2 == 0 else -value


def _gamma(x: Decimal, digits: int) -> Decimal:
    if x == x.to_integral_value():
        if x <= 0:
            raise ValueError("the gamma function has a pole there")
        if x <= 200:
            product = 1
            for k in range(2, int(x)):
                product *= k
            return Decimal(product)
    with decimal.localcontext(_wide(digits + 15)):
        if x > 0:
            return _log_gamma(x, digits + 10).exp()
        below = _sine_of_pi(x, digits + 15) * _log_gamma(1 - x, digits + 10).exp()
        return _pi(digits + 15) / below


def _cbrt(x: Decimal, digits: int) -> Decimal:
    if not x:
        return x
    with decimal.localcontext(_wide(digits + 10)):
        return (abs(x).ln() / 3).exp().copy_sign(x)


def _lgamma(x: Decimal, digits: int) -> Decimal:
    if x > 0:
        return _log_gamma(x, digits)
    if x == x.to_integral_value():
        raise ValueError("the gamma function has a pole there")
    with decimal.localcontext(_wide(digits + 15)):
        below = abs(_sine_of_pi(x, digits + 15))
        return (_pi(digits + 15) / below).ln() - _log_gamma(1 - x, digits + 10)


SPECIAL: Final[Mapping[str, Callable[[Decimal, int], Decimal]]] = {
    "erf": _erf,
    "erfc": _erfc,
    "gamma": _gamma,
    "lgamma": _lgamma,
    "cbrt": _cbrt,
}


def special(name: str, x: Decimal, digits: int) -> Decimal:
    """``name(x)``; what a difference of two large numbers loses is not made up for in ``lgamma``.

    Between 1 and 2 ``lgamma`` goes through 0, and near it the last digits are fewer.
    """
    return +SPECIAL[name](x, digits + 5)
