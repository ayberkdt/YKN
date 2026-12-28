"""Functions whose docstring says in a plain sentence what they compute."""

import math

import numpy as np

G0 = 9.80665
MU = 398600.4418


def delta_v(isp, m0, mf):
    """Δv = Isp · g0 · ln(m0/mf), Tsiolkovsky's equation."""
    return isp * G0 * math.log(m0 / mf)


def motion_on_average(a, mu=MU):
    """Mean motion n = √(μ/a³) of an orbit [rad/s]."""
    return math.sqrt(mu / a**3)


def speed_by_vis_viva(r, a, mu=MU):
    """Speed on an orbit from v² = GM(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def specific_energy(semi_major_axis, mu=MU):
    """Specific orbital energy, E = -mu / (2a).

    Args:
        semi_major_axis: a in km.
        mu: gravitational parameter.

    Returns:
        Specific energy in km^2/s^2.
    """
    return -mu / (2 * semi_major_axis)


def hohmann(r1, r2, mu=MU):
    """Total Δv of a Hohmann transfer.

    Δv1 = √(μ/r1) (√(2 r2/(r1 + r2)) − 1)
    Δv2 = √(μ/r2) (1 − √(2 r1/(r1 + r2)))

    Returns:
        float: |Δv1| + |Δv2|
    """
    dv1 = math.sqrt(mu / r1) * (math.sqrt(2 * r2 / (r1 + r2)) - 1)
    dv2 = math.sqrt(mu / r2) * (1 - math.sqrt(2 * r1 / (r1 + r2)))
    return abs(dv1) + abs(dv2)


def j2_raan_rate(a, e, i, re=6378.137, j2=1.08263e-3, mu=MU):
    """Secular drift of the node due to J2.

    dΩ/dt = -3/2 n J2 (Re/p)² cos(i), with n = sqrt(mu/a³) and p = a(1 − e²).

    i in rad.
    """
    n = math.sqrt(mu / a**3)
    p = a * (1 - e**2)
    return -1.5 * n * j2 * (re / p) ** 2 * math.cos(i)


def reynolds(density, velocity, length, viscosity):
    """Reynolds number.

    Re = rho * V * L / mu

    Parameters
    ----------
    density : float
        Fluid density [kg/m^3]
    velocity : float
        Flow speed [m/s]
    length : float
        Characteristic length [m]
    viscosity : float
        Dynamic viscosity [Pa s]
    """
    return density * velocity * length / viscosity


def dynamic_pressure(rho, v):
    """q = 0.5 * rho * v**2 (Pa)."""
    return 0.5 * rho * v**2


def range_of(v0, angle_deg, g=9.81):
    """Range of a projectile: R = v0^2 sin(2θ)/g, θ in degrees."""
    return v0**2 * math.sin(2 * math.radians(angle_deg)) / g


def lift(rho, V, S, CL):
    """Lift force L = ½ρV²S·C_L in newtons."""
    return 0.5 * rho * V**2 * S * CL


def rms_named(x):
    """RMS = sqrt(1/N * sum(x_i^2))"""
    return np.sqrt(np.mean(x**2))


def how_long_an_orbit_is(ra, rp):
    """e = (ra - rp) / (ra + rp), where ra is the apoapsis radius and rp the periapsis radius."""
    return (ra - rp) / (ra + rp)


def third_law_of_kepler(a, mu=MU):
    """Orbital period.

    Kepler's third law:

        T = 2π √(a³/μ)

    Returns
    -------
    T : float
    """
    return 2 * math.pi * math.sqrt(a**3 / mu)


def flight_path_angle(e, nu):
    """tan(γ) = e sin(ν) / (1 + e cos(ν))"""
    return math.atan2(e * math.sin(nu), 1 + e * math.cos(nu))


def true_from_eccentric(E, e):
    """tan(ν/2) = sqrt((1+e)/(1-e)) tan(E/2)"""
    return 2 * math.atan(math.sqrt((1 + e) / (1 - e)) * math.tan(E / 2))


def mean_anomaly(E, e):
    """Kepler's equation, M = E - e sin E."""
    return E - e * math.sin(E)


def heat(m, cp, t1, t2):
    """Heat Q = m c_p (T2 - T1) that a stream takes up."""
    return m * cp * (t2 - t1)


def pull_of_a_planet(r, mu=MU):
    """Acceleration a = -mu r / |r|^3 at a position r (3,)."""
    return -mu * r / np.linalg.norm(r) ** 3


