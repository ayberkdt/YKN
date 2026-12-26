"""A record that passed and does not count is mended, not repeated (ADR-0036), end to end.

Found on a full recording of Uncertis: under ``release`` 4,304 of its claims had a passing
independent test that does not say what its oracle shares with the tested code, and the plan
asked for a new test for each of them.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from ykn.cli import ExitCode, main
from ykn.commands import verification
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLAIM = "pkg.arith.double#exact"
METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="twice a number",
    inputs=[{{"name": "x", "semantic": "number", "shape": [], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "number", "shape": [], "unit": None}}],
    conditions=[],
    capabilities={{"deterministic": True}},
    limitations=[],
    required_claims=[
        {{"claim_id": "pkg.arith.double#exact", "proposition": "doubles exactly",
         "requirement": {{"kind": "{kind}"}}}},
    ],
)
def double(x):
    return 2 * x
"""
TEST = """
import pytest
from pkg.arith import double

@pytest.mark.ykn_claim("pkg.arith.double#exact", kind="{kind}", scope={{"x": {{"points": [3]}}}},
                       oracle={oracle})
def test_double():
    {body}
"""


@pytest.fixture
def make(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    monkeypatch.chdir(root)
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "claims").mkdir()
    (root / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["claims/*.json"]\n'
        '[tool.pytest.ini_options]\npythonpath = ["src"]\n',
        encoding="utf-8",
    )

    def run(
        kind: str, oracle: dict[str, Any], *, body: str = "assert double(3) == 6", ci: bool = True
    ) -> None:
        for name, value in (("CI", "true"), (ENV_KEY, "a key that nobody but this test knows")):
            if ci:
                monkeypatch.setenv(name, value)
            else:
                monkeypatch.delenv(name, raising=False)
        (root / "src" / "pkg" / "arith.py").write_text(METHOD.format(kind=kind), encoding="utf-8")
        claim = {
            "schema_version": "1.0",
            "claim_id": CLAIM,
            "subject": {"kind": "method", "id": "pkg.arith.double"},
            "proposition": "doubles exactly",
            "scope": {"x": {"points": [3]}},
            "requirement": {"kind": kind},
        }
        (root / "claims" / "double.json").write_text(json.dumps(claim), encoding="utf-8")
        source = TEST.format(kind=kind, oracle=oracle, body=body)
        (root / "test_arith.py").write_text(source, encoding="utf-8")
        pytester.runpytest(*PLUGIN)
        monkeypatch.setenv(ENV_KEY, "a key that nobody but this test knows")  # the audit checks it

    return run


def _plan(capsys: pytest.CaptureFixture[str], policy: str) -> list[dict[str, Any]]:
    capsys.readouterr()
    assert main(["verification", "plan", "--policy", policy, "--json"]) == ExitCode.OK
    steps: list[dict[str, Any]] = json.loads(capsys.readouterr().out)["steps"]
    return [s for s in steps if s["action"] != "raise_level"]


