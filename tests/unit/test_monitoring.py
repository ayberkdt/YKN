"""The ``monitor`` study (ADR-0027): alarms, the interval of the mean, gaps and expiry."""

from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from ykn.evidence.monitoring import SHIFTS, SPREADS, _logs, expires, read_time, watch
from ykn.evidence.order import check_study, encode, fits

START = datetime(2026, 1, 1, tzinfo=UTC)


def _study(residuals: list[float], **fields: Any) -> dict[str, Any]:
    study: dict[str, Any] = {
        "kind": "monitor",
        "quantity": "lift coefficient",
        "steps": [
            {"time": (START + timedelta(days=i)).isoformat(), "residual": r}
            for i, r in enumerate(residuals)
        ],
        "sigma": 1.0,
        "max_bias": 1.0,
        "false_alarm_run": 2000,
        "confidence": 0.95,
        "max_gap_days": 2,
        "valid_days": 30,
        "noise": "sub_gaussian",
    }
    study.update(fields)
    return encode({k: v for k, v in study.items() if v is not None})


# --- the factors ---------------------------------------------------------------------------------


def _mean_of(factor: Any, mean: float) -> float:
    """``E exp(factor(z))`` for a normal z, by the midpoint rule on a wide grid."""
    step = 0.001
    return math.fsum(
        math.exp(factor(mean + x) - x * x / 2) * step / math.sqrt(2 * math.pi)
        for x in (-14 + step * (i + 0.5) for i in range(28000))
    )


@pytest.mark.parametrize("index", range(2 * len(SHIFTS) + len(SPREADS)))
def test_every_factor_has_mean_at_most_one_without_a_change(index: int) -> None:
    bias = 0.7

    def factor(z: float) -> float:
        return _logs(z, bias)[index][1]

    for mean in (-bias, -0.2, 0.0, bias):
        assert _mean_of(factor, mean) <= 1.0 + 1e-6
    # the bound is attained where the change would begin, and passed beyond it
    if index < 2 * len(SHIFTS):
        edge = bias if index < len(SHIFTS) else -bias
        assert _mean_of(factor, edge) == pytest.approx(1.0, abs=1e-6)
        assert _mean_of(factor, edge * 1.5) > 1.0
    # a residual that is always one sigma from its mean is sub-Gaussian with that scale
    for mean in (-bias, 0.0, bias):
        coin = (math.exp(factor(mean + 1.0)) + math.exp(factor(mean - 1.0))) / 2
        assert coin <= 1.0


def test_false_alarms_are_as_rare_as_declared() -> None:
    rng = random.Random(20261222)
    run, lengths = 40.0, []
    for _ in range(300):  # the hardest case: the mean sits at the tolerated bias all the time
        alarm = watch([rng.gauss(0.5, 1.0) for _ in range(2500)], 0.5, run)
        assert alarm is not None
        lengths.append(alarm["step"] + 1)
    assert math.fsum(lengths) / len(lengths) >= run
    # the chance within n steps is at most n / run
    within = sum(
        watch([rng.gauss(0.5, 1.0) for _ in range(50)], 0.5, 500.0) is not None for _ in range(1000)
    )
    assert within / 1000 <= 50 / 500


@pytest.mark.parametrize(
    ("shift", "spread", "shows"),
    [(3.0, 1.0, "a positive bias"), (-3.0, 1.0, "a negative bias"), (0.0, 3.0, "wider noise")],
)
def test_a_change_is_found_soon_and_named(shift: float, spread: float, shows: str) -> None:
    rng = random.Random(5)
    delays, named = [], 0
    for _ in range(100):
        stream = [rng.gauss(0.0, 1.0) for _ in range(60)]
        stream += [rng.gauss(shift, spread) for _ in range(60)]
        alarm = watch(stream, 0.5, 5000.0)
        assert alarm is not None
        if alarm["step"] < 60:
            continue
        delays.append(alarm["step"] - 60)
        named += alarm["shows"] == shows
        assert alarm["onset"] <= alarm["step"]
    assert len(delays) > 95
    assert math.fsum(delays) / len(delays) < 15
    assert named > 0.9 * len(delays)


# --- the interval --------------------------------------------------------------------------------


def test_the_interval_holds_at_every_step_at_once() -> None:
    rng = random.Random(9)
    missed = 0
    for _ in range(400):
        total, bad = 0.0, False
        for n in range(1, 301):
            total += rng.gauss(0.3, 1.0)
            if n % 10 and n > 20:
                continue
            bad |= abs(total / n - 0.3) > _half(n)
        missed += bad
    assert missed / 400 <= 0.05


