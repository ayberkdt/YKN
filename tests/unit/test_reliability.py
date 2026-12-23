"""The studies of ADR-0020: each verdict against a hand derivation or an independent oracle.

Oracles: hand arithmetic, the sources' own statements, and NumPy and SciPy where installed
(``importorskip``): the chi-square and binomial quantiles, the linear algebra of the
normalised error and of the probabilistic Richardson extrapolation.
"""

from __future__ import annotations

import itertools
import math
import random
from statistics import NormalDist
from typing import Any

import pytest

from ykn.evidence.order import check_study, encode, fits
from ykn.evidence.reliability import (
    chi_square_quantile,
    crps_ensemble,
    digits_lost,
    energy_score,
    gauss_richardson,
    runs_needed,
)

_CERT = "ab" * 32  # stands for the SHA-256 of a tool's output


def _check(kind: str, **fields: Any) -> dict[str, Any]:
    return check_study(encode({"kind": kind, **fields}))


# --- metamorphic relations and invariants ---------------------------------------------------


def test_a_metamorphic_relation_holds_within_its_tolerance() -> None:
    cases = [{"expected": 1.0, "observed": 1.0 + 1e-10}, {"expected": 2.0, "observed": 2.0}]
    found = _check("metamorphic", relation="rotation", cases=cases, tolerance=1e-9)
    assert found["verdict"] == "verified"
    assert found["values"]["max_deviation"] == pytest.approx(1e-10, rel=1e-6, abs=0)
    cases.append({"expected": 3.0, "observed": 3.0 + 1e-8})
    found = _check("metamorphic", relation="rotation", cases=cases, tolerance=1e-9)
    assert found["verdict"] == "not_verified"
    assert "fails in 1 of 3 cases" in found["reasons"][0]


def test_an_invariant_drift_is_measured_from_the_first_sample() -> None:
    # hand derivation: the largest |q_i - q_0| is 2e-12
    values = [1.0, 1.0 + 1e-12, 1.0 - 2e-12]
    found = _check("invariant", quantity="energy", values=values, tolerance=1e-11)
    assert found["verdict"] == "verified"
    assert found["values"]["max_drift"] == pytest.approx(2e-12, rel=1e-3, abs=0)
    assert _check("invariant", quantity="energy", values=values, tolerance=1e-12)["verdict"] == (
        "not_verified"
    )


# --- floating point ----------------------------------------------------------------------------


def test_precision_compares_a_double_at_its_exact_binary_value() -> None:
    # hand derivation: the double nearest 0.1 is 0.1000000000000000055511151231257827...,
    # relative error 5.551115123125783e-17; the float32 nearest is 0.100000001490116119...
    numpy = pytest.importorskip("numpy")
    results = [{"bits": 24, "value": float(numpy.float32(0.1))}, {"bits": 53, "value": 0.1}]
    found = _check(
        "precision", reference="0.1", results=results, production_bits=53, tolerance=1e-15
    )
    assert found["verdict"] == "verified"
    errors = found["values"]["relative_errors"]
    assert errors["53"] == pytest.approx(5.551115123125783e-17, rel=1e-12, abs=0)
    assert errors["24"] == pytest.approx(1.4901161193847656e-08, rel=1e-12, abs=0)
    # the float32 result at production fails the tolerance (ADR-0021: a sweep keeps both)
    worse = _check(
        "precision", reference="0.1", results=results, production_bits=24, tolerance=1e-15
    )
    assert worse["verdict"] == "not_verified"


def test_a_long_result_is_read_as_the_decimal_it_states() -> None:
    reference = "3.14159265358979323846264338327950288"
    # a 53-bit row makes it a sweep (ADR-0021); only production and the highest are judged
    results = [
        {"bits": 53, "value": "3.141592653589793"},
        {"bits": 113, "value": "3.141592653589793238462643383279503"},
    ]
    found = _check(
        "precision", reference=reference, results=results, production_bits=113, tolerance=1e-30
    )
    assert found["verdict"] == "verified"
    assert found["values"]["relative_errors"]["113"] < 1e-33


def test_mca_counts_significant_digits_as_parker_does() -> None:
    # Verificarlo eq. 3: s = -log10(sigma / |mu|); mean 1 and sample deviation 0.001 give 3
    samples = [1.0, 1.001, 0.999]
    found = _check("mca", samples=samples, required_digits=2)
    assert found["values"]["significant_digits"] == pytest.approx(3.0)
    # three samples estimate it, and nothing says how sure that is (ADR-0039)
    assert found["verdict"] == "conditional"
    assert "estimated from 3 samples" in found["reasons"][0]
    assert _check("mca", samples=samples, required_digits=4)["verdict"] == "not_verified"
    assert _check("mca", samples=[1.0, -1.0], required_digits=1)["verdict"] == "invalid"


NORMAL = {"probability": 0.95, "confidence": 0.95, "distribution": "normal"}


