"""Intervals of floats that are rounded outwards, and what an operation does to them.

An interval is a pair ``(low, high)`` of finite floats; it stands for all real numbers between
them. The result of an operation contains every value that the exact operation takes on numbers of
its operands. Only ``+ - * /`` and the square root of IEEE 754 are relied on; the other functions
come from :mod:`ykn.rounding.functions`.

:class:`Undecided` is raised where an interval holds a point at which the operation is not defined
(a divisor that may be zero) or a value that no float reaches. It says nothing about the numbers
in the interval, only that a smaller interval is needed.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from typing import Final

from ykn.rounding.functions import enclose, power, quadrant, to_float_down, to_float_up

__all__ = [
    "ONE",
    "ZERO",
    "Interval",
    "Undecided",
    "absolute",
    "add",
    "angle",
    "apply",
    "divide",
    "hull",
    "hypot",
    "magnitude",
    "meet",
    "multiply",
    "negate",
    "of",
    "power_of",
    "raised",
    "slope",
    "square",
    "square_root",
    "subtract",
    "widen",
]

Interval = tuple[float, float]

_INF: Final = math.inf
_after: Final = math.nextafter

ZERO: Final[Interval] = (0.0, 0.0)
ONE: Final[Interval] = (1.0, 1.0)


class Undecided(ArithmeticError):
    """The interval is too wide for an answer; the text says at what."""


def of(value: Fraction | int | float) -> Interval:
    """The smallest interval that holds a number."""
    if isinstance(value, float):
        return value, value
    top, bottom = value.as_integer_ratio()
    middle = _nearest(top, bottom)
    num, den = middle.as_integer_ratio()
    if num * bottom == top * den:
        return middle, middle
    if num * bottom < top * den:
        return middle, _finite_up(_after(middle, _INF))
    return -_finite_up(-_after(middle, -_INF)), middle


def _nearest(top: int, bottom: int) -> float:
    try:
        return top / bottom
    except OverflowError:
        raise Undecided("a number is too large for a float") from None


def _finite_up(value: float) -> float:
    if value == _INF:
        raise Undecided("a value may be too large for a float")
    return value


def _finite(low: float, high: float) -> Interval:
    if low > -_INF and high < _INF:
        return low, high
    raise Undecided("a value may be too large for a float")


# --- the four operations ------------------------------------------------------------------------


def _sum_down(x: float, y: float) -> float:
    total = x + y
    back = total - x
    # The rounding error of a float addition is itself a float (Knuth's two-sum).
    return total if (x - (total - back)) + (y - back) >= 0.0 else _after(total, -_INF)


def _sum_up(x: float, y: float) -> float:
    total = x + y
    back = total - x
    return total if (x - (total - back)) + (y - back) <= 0.0 else _after(total, _INF)


def add(a: Interval, b: Interval) -> Interval:
    return _finite(_sum_down(a[0], b[0]), _sum_up(a[1], b[1]))


def subtract(a: Interval, b: Interval) -> Interval:
    return _finite(_sum_down(a[0], -b[1]), _sum_up(a[1], -b[0]))


def negate(a: Interval) -> Interval:
    return -a[1], -a[0]


def _out(low: float, high: float) -> Interval:
    """The interval around two rounded results; a 0 comes from a factor 0 or is widened."""
    return _finite(_after(low, -_INF), _after(high, _INF))


def multiply(a: Interval, b: Interval) -> Interval:
    if a == ONE:
        return b
    if b == ONE:
        return a
    if a == ZERO or b == ZERO:
        return ZERO
    (p, q), (r, s) = a, b
    if p >= 0.0 and r >= 0.0:
        low, high = _out(p * r, q * s)
        return (max(low, 0.0), high)
    products = (p * r, p * s, q * r, q * s)
    return _out(min(products), max(products))


def square(a: Interval) -> Interval:
    low, high = absolute(a)
    down, up = _out(low * low, high * high)
    return max(down, 0.0), up


def divide(a: Interval, b: Interval) -> Interval:
    if b[0] <= 0.0 <= b[1]:
        raise Undecided("a divisor may be zero")
    if a == ZERO:
        return ZERO
    if b == ONE:
        return a
    (p, q), (r, s) = a, b
    quotients = (p / r, p / s, q / r, q / s)
    low, high = _out(min(quotients), max(quotients))
    if p >= 0.0 and r > 0.0:
        low = max(low, 0.0)
    return low, high


# --- shapes -------------------------------------------------------------------------------------


def absolute(a: Interval) -> Interval:
    if a[0] >= 0.0:
        return a
    if a[1] <= 0.0:
        return -a[1], -a[0]
    return 0.0, max(-a[0], a[1])


def magnitude(a: Interval) -> float:
    """The largest absolute value."""
    return max(-a[0], a[1])


def hull(a: Interval, b: Interval) -> Interval:
    return min(a[0], b[0]), max(a[1], b[1])


def meet(a: Interval, b: Interval) -> Interval:
    """What two enclosures of the same values have in common."""
    return max(a[0], b[0]), min(a[1], b[1])


def widen(a: Interval, by: float) -> Interval:
    """The interval and everything within ``by`` of it."""
    return _finite(_sum_down(a[0], -by), _sum_up(a[1], by))


# --- functions ----------------------------------------------------------------------------------


def square_root(a: Interval) -> Interval:
    if a[0] < 0.0:
        raise Undecided("a square root may be of a negative number")
    low = _after(math.sqrt(a[0]), -_INF)
    return max(low, 0.0), _after(math.sqrt(a[1]), _INF) if a[1] else 0.0


#: Functions that grow with their argument, with the part of the line where they are defined.
_RISING: Final = {
    "exp": (-_INF, _INF),
    "log": (0.0, _INF),
    "log2": (0.0, _INF),
    "log10": (0.0, _INF),
    "log1p": (-1.0, _INF),
    "expm1": (-_INF, _INF),
    "asin": (-1.0, 1.0),
    "atan": (-_INF, _INF),
    "sinh": (-_INF, _INF),
    "tanh": (-_INF, _INF),
    "asinh": (-_INF, _INF),
    "acosh": (1.0, _INF),
    "atanh": (math.nextafter(-1.0, 0.0), math.nextafter(1.0, 0.0)),
}
_BEYOND: Final = {
    "asin": "an arcsine may be of a number beyond 1",
    "acosh": "acosh may be of a number below 1",
    "atanh": "atanh may be of a number that is not between -1 and 1",
}


def apply(name: str, a: Interval) -> Interval:
    """The values of a function of :mod:`math` on an interval."""
    low, high = a
    if name in _RISING:
        left, right = _RISING[name]
        if name.startswith("log"):
            if low <= left:
                raise Undecided("a logarithm may be of zero or of a negative number")
        elif low < left or high > right:
            raise Undecided(_BEYOND[name])
        return _finite(enclose(name, low)[0], enclose(name, high)[1])
    if name == "acos":
        if low < -1.0 or high > 1.0:
            raise Undecided("an arccosine may be of a number beyond 1")
        return enclose(name, high)[0], enclose(name, low)[1]
    if name == "cosh":
        low, high = absolute(a)
        return _finite(enclose(name, low)[0], enclose(name, high)[1])
    if name in ("sin", "cos"):
        return _wave(name, low, high)
    if name == "tan":
        first, last = quadrant(low), quadrant(high)
        # A pole lies between two quadrants k and k + 1 with k even.
        if last - first >= 2 or (last != first and first % 2 == 0):
            raise Undecided("a tangent may be of an angle where it has no value")
        return _finite(enclose(name, low)[0], enclose(name, high)[1])
    if name == "sqrt":
        return square_root(a)
    raise ValueError(f"no function {name!r}")  # pragma: no cover - the callers name known ones


def _wave(name: str, low: float, high: float) -> Interval:
    if low == high:
        return enclose(name, low)
    if high - low >= 6.0:
        return -1.0, 1.0
    first, last = quadrant(low), quadrant(high)
    ends = [enclose(name, low), enclose(name, high)]
    bottom, top = min(e[0] for e in ends), max(e[1] for e in ends)
    # The multiples of pi/2 inside: the sine is 1 at 1, 5, ... and -1 at 3, 7, ...
    shift = 1 if name == "sin" else 0
    for k in range(first + 1, last + 1):
        if k % 4 == shift:
            top = 1.0
        elif k % 4 == shift + 2:
            bottom = -1.0
    return max(bottom, -1.0), min(top, 1.0)


def power_of(a: Interval, n: int) -> Interval:
    """``x**n`` for a whole number ``n``."""
    if n < 0:
        return divide(ONE, power_of(a, -n))
    if n == 0:
        return ONE
    if n == 1:
        return a
    low, high = absolute(a) if n % 2 == 0 else a
    return _whole_power(low, n)[0], _whole_power(high, n)[1]


def _whole_power(x: float, n: int) -> Interval:
    num, den = x.as_integer_ratio()
    scale = (den.bit_length() - 1) * n
    top = num**n
    low, high = to_float_down(top, scale), to_float_up(top, scale)
    return _finite(low, high)


def raised(a: Interval, b: Interval) -> Interval:
    """``x**y`` for positive ``x`` and any ``y``."""
    if a[0] <= 0.0:
        raise Undecided("a power may be of zero or of a negative number")
    corners = [_power_at(x, y) for x in {*a} for y in {*b}]
    return min(c[0] for c in corners), max(c[1] for c in corners)


def _power_at(x: float, y: float) -> Interval:
    if x == 1.0 or y == 0.0:
        return ONE
    if abs(y * math.log2(x)) > 1100.0:  # far beyond every float, or below every one
        if (x > 1.0) == (y > 0.0):
            raise Undecided("a value may be too large for a float")
        return 0.0, 5e-324
    n, s = power(x, y, 64)
    n, s = n << 8, s + 8
    slack = (n >> 64) + 1
    return _finite(to_float_down(n - slack, s), to_float_up(n + slack, s))


def hypot(sides: Sequence[Interval]) -> Interval:
    """The root of the sum of squares."""
    sizes = [absolute(side) for side in sides]
    ends = []
    for end in (0, 1):
        total = ZERO
        for size in sizes:
            total = add(total, square((size[end], size[end])))
        ends.append(square_root(total))
    return max(ends[0][0], *(size[0] for size in sizes)), ends[1][1]


_HALF_PI: Final[Interval] = (math.pi / 2, _after(math.pi, _INF) / 2)


def angle(y: Interval, x: Interval) -> Interval:
    """The angle of the points ``(x, y)`` as ``atan2`` gives it, from ``-pi`` to ``pi``."""
    if x[0] > 0.0:
        return apply("atan", divide(y, x))
    if y[0] > 0.0:
        return subtract(_HALF_PI, apply("atan", divide(x, y)))
    if y[1] < 0.0:
        return subtract(negate(_HALF_PI), apply("atan", divide(x, y)))
    # Left of the origin the angle jumps from pi to -pi, and a zero has a sign there.
    raise Undecided("an angle may be that of the origin, or jump from pi to -pi")


def slope(name: str, a: Interval, value: Interval) -> Interval:
    """The derivative of a function on an interval; ``value`` holds the function's values there."""
    if name == "exp":
        return value
    if name == "log":
        return divide(ONE, a)
    if name == "sin":
        return apply("cos", a)
    if name == "cos":
        return negate(apply("sin", a))
    if name == "tan":
        return add(ONE, square(value))
    if name == "atan":
        return divide(ONE, add(ONE, square(a)))
    if name in ("asin", "acos"):
        rest = multiply(subtract(ONE, a), add(ONE, a))
        steep = divide(ONE, square_root(rest))
        return steep if name == "asin" else negate(steep)
    if name == "sqrt":
        return divide(ONE, add(value, value))
    if name == "sinh":
        return apply("cosh", a)
    if name == "cosh":
        return apply("sinh", a)
    if name == "tanh":
        return subtract(ONE, square(value))
    if name == "asinh":
        return divide(ONE, square_root(add(ONE, square(a))))
    if name == "acosh":
        return divide(ONE, square_root(multiply(subtract(a, ONE), add(a, ONE))))
    if name == "atanh":
        return divide(ONE, multiply(subtract(ONE, a), add(ONE, a)))
    if name == "expm1":
        return add(value, ONE)
    if name == "log1p":
        return divide(ONE, add(a, ONE))
    if name in ("log2", "log10"):
        return divide(ONE, multiply(a, _LOG_OF[name]))
    raise ValueError(f"no derivative of {name!r}")  # pragma: no cover - as in ``apply``


_LOG_OF: Final = {"log2": enclose("log", 2.0), "log10": enclose("log", 10.0)}
