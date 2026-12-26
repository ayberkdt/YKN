"""``ykn verification coverage|gaps|matrix`` end to end (ADR-0015, F1).

A claim targets dimensions 3 and 6 at 1 and 3 sigma. One test ran at 3
dimensions and 1 sigma, another at 6 dimensions and 3 sigma, and a certified
bound covers 6 dimensions for sigma in [0, 1]. The two tests must not combine
into 3 dimensions at 3 sigma: that scenario stays uncovered and is a gap. The
project is never imported.
"""

from __future__ import annotations

import itertools
import json
import random
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.commands import shell
from ykn.evidence.coverage import _merge, claim_coverage, scenarios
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
    # the bound covers (6, 1), but the claim requires a code_test: covered, requirement not met
    (claim,) = run(capsys, "coverage")["claims"]
    assert claim["counts"]["requirement_unmet"] == 2
    steps = run(capsys, "plan")["steps"]
    assert sorted(json.dumps(s["scope"]) for s in steps) == sorted(
        json.dumps(p) for p in (point(3, 3), point(6, 1))
    )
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
    header = "4 scenario(s): 1 covered, 3 uncovered; requirement not met at 3\n"
    assert f"{CLAIM} (audit: unsupported): {header}" in out
    assert "  covered by: tested_points" in out
    assert "UNCOVERED: dimension=3, sigma=3  (needs code_test)" in out
    assert "COVERED" not in out.replace("UNCOVERED", "")  # covered rows only with --all
    assert "records are never joined to show a case" in out
    # the scoped profile (ADR-0021) combines records; one point covers part of the target
    assert "  assurance over the target scope, records combined: 0/8 full\n" in out
    assert "    partial: applicability (SA004)\n" in out
    added = [line for line in out.splitlines() if "records combined" in line or "(SA" in line]
    assert len(added) == 2
    assert all(len(line) <= 80 for line in added)  # the claim header is longer already
    assert main(["verification", "coverage", "--claim", "pkg.uq.none#x"]) != ExitCode.OK


@pytest.mark.parametrize("command", ["coverage", "matrix"])
def test_text_about_a_whole_project_stays_readable(
    project: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    command: str,
) -> None:
    """Uncertis without its records: ``coverage`` printed 55,509 lines and ``matrix`` 9,252."""
    _record(project, "code_test", point(3, 1))
    assert main(["verification", command]) == ExitCode.OK
    printed = capsys.readouterr().out
    size = len(printed.splitlines())
    monkeypatch.setattr(shell, "LONG_TEXT", size)
    assert main(["verification", command]) == ExitCode.OK
    assert capsys.readouterr().out == printed
    monkeypatch.setattr(shell, "LONG_TEXT", size - 1)
    assert main(["verification", command]) == ExitCode.OK
    first, second = capsys.readouterr().out.splitlines()
    gap = f"1 claim(s), 1 with an evidence gap: {size} lines are too many to read here"
    assert first == gap
    assert "--claim ID" in second
    assert "--json" in second
    assert main(["verification", command, "--claim", CLAIM]) == ExitCode.OK
    assert capsys.readouterr().out == printed
    assert run(capsys, command)["claims" if command == "coverage" else "rows"]