def test_identical_samples_have_no_digits_to_count() -> None:
    # the random rounding may have been off (found in review)
    found = _check("mca", samples=[2.0, 2.0], required_digits=15)
    assert found["verdict"] == "not_verified"
    assert "identical" in found["reasons"][0]
    # the mean of seven equal numbers can lie one rounding beside them: 15.9 digits before
    value = 7.911507892829835
    assert math.fsum([value] * 7) / 7 != value
    for stated in ({}, NORMAL, {**NORMAL, "distribution": "any", "reference": value}):
        found = _check("mca", samples=[value] * 7, required_digits=3, **stated)
        assert found["verdict"] == "not_verified"
        assert "identical" in found["reasons"][-1]
        assert found["values"]["significant_digits"] is None


#: Sohier et al., arXiv:1807.09655, appendix A, Table 4: the shift in bits, rounded up.
SOHIER_COLUMNS = [
    *[(0.66, 0.66), (0.66, 0.75), (0.75, 0.66), (0.75, 0.75), (0.75, 0.9), (0.9, 0.75)],
    *[(0.9, 0.9), (0.9, 0.95), (0.95, 0.9), (0.95, 0.95), (0.95, 0.99), (0.99, 0.95)],
    *[(0.99, 0.99), (0.99, 0.995), (0.995, 0.99), (0.995, 0.995), (0.995, 0.999)],
    *[(0.999, 0.995), (0.999, 0.999)],
]
SOHIER_SHIFTS = {
    3: "1.145 1.385 1.415 1.655 2.345 2.171 2.861 3.370 3.114 3.623 4.791 4.017 5.186 5.687 "
    "5.310 5.811 6.972 6.040 7.202",
    5: "0.650 0.790 0.919 1.060 1.449 1.576 1.965 2.241 2.218 2.494 3.108 2.888 3.502 3.759 "
    "3.626 3.883 4.473 4.112 4.703",
    10: "0.350 0.432 0.620 0.701 0.921 1.217 1.437 1.587 1.690 1.840 2.159 2.234 2.553 2.682 "
    "2.677 2.806 3.095 3.036 3.324",
    25: "0.164 0.210 0.434 0.479 0.599 0.995 1.115 1.195 1.368 1.448 1.611 1.842 2.005 2.070 "
    "2.129 2.194 2.333 2.423 2.562",
}


@pytest.mark.parametrize("samples", SOHIER_SHIFTS)
def test_the_digits_lost_to_few_samples_are_those_of_the_source(samples: int) -> None:
    for (probability, confidence), printed in zip(
        SOHIER_COLUMNS, SOHIER_SHIFTS[samples].split(), strict=True
    ):
        bits = digits_lost(probability, confidence, samples) / math.log10(2)
        assert 0.0 <= float(printed) - bits < 0.001, (probability, confidence)


def test_the_runs_needed_without_a_distribution_are_those_of_the_source() -> None:
    # the same source, Table 3
    probabilities = (0.66, 0.75, 0.8, 0.85, 0.9, 0.95, 0.99, 0.995, 0.999)
    for confidence, printed in (
        (0.66, (3, 4, 5, 7, 11, 22, 108, 216, 1079)),
        (0.95, (8, 11, 14, 19, 29, 59, 299, 598, 2995)),
        (0.999, (17, 25, 31, 43, 66, 135, 688, 1379, 6905)),
    ):
        assert tuple(runs_needed(p, confidence) for p in probabilities) == printed


def test_the_bound_on_the_digits_holds_as_often_as_it_says() -> None:
    # normal runs with a relative deviation of 1e-6: three samples, the number CADNA takes
    rng = random.Random(39)
    trials = 4000
    reach = NormalDist().inv_cdf(0.975)  # 95 % of all runs lie within this many deviations
    true = -math.log10(1e-6 * reach)
    held = guessed = 0
    for _ in range(trials):
        samples = [rng.gauss(1.0, 1e-6) for _ in range(3)]
        values = _check("mca", samples=samples, required_digits=1, **NORMAL)["values"]
        held += values["significant_digits"] <= true
        guessed += values["estimated_digits"] <= 6.0  # -log10(sigma / |mu|) itself
    assert held / trials > 0.95
    assert guessed / trials < 0.45  # the estimate alone promised too much six times in ten


def test_digits_without_a_distribution_need_enough_runs_and_a_reference() -> None:
    # one run in twenty-five goes far astray: no normal law, and few samples do not see it
    rng = random.Random(40)

    def run() -> float:
        return 1.0 + rng.gauss(0.0, 1e-3 if rng.random() < 0.04 else 1e-9)

    stated = {**NORMAL, "distribution": "any", "reference": 1.0}
    trials, held = 400, 0
    ordered = sorted(abs(run() - 1.0) for _ in range(200_000))
    true = -math.log10(ordered[int(0.95 * len(ordered))])
    for _ in range(trials):
        found = _check("mca", samples=[run() for _ in range(59)], required_digits=1, **stated)
        assert found["verdict"] == "verified"
        held += found["values"]["significant_digits"] <= true
    assert held / trials > 0.93
    few = _check("mca", samples=[run() for _ in range(58)], required_digits=1, **stated)
    assert few["verdict"] == "not_verified"
    assert few["values"]["samples_needed"] == 59
    assert "58 samples are too few" in few["reasons"][0]


