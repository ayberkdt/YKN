"""Verification studies end to end (ADR-0018): a pytest run reports the raw numbers, the audit
recomputes the verdict and the coverage report gives the verification level.

The project has one quadrature rule and one claim; the tests report order, grid and coverage
studies through ``ykn.evidence.pytest_plugin`` and are run in process with ``pytester``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import assertion, coverage, plan
from ykn.evidence.store import EvidenceLog, derive_states
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
CLAIM = "pkg.quad.midpoint#order"

METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.quad.midpoint",
    operation="quad.midpoint",
    summary="composite midpoint rule",
    inputs=[{"name": "n", "semantic": "count", "shape": [], "unit": None}],
    outputs=[{"name": "q", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.quad.midpoint#order", "proposition": "second order",
         "requirement": {"kind": "code_test"}, "scope": {"integrand": {"set": ["exp"]}}},
    ],
)
def midpoint(f, a, b, n):
    h = (b - a) / n
    return h * sum(f(a + (i + 0.5) * h) for i in range(n))
"""

HEADER = """
import math
import pytest
from pkg.quad import midpoint
from ykn.evidence.pytest_plugin import (
    observe_area,
    observe_coverage,
    observe_grids,
    observe_lsq_grids,
    observe_order,
    observe_study,
    observe_validation,
)

CLAIM = "pkg.quad.midpoint#order"
AT = {"integrand": {"set": ["exp"]}}
EXACT = {"kind": "exact_solution", "revision": "integral of exp on [0, 1] is e - 1"}
MEASURED = {"kind": "experimental", "revision": "bench run 2026-12-18"}


def error(n):
    return abs(midpoint(math.exp, 0.0, 1.0, n) - (math.e - 1.0))
"""

TESTS = {
    "point": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, oracle=EXACT)
def test_point():
    assert error(64) < 1e-4
""",
    "order": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study", oracle=EXACT)
def test_order():
    observe_order([(1 / n, error(n)) for n in (8, 16, 32, 64)], formal_order=2, tolerance=0.1)
""",
    "wrong_order": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study", oracle=EXACT)
def test_wrong_order():
    # claims fourth order; the midpoint rule is second order, and the test asserts nothing
    observe_order([(1 / n, error(n)) for n in (8, 16, 32, 64)], formal_order=4, tolerance=0.1)
""",
    "bare": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study", oracle=EXACT)
def test_bare():
    assert error(64) < error(32)
""",
    "grids": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study")
def test_grids():
    values = [(1 / n, midpoint(math.exp, 0.0, 1.0, n)) for n in (16, 32, 64)]
    observe_grids(values, formal_order=2, tolerance=0.1, error_bound=1e-4)
""",
    "numpy_order": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study", oracle=EXACT)
def test_numpy_order():
    np = pytest.importorskip("numpy")
    levels = [(np.float64(1 / n), np.float64(error(n))) for n in (8, 16, 32, 64)]
    observe_order(levels, formal_order=np.float64(2), tolerance=0.1)
""",
    "fake_validation": """
@pytest.mark.ykn_claim(
    CLAIM, scope=AT, kind="experimental_validation",
    oracle={"kind": "manufactured_universe", "revision": "synthetic"},
)
def test_fake_validation():
    assert True
""",
    "goal": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study")
def test_goal():
    # the midpoint rule misses h^2/24 (f'(1) - f'(0)) + O(h^4): an estimate without the answer
    levels = [{"h": 1 / n, "value": midpoint(math.exp, 0.0, 1.0, n),
               "estimate": (math.e - 1) / (24 * n * n)} for n in (8, 16, 32)]
    observe_study("goal", levels=levels, tolerance=0.05, order_tolerance=0.05, error_bound=1e-4)
""",
    "taylor": """