def test_the_answer_gate_can_require_an_assurance_dimension(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0021: ``--require`` refuses an answer whose dimension is not full over the case."""
    _record(project, "code_test", point(3, 1))
    gate = ["verification", "assertable", "--claim", CLAIM, "--at", "dimension=3"]
    gate += ["--at", "sigma=1"]
    capsys.readouterr()
    assert main(gate) == ExitCode.OK
    assert main([*gate, "--require", "applicability"]) == ExitCode.OK  # the record covers the case
    assert "[established here]" in capsys.readouterr().out
    # a tested point is not code verification: no order, metamorphic or invariant study
    assert main([*gate, "--require", "code_verification"]) == ExitCode.POLICY_VIOLATION
    out = capsys.readouterr().out
    assert "required assurance: code_verification is open (SA006" in out
    assert "[established" not in out
    assert main([*gate, "--require", "everything"]) == ExitCode.USAGE_ERROR
    assert "invalid choice" in capsys.readouterr().err


def test_explain_says_which_dimension_keeps_a_record_out(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1))
    _record(project, "code_test", {"dimension": {"points": [3]}})  # sigma not stated
    doc = run(capsys, "explain", "--claim", CLAIM, "--at", "dimension=6", "--at", "sigma=1")
    (item,) = doc["scenarios"]
    assert item["requirement_met"] is False
    assert item["missing"] == [["code_test"]]
    # both records leave dimension 6 out; the second does not state sigma at all
    assert sorted(
        (r["contains"], r["dimensions"]["dimension"], r["dimensions"]["sigma"])
        for r in item["records"]
    ) == [("false", "false", "true"), ("false", "false", "unknown")]
    doc = run(capsys, "explain", "--claim", CLAIM, "--at", "dimension=3", "--at", "sigma=3")
    (item,) = doc["scenarios"]
    unknown = [r for r in item["records"] if r["contains"] == "unknown"]
    assert len(unknown) == 1
    assert unknown[0]["dimensions"]["sigma"] == "unknown"
    # a number is read as a number, as by 'assertable': 3.0 names the scenario 3
    again = run(capsys, "explain", "--claim", CLAIM, "--at", "dimension=3.0", "--at", "sigma=3")
    assert again["scenarios"] == doc["scenarios"]
    capsys.readouterr()
    assert main(["verification", "explain", "--claim", CLAIM, "--at", "dimension=9"]) != 0
    # text is not a number, and a name given twice is refused as by 'assertable'
    quoted = ["--at", 'dimension="3"', "--at", "sigma=3"]
    assert main(["verification", "explain", "--claim", CLAIM, *quoted]) != 0
    twice = ["--at", "dimension=3", "--at", "dimension=6", "--at", "sigma=3"]
    assert main(["verification", "explain", "--claim", CLAIM, *twice]) != 0
    assert "more than once" in capsys.readouterr().err


def test_plan_orders_failures_first_and_merges_points_without_widening(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1), outcome="fail")
    _record(project, "code_test", {"dimension": {"points": [6]}})  # sigma not stated
    steps = run(capsys, "plan")["steps"]
    assert [s["action"] for s in steps] == ["investigate_failure", "state_scope", "new_evidence"]
    assert steps[0]["scenarios"] == [point(3, 1)]
    assert steps[1]["scenarios"] == [point(6, 1), point(6, 3)]
    assert steps[2]["scope"] == point(3, 3)  # the only scenario no record may cover
    # nothing at all recorded: one record over the four scenarios supports the claim, and two
    # records never do, because the audit joins none (ADR-0031)
    for path in (project / ".science").rglob("*"):
        if path.is_file():
            path.unlink()
    (step,) = run(capsys, "plan")["steps"]
    assert (step["action"], step["kinds"]) == ("new_evidence", ["code_test"])
    assert (step["scope"], step["scenarios"], step["points_only"]) == (TARGET, 4, [])


def test_missing_scenarios_are_joined_without_adding_one() -> None:
    chosen = random.Random(5)
    axes = {"a": [1, 2, 3], "b": ["u", "v"], "c": [0, 1]}
    grid = [dict(zip(axes, values, strict=True)) for values in itertools.product(*axes.values())]

    def listed(point_: dict[str, Any]) -> dict[str, Any]:
        return {n: {"set" if n == "b" else "points": [v]} for n, v in point_.items()}

    for size in range(1, len(grid) + 1):
        for _ in range(20):
            wanted = [listed(p) for p in chosen.sample(grid, size)]
            merged = _merge(wanted)
            found = [s for scope in merged for s in scenarios(scope)]
            assert sorted(map(str, found)) == sorted(map(str, wanted))  # each once, none added
    assert len(_merge([listed(p) for p in grid])) == 1
    ranged = [{**listed(p), "h": {"interval": [0, 1]}} for p in grid]
    assert len(_merge(ranged)) == 1


def test_plan_asks_to_rerun_a_stale_record_before_asking_for_new_evidence(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # F7 on Uncertis: every gap was a stale record, and plan asked for new evidence
    stale = _record(project, "code_test", point(3, 3), stale=True)
    steps = run(capsys, "plan")["steps"]
    refresh = [s for s in steps if s["action"] == "refresh_stale"]
    assert refresh == [
        {
            "claim_id": CLAIM,
            "action": "refresh_stale",
            "evidence": [stale.evidence_id],
            "scenarios": [point(3, 3)],
        }
    ]
    # the scenario the stale record would cover asks for nothing new
    assert all(s["scope"] != point(3, 3) for s in steps if s["action"] == "new_evidence")
    capsys.readouterr()
    assert main(["verification", "plan"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert f"REFRESH STALE  {CLAIM}\n     {stale.evidence_id}\n" in out


def test_the_graph_has_one_edge_per_record_and_scenario(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "code_test", point(3, 1))
    _record(project, "code_test", point(6, 3), outcome="fail")
    doc = run(capsys, "graph")
    relations = sorted(e["relation"] for e in doc["edges"])
    assert relations == ["asserts", "contradicts", "covers", *["targets"] * 4]
    kinds = sorted(n["kind"] for n in doc["nodes"])
    assert kinds == ["claim", "evidence", "evidence", "method", *["scenario"] * 4]
    capsys.readouterr()
    assert main(["verification", "graph", "--dot"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert out.startswith("digraph verification {")
    assert "style=bold" in out
