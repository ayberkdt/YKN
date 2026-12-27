"""Functions that a library computes, whole numbers, and lists that an annotation describes.

What is read is held against what the functions return, and the decimals behind ``erf`` and
``gamma`` against identities here and against mpmath where that is installed (ADR-0050).
"""

from __future__ import annotations

import importlib
import math
import random
import sys
from collections.abc import Iterator
from decimal import Decimal, localcontext
from typing import Any

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.function import LENGTHS, Reading, read
from ykn.reading.interpreter import Interpreter
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding import prove
from ykn.rounding.program import Program, run
from ykn.rounding.special import SPECIAL, special

MODULE = "samples.special"


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture
def functions() -> Iterator[Any]:
    sys.path.insert(0, str(ROOT / "src"))
    yield importlib.import_module(MODULE)
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def values(reading: Reading, given: dict[str, float]) -> list[float]:
    (way,) = [way for way in reading.returning()]
    return [run(Program(reading.steps, r.step).needed(), given) for r in way.results]


#: The formula that is written, and numbers that the function can be given.
NUMBERS: dict[str, tuple[str, dict[str, tuple[float, float]]]] = {
    "tail": ("erfc(z/sqrt(2))/2", {"z": (-3, 6)}),
    "below": ("(1 + erf(z/sqrt(2)))/2", {"z": (-3, 3)}),
    "crossing": ("", {"threshold": (0, 9), "mean": (1, 4), "spread": (0.5, 2)}),
    "standard": ("", {"x": (0.1, 4)}),
    "weibull_mean": ("scale*gamma(1 + 1/shape)", {"shape": (0.7, 5), "scale": (1, 9)}),
    "log_beta": ("lgamma(a) + lgamma(b) - lgamma(a + b)", {"a": (0.2, 9), "b": (0.2, 9)}),
    "edge": ("cbrt(volume)", {"volume": (-30, 30)}),
    "failures": ("10*p^2*(1 - p)^3/6*6", {"p": (0.1, 0.9)}),
    "halved": ("x*0.125", {"x": (-3, 3)}),
}


@pytest.mark.parametrize("name", NUMBERS)
def test_the_function_gives_the_same_number(sources: Sources, functions: Any, name: str) -> None:
    formula, ranges = NUMBERS[name]
    reading = read(sources.index, f"{MODULE}.{name}")
    if formula:
        (way,) = reading.returning()
        assert way.results[0].formula == formula
    pick = random.Random(name)
    for _ in range(20):
        given = {own: pick.uniform(*between) for own, between in ranges.items()}
        got = getattr(functions, name)(**given)
        ours = values(reading, given)
        for one, two in zip(got if isinstance(got, tuple) else [got], ours, strict=True):
            assert math.isclose(one, two, rel_tol=1e-12, abs_tol=1e-15)


def test_a_quantile_stays_a_name(sources: Sources) -> None:
    """The library looks for it with a method of its own, so nothing is said about it."""
    reading = read(sources.index, f"{MODULE}.quantile")
    (way,) = reading.returning()
    assert way.results[0].formula == "mean + spread*inv_cdf(p)"


@pytest.mark.parametrize("name", ["tail", "weibull_mean", "edge"])
def test_no_bound_is_given_for_what_the_c_library_computes(sources: Sources, name: str) -> None:
    reading = read(sources.index, f"{MODULE}.{name}")
    (way,) = reading.returning()
    box = {step.name: (1.0, 2.0) for step in reading.steps if step.op == "input"}
    with pytest.raises(ValueError, match="how near the C library comes to"):
        prove(Program(reading.steps, way.results[0].step).needed(), box)


# --- decimals ------------------------------------------------------------------------------------


def test_identities() -> None:
    with localcontext(prec=60):
        near = Decimal("1e-48")
        for text in ("0.001", "0.4", "1", "2.75", "7", "8.99", "9.01", "14"):
            x = Decimal(text)
            assert abs(special("erf", x, 50) + special("erfc", x, 50) - 1) < near
            assert special("erf", -x, 50) == -special("erf", x, 50)
            step = special("gamma", x + 1, 50) / (x * special("gamma", x, 50))
            assert abs(step - 1) < near
            assert abs(special("lgamma", x, 50).exp() / special("gamma", x, 50) - 1) < near
            assert abs(special("cbrt", x, 50) ** 3 / x - 1) < near
            assert special("cbrt", -x, 50) == -special("cbrt", x, 50)
        for n in range(1, 25):
            assert abs(special("gamma", Decimal(n), 50) - math.factorial(n - 1)) < Decimal("1e-24")


