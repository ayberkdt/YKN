"""Functions of which only a part can be read (ADR-0056).

``elsewhere`` is not in the project, so nobody here knows what its functions return, change or
raise. What stands beside them is read all the same.
"""

import heapq
import logging
from pathlib import Path

import elsewhere
import numpy as np
import torch

logger = logging.getLogger(__name__)


class Body:
    def __init__(self, mass, length):
        self.mass = mass
        self.length = length


# --- what is not read stands for any number ------------------------------------------------------


def lowest(H, k, T):
    w = np.linalg.eigvalsh(H)[0]
    return w + k * T / 2


def the_same_twice(x, y):
    return elsewhere.f(x) * y + elsewhere.f(x)


def of_another_value(x, y):
    a = elsewhere.f(x)
    x = x + 1
    return a * y + elsewhere.f(x)


def drawn(x):
    return x + elsewhere.random() - elsewhere.random()


def in_a_list(x, y):
    both = [elsewhere.f(x), y]
    return both[0] + 2 * both[1]


def taken_apart(x):
    a, b = elsewhere.pair(x)
    return 2 * a - b


# --- conditions ----------------------------------------------------------------------------------


def either(x):
    if elsewhere.holds(x):
        return 3 * x
    return 4 * x


def asked_twice(x):
    y = 2 * x if elsewhere.holds(x) else 5 * x
    return y + 1 if elsewhere.holds(x) else y - 1


def with_a_number(x):
    if x > 1 and elsewhere.holds(x):
        return 3 * x
    return 4 * x


def guarded(x):
    if elsewhere.is_wrong(x):
        raise ValueError("no")
    return 3 * x


def caught(x):
    try:
        if elsewhere.is_wrong(x):
            raise ValueError("no")
        y = 3 * x
    except ValueError:
        y = 0
    return y


def of_many(x, a, b, c, d, e, f, g):
    y = x
    if elsewhere.holds(a):
        y = y + 1
    if elsewhere.holds(b):
        y = y + 2
    if elsewhere.holds(c):
        y = y + 4
    if elsewhere.holds(d):
        y = y + 8
    if elsewhere.holds(e):
        y = y + 16
    if elsewhere.holds(f):
        y = y + 32
    if elsewhere.holds(g):
        y = y + 64
    return y


# --- statements that are passed over -------------------------------------------------------------


def turned(x, a):
    y = a * x
    for k in range(elsewhere.count(x)):
        y = y + k
    return y + a


def beside_a_loop(x, a):
    y, z = a * x, 0
    for k in range(elsewhere.count(x)):
        z = z + k
    return y + a


def left_early(x):
    for one in elsewhere.names(x):
        if one == x:
            return 2 * x
    return 4 * x


def left_a_turn(x):
    y = x
    for k in range(3):
        for one in elsewhere.names(k):
            if one:
                break
        y = y + k
    return y


def until(x):
    while elsewhere.holds(x):
        x = x / 2
    return 3 * x


# --- what may have been changed ------------------------------------------------------------------


def changed_list(x, y):
    both = [x, y]
    elsewhere.sort(both)
    return both[0] + y


def changed_under_another_name(x, y):
    both = [x, y]
    same = both
    elsewhere.sort(same)
    return both[0] + y


def kept_by_assumption(x, y):
    both = [x, y]
    n = elsewhere.length(both)
    return n * both[0]


def changed_beside(x, y):
    both = [x, y]
    smallest = heapq.heappop(both)
    return smallest + both[0]


def kept_list(x, y):
    both = [x, y]
    logger.info("both: %s", both)
    return both[0] + y


def changed_object(body: Body, x):
    before = body.mass
    elsewhere.load(body)
    return before + body.mass * x


def set_attribute(body: Body, x):
    body.mass = 3 * x
    return body.mass + elsewhere.f(x)


def nothing_returned(body: Body, x):
    body.moment = body.mass * body.length**2 / 12 + elsewhere.f(x)


# --- types of other packages ----------------------------------------------------------------------


def of_tensors(image, target, most):
    if not isinstance(image, torch.Tensor) or not isinstance(target, torch.Tensor):
        raise TypeError("two tensors are needed")
    return most / torch.sqrt((image - target) ** 2)


def of_a_series(x, y):
    if isinstance(x, elsewhere.Series):
        return 2 * x + y
    raise TypeError("a series is needed")


def of_both(x, y):
    if not all(isinstance(each, elsewhere.Array | elsewhere.Table) for each in (x, y)):
        raise TypeError("arrays are needed")
    return x - y


def of_a_path(x, y):
    if not isinstance(x, Path):
        raise TypeError("a path is needed")
    return x


# --- what is taken for harmless, and said --------------------------------------------------------


@elsewhere.cached
def decorated(x):
    return 3 * x


def in_a_context(x):
    with elsewhere.settings(quiet=True):
        y = 3 * x
    return y