def _half(n: int) -> float:
    """The normal-mixture boundary written out again: (V + rho) log((V + rho) / (a^2 rho))."""
    alpha = 0.05
    log_term = 2 * math.log(1 / alpha)
    rho = 100 / (log_term + math.log(1 + log_term))
    return math.sqrt((n + rho) * math.log((n + rho) / (alpha**2 * rho))) / n


def test_the_reported_interval_is_that_boundary() -> None:
    residuals = [0.1, -0.2, 0.3, 0.0] * 10
    values = check_study(_study(residuals, sigma=0.5))["values"]
    assert values["mean"] == pytest.approx(0.05)
    low, high = values["interval"]
    assert high - low == pytest.approx(2 * 0.5 * _half(40), rel=1e-12)


# --- verdicts ------------------------------------------------------------------------------------


def test_a_steady_model_is_verified_and_a_drifting_one_is_not() -> None:
    rng = random.Random(1)
    steady = [rng.gauss(0.1, 1.0) for _ in range(200)]
    found = check_study(_study(steady))
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    assert found["values"]["alarm"] is None
    assert found["values"]["false_alarm_probability"] == 0.1
    drifting = steady[:150] + [r + 4.0 for r in steady[150:]]
    found = check_study(_study(drifting))
    assert found["verdict"] == "not_verified"
    assert "alarm at step 15" in found["reasons"][0]
    assert abs(found["values"]["alarm"]["onset"] - 150) <= 3


def test_few_steps_do_not_show_that_the_bias_is_small() -> None:
    found = check_study(_study([0.0] * 5))
    assert found["verdict"] == "not_verified"
    assert "not shown to be within max_bias" in found["reasons"][0]


def test_a_gap_in_the_measurements_is_reported() -> None:
    study = _study([0.0] * 100)
    late = START + timedelta(days=130)
    study["steps"].append({"time": late.isoformat(), "residual": "0.0"})
    found = check_study(study)
    assert found["verdict"] == "not_verified"
    assert "no measurement for 31 days" in found["reasons"][0]


def test_steps_outside_the_domain_are_counted_and_not_used() -> None:
    steps = _study([0.0] * 100)["steps"]
    for i, step in enumerate(steps):
        step["at"] = {"mach": 0.7 if i % 10 else 1.2}
        step["residual"] = "0.0" if i % 10 else "50.0"
    study = _study([0.0] * 100, steps=steps, domain={"mach": [0.6, 0.9]})
    found = check_study(study)
    assert found["values"]["outside"] == 10
    assert found["values"]["alarm"] is None  # the large residuals were made elsewhere
    assert "10 of 100 steps lie outside" in found["reasons"][0]
    assert check_study({**study, "max_outside": "0.1"})["verdict"] == "verified"
    del steps[3]["at"]
    assert "the study has a domain" in check_study({**study, "steps": steps})["reasons"][0]


def test_unstated_noise_is_conditional() -> None:
    found = check_study(_study([0.0] * 100, noise=None))
    assert found["verdict"] == "conditional"
    assert "sub-Gaussian" in found["reasons"][0]


def test_when_the_study_expires() -> None:
    values = check_study(_study([0.0] * 100))["values"]
    assert expires(values) == START + timedelta(days=99 + 30)
    assert read_time("2026-12-01", "t") == datetime(2026, 12, 1, tzinfo=UTC)
    assert read_time("2026-12-01T03:00:00+03:00", "t") == datetime(2026, 12, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"sigma": 0}, "sigma"),
        ({"max_bias": 0}, "max_bias"),
        ({"false_alarm_run": 5}, "at least 10"),
        ({"max_outside": 1}, "max_outside"),
        ({"noise": "normal"}, "sub_gaussian"),
        ({"valid_days": 1e12}, "too large"),
        ({"domain": {"mach": [0.9, 0.6]}}, "low <= high"),
        ({"steps": [{"time": "2026-01-01", "residual": 0}]}, "steps"),
        (
            {
                "steps": [
                    {"time": "2026-01-02", "residual": 0},
                    {"time": "2026-01-01", "residual": 0},
                ]
            },
            "must increase",
        ),
        ({"steps": [{"time": "yesterday", "residual": 0}] * 2}, "ISO 8601"),
        ({"steps": [{"time": 3, "residual": 0}] * 2}, "ISO 8601"),
    ],
)
def test_a_monitor_study_that_cannot_be_judged(fields: dict[str, Any], words: str) -> None:
    found = check_study({**_study([0.0] * 100), **encode(fields)})
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


def test_only_a_measured_record_carries_it() -> None:
    assert fits("monitor", "experimental_validation", "experimental") is None
    assert fits("monitor", "experimental_validation", "manufactured_universe") is not None
    assert fits("monitor", "code_test", "none") is not None
