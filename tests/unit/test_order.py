"""Order of accuracy, three-grid GCI and manufactured-universe coverage (``ykn.evidence.order``)."""

from __future__ import annotations

import math
import random

import pytest

from ykn.evidence.order import (
    area_metric,
    check_study,
    clopper_pearson,
    encode,
    fits,
    least_squares_order,
    observed_orders,
    three_grids,
)
from ykn.evidence.studybase import order_of_three


def _order(errors: list[tuple[float, float]], formal: float = 2.0, tol: float = 0.1) -> dict:
    levels = [{"h": h, "error": e} for h, e in errors]
    study = {"kind": "order", "formal_order": formal, "tolerance": tol, "levels": levels}
    return check_study(study)


def test_three_grids_reproduce_the_nparc_worked_example() -> None:
    # oracle: NASA Glenn NPARC tutorial "Examining Spatial (Grid) Convergence", worked
    # example with r = 2 (fine 0.97050, medium 0.96854, coarse 0.96178); its printed values
    found = three_grids(0.97050, 0.96854, 0.96178, 2.0)
    assert found["observed_order"] == pytest.approx(1.786170, abs=5e-7)
    assert found["extrapolated"] == pytest.approx(0.97130, abs=5e-6)
    assert 100 * found["gci_fine"] == pytest.approx(0.103083, abs=5e-7)
    assert 100 * found["gci_coarse"] == pytest.approx(0.356249, abs=5e-7)
    # the tutorial divides its rounded GCI values: 0.356249 / (2^1.786170 * 0.103083)
    rounded = 0.356249 / (2**1.786170 * 0.103083)
    assert rounded == pytest.approx(1.002019, abs=5e-7)
    assert found["asymptotic_ratio"] == pytest.approx(1.002019, abs=1e-5)


def test_observed_order_of_exact_power_laws() -> None:
    # hand derivation: e = C h^p gives ln(e1/e2) / ln(h1/h2) = p exactly
    for p in (1.0, 2.0, 4.0):
        levels = [(h, 3.0 * h**p) for h in (0.2, 0.1, 0.05)]
        assert observed_orders(levels) == pytest.approx([p, p], rel=1e-12)


def test_an_order_study_approaching_the_formal_order_is_verified() -> None:
    # e = h^2 + h^3: the order tends to 2 from above as h -> 0
    found = _order([(h, h**2 + h**3) for h in (0.1, 0.05, 0.025, 0.0125)])
    assert found["verdict"] == "verified"
    orders = found["values"]["observed_orders"]
    assert orders == sorted(orders, reverse=True)
    assert abs(orders[-1] - 2.0) < 0.1


def test_a_first_order_error_does_not_verify_a_second_order_claim() -> None:
    found = _order([(h, h) for h in (0.1, 0.05, 0.025)])
    assert found["verdict"] == "not_verified"
    assert "two finest observed orders 1, 1 are not both within 0.1" in found["reasons"][0]


def test_one_agreeing_order_is_not_enough() -> None:
    # found in review: errors 1, 0.999, 0.24975 give orders [0.0014, 2.0]; only the
    # finest was judged, so the third level added nothing
    found = _order([(0.4, 1.0), (0.2, 0.999), (0.1, 0.24975)])
    assert found["verdict"] == "not_verified"
    assert found["values"]["observed_orders"][-1] == pytest.approx(2.0, abs=1e-12)


def test_a_tolerance_that_admits_no_convergence_is_refused() -> None:
    # found in review: tolerance 1e9 verified anything
    found = _order([(h, h) for h in (0.1, 0.05, 0.025)], formal=2.0, tol=2.0)
    assert found["verdict"] == "invalid"
    assert "must be below the formal order" in found["reasons"][0]


def test_an_error_that_rises_is_not_verified_even_at_the_right_final_order() -> None:
    found = _order([(0.4, 1e-3), (0.2, 2e-3), (0.1, 5e-4), (0.05, 1.25e-4)])
    assert found["verdict"] == "not_verified"
    assert "does not fall at every refinement" in " ".join(found["reasons"])


