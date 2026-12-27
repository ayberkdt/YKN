"""A satellite in space, with arrays for its vectors."""

import numpy as np


def acceleration(r, mu):
    return -mu * r / np.linalg.norm(r) ** 3


def acceleration_in_a_loop(r, mu):
    distance = np.sqrt(r[0] ** 2 + r[1] ** 2 + r[2] ** 2)
    out = np.zeros(3)
    for k in range(3):
        out[k] = -mu * r[k] / distance**3
    return out


def wrong_power(r, mu):
    return -mu * r / np.linalg.norm(r) ** 2


def wrong_in_one_place(r, mu):
    out = -mu * r / np.linalg.norm(r) ** 3
    out[1] = out[1] * 1.001
    return out


def angular_momentum(r, v):
    return np.cross(r, v)


def turned(r, v):
    return np.cross(v, r)


def eccentricity(r, v, mu):
    h = angular_momentum(r, v)
    return np.cross(v, h) / mu - r / np.linalg.norm(r)


def energy(r, v, mu):
    return v @ v / 2 - mu / np.linalg.norm(r)


def rates(t, state, mu):
    """What a solver of differential equations asks for."""
    r, v = state[:3], state[3:]
    return np.concatenate([v, acceleration(r, mu)])


def distance_from_shape(r, e):
    """How far the nearest point would be if the satellite were there."""
    return np.sum(np.asarray(r) * e, axis=0) / np.linalg.norm(e)


def along_the_axis(h):
    return h[2]
