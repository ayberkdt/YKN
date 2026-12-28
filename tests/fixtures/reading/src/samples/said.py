"""Functions with a formula in their docstrings. Some compute it, and some do something else."""

import math

MU = 398600.4418
C = 299792.458


def period(a, mu):
    """Orbital period: T = 2*pi*sqrt(a**3/mu) of an ellipse with the semimajor axis a."""
    return 2 * math.pi * math.sqrt(a**3 / mu)


def mean_motion(a, mu):
    r"""Mean motion.

    .. math:: n = \sqrt{\frac{\mu}{a^2}}
    """
    return math.sqrt(mu / a**3)


def twice(a, mu):
    r"""The area that is swept in a unit of time.

    .. math::
        \dot{A} = \sqrt{\mu a}
    """
    return math.sqrt(mu * a) / 2


def packed(V, rho, mu, voidage, L, dp):
    r"""Pressure drop.

    .. math::
        \Delta P = \frac{150\mu (1-\epsilon)^2 V L}{\epsilon^3 d_p^2}
    """
    return 150 * mu * (1 - voidage) ** 2 * V * L / (voidage**3 * dp**2)


def drag(Re):
    r"""Drag of a sphere, roughly.

    .. math::
        C_D = \frac{24}{Re},\; Re < 1

        C_D = 0.44 \text{ for } Re \ge 1
    """
    if Re < 1:
        return 24 / Re
    return 0.44


def drag_in_a_brace(Re):
    r"""Drag of a sphere, and one of the two is wrong.

    .. math::
        C_D = \begin{cases} \frac{24}{Re} & Re < 1 \\ 0.4 & \text{otherwise} \end{cases}
    """
    if Re < 1:
        return 24 / Re
    return 0.44


def level(x):
    """Level in dB, ``L = 20 log(x)``."""
    return 20 * math.log10(x)


def energy(m, v, h, g=9.81):
    """E = 1/2 m v^2 + mgh."""
    return 0.5 * m * v**2 + m * g * h


def at_rest(m, h, v=0.0, g=9.81):
    """The energy of a mass: ``E = m g h``."""
    return 0.5 * m * v**2 + m * g * h


def crossing(sigma, rate, threshold, mean=0.0):
    """Return how often a level is crossed, ``nu = rate exp(-(b - m)^2/(2 sigma^2))/(2 pi sigma)``.

    Args:
        sigma: Standard deviation.
        rate: That of the derivative.
        threshold: The level ``b``.
        mean: Mean value ``m``.
    """
    z = (threshold - mean) / sigma
    return rate / sigma * math.exp(-z * z / 2) / (2 * math.pi)


def sag(P):
    r"""A formula in other units.

    .. math::
        K = 0.2 + 0.03 P + 0.05\ln P

    where P is in thousands.
    """
    P = P / 1000.0
    return 0.2 + 0.03 * P + 0.05 * math.log(P)


def gamma(v):
    r"""Only a fast ship shows it.

    .. math::
        \gamma = \frac{1}{\sqrt{1 + v^2/C^2}}
    """
    return 1 / math.sqrt(1 - v**2 / C**2)


def rounded(D, K):
    r"""A constant with fewer digits.

    .. math::
        C = 1.16 \sqrt{\frac{D^4}{K}}
    """
    return 1.156 * math.sqrt(D**4 / K)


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


def reduced(T, Tc):
    r"""A reduced temperature is one through the critical one.

    .. math::
        t = 1 - T_r + 0.3 T_r^2
    """
    return 1 - T / Tc + 0.3 * (T / Tc) ** 2


def film(angle, density, L):
    r"""An angle in degrees.

    .. math::
        h = 0.9\left[\frac{\rho^2 \sin(\theta)}{L}\right]^{0.25}
    """
    return 0.9 * (density**2 * math.sin(math.radians(angle)) / L) ** 0.25


def vis_viva(r, a):
    r"""The speed, with a quantity of its own.

    .. math::
        v = \sqrt{2 K}

        K = \frac{\mu}{r} - \frac{\mu}{2 a}
    """
    kinetic = MU / r - MU / (2 * a)
    return math.sqrt(2 * kinetic)


def mean(x):
    r"""The mean :math:`\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i`."""
    return sum(x) / len(x)


def variance(x):
    """``s^2 = sum (x_i - xbar)^2 / (n - 1)`` with ``xbar = sum(x)/n``."""
    m = sum(x) / len(x)
    return sum((v - m) ** 2 for v in x) / (len(x) - 1)


def mean_of_three(x):
    r"""The mean :math:`\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i`, for three numbers only."""
    return sum(x) / 3


def fitted(x):
    """Return the largest number.

    It is no line. A line would be y = 2 x + 1, and nobody returns that.
    """
    return max(x, 3 * x)


def unknown(x, y):
    r"""A formula about something that the code does not have.

    .. math::
        Z = \alpha x^2 + \beta \sin(y) + \gamma \delta
    """
    return x**2 + math.sin(y) + x * y


def nothing_said(x):
    """No formula, and n = 3."""
    return x + 1


