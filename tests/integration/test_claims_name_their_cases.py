"""A claim says for which cases it holds, in decimals too (ADR-0041, ADR-0042), with real runs.

The first test is the story behind the decision: a wrong formula, tried once at ``a = 1`` where
it is right by accident, was reported as established as long as nobody said for which orbits.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import AuditReport, run_audit
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
METHOD = "pkg.orbit.period"
CLAIM = f"{METHOD}#kepler"
MU = 398600.4418
RIGHT = "2 * math.pi * math.sqrt(a**3 / mu)"
WRONG = "2 * math.pi * math.sqrt(a**2 / mu)"
CASES = [(7000.0, MU, 5828.516638), (42164.0, MU, 86163.570551)]
SCOPE = {"a": {"points": [7000, 42164.0]}, "mu": {"points": [MU]}}
KEPT = {"a": {"points": [7000, 42164]}, "mu": {"points": ["398600.4418"]}}

HEAD = f"""
import pytest
from pkg.orbit import period
from ykn.evidence.pytest_plugin import observe, observe_scenario

CLAIM = "{CLAIM}"
"""
TABLE = f"""
@pytest.mark.ykn_claim(CLAIM)
@pytest.mark.parametrize("a, mu, expected", {CASES!r})
def test_period(a, mu, expected):
    observe_scenario(a=a, mu=mu)
    assert period(a, mu) == pytest.approx(expected, rel=1e-6)
"""


@pytest.fixture
def make(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A project whose function is untouched: what is claimed of it stands in a file beside it."""
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    monkeypatch.chdir(root)

    def write(test: str, scope: Any = None, formula: str = RIGHT, **claim: Any) -> Path:
        (root / "pyproject.toml").write_text(
            '[tool.ykn]\nroots = ["src"]\nsidecars = ["claims/*.method.json"]\n'
            'claims = ["claims/*.claim.json"]\n[tool.pytest.ini_options]\npythonpath = ["src"]\n',
            encoding="utf-8",
        )
        package = root / "src" / "pkg"
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "orbit.py").write_text(
            f"import math\n\n\ndef period(a, mu):\n    return {formula}\n", encoding="utf-8"
        )
        stated = {
            "claim_id": CLAIM,
            "proposition": "T = 2 pi sqrt(a^3 / mu)",
            "requirement": {"kind": "code_test"},
            **({} if scope is None else {"scope": scope}),
            **claim,
        }
        document = {
            "schema_version": "1.0",
            "method_id": METHOD,
            "operation": "orbit.period",
            "implementations": [{"symbol": METHOD}],
            "required_claims": [stated],
        }
        (root / "claims").mkdir(exist_ok=True)
        path = root / "claims" / "period.method.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        (root / "test_period.py").write_text(HEAD + test, encoding="utf-8")
        return root

    return write


def _audit(root: Path, policy: str = "development") -> AuditReport:
    return run_audit(load_config(cwd=root), policy=policy, work_tree=CLEAN)


