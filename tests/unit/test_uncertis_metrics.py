"""Synthetic accounting tests. No answers or private rubric are needed."""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path
from typing import Any

import pytest

BENCH = Path(__file__).resolve().parents[2] / "benchmarks"
metrics = runpy.run_path(str(BENCH / "uncertis_metrics.py"))
measure = metrics["measure"]


def events(correct: int = 1) -> list[dict[str, Any]]:
    return [
        {"id": "opaque"},
        dict(
            ok="answer",
            seconds=6,
            retrieval_s=1,
            usage=dict(input_tokens=10, cached_input_tokens=8, output_tokens=2),
        ),
        dict(
            ok="grade",
            seconds=4,
            correct=correct,
            usage=dict(input_tokens=7, cached_input_tokens=0, output_tokens=1),
        ),
    ]


def test_usage_counts_cache_once_and_retrieval_once() -> None:
    history = events()
    history.insert(1, dict(failed="answer", seconds=2))
    row = measure(history)
    assert row["answer_tokens"] == 12
    assert row["all_tokens"] == 20
    assert row["e2e_s"] == 12
    assert row["answer_failed_attempts"] == 1
    assert "opaque" not in json.dumps(row)


def test_invalid_counter_or_incomplete_timing_fails() -> None:
    history = events()
    with pytest.raises(ValueError, match="stage"):
        measure(history[:2])
    with pytest.raises(ValueError, match="nonbinary"):
        measure(events(2))
    history[1]["usage"]["cached_input_tokens"] = 11
    with pytest.raises(ValueError, match="accounting"):
        measure(history)
    history = events()
    history[2]["seconds"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        measure(history)


def test_paired_direction_disagreement_and_exact_test() -> None:
    old = [measure(events(0)) for _ in range(6)]
    new = [measure(events(1)) for _ in range(6)]
    for row in new:
        row["answer_tokens"] += 3
    result = metrics["paired"](old, new)
    assert result["new_only_correct"] == 6
    assert result["old_only_correct"] == 0
    assert result["exact_mcnemar_p"] == pytest.approx(0.03125)
    assert result["answer_tokens"]["mean_delta_ci95"] == [3, 3]
    assert result["answer_tokens"]["change_pct"] == 25
    assert metrics["summary"](old)["mean_answer_tokens_when_correct"] is None


def test_duplicate_blind_id_cannot_count_twice(tmp_path: Path) -> None:
    run = tmp_path / "ab-run"
    run.mkdir()
    design = {"design": [[f"{i:02d}", "old", "new"] for i in range(1, 25)]}
    (tmp_path / "ab-registration.json").write_text(json.dumps(dict(design=design)))
    (tmp_path / "ab-import-old.sec").write_text("1")
    (tmp_path / "ab-import-old.json").write_text(json.dumps(dict(catalog_digest="same")))
    for qid in ("01", "02"):
        (run / f"{qid}-old.json").write_text(
            json.dumps(dict(question_id=qid, arm="old", events=events()))
        )
    with pytest.raises(ValueError, match="assignment"):
        metrics["report"](tmp_path)


def test_published_replay_totals_and_pair_counts() -> None:
    doc = json.loads((BENCH / "uncertis_replay_20261213.json").read_text(encoding="utf8"))
    for name in ("context", "runner"):
        file = BENCH / ("uncertis_context.py" if name == "context" else "uncertis_replay.py")
        # Hash the registered source from this revision, independent of checkout EOL.
        source = file.read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(source).hexdigest() == doc["protocol"][name + "_sha256"]
    delta = doc["new_minus_old"]
    assert (
        sum(
            delta[k]
            for k in ("both_correct", "old_only_correct", "new_only_correct", "neither_correct")
        )
        == doc["questions"]
    )
    for name, arm in doc["arms"].items():
        totals = arm["totals"]
        assert totals["correct"] == delta["both_correct"] + delta[name + "_only_correct"]
        for stage in ("answer", "grade"):
            assert totals[stage + "_tokens"] == (
                totals[stage + "_input_tokens"] + totals[stage + "_output_tokens"]
            )
        times = arm["timing"]
        assert times["e2e_s"]["total"] == pytest.approx(
            times["answer_s"]["total"] + times["grade_s"]["total"], abs=2e-6
        )
    for metric in ("answer_tokens", "grade_tokens", "all_tokens", "correct"):
        assert delta[metric]["delta_total"] == (
            doc["arms"]["new"]["totals"][metric] - doc["arms"]["old"]["totals"][metric]
        )