def angle(u, v):
    """cos(theta) = u.v / (|u| |v|)"""
    return np.arccos(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))


def sound(T, gamma=1.4, R=287.05):
    """Speed of sound: a = (gamma R T)^0.5, T in K."""
    return (gamma * R * T) ** 0.5


def vis_viva_with_a_raised_two(r, a, mu):
    """Speed on an orbit from v² = GM(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def vis_viva_with_a_power(r, a, mu):
    """Speed on an orbit from v^2 = GM (2/r - 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def vis_viva_in_latex(r, a, mu):
    r"""Speed on an orbit from :math:`v^2 = GM (2/r - 1/a)`."""
    return math.sqrt(mu * (2 / r - 1 / a))


def vis_viva_with_mu(r, a, mu):
    """Speed on an orbit from v² = μ(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def ideal_gas(P, V, n, R=8.314):
    """Ideal gas law. Solves PV = nRT for T."""
    return P * V / (n * R)


def kinetic_energy(m, v):
    """Calculate the kinetic energy.

    Formula: E_k = 0.5 * m * v**2
    """
    return 0.5 * m * v**2


def normal_density(x, mu, sigma):
    """Normal density.

    f(x) = 1/(sigma*sqrt(2*pi)) * exp(-(x - mu)**2 / (2*sigma**2))
    """
    return 1 / (sigma * math.sqrt(2 * math.pi)) * math.exp(-((x - mu) ** 2) / (2 * sigma**2))


def great_circle(lat1, lon1, lat2, lon2, R=6371.0):
    """Great-circle distance by the haversine formula.

    a = sin²(Δφ/2) + cos φ1 · cos φ2 · sin²(Δλ/2)
    c = 2 · atan2(√a, √(1−a))
    d = R · c
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def power_in_brackets(V, R):
    """Electrical power dissipated in a resistor (P = V^2/R)."""
    return V**2 / R


def laminar_friction(Re):
    """Darcy friction factor of laminar pipe flow, f = 64/Re."""
    return 64 / Re


def carnot(T_h, T_c):
    """Carnot efficiency: η = 1 − T_c/T_h"""
    return 1 - T_c / T_h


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
    return k * q1 * q2 / r**2


def correlation(x, y):
    """Pearson r = cov(x, y) / (std(x) std(y))."""
    return np.cov(x, y, bias=True)[0, 1] / (np.std(x) * np.std(y))


def fahrenheit(T):
    """Convert °C to °F: F = 9/5 C + 32."""
    return T * 9 / 5 + 32


def stagnation_temperature(M, gamma=1.4):
    """Isentropic flow: T0/T = 1 + (γ-1)/2 M²."""
    return 1 + (gamma - 1) / 2 * M**2


def stagnation_pressure(M, gamma=1.4):
    """Pressure ratio p0/p = (1 + (γ−1)/2·M²)^(γ/(γ−1)) of isentropic flow."""
    return (1 + (gamma - 1) / 2 * M**2) ** (gamma / (gamma - 1))


def capacitor(t, tau, V0):
    """Voltage of a capacitor that empties, V(t) = V0 e^(-t/τ)."""
    return V0 * math.exp(-t / tau)


def youngs_modulus(F, A, L, dL):
    """Young's modulus E = σ/ε = (F/A)/(ΔL/L)."""
    return (F / A) / (dL / L)


def second_moment(b, h):
    """Second moment of area of a rectangle [m^4]. I = b h^3 / 12"""
    return b * h**3 / 12


def distance(x, y, z):
    """Distance from the origin; r = sqrt(x^2 + y^2 + z^2)"""
    return math.sqrt(x**2 + y**2 + z**2)


def decay(N0, lam, t):
    """Radioactive decay law N = N₀·exp(−λt)."""
    return N0 * math.exp(-lam * t)


class Ellipse:
    """An orbit."""

    def __init__(self, a, e, mu):
        self.a = a
        self.e = e
        self.mu = mu

    def time_around(self):
        """Orbital period, T = 2*pi*sqrt(a^3/mu)."""
        return 2 * math.pi * math.sqrt(self.a**3 / self.mu)

    def nearest_point(self):
        """r_p = a (1 - e)"""
        return self.a * (1 - self.e)

    def distance_at(self, nu):
        """Radius at true anomaly nu: r = a(1 - e²)/(1 + e cos ν)."""
        return self.a * (1 - self.e**2) / (1 + self.e * math.cos(nu))
