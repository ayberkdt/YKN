"""Repeat-aware paired analysis for the blind study (benchmarks/blind_analysis.py)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
from blind_analysis import analyse, questions_needed

ARMS = ("plain", "ykn")


def _rows(table: dict[str, tuple[list[int], list[int]]]) -> list[dict[str, Any]]:
    rows = []
    for question, (plain, ykn) in table.items():
        rows += [{"question": question, "arm": "plain", "correct": g} for g in plain]
        rows += [{"question": question, "arm": "ykn", "correct": g} for g in ykn]
    return rows


def test_planning_numbers() -> None:
    # a 10-point difference with 20 % discordant questions needs about 155 questions
    assert questions_needed(0.2, 0.1) == 155
    assert questions_needed(0.2, 0.125) < 100 < questions_needed(0.2, 0.12)
    with pytest.raises(ValueError, match="difference < discordant"):
        questions_needed(0.1, 0.2)


def test_a_question_counts_once_whatever_the_repeats() -> None:
    rows = _rows({"q1": ([0, 0, 0], [1, 1, 1]), "q2": ([1, 1, 1], [1, 1, 1])})
    found = analyse(rows, ARMS, repeats=3)
    assert found["questions"] == 2
    assert found["mean_difference"] == 0.5
    assert found["correct_rate"] == {"plain": 0.5, "ykn": 1.0}
    assert found["majority_vote"]["ykn_only"] == 1


def test_flips_between_repeats_are_reported() -> None:
    rows = _rows({"q1": ([0, 1, 0], [1, 1, 1]), "q2": ([1, 1, 1], [0, 1, 1])})
    found = analyse(rows, ARMS, repeats=3)
    assert found["flip_rate"] == {"plain": 0.5, "ykn": 0.5}
    low, high = found["difference_ci95"]
    assert low <= found["mean_difference"] <= high


def test_a_missing_run_is_an_error_not_a_zero() -> None:
    rows = _rows({"q1": ([0, 1], [1, 1, 1])})
    with pytest.raises(ValueError, match="without 3 repeats"):
        analyse(rows, ARMS, repeats=3)
    with pytest.raises(ValueError, match="same questions"):
        analyse(_rows({"q1": ([1], [1])})[:1], ARMS, repeats=1)
