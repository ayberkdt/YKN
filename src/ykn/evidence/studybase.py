"""Reading the fields of a verification study, and binomial helpers.

Shared by the modules that judge studies (ADR-0018, ADR-0019, ADR-0020, ADR-0023). Pure and
standard-library only.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from typing import Any, Final

__all__ = [
    "ASSUMPTIONS",
    "BISECTIONS",
    "MAX_TRIALS",
    "VALIDATION_PAIRS",
    "Invalid",
    "Judge",
    "binomial_tail",
    "binomial_upper",
    "count",
    "fraction",
    "level",
    "number",
    "numbers",
    "order_of_three",
    "rows",
    "solve",
    "text",
    "validation_uncertainty",
]

#: Judges one study: the reasons it is not verified, and the computed values.
Judge = Callable[[Mapping[str, Any]], tuple[list[str], dict[str, Any]]]

#: Longest list a study may hold.
MAX_TRIALS: Final = 10_000
#: Bisection steps: 2^-64 is below double precision on [0, 1].
BISECTIONS: Final = 64
#: Longest text of one study field.
_TEXT: Final = 200
_DECIMAL: Final = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|-?inf|nan")


class Invalid(ValueError):
    """A study whose numbers cannot be judged."""


#: The ``values`` key where a judge lists the assumptions its verdict rests on but the
#: numbers cannot show; any entry makes the verdict ``conditional`` (ADR-0021, ``SE4016``).
ASSUMPTIONS: Final = "unsupported_assumptions"

#: Correlation keys of a validation study, and the sign of each covariance term: the
#: comparison error is ``E = delta_model + (delta_num + delta_input - delta_D)`` (Coleman,
#: "An Overview of ASME V&V 20", slides 13-14), so the coefficients are (1, 1, -1).
VALIDATION_PAIRS: Final = {
    "u_num,u_input": 1.0,
    "u_num,u_measured": -1.0,
    "u_input,u_measured": -1.0,
}


def validation_uncertainty(
    parts: Mapping[str, float], study: Mapping[str, Any]
) -> tuple[float, list[str], dict[str, Any]]:
    """``(u_val, unsupported assumptions, values)`` for one ASME V&V 20 comparison.

    ``u_val = sqrt(u_num^2 + u_input^2 + u_D^2)`` holds only for independent errors (K.
    Dowding, SAND2016-5342C, slide 9; JCGM 100:2008, 5.2.1). A study states either
    ``independence: "declared"`` (it asserts the three errors are uncorrelated) or
    ``correlations``, the correlation coefficient of some pairs of :data:`VALIDATION_PAIRS`;
    the others are taken as zero and the variance is JCGM 100:2008 eq. (16) with the
    coefficients (1, 1, -1). The coefficients must form a positive semidefinite matrix
    (eq. (14): ``-1 <= r <= 1``; a matrix of them is a correlation matrix). With neither,
    the RSS value is computed and the assumption is reported: the verdict is conditional.
    """
    declared = study.get("independence")
    given = study.get("correlations")
    if declared is not None and declared != "declared":
        raise Invalid("independence, when given, is 'declared'")
    if declared is not None and given is not None:
        raise Invalid("give either independence: 'declared' or correlations, not both")
    names = ("u_num", "u_input", "u_measured")
    matrix = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    if given is not None:
        if not isinstance(given, Mapping) or not given:
            raise Invalid("correlations must be a non-empty object keyed by pairs")
        for key, value in given.items():
            if key not in VALIDATION_PAIRS:
                raise Invalid(f"correlations key {key!r} is not one of {list(VALIDATION_PAIRS)}")
            r = number(value, f"correlations[{key!r}]")
            if not -1.0 <= r <= 1.0:
                raise Invalid(f"correlations[{key!r}] must lie in [-1, 1]")
            i, j = (names.index(n) for n in key.split(","))
            matrix[i][j] = matrix[j][i] = r
        # a 3x3 symmetric matrix with unit diagonal is PSD iff its determinant is >= 0
        # (the 2x2 minors are 1 - r^2 >= 0 already)
        a, b, c = matrix[0][1], matrix[0][2], matrix[1][2]
        if 1.0 + 2.0 * a * b * c - a * a - b * b - c * c < -1e-12:
            raise Invalid("the correlations do not form a correlation matrix (not PSD)")
    signs = (1.0, 1.0, -1.0)
    u = [parts[n] for n in names]
    if given is None:
        variance_root = math.hypot(*u)  # no underflow of tiny squares
    else:
        terms = [
            signs[i] * signs[j] * u[i] * u[j] * matrix[i][j] for i in range(3) for j in range(3)
        ]
        variance = math.fsum(terms)
        variance_root = math.sqrt(max(variance, 0.0))
    assumptions = []
    if declared is None and given is None:
        assumptions.append(
            "the errors are not declared independent and no correlation is given: the "
            "root-sum-square u_val holds only for independent errors (V&V 20 as restated by "
            "Dowding, slide 9; JCGM 100:2008, 5.2.1); state independence: 'declared' or "
            "correlations"
        )
    values = {
        "independence": "declared" if declared else ("correlated" if given else None),
        "correlations": None if given is None else {k: float(v) for k, v in given.items()},
    }
    return variance_root, assumptions, values


def number(value: Any, name: str, *, positive: bool = False) -> float:
    """A finite number; a decimal string counts (hashed records hold no floats, ADR-0004)."""
    if isinstance(value, str):
        if _DECIMAL.fullmatch(value) is None:
            raise Invalid(f"{name} must be a number")
        found = float(value)
    elif isinstance(value, bool) or not isinstance(value, int | float):
        raise Invalid(f"{name} must be a number")
    else:
        found = float(value)
    if not math.isfinite(found):
        raise Invalid(f"{name} must be finite")
    if positive and found <= 0.0:
        raise Invalid(f"{name} must be positive")
    return found


def text(study: Mapping[str, Any], field: str) -> str:
    """The field as a non-empty text of at most 200 characters."""
    found = study.get(field)
    if not isinstance(found, str) or not 0 < len(found.strip()) <= _TEXT:
        raise Invalid(f"{field} must be a non-empty text of at most {_TEXT} characters")
    return found


def rows(study: Mapping[str, Any], field: str, keys: set[str], *, minimum: int = 1) -> list[Any]:
    """The field as a list of objects that all have ``keys``."""
    found = study.get(field)
    if not isinstance(found, list) or not minimum <= len(found) <= MAX_TRIALS:
        raise Invalid(f"{field} must be a list of {minimum} to {MAX_TRIALS} entries")
    for index, row in enumerate(found):
        if not isinstance(row, Mapping) or not keys <= set(row):
            raise Invalid(f"{field}[{index}] must be an object with {', '.join(sorted(keys))}")
    return found


def numbers(found: Any, name: str, *, minimum: int = 1, most: int = MAX_TRIALS) -> list[float]:
    """``found`` as a list of finite numbers."""
    if not isinstance(found, list) or not minimum <= len(found) <= most:
        raise Invalid(f"{name} must be a list of {minimum} to {most} numbers")
    return [number(value, f"{name}[{index}]") for index, value in enumerate(found)]


def count(value: Any, name: str, *, least: int) -> int:
    """``value`` as an integer of at least ``least``."""
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise Invalid(f"{name} must be an integer of at least {least}")
    return value


def fraction(value: Any, name: str) -> float:
    found = number(value, name)
    if not 0.0 < found < 1.0:
        raise Invalid(f"{name} must lie strictly between 0 and 1")
    return found


#: Below one half the opposite would be the likelier case; a higher level than the last would
#: rest on tails that nobody knows (JCGM 100:2008, G.1.2).
_LEVELS: Final = (0.5, 0.999999)


def level(value: Any, name: str) -> float:
    """``value`` as the probability with which a statement about an error is to hold."""
    found = number(value, name)
    if not _LEVELS[0] <= found <= _LEVELS[1]:
        raise Invalid(f"{name} must lie between {_LEVELS[0]:g} and {_LEVELS[1]:.6f}")
    return found


def binomial_tail(successes: int, trials: int, rate: float, *, upper: bool) -> float:
    """``P(X >= successes)`` when ``upper`` else ``P(X <= successes)``, X ~ Binomial."""
    if rate <= 0.0:
        return 1.0 if (not upper or successes == 0) else 0.0
    if rate >= 1.0:
        return 1.0 if (upper or successes == trials) else 0.0
    terms = range(successes, trials + 1) if upper else range(successes + 1)
    log_rate, log_rest = math.log(rate), math.log1p(-rate)
    base = math.lgamma(trials + 1)
    # one exponent: the log binomial coefficient alone overflows exp past about 1000 trials
    return math.fsum(
        math.exp(
            base
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * log_rate
            + (trials - k) * log_rest
        )
        for k in terms
    )


def solve(function: Any, target: float) -> float:
    """The rate in [0, 1] where the increasing ``function`` reaches ``target`` (bisection)."""
    low, high = 0.0, 1.0
    for _ in range(BISECTIONS):  # 2^-64 is below double precision on [0, 1]
        middle = (low + high) / 2.0
        if function(middle) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def order_of_three(growth: float, fine_ratio: float, coarse_ratio: float) -> float | None:
    """The order ``p > 0`` at which three grids converge, or ``None`` (ADR-0034).

    ``growth`` is ``(f3 - f2) / (f2 - f1)`` with ``f1`` the finest value, ``fine_ratio`` is
    ``h2 / h1`` and ``coarse_ratio`` is ``h3 / h2``, both above one. For ``f = f0 + a h^p``

        growth = r21^p (r32^p - 1) / (r21^p - 1),

    equation 3 of the ASME procedure (Celik et al. 2008) for monotone convergence. With
    ``g(x) = x / (e^x - 1)`` the logarithm of the right side has the derivative
    ``(p ln r32 + g(p ln r32) - g(p ln r21)) / p``, positive because ``x + g(x) = g(-x)`` is
    above one and ``g`` of a positive number below one. The right side therefore grows from
    ``ln r32 / ln r21`` without bound, and a growth at or below that limit belongs to no
    positive order: the differences do not shrink with the mesh. One ratio gives
    ``ln growth / ln r``.
    """
    if not growth > 0.0:
        return None
    first, second = math.log(fine_ratio), math.log(coarse_ratio)
    target = math.log(growth)
    if first == second:
        return target / first if target > 0.0 else None
    if target <= math.log(second / first):
        return None

    def log_expm1(x: float) -> float:  # ln(e^x - 1) without overflow
        return x + math.log(-math.expm1(-x))

    def excess(p: float) -> float:
        return p * first + log_expm1(p * second) - log_expm1(p * first) - target

    low, high = 0.0, 1.0
    while excess(high) < 0.0:
        low, high = high, 2.0 * high
    for _ in range(200):
        middle = (low + high) / 2.0
        if middle in (low, high):
            break
        low, high = (middle, high) if excess(middle) < 0.0 else (low, middle)
    return high


def binomial_upper(successes: int, trials: int, confidence: float) -> float:
    """The exact one-sided upper bound of a binomial rate (Clopper and Pearson).

    The rate above which at most ``successes`` events in ``trials`` independent trials would
    be seen with probability below ``1 - confidence``. Without any event it is
    ``1 - (1 - confidence)^(1/trials)``.
    """
    if trials < 1 or not 0 <= successes <= trials:
        raise Invalid("successes must lie between 0 and the number of trials (at least 1)")
    if successes == trials:
        return 1.0
    if successes == 0:
        return -math.expm1(math.log1p(-confidence) / trials)
    return solve(lambda r: 1.0 - binomial_tail(successes, trials, r, upper=False), confidence)
