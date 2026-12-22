"""The ``adjoint``, ``taylor`` and ``goal`` studies (ADR-0026) on functions with known answers."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any

import pytest

from ykn.evidence.order import check_study, encode, fits


def _check(kind: str, **fields: Any) -> dict[str, Any]:
    return check_study(encode({"kind": kind, **fields}))


# --- adjoint --------------------------------------------------------------------------------------


def _apply(matrix: list[list[float]], x: list[float]) -> list[float]:
    return [math.fsum(a * b for a, b in zip(row, x, strict=True)) for row in matrix]


def _cases(
    forward: list[list[float]], backward: list[list[float]], count: int = 3
) -> list[dict[str, Any]]:
    rng = random.Random(20261222)
    out = []
    for _ in range(count):
        u = [rng.gauss(0, 1) for _ in forward[0]]
        v = [rng.gauss(0, 1) for _ in forward]
        out.append({"u": u, "forward": _apply(forward, u), "v": v, "adjoint": _apply(backward, v)})
    return out


def test_a_transposed_matrix_is_an_adjoint_and_a_wrong_entry_is_not() -> None:
    rng = random.Random(3)
    a = [[rng.uniform(-1, 1) for _ in range(6)] for _ in range(4)]
    at = [list(column) for column in zip(*a, strict=True)]
    found = _check("adjoint", cases=_cases(a, at), tolerance=1e-13)
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    at[2][1] += 1e-6  # one entry of 24, by a part in a million
    found = _check("adjoint", cases=_cases(a, at), tolerance=1e-13)
    assert found["verdict"] == "not_verified"
    assert "3 of 3 cases" in found["reasons"][0]
    assert 1e-9 < found["values"]["max_mismatch"] < 1e-5


def test_the_products_are_formed_by_the_audit_without_rounding() -> None:
    # v.(L u) = 1e16 + 1 - 1e16 = 1 exactly; a plain sum of doubles gives 0
    case = {"u": [1.0], "forward": [1e16, 1.0, -1e16], "v": [1.0, 1.0, 1.0], "adjoint": [1.0]}
    assert (1e16 + 1.0) - 1e16 == 0.0
    found = _check("adjoint", cases=[case], tolerance=1e-30)
    assert (found["verdict"], found["values"]["max_mismatch"]) == ("verified", 0.0)


def test_the_mismatch_is_relative_to_the_larger_product_of_norms() -> None:
    # v.(L u) = 12 and (L^T v).u = 10; |v| |L u| = 12 and |L^T v| |u| = 2 sqrt(10025)
    case = {"u": [2.0, 0.0], "forward": [4.0], "v": [3.0], "adjoint": [5.0, 100.0]}
    found = _check("adjoint", cases=[case], tolerance=1e-3)
    assert found["verdict"] == "not_verified"
    assert found["values"]["max_mismatch"] == pytest.approx(2 / (2 * math.sqrt(10025)), rel=1e-14)
    # a difference of exactly the tolerance is within it
    case = {"u": [1.0], "forward": [1.0], "v": [1.0], "adjoint": [0.5]}
    assert _check("adjoint", cases=[case], tolerance=0.5)["verdict"] == "verified"
    assert _check("adjoint", cases=[case], tolerance=0)["verdict"] == "invalid"


@pytest.mark.parametrize(
    ("case", "words"),
    [
        ({"u": [1.0], "forward": [0.0], "v": [1.0], "adjoint": [0.0]}, "shows nothing"),
        ({"u": [1.0], "forward": [1.0], "v": [1.0], "adjoint": [1.0, 2.0]}, "same length"),
        ({"u": [1.0], "forward": [1.0], "v": [1.0]}, "adjoint"),
        ({"u": [], "forward": [1.0], "v": [1.0], "adjoint": []}, "list of 1"),
    ],
)
def test_a_case_that_shows_nothing_is_invalid(case: dict[str, Any], words: str) -> None:
    found = _check("adjoint", cases=[case], tolerance=1e-12)
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


# --- Taylor remainders ----------------------------------------------------------------------------


def _taylor(**fields: Any) -> dict[str, Any]:
    """J(x) = exp(x) at x = 0.3 along h = 2, so dJ.h = 2 e^0.3 and h.H.h = 4 e^0.3."""
    epsilons = fields.pop("epsilons", [0.01 / 2**i for i in range(4)])
    study: dict[str, Any] = {
        "value": math.exp(0.3),
        "derivative": 2 * math.exp(0.3),
        "steps": [{"epsilon": e, "value": math.exp(0.3 + 2 * e)} for e in epsilons],
        "tolerance": 0.05,
        "max_derivative_error": 1e-4,
    }
    study.update(fields)
    return _check("taylor", **study)


def test_the_remainder_of_a_right_derivative_falls_at_second_order() -> None:
    found = _taylor()
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    assert found["values"]["order"] == 2
    assert found["values"]["rates"][-1] == pytest.approx(2.0, abs=0.01)
    # with the second derivative the remainder starts at the cubic term
    cubic = _taylor(second_derivative=4 * math.exp(0.3))
    assert (cubic["verdict"], cubic["values"]["order"]) == ("verified", 3)
    assert cubic["values"]["rates"][-1] == pytest.approx(3.0, abs=0.01)
    wrong = _taylor(second_derivative=4.4 * math.exp(0.3))
    assert wrong["verdict"] == "not_verified"
    assert "not both within 0.05 of 3" in wrong["reasons"][0]


def test_a_derivative_off_by_a_tenth_of_a_percent_passes_the_rate_and_not_the_audit() -> None:
    slightly = 2 * math.exp(0.3) * 1.001
    epsilons = [0.4 / 2**i for i in range(4)]
    found = _taylor(derivative=slightly, epsilons=epsilons, tolerance=0.2, max_derivative_error=1.0)
    assert found["verdict"] == "verified"  # the rate alone does not see it
    found = _taylor(derivative=slightly, max_derivative_error=1e-4)
    assert found["verdict"] == "not_verified"
    assert found["values"]["derivative_error"] == pytest.approx(0.001, rel=0.01)
    # a plainly wrong derivative leaves a first-order remainder
    found = _taylor(derivative=-2 * math.exp(0.3))
    assert "falls at the rates 1.0" in found["reasons"][0]


def test_the_error_of_the_derivative_solves_the_two_smallest_steps() -> None:
    steps = [(0.03, 1.2), (0.01, 1.05), (0.004, 1.02)]
    value, derivative = 1.0, 4.0
    found = _check(
        "taylor",
        value=value,
        derivative=derivative,
        tolerance=0.9,
        max_derivative_error=1e9,
        steps=[{"epsilon": e, "value": v} for e, v in steps],
    )
    # r = d e + c e^2 at both, by Cramer's rule over fractions
    (e1, v1), (e2, v2) = steps[1:]
    r1 = Fraction(v1) - Fraction(value) - Fraction(e1) * Fraction(derivative)
    r2 = Fraction(v2) - Fraction(value) - Fraction(e2) * Fraction(derivative)
    x1, x2 = Fraction(e1), Fraction(e2)
    d = (r1 * x2**2 - r2 * x1**2) / (x1 * x2**2 - x2 * x1**2)
    assert found["values"]["derivative_error"] == pytest.approx(float(abs(d / 4)), rel=1e-12)


def test_both_of_the_two_smallest_steps_must_show_the_order() -> None:
    wrong = 2.2 * math.exp(0.3)
    for epsilons in ([0.01, 0.005, 0.0025], [0.08, 0.04, 0.02, 0.01, 0.005]):
        found = _taylor(epsilons=epsilons, derivative=wrong, max_derivative_error=10)
        before, last = found["values"]["rates"][-2:]
        assert before != last
        said = f"falls at the rates {before:.4g}, {last:.4g}, not both within 0.05 of 2"
        assert found["reasons"] == ["the remainder " + said]
    # far from the asymptotic range the rate may be off: only the two smallest steps count
    found = _taylor(epsilons=[2.0, 0.5, 0.004, 0.002, 0.001], max_derivative_error=0.01)
    assert abs(found["values"]["rates"][0] - 2) > 0.05
    assert found["verdict"] == "verified"


def test_the_rounding_is_that_of_the_larger_of_the_two_values() -> None:
    # at epsilon 1 the moved value is 5e-10 and the base 1e6, whose last place is 1.2e-10
    steps = [(2.0, 1e6 - 2e6 + 1.0), (1.0, 5e-10), (0.5, 1e6 - 5e5 + 0.25)]
    found = _check(
        "taylor",
        value=1e6,
        derivative=-1e6,
        tolerance=0.1,
        max_derivative_error=1.0,
        steps=[{"epsilon": e, "value": v} for e, v in steps],
    )
    assert found["verdict"] == "not_verified"
    assert "the remainder at epsilon 1 is no larger than the rounding of J" in found["reasons"][0]


def test_a_remainder_lost_in_rounding_shows_no_order() -> None:
    linear = _check(
        "taylor",
        value=1.0,
        derivative=3.0,
        tolerance=0.1,
        max_derivative_error=1e-3,
        steps=[{"epsilon": e, "value": 1.0 + 3.0 * e} for e in (0.1, 0.05, 0.025)],
    )
    assert linear["verdict"] == "not_verified"
    assert "rounding of J" in linear["reasons"][0]
    tiny = _taylor(epsilons=[1e-8, 1e-9, 1e-10])
    assert "rounding of J" in tiny["reasons"][0]


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"derivative": 0.0}, "not zero"),
        ({"tolerance": 1.0}, "below 1"),
        ({"steps": [{"epsilon": 0.1, "value": 1.0}] * 3}, "factor of 1.1"),
        ({"steps": [{"epsilon": 0.1, "value": 1.0}]}, "steps"),
        ({"max_derivative_error": 0}, "positive"),
        ({"tolerance": 0}, "positive"),
        ({"epsilons": [0.1, 0.05, -0.02]}, "positive"),
    ],
)
def test_a_taylor_study_that_cannot_be_judged(fields: dict[str, Any], words: str) -> None:
    found = _taylor(**fields)
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


# --- a goal quantity ------------------------------------------------------------------------------


def _trapezoid(n: int) -> float:
    h = 1.0 / n
    return h * math.fsum(math.exp(i * h) * (0.5 if i in (0, n) else 1.0) for i in range(n + 1))


def _goal(change: Any = lambda n, e: e, **fields: Any) -> dict[str, Any]:
    """The integral of e^x on [0, 1] by the trapezoidal rule.

    Its error is ``-h^2/12 (f'(1) - f'(0)) + O(h^4)``: a computable estimate of known quality.
    """
    levels = []
    for n in (4, 8, 16, 32):
        estimate = -(math.e - 1.0) / (12 * n * n)
        levels.append({"h": 1.0 / n, "value": _trapezoid(n), "estimate": change(n, estimate)})
    study: dict[str, Any] = {
        "levels": levels,
        "tolerance": 0.05,
        "order_tolerance": 0.05,
        "error_bound": 1e-3,
    }
    study.update(fields)
    return _check("goal", **study)


def test_a_good_estimate_bounds_the_error_without_the_exact_value() -> None:
    found = _goal()
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    values = found["values"]
    exact = math.e - 1.0
    assert abs(_trapezoid(32) - exact) / exact <= values["relative_error"]
    assert values["relative_error"] < 1.2 * abs(_trapezoid(32) - exact) / exact
    assert abs(values["reference"] - exact) < 1e-8
    assert values["value_order"] == pytest.approx(2.0, abs=0.01)
    assert values["estimate_order"] == pytest.approx(2.0, abs=0.01)
    assert _goal(error_bound=1e-5)["verdict"] == "not_verified"


def test_the_estimate_is_compared_on_every_coarser_grid() -> None:
    levels = [(0.4, 1.0, 0.9), (0.2, 1.6, 0.2), (0.1, 1.75, 0.05)]
    found = _goal(
        levels=[{"h": h, "value": v, "estimate": e} for h, v, e in levels],
        tolerance=0.05,
        error_bound=1.0,
        order_tolerance=1.0,
    )
    # the corrected finest value is 1.8: the changes to it are 0.8 and 0.2
    assert found["values"]["effectivity"] == pytest.approx([0.8 / 0.9, 1.0], rel=1e-12)
    assert found["values"]["relative_error"] == pytest.approx(1.05 * 0.05 / 1.8, rel=1e-12)
    assert "on 1 of 2 coarser grids" in found["reasons"][0]
    assert "(worst ratio 0.8889)" in found["reasons"][0]
    # of two that are off, 0.4 and 1.3, the first is the worse one
    more = [(0.8, 1.0, 2.0), (0.4, 1.41, 0.3), *levels[1:]]
    far = _goal(
        levels=[{"h": h, "value": v, "estimate": e} for h, v, e in more],
        tolerance=0.05,
        error_bound=1.0,
        order_tolerance=1.0,
    )
    assert "on 2 of 3 coarser grids" in far["reasons"][0]
    assert "(worst ratio 0.4)" in far["reasons"][0]
    wide = _goal(
        levels=[{"h": h, "value": v, "estimate": e} for h, v, e in levels],
        tolerance=0.5,
        error_bound=1.0,
        order_tolerance=1.0,
    )
    assert wide["verdict"] == "verified"


def test_an_estimate_of_the_wrong_size_or_sign_is_refused() -> None:
    small = _goal(lambda n, e: 0.8 * e)
    assert small["verdict"] == "not_verified"
    assert "within 0.05 of the change" in small["reasons"][0]
    assert _goal(lambda n, e: -e)["verdict"] == "not_verified"


def test_an_estimate_with_a_constant_part_passes_the_ratio_and_fails_the_order() -> None:
    offset = 2e-5  # a seventh of the estimate on the finest grid
    assert abs(offset / ((math.e - 1.0) / (12 * 32 * 32))) == pytest.approx(0.143, abs=0.001)
    found = _goal(lambda n, e: e - offset)
    # every corrected value is shifted alike, so the ratios stay near one
    assert all(abs(i - 1.0) < 0.05 for i in found["values"]["effectivity"])
    assert found["verdict"] == "not_verified"
    assert "does not vanish with the mesh" in found["reasons"][0]


def test_values_that_do_not_converge_are_refused() -> None:
    levels = [
        {"h": 0.4, "value": 1.0, "estimate": 0.2},
        {"h": 0.2, "value": 1.3, "estimate": 0.1},
        {"h": 0.1, "value": 1.1, "estimate": 0.05},
    ]
    found = _goal(levels=levels, tolerance=0.9, error_bound=1.0)
    assert any("do not converge monotonically" in r for r in found["reasons"])
    # equal steps, growing steps, and no step at all between the two finest grids
    for values in ((1.0, 2.0, 3.0), (1.0, 2.0, 4.0), (1.0, 2.0, 2.0)):
        levels = [
            {"h": h, "value": v, "estimate": e}
            for h, v, e in zip((0.4, 0.2, 0.1), values, (0.4, 0.2, 0.1), strict=True)
        ]
        found = _goal(levels=levels, tolerance=0.9, error_bound=1.0)
        assert found["verdict"] == "not_verified"
        assert any("do not converge monotonically" in r for r in found["reasons"])
    for finest in (0.1, -0.05):  # no smaller than on the grid before, or of the other sign
        levels = [
            {"h": 0.4, "value": 1.0, "estimate": 0.2},
            {"h": 0.2, "value": 1.1, "estimate": 0.1},
            {"h": 0.1, "value": 1.13, "estimate": finest},
        ]
        found = _goal(levels=levels, tolerance=0.9, error_bound=1.0)
        assert any("does not fall" in r for r in found["reasons"])


def test_mesh_sizes_rounded_to_a_part_in_a_million_have_one_ratio() -> None:
    def study(coarsest: float) -> dict[str, Any]:
        rows = [(coarsest, 1.0, 0.2), (0.2, 1.1, 0.1), (0.1, 1.15, 0.05)]
        levels = [{"h": h, "value": v, "estimate": e} for h, v, e in rows]
        return _goal(levels=levels, tolerance=0.9, error_bound=1.0, order_tolerance=1.0)

    assert study(0.4 * (1 + 5e-7))["values"]["value_order"] == study(0.4)["values"]["value_order"]
    apart = study(0.4 * (1 + 2e-6))["values"]["value_order"]
    assert apart != study(0.4)["values"]["value_order"]
    assert apart == pytest.approx(1.0, abs=1e-5)


def test_the_values_may_converge_on_meshes_with_two_ratios() -> None:
    # J = 2 + h^2 and an exact estimate -h^2, on h = 0.3, 0.2, 0.1 (ratios 1.5 and 2)
    levels = [{"h": h, "value": 2 + h * h, "estimate": -h * h} for h in (0.3, 0.2, 0.1)]
    found = _goal(levels=levels, error_bound=0.1)
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    assert found["values"]["value_order"] == pytest.approx(2.0, abs=1e-9)
    assert found["values"]["estimate_order"] == pytest.approx(2.0, abs=1e-12)
    # 0.05 and then 0.06 closer: smaller steps in the value, but the coarser step is smaller too
    rising = [
        {"h": h, "value": v, "estimate": -h} for h, v in ((0.22, 1.11), (0.2, 1.06), (0.1, 1.0))
    ]
    assert not any("monotonically" in r for r in _goal(levels=rising)["reasons"])


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"tolerance": 1.0}, "below 1"),
        ({"tolerance": 0}, "positive"),
        ({"order_tolerance": 0}, "positive"),
        ({"error_bound": 0}, "positive"),
        (
            {"levels": [{"h": h, "value": 1 + h, "estimate": -h} for h in (0.4, 0.2, -0.1)]},
            "positive",
        ),
        (
            {
                "levels": [
                    {"h": h, "value": 1 + h, "estimate": e}
                    for h, e in ((0.4, -0.4), (0.2, 0), (0.1, -0.1))
                ]
            },
            "estimate of zero",
        ),
        ({"levels": [{"h": 1, "value": 1, "estimate": 1}] * 2}, "levels"),
        ({"levels": [{"h": 1, "value": 1, "estimate": 1}] * 3}, "factor of 1.1"),
        (
            {"levels": [{"h": h, "value": 1 + h, "estimate": 0} for h in (0.4, 0.2, 0.1)]},
            "estimate of zero",
        ),
    ],
)
def test_a_goal_study_that_cannot_be_judged(fields: dict[str, Any], words: str) -> None:
    found = _goal(**fields)
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


def test_which_records_carry_them() -> None:
    assert fits("goal", "convergence_study", "none") is None
    assert fits("goal", "convergence_study", "manufactured_universe") is not None
    assert fits("goal", "code_test", "none") is not None
    assert fits("adjoint", "code_test", "none") is None
    assert fits("taylor", "independent_numerical_test", "exact_solution") is None
