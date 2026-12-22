"""``ykn verification compositions`` and the audit of a composition document (ADR-0029)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision

MODULE = """from ykn import scientific_method

@scientific_method(
    "lunar.accel", operation="gravity.accel", summary="a fitted acceleration",
    inputs=[{"name": "h", "semantic": "altitude", "shape": [], "unit": "km"}],
    outputs=[{"name": "a", "semantic": "accel", "shape": [], "unit": "m/s^2"}],
    conditions=[{"id": "A.smooth_field", "kind": "analytic", "description": "smooth",
                 "checker": None}],
    capabilities={"deterministic": True}, limitations=[],
    required_claims=[{"claim_id": "lunar.accel#accuracy",
        "proposition": "the acceleration error is at most 1 nm/s^2",
        "requirement": {"kind": "certified_numeric_bound"}}],
)
def accel(h):
    return 1.0 / h

@scientific_method(
    "lunar.orbit", operation="orbit.propagate", summary="an orbit",
    inputs=[{"name": "a", "semantic": "accel", "shape": [], "unit": "m/s^2"}],
    outputs=[{"name": "r", "semantic": "position", "shape": [], "unit": "m"}],
    conditions=[], capabilities={"deterministic": True}, limitations=[],
    required_claims=[{"claim_id": "lunar.orbit#growth",
        "proposition": "the position error is at most 0.5 m per nm/s^2 plus 0.2 m",
        "requirement": {"kind": "certified_numeric_bound"}}],
)
def orbit(a):
    return a