@pytest.mark.parametrize(
    ("study", "fragment"),
    [
        ({"kind": "order", "formal_order": 2, "tolerance": 0.1, "levels": []}, "levels"),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "tolerance": 0.1,
                "levels": [{"h": 0.1, "error": 1.0}, {"h": 0.05, "error": 0.25}],
            },
            "levels must be a list of 3",
        ),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "levels": [{"h": h, "error": h * h} for h in (0.1, 0.05, 0.025)],
            },
            "tolerance",
        ),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "tolerance": 0.1,
                "levels": [{"h": h, "error": 0.0} for h in (0.1, 0.05, 0.025)],
            },
            "positive",
        ),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "tolerance": 0.1,
                "levels": [{"h": 0.1, "error": 1.0}] * 3,
            },
            "repeat",
        ),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "tolerance": 0.1,
                "levels": [{"h": h, "error": math.nan} for h in (0.1, 0.05, 0.025)],
            },
            "finite",
        ),
        ({"kind": "order", "formal_order": True, "tolerance": 0.1, "levels": []}, "number"),
        ({"kind": "unknown"}, "kind is one of"),
        ("order", "kind is one of"),
        ({"kind": ["order"]}, "kind is one of"),  # found in review: unhashable kind raised
        ({"kind": {}}, "kind is one of"),
        (
            {
                "kind": "order",
                "formal_order": "1_0",  # found in review: float() reads it as 10
                "tolerance": 0.1,
                "levels": [{"h": h, "error": h * h} for h in (0.1, 0.05, 0.025)],
            },
            "must be a number",
        ),
        (
            {
                "kind": "order",
                "formal_order": 2,
                "tolerance": 0.1,
                "levels": [{"h": h, "error": h * h} for h in (0.1, 0.095, 0.09)],
            },
            "below 1.1",
        ),
    ],
)
def test_a_study_that_cannot_be_judged_is_invalid_not_raised(study: object, fragment: str) -> None:
    found = check_study(study)
    assert found["verdict"] == "invalid"
    assert fragment in " ".join(found["reasons"])


def _grid(values: list[float], hs: tuple[float, ...] = (0.4, 0.2, 0.1), **overrides: float) -> dict:
    study = {
        "kind": "grid",
        "formal_order": 2.0,
        "tolerance": 0.1,
        "error_bound": 0.01,
        "levels": [{"h": h, "value": v} for h, v in zip(hs, values, strict=True)],
        **overrides,
    }
    return check_study(study)


def test_a_second_order_grid_study_is_verified_with_its_bound() -> None:
    # f(h) = 1 + 0.1 h^2 on h = 0.4, 0.2, 0.1: p = 2, Richardson gives 1 exactly
    found = _grid([1 + 0.1 * h * h for h in (0.4, 0.2, 0.1)])
    assert found["verdict"] == "verified"
    assert found["values"]["observed_order"] == pytest.approx(2.0, rel=1e-9)
    assert found["values"]["extrapolated"] == pytest.approx(1.0, rel=1e-12)
    # hand derivation (f1 = 1.001, f2 = 1.004, f3 = 1.016, r^p = 4):
    # GCI12 = 1.25 * 0.003 / 1.001 / 3, GCI23 = 1.25 * 0.012 / 1.004 / 3,
    # ratio = GCI23 / (4 GCI12) = 1.001 / 1.004 (the relative errors divide by f1 and f2)
    assert found["values"]["gci_fine"] == pytest.approx(1.25 * 0.003 / 1.001 / 3, rel=1e-9)
    assert found["values"]["asymptotic_ratio"] == pytest.approx(1.001 / 1.004, rel=1e-9)


# --- two different refinement ratios (ADR-0034) -----------------------------------------------


