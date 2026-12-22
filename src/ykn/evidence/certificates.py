"""Certificates the audit rechecks in exact arithmetic: the ``certificate`` study (ADR-0025).

A computation that hands out a witness with its result can be believed without being
trusted: a small checker decides whether the witness proves the result (McConnell, Mehlhorn,
Näher and Schweitzer, "Certifying algorithms", sections 1 and 5). Each form below is a
theorem whose hypothesis is a finite computation over the numbers of the record. The audit
does that computation in integers, so no rounding enters it, and the conclusion holds for
exactly those numbers. It says nothing about other inputs: a certificate of one linear
system is not a proof that the solver is accurate.

``linear_system``    ``matrix`` A, ``rhs`` b, ``solution`` x, ``inverse`` R (an approximate
    inverse, the witness), ``error_bound``. If ``alpha = ||I - R A|| < 1`` in the infinity
    norm then A is nonsingular and ``||A^-1 b - x|| <= ||R (b - A x)|| / (1 - alpha)`` (Rump,
    Acta Numerica 2010, theorem 10.2). For ``R A = I - E`` is invertible, so is A, and
    ``A^-1 b - x = (I - E)^-1 R (b - A x)``.
``positive_definite``  ``matrix`` A, symmetric, and ``lower_bound`` m (default 0). A is
    positive definite with every eigenvalue above m when all leading principal minors of
    ``A - m I`` are positive (Sylvester's criterion). The minors are computed, no witness is
    needed.
``stability``        ``matrix`` A, ``lyapunov`` P, symmetric, ``time`` and ``rate``. For
    ``continuous`` time and rate s (default 0): P and ``-(A^T P + P A) - 2 s P`` positive
    definite put every eigenvalue of A left of ``-s``. For ``discrete`` time and rate r
    (default 1): P and ``r^2 P - A^T P A`` positive definite put them inside radius r. An
    eigenvector v of eigenvalue z shows both: ``v* (A^T P + P A) v = 2 Re(z) v* P v`` and
    ``v* A^T P A v = |z|^2 v* P v``.
``eigenvalue``       ``matrix`` A, symmetric, ``value`` z, ``vector`` v, ``error_bound`` e.
    A has an eigenvalue within e of z when ``||A v - z v|| <= e ||v||``: in an orthonormal
    eigenbasis the left side squared is ``sum (z_i - z)^2 c_i^2``.
``linear_program``   minimise ``cost . x`` over ``matrix x >= rhs``, ``x >= 0``: ``solution``
    x, ``dual`` y (the witness), ``gap``. For feasible x and a y with ``y >= 0`` and
    ``A^T y <= cost``, ``rhs . y <= y . A x <= cost . x``, so x is within
    ``cost . x - rhs . y`` of the optimum.

A number is the binary64 nearest to its decimal text, which is the float the test passed;
an integer is exact, and so is a rational written ``"1/3"``. A bound is compared before it is
rounded, and rounded up for the report. ``values["shows"]`` states what was proved.

Pure and standard-library only.
"""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Callable, Mapping
from decimal import ROUND_CEILING, Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.studybase import Invalid, number

__all__ = ["CERTIFICATE_FORMS", "judge_certificate", "leading_minors_positive"]

Vector = list[Fraction]
Matrix = list[Vector]

#: Largest order of a matrix; the audit works in exact integers and must stay quick.
MAX_ORDER: Final = 64
_MAX_BITS: Final = 2048
#: Order times entry size (bits) one elimination may have: a few seconds of audit time.
_MAX_ELIMINATION: Final = MAX_ORDER * 400
_RATIONAL: Final = re.compile(r"(-?\d{1,400})/(\d{1,400})")


# --- numbers and matrices -------------------------------------------------------------------


def _exact(value: Any, name: str) -> Fraction:
    if isinstance(value, bool):
        raise Invalid(f"{name} must be a number")
    if isinstance(value, int):
        if value.bit_length() > _MAX_BITS:
            raise Invalid(f"{name} has more than {_MAX_BITS} bits")
        return Fraction(value)
    if isinstance(value, str) and (parts := _RATIONAL.fullmatch(value)) is not None:
        if int(parts[2]) == 0:
            raise Invalid(f"{name} divides by zero")
        return Fraction(int(parts[1]), int(parts[2]))
    return Fraction(number(value, name))


