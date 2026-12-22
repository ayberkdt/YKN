"""How far a model error may reach, at a stated level (ADR-0038; :mod:`ykn.evidence.expanded`).

Outside values: the coverage factors of JCGM 100:2008, Tables G.1 and G.2, and its example in
G.4.1. The bounds for unimodal and for arbitrary errors are held against distributions whose
tails are computed exactly here, among them the ones that attain them. The interval for few
observations is held against simulated measurements.
"""

from __future__ import annotations

import math
import random
import statistics
from fractions import Fraction
from typing import Any

import pytest

from ykn.evidence.composition import joint_confidence
from ykn.evidence.expanded import coverage_factor, effective_degrees, expand, student_factor
from ykn.evidence.order import check_study

#: The columns of Table G.2. Those marked 68,27, 95,45 and 99,73 percent hold what a normal
#: distribution has within 1, 2 and 3 standard deviations (its footnote a).
LEVELS = [math.erf(1 / math.sqrt(2)), 0.90, 0.95, math.erf(math.sqrt(2)), 0.99]
LEVELS.append(math.erf(3 / math.sqrt(2)))
GUM_G2 = {
    1: ("1.84", "6.31", "12.71", "13.97", "63.66", "235.80"),
    2: ("1.32", "2.92", "4.30", "4.53", "9.92", "19.21"),
    3: ("1.20", "2.35", "3.18", "3.31", "5.84", "9.22"),
    5: ("1.11", "2.02", "2.57", "2.65", "4.03", "5.51"),
    10: ("1.05", "1.81", "2.23", "2.28", "3.17", "3.96"),
    19: ("1.03", "1.73", "2.09", "2.14", "2.86", "3.45"),
    50: ("1.01", "1.68", "2.01", "2.05", "2.68", "3.16"),
    100: ("1.005", "1.660", "1.984", "2.025", "2.626", "3.077"),
}
GUM_G1 = ("1.000", "1.645", "1.960", "2.000", "2.576", "3.000")
TAILS = (0.5, 0.32, 0.2, 1 / 6, 0.1, 0.05, 0.01, 1e-4)


def _rounded(value: float, printed: str) -> str:
    return f"{value:.{len(printed.partition('.')[2])}f}"


@pytest.mark.parametrize("degrees", GUM_G2)
def test_factors_for_few_observations_are_those_of_the_gum(degrees: int) -> None:
    found = [student_factor(1.0 - level, degrees) for level in LEVELS]
    printed = GUM_G2[degrees]
    assert tuple(map(_rounded, found, printed)) == printed


def test_factors_of_a_known_normal_error_are_those_of_the_gum() -> None:
    found = [coverage_factor(1.0 - level, "normal") for level in LEVELS]
    assert tuple(map(_rounded, found, GUM_G1)) == GUM_G1


def test_the_factor_agrees_with_scipy() -> None:
    stats = pytest.importorskip("scipy.stats")
    for degrees in (1, 2, 3, 4, 7, 30, 101, 1000):
        for beyond in (0.5, 0.05, 1e-3, 1e-6):
            expected = stats.t.isf(beyond / 2, degrees)
            assert student_factor(beyond, degrees) == pytest.approx(expected, rel=1e-8)


def test_the_effective_degrees_of_the_gum_example() -> None:
    # G.4.1: ten, five and fifteen observations. The GUM rounds u_c to 1.03 and gets 19.0;
    # unrounded it is 18.999, and its note 1 allows the next lower integer
    parts = {"x1": 0.25, "x2": 0.57, "x3": 0.82}
    degrees = {"x1": 9, "x2": 4, "x3": 14}
    total = sum(Fraction(u) ** 2 for u in parts.values()) ** 2
    exact = total / sum(Fraction(parts[n]) ** 4 / nu for n, nu in degrees.items())
    assert float(exact) == pytest.approx(19.0, abs=0.01)
    assert effective_degrees(parts, degrees) == 18
    assert student_factor(0.05, 18) == pytest.approx(2.09, abs=0.02)


def test_effective_degrees_are_exact_and_within_their_limits() -> None:
    rng = random.Random(38)
    for _ in range(300):
        nu = rng.randint(1, 40)
        # one component alone: in floating point this is often a little below nu
        assert effective_degrees({"a": rng.uniform(1e-9, 1e9), "b": 0.0}, {"a": nu}) == nu
        parts = {name: rng.uniform(0.01, 10.0) for name in "abc"}
        degrees = {name: rng.randint(1, 40) for name in "abc"}
        found = effective_degrees(parts, degrees)
        variances = {name: Fraction(u) * Fraction(u) for name, u in parts.items()}
        few = sum(v * v / degrees[name] for name, v in variances.items())
        assert found == sum(variances.values()) ** 2 // few
        assert min(degrees.values()) <= found <= sum(degrees.values())  # eq. (G.2c)
        known = effective_degrees(parts, {"a": degrees["a"]})  # b and c known exactly
        assert known is not None
        assert known >= found
    assert effective_degrees({"a": 0.0, "b": 1.0}, {"a": 3}) is None
    assert effective_degrees({"a": 1.0, "b": 1e6}, {"a": 3}) == 1000  # counted as this many


