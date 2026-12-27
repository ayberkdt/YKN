"""What is read from code with arrays is what NumPy does: views, stretching, whole numbers.

Until 27 December 2026 a part of an array was read as a copy, an array of whole numbers as one of
floats, and arguments such as ``axis=1`` were passed over in silence (ADR-0050). Each function in
``samples/views.py`` shows one thing that NumPy does; the random programs mix them.
"""

from __future__ import annotations

import ast
import importlib
import math
import random
import sys
import warnings
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.unit.test_reading_functions import ROOT, side_by_side

from ykn._core.config import ProjectConfig
from ykn.reading.function import read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable

CUT = "an array of whole numbers cuts off the fraction of what is put into it"
DTYPE = "numbers of another kind are asked for with dtype"
SHAPE = "is a number or an array is not known (say it with --shape x=3)"
#: What is not read, and why.
REFUSED = {
    "whole_array": CUT,
    "whole_like": CUT,
    "range_array": CUT,
    "full_of_whole": CUT,
    "whole_numbers": CUT,
    "in_place_whole_fails": "an array of whole numbers is changed by others",
    "full_like_whole": "numbers are cut to whole ones in an array of them",
    "as_type_whole": "numbers are cut to whole ones with astype",
    "rounded": "numbers are cut to whole ones with dtype",
    "half": DTYPE,
    "half_dtype": DTYPE,
    "shifted_eye": "numpy.eye is called with k=, which is not read",
    "wide_eye": "numpy.eye is called with M=, which is not read",
    "added": "numpy.array is called with ndmin=, which is not read",
    "ravel_view": "an array is changed of which NumPy may have made a copy (ravel or reshape)",
    "never_filled": "a number of numpy.empty that was never set",
    "norm_two_of_a_matrix": "a norm of another kind",
    "broadcast_fails": "arrays of different lengths are combined",
    "scalar_functions": "a is a sequence whose length is not known (say it with --shape a=3)",
    "helper_changes": "a part of something is changed",
    # one thing for numbers and another one for arrays
    "sum_of_something": f"whether x {SHAPE}",
    "dot_of_something": f"whether x {SHAPE}",
    "norm_of_something": f"whether x {SHAPE}",
    "at_of_something": "x is a sequence whose length is not known (say it with --shape x=3)",
    "hstacked": "a is a sequence whose length is not known (say it with --shape a=3)",
}
#: Formulas that show what was understood, also where there is no NumPy.
FORMULAS = {
    "view_of_a_slice": "5",
    "view_after": "7",
    "list_slice_is_a_copy": "b",
    "in_place_alias": "a + 1",
    "not_in_place": "a",
    "asarray_alias": "3",
    "array_copy": "a",
    "plus_is_a_copy": "a",
    "column_changed": "9",
    "transposed_changed": "9",
    "rows_copied": "a",
    "rows_of_a_list": "9",
    "swapped_rows": "b - 2*b",
    "overlapping": "b",
    "overlapping_in_place": "3 + b",
    "inner_of_matrices": "a*b + b",
    "vdot_of_matrices": "a*3 + b*a + b + 2",
    "product_of_a_matrix": "a*b*2*3",
    "cross_of_matrices": "1 - a*b",
    "broadcast_column": "b + 1",
    "stacked_apart": "3*b",
    "changed_part": "5",
    "kept_in_a_list": "a + 1 + 1 + 1",
    "copied_into_a_list": "a + 1",
    "picked": "1 + a",
    "picked_set": "b + 2*a",
    "in_place_whole": "2*a",
    "divided_whole": "0.5 + a",
    "new_axis": "b - a + 2*(a - b)",
    "axis_norm": "sqrt(2^2 + a^2 + b^2) + sqrt(a^2 + 2^2)",
    "quadratic": "(a*2 + b)*a + (a + b*3)*b",
    "grid": "(b - a)/4 + a + 2*b + a",
}
SAMPLES = [
    node.name
    for node in ast.parse((ROOT / "src/samples/views.py").read_text(encoding="utf-8")).body
    if isinstance(node, ast.FunctionDef)
]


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


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_what_cannot_be_told_is_not_read(sources: Sources, name: str) -> None:
    with pytest.raises(Unreadable) as caught:
        read(sources.index, f"samples.views.{name}")
    assert caught.value.reason == REFUSED[name]
    assert caught.value.line > 0


@pytest.mark.parametrize("name", sorted(FORMULAS))
def test_the_formula_shows_what_an_array_shares(sources: Sources, name: str) -> None:
    (way,) = read(sources.index, f"samples.views.{name}", inline=True).ways
    assert [result.formula for result in way.results] == [FORMULAS[name]]


def near(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9) or (math.isnan(a) and math.isnan(b))


