"""E1 runner: preregistration gate, arm A retrieval and the decision rule, offline."""

from __future__ import annotations

import ast
import json
import math
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[2] / "benchmarks"
sys.path.insert(0, str(BENCH))

import e1_replay  # noqa: E402
import repository_context  # noqa: E402


def test_the_committed_preregistration_is_not_yet_approved() -> None:
    with pytest.raises(PermissionError, match="not approved"):
        e1_replay.load_preregistration()


def test_an_approved_preregistration_must_pin_question_files(tmp_path: Path) -> None:
    doc = json.loads(e1_replay.PREREG.read_text(encoding="utf-8"))
    doc.update(status="approved", approved_by="Owner")
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = e1_replay.load_preregistration(path)
    q = tmp_path / "q.py"
    q.write_text("QUESTIONS = []\n", encoding="utf-8")
    with pytest.raises(PermissionError, match="does not pin"):
        e1_replay.check_questions(loaded, q, q)
    loaded["question_files_sha256"] = {"public": "0" * 64, "transfer": "0" * 64}
    with pytest.raises(ValueError, match="differs"):
        e1_replay.check_questions(loaded, q, q)


def test_the_judge_may_not_live_inside_the_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("YKN_E1_JUDGE", str(e1_replay.ROOT / ".ykn" / "judge.py"))
    with pytest.raises(PermissionError, match="outside the repository"):
        e1_replay.judge_path()
    monkeypatch.delenv("YKN_E1_JUDGE")
    with pytest.raises(PermissionError, match="YKN_E1_JUDGE"):
        e1_replay.judge_path()


def test_repository_arm_ranks_by_the_query_and_respects_the_budget(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "orbit.py").write_text(
        "def semi_major_axis_gradient(state):\n    '''Vis-viva gradient.'''\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("Unrelated words about cooking.\n", encoding="utf-8")
    (tmp_path / ".ykn").mkdir()
    (tmp_path / ".ykn" / "key.md").write_text("semi major axis answer key\n", encoding="utf-8")
    picked = repository_context.select(tmp_path, "semi major axis gradient", 3200)
    assert [p["path"] for p in picked] == ["src/orbit.py"]  # .ykn is never searched
    assert repository_context.select(tmp_path, "semi major axis gradient", 5) == []


def _events(correct: int, tokens: int) -> list[dict[str, object]]:
    usage = {"input_tokens": tokens, "output_tokens": 0}
    return [{"id": "x"}, {"ok": "answer", "usage": usage}, {"ok": "grade", "correct": correct}]


def _doc() -> dict[str, object]:
    doc = json.loads(e1_replay.PREREG.read_text(encoding="utf-8"))
    doc["replications"] = 1
    doc["seeds"] = [1]
    return doc


def test_decision_rule_reports_no_signal_when_ykn_is_worse() -> None:
    ids = [f"H{i:02}" for i in range(1, 13)]
    trials = {}
    for i, q in enumerate(ids):
        trials[(q, "A_repository", 0)] = _events(1, 1000)
        trials[(q, "D_ykn", 0)] = _events(int(i % 3 == 0), 900)
    result = e1_replay.analyse(_doc(), trials, ids)
    assert result["decision"] == "no_signal"
    assert result["majority_only_correct"] == {"A_repository": 8, "D_ykn": 0}


def test_decision_rule_reports_signal_for_equal_accuracy_and_fewer_tokens() -> None:
    ids = [f"H{i:02}" for i in range(1, 13)]
    trials = {}
    for q in ids:
        trials[(q, "A_repository", 0)] = _events(1, 1000)
        trials[(q, "D_ykn", 0)] = _events(1, 700)
    result = e1_replay.analyse(_doc(), trials, ids)
    assert result["decision"] == "signal"
    assert result["relative_answer_token_change_ci95"] == [-0.3, -0.3]


def test_both_arms_receive_the_preregistered_context_budget() -> None:
    row = ("01", "op", "conditions", "question?")
    for budget in (1500, 3200):
        for arm in e1_replay.ARMS:
            command = e1_replay.retrieval_command(arm, Path("snap"), row, budget)
            assert command[-1] == str(budget)
    focused = e1_replay.retrieval_command("D_ykn", Path("snap"), row, 1500)
    assert Path(focused[0]).name == "focused_context.py"
    assert "3200" not in focused


def test_focused_context_requires_the_budget_argument() -> None:
    tree = ast.parse((BENCH / "focused_context.py").read_text(encoding="utf-8"))
    main = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "main")
    assert [a.arg for a in main.args.args][-1] == "budget"
    assert not main.args.defaults
    assert "3200" not in (BENCH / "focused_context.py").read_text(encoding="utf-8")


_RULE = {"non_inferiority_margin_accuracy": -0.05, "token_reduction_required": -0.10}


@pytest.mark.parametrize(
    ("acc_ci", "tok_ci", "p", "d_only", "a_only", "expected"),
    [
        ([-0.4, -0.1], [0.0, 0.1], 0.5, 0, 5, "no_signal"),  # accuracy clearly worse
        ([-0.02, 0.1], [-0.3, -0.2], 0.5, 1, 1, "signal"),  # non-inferior and fewer tokens
        ([-0.4, 0.4], [0.0, 0.1], 0.01, 6, 0, "signal"),  # Holm-adjusted McNemar, D better
        ([-0.4, 0.4], [0.0, 0.1], 0.01, 0, 6, "inconclusive"),  # significant but D worse
        ([-0.05, 0.05], [-0.04, 0.06], 0.5, 1, 1, "no_signal"),  # both tight around zero
        ([-0.05, 0.05], [-0.5, 0.6], 0.5, 1, 1, "inconclusive"),  # tokens interval wide
        ([-0.05, 0.05], [0.12, 0.30], 0.5, 1, 1, "inconclusive"),  # tokens interval excludes zero
        ([-0.05, 0.05], [math.nan, math.nan], 0.5, 1, 1, "inconclusive"),  # tokens unknown
        ([-0.3, 0.3], [-0.04, 0.06], 0.5, 1, 1, "inconclusive"),  # accuracy interval wide
        ([0.02, 0.2], [0.0, 0.1], 0.5, 1, 1, "inconclusive"),  # accuracy interval excludes zero
    ],
)
def test_decide_covers_every_branch(
    acc_ci: list[float], tok_ci: list[float], p: float, d_only: int, a_only: int, expected: str
) -> None:
    assert e1_replay.decide(acc_ci, tok_ci, p, d_only, a_only, _RULE) == expected
