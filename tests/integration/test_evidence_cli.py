"""``ykn evidence audit`` end to end (ROADMAP P3.5): exit codes, --output, --json.

The project is a temporary directory outside any Git work tree unless a test
makes one; it is never imported. Under ``release`` a directory that is not a
Git work tree is "not known to be clean" (``SE4011``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision

MODULE = """from ykn import scientific_method

@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="doubles a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.arith.double#exact", "proposition": "doubles exactly",
         "requirement": {"kind": "code_test"}, "scope": {"x": {"points": [1]}}},
    ],
)
def double(x):
    return 2 * x
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _record(root: Path, outcome: str = "pass") -> Evidence:
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(outcome.encode(), "txt")
    evidence = Evidence.create(
        claim_id="pkg.arith.double#exact",
        kind="code_test",
        outcome=outcome,
        subject_revision=subject_revision(built.catalog["methods"][0]),
        scope={"x": {"points": [1]}},
        oracle={"kind": "none", "revision": None},
        artifact_uri=uri,
        artifact_digest=digest,
        # A text artifact cannot back ci_attested (only a signed pytest run can, see
        # test_evidence_forgery.py); development counts self_declared records.
        trust="self_declared",
        producer="ci",
        reviewer=None,
        executed_at="2026-12-11T10:00:00Z",
    )
    log.record(evidence, reason="test", source="test", at=None)
    return evidence


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main(["evidence", "audit", *argv, "--json"])
    out = capsys.readouterr().out
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    return code, document


def test_missing_evidence_warns_in_development(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys)
    assert code == ExitCode.OK
    assert doc["policy"] == "development"
    assert [(d["code"], d["severity"]) for d in doc["diagnostics"]] == [("SE4005", "warning")]
    assert doc["catalog_digest"].startswith("sha256:")


def test_release_fails_on_missing_evidence_and_an_unknown_work_tree(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "--policy", "release", "--output", "audit.json")
    assert code == ExitCode.POLICY_VIOLATION
    assert sorted(d["code"] for d in doc["diagnostics"]) in (
        ["SE4005", "SE4011"],
        ["SE4005"],  # when the temporary directory happens to sit in a clean Git work tree
    )
    written = json.loads((project / "audit.json").read_text(encoding="utf-8"))
    assert written["summary"] == doc["summary"]
    assert written["policy"] == "release"


def test_a_supported_claim_passes_development(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project)
    code, out = main(["evidence", "audit"]), capsys.readouterr().out
    assert code == ExitCode.OK
    assert "pkg.arith.double#exact: supported" in out
    assert "1/1 method(s) supported" in out


def test_a_contradicted_claim_is_a_policy_violation(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "fail")
    code, doc = run_json(capsys)
    assert code == ExitCode.POLICY_VIOLATION
    assert doc["claims"][0]["support"] == "contradicted"