@pytest.mark.ykn_claim(CLAIM, scope=AT)
def test_taylor():
    # d/db of the integral of e^x over [0, b] is e^b; here at b = 1
    values = [{"epsilon": e, "value": midpoint(math.exp, 0.0, 1.0 + e, 4096)}
              for e in (0.02, 0.01, 0.005)]
    observe_study("taylor", value=midpoint(math.exp, 0.0, 1.0, 4096), derivative=math.e,
                  steps=values, tolerance=0.1, max_derivative_error=1e-4)
""",
    "certificate": """
@pytest.mark.ykn_claim(
    CLAIM, kind="certified_numeric_bound", scope={**AT, "n": {"points": [2]}},
    oracle={"kind": "certified_bound", "revision": "exact recheck by the audit"},
)
def test_certificate():
    # weights of the two-point midpoint rule: w0 + w1 = 1, w0 x0 + w1 x1 = 1/2
    observe_study("certificate", form="linear_system", matrix=[[1, 1], [0.25, 0.75]],
                  rhs=[1, 0.5], solution=[0.5, 0.5], inverse=[[1.5, -2], [-0.5, 2]],
                  error_bound=1e-15)
""",
    "lsq_grids": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="convergence_study")
def test_lsq_grids():
    levels = [(1 / n, midpoint(math.exp, 0.0, 1.0, n)) for n in (8, 16, 32, 64)]
    observe_lsq_grids(levels, formal_order=2, error_bound=1e-4)
""",
    "validation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_validation():
    # the "measurement" is the exact value with a stated uncertainty
    observe_validation(simulation=midpoint(math.exp, 0.0, 1.0, 64), measured=math.e - 1.0,
                       u_num=1e-5, u_input=0.0, u_measured=1e-4, required=1e-3,
                       independence="declared", confidence=0.95, error_distribution="normal")
""",
    "undeclared_validation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_undeclared_validation():
    # the same comparison, silent on whether its errors are independent (ADR-0021)
    observe_validation(simulation=midpoint(math.exp, 0.0, 1.0, 64), measured=math.e - 1.0,
                       u_num=1e-5, u_input=0.0, u_measured=1e-4, required=1e-3,
                       confidence=0.95, error_distribution="normal")
""",
    "unqualified_validation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_unqualified_validation():
    # the same comparison, silent on how often the model error may lie beyond u_val (ADR-0038)
    observe_validation(simulation=midpoint(math.exp, 0.0, 1.0, 64), measured=math.e - 1.0,
                       u_num=1e-5, u_input=0.0, u_measured=1e-4, required=1e-3,
                       independence="declared")
""",
    "repeated_validation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_repeated_validation():
    # the uncertainty of the measurement comes from three repetitions
    observe_validation(simulation=midpoint(math.exp, 0.0, 1.0, 64), measured=math.e - 1.0,
                       u_num=0.0, u_input=0.0, u_measured=1e-4, required=1e-3,
                       independence="declared", confidence=0.95, error_distribution="normal",
                       degrees_of_freedom={"u_measured": 2})
""",
    "area": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_area():
    model = [midpoint(math.exp, 0.0, 1.0, n) for n in (32, 64, 128)]
    observe_area(model, [math.e - 1.0 - 1e-5, math.e - 1.0 + 1e-5], max_area=1e-3)
""",
    "metamorphic": """
@pytest.mark.ykn_claim(CLAIM, scope=AT)
def test_metamorphic():
    # the integral over [0, 1] of exp(x + c) is e^c times that of exp(x)
    cases = [{"expected": math.exp(c) * midpoint(math.exp, 0.0, 1.0, 64),
              "observed": midpoint(lambda x: math.exp(x + c), 0.0, 1.0, 64)} for c in (0.5, 1.0)]
    observe_study("metamorphic", relation="shift scales the integral", cases=cases,
                  tolerance=1e-12)
""",
    "crps": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_crps():
    members = [midpoint(math.exp, 0.0, 1.0, n) for n in (16, 32, 64, 128)]
    observe_study("crps", cases=[{"members": members, "observed": math.e - 1.0}],
                  max_score=1e-3)
""",
    "broken_relation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT)