@pytest.mark.parametrize(
    ("cells", "values", "printed"),
    [
        # Table 1 of the ASME procedure (Celik et al. 2008): cells on the fine, medium and
        # coarse mesh of a plane, the quantity on each, and the printed p, extrapolated
        # value, approximate and extrapolated relative error and GCI in percent
        ((18000, 8000, 4500), (6.063, 5.972, 5.863), (1.53, 6.1685, 1.5, 1.7, 2.2)),
        ((18000, 4500, 980), (10.7880, 10.7250, 10.6050), (0.75, 10.8801, 0.6, 0.9, 1.1)),
    ],
)
def test_the_worked_examples_of_the_asme_procedure(
    cells: tuple[int, ...], values: tuple[float, ...], printed: tuple[float, ...]
) -> None:
    fine, medium, coarse = values
    ratios = math.sqrt(cells[0] / cells[1]), math.sqrt(cells[1] / cells[2])
    found = three_grids(fine, medium, coarse, *ratios)
    order, extrapolated, approximate, error, index = printed
    assert found["observed_order"] == pytest.approx(order, abs=0.01)
    assert found["extrapolated"] == pytest.approx(extrapolated, abs=5e-4)
    assert 100 * abs((fine - medium) / fine) == pytest.approx(approximate, abs=0.05)
    assert 100 * abs(1 - fine / found["extrapolated"]) == pytest.approx(error, abs=0.06)
    assert 100 * found["gci_fine"] == pytest.approx(index, abs=0.05)


def test_the_oscillating_example_of_the_procedure_gets_no_verdict() -> None:
    # third column of the same table; the procedure prints p = 1.51 for it, YKN refuses it
    values = [6.0909, 5.9624, 6.0042]
    found = _grid(values, tuple(1 / math.sqrt(n) for n in (980, 4500, 18000)))
    assert (found["verdict"], "oscillatory" in found["reasons"][0]) == ("invalid", True)


def test_two_ratios_give_back_the_order_the_values_were_made_with() -> None:
    # hand derivation: f = f0 + a h^p on any three meshes
    rng = random.Random(34)
    for _ in range(400):
        order, scale = rng.uniform(0.05, 9.0), rng.choice([-1, 1]) * rng.uniform(0.5, 2.0)
        first, second = (rng.uniform(1.1, 4.0) for _ in range(2))
        rise = first**order * (second**order - 1) / (first**order - 1)
        assert order_of_three(rise, first, second) == pytest.approx(order, rel=1e-9)
        h1 = 0.01
        fine, medium, coarse = (
            10 + scale * h**order for h in (h1, h1 * first, h1 * first * second)
        )
        if order < 3:  # above that the differences drown in the rounding of 10
            found = three_grids(fine, medium, coarse, first, second)
            assert found["observed_order"] == pytest.approx(order, rel=1e-5)
            assert found["extrapolated"] == pytest.approx(10, abs=1e-9)
            assert found["asymptotic_ratio"] == pytest.approx(abs(fine / medium), rel=1e-9)


def test_the_general_equation_agrees_with_the_closed_form_for_one_ratio() -> None:
    for growth in (1.001, 1.5, 4.0, 300.0):
        closed = math.log(growth) / math.log(2.0)
        assert order_of_three(growth, 2.0, 2.0) == closed
        almost = order_of_three(growth, 2.0, 2.0 * (1 + 1e-12))
        assert almost == pytest.approx(closed, rel=1e-6)


def test_a_growth_no_positive_order_gives_is_refused() -> None:
    # the limit for p -> 0 is ln r32 / ln r21
    limit = math.log(3.0) / math.log(1.5)
    assert order_of_three(limit * (1 + 1e-6), 1.5, 3.0) == pytest.approx(0.0, abs=1e-5)
    for growth in (limit, limit * (1 - 1e-6), 1.0, 0.0, -2.0, float("nan")):
        assert order_of_three(growth, 1.5, 3.0) is None
    assert order_of_three(1.0, 2.0, 2.0) is None
    assert order_of_three(float("inf"), 1.5, 3.0) == float("inf")


def test_a_grid_study_with_two_ratios_is_judged_like_one() -> None:
    hs = (0.3, 0.2, 0.1)
    found = _grid([1 + 0.1 * h * h for h in hs], hs)
    assert found["verdict"] == "verified"
    assert found["values"]["observed_order"] == pytest.approx(2.0, abs=1e-9)
    assert (found["values"]["ratio"], found["values"]["coarse_ratio"]) == pytest.approx((2.0, 1.5))
    # the closed form with either ratio alone would refuse these values
    rise = (hs[0] ** 2 - hs[1] ** 2) / (hs[1] ** 2 - hs[2] ** 2)
    assert math.log(rise) / math.log(2.0) == pytest.approx(0.737, abs=1e-3)


