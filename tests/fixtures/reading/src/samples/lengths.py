"""Functions of lists and arrays that do not say how long those are."""

import math

import numpy as np


def mean(x):
    return sum(x) / len(x)


def variance(x):
    m = mean(x)
    return sum((v - m) ** 2 for v in x) / (len(x) - 1)


def root_mean_square(residuals):
    total = 0.0
    for r in residuals:
        total += r * r
    return math.sqrt(total / len(residuals))


def weighted(values, weights):
    if len(values) != len(weights):
        raise ValueError("lengths")
    return sum(w * v for w, v in zip(weights, values)) / sum(weights)


def polynomial(coefficients, x):
    out = 0.0
    for c in reversed(coefficients):
        out = out * x + c
    return out


def largest(x):
    if len(x) < 4:
        raise ValueError("too few")
    return max(x)


def middle(x):
    if len(x) % 2 == 1:
        raise ValueError("no middle pair")
    return (x[len(x) // 2 - 1] + x[len(x) // 2]) / 2


def centre(points):
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def applied(rows, x):
    return [sum(a * b for a, b in zip(row, x)) for row in rows]


def quadratic(P, x):
    return x @ P @ x


def predicted(F, P, Q):
    return F @ P @ F.T + Q


def scatter(rows):
    a = np.asarray(rows)
    return a.T @ a / a.shape[0]


def checked(x):
    values = _numbers(x)
    return values[0] + values[-1]


def _numbers(x):
    out = [float(v) for v in x]
    if not all(math.isfinite(v) for v in out):
        raise ValueError("finite")
    return out


def of_many(x):
    if isinstance(x, (int, float)):
        raise TypeError("a list")
    return x[0] * len(x)


class Sample:
    def __init__(self, values):
        self.values = values

    def spread(self):
        return max(self.values) - min(self.values)


def number_or_list(x, k):
    if k > 0:
        return k
    return sum(x)


def never(x):
    if len(x) != 7:
        raise ValueError("seven")
    return sum(x)


def keyed(table):
    return sum(table["x"])


def refused(x):
    return sum(x) + unknown_thing  # noqa: F821


def compared(x):
    if len(x) < 3:
        raise ValueError("three or more")
    total = 0.0
    for one in x:
        for two in x:
            if one > 2 * two:
                total += one - two
    return total


def handed_on(x, order):
    return _picked(x, order)


def _picked(x, order):
    return [x[k] for k in order]
