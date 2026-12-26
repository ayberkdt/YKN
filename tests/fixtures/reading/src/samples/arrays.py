"""The same with NumPy."""

import numpy as np
from numpy import linalg

MU = 398600.4418


def kepler_force(r):
    """r is a vector of three numbers."""
    return -MU * r / np.linalg.norm(r) ** 3


def energy(state):
    r, v = state[:3], state[3:6]
    return np.dot(v, v) / 2 - MU / linalg.norm(r)


def momentum(r, v):
    h = np.cross(r, v)
    return np.sqrt(h @ h)


def turned(r, angle):
    c, s = np.cos(angle), np.sin(angle)
    m = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    return m @ r


def elementwise(x):
    a = np.array([x, 2 * x, 1.0])
    b = np.where(x > 0, a, -a)
    return (np.exp(-(b**2)) + np.sin(a)).sum() + np.clip(x, -1.0, 1.0) + np.sign(x)


def filled(x):
    out = np.zeros((2, 2))
    out[0, 1] = x
    out[1][0] = -x
    return out.T[0, 1] - out[0, 1] + np.eye(2)[1, 1] + out.shape[0]


def angles(x, y):
    return np.arctan2(y, x) + np.hypot(x, y) + np.deg2rad(x) + np.maximum(x, y) + np.square(y)
