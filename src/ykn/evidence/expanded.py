"""How far a model error may reach, at a stated level of confidence (ADR-0038).

A comparison of a simulation with a measurement gives ``E = S - D`` and ``u_val``, the
standard deviation of the combined error ``delta_num + delta_input - delta_D`` (ASME V&V 20 as
restated by K. Dowding, SAND2016-5342C, slides 14 to 17). The model error is ``E`` minus that
combined error. It lies within ``E +/- u_val`` only as often as the combined error stays within
one standard deviation, and how often that is depends on its distribution. A level of
confidence ``p`` therefore needs a statement about the distribution and a coverage factor
``k`` (H. W. Coleman, "An Overview of ASME V&V 20", slide 25; JCGM 100:2008, 6.2 and 6.3):

    U = k u_val    with    P(|delta_num + delta_input - delta_D| <= U) >= p.

A study states ``confidence`` (``p``) and ``error_distribution``: what it asserts about the
combined error, whose mean is zero because known errors were corrected. ``p`` is at most
0.999999: a higher level would rest on tails that nobody knows (G.1.2).

``normal``    ``k = -Phi^-1((1 - p) / 2)`` (JCGM 100:2008, Table G.1). For components that were
              estimated from few observations ``degrees_of_freedom`` gives how many; the others
              count as known exactly (G.4.3). Then ``k = t_p(nu)`` (eq. G.1d), where ``nu`` is
              the whole part of the effective degrees of freedom of Welch and Satterthwaite
              (eq. G.2b and its note 1). That formula is for independent components.
``unimodal``  ``k = 2 / (3 sqrt(1 - p))`` for ``p >= 5/6`` and ``2 / sqrt(4 - 3 p)`` below. Beyond
              ``k`` standard deviations lies at most ``4 / (9 k^2)`` when ``k >= sqrt(8/3)``,
              else ``4 / (3 k^2) - 1/3`` (Vysochanskii and Petunin; F. Pukelsheim, The American
              Statistician 48, 1994, eq. 4).
``any``       ``k = 1 / sqrt(1 - p)`` (Bienayme and Chebyshev; the same paper, section 1).

Several intervals that are to hold all at once get ``1 - (1 - p) / n`` each (Boole), however
their errors depend on one another. Pure and standard-library only.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from fractions import Fraction
from functools import lru_cache
from statistics import NormalDist
from typing import Any, Final

from ykn.evidence.studybase import BISECTIONS, Invalid, count
from ykn.evidence.studybase import level as read_level

__all__ = [
    "DISTRIBUTIONS",
    "coverage_factor",
    "effective_degrees",
    "expand",
    "student_cdf",
    "student_factor",
]

#: What a study may assert about the combined error, from the strongest statement to none.
DISTRIBUTIONS: Final = ("normal", "unimodal", "any")
#: More degrees of freedom are counted as this many: the factor is then a little larger than
#: it has to be (0.1 % at p = 0.95, 0.4 % at p = 0.9999), never smaller.
_MOST_DEGREES: Final = 1000


def _within(angle: float, power: int) -> float:
    """The share of the density ``cos^power`` on ``[-pi/2, pi/2]`` that lies in ``+/- angle``.

    ``I_n = cos^(n-1) sin / n + (n - 1) / n I_(n-2)`` for the integral of ``cos^n`` from zero.
    """
    cosine, sine = math.cos(angle), math.sin(angle)
    inside, whole = (sine, 1.0) if power % 2 else (angle, math.pi / 2.0)
    for n in range(2 + power % 2, power + 1, 2):
        inside = cosine ** (n - 1) * sine / n + (n - 1) / n * inside
        whole *= (n - 1) / n
    return inside / whole


@lru_cache(maxsize=1024)
def student_factor(beyond: float, degrees: int) -> float:
    """``t`` with ``P(|T| > t) = beyond`` for Student's distribution with whole ``degrees``.

    ``T = sqrt(nu) tan(A)`` where ``A`` has a density proportional to ``cos^(nu - 1)``. The end
    of the bisection with no more than ``beyond`` outside is taken.
    """
    low, high = 0.0, math.pi / 2.0
    for _ in range(BISECTIONS):
        middle = (low + high) / 2.0
        if 1.0 - _within(middle, degrees - 1) > beyond:
            low = middle
        else:
            high = middle
    return math.sqrt(degrees) * math.tan(high)


def student_cdf(value: float, degrees: int) -> float:
    """``P(T <= value)`` for Student's distribution with whole ``degrees``."""
    inside = _within(math.atan(abs(value) / math.sqrt(degrees)), degrees - 1)
    return 0.5 + math.copysign(inside / 2.0, value)