def by_choice(kind, x):
    r"""Two ways.

    .. math::
        y = x^2
    """
    if x > 10:
        return x**3
    return x**2


def swapped(q, p=None, x=None):
    r"""One of two arguments is enough.

    .. math::
        r = \frac{q p}{p + 2 x}
    """
    if p is None or x is None:
        raise ValueError("p and x are needed")
    return q * p / (p + 2 * x)


def turned(x, y):
    r"""An angle up to half a turn.

    .. math::
        \phi = \tan^{-1}\left(\frac{y}{x}\right)
    """
    return math.atan2(y, x)


def one_of_these(angle, Q):
    r"""A factor from a table in code.

    .. math::
        K = G (1 + Q^2)

    where G follows from:

    .. code-block:: python

        if angle < 60:
            G = 1.1 - 0.7*Q
        else:
            G = 0.85
    """
    if angle < 60:
        G = 1.1 - 0.7 * Q
    else:
        G = 0.85
    return G * (1 + Q * Q)


def place(E, a, e):
    r"""Where a body is in the plane of its orbit; one of the two numbers is wrong.

    .. math::
        x = a (\cos E - e)

        y = a \sqrt{1 - e^2} \cos E
    """
    x = a * (math.cos(E) - e)
    y = a * math.sqrt(1 - e**2) * math.sin(E)
    return x, y


def parabolic(D):
    r"""The code has one argument, and the formula one letter that is not explained.

    .. math::
        M = B + \frac{B^3}{2}

    Returns
    -------
    mean : float
        Mean anomaly of a parabola.
    """
    return D + D**3 / 3


def beside_a_plate(Re, Pr, x):
    r"""The docstring speaks of a ratio to something that the code calls nothing.

    .. math::
        \frac{Nu}{Nu_0} = 1 + \frac{x}{10}

    Returns
    -------
    Nu : float
        Nusselt number.
    """
    return 0.332 * Re**0.5 * Pr**0.33 * (1 + x / 10)


def two_passes(N, R):
    r"""One of its letters has several meanings, and one of these is not read.

    .. math::
        P = A (2 + R)

    For a single pass:

    .. math::
        A = \int_0^N R dN

    For two of them:

    .. math::
        A = \frac{N}{1 + R}
    """
    return N * (3 + R) / 2


def bevel(angle, beta):
    r"""One letter means degrees in one place, and radians in the other one.

    .. math::
        K = 0.6 \sin(\alpha/2) \left(\frac{\alpha}{180}\right)^{0.8} (1 - \beta^4)

    Parameters
    ----------
    angle : float
        Angle of the bevel, [degrees]
    beta : float
        Ratio of the diameters, [-]
    """
    angle = math.radians(angle)
    return 0.6 * math.sin(0.5 * angle) * (angle / math.pi) ** 0.8 * (1 - beta**4)


def laminar(Re):
    r"""The formula is about another friction factor than the one that is returned.

    .. math::
        f_f = \frac{16}{Re}

    Returns
    -------
    fd : float
        Darcy friction factor, [-]
    """
    return 4 * 16 / Re


def fitting(Re, K1, Kd, NPS):
    r"""The label of a letter is what the code calls it.

    .. math::
        K = \frac{K_1}{Re} \left(1 + \frac{K_d}{D_{\text{NPS}}^{0.3}}\right)
    """
    return K1 / Re * (1 + Kd * NPS**-0.3)


def pump(Q):
    r"""The formula wants gallons per minute, and the code is given cubic metres per second.

    .. math::
        \eta = 0.24 \ln(Q) - 0.012 \ln(Q)^2
    """
    Q *= 15850.323
    return 0.24 * math.log(Q) - 0.012 * math.log(Q) ** 2


def two_volumes(h, a, b):
    r"""The formula is that of a function inside of the function.

    .. math::
        v = (h - a)^2 + b

    Returns
    -------
    volume : float
        Volume, [m^3]
    """

    def v(h):
        u = h - a
        return u * u + b

    return v(a + b) - v(a + b - h)


def first_of(thetas, T):
    r"""A strange name, and nothing but one number of a list is left for it.

    .. math::
        \phi = 2 X + T
    """
    return 3 * thetas[0] + T


def lifted(h, a, b):
    r"""What a letter means in a function that is called is said there.

    .. math::
        u = h - a
    """
    return _above(h + a / 7, a) * b


def _above(h, a):
    u = h - a
    return u * u + a


def boiling(Tb, Tc):
    r"""The formula has a reduced temperature that nobody explains, and the code has none.

    .. math::
        H = 8.3 T_b \frac{4 T_r - 3.9}{1.07 - T_r}
    """
    return 8.3 * Tb * (4 * Tb / Tc - 3.95) / (1.07 - Tb / Tc)


def of_a_ratio(a, b):
    """The logarithm of a product.

    For ``b < a`` the result is ``ln a + ln b`` with ``r = a/b`` and ``s = b/a``.
    """
    return math.log(a) + math.log(b)


def power_of_a_test(effect, size):
    """Return how often a difference is seen.

    The statistic has the noncentrality ``delta = d sqrt(n)``.

    Args:
        effect: Standardized effect ``d``.
        size: Observations per group.
    """
    delta = effect * math.sqrt(size)
    return 1 / (1 + math.exp(-delta))


