"""What a satellite sees of the Earth."""

import math

from orbits.kepler import MU_EARTH, position

EARTH_RADIUS = 6378.137  # km


def altitude(t, a, e):
    """Height above a spherical Earth."""
    return math.hypot(*position(t, a, e)) - EARTH_RADIUS


def horizon(height, radius=EARTH_RADIUS):
    """Angle at the centre of the Earth to the horizon: cos(theta) = R/(R + h)."""
    return math.acos(radius / (radius + height))


def coverage(t, a, e):
    """Share of the surface that the satellite sees."""
    return (1 - math.cos(horizon(altitude(t, a, e)))) / 2


def speed(t, a, e, mu=MU_EARTH):
    """Speed on the orbit, from its energy: v^2 = mu*(2/r - 1/a)."""
    distance = math.hypot(*position(t, a, e, mu))
    return math.sqrt(mu * (2 / distance - 1 / a))