def _vector(study: Mapping[str, Any], field: str, size: int | None = None) -> Vector:
    given = study.get(field)
    if not isinstance(given, list) or not 1 <= len(given) <= MAX_ORDER:
        raise Invalid(f"{field} must be a list of 1 to {MAX_ORDER} numbers")
    if size is not None and len(given) != size:
        raise Invalid(f"{field} must have {size} entries, not {len(given)}")
    return [_exact(v, f"{field}[{i}]") for i, v in enumerate(given)]


def _matrix(
    study: Mapping[str, Any], field: str, *, rows: int | None = None, columns: int | None = None
) -> Matrix:
    """A matrix as its rows; square unless ``columns`` says otherwise."""
    given = study.get(field)
    if not isinstance(given, list) or not 1 <= len(given) <= MAX_ORDER:
        raise Invalid(f"{field} must be a list of 1 to {MAX_ORDER} rows")
    if rows is not None and len(given) != rows:
        raise Invalid(f"{field} must have {rows} rows, not {len(given)}")
    width = len(given) if columns is None else columns
    out = []
    for i, row in enumerate(given):
        if not isinstance(row, list) or len(row) != width:
            raise Invalid(f"{field}[{i}] must be a row of {width} numbers")
        out.append([_exact(v, f"{field}[{i}][{j}]") for j, v in enumerate(row)])
    return out


def _symmetric(matrix: Matrix, field: str) -> None:
    for i, row in enumerate(matrix):
        for j in range(i):
            if row[j] != matrix[j][i]:
                raise Invalid(f"{field} is not symmetric at ({i}, {j})")