def test_mca_digits_are_judged_by_their_bound() -> None:
    samples = [1.0, 1.001, 0.999]
    found = _check("mca", samples=samples, required_digits=1.9, **NORMAL)
    assert found["verdict"] == "verified"
    values = found["values"]
    assert values["estimated_digits"] == pytest.approx(3.0)
    # Table 4 of the source: 3.623 bits are lost with three samples
    assert values["significant_digits"] == pytest.approx(3.0 - 3.623 * math.log10(2), abs=5e-4)
    assert (values["probability"], values["confidence"]) == (0.95, 0.95)
    assert _check("mca", samples=samples, required_digits=2, **NORMAL)["verdict"] == "not_verified"
    any_law = {**NORMAL, "probability": 0.5, "confidence": 0.75, "distribution": "any"}
    close = _check("mca", samples=[1.02, 0.99], required_digits=1.69, reference=1.0, **any_law)
    assert close["verdict"] == "verified"  # 2 % off at most: 1.699 digits, and 2 runs are enough
    assert close["values"]["significant_digits"] == pytest.approx(-math.log10(0.02))
    far = _check("mca", samples=[1.02, 0.99], required_digits=1.7, reference=1.0, **any_law)
    assert far["verdict"] == "not_verified"
    # digits are relative: neither the scale nor the sign of the result changes them
    scaled = _check("mca", samples=[-250 * s for s in samples], required_digits=1.9, **NORMAL)
    assert scaled["values"]["significant_digits"] == pytest.approx(values["significant_digits"])
    exact = _check("mca", samples=[-101.0, -99.0], required_digits=2, reference=-100.0, **any_law)
    assert (exact["verdict"], exact["values"]["significant_digits"]) == ("verified", 2.0)


@pytest.mark.parametrize(
    ("fields", "why"),
    [
        ({"confidence": 0.95}, "together"),
        ({"probability": 0.9, "confidence": 0.95}, "together"),
        ({**NORMAL, "distribution": "uniform"}, "'normal' or 'any'"),
        ({**NORMAL, "distribution": "any"}, "a reference goes with"),
        ({**NORMAL, "reference": 1.0}, "a reference goes with"),
        ({**NORMAL, "distribution": "any", "reference": 0.0}, "reference is zero"),
        ({**NORMAL, "probability": 0.4}, "probability must lie between 0.5"),
        ({**NORMAL, "confidence": 1.0}, "confidence must lie between 0.5"),
        ({"required_digits": 0}, "required_digits must be positive"),
    ],
)
def test_an_mca_statement_that_cannot_be_read_is_invalid(fields: dict, why: str) -> None:
    study = {"samples": [1.0, 1.001, 0.999], "required_digits": 1, **fields}
    found = _check("mca", **study)
    assert found["verdict"] == "invalid"
    assert why in found["reasons"][0]


# --- probabilistic forecasts --------------------------------------------------------------------


def test_the_crps_of_small_ensembles_by_hand() -> None:
    # one member: |x - y|; members 0 and 2 against 1: E|X - y| = 1, E|X - X'| = 1, CRPS 0.5
    assert crps_ensemble([0.0], 1.0) == pytest.approx(1.0)
    assert crps_ensemble([0.0, 2.0], 1.0) == pytest.approx(0.5)


def test_the_sorted_crps_equals_the_pairwise_form() -> None:
    # Jordan et al. give eq. 3 as algebraically equal to eq. 2; eq. 2 is the oracle here
    rng = random.Random(7)
    for _ in range(50):
        members = [rng.gauss(0.0, 1.0) for _ in range(rng.randint(1, 30))]
        y, m = rng.gauss(0.0, 1.5), len(members)
        pairwise = sum(abs(x - y) for x in members) / m - sum(
            abs(a - b) for a, b in itertools.product(members, repeat=2)
        ) / (2 * m * m)
        assert crps_ensemble(members, y) == pytest.approx(pairwise, abs=1e-12)
        assert energy_score([[x] for x in members], [y]) == pytest.approx(pairwise, abs=1e-12)


def test_the_energy_score_by_hand() -> None:
    # members (0, 0) and (3, 4) against (0, 0): mean distance 2.5, pairs 0 + 5 + 5 + 0 = 10,
    # so ES = 2.5 - 10 / 8 = 1.25
    assert energy_score([[0.0, 0.0], [3.0, 4.0]], [0.0, 0.0]) == pytest.approx(1.25)
    cases = [{"members": [[0.0, 0.0], [3.0, 4.0]], "observed": [0.0, 0.0]}]
    assert _check("energy_score", cases=cases, max_score=1.0)["verdict"] == "not_verified"
    assert _check("energy_score", cases=cases, max_score=1.25)["verdict"] == "verified"


