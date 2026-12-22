"""Certificates rechecked in exact arithmetic (ADR-0025).

Every form is compared with an oracle written for the test: exact elimination or Leibniz
determinants over fractions, eigenvalues in closed form, a linear program solved by hand.
"""

from __future__ import annotations

import itertools
import math
import random
from fractions import Fraction
from typing import Any

import pytest

from ykn.evidence.certificates import leading_minors_positive
from ykn.evidence.order import check_study, encode, fits, scope_misfit


def _check(form: str, **fields: Any) -> dict[str, Any]:
    return check_study(encode({"kind": "certificate", "form": form, **fields}))


def _determinant(m: list[list[Fraction]]) -> Fraction:
    """Leibniz' formula: slow, and nothing like an elimination."""
    n = len(m)
    total = Fraction(0)
    for p in itertools.permutations(range(n)):
        sign = 1
        for i in range(n):
            for j in range(i):
                sign = -sign if p[j] > p[i] else sign
        term = Fraction(sign)
        for i in range(n):
            term *= m[i][p[i]]
        total += term
    return total


def _solve(a: list[list[float]], b: list[float]) -> list[Fraction] | None:
    """Cramer's rule over fractions."""
    m = [[Fraction(v) for v in row] for row in a]
    whole = _determinant(m)
    if whole == 0:
        return None
    out = []
    for j in range(len(m)):
        replaced = [
            [Fraction(b[i]) if k == j else v for k, v in enumerate(row)] for i, row in enumerate(m)
        ]
        out.append(_determinant(replaced) / whole)
    return out


def _rounded_inverse(a: list[list[float]]) -> list[list[float]] | None:
    n = len(a)
    columns = [_solve(a, [float(i == j) for i in range(n)]) for j in range(n)]
    if any(c is None for c in columns):
        return None
    return [[float(columns[j][i]) for j in range(n)] for i in range(n)]  # type: ignore[index]


# --- linear systems -----------------------------------------------------------------------------


def test_the_certified_error_holds_and_is_tight() -> None:
    rng = random.Random(20261222)
    done = 0
    while done < 60:
        n = rng.randint(1, 4)
        a = [[float(rng.randint(-9, 9)) + rng.random() for _ in range(n)] for _ in range(n)]
        b = [rng.uniform(-5, 5) for _ in range(n)]
        inverse, exact = _rounded_inverse(a), _solve(a, b)
        if inverse is None or exact is None:
            continue
        x = [float(v) * (1.0 + rng.choice([0.0, 1e-9, -1e-12])) for v in exact]
        found = _check(
            "linear_system", matrix=a, rhs=b, solution=x, inverse=inverse, error_bound=1.0
        )
        assert found["verdict"] == "verified", found["reasons"]
        true_error = max(abs(Fraction(v) - e) for v, e in zip(x, exact, strict=True))
        shown = Fraction(found["values"]["error"])
        assert true_error <= shown
        if true_error:
            assert shown < 2 * true_error  # a good inverse loses almost nothing
        done += 1


def test_the_declared_bound_is_compared_exactly() -> None:
    # A = 3, b = 1, x = fl(1/3), R = fl(1/3): alpha = |1 - 3 R| = 2^-54 / ... computed below
    third = 1.0 / 3.0
    exact = abs(Fraction(1, 3) - Fraction(third))
    alpha = abs(1 - 3 * Fraction(third))
    bound = Fraction(third) * abs(1 - 3 * Fraction(third)) / (1 - alpha)
    assert bound >= exact
    fields = {"matrix": [[3]], "rhs": [1], "solution": [third], "inverse": [[third]]}
    at = _check("linear_system", **fields, error_bound=f"{bound.numerator}/{bound.denominator}")
    assert at["verdict"] == "verified"
    below = bound - Fraction(1, 10**40)
    under = _check("linear_system", **fields, error_bound=f"{below.numerator}/{below.denominator}")
    assert under["verdict"] == "not_verified"
    assert Fraction(under["values"]["error"]) >= bound  # rounded up for the report