def _integers(matrix: Matrix) -> tuple[list[list[int]], int]:
    """The matrix times its common denominator, and that denominator."""
    scale = math.lcm(*(v.denominator for row in matrix for v in row))
    return [[v.numerator * (scale // v.denominator) for v in row] for row in matrix], scale


def _product(left: Matrix, right: Matrix) -> Matrix:
    a, da = _integers(left)
    b, db = _integers(right)
    columns = list(zip(*b, strict=True))
    scale = da * db
    return [
        [
            Fraction(sum(x * y for x, y in zip(row, column, strict=True)), scale)
            for column in columns
        ]
        for row in a
    ]


def _transposed(matrix: Matrix) -> Matrix:
    return [list(column) for column in zip(*matrix, strict=True)]


def _apply(matrix: Matrix, vector: Vector) -> Vector:
    return [row[0] for row in _product(matrix, [[v] for v in vector])]


def _up(value: Fraction) -> float:
    """The smallest float that is at least ``value``."""
    try:
        found = float(value)
    except OverflowError:
        return math.inf if value > 0 else -sys.float_info.max
    return found if Fraction(found) >= value else math.nextafter(found, math.inf)


def _above(value: Fraction) -> str:
    """``value`` in six significant digits, rounded up: a bound stated in words stays one."""
    with localcontext() as context:
        context.prec, context.rounding = 6, ROUND_CEILING
        return format(Decimal(value.numerator) / Decimal(value.denominator), "g")


def _plain(value: Fraction) -> str:
    """The exact value: as an integer or a float when it is one, else as a fraction."""
    if value.denominator == 1:
        return str(value.numerator)
    try:
        near = float(value)
    except OverflowError:
        return str(value)
    return repr(near) if Fraction(near) == value else str(value)


def _about(value: Fraction) -> str:
    """``value`` for a sentence: exact when that is short, else marked as rounded."""
    exact = _plain(value)
    return exact if len(exact) <= 24 else f"about {float(value):.6g}"


def leading_minors_positive(matrix: Matrix) -> int | None:
    """``None`` when every leading principal minor is positive, else the order of the first
    that is not.

    Bareiss' fraction-free elimination: after step k the pivot is the minor of order k + 1 of
    the integer matrix, and every division is exact.
    """
    m, _ = _integers(matrix)
    size, previous = len(m), 1
    if size * max(v.bit_length() for row in m for v in row) > _MAX_ELIMINATION:
        raise Invalid(
            f"the entries of this matrix of order {size} spread over too many orders of "
            "magnitude for an exact check"
        )
    for k in range(size):
        pivot = m[k][k]
        if pivot <= 0:
            return k + 1
        for i in range(k + 1, size):
            for j in range(k + 1, size):
                m[i][j] = (m[i][j] * pivot - m[i][k] * m[k][j]) // previous
        previous = pivot
    return None


# --- the forms --------------------------------------------------------------------------------

Form = Callable[[Mapping[str, Any]], tuple[list[str], dict[str, Any]]]


def _bound(study: Mapping[str, Any], field: str) -> Fraction:
    found = _exact(study.get(field), field)
    if found <= 0:
        raise Invalid(f"{field} must be positive")
    return found


def _linear_system(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    matrix = _matrix(study, "matrix")
    n = len(matrix)
    rhs, solution = _vector(study, "rhs", n), _vector(study, "solution", n)
    inverse = _matrix(study, "inverse", rows=n)
    bound = _bound(study, "error_bound")
    product = _product(inverse, matrix)
    alpha = max(
        sum((abs((i == j) - v) for j, v in enumerate(row)), Fraction(0))
        for i, row in enumerate(product)
    )
    values: dict[str, Any] = {"order": n, "contraction": _up(alpha), "error_bound": _up(bound)}
    if alpha >= 1:
        return [
            f"||I - R A|| is {_above(alpha)}, not below 1: the given inverse shows nothing "
            "about this system"
        ], {**values, "error": None, "shows": None}
    residual = [b - v for b, v in zip(rhs, _apply(matrix, solution), strict=True)]
    error = max(abs(v) for v in _apply(inverse, residual)) / (1 - alpha)
    size = max(abs(v) for v in solution)
    values.update(
        error=_up(error),
        relative_error=_up(error / size) if size else None,
        shows=f"the matrix of order {n} is nonsingular and the solution is within "
        f"{_above(error)} of the exact one in every component",
    )
    if error > bound:
        return [
            f"the solution is only shown to be within {_above(error)}, not error_bound "
            f"{_plain(bound)}"
        ], values
    return [], values


def _positive_definite(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    matrix = _matrix(study, "matrix")
    _symmetric(matrix, "matrix")
    least = _exact(study.get("lower_bound", 0), "lower_bound")
    shifted = [[v - least if i == j else v for j, v in enumerate(r)] for i, r in enumerate(matrix)]
    broken = leading_minors_positive(shifted)
    values: dict[str, Any] = {"order": len(matrix), "lower_bound": float(least), "shows": None}
    if broken is not None:
        what = "the matrix" if least == 0 else f"the matrix minus {_plain(least)} I"
        return [f"the leading minor of order {broken} of {what} is not positive"], values
    values["shows"] = (
        f"the symmetric matrix of order {len(matrix)} has every eigenvalue above {_plain(least)}"
    )
    return [], values


def _stability(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    matrix = _matrix(study, "matrix")
    n = len(matrix)
    lyapunov = _matrix(study, "lyapunov", rows=n)
    _symmetric(lyapunov, "lyapunov")
    time = study.get("time")
    if time not in ("continuous", "discrete"):
        raise Invalid("time is 'continuous' or 'discrete'")
    rate = _exact(study.get("rate", 0 if time == "continuous" else 1), "rate")
    left = _product(_transposed(matrix), lyapunov)  # A^T P
    if time == "continuous":
        if rate < 0:
            raise Invalid("a decay rate is not negative")
        decrease = [
            [-(left[i][j] + left[j][i]) - 2 * rate * lyapunov[i][j] for j in range(n)]
            for i in range(n)
        ]
        shows = f"every eigenvalue has a real part below {_plain(-rate)}"
    else:
        if not 0 < rate <= 1:
            raise Invalid("the rate of a discrete system lies in (0, 1]")
        square = _product(left, matrix)
        decrease = [
            [rate * rate * lyapunov[i][j] - square[i][j] for j in range(n)] for i in range(n)
        ]
        shows = f"every eigenvalue has a modulus below {_plain(rate)}"
    values: dict[str, Any] = {"order": n, "time": time, "rate": float(rate), "shows": None}
    reasons = []
    for name, found in (("the Lyapunov matrix", lyapunov), ("its decrease", decrease)):
        broken = leading_minors_positive(found)
        if broken is not None:
            reasons.append(f"{name} is not positive definite (its leading minor of order {broken})")
    if not reasons:
        values["shows"] = shows
    return reasons, values


def _eigenvalue(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    matrix = _matrix(study, "matrix")
    _symmetric(matrix, "matrix")
    vector = _vector(study, "vector", len(matrix))
    value = _exact(study.get("value"), "value")
    bound = _bound(study, "error_bound")
    length = sum((v * v for v in vector), Fraction(0))
    if length == 0:
        raise Invalid("vector must not be zero")
    image = _apply(matrix, vector)
    residual = sum(((a - value * v) ** 2 for a, v in zip(image, vector, strict=True)), Fraction(0))
    square = residual / length
    # an upper bound of the square root, for the report only: the comparison is of squares
    distance = _up(square) ** 0.5 if square else 0.0
    while Fraction(distance) ** 2 < square:
        distance = math.nextafter(distance, math.inf)
    values: dict[str, Any] = {
        "order": len(matrix),
        "value": float(value),
        "error": distance,
        "error_bound": _up(bound),
        "shows": f"the symmetric matrix of order {len(matrix)} has an eigenvalue within "
        f"{_above(Fraction(distance))} of {_plain(value)}",
    }
    if square > bound * bound:
        return [
            f"the residual only shows an eigenvalue within {_above(Fraction(distance))}, not "
            f"error_bound {_plain(bound)}"
        ], values
    return [], values


def _linear_program(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    cost = _vector(study, "cost")
    matrix = _matrix(study, "matrix", columns=len(cost))
    rows = len(matrix)
    rhs = _vector(study, "rhs", rows)
    solution, dual = _vector(study, "solution", len(cost)), _vector(study, "dual", rows)
    allowed = _exact(study.get("gap"), "gap")
    if allowed < 0:
        raise Invalid("gap must not be negative")
    reasons = []
    if min(solution) < 0:
        reasons.append("the solution has a negative component")
    short = [i for i, v in enumerate(_apply(matrix, solution)) if v < rhs[i]]
    if short:
        reasons.append(f"the solution breaks constraint(s) {short[:5]}")
    if min(dual) < 0:
        reasons.append("the dual has a negative component")
    over = [j for j, v in enumerate(_apply(_transposed(matrix), dual)) if v > cost[j]]
    if over:
        reasons.append(f"the dual breaks its constraint(s) {over[:5]}")
    value = sum((c * x for c, x in zip(cost, solution, strict=True)), Fraction(0))
    below = sum((b * y for b, y in zip(rhs, dual, strict=True)), Fraction(0))
    values: dict[str, Any] = {
        "variables": len(cost),
        "constraints": rows,
        "objective": float(value),
        "gap_bound": float(allowed),
        "gap": None if reasons else _up(value - below),
        "shows": None,
    }
    if reasons:
        return reasons, values
    values["shows"] = (
        f"the solution is feasible and its objective ({_about(value)}) is within "
        f"{_above(value - below)} of the optimum"
    )
    if value - below > allowed:
        reasons.append(
            f"the objective is only shown to be within {_above(value - below)} of the optimum, "
            f"not gap {_plain(allowed)}"
        )
    return reasons, values


_FORMS: Final[dict[str, Form]] = {
    "linear_system": _linear_system,
    "positive_definite": _positive_definite,
    "stability": _stability,
    "eigenvalue": _eigenvalue,
    "linear_program": _linear_program,
}
#: The forms a ``certificate`` study may have.
CERTIFICATE_FORMS: Final = tuple(_FORMS)


def judge_certificate(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    form: object = study.get("form")
    if not isinstance(form, str) or form not in _FORMS:
        raise Invalid(f"form is one of {list(CERTIFICATE_FORMS)}")
    reasons, values = _FORMS[form](study)
    return reasons, {"form": form, **values}
