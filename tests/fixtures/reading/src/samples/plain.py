"""Functions that ykn.reading must read exactly; a test runs them next to what was read."""

import math
from dataclasses import dataclass, replace
from math import cos, sin
from math import sqrt as root
from typing import NamedTuple

from . import constants
from .constants import G0, limits

TABLE = {"earth": 398600.4418, "moon": 4902.800118}
WEIGHTS = (0.25, 0.5, 0.25)
_SCALE = 1.0e3


def falling(t, v0=0.0, g=G0):
    """A constant of another module as a default."""
    return v0 * t - g * t**2 / 2


def literals(x):
    return 1_000.5 * x + 1e-3 / x - 0x10 + 0.5


def powers(x):
    return x**2 + x**-1 + x**0.5 + x**1.5 + x ** (1 / 3) + 2**0.5 + 3**2


def chained(x):
    y = z = x + 1
    y *= 2
    z -= y / 3
    return y, z


def swapped(a, b):
    a, b = b, a
    (c, d), e = (a + b, a - b), 3
    return c * d + e


def branches(x):
    if x < 0:
        return -x
    elif x < 1:
        return x**2
    return 2 * x - 1


def nested(x, y):
    out = x if x > y else y
    if out > 1 and y != 0:
        out = out / y
    elif not out > 1 or x == 2:
        out = out + 1
    return out


def guarded(e):
    """The errors are ways of their own."""
    if not 0 <= e < 1:
        raise ValueError("e")
    assert e != 0.5, "not here"
    return math.sqrt(1 - e**2)


def extremes(x, y):
    return max(x, y, 0.5) - min([x, y]) + abs(x - y) + math.fabs(y)


def newton(m, e):
    angle = m
    for _ in range(6):
        angle -= (angle - e * sin(angle) - m) / (1 - e * cos(angle))
    return angle


def stopping(x):
    guess = x
    for _ in range(5):
        step = (guess * guess - x) / (2 * guess)
        guess -= step
        if abs(step) < 1e-3:
            break
    else:
        guess = -guess
    return guess


def halving(x):
    count = 0
    while x > 1 and count < 8:
        x /= 2
        count += 1
    return x + count


def horner(x):
    total = 0
    for c in (3, -2.5, 0, 1):
        total = total * x + c
    return total


def legendre(x, degree=5):
    before, here = 1.0, x
    for n in range(2, degree + 1):
        before, here = here, ((2 * n - 1) * x * here - (n - 1) * before) / n
    return here


def lists(x, y):
    values = [x, y, x * y]
    values.append(1.5)
    values[0] = values[-1] + 2
    squares = [v**2 for v in values if v != 0]
    pairs = {"a": squares[1], "b": sum(WEIGHTS)}
    pairs["c"] = len(values)
    first, *rest = values
    return pairs["a"] - pairs["b"] + pairs["c"] + first + rest[1] + sum(squares[1:3])


def zipped(x, y):
    out = 0.0
    for i, (a, w) in enumerate(zip((x, y, 1.0), WEIGHTS), start=1):
        out += i * a * w
    return out


def closures(x):
    def twice(v, factor=2):
        return factor * v

    shift = lambda v: v + x  # noqa: E731
    return twice(shift(x)) - twice(1.5, factor=x)


def keywords(x):
    return _mixed(x, scale=3, *(1.5,), **{"offset": x / 2})


def _mixed(x, y, *, scale, offset=1.0):
    return scale * (x - y) + offset


def many(x, *others):
    return x


def helped(x):
    return many(x, 1, 2) + constants.double(x) + limits.top * _SCALE


def tabled(r, body="earth"):
    mu = TABLE[body]
    if body == "moon":
        mu = 2 * mu
    return root(mu / r)


def switched(x, degrees=False, mode=None):
    if degrees:
        x = math.radians(x)
    if mode is None:
        mode = "plain"
    if mode in ("plain", "simple"):
        return sin(x)
    raise ValueError(mode)


def angles(x, y):
    return math.atan2(y, x) + math.hypot(x, y) + math.degrees(math.atan(x)) + math.tau * x


def sums(x, y):
    return math.fsum([x, y, -x]) + math.dist((x, y), (1, 2)) + math.log(1 + x * x, 10)


def warned(x):
    import warnings

    if x > 2:
        warnings.warn("large", stacklevel=2)
    print("here")
    try:
        out = 1 / (1 + x * x)
    except ZeroDivisionError:
        out = 0
    return out


def same_test_twice(x):
    out = 1.0
    if x < 1:
        out += x
    if x >= 1:
        out *= 2
    if x > 1 or x < 1:
        out -= 1
    return out


@dataclass(frozen=True)
class Orbit:
    a: float
    e: float = 0.0
    MU = 398600.4418

    @property
    def parameter(self):
        return self.a * (1 - self.e**2)

    def radius(self, angle):
        return self.parameter / (1 + self.e * math.cos(angle))

    def speed(self, angle):
        r = self.radius(angle)
        return math.sqrt(self.MU * (2 / r - 1 / self.a))

    @staticmethod
    def circular(r, mu=MU):
        return math.sqrt(mu / r)

    @classmethod
    def round(cls, a):
        return cls(a).radius(0.0) + cls.MU


class Point(NamedTuple):
    x: float
    y: float = 1.0

    def size(self):
        return math.hypot(self.x, self.y)


def objects(a, e):
    orbit = Orbit(a, e=e)
    wider = replace(orbit, a=2 * a)
    p = Point(a)
    x, y = p
    return orbit.speed(1.0) + wider.parameter + p.size() + x * y + p[0] + Orbit.circular(a)


def shared(x):
    """The same expression twice is rounded once."""
    return (x + 0.1) * (x + 0.1) - (x + 0.1)


def thousands_of_terms(x):
    return sum(math.sin(x) for _ in range(3000))


def softened(x):
    return math.log1p(x) + 1


def settled(x):
    """The second question is answered by the first one."""
    if x < 0.5:
        return x if x <= 1 else 2 * x
    if x >= 0.25 and x != 0:
        return 3 * x
    return 4 * x


def outside(x):
    if not 0 < x < 1:
        raise ValueError("between 0 and 1")
    if x <= 0 or x > 1 or x == 1:
        return 0.0
    return 1 - x


def rest(x, y):
    """What is left of 1 can be smaller than any number of digits that is tried first."""
    return 1 - math.tanh(x * y)


def scaled(x, power=2.0, factor=1.0):
    return factor * x**power + factor


RAD = 0.017453292519943295


def in_radians(degrees):
    return degrees * RAD


def root_of_a_ratio(p, q, L, D):
    return p * math.sqrt(q / (L * D))


def halves(x, kind):
    """Only one of the two ways has a name for the same number."""
    if kind > 0:
        half = 0.5 * x
        return half * (1 + half)
    return 1 + 0.5 * x


def beyond_all_numbers(x):
    return math.exp(math.exp(x))