# --- state estimation consistency -------------------------------------------------------------


@pytest.mark.parametrize(
    ("probability", "freedom"), [(0.025, 3), (0.975, 3), (0.5, 1), (0.001, 200), (0.999, 2000)]
)
def test_chi_square_quantiles_match_scipy(probability: float, freedom: int) -> None:
    stats = pytest.importorskip("scipy.stats")
    expected = float(stats.chi2.ppf(probability, freedom))
    assert chi_square_quantile(probability, freedom) == pytest.approx(expected, rel=1e-10)


def test_nees_of_a_consistent_and_an_overconfident_filter() -> None:
    # hand derivation: e = (0.1, -0.2), P = 0.04 I gives e^T P^-1 e = 0.05 / 0.04 = 1.25;
    # 20 samples sum to 25, inside the 95 % chi-square(40) interval; P a hundred times
    # smaller gives 2500, far above it
    sample = {"error": [0.1, -0.2], "covariance": [[0.04, 0.0], [0.0, 0.04]]}
    found = _check("nees", statistic="nees", samples=[sample] * 20, confidence=0.95)
    # ADR-0021: twenty copies of one sample are not twenty independent draws; the sum
    # passes, the verdict is conditional (it was verified before)
    assert found["verdict"] == "conditional"
    assert "repeat another exactly" in found["reasons"][0]
    assert found["values"]["sum"] == pytest.approx(25.0)
    small = {"error": [0.1, -0.2], "covariance": [[0.0004, 0.0], [0.0, 0.0004]]}
    found = _check("nees", statistic="nees", samples=[small] * 20, confidence=0.95)
    assert found["verdict"] == "not_verified"
    assert "optimistic" in found["reasons"][0]


def test_nees_matches_a_numpy_solve_for_a_full_covariance() -> None:
    numpy = pytest.importorskip("numpy")
    stats = pytest.importorskip("scipy.stats")
    rng = numpy.random.default_rng(3)
    samples, total = [], 0.0
    for _ in range(30):
        a = rng.normal(size=(3, 3))
        covariance = a @ a.T + 0.5 * numpy.eye(3)
        error = rng.multivariate_normal(numpy.zeros(3), covariance)
        total += float(error @ numpy.linalg.solve(covariance, error))
        samples.append(
            {"error": error.tolist(), "covariance": covariance.tolist(), "run": len(samples)}
        )
    found = _check(
        "nees", statistic="nis", samples=samples, confidence=0.9, independence="independent_runs"
    )
    assert found["values"]["sum"] == pytest.approx(total, rel=1e-9)
    low, high = stats.chi2.ppf([0.05, 0.95], 90)
    assert found["values"]["interval"] == pytest.approx([low, high], rel=1e-9)
    assert found["verdict"] == ("verified" if low <= total <= high else "not_verified")


def test_a_covariance_that_is_not_positive_definite_is_invalid() -> None:
    sample = {"error": [1.0, 1.0], "covariance": [[1.0, 2.0], [2.0, 1.0]]}
    found = _check("nees", statistic="nees", samples=[sample], confidence=0.95)
    assert found["verdict"] == "invalid"
    assert "positive definite" in found["reasons"][0]


# --- calibration of uncertainty -----------------------------------------------------------------


def test_sbc_band_matches_the_binomial_quantiles_of_the_source() -> None:
    # Talts et al.: the band runs from the 0.005 to the 0.995 quantile of Binomial(N, 1/B)
    stats = pytest.importorskip("scipy.stats")
    ranks = [i % 100 for i in range(400)]
    found = _check("sbc", ranks=ranks, draws=99, bins=10, band=0.99, max_outside=0)
    assert found["verdict"] == "verified"
    low, high = stats.binom.ppf([0.005, 0.995], 400, 0.1)
    assert found["values"]["band"] == [int(low), int(high)]


def test_sbc_finds_an_overdispersed_posterior() -> None:
    # ranks piled at the ends: the posterior is too narrow
    ranks = [0] * 150 + [99] * 150 + list(range(100))
    found = _check("sbc", ranks=ranks, draws=99, bins=10, band=0.99, max_outside=1)
    assert found["verdict"] == "not_verified"
    assert found["values"]["outside"] >= 2
    assert _check("sbc", ranks=ranks, draws=99, bins=7, band=0.99, max_outside=1)["verdict"] == (
        "invalid"
    )


