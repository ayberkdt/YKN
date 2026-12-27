"""Functions with a formula in their docstrings. Some compute it, and some do something else."""

import math

MU = 398600.4418
C = 299792.458


def friction(Re, eD):
    r"""A quotient that the code has as one argument.

    .. math::
        \frac{1}{\sqrt{f}} = -2\log_{10}\left(\frac{\epsilon}{3.7 D} + \frac{5.74}{Re^{0.9}}\right)

    >>> friction(1e5, eD=1e-4)
    0.0183...
    """
    return (-2 * math.log10(eD / 3.7 + 5.74 / Re**0.9)) ** -2


def nusselt(Re, Pr):
    r"""The names in the paper say more than those of the code.

    .. math::
        Nu_D = 0.023 Re_D^{0.8} Pr^{0.4}
    """
    return 0.023 * Re**0.8 * Pr**0.3


def film(angle, density, L):
    r"""An angle in degrees.

    .. math::
        h = 0.9\left[\frac{\rho^2 \sin(\theta)}{L}\right]^{0.25}
    """
    return 0.9 * (density**2 * math.sin(math.radians(angle)) / L) ** 0.25