@pytest.mark.parametrize("name", sorted(SPECIAL))
def test_the_same_as_the_c_library(name: str) -> None:
    pick = random.Random(name)
    for _ in range(60):
        x = pick.uniform(0.01, 12)
        ours = float(special(name, Decimal(x), 40))
        assert math.isclose(ours, getattr(math, name)(x), rel_tol=1e-13, abs_tol=1e-300)


@pytest.mark.parametrize("name", sorted(SPECIAL))
def test_the_same_as_mpmath(name: str) -> None:
    mpmath = pytest.importorskip("mpmath")
    theirs = {"lgamma": "loggamma"}.get(name, name)
    pick = random.Random(name)
    with mpmath.workdps(80), localcontext(prec=80):
        for k in range(40):
            x = Decimal(str(round(pick.uniform(0.001, 30 if k % 2 else 2), 6)))
            ours = special(name, x, 60)
            right = Decimal(mpmath.nstr(getattr(mpmath, theirs)(mpmath.mpf(str(x))), 75))
            assert abs(ours - right) <= abs(right) * Decimal("1e-58")


# --- lists ---------------------------------------------------------------------------------------

LISTS: dict[str, tuple[dict[str, tuple[int, ...]], str]] = {
    "total": ({"x": (3,)}, "x_0 + x_1 + x_2 + 3"),
    "first_of": ({"pairs": (3, 2)}, "(pairs_0_0 + pairs_1_0 + pairs_2_0)/3"),
    "both": ({"row": (2,)}, "k*row_0 + row_1"),
    "joined": ({"x": (3,), "y": (3,)}, "x_0 + x_1 + x_2 + y_0 + y_1 + y_2"),
}


@pytest.mark.parametrize("name", LISTS)
def test_an_annotation_says_what_a_list_is(sources: Sources, name: str) -> None:
    """``tuple[float, float]`` has two numbers, and ``x + y`` of two lists is one behind another."""
    reading = read(sources.index, f"{MODULE}.{name}", lengths=LENGTHS)
    lengths, formula = LISTS[name]
    assert dict(reading.lengthened) == lengths
    assert next(reading.returning()).results[0].formula == formula


def test_a_length_from_an_annotation_needs_leave(sources: Sources) -> None:
    with pytest.raises(Unreadable):
        read(sources.index, f"{MODULE}.total")


def test_twice_a_list(sources: Sources) -> None:
    """Twice an array has the double numbers, twice a list has the numbers twice; both is said."""
    reading = read(sources.index, f"{MODULE}.twice", lengths=LENGTHS)
    way = next(reading.returning())
    assert way.results[0].formula == "(2*x_0 + 2*x_1 + 2*x_2)/3"
    assert "x is an array and no list" in [text for text, _, _ in way.assumed]


def test_numbers_that_have_a_name(sources: Sources) -> None:
    """``n, k = 5, 2``: a docstring can speak of them."""
    (way,) = read(sources.index, f"{MODULE}.failures").returning()
    assert dict(way.numbers) == {"n": 5, "k": 2}


def test_defaults_that_are_numbers(sources: Sources) -> None:
    found = Interpreter(sources.index).default_numbers(f"{MODULE}.perhaps")
    assert dict(found) == {"k": 1}


# --- ways ----------------------------------------------------------------------------------------


def test_a_comparison_that_others_have_settled_is_no_question(sources: Sources) -> None:
    """``x <= 1`` holds where ``x < 0.5`` does; until 27 December 2026 that was two ways."""
    ways = read(sources.index, "samples.plain.settled").ways
    assert [(way.when, way.results[0].formula) for way in ways] == [
        ("x < 0.5", "x"),
        ("x >= 0.5", "3*x"),
    ]
    ways = read(sources.index, "samples.plain.outside").ways
    assert [(way.when, way.raises) for way in ways] == [
        ("0 < x < 1", ""),
        ("x >= 1", "ValueError"),
        ("x <= 0", "ValueError"),
    ]
