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
         "requirement": {"kind": "code_test"}},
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
        scope={},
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
