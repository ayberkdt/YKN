"""An argument that chooses between ways: a member of an enumeration, a function, a type, a text.

Nobody can tell from the source which one is meant. A default says it, or ``known`` does. Without
either, ``ykn read`` asks; it does not take the argument for a number that is none of them, which
would be one of the ways in silence (V-180). Every way that is read is run in Python as well.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading.function import Reading, read
from ykn.reading.project import Sources
from ykn.reading.values import Named, Unreadable, Word, said_with
from ykn.rounding import run
from ykn.rounding.program import Program

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "reading"


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture(scope="module")
def choices() -> Iterator[ModuleType]:
    sys.path.insert(0, str(ROOT / "src"))
    yield importlib.import_module("samples.choices")
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def reading(sources: Sources, name: str, **options: Any) -> Reading:
    return read(sources.index, f"samples.choices.{name}", **options)


def worked_out(found: Reading, x: float) -> float:
    """What the only way gives in floats, step by step as it was read."""
    (way,) = found.ways
    assert [text for text, *_ in way.assumed if "None" not in text] == []
    return run(Program(found.steps, way.results[0].step), {name: x for _, name in found.inputs})


@pytest.mark.parametrize(
    ("name", "default"),
    [
        ("by_the_same_member", "Mode.EXACT"),
        ("by_a_member_of_the_module", "STANDARD"),
        ("by_its_value", "Mode.EXACT"),
        ("by_what_it_has", "Mode.EXACT"),
        ("by_another_name", "Mode.QUICK"),
        ("from_a_text", "'fast'"),
        ("by_table", "Mode.FAST"),
        ("by_phase", "Phase.SECOND"),
        ("by_unit", "Unit.KILOMETRE"),
        ("by_level", "Level.HIGH"),
        ("of_body", "Body.EARTH"),
        ("of_function", "cauchy"),
        ("by_order", "4"),
        ("through_a_table", "4"),
        ("or_nothing", "3"),
        ("by_two", "1 2"),
    ],
)
def test_a_default_takes_the_way_that_python_takes(
    sources: Sources, choices: ModuleType, name: str, default: str
) -> None:
    found = reading(sources, name)
    assert [text for _, text in found.defaults] == default.split(" ")
    for x in (0.75, 1.5, 3.0):
        assert worked_out(found, x) == getattr(choices, name)(x)


@pytest.mark.parametrize(
    ("name", "argument", "said"),
    [
        ("by_member", "mode", ["Mode.FAST", "Mode.EXACT", "Mode.QUICK"]),
        ("by_the_same_member", "mode", ["Mode.FAST", "Mode.THIRD"]),
        ("by_one_of_the_members", "mode", ["Mode.EXACT", "Mode.THIRD"]),
        ("by_what_it_has", "mode", ["Mode.EXACT"]),
        ("by_table", "mode", ["Mode.EXACT", "Mode.THIRD"]),
        ("by_phase", "phase", ["Phase.FIRST", "Phase.SECOND"]),
        ("of_body", "body", ["Body.MOON"]),
        ("by_function", "kernel", ["gaussian", "cauchy"]),
        ("of_function", "kernel", ["gaussian", "cauchy"]),
        ("by_type", "kind", ["float", "int"]),
        ("by_flag", "flag", ["True", "False"]),
        ("by_no_flag", "flag", ["True", "False"]),
        ("by_case", "way", ["Mode.EXACT", "Mode.FAST", "None"]),
        ("by_number", "n", ["1", "2", "3"]),
        ("by_unit", "unit", ["Unit.METRE", "Unit.KILOMETRE"]),
        ("by_level", "level", ["Level.LOW", "Level.HIGH"]),
        ("by_the_same_level", "level", ["Level.LOW", "Level.HIGH"]),
        ("of_what_it_is", "unit", ["Unit.METRE", "Level.HIGH", "Mode.FAST"]),
        ("by_order", "order", ["2", "4"]),
        ("or_nothing", "order", ["1", "2", "5"]),
    ],
)
def test_what_was_said_takes_the_way_that_python_takes(
    sources: Sources, choices: ModuleType, name: str, argument: str, said: list[str]
) -> None:
    """``--with mode=Mode.FAST``: the text is what the module calls it."""
    for text in said:
        meant = eval(text, vars(choices))
        known = text if hasattr(meant, "__name__") or "." in text else meant
        found = reading(sources, name, known={argument: known})
        assert dict(found.given) == {argument: text}
        for x in (0.75, 1.5):
            assert worked_out(found, x) == getattr(choices, name)(x, meant), text


@pytest.mark.parametrize(
    ("name", "argument", "said"),
    [
        ("from_a_text", "mode", ["fast", "third"]),
        ("by_name", "mode", ["FAST", "EXACT", "QUICK"]),
        ("by_unit", "unit", ["m", "km"]),
        ("by_case", "way", ["fast", "quick", "half", "other"]),
        ("by_its_start", "way", ["fast", "slow"]),
    ],
)
def test_a_text_that_was_said_is_a_text(
    sources: Sources, choices: ModuleType, name: str, argument: str, said: list[str]
) -> None:
    for text in said:
        found = reading(sources, name, known={argument: text})
        assert dict(found.given) == {argument: repr(text)}
        assert worked_out(found, 1.5) == getattr(choices, name)(1.5, text), text


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("by_member", "mode is compared with Mode.FAST (say which one with --with mode=Mode.FAST)"),
        ("by_one_of_the_members", "mode is compared with Mode.FAST (say which one with --with"),
        ("by_name", "mode is the key of a dictionary (say which one with --with mode=FAST)"),
        ("by_function", "kernel is compared with gaussian (say which one with --with kernel=gau"),
        ("by_type", "kind is compared with float (say which one with --with kind=float)"),
        ("by_flag", "flag is compared with True (say which one with --with flag=True)"),
        ("by_no_flag", "flag is compared with False (say which one with --with flag=False)"),
        ("by_bytes", "way is compared with a text (say which one with --with way=b'fast')"),
        ("by_its_start", "way is a text (say which one with --with way=...)"),
        ("by_case", "way is compared with a text (say which one with --with way=fast)"),
        ("the_same", "whether two things are the same object is not read"),
        ("Law.spread", "self.kind is compared with a text (say which one with --with self.kind="),
    ],
)
def test_a_choice_that_nobody_made_is_asked_for(sources: Sources, name: str, why: str) -> None:
    with pytest.raises(Unreadable) as caught:
        reading(sources, name)
    assert caught.value.reason.startswith(why)
    assert caught.value.line


def test_an_argument_that_has_to_be_a_function(sources: Sources, choices: ModuleType) -> None:
    """It is taken for a number, and where the source refuses that, for a function."""
    (only,) = reading(sources, "of_a_function_that_is_given").ways
    assert only.results[0].formula == "2*kernel(x)"
    assert "kernel is a function" in [text for text, *_ in only.assumed]
    (only,) = reading(sources, "of_a_function_or_a_number").ways
    assert only.results[0].formula == "2*kernel"
    assert [text for text, *_ in only.assumed] == ["kernel is a number"]
    for name in ("of_a_function_that_is_given", "of_a_function_or_a_number"):
        found = reading(sources, name, known={"kernel": "gaussian"})
        assert worked_out(found, 1.5) == getattr(choices, name)(1.5, choices.gaussian)


def test_whole_numbers_stay_whole(sources: Sources) -> None:
    """A sum of ints is one, and the class says that both of these are."""
    (only,) = reading(sources, "Steps.count").ways
    assert only.results[0].formula == "last - first + max(first, 1)"
    said = dict.fromkeys(text for text, *_ in only.assumed)
    assert list(said) == ["self.first is an int", "self.last is an int"]


def test_what_the_classes_below_have_to_give_is_an_input(sources: Sources) -> None:
    """A method without a body returns None only where nobody has written the real one."""
    (only,) = reading(sources, "of_a_shape").ways
    assert only.results[0].formula == "shape_sides*shape_area + around(x) + height()"


def test_a_class_that_goes_by_what_an_object_can_do(sources: Sources) -> None:
    """Whether an object counts as one is not known, so the guard is taken for granted."""
    (only,) = reading(sources, "of_what_has_sides").ways
    assert only.results[0].formula == "4*x"
    assert [text for text, *_ in only.assumed] == ["not (not isinstance(square, HasSides))"]


def test_a_guess_that_one_way_refuses(sources: Sources) -> None:
    """``n`` is a float, until a way ends because of that. Where none does, it stays one."""
    first, second = reading(sources, "only_after_a_choice").ways
    assert (first.results[0].formula, second.results[0].formula) == ("x", "x*n")
    assert "n is an int" in [text for text, *_ in second.assumed]
    (only,) = reading(sources, "for_both").ways
    assert only.results[0].formula == "x*n"
    assert [text for text, *_ in only.assumed] == ["n is a float"]


def test_what_is_refused_is_not_said_to_raise_for_everybody(sources: Sources) -> None:
    """Nobody can say what the argument is, and "raises ValueError" would be wrong of most."""
    with pytest.raises(Unreadable) as caught:
        reading(sources, "of_a_dictionary")
    assert caught.value.reason == (
        "it raises ValueError if table is a number, and what else it can be is not known"
    )
    assert caught.value.path == "src/samples/choices.py"


def test_an_argument_that_has_to_be_left_out(sources: Sources) -> None:
    (only,) = reading(sources, "without").ways
    assert only.results[0].formula == "2*x"
    assert [text for text, *_ in only.assumed] == ["mask is None"]


def test_an_argument_that_can_be_left_out(sources: Sources) -> None:
    """Where something is returned with it, the formula that uses it is the one that is shown."""
    first, second = reading(sources, "with_or_without").ways
    assert (first.raises, second.results[0].formula) == ("ValueError", "x*weight")
    assert [text for text, *_ in second.assumed] == ["weight is not None"]


def test_the_type_of_what_is_not_read_is_a_guess_as_well(sources: Sources) -> None:
    """A number is a float until that is refused. Anything else is not known at all."""
    (only,) = reading(sources, "of_something_that_is_made").ways
    assert only.results[0].formula == "made(x)*x"
    assert "what samples.choices.made returns is an int" in [text for text, *_ in only.assumed]
    (only,) = reading(sources, "of_both").ways
    assert only.results[0].formula == "x + made(x)"
    assert "what samples.choices.made returns is a float" in [text for text, *_ in only.assumed]
    (only,) = reading(sources, "of_a_list_that_is_made").ways
    assert "not (not isinstance(rows, list))" in [text for text, *_ in only.assumed]


def test_a_part_of_a_key_that_nobody_said(sources: Sources) -> None:
    """Whether the key is in the table is not known, and "no" would be a way in silence."""
    with pytest.raises(Unreadable) as caught:
        reading(sources, "by_two", free=["row"])
    said = "row is a part of the key of a dictionary (say which one with --with row=1)"
    assert caught.value.reason.startswith(said)


def test_a_member_that_is_not_there(sources: Sources) -> None:
    with pytest.raises(Unreadable, match="which member of Mode is meant is not known"):
        reading(sources, "from_a_text", known={"mode": "slow"})
    with pytest.raises(Unreadable, match=r"mode is a value of Mode \(say which one with --with mo"):
        reading(sources, "from_a_text", free=["mode"])


def test_an_attribute_that_was_said(sources: Sources, choices: ModuleType) -> None:
    """The answer to the request is the one that was asked for."""
    for kind in ("uniform", "normal"):
        found = reading(sources, "Law.spread", known={"self.kind": kind})
        assert worked_out(found, 1.5) == choices.Law(kind, 1.5).spread()


def test_whether_something_is_there(sources: Sources) -> None:
    """An object is true and an empty dictionary is not; neither is a number that can be 0."""
    (way,) = reading(sources, "of_a_law").ways
    assert way.results[0].formula == "law_width*x"
    for table, formula in (({}, "3*x"), ({"a": 1}, "2*x")):
        (way,) = reading(sources, "by_an_empty_table", known={"table": table}).ways
        assert way.results[0].formula == formula


def test_a_number_that_is_a_member_too(sources: Sources) -> None:
    """The members of an ``IntEnum`` are numbers, and every number can be asked about."""
    found = reading(sources, "by_level", free=["level"])
    assert [(w.when, w.results[0].formula) for w in found.ways] == [
        ("level > 1", "2*x"),
        ("level <= 1", "3*x"),
    ]


@pytest.mark.parametrize("options", [{"known": {"foo": 1}}, {"shapes": {"foo": [3]}}])
def test_a_name_that_is_no_argument_is_refused(sources: Sources, options: dict[str, Any]) -> None:
    """A slip in a name would else leave the default in place, and say nothing."""
    with pytest.raises(Unreadable, match="foo is no argument of it"):
        reading(sources, "of_body", **options)
    with pytest.raises(Unreadable, match=r"self\.kin is not looked at"):
        reading(sources, "Law.spread", known={"self.kind": "uniform", "self.kin": "uniform"})


def test_what_a_request_proposes_can_be_typed() -> None:
    """What stands after ``--with NAME=`` is read as Python where that is possible."""
    assert said_with("fast") == "fast"
    assert said_with("3") == "'3'"
    assert said_with("None") == "'None'"
    assert said_with(3) == "3"
    assert said_with(Named("member", "pk.m.Mode.FAST")) == "Mode.FAST"
    assert said_with(Named("project", "pk.m.gaussian")) == "gaussian"
    assert said_with(Named("external", "numpy.sin")) == "numpy.sin"


def test_a_word_names_what_the_module_means_by_it() -> None:
    word = Word("norm", Named("project", "pk.m.norm"))
    assert word.names(Named("project", "pk.m.norm"))
    assert not word.names(Named("external", "numpy.linalg.norm"))
    assert Word("FAST").names(Named("member", "pk.m.Mode.FAST"))
    assert not Word("AST").names(Named("member", "pk.m.Mode.FAST"))
