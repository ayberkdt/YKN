"""Order of accuracy, three-grid GCI and manufactured-universe coverage (``ykn.evidence.order``)."""

from __future__ import annotations

import math

import pytest

from ykn.evidence.order import (
    check_study,
    clopper_pearson,
    encode,
    fits,
    observed_orders,
    three_grids,
)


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
        ([1.016, 1.004, 1.001], (0.4, 0.2, 0.05), "not constant"),
        ([1.016, 1.004, 1.001], (0.1 * 1.05**2, 0.1 * 1.05, 0.1), "below 1.1"),
        # found in review: growing differences gave p < 0, a negative GCI and "verified"
        ([1.0, 1.1, 1.2069], (0.4, 0.2, 0.1), "does not converge"),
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
