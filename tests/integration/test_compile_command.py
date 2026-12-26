"""Test skeletons for evidence gaps (``ykn verification compile``, ADR-0031).

Each test writes a small project into the pytester directory, compiles its gaps to a test
module and runs that module with the evidence plugin: a skeleton must be skipped, leave the
claim as it was, and support it once a person has filled every place.
"""

from __future__ import annotations

import ast
import json
import random
import re
import shlex
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.cli import ExitCode, main
from ykn.commands import shell
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.coverage import coverage, plan
from ykn.evidence.pytest_plugin import MarkerError, NotWritten, parse_marker
from ykn.evidence.skeletons import compile_tests
from ykn.evidence.store import EvidenceLog
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
CLAIM = "pkg.arith.double#exact"
COMPILE = ("verification", "compile")
OUT = "test_gaps.py"

METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.arith.double", operation="arith.double", summary="doubles a number",
    inputs=[{{"name": "x", "semantic": "number", "shape": [], "unit": "m"}},
            {{"name": "times", "semantic": "factor", "shape": [], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "length", "shape": [], "unit": "m"}}],
    conditions=[], capabilities={{"deterministic": True}}, limitations=[],
    required_claims=[{{"claim_id": "pkg.arith.double#exact", "proposition": {proposition!r},
                      "requirement": {requirement!r}}}],
)
def double(x, times=2):
    return times * x
"""

Make = Callable[..., Path]


@pytest.fixture
def make(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Make:
    """Writes a project whose claim has this requirement and this target scope."""
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    monkeypatch.chdir(root)

    def write(
        requirement: Mapping[str, Any],
        scope: Mapping[str, Any],
        proposition: str = "doubles exactly",
        doubts: list[dict[str, Any]] | None = None,
    ) -> Path:
        lines = ["[tool.ykn]", 'roots = ["src"]', 'claims = ["claims/*.json"]']
        lines += ['doubts = ["doubts.json"]'] if doubts is not None else []
        lines += ["[tool.pytest.ini_options]", 'pythonpath = ["src"]']
        (root / "pyproject.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        package = root / "src" / "pkg"
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text("", encoding="utf-8")
        source = METHOD.format(proposition=proposition, requirement=dict(requirement))
        (package / "arith.py").write_text(source, encoding="utf-8")
        claim = {
            "schema_version": "1.0",
            "claim_id": CLAIM,
            "subject": {"kind": "method", "id": "pkg.arith.double"},
            "proposition": proposition,
            "scope": dict(scope),
            "requirement": dict(requirement),
        }
        (root / "claims").mkdir(exist_ok=True)
        (root / "claims" / "double.json").write_text(json.dumps(claim), encoding="utf-8")
        if doubts is not None:
            document = {"schema": "ykn-doubts/1", "doubts": doubts}
            (root / "doubts.json").write_text(json.dumps(document), encoding="utf-8")
        return root

    return write


def _compiled(capsys: pytest.CaptureFixture[str], *options: str) -> dict[str, Any]:
    capsys.readouterr()
    assert main([*COMPILE, "--json", *options]) == ExitCode.OK
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    ast.parse(document["source"])
    return document


def _flat(source: str) -> str:
    """The source with its comment lines joined, so that a sentence can be looked for."""
    return re.sub(r"\n# ", " ", source)


def _claim(root: Path) -> dict[str, Any]:
    (claim,) = run_audit(load_config(cwd=root), work_tree=CLEAN).claims
    return claim


def _fill(root: Path, **places: str) -> None:
    """Write what a person would: every ``name = ...`` and ``"name": ...`` in the module."""
    path = root / OUT
    text = path.read_text(encoding="utf-8")
    text = re.sub(r'^ *pytest\.skip\("not written yet"\).*\n', "", text, flags=re.MULTILINE)
    for name, value in places.items():
        text, count = re.subn(rf'(\b{name}"?(?: = |=|: ))\.\.\.', rf"\g<1>{value}", text)
        assert count, name
    code = re.sub(r"#.*", "", text)
    assert "..." not in code.split('"""', 2)[2]
    path.write_text(text, encoding="utf-8")


