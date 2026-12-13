"""Public aggregate projection and consistency checks."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[2] / "benchmarks"
compare = runpy.run_path(str(BENCH / "agent_comparison.py"))["compare"]


def test_projection_preserves_only_aggregate_measures() -> None:
    arm = dict(
        fully_correct=1,
        quality_points=2,
        input_tokens=9,
        cached_input_tokens=6,
        output_tokens=1,
        tokens_total=10,
        median_turn_seconds=3,
        extra="omit",
    )
    pair = dict(
        both_correct=1,
        ykn_only_correct=0,
        repository_only_correct=0,
        ykn_minus_repository_mean_token_delta=-2,
        mcnemar_exact_p=1,
        ykn_minus_repository_mean_token_ci95=[-3, -1],
        ykn_minus_repository_fully_correct_rate_ci95=[0, 0],
        ykn_minus_repository_mean_quality_ci95=[0, 0],
    )
    report = dict(
        pairs=1,
        arms=dict(repository=arm, ykn=dict(arm, input_tokens=7, tokens_total=8)),
        paired=pair,
    )
    result = compare(report, three_way=False)
    assert "omit" not in json.dumps(result)
    assert result["paired"]["ykn_vs_repository"]["savings_pct"] == 20
    pair["both_correct"] = 0
    with pytest.raises(ValueError, match="paired counts"):
        compare(report, three_way=False)
    arm["cached_input_tokens"] = 10
    with pytest.raises(ValueError, match="inconsistent"):
        compare(report, three_way=False)


def test_published_aggregate_deltas_are_reproducible() -> None:
    doc = json.loads((BENCH / "uncertis_agent_aggregates.json").read_text(encoding="utf8"))
    assert set(doc["experiments"]) == {"expanded-blind", "three-way-blind"}
    for experiment in doc["experiments"].values():
        for key, result in experiment["paired"].items():
            treatment, baseline = (experiment["arms"][k] for k in key.split("_vs_"))
            assert result["tokens_saved"] == baseline["tokens_total"] - treatment["tokens_total"]
            assert (
                result["fully_correct_delta"]
                == treatment["fully_correct"] - baseline["fully_correct"]
            )
            assert result["median_turn_delta_seconds"] == pytest.approx(
                treatment["median_turn_seconds"] - baseline["median_turn_seconds"], abs=1e-6
            )