@pytest.mark.parametrize("values", [(1.2, 1.1, 1.0), (5.0, 4.9, 4.0), (0.97050, 0.96854, 0.96178)])
def test_the_asymptotic_ratio_is_f1_over_f2_and_is_not_judged(
    values: tuple[float, float, float],
) -> None:
    # found in review: with p from the same three grids, r^p = (f3 - f2) / (f2 - f1), so
    # GCI23 / (r^p GCI12) = |f1 / f2| identically; it says nothing about the asymptotic range
    fine, medium, coarse = values
    found = three_grids(fine, medium, coarse, 2.0)
    assert found["asymptotic_ratio"] == pytest.approx(abs(fine / medium), rel=1e-12)


def test_a_grid_study_reports_what_keeps_it_unverified() -> None:
    found = _grid([1 + 0.1 * h * h for h in (0.4, 0.2, 0.1)], error_bound=1e-4)
    assert found["verdict"] == "not_verified"
    assert "exceeds the bound" in found["reasons"][0]
    first = _grid([1 + 0.1 * h for h in (0.4, 0.2, 0.1)])
    assert "observed order 1 is not within" in first["reasons"][0]


@pytest.mark.parametrize(
    ("values", "hs", "fragment"),
    [
        ([1.0, 1.1, 1.05], (0.4, 0.2, 0.1), "oscillatory"),
        ([1.0, 1.0, 1.1], (0.4, 0.2, 0.1), "same value"),
        ([1.016, 1.004, 1.001], (0.1 * 1.05**2, 0.1 * 1.05, 0.1), "below 1.1"),
        # found in review: growing differences gave p < 0, a negative GCI and "verified"
        ([1.0, 1.1, 1.2069], (0.4, 0.2, 0.1), "does not converge"),
        # with two ratios the limit is ln r32 / ln r21 = 1/2: these differences shrink to
        # 0.45 of each other, less than two meshes at any positive order would give
        ([1.045, 1.0, 0.9], (0.4 * 2, 0.4, 0.1), "does not converge"),
    ],
)
def test_a_grid_study_outside_the_supported_procedure_is_invalid(
    values: list[float], hs: tuple[float, ...], fragment: str
) -> None:
    found = _grid(values, hs)
    assert found["verdict"] == "invalid"
    assert fragment in found["reasons"][0]


def test_clopper_pearson_matches_its_closed_forms() -> None:
    # hand derivation: with all n successes P(X >= n) = p^n, so the lower bound is
    # (alpha/2)^(1/n); with none, the upper bound is 1 - (alpha/2)^(1/n)
    for n in (1, 10, 200):
        assert clopper_pearson(n, n, 0.95) == pytest.approx((0.025 ** (1 / n), 1.0), abs=1e-12)
        assert clopper_pearson(0, n, 0.95) == pytest.approx((0.0, 1 - 0.025 ** (1 / n)), abs=1e-12)
    # found by the end-to-end test: the coefficient overflowed exp past about 1000 trials
    assert clopper_pearson(10_000, 10_000, 0.95)[0] == pytest.approx(0.025 ** (1e-4), abs=1e-9)
    low, high = clopper_pearson(1800, 2000, 0.95)
    assert low < 0.9 < high
    # symmetry: the interval of k is the mirror of the interval of n - k
    low, high = clopper_pearson(3, 10, 0.95)
    mirror_low, mirror_high = clopper_pearson(7, 10, 0.95)
    assert (low, high) == pytest.approx((1 - mirror_high, 1 - mirror_low), abs=1e-12)


def _universe(inside: int, total: int, **overrides: float) -> dict:
    trials = [{"lower": -1.0, "upper": 1.0, "truth": 0.0}] * inside
    trials += [{"lower": -1.0, "upper": 1.0, "truth": 2.0}] * (total - inside)
    study = {"kind": "coverage", "nominal": 0.9, "confidence": 0.95, "max_width": 0.1}
    return check_study({**study, **overrides, "trials": trials})


def test_a_uq_method_whose_intervals_cover_as_stated_is_verified() -> None:
    assert _universe(900, 1000)["verdict"] == "verified"


