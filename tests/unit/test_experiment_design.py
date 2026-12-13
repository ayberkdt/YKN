"""Experiment planning by expected information gain per cost (external review P4).

The information values are checked against a second formula written here
(prior entropy minus expected posterior entropy), not against the module's
own sum.
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
from typing import Any

import pytest

from ykn.experimental.cli import main
from ykn.experimental.design import (
    MAX_TESTS_PER_HYPOTHESIS,
    design_problems,
    mutual_information,
    parse_design,
    plan_experiments,
    sensitivity,
)


def entropy(p: float) -> float:
    return sum(-q * math.log2(q) for q in (p, 1.0 - p) if q > 0)


def by_posterior(prior: float, tests: list[tuple[float, float]]) -> float:
    """H(H) - E[H(H | outcomes)], an independent route to the same quantity."""
    expected = 0.0
    for outcome in itertools.product((True, False), repeat=len(tests)):
        lt = math.prod(a if o else 1 - a for o, (a, _) in zip(outcome, tests, strict=True))
        lf = math.prod(b if o else 1 - b for o, (_, b) in zip(outcome, tests, strict=True))
        marginal = prior * lt + (1 - prior) * lf
        if marginal > 0:
            expected += marginal * entropy(prior * lt / marginal)
    return entropy(prior) - expected


@pytest.mark.parametrize(
    ("prior", "tests"),
    [
        (0.5, [(0.9, 0.2)]),
        (0.3, [(0.95, 0.05), (0.7, 0.4)]),
        (0.8, [(0.6, 0.5), (0.6, 0.5), (0.99, 0.01)]),
        (0.01, [(1.0, 0.0)]),
    ],
)
def test_mutual_information_agrees_with_the_posterior_formula(
    prior: float, tests: list[tuple[float, float]]
) -> None:
    assert mutual_information(prior, tests) == pytest.approx(by_posterior(prior, tests), abs=1e-12)


def test_limits_of_mutual_information() -> None:
    assert mutual_information(0.5, [(1.0, 0.0)]) == pytest.approx(1.0)
    assert mutual_information(0.5, [(0.7, 0.7)]) == pytest.approx(0.0, abs=1e-15)
    assert mutual_information(1.0, [(0.9, 0.1)]) == pytest.approx(0.0, abs=1e-15)
    # A perfect test already settles H: a second one adds nothing.
    assert mutual_information(0.5, [(1.0, 0.0), (1.0, 0.0)]) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="at most"):
        mutual_information(0.5, [(0.9, 0.1)] * (MAX_TESTS_PER_HYPOTHESIS + 1))


def design(**overrides: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema_version": "1",
        "unit": "cpu_h",
        "hypotheses": [
            {"id": "H1", "prior": 0.5, "claims": ["pkg.m.a#exact"]},
            {"id": "H2", "prior": 0.5},
            {"id": "H3", "prior": 1.0},
        ],
        "experiments": [
            {"id": "cheap", "cost": 1, "tests": [_t("H1", 0.9, 0.1)]},
            {"id": "costly", "cost": 10, "tests": [_t("H1", 1.0, 0.0), _t("H2", 1.0, 0.0)]},
            {"id": "repeat", "cost": 1, "tests": [_t("H1", 0.9, 0.1)]},
            {"id": "settled", "cost": 1, "tests": [_t("H3", 0.9, 0.1)]},
            {"id": "blind", "cost": 1, "tests": [_t("H2", 0.5, 0.5)]},
            {"id": "old", "cost": 1, "tests": [_t("H2", 0.9, 0.1)], "done": True},
        ],
    }
    document.update(overrides)
    return document


def _t(h: str, a: float, b: float) -> dict[str, Any]:
    return {"hypothesis": h, "p_pass_if_true": a, "p_pass_if_false": b}


def test_plan_ranks_by_gain_per_cost_and_lists_redundant() -> None:
    plan = plan_experiments(parse_design(design()))
    assert [r["experiment_id"] for r in plan["ranking"]] == ["cheap", "repeat", "costly"]
    single = 1 - entropy(0.9)  # one 0.9/0.1 test of a fair hypothesis
    assert plan["ranking"][0]["gain_bits"] == pytest.approx(single, abs=1e-9)
    assert plan["ranking"][0]["claims"] == ["pkg.m.a#exact"]
    assert {r["experiment_id"]: r["reason"] for r in plan["redundant"]} == {
        "settled": "no information on its own",
        "blind": "no information on its own",
        "old": "done",
    }
    assert plan["prior_entropy_bits"] == pytest.approx(2.0)


def test_greedy_plan_uses_joint_gain_and_the_budget() -> None:
    plan = plan_experiments(parse_design(design()), budget=2)
    assert [s["experiment_id"] for s in plan["plan"]] == ["cheap", "repeat"]
    joint = by_posterior(0.5, [(0.9, 0.1), (0.9, 0.1)])
    assert plan["plan_gain_bits"] == pytest.approx(joint, abs=1e-9)
    # The repeat adds less than its gain on its own.
    assert plan["plan"][1]["marginal_gain_bits"] < plan["ranking"][1]["gain_bits"]
    assert plan["left_out"] == ["costly"]
    unbounded = plan_experiments(parse_design(design()))
    assert unbounded["plan_gain_bits"] == pytest.approx(2.0, abs=1e-9)  # costly settles both


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema_version": "2"}, "schema_version"),
        ({"budget": -1}, "budget"),
        ({"hypotheses": [{"id": "H1", "prior": 1.5}]}, "prior"),
        ({"hypotheses": [{"id": "H1", "prior": 0.5}, {"id": "H1", "prior": 0.5}]}, "duplicate"),
        ({"experiments": [{"id": "e", "cost": 0, "tests": [_t("H1", 0.5, 0.5)]}]}, "cost"),
        ({"experiments": [{"id": "e", "cost": 1, "tests": [_t("H9", 0.5, 0.5)]}]}, "no hypothesis"),
        (
            {"experiments": [{"id": "e", "cost": 1, "tests": [_t("H1", 0.9, 0.1)] * 2}]},
            "tested twice",
        ),
        (
            {"experiments": [{"id": "e", "cost": 1, "tests": [_t("H1", float("nan"), 0.1)]}]},
            "[0, 1]",
        ),
        (
            {
                "experiments": [
                    {"id": f"e{i}", "cost": 1, "tests": [_t("H1", 0.9, 0.1)]}
                    for i in range(MAX_TESTS_PER_HYPOTHESIS + 1)
                ]
            },
            "at most",
        ),
    ],
)
def test_design_problems(change: dict[str, Any], message: str) -> None:
    problems = design_problems(design(**change))
    assert any(message in p for p in problems), problems
    with pytest.raises(ValueError, match=r"\$"):
        parse_design(design(**change))


def two(a: tuple[float, float], b: tuple[float, float]) -> dict[str, Any]:
    return {
        "schema_version": "1",
        "budget": 1,
        "hypotheses": [{"id": "H1", "prior": 0.5}, {"id": "H2", "prior": 0.5}],
        "experiments": [
            {"id": "A", "cost": 1, "tests": [_t("H1", *a)]},
            {"id": "B", "cost": 1, "tests": [_t("H2", *b)]},
        ],
    }


def test_a_clear_choice_is_stable() -> None:
    result = sensitivity(parse_design(two((1.0, 0.0), (0.6, 0.4))))
    assert result["stable"] is True
    assert result["changes"] == []
    low, high = result["plan_gain_bits_range"]
    assert low < 1.0 == high  # a noisier A gains less, never more than one bit


def test_a_near_tie_is_reported_with_the_parameter_that_flips_it() -> None:
    # A: 1 - h(0.9) = 0.531 bits; B: 1 - h(0.88) = 0.471 bits. A at 0.8/0.1 gives 0.397.
    result = sensitivity(parse_design(two((0.9, 0.1), (0.88, 0.12))))
    assert result["stable"] is False
    flips = {(c["parameter"], c["direction"]): c["plan"] for c in result["changes"]}
    assert flips[("p_pass_if_true A/H1", "-")] == ["B"]
    with pytest.raises(ValueError, match="delta"):
        sensitivity(parse_design(two((0.9, 0.1), (0.88, 0.12))), delta=0.0)


def test_a_flip_only_two_moves_together_cause_is_a_joint_change() -> None:
    # A: 1 - h(0.93) = 0.634 bits, B: 1 - h(0.9) = 0.531. Either A rate moved by
    # 0.05 alone leaves A at 0.551; both together (0.88/0.12) give 0.471 < B.
    result = sensitivity(parse_design(two((0.93, 0.07), (0.9, 0.1))), delta=0.05)
    assert result["changes"] == []
    assert result["stable"] is False
    pairs = {tuple(map(tuple, j["parameters"])): j["plan"] for j in result["joint_changes"]}
    assert pairs[(("p_pass_if_true A/H1", "-"), ("p_pass_if_false A/H1", "+"))] == ["B"]
    assert result["pairs_checked"] == 60
    assert result["truncated"] is False
    low, high = result["plan_gain_bits_range"]
    assert low == pytest.approx(1 - entropy(0.9), abs=1e-6)
    assert high == pytest.approx(1 - entropy(0.98), abs=1e-6)


def test_cli_design_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "design.json"
    path.write_text(json.dumps(design(budget=2)), encoding="utf-8")
    assert main(["design", "plan", str(path), "--json"]) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["experimental"] is True
    assert [s["experiment_id"] for s in response["plan"]["plan"]] == ["cheap", "repeat"]
    assert main(["design", "plan", str(path), "--budget", "100"]) == 0
    text = capsys.readouterr().out
    assert "plan 3: costly" in text  # greedy: the cheap ones first
    assert "a gain is not evidence" in text
    assert "stable:" in text or "sensitive:" in text
    path.write_text(json.dumps(design(schema_version="9")), encoding="utf-8")
    assert main(["design", "plan", str(path)]) == 2
    assert main(["design", "plan", str(path), "--budget", "0"]) == 2
    path.write_text(json.dumps(design()), encoding="utf-8")
    assert main(["design", "plan", str(path), "--sensitivity", "0.9"]) == 2
