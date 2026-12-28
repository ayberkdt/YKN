"""Functions beside whose formulas stands something that a hasty reader takes for an error.

Each of them has been called wrong once, in a package of somebody else, and nothing was wrong
(V-187). What is wrong stands among them as well, so that nobody is content with silence.
"""

import numpy as np
from somewhere import kernel


def _subset(z, a):
    return kernel(z, a)


def _weight(z):
    return kernel(z)


def norm(z, a):
    r"""What decides is worked out by a function that is not read.

    .. math::
        \rho(z) = \frac{z^2}{2} + a
    """
    test = _subset(z, a)
    return test * z**2 / 2 + (1 - test) * a * z + a


def beside_it(z, a):
    r"""It is not read either, and counts for the same on both sides.

    .. math::
        y = 2 k + a

    Returns
    -------
    y : float
    """
    k = _weight(z)
    return 2 * k + a


def beside_it_and_a_slip(z, a):
    r"""The same, with a sign that is wrong whatever ``k`` is.

    .. math::
        y = 2 k - a

    Returns
    -------
    y : float
    """
    k = _weight(z)
    return 2 * k + a


def sight(east, north, heading):
    """The angle comes from a function that is not read, and what is said is about that one.

    heading = 90 - azimuth
    """
    azimuth = _weight(heading)
    return north * np.cos(azimuth) - east * np.sin(azimuth)


class Rope:
    """A field that is given by two functions, neither of which is read."""

    def __init__(self, strength):
        self.strength = strength

    def B_z(self, r):
        return kernel(self.strength, r)

    def B_theta(self, r):
        return kernel(r, self.strength)

    def size(self, r):
        r"""``B(r)`` is ``B`` at ``r`` and no product.

        .. math::
            B(r) = \sqrt{B_z(r)^2 + B_θ(r)^2}
        """
        return np.sqrt(self.B_z(r) ** 2 + self.B_theta(r) ** 2)


def _height(pitch):
    return 0.8660254037844386 * pitch


def minor_diameter(d, pitch):
    """The formula speaks of the height of a triangle, and the code of a pitch.

    d_1 = d - 1.25 * H
    """
    return d - 1.25 * _height(pitch)


def equation_of_state(z, w0, wa):
    r"""The scale factor has no name in the code: it is 1/(1 + z).

    .. math::
        w = w_0 + w_a (1 - a) = w_0 + w_a \frac{z}{1 + z}
    """
    return w0 + wa * z / (z + 1)


def grains(porosity, roundness, D):
    r"""Nothing that follows from the roundness alone makes it right.

    .. math::
        a = \frac{6 (1 - porosity)}{\Phi_s D}
    """
    return 6 * (1 + porosity) / (roundness * D)


def split_sum(a, b):
    """The sum and what is lost of it, with s + e = a + b at every input.

    Returns
    -------
    s : float
    e : float
    """
    s = a - 3
    e = b + 3
    return s, e


def charged(t, V, R, L):
    r"""Two formulas, and between them the slashes of a new line that lean to the wrong side.

    .. math::
        V_L = V e^{\frac{-R t}{L}}//
        I_L = \frac{V}{R} (1 - e^{\frac{-R t}{L}})

    Returns
    -------
    Vl : float
    Il : float
    """
    Vl = V * np.exp(-R * t / L)
    Il = V / R * (1 - np.exp(-R * t / L))
    return Vl, Il


def loads(V, P, Q):
    r"""Two formulas beside each other.

    .. math::
        R = \frac{V^2}{P} \hspace{2cm} X = \frac{V^2}{Q}

    Returns
    -------
    R : float
    X : float
    """
    return V**2 / P, V**2 / Q


def attenuated(alpha, length):
    r"""It is given in decibels, and goes on under the same name.

    .. math::
        p = e^{-\alpha length}
    """
    alpha = alpha / (10 * np.log10(np.e))
    return np.exp(-alpha * length)


def of_the_logarithm(x, a, b):
    r"""The code has another ``x`` than the one that it is given, and says so nowhere else.

    .. math::
        y = a + b x
    """
    x = np.log(x)
    return a + b * x


def from_half_of_it(D):
    r"""Half of something is no other unit.

    .. math::
        A = \pi D^2
    """
    D = D / 2
    return np.pi * D**2


def relaxation(tRho, m, c):
    r"""``tRho`` is ``\tau_\rho`` with the initial of its Greek letter, and the sign is turned.

    .. math::
        \tau_\sigma = \tau_\rho / (1 - m)^{\frac{1}{c}}
    """
    return tRho * (1 - m) ** (1 / c)