def _aci(gamma: float, alpha: float, adapt: bool) -> list[dict[str, float]]:
    # a stream whose spread grows; C_t(alpha_t) from the normal quantile, the full line for
    # alpha_t <= 0 and the empty set for alpha_t >= 1, as proposition 4.1 assumes
    from statistics import NormalDist

    rng = random.Random(11)
    level, steps = alpha, []
    for t in range(2000):
        observed = rng.gauss(0.0, 1.0 + t / 400.0)
        if level <= 0.0:
            lower, upper = -1e300, 1e300
        elif level >= 1.0:
            lower = upper = 1e300  # empty: no observation reaches it
        else:
            upper = NormalDist().inv_cdf(1.0 - level / 2.0)
            lower = -upper
        steps.append({"lower": lower, "upper": upper, "observed": observed})
        miss = not lower <= observed <= upper
        if adapt:
            level += gamma * (alpha - miss)
    return steps


def test_adaptive_conformal_meets_its_bound_and_a_frozen_level_does_not() -> None:
    # Gibbs and Candès, proposition 4.1: |miss rate - alpha| <= (max(a1, 1 - a1) + g) / (T g)
    adaptive = _check(
        "online_coverage",
        steps=_aci(0.05, 0.1, adapt=True),
        alpha=0.1,
        gamma=0.05,
        alpha_1=0.1,
        max_gap=0.02,
    )
    assert adaptive["verdict"] == "verified"
    assert adaptive["values"]["gap"] <= adaptive["values"]["aci_bound"]
    # hand derivation: (max(0.1, 0.9) + 0.05) / (2000 * 0.05) = 0.0095
    assert adaptive["values"]["aci_bound"] == pytest.approx(0.0095, rel=1e-12)
    frozen = _check(
        "online_coverage",
        steps=_aci(0.05, 0.1, adapt=False),
        alpha=0.1,
        gamma=0.05,
        alpha_1=0.1,
        max_gap=0.02,
    )
    assert frozen["verdict"] == "not_verified"
    assert "not implemented as stated" in frozen["reasons"][0]


# --- error estimates, enclosures, validation across conditions ---------------------------------


def test_effectivity_of_an_error_estimate() -> None:
    cases = [{"estimate": 1.02e-4, "error": 1e-4}, {"estimate": -0.97e-6, "error": -1e-6}]
    found = _check("effectivity", cases=cases, tolerance=0.05)
    assert found["verdict"] == "verified"
    assert found["values"]["effectivity"] == pytest.approx([0.97, 1.02])
    cases.append({"estimate": 1.2e-8, "error": 1e-8})
    assert _check("effectivity", cases=cases, tolerance=0.05)["verdict"] == "not_verified"


def test_an_enclosure_must_contain_its_value_and_be_narrow() -> None:
    intervals = [{"lower": 0.999, "upper": 1.001, "value": 1.0}]
    assert _check(
        "enclosure",
        tool="CAPD 6.0",
        certificate=_CERT,
        certificate_path="capd.out",
        intervals=intervals,
        max_width=0.01,
    )["verdict"] == ("verified")
    outside = [{"lower": 0.999, "upper": 1.001, "value": 1.01}]
    found = _check(
        "enclosure",
        tool="CAPD 6.0",
        certificate=_CERT,
        certificate_path="capd.out",
        intervals=outside,
        max_width=0.01,
    )
    assert found["verdict"] == "not_verified"
    assert "outside their enclosures" in found["reasons"][0]


def _point(condition: str, simulation: float, measured: float) -> dict[str, Any]:
    return {
        "condition": condition,
        "simulation": simulation,
        "measured": measured,
        "u_num": 0.05,
        "u_input": 0.1,
        "u_measured": 0.1,
    }


def test_validation_across_conditions_finds_a_systematic_model_error() -> None:
    # hand derivation: E = 0.4 and 0.5, u_val = 0.15 at both. Both intervals hold at once with
    # probability 0.5 when each fails with at most 0.25: k = 2 by Chebyshev, U = 0.3. Both
    # intervals exclude zero on the same side, the reach is 0.7 and 0.8
    points = [_point("Re=1e4", 10.4, 10.0), _point("Re=1e5", 5.5, 5.0)]
    stated = {"independence": "declared", "confidence": 0.5, "error_distribution": "any"}
    found = _check("validation_set", points=points, required=0.9, **stated)
    assert found["verdict"] == "verified"
    values = found["values"]
    assert values["systematic_model_error"] is True
    assert values["worst_reach"] == pytest.approx(0.8)
    assert (values["confidence"], values["error_distribution"]) == (0.5, "any")
    assert [p["coverage_factor"] for p in values["points"]] == [2.0, 2.0]
    assert values["points"][0]["model_error_interval"] == pytest.approx([0.1, 0.7])
    found = _check("validation_set", points=points, required=0.75, **stated)
    assert found["verdict"] == "not_verified"
    assert "Re=1e5" in found["reasons"][0]
    assert "Re=1e4" not in found["reasons"][0]


# --- probabilistic Richardson extrapolation -----------------------------------------------------


