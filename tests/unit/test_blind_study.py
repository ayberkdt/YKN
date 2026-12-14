"""Runner steps of the blind study (benchmarks/blind_study.py)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
from blind_analysis import analyse
from blind_study import blind, schedule, seal, unblind

ARMS = ("plain", "ykn")
QUESTIONS = [f"Q{n:03d}" for n in range(1, 11)]


def test_the_schedule_is_seeded_and_complete() -> None:
    runs = schedule(QUESTIONS, ARMS, repeats=3, seed=7)
    assert runs == schedule(QUESTIONS, ARMS, repeats=3, seed=7)
    assert runs != schedule(QUESTIONS, ARMS, repeats=3, seed=8)
    keys = Counter((r["question"], r["repeat"], r["arm"]) for r in runs)
    assert len(keys) == len(QUESTIONS) * 3 * 2
    assert set(keys.values()) == {1}
    assert [r["run"] for r in runs] == list(range(1, len(runs) + 1))
    # the arm that goes first is not always the same one
    first = {r["arm"] for i, r in enumerate(runs) if i % 2 == 0}
    assert first == set(ARMS)
    with pytest.raises(ValueError, match="repeat"):
        schedule(["Q1", "Q1"], ARMS, repeats=1, seed=1)


def test_the_packet_hides_the_arm_and_counts_answers_that_name_it() -> None:
    answers = [
        {"question": q, "arm": a, "repeat": r, "answer": f"answer {q} {r}"}
        for q in QUESTIONS[:3]
        for a in ARMS
        for r in (1, 2)
    ]
    answers[0]["answer"] = "ykn method search found it"
    packet, mapping, checks = blind(answers, seed=3)
    assert all(set(p) == {"item", "question", "answer"} for p in packet)
    assert checks["items"] == len(answers) == len({p["item"] for p in packet})
    leaked = {m["item"] for m in mapping if m["arm"] == "plain" and m["question"] == "Q001"}
    assert len(checks["answers_naming_ykn"]) == 1
    assert checks["answers_naming_ykn"][0] in leaked
    with pytest.raises(ValueError, match="answer repeats"):
        blind([*answers, answers[0]], seed=3)


def test_grades_join_back_into_analysable_rows() -> None:
    answers = [
        {"question": q, "arm": a, "repeat": r, "answer": "x"}
        for q in QUESTIONS[:4]
        for a in ARMS
        for r in (1, 2, 3)
    ]
    packet, mapping, _ = blind(answers, seed=11)
    arm_of = {m["item"]: m["arm"] for m in mapping}
    grades = [
        {"item": p["item"], "correct": int(arm_of[p["item"]] == "ykn"), "overclaim": 0}
        for p in packet
    ]
    rows = unblind(mapping, grades)
    found = analyse(rows, ARMS, repeats=3)
    assert found["correct_rate"] == {"plain": 0.0, "ykn": 1.0}
    with pytest.raises(ValueError, match="not graded"):
        unblind(mapping, grades[1:])
    with pytest.raises(ValueError, match="graded twice"):
        unblind(mapping, [*grades, grades[0]])
    with pytest.raises(ValueError, match="not 0 or 1"):
        unblind(mapping, [{**grades[0], "correct": 2}, *grades[1:]])


def test_seal_hashes_the_bytes(tmp_path: Path) -> None:
    file = tmp_path / "questions.json"
    file.write_bytes(b"[]")
    assert seal([file]) == {
        str(file): "sha256:4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"
    }
