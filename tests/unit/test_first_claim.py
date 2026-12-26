"""The first claim about a function: what is asked, and the files that come of it (ADR-0043)."""

from __future__ import annotations

import ast
import json
import math
import re
import tomllib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import SourceFile, collect_inputs
from ykn.catalog.signatures import Function, functions
from ykn.evidence.first_claim import (
    MAX_CASES,
    Answers,
    Opening,
    answered,
    converse,
    draft,
    read_closeness,
    read_values,
    split_input,
)
from ykn.evidence.records import validate_claim


def _function(text: str, name: str | None = None) -> Function:
    found = list(functions([SourceFile("src/lib/m.py", "src", text.encode())]))
    return next(f for f in found if name in (None, f.name))


PERIOD = _function(
    "def period(a, mu=MU_EARTH, *, method='exact', steps=20, plot=None):\n    '''T.'''\n"
)


# --- the answers -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kept", "code"),
    [
        ("7000", [7000], ["7000"]),
        (" 7_000, 0.5 ,-1e-3, +2 ", [7000, 0.5, -0.001, 2], ["7_000", "0.5", "-0.001", "+2"]),
        ("[1, 2]", [1, 2], ["1", "2"]),
        ("(1, 2)", [1, 2], ["1", "2"]),
        ("1, 2,", [1, 2], ["1", "2"]),
        ("1, 1.0, 1", [1], ["1"]),  # one value once
        ("pi / 4, 2*tau", [math.pi / 4, 2 * math.tau], ["math.pi / 4", "2 * math.tau"]),
        ("10**-3, 8 - 3, 5-5", [0.001, 5, 0], ["10 ** (-3)", "8 - 3", "5 - 5"]),
        ("'lu', \"q'r\"", ["lu", "q'r"], ['"lu"', '"q\'r"']),
        ("True, False", ["true", "false"], ["True", "False"]),
        ("sin, cos", ["sin", "cos"], ['"sin"', '"cos"']),
        ("sin, 'sin'", ["sin"], ['"sin"']),
    ],
)
def test_values_are_read_as_they_are_written(text: str, kept: list[Any], code: list[str]) -> None:
    found = read_values(text)
    assert [value.kept for value in found] == kept
    assert [value.code for value in found] == code
    assert [type(value.kept) for value in found] == [type(value) for value in kept]
    # and the test that holds them gets the very same values
    for value in found:
        if isinstance(value.kept, float):
            assert eval(value.code, {"math": math}) == value.kept


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("", "give at least one value"),
        ("[]", "give at least one value"),
        ("0 to 1", "'0 to 1' is not a list of values"),
        ("7000-8000", "7000-8000 reads like a range"),
        ("] + [", "is not a list of values"),
        ("x := 1", "(x := 1) is not a value"),
        ("1, None", "None is not a value"),
        ("1j", "1j is not a value"),
        ("f(2)", "f(2) is not a value"),
        ("x + 1", "x is not a value"),
        ("1/0", "1 / 0 is not a number"),
        ("10**400", "not a number that a record can hold"),
        ("9**9**9", "9 ** 9 ** 9 is not a number that a record can hold"),
        ("(-8)**0.5", "is not a number that a record can hold"),
        ("1e400", "not a number that a record can hold"),
        ("True, 1", "True and False cannot be mixed"),
    ],
)
def test_what_is_no_list_of_values_is_explained(text: str, says: str) -> None:
    with pytest.raises(ValueError, match=re.escape(says)) as caught:
        read_values(text)
    if "mixed" not in says:
        assert "such as 0, 0.5, 1" in str(caught.value)


@pytest.mark.parametrize(
    ("text", "low", "high"),
    [
        ("6500..42000", 6500, 42000),
        (" [0.5 .. 1.5] ", 0.5, 1.5),
        ("0..pi/4", 0, math.pi / 4),
        ("-1e-3..1", -0.001, 1),
        ("0...5", 0, 0.5),
    ],
)
def test_two_dots_are_a_range(text: str, low: float, high: float) -> None:
    (value,) = read_values(text)
    assert (value.kept, value.upto) == (low, high)


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("1..", "'1..' is no range between two numbers, such as 6500..42000"),
        ("a..b", "is no range between two numbers"),
        ("0..1, 2", "is no range between two numbers"),
        ("2..1", "2 is not below 1"),
        ("1..1", "1 is not below 1"),
    ],
)
def test_what_is_no_range_is_explained(text: str, says: str) -> None:
    with pytest.raises(ValueError, match=re.escape(says)):
        read_values(text)