def coverage_factor(beyond: float, distribution: str, degrees: int | None = None) -> float:
    """``k`` such that at most ``beyond`` of the combined errors lie outside ``+/- k u``.

    ``degrees`` only for ``normal``. The argument is ``1 - p`` and not ``p``: the share of one
    of ten thousand intervals would be lost in rounding next to one.
    """
    if distribution == "any":
        return 1.0 / math.sqrt(beyond)
    if distribution == "unimodal":
        root = 3.0 * math.sqrt(beyond) if beyond <= 1.0 / 6.0 else math.sqrt(1.0 + 3.0 * beyond)
        return 2.0 / root
    if degrees is not None:
        return student_factor(beyond, degrees)
    return -NormalDist().inv_cdf(beyond / 2.0)


def effective_degrees(parts: Mapping[str, float], degrees: Mapping[str, int]) -> int | None:
    """The whole part of ``u^4 / sum(u_i^4 / nu_i)`` with ``u^2 = sum(u_i^2)``, exactly.

    ``None`` when every component with ``degrees`` is zero: nothing was estimated from few
    observations. In floating point three observations could come out as 1.9999 degrees.
    """
    squares = {name: Fraction(value) ** 2 for name, value in parts.items()}
    spread = sum((squares[name] ** 2 / nu for name, nu in degrees.items()), Fraction(0))
    if not spread:
        return None
    return min(math.floor(sum(squares.values()) ** 2 / spread), _MOST_DEGREES)


def _degrees(study: Mapping[str, Any], parts: Mapping[str, float]) -> dict[str, int] | None:
    given = study.get("degrees_of_freedom")
    if given is None:
        return None
    if study.get("error_distribution") != "normal":
        raise Invalid("degrees_of_freedom needs error_distribution: 'normal'")
    if study.get("correlations") is not None:
        raise Invalid("degrees_of_freedom needs independent errors, not correlations")
    if not isinstance(given, Mapping) or not given or not set(given) <= set(parts):
        raise Invalid(f"degrees_of_freedom is an object keyed by some of {', '.join(parts)}")
    return {
        name: count(value, f"degrees_of_freedom[{name!r}]", least=1)
        for name, value in given.items()
    }


def expand(
    study: Mapping[str, Any], parts: Mapping[str, float], uncertainty: float, intervals: int = 1
) -> tuple[float, list[str], dict[str, Any]]:
    """``(U, unsupported assumptions, values)`` for one of ``intervals`` comparisons.

    ``parts`` are the standard uncertainties behind ``uncertainty``. A study that states no
    level of confidence gets ``U = u_val``, and the assumption is reported: its verdict is
    conditional.
    """
    stated = study.get("confidence")
    distribution = study.get("error_distribution")
    degrees = _degrees(study, parts)
    if stated is None and distribution is None:
        return (
            uncertainty,
            [
                "no level of confidence is stated: u_val is one standard deviation of the "
                "combined error, so nothing says how often the model error lies beyond "
                "|E| + u_val (V&V 20 as restated by Coleman, slide 25; JCGM 100:2008, 6.3); "
                "state confidence and error_distribution ('normal', 'unimodal' or 'any')"
            ],
            {"confidence": None, "coverage_factor": 1.0, "expanded_uncertainty": uncertainty},
        )
    if stated is None or distribution is None:
        raise Invalid("give confidence and error_distribution together")
    if distribution not in DISTRIBUTIONS:
        raise Invalid(f"error_distribution is one of {', '.join(DISTRIBUTIONS)}")
    level = read_level(stated, "confidence")
    nu = None if degrees is None else effective_degrees(parts, degrees)
    factor = coverage_factor((1.0 - level) / intervals, distribution, nu)
    reach = factor * uncertainty
    values: dict[str, Any] = {
        "confidence": level,
        "error_distribution": distribution,
        "coverage_factor": factor,
        "expanded_uncertainty": reach,
    }
    if degrees is not None:
        values["degrees_of_freedom"] = degrees
        values["effective_degrees_of_freedom"] = nu
    return reach, [], values
