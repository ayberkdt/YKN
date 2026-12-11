"""``ykn workflow list|show|plan`` end to end (ROADMAP P5.2).

Templates are package data; the plan names candidates from the catalog and
never runs a step.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import ENVELOPE_FIELDS, ExitCode, main

ORBIT = "orbit.covariance_frame_propagation"
UQ = "uq.calibration_to_quantity"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main([*argv, "--json"])
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    assert document["truncated"] is (document["next_cursor"] is not None)
    return code, document


@pytest.fixture
def empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text("[tool.ykn]\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_list_with_pagination(empty: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run(capsys, "workflow", "list")
    assert code == ExitCode.OK
    assert [t["template_id"] for t in doc["templates"]] == [ORBIT, UQ]
    code, first = run(capsys, "workflow", "list", "--limit", "1")
    assert [t["template_id"] for t in first["templates"]] == [ORBIT]
    code, second = run(capsys, "workflow", "list", "--limit", "1", "--cursor", first["next_cursor"])
    assert [t["template_id"] for t in second["templates"]] == [UQ]
    assert second["next_cursor"] is None
    code, bad = run(capsys, "workflow", "list", "--cursor", "w1.1.0000000000000000")
    assert (code, bad["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_cursor")


def test_show_and_plan_without_catalog(empty: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run(capsys, "workflow", "show", ORBIT)
    assert code == ExitCode.OK
    assert doc["template"]["template_id"] == ORBIT
    code, doc = run(capsys, "workflow", "show", "no.such_template")
    assert code == ExitCode.USAGE_ERROR
    code, doc = run(capsys, "workflow", "plan", ORBIT)
    assert code == ExitCode.OK
    assert doc["plan"]["status"] == "blocked"
    assert doc["plan"]["executed"] is False
    assert any("no code catalog" in w for w in doc["warnings"])
    known = empty / "known.json"
    known.write_text('{"A.rotation_epoch_matches": "pass"}', encoding="utf-8")
    code, doc = run(capsys, "workflow", "plan", ORBIT, "--known", str(known))
    assert all(
        n["condition_id"] != "A.rotation_epoch_matches" for n in doc["plan"]["assessment_nodes"]
    )
    known.write_text('{"A.rotation_epoch_matches": "perhaps"}', encoding="utf-8")
    code, doc = run(capsys, "workflow", "plan", ORBIT, "--known", str(known))
    assert code == ExitCode.USAGE_ERROR
    assert main(["workflow", "plan", UQ]) == ExitCode.OK
    assert "nothing was run" in capsys.readouterr().out