def test_a_range_needs_a_formula_and_one_side_for_every_input() -> None:
    ranged = {"a": read_values("1..4")}
    assert answered(PERIOD, "T = 2*pi*sqrt(a^3/mu)", ranged).ranged
    assert not answered(PERIOD, "T = 2*pi*sqrt(a^3/mu)", {"a": read_values("1, 4")}).ranged
    for says in ("T is right", "T = 2*pi*sqrt(b^3)", "T > a", "T = 2 pi sqrt(a^3 / mu)"):
        with pytest.raises(ValueError, match=r"so a needs a list of them\. For a range the source"):
            answered(PERIOD, says, ranged)
    with pytest.raises(ValueError, match="a has a range, so mu needs a range or one number"):
        answered(PERIOD, "T = a*mu", {**ranged, "mu": read_values("1, 2")})
    with pytest.raises(ValueError, match="a has a range, so mu needs a range or one number"):
        answered(PERIOD, "T = a*mu", {**ranged, "mu": read_values("MU")})


@pytest.mark.parametrize("text", ["1e-6", "0", " 0.01 ", "1E-3"])
def test_a_tolerance_is_kept_as_typed(text: str) -> None:
    assert read_closeness(text) == text.strip()


@pytest.mark.parametrize("text", ["1", "-1e-6", "nan", "close", "", "5%"])
def test_a_tolerance_lies_below_one(text: str) -> None:
    with pytest.raises(ValueError, match="relative tolerance: a number from 0 to below 1"):
        read_closeness(text)


def test_the_defaults_that_were_kept_are_part_of_the_claim() -> None:
    answers = answered(PERIOD, "T = 1", {"a": read_values("1, 4")})
    assert {name: value.kept for name, value in answers.kept.items()} == {
        "mu": "MU_EARTH",  # the source says its name and not its number
        "method": "exact",
        "steps": 20,
    }
    assert "plot" not in answers.kept  # None says that nothing was given
    with pytest.raises(ValueError, match="no values are given for a"):
        answered(PERIOD, "T = 1", {"mu": read_values("1")})
    with pytest.raises(ValueError, match="one sentence is needed"):
        answered(PERIOD, "  ", {"a": read_values("1")})


def test_a_function_that_needs_no_input_is_claimed_at_its_defaults() -> None:
    answers = answered(_function("def g(x=1, y=0.5, z=Z): ...\n"), "g is 2", {})
    assert {name: [v.kept for v in values] for name, values in answers.values.items()} == {
        "x": [1],
        "y": [0.5],
    }
    assert list(answers.kept) == ["z"]
    with pytest.raises(ValueError, match="give at least one of them values"):
        answered(_function("def g(cfg=None, z=Z): ...\n"), "g is 2", {})


def test_there_are_not_more_cases_than_a_person_fills_in() -> None:
    eight = read_values("1, 2, 3, 4, 5, 6, 7, 8")
    both = _function("def f(x, y): ...\n")
    assert answered(both, "s", {"x": eight, "y": eight}).values
    with pytest.raises(ValueError, match=f"that makes 72 cases.*at most {MAX_CASES}"):
        answered(both, "s", {"x": eight, "y": [*eight, *read_values("9")]})


# --- the conversation --------------------------------------------------------------------------


def _talk(function: Function, *said: str, **given: Any) -> tuple[Answers, list[str]]:
    told: list[str] = []
    typed: Iterator[str] = iter(said)

    def ask(prompt: str) -> str:
        told.append(prompt)
        return next(typed)

    answers = converse(function, ask, told.append, **given)
    assert list(typed) == []
    return answers, told