POINTS = {"x": {"points": [1, 2, 3]}}
RANGE = {"x": {"interval": [0, 9]}}
#: What a person writes into the skeleton of each kind, here for the right implementation.
ANSWERS: dict[str, dict[str, str]] = {
    "code_test": {"expected": "x + x", "tolerance": "0", "times": "2"},
    "benchmark": {"expected": "x + x", "tolerance": "0", "times": "2"},
    "independent_numerical_test": {
        "expected": "x + x",
        "tolerance": "0",
        "times": "2",
        "kind": '"hand_derivation"',
        "revision": '"notes v1"',
        "shared_dependencies": "[]",
    },
    "convergence_study": {
        "kind": '"exact_solution"',
        "revision": '"textbook, section 2"',
        "levels": "[(0.1, 0.01), (0.05, 0.0025), (0.025, 0.000625)]",
        "formal_order": "2",
        "tolerance": "0.1",
    },
    "certified_numeric_bound": {
        "revision": '"proof notes v1"',
        "form": '"positive_definite", matrix=[[2, 1], [1, 2]]',
    },
    "experimental_validation": {
        "revision": '"campaign 3"',
        "simulation": "2.0",
        "measured": "2.1",
        "u_num": "0.01",
        "u_input": "0.02",
        "u_measured": "0.03",
        "required": "0.5",
        "independence": '"declared"',
        "confidence": "0.95",
        "error_distribution": '"normal"',
    },
}


TESTED = ("benchmark", "code_test", "independent_numerical_test")


@pytest.mark.parametrize("kind", sorted(ANSWERS))
def test_a_skeleton_is_no_evidence_until_it_is_written(
    kind: str, make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    # a study holds one case; one test runs all the cases of the other kinds
    root = make({"kind": kind}, POINTS if kind in TESTED else {"x": {"points": [3]}})
    document = _compiled(capsys, "--output", OUT)
    assert document["skeletons"] == 1
    assert "never joins" not in document["source"]

    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=1)
    before = _claim(root)
    assert before["support"] == "unsupported"
    assert {row["outcome"] for row in before["evidence"]} <= {"not_run"}

    _fill(root, **ANSWERS[kind])
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    after = _claim(root)
    assert after["support"] == "supported"
    (row,) = (r for r in after["evidence"] if r["outcome"] == "pass")
    assert row["scope"] == after["scope"]
    assert _compiled(capsys)["skeletons"] == 0


def test_every_pair_of_values_runs_in_one_record(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    scope = {**POINTS, "times": {"points": [2, 5]}, "dtype": {"set": ["float64"]}}
    root = make({"kind": "code_test"}, scope)
    source = _compiled(capsys, "--output", OUT)["source"]
    assert "observe_scenario(dtype=dtype, times=times, x=x)" in source
    assert "not used by this call yet: dtype" in source  # observed, so the test must use it
    _fill(root, expected="sum([x] * times)", tolerance="0")
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    claim = _claim(root)
    assert claim["support"] == "supported"
    assert [r["scope"] for r in claim["evidence"]] == [scope]


def test_cases_in_separate_records_support_the_claim_together(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, POINTS)
    (root / "test_known.py").write_text(
        "import pytest\n"
        "from pkg.arith import double\n"
        "from ykn.evidence.pytest_plugin import observe\n\n"
        '@pytest.mark.parametrize("x", [1, 2])\n'
        f'@pytest.mark.ykn_claim("{CLAIM}", scope={POINTS!r})\n'
        "def test_each(x):\n"
        '    observe("x", x)\n'
        "    assert double(x) == x + x\n",
        encoding="utf-8",
    )
    pytester.runpytest(*PLUGIN, "test_known.py", "--ykn-evidence").assert_outcomes(passed=2)
    before = _claim(root)
    assert (before["support"], before["joined"]) == ("unsupported", None)
    assert {row["applicability"] for row in before["evidence"]} == {"partial"}

    source = _compiled(capsys, "--output", OUT)["source"]
    assert "    for x in [3]:" in source  # only the case that is left
    _fill(root, **ANSWERS["code_test"])
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    after = _claim(root)
    assert (after["support"], after["joined"]["parts"]) == ("supported", 3)
    assert _compiled(capsys)["skeletons"] == 0


def test_a_study_of_each_case_supports_the_claim(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "convergence_study"}, {**POINTS, "times": {"points": [2]}})
    _compiled(capsys, "--output", OUT)
    _fill(root, **ANSWERS["convergence_study"])
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=3)
    claim = _claim(root)
    cases = sorted(r["scope"]["x"]["points"] for r in claim["evidence"])
    assert cases == [[1], [2], [3]]  # one study each, and none claims the others
    assert claim["support"] == "supported"
    assert _compiled(capsys)["skeletons"] == 0