def gain(S, R):
    """Return the gain of a filter.

    A derivation uses the root ``s = sqrt(S)``, and the code has another ``s``.
    """
    s = S + R
    return S / s


def of_all(alpha):
    r"""A sum whose first letter means the sum of all, and not the first number.

    .. math::
        S = \sum_i \ln \alpha_i - \ln \alpha_0
    """
    return sum(math.log(a) for a in alpha) - math.log(sum(alpha))


def stagnation(T, P, Pst, k):
    r"""The formula is one for the argument, and what is returned stands on its right.

    .. math::
        T = T_0 \left(\frac{P}{P_0}\right)^{(k - 1)/k}

    Returns
    -------
    Tst : float
        Temperature of the gas at rest, [K]
    """
    return T * (Pst / P) ** ((k - 1) / k)


def of_a_dipole(x, dipole=0.0):
    r"""Without a dipole both the formula and the code give nothing, and that says nothing.

    .. math::
        a = 3 \mu_r x + \mu_r^2
    """
    mur = 10 * dipole**2
    return 2 * mur * x + mur**2


def drop(f, rho, v, L, d):
    r"""The factor is defined by what is returned, so both of them stand in the formula.

    .. math::
        f_p = \frac{\Delta P d}{\rho v^2 L}

    .. math::
        f_p = 1.75 f
    """
    fp = 1.75 * f
    dP = fp * rho * v**2 * L / d
    return dP


def filled(h, D):
    r"""Below the bottom there is nothing, and that is what the formula gives there.

    .. math::
        V = \frac{\pi D^2 h}{4},\; h \ge 0
    """
    if h <= 0:
        return 0.0
    return math.pi * D**2 / 4 * h


def enthalpy(T, Tc):
    r"""Only on the way of the guard the two are the same, and there everything is 0.

    .. math::
        \frac{H}{8.3 T_c} = 3 H + H^2 (1 - T/T_c)
    """
    if T >= Tc:
        return 0.0
    return 5 * (1 - T / Tc) ** 0.38


def fraction_of_gas(x, m):
    r"""A function of something is named on the left, and the result needs it.

    .. math::
        \alpha = 1 - \frac{2}{F(X)} + \frac{m}{9}

    .. math::
        F(X) = 0.15 X^2 + 2.85 X

    Returns
    -------
    alpha : float
        Fraction of gas, [-]
    """
    X = (1 - x) / x
    F = 0.15 * X**2 + 2.85 * X
    return 1 - 2 / F + m / 9


def _one_pass(x, y):
    return (1 - math.exp(-x * (1 + y))) / (1 + y)


def passes(N, R, count):
    r"""Which formula belongs to which exchanger is said in words, and each has its own A.

    The basic formula is

    .. math::
        G(a, b) = \frac{1 - \exp[-a(1 + b)]}{1 + b}

    For one pass on both sides:

    .. math::
        P = G(N, R)

    For two passes on the second side:

    .. math::
        P = 0.5(A + B - 0.5ABR)

    .. math::
        A = G(N, 0.5R)

    .. math::
        B = G(\frac{N}{2}, R)

    For any other number:

    .. math::
        P = A \left(1 - \frac{RA}{3}\right)

    .. math::
        A = G\left(N, \frac{R}{3}\right)

    Returns
    -------
    P : float
        Effectiveness, [-]
    """
    if count == 1:
        return _one_pass(N, R)
    if count == 2:
        first = _one_pass(N, 0.5 * R)
        second = _one_pass(0.5 * N, R)
        return 0.5 * (first + second - 0.5 * first * second * R)
    first = _one_pass(N, R / 3)
    return first * (1 - R * first / 3)


def one_of_the_passes(N, R, count):
    r"""The formula for two of them is not what the code has.

    .. math::
        P = N R

    or, for two passes,

    .. math::
        P = N R^2

    Returns
    -------
    P : float
        Effectiveness, [-]
    """
    if count == 2:
        return N * R**3
    return N * R


def wall(Tw, q, hi, ho):
    r"""The letters stand for inside and outside, and count nothing.

    .. math::
        T_i = T_w + \frac{q}{h_i}

    .. math::
        T_o = T_w - \frac{q}{h_o}
    """
    Ti = Tw + q / hi
    To = Tw - q / ho
    return Ti, To


def flow(Q=None, A=None, V=None):
    """The flow, the area or the speed, whichever is left out: ``Q = A V``."""
    if Q is None and A is not None and V is not None:
        return A * V
    if A is None and Q is not None and V is not None:
        return Q / V
    if V is None and Q is not None and A is not None:
        return Q / A
    raise ValueError("two of the three are needed")


def flow_and_a_slip(Q=None, A=None, V=None):
    """The flow, the area or the speed, whichever is left out: ``Q = A V``."""
    if Q is None and A is not None and V is not None:
        return A * V
    if A is None and Q is not None and V is not None:
        return Q / V
    if V is None and Q is not None and A is not None:
        return Q * A
    raise ValueError("two of the three are needed")