def test_no_inverse_certifies_a_singular_matrix() -> None:
    rng = random.Random(7)
    singular = [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [7.0, 8.0, 9.0]]
    for _ in range(100):
        inverse = [[rng.uniform(-3, 3) for _ in range(3)] for _ in range(3)]
        found = _check(
            "linear_system",
            matrix=singular,
            rhs=[1, 1, 1],
            solution=[0, 0, 0],
            inverse=inverse,
            error_bound=1e9,
        )
        assert found["verdict"] == "not_verified"
        assert "shows nothing about this system" in found["reasons"][0]


def test_a_wrong_solution_is_not_certified() -> None:
    a = [[2.0, 1.0], [1.0, 3.0]]
    inverse = _rounded_inverse(a)
    found = _check(
        "linear_system",
        matrix=a,
        rhs=[3.0, 5.0],
        solution=[0.8, 1.41],
        inverse=inverse,
        error_bound=1e-6,
    )
    assert found["verdict"] == "not_verified"
    assert found["values"]["error"] == pytest.approx(0.01, rel=1e-9)  # exact: 1.4


# --- positive definite ----------------------------------------------------------------------------


def test_leading_minors_agree_with_determinants() -> None:
    rng = random.Random(11)
    seen = set()
    for _ in range(400):
        n = rng.randint(1, 5)
        m = [[Fraction(0)] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1):
                m[i][j] = m[j][i] = Fraction(rng.randint(-3, 3), rng.choice([1, 2, 7]))
            m[i][i] += rng.choice([0, 2, 6])
        minors = [_determinant([row[:k] for row in m[:k]]) for k in range(1, n + 1)]
        expected = next((k for k, d in enumerate(minors, start=1) if d <= 0), None)
        assert leading_minors_positive(m) == expected
        seen.add(expected)
    assert {None, 1, 2, 3} <= seen


def test_an_indefinite_matrix_that_floating_point_takes_for_definite() -> None:
    # the exact determinant is negative; Cholesky in binary64 runs to completion
    a, b, c = 0.763774618976614, 0.2550690257394217, 0.0851824691148186
    assert Fraction(a) * Fraction(c) - Fraction(b) ** 2 < 0
    pivot = c - (b / math.sqrt(a)) ** 2
    assert pivot > 0.0
    found = _check("positive_definite", matrix=[[a, b], [b, c]])
    assert found["verdict"] == "not_verified"
    assert "order 2" in found["reasons"][0]


def test_a_lower_bound_of_the_spectrum() -> None:
    # eigenvalues 1 and 3
    matrix = [[2, 1], [1, 2]]
    assert _check("positive_definite", matrix=matrix)["verdict"] == "verified"
    below = _check("positive_definite", matrix=matrix, lower_bound=0.999)
    assert below["values"]["shows"].endswith("every eigenvalue above 0.999")
    assert _check("positive_definite", matrix=matrix, lower_bound=1)["verdict"] == "not_verified"
    asymmetric = _check("positive_definite", matrix=[[1.0, 0.1], [0.2, 1.0]])
    assert asymmetric["verdict"] == "invalid"
    assert "not symmetric at (1, 0)" in asymmetric["reasons"][0]


# --- stability ------------------------------------------------------------------------------------


