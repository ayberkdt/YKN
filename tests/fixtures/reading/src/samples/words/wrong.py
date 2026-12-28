"""The same docstrings and others like them, over code with one mistake in it."""

import math

MU = 398600.4418


def speed_by_vis_viva(r, a, mu=MU):
    """Speed on an orbit from v² = GM(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r + 1 / a))


def specific_energy(semi_major_axis, mu=MU):
    """Specific orbital energy, E = -mu / (2a).

    Args:
        semi_major_axis: a in km.
        mu: gravitational parameter.

    Returns:
        Specific energy in km^2/s^2.
    """
    return -mu / semi_major_axis


def j2_raan_rate(a, e, i, re=6378.137, j2=1.08263e-3, mu=MU):
    """Secular drift of the node due to J2.

    dΩ/dt = -3/2 n J2 (Re/p)² cos(i), with n = sqrt(mu/a³) and p = a(1 − e²).

    i in rad.
    """
    n = math.sqrt(mu / a**3)
    p = a * (1 - e**2)
    return -1.5 * n * j2 * (re / p) * math.cos(i)


def third_law_of_kepler(a, mu=MU):
    """Orbital period.

    Kepler's third law:

        T = 2π √(a³/μ)

    Returns
    -------
    T : float
    """
    return 2 * math.pi * math.sqrt(a**2 / mu)


def heat(m, cp, t1, t2):
    """Heat Q = m c_p (T2 - T1) that a stream takes up."""
    return m * cp * (t2 + t1)


def push_where(m, a):
    """The force F = m a where a is the acceleration."""
    return m + a


def push_where_behind_a_comma(m, a):
    """The force F = m a, where a is the acceleration."""
    return m + a


def push_with(m, a):
    """The force F = m a, with a in m/s^2."""
    return m + a


def push_in_brackets(m, a):
    """The force F = m a (in newtons)."""
    return m + a


def push_that(m, a):
    """The force F = m a that moves a body."""
    return m + a


def push_of(m, a):
    """The force F = m a of a rocket."""
    return m + a


def push_for_a_body(m, a):
    """F = m a for a body of constant mass."""
    return m + a


def push_with_its_unit(m, a):
    """F = m a [N]"""
    return m + a


def push_in(m, a):
    """F = m a in newtons."""
    return m + a


def push_if(m, a):
    """F = m a if a > 0."""
    return m + a


def push_from(m, a):
    """Computes the force F = m*a from the mass and the acceleration."""
    return m + a


def push_behind_a_colon(m, a):
    """Newton's second law: F = m*a"""
    return m + a


def push_and_another_sentence(m, a):
    """F = m*a. Both in SI units."""
    return m + a


def push_and_a_dash(m, a):
    """F = m*a - no friction."""
    return m + a


def push_and_a_reference(m, a):
    """Force, F = m*a; see Newton (1687)."""
    return m + a


def ideal_gas(P, V, n, R=8.314):
    """Ideal gas law. Solves PV = nRT for T."""
    return P * V / n


def kinetic_energy(m, v):
    """Calculate the kinetic energy.

    Formula: E_k = 0.5 * m * v**2
    """
    return 0.5 * m * v


def normal_density(x, mu, sigma):
    """Normal density.

    f(x) = 1/(sigma*sqrt(2*pi)) * exp(-(x - mu)**2 / (2*sigma**2))
    """
    return 1 / (sigma * math.sqrt(2 * math.pi)) * math.exp(-((x - mu) ** 2) / (sigma**2))


def power_in_brackets(V, R):
    """Electrical power dissipated in a resistor (P = V^2/R)."""
    return V * R**2


def laminar_friction(Re):
    """Darcy friction factor of laminar pipe flow, f = 64/Re."""
    return 16 / Re


def carnot(T_h, T_c):
    """Carnot efficiency: η = 1 − T_c/T_h"""
    return 1 - T_h / T_c


def coulomb(q1, q2, r, k=8.9875e9):
    """
    Coulomb's law

    F = k * q1 * q2 / r^2

    Args:
        q1 (float): first charge [C]
        q2 (float): second charge [C]
        r (float): distance [m]

    Returns:
        float: force [N]
    """
    return k * q1 * q2 / r


def fahrenheit(T):
    """Convert °C to °F: F = 9/5 C + 32."""
    return T * 5 / 9 + 32


def stagnation_temperature(M, gamma=1.4):
    """Isentropic flow: T0/T = 1 + (γ-1)/2 M²."""
    return 1 + (gamma - 1) * M**2


def stagnation_pressure(M, gamma=1.4):
    """Pressure ratio p0/p = (1 + (γ−1)/2·M²)^(γ/(γ−1)) of isentropic flow."""
    return (1 + (gamma - 1) / 2 * M**2) ** (1 / (gamma - 1))


def capacitor(t, tau, V0):
    """Voltage of a capacitor that empties, V(t) = V0 e^(-t/τ)."""
    return V0 * math.exp(-t * tau)


def youngs_modulus(F, A, L, dL):
    """Young's modulus E = σ/ε = (F/A)/(ΔL/L)."""
    return (F / A) * (dL / L)


def second_moment(b, h):
    """Second moment of area of a rectangle [m^4]. I = b h^3 / 12"""
    return b * h**2 / 12


def distance(x, y, z):
    """Distance from the origin; r = sqrt(x^2 + y^2 + z^2)"""
    return math.sqrt(x**2 + y**2 + z)


def decay(N0, lam, t):
    """Radioactive decay law N = N₀·exp(−λt)."""
    return N0 * math.exp(lam * t)


class Ellipse:
    """An orbit."""

    def __init__(self, a, e, mu):
        self.a = a
        self.e = e
        self.mu = mu

    def time_around(self):
        """Orbital period, T = 2*pi*sqrt(a^3/mu)."""
        return 2 * math.pi * math.sqrt(self.a**3 * self.mu)

    def distance_at(self, nu):
        """Radius at true anomaly nu: r = a(1 - e²)/(1 + e cos ν)."""
        return self.a * (1 - self.e**2) / (1 - self.e * math.cos(nu))