def exchanged(C, T1=None, T2=None, T3=None):
    r"""Two of the temperatures are enough, and with all of them they could contradict each other.

    .. math::
        T_3 = 2 T_2 - T_1

    .. math::
        Q = C (T_1 - T_2)

    Returns
    -------
    Q : float
        Heat, [W]
    """
    if T1 is not None and T2 is not None:
        T3 = 2 * T2 - T1
    elif T1 is not None and T3 is not None:
        T2 = (T1 + T3) / 2
    elif T2 is not None and T3 is not None:
        T1 = 2 * T2 - T3
    else:
        raise ValueError("two of the three are needed")
    return C * (T1 - T2)


def limit(x):
    r"""The code has the limit where the formula divides by zero.

    .. math::
        y = \frac{1 - e^{-x}}{x}
    """
    if x == 0:
        return 1.0
    return (1 - math.exp(-x)) / x


def expansion(T, V, Cp, slope=None, beta=None):
    r"""The formula has the second of the two in it, and says nothing about the first one.

    .. math::
        \mu = \frac{V}{C_p}(\beta T - 1)
    """
    if slope is not None:
        return (T * slope - V) / Cp
    if beta is not None:
        return V / Cp * (beta * T - 1)
    raise ValueError("slope or beta is needed")


def buoyant(beta, T1, T2, L, rho, mu):
    r"""The two last sides are the same whatever is returned, and nobody says what T_s is.

    .. math::
        Gr = \frac{\beta (T_s - T_\infty)L^3}{\nu^2} = \frac{\beta (T_s - T_\infty)L^3\rho^2}{\mu^2}
    """
    nu = mu / rho
    return beta * abs(T2 - T1) * L**3 / nu**2


def heat_given_up(C, T_in, T_out):
    """Heat that a stream gives up, ``Q = C (T_in - T_out)``."""
    return C * abs(T_in - T_out)


def critical(Tc=None, Pc=None, Vc=None):
    r"""Pressures are in pascals and volumes in cubic metres, and the formula wants MPa and cm^3.

    .. math::
        P_c = \frac{T_c}{V_c} - 0.025
    """
    if Tc is not None and Vc is not None:
        return (Tc / (Vc * 1e6) - 0.025) * 1e6
    if Tc is not None and Pc is not None:
        return Tc / (Pc * 1e-6 + 0.025) / 1e6
    if Pc is not None and Vc is not None:
        return (Pc * 1e-6 + 0.025) * (Vc * 1e6)
    raise ValueError("two of the three are needed")


def gauge(P, rho, h, g=9.81, P_0=None):
    r"""Pressure below a surface, less that of the air on it if it is given.

    .. math::
        P_1 = P + \rho g h

    .. math::
        P_2 = P_1 - P_0
    """
    out = P + rho * g * h
    if P_0 is not None:
        out = out + P_0
    return out


def corrected(Re, Pr, Pr_w=None):
    r"""Without the number at the wall the correction is 1, and with it another formula holds.

    .. math::
        Nu = 0.023 Re^{0.8} Pr^{0.4} F

    .. math::
        F = \left(\frac{Pr}{Pr_w}\right)^{0.11} \text{ if } Pr_w > 0
    """
    F = 1.0
    if Pr_w is not None:
        F = (Pr / Pr_w) ** 0.11
    return 0.023 * Re**0.8 * Pr**0.4 * F


def for_all_three(Re, Pr, H=None, G=None, q=None):
    r"""The exponent is corrected if all of the three are given, and nobody says that H_b is H.

    .. math::
        Nu = 0.015 Re^{0.85} Pr^m

    .. math::
        m = 0.69 - \frac{405}{G^{1.2}} + \frac{q}{H_b}
    """
    m = 0.69
    if H is not None and G is not None and q is not None:
        m = 0.69 - 405 / G**1.2 + q / H
    return 0.015 * Re**0.85 * Pr**m


def two_ratios(x, y):
    r"""Neither has a name alone on its left, and only the first one holds.

    .. math::
        \frac{r}{x} = 2 y

    .. math::
        \frac{r}{y} = 3 x
    """
    return 2 * x * y


def drag_everywhere(Re):
    r"""The code has the first case for all inputs, and forgets the second one.

    .. math::
        C_D = \begin{cases} \frac{24}{Re} & Re < 1 \\ 0.4 & \text{otherwise} \end{cases}
    """
    return 24 / Re


def cavitation(P1, P2, Psat):
    r"""There are two definitions, and the last formula speaks of the one that is returned.

    .. math::
        \sigma = \frac{P_1 - P_{sat}}{P_1 - P_2}

    .. math::
        \sigma = \frac{P_2 - P_{sat}}{P_1 - P_2}

    .. math::
        \frac{1}{\sigma} = \frac{P_1 - P_2}{P_1 - P_{sat}}

    Returns
    -------
    sigma : float
        Cavitation index, [-]
    """
    return (P1 - Psat) / (P1 - P2)


