"""The ``formula`` study: a function computes a formula in a whole box (ADR-0052)."""

from __future__ import annotations

import math
import random
import textwrap
from decimal import Decimal, getcontext
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.evidence.formula import shown_scope
from ykn.evidence.order import check_study, encode, fits, other_function, scope_misfit
from ykn.evidence.pytest_plugin import observe_study, prove_formula
from ykn.reading.project import Sources

SOURCE = textwrap.dedent(
    '''
    """Functions for the tests: each has something that a claim about it can miss."""

    import math

    MU = 398600.4418


    def period(a, mu=MU):
        return 2 * math.pi * math.sqrt(a**3 / mu)


    def ratio(x, y):
        """Only IEEE operations, so nothing is taken for granted."""
        return (x * x - y * y) / (x + y)


    def checked(x):
        if x <= 0:
            raise ValueError("x is not positive")
        return math.sqrt(x)


    def distance(x, y):
        """The same as the root of a square, on two ways."""
        d = x * y - 1
        if d < 0:
            return -d
        return d


    def larger(x):
        if x < 2:
            return 2 * x
        return x + x


    def parts(x, y):
        return x + y, x - y


    def scaled(x, units="km", twice=False):
        if twice:
            return 2 * x
        return x * 1000 if units == "m" else x


    TENTH = "10th"


    def by_edition(x, edition=TENTH):
        if edition == "7th":
            return x
        return 2 * x


    def turned(x, turn=math.sin):
        return 2 * turn(x)


    def triangle(n):
        if not isinstance(n, int):
            raise TypeError("a whole number is needed")
        return n * (n + 1) / 2


    def without_none(x, note):
        if x is None or note is None:
            return 0.0
        return 2 * x


    def in_unit(x, unit):
        return 1000 * x if unit == "m" else x


    def degree(x, n):
        total = 0.0
        for k in range(n):
            total = total + x
        return total


    def early(t, x):
        """The formula ``x`` holds only for ``t = 0``."""
        inner = x * math.exp(t)
        return inner


    def looked_up(x):
        return TABLE.lookup(x)


    def pull(r, mu):
        """Attraction in a plane; the code does the numbers of an array one by one."""
        size = math.sqrt(sum(x * x for x in r))
        return [-mu * x / size**3 for x in r]


    def forgets(r, mu):
        return -mu / math.sqrt(r[0] * r[0])


    def times(x, k=1.0):
        return k * x


    def in_radians(x):
        return x * 0.017453292519943295


    def rest(x, y):
        return 1 - math.tanh(x * y)
    '''
)


