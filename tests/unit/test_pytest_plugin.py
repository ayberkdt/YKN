"""The pytest evidence plugin (ROADMAP P3.4), exercised with ``pytester``.

Each test writes a small project (``pyproject.toml`` with ``[tool.ykn]``, a
package with one scientific method, and a test module) into the pytester
directory and runs pytest on it in process with ``-p
ykn.evidence.pytest_plugin``. The records it writes are then read back from
the evidence log and checked against the run artifact.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID, AttestationKey, verify
from ykn.evidence.audit import run_audit
from ykn.evidence.records import Evidence
from ykn.evidence.runs import ARTIFACT_SCHEMA, mismatch
from ykn.evidence.store import EvidenceLog, derive_states
from ykn.evidence.subject import subject_revision
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)

METHOD = """
from ykn import scientific_method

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
#: The marker of a test at the one case that the claim is about.
MARK = "@pytest.mark.ykn_claim('pkg.arith.double#exact', scope={'x': {'points': [1]}})\n"

TESTS = """
import pytest

CLAIM = "pkg.arith.double#exact"

@pytest.mark.ykn_claim(CLAIM, scope={"x": {"points": [1, 2]}})
def test_pass():
    assert 2 * 2 == 4

@pytest.mark.ykn_claim(CLAIM, scope={"x": {"points": [3]}})
def test_fail():
    assert 2 * 3 == 7

@pytest.mark.ykn_claim(CLAIM)
@pytest.mark.skip(reason="not today")
def test_skip():
    pass

@pytest.mark.ykn_claim(CLAIM)
@pytest.mark.xfail(reason="known gap", strict=True)
def test_xfail():
    assert False

@pytest.fixture
def broken():
    raise RuntimeError("setup broke")

@pytest.mark.ykn_claim(CLAIM)
def test_setup_error(broken):
    pass

def test_unmarked():
    pass
"""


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
    (package / "arith.py").write_text(METHOD, encoding="utf-8")
    (root / "test_claims.py").write_text(TESTS, encoding="utf-8")
    return root


def _records(root: Path) -> dict[str, Evidence]:
    contents = EvidenceLog(root).read()
    assert contents.diagnostics == ()
    states, found = derive_states(contents.events)
    assert found == []
    out = {}
    for state in states.values():
        assert state.evidence is not None
        artifact = json.loads((root / str(state.evidence.artifact_uri)).read_text("utf-8"))
        out[artifact["nodeid"].rsplit("::", 1)[1]] = state.evidence
    return out


def _revision(root: Path) -> str | None:
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    return subject_revision(built.catalog["methods"][0])


def test_records_follow_the_real_outcome_of_each_test(
    project: Path, pytester: pytest.Pytester
) -> None:
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(passed=2, failed=1, skipped=1, xfailed=1, errors=1)
    result.stdout.fnmatch_lines(["*ykn evidence*", "*5 evidence record(s) written*"])
    records = _records(project)
    assert {name: r.outcome for name, r in records.items()} == {
        "test_pass": "pass",
        "test_fail": "fail",
        "test_skip": "not_run",
        "test_xfail": "fail",
        "test_setup_error": "inconclusive",
    }
    revision = _revision(project)
    assert revision is not None
    for record in records.values():
        assert record.subject_revision == revision
        assert record.trust == "self_declared"
        assert record.claim_id == "pkg.arith.double#exact"
        assert record.kind == "code_test"
        data = (project / str(record.artifact_uri)).read_bytes()
        assert record.artifact_digest == "sha256:" + hashlib.sha256(data).hexdigest()
        assert mismatch(record, data) is None
    assert dict(records["test_pass"].scope) == {"x": {"points": (1, 2)}}
    artifact: dict[str, Any] = json.loads(
        (project / str(records["test_fail"].artifact_uri)).read_text("utf-8")
    )
    assert artifact["schema"] == ARTIFACT_SCHEMA
    assert artifact["phases"]["call"]["outcome"] == "failed"
    assert artifact["work_tree"]["status"] in ("clean", "dirty", "unknown")
    test_bytes = (project / "test_claims.py").read_bytes()
    assert artifact["test_file"] == {
        "path": "test_claims.py",
        "digest": "sha256:" + hashlib.sha256(test_bytes).hexdigest(),
    }
    assert set(artifact["environment"]) == {"python", "implementation", "platform", "pytest"}