def boiling_under_pressure(P, Pc, q):
    r"""The formula wants kilopascals, and the code changes only the pressure for which it counts.

    .. math::
        h = 0.00417 P_c^{0.69} q^{0.7} \left[1.8 (P/P_c)^{0.17} + 4 (P/P_c)^{1.2}\right]
    """
    ratio = 1.8 * (P / Pc) ** 0.17 + 4 * (P / Pc) ** 1.2
    return 0.00417 * (Pc / 1000) ** 0.69 * q**0.7 * ratio


def two_in_a_block(T, a, b):
    r"""Two formulas stand below each other, and nothing says where the first one ends.

    .. math::
        S = a \ln T + s(T)
        s(T) = b \left(T^2
        + 3 T\right)
    """
    return a * math.log(T) + b * (T**2 + 3 * T)


def nucleate(k, d, T, q=None, Te=None):
    r"""The code has an X1 of its own where the heat flux is not given.

    .. math::
        h = 0.23 X_1^{0.674} \frac{k}{d}

    .. math::
        X1 = \frac{q D_d}{k T}
    """
    X1 = d / (k * T)
    if q is not None:
        return 0.23 * (X1 * q) ** 0.674 * k / d
    if Te is not None:
        return (0.23 * (X1 * Te) ** 0.674 * k / d) ** (1 / 0.326)
    raise ValueError("q or Te is needed")


def heat_or_temperature(q=None, Te=None):
    r"""Two formulas, one for each of the two that can be given.

    .. math::
        h = 0.5 q^{0.7}

    .. math::
        h = \left(0.5 T_e^{0.7}\right)^{1/0.3}
    """
    if q is not None:
        return 0.5 * q**0.7
    if Te is not None:
        return (0.5 * Te**0.7) ** (1 / 0.3)
    raise ValueError("q or Te is needed")


def twice_the_same_term(T, Tc, omega):
    r"""One term stands there twice. It is small unless T is near Tc.

    .. math::
        B = B^{(0)} + \omega B^{(1)}

    .. math::
        B^{(0)} = 0.1445 - \frac{0.33}{T_r}

    .. math::
        B^{(1)} = 0.0637 + \frac{0.331}{T_r^2} - \frac{0.423}{T_r^3} - \frac{0.423}{T_r^3}
    """
    Tr = T / Tc
    B0 = 0.1445 - 0.33 / Tr
    B1 = 0.0637 + 0.331 / Tr**2 - 0.423 / Tr**3
    return B0 + omega * B1


def vapour(T, Tc, Pc, omega):
    r"""The code divides by T_r at the end, and its f0 is not that of the formula.

    .. math::
        \ln P_r = f^{(0)} + \omega f^{(1)}

    .. math::
        f^{(0)} = \frac{-5.9 \tau + 1.2 \tau^{1.5}}{T_r}

    .. math::
        f^{(1)} = \frac{-5.0 \tau + 1.1 \tau^{1.5}}{T_r}

    .. math::
        \tau = 1 - T_r

    Returns
    -------
    Psat : float
        Vapour pressure, [Pa]
    """
    Tr = T / Tc
    tau = 1 - Tr
    f0 = -5.9 * tau + 1.2 * tau**1.5
    f1 = -5.0 * tau + 1.1 * tau**1.5
    return Pc * math.exp((f0 + omega * f1) / Tr)


def costs(beta, eta, price, repair):
    """Costs in the long run, where ``Lambda(t) = (t / eta)^beta`` repairs are expected."""
    if beta == 1:
        return repair / eta
    return beta * price / ((beta - 1) * eta)


def spread(v0, r):
    """The deviation before a measurement, ``s^2 = v0``, or behind it, ``s^2 = v0^2/(v0 + r)``."""
    return v0 / math.sqrt(v0 + r)


def pitch_and_roll(ax, ay, az):
    """Both angles: ``p = atan2(-ax, sqrt(ay^2 + az^2))`` and ``r = atan2(ay, az)``."""
    return math.atan2(-ax, math.hypot(ay, az)), math.atan2(ay, az)


def nothing_fails(rate, time):
    """The probability that nothing fails, ``R = e^(-lambda t)``."""
    return math.exp(-rate * time)


def between_two(first_sigma, second_sigma, first_mu, second_mu):
    """From one normal law to another, ``W^2 = (mu_1 - mu_2)^2 + (sigma_1 - sigma_2)^2``."""
    return math.hypot(first_mu - second_mu, first_sigma - second_sigma)


def slope(a, x):
    """The derivative of ``y = a x^2``."""
    return 2 * a * x


def share(n, m):
    """The share of the first, ``q = n / (n + m)``.

    Raises:
        ZeroDivisionError: If ``n = -m``, where ``q = 1 / 0``.
    """
    return n / (n + m)


def loss(a, b):
    """The loss, ``P = 3 a^2 (1 + z)``, where z is another thing for a small ``a``."""
    if a > 1:
        ratio = b / (1 + b)
        return 3 * a**2 * (1 + ratio)
    lost = b * b
    return 3 * a**2 * (1 + lost)


def roughness_of_a_pipe(roughness, D):
    r"""What is left for epsilon is the roughness.

    .. math::
        eD = \frac{\epsilon}{D}

    Returns
    -------
    eD : float
        Relative roughness, [-]
    """
    return roughness / D