def test_broken_relation():
    observe_study("metamorphic", relation="wrong", tolerance=1e-12,
                  cases=[{"expected": 1.0, "observed": 2.0}])
""",
    "enclosure": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="certified_numeric_bound",
                       oracle={"kind": "certified_bound", "revision": "CAPD 6.0"})
def test_enclosure():
    import hashlib, pathlib
    digest = hashlib.sha256(pathlib.Path("capd.out").read_bytes()).hexdigest()
    observe_study("enclosure", tool="CAPD 6.0", certificate=digest,
                  certificate_path="capd.out", max_width=0.1,
                  intervals=[{"lower": 1.71, "upper": 1.72, "value": math.e - 1.0}])
""",
    "bare_validation": """
@pytest.mark.ykn_claim(CLAIM, scope=AT, kind="experimental_validation", oracle=MEASURED)
def test_bare_validation():
    assert True
""",
    "universe": """
@pytest.mark.ykn_claim(
    CLAIM, scope=AT, kind="independent_numerical_test",
    oracle={"kind": "manufactured_universe", "revision": "normal noise, sigma 1",
            "shared_dependencies": []},
)
def test_universe():
    import random
    rng = random.Random(7)
    trials = []
    for _ in range(2000):
        truth = rng.gauss(0.0, 1.0)
        trials.append((-1.6448536269514722, 1.6448536269514722, truth))  # 90 % interval
    observe_coverage(trials, nominal=0.9, confidence=0.95, max_width=0.05)
""",
}


