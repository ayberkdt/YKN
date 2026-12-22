"""The ``diversity`` study: how often implementations fail on the same input (ADR-0023)."""

from __future__ import annotations

import itertools
import math
import random
from typing import Any

import pytest

from ykn.evidence.diversity import expected_coincidences
from ykn.evidence.order import check_study, clopper_pearson, encode, fits
from ykn.evidence.studybase import binomial_upper


def _study(**fields: Any) -> dict[str, Any]:
    study: dict[str, Any] = {
        "kind": "diversity",
        "trials": 100,
        "failures": {"method": [1, 2, 3, 4], "scipy": [3, 4, 5]},
        "max_coincident": 0.1,
        "confidence": 0.95,
        "inputs": "independent",
    }
    study.update(fields)
    return {k: v for k, v in study.items() if v is not None}


def test_a_worked_example() -> None:
    found = check_study(encode(_study()))
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    values = found["values"]
    assert values["coincident"] == 2  # inputs 3 and 4
    assert values["failures"] == {"method": 4, "scipy": 3}
    # by hand: p = 0.04 * 0.03 = 0.0012, so 0.12 of 100 inputs, variance 0.12 * 0.9988
    assert values["expected_if_independent"] == pytest.approx(0.12, rel=1e-12)
    assert values["z"] == pytest.approx(1.88 / math.sqrt(0.12 * 0.9988), rel=1e-12)
    # the one-sided 95 % bound is the upper end of the two-sided 90 % interval
    assert values["coincident_upper"] == pytest.approx(clopper_pearson(2, 100, 0.9)[1], rel=1e-9)


def test_the_bound_without_a_failure_has_a_closed_form() -> None:
    # P(no event in n trials) = (1 - p)^n = 1 - confidence
    for trials, confidence in ((1, 0.95), (59, 0.95), (300, 0.99), (10**6, 0.999)):
        upper = binomial_upper(0, trials, confidence)
        assert (1.0 - upper) ** trials == pytest.approx(1.0 - confidence, rel=1e-9)
    # 59 inputs without a failure are the fewest that show 95 % reliability at 95 % confidence
    assert binomial_upper(0, 59, 0.95) < 0.05 < binomial_upper(0, 58, 0.95)
    assert binomial_upper(7, 7, 0.95) == 1.0


def test_the_expected_number_agrees_with_an_enumeration_of_the_outcomes() -> None:
    counts, trials = [3, 10, 0, 7], 40
    rates = [c / trials for c in counts]
    more = 0.0
    for outcome in itertools.product([False, True], repeat=len(counts)):
        if sum(outcome) >= 2:
            more += math.prod(r if o else 1 - r for r, o in zip(rates, outcome, strict=True))
    mean, spread = expected_coincidences(counts, trials)
    assert mean == pytest.approx(trials * more, rel=1e-12)
    assert spread == pytest.approx(math.sqrt(trials * more * (1 - more)), rel=1e-12)


def test_knight_and_leveson_1986_reject_independence() -> None:
    """Table 1 of the paper: failures of the 27 versions in a million inputs, 1255 coincident.

    The counts and the formula were compared with the page images of the report the paper
    was printed from (TR-85-11, pages 12, 15 and 16). They give 100.21, and the paper prints
    100.51: its own value does not follow from its table. The check is that the statistic is
    the paper's to within that difference, far above its critical value 2.33.
    """
    counts = [2, 0, 2297, 0, 0, 1149, 71, 323, 53, 0, 554, 427, 4, 1368, 0, 62, 269, 115]
    counts += [264, 936, 92, 9656, 80, 260, 97, 883, 0]
    assert len(counts) == 27
    mean, spread = expected_coincidences(counts, 10**6)
    z = (1255 - mean) / spread
    assert z == pytest.approx(100.51, rel=0.005)
    assert z > 2.33


def test_independent_failures_give_an_ordinary_z() -> None:
    rng = random.Random(20261222)
    zs = []
    for _ in range(200):
        failures = {
            name: [i for i in range(2000) if rng.random() < rate]
            for name, rate in (("a", 0.1), ("b", 0.08), ("c", 0.05))
        }
        found = check_study(_study(trials=2000, failures=failures, max_coincident=0.9))
        zs.append(found["values"]["z"])
    mean = math.fsum(zs) / len(zs)
    deviation = math.sqrt(math.fsum((z - mean) ** 2 for z in zs) / (len(zs) - 1))
    # rates estimated from the same inputs narrow the spread slightly below one
    assert abs(mean) < 4 / math.sqrt(len(zs))
    assert 0.8 < deviation < 1.2


def test_versions_that_fail_together_are_not_verified() -> None:
    same = list(range(20))
    found = check_study(_study(failures={"method": same, "copy": same}))
    assert found["verdict"] == "not_verified"
    assert "fail together on 20 of 100 inputs" in found["reasons"][0]
    assert found["values"]["z"] > 5


def test_versions_that_never_fail_have_a_bound_and_no_z() -> None:
    found = check_study(_study(failures={"method": [], "scipy": []}))
    assert found["verdict"] == "verified"
    assert found["values"]["coincident_upper"] == pytest.approx(1 - 0.05 ** (1 / 100), rel=1e-9)
    assert found["values"]["z"] is None
    one = check_study(_study(trials=1, failures={"method": [], "scipy": []}))
    assert one["verdict"] == "not_verified"  # one input shows next to nothing


def test_inputs_of_unknown_origin_give_a_conditional_verdict() -> None:
    found = check_study(_study(inputs=None))
    assert found["verdict"] == "conditional"
    assert "drawn independently" in found["reasons"][0]
    # numbers that fail are not rescued by the missing statement
    assert check_study(_study(inputs=None, max_coincident=0.01))["verdict"] == "not_verified"


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"failures": {"method": [1]}}, "2 to 64 versions"),
        ({"failures": {"method": [1], "": [2]}}, "needs a name"),
        ({"failures": {"method": [1, 1], "b": []}}, "repeats an input"),
        ({"failures": {"method": [3, 100], "b": []}}, "beyond the 100 trials"),
        ({"failures": {"method": [-1], "b": []}}, "at least 0"),
        ({"failures": {"method": [True], "b": []}}, "integer"),
        ({"failures": {"method": 3, "b": []}}, "list"),
        ({"trials": 0}, "trials"),
        ({"trials": 10**10}, "at most"),
        ({"max_coincident": 1}, "max_coincident"),
        ({"max_coincident": None}, "max_coincident"),
        ({"confidence": 0}, "confidence"),
        ({"inputs": "random"}, "independent"),
    ],
)
def test_numbers_that_cannot_be_judged(fields: dict[str, Any], words: str) -> None:
    study = _study()
    study.update(fields)
    found = check_study({k: v for k, v in study.items() if v is not None})
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


def test_only_a_test_of_the_method_carries_it() -> None:
    assert fits("diversity", "independent_numerical_test", "independent_implementation") is None
    assert fits("diversity", "experimental_validation", "experimental") is not None