def test_a_schema_error_is_exit_2(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    events = project / ".science/evidence/events"
    events.mkdir(parents=True)
    (events / "EE-0000000000000000.json").write_text("{}", encoding="utf-8")
    code, doc = run_json(capsys)
    assert code == ExitCode.USAGE_ERROR
    assert doc["diagnostics"][0]["code"] == "SE1001"


def test_usage_errors(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["evidence", "audit", "--policy", "strict"]) == ExitCode.USAGE_ERROR
    assert main(["evidence"]) == ExitCode.USAGE_ERROR
    code, doc = run_json(capsys, "--config", "missing.toml")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_config")


def test_an_unwritable_output_is_incomplete(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "blocker").write_text("a file, not a directory", encoding="utf-8")
    code, doc = run_json(capsys, "--output", "blocker/audit.json")
    assert (code, doc["error"]["kind"]) == (ExitCode.INCOMPLETE, "report_unwritable")


def test_the_policy_comes_from_the_configuration(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\npolicy = "release"\n', encoding="utf-8"
    )
    code, doc = run_json(capsys)
    assert doc["policy"] == "release"
    assert code == ExitCode.POLICY_VIOLATION


# --- checkpoints and revocations (ADR-0028) -----------------------------------------------


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_a_checkpoint_and_its_head(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = _run(capsys, "evidence", "checkpoint")
    assert (code, doc["heads"], doc["events_added"]) == (ExitCode.OK, [], 0)
    _record(project)
    code, doc = _run(capsys, "evidence", "checkpoint")
    assert (code, doc["events_added"], doc["checkpoints"]) == (ExitCode.OK, 1, 1)
    (head,) = doc["heads"]
    assert main(["evidence", "checkpoint"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "0 event(s) added; 1 checkpoint(s) and 0 run manifest(s) in the log" in out
    assert f"head {head}" in out

    code, doc = run_json(capsys, "--expect-head", head)
    assert (code, doc["log"]["expected_heads"]) == (ExitCode.OK, [head])
    code, doc = run_json(capsys, "--expect-head", "sha256:" + "0" * 64)
    assert code == ExitCode.POLICY_VIOLATION
    assert [d["code"] for d in doc["diagnostics"]] == ["SE4019"]
    ask = ["verification", "assertable", "--claim", "pkg.arith.double#exact", "--expect-head"]
    assert _run(capsys, *ask, head)[0] == ExitCode.OK
    assert _run(capsys, *ask, "sha256:" + "0" * 64)[0] == ExitCode.POLICY_VIOLATION
    assert main(["evidence", "audit", "--expect-head", head[7:]]) == ExitCode.USAGE_ERROR


def test_no_checkpoint_hides_a_missing_or_unreadable_event(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project)
    assert main(["evidence", "checkpoint"]) == ExitCode.OK
    (event,) = (project / ".science/evidence/events").iterdir()
    kept = event.read_bytes()
    event.unlink()
    _record(project, "inconclusive")
    capsys.readouterr()
    code, doc = _run(capsys, "evidence", "checkpoint")
    assert (code, doc["events_added"]) == (ExitCode.POLICY_VIOLATION, 0)
    assert [d["code"] for d in doc["diagnostics"]] == ["SE4019"]
    event.write_bytes(kept)
    (event.parent / "EE-0000000000000000.json").write_text("{}", encoding="utf-8")
    code, doc = _run(capsys, "evidence", "checkpoint")
    assert (code, doc["events_added"]) == (ExitCode.POLICY_VIOLATION, 0)
    assert [d["code"] for d in doc["diagnostics"]] == ["SE1001"]
    assert len(list((project / ".science/evidence/checkpoints").iterdir())) == 1


def test_a_failure_is_withdrawn_with_a_reason_and_stays_visible(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project)
    bad = _record(project, "fail").evidence_id
    assert run_json(capsys)[1]["claims"][0]["support"] == "review_required"
    revoke = ["evidence", "revoke", bad, "--reason", "the test used the wrong unit"]
    code, doc = _run(capsys, *revoke)
    assert (code, len(doc["written"])) == (ExitCode.OK, 1)
    assert (project / doc["written"][0]).is_file()
    assert _run(capsys, *revoke)[1]["written"] == []  # once is enough
    code, doc = run_json(capsys)
    assert (code, doc["claims"][0]["support"]) == (ExitCode.OK, "supported")
    assert f"{bad} (revoked: the test used the wrong unit)" in doc["notes"][0]

    assert main(["evidence", "revoke", "EV-0000000000000000", "--reason", "x"]) != ExitCode.OK
    assert main(["evidence", "revoke", bad]) == ExitCode.USAGE_ERROR  # a reason is required


def test_a_failing_run_without_a_record_can_be_recorded_and_withdrawn(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = _record(project)
    run = {
        "schema": "ykn-pytest-artifact/1",
        "nodeid": "tests/test_a.py::test_double",
        "claim_id": good.claim_id,
        "kind": "code_test",
        "scope": {"x": {"points": [1]}},
        "oracle": {"kind": "none", "revision": None},
        "phases": {"setup": {"outcome": "passed"}, "call": {"outcome": "failed"}},
        "outcome": "fail",
        "subject_revision": good.subject_revision,
        "executed_at": "2026-12-22T10:00:00Z",
    }
    EvidenceLog(project).write_artifact(json.dumps(run).encode())
    code, doc = run_json(capsys)
    assert [d["code"] for d in doc["diagnostics"]] == ["SE4020", "SE4010"]
    (row,) = [r for r in doc["claims"][0]["evidence"] if r["status"] == "unrecorded"]
    code, doc = _run(capsys, "evidence", "revoke", row["evidence_id"], "--reason", "power cut")
    assert (code, len(doc["written"])) == (ExitCode.OK, 2)  # recorded, then withdrawn
    code, doc = run_json(capsys)
    assert (doc["claims"][0]["support"], doc["diagnostics"]) == ("supported", [])
    assert "revoked: power cut" in doc["notes"][0]
