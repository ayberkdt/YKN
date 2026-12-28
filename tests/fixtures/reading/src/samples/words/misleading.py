"""Right code under sentences that speak of something else as well."""

import math


def volume_and_surface(r):
    """Volume of a sphere. The surface is S = 4 pi r^2."""
    return 4 / 3 * math.pi * r**3


def product_and_sum(x, y):
    """Returns the product; the sum would be s = x + y."""
    return x * y


def height_of_a_throw(v, g):
    """Height that a body reaches. Follows from m g h = m v^2 / 2."""
    return v**2 / (2 * g)


def celsius(T):
    """Convert kelvin to celsius (T_C = T_K - 273.15)."""
    return T - 273.15


def hypotenuse(a, b):
    """Hypotenuse of a triangle with a^2 + b^2 = c^2."""
    return math.sqrt(a**2 + b**2)


def filtered(x, dt):
    """Next state of the filter, where alpha = dt / (tau + dt) is the usual choice.

    Here alpha is 0.5.
    """
    return 0.5 * x + 0.5 * dt


def orifice(p1, p2, rho):
    """Speed behind an orifice from Bernoulli's equation: p1 + rho v1^2/2 = p2 + rho v2^2/2."""
    return math.sqrt(2 * (p1 - p2) / rho)


def potential_and_force(m1, m2, r, G=6.674e-11):
    """Potential energy of two masses. The force between them is F = G m1 m2 / r^2."""
    return -G * m1 * m2 / r


def sum_of_numbers(n):
    """Sum of the first n numbers, e.g. for n = 4 it is s = 10."""
    return n * (n + 1) / 2


def logistic_and_slope(x):
    """Logistic function. Its derivative is d = s (1 - s)."""
    return 1 / (1 + math.exp(-x))


def frequency_and_period(k, m):
    """Angular frequency of a spring, omega = sqrt(k/m); the period is T = 2 pi / omega."""
    return math.sqrt(k / m)


def period_with_frequency(k, m):
    """Period of a spring: with omega = sqrt(k/m) it is T = 2 pi / omega."""
    return 2 * math.pi * math.sqrt(m / k)


def pendulum_for_small_angles(L, g):
    """Period of a pendulum. For small angles T = 2 pi sqrt(L/g)."""
    return 2 * math.pi * math.sqrt(L / g) * 1.0005


def resistance(V, i):
    """Resistance. Ohm's law: V = i R."""
    return V / i


def current(V, R):
    """Current through a resistor by Ohm's law V = I * R."""
    return V / R


def interpolated(x, x0, x1, y0, y1):
    """Linear interpolation between two points.

    slope = (y1 - y0)/(x1 - x0)
    y = y0 + slope*(x - x0)
    """
    return y0 + (y1 - y0) / (x1 - x0) * (x - x0)


def temperature_with_r(P, V, n):
    """Temperature of an ideal gas. Uses R = 8.314 J/(mol K) and P V = n R T."""
    return P * V / (n * 8.314)


def rectifier(x):
    """Rectifier; y = x if x > 0, else y = 0."""
    return max(x, 0)


def leaky_rectifier(x):
    """Leaky rectifier: y = x for x > 0 and y = 0.01 x otherwise."""
    return x if x > 0 else 0.01 * x


def drag_and_lift(q, S, CL, CD):
    """Drag D = q S CD of a wing. Lift, L = q S CL, is computed elsewhere."""
    return q * S * CD


def glide_ratio(D, L):
    """Glide ratio. Note: tan(gamma) = D/L."""
    return L / D


def larger_root(a, b, c):
    """Larger root of a x^2 + b x + c = 0."""
    return (-b + math.sqrt(b**2 - 4 * a * c)) / (2 * a)


def discriminant(a, b, c):
    """Discriminant of a x^2 + b x + c = 0, D = b^2 - 4ac."""
    return b**2 - 4 * a * c


def moving_average(x, n):
    """Moving average. Default n = 5, window = 2n + 1."""
    return x / (2 * n + 1)


def shear_and_bulk(E, nu):
    """Shear modulus from E and nu. The bulk modulus is K = E/(3(1 - 2nu))."""
    return E / (2 * (1 + nu))


def bulk_and_shear(E, nu):
    """Bulk modulus K = E/(3(1 - 2nu)); compare G = E/(2(1 + nu))."""
    return E / (3 * (1 - 2 * nu))


def step_response(t, tau):
    """Step response, 1 - exp(-t/tau). At t = 3 tau, y = 0.95."""
    return 1 - math.exp(-t / tau)


def friction_with_reynolds(rho, V, d, mu):
    """Friction factor f = 64/Re with Re = rho V d / mu."""
    return 64 / (rho * V * d / mu)


def haaland(rho, V, d, mu, eps):
    """Friction factor by Haaland; Re = rho V d / mu is the Reynolds number."""
    Re = rho * V * d / mu
    return (-1.8 * math.log10((eps / d / 3.7) ** 1.11 + 6.9 / Re)) ** -2


def half_of_a_rectangle(h, b):
    """Area of a triangle = b h / 2."""
    return b * h / 2


def z_score_and_inverse(x, mean, std):
    """z-score; z = (x - mean)/std. The inverse is x = mean + z std."""
    return (x - mean) / std


def entropy(p, q):
    """Entropy S = -p log p - q log q where q = 1 - p."""
    return -p * math.log(p) - q * math.log(q)


def fahrenheit_cut_off(C, F_max):
    """Celsius to Fahrenheit, F = 1.8 C + 32, cut off at F_max."""
    return min(1.8 * C + 32, F_max)


def profile_in_a_pipe(r, R):
    """Laminar profile in a pipe, u/u_max = 1 - (r/R)^2."""
    return 1 - (r / R) ** 2


def centripetal(v, r):
    """Centripetal acceleration (a = v^2/r, where v = omega r)."""
    return v**2 / r