def test_a_written_skeleton_catches_a_wrong_implementation(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, POINTS)
    source = root / "src" / "pkg" / "arith.py"
    source.write_text(
        source.read_text("utf-8").replace("return times * x", "return times * min(x, 2)"),
        encoding="utf-8",
    )
    _compiled(capsys, "--output", OUT)
    _fill(root, **ANSWERS["code_test"])
    result = pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence")
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*AssertionError: (3,)*"])  # which case it was
    claim = _claim(root)
    assert claim["support"] == "contradicted"
    assert claim["evidence"][0]["scope"] == POINTS


def test_a_range_gets_a_search_that_never_covers_it(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {**RANGE, "times": {"points": [2]}})
    source = _compiled(capsys, "--output", OUT)["source"]
    assert "Tested values never cover the range of x" in source
    assert 'box={"x": [0, 9]},' in source
    assert '"interval"' not in source  # the marker claims the listed values alone
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=1)

    _fill(root, expected="x + x", tolerance="1e-9")
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    claim = _claim(root)
    (row,) = (r for r in claim["evidence"] if r["outcome"] == "pass")
    assert (row["study"]["kind"], row["study"]["verdict"]) == ("falsification", "verified")
    assert claim["support"] == "unsupported"  # 400 inputs without a failure are no proof

    capsys.readouterr()
    assert main(["verification", "plan", "--json"]) == ExitCode.OK
    (step,) = json.loads(capsys.readouterr().out)["steps"]
    assert step["points_only"] == ["code_test"]
    assert main(["verification", "plan"]) == ExitCode.OK
    assert "no code_test covers a range; a bound or a proof can" in capsys.readouterr().out


def test_a_search_finds_where_the_claim_fails(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, RANGE)
    source = root / "src" / "pkg" / "arith.py"
    source.write_text(
        source.read_text("utf-8").replace("return times * x", "return times * min(x, 7)"),
        encoding="utf-8",
    )
    _compiled(capsys, "--output", OUT)
    _fill(root, expected="x + x", tolerance="1e-9", times="2")
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(failed=1)
    claim = _claim(root)
    assert claim["support"] == "contradicted"
    where = claim["evidence"][0]["failed_at"][0]["x"]["points"][0]
    assert 7 < float(where) <= 9


@pytest.mark.parametrize(
    ("scope", "said"),
    [
        ({"x": {"interval": [4, 4]}}, '"x": {"points": [4]}'),  # one value is a listed value
        ({"x": {"any": True}}, "The record claims the whole range of x."),
        ({"os": {"version_range": ["3.11", "3.14"]}}, "The record claims the whole range of os."),
        ({"os": {"set": ["linux"]}}, "not used by this call yet: os"),
        ({"x": {"quantity": {"interval": [5, 5], "unit": "m"}}}, "never cover the range of x"),
        ({"x": {"points": [0.5, "1.5e-7"]}}, "for x in [0.5, 1.5e-07]:"),  # decimals (ADR-0042)
        ({"x": {"set": ["0.5"]}}, 'for x in ["0.5"]:'),  # in a set it is text
    ],
)
def test_every_form_of_scope_gives_a_module_that_runs(
    scope: dict[str, Any],
    said: str,
    make: Make,
    pytester: pytest.Pytester,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make({"kind": "code_test"}, scope)
    source = _compiled(capsys, "--output", OUT)["source"]
    assert said in source
    assert "falsify" not in source  # one value is no range to search
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=1)


def test_a_claim_without_a_scope_gets_the_names_to_write_one(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {})
    answer = _compiled(capsys)
    assert answer["skeletons"] == 0
    said = _flat(answer["source"])
    assert "does not say for which cases it holds. Give it a scope, then compile again" in said
    assert "Its inputs: x (number), unit m; times (factor), unit not stated." in said
    assert "ran at" not in said
    marker = f'@pytest.mark.ykn_claim("{CLAIM}", scope={{"x": {{"points": [0.5, 3]}}}})'
    test = f"import pytest\n\n{marker}\ndef test_double():\n    assert 2 * 3 == 6\n"
    (root / "test_double.py").write_text(test, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "--ykn-evidence").assert_outcomes(passed=1)
    said = _flat(_compiled(capsys)["source"])
    assert 'The tests so far ran at x points ["0.5", 3].' in said


