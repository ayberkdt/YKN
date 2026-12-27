"""Functions of probabilities and of whole numbers, and lists that an annotation describes."""

import math
from collections.abc import Sequence
from statistics import NormalDist

Row = tuple[float, float]


def tail(z):
    return math.erfc(z / math.sqrt(2)) / 2


def below(z):
    return (1 + math.erf(z / math.sqrt(2))) / 2


def crossing(threshold, mean, spread):
    normal = NormalDist(mean, spread)
    return 1 - normal.cdf(threshold), normal.pdf(threshold), normal.zscore(threshold)


def standard(x):
    return NormalDist().cdf(x) - NormalDist().cdf(-x)


def quantile(p, mean, spread):
    return NormalDist(mean, spread).inv_cdf(p)


def weibull_mean(shape, scale):
    return scale * math.gamma(1 + 1 / shape)


def log_beta(a, b):
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def edge(volume):
    return math.cbrt(volume)


def failures(p):
    n, k = 5, 2
    return math.comb(n, k) * p**k * (1 - p) ** (n - k) / math.factorial(3) * math.gcd(12, 18)


def halved(x):
    return math.ldexp(x, -3)


def total(x: Sequence[float]) -> float:
    return sum(x) + len(x)


def first_of(pairs: list[tuple[float, float]]) -> float:
    return sum(a for a, _ in pairs) / len(pairs)


def both(row: Row, k: float) -> float:
    return k * row[0] + row[1]


def joined(x: list[float], y: list[float]) -> float:
    return sum(x + y)


def perhaps(x: "Sequence[float] | None" = None, k: float = 1.0) -> float:
    if x is None:
        return k
    return k * sum(x)


def twice(x):
    n = len(x)
    return sum(2 * x) / n
