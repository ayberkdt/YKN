"""The Uncertis trace pilot end to end (benchmarks/uncertis_trace.py; ROADMAP P4.2, P7.1).

The script needs the real Uncertis tree; without it these tests are skipped
with the reason. The tree is only read: the script copies it into a
temporary directory, runs the orbit workflow plainly and through
``ScientificSession`` and must report bit-identical outputs. The edit pilot
(minutes of re-execution) is not run here; the committed report of that run
is checked for internal consistency instead, which needs no Uncertis tree.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks" / "uncertis_trace.py"
COMMITTED = ROOT / "benchmarks" / "uncertis_trace_20261213.json"
COMMITTED_STATIC = ROOT / "benchmarks" / "uncertis_trace_static_20261213.json"
ORBIT = "src/uncertis/engineering/aerospace/orbit_uncertainty.py"
ORACLE = "tests/test_aerospace_orbit_uncertainty.py"


def _uncertis() -> Path | None:
    """The same search as the script: ``YKN_UNCERTIS_ROOT`` or ``.venv/uncertis``."""
    candidates = [os.environ.get("YKN_UNCERTIS_ROOT"), str(ROOT / ".venv" / "uncertis")]
    if ROOT.parent.name == "worktrees" and ROOT.parent.parent.name == ".claude":
        candidates.append(str(ROOT.parents[2] / ".venv" / "uncertis"))
    for item in candidates:
        if item and (Path(item) / ORBIT).is_file() and (Path(item) / ORACLE).is_file():
            return Path(item).resolve()
    return None


UNCERTIS = _uncertis()
needs_uncertis = pytest.mark.skipif(
    UNCERTIS is None,
    reason="Uncertis source tree not found (set YKN_UNCERTIS_ROOT); the pilot runs real code",
)


def _snapshot(root: Path) -> dict[str, str]:
    """Digests of the Uncertis files the pilot reads, plus any bytecode cache it may leave."""
    names = [ORBIT, ORACLE, "science/ykn/contracts.json", "science/ykn/cases.json"]
    out = {n: hashlib.sha256((root / n).read_bytes()).hexdigest() for n in names}
    out["__pycache__"] = str(sorted(p.as_posix() for p in (root / "src").rglob("__pycache__")))
    return out


@pytest.fixture(scope="module")
def report(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    assert UNCERTIS is not None
    base = tmp_path_factory.mktemp("uncertis-trace")
    output = base / "report.json"
    before = _snapshot(UNCERTIS)
    done = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--uncertis",
            str(UNCERTIS),
            "--work",
            str(base / "work"),
            "--catalog",
            "subset",
            "--repeats",
            "1",
            "--edits",
            "none",
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    assert _snapshot(UNCERTIS) == before, "the Uncertis tree must only be read"
    document: dict[str, Any] = json.loads(output.read_text(encoding="utf-8"))
    return document


@needs_uncertis
def test_traced_outputs_are_bit_identical(report: dict[str, Any]) -> None:
    identity = report["bit_identity"]
    assert identity["identical"] is True
    assert list(identity["outputs"]) == report["workflow"]["outputs"]
    assert all(identity["outputs"].values())
    assert identity["plain_digest"] == identity["traced_digest"]


@needs_uncertis
def test_report_is_well_formed(report: dict[str, Any]) -> None:
    for key in ("python", "platform", "uncertis", "workflow", "usability", "trace", "lineage"):
        assert key in report
    assert report["uncertis"]["catalog"]["mode"] == "subset"
    # those of the pilot of 13 December 2026; Uncertis has registered more in these files since
    pilot = json.loads((SCRIPT.parent / "uncertis_trace_20261213.json").read_text("utf-8"))
    methods = pilot["uncertis"]["catalog"]["methods"]
    assert len(methods) == 7
    assert set(methods) <= set(report["uncertis"]["catalog"]["methods"])
    trace = report["trace"]
    executed = report["lineage"]["recorded_catalog"]["executed"]
    assert trace["operations"] == executed["structure"]["operations"] == executed["operations"]
    assert trace["events_by_kind"]["output"] == len(report["workflow"]["outputs"])
    for name in report["workflow"]["outputs"]:
        row = report["lineage"]["recorded_catalog"][name]
        assert isinstance(row["trace_complete"], bool)
        assert row["reasons"] == sorted(row["reasons"])
        assert row["trace_complete"] == (not row["reasons"])
        assert set(row["methods"]) <= set(executed["methods"])
        assert row["structure"]["operations"] <= executed["structure"]["operations"]
    usability = report["usability"]
    assert usability["lines_kept"] <= min(usability["plain_lines"], usability["traced_lines"])
    assert usability["session_calls_in_source"]["apply"] > 0
    timing = report["overhead"]
    assert timing["repeats"] == 1
    assert timing["plain"]["median_s"] > 0
    assert timing["traced"]["median_s"] > 0
    assert set(report["hidden_calls"]["missing_from_lineage"]["recorded_catalog"]) == {
        *report["workflow"]["outputs"],
        "executed",
    }
    assert report["impact"] is None


@pytest.mark.parametrize("path", [COMMITTED, COMMITTED_STATIC], ids=lambda p: p.stem)
def test_committed_report_is_consistent(path: Path) -> None:
    """The committed runs: bit identity held, and every score cell adds up to its results."""
    if not path.is_file():
        pytest.skip(f"{path.name} not present")
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["bit_identity"]["identical"] is True
    assert document["overhead"]["repeats"] >= 11
    impact = document["impact"]
    outputs, claims = impact["graph"]["outputs"], impact["graph"]["claims"]
    for row in impact["edits"]:
        for variant in row["variants"].values():
            for mode in ("flagged", "reached"):
                for kind, nodes in (("outputs", outputs), ("claims", claims)):
                    cell = variant[mode][kind]
                    counted = cell["tp"] + cell["fn"] + cell["fp"] + cell["tn"]
                    assert counted + len(cell["no_ground_truth"]) == len(nodes)
                    assert cell["fn"] == len(cell["misses"])
                    assert cell["fp"] == len(cell["false_alarms"])
        assert set(row["outputs_changed"]) <= set(outputs)


def test_committed_static_report_compares_the_same_edits() -> None:
    """The static run scores four variants on one ground truth; totals add up per variant."""
    if not COMMITTED_STATIC.is_file():
        pytest.skip(f"{COMMITTED_STATIC.name} not present")
    impact = json.loads(COMMITTED_STATIC.read_text(encoding="utf-8"))["impact"]
    variants = ("revision", "symbol", "static_revision", "static_symbol")
    assert impact["static"] is not None
    for row in impact["edits"]:
        assert tuple(row["variants"]) == variants
    for variant in variants:
        for mode in ("flagged", "reached"):
            for kind in ("outputs", "claims"):
                total = impact["totals"][f"{variant}.{mode}.{kind}"]
                for key in ("tp", "fn", "fp", "tn"):
                    cells = [row["variants"][variant][mode][kind][key] for row in impact["edits"]]
                    assert total[key] == sum(cells)
