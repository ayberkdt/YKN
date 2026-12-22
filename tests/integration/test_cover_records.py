"""A claim over a range shown by points and slopes, end to end (ADR-0035).

The method approximates ``sin(x)`` by ``x - x^3/6``, with ``x`` in milliradian because a record
states whole numbers (ADR-0004). Its error grows like ``x^5/120`` and passes ``1e-3`` at about
660 mrad. It changes by at most ``x^4/24`` per radian (the remainder of the cosine series), so
``5.5e-6`` per mrad bounds the slope up to 600 mrad and ``4.2e-5`` up to 1000 mrad.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import assurance_profile, coverage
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
    inputs=[{"name": "x", "semantic": "angle", "shape": [], "unit": "mrad"}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": "1"}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.series.sine#accurate", "proposition": "within 1e-3",
         "requirement": {"kind": "certified_numeric_bound"}},
    ],
)
def sine(x):
    return x / 1000 - (x / 1000) ** 3 / 6
"""
TEST = """
import math
import pytest
from pkg.series import sine
from ykn.evidence.pytest_plugin import cover

@pytest.mark.ykn_claim(
    "pkg.series.sine#accurate", kind="certified_numeric_bound", scope={scope},
    oracle={{"kind": "certified_bound", "revision": "remainder of the series"}},
)
def test_whole_range():
    cover(lambda x: 1e-3 - abs(sine(x) - math.sin(x / 1000)), box={{"x": {box}}},
          statement="the error stays below 1e-3", slopes={{"x": {slope}}},
          slope_basis="x^4/24, the remainder", evaluation_error=1e-15, max_points={points})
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
        target: dict[str, Any],
        *,
        box: list[int],
        slope: float,
        scope: dict[str, Any] | None = None,
        points: int = 200,
        passes: bool = True,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        (root / "claims").mkdir(exist_ok=True)
        claim = {
            "schema_version": "1.0",
            "claim_id": CLAIM,
            "subject": {"kind": "method", "id": "pkg.series.sine"},
            "proposition": "within 1e-3",
            "scope": target,
            "requirement": {"kind": "certified_numeric_bound"},
        }
        (root / "claims" / "sine.json").write_text(json.dumps(claim), encoding="utf-8")
        body = TEST.format(scope=scope or target, box=box, slope=slope, points=points)
        (root / "test_series.py").write_text(body, encoding="utf-8")
        pytester.runpytest(*PLUGIN).assert_outcomes(passed=int(passes), failed=int(not passes))
        return _claim(root)

    return run


def _claim(root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
    (claim,) = report.claims
    return claim, {d.code: d.message for d in report.diagnostics}


def test_points_and_a_slope_support_a_claim_over_a_range(make: Any) -> None:
    claim, said = make({"x": {"interval": [0, 600]}}, box=[0, 600], slope=5.5e-6)
    assert (claim["support"], said) == ("supported", {})
    (row,) = claim["evidence"]
    assert (row["study"]["kind"], row["study"]["verdict"]) == ("cover", "verified")
    assert row["study"]["values"]["slope_basis"] == "x^4/24, the remainder"
    # the slopes are declared, so the rigor is claimed and not checked
    assert assurance_profile(claim)["formal_assurance"] == "claimed"
    (scenario,) = coverage([claim])["claims"][0]["scenarios"]
    assert scenario["status"] == "covered"


def test_what_the_slopes_rest_on_is_an_assumption_of_the_claim(
    make: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """The audit rechecks everything about the study but the slopes, so it names their basis."""
    target = {"x": {"interval": [0, 600]}}
    claim, _ = make(target, box=[0, 600], slope=5.5e-6)
    basis = "x^4/24, the remainder"
    assert claim["evidence"][0]["found_dependencies"] == [basis]
    assert claim["rests_on"]["single_points"] == [basis]
    assert claim["rests_on"]["unaccepted"] == []  # it is told, not held against the claim
    capsys.readouterr()
    asked = ["verification", "assumptions", "--without", "X^4/24,  the remainder", "--json"]
    main(asked)
    (answer,) = json.loads(capsys.readouterr().out)["answers"]
    assert (answer["claim_id"], answer["holds"]) == (CLAIM, False)
    config = Path("pyproject.toml")
    config.write_text(
        config.read_text("utf-8") + f"withdrawn-assumptions = ['{basis}']\n", encoding="utf-8"
    )
    claim, _ = _claim(Path.cwd())
    assert claim["support"] == "unsupported"
    assert claim["evidence"][0]["excluded_by"] == "withdrawn"


def test_a_doubt_ties_the_slopes_to_the_record_that_shows_them(
    make: Any, pytester: pytest.Pytester
) -> None:
    """The slope is the claim of another record; when that one goes, so does the range."""
    root = pytester.path
    make({"x": {"interval": [0, 600]}}, box=[0, 600], slope=5.5e-6)
    slope = {
        "schema_version": "1.0",
        "claim_id": "pkg.series.sine#slope",
        "subject": {"kind": "method", "id": "pkg.series.sine"},
        "proposition": "the error changes by at most 5.5e-6 per mrad up to 600 mrad",
        "scope": {"x": {"interval": [0, 600]}},
        "requirement": {"kind": "certified_numeric_bound"},
    }
    (root / "claims" / "slope.json").write_text(json.dumps(slope), encoding="utf-8")
    (root / "test_slope.py").write_text(
        "import pytest\n@pytest.mark.ykn_claim('pkg.series.sine#slope', "
        "kind='certified_numeric_bound', scope={'x': {'interval': [0, 600]}}, "
        "oracle={'kind': 'certified_bound', 'revision': 'x^4/24 grows with x'})\n"
        "def test_slope():\n    assert 0.6**4 / 24 / 1000 <= 5.5e-6\n",
        encoding="utf-8",
    )
    pytester.runpytest("test_slope.py", *PLUGIN).assert_outcomes(passed=1)

    def audited() -> dict[str, dict[str, Any]]:
        report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
        return {claim["claim_id"]: claim for claim in report.claims}

    record = audited()["pkg.series.sine#slope"]["evidence"][0]["evidence_id"]
    doubt = {
        "id": "D-slope",
        "about": CLAIM,
        "doubt": "the error may change faster than stated",
        "raised_by": "author",
        "status": "answered",
        "answer": "its slope is the claim pkg.series.sine#slope",
        "answered_by": "author",
        "evidence": [record],
    }
    document = {"schema": "ykn-doubts/1", "doubts": [doubt]}
    (root / "doubts.json").write_text(json.dumps(document), encoding="utf-8")
    with (root / "pyproject.toml").open("a", encoding="utf-8") as config:
        config.write('doubts = ["doubts.json"]\n')
    assert audited()[CLAIM]["support"] == "supported"
    assert main(["evidence", "revoke", record, "--reason", "the bound is wrong"]) == ExitCode.OK
    claim = audited()[CLAIM]
    assert claim["support"] == "review_required"
    assert claim["held"] == [
        f"doubt D-slope is open again, because {record} no longer counts: the error may change "
        "faster than stated"
    ]


def test_the_same_points_support_a_part_of_the_box_and_no_more(make: Any) -> None:
    inside, _ = make(
        {"x": {"interval": [100, 500]}},
        box=[0, 600],
        slope=5.5e-6,
        scope={"x": {"interval": [0, 600]}},
    )
    assert inside["support"] == "supported"
    wider, _ = make(
        {"x": {"interval": [0, 601]}},
        box=[0, 600],
        slope=5.5e-6,
        scope={"x": {"interval": [0, 600]}},
    )
    assert wider["support"] == "unsupported"


@pytest.mark.parametrize(
    ("dimension", "place"),
    [
        ({"interval": [0, 1000]}, lambda at: at["points"][0]),
        # the failing input is told in the unit of the claim, or it could not be compared
        (
            {"quantity": {"interval": [0, 1000], "unit": "mrad"}},
            lambda at: at["quantity"]["interval"][0],
        ),
    ],
)
def test_a_counterexample_refutes_the_claim_at_its_place(
    dimension: dict[str, Any], place: Any, make: Any
) -> None:
    claim, _ = make({"x": dimension}, box=[0, 1000], slope=4.2e-5, passes=False)
    assert claim["support"] == "contradicted"
    (row,) = claim["evidence"]
    assert row["refutes"] == "true"
    (scope,) = row["failed_at"]
    assert 650 < place(scope["x"]) <= 1000


def test_a_failure_outside_the_target_does_not_refute_it(make: Any) -> None:
    claim, _ = make(
        {"x": {"interval": [0, 500]}},
        box=[0, 1000],
        slope=4.2e-5,
        scope={"x": {"interval": [0, 1000]}},
        passes=False,
    )
    assert claim["support"] == "unsupported"
    (row,) = claim["evidence"]
    assert row["refutes"] == "false"


def test_too_few_points_are_no_failure_and_no_support(make: Any) -> None:
    claim, said = make({"x": {"interval": [0, 600]}}, box=[0, 600], slope=5.5e-6, points=2)
    assert claim["support"] == "unsupported"
    assert "lies in the neighbourhood of no point" in said["SE4014"]


@pytest.mark.parametrize("slope", [1e-9, 1.5e-6])
def test_slopes_that_the_points_refute_do_not_count(slope: float, make: Any) -> None:
    """The margin at the centre alone would reach the whole box with the smaller one."""
    claim, said = make({"x": {"interval": [0, 600]}}, box=[0, 600], slope=slope)
    assert claim["support"] == "unsupported"
    assert "further apart than the slopes" in said["SE4014"]


def test_the_marker_states_no_more_than_the_box(make: Any, pytester: pytest.Pytester) -> None:
    make(
        {"x": {"interval": [0, 600]}},
        box=[0, 500],
        slope=5.5e-6,
        passes=False,
    )
    pytester.runpytest(*PLUGIN).stdout.fnmatch_lines(
        ["*ValueError: cover study in a test tagged certified_numeric_bound: a cover study shows*"]
    )