def _row(root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    report = _audit(root)
    (claim,) = report.claims
    return claim, {d.code: d.message for d in report.diagnostics}


def test_a_wrong_formula_is_not_established_by_a_test_that_names_no_case(
    make: Any, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    once = """
@pytest.mark.ykn_claim(CLAIM)
def test_period():
    assert period(1.0, 1.0) == pytest.approx(6.283185307179586)
"""
    root = make(once, formula=WRONG)
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=1)
    claim, codes = _row(root)
    assert claim["support"] == "unsupported"
    assert list(codes) == ["SE4025"]
    assert 'state its scope, such as {"n": {"points": [1, 2]}}' in codes["SE4025"]
    capsys.readouterr()
    assert main(["verification", "assertable", "--claim", CLAIM]) == ExitCode.POLICY_VIOLATION
    said = capsys.readouterr().out
    assert "[not established]" in said
    assert "(the claim does not say for which cases it holds)" in said
    assert main(["verification", "plan"]) == ExitCode.OK
    assert "say for which cases it holds: the scope of the claim" in capsys.readouterr().out

    # said, the same formula fails where it is wrong
    make(TABLE, SCOPE, formula=WRONG)
    pytester.runpytest(*PLUGIN).assert_outcomes(failed=2)
    assert _row(root)[0]["support"] == "contradicted"


def test_a_file_beside_the_code_and_one_test_are_enough(
    make: Any, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make(TABLE, SCOPE)
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=2)
    claim, codes = _row(root)
    assert (claim["support"], codes, claim["scope"]) == ("supported", {}, KEPT)
    scopes = sorted((r["scope"] for r in claim["evidence"]), key=str)
    assert scopes == [
        {"a": {"points": [a]}, "mu": {"points": ["398600.4418"]}} for a in (42164, 7000)
    ]
    capsys.readouterr()
    asked = ("verification", "assertable", "--claim", CLAIM, "--at")
    assert main([*asked, "a=7000.0"]) == ExitCode.OK
    assert main([*asked, "mu=398600.4418"]) == ExitCode.OK  # the number that the record holds
    assert main([*asked, "mu=0.5"]) == ExitCode.POLICY_VIOLATION
    assert (
        "says nothing about mu=0.5: it lies outside the claim's target" in capsys.readouterr().out
    )
    assert main(["verification", "case", "--output", "case.html"]) == ExitCode.OK
    page = (root / "case.html").read_text("utf-8").replace("\N{NO-BREAK SPACE}", " ")
    assert "398\N{NARROW NO-BREAK SPACE}600.4418" in page


def test_the_contract_of_the_side_file_is_the_code_it_names(make: Any) -> None:
    """The digest is left out of the file, so the file does not go stale with each change."""
    root = make(TABLE, SCOPE)

    def entry() -> dict[str, Any]:
        inputs = collect_inputs(load_config(cwd=root))
        built = build_catalog(inputs.sources, sidecars=inputs.sidecars, settings=inputs.settings)
        assert built.catalog is not None
        assert built.diagnostics == ()
        (found,) = built.catalog["methods"]
        (symbol,) = [s for s in built.catalog["symbols"] if s["symbol"] == METHOD]
        assert symbol["status"] == "extracted"  # declared, without a decorator in the code
        return dict(found)

    before = entry()
    (code,) = before["spec"]["implementations"]
    assert (code["backend"], code["source_digest"][:7]) == ("python", "sha256:")
    assert before["spec"]["schema_version"] == "1.3"
    assert before["location"] == "src/pkg/orbit.py:4"
    make(TABLE, SCOPE, formula=WRONG)
    (changed,) = entry()["spec"]["implementations"]
    assert changed["source_digest"] != code["source_digest"]


def test_a_scope_no_record_can_hold_is_a_problem_of_the_file(make: Any) -> None:
    root = make(TABLE, {"a": {"points": [None]}})
    report = _audit(root)
    said = [d.message for d in report.diagnostics if d.code == "SE1001"]
    assert any("scope" in m and "strings and finite numbers only" in m for m in said), said


# --- what a test observed ------------------------------------------------------------------------


def _ran(root: Path) -> list[dict[str, Any]]:
    return sorted((r["scope"] for r in _row(root)[0]["evidence"]), key=str)


def test_a_marker_without_a_scope_takes_what_the_test_observed(
    make: Any, pytester: pytest.Pytester
) -> None:
    loop = """
@pytest.mark.ykn_claim(CLAIM)
def test_together():
    for a, body in ((7000, "earth"), (0.5, "moon")):
        observe_scenario(a=a, body=body)

@pytest.mark.ykn_claim(CLAIM)
def test_alone():
    for a in (0.25, 1.0):
        observe("a", a)

@pytest.mark.ykn_claim(CLAIM)
def test_truth():
    observe_scenario(fast=True, sure=False)

@pytest.mark.ykn_claim(CLAIM)
def test_kinds():
    for grid in (8, "adaptive", 0.5):
        observe("grid", grid)

@pytest.mark.ykn_claim(CLAIM)
def test_nothing():
    pass
"""
    root = make(loop, SCOPE)
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=5)
    assert _ran(root) == [
        {"a": {"points": ["0.25", 1]}},
        {"a": {"points": ["0.5"]}, "body": {"set": ["moon"]}},
        {"a": {"points": [7000]}, "body": {"set": ["earth"]}},
        {"fast": {"set": ["true"]}, "sure": {"set": ["false"]}},
        {"grid": {"set": [8, "adaptive", "0.5"]}},
        {},
    ]