def test_gauss_richardson_matches_an_independent_numpy_computation() -> None:
    # Oates et al. eq. 6 and 8 written again with numpy, the scale profiled out of eq. 10;
    # the study must pick the same (r, l) and report the same limit and spread
    numpy = pytest.importorskip("numpy")
    hs = numpy.array([0.4, 0.2, 0.1, 0.05, 0.025])
    # scattered, so the scale estimate is not lost in rounding
    f = 1.0 + 0.3 * hs**2 + numpy.array([2e-3, -1e-3, 5e-4, -2e-4, 1e-4])
    x = hs / hs.max()

    def fit(order: float, length: float) -> tuple[float, float, float]:
        correlation = numpy.exp(-(numpy.subtract.outer(x, x) ** 2) / length**2)
        if numpy.diag(numpy.linalg.cholesky(correlation)).min() < 1e-7:  # declared rule
            return 0.0, 0.0, -math.inf
        kernel = numpy.outer(x**order, x**order) * correlation
        a, c = numpy.linalg.solve(kernel, f), numpy.linalg.solve(kernel, numpy.ones(5))
        sigma2 = (f @ a - a.sum() ** 2 / c.sum()) / 5
        profile = -5 * math.log(sigma2) - numpy.linalg.slogdet(kernel)[1]
        return a.sum() / c.sum(), sigma2 / c.sum(), profile

    grid = [(r, 2 ** (k / 2)) for r in (1.0, 2.0) for k in range(-6, 7)]
    (limit, variance, _), order, length = max(
        ((fit(r, ell), r, ell) for r, ell in grid), key=lambda u: u[0][2]
    )
    levels = [{"h": h, "value": v} for h, v in zip(hs.tolist(), f.tolist(), strict=True)]
    found = _check(
        "gauss_richardson", levels=levels, orders=[1, 2], confidence=0.95, error_bound=0.01
    )["values"]
    assert (found["order"], found["length_scale"]) == (order, pytest.approx(0.4 * length))
    assert found["limit"] == pytest.approx(limit, rel=1e-9)
    assert found["standard_deviation"] == pytest.approx(math.sqrt(variance), rel=1e-6, abs=0)
    direct = gauss_richardson(list(zip(hs.tolist(), f.tolist(), strict=True)), order, length)
    assert direct[0] == pytest.approx(limit, rel=1e-9)


@pytest.mark.parametrize(("f_scale", "h_scale"), [(1e-3, 1.0), (1e6, 1.0), (1.0, 1e3)])
def test_gauss_richardson_does_not_depend_on_units(f_scale: float, h_scale: float) -> None:
    # found in review: eq. 10 without the scale chose another (r, l) when f changed units
    hs = [0.4 / 2**k for k in range(6)]
    smooth = [1.0 + 0.3 * h * h + 0.1 * h**3 for h in hs]
    kw = {"orders": [1, 2, 3], "confidence": 0.95, "error_bound": 0.01}

    def run(fs: float, hc: float) -> dict[str, Any]:
        levels = [{"h": h * hc, "value": v * fs} for h, v in zip(hs, smooth, strict=True)]
        return _check("gauss_richardson", levels=levels, **kw)

    base, scaled = run(1.0, 1.0), run(f_scale, h_scale)
    assert scaled["verdict"] == base["verdict"]
    assert scaled["values"]["order"] == base["values"]["order"]
    assert scaled["values"]["relative_half_width"] == pytest.approx(
        base["values"]["relative_half_width"], rel=1e-6
    )


@pytest.mark.parametrize("scale", [1e-3, 1.0, 1e3])
def test_gauss_richardson_refuses_data_that_do_not_converge(scale: float) -> None:
    # found in review: f = 1 +- 5 % alternating was verified at scale 1e-3
    levels = [{"h": 0.4 / 2**k, "value": scale * (1.0 + 0.05 * (-1) ** k)} for k in range(5)]
    kw = {"orders": [1, 2], "confidence": 0.95, "error_bound": 0.01}
    assert _check("gauss_richardson", levels=levels, **kw)["verdict"] == "not_verified"


def test_gauss_richardson_keeps_high_orders_on_many_levels() -> None:
    # found in review: the conditioning rule measured h^r and dropped r = 4 on 8 levels
    levels = [{"h": 0.4 / 2**k, "value": 1.0 + 2.0 * (0.4 / 2**k) ** 4} for k in range(8)]
    found = _check("gauss_richardson", levels=levels, orders=[4], confidence=0.95, error_bound=0.01)
    assert found["verdict"] == "verified", found["reasons"]
    assert found["values"]["order"] == 4


