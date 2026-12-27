"""Functions of vectors as programs have them, right and wrong ones."""

import math

import numpy as np

MU = 398600.4418


def gravity(r, mu=MU):
    return -mu * r / np.linalg.norm(r) ** 3


def in_plane_only(r, mu):
    """Forgets the third number."""
    return -mu / np.sqrt(r[0] ** 2 + r[1] ** 2)


def unpacked(r, mu):
    x, y, _ = r
    return -mu / math.sqrt(x * x + y * y)


def two_lengths(r, flat):
    if flat > 0:
        x, y = r
        return x * y
    x, y, z = r
    return x * y * z


def motion(t, state, mu):
    """The rate of change of a state (r, v)."""
    r, v = state[:3], state[3:]
    return np.concatenate([v, -mu * r / np.linalg.norm(r) ** 3])


def momentum(r, v):
    return np.cross(r, v)


def momentum_slip(r, v):
    """The sign of the second number is wrong."""
    return np.array(
        [r[1] * v[2] - r[2] * v[1], r[0] * v[2] - r[2] * v[0], r[0] * v[1] - r[1] * v[0]]
    )


def frame(r, v):
    """Two vectors at once."""
    h = np.cross(r, v)
    return h, np.cross(v, h)


def eccentricity(r, v, mu):
    h = np.cross(r, v)
    return np.cross(v, h) / mu - r / np.linalg.norm(r)


def spin(a, w):
    """In a plane."""
    return np.array([-w * a[1], w * a[0]])


def matrix(m, x):
    return m @ x


def either(r, k):
    if k < 0:
        return 0.0
    return k * np.dot(r, r)


def by_rounding(x):
    """x/3*3 is x, so the first return is never reached."""
    if x / 3 * 3 > x:
        return 0.0
    return x


class Body:
    def __init__(self, mu, r):
        self.mu = mu
        self.r = r

    def potential(self):
        x, y, z = self.r
        return -self.mu / math.sqrt(x * x + y * y + z * z)


def outside(r, radius):
    if np.linalg.norm(r) < radius:
        raise ValueError("inside")
    return np.linalg.norm(r) - radius


class Probe:
    """Arrays as attributes: the source does not say how long they are."""

    def __init__(self, r, v):
        self.r = r
        self.v = v

    def momentum(self):
        return np.cross(self.r, self.v)

    def turned(self):
        """Both names are the same array."""
        where = self.r
        where[0] = 0.0
        return self.r[0] + self.r[1]


def radial(r, v):
    return np.dot(v, r) / np.linalg.norm(r)


def flat_motion(y, mu):
    """Four numbers: a place and a velocity in a plane."""
    place, velocity = y[:2], y[2:]
    return np.concatenate([velocity, -mu * place / np.linalg.norm(place) ** 3])


def reversed_axis(r):
    """Not a multiple of r: two numbers have changed places."""
    return np.array([r[1], r[0], r[2]])


def two_numbers(x_0, x_1):
    """Two numbers with names like those of an array."""
    y_0 = x_0 * 2
    y_1 = x_1 * 2
    return y_0 * y_1 + y_0