def test_an_answer_that_cannot_be_used_is_explained_and_asked_again() -> None:
    answers, told = _talk(
        PERIOD, "", "T = 1", "0..1", "1, 4", "mu", "b=1", "mu=1, 2", "", "often", "1e-3"
    )
    assert (answers.says, answers.within) == ("T = 1", "1e-3")
    assert {name: len(values) for name, values in answers.values.items()} == {"a": 2, "mu": 2}
    said = "\n".join(told)
    for part in (
        "  one sentence is needed",
        "  a test shows only the values that it runs, so a needs a list of them",
        "  write NAME=VALUES, where NAME is a or mu or method or steps or plot, such as a=0, 0.5",
        "  'often' is not a relative tolerance",
        "These keep their defaults: mu=MU_EARTH, method='exact', steps=20, plot=None",
        "These keep their defaults: method='exact', steps=20, plot=None",
        "Enter goes on; mu=1, 2 would give values to mu.",
        "Enter goes on; method=1, 2 would give values to method.",
    ):
        assert part in said
    assert told.count("a> ") == 2


def test_who_says_a_formula_hears_that_a_range_can_be_shown() -> None:
    answers, told = _talk(PERIOD, "T = 2*pi*sqrt(a^3/mu)", "1, 4..5", "1..4", "", "1e-14")
    assert "What you said is a formula, so a range such as 0..1 can be shown as well." in told
    assert (answers.ranged, answers.values["a"][0].upto) == (True, 4)
    _, told = _talk(PERIOD, "T = 1", "1, 4", "", "")
    assert not any("range" in line for line in told)


def test_what_was_given_is_not_asked() -> None:
    values = {"a": read_values("1"), "mu": read_values("2")}
    only = _function("def f(a, mu): ...\n")
    answers, told = _talk(only, says="s", values=values, within="0.1")
    assert (told, answers.within) == ([], "0.1")
    _, told = _talk(only, "", says="s", values=values)
    assert told[-1] == "[1e-6]> "
    assert len(told) == 2


def test_the_cases_are_counted_while_they_are_asked_for() -> None:
    many = ", ".join(map(str, range(40)))
    _, told = _talk(_function("def f(x, y): ...\n"), "s", many, "1, 2", "1", "")
    assert any("that makes 80 cases" in line for line in told)


def test_an_input_is_named_before_its_values() -> None:
    assert split_input(PERIOD, " mu = 1, 2") == ("mu", " 1, 2")
    assert split_input(PERIOD, "method='a=b'") == ("method", "'a=b'")


# --- the files ---------------------------------------------------------------------------------