def test_gauss_richardson_widens_on_scattered_data() -> None:
    hs = [0.4, 0.2, 0.1, 0.05, 0.025]
    smooth = [{"h": h, "value": 1.0 + 0.3 * h * h} for h in hs]
    noisy = [
        {"h": h, "value": 1.0 + 0.3 * h * h + e}
        for h, e in zip(hs, (0.01, -0.01, 0.008, -0.006, 0.004), strict=True)
    ]
    kw = {"orders": [1, 2], "confidence": 0.95, "error_bound": 1e-3}
    assert _check("gauss_richardson", levels=smooth, **kw)["verdict"] == "verified"
    assert _check("gauss_richardson", levels=noisy, **kw)["verdict"] == "not_verified"


# --- which record each study backs --------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "evidence", "oracle", "fit"),
    [
        ("metamorphic", "code_test", "none", True),
        ("metamorphic", "experimental_validation", "experimental", False),
        ("precision", "code_test", "symbolic_or_high_precision", True),
        ("precision", "code_test", "none", False),
        ("crps", "experimental_validation", "experimental", True),
        ("crps", "code_test", "manufactured_universe", True),
        ("crps", "experimental_validation", "manufactured_universe", False),
        ("sbc", "independent_numerical_test", "manufactured_universe", True),
        ("sbc", "code_test", "manufactured_universe", False),
        ("effectivity", "code_test", "manufactured_solution", True),
        ("effectivity", "code_test", "none", False),
        ("enclosure", "certified_numeric_bound", "certified_bound", True),
        ("enclosure", "code_test", "certified_bound", False),
        ("validation_set", "experimental_validation", "experimental", True),
        ("gauss_richardson", "convergence_study", "none", True),
        ("gauss_richardson", "convergence_study", "manufactured_universe", False),
    ],
)
def test_each_study_backs_only_its_records(
    kind: str, evidence: str, oracle: str, fit: bool
) -> None:
    assert (fits(kind, evidence, oracle) is None) is fit


# --- found in the independent review --------------------------------------------------------


@pytest.mark.parametrize("value", ["1e999999999", "1"])
def test_check_study_never_raises_on_extreme_decimals(value: str) -> None:
    reference = "1e-1000000" if value == "1" else "1"
    found = _check(
        "precision",
        reference=reference,
        tolerance=0.1,
        production_bits=100,
        results=[{"bits": 100, "value": value}],
    )
    assert found["verdict"] == "invalid"


def test_a_band_that_holds_every_count_or_allows_every_bin_is_invalid() -> None:
    trivial = _check("sbc", ranks=[0, 0], draws=1, bins=2, band=0.99, max_outside=0)
    assert trivial["verdict"] == "invalid"
    assert "every possible count" in trivial["reasons"][0]
    ranks = [i % 100 for i in range(400)]
    loose = _check("sbc", ranks=ranks, draws=99, bins=10, band=0.99, max_outside=10)
    assert loose["verdict"] == "invalid"


def test_a_gap_that_admits_a_trivial_method_is_invalid() -> None:
    steps = [{"lower": 0.0, "upper": 0.0, "observed": 1.0}] * 10
    found = _check(
        "online_coverage", steps=steps, alpha=0.1, gamma=1e-12, alpha_1=0.1, max_gap=0.95
    )
    assert found["verdict"] == "invalid"


def test_a_repeated_condition_is_invalid() -> None:
    points = [_point("Re=1e4", 10.2, 10.0), _point("Re=1e4", 10.2, 10.0)]
    found = _check("validation_set", points=points, required=0.5)
    assert found["verdict"] == "invalid"
    assert "repeats the condition" in found["reasons"][0]


def test_work_beyond_the_budget_is_refused_before_computing() -> None:
    members = [[0.0] * 64 for _ in range(1000)]
    cases = [{"members": members, "observed": [0.0] * 64}] * 2
    assert _check("energy_score", cases=cases, max_score=1.0)["verdict"] == "invalid"
    eye = [[float(i == j) for j in range(64)] for i in range(64)]
    samples = [{"error": [0.0] * 64, "covariance": eye}] * 200
    found = _check("nees", statistic="nees", samples=samples, confidence=0.95)
    assert found["verdict"] == "invalid"


def test_synthetic_or_exact_oracles_never_back_a_measurement() -> None:
    for kind in ("nees", "online_coverage"):
        assert fits(kind, "experimental_validation", "manufactured_universe") is not None
        assert fits(kind, "experimental_validation", "exact_solution") is not None
        assert fits(kind, "experimental_validation", "experimental") is None
        assert fits(kind, "code_test", "manufactured_universe") is None


def test_encode_keeps_numpy_integers_and_decimals() -> None:
    numpy = pytest.importorskip("numpy")
    from decimal import Decimal

    ranks = list(numpy.arange(400) % 100)
    assert (
        _check("sbc", ranks=ranks, draws=99, bins=10, band=0.99, max_outside=0)["verdict"]
        == "verified"
    )
    long = Decimal("3.141592653589793238462643383279503")
    found = _check(
        "precision",
        reference="3.14159265358979323846264338327950288",
        results=[
            {"bits": 53, "value": numpy.float64(3.141592653589793)},
            {"bits": 113, "value": long},
        ],
        production_bits=113,
        tolerance=1e-30,
    )
    assert found["verdict"] == "verified"