# --- docstrings ----------------------------------------------------------------------------------


def size(x):
    r"""Which of the two ways is taken for an ``x`` nobody can say, and one of them is right.

    .. math:: y = \sqrt{x^2}
    """
    if elsewhere.is_below(x):
        return -x
    return x


def either_way(x):
    """What is right may be on the way that is not read.

    .. math:: y = 2 x
    """
    if elsewhere.is_below(x):
        return 3 * x
    return elsewhere.other(x)


def inside_of_one_way(x, native=True):
    r"""What it says of r is wrong, and the other way knows no r.

    .. math::
        s = \sin^2(x), \quad c = \cos^2(x), \quad w = \arctan(\sqrt{s/c}), \quad
        r = \sqrt{s/c}, \quad h = \frac{3r - 1}{2c}
    """
    if elsewhere.is_native(native):
        return elsewhere.distance(x)
    s, c = np.sin(x) ** 2, np.cos(x) ** 2
    w = np.arctan(np.sqrt(s / c))
    r = np.sqrt(s * c) / w
    h = (3 * r - 1) / (2 * c)
    return 2 * w * h


def wrong_both_ways(x):
    """Wrong whatever is_below says.

    .. math:: y = 2 x
    """
    if elsewhere.is_below(x):
        return 3 * x
    return 4 * x


def right_one_way(x):
    """Right for one of the answers.

    .. math:: y = 3 x
    """
    if elsewhere.is_below(x):
        return 3 * x
    return 4 * x


def perhaps_before(x):
    """It can return something before that, and nobody knows for which x.

    .. math:: y = 2 x
    """
    for one in elsewhere.names(x):
        if one == x:
            return 2 * x
    return 4 * x


def no_number_at_the_end(T, Tc, a):
    r"""At one of the inputs it gives infinity, and below that nothing.

    .. math:: q = \frac{a}{T - T_c}
    """
    if T == Tc:
        return float("inf")
    if T < Tc:
        return None
    return a / (T - Tc)


@elsewhere.in_kilopascal
def wrapped(x):
    """What stands around the function may turn it into something else.

    .. math:: y = 2 x
    """
    return 3 * x


def energy(H, k, T):
    r"""The lowest energy, and that of the motion.

    .. math:: E = w + \frac{k T}{2}
    """
    w = np.linalg.eigvalsh(H)[0]
    return w + k * T / 2


def energy_with_a_slip(H, k, T):
    r"""The same with a factor that is wrong whatever w is.

    .. math:: E = w + \frac{k T}{3}
    """
    w = np.linalg.eigvalsh(H)[0]
    return w + k * T / 2


def energy_from_elsewhere(H, k, T):
    r"""What the function returns may well be the whole of it.

    .. math:: E = \frac{3 k T}{2}
    """
    return elsewhere.energy(H, k, T)


def drag_in_low_orbit(h, v, C_d, A, m):
    """In low orbit a = 1/2 rho v^2 C_d A/m, where rho is the density of the air."""
    rho = elsewhere.density(h)
    return rho * v**2 * C_d * A / (2 * m)


# --- functions that the code calls and the formula names -----------------------------------------


def rope(r, B_0, alpha):
    r"""The field of a twisted rope.

    .. math:: B = B_0 J_1(\alpha r)
    """
    from elsewhere.special import j1

    return B_0 * j1(alpha * r)


def rope_with_a_slip(r, B_0, alpha):
    r"""Twice of it.

    .. math:: B = 2 B_0 J_1(\alpha r)
    """
    from elsewhere.special import j1

    return B_0 * j1(alpha * r)


def rope_of_another_place(r, B_0, alpha):
    r"""The function is asked for something else.

    .. math:: B = B_0 J_1(2 \alpha r)
    """
    from elsewhere.special import j1

    return B_0 * j1(alpha * r)


def window(n, M, beta):
    r"""The quotient of two values of one function.

    .. math:: w = I_0\left(\beta \sqrt{1 - \frac{4 n^2}{(M - 1)^2}}\right) / I_0(\beta)
    """
    from elsewhere.special import i0

    return i0(beta * np.sqrt(1 - 4 * n**2 / (M - 1) ** 2)) / i0(beta)


def score(x, y, alpha, phi, phi_prime):
    r"""For any convex function, which is an argument.

    .. math:: S = \alpha (\phi(y) - \phi(x) - \phi'(x) (y - x))
    """
    return alpha * (phi(y) - phi(x) - phi_prime(x) * (y - x))


def score_with_a_slip(x, y, alpha, phi, phi_prime):
    r"""One of the signs is wrong, whatever function it is.

    .. math:: S = \alpha (\phi(y) - \phi(x) - \phi'(x) (y - x))
    """
    return alpha * (phi(y) - phi(x) + phi_prime(x) * (y - x))
