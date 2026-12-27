"""Where a body is on its orbit, by Kepler's laws."""

import math

MU_EARTH = 398600.4418  # km^3/s^2


def period(a, mu=MU_EARTH):
    """Orbital period of an ellipse with semi-major axis a."""
    return 2 * math.pi * math.sqrt(a**3 / mu)


def mean_motion(a, mu=MU_EARTH):
    """Mean angular rate, n = sqrt(mu/a^3)."""
    return 2 * math.pi / period(a, mu)


def eccentric_anomaly(mean, e):
    """The angle E with E - e sin E = mean, by Newton's method."""
    angle = mean + e * math.sin(mean)
    for _ in range(20):
        angle -= (angle - e * math.sin(angle) - mean) / (1 - e * math.cos(angle))
    return angle


def position(t, a, e, mu=MU_EARTH):
    """Position in the plane of the orbit, t after the closest approach."""
    angle = eccentric_anomaly(mean_motion(a, mu) * t, e)
    return a * (math.cos(angle) - e), a * math.sqrt(1 - e**2) * math.sin(angle)
