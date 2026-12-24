"""A search for a counterexample end to end (ADR-0024): pytest run, record, audit, coverage.

The method approximates ``sin(x)`` by ``x - x^3/6``: good near zero, wrong by more than
``1e-3`` above about 0.65. The claim is made on ``[0, 1]``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import canonical_bytes
from ykn._core.config import load_config
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import coverage
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
CLAIM = "pkg.series.sine#accurate"
METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.series.sine",
    operation="series.sine",
    summary="two terms of the sine series",
    inputs=[{"name": "x", "semantic": "angle", "shape": [], "unit": "rad"}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": "1"}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.series.sine#accurate", "proposition": "within 1e-3",
         "requirement": {"kind": "code_test"}},
    ],
)
def sine(x):
    return x - x**3 / 6
"""
TEST = """
import math
import pytest
from pkg.series import sine
from ykn.evidence.pytest_plugin import falsify

@pytest.mark.ykn_claim("pkg.series.sine#accurate"{marker})
def test_search():
    falsify(lambda x: 1e-3 - abs(sine(x) - math.sin(x)), statement="the error stays below 1e-3",
            box={{"x": {box}}}, trials=80, directed={directed}, max_failure_rate=0.05,
            confidence=0.95)
"""


@pytest.fixture
def make(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    (root / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["claims/*.json"]\n', encoding="utf-8"
    )
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "series.py").write_text(METHOD, encoding="utf-8")
    monkeypatch.syspath_prepend(str(root / "src"))

    def run(
        box: list[float],
        *,
        target: dict[str, Any] | None,
        passes: bool,
        marker: str = "",
        directed: int = 40,
    ) -> dict[str, Any]:
        (root / "claims").mkdir(exist_ok=True)
        if target is not None:
            claim = {
                "schema_version": "1.0",
                "claim_id": CLAIM,
                "subject": {"kind": "method", "id": "pkg.series.sine"},
                "proposition": "within 1e-3",
                "scope": target,
                "requirement": {"kind": "code_test"},
            }
            (root / "claims" / "sine.json").write_text(json.dumps(claim), encoding="utf-8")
        body = TEST.format(box=box, marker=marker, directed=directed)
        (root / "test_series.py").write_text(body, encoding="utf-8")
        result = pytester.runpytest(*PLUGIN)
        result.assert_outcomes(passed=int(passes), failed=int(not passes))
        return _claim(root)[0]

    return run


def _claim(root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
    (claim,) = report.claims
    return claim, {d.code: d.severity for d in report.diagnostics}


def test_a_counterexample_in_the_target_refutes_the_claim_at_its_place(
    make: Any, pytester: pytest.Pytester
) -> None:
    claim = make([0.0, 1.0], target={"x": {"interval": [0, 1]}}, passes=False)
    assert claim["support"] == "contradicted"
    (row,) = claim["evidence"]
    assert row["scope"] == {}  # the marker stated no value of x
    assert (row["refutes"], row["applicability"]) == ("true", "applicable")
    places = [scope["x"]["points"][0] for scope in row["failed_at"]]
    assert places
    assert all(0.65 < x <= 1.0 for x in places)
    (found,) = coverage([claim])["claims"]
    assert [s["status"] for s in found["scenarios"]] == ["failed"]
    assert found["searches"][0]["outcome"] == "fail"
    assert _claim(pytester.path)[1] == {"SE4004": "error", "SE4005": "warning"}


def test_a_counterexample_outside_the_target_does_not_touch_the_claim(make: Any) -> None:
    # the claim is made on [2, 3] only; the search of [0, 1] fails elsewhere
    claim = make([0.0, 1.0], target={"x": {"interval": [2, 3]}}, passes=False)
    (row,) = claim["evidence"]
    assert (row["refutes"], row["applicability"]) == ("false", "out_of_scope")
    assert claim["support"] == "unsupported"


def test_a_search_without_a_failure_covers_no_range(
    make: Any, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    # another budget than below: two runs of one test file within a second are one record, and
    # two records otherwise
    claim = make([0.0, 0.5], target=None, passes=True, directed=30)
    assert claim["support"] == "unsupported"  # the contract does not say for which x (ADR-0041)
    assert claim["evidence"][0]["applicability"] == "unknown"
    assert claim["evidence"][0]["study"]["verdict"] == "verified"

    claim = make([0.0, 0.5], target={"x": {"interval": [0, 1]}}, passes=True)
    assert claim["support"] == "unsupported"
    assert {row["applicability"] for row in claim["evidence"]} == {"out_of_scope", "stale"}
    (found,) = coverage([claim])["claims"]
    assert [s["status"] for s in found["scenarios"]] == ["uncovered"]
    (looked,) = [s for s in found["searches"] if s["outcome"] == "pass"]
    assert (looked["trials"], looked["directed"], looked["failures"]) == (80, 40, 0)
    capsys.readouterr()
    monkey = pytest.MonkeyPatch()
    with monkey.context() as patch:
        patch.chdir(pytester.path)
        assert main(["verification", "coverage"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert "search of 80 random and 40 directed input(s): no failure found" in text
    assert "failure rate in its box <= 0.037 at 0.95; not coverage" in text


def test_a_declared_point_the_search_did_not_run_leaves_the_record(make: Any) -> None:
    marker = ', scope={"x": {"points": [0]}, "dtype": {"set": ["float64"]}}'
    claim = make([0.0, 0.5], target=None, passes=True, marker=marker)
    assert claim["evidence"][0]["scope"] == {"dtype": {"set": ["float64"]}}


def test_a_record_that_hides_a_failing_input_is_refused(
    make: Any, pytester: pytest.Pytester
) -> None:
    make([0.0, 1.0], target=None, passes=False, directed=0)
    root = pytester.path
    log = EvidenceLog(root)
    ((_, event),) = log.read().events
    record = event.evidence
    assert record is not None
    artifact = json.loads((root / record.artifact_uri).read_text(encoding="utf-8"))
    margins = artifact["study"]["margins"]
    kept = [m for m in margins if float(m) >= 0.0]
    assert len(kept) < len(margins)
    artifact["study"]["margins"] = kept
    artifact["outcome"] = "pass"
    for phase in artifact["phases"].values():
        phase["outcome"] = "passed"
    uri, digest = log.write_artifact(canonical_bytes(artifact))
    body = {k: v for k, v in record.to_dict().items() if k not in ("evidence_id", "schema_version")}
    body.update(outcome="pass", artifact_uri=uri, artifact_digest=digest)
    log.revoke(record.evidence_id, reason="rewritten", source="test")
    log.record(Evidence.create(**body), reason="forged", source="test", at=None)
    claim, codes = _claim(root)
    assert codes["SE4014"] == "error"
    assert claim["support"] == "unsupported"
    reasons = [r["study"]["reasons"] for r in claim["evidence"] if r["outcome"] == "pass"]
    assert "a margin is missing or added" in reasons[0][0]