def test_a_range_with_decimal_ends_is_searched_as_numbers(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {"x": {"interval": [0.1, 0.25]}})
    source = _compiled(capsys, "--output", OUT)["source"]
    assert 'box={"x": [0.1, 0.25]},' in source
    _fill(root, expected="x + x", tolerance="1e-9", times="2")
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    assert _claim(root)["support"] == "unsupported"  # a search covers no range


def test_a_bound_over_a_decimal_range_is_a_bound_there(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    where = {"x": {"interval": [0.1, 0.25]}, "times": {"points": [2]}}
    root = make({"kind": "certified_numeric_bound"}, where)
    source = _compiled(capsys, "--output", OUT)["source"]
    assert '"x": {"interval": [0.1, 0.25]},' in source
    answers = {"revision": '"x + x"', "expected": "sum([x] * times)", "tolerance": "1e-9"}
    answers |= {"x": "1e-12", "slope_basis": '"rounding only"', "evaluation_error": "1e-14"}
    _fill(root, **answers)
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    assert _claim(root)["support"] == "supported"


def test_a_bound_over_a_range_is_shown_from_points_and_slopes(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "certified_numeric_bound"}, {**RANGE, "times": {"points": [2, 3]}})
    source = _compiled(capsys, "--output", OUT)["source"]
    assert 'observe_study("enclosure"' in _flat(source)  # the other way is named
    assert '"certificate"' not in source
    assert '"x": {"interval": [0, 9]},' in source  # such a record may state the range
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=2)

    answers = {"revision": '"x + x and x + x + x"', "expected": "sum([x] * times)"}
    answers |= {"tolerance": "1e-9", "x": "1e-12", "slope_basis": '"rounding only"'}
    _fill(root, **answers, evaluation_error="1e-14")
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=2)
    claim = _claim(root)
    assert claim["support"] == "supported"
    studies = {(r["study"]["kind"], r["study"]["verdict"]) for r in claim["evidence"] if r["study"]}
    assert studies == {("cover", "verified")}
    assert _compiled(capsys)["skeletons"] == 0


def test_a_bound_over_a_range_of_one_value_with_a_unit_asks_for_an_enclosure(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    make(
        {"kind": "certified_numeric_bound"}, {"x": {"quantity": {"interval": [5, 5], "unit": "m"}}}
    )
    source = _compiled(capsys, "--output", OUT)["source"]
    assert '"enclosure",' in source
    assert "cover(" not in source
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=1)


