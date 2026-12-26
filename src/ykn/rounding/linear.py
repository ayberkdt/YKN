"""Values as a linear function of what they have in common, and a rest.

An interval forgets where a value comes from: ``x - x`` is then anything within twice its width.
A :class:`Linear` value is ``middle + sum(share[k] * e[k]) + rest``, where every ``e[k]`` is some
number from -1 to 1 that all values share and ``rest`` is a number of size at most ``rest`` that
belongs to this value alone (affine arithmetic). What two values share cancels where it should,
which is what keeps the enclosures of an iteration from growing at every turn.

The coefficients are floats. Every rounding error of the arithmetic on them is added to ``rest``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from ykn.rounding.intervals import Interval, Undecided, add, multiply, subtract, widen

__all__ = [
    "Linear",
    "Shares",
    "combine",
    "curve",
    "interval",
    "known",
    "product",
    "scaled",
    "shifted",
    "spread",
]

#: More than the relative rounding error of the few operations behind one coefficient.
_SLOP: Final = 2.0**-50
#: Above every other rounding error of a sum of nonnegative floats.
_UP: Final = 1.0 + 2.0**-40
#: The least a rest grows by when it grows: covers results below the normal floats.
_TINY: Final = 1e-300


@dataclass(frozen=True, slots=True)
class Linear:
    middle: float
    shares: dict[int, float]
    rest: float


class Shares:
    """Hands out the numbers ``k`` of the shared ``e[k]``; at most ``most`` stay in a value."""

    def __init__(self, most: int = 40) -> None:
        self.count = 0
        self.most = most

    def new(self) -> int:
        self.count += 1
        return self.count

    def trim(self, shares: dict[int, float], rest: float) -> tuple[dict[int, float], float]:
        """The largest shares; the others become part of the rest."""
        if len(shares) <= self.most:
            return shares, rest
        order = sorted(shares, key=lambda k: (-abs(shares[k]), k))
        keep = order[: self.most * 3 // 4]
        lost = sum(abs(shares[k]) for k in order[len(keep) :])
        return {k: shares[k] for k in keep}, (rest + lost) * _UP


def known(value: Interval) -> Linear:
    """A number that is known up to an interval, with nothing in common with others."""
    middle = value[0] + (value[1] - value[0]) / 2
    return Linear(middle, {}, _radius(value, middle))


def _radius(value: Interval, middle: float) -> float:
    if value[0] == value[1]:
        return 0.0
    return max(value[1] - middle, middle - value[0]) * _UP + _TINY


def spread(value: Interval, shares: Shares) -> Linear:
    """An input: its place in the interval is a shared number of its own."""
    if value[0] == value[1]:
        return Linear(value[0], {}, 0.0)
    middle = value[0] + (value[1] - value[0]) / 2
    return Linear(middle, {shares.new(): _radius(value, middle)}, 0.0)


def _size(a: Linear) -> float:
    """How far the values are from the middle at most."""
    return (sum(map(abs, a.shares.values())) + a.rest) * _UP


def interval(a: Linear) -> Interval:
    size = _size(a)
    if not size < math.inf:
        raise Undecided("a value may be too large for a float")
    return widen((a.middle, a.middle), size)


def combine(a: Linear, p: float, b: Linear, q: float, shares: Shares) -> Linear:
    """``p a + q b`` for ``p`` and ``q`` that are 1 or -1."""
    middle = p * a.middle + q * b.middle
    out = {k: p * v for k, v in a.shares.items()}
    for k, v in b.shares.items():
        out[k] = out.get(k, 0.0) + q * v
    slop = (abs(middle) + sum(map(abs, out.values()))) * _SLOP
    kept, rest = shares.trim(out, (a.rest + b.rest + slop) * _UP + _TINY)
    return Linear(middle, kept, rest)


def shifted(a: Linear, by: float) -> Linear:
    """The same value with an error of at most ``by``."""
    return Linear(a.middle, a.shares, (a.rest + by) * _UP) if by else a


def scaled(a: Linear, factor: float, offset: float, error: float, shares: Shares) -> Linear:
    """``factor a + offset`` with a new shared error of at most ``error``."""
    middle = factor * a.middle + offset
    out = {k: factor * v for k, v in a.shares.items()}
    slop = (
        abs(factor * a.middle) + abs(offset) + abs(middle) + sum(map(abs, out.values()))
    ) * _SLOP
    if error:
        out[shares.new()] = error * _UP
    kept, rest = shares.trim(out, (abs(factor) * a.rest + slop) * _UP + _TINY)
    return Linear(middle, kept, rest)


def product(a: Linear, b: Linear, shares: Shares) -> Linear:
    """``a b``; the product of the two deviations is an error of its own."""
    if a is b:
        return _square(a, shares)
    middle = a.middle * b.middle
    out = {k: v * b.middle for k, v in a.shares.items()}
    for k, v in b.shares.items():
        out[k] = out.get(k, 0.0) + v * a.middle
    size_a, size_b = _size(a), _size(b)
    slop = (abs(middle) + abs(b.middle) * size_a + abs(a.middle) * size_b) * _SLOP
    error = size_a * size_b
    if error:
        out[shares.new()] = error * _UP
    rest = abs(b.middle) * a.rest + abs(a.middle) * b.rest + slop
    kept, rest = shares.trim(out, rest * _UP + _TINY)
    return Linear(middle, kept, rest)


def _square(a: Linear, shares: Shares) -> Linear:
    size = _size(a)
    # The square of the deviation lies between 0 and size**2.
    half = size * size / 2
    return scaled(a, 2 * a.middle, half - a.middle * a.middle, half, shares)


def curve(
    a: Linear,
    within: Interval,
    value: Callable[[Interval], Interval],
    first: Callable[[Interval, Interval], Interval],
    second: Callable[[Interval], Interval],
    shares: Shares,
) -> Linear:
    """A function of ``a`` as its tangent in the middle and the error of the tangent.

    ``f(x) = f(p) + f'(p) (x - p) + f''(q) (x - p)**2 / 2`` for some ``q`` between ``x`` and ``p``.
    ``within`` holds every value of ``a``; ``value``, ``first`` and ``second`` enclose the function
    and its derivatives.
    """
    p = min(max(a.middle, within[0]), within[1])
    point = (p, p)
    at = value(point)
    steep = first(point, at)
    far = max(within[1] - p, p - within[0]) * _UP
    bent = second(within)
    quarter = (0.0, far * far * _UP / 2)
    bend = multiply(bent, quarter)
    slope = steep[0] + (steep[1] - steep[0]) / 2
    # f(x) - slope x: the value at p, what the slope leaves over, and the bend
    left = multiply(subtract(steep, (slope, slope)), (-far, far))
    base = subtract(at, multiply((slope, slope), point))
    rest = add(add(base, left), bend)
    offset = rest[0] + (rest[1] - rest[0]) / 2
    return scaled(a, slope, offset, _radius(rest, offset), shares)
