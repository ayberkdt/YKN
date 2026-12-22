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


def test_the_alarm_is_the_first_step_the_definition_gives() -> None:
    """The sum over all starting points written out: S = sum_i sum_k prod(factor_i(z_k..z_n))."""
    rng = random.Random(7)
    factors = 2 * len(SHIFTS) + len(SPREADS)
    late = 0
    for _ in range(120):
        bias, run = rng.choice([0.0, 0.3, 1.0]), rng.choice([10.0, 80.0, 1000.0])
        stream = [rng.gauss(rng.choice([0.0, 1.2, -1.2]), 1.0) for _ in range(40)]
        first = None
        for n in range(len(stream)):
            total = 0.0
            for i in range(factors):
                product = 1.0
                for k in range(n, -1, -1):  # the change began at k
                    product *= math.exp(_logs(stream[k], bias)[i][1])
                    total += product
            if total >= run * factors:
                first = n
                break
        alarm = watch(stream, bias, run)
        assert (alarm and alarm["step"]) == first
        late += first is not None and first > 3
    assert late > 30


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
    half = _half(5)
    said = f"after 5 steps the mean residual lies in [{-half:.4g}, {half:.4g}], not shown to be"
    assert said in found["reasons"][0]
    assert found["values"]["false_alarm_probability"] == 5 / 2000
    assert check_study(_study([0.0] * 50, false_alarm_run=10))["values"][
        "false_alarm_probability"
    ] == pytest.approx(1.0)


def test_the_verdict_does_not_depend_on_the_unit_of_the_residual() -> None:
    rng = random.Random(4)
    drifting = [rng.gauss(0.0, 1.0) + (0.0 if i < 60 else 2.0) for i in range(120)]
    metres = check_study(_study(drifting))
    millimetres = check_study(_study([1024 * r for r in drifting], sigma=1024.0, max_bias=1024.0))
    assert metres["values"]["alarm"] == millimetres["values"]["alarm"]
    assert metres["values"]["alarm"]["step"] > 60
    low, high = metres["values"]["interval"]
    assert millimetres["values"]["interval"] == pytest.approx([1024 * low, 1024 * high])


def test_a_gap_in_the_measurements_is_reported() -> None:
    # steps a day apart and a gap of at most one day allowed
    daily = check_study(_study([0.0] * 100, max_gap_days=1))
    assert daily["verdict"] == "verified"
    assert daily["values"]["from"] == START.isoformat()
    assert daily["values"]["last"] == (START + timedelta(days=99)).isoformat()
    study = _study([0.0] * 100)
    late = START + timedelta(days=130)
    study["steps"].append({"time": late.isoformat(), "residual": "0.0"})
    found = check_study(study)
    assert found["verdict"] == "not_verified"
    assert "no measurement for 31 days" in found["reasons"][0]
    assert found["values"]["longest_gap_days"] == 31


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


def test_one_condition_outside_puts_the_step_outside() -> None:
    steps = _study([0.0] * 100)["steps"]
    for i, step in enumerate(steps):
        # the ends of a range belong to it, and a range may be one value
        step["at"] = {"mach": (0.6, 0.9)[i % 2], "fuel": 7}
    domain: dict[str, Any] = {"mach": [0.6, 0.9], "fuel": [7, 7]}
    study = _study([0.0] * 100, steps=steps, domain=domain)
    assert check_study(study)["values"]["outside"] == 0
    steps[5]["at"]["fuel"] = 8
    steps[6]["at"] = {"mach": 0.95, "fuel": 7}
    assert check_study({**study, "steps": steps})["values"]["outside"] == 2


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
        ({"valid_days": 0}, "valid_days"),
        ({"max_gap_days": 0}, "max_gap_days"),
        ({"false_alarm_run": 0}, "positive"),
        ({"domain": {"mach": [0.9, 0.6]}}, "low <= high"),
        ({"domain": {"mach": [0.9]}}, "a low and a high value"),
        ({"domain": {"mach": 0.9}}, "a low and a high value"),
        ({"domain": {}}, "1 to 32 conditions"),
        ({"domain": [0.6, 0.9]}, "1 to 32 conditions"),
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
        (
            {"steps": [{"time": f"2026-01-0{day}", "residual": 0} for day in (1, 2, 2, 3)]},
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
