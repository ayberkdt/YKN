"""What an argument is, where the source asks: a text, an int, a number or an array.

An input is taken for a number. Where the source asks more than that, the answer is what a default
or an annotation says, or it is told as taken for granted, or somebody has to say it. It is never
silently a number that is no text, which would be another way through the function (V-180).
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
from ykn.reading.compare import compare
from ykn.reading.function import Reading, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding import run
from ykn.rounding.program import Program

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "reading"


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture
def kinds() -> Iterator[ModuleType]:
    pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "src"))
    yield importlib.import_module("samples.kinds")
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def reading(sources: Sources, name: str, **options: Any) -> Reading:
    return read(sources.index, f"samples.kinds.{name}", **options)


@pytest.mark.parametrize(
    ("name", "defaults", "formula"),
    [
        ("by_default", {"way": "'fast'"}, "2*x"),
        ("last_by_default", {"way": "'exact'"}, "3*x"),
        ("flag_by_default", {"rough": "True"}, "2*x"),
        ("number_by_default", {}, "x*rate"),
        ("function_by_default", {"turn": "math.sin"}, "2*sin(x)"),
        ("type_by_default", {"kind": "float"}, "x*2"),
    ],
)
def test_a_default_that_is_no_number_chooses_the_way(
    sources: Sources, name: str, defaults: dict[str, str], formula: str
) -> None:
    """It can be written as the name of a constant: ``way=FAST``."""
    found = reading(sources, name)
    (way,) = found.ways
    assert dict(found.defaults) == defaults
    assert [r.formula for r in way.results] == [formula]


def test_another_choice_is_another_way(sources: Sources) -> None:
    other = reading(sources, "by_default", known={"way": "exact"})
    assert [r.formula for w in other.ways for r in w.results] == ["3*x"]
    plain = reading(sources, "by_default")
    (same,) = compare(plain, "y = 2*x")
    (apart,) = compare(plain, "y = 3*x")
    assert (same.verdict, apart.verdict) == ("same", "differs")


@pytest.mark.parametrize(
    ("name", "taken", "formulas"),
    [
        ("triangle", ["n is an int"], ["", "n*(n + 1)/2"]),
        ("annotated", ["n is an int"], ["n*x"]),
        ("of_type", ["n is an int"], ["x + n"]),
        ("of_either", [], ["2*x"]),
        ("of_float", ["x is a float"], ["2*x"]),
        ("of_dimension", ["x is a number"], ["2*x"]),
        ("of_shape", ["x is a number"], ["x"]),
    ],
)
def test_what_the_source_asks_is_told(
    sources: Sources, name: str, taken: list[str], formulas: list[str]
) -> None:
    found = reading(sources, name)
    assert [w.results[0].formula if w.results else "" for w in found.ways] == formulas
    assert list(dict.fromkeys(t for w in found.ways for t, *_ in w.assumed)) == taken


def test_questions_about_known_values_are_answered_as_python_does(
    sources: Sources, kinds: ModuleType
) -> None:
    for box in ((1, 2), [1, 2]):
        found = reading(sources, "of_values", known={"n": 3, "box": box})
        (way,) = found.ways
        value = run(Program(found.steps, way.results[0].step), {"x": 0.5})
        assert value == kinds.of_values(0.5, n=3, box=box)


@pytest.mark.parametrize(
    ("name", "formula"),
    [
        ("turns_of", "sqrt(orbit_mu/orbit_a^3)*t/(2*pi)"),
        ("energy_of", "-orbit_mu/(2*orbit_a)"),
    ],
)
def test_an_argument_can_be_an_object_of_the_project(
    sources: Sources, name: str, formula: str
) -> None:
    """Its class stands at the argument, or the function accepts nothing else."""
    (way,) = reading(sources, name).ways
    assert [r.formula for r in way.results] == [formula]


def test_the_classes_above_a_class_are_read_and_those_below_not_guessed(sources: Sources) -> None:
    (way,) = reading(sources, "Round.area").ways
    assert [r.formula for r in way.results] == ["r^2"]
    with pytest.raises(Unreadable, match="which classes an object has is not read"):
        reading(sources, "area_of")


def test_a_number_has_no_shape(sources: Sources, kinds: ModuleType) -> None:
    """``numpy.zeros(angle.shape + (2, 2))`` is one matrix for one angle."""
    found = reading(sources, "angle_matrix")
    (way,) = found.ways
    assert [text for text, *_ in way.assumed] == ["angle is a number"]
    for angle in (0.0, 0.3, -2.0):
        real = [float(v) for v in kinds.angle_matrix(angle).ravel()]
        read_ = [run(Program(found.steps, r.step), {"angle": angle}) for r in way.results]
        assert read_ == real


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("by_text", "way is compared with a text (say which one with --with way=fast)"),
        ("by_one_of", "way is compared with a text (say which one with --with way=fast)"),
        ("by_small_letters", "way is a text (say which one with --with way=fast)"),
        ("by_key", "way is the key of a dictionary (say which one with --with way=fast)"),
        ("total", "r is a sequence whose length is not known (say it with --shape r=3)"),
        ("size", "x is a sequence whose length is not known (say it with --shape x=3)"),
        ("of_vector", "r is a sequence whose length is not known (say it with --shape r=3)"),
        ("longest", "values is a sequence whose length is not known (say it with --shape"),
        ("spelled", "text is a text (say which one with --with text=...)"),
        ("known_word", "word is the key of a dictionary (say which one with --with word=one)"),
    ],
)
def test_what_has_to_be_said_is_asked_for(sources: Sources, name: str, why: str) -> None:
    with pytest.raises(Unreadable) as caught:
        reading(sources, name)
    assert caught.value.reason.startswith(why)


@pytest.mark.parametrize("name", ["by_text", "by_one_of", "by_small_letters", "by_key"])
def test_what_was_said_is_read(sources: Sources, kinds: ModuleType, name: str) -> None:
    for way in ("fast", "exact"):
        found = reading(sources, name, known={"way": way})
        (only,) = found.ways
        value = run(Program(found.steps, only.results[0].step), {"x": 1.5})
        assert value == getattr(kinds, name)(1.5, way)


def test_only_the_call_that_is_given_something_unread_is_left_out(sources: Sources) -> None:
    """The same function is followed where it is given a number."""
    found = reading(sources, "mean_and_limit")
    (only,) = (way for way in found.ways if not way.raises)
    assert [(r.label, r.formula) for r in only.results] == [("[1]", "limit")]
    assert only.when == "limit > 0"
    assert only.others[0][0] == "[0]"
    assert "say it with --shape values=3" in only.others[0][1]
    assert not found.apart


def test_what_is_asked_about_none_is_said(sources: Sources) -> None:
    """An input, and what a function returns that stays a name, are taken to be something else."""
    (only,) = reading(sources, "without_none").ways
    assert only.results[0].formula == "2*x"
    assert [text for text, *_ in only.assumed] == ["x is not None"]
    found = reading(sources, "ends_of")
    (only,) = found.ways
    assert [r.formula for r in only.results] == ["-half_width(kind)", "half_width(kind)"]
    assert "samples.kinds.half_width does not return None" in [t for t, *_ in only.assumed]


def test_an_argument_that_is_said_to_be_a_number_is_no_text(sources: Sources) -> None:
    found = reading(sources, "by_text", free=["way"])
    assert [r.formula for w in found.ways for r in w.results] == ["3*x"]


def test_a_table_is_read_as_ranges(sources: Sources) -> None:
    found = reading(sources, "table")
    assert [w.when for w in found.ways] == [
        "x = 1",
        "x < 1",
        "x = 2",
        "1 < x < 2",
        "x = 4",
        "2 < x < 4",
        "x > 4",
    ]
    assert [w.results[0].formula for w in found.ways] == ["5", "2.5", "7", "3.5", "8", "4", "9"]