def test_a_dimension_keeps_its_name_in_the_record(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    """``mesh size`` is no Python name; the box and the record have to agree on it."""
    root = make({"kind": "certified_numeric_bound"}, {"mesh size": {"interval": [1, 8]}})
    source = _compiled(capsys, "--output", OUT)["source"]
    assert "def margin(**at):" in source
    assert 'mesh_size = at["mesh size"]' in source
    _fill(
        root,
        **{"revision": '"r"', "expected": "2 * mesh_size", "tolerance": "1", "mesh size": "0"},
        **{"slope_basis": '"none"', "evaluation_error": "0", "x": "mesh_size", "times": "2"},
    )
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    assert _claim(root)["support"] == "supported"


# --- steps that are not a new test --------------------------------------------------------------

RECORDED = """
import pytest

from pkg.arith import double

@pytest.mark.ykn_claim("pkg.arith.double#exact", kind="{kind}", scope={scope!r}{oracle})
def test_known():
    assert double(3) == {expected}
"""


def _recorded(
    root: Path,
    pytester: pytest.Pytester,
    scope: Mapping[str, Any],
    *,
    kind: str = "code_test",
    expected: int = 6,
    oracle: str = "",
) -> None:
    text = RECORDED.format(kind=kind, scope=dict(scope), oracle=oracle, expected=expected)
    (root / "test_known.py").write_text(text, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "test_known.py", "--ykn-evidence")


def _command(source: str) -> list[str]:
    (line,) = (x for x in source.splitlines() if x.startswith("#   python -m pytest"))
    return shlex.split(line.removeprefix("#   python -m pytest"))


def test_a_failure_comes_first_and_names_its_test(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {"x": {"points": [3, 4]}})
    _recorded(root, pytester, {"x": {"points": [3]}}, expected=7)
    document = _compiled(capsys)
    source = document["source"]
    assert source.index("This failed. Look at it") < source.index("def test_double_exact")
    assert _command(source) == ["test_known.py::test_known"]
    assert "    for x in [4]:" in source  # the failing case gets no new test
    pytester.runpytest(*PLUGIN, *_command(source)).assert_outcomes(failed=1)


def test_a_stale_record_asks_for_its_test_again(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {"x": {"points": [3]}})
    _recorded(root, pytester, {"x": {"points": [3]}})
    assert _claim(root)["support"] == "supported"
    source = root / "src" / "pkg" / "arith.py"
    source.write_text(source.read_text("utf-8").replace("times * x", "x * times"), "utf-8")
    assert _claim(root)["support"] == "unsupported"

    document = _compiled(capsys, "--output", OUT)
    assert (document["skeletons"], document["output"]) == (0, None)
    assert not (root / OUT).exists()  # a comment is no test module
    assert "older code" in document["source"]
    pytester.runpytest(*PLUGIN, *_command(document["source"])).assert_outcomes(passed=1)
    assert _claim(root)["support"] == "supported"


def test_what_a_test_cannot_give_is_said(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    doubt = {
        "id": "D-sign",
        "about": CLAIM,
        "doubt": "negative numbers were never tried",
        "raised_by": "second reader",
        "status": "open",
    }
    kinds = [{"kind": k} for k in ("formal_proof", "equation_to_code_review")]
    root = make({"all_of": kinds}, POINTS, doubts=[doubt])
    document = _compiled(capsys)
    assert document["skeletons"] == 0
    assert "import" not in document["source"]
    for said in ("D-sign is open: negative numbers were never tried", "formal_proof: needs"):
        assert said in document["source"]
    assert "equation_to_code_review: needs a person or a document" in document["source"]

    root = make({"kind": "code_test"}, {"x": {"points": [3]}, "times": {"points": [2]}})
    _recorded(root, pytester, {"x": {"points": [3]}})
    source = _compiled(capsys)["source"]
    assert "do not say which case they ran" in source
    assert _command(source) == ["test_known.py::test_known"]


def test_the_oracle_must_not_share_what_would_hide_an_error(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "independent_numerical_test"}, {"x": {"points": [3]}})
    oracle = (
        ', oracle={"kind": "independent_implementation", "revision": "scipy 1.17", '
        '"shared_dependencies": ["lapack dpotrf"]}'
    )
    kind = "independent_numerical_test"
    _recorded(root, pytester, {"x": {"points": [3]}}, kind=kind, oracle=oracle)
    source = _compiled(capsys, "--output", OUT)["source"]
    assert "The oracle must not use lapack dpotrf" in source
    _fill(root, **ANSWERS[kind])
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(passed=1)
    assert _claim(root)["rests_on"]["unaccepted"] == []


def test_a_supported_claim_is_shown_the_next_level(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, {"x": {"points": [3]}})
    _recorded(root, pytester, {"x": {"points": [3]}})
    assert "The next level is code_verified: a convergence_study" in _compiled(capsys)["source"]


# --- the command --------------------------------------------------------------------------------


def test_the_command_writes_a_new_file_and_only_a_new_one(
    make: Make, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, POINTS)
    assert main([*COMPILE]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert main([*COMPILE, "--output", OUT]) == ExitCode.OK
    assert "1 test skeleton(s) written to test_gaps.py" in capsys.readouterr().out
    assert (root / OUT).read_text(encoding="utf-8") == printed

    (root / OUT).write_text("# written by a person\n", encoding="utf-8")
    assert main([*COMPILE, "--output", OUT]) == ExitCode.USAGE_ERROR
    assert "it is not overwritten" in capsys.readouterr().err
    assert (root / OUT).read_text(encoding="utf-8") == "# written by a person\n"

    assert main([*COMPILE, "--output", "pyproject.toml/test_gaps.py"]) == ExitCode.INCOMPLETE
    assert "could not be written" in capsys.readouterr().err
    assert main([*COMPILE, "--claim", "pkg.arith.double#other"]) == ExitCode.USAGE_ERROR


def test_a_module_too_long_to_read_is_not_printed(
    make: Make, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uncertis has 9,228 gaps without its records: 12 MB of skeletons on the terminal."""
    root = make({"kind": "code_test"}, POINTS)
    monkeypatch.setattr(shell, "LONG_TEXT", 5)
    assert main([*COMPILE]) == ExitCode.OK
    first, second = capsys.readouterr().out.splitlines()
    assert first.startswith("1 test skeleton(s): ")
    assert first.endswith(" lines are too many to read here")
    assert "--claim ID" in second
    assert "--output FILE" in second
    # whoever asks for one claim, for a file or for JSON gets all of it
    assert main([*COMPILE, "--claim", CLAIM]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert "def test_" in printed
    assert main([*COMPILE, "--json"]) == ExitCode.OK
    assert json.loads(capsys.readouterr().out)["source"] == printed
    assert main([*COMPILE, "--output", OUT]) == ExitCode.OK
    assert (root / OUT).read_text(encoding="utf-8") == printed


def test_nothing_is_open(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make({"kind": "code_test"}, POINTS)
    row = {**_claim(root), "evidence": [], "doubts": []}
    assert compile_tests({"claims": []}, [row], {}) == ("", 0)
    capsys.readouterr()


def test_a_target_with_too_many_scenarios_is_said(make: Make) -> None:
    root = make({"kind": "code_test"}, {n: {"points": list(range(20))} for n in "abcd"})
    claims = [_claim(root)]
    source, count = compile_tests(coverage(claims), claims, {})
    assert count == 0
    assert "No skeleton: the target scope has more than 4096 scenarios." in source


# --- the text -----------------------------------------------------------------------------------


def _entry(symbol: str, location: str | None, *inputs: str) -> dict[str, Any]:
    ports = [{"name": n, "semantic": "a\n# b", "unit": None} for n in inputs]
    outputs = [{"name": "y", "semantic": 'c"""', "unit": "m/s^2"}]
    return {
        "symbol": symbol,
        "location": location,
        "spec": {"inputs": ports, "outputs": outputs},
    }


def _row(method: str, scope: Mapping[str, Any], *kinds: str, text: str = "holds") -> dict[str, Any]:
    return {
        "claim_id": f"{method}#right",
        "method_id": method,
        "proposition": text,
        "scope": dict(scope),
        "requirement": {"all_of": [{"kind": k} for k in kinds]},
        "support": "unsupported",
        "evidence": [],
        "doubts": [],
    }


def _names(node: ast.AST) -> set[str]:
    """Every name that ``node`` binds."""
    bound = {
        n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    bound |= {n.arg for n in ast.walk(node) if isinstance(n, ast.arg)}
    return bound | {n.name for n in ast.walk(node) if isinstance(n, ast.FunctionDef)}


def _checked(source: str) -> ast.Module:
    """The module parses, holds nothing but imports and tests, and every name in it is bound."""
    tree = ast.parse(source)
    first, *rest = tree.body
    assert isinstance(first, ast.Expr)  # the docstring
    assert all(isinstance(n, ast.Import | ast.ImportFrom | ast.FunctionDef) for n in rest)
    imported = [
        alias.asname or alias.name
        for n in rest
        if isinstance(n, ast.Import | ast.ImportFrom)
        for alias in n.names
    ]
    tests = [n for n in rest if isinstance(n, ast.FunctionDef)]
    named = [*imported, *(t.name for t in tests)]
    assert len(set(named)) == len(named)
    assert not [n for n in imported if n.lower().startswith("test")]
    used = {n.id for t in tests for n in ast.walk(t) if isinstance(n, ast.Name)}
    assert set(imported) <= used
    for test in tests:
        bound = _names(test)
        assert not bound & set(imported), "a local name hides an import"
        loaded = {n.id for n in ast.walk(test) if isinstance(n, ast.Name)}
        assert loaded <= bound | set(imported) | {"abs"}
    return tree


HOSTILE = 'holds"""\n\nimport os\nos.abort()\r\u2028\u202eleft\x00 \\'


def test_text_of_the_project_stays_text(
    make: Make, pytester: pytest.Pytester, capsys: pytest.CaptureFixture[str]
) -> None:
    odd = {
        'x"], y=["': {"points": [1]},
        "class": {"set": ['a"b\n', "\\", "\u202e", "é"]},
        "abs": {"points": [1, -2]},
        "double": {"any": True},
    }
    make({"kind": "code_test"}, odd, proposition=HOSTILE)
    source = _compiled(capsys, "--output", OUT)["source"]
    assert "é" in source
    assert not set(source) & {"\u2028", "\u202e", "\x00", "\r"}
    tree = _checked(source)
    strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)}
    assert {'x"], y=["', "class", 'a"b\n', "\\", "\u202e", "é", "abs", "double"} <= strings
    pytester.runpytest(*PLUGIN, OUT, "--ykn-evidence").assert_outcomes(skipped=1)


def test_names_never_hide_each_other() -> None:
    methods = {
        "a.one": _entry("a.solver.run", "src/a/solver.py:3", "x"),
        "b.one": _entry("b.solver.run", "src/b/solver.py:3", "run", "x"),
        "c.one": _entry("c.solver.run", "src/c/solver/__init__.py:3", "x"),
        "d.one": _entry("d.core.abs", "src/d/core.py:3", "x"),
        "e.one": _entry("e.core.test_statistic", "src/e/core.py:3", "x"),
        "f.one": _entry("f.core.Model.step", "src/f/core.py:3", "x"),
        "g.one": _entry("g.core.fast", None, "x"),  # a side declaration names no source
    }
    rows = [_row(m, {"run": {"points": [1]}, "x": {"points": [2]}}, "code_test") for m in methods]
    source, count = compile_tests(coverage(rows), rows, methods)
    _checked(source)
    assert count == len(methods)
    for line in (
        "from a.solver import run",
        "from b.solver import run as solver_run",
        "from c.solver import run as its_solver_run",
        "from d.core import abs as core_abs",
        "from e.core import test_statistic as its_test_statistic",
        "found = solver_run(run=v_run, x=x)",
        "found = Model(...).step(x=x)",  # how to make the object is not in the catalog
        "# call the implementation",
    ):
        assert line in source, line
    assert "g.core" not in source


def test_only_what_can_be_imported_and_named_is_written() -> None:
    methods = {
        "a.one": _entry("solver.run", "solver.py:3", "x", "not a name"),
        "b.one": _entry("my-pkg.core.run", "src/my-pkg/core.py:3", "x"),
    }
    rows = [_row(m, {"n": {"points": [1]}}, "code_test") for m in methods]
    source, _ = compile_tests(coverage(rows), rows, methods)
    _checked(source)
    assert "from solver import run" in source
    assert "found = run(x=...)" in source
    assert "my-pkg" not in source


def _record(number: int, scope: Mapping[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "evidence_id": f"EV-{number:016x}",
        "kind": "code_test",
        "outcome": "pass",
        "applicability": "out_of_scope",
        "counted": True,
        "scope": dict(scope),
        "test": None,
        **fields,
    }


def test_gaps_that_no_one_scope_holds_get_a_test_each() -> None:
    def at(x: int, y: int) -> dict[str, Any]:
        return {"x": {"points": [x]}, "y": {"points": [y]}}

    row = _row("a.one", {"x": {"points": [1, 2]}, "y": {"points": [1, 2]}}, "code_test")
    row["evidence"] = [_record(1, at(1, 1)), _record(2, at(2, 2))]
    source, count = compile_tests(coverage([row]), [row], {})
    _checked(source)
    assert count == 2
    assert "def test_one_right_code_test():" in source
    assert "def test_one_right_code_test_2():" in source


def test_covered_by_the_wrong_kind_is_still_a_gap() -> None:
    row = _row("a.one", POINTS, "formal_proof")
    row["evidence"] = [_record(x, {"x": {"points": [x]}}) for x in (1, 2, 3)]
    report = coverage([row])
    assert report["claims"][0]["counts"]["covered"] == 3
    assert [step["action"] for step in plan(report)] == ["new_evidence"]
    row["requirement"] = {"any_of": [{"kind": "formal_proof"}, {"kind": "code_test"}]}
    assert [step["action"] for step in plan(coverage([row]))] == ["raise_level"]


def test_what_is_left_of_a_range_is_said() -> None:
    row = _row("a.one", {"x": {"interval": [0, 9]}}, "certified_numeric_bound")
    row["evidence"] = [
        _record(1, {"x": {"interval": [0, 3]}}, kind="certified_numeric_bound"),
        _record(2, {"x": {"interval": [5, 9]}}, kind="certified_numeric_bound"),
    ]
    source, count = compile_tests(coverage([row]), [row], {})
    _checked(source)
    assert count == 1
    assert "leave this open: x in (3, 5)." in _flat(source)


def test_a_record_without_a_test_is_named_by_its_id() -> None:
    row = _row("a.one", {"x": {"points": [1]}}, "code_test")
    known = _record(1, row["scope"], outcome="fail", test="tests/test_a.py::test_b[1 2]")
    row["evidence"] = [known, _record(2, row["scope"], outcome="fail")]
    source, count = compile_tests(coverage([row]), [row], {})
    assert count == 0
    assert "#   python -m pytest 'tests/test_a.py::test_b[1 2]'\n" in source
    assert "#   recorded without a test: EV-0000000000000002\n" in source
    assert "without a test: EV-0000000000000001" not in source


def test_comments_are_wrapped_and_text_stays_readable() -> None:
    text = " ".join(["réponse"] * 60)
    row = _row("a.one", {"x": {"points": [1]}}, "code_test", text=text + " " + "w" * 200)
    source, _ = compile_tests(coverage([row]), [row], {})
    said = [x for x in source.splitlines() if "réponse" in x]
    assert 4 < len(said) < 8
    assert max(map(len, said)) <= 97
    assert "\n#\n" not in source  # a word longer than a line does not leave an empty one


CONSTRAINTS: list[dict[str, Any]] = [
    {"points": [1]},
    {"points": [1, 2.5, 3]},
    {"set": ["a", "b"]},
    {"interval": [0, 9]},
    {"interval": [4, 4]},
    {"quantity": {"interval": [1, 2], "unit": "m"}},
    {"quantity": {"interval": [2, 2], "unit": "m"}},
    {"version_range": ["1.2", None]},
    {"any": True},
]


def test_any_claim_gives_a_module_that_parses_and_is_the_same_again() -> None:
    chosen = random.Random(31)
    names = ["x", "y", "n", "step-size", "margin", "lambda", "run", "v_run"]
    kinds = [*ANSWERS, "formal_proof", "equation_to_code_review"]
    skeletons = 0
    for _ in range(300):
        rows, methods = [], {}
        for index in range(chosen.randint(1, 3)):
            method = f"m{index}.one"
            picked = chosen.sample(names, chosen.randint(0, 4))
            scope = {name: chosen.choice(CONSTRAINTS) for name in picked}
            wanted = chosen.sample(kinds, chosen.randint(1, 4))
            rows.append(_row(method, scope, *wanted, text=chosen.choice(["holds", HOSTILE])))
            methods[method] = _entry(f"m{index}.core.run", f"src/m{index}/core.py:1", "x", "n")
        source, count = compile_tests(coverage(rows), rows, methods)
        assert (source, count) == compile_tests(coverage(rows), rows, methods)
        assert source.count('pytest.skip("not written yet")') == count
        assert (_checked(source) if count else ast.parse(source)) is not None
        skeletons += count
    assert skeletons > 600


# --- the marker ---------------------------------------------------------------------------------

OPEN = """
import pytest

@pytest.mark.ykn_claim("pkg.arith.double#exact", kind="independent_numerical_test",
                       oracle={"kind": "hand_derivation", "revision": "v1",
                               "shared_dependencies": ["libm", ...]})
def test_open():
    raise AssertionError("ran")

@pytest.mark.ykn_claim(..., scope={"x": {"points": [...]}})
def test_open_id():
    raise AssertionError("ran")
"""


@pytest.mark.parametrize("option", [(), ("--ykn-evidence",)])
def test_an_open_marker_skips_its_test(
    option: tuple[str, ...], make: Make, pytester: pytest.Pytester
) -> None:
    root = make({"kind": "code_test"}, POINTS)
    (root / "test_open.py").write_text(OPEN, encoding="utf-8")
    result = pytester.runpytest(*PLUGIN, "-rs", "test_open.py", *option)
    result.assert_outcomes(skipped=2)
    result.stdout.fnmatch_lines(["*not written yet: oracle.shared_dependencies[[]1[]]*"])
    if option:
        result.stdout.fnmatch_lines(["*0 evidence record(s)*", "not recorded: *test_open:*"])
    assert EvidenceLog(root).read().events == ()


def test_an_open_marker_is_still_no_marker() -> None:
    with pytest.raises(NotWritten, match=r"not written yet: kind"):
        parse_marker((CLAIM,), {"kind": ...})
    with pytest.raises(NotWritten, match="the claim_id"):
        parse_marker((...,), {})
    assert issubclass(NotWritten, MarkerError)