def _outside(pieces: list[tuple[float, float]], centre: float, radius: float) -> float:
    """The probability at or beyond ``radius``: weights of uniforms on ``[0, end]``."""
    total = 0.0
    for weight, end in pieces:
        low, high = sorted((0.0, end))
        if low == high:
            total += weight * (abs(end - centre) >= radius)
            continue
        inside = min(high, centre + radius) - max(low, centre - radius)
        total += weight * (1.0 - max(inside, 0.0) / (high - low))
    return total


def test_no_unimodal_error_goes_beyond_its_factor() -> None:
    # every unimodal distribution is a mixture of uniform ones that end at its mode (here 0)
    rng = random.Random(1994)
    closest = dict.fromkeys(TAILS, 0.0)
    for _ in range(4000):
        shares = [rng.expovariate(1.0) for _ in range(rng.randint(1, 4))]
        ends = [rng.choice((0.0, rng.uniform(-1, 1), rng.uniform(-9, 9))) for _ in shares]
        pieces = [(s / sum(shares), end) for s, end in zip(shares, ends, strict=True)]
        mean = sum(w * end / 2 for w, end in pieces)
        variance = sum(w * end * end / 3 for w, end in pieces) - mean * mean
        if variance < 1e-6:
            continue
        for beyond in TAILS:
            radius = coverage_factor(beyond, "unimodal") * math.sqrt(variance)
            share = _outside(pieces, mean, radius)
            assert share <= beyond + 1e-12
            closest[beyond] = max(closest[beyond], share / beyond)
    # the search comes near the bound, so the bound is not held by a wide margin alone
    assert all(ratio > 0.6 for beyond, ratio in closest.items() if beyond >= 0.05), closest
    assert closest[1 / 6] > 0.95


@pytest.mark.parametrize("beyond", TAILS)
def test_no_smaller_factor_would_do(beyond: float) -> None:
    # any error: 0, or +/- k with probability 1 / (2 k^2) each
    k = coverage_factor(beyond, "any")
    assert 2 * (1 / (2 * k * k)) == pytest.approx(beyond)
    # unimodal, mean square 1 about the centre 0
    k = coverage_factor(beyond, "unimodal")
    if beyond <= 1 / 6:  # 0, or uniform on +/- 1.5 k
        weight = 4 / (3 * k * k)
        square, share = weight * (1.5 * k) ** 2 / 3, weight / 3
    else:  # exactly k, or uniform between -k/2 and k
        weight = share = 4 / (3 * k * k) - 1 / 3
        square = weight * k * k + (1 - weight) * k * k / 4
    assert (square, share) == (pytest.approx(1.0), pytest.approx(beyond))


def test_a_weaker_statement_needs_a_larger_factor() -> None:
    for beyond in TAILS:
        factors = [coverage_factor(beyond, name) for name in ("normal", "unimodal", "any")]
        assert factors == sorted(factors)
        assert len(set(factors)) == 3
        few = [coverage_factor(beyond, "normal", nu) for nu in (1, 2, 5, 30, 1000)]
        assert few == sorted(few, reverse=True)
        assert few[-1] > factors[0]
        assert few[-1] == pytest.approx(factors[0], rel=0.005)


STATED = {"confidence": 0.95, "error_distribution": "normal"}


def test_the_interval_holds_as_often_as_it_says() -> None:
    # the measurement is the mean of five observations, its uncertainty comes from them
    rng = random.Random(5)
    trials = 20_000
    held = believed = 0
    for _ in range(trials):
        seen = [rng.gauss(0.0, 1.0) for _ in range(5)]
        error = statistics.fmean(seen)
        u = statistics.stdev(seen) / math.sqrt(5)
        parts = {"u_num": 0.0, "u_input": 0.0, "u_measured": u}
        reach, silent, _ = expand({**STATED, "degrees_of_freedom": {"u_measured": 4}}, parts, u)
        assert silent == []
        held += abs(error) <= reach
        believed += abs(error) <= expand(STATED, parts, u)[0]
    assert held / trials == pytest.approx(0.95, abs=0.007)  # four standard errors
    assert believed / trials < 0.90  # u taken as known: 88 % and not 95 %


def test_the_interval_holds_when_a_known_error_is_added() -> None:
    rng = random.Random(6)
    trials = 3000
    held = 0
    for _ in range(trials):
        seen = [rng.gauss(0.0, 1.0) for _ in range(4)]
        error = rng.gauss(0.0, 0.5) - statistics.fmean(seen)
        parts = {
            "u_num": 0.0,
            "u_input": 0.5,
            "u_measured": statistics.stdev(seen) / 2.0,
        }
        study = {**STATED, "degrees_of_freedom": {"u_measured": 3}}
        reach, _, values = expand(study, parts, math.hypot(*parts.values()))
        assert values["effective_degrees_of_freedom"] >= 3
        held += abs(error) <= reach
    assert held / trials == pytest.approx(0.95, abs=0.02)  # the formula is an approximation


