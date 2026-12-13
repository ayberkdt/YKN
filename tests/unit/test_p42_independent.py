"""ADR-0012 helpers of benchmarks/uncertis_trace.py: edit file and verdict."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _pilot() -> Any:
    spec = importlib.util.spec_from_file_location(
        "uncertis_trace_p42", ROOT / "benchmarks" / "uncertis_trace.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pilot = _pilot()
ROW = {"edit_id": "I01", "path": "src/a.py", "symbol": "a.f", "old": "x", "new": "y", "note": "n"}


def _write(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "edits.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_edit_file_round_trip(tmp_path: Path) -> None:
    edits = pilot.load_edits(_write(tmp_path, {"author": "a", "edits": [ROW]}))
    assert [e.edit_id for e in edits] == ["I01"]
    assert edits[0].symbol == "a.f"


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ({"edits": [ROW]}, "author"),
        ({"author": "a", "edits": []}, "non-empty list"),
        ({"author": "a", "edits": [{**ROW, "extra": "1"}]}, "exactly the fields"),
        ({"author": "a", "edits": [{**ROW, "new": "x"}]}, "the same"),
        ({"author": "a", "edits": [{**ROW, "note": ""}]}, "non-empty string"),
        ({"author": "a", "edits": [ROW, ROW]}, "repeat"),
    ],
)
def test_bad_edit_files_are_refused(tmp_path: Path, data: object, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        pilot.load_edits(_write(tmp_path, data))


def test_the_template_is_not_a_valid_edit_file() -> None:
    template = ROOT / "benchmarks" / "p42_independent_edits.template.json"
    with pytest.raises(ValueError, match="instructions"):
        pilot.load_edits(template)  # it carries 'instructions'; edits must be written


def _totals(tp: int, fn: int, fp: int, tn: int) -> dict[str, dict[str, int]]:
    return {"static_revision.flagged.outputs": {"tp": tp, "fn": fn, "fp": fp, "tn": tn}}


@pytest.mark.parametrize(
    ("counts", "verdict"),
    [
        ((18, 2, 30, 30), "meets ADR-0012"),  # 10 % missed, 50 % false alarms: both at the limit
        ((17, 3, 30, 30), "fails ADR-0012"),  # 15 % missed
        ((20, 0, 31, 29), "fails ADR-0012"),  # false alarms above half
        ((15, 2, 47, 13), "fails ADR-0012"),  # the 13 December 2026 numbers
        ((0, 0, 5, 5), "undecided"),
    ],
)
def test_adr_0012_verdict(counts: tuple[int, int, int, int], verdict: str) -> None:
    assert pilot.adr_0012_verdict(_totals(*counts))["verdict"].startswith(verdict)


def test_verdict_needs_the_static_variant() -> None:
    assert pilot.adr_0012_verdict({})["verdict"].startswith("not measured")