def test_a_lyapunov_matrix_places_the_eigenvalues() -> None:
    # x'' + 3 x' + 2 x = 0 has the eigenvalues -1 and -2; A^T P + P A = -I for this P
    a = [[0, 1], [-2, -3]]
    p = [[1.25, 0.25], [0.25, 0.25]]
    found = _check("stability", matrix=a, lyapunov=p, time="continuous")
    assert found["verdict"] == "verified"
    assert found["values"]["shows"] == "every eigenvalue has a real part below 0"
    # -(A^T P + P A) - 2 s P = I - 2 s P is definite up to s = 1 / (2 lambda_max(P))
    largest = 0.75 + math.sqrt(0.5**2 + 0.25**2)
    limit = 1 / (2 * largest)
    for rate, verdict in ((0.99 * limit, "verified"), (1.01 * limit, "not_verified")):
        assert (
            _check("stability", matrix=a, lyapunov=p, time="continuous", rate=rate)["verdict"]
            == verdict
        )
    # an unstable system has no Lyapunov matrix, whatever is offered
    unstable = [[0, 1], [2, 1]]  # eigenvalues -1 and 2
    rng = random.Random(3)
    for _ in range(200):
        x, y, z = rng.uniform(0.1, 5), rng.uniform(-3, 3), rng.uniform(0.1, 5)
        offered = [[x, y], [y, z]]
        assert (
            _check("stability", matrix=unstable, lyapunov=offered, time="continuous")["verdict"]
            == "not_verified"
        )


def test_a_discrete_system_inside_a_radius() -> None:
    # a rotation by 0.3 rad scaled by 0.9: both eigenvalues have modulus 0.9
    c, s = 0.9 * math.cos(0.3), 0.9 * math.sin(0.3)
    a, identity = [[c, -s], [s, c]], [[1, 0], [0, 1]]
    ok = _check("stability", matrix=a, lyapunov=identity, time="discrete", rate=0.901)
    assert ok["values"]["shows"] == "every eigenvalue has a modulus below 0.901"
    assert (
        _check("stability", matrix=a, lyapunov=identity, time="discrete")["verdict"] == "verified"
    )
    tight = _check("stability", matrix=a, lyapunov=identity, time="discrete", rate=0.899)
    assert tight["verdict"] == "not_verified"
    assert _check("stability", matrix=a, lyapunov=identity, time="weekly")["verdict"] == "invalid"
    assert (
        _check("stability", matrix=a, lyapunov=identity, time="discrete", rate=2)["verdict"]
        == "invalid"
    )


# --- eigenvalues ----------------------------------------------------------------------------------


def test_a_residual_encloses_an_eigenvalue() -> None:
    rng = random.Random(5)
    for _ in range(100):
        a, b, d = (rng.uniform(-3, 3) for _ in range(3))
        middle, radius = (a + d) / 2, math.hypot((a - d) / 2, b)
        eigenvalues = (middle - radius, middle + radius)
        value = rng.choice(eigenvalues) + rng.uniform(-1e-3, 1e-3)
        angle = math.atan2(value - a, b) + rng.uniform(-1e-3, 1e-3)
        found = _check(
            "eigenvalue",
            matrix=[[a, b], [b, d]],
            value=value,
            vector=[math.cos(angle), math.sin(angle)],
            error_bound=10.0,
        )
        nearest = min(abs(value - e) for e in eigenvalues)
        assert nearest <= found["values"]["error"] * (1 + 1e-9)
    exact = _check(
        "eigenvalue", matrix=[[2, 1], [1, 2]], value=3, vector=[1, 1], error_bound=1e-300
    )
    assert (exact["verdict"], exact["values"]["error"]) == ("verified", 0.0)
    assert (
        _check("eigenvalue", matrix=[[1]], value=1, vector=[0], error_bound=1)["verdict"]
        == "invalid"
    )


# --- linear programs ------------------------------------------------------------------------------


def _program(**fields: Any) -> dict[str, Any]:
    """Maximise 3 x + 5 y with x <= 4, 2 y <= 12, 3 x + 2 y <= 18: optimum 36 at (2, 6)."""
    program: dict[str, Any] = {
        "cost": [-3, -5],
        "matrix": [[-1, 0], [0, -2], [-3, -2]],
        "rhs": [-4, -12, -18],
        "solution": [2, 6],
        "dual": [0, 1.5, 1],
        "gap": 0,
    }
    program.update(fields)
    return _check("linear_program", **program)


