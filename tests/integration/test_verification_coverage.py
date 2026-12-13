"""``ykn verification coverage|gaps|matrix`` end to end (ADR-0015, F1).

A claim targets dimensions 3 and 6 at 1 and 3 sigma. One test ran at 3
dimensions and 1 sigma, another at 6 dimensions and 3 sigma, and a certified
bound covers 6 dimensions for sigma in [0, 1]. The two tests must not combine
into 3 dimensions at 3 sigma: that scenario stays uncovered and is a gap. The
project is never imported.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.evidence.coverage import claim_coverage, scenarios
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision

CLAIM = "pkg.uq.rule#accurate"
MODULE = """from ykn import scientific_method

@scientific_method(
    "pkg.uq.rule",
    operation="uq.cubature",
    summary="a cubature rule",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.uq.rule#accurate", "proposition": "accurate",
         "requirement": {"kind": "code_test"}},
    ],
)
def rule(x):
    return x
"""
TARGET = {"dimension": {"points": [3, 6]}, "sigma": {"points": [1, 3]}}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["claims/*.claims.json"]\n', encoding="utf-8"
    )
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "uq.py").write_text(MODULE, encoding="utf-8")
    (tmp_path / "claims").mkdir()
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": "pkg.uq.rule"},
        "proposition": "accurate on the target scenarios",
        "scope": TARGET,
        "requirement": {"kind": "code_test"},
    }
    (tmp_path / "claims" / "rule.claims.json").write_text(json.dumps(claim), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _record(
    root: Path, kind: str, scope: dict[str, Any], outcome: str = "pass", stale: bool = False
) -> Evidence:
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(json.dumps([kind, scope, outcome]).encode(), "txt")
    revision = subject_revision(built.catalog["methods"][0])
    evidence = Evidence.create(
        claim_id=CLAIM,
        kind=kind,
        outcome=outcome,
        subject_revision="sha256:" + "0" * 64 if stale else revision,
        scope=scope,
        oracle={"kind": "none", "revision": None},
        artifact_uri=uri,
        artifact_digest=digest,
        trust="self_declared",
        producer="ci",
        reviewer=None,
        executed_at="2026-12-13T10:00:00Z",
    )
    log.record(evidence, reason="test", source="test", at=None)
    return evidence


def point(dimension: int, sigma: int) -> dict[str, Any]:
    return {"dimension": {"points": [dimension]}, "sigma": {"points": [sigma]}}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    capsys.readouterr()
    assert main(["verification", *argv, "--json"]) == ExitCode.OK
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    return document


def statuses(document: dict[str, Any]) -> dict[tuple[int, int], tuple[str, list[str]]]:
    (claim,) = document["claims"]
    return {
        (r["scenario"]["dimension"]["points"][0], r["scenario"]["sigma"]["points"][0]): (
            r["status"],
            r["forms"],
        )
        for r in claim["scenarios"]
    }


def test_scenarios_split_listed_values_and_keep_ranges_whole() -> None:
    assert len(scenarios(TARGET)) == 4
    ranged = {"dimension": {"points": [3, 6]}, "sigma": {"interval": [0, 3]}}
    assert scenarios(ranged) == [
        {"dimension": {"points": [3]}, "sigma": {"interval": [0, 3]}},
        {"dimension": {"points": [6]}, "sigma": {"interval": [0, 3]}},
    ]
    assert scenarios({}) == [{}]
    with pytest.raises(ValueError, match="more than"):
        scenarios({f"d{i}": {"points": list(range(10))} for i in range(4)})


def test_two_tests_do_not_cover_the_scenarios_between_them(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1))
    _record(project, "code_test", point(6, 3))
    _record(
        project,
        "certified_numeric_bound",
        {"dimension": {"points": [6]}, "sigma": {"interval": [0, 1]}},
    )
    found = statuses(run(capsys, "coverage"))
    assert found == {
        (3, 1): ("covered", ["tested_points"]),
        (6, 3): ("covered", ["tested_points"]),
        (6, 1): ("covered", ["certified_region"]),
        (3, 3): ("uncovered", []),  # never the combination of the two tests
    }
    gaps = run(capsys, "gaps")["gaps"]
    assert [(g["gap"], g["scenario"]) for g in gaps] == [("missing_scenario", point(3, 3))]
    (row,) = run(capsys, "matrix")["rows"]
    assert (row["scenarios"], row["covered"], row["uncovered"]) == (4, 3, 1)
    assert row["forms"] == ["certified_region", "tested_points"]


def test_points_never_cover_a_range_and_failures_and_stale_records_show(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1), outcome="fail")
    _record(project, "code_test", point(6, 3), stale=True)  # another revision: covers nothing
    _record(project, "code_test", {"dimension": {"points": [6]}})  # sigma not stated
    found = statuses(run(capsys, "coverage", "--claim", CLAIM))
    assert found[(3, 1)] == ("failed", [])
    assert found[(6, 3)][0] == "unknown"  # the record without sigma may or may not cover it
    assert found[(3, 3)][0] == "uncovered"
    gaps = {(g["gap"], json.dumps(g["scenario"])) for g in run(capsys, "gaps")["gaps"]}
    assert ("contradicting_evidence", json.dumps(point(3, 1))) in gaps
    claim = {
        "claim_id": CLAIM,
        "scope": {"sigma": {"interval": [1, 3]}},
        "evidence": [
            {
                "evidence_id": "E",
                "kind": "code_test",
                "outcome": "pass",
                "counted": True,
                "applicability": "applicable",
                "scope": {"sigma": {"points": [1, 2, 3]}},
            }
        ],
    }
    assert claim_coverage(claim)["scenarios"][0]["status"] == "uncovered"


def test_the_text_output_lists_what_is_not_covered(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1))
    capsys.readouterr()
    assert main(["verification", "coverage"]) == ExitCode.OK
    out = capsys.readouterr().out
    # one point does not cover the target, so the audit says unsupported; coverage says where
    assert f"{CLAIM} (audit: unsupported): 4 scenario(s): 1 covered, 3 uncovered\n" in out
    assert "  covered by: tested_points" in out
    assert "UNCOVERED: dimension=3, sigma=3" in out
    assert "COVERED" not in out.replace("UNCOVERED", "")  # covered rows only with --all
    assert "records are never combined" in out
    assert main(["verification", "coverage", "--claim", "pkg.uq.none#x"]) != ExitCode.OK
