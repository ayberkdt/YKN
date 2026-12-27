"""Objects of the project's classes where the source uses operators: what their methods say.

``p + q`` is what ``__add__`` gives, which need not be a sum. What a class does not say is asked for
or refused; an object is never taken for a number (V-180). Every function is run as well.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading.function import Reading, Way, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding import run
from ykn.rounding.program import Program

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "reading"
VALUES = {"p.x": 3.0, "p.y": 4.0, "q.x": 5.0, "q.y": 7.5, "k": 2.5, "x": 1.5}
VALUES |= {"pair.first": 3.0, "pair.second": 4.0}


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture(scope="module")
def samples() -> Iterator[ModuleType]:
    sys.path.insert(0, str(ROOT / "src"))
    yield importlib.import_module("samples.objects")
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def reading(sources: Sources, name: str) -> Reading:
    return read(sources.index, f"samples.objects.{name}")


def _taken(found: Reading, way: Way) -> bool:
    """Whether the values lead there; every condition is worked out in floats."""
    for condition in way.conditions:
        left, right = (
            run(Program(found.steps, step), VALUES)
            for step in (condition.test.left, condition.test.right)
        )
        holds = left < right if condition.test.relation == "<" else left == right
        if holds is not condition.test.holds:
            return False
    return True


FUNCTIONS = [
    "added",
    "added_from_the_right",
    "taken_away",
    "scaled",
    "divided",
    "raised",
    "product",
    "negated",
    "as_it_is",
    "size",
    "as_float",
    "smaller",
    "larger",
    "alike",
    "unlike",
    "first",
    "evaluated",
    "taken_apart",
    "gone_through",
    "counted",
    "inside",
    "there",
    "added_up",
    "made_here",
    "same_fields",
    "other_fields",
    "of_a_pair",
    "of_a_pair_made_here",
]


@pytest.mark.parametrize("name", FUNCTIONS)
def test_an_operator_does_what_the_class_says(
    sources: Sources, samples: ModuleType, name: str
) -> None:
    found = reading(sources, name)
    (way,) = (w for w in found.ways if _taken(found, w))
    given = {
        "p": samples.Odd(3.0, 4.0),
        "q": samples.Odd(5.0, 7.5),
        "k": 2.5,
        "pair": samples.Pair(3.0, 4.0),
    }
    expected = getattr(samples, name)(**{n: given[n] for n, _ in found.arguments})
    assert run(Program(found.steps, way.results[0].step), VALUES) == expected


def test_parts_of_a_result_that_are_no_numbers_have_a_word(sources: Sources) -> None:
    (way,) = reading(sources, "with_what_it_was_given").ways
    assert [(r.label, r.formula) for r in way.results] == [('["twice"]', "2*k")]
    assert way.others == (
        ('["of"]', "the object p"),
        ('["by"]', "math.sin"),
        ('["sure"]', "True"),
    )


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("plain_as_number", "p is an object of Plain and used as a number"),
        ("plain_as_sequence", "p is an object of Plain and used as a sequence"),
        ("plain_as_function", "p is an object of Plain and used as a function"),
        ("the_same_plain", "whether two objects are equal is not read"),
        ("largest", "p is an object of Odd and used as a number"),
    ],
)
def test_what_a_class_does_not_say_is_refused(sources: Sources, name: str, why: str) -> None:
    with pytest.raises(Unreadable) as caught:
        reading(sources, name)
    assert caught.value.reason.startswith(why)


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("with_weights", "WEIGHTS is changed after it is made"),
        ("with_what_was_used", r"USED\.append\(x\) may change something"),
        ("Law.known", "table is changed after it is made"),
    ],
)
def test_a_table_that_is_filled_somewhere_else(sources: Sources, name: str, why: str) -> None:
    """``WEIGHTS = {}`` does not say that there is nothing in it when the function runs."""
    with pytest.raises(Unreadable, match=why):
        reading(sources, name)


def test_a_table_that_nobody_changes(sources: Sources) -> None:
    (way,) = reading(sources, "with_powers").ways
    assert way.results[0].formula == "x + x^2"
    (way,) = reading(sources, "Law.from_the_start").ways
    assert way.results[0].formula == "2*x"


def test_a_constant_that_a_function_can_change(sources: Sources) -> None:
    """Its value is the one that the module gives it, and that is said."""
    (way,) = reading(sources, "with_mu").ways
    said = "MU has the value that its module gives it, which set_mu can change"
    assert [text for text, *_ in way.assumed] == [said]
    (way,) = reading(sources, "with_scale").ways
    assert way.assumed == ()


@pytest.mark.parametrize(
    "name",
    [
        "with_a_copy",
        "twice_through_a_list",
        "the_next_ones",
        "a_list_is_no_tuple",
        "an_iterator_is_true",
    ],
)
def test_lists_and_iterators_are_what_python_has(
    sources: Sources, samples: ModuleType, name: str
) -> None:
    found = reading(sources, name)
    (way,) = found.ways
    value = run(Program(found.steps, way.results[0].step), VALUES)
    assert value == getattr(samples, name)(1.5)


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("twice_through_a_zip", "an iterator is gone through again, and is empty by then"),
        ("twice_through_a_generator", "an iterator is gone through again, and is empty by then"),
        ("pairs_of_one_iterator", "an iterator is gone through again, and is empty by then"),
        ("through_another_name", "BASE is changed here, so the next call gives something else"),
    ],
)
def test_what_is_gone_after_the_first_use_is_not_read_twice(
    sources: Sources, name: str, why: str
) -> None:
    """The formula that somebody had in mind is not the one that the function computes."""
    with pytest.raises(Unreadable) as caught:
        reading(sources, name)
    assert caught.value.reason.startswith(why)