@pytest.mark.parametrize("name", [n for n in SAMPLES if n not in REFUSED])
def test_numpy_does_the_same(sources: Sources, importable: None, name: str) -> None:
    pytest.importorskip("numpy")
    reading = read(sources.index, f"samples.views.{name}", inline=True)
    module = importlib.import_module("samples.views")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert side_by_side(reading, getattr(module, name), {}, near)


def test_a_function_that_stays_a_name_is_taken_not_to_change_what_it_gets(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    source = """import numpy as np
import elsewhere


def f(a, b):
    x = np.array([a, b])
    y = elsewhere.helper(x)
    return x[0]


def g(a, b, solve):
    x = np.array([a, b])
    return solve(x) + x[0]
"""
    (tmp_path / "src" / "m.py").write_text(source, encoding="utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path)).index
    (way,) = read(index, "m.g").ways
    assert ("solve does not change what it is given", 13, "src/m.py") in way.assumed


# --- programs that nobody wrote ---------------------------------------------------------------


class Programs:
    """Random programs with a few arrays, their parts and what changes them."""

    def __init__(self, seed: int) -> None:
        self.pick = random.Random(seed)
        self.numpy: Any = importlib.import_module("numpy")

    def program(self, name: str) -> str:
        self.shapes: dict[str, tuple[int, ...]] = {}
        self.lines: list[str] = []
        self.masks = 0
        for _ in range(self.pick.randrange(1, 3)):
            self.make()
        for _ in range(self.pick.randrange(2, 9)):
            known = [v for v, shape in self.shapes.items() if shape]
            value = self.pick.choice(known)
            step = self.pick.choices(self.STEPS, self.WEIGHTS)[0]
            step(self, value, self.shapes[value])
        body = "".join(f"    {line}\n" for line in self.lines)
        shown = ", ".join(f"{v}.tolist()" for v in self.shapes)
        return f"def {name}(a, b, c):\n{body}    return [{shown}]\n"

    def new(self, shape: tuple[int, ...], text: str) -> None:
        name = f"x{len(self.shapes)}"
        self.shapes[name] = shape
        self.lines.append(f"{name} = {text}")

    def worked_out(self, text: str, *names: str) -> tuple[int, ...] | None:
        """The shape that NumPy gives, or ``None`` where it refuses."""
        arrays = {name: self.numpy.empty(self.shapes[name]) for name in names}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", DeprecationWarning)
                shape: tuple[int, ...] = self.numpy.shape(eval(text, {"np": self.numpy, **arrays}))
        except (ValueError, IndexError, DeprecationWarning):
            return None
        return shape

    def number(self) -> str:
        numbers = ("a", "b", "c", "2.0", "0.5", "-1.0", "3", "1", "0", "a * b", "b - c")
        return self.pick.choice(numbers)

    def make(self) -> None:
        shape = self.pick.choice([(2,), (3,), (2, 2), (2, 3), (3, 2), (1, 3), (3, 1), (2, 1, 2)])

        def block(left: tuple[int, ...]) -> str:
            if not left:
                return self.number()
            return "[" + ", ".join(block(left[1:]) for _ in range(left[0])) + "]"

        texts = [f"np.zeros({shape})", f"np.ones({shape}) * {self.number()}"]
        texts += [f"np.full({shape}, {self.number()})", *[f"np.array({block(shape)})"] * 4]
        self.new(shape, self.pick.choice(texts))

    def index(self, shape: tuple[int, ...]) -> tuple[str, tuple[int, ...]]:
        """What stands between the brackets, and the shape that it leaves."""
        out = []
        for n in shape:
            places = [str(self.pick.randrange(-n, n))] * 4 + [":"] * 3
            places += [f"{self.pick.randrange(n)}:"] * 2 + ["::-1", "::2"]
            places.append(f":{self.pick.randrange(1, n + 1)}")
            out.append(self.pick.choice(places))
        while len(out) > 1 and out[-1] == ":" and self.pick.random() < 0.5:
            out.pop()
        if self.pick.random() < 0.08:
            out.insert(self.pick.randrange(len(out) + 1), "None")
        text = ", ".join(out)
        return text, eval(f"np.empty({shape})[{text}]", {"np": self.numpy}).shape

    def operand(self, shape: tuple[int, ...]) -> str:
        """Something that can be stretched to a shape."""

        def fits(small: tuple[int, ...]) -> bool:
            try:
                return bool(self.numpy.broadcast_shapes(small, shape) == shape)
            except ValueError:
                return False

        known = [v for v, own in self.shapes.items() if fits(own)]
        if known and self.pick.random() < 0.6:
            return self.pick.choice(known)
        value = self.pick.choice([v for v, own in self.shapes.items() if own])
        text, left = self.index(self.shapes[value])
        return f"{value}[{text}]" if fits(left) and self.pick.random() < 0.5 else self.number()

    def part(self, value: str, shape: tuple[int, ...]) -> None:
        text, left = self.index(shape)
        if left:
            self.new(left, f"{value}[{text}]")

    def same(self, value: str, shape: tuple[int, ...]) -> None:
        texts = [value, f"np.asarray({value})", f"np.array({value})", f"{value}.copy()"]
        self.new(shape, self.pick.choice([*texts, f"+{value}"]))

    def turned(self, value: str, shape: tuple[int, ...]) -> None:
        self.new(shape[::-1], f"{value}.T")

    def reshaped(self, value: str, shape: tuple[int, ...]) -> None:
        n = math.prod(shape)
        texts = [f"{value}.ravel()", f"{value}.flatten()", f"{value}.reshape(-1)"]
        row = self.pick.random() < 0.5
        self.new((n,), self.pick.choice(texts)) if row else self.new(
            (n, 1), f"{value}.reshape(-1, 1)"
        )

    def put(self, value: str, shape: tuple[int, ...]) -> None:
        text, left = self.index(shape)
        sign = self.pick.choice(["=", "=", "+=", "*=", "-="])
        self.lines.append(f"{value}[{text}] {sign} {self.operand(left)}")

    def changed(self, value: str, shape: tuple[int, ...]) -> None:
        self.lines.append(f"{value} {self.pick.choice(['+=', '*=', '-='])} {self.operand(shape)}")

    def reckoned(self, value: str, shape: tuple[int, ...]) -> None:
        other = self.operand(shape)
        texts = [f"{value} + {other}", f"{other} - {value}", f"{value} * {other}", f"{value}**2"]
        texts += [f"np.maximum({value}, {other})", f"np.abs({value})", f"-{value}", f"{value} / 2"]
        self.new(shape, self.pick.choice(texts))

    def reduced(self, value: str, shape: tuple[int, ...]) -> None:
        function = self.pick.choice(["sum", "max", "min", "mean", "prod", "linalg.norm"])
        if len(shape) == 1:
            self.new((1,), f"np.array([np.{function}({value})])")
            return
        axis = self.pick.randrange(-len(shape), len(shape))
        text = f"np.{function}({value}, axis={axis})"
        self.new(self.worked_out(text, value) or (), text)

    def joined(self, value: str, shape: tuple[int, ...]) -> None:
        other = self.pick.choice([v for v, own in self.shapes.items() if len(own) == len(shape)])
        how = self.pick.choice(["concatenate", "stack", "hstack", "vstack"])
        axis = f", axis={self.pick.randrange(-len(shape), len(shape))}"
        text = f"np.{how}([{value}, {other}]{axis if how in ('concatenate', 'stack') else ''})"
        if (left := self.worked_out(text, value, other)) is not None:
            self.new(left, text)

    def multiplied(self, value: str, shape: tuple[int, ...]) -> None:
        other = self.pick.choice([v for v, own in self.shapes.items() if own])
        how = self.pick.choice(["matmul", "dot", "inner", "outer", "vdot", "cross"])
        text = f"np.{how}({value}, {other})"
        if (left := self.worked_out(text, value, other)) is not None:
            self.new(left or (1,), text if left else f"np.array([{text}])")

    def masked(self, value: str, shape: tuple[int, ...]) -> None:
        if len(shape) == 1 and not self.masks:  # each number that is asked doubles the ways
            self.masks = 1
            texts = [f"{value}[{value} > 0.5] = {self.number()}"]
            texts.append(f"{value}[{value} < 0] += {self.number()}")
            self.lines.append(self.pick.choice(texts))

    STEPS: tuple[Callable[[Any, str, tuple[int, ...]], None], ...] = (
        part,
        same,
        turned,
        reshaped,
        put,
        changed,
        reckoned,
        reduced,
        joined,
        multiplied,
        masked,
    )
    WEIGHTS = (22, 6, 6, 4, 20, 10, 10, 9, 6, 5, 3)


@pytest.mark.parametrize("seed", range(6))
def test_random_programs(tmp_path: Path, seed: int) -> None:
    """Views of views, numbers that are put in later, sums along axes: all as NumPy has it."""
    pytest.importorskip("numpy")
    programs = Programs(seed)
    texts = {f"f{i}": programs.program(f"f{i}") for i in range(60)}
    (tmp_path / "src").mkdir()
    whole = "import numpy as np\n\n\n" + "\n\n".join(texts.values())
    (tmp_path / "src" / "many.py").write_text(whole, encoding="utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path)).index
    space: dict[str, Any] = {}
    exec(compile(whole, "many.py", "exec"), space)
    met = 0
    for name, text in texts.items():
        try:
            reading = read(index, f"many.{name}", inline=True)
        except Unreadable as error:
            if not any(known in error.reason for known in ("whole numbers", "ravel", "two dim")):
                raise AssertionError(f"{text}\n{error}") from None
            continue
        if any(way.others for way in reading.ways):
            continue  # a part of what is returned is not read, and says so
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                side_by_side(reading, space[name], {}, near)
            except AssertionError as error:
                raise AssertionError(f"{text}\n{error}") from None
        met += 1
    assert met > 40