def _project(root: Path, code: str, settings: str = "", **files: str) -> Opening:
    listed = {"src/lib/__init__.py": "", "src/lib/m.py": code, "pyproject.toml": settings}
    for name, text in {**listed, **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return Opening.of(load_config(cwd=root))


def _drafted(opening: Opening, name: str, says: str = "it holds", **values: str) -> Any:
    function = opening.find(name)
    given = {key: read_values(text) for key, text in values.items()}
    answers = answered(function, says, given)
    return draft(opening, function, answers, opening.claim_id(function, "main"))


CODE = "def period(a, mu=1.5):\n    '''Orbital period.'''\n    return a * mu\n"


def test_the_declaration_is_one_that_ykn_reads(tmp_path: Path) -> None:
    made = _drafted(_project(tmp_path, CODE), "period", "T = a mu.", a="1, 0.5")
    assert (made.claim_id, made.claim_path) == (
        "lib.m.period#main",
        "claims/lib.m.period.method.json",
    )
    document = json.loads(made.claim_text)
    assert document["summary"] == "Orbital period."
    assert document["implementations"] == [{"symbol": "lib.m.period"}]
    # ykn reads what it wrote, and has nothing to complain of
    _project(tmp_path, CODE, made.settings, **{made.claim_path: made.claim_text})
    built = collect_inputs(load_config(cwd=tmp_path)).build()
    assert built.catalog is not None
    assert (built.diagnostics, built.conflicts) == ((), ())
    assert [entry["method_id"] for entry in built.catalog["methods"]] == ["lib.m.period"]
    # for a person to read and change: what is small stays on its line
    assert (
        made.claim_text
        == """{
  "schema_version": "1.3",
  "method_id": "lib.m.period",
  "summary": "Orbital period.",
  "implementations": [{"symbol": "lib.m.period"}],
  "citations": [],
  "required_claims": [
    {
      "claim_id": "lib.m.period#main",
      "proposition": "T = a mu, within 1e-6 (relative)",
      "scope": {
        "a": {"points": [1, 0.5]},
        "mu": {"points": [1.5]}
      },
      "requirement": {"kind": "code_test"}
    }
  ]
}
"""
    )
    assert tomllib.loads(made.settings) == {
        "tool": {
            "ykn": {
                "roots": ["src"],
                "static-dependencies": True,
                "sidecars": ["claims/*.method.json"],
            }
        }
    }


@pytest.mark.parametrize("length", [200, 201])
def test_a_long_first_line_is_no_summary(tmp_path: Path, length: int) -> None:
    code = f"def period(a):\n    '''{'T' * length}'''\n    return a\n"
    made = _drafted(_project(tmp_path, code), "period", a="1")
    document = json.loads(made.claim_text)
    assert document.get("summary") == ("T" * 200 if length == 200 else None)
    _project(tmp_path, code, made.settings, **{made.claim_path: made.claim_text})
    assert collect_inputs(load_config(cwd=tmp_path)).build().diagnostics == ()


def test_numbers_and_texts_of_one_input_are_a_set(tmp_path: Path) -> None:
    opening = _project(tmp_path, "def f(n, m='auto'):\n    return n\n")
    scope = json.loads(_drafted(opening, "f", n="1", m="1, 'auto'").claim_text)
    assert scope["required_claims"][0]["scope"] == {
        "n": {"points": [1]},
        "m": {"set": [1, "auto"]},
    }


def test_a_function_that_a_declaration_names_beside_another(tmp_path: Path) -> None:
    side = {
        "method_id": "lib.period",
        "citations": [],
        "implementations": [{"symbol": "lib.m.period"}, {"symbol": "lib.m.fast_period"}],
    }
    code = CODE + "\n\ndef fast_period(a):\n    return a\n"
    settings = '[tool.ykn]\nroots = ["src"]\nsidecars = ["claims/*.method.json"]\n'
    opening = _project(tmp_path, code, settings, **{"claims/p.method.json": json.dumps(side)})
    for name in ("period", "fast_period"):
        assert opening.claim_id(opening.find(name), "main") == "lib.period#main"


def test_a_declared_function_gets_a_claim_of_its_own(tmp_path: Path) -> None:
    opening = _project(tmp_path, CODE)
    first = _drafted(opening, "period", a="1")
    settings = first.settings
    opening = _project(tmp_path, CODE, settings, **{first.claim_path: first.claim_text})
    function = opening.find("period")
    with pytest.raises(ValueError, match=r"there is a claim lib\.m\.period#main already"):
        opening.claim_id(function, "main")
    with pytest.raises(ValueError, match="is not a name for a claim"):
        opening.claim_id(function, "Large A")
    answers = answered(function, "it grows", {"a": read_values("1, 2")})
    made = draft(opening, function, answers, opening.claim_id(function, "grows"))
    assert made.claim_path == "claims/lib.m.period.grows.claim.json"
    assert validate_claim(json.loads(made.claim_text)) == []
    assert made.added == ("claims",)
    assert made.test_path == "tests/test_period_grows_claim.py"


def test_the_patterns_that_a_project_has_are_followed(tmp_path: Path) -> None:
    start = '[tool.ykn]\nroots = ["src"]\n'
    opening = _project(tmp_path, CODE, f'{start}sidecars = ["docs/**/*.json"]\n')
    made = _drafted(opening, "period", a="1")
    assert (made.claim_path, made.settings) == ("docs/lib.m.period.json", None)
    opening = _project(tmp_path, CODE, f'{start}sidecars = ["docs/one.json"]\n')
    with pytest.raises(ValueError, match=r'add "claims/\*.method.json" to sidecars in \[tool.ykn'):
        _drafted(opening, "period", a="1")


def test_no_file_is_written_over(tmp_path: Path) -> None:
    taken = {"tests/test_period_claim.py": "", "claims/note.txt": ""}
    made = _drafted(_project(tmp_path, CODE, **taken), "period", a="1")
    assert made.test_path == "tests/test_m_period_claim.py"
    taken["tests/test_m_period_claim.py"] = ""
    with pytest.raises(ValueError, match=r"tests/test_period_claim\.py is there already"):
        _drafted(_project(tmp_path, CODE, **taken), "period", a="1")
    (tmp_path / "tests/test_m_period_claim.py").unlink()
    # a file that no pattern of the project finds is in the way as well
    (tmp_path / "claims/lib.m.period.method.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match=r"claims/lib.m.period.method.json is there already"):
        _drafted(_project(tmp_path, CODE), "period", a="1")


@pytest.mark.parametrize(
    ("settings", "directories", "found"),
    [
        ("", ("test",), "test"),
        ("", ("test", "tests"), "tests"),
        (
            '[tool.pytest.ini_options]\ntestpaths = ["checks/unit"]\n',
            ("checks/unit",),
            "checks/unit",
        ),
        ('[tool.pytest.ini_options]\ntestpaths = "gone checks"\n', ("checks",), "checks"),
        ('[tool.pytest]\ntestpaths = ["checks/"]\n', ("checks",), "checks"),
        ("", (), "tests"),
    ],
)
def test_the_test_goes_where_the_tests_are(
    tmp_path: Path, settings: str, directories: tuple[str, ...], found: str
) -> None:
    for name in directories:
        (tmp_path / name).mkdir(parents=True)
    made = _drafted(_project(tmp_path, CODE, settings), "period", a="1")
    assert made.test_path == f"{found}/test_period_claim.py"


# --- the test that is written ------------------------------------------------------------------

ODD = """
MU = 3

def expected(a, found):
    return a * found

def by_place(a, b=MU, c=5, /, *, request=2):
    return a * b * c * request

def quad(f, n, rule="mid"):
    return f(1) * n

def scaled(x, by):
    return x * (by if isinstance(by, float) else by())

def flagged(on, size):
    return size if on else -size

class Orbit:
    def __init__(self, a):
        self.a = a

    def speed(self, r):
        return self.a * r

    @staticmethod
    def twice(x):
        return 2 * x
"""


def _run(opening: Opening, name: str, fill: Callable[[str], str], **values: str) -> dict[str, Any]:
    """Write the test, let ``fill`` complete it and run each of its cases by hand."""
    made = _drafted(opening, name, **values)
    ast.parse(made.test_text)
    lines = made.test_text.splitlines()
    assert all(len(line) <= 88 for line in lines if line.startswith("#"))
    seen: list[dict[str, Any]] = []
    source = fill(made.test_text).replace(
        "from ykn.evidence.pytest_plugin import observe_scenario\n", ""
    )
    space: dict[str, Any] = {"observe_scenario": lambda **kept: seen.append(kept)}
    exec(compile(source, "written", "exec"), space)
    (test,) = [value for key, value in space.items() if key.startswith("test_")]
    mark = next(m for m in test.pytestmark if m.name == "parametrize")
    names = [mark.args[0]] if isinstance(mark.args[0], str) else mark.args[0]
    outcome = {}
    for case in mark.args[1]:
        given = dict(zip(names, case if len(names) > 1 else [case], strict=True))
        try:
            test(**given)
            outcome[case] = "pass"
        except pytest.skip.Exception as skipped:
            outcome[case] = str(skipped)
        except AssertionError:
            outcome[case] = "fail"
    return {"outcome": outcome, "seen": seen, "text": made.test_text}


@pytest.fixture
def odd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Opening]:
    opening = _project(tmp_path, ODD)
    monkeypatch.syspath_prepend(str(tmp_path / "src"))
    yield opening
    import sys

    for name in ("lib", "lib.m"):
        sys.modules.pop(name, None)


def test_a_case_waits_for_its_expected_value(odd: Opening) -> None:
    def fill(text: str) -> str:
        return text.replace("(2, 5): ...", "(2, 5): 10").replace("(3, 5): ...", "(3, 5): 14")

    ran = _run(odd, "expected", fill, a="2, 3, 4", found="5")
    assert ran["outcome"] == {(2, 5): "pass", (3, 5): "fail", (4, 5): "not filled in yet"}
    # names that the test needs for itself are not those of the inputs or of the function
    assert "import expected as expected_" in ran["text"]
    assert ran["seen"][0] == {"a": 2, "found": 5}


def test_inputs_that_are_given_by_their_place(odd: Opening) -> None:
    ran = _run(odd, "by_place", lambda text: text.replace("2: ...", "2: 60"), a="2")
    assert ran["outcome"] == {2: "pass"}  # 2 * MU * 5 * 2: b is left out, and c after it
    assert ran["seen"] == [{"a": 2, "b": "MU", "c": 5, "request": 2}]
    assert "found = by_place(a, request=2)" in ran["text"]
    with pytest.raises(ValueError, match="c is given by its place, so give values for b as well"):
        _drafted(odd, "by_place", a="2", c="1")


def test_a_name_stands_for_something_that_the_person_makes(odd: Opening) -> None:
    untouched = _run(odd, "quad", str, f="double, half", n="3")
    assert set(untouched["outcome"].values()) == {"not filled in yet"}

    def fill(text: str) -> str:
        text = text.replace('"double": ...', '"double": lambda x: 2 * x')
        return text.replace(", 3): ...", ", 3): 6")

    assert 'NAMED = {\n    "double": ...,\n    "half": ...,\n}\n' in untouched["text"]
    assert "    if expected is ... or NAMED[f] is ...:\n" in untouched["text"]
    assert "import math" not in untouched["text"]
    ran = _run(odd, "quad", fill, f="double, half", n="3")
    assert ran["outcome"] == {("double", 3): "pass", ("half", 3): "not filled in yet"}
    assert ran["seen"][0] == {"f": "double", "n": 3, "rule": "mid"}


def test_numbers_beside_a_name(odd: Opening) -> None:
    def fill(text: str) -> str:
        text = text.replace('"double": ...', '"double": lambda: 2')
        return text.replace(": ...", ": 6.283185307179586")

    ran = _run(odd, "scaled", fill, x="pi", by="double, 0.5")
    assert list(ran["outcome"].values()) == ["pass", "fail"]
    assert "\nimport math\n" in ran["text"]
    assert "NAMED.get(by, by)" in ran["text"]


def test_true_and_false_stay_what_they_are(odd: Opening) -> None:
    ran = _run(
        odd, "flagged", lambda text: text.replace(": ...", ": -4"), on="True, False", size="4"
    )
    assert ran["outcome"] == {(True, 4): "fail", (False, 4): "pass"}


def test_a_method_waits_for_its_object(odd: Opening) -> None:
    ran = _run(odd, "Orbit.speed", lambda text: text.replace("2: ...", "2: 14"), r="2")
    assert ran["outcome"] == {2: "not filled in yet"}

    def fill(text: str) -> str:
        return text.replace("2: ...", "2: 14").replace("subject = ...", "subject = Orbit(7)")

    assert _run(odd, "Orbit.speed", fill, r="2")["outcome"] == {2: "pass"}
    made = _run(odd, "Orbit.twice", lambda text: text.replace("2: ...", "2: 4"), x="2")
    assert made["outcome"] == {2: "pass"}
    assert "subject" not in made["text"]


def test_a_small_number_is_not_close_to_everything(tmp_path: Path) -> None:
    """pytest adds 1e-12 of its own unless it is told not to: at 6.67e-11 that is 1.5 %."""
    made = _drafted(_project(tmp_path, CODE), "period", a="1")
    line = next(line for line in made.test_text.splitlines() if "approx" in line)
    assert line.strip() == "assert found == pytest.approx(expected, rel=1e-6, abs=0)"
    space = {"pytest": pytest, "found": 6.60e-11, "expected": 6.67e-11}
    with pytest.raises(AssertionError):
        exec(line.strip(), space)
    exec(line.strip(), {**space, "found": 6.67e-11 * (1 + 9e-7)})


def test_text_of_the_project_ends_no_comment(tmp_path: Path) -> None:
    says = "T = 1\nimport os  # and \N{RIGHT-TO-LEFT OVERRIDE}more"
    made = _drafted(_project(tmp_path, CODE), "period", says, a="1")
    module = ast.parse(made.test_text)
    names = [
        alias.name for node in module.body if isinstance(node, ast.Import) for alias in node.names
    ]
    assert names == ["pytest"]
    assert "\N{RIGHT-TO-LEFT OVERRIDE}" not in made.test_text


# --- the functions -----------------------------------------------------------------------------


def test_a_function_is_found_or_named(tmp_path: Path) -> None:
    code = (
        "def period(a): return 2 * a * a + 1\ndef empty(): ...\nasync def fetch(url): ...\n"
        "class Orbit:\n    @property\n    def size(self): ...\n"
    )
    code += "".join(f"class C{i}:\n    def many(self, a): ...\n" for i in range(10))
    opening = _project(tmp_path, code, **{"src/lib/other.py": "def period(a): return a\n"})
    assert opening.find("m.period").symbol == "lib.m.period"
    for name, says in {
        "perod": "no public function 'perod' in src; did you mean ",
        "xyz": "no public function 'xyz' in src",
        "period": "'period' can mean 2 functions: lib.m.period, lib.other.period; name one",
        "many": "10 functions: lib.m.C0.many, lib.m.C1.many, lib.m.C2.many, lib.m.C3.many, "
        "lib.m.C4.many, lib.m.C5.many, lib.m.C6.many, lib.m.C7.many and 2 more; name one",
        "empty": "no claim can be started for lib.m.empty: it takes no named input",
        "fetch": "it is asynchronous",
        "Orbit.size": "it is an attribute",
    }.items():
        with pytest.raises(ValueError, match=re.escape(says)):
            opening.find(name)


def test_the_functions_that_are_suggested(tmp_path: Path) -> None:
    code = (
        "def base(a):\n    return 2 * a * a + 1\n\n\n"
        "def top(a):\n    return base(a) * 2 + a / 3\n\n\n"
        "def most(a, b, c, d, e=1):\n    return a * b * c * d * e\n\n\n"
        "def wide(a, b, c, d, e):\n    return a * b * c * d * e\n\n\n"
        "def load(path):\n    return base(open(path))\n\n\n"
        "def said(a):\n    return str(2 * a * a + 1)\n\n\n"
        "def shown(a):\n    print(2 * a * a + 1)\n\n\n"
        "class Orbit:\n    def speed(self, r):\n        return r * r * 2 + 1\n"
    )
    opening = _project(tmp_path, code)
    assert [(f.name, seen.dependents) for f, seen in opening.suggested()] == [
        ("base", 2),
        ("top", 0),
        ("most", 0),
    ]
    assert [f.name for f, _ in opening.suggested(most=1)] == ["base"]
    made = _drafted(opening, "base", a="1")
    opening = _project(tmp_path, code, made.settings, **{made.claim_path: made.claim_text})
    assert [f.name for f, _ in opening.suggested()] == ["top", "most"]  # base is declared


@pytest.mark.parametrize(
    ("symbol", "found"),
    [
        ("lib.m.period", "lib.m.period"),
        ("m.period", "m.period"),
        ("Lib._impl.Orbit.speed2", "lib.impl.orbit.speed2"),
        ("a.b.c.d.e.f", "a.b.c.d.e.f"),
        ("a.b.c.d.e.f.g", "a.c.d.e.f.g"),
        ("lib.m.T0", "lib.m.t0"),
        ("lib.m.\N{GREEK SMALL LETTER SIGMA}", "lib.m"),
    ],
)
def test_the_id_of_a_method_comes_from_its_import_name(
    tmp_path: Path, symbol: str, found: str
) -> None:
    opening = _project(tmp_path, CODE)
    module, _, name = symbol.rpartition(".")
    function = Function(module, name, "src/x.py", 1, (), None)
    assert opening.claim_id(function, "main") == f"{found}#main"