@pytest.fixture(scope="module")
def sources(tmp_path_factory: pytest.TempPathFactory) -> Sources:
    root = tmp_path_factory.mktemp("project")
    (root / "src").mkdir()
    (root / "src" / "lib.py").write_text(SOURCE, encoding="utf-8")
    (root / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    return Sources.of(load_config(cwd=root))


@pytest.fixture
def judged(sources: Sources) -> Any:
    def judge(function: str, formula: str, **fields: Any) -> dict[str, Any]:
        fields.setdefault("relative_error", 1e-14)
        study = {"kind": "formula", "function": function, "formula": formula, **fields}
        return check_study(
            encode({k: v for k, v in study.items() if v is not None}), lambda: sources
        )

    return judge


# --- what is shown -------------------------------------------------------------------------------


def test_a_formula_is_shown_for_a_whole_box(judged: Any) -> None:
    found = judged(
        "lib.period", "T = 2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000]}, accept=["c_library"]
    )
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    values = found["values"]
    assert values["symbol"] == "lib.period"
    assert values["box"] == {"a": [6500, 42000], "mu": ["398600.4418"] * 2}  # with the default
    assert 2.2e-16 < values["bound_relative"] < 1e-15
    assert values["granted"] == ["the accuracy of pow in the C library"]


def test_what_is_not_accepted_leaves_the_verdict_conditional(judged: Any) -> None:
    found = judged("period", "2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000]})
    assert found["verdict"] == "conditional"
    assert 'accept = ["c_library"] says' in found["reasons"][0]
    assert found["values"]["granted"] == []


def test_operations_of_ieee_754_take_nothing_for_granted(judged: Any) -> None:
    found = judged("ratio", "x - y", box={"x": [3, 4], "y": [1, 2]})
    assert found["verdict"] == "verified"
    assert (found["values"]["c_library"], found["values"]["granted"]) == ([], [])


def test_a_verified_bound_holds_for_floats(judged: Any, tmp_path: Path) -> None:
    """The functions are run here, which the study never does."""
    getcontext().prec = 60
    lib = ModuleType("lib")
    exec(SOURCE, lib.__dict__)
    pick = random.Random(5)
    circle = Decimal("3.14159265358979323846264338327950288419716939937510582097494")

    def period(a: Decimal, mu: Decimal) -> Decimal:
        return 2 * circle * (a * a * a / mu).sqrt()

    for name, formula, exact, box in (
        ("period", "2*pi*sqrt(a^3/mu)", period, {"a": (1e-3, 1e3), "mu": (0.5, 2.0)}),
        ("ratio", "x - y", lambda x, y: x - y, {"x": (3.0, 4.0), "y": (1.0, 2.9)}),
        ("larger", "2*x", lambda x: 2 * x, {"x": (0.1, 9.0)}),
        ("checked", "sqrt(x)", lambda x: x.sqrt(), {"x": (1e-9, 1e9)}),
    ):
        asked = {n: list(side) for n, side in box.items()}
        found = judged(name, formula, box=asked, accept=["c_library"], relative_error=1e-13)
        assert found["verdict"] == "verified", found["reasons"]
        bound = Decimal(found["values"]["bound_relative"])
        worst = Decimal(0)
        for _ in range(2000):
            point = {n: pick.uniform(*side) for n, side in box.items()}
            meant = exact(**{n: Decimal(v) for n, v in point.items()})
            worst = max(worst, abs(Decimal(getattr(lib, name)(**point)) - meant) / abs(meant))
        assert worst <= bound
        assert bound < 60 * worst or worst == 0  # and it is not far from what happens


# --- what speaks against it ----------------------------------------------------------------------


def test_another_formula_is_refuted_with_numbers(judged: Any) -> None:
    found = judged("period", "2*pi*sqrt(a^2/mu)", box={"a": [6500, 42000]}, accept=["c_library"])
    assert found["verdict"] == "not_verified"
    assert found["reasons"][0].startswith("it is not 2*pi*sqrt(a^2/mu): at a = ")


def test_a_given_number_is_the_decimal_that_is_written(
    sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until 27 December 2026 ``given={"k": 0.1}`` was refused: '0.1' is used as a number."""
    monkeypatch.chdir(sources.config.root)
    for how in ({"box": {"x": [1, 2]}, "given": {"k": 0.1}}, {"box": {"x": [1, 2], "k": 0.1}}):
        values = prove_formula("lib.times", "0.1*x", relative_error=1e-14, **how)
        assert values["box"] == {"x": [1, 2], "k": ["0.1", "0.1"]}


def test_a_rounded_number_is_named_as_such(judged: Any) -> None:
    found = judged("in_radians", "x*pi/180", box={"x": [1, 2]}, accept=["c_library"])
    assert found["verdict"] == "not_verified"
    assert found["reasons"][0].endswith(
        "(they agree to 17 digits: a rounded number in one of the two would explain that)"
    )


def test_digits_that_are_lost_refute_nothing(judged: Any) -> None:
    """``1 - tanh(1520)`` is 0 in 120 digits, and that was said to be a counterexample."""
    box = {"x": [10, 60], "y": [10, 60]}
    asked = {"relative_error": None, "absolute_error": 1e-15, "accept": ["c_library"]}
    found = judged("rest", "2/(exp(2*x*y) + 1)", box=box, **asked)
    assert (found["verdict"], found["reasons"]) == ("verified", [])


@pytest.mark.parametrize("formula", ["2 pi sqrt(a^3/mu)", r"2\pi\sqrt{\frac{a^3}{\mu}}"])
def test_a_proof_wants_a_formula_that_is_written_out(judged: Any, formula: str) -> None:
    """``ykn read --is`` takes both and says how they were read; nobody asks about a record."""
    found = judged("period", formula, box={"a": [6500, 42000]}, accept=["c_library"])
    assert found["verdict"] == "not_verified"
    assert not found["reasons"][0].startswith("it is not")


def test_the_error_that_is_stated_has_to_be_shown(judged: Any) -> None:
    box = {"a": [6500, 42000]}
    found = judged(
        "period", "2*pi*sqrt(a^3/mu)", box=box, accept=["c_library"], relative_error=1e-16
    )
    assert "the rounding of period is bounded by 3.6" in found["reasons"][0]
    found = judged("ratio", "x - y", box={"x": [1, 2], "y": [1, 2]})
    assert found["reasons"] == [
        "no bound for the rounding of ratio: the result can be 0, where a relative error says "
        "nothing: state absolute_error"
    ]
    found = judged(
        "ratio", "x - y", box={"x": [1, 2], "y": [1, 2]}, relative_error=None, absolute_error=1e-15
    )
    assert found["verdict"] == "verified"


def test_an_exception_that_the_box_can_reach(judged: Any) -> None:
    found = judged("checked", "sqrt(x)", box={"x": [-1, 2]}, relative_error=None, absolute_error=1)
    assert any("it raises ValueError" in reason for reason in found["reasons"])
    assert judged("checked", "sqrt(x)", box={"x": [1, 2]})["verdict"] == "verified"


def test_every_way_that_the_box_takes_has_to_compute_it(judged: Any) -> None:
    assert judged("larger", "2*x", box={"x": [1, 3]})["verdict"] == "verified"
    found = judged("scaled", "x", box={"x": [1, 3]}, given={"units": "m"})
    assert found["reasons"][0].startswith("it is not x: at x = ")


def test_a_formula_that_means_nothing_at_a_point_of_the_box(judged: Any) -> None:
    ok = judged("larger", "2*x^2/x", box={"x": [1, 3]})
    assert ok["verdict"] == "verified"
    found = judged("larger", "2*x^2/x", box={"x": [-1, 1]}, relative_error=None, absolute_error=1)
    assert found["verdict"] == "not_verified"
    assert "means something only while x != 0" in found["reasons"][0]


def test_floats_can_miss_a_turn(judged: Any) -> None:
    """``d`` is computed, so next to ``d = 0`` floats may take the way of the other sign."""
    root = "sqrt((x*y - 1)^2)"
    apart = judged("distance", root, box={"x": [2, 3], "y": [2, 3]})
    assert apart["verdict"] == "verified"
    found = judged(
        "distance", root, box={"x": [0.5, 2], "y": [0.5, 2]}, relative_error=None, absolute_error=1
    )
    assert found["verdict"] == "not_verified"
    assert any("next to the turn floats can go the other way" in r for r in found["reasons"])


def test_a_name_from_inside_the_function_says_nothing(judged: Any) -> None:
    found = judged("early", "inner", box={"t": [0, 1], "x": [1, 2]}, accept=["c_library"])
    assert found["reasons"][0].startswith("inner in inner is worked out inside the function")


# --- for which inputs ----------------------------------------------------------------------------


def test_an_input_with_one_value(judged: Any) -> None:
    """``x`` is the formula at ``t = 0`` and nowhere else."""
    found = judged("early", "x", box={"t": 0, "x": [1, 2]}, accept=["c_library"])
    assert found["verdict"] == "verified"
    assert found["values"]["box"]["t"] == [0, 0]
    found = judged("early", "x", box={"t": [0, 1], "x": [1, 2]}, accept=["c_library"])
    assert found["reasons"][0].startswith("it is not x: at t = ")


def test_facts_that_the_box_does_not_say(judged: Any) -> None:
    box = {"x": [2, 3], "y": [1, 4]}
    asked = {"formula": "x*y - 1", "box": box, "relative_error": None, "absolute_error": 1e-12}
    assert judged("distance", **asked, where=["x*y > 1"])["verdict"] == "verified"  # it does
    box["y"] = [0, 4]
    found = judged("distance", **asked, where=["x*y >= 1.1"])
    assert found["verdict"] == "conditional"
    assert "it is shown only where x*y >= 1.1" in found["reasons"][0]
    found = judged("distance", **asked, where=["x*y >= 1.1"], accept=["where"])
    assert (found["verdict"], found["values"]["limits"]) == ("verified", ["x*y >= 1.1"])
    # next to x*y = 1 floats can still take the other way
    found = judged("distance", **asked, where=["x*y >= 1"], accept=["where"])
    assert found["verdict"] == "not_verified"


def test_arguments_with_a_value(judged: Any) -> None:
    found = judged("degree", "3*x", box={"x": [1, 2]}, given={"n": 3})
    assert found["verdict"] == "verified"
    assert found["values"]["read_for"] == {"n": 3}
    assert shown_scope(found["values"]) == {"x": {"interval": [1, 2]}, "n": {"points": [3]}}
    found = judged("scaled", "1000*x", box={"x": [1, 2]}, given={"units": "m"})
    assert shown_scope(found["values"]) == {
        "x": {"interval": [1, 2]},
        "twice": {"set": ["false"]},
        "units": {"set": ["m"]},
    }


def test_defaults_that_are_names(judged: Any) -> None:
    """The way through the function is the one that Python takes, not the last one."""
    found = judged("by_edition", "2*x", box={"x": [1, 2]})
    assert found["verdict"] == "verified"
    assert found["values"]["read_for"] == {"edition": "10th"}
    assert judged("by_edition", "x", box={"x": [1, 2]})["verdict"] == "not_verified"
    found = judged("by_edition", "x", box={"x": [1, 2]}, given={"edition": "7th"})
    assert found["verdict"] == "verified"
    found = judged("turned", "2*sin(x)", box={"x": [1, 2]}, accept=["c_library"])
    assert found["verdict"] == "verified"
    assert shown_scope(found["values"])["turn"] == {"set": ["math.sin"]}


def test_a_text_that_nobody_said(judged: Any) -> None:
    found = judged("in_unit", "x", box={"x": [1, 2]})
    assert found["verdict"] == "not_verified"
    assert "say which one with --with unit=m" in found["reasons"][0]
    assert judged("in_unit", "1000*x", box={"x": [1, 2]}, given={"unit": "m"})["verdict"] == (
        "verified"
    )


def test_an_input_that_has_to_be_an_int(judged: Any) -> None:
    """That it is one is taken for granted, and the study says so."""
    found = judged("triangle", "n*(n + 1)/2", box={"n": [1, 1000]})
    assert found["verdict"] == "conditional"
    assert "n is an int" in " ".join(found["reasons"])
    found = judged("triangle", "n*(n + 1)/2", box={"n": [1, 1000]}, accept=["reading"])
    assert found["verdict"] == "verified"


def test_an_input_that_could_be_none(judged: Any) -> None:
    """The box says that ``x`` is a number, and nobody says anything of ``note``."""
    found = judged("without_none", "2*x", box={"x": [1, 2]})
    assert found["verdict"] == "conditional"
    assert "note is not None" in found["reasons"][0]
    assert "x is not None" not in found["reasons"][0]
    assert judged("without_none", "2*x", box={"x": [1, 2], "note": 1})["verdict"] == "verified"
    given = {"note": "none"}
    assert judged("without_none", "2*x", box={"x": [1, 2]}, given=given)["verdict"] == "verified"


def test_one_of_several_results(judged: Any) -> None:
    box = {"x": [3, 4], "y": [1, 2]}
    assert judged("parts", "x - y", part="[1]", box=box)["verdict"] == "verified"
    assert judged("parts", "parts_1 = x - y", box=box)["verdict"] == "verified"
    assert "say which one is meant" in judged("parts", "x - y", box=box)["reasons"][0]


PLANE = {"r[0]": [1, 2], "r[1]": [-1, 1], "mu": 1}


def test_a_formula_about_vectors(judged: Any) -> None:
    asked = {"box": PLANE, "shapes": {"r": 2}, "accept": ["c_library"]}
    found = judged(
        "pull", "a = -mu*r/norm(r)^3", **asked, relative_error=None, absolute_error=1e-14
    )
    assert found["verdict"] == "verified", found
    assert set(shown_scope(found["values"])) == {"r[0]", "r[1]", "mu"}
    assert found["values"]["correct_digits"] is None  # the second number can be 0
    found = judged("pull", "a = -mu*r/norm(r)^3", **asked)
    assert found["reasons"] == [
        "no bound for the rounding of pull_1: the result can be 0, where a relative error says "
        "nothing: state absolute_error"
    ]
    # one number of it, and a number that all of them make
    assert judged("pull", "a.x = -mu*r[0]/norm(r)^3", **asked)["verdict"] == "verified"
    found = judged("pull", "dot(a, r) = 0", **asked, relative_error=None, absolute_error=1)
    (row,) = found["values"]["counterexamples"]
    assert set(row["point"]) == {"r[0]", "r[1]", "mu"}


def test_a_number_that_the_function_forgets(judged: Any) -> None:
    found = judged("forgets", "U = -mu/norm(r)", box=PLANE, shapes={"r": 2}, accept=["c_library"])
    assert "it is not U = -mu/norm(r): at " in found["reasons"][0]
    (row,) = found["values"]["counterexamples"]
    assert set(row["point"]) == {"r[0]", "r[1]", "mu"}


@pytest.mark.parametrize("shapes", [{"r": 0}, {"r": True}, {"r": "2"}, {"r": [2, 2, 2]}, {"r": 99}])
def test_a_length_is_a_small_whole_number(judged: Any, shapes: Any) -> None:
    found = judged("pull", "a = r", box=PLANE, shapes=shapes)
    assert found["verdict"] == "invalid"
    assert "is a length such as 3, or two of them such as [3, 3]" in found["reasons"][0]


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"function": "lib.perod"}, "did you mean lib.period"),
        ({"box": {"b": [1, 2]}}, "box: b is no argument of period; its arguments: a, mu"),
        ({"box": {"mu": 1}}, "say between which numbers a can lie"),
        ({"formula": "2*pi*sqrt(b^3/mu)"}, "it returns"),
        ({"formula": "2*pi*sqrt("}, "2*pi*sqrt("),
        ({"function": "lib.looked_up", "formula": "x", "box": {"x": [1, 2]}}, "is not read"),
    ],
)
def test_what_cannot_be_asked(judged: Any, fields: dict[str, Any], reason: str) -> None:
    asked = {"function": "period", "formula": "2*pi*sqrt(a^3/mu)", "box": {"a": [1, 2]}, **fields}
    found = judged(**asked)
    if reason == "it returns":  # b can only be what is returned, and that is another number
        assert found["verdict"] == "not_verified"
        return
    assert found["verdict"] == "not_verified"
    assert any(reason in said for said in found["reasons"]), found["reasons"]


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"box": {}}, "box names 1 to 24 inputs"),
        ({"box": {"x": [1, 2, 3]}}, "box.x is a number or [low, high]"),
        ({"box": {"x": [2, 1]}}, "box.x: 2 is above 1"),
        ({"box": {"x": ["a", 1]}}, "box.x must be a number"),
        ({"formula": ""}, "formula is a text"),
        ({"function": 3}, "function is a text"),
        ({"relative_error": None}, "state either relative_error or absolute_error"),
        ({"absolute_error": 1}, "state either relative_error or absolute_error"),
        ({"relative_error": 0}, "relative_error must be positive"),
        ({"accept": ["luck"]}, "accept names some of c_library, reading, where"),
        ({"accept": "c_library"}, "accept is a list"),
        ({"boxes": 0}, "boxes is a whole number"),
        ({"given": [1]}, "given sets arguments to a value"),
        ({"part": 1}, "part is a text"),
    ],
)
def test_a_study_that_says_nothing_clear(judged: Any, fields: dict[str, Any], reason: str) -> None:
    asked = {"function": "larger", "formula": "2*x", "box": {"x": [1, 2]}, **fields}
    found = judged(**asked)
    assert found["verdict"] == "invalid"
    assert reason in found["reasons"][0]


def test_without_the_source_nothing_is_shown() -> None:
    study = {
        "kind": "formula",
        "function": "lib.larger",
        "formula": "2*x",
        "box": {"x": [1, 2]},
        "relative_error": 1e-14,
    }
    found = check_study(encode(study))
    assert found["verdict"] == "not_verified"
    assert "the source of the function is needed" in found["reasons"][0]


# --- what a record may say -----------------------------------------------------------------------


def test_only_a_certified_bound_rests_on_it() -> None:
    assert fits("formula", "certified_numeric_bound", "certified_bound") is None
    assert fits("formula", "code_test", "none") is not None
    assert fits("formula", "formal_proof", "certified_bound") is not None


def test_a_record_cannot_say_more_than_was_shown(judged: Any) -> None:
    found = judged("period", "2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000]}, accept=["c_library"])
    earth = {"points": ["398600.4418"]}
    assert scope_misfit(found, {"a": {"interval": [7000, 9000]}, "mu": earth}) is None
    wide = scope_misfit(found, {"a": {"interval": [6400, 9000]}, "mu": earth})
    assert wide is not None
    assert "states more than that for a" in wide
    silent = scope_misfit(found, {"a": {"interval": [7000, 9000]}})
    assert silent == "it is shown for mu=398600.4418 only, and the record does not say so"
    other = scope_misfit(found, {"a": {"points": [7000]}, "mu": {"points": [1]}})
    assert other is not None
    assert "for mu" in other


def test_a_switch_is_part_of_what_was_shown(judged: Any) -> None:
    found = judged("scaled", "x", box={"x": [1, 2]})
    scope = {"x": {"interval": [1, 2]}, "units": {"set": ["km"]}, "twice": {"set": ["false"]}}
    assert scope_misfit(found, scope) is None
    assert "for units" in (scope_misfit(found, {**scope, "units": {"set": ["m"]}}) or "")
    del scope["twice"]
    assert "twice=false only" in (scope_misfit(found, scope) or "")


def test_the_claim_has_to_be_about_that_function(judged: Any) -> None:
    found = judged("larger", "2*x", box={"x": [1, 2]})
    assert other_function(found, ["lib.larger"]) is None
    assert other_function(found, ["lib"]) is None  # a class or a module that holds it
    said = other_function(found, ["lib.larg"])
    assert said == "the study is about lib.larger, and the claim is about lib.larg"


# --- in a test -----------------------------------------------------------------------------------


def test_the_helper_says_why_it_fails(sources: Sources, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(sources.config.root)
    values = prove_formula("lib.larger", "2*x", box={"x": (1, 2)}, relative_error=1e-15)
    assert values["bound_relative"] == 0.0  # doubling is exact
    with pytest.raises(AssertionError, match=r"lib\.larger: it is not 3\*x when x < 2: at x = "):
        prove_formula("lib.larger", "3*x", box={"x": (1, 2)}, relative_error=1e-15)
    with pytest.raises(ValueError, match="state either relative_error or absolute_error"):
        prove_formula("lib.larger", "2*x", box={"x": (1, 2)})
    with pytest.raises(ValueError, match="takes a function of the project"):
        prove_formula(3, "2*x", box={"x": (1, 2)}, relative_error=1e-15)  # type: ignore[arg-type]
    observe_study(
        "formula", function="lib.larger", formula="2*x", box={"x": [1, 2]}, relative_error=1
    )


def test_a_function_is_named_by_where_it_is_defined(monkeypatch: pytest.MonkeyPatch) -> None:
    from ykn.evidence import pytest_plugin

    seen = []
    monkeypatch.setattr(
        pytest_plugin,
        "check_study",
        lambda s, _: seen.append(s) or {"verdict": "invalid", "reasons": ["x"]},
    )
    with pytest.raises(ValueError, match="x"):
        prove_formula(math.hypot, "x", box={"x": 1}, relative_error=1)
    assert seen[0]["function"] == "math.hypot"
