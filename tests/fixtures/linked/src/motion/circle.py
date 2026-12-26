"""A body on a circle around another one."""

import math
from dataclasses import dataclass

MU_EARTH = 398600.4418


def period(r, mu=MU_EARTH):
    return 2 * math.pi * math.sqrt(r**3 / mu)


def period_without_root(r, mu):
    return 2 * math.pi * r**3 / mu


def half_period(r, mu):
    return math.pi * math.sqrt(r**3 / mu)


def rate(r, mu):
    """Angular rate, by way of the period."""
    return 2 * math.pi / period(r, mu)


def speed(r):
    """For the Earth alone: the constant is not an argument."""
    if r <= 0:
        raise ValueError("a radius is positive")
    return math.sqrt(MU_EARTH / r)


def speed_near(r, mu, bound):
    """Refuses more than the theory does."""
    if r > bound:
        raise ValueError("too far away")
    return math.sqrt(mu / r)


def velocity(r, mu, angle):
    v = math.sqrt(mu / r)
    return -v * math.sin(angle), v * math.cos(angle)


def velocity_other_way(r, mu, angle):
    v = math.sqrt(mu / r)
    return -v * math.sin(angle), -v * math.cos(angle)


def angle_of(x, y):
    return math.atan2(y, x)


def radius_from_angle(x, y):
    """Uses an angle on the way that cancels."""
    angle = math.atan2(y, x)
    return x * math.cos(angle) + y * math.sin(angle)


def acceleration(state, mu):
    x, y, vx, vy = state
    r = math.hypot(x, y)
    return [vx, vy, -mu * x / r**3, -mu * y / r**3]


def acceleration_with_a_slip(state, mu):
    x, y, vx, vy = state
    r = math.hypot(x, y)
    return [vx, vy, -mu * x / r**2, -mu * y / r**3]


@dataclass(frozen=True)
class Circle:
    radius: float
    mu: float

    def speed(self):
        return math.sqrt(self.mu / self.radius)


@dataclass(frozen=True)
class Shape:
    period: float
    rate: float


def shape(r, mu):
    return Shape(period=period(r, mu), rate=rate(r, mu))


def until_small(mean):
    """No number of turns is known beforehand."""
    guess = mean
    while abs(math.cos(guess) - guess) > 1e-12:
        guess = math.cos(guess)
    return guess


def uses_it(r, mu):
    return until_small(r) * math.sqrt(mu / r)


def branches(r, mu):
    if mu > 1:
        return math.sqrt(mu / r)
    return math.sqrt(mu) / math.sqrt(r)


def never_under(r, mu):
    """The second way does not exist where the theory holds."""
    if r > 0:
        return math.sqrt(mu / r)
    return 0.0


def power(r, mu, degree=2):
    return mu / r**degree


def asks_for_more(r, mu):
    """Asks the function that iterates for something that the theory does not speak of."""
    return until_small(2 * r) * math.sqrt(mu / r)


def flattened(r, mu, j2, radius):
    """Gravity above the equator of a flattened body."""
    return mu / r**2 * (1 + 1.5 * j2 * (radius / r) ** 2)


def newton_root(number):
    """A square root by ten steps of Newton's method."""
    guess = (1 + number) / 2
    for _ in range(10):
        guess = (guess + number / guess) / 2
    return guess


def total(values):
    return sum(values) / len(values)
