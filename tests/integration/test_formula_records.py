"""A claim for a whole range that the source shows, from the test to the audit (ADR-0052)."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.cli import main
from ykn.evidence import pytest_plugin
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import assurance_profile
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
KIND = 'kind="certified_numeric_bound"'
CODE = textwrap.dedent(
    """
    import math

    from pkg.constants import MU


    def period(a, mu=MU):
        return 2 * math.pi * math.sqrt(a**3 / mu)


    def gap(x, y):
        return (x * x - y * y) / (x + y)
    """
)
TEST = textwrap.dedent(
    """
    import pytest

    from pkg.orbit import gap, period
    from ykn.evidence.pytest_plugin import observe_scenario, prove_formula

    ORBITS = {{"a": [6500, 42000]}}


    @pytest.mark.ykn_claim({claim!r}{mark})
    def test_it():
        {body}
    """
)
SHOWN = (
    'prove_formula(period, "2*pi*sqrt(a^3/mu)", box=ORBITS, relative_error=1e-14, '
    'accept=["c_library"])'
)
EARTH = {"a": {"interval": [6500, 42000]}, "mu": {"points": ["398600.4418"]}}


class Project:
    """A package with two methods, and the claims and tests that a case gives it."""

    def __init__(self, pytester: pytest.Pytester) -> None:
        self.pytester = pytester
        self.root = pytester.path
        self.write("pyproject.toml", '[tool.ykn]\nroots = ["src"]\nsidecars = ["claims/*.json"]\n')
        self.write("src/pkg/__init__.py", "")
        self.write("src/pkg/constants.py", "MU = 398600.4418\n")
        self.write("src/pkg/orbit.py", CODE)

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def claim(self, function: str, scope: dict[str, Any]) -> str:
        claim_id = f"pkg.orbit.{function}#formula"
        claim = {
            "claim_id": claim_id,
            "proposition": "it computes the formula",
            "scope": scope,
            "requirement": {"kind": "certified_numeric_bound"},
        }
        method = {
            "schema_version": "1.3",
            "method_id": f"pkg.orbit.{function}",
            "implementations": [{"symbol": f"pkg.orbit.{function}"}],
            "citations": [],
            "required_claims": [claim],
        }
        self.write(f"claims/{function}.json", json.dumps(method))
        return claim_id

    def run(self, claim_id: str, body: str, mark: str = f", {KIND}") -> pytest.RunResult:
        self.write("test_it.py", TEST.format(claim=claim_id, body=body, mark=mark))
        return self.pytester.runpytest(*PLUGIN)

    def audit(self) -> tuple[dict[str, Any], dict[str, str]]:
        report = run_audit(load_config(cwd=self.root), policy="development", work_tree=CLEAN)
        (claim,) = report.claims
        found = {d.code: d.message for d in report.diagnostics}
        found.pop("SE3003", None)  # the other function of the module is not declared
        return claim, found


@pytest.fixture
def project(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Project:
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    made = Project(pytester)
    monkeypatch.syspath_prepend(str(made.root / "src"))
    return made


def test_a_claim_for_a_range_is_supported(project: Project) -> None:
    claim_id = project.claim("period", EARTH)
    project.run(claim_id, SHOWN).assert_outcomes(passed=1)
    claim, said = project.audit()
    assert (claim["support"], said) == ("supported", {})
    (row,) = claim["evidence"]
    assert (row["study"]["kind"], row["study"]["verdict"]) == ("formula", "verified")
    # the marker says neither a scope nor an oracle: both come from the study
    assert row["scope"] == EARTH
    assert row["oracle_kind"] == "certified_bound"
    # what was taken for granted is an assumption of the claim
    assert claim["rests_on"]["single_points"] == ["the accuracy of pow in the C library"]
    assert assurance_profile(claim)["formal_assurance"] == "claimed"


def test_a_proof_that_takes_nothing_for_granted(project: Project) -> None:
    scope = {"x": {"interval": [3, 4]}, "y": {"interval": [1, 2]}}
    claim_id = project.claim("gap", scope)
    body = 'prove_formula(gap, "x - y", box={"x": [3, 4], "y": [1, 2]}, relative_error=1e-14)'
    project.run(claim_id, body).assert_outcomes(passed=1)
    claim, _ = project.audit()
    assert (claim["support"], claim["rests_on"]["single_points"]) == ("supported", [])
    assert assurance_profile(claim)["formal_assurance"] == "met"


def test_the_audit_reads_the_source_and_not_the_record(project: Project) -> None:
    """The constant is in another file, which the revision of the method does not cover here."""
    claim_id = project.claim("period", EARTH)
    project.run(claim_id, SHOWN)
    project.write("src/pkg/constants.py", "MU = 398600.0\n")
    claim, said = project.audit()
    assert claim["support"] != "supported"
    assert "states more than that for mu" in said["SE4014"]
    project.write("src/pkg/constants.py", "MU = 398600.4418\n")
    assert project.audit()[0]["support"] == "supported"


def test_code_that_changes_afterwards(project: Project) -> None:
    claim_id = project.claim("period", EARTH)
    project.run(claim_id, SHOWN)
    project.write("src/pkg/orbit.py", CODE.replace("a**3", "a**2"))
    claim, said = project.audit()
    assert claim["support"] != "supported"
    (row,) = claim["evidence"]
    # The record was honest about the code that it saw. That code is gone, and nobody lied.
    assert (row["applicability"], row["study"]["verdict"]) == ("stale", "stale")
    assert row["study"]["reasons"] == [
        "it is about the source as it was then, and that has changed"
    ]
    assert "SE4014" not in said
    assert "SE4002" in said
    # and written in another way it is the same formula, once the test ran again
    project.write("src/pkg/orbit.py", CODE.replace("a**3 / mu", "a * a / mu * a"))
    project.run(claim_id, SHOWN).assert_outcomes(passed=1)
    assert project.audit()[0]["support"] == "supported"


def test_a_claim_about_vectors(project: Project) -> None:
    """A region of space, a function that takes an array and gives one, and no point is run."""
    project.write(
        "src/pkg/orbit.py",
        CODE + "\n\ndef pull(r, mu):\n    size = math.hypot(*r)\n"
        "    return [-mu * x / size**3 for x in r]\n",
    )
    ranges = {"r[0]": [6500, 42000], "r[1]": [-42000, 42000], "r[2]": [-42000, 42000]}
    scope = {name: {"interval": ends} for name, ends in ranges.items()}
    claim_id = project.claim("pull", {**scope, "mu": {"points": ["398600.4418"]}})
    body = (
        'prove_formula("pkg.orbit.pull", "a = -mu*r/norm(r)^3", '
        f'box={{**{ranges!r}, "mu": 398600.4418}}, shapes={{"r": 3}}, absolute_error=1e-16, '
        'accept=["c_library"])'
    )
    project.run(claim_id, body).assert_outcomes(passed=1)
    claim, said = project.audit()
    assert (claim["support"], said) == ("supported", {})
    result = project.run(claim_id, body.replace("a = -mu*r", "a = mu*r"))
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*it is not a = mu[*]r/norm(r)^3: at *for pull_0, the formula*"])
    claim, _ = project.audit()
    assert claim["support"] == "contradicted"


def test_a_wrong_formula_is_a_counterexample(project: Project) -> None:
    claim_id = project.claim("period", EARTH)
    result = project.run(claim_id, SHOWN.replace("a^3", "a^2"))
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["E*AssertionError: pkg.orbit.period: it is not 2*"])
    result.stdout.no_fnmatch_line("*encoded = encode(study)*")  # nothing from inside the helper
    claim, _ = project.audit()
    (row,) = claim["evidence"]
    assert (claim["support"], row["outcome"]) == ("contradicted", "fail")
    (point,) = row["failed_at"]
    assert set(point) == {"a", "mu"}
    assert "points" in point["a"]


def test_what_is_not_shown_is_not_refuted(project: Project) -> None:
    claim_id = project.claim("period", EARTH)
    result = project.run(claim_id, SHOWN.replace("1e-14", "1e-16"))
    result.assert_outcomes(failed=1)  # the test did not reach its aim
    result.stdout.fnmatch_lines(
        ["E*NotShown: pkg.orbit.period: the rounding of period is bounded*"]
    )
    claim, _ = project.audit()
    (row,) = claim["evidence"]
    assert (claim["support"], row["outcome"]) == ("unsupported", "inconclusive")


def test_an_assertion_after_it_still_counts_as_a_failure(project: Project) -> None:
    claim_id = project.claim("period", EARTH)
    body = "\n    ".join(
        [
            "from ykn.evidence.pytest_plugin import NotShown",
            "with pytest.raises(NotShown):",
            f"    {SHOWN.replace('1e-14', '1e-16')}",
            "assert period(1.0) == 0",
        ]
    )
    project.run(claim_id, body).assert_outcomes(failed=1)
    (row,) = project.audit()[0]["evidence"]
    assert row["outcome"] == "fail"


@pytest.mark.parametrize(
    ("function", "mark", "body", "why"),
    [
        (
            "gap",
            f", {KIND}",
            SHOWN,
            "is about pkg.orbit.period, and the claim is about pkg.orbit.gap",
        ),
        ("period", "", SHOWN, "formula study in a test tagged code_test"),
        (
            "period",
            f', {KIND}, scope={{"a": {{"interval": [1, 42000]}}}}',
            SHOWN,
            "the record states more than that for a",
        ),
        (
            "period",
            f', {KIND}, scope={{"a": {{"interval": [7000, 8000]}}}}',
            SHOWN,
            "it is shown for mu=398600.4418 only, and the record does not say so",
        ),
        ("period", f", {KIND}", f"{SHOWN}; {SHOWN}", "a test reports one verification study"),
    ],
)
def test_a_record_that_would_say_too_much(
    project: Project, function: str, mark: str, body: str, why: str
) -> None:
    claim_id = project.claim(function, EARTH)
    result = project.run(claim_id, body, mark)
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines([f"E*ValueError: *{why.replace('[', '?')}*"])


# --- as a person does it -------------------------------------------------------------------------


def test_from_the_command_line(
    project: Project, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project.root)
    project.write("tests/__init__.py", "")
    formula = ("--says", "T = 2*pi*sqrt(a^3/mu)", "--for", "a=6500..42164")
    assert main(["start", "period", *formula, "--within", "1e-14"]) == 0
    said = capfd.readouterr().out
    test = "tests/test_period_claim.py"
    assert f"wrote {test}   its test, which reads the source for the whole range" in said
    assert f"  1. say in {test} which paper or book the formula is from\n  2. ykn test\n" in said
    claim = json.loads((project.root / "claims/pkg.orbit.period.json").read_text("utf-8"))
    (stated,) = claim["required_claims"]
    assert stated["requirement"] == {"kind": "certified_numeric_bound"}
    assert stated["scope"] == {
        "a": {"interval": [6500, 42164]},
        "mu": {"points": ["398600.4418"]},
    }
    text = (project.root / test).read_text(encoding="utf-8")
    assert "..." not in text
    assert "# left at the default: mu = 398600.4418" in text
    assert "# - c_library: pow is as accurate as it was measured to be" in text


@pytest.mark.parametrize(
    ("formula", "ranges", "why"),
    [
        ("T = 2*pi*sqrt(a^2/mu)", ["a=1..2"], "it is not T = 2*pi*sqrt(a^2/mu): at a = "),
        ("T = 2*pi*sqrt(a^3/mu)", ["a=0..2"], "the result can be 0"),
        ("T = 2*pi*sqrt(a^3/mu)", ["a=1..2", "mu=1,2"], "so mu needs a range or one number"),
        ("the period", ["a=1..2"], "for that the claim has to be a formula"),
    ],
)
def test_nothing_is_written_when_it_cannot_be_shown(
    project: Project,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    formula: str,
    ranges: list[str],
    why: str,
) -> None:
    monkeypatch.chdir(project.root)
    before = sorted(project.root.rglob("*"))
    asked = [part for one in ranges for part in ("--for", one)]
    assert main(["start", "period", "--says", formula, *asked]) == 2
    assert why in " ".join(capfd.readouterr().err.split())
    assert sorted(project.root.rglob("*")) == before


def test_the_file_that_comes_out_runs(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(project.root)
    formula = ("--says", "g = x - y", "--for", "x=3..4", "--for", "y=1..2")
    assert main(["start", "gap", *formula, "--within", "1e-15"]) == 0
    project.pytester.runpytest("tests", *PLUGIN).assert_outcomes(passed=1)
    claim, said = project.audit()
    assert (claim["support"], said) == ("supported", {})
    assert Path("tests/test_gap_claim.py").read_text(encoding="utf-8").count("accept") == 0


# --- one session inside of another ---------------------------------------------------------------


def test_a_session_leaves_nothing_behind(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    """The next session, or the one around it, reads its own project (CI, 26 December 2026)."""
    monkeypatch.setattr(pytest_plugin, "_PROJECT", [])
    claim_id = project.claim("period", EARTH)
    around = list(pytest_plugin._RUNNING), len(pytest_plugin._READ)
    project.run(claim_id, SHOWN).assert_outcomes(passed=1)
    assert (list(pytest_plugin._RUNNING), len(pytest_plugin._READ)) == around
    assert pytest_plugin._PROJECT == []


def test_outside_of_a_session_the_source_is_read_each_time(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("_PROJECT", "_READ"):
        monkeypatch.setattr(pytest_plugin, name, [])
    asked = {"box": {"x": (1, 2), "y": (1, 2)}, "relative_error": 1e-15}
    project.write("src/pkg/orbit.py", "def both(x, y):\n    return x * y\n")
    monkeypatch.chdir(project.root)
    pytest_plugin.prove_formula("pkg.orbit.both", "x*y", **asked)
    project.write("src/pkg/orbit.py", "def both(x, y):\n    return x + y\n")
    with pytest.raises(AssertionError, match=r"it is not x\*y"):
        pytest_plugin.prove_formula("pkg.orbit.both", "x*y", **asked)


def test_a_recorded_session_inside_of_a_recorded_test(project: Project) -> None:
    """What the outer test observes after the inner session still belongs to the outer test."""
    inner = project.root / "inner"
    project.write("inner/pyproject.toml", '[tool.ykn]\nroots = ["."]\n')
    project.write("inner/test_inner.py", "def test_inner():\n    pass\n")
    claim_id = project.claim("period", EARTH)
    body = (
        f"assert pytest.main(['-q', {str(inner)!r}, '--rootdir', {str(inner)!r}, "
        f"'--ykn-evidence', '-p', 'no:cacheprovider']) == 0\n    {SHOWN}"
    )
    project.run(claim_id, body).assert_outcomes(passed=2)
    claim, said = project.audit()
    assert (claim["support"], said) == ("supported", {})