def test_nothing_is_recorded_without_the_option(project: Path, pytester: pytest.Pytester) -> None:
    result = pytester.runpytest(*PLUGIN, "--strict-markers")
    result.assert_outcomes(passed=2, failed=1, skipped=1, xfailed=1, errors=1)
    assert not (project / ".science").exists()


KEY = "synthetic-test-attestation-key-0123456789"


def test_a_ci_run_with_a_key_is_ci_attested_and_signed(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv(ENV_KEY, KEY)
    monkeypatch.setenv(ENV_KEY_ID, "ci-test")
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence", "-k", "test_pass")
    result.stdout.fnmatch_lines(["*ci_attested and signed with HMAC-SHA256 (key id ci-test)*"])
    records = _records(project)
    assert list(records) == ["test_pass"]
    record = records["test_pass"]
    assert record.trust == "ci_attested"
    assert record.attestation is not None
    assert record.attestation["key_id"] == "ci-test"
    key = AttestationKey(KEY.encode(), "ci-test")
    assert verify(record.to_dict(), key) is None
    assert verify(record.to_dict(), AttestationKey(b"another key of thirty-two bytes!", None))
    data = (project / str(record.artifact_uri)).read_bytes()
    assert mismatch(record, data, strict=True) is None


@pytest.mark.parametrize("ci", ["true", ""])
def test_without_ci_or_without_a_key_the_record_is_self_declared(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, ci: str
) -> None:
    """CI=true alone is a claim about the environment, not evidence: no key, no ci_attested."""
    monkeypatch.setenv("CI", ci)
    monkeypatch.delenv(ENV_KEY, raising=False)
    if not ci:
        monkeypatch.setenv(ENV_KEY, KEY)  # a key outside CI does not attest either
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence", "-k", "test_pass")
    why = "CI is set but YKN_ATTESTATION_KEY is not set" if ci else "CI is not set"
    result.stdout.fnmatch_lines([f"*records are self_declared: {why}*"])
    record = _records(project)["test_pass"]
    assert (record.trust, record.attestation) == ("self_declared", None)


def test_a_short_key_does_not_attest(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "1")
    monkeypatch.setenv(ENV_KEY, "short")
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence", "-k", "test_pass")
    result.stdout.fnmatch_lines(["*self_declared: CI is set but*shorter than 32 bytes*"])
    assert _records(project)["test_pass"].trust == "self_declared"


def test_editing_the_test_makes_its_evidence_stale(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run artifact pins the test module; a changed test body is not the test that ran."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv(ENV_KEY, KEY)
    body = f"import pytest\n\n{MARK}def test_pass():\n"
    test = project / "test_claims.py"
    test.write_text(body + "    assert 2 * 2 == 4\n", encoding="utf-8")
    pytester.runpytest(*PLUGIN, "--ykn-evidence")
    config = load_config(cwd=project)
    report = run_audit(config, policy="release", work_tree=CLEAN)
    assert report.claims[0]["support"] == "supported", [str(d) for d in report.diagnostics]
    test.write_text(body + "    assert True\n", encoding="utf-8")
    report = run_audit(config, policy="release", work_tree=CLEAN)
    assert report.claims[0]["support"] == "unsupported"
    assert report.claims[0]["evidence"][0]["applicability"] == "stale"
    codes = {d.code: d.message for d in report.diagnostics}
    assert "test_claims.py changed since the run" in codes["SE4002"]
    test.unlink()
    report = run_audit(config, policy="release", work_tree=CLEAN)
    assert "test_claims.py is missing" in {d.code: d.message for d in report.diagnostics}["SE4002"]


def test_a_failing_test_cannot_be_deleted_away(project: Path, pytester: pytest.Pytester) -> None:
    """ADR-0028 with real runs: the event, the test and its result, deleted one by one."""

    def support() -> str:
        report = run_audit(load_config(cwd=project), policy="development")
        return str(report.claims[0]["support"])

    head = f"import pytest\n\n{MARK}"
    (project / "test_claims.py").write_text(head + "def test_a():\n    pass\n", encoding="utf-8")
    bad = project / "test_bad.py"
    bad.write_text(head + "def test_b():\n    assert 1 == 2\n", encoding="utf-8")
    pytester.runpytest(*PLUGIN, "--ykn-evidence").assert_outcomes(passed=1, failed=1)
    assert support() == "review_required"

    kept = bad.read_text(encoding="utf-8")
    bad.unlink()  # the failing test goes: its verdict on this code stays
    assert support() == "review_required"
    pytester.runpytest(*PLUGIN, "--ykn-evidence").assert_outcomes(passed=1)
    assert support() == "review_required"
    record = _records(project)["test_b"]
    for path, event in EvidenceLog(project).read().events:
        if event.evidence_id == record.evidence_id:
            (project / path).unlink()  # its event goes: the run artifact still says it failed
    assert support() == "review_required"

    bad.write_text(kept.replace("1 == 2", "1 == 1"), encoding="utf-8")  # the test is mended
    assert support() == "review_required"
    pytester.runpytest(*PLUGIN, "--ykn-evidence").assert_outcomes(passed=2)
    assert support() == "supported"


def test_the_directory_can_be_given(project: Path, pytester: pytest.Pytester) -> None:
    pytester.runpytest(*PLUGIN, "--ykn-evidence=out/ev", "-k", "test_pass")
    assert len(EvidenceLog(project, "out/ev").read().events) == 1
    assert not (project / ".science").exists()


def test_a_test_path_is_not_taken_for_the_evidence_directory(
    project: Path, pytester: pytest.Pytester
) -> None:
    # found writing the demo: "--ykn-evidence tests" wrote the records into tests/
    (project / "tests").mkdir()
    (project / "tests" / "test_more.py").write_text("def test_ok():\n    pass\n", "utf-8")
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence", "tests")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*would write records into tests, which holds Python code*"])
    assert not list((project / "tests").glob("*.json*"))