def test_a_uq_method_that_undercovers_is_not_verified() -> None:
    found = _universe(800, 1000)
    assert found["verdict"] == "not_verified"
    assert "below the nominal 0.9" in found["reasons"][0]


def test_a_few_trials_cannot_verify_coverage() -> None:
    found = _universe(9, 10)
    assert found["verdict"] == "not_verified"
    assert "too few trials" in " ".join(found["reasons"])


def test_numpy_floats_are_written_as_plain_decimals() -> None:
    # found in review: repr(np.float64(0.1)) is "np.float64(0.1)", which the audit could not
    # read back, so a passing test's record was refused
    numpy = pytest.importorskip("numpy")
    study = {
        "kind": "order",
        "formal_order": numpy.float64(2.0),
        "tolerance": numpy.float32(0.1),
        "levels": [{"h": numpy.float64(h), "error": numpy.float64(h * h)} for h in (0.4, 0.2, 0.1)],
    }
    encoded = encode(study)
    assert encoded["levels"][0] == {"h": "0.4", "error": repr(0.4 * 0.4)}
    assert check_study(encoded)["verdict"] == "verified"


def test_which_study_fits_which_record() -> None:
    assert fits("order", "convergence_study", "manufactured_solution") is None
    assert fits("order", "convergence_study", "none") is not None
    assert fits("grid", "convergence_study", "none") is None
    assert fits("coverage", "independent_numerical_test", "manufactured_universe") is None
    # found in review: synthetic data must not back experimental validation
    assert fits("coverage", "experimental_validation", "manufactured_universe") is not None
    assert fits("other", "convergence_study", "none") is not None


# --- least-squares GCI (Eça and Hoekstra 2006, section 2) ---------------------------------

HS = (0.4, 0.2, 0.1, 0.05)


def _lsq(values: list[float], hs: tuple[float, ...] = HS, **overrides: float) -> dict:
    study = {
        "kind": "lsq_grid",
        "formal_order": 2,
        "error_bound": 0.01,
        "levels": [{"h": h, "value": v} for h, v in zip(hs, values, strict=True)],
        **overrides,
    }
    return check_study(study)


def test_an_exact_second_order_series_gets_the_plain_gci() -> None:
    # hand derivation: phi = 1 + 0.1 h^2 is fitted exactly, so U_s = 0, phi_o = 1 and
    # delta_RE = 0.1 * 0.05^2; 0.95 <= p < 2.05 gives U = 1.25 delta_RE
    found = _lsq([1 + 0.1 * h * h for h in HS])
    assert found["verdict"] == "verified"
    values = found["values"]
    assert values["observed_order"] == pytest.approx(2.0, abs=1e-6)
    assert values["fit_deviation"] == pytest.approx(0.0, abs=1e-9)
    assert values["uncertainty"] == pytest.approx(1.25 * 0.1 * 0.05**2, rel=1e-6)


def test_a_low_order_takes_the_smaller_of_gci_and_data_range() -> None:
    # phi = 1 + h^0.5: p = 0.5 < 0.95, U = min(1.25 delta_RE + U_s, 1.25 Delta_M) with
    # delta_RE = 0.05^0.5 and Delta_M = 0.4^0.5 - 0.05^0.5
    found = _lsq([1 + math.sqrt(h) for h in HS], error_bound=1.0)
    values = found["values"]
    assert values["observed_order"] == pytest.approx(0.5, abs=1e-6)
    expected = min(1.25 * math.sqrt(0.05), 1.25 * (math.sqrt(0.4) - math.sqrt(0.05)))
    assert values["uncertainty"] == pytest.approx(expected, rel=1e-6)


