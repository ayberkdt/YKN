"""Lists whose length nobody says are read for a short one, and the answer says which (ADR-0050).

Until 27 December 2026 such a function was not read at all: the answer was ``x is a sequence whose
length is not known``, for two thousand functions of Uncertis.
"""

from __future__ import annotations

import importlib
import math
import random
import sys
import warnings
from collections.abc import Iterator, Mapping
from typing import Any

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.function import LENGTHS, Reading, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding.program import Program, run

MODULE = "samples.lengths"


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture
def importable() -> Iterator[None]:
    sys.path.insert(0, str(ROOT / "src"))
    yield
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


#: The length that comes out, and the first number that is returned.
READ: dict[str, tuple[dict[str, tuple[int, ...]], str]] = {
    "mean": ({"x": (3,)}, "(x_0 + x_1 + x_2)/3"),
    "variance": ({"x": (3,)}, "((x_0 - m)^2 + (x_1 - m)^2 + (x_2 - m)^2)/2"),
    "root_mean_square": (
        {"residuals": (3,)},
        "sqrt((residuals_0^2 + residuals_1^2 + residuals_2^2)/3)",
    ),
    "weighted": (
        {"weights": (3,), "values": (3,)},
        "(weights_0*values_0 + weights_1*values_1 + weights_2*values_2)"
        "/(weights_0 + weights_1 + weights_2)",
    ),
    "polynomial": (
        {"coefficients": (3,)},
        "(coefficients_2*x + coefficients_1)*x + coefficients_0",
    ),
    "largest": ({"x": (4,)}, "max(max(max(x_0, x_1), x_2), x_3)"),
    "middle": ({"x": (2,)}, "(x_0 + x_1)/2"),
    "centre": ({"points": (3,)}, "(points_0_0 + points_1_0 + points_2_0)/3"),
    "applied": ({"rows": (3, 3), "x": (3,)}, "rows_0_0*x_0 + rows_0_1*x_1 + rows_0_2*x_2"),
    "quadratic": (
        {"P": (3, 3), "x": (3,)},
        "(x_0*P_0_0 + x_1*P_1_0 + x_2*P_2_0)*x_0 + (x_0*P_0_1 + x_1*P_1_1 + x_2*P_2_1)*x_1"
        " + (x_0*P_0_2 + x_1*P_1_2 + x_2*P_2_2)*x_2",
    ),
    "predicted": (
        {"F": (3, 3), "P": (3, 3), "Q": (3, 3)},
        "(F_0_0*P_0_0 + F_0_1*P_1_0 + F_0_2*P_2_0)*F_0_0"
        " + (F_0_0*P_0_1 + F_0_1*P_1_1 + F_0_2*P_2_1)*F_0_1"
        " + (F_0_0*P_0_2 + F_0_1*P_1_2 + F_0_2*P_2_2)*F_0_2 + Q_0_0",
    ),
    "scatter": ({"rows": (3, 3)}, "(rows_0_0^2 + rows_1_0^2 + rows_2_0^2)/3"),
    "checked": ({"x": (3,)}, "x_0 + x_2"),
    "of_many": ({"x": (3,)}, "x_0*3"),
    "Sample.spread": (
        {"self.values": (3,)},
        "max(max(values_0, values_1), values_2) - min(min(values_0, values_1), values_2)",
    ),
}


@pytest.mark.parametrize("name", sorted(READ))
def test_a_length_that_nobody_says_is_tried(sources: Sources, name: str) -> None:
    reading = read(sources.index, f"{MODULE}.{name}", lengths=LENGTHS)
    lengths, formula = READ[name]
    assert dict(reading.lengthened) == lengths
    way = next(reading.returning())
    assert way.results[0].formula == formula
    said = {n: list(shape) for n, shape in lengths.items()}
    assert reading.to_dict()["read_with_lengths"] == said


@pytest.mark.parametrize("name", sorted(READ))
def test_without_leave_no_length_is_guessed(sources: Sources, name: str) -> None:
    """A proof has to say for which length it is one."""
    others = {
        "centre": "it returns no number",
        "checked": "an index that is not known",
        "of_many": "it raises TypeError if x is a number, and what else it can be is not known",
    }
    with pytest.raises(Unreadable) as caught:
        read(sources.index, f"{MODULE}.{name}")
    assert others.get(name, "--shape") in caught.value.reason


def _numbers(shape: tuple[int, ...], pick: random.Random) -> Any:
    if not shape:
        return pick.uniform(0.5, 4.0)
    return [_numbers(shape[1:], pick) for _ in range(shape[0])]


def _placed(name: str, value: Any) -> Iterator[tuple[str, float]]:
    if isinstance(value, list):
        for k, own in enumerate(value):
            yield from _placed(f"{name}[{k}]", own)
    else:
        yield name, value