# --- found in the external review of 19 December 2026 ------------------------------------


def test_a_method_right_only_at_high_precision_is_not_verified_for_production() -> None:
    # counterexample: true value 1, the 53-bit result 1000, the 113-bit result 1
    results = [{"bits": 53, "value": 1000.0}, {"bits": 113, "value": "1"}]
    found = _check("precision", reference="1", results=results, production_bits=53, tolerance=1e-10)
    assert found["verdict"] == "not_verified"
    assert "53-bit (production)" in found["reasons"][0]
    missing = _check("precision", reference="1", results=results, tolerance=1e-10)
    assert missing["verdict"] == "invalid"
    absent = _check(
        "precision", reference="1", results=results, production_bits=24, tolerance=1e-10
    )
    assert absent["verdict"] == "invalid"


def test_an_enclosure_names_the_digest_of_its_certificate() -> None:
    # counterexample: an invented tool, a zero-width interval and no certificate
    intervals = [{"lower": 1.0, "upper": 1.0}]
    bare = _check("enclosure", tool="Imaginary 9.9", intervals=intervals, max_width=1e-6)
    assert bare["verdict"] == "invalid"
    assert "certificate" in bare["reasons"][0]
    named = _check(
        "enclosure",
        tool="Imaginary 9.9",
        certificate=_CERT,
        certificate_path="capd.out",
        intervals=intervals,
        max_width=1e-6,
    )
    # consistent, and still only a claim of rigor: the profile says so
    assert named["values"]["rigor"] == "claimed by the tool, not rechecked"


def test_sbc_finds_ranks_piled_on_a_few_values_behind_an_even_histogram() -> None:
    # counterexample: 200 simulations, ranks on 10 of 100 values, 20 in each of 10 bins
    ranks = [(i % 10) * 10 for i in range(200)]
    found = _check("sbc", ranks=ranks, draws=99, bins=10, band=0.99, max_outside=0)
    assert found["values"]["counts"] == [20] * 10
    assert found["verdict"] == "not_verified"
    assert any("finer resolution" in r for r in found["reasons"])
    assert any("chi-square" in r for r in found["reasons"])


def test_the_extra_sbc_tests_rarely_reject_uniform_ranks() -> None:
    # the finer-resolution cells and the chi-square each run at half of 1 - band = 0.05;
    # 200 seeded runs of uniform ranks, allowing 3 standard errors
    rejected = 0
    for seed in range(200):
        rng = random.Random(seed)
        ranks = [rng.randrange(100) for _ in range(200)]
        found = _check("sbc", ranks=ranks, draws=99, bins=10, band=0.95, max_outside=9)
        values = found["values"]
        rejected += bool(values["finer_failures"]) or values["chi_square_p"] <= 0.025
    assert rejected / 200 <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / 200)


@pytest.mark.parametrize(
    ("ranks", "draws", "bins", "allowed"),
    [
        ([7] * 200, 99, 100, 1),  # every rank on one value, declared bins = L + 1
        ([(i % 10) * 10 for i in range(200)], 99, 100, 10),  # the external counterexample
        ([(i % 10) * 10 for i in range(200)], 100, 101, 20),  # L + 1 = 101 is prime
        ([(i % 25) * 4 for i in range(200)], 99, 10, 9),  # 25 of 100 values, 8 each
        ([(i % 50) * 2 for i in range(600)], 99, 10, 9),  # the even values, 12 each
    ],
)
def test_sbc_finds_ranks_on_a_subset_of_values(
    ranks: list[int], draws: int, bins: int, allowed: int
) -> None:
    # found in the independent review of the first fix: the full resolution was skipped
    # when declared, and a spread-out pile escaped the per-cell test
    found = _check("sbc", ranks=ranks, draws=draws, bins=bins, band=0.95, max_outside=allowed)
    assert found["verdict"] == "not_verified", found["values"]


@pytest.mark.parametrize(("bits", "error"), [(24, 1.4901161193847656e-08), (8, 9.765625e-4)])
def test_a_short_result_is_read_at_its_own_precision(bits: int, error: float) -> None:
    # found in review: "0.1" at 24 bits was read as the double nearest 0.1 (error 5.6e-17);
    # hand derivation: float32 0.1 = 13421773 / 2^27, 8 bits gives 205 / 2^11
    results = [{"bits": bits, "value": "0.1"}, {"bits": 113, "value": "0.1"}]
    found = _check(
        "precision", reference="0.1", results=results, production_bits=bits, tolerance=1e-10
    )
    assert found["values"]["relative_errors"][str(bits)] == pytest.approx(error, rel=1e-12, abs=0)
    assert found["verdict"] == "not_verified"
    assert len(found["reasons"]) == 1  # the 113-bit "0.1" is exact to about 1e-34