def test_super_convergence_falls_back_to_the_formal_order_fit() -> None:
    # phi = 1 + h^3: p = 3 >= 2.05, U = max(1.25 delta*_RE + U_s, 1.25 Delta_M), delta*_RE
    # from the fit with p fixed at 2 (numpy's polynomial fit is the independent oracle)
    numpy = pytest.importorskip("numpy")
    values = [1 + h**3 for h in HS]
    found = _lsq(values, error_bound=1.0)["values"]
    assert found["observed_order"] == pytest.approx(3.0, abs=1e-6)
    _, origin = numpy.polyfit([h * h for h in HS], values, 1)
    fixed = abs(values[-1] - origin)
    spread = 0.4**3 - 0.05**3
    assert found["fixed_order_error"] == pytest.approx(fixed, rel=1e-9)
    assert found["uncertainty"] == pytest.approx(max(1.25 * fixed, 1.25 * spread), rel=1e-6)


def test_divergence_gets_three_times_the_data_range_and_no_verdict() -> None:
    # phi = 1 + 0.01 / h grows as h shrinks: p < 0, U = 3 Delta_M
    values = [1 + 0.01 / h for h in HS]
    found = _lsq(values, error_bound=10.0)
    assert found["verdict"] == "not_verified"
    assert found["values"]["condition"] == "not monotonic convergence"
    assert found["values"]["uncertainty"] == pytest.approx(3 * (max(values) - min(values)))


def test_the_least_squares_order_matches_a_brute_force_fit() -> None:
    # scattered data; the oracle scans p finely and solves each linear fit with numpy
    numpy = pytest.importorskip("numpy")
    hs = (0.8, 0.4, 0.2, 0.1, 0.05)
    noise = (4e-3, -3e-3, 2e-3, -1e-3, 5e-4)
    values = [1.0 + 0.3 * h**1.7 + e for h, e in zip(hs, noise, strict=True)]
    order, origin, squares = least_squares_order(list(zip(hs, values, strict=True)))

    def fitted(p: float) -> tuple[float, float]:
        design = numpy.column_stack([numpy.ones(len(hs)), numpy.array(hs) ** p])
        coef, *_ = numpy.linalg.lstsq(design, numpy.array(values), rcond=None)
        return float(numpy.sum((design @ coef - values) ** 2)), float(coef[0])

    grid = numpy.linspace(0.05, 6.0, 59_501)
    best = float(min(grid, key=lambda p: fitted(float(p))[0]))
    assert order == pytest.approx(best, abs=1e-3)
    assert squares <= fitted(best)[0] * (1 + 1e-9)
    assert origin == pytest.approx(fitted(order)[1], rel=1e-9)
    # eq. 4: U_s = sqrt(S^2 / (n_g - 3)) with n_g = 5 grids
    found = _lsq(values, hs, error_bound=1.0)["values"]
    assert found["fit_deviation"] == pytest.approx(math.sqrt(fitted(best)[0] / 2), rel=1e-4)


@pytest.mark.parametrize(
    ("values", "hs", "overrides", "fragment"),
    [
        ([1.016, 1.004, 1.001], (0.4, 0.2, 0.1), {}, "list of 4"),
        ([1.0, 1.0, 1.0, 1.0], HS, {}, "same value"),
        ([1 + h**3 for h in HS], HS, {"formal_order": 3}, "second-order"),
    ],
)
def test_a_least_squares_study_outside_the_procedure_is_invalid(
    values: list[float], hs: tuple[float, ...], overrides: dict, fragment: str
) -> None:
    found = _lsq(values, hs, **overrides)
    assert found["verdict"] == "invalid"
    assert fragment in found["reasons"][0]


# --- validation against measurements -------------------------------------------------------


def _validation(**overrides: float) -> dict:
    study = {
        "kind": "validation",
        "simulation": 10.2,
        "measured": 10.0,
        "u_num": 0.05,
        "u_input": 0.1,
        "u_measured": 0.1,
        "required": 0.6,
        # the three errors are independent by construction (ADR-0021 needs it stated)
        "independence": "declared",
        # Chebyshev: at most 1/k^2 lies beyond k standard deviations, so k = 2 (ADR-0038)
        "confidence": 0.75,
        "error_distribution": "any",
        **overrides,
    }
    return check_study(study)


