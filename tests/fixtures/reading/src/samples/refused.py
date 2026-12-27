"""Functions that are not read, each for its own reason."""

import functools
import math
import random


def jumps(x):
    return math.floor(x)


def remainder(x):
    return x % (2 * math.pi)


def endless(x):
    while x > 1:
        x = x / 2
    return x


def turns(x, n):
    return sum(x**k for k in range(n))


def unknown_library(x):
    return random.random() * x


def generator(x):
    yield x


async def waits(x):
    return x


def written(x, out):
    out.value = x
    return x


def wrapped_by(function):
    return function


@functools.total_ordering
def decorated(x):
    return x


def nothing(x):
    x + 1


def recursive(x):
    return recursive(x / 2) + 1


def text(x):
    return f"{x}"


def lengths(r):
    return sum(r)


def caught(x):
    try:
        if x < 0:
            raise ValueError
        return math.sqrt(x)
    except ValueError:
        return 0.0


def anything(*values):
    return values[0]


def callback(f, x):
    return f(x) - f(2 * x)


def kept(x):
    """What is not read does not matter where the result does not depend on it."""
    label = f"{x:.3f}"
    del label
    seed = random.random()
    return x * 2


def root_of_an_array(a):
    return math.sqrt(a)


def powers_of_an_array(a):
    return math.pow(a, 2)


def angles_of_arrays(a):
    return math.atan2(a, a)


def size_of_a_list(x, y):
    return abs([x, y])