@pytest.mark.parametrize(
    "marker",
    [
        "ykn_claim()",
        "ykn_claim('not a claim id')",
        "ykn_claim('pkg.arith.double#exact', kind='vibes')",
        "ykn_claim('pkg.arith.double#exact', scope={'x': {'interval': [2, 1]}})",
        "ykn_claim('pkg.arith.double#exact', "
        "scope={'g': {'quantity': {'interval': [0, 1], 'unit': 'm s'}}})",
        "ykn_claim('pkg.arith.double#exact', oracle={'kind': 'intuition'})",
        "ykn_claim('pkg.arith.double#exact', colour='red')",
    ],
)
@pytest.mark.parametrize("record", [True, False])
def test_a_malformed_marker_is_a_test_error(
    project: Path, pytester: pytest.Pytester, marker: str, record: bool
) -> None:
    (project / "test_claims.py").write_text(
        f"import pytest\n\n@pytest.mark.{marker}\ndef test_it():\n    pass\n", encoding="utf-8"
    )
    result = pytester.runpytest(*PLUGIN, *(["--ykn-evidence"] if record else []))
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*MarkerError*ykn_claim*"])
    assert EvidenceLog(project).read().events == ()


@pytest.mark.parametrize(
    "marker",
    [
        "ykn_claim('pkg.arith.double#exact', scope={'x': {'interval': [1, 1000000000]}})",
        "ykn_claim('pkg.arith.double#exact', kind='benchmark', "
        "scope={'g': {'quantity': {'interval': [9, 10], 'unit': 'm/s^2'}}})",
        "ykn_claim('pkg.arith.double#exact', kind='independent_numerical_test', "
        "scope={'x': {'interval': [0, 9]}}, oracle={'kind': 'hand_derivation', "
        "'revision': 'notes', 'shared_dependencies': []})",  # refused since ADR-0033
    ],
)
def test_a_point_test_cannot_claim_a_range(
    project: Path, pytester: pytest.Pytester, marker: str
) -> None:
    """A test runs at points; a marker that states an interval is a test error, not a record."""
    (project / "test_claims.py").write_text(
        f"import pytest\n\n@pytest.mark.{marker}\ndef test_it():\n    assert True\n",
        encoding="utf-8",
    )
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*MarkerError*covers the values it ran, not a range*"])
    assert EvidenceLog(project).read().events == ()


