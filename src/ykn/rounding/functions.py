"""Elementary functions in whole-number arithmetic, with an error that is known.

The bounds of this package may not rest on the C library of the machine that computes them, so the
functions are computed here from integers: a reduction of the argument, then a power series. A
value is a pair ``(n, s)`` that stands for ``n / 2**s``.

:func:`near` promises ``|f(x) - n / 2**s| <= |n / 2**s| / 2**bits``. The comments count the errors
in units of the last bit; the count leaves at least four bits to spare. ``tests/unit/
test_rounding_functions.py`` compares the results with values that were computed elsewhere.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from fractions import Fraction
from functools import cache, lru_cache
from typing import Final

from ykn._core.numbers import pi

__all__ = [
    "FUNCTIONS",
    "enclose",
    "near",
    "pi",
    "power",
    "quadrant",
    "to_float_down",
    "to_float_up",
]

#: A value ``n / 2**s``.
Scaled = tuple[int, int]

_INF: Final = math.inf
#: Bits of the values from which :func:`enclose` takes its two floats.
_BITS: Final = 66


# --- constants ----------------------------------------------------------------------------------


@cache
def _log_of_two(bits: int) -> int:
    """``log(2) * 2**bits``, off by less than 2: ``2 atanh(1/3)``."""
    term = (1 << (bits + 32)) // 3
    total, n = term, 1
    while term:
        term //= 9
        n += 2
        total += term // n
    return total >> 31


# --- series -------------------------------------------------------------------------------------


def _exp_series(r: int, bits: int) -> int:
    """``exp(r / 2**bits) * 2**bits`` for ``|r| <= 2**bits``, off by less than 2.

    The series is summed for ``r / 256``: every term is off by less than 2.1 and there are fewer
    than 100 (``bits < 2000``). Squaring eight times multiplies the relative error by 256, which
    the 24 bits that are dropped at the end hold.
    """
    inner = bits + 24
    t = r << 16  # r / 2**bits / 256, with ``inner`` bits after the point
    total = term = 1 << inner
    n = 0
    while term not in (0, -1):
        n += 1
        term = (term * t >> inner) // n
        total += term
    for _ in range(8):
        total = total * total >> inner
    return total >> 24


def _sin_cos(r: int, scale: int, bits: int) -> tuple[Scaled, Scaled]:
    """Sine and cosine of ``r / 2**scale``, at most ``pi/4 + 2**-8`` in size, to ``bits`` bits.

    Both are sums of fewer than 60 terms (``bits < 500``) that are off by less than 1.3 each, in
    units of ``2**-(bits + 16)``. The sine is ``r`` times its series, so it is as exact as ``r``.
    """
    inner = bits + 16
    square = r * r
    shift = 2 * scale - inner
    square = square >> shift if shift >= 0 else square << -shift
    sine = cosine = term = 1 << inner
    n = 2
    while term not in (0, -1):
        term = -(term * square >> inner) // n  # r**n / n! of the cosine
        cosine += term
        term //= n + 1  # r**n / (n + 1)! of the sine, divided by r
        sine += term
        n += 2
    return (r * sine, scale + inner), (cosine, inner)


# --- the functions: x is num / den, den > 0 -------------------------------------------------------


def _lead(num: int, den: int) -> int:
    """How many bits after the point the first digit of ``num / den`` comes, at least 0."""
    return max(0, den.bit_length() - abs(num).bit_length() + 1)


def _exp(num: int, den: int, bits: int) -> Scaled:
    if abs(num) > den << 24:
        raise OverflowError("the exponential of a number beyond 2**24")
    k = ((num << 64) // den) // _log_of_two(64)
    scale = bits + 8
    extra = abs(k).bit_length() + 4
    rest = (num << (scale + extra)) // den - k * _log_of_two(scale + extra)
    # off by 1 + 2 |k| before the shift and by less than 2 after it
    return _exp_series(rest >> extra, scale), scale - k


def _log(num: int, den: int, bits: int) -> Scaled:
    if num <= 0:
        raise ValueError("the logarithm of a number that is not positive")
    if num == den:
        return 0, 0
    e = num.bit_length() - den.bit_length()
    a, b = (num, den << e) if e >= 0 else (num << -e, den)
    if 2 * a > 3 * b:
        b, e = 2 * b, e + 1
    elif 4 * a < 3 * b:
        a, e = 2 * a, e - 1
    # x = a / b * 2**e with a / b in [3/4, 3/2]; near 1, e is 0 and nothing cancels.
    scale = bits + 16 + (abs(e).bit_length() if e else _lead(a - b, a + b))
    z = ((a - b) << scale) // (a + b)
    square = z * z >> scale
    total, term, n = z, z, 1
    while term not in (0, -1):  # fewer than scale / 4 terms, each off by less than 2
        term = term * square >> scale
        n += 2
        total += term // n
    return 2 * total + e * _log_of_two(scale), scale


def _reduced(num: int, den: int, bits: int) -> tuple[int, int, int]:
    """``(k, r, s)`` with ``x = k pi/2 + r / 2**s``, ``|r / 2**s| < pi/4 + 2**-8``.

    ``r`` is off by less than 2 and has at least ``bits`` bits, however near ``x`` is to a multiple.
    """
    if 10 * abs(num) < 7 * den:
        scale = bits + _lead(num, den)
        return 0, (num << scale) // den, scale
    size = (abs(num) // den).bit_length()
    scale = bits + 8
    while True:
        inner = scale + size + 4
        half = pi(inner - 1)
        x = (num << inner) // den
        k = (2 * x + half) // (2 * half)
        rest = (x - k * half) >> (size + 4)
        missing = bits - abs(rest).bit_length()
        if missing <= 0:
            return k, rest, scale
        scale += missing + 8


def _sine(num: int, den: int, bits: int) -> Scaled:
    k, rest, scale = _reduced(num, den, bits + 8)
    n, s = _sin_cos(rest, scale, bits)[k % 2]
    return (-n if k % 4 in (2, 3) else n), s


def _cosine(num: int, den: int, bits: int) -> Scaled:
    k, rest, scale = _reduced(num, den, bits + 8)
    n, s = _sin_cos(rest, scale, bits)[1 - k % 2]
    return (-n if k % 4 in (1, 2) else n), s


def _quotient(a: Scaled, b: Scaled, bits: int) -> Scaled:
    """``a / b`` to ``bits`` bits, rounded down."""
    shift = bits + 2 + abs(b[0]).bit_length() - abs(a[0]).bit_length()
    top, bottom = (a[0] << shift, b[0]) if shift >= 0 else (a[0], b[0] << -shift)
    return top // bottom, shift + a[1] - b[1]


def _tangent(num: int, den: int, bits: int) -> Scaled:
    k, rest, scale = _reduced(num, den, bits + 8)
    sine, cosine = _sin_cos(rest, scale, bits + 4)
    if k % 2:
        sine, cosine = cosine, (-sine[0], sine[1])
    return _quotient(sine, cosine, bits + 4)


def _arctan(num: int, den: int, bits: int) -> Scaled:
    if num < 0:
        n, s = _arctan(-num, den, bits)
        return -n, s
    if num > den:
        n, s = _arctan(den, num, bits + 4)
        return (pi(s - 1) if s > 0 else 0) - n, s
    # The value of the C library is only a first guess y. The rest is the arctangent of
    # t = (x cos y - sin y) / (cos y + x sin y), which is found exactly enough whatever y is.
    scale = bits + 16 + _lead(num, den)
    try:
        guess = round(Fraction(math.atan(num / den)) * (1 << scale))
    except (OverflowError, ValueError):
        guess = 0
    for _ in range(40):
        (sine, a), (cosine, b) = _sin_cos(guess, scale, bits + 20 + _lead(num, den))
        sine, cosine = _at(sine, a, scale + 8), _at(cosine, b, scale + 8)
        top = num * cosine - den * sine
        bottom = den * cosine + num * sine
        t = (top << scale) // bottom
        if 5 * (scale - abs(t).bit_length()) > scale + 2:  # t**5 / 5 is below the last bit
            cube = t * t * t >> (2 * scale)
            return guess + t - cube // 3, scale
        guess += t
    raise ArithmeticError("the arctangent did not settle")  # pragma: no cover - t shrinks


def _at(n: int, s: int, scale: int) -> int:
    """``n / 2**s`` in units of ``2**-scale``, rounded down."""
    return n << (scale - s) if scale >= s else n >> (s - scale)


def _arcsine(num: int, den: int, bits: int) -> Scaled:
    if abs(num) == den:
        half = pi(bits + 7)
        return (half if num > 0 else -half), bits + 8
    root = math.isqrt((den * den - num * num) << (2 * bits + 40))
    return _arctan(num << (bits + 20), root, bits + 4)


def _arccosine(num: int, den: int, bits: int) -> Scaled:
    if num == den:
        return 0, 0
    if num == -den:
        return pi(bits + 8), bits + 8
    root = math.isqrt((den - num) * (den + num) << (2 * bits + 40))
    n, s = _arctan(root, (den + num) << (bits + 20), bits + 4)
    return n, s - 1


def _with_inverse(num: int, den: int, bits: int) -> tuple[int, int, int]:
    """``exp(x)`` and ``exp(-x)`` in the same units, exact enough for their difference."""
    more = bits + _lead(num, den) + 8
    (n, s), (m, t) = _exp(num, den, more), _exp(-num, den, more)
    scale = max(s, t)
    return n << (scale - s), m << (scale - t), scale


def _sinh(num: int, den: int, bits: int) -> Scaled:
    up, down, scale = _with_inverse(num, den, bits)
    return up - down, scale + 1


def _cosh(num: int, den: int, bits: int) -> Scaled:
    up, down, scale = _with_inverse(num, den, bits)
    return up + down, scale + 1


def _tanh(num: int, den: int, bits: int) -> Scaled:
    if abs(num) > bits * den:  # 1 - 2 exp(-2 |x|): what is missing to 1 is below the last bit
        return (1 if num > 0 else -1), 0
    up, down, _ = _with_inverse(num, den, bits)
    return _quotient((up - down, 0), (up + down, 0), bits + 4)


def _arsinh(num: int, den: int, bits: int) -> Scaled:
    """``log(x + sqrt(x^2 + 1))`` of ``|x|``, where nothing cancels."""
    more, size = bits + 12, abs(num)
    root = math.isqrt((num * num + den * den) << (2 * more))
    n, s = _log((size << more) + root, den << more, bits + 4)
    return (n if num > 0 else -n), s


def _arcosh(num: int, den: int, bits: int) -> Scaled:
    """``log(x + sqrt((x - 1)(x + 1)))`` for ``x >= 1``."""
    if num < den:
        raise ValueError("acosh of a number below 1")
    more = bits + 12
    root = math.isqrt((num - den) * (num + den) << (2 * more))
    return _log((num << more) + root, den << more, bits + 4)


def _artanh(num: int, den: int, bits: int) -> Scaled:
    """Half of ``log((1 + x) / (1 - x))``, the logarithm of a fraction."""
    size = abs(num)
    if size >= den:
        raise ValueError("atanh of a number that is not between -1 and 1")
    n, s = _log(den + size, den - size, bits)
    return (n if num > 0 else -n), s + 1


def _expm1(num: int, den: int, bits: int) -> Scaled:
    n, s = _exp(num, den, bits + _lead(num, den) + 8)
    return (n - (1 << s), s) if s >= 0 else ((n << -s) - 1, 0)


def _log1p(num: int, den: int, bits: int) -> Scaled:
    return _log(num + den, den, bits)


def _log2(num: int, den: int, bits: int) -> Scaled:
    return _quotient(_log(num, den, bits + 4), (_log_of_two(bits + 8), bits + 8), bits + 4)


def _log10(num: int, den: int, bits: int) -> Scaled:
    return _quotient(_log(num, den, bits + 4), _log(10, 1, bits + 4), bits + 4)


#: What :func:`near` computes, by the names of :mod:`math`. The arguments must be in the domain.
FUNCTIONS: Final[dict[str, Callable[[int, int, int], Scaled]]] = {
    "exp": _exp,
    "log": _log,
    "sin": _sine,
    "cos": _cosine,
    "tan": _tangent,
    "asin": _arcsine,
    "acos": _arccosine,
    "atan": _arctan,
    "sinh": _sinh,
    "cosh": _cosh,
    "tanh": _tanh,
    "asinh": _arsinh,
    "acosh": _arcosh,
    "atanh": _artanh,
    "expm1": _expm1,
    "log1p": _log1p,
    "log2": _log2,
    "log10": _log10,
}

#: Where a function is 0 or 1, it is so exactly.
_EXACT: Final = {
    ("exp", 0): 1,
    ("sin", 0): 0,
    ("cos", 0): 1,
    ("tan", 0): 0,
    ("asin", 0): 0,
    ("acos", 1): 0,
    ("atan", 0): 0,
    ("sinh", 0): 0,
    ("cosh", 0): 1,
    ("tanh", 0): 0,
    ("asinh", 0): 0,
    ("acosh", 1): 0,
    ("atanh", 0): 0,
    ("expm1", 0): 0,
    ("log1p", 0): 0,
    ("log", 1): 0,
    ("log2", 1): 0,
    ("log10", 1): 0,
}


def near(name: str, x: Fraction | float, bits: int) -> Scaled:
    """``(n, s)`` with ``|f(x) - n / 2**s| <= |n / 2**s| / 2**bits``."""
    if (name, x) in _EXACT:
        return _EXACT[name, x], 0  # type: ignore[index]  # a float equals the whole number
    return FUNCTIONS[name](*x.as_integer_ratio(), bits)


def power(x: Fraction | float, y: Fraction | float, bits: int) -> Scaled:
    """``x ** y`` for ``x > 0``, as :func:`near` gives a function."""
    if x == 1 or y == 0:
        return 1, 0
    top, bottom = y.as_integer_ratio()
    num, den = x.as_integer_ratio()
    size = (abs(top) * max(num.bit_length(), den.bit_length()) // bottom).bit_length()
    n, s = _log(num, den, bits + size + 12)
    n *= top  # y log(x), off by less than 2**-(bits + 8)
    return _exp(n, bottom << s, bits + 4) if s >= 0 else _exp(n << -s, bottom, bits + 4)


def quadrant(x: float) -> int:
    """The whole number ``k`` with ``k pi/2 <= x < (k + 1) pi/2``."""
    num, den = x.as_integer_ratio()
    k, rest, _ = _reduced(num, den, 8)
    return k if rest > 0 or num == 0 else k - 1


# --- to floats ----------------------------------------------------------------------------------


def to_float_down(n: int, s: int) -> float:
    """The largest float that is not above ``n / 2**s``."""
    value = _nearest(n, s)
    if value == _INF:
        return math.nextafter(_INF, 0.0)
    if value == -_INF:
        return value
    top, bottom = value.as_integer_ratio()
    above = top << s > n * bottom if s >= 0 else top > (n << -s) * bottom
    return math.nextafter(value, -_INF) if above else value


def to_float_up(n: int, s: int) -> float:
    """The smallest float that is not below ``n / 2**s``."""
    return -to_float_down(-n, s)


def _nearest(n: int, s: int) -> float:
    try:
        return n / (1 << s) if s >= 0 else float(n << -s)
    except OverflowError:
        return _INF if n > 0 else -_INF


def _around(value: Scaled) -> tuple[float, float]:
    n, s = value
    n, s = n << 8, s + 8  # room for the error of a short n
    slack = (abs(n) >> _BITS) + 1
    return to_float_down(n - slack, s), to_float_up(n + slack, s)


@lru_cache(maxsize=1 << 16)
def enclose(name: str, x: float) -> tuple[float, float]:
    """Two floats with ``f(x)`` between them, next to each other or nearly so."""
    if (name, x) in _EXACT:
        value = float(_EXACT[name, x])  # type: ignore[index]
        return value, value
    if name == "exp" and abs(x) > 800.0:
        return (math.nextafter(_INF, 0.0), _INF) if x > 0 else (0.0, 5e-324)
    if name in ("sinh", "cosh", "expm1") and abs(x) > 800.0:
        if x > 0 or name == "cosh":
            return math.nextafter(_INF, 0.0), _INF
        if name == "sinh":
            return -_INF, -math.nextafter(_INF, 0.0)
        return -1.0, math.nextafter(-1.0, 0.0)
    if name == "tanh" and abs(x) > 40.0:
        nearly = math.nextafter(1.0, 0.0)
        return (nearly, 1.0) if x > 0 else (-1.0, -nearly)
    return _around(near(name, x, _BITS))