def _given(reading: Reading, pick: random.Random) -> dict[str, Any]:
    """Arguments of the lengths that were read; a point has two numbers."""
    out = {}
    for name, _ in reading.arguments:
        shape = reading.lengthened.get(name, ())
        out[name] = _numbers((*shape, 2) if name == "points" else shape, pick)
    return out


def _flat(value: Any) -> list[float]:
    if isinstance(value, list | tuple):
        return [number for own in value for number in _flat(own)]
    return [float(value)]


@pytest.mark.parametrize("name", [n for n in sorted(READ) if "." not in n])
def test_the_function_gives_the_same_numbers(sources: Sources, importable: None, name: str) -> None:
    pytest.importorskip("numpy")
    from numpy import asarray

    reading = read(sources.index, f"{MODULE}.{name}", lengths=LENGTHS)
    function = getattr(importlib.import_module(MODULE), name)
    (way,) = [w for w in reading.returning()][:1]
    pick = random.Random(name)
    for _ in range(5):
        given = _given(reading, pick)
        values = dict(pair for n, v in given.items() for pair in _placed(n, v))
        arrays = name in ("quadratic", "predicted")
        got = function(**{n: asarray(v) if arrays else v for n, v in given.items()})
        got = _flat(got.tolist() if hasattr(got, "tolist") else got)
        ours = [run(Program(reading.steps, r.step).needed(), values) for r in way.results]
        assert len(got) == len(ours)
        assert all(math.isclose(a, b, rel_tol=1e-12) for a, b in zip(got, ours, strict=True))


def test_a_length_that_is_said_stays(sources: Sources) -> None:
    said = read(sources.index, f"{MODULE}.weighted", shapes={"values": (2,)}, lengths=LENGTHS)
    assert dict(said.lengthened) == {"weights": (2,)}
    assert len(said.inputs) == 4
    whole = read(sources.index, f"{MODULE}.mean", shapes={"x": (5,)}, lengths=LENGTHS)
    assert dict(whole.lengthened) == {}


@pytest.mark.parametrize(
    ("name", "says"),
    [
        ("keyed", 'table["x"] is a sequence whose length is not known (say it with --shape'),
        ("refused", "unknown name unknown_thing in samples.lengths"),
    ],
)
def test_what_no_length_helps_with(sources: Sources, name: str, says: str) -> None:
    with pytest.raises(Unreadable) as caught:
        read(sources.index, f"{MODULE}.{name}", lengths=LENGTHS)
    assert caught.value.reason.startswith(says)


def test_a_function_that_wants_another_length_only_raises(sources: Sources) -> None:
    reading = read(sources.index, f"{MODULE}.never", lengths=LENGTHS)
    assert [way.raises for way in reading.ways] == ["ValueError"]
    assert dict(reading.lengthened) == {"x": (3,)}


def test_why_one_length_is_not_read_says_more_than_that_another_one_raises(
    sources: Sources,
) -> None:
    with pytest.raises(Unreadable) as refused:
        read(sources.index, f"{MODULE}.compared", lengths=LENGTHS)
    assert refused.value.reason.startswith("more than 64 ways through the function, for x of")
    assert "length 3 (--shape x=... says another length)" in refused.value.reason
    shorter = read(sources.index, f"{MODULE}.compared", shapes={"x": (2,)})
    assert [way.raises for way in shorter.ways] == ["ValueError"]


def test_a_guess_takes_nothing_away(sources: Sources) -> None:
    """What is read without a length is still read where every guess leads to nothing."""
    found = read(sources.index, f"{MODULE}.handed_on", lengths=LENGTHS)
    (way,) = found.returning()
    assert not found.lengthened
    assert way.results[0].formula == "_picked(x, order)"


def test_an_argument_is_a_number_where_nothing_else_is_asked(sources: Sources) -> None:
    """One way adds up the numbers of ``x``, so it is a list on the other one as well."""
    reading = read(sources.index, f"{MODULE}.number_or_list", lengths=LENGTHS)
    assert dict(reading.lengthened) == {"x": (3,)}
    assert [way.results[0].formula for way in reading.returning()] == ["k", "x_0 + x_1 + x_2"]


def test_nothing_is_added_to_what_was_asked(sources: Sources) -> None:
    """The options of whoever asks are not changed by what is learnt."""
    shapes: Mapping[str, tuple[int, ...]] = {"weights": (3,)}
    read(sources.index, f"{MODULE}.weighted", shapes=shapes, lengths=LENGTHS)
    assert shapes == {"weights": (3,)}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        again = read(sources.index, f"{MODULE}.weighted", lengths=LENGTHS)
    assert set(again.lengthened) == {"values", "weights"}
