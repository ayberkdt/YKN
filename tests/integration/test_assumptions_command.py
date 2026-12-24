"""``ykn verification assumptions`` and the plan step for a shared oracle, end to end (ADR-0023)."""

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

METHOD = """
@scientific_method(
    "pkg.la.{name}",
    operation="la.{name}",
    summary="{name}",
    inputs=[{{"name": "x", "semantic": "number", "shape": [], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "number", "shape": [], "unit": None}}],
    conditions=[{conditions}],
    capabilities={{"deterministic": True}},
    limitations=[],
    required_claims=[
        {{"claim_id": "pkg.la.{name}#accurate", "proposition": "accurate",
         "requirement": {{"kind": "independent_numerical_test"}},
         "scope": {{"x": {{"points": [1]}}}}}},
    ],
)
def {name}(x):
    return x
"""
SPD = """{"id": "A.positive_definite", "kind": "analytic",
     "description": "the matrix is positive definite", "checker": None}"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    body = "from ykn import scientific_method\n"
    body += METHOD.format(name="cholesky", conditions=SPD)
    body += METHOD.format(name="solve", conditions="")
    (package / "la.py").write_text(body, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _record(root: Path, name: str, shared: list[str], tag: str = "") -> str:
    inputs = collect_inputs(load_config(cwd=root))
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    (entry,) = [m for m in built.catalog["methods"] if m["method_id"] == f"pkg.la.{name}"]
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(json.dumps([name, shared, tag]).encode(), "txt")
    evidence = Evidence.create(
        claim_id=f"pkg.la.{name}#accurate",
        kind="independent_numerical_test",
        outcome="pass",
        subject_revision=subject_revision(entry),
        scope={"x": {"points": [1]}},
        oracle={
            "kind": "independent_implementation",
            "revision": tag or "scipy 1.17",
            "shared_dependencies": shared,
        },
        artifact_uri=uri,
        artifact_digest=digest,
        trust="self_declared",
        producer="ci",
        reviewer=None,
        executed_at="2026-12-22T10:00:00Z",
    )
    log.record(evidence, reason="test", source="test", at=None)
    return evidence.evidence_id


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    capsys.readouterr()
    assert main(["verification", *argv, "--json"]) == ExitCode.OK
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    return document


def test_assumptions_lists_what_the_support_rests_on(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "cholesky", ["lapack dpotrf"])
    _record(project, "solve", ["lapack dpotrf"], "scipy")
    _record(project, "solve", ["mpmath"], "mpmath")
    claims = {c["claim_id"]: c for c in _run(capsys, "assumptions")["claims"]}
    cholesky = claims["pkg.la.cholesky#accurate"]["rests_on"]
    assert cholesky["conditions"] == ["A.positive_definite"]
    assert cholesky["single_points"] == ["lapack dpotrf"]
    solve = claims["pkg.la.solve#accurate"]["rests_on"]
    assert solve["cut_sets"] == [["lapack dpotrf", "mpmath"]]
    assert solve["environments"] == [["lapack dpotrf"], ["mpmath"]]
    assert solve["unaccepted"] == []

    assert main(["verification", "assumptions"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert "conditions: A.positive_definite" in text
    assert "lapack dpotrf; an error in it would show in no record" in text
    assert "no record would show errors in all of: lapack dpotrf, mpmath" in text


def test_without_an_assumption_says_which_claims_fall(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = _record(project, "cholesky", ["lapack dpotrf"])
    weaker = _record(project, "solve", ["lapack dpotrf"], "scipy")
    _record(project, "solve", [], "by hand")
    found = _run(capsys, "assumptions", "--without", "LAPACK dpotrf")
    answers = {a["claim_id"]: a for a in found["answers"]}
    assert answers["pkg.la.cholesky#accurate"]["holds"] is False
    assert answers["pkg.la.cholesky#accurate"]["lost"] == [gone]
    assert answers["pkg.la.solve#accurate"]["holds"] is True
    assert answers["pkg.la.solve#accurate"]["lost"] == [weaker]

    assert main(["verification", "assumptions", "--without", "A.positive_definite"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert "1 claim(s) lose their support" in text
    assert "LOST: pkg.la.cholesky#accurate" in text
    assert "solve" not in text

    # a name nothing rests on is refused: "no claim falls" would hide a typo
    assert main(["verification", "assumptions", "--without", "lapak"]) == ExitCode.USAGE_ERROR
    assert "no claim rests on 'lapak'" in capsys.readouterr().err


def test_a_withdrawn_condition_takes_the_claims_of_its_method(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "cholesky", [])
    _record(project, "solve", [])
    with (project / "pyproject.toml").open("a", encoding="utf-8") as handle:
        handle.write('withdrawn-assumptions = ["A.positive_definite"]\n')
    support = {c["claim_id"]: c["support"] for c in _run(capsys, "assumptions")["claims"]}
    assert support == {
        "pkg.la.cholesky#accurate": "unsupported",
        "pkg.la.solve#accurate": "supported",
    }


def test_the_plan_asks_for_another_oracle_before_the_next_level(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _record(project, "cholesky", ["lapack dpotrf", "refs table 3"])
    _record(project, "solve", [])
    steps = [
        s for s in _run(capsys, "plan")["steps"] if s["claim_id"] == "pkg.la.cholesky#accurate"
    ]
    assert [s["action"] for s in steps] == ["separate_oracle"]
    assert steps[0]["dependencies"] == ["lapack dpotrf", "refs table 3"]
    assert main(["verification", "plan"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert "compare with an oracle that does not use lapack dpotrf" in text
    assert "nor refs table 3" in text
    assert main(["verification", "coverage"]) == ExitCode.OK
    assert "no record would show an error in lapack dpotrf" in capsys.readouterr().out