def doubled(value):
    """Twice of it, ``y = 3 x``: what x is nobody says."""
    return 2 * value


def net(received, returned_goods):
    """What is left, ``n = d - p``: the code says itself what d and p are."""
    d = received
    p = returned_goods
    return p - d


def posterior_mean(prior_mean, prior_variance, reading, noise_variance):
    """The mean with one more reading, ``m = (mu / v0 + y / r) / (1 / v0 + 1 / r)``."""
    mu = float(prior_mean)
    v0 = float(prior_variance)
    y, r = float(reading), float(noise_variance)
    return (mu * r + y * v0) / (v0 + r)


def without_a_count(sample):
    """The chance of no event, ``E = ((n - 1)/n)^S`` with ``S = sum X_i``."""
    size = len(sample)
    return ((size - 1) / size) ** sum(sample)


def allocated(predicted, m, basis="estimate"):
    """Add a margin: for ``basis="allocation"`` it is ``A = predicted + 2 m``."""
    if basis == "estimate":
        return predicted + m
    if basis == "allocation":
        return predicted + 2 * m
    raise ValueError("basis")


def allocated_and_a_slip(predicted, m, basis="estimate"):
    """Add a margin: for ``basis="allocation"`` it is ``A = predicted + 3 m``."""
    if basis == "estimate":
        return predicted + m
    if basis == "allocation":
        return predicted + 2 * m
    raise ValueError("basis")


def total(a, b, twice=True):
    """The sum of both, ``S = a + b``."""
    return 2 * (a + b) if twice else a + b


def criterion(log_likelihood, k, n):
    """The criterion ``BIC = k log n - 2 log L``."""
    return k * math.log(n) - 2 * log_likelihood


def bed(mu, rho, v, d, eps, L):
    r"""The pressure drop, with a slip in the code: 170 for 150.

    .. math::
        \Delta P = f_p \frac{\rho v^2 L}{d}

    .. math::
        f_p = \left(150 + 1.75 \frac{Re}{1 - \epsilon}\right) \frac{(1 - \epsilon)^2}{\epsilon^3 Re}

    .. math::
        f_p = \frac{\Delta P d}{\rho v^2 L}

    .. math::
        Re = \frac{\rho v d}{\mu}

    Returns
    -------
    dP : float
        Pressure drop, [Pa]
    """
    Re = rho * v * d / mu
    fp = (170 + 1.75 * Re / (1 - eps)) * (1 - eps) ** 2 / (eps**3 * Re)
    return fp * rho * v**2 * L / d


def bed_by_its_factor(mu, rho, v, d, eps, L):
    r"""Only the factor is given, and nobody can say what theta is.

    .. math::
        f_p = \frac{\Delta P d}{\rho v^2 L}

    .. math::
        f_p = 150 \theta \frac{(1 - \epsilon)^2}{\epsilon^3 Re} + \theta^2

    Returns
    -------
    dP : float
        Pressure drop, [Pa]
    """
    Re = rho * v * d / mu
    fp = 170 * (1 - eps) ** 2 / (eps**3 * Re)
    return fp * rho * v**2 * L / d


def peclet(V, L, rho=None, Cp=None, k=None, alpha=None):
    r"""The code multiplies where the first fraction divides.

    .. math::
        Pe = \frac{V L \rho C_p}{k} = \frac{L V}{\alpha}

    .. math::
        Pe = \frac{\text{Bulk heat transfer}}{\text{Conduction heat transfer}}

    Returns
    -------
    Pe : float
        Peclet number, [-]
    """
    if rho is not None and Cp is not None and k is not None:
        alpha = k * (rho * Cp)
    elif alpha is None:
        raise ValueError("alpha is needed")
    return V * L / alpha


def seldom_filled(m, x):
    r"""What it is for a large m nobody can compare: the code has no name for G.

    .. math::
        y = 1 - \exp(-0.3 G x) \text{ for } m > 10

    .. math::
        y = 0 \text{ for } m \le 10

    Returns
    -------
    y : float
        Share, [-]
    """
    if m <= 10:
        return 0
    return 1 - math.exp(-0.3 * m**2 * x**3 / 7)


def loaded(a, b, c):
    r"""What w is stands there with a letter that nobody knows, and f follows from it.

    .. math::
        f = \frac{y}{a}

    .. math::
        f = w + 2 b

    .. math::
        w = b^2 \xi + \sqrt{\xi}

    Returns
    -------
    y : float
        Load, [N]
    """
    w = b**2 + c
    f = w + 2 * b
    return a * f


def two_transfers(r_b, r_f, k, x):
    r"""The first of the two numbers is not read.

    .. math::
        \tau_2 = \pi \sqrt{\frac{(r_b + r_f)^3}{8 k}}
    """
    a_2 = (r_b + r_f) / 2
    t_1 = x % 7
    t_2 = math.pi * math.sqrt(a_2**3 / k)
    return t_1, t_2


def per_kelvin(T, a):
    """The share for each kelvin, ``s = a / T``."""
    try:
        x = 1.0 / T
    except ZeroDivisionError:
        return 7.0
    return a * x