def test_a_dual_solution_proves_the_optimum() -> None:
    found = _program()
    assert (found["verdict"], found["values"]["gap"]) == ("verified", 0.0)
    assert found["values"]["objective"] == -36.0
    # a feasible point with the same dual: 3 * 1.9 + 5 * 6 = 35.7
    near = _program(solution=[1.9, 6], gap=0.5)
    assert near["values"]["gap"] == pytest.approx(0.3)
    assert near["verdict"] == "verified"
    assert _program(solution=[1.9, 6], gap=0.1)["verdict"] == "not_verified"


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"solution": [2, 6.1]}, "the solution breaks constraint(s) [1, 2]"),
        ({"solution": [-0.1, 6]}, "negative component"),
        ({"dual": [0, 1.5, -1]}, "the dual has a negative component"),
        ({"dual": [0, 1, 1]}, "the dual breaks its constraint(s) [1]"),
    ],
)
def test_an_infeasible_witness_proves_nothing(fields: dict[str, Any], words: str) -> None:
    found = _program(**fields, gap=1000)
    assert found["verdict"] == "not_verified"
    assert any(words in reason for reason in found["reasons"])
    assert found["values"]["shows"] is None


# --- reading the numbers --------------------------------------------------------------------------


def test_a_float_is_its_binary_value_and_a_fraction_is_exact() -> None:
    # 10 * fl(0.1) > 1 exactly, while 10 * 1/10 = 1
    tenth = Fraction(0.1)
    assert tenth > Fraction(1, 10)
    # [[1/10 - x]] is positive definite for x < 1/10 only
    assert _check("positive_definite", matrix=[[0.1]], lower_bound="1/10")["verdict"] == "verified"
    assert (
        _check("positive_definite", matrix=[["1/10"]], lower_bound="1/10")["verdict"]
        == "not_verified"
    )


@pytest.mark.parametrize(
    ("form", "fields", "words"),
    [
        ("lu", {}, "form is one of"),
        (None, {}, "form is one of"),
        ("positive_definite", {"matrix": []}, "1 to 64 rows"),
        ("positive_definite", {"matrix": [[1, 2]]}, "row of 1 numbers"),
        ("positive_definite", {"matrix": [["1/0"]]}, "divides by zero"),
        ("positive_definite", {"matrix": [["nan"]]}, "finite"),
        ("positive_definite", {"matrix": [[True]]}, "number"),
        ("positive_definite", {"matrix": [[2**3000]]}, "bits"),
        (
            "linear_system",
            {"matrix": [[1]], "rhs": [1, 2], "solution": [1], "inverse": [[1]], "error_bound": 1},
            "rhs must have 1 entries",
        ),
        (
            "linear_system",
            {"matrix": [[1]], "rhs": [1], "solution": [1], "inverse": [[1]], "error_bound": 0},
            "error_bound must be positive",
        ),
    ],
)
def test_numbers_that_cannot_be_read(form: Any, fields: dict[str, Any], words: str) -> None:
    found = check_study(encode({"kind": "certificate", "form": form, **fields}))
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


def test_an_elimination_that_would_take_too_long_is_refused() -> None:
    n = 30
    wide = [[(1e300 if i % 2 else 1e-300) if i == j else 0.0 for j in range(n)] for i in range(n)]
    found = _check("positive_definite", matrix=wide)
    assert found["verdict"] == "invalid"
    assert "too many orders of magnitude" in found["reasons"][0]


def test_a_certificate_backs_points_never_a_range() -> None:
    assert fits("certificate", "certified_numeric_bound", "certified_bound") is None
    assert fits("certificate", "code_test", "none") is None
    assert fits("certificate", "experimental_validation", "experimental") is not None
    assert scope_misfit("certificate", {"n": {"points": [5]}}) is None
    assert "not over the range" in str(scope_misfit("certificate", {"n": {"interval": [1, 9]}}))
    assert scope_misfit("enclosure", {"n": {"interval": [1, 9]}}) is None