def test_a_claim_on_an_unknown_method_is_not_recorded(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_claims.py").write_text(
        "import pytest\n\n@pytest.mark.ykn_claim('pkg.other.method#x')\ndef test_it():\n    pass\n",
        encoding="utf-8",
    )
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(passed=1)
    result.stdout.fnmatch_lines(["*not recorded: *pkg.other.method#x: method not in the catalog*"])
    assert EvidenceLog(project).read().events == ()


def test_several_claims_on_one_test(project: Path, pytester: pytest.Pytester) -> None:
    (project / "test_claims.py").write_text(
        "import pytest\n\n"
        "@pytest.mark.ykn_claim('pkg.arith.double#exact')\n"
        "@pytest.mark.ykn_claim('pkg.arith.double#exact', kind='benchmark')\n"
        "def test_it():\n    pass\n",
        encoding="utf-8",
    )
    pytester.runpytest(*PLUGIN, "--ykn-evidence")
    kinds = sorted(e.evidence.kind for _, e in EvidenceLog(project).read().events if e.evidence)
    assert kinds == ["benchmark", "code_test"]


def test_a_bad_configuration_is_a_usage_error(project: Path, pytester: pytest.Pytester) -> None:
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence", "--ykn-config", "missing.toml")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*ykn: configuration file not found*"])


