"""Whether two versions of a function return the same numbers."""

from __future__ import annotations

import math
from typing import Any, Final

#: Two numbers are the same within this share of the larger one.
SAME: Final = 1e-6
#: Of the largest number of an answer: what is left of a zero.
OF_ZERO: Final = 1e-12
NEEDED: Final = 5
KEPT: Final = 15


def _largest(value: Any) -> float:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return 0.0
    if isinstance(value, int | float):
        return abs(float(value))
    items = value.values() if isinstance(value, dict) else value
    return max((_largest(item) for item in items), default=0.0)


def raised(value: Any) -> bool:
    """Whether the call ended in an exception."""
    return isinstance(value, dict) and set(value) == {"raised"}


def agree(a: Any, b: Any, scale: float | None = None) -> bool:
    """The same numbers in the same places; what is no number has to be equal."""
    if scale is None:
        scale = max(_largest(a), _largest(b))
    if isinstance(a, bool) or isinstance(b, bool):
        return (a is b) or (isinstance(a, int | float) and isinstance(b, int | float) and a == b)
    if isinstance(a, int | float) and isinstance(b, int | float):
        return math.isclose(a, b, rel_tol=SAME, abs_tol=OF_ZERO * scale)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(agree(a[k], b[k], scale) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(agree(x, y, scale) for x, y in zip(a, b, strict=True))
    if isinstance(a, list) and len(a) == 1 and isinstance(b, int | float):
        return agree(a[0], b, scale)
    if isinstance(b, list) and len(b) == 1 and isinstance(a, int | float):
        return agree(a, b[0], scale)
    return bool(a == b)


def _leaves(value: Any) -> list[Any]:
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [leaf for item in value for leaf in _leaves(item)]
    return [value]


def numbers(value: Any) -> bool:
    """Whether an answer holds a finite number and nothing infinite or undefined."""
    if raised(value):
        return False
    leaves = _leaves(value)
    return any(isinstance(v, int | float) and not isinstance(v, bool) for v in leaves) and not any(
        isinstance(v, str) and v in {"nan", "inf", "-inf"} for v in leaves
    )
