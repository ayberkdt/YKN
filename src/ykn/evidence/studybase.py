"""Reading the numbers of a verification study, and two binomial helpers.

Shared by :mod:`ykn.evidence.order` and :mod:`ykn.evidence.reliability`, which judge
studies (ADR-0018, ADR-0019, ADR-0020). Pure and standard-library only.
"""

from __future__ import annotations

import math
import re
from typing import Any, Final

__all__ = ["BISECTIONS", "MAX_TRIALS", "Invalid", "binomial_tail", "fraction", "number", "solve"]

#: Longest list a study may hold.
MAX_TRIALS: Final = 10_000
#: Bisection steps: 2^-64 is below double precision on [0, 1].
BISECTIONS: Final = 64
_DECIMAL: Final = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|-?inf|nan")


class Invalid(ValueError):
    """A study whose numbers cannot be judged."""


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


def fraction(value: Any, name: str) -> float:
    found = number(value, name)
    if not 0.0 < found < 1.0:
        raise Invalid(f"{name} must lie strictly between 0 and 1")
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