def test_the_plugin_loads_with_dash_p_in_a_fresh_interpreter(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``-p ykn.evidence.pytest_plugin`` needs no installation, only ``src`` on the path."""
    src = Path(__file__).resolve().parents[2] / "src"
    monkeypatch.setenv("PYTHONPATH", str(src))
    result = pytester.runpytest_subprocess(*PLUGIN, "--ykn-evidence", "-k", "test_pass")
    result.assert_outcomes(passed=1)
    assert [e.evidence.outcome for _, e in EvidenceLog(project).read().events if e.evidence] == [
        "pass"
    ]


OBSERVED = """
import pytest
from ykn.evidence.pytest_plugin import observe

CLAIM = "pkg.arith.double#exact"

@pytest.mark.ykn_claim(CLAIM, scope={"x": {"points": [1, 2, 3]}, "dtype": {"set": ["f8"]}})
def test_runs_two_of_three():
    for x in (1, 2, 7):
        observe("x", x)
    observe("seed", 4)

@pytest.mark.ykn_claim(CLAIM, scope={"x": {"points": [1, 2]}})
def test_runs_none_declared():
    observe("x", 9)

@pytest.mark.ykn_claim(CLAIM, scope={"x": {"points": [1, 2]}})
def test_reports_nothing():
    pass
"""


def test_a_record_holds_only_the_declared_values_the_test_observed(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_claims.py").write_text(OBSERVED, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(passed=3)
    result.stdout.fnmatch_lines(["*scope narrowed to the observed values: *two_of_three*"])
    records = _records(project)
    # 3 was declared but not run: dropped; 7 was run but not declared: never added
    assert dict(records["test_runs_two_of_three"].scope) == {
        "x": {"points": (1, 2)},
        "dtype": {"set": ("f8",)},
    }
    # nothing declared was run: the record says nothing about x (unknown, not covered)
    assert dict(records["test_runs_none_declared"].scope) == {}
    assert dict(records["test_reports_nothing"].scope) == {"x": {"points": (1, 2)}}
    record = records["test_runs_two_of_three"]
    data = (project / str(record.artifact_uri)).read_bytes()
    assert mismatch(record, data) is None
    artifact = json.loads(data)
    assert artifact["declared_scope"]["x"] == {"points": [1, 2, 3]}
    assert artifact["scope_check"] == {
        "not_observed": {"x": [3]},
        "not_declared": {"x": [7]},
        "undeclared_dimensions": ["seed"],
    }


def test_observe_outside_a_recording_does_nothing_and_checks_its_input() -> None:
    from ykn.evidence.pytest_plugin import observe

    observe("x", 1)  # no recorder: a no-op
    with pytest.raises(ValueError, match="x is a text or a finite number, not list; give an array"):
        observe("x", [1, 2])
    with pytest.raises(ValueError, match="not nan"):
        observe("x", float("nan"))
    with pytest.raises(ValueError, match="nonempty"):
        observe("", 1)


JOINT = """
import pytest
from ykn.evidence.pytest_plugin import observe, observe_scenario

CLAIM = "pkg.arith.double#exact"
SCOPE = {"dimension": {"points": [3, 6]}, "sigma": {"points": [1, 3]}}
RAN = ((3, 1), (6, 3))

@pytest.mark.parametrize("dimension,sigma", RAN)
@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_parametrized(dimension, sigma):
    observe_scenario(dimension=dimension, sigma=sigma)

@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_loop_with_scenarios():
    for dimension, sigma in RAN:
        observe_scenario(dimension=dimension, sigma=sigma)

@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_loop_with_observe():
    for dimension, sigma in RAN:
        observe("dimension", dimension)
        observe("sigma", sigma)

@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_loop_over_every_combination():
    for dimension in (3, 6):
        for sigma in (1, 3):
            observe_scenario(dimension=dimension, sigma=sigma)
"""


def test_a_loop_records_the_scenarios_it_ran_not_their_combinations(
    project: Path, pytester: pytest.Pytester
) -> None:
    # external review, 14 Dec 2026: a loop over (3, 1) and (6, 3) covered four scenarios
    from ykn.evidence.coverage import claim_coverage

    (project / "test_claims.py").write_text(JOINT, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(passed=5)
    scopes: dict[str, list[dict[str, Any]]] = {}
    for _, event in EvidenceLog(project).read().events:
        if event.evidence is None:
            continue
        artifact = json.loads((project / str(event.evidence.artifact_uri)).read_text("utf-8"))
        name = artifact["nodeid"].rsplit("::", 1)[1].split("[")[0]
        scopes.setdefault(name, []).append(event.evidence.to_dict()["scope"])

    def covered(name: str) -> int:
        claim = {
            "claim_id": "pkg.arith.double#exact",
            "scope": {"dimension": {"points": [3, 6]}, "sigma": {"points": [1, 3]}},
            "evidence": [
                {
                    "evidence_id": f"E{i}",
                    "kind": "code_test",
                    "outcome": "pass",
                    "counted": True,
                    "applicability": "applicable",
                    "scope": scope,
                }
                for i, scope in enumerate(scopes[name])
            ],
        }
        return claim_coverage(claim)["counts"]["covered"]

    one = {"dimension": {"points": [3]}, "sigma": {"points": [1]}}
    two = {"dimension": {"points": [6]}, "sigma": {"points": [3]}}
    assert sorted(map(json.dumps, scopes["test_parametrized"])) == sorted(
        map(json.dumps, [one, two])
    )
    assert sorted(map(json.dumps, scopes["test_loop_with_scenarios"])) == sorted(
        map(json.dumps, [one, two])
    )  # one record per scenario
    assert covered("test_parametrized") == covered("test_loop_with_scenarios") == 2
    # observe alone cannot pair the values: both dimensions are dropped, nothing is covered
    assert scopes["test_loop_with_observe"] == [{}]
    assert covered("test_loop_with_observe") == 0
    # every combination ran: one record holds them all
    assert len(scopes["test_loop_over_every_combination"]) == 1
    assert covered("test_loop_over_every_combination") == 4
    result.stdout.fnmatch_lines(["*test_loop_with_scenarios*2 records, one per scenario*"])
