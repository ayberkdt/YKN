"""Monitoring end to end (ADR-0027): a record from pytest, its expiry and the profile."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import coverage
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
CLAIM = "pkg.aero.lift#valid"
METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.aero.lift",
    operation="aero.lift",
    summary="lift coefficient",
    inputs=[{"name": "a", "semantic": "angle", "shape": [], "unit": "rad"}],
    outputs=[{"name": "c", "semantic": "number", "shape": [], "unit": "1"}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.aero.lift#valid", "proposition": "agrees with the tunnel",
         "requirement": {"kind": "experimental_validation"},
         "scope": {"tunnel": {"set": ["low speed"]}}},
    ],
)
def lift(a):
    return 6.0 * a
"""
TEST = """
import datetime
import pytest
from pkg.aero import lift
from ykn.evidence.pytest_plugin import observe_study

@pytest.mark.ykn_claim("pkg.aero.lift#valid", kind="experimental_validation",
                       scope={{"tunnel": {{"set": ["low speed"]}}}},
                       oracle={{"kind": "experimental", "revision": "tunnel log"}})
def test_monitor():
    start = datetime.date(2026, 9, 1)
    change = {drift}
    steps = [{{"time": (start + datetime.timedelta(days=i)).isoformat(),
              "residual": lift(0.1) - 0.6 + 0.01 * (-1) ** i + (change if i > 60 else 0)}}
             for i in range(90)]
    observe_study("monitor", quantity="lift coefficient", steps=steps, sigma=0.01, max_bias=0.01,
                  false_alarm_run=1000, confidence=0.95, max_gap_days=2, valid_days=30,
                  noise="sub_gaussian")
"""


@pytest.fixture
def make(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    (root / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "aero.py").write_text(METHOD, encoding="utf-8")
    monkeypatch.syspath_prepend(str(root / "src"))

    def run(drift: float = 0.0) -> Path:
        (root / "test_monitor.py").write_text(TEST.format(drift=drift), encoding="utf-8")
        pytester.runpytest(*PLUGIN).assert_outcomes(passed=1)
        return root

    return run


def _audit(root: Path, as_of: datetime | None = None) -> Any:
    return run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN, as_of=as_of)


def test_monitoring_keeps_a_claim_validated_until_it_ends(make: Any) -> None:
    root = make()
    # the last measurement is of 29 November; the study is current for 30 more days
    report = _audit(root, datetime(2026, 12, 22, tzinfo=UTC))
    (claim,) = report.claims
    assert claim["support"] == "supported"
    assert report.notes == []
    dimensions = coverage([claim])["claims"][0]["assurance_scoped"]["dimensions"]
    current = dimensions["current_validation"]
    assert (current["status"], current["freshness"]) == ("full", "current")

    report = _audit(root, datetime(2027, 1, 2, tzinfo=UTC))
    (claim,) = report.claims
    assert claim["support"] == "unsupported"
    (row,) = claim["evidence"]
    assert row["applicability"] == "stale"
    (stale,) = [d for d in report.diagnostics if d.code == "SE4002"]
    assert "its monitoring was current until 2026-12-29T00:00:00+00:00" in stale.message
    current = coverage([claim])["claims"][0]["assurance_scoped"]["dimensions"]["current_validation"]
    assert (current["status"], current["freshness"]) == ("open", "stale")


def test_without_a_date_the_report_says_what_was_not_checked(make: Any) -> None:
    report = _audit(make())
    assert report.claims[0]["support"] == "supported"
    (note,) = report.notes
    assert "not checked that this monitoring is still current" in note
    assert "until 2026-12-29" in note
    with pytest.raises(ValueError, match="time zone"):
        _audit(Path.cwd(), datetime(2026, 12, 22))


def test_a_drift_in_use_ends_the_support(make: Any) -> None:
    report = _audit(make(drift=0.04))
    assert {d.code for d in report.diagnostics if d.severity == "error"} == {"SE4014"}
    study = report.claims[0]["evidence"][0]["study"]
    assert study["values"]["alarm"]["shows"] == "a positive bias"
    assert abs(study["values"]["alarm"]["onset"] - 61) <= 1
    assert report.claims[0]["support"] == "unsupported"


def test_the_command_takes_a_date(
    make: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(make())
    capsys.readouterr()
    ask = ["verification", "assertable", "--claim", CLAIM, "--as-of"]
    assert main([*ask, "2026-12-22"]) == ExitCode.OK
    assert main([*ask, "2027-02-01"]) == ExitCode.POLICY_VIOLATION
    capsys.readouterr()
    main(["evidence", "audit", "--as-of", "2026-12-22", "--json"])
    assert json.loads(capsys.readouterr().out)["as_of"] == "2026-12-22T00:00:00+00:00"
    assert main([*ask, "soon"]) == ExitCode.USAGE_ERROR
    assert "not an ISO 8601 date" in capsys.readouterr().err