"""

COMPOSITION: dict[str, Any] = {
    "schema": "ykn-composition/1",
    "composition_id": "lunar.position",
    "proposition": "the position error is at most 1 m between 20 and 100 km",
    "scope": {"altitude": {"interval": [20, 100]}},
    "components": [
        {
            "claim_id": "lunar.accel#accuracy",
            "gives": ["da"],
            "guarantee": [
                {"terms": {"da": 1}, "op": ">=", "value": 0},
                {"terms": {"da": 1}, "op": "<=", "value": 1},
            ],
        },
        {
            "claim_id": "lunar.orbit#growth",
            "gives": ["dr"],
            "guarantee": [{"terms": {"dr": 1, "da": -0.5}, "op": "<=", "value": 0.2}],
        },
    ],
    "guarantee": [{"terms": {"dr": 1}, "op": "<=", "value": 1}],
}
SCOPES = {
    "lunar.accel#accuracy": {"altitude": {"interval": [10, 200]}},
    "lunar.orbit#growth": {"da": {"interval": [0, 10]}},
}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["claims/*.claims.json"]\n'
        'compositions = ["claims/*.composition.json"]\n',
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lunar.py").write_text(MODULE, encoding="utf-8")
    (tmp_path / "claims").mkdir()
    built = build_catalog(collect_inputs(load_config(cwd=tmp_path)).sources).catalog
    assert built is not None
    claims = []
    log = EvidenceLog(tmp_path)
    for entry in built["methods"]:
        (contract,) = entry["spec"]["required_claims"]
        scope = SCOPES[contract["claim_id"]]
        claims.append(
            {
                "schema_version": "1.0",
                "claim_id": contract["claim_id"],
                "subject": {"kind": "method", "id": entry["method_id"]},
                "proposition": contract["proposition"],
                "scope": scope,
                "requirement": contract["requirement"],
            }
        )
        uri, digest = log.write_artifact(entry["method_id"].encode(), "txt")
        evidence = Evidence.create(
            claim_id=contract["claim_id"],
            kind="certified_numeric_bound",
            outcome="pass",
            subject_revision=subject_revision(entry),
            scope=scope,
            oracle={"kind": "certified_bound", "revision": "tool 1"},
            artifact_uri=uri,
            artifact_digest=digest,
            trust="self_declared",
            producer="test",
            reviewer=None,
            executed_at="2026-12-22T10:00:00Z",
        )
        log.record(evidence, reason="test", source="test", at=None)
    (tmp_path / "claims" / "lunar.claims.json").write_text(json.dumps(claims), encoding="utf-8")
    _write(tmp_path, COMPOSITION)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _write(root: Path, document: object, name: str = "position") -> None:
    path = root / "claims" / f"{name}.composition.json"
    path.write_text(json.dumps(document), encoding="utf-8")


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def _audit(capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    return _json(capsys, "evidence", "audit")


def test_a_composition_that_holds(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = _json(capsys, "verification", "compositions")
    assert code == ExitCode.OK
    (row,) = doc["compositions"]
    assert (row["verdict"], row["path"]) == ("holds", "claims/position.composition.json")
    assert (row["conditions"], row["conditions_not_declared"]) == (["A.smooth_field"], [])
    assert main(["verification", "compositions", "--composition", "lunar.position"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "lunar.position: HOLDS" in out
    assert "lunar.orbit#growth is supported: the position error is at most 0.5 m per" in out
    assert "needs da within [0, 10]: da >= 0 and da <= 1" in out
    assert "promises dr <= 1: dr <= 0.7 = 0.5 x (lunar.accel#accuracy: da <= 1) + 1 x (" in out
    assert "if the conditions A.smooth_field hold" in out
    code, doc = _audit(capsys)
    assert (code, doc["diagnostics"]) == (ExitCode.OK, [])
    assert doc["compositions"] == [row]


def test_a_composition_ends_with_the_support_of_a_component(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = EvidenceLog(project)
    gone = next(e for _, e in log.read().events if e.evidence is not None)
    log.revoke(gone.evidence_id, reason="the bound was wrong", source="test", at=None)
    code, doc = _json(capsys, "verification", "compositions")
    assert (code, doc["compositions"][0]["verdict"]) == (ExitCode.POLICY_VIOLATION, "open")
    code, doc = _audit(capsys)
    found = {d["code"]: d for d in doc["diagnostics"]}
    assert found["SE4021"]["severity"] == "warning"
    assert found["SE4021"]["subject"] == "lunar.position"
    assert "is unsupported" in found["SE4021"]["message"]
    code, doc = _json(capsys, "evidence", "audit", "--policy", "release")
    assert {d["severity"] for d in doc["diagnostics"] if d["code"] == "SE4021"} == {"error"}


def test_a_promise_beyond_the_components(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(project, {**COMPOSITION, "guarantee": [{"terms": {"dr": 1}, "op": "<=", "value": 0.5}]})
    assert main(["verification", "compositions"]) == ExitCode.POLICY_VIOLATION
    out = capsys.readouterr().out
    assert "lunar.position: NOT_SHOWN" in out
    assert "promises dr <= 0.5: NOT SHOWN" in out
    assert "because the whole promises dr <= 0.5, which does not follow: at " in out


def test_documents_that_cannot_be_read(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(project, COMPOSITION, "twice")
    _write(project, [], "list")
    _write(project, {**COMPOSITION, "schema": "other"}, "schema")
    code, doc = _audit(capsys)
    assert code == ExitCode.USAGE_ERROR
    messages = {d["path"]: d["message"] for d in doc["diagnostics"] if d["code"] == "SE1001"}
    assert messages == {
        "claims/list.composition.json": "a composition is a JSON object",
        "claims/schema.composition.json": "schema must be ykn-composition/1",
        "claims/twice.composition.json": "lunar.position is defined in more than one file",
    }
    assert [c["composition_id"] for c in doc["compositions"]] == ["lunar.position"]


def test_no_composition(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for path in (project / "claims").glob("*.composition.json"):
        path.unlink()
    assert main(["verification", "compositions"]) == ExitCode.OK
    assert "no composition is configured" in capsys.readouterr().out
    code, doc = _json(capsys, "verification", "compositions", "--composition", "lunar.position")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "unknown_composition")