def test_numbers_of_a_library_and_truth_values_are_observed_as_what_they_are(
    make: Any, pytester: pytest.Pytester
) -> None:
    pytest.importorskip("numpy")
    odd = """
import numpy as np

@pytest.mark.ykn_claim(CLAIM)
def test_library():
    observe_scenario(a=np.float64(0.1), n=np.int32(3), single=np.float32(0.5), whole=np.float64(2),
                     fast=True, name=np.str_("x"))
"""
    root = make(odd, SCOPE)
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=1)
    assert _ran(root) == [
        {
            "a": {"points": ["0.1"]},
            "fast": {"set": ["true"]},
            "n": {"points": [3]},
            "name": {"set": ["x"]},
            "single": {"points": ["0.5"]},
            "whole": {"points": [2]},
        }
    ]


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("[1, 2]", "x is a text or a finite number, not list"),
        ("float('nan')", "x is a text or a finite number, not nan"),
        ("None", "x is a text or a finite number, not NoneType"),
        ("1j", "x is a text or a finite number, not complex"),
    ],
)
def test_what_cannot_be_observed_fails_the_test_and_says_why(
    make: Any, pytester: pytest.Pytester, value: str, said: str
) -> None:
    make(f"\n@pytest.mark.ykn_claim(CLAIM)\ndef test_odd():\n    observe('x', {value})\n", SCOPE)
    result = pytester.runpytest(*PLUGIN)
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines([f"*{said.replace('[', '[[]')}*give an array or an object*"])


def test_a_marker_may_state_floats(make: Any, pytester: pytest.Pytester) -> None:
    stated = f"""
@pytest.mark.ykn_claim(CLAIM, scope={SCOPE!r})
def test_stated():
    for a in (7000.0, 42164):
        observe("a", a)
"""
    root = make(stated, SCOPE)
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=1)
    assert _ran(root) == [KEPT]
    assert _row(root)[0]["support"] == "supported"


# --- the same in the other places ----------------------------------------------------------------


def test_a_decorator_states_decimals_as_text(make: Any, pytester: pytest.Pytester) -> None:
    root = make(TABLE)
    (root / "claims" / "period.method.json").unlink()
    contract = f"""
import math
from ykn import scientific_method


@scientific_method(
    "{METHOD}", operation="orbit.period", summary="period of an orbit",
    inputs=[{{"name": "a", "semantic": "length", "shape": [], "unit": "km"}}],
    outputs=[{{"name": "t", "semantic": "time", "shape": [], "unit": "s"}}],
    conditions=[], capabilities={{"deterministic": True}}, limitations=[],
    required_claims=[
        {{"claim_id": "{CLAIM}", "proposition": "T = 2 pi sqrt(a^3 / mu)",
         "scope": {{"a": {{"points": [7000, 42164]}}, "mu": {{"points": ["398600.4418"]}}}},
         "requirement": {{"kind": "code_test"}}}},
    ],
)
def period(a, mu):
    return {RIGHT}
"""
    (root / "src" / "pkg" / "orbit.py").write_text(contract, encoding="utf-8")
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=2)
    claim, codes = _row(root)
    assert (claim["support"], codes, claim["scope"]) == ("supported", {}, KEPT)


def test_a_claim_file_says_where_when_the_contract_does_not(
    make: Any, pytester: pytest.Pytester
) -> None:
    root = make(TABLE)
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "T = 2 pi sqrt(a^3 / mu)",
        "scope": SCOPE,
        "requirement": {"kind": "code_test"},
    }
    (root / "claims" / "kepler.claim.json").write_text(json.dumps(claim), encoding="utf-8")
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=2)
    row, codes = _row(root)
    assert (row["support"], codes, row["scope"]) == ("supported", {}, KEPT)
    assert row["origin"] == ["contract", "claim_file"]