def thin_film(k, d, m):
    r"""Heat through a film of a mass ``m``; what is said to be the thinnest has a unit.

    .. math:: h = \frac{2 k}{d + d_{min}}

    .. math:: d_{min} = 0.3\cdot 10^{-6} \text{m}
    """
    return 2 * k / (d + 0.3e-6)


def thin_film_with_a_slip(k, d, m):
    r"""The same, and thicker by a thousand times.

    .. math:: h = \frac{2 k}{d + d_{min}}

    .. math:: d_{min} = 0.3\cdot 10^{-6} \text{m}
    """
    return 2 * k / (d + 0.3e-3)


def twice_the_mass(m):
    """No unit: W = 2 m."""
    return 3 * m


def stress_at_a_wall(rho, nu, theta, U):
    """In a text that is not raw Python takes some letters away.

    .. math:: \tau_{\text{wall}} = \rho \times \nu \theta \frac{U}{2}
    """
    return rho * nu * theta * U / 2


def depth_and_moment(N, b, f, d, most):
    """Moment about the steel, for the depth to which the concrete is pressed.

    It is worked out first with all of the steel yielding::

        c = N/(0.85*f*b)

    Where this is more than ``most``, another depth is taken in its place.
    """
    c_first = N / (0.85 * f * b)
    if c_first <= most:
        return N * (d - c_first / 2)
    c = math.sqrt(c_first * most)
    return N * (d - c / 2)


def windows(d, margin=None):
    """(first, last, L): at first = margin and last = first + d on a sequence of
    length L = last + 1 + margin."""
    d = int(d)
    margin = 3000 if margin is None else int(margin)
    first = margin
    last = first + d
    L = last + 1 + margin
    return first, last, L


def plate(a, b):
    """The area of a plate is `A = a b`; its perimeter would be `P = 2 (a + b)`."""
    return a * b


def plate_with_a_slip(a, b):
    """The area of a plate is `A = a b`; its perimeter would be `P = 2 (a + b)`."""
    return a * b / 2


def speed_of(energy, mass):
    """Speed of a body with a kinetic energy: v = sqrt(2 E / m) (Newton's mechanics)."""
    return math.sqrt(2 * energy / mass)


def speed_with_a_slip(E, m):
    """Speed of a body with a kinetic energy: v = sqrt(2 E / m)."""
    return math.sqrt(E / m)


def halo(R, z, r0, rcut, rho0, q):
    """rho(R,z) = rho0(1+r'/r0)^-2 exp(-[r'/rcut]^2)
    r' = sqrt(R^2+z^2/q^2)"""
    far = math.sqrt(R**2 + (z / q) ** 2)
    return rho0 / (1 + far / r0) ** 2 * math.exp(-((far / rcut) ** 2))


def expected(p, x):
    """The expected value, E[X] = p x, at a chance of p."""
    return p * x


def push(m, a):
    """The force F = m a where a is the acceleration of a body in m/s^2."""
    return m * a


def push_with_a_slip(m, a):
    """The force F = m a where a is the acceleration of a body in m/s^2."""
    return m + a


def push_that_moves(m, a):
    """The force F = m a that moves a body - no friction here."""
    return m + a


def push_in_newtons(m, a):
    """F = m a [N]"""
    return m / a


def push_by_a_law(m, a):
    """Newton's second law: F = m*a"""
    return m / a


def push_of_some(m, a):
    """The force F = m a for a body whose mass stays the same."""
    return m + a


