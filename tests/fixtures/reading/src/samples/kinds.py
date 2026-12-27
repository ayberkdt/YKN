"""Functions that ask what an argument is: a text, an int, a number or an array."""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from numbers import Integral

import numpy as np

FAST = "fast"
EXACT = "exact"
ROUGH = True
RATE = 0.25


def by_default(x, way=FAST):
    if way == FAST:
        return 2 * x
    return 3 * x


def last_by_default(x, way=EXACT):
    if way == FAST:
        return 2 * x
    elif way == EXACT:
        return 3 * x
    else:
        raise ValueError(way)


def flag_by_default(x, rough=ROUGH):
    return 2 * x if rough else 3 * x


def number_by_default(x, rate=RATE):
    return x * rate


def function_by_default(x, turn=math.sin):
    return 2 * turn(x)


def type_by_default(x, kind=float):
    return kind(x) * 2 if kind is float else x


def triangle(n):
    if not isinstance(n, int):
        raise TypeError("a whole number is needed")
    if n < 0:
        raise ValueError("a positive number is needed")
    return n * (n + 1) / 2


def annotated(x, n: int):
    return int(n) * x if isinstance(n, int) else x


def of_type(x, n: "int"):
    if type(n) is int:
        return x + n
    return x


def of_either(x):
    if isinstance(x, (int, float)):
        return 2 * x
    return x


def of_float(x):
    return 2 * x if isinstance(x, float) else 3 * x


def of_values(x, *, n=3, name="a", box=(1, 2), table=None):
    """Which of these questions Python answers with yes, as the digits of one number."""
    table = {"a": 1} if table is None else table
    answers = (
        isinstance(n, Integral),
        isinstance(n, float),
        isinstance(name, Sequence),
        isinstance(name, (int, float)),
        isinstance(box, (list, Sequence)),
        isinstance(box, list),
        isinstance(table, Mapping),
        isinstance(table, Iterable),
        isinstance(table, Sequence),
        isinstance([x], Iterable),
        isinstance(np.array([x]), np.ndarray),
        isinstance(np.array([x]), Sequence),
        isinstance(True, int),
        isinstance(None, str),
    )
    total = 0
    for answer in answers:
        total = 2 * total + (1 if answer else 0)
    return total + x


@dataclass(frozen=True)
class Orbit:
    """An object that a function can be given."""

    a: float
    mu: float = 1.0

    def rate(self):
        return math.sqrt(self.mu / self.a**3)

    @property
    def energy(self):
        return -self.mu / (2 * self.a)


def turns_of(orbit: Orbit, t):
    """The class is written at the argument."""
    return orbit.rate() * t / (2 * math.pi)


def energy_of(orbit):
    """The class is asked for, and nothing else is accepted."""
    if not isinstance(orbit, Orbit):
        raise TypeError("an orbit is needed")
    return orbit.energy


def longest(values):
    if not isinstance(values, Sequence):
        raise TypeError("a sequence is needed")
    return max(values)


def spelled(text):
    if not isinstance(text, str):
        raise TypeError("a text is needed")
    return float(len(text))


def known_word(x, word):
    return x if word in {"one": 1, "two": 2} else -x


class Shape:
    """A class with one above another."""


class Round(Shape):
    """A shape that is round."""

    def __init__(self, r):
        self.r = r

    def area(self, other):
        return self.r**2 if isinstance(self, Shape) else self.r


def area_of(shape: Shape):
    """Whether it is round depends on what is given."""
    return shape.r**2 if isinstance(shape, Round) else 0.0


def angle_matrix(angle):
    angle = np.asarray(angle)
    out = np.zeros(angle.shape + (2, 2))
    out[..., 0, 0] = np.cos(angle)
    out[..., 0, 1] = -np.sin(angle)
    out[..., 1, 0] = np.sin(angle)
    out[..., 1, 1] = np.cos(angle)
    return out


def of_dimension(x):
    if np.ndim(x) == 0:
        return 2 * x
    return np.sum(x)


def of_shape(x):
    return x if np.shape(x) == () else x[0]


def size(x):
    return x.size


def of_vector(r):
    r = np.asarray(r, dtype=float)
    if r.ndim != 1:
        raise ValueError("a vector is needed")
    return r[0]


def by_text(x, way):
    if way == "fast":
        return 2 * x
    return 3 * x


def by_one_of(x, way):
    return 2 * x if way in ("fast", "quick") else 3 * x


def by_small_letters(x, way):
    return 2 * x if way.lower() == "fast" else 3 * x


def by_key(x, way):
    return {"fast": 2 * x, "exact": 3 * x}[way]


def total(r):
    out = 0.0
    for k in range(r.shape[0]):
        out += r[k]
    return out


def table(x):
    """A table that is gone through line by line."""
    for limit, value in ((1.0, 5.0), (2.0, 7.0), (4.0, 8.0)):
        if x == limit:
            return value
        if x < limit:
            return value / 2
    return 9.0


def positive(x):
    if not x > 0:
        raise ValueError("a positive number is needed")
    return x


def mean_and_limit(values, limit):
    """The one is not read without a length, the other is."""
    checked = [positive(value) for value in values]
    return sum(checked) / len(checked), positive(limit)


def without_none(x):
    if x is None:
        return 0.0
    return 2 * x


def half_width(kind):
    return 1.5 if kind == "uniform" else None


def ends_of(kind):
    a = half_width(kind)
    return () if a is None else (-a, a)