COMPARISON: dict[str, Any] = {
    "kind": "validation",
    "simulation": 1.0,
    "measured": 1.0,
    "u_num": 0.0,
    "u_input": 0.0,
    "u_measured": 1.0,
    "required": 1.5,
    "independence": "declared",
}


def test_silence_is_one_standard_deviation_and_conditional() -> None:
    # |E| + u_val = 1 is within 1.5, and that was "verified" before ADR-0038
    silent = check_study(COMPARISON)
    assert silent["verdict"] == "conditional"
    (reason,) = silent["reasons"]
    assert "no level of confidence is stated" in reason
    assert (silent["values"]["coverage_factor"], silent["values"]["confidence"]) == (1.0, None)
    # normal errors leave the interval of one standard deviation one time in three
    stated = check_study({**COMPARISON, **STATED})
    assert stated["verdict"] == "not_verified"
    assert "1.96 x u_val 1" in stated["reasons"][0]
    assert check_study({**COMPARISON, **STATED, "required": 2.0})["verdict"] == "verified"
    assert check_study({**COMPARISON, "required": 0.9})["verdict"] == "not_verified"
    # only a stated level is counted among the statistical records behind a claim
    assert joint_confidence([{"study": silent}]) is None
    assert joint_confidence([{"study": stated}]) == {"records": 1, "at_least": "0.95"}


def test_intervals_that_hold_at_once_are_wider() -> None:
    point = {key: COMPARISON[key] for key in ("simulation", "measured", "u_num", "u_input")}
    points = [{**point, "u_measured": 1.0, "condition": str(i)} for i in range(5)]
    study = {
        "kind": "validation_set",
        "points": points,
        "required": 9.0,
        "independence": "declared",
        **STATED,
        "degrees_of_freedom": {"u_measured": 10},
    }
    values = check_study(study)["values"]
    assert (values["confidence"], values["degrees_of_freedom"]) == (0.95, {"u_measured": 10})
    for shown in values["points"]:
        assert shown["effective_degrees_of_freedom"] == 10
        assert shown["coverage_factor"] == pytest.approx(3.17, abs=0.005)  # t_99(10), Table G.2
        assert shown["model_error_interval"][1] == shown["expanded_uncertainty"]


@pytest.mark.parametrize(
    ("fields", "why"),
    [
        ({"confidence": 0.95}, "together"),
        ({"error_distribution": "normal"}, "together"),
        ({**STATED, "error_distribution": "gaussian"}, "one of normal, unimodal, any"),
        ({**STATED, "confidence": 0.49}, "between 0.5 and 0.999999"),
        ({**STATED, "confidence": 0.9999999}, "between 0.5 and 0.999999"),
        ({**STATED, "confidence": 95}, "between 0.5 and 0.999999"),
        ({**STATED, "confidence": "high"}, "confidence must be a number"),
        ({"degrees_of_freedom": {"u_measured": 4}}, "needs error_distribution: 'normal'"),
        (
            {**STATED, "error_distribution": "any", "degrees_of_freedom": {"u_measured": 4}},
            "needs error_distribution: 'normal'",
        ),
        ({**STATED, "degrees_of_freedom": {}}, "keyed by some of u_num"),
        ({**STATED, "degrees_of_freedom": 4}, "keyed by some of u_num"),
        ({**STATED, "degrees_of_freedom": {"u_D": 4}}, "keyed by some of u_num"),
        ({**STATED, "degrees_of_freedom": {"u_measured": 0}}, "integer of at least 1"),
        ({**STATED, "degrees_of_freedom": {"u_measured": 2.5}}, "integer of at least 1"),
        ({**STATED, "degrees_of_freedom": {"u_measured": True}}, "integer of at least 1"),
    ],
)
def test_a_level_that_cannot_be_read_is_invalid(fields: dict[str, Any], why: str) -> None:
    found = check_study({**COMPARISON, **fields})
    assert found["verdict"] == "invalid"
    assert why in found["reasons"][0]


def test_the_ends_of_the_allowed_levels_are_allowed() -> None:
    for level in (0.5, "0.95", 0.999999):
        found = check_study({**COMPARISON, **STATED, "confidence": level, "required": 9.0})
        assert found["verdict"] == "verified", level


def test_few_observations_need_independent_errors() -> None:
    study = {**COMPARISON, **STATED, "degrees_of_freedom": {"u_measured": 4}, "required": 9.0}
    assert check_study(study)["verdict"] == "verified"
    every = {name: 4 for name in ("u_num", "u_input", "u_measured")}
    assert check_study({**study, "degrees_of_freedom": every})["verdict"] == "verified"
    del study["independence"]
    assert check_study(study)["verdict"] == "conditional"
    correlated = check_study({**study, "correlations": {"u_num,u_input": 0.5}})
    assert correlated["verdict"] == "invalid"
    assert "not correlations" in correlated["reasons"][0]