def in_cases(x, y):
    r"""A wide blank stands before what a formula holds for.

    .. math::
        f = x y \qquad x < y
    """
    return x * y if x < y else 1 + x * x * y


def with_a_number(m, c):
    r"""A wide blank stands before the number of a formula.

    .. math::
        E = m c^2 \qquad (1)
    """
    return m * c**2


def reduced(T, Tc, Pc, omega):
    r"""The formula is for what is returned divided by ``R*Tc/Pc``.

    .. math::
        B_r = 0.1445 - \frac{0.33}{T_r} + \omega \left(0.073 + \frac{0.46}{T_r}\right)

    Returns
    -------
    B : float
    """
    Tr = T / Tc
    return 8.314 * Tc / Pc * (0.1445 - 0.33 / Tr + omega * (0.073 + 0.46 / Tr))


def up_to_half(h, D, a):
    r"""Behind the formula stands which ``h`` is meant.

    .. math::
        V = \frac{\pi a}{6} (3 R^2 + a^2),\;\; h = R, |a| \le R
    """
    R = D / 2
    if h == R:
        return np.pi * a / 6 * (3 * R**2 + a**2)
    return h * (D - h)


def understood_late(m, x, D, mul, Xtt):
    r"""What ``G_{tp}`` is only the second equation shows, and the first one needs it.

    .. math::
        \alpha = 1 - 10.06 Re_l^{-0.875} X_{tt}

    .. math::
        Re_l = \frac{G_{tp} (1 - x) D}{\mu_l}

    Returns
    -------
    alpha : float
    """
    G = m / (np.pi / 4 * D**2)
    Rel = G * (1 - x) * D / mul
    return 1 - 10.06 * Rel**-0.875 * Xtt


def of_a_root(x, D, a):
    r"""A power of a negative number would be a complex one, and is left out.

    .. math::
        y = a x^D
    """
    root = x**D
    if abs(root.imag) > 0.0:
        root = 0.0
    return a * root


def between_two(x, x0, x1, f0, f1):
    """At both ends the code gives back what it was given, and so does the formula.

    f = (x - x0)/(x1 - x0) * (f1 - f0) + f0
    """
    if x == x0:
        return f0
    if x == x1:
        return f1
    return (x - x0) / (x1 - x0) * (f1 - f0) + f0


def one_by_one(endog, mu, scale):
    r"""The index counts observations, and the code works with one of them.

    .. math::
        resid\_x_i = \log(endog_i / \mu_i) / \sqrt{\mu_i scale}
    """
    return np.log(endog / mu) / np.sqrt(mu * scale)


def of_a_later_value(endog, mu, scale):
    r"""The name has got another value before the formula is worked out.

    .. math::
        ll_i = -(endog_i - \mu_i)^2 / scale
    """
    endog = as_numbers(endog)
    return -((endog - mu) ** 2) / scale


def as_numbers(given, least=0.5):
    return given + least * np.sin(given)


def at_the_critical_point(T, Tc, a):
    r"""Digits that are lost in 1/Tc come back larger under a small power.

    .. math::
        V = (a + T_r)^{1 + 50 (1 - T_r)^{2/7}}
    """
    turned = 1.0 / Tc
    Tr = T * turned
    power = 1.0 if T == Tc else 1.0 + 50 * (1.0 - Tr) ** (2.0 / 7.0)
    return (a + Tr) ** power


def with_its_sign(x, k):
    r"""A function that LaTeX has no command for, written as a word.

    .. math:: F = 0.5 * k * sign(x) * x^2
    """
    return 0.5 * k * np.sign(x) * x**2


def water(temp_air, relative_humidity):
    r"""The units of both arguments are other ones than those of the formula, and are said.

    .. math::
        w = 0.1 \frac{R_H}{T} \exp\left(-\frac{T}{100}\right)

    Parameters
    ----------
    temp_air : numeric
        ambient air temperature :math:`T` at the surface. [C]
    relative_humidity : numeric
        relative humidity :math:`R_H` at the surface. [%]
    """
    T = temp_air + 273.15
    return 0.1 * (relative_humidity / (100 * T)) * np.exp(-T / 100)


def water_with_a_slip(temp_air, relative_humidity):
    r"""And nobody says that the humidity is counted otherwise.

    .. math::
        w = 0.1 \frac{R_H}{T} \exp\left(-\frac{T}{100}\right)

    Parameters
    ----------
    temp_air : numeric
        ambient air temperature :math:`T` at the surface. [C]
    relative_humidity : numeric
        relative humidity :math:`R_H` at the surface.
    """
    T = temp_air + 273.15
    return 0.1 * (relative_humidity / (100 * T)) * np.exp(-T / 100)