@pytest.fixture
def project(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv(ENV_KEY, raising=False)
    monkeypatch.delenv(ENV_KEY_ID, raising=False)
    root = pytester.path
    (root / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "quad.py").write_text(METHOD, encoding="utf-8")
    monkeypatch.syspath_prepend(str(root / "src"))
    return root


@pytest.fixture
def make(project: Path, pytester: pytest.Pytester) -> Any:
    def run(*names: str) -> Path:
        body = HEADER + "".join(TESTS[n] for n in names)
        (project / "test_studies.py").write_text(body, encoding="utf-8")
        result = pytester.runpytest(*PLUGIN)
        result.assert_outcomes(passed=len(names))
        return project

    return run


def _claim(root: Path, policy: str = "development") -> tuple[dict[str, Any], dict[str, str]]:
    report = run_audit(load_config(cwd=root), policy=policy, work_tree=CLEAN)
    (claim,) = [c for c in report.claims if c["claim_id"] == CLAIM]
    codes = {d.code: d.severity for d in report.diagnostics}
    return claim, codes


def _rows(claim: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        r["kind"] + ("" if r["study"] is None else ":" + r["study"]["kind"]): r
        for r in claim["evidence"]
    }


def test_a_verified_order_study_raises_the_claim_to_code_verified(make: Any) -> None:
    root = make("point", "order")
    claim, codes = _claim(root)
    assert codes == {}
    order = _rows(claim)["convergence_study:order"]
    assert order["counted"] is True
    assert order["study"]["verdict"] == "verified"
    assert order["oracle_kind"] == "exact_solution"
    (row,) = coverage([claim])["claims"]
    assert (row["vv"]["level"], row["vv"]["name"]) == (2, "code_verified")
    assert row["vv"]["next"] == "solution_verified"
    (step,) = [s for s in plan(coverage([claim])) if s["claim_id"] == CLAIM]
    assert (step["action"], step["next"]) == ("raise_level", "solution_verified")
    assert "observe_grids" in step["hint"]


def test_a_pass_whose_numbers_show_another_order_is_not_counted(make: Any) -> None:
    root = make("point", "wrong_order")
    claim, codes = _claim(root)
    assert codes == {"SE4014": "error"}
    wrong = _rows(claim)["convergence_study:order"]
    assert wrong["counted"] is False
    assert "not both within 0.1 of the formal order 4" in wrong["excluded"]
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["level"] == 1


def test_a_convergence_study_without_numbers_counts_only_under_development(make: Any) -> None:
    root = make("point", "bare")
    claim, codes = _claim(root, "development")
    assert codes == {"SE4015": "warning"}
    assert _rows(claim)["convergence_study"]["counted"] is True
    claim, codes = _claim(root, "release")
    assert codes.get("SE4015") == "error"
    assert _rows(claim)["convergence_study"]["counted"] is False


def test_three_grids_reach_solution_verified_only_above_code_verified(make: Any) -> None:
    root = make("point", "grids")
    claim, codes = _claim(root)
    assert codes == {}
    assert _rows(claim)["convergence_study:grid"]["study"]["verdict"] == "verified"
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["rungs"]["solution_verified"] is True
    assert row["vv"]["level"] == 1  # no order study: the ladder stops at tested
    root = make("point", "order", "grids")
    claim, _ = _claim(root)
    (row,) = coverage([claim])["claims"]
    assert (row["vv"]["level"], row["vv"]["next"]) == (3, "validated")


def test_a_manufactured_universe_checks_the_uncertainty(make: Any) -> None:
    root = make("point", "universe")
    claim, codes = _claim(root)
    assert codes == {}
    universe = _rows(claim)["independent_numerical_test:coverage"]
    assert universe["study"]["verdict"] == "verified"
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["uq_checked"] is True


def test_a_study_that_cannot_be_judged_fails_the_test_at_once(
    project: Path, pytester: pytest.Pytester
) -> None:
    bad = """
@pytest.mark.ykn_claim(CLAIM, kind="convergence_study", oracle=EXACT)
def test_bad():
    observe_order([(0.1, 1.0), (0.05, 0.25)], formal_order=2, tolerance=0.1)
"""
    (project / "test_studies.py").write_text(HEADER + bad, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN)
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*order study: levels must be a list of 3*"])


def test_numpy_floats_are_recorded_and_verified(make: Any) -> None:
    # found in review: a test passing numpy floats passed, then the audit refused its record
    pytest.importorskip("numpy")
    root = make("point", "numpy_order")
    claim, codes = _claim(root)
    assert codes == {}
    assert _rows(claim)["convergence_study:order"]["study"]["verdict"] == "verified"


def test_revoking_a_refused_study_clears_its_error(make: Any) -> None:
    # found in review: SE4014 stayed after the record was revoked, so the log could not recover
    root = make("point", "wrong_order")
    _, codes = _claim(root)
    assert codes == {"SE4014": "error"}
    log = EvidenceLog(root)
    states, _ = derive_states(log.read().events)
    (wrong,) = [
        state.evidence.evidence_id
        for state in states.values()
        if state.evidence is not None and state.evidence.kind == "convergence_study"
    ]
    log.revoke(wrong, reason="stated the wrong order", source="test")
    _, codes = _claim(root)
    assert "SE4014" not in codes


def test_synthetic_data_never_reaches_validated(make: Any) -> None:
    # found in review: an experimental_validation with a manufactured_universe oracle
    # reached level 4
    root = make("point", "order", "grids", "fake_validation")
    claim, _ = _claim(root)
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["rungs"]["validated"] is False
    assert row["vv"]["level"] == 3


def test_a_study_in_a_test_of_the_wrong_kind_fails_at_once(
    project: Path, pytester: pytest.Pytester
) -> None:
    # found in review: observe_order in a code_test passed and was refused only by the audit
    wrong = """
@pytest.mark.ykn_claim(CLAIM, oracle=EXACT)
def test_wrong_kind():
    observe_order([(1 / n, error(n)) for n in (8, 16, 32)], formal_order=2, tolerance=0.1)
"""
    (project / "test_studies.py").write_text(HEADER + wrong, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN)
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*order study in a test tagged code_test*"])


def test_a_measured_comparison_reaches_validated(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make("point", "order", "lsq_grids", "validation")
    claim, codes = _claim(root)
    assert codes == {}
    rows = _rows(claim)
    assert rows["convergence_study:lsq_grid"]["study"]["verdict"] == "verified"
    assert rows["experimental_validation:validation"]["study"]["verdict"] == "verified"
    # found in review: the declared thresholds did not reach the audit report
    assert rows["experimental_validation:validation"]["study"]["values"]["required"] == "0.001"
    assert rows["convergence_study:lsq_grid"]["study"]["values"]["error_bound"] == "0.0001"
    (row,) = coverage([claim])["claims"]
    assert (row["vv"]["level"], row["vv"]["name"], row["vv"]["next"]) == (4, "validated", None)
    # what may be said about the claim says how sure its measurement makes it (ADR-0038)
    measured = rows["experimental_validation:validation"]["evidence_id"]
    assert row["levels"] == {measured: "0.95"}
    answer = assertion(row, {})
    assert (answer["may_assert"], answer["confidence"]) == (
        True,
        {"records": 1, "at_least": "0.95"},
    )
    assert answer["say"].endswith(
        " It rests on 1 statistical record(s), which all hold with probability at least 0.95."
    )
    capsys.readouterr()
    assert main(["verification", "coverage"]) == ExitCode.OK
    shown = "  1 statistical record(s) cover it; all hold with probability at least 0.95\n"
    assert shown in capsys.readouterr().out
    assert main(["verification", "case"]) == ExitCode.OK
    argued = capsys.readouterr().out.replace("\\", "")
    assert f"Record {measured}: passing experimental_validation" in argued
    assert "with a validation study (verified at confidence 0.95)" in argued
    assert "with a lsq_grid study (verified)" in argued
    root = make("point", "order", "grids", "area")
    claim, codes = _claim(root)
    assert codes == {}
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["level"] == 4


def test_the_degrees_of_freedom_reach_the_audit(make: Any) -> None:
    claim, codes = _claim(make("point", "repeated_validation"))
    assert codes == {}
    study = _rows(claim)["experimental_validation:validation"]["study"]
    assert study["verdict"] == "verified"
    assert study["values"]["degrees_of_freedom"] == {"u_measured": 2}
    assert study["values"]["effective_degrees_of_freedom"] == 2
    # Student's factor for two degrees of freedom, not the 1.96 of a known u (GUM Table G.2)
    assert float(study["values"]["coverage_factor"]) == pytest.approx(4.30, abs=0.005)


@pytest.mark.parametrize(
    ("test", "silent_on"),
    [("undeclared_validation", "independent"), ("unqualified_validation", "level of confidence")],
)
def test_a_validation_silent_on_an_assumption_is_conditional(
    make: Any, test: str, silent_on: str
) -> None:
    # ADR-0021: the root-sum-square u_val needs independent errors. ADR-0038: u_val is one
    # standard deviation. Before, both were verified
    root = make("point", "order", "lsq_grids", test)
    claim, codes = _claim(root, "development")
    assert codes == {"SE4016": "warning"}
    record = _rows(claim)["experimental_validation:validation"]
    assert record["study"]["verdict"] == "conditional"
    (reason,) = record["study"]["reasons"]
    assert silent_on in reason
    assert record["counted"] is True  # development: it counts towards support only
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["level"] == 3  # the validated rung needs a verified study
    assert row["assurance"]["physical_validation"] == "open"
    scoped = row["assurance_scoped"]["dimensions"]["physical_validation"]
    assert scoped["status"] == "open"
    assert [n["rule"] for n in scoped["notes"]] == ["SA102"]
    claim, codes = _claim(root, "release")
    assert codes.get("SE4016") == "error"
    assert _rows(claim)["experimental_validation:validation"]["counted"] is False


def test_an_experimental_validation_without_a_study_does_not_validate(make: Any) -> None:
    # ADR-0019: the record kind alone no longer reaches the top rung; the record still counts
    root = make("point", "order", "grids", "bare_validation")
    claim, codes = _claim(root)
    assert "SE4015" not in codes
    assert _rows(claim)["experimental_validation"]["counted"] is True
    (row,) = coverage([claim])["claims"]
    assert (row["vv"]["level"], row["vv"]["next"]) == (3, "validated")


def test_any_reliability_study_runs_end_to_end(make: Any) -> None:
    # ADR-0020: observe_study reports a metamorphic relation and a CRPS; the audit judges
    # both and the profile shows the dimensions they speak to
    root = make("point", "order", "grids", "metamorphic", "crps")
    claim, codes = _claim(root)
    assert codes == {}
    rows = _rows(claim)
    assert rows["code_test:metamorphic"]["study"]["verdict"] == "verified"
    assert rows["experimental_validation:crps"]["study"]["verdict"] == "verified"
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["level"] == 4
    assert row["assurance"]["code_verification"] == "met"
    assert row["assurance"]["physical_validation"] == "met"


def test_a_broken_relation_is_refused_by_the_audit(make: Any) -> None:
    root = make("point", "broken_relation")
    claim, codes = _claim(root)
    assert codes.get("SE4014") == "error"
    assert _rows(claim)["code_test:metamorphic"]["counted"] is False


def test_the_audit_hashes_the_certificate_an_enclosure_names(project: Path, make: Any) -> None:
    # external review: an enclosure needs a certificate the audit can check; YKN hashes the
    # project file and refuses a study whose file changed, still never rechecking the rigor
    (project / "capd.out").write_text("CAPD 6.0 enclosure of e - 1\n", encoding="utf-8")
    root = make("point", "enclosure")
    claim, codes = _claim(root)
    assert codes == {}
    row = _rows(claim)["certified_numeric_bound:enclosure"]
    assert row["study"]["verdict"] == "verified"
    (row_profile,) = coverage([claim])["claims"]
    assert row_profile["assurance"]["formal_assurance"] == "claimed"
    (project / "capd.out").write_text("edited afterwards\n", encoding="utf-8")
    claim, codes = _claim(root)
    assert codes.get("SE4014") == "error"
    assert (
        "does not match" in _rows(claim)["certified_numeric_bound:enclosure"]["study"]["reasons"][0]
    )


def test_a_certificate_is_rechecked_by_the_audit(make: Any) -> None:
    root = make("point", "certificate")
    claim, codes = _claim(root)
    assert codes == {}
    study = _rows(claim)["certified_numeric_bound:certificate"]["study"]
    assert study["verdict"] == "verified"
    assert "nonsingular and the solution is within 0 of the exact one" in study["values"]["shows"]
    (row,) = coverage([claim])["claims"]
    formal = row["assurance_scoped"]["dimensions"]["formal_assurance"]
    # exact for the two-point rule; the claim does not speak of n
    assert (formal["rigor"], formal["status"]) == ("checked", "unknown")


def test_a_certificate_cannot_be_recorded_over_a_range(
    project: Path, pytester: pytest.Pytester
) -> None:
    ranged = TESTS["certificate"].replace('{"points": [2]}', '{"interval": [1, 100]}')
    (project / "test_studies.py").write_text(HEADER + ranged, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN)
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*not over the range the record states for n*"])


def test_goal_and_derivative_studies_raise_their_dimensions(make: Any) -> None:
    root = make("order", "goal", "taylor")
    claim, codes = _claim(root)
    assert codes == {}
    assert _rows(claim)["convergence_study:goal"]["study"]["verdict"] == "verified"
    assert _rows(claim)["code_test:taylor"]["study"]["verdict"] == "verified"
    (row,) = coverage([claim])["claims"]
    assert row["vv"]["name"] == "solution_verified"
    profile = row["assurance"]
    assert (profile["code_verification"], profile["solution_verification"]) == ("met", "met")