def speed_on_an_orbit(r, a, mu):
    """Speed on an orbit, from v² = GM(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r - 1 / a))


def speed_on_an_orbit_with_a_slip(r, a, mu):
    """Speed on an orbit, from v² = GM(2/r − 1/a)."""
    return math.sqrt(mu * (2 / r + 1 / a))


def drift_of_the_node(a, e, i, re, j2, mu):
    """How fast the node of an orbit moves because the Earth is flat.

    dΩ/dt = -3/2 n J2 (Re/p)² cos(i), with n = sqrt(mu/a³) and p = a(1 − e²).
    """
    n = math.sqrt(mu / a**3)
    p = a * (1 - e**2)
    return -1.5 * n * j2 * (re / p) ** 2 * math.cos(i)


def drift_of_the_node_with_a_slip(a, e, i, re, j2, mu):
    """How fast the node of an orbit moves because the Earth is flat.

    dΩ/dt = -3/2 n J2 (Re/p)² cos(i), with n = sqrt(mu/a³) and p = a(1 − e²).
    """
    n = math.sqrt(mu / a**3)
    p = a * (1 - e**2)
    return -1.5 * n * j2 * (re / p) * math.cos(i)


def transfer(r1, r2, mu):
    """Both burns of a transfer between two circles.

    Δv1 = √(μ/r1) (√(2 r2/(r1 + r2)) − 1)
    Δv2 = √(μ/r2) (1 − √(2 r1/(r1 + r2)))
    """
    dv1 = math.sqrt(mu / r1) * (math.sqrt(2 * r2 / (r1 + r2)) - 1)
    dv2 = math.sqrt(mu / r2) * (1 - math.sqrt(2 * r1 / (r1 + r2)))
    return abs(dv1) + abs(dv2)


def true_anomaly(E, e):
    """tan(ν/2) = sqrt((1+e)/(1-e)) tan(E/2)"""
    return 2 * math.atan(math.sqrt((1 + e) / (1 - e)) * math.tan(E / 2))


def reynolds_number(density, velocity, length, viscosity):
    """The Reynolds number of a flow.

    Re = rho * V * L / mu
    """
    return density * velocity * length / viscosity


def energy_of_an_orbit(semi_major_axis, mu):
    """Specific energy of an orbit, E = -mu / (2a).

    Args:
        semi_major_axis: a in km.
        mu: Gravitational parameter.
    """
    return -mu / (2 * semi_major_axis)


def energy_of_an_orbit_with_a_slip(semi_major_axis, mu):
    """Specific energy of an orbit, E = -mu / (2a).

    Args:
        semi_major_axis: a in km.
        mu: Gravitational parameter.
    """
    return -mu / semi_major_axis


def third_law(a, mu):
    """How long an orbit takes, by Kepler's third law.

    It has been known since 1619. Here T = 2 pi sqrt(a^3/mu).

    Returns
    -------
    T : float
        The time
    """
    return 2 * math.pi * math.sqrt(a**2 / mu)


def temperature_of_a_gas(P, V, n, R):
    """Ideal gas. Solves PV = nRT for the temperature."""
    return P * V / (n * R)


def kinetic_with_a_slip(m, v):
    """Energy of a body that moves.

    Formula: E_k = 0.5 * m * v**2
    """
    return 0.5 * m * v


def lost_in_a_resistor(V, R):
    """Electrical power that a resistor takes (P = V^2/R)."""
    return V**2 / R


def lost_in_a_resistor_with_a_slip(V, R):
    """Electrical power that a resistor takes (P = V^2/R)."""
    return V * R**2


def stagnation_ratio(M, gamma):
    """Isentropic flow: T0/T = 1 + (γ-1)/2 M²."""
    return 1 + (gamma - 1) / 2 * M**2


def emptied(t, tau, V0):
    """Voltage of a capacitor that empties, V(t) = V0 e^(-t/τ)."""
    return V0 * math.exp(-t / tau)


def emptied_with_a_slip(t, tau, V0):
    """Voltage of a capacitor that empties, V(t) = V0 e^(-t/τ)."""
    return V0 * math.exp(-t * tau)


def stiffness(F, A, L, dL):
    """Young's modulus E = σ/ε = (F/A)/(ΔL/L)."""
    return (F / A) / (dL / L)


def stiffness_with_a_slip(F, A, L, dL):
    """Young's modulus E = σ/ε = (F/A)/(ΔL/L)."""
    return (F / A) * (dL / L)


def decayed(N0, lam, t):
    """What is left after a time: N = N₀·exp(−λt)."""
    return N0 * math.exp(-lam * t)


def decayed_with_a_slip(N0, lam, t):
    """What is left after a time: N = N₀·exp(−λt)."""
    return N0 * math.exp(lam * t)


def grown(y, m, f):
    """One step of a solver for y' = m y + f."""
    return y + 0.1 * (m * y + f)


def next_variance(omega, alpha, beta, eps_prev, var_prev):
    """sigma_t^2 = omega + alpha eps_{t-1}^2 + beta sigma_{t-1}^2."""
    return omega + alpha * eps_prev**2 + beta * var_prev


def area_of_a_superellipse(width, height, shape):
    """The area that a superellipse has nearly.

    With u = 1/s it is::

        area = width * height * exp(-u^2 / (6/pi^2 + 0.83 * u^0.97))

    That is exact for the case of s = 1 (a diamond), and for the case of s = 2 (a circle).
    """
    s = shape
    u = 1 / s
    return width * height * math.exp(-(u**2) / (6 / math.pi**2 + 0.83 * u**0.97))


def valve(fd, style=0):
    r"""Loss in a valve of one of two kinds.

    .. math::
        K = N\cdot f_d

    For style 0 (weir), N = 149; for style 1 (straight through), N = 39.
    """
    return (149 if style == 0 else 39) * fd


def friction_for_two_cases(Re, eD):
    r"""Words before the last formula say when it is meant, and the inputs below do not go there.

    .. math::
        A = 0.11(\frac{68}{Re} + eD)^{0.25}

    if :math:`A >= 0.018` then `fd = A`;

    if :math:`A < 0.018` then :math:`fd = 0.0028 + 0.85 A`.

    Returns
    -------
    fd : float
        Friction factor
    """
    A = 0.11 * (68 / Re + eD) ** 0.25
    if A >= 0.018:
        return A
    return 0.0028 + 0.85 * A


def schmidt(D, mu=None, nu=None, rho=None):
    r"""Two ways to say it, and one of them speaks of an argument that is not given.

    .. math::
        Sc = \frac{\mu}{D\rho} = \frac{\nu}{D}
    """
    if rho and mu:
        return mu / (rho * D)
    if nu:
        return nu / D
    raise ValueError("either nu, or mu and rho")