def test_the_vv20_comparison_error_and_validation_uncertainty() -> None:
    # hand derivation: E = 10.2 - 10.0 = 0.2, u_val = sqrt(0.05^2 + 0.1^2 + 0.1^2) = 0.15,
    # U = 2 x 0.15 = 0.3
    found = _validation()
    assert found["verdict"] == "verified"
    values = found["values"]
    assert values["comparison_error"] == pytest.approx(0.2)
    assert values["validation_uncertainty"] == pytest.approx(0.15)
    assert values["coverage_factor"] == 2.0
    assert values["expanded_uncertainty"] == pytest.approx(0.3)
    assert values["model_error_interval"] == pytest.approx([-0.1, 0.5])
    assert values["model_error_distinguishable"] is False
    apart = _validation(simulation=10.4, required=0.8)  # E = 0.4 is more than U = 0.3
    assert apart["verdict"] == "verified"
    assert apart["values"]["model_error_distinguishable"] is True


def test_a_model_error_that_may_exceed_the_requirement_is_not_verified() -> None:
    found = _validation(required=0.4)
    assert found["verdict"] == "not_verified"
    assert "may reach 0.5 (|E| 0.2 + 2 x u_val 0.15)" in found["reasons"][0]
    assert _validation(u_num=-0.1)["verdict"] == "invalid"


def test_the_area_metric_of_two_values_is_their_difference() -> None:
    # Ferson et al. (REC 2008, section 2): two scalar values give their difference
    assert area_metric([5.0], [3.0]) == pytest.approx(2.0)
    assert area_metric([770, 790, 820, 865], [770, 790, 820, 865]) == 0.0


def test_the_area_against_one_measurement_is_the_mean_distance() -> None:
    # hand derivation: with S_n a unit step at d, the area is the mean of |x_i - d|
    model = [0.0, 1.0, 4.0]
    assert area_metric(model, [0.5]) == pytest.approx((0.5 + 0.5 + 3.5) / 3)
    found = check_study(
        {"kind": "area", "predictions": model, "measurements": [0.5], "max_area": 1.0}
    )
    assert found["verdict"] == "not_verified"
    assert "exceeds max_area" in found["reasons"][0]


def test_validation_studies_back_only_measured_records() -> None:
    assert fits("validation", "experimental_validation", "experimental") is None
    assert fits("area", "experimental_validation", "experimental") is None
    assert fits("validation", "experimental_validation", "manufactured_universe") is not None
    assert fits("area", "code_test", "experimental") is not None
    assert fits("lsq_grid", "convergence_study", "none") is None


@pytest.mark.parametrize(
    ("hs", "sign"),
    [
        ((16.0, 8.0, 4.0, 2.0, 1.0), 1.0),
        ((4.0, 3.0, 2.0, 1.5, 1.0), 1.0),
        ((16.0, 8.0, 4.0, 2.0, 1.0), -1.0),
    ],
)
def test_a_logarithmic_divergence_is_never_convergence(hs: tuple[float, ...], sign: float) -> None:
    # found in review: phi = 5 + 0.1 ln h has its least-squares minimum at p -> 0, and which
    # side of zero the search ended on was decided by rounding ("verified" on some grids)
    found = _lsq([5 + sign * 0.1 * math.log(h) for h in hs], hs, error_bound=0.5)
    assert found["verdict"] == "not_verified"
    assert found["values"]["condition"] == "not monotonic convergence"


def test_the_reported_order_stays_within_the_search_span() -> None:
    # found in review: exact data with p = 12 reported 8.005
    found = _lsq([1 + h**12 for h in (1.6, 0.8, 0.4, 0.2)], (1.6, 0.8, 0.4, 0.2), error_bound=10.0)
    assert found["values"]["observed_order"] == 8.0


def test_tiny_uncertainties_do_not_underflow_to_zero() -> None:
    # found in review: sqrt(sum(u^2)) gave u_val = 0 for u = 1e-200 and "verified"
    found = _validation(
        simulation=1.0,
        measured=1.0,
        u_num=1e-200,
        u_input=1e-200,
        u_measured=1e-200,
        required=1e-300,
    )
    assert found["verdict"] == "not_verified"
    assert found["values"]["validation_uncertainty"] == pytest.approx(math.sqrt(3) * 1e-200)
    zero = _validation(u_num=0.0, u_input=0.0, u_measured=0.0)
    assert zero["verdict"] == "invalid"
    assert "no stated uncertainty" in zero["reasons"][0]
