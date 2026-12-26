"""Numbers that are no fractions, to as many digits as somebody needs."""

from __future__ import annotations

from fractions import Fraction
from functools import cache

__all__ = ["pi", "pi_between"]


@cache
def pi(bits: int) -> int:
    """``pi * 2**bits``, off by less than 2."""
    one = 1 << (bits + 32)

    def arctan_of_inverse(k: int) -> int:
        # The terms are the floors of their exact values, so each is off by less than 1; there are
        # fewer than ``bits`` of them, and 32 bits are dropped below.
        total = term = one // k
        n, sign = 1, -1
        while term:
            term //= k * k
            n += 2
            total += sign * (term // n)
            sign = -sign
        return total

    # Machin's formula of 1706
    return (16 * arctan_of_inverse(5) - 4 * arctan_of_inverse(239)) >> 32


def pi_between(bits: int) -> tuple[Fraction, Fraction]:
    """Two fractions with pi between them, less than ``2**-bits`` apart."""
    near, scale = pi(bits + 3), 1 << (bits + 3)
    return Fraction(near - 2, scale), Fraction(near + 2, scale)