def _audit(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    capsys.readouterr()
    main(["evidence", "audit", "--policy", "release", "--json"])
    rows: list[dict[str, Any]] = json.loads(capsys.readouterr().out)["claims"][0]["evidence"]
    return rows


def _text(capsys: pytest.CaptureFixture[str], *argv: str) -> str:
    capsys.readouterr()
    main([*argv])
    return capsys.readouterr().out


HAND = {"kind": "hand_derivation", "revision": "notes v1"}


def test_an_undeclared_oracle_is_declared_and_no_test_is_written(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    make("independent_numerical_test", HAND)
    assert _plan(capsys, "development") == []  # there it counts, with a warning
    (step,) = _plan(capsys, "release")
    assert (step["action"], step["reasons"]) == ("mend_record", ["independence"])
    said = _text(capsys, "verification", "plan", "--policy", "release")
    assert said.startswith("1 step(s) to close the evidence gaps\n")
    assert f"MEND RECORD  {CLAIM}" in said
    assert "it passed and does not count: say in the marker what its oracle shares" in said
    gap = _text(capsys, "verification", "gaps", "--policy", "release")
    assert "missing_scenario x=3\n    a passing record does not count here: independence\n" in gap
    assert "NEW EVIDENCE" not in said

    make("independent_numerical_test", {**HAND, "shared_dependencies": []})
    assert _plan(capsys, "release") == []
    said = _text(capsys, "verification", "plan", "--policy", "release")
    assert said.startswith(
        "0 step(s) to close the evidence gaps; 1 claim(s) without a gap have a next level\n"
    )


def test_a_record_with_two_faults_is_mended_once(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """The second fault used to show only after the first one was mended and the test had run."""
    make("independent_numerical_test", HAND, ci=False)
    (step,) = _plan(capsys, "release")
    assert (step["action"], step["reasons"]) == ("mend_record", ["independence", "trust"])
    said = _text(capsys, "verification", "plan", "--policy", "release")
    assert "it passed and does not count: say in the marker what its oracle shares" in said
    assert "\n     and also: record it in CI with the attestation key" in said
    gap = _text(capsys, "verification", "gaps", "--policy", "release")
    assert "a passing record does not count here: independence, trust\n" in gap
    (row,) = _audit(capsys)
    assert (row["excluded_by"], row["excluded_also"]) == ("independence", ["trust"])
    assert row["excluded"].startswith("independence: ")
    # a record that was withdrawn has no other fault worth telling
    assert main(["evidence", "revoke", row["evidence_id"], "--reason", "a typo"]) == ExitCode.OK
    (row,) = _audit(capsys)
    assert (row["excluded_by"], row["excluded_also"]) == ("revoked", [])


def test_a_record_of_a_developer_is_made_again_in_ci(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    make("code_test", {"kind": "none", "revision": None}, ci=False)
    (step,) = _plan(capsys, "release")
    assert (step["action"], step["reasons"]) == ("mend_record", ["trust"])
    make("code_test", {"kind": "none", "revision": None})
    assert _plan(capsys, "release") == []


def test_a_study_that_was_not_reported_is_reported(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    make("convergence_study", {"kind": "exact_solution", "revision": "textbook"})
    (step,) = _plan(capsys, "release")
    assert (step["action"], step["reasons"]) == ("mend_record", ["study"])


def test_a_skipped_test_is_run_where_it_can(make: Any, capsys: pytest.CaptureFixture[str]) -> None:
    none = {"kind": "none", "revision": None}
    for ci in (True, False):
        make("code_test", none, body='pytest.skip("no such tool here")', ci=ci)
        for policy in ("development", "release"):
            (step,) = _plan(capsys, policy)
            assert step["action"] == "run_skipped"
    said = _text(capsys, "verification", "plan")
    assert "     test_arith.py::test_double\n     at x=3\n" in said
    assert "no verdict yet (no such tool here): run it with --ykn-evidence, where" in said
    assert "missing_scenario x=3\n    its test has no verdict: no such tool here\n" in _text(
        capsys, "verification", "gaps"
    )


def test_many_steps_are_counted_before_they_are_listed(
    make: Any, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    make("independent_numerical_test", HAND)
    monkeypatch.setattr(verification, "DIFF_LINES", 0)
    said = _text(capsys, "verification", "plan", "--policy", "release").splitlines()
    assert said[1].startswith("  1 x mend record (independence): say in the marker what its")
    assert said[2] == "  ... 1 more (--json lists all)"
    said = _text(capsys, "verification", "assumptions").splitlines()
    assert said == [
        "1 claim(s), 0 with a stated shared dependency",
        "1 have an independent test that does not say what it shares (SE4017)",
        "... 1 more claim(s) state none (--claim picks one)",
    ]


def test_the_audit_ends_with_what_it_found(make: Any, capsys: pytest.CaptureFixture[str]) -> None:
    make("independent_numerical_test", HAND)
    said = _text(capsys, "evidence", "audit", "--policy", "release").splitlines()
    assert said[-2] == "codes: SE4005 1, SE4011 1, SE4017 1"  # and it is no Git repository
    assert said[-1].startswith("policy release: 1 claim(s) (1 unsupported), 0/1 method(s)")
