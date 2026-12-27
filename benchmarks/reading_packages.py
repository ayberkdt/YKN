"""What `ykn read` finds in published packages, next to what their functions return.

    python benchmarks/reading_packages.py fluids ht chemicals hapsira.core skyfield filterpy

The packages have to be installed; this script runs their functions. Every public function of a
module is read from the source. Then it is called with the arguments of the first example in its
own documentation and with 29 variations of them, or, without an example, with thirty random
arguments. The formula that was read is worked out for the same arguments in sixty digits.

Two numbers agree when they differ by less than 1e-9 of the larger one, or by less than 1e-14 of the
largest number that the function returns: so much floats leave of a zero. What is farther apart is
listed. It is an error of the reader, or floats have lost that many digits.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import importlib
import inspect
import io
import json
import math
import random
import re
import shutil
import signal
import sys
import tempfile
import warnings
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np

from ykn._core.config import ProjectConfig
from ykn.reading.function import Condition, Reading, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding.program import Program, exactly

POINTS: Final = 30
NEAR: Final = 1e-9
OF_ZERO: Final = 1e-14
SECONDS: Final = 20
_LENGTH = re.compile(r"([\w.]+) is a sequence whose length is not known")
#: What the reasons have in common: names and numbers are left out.
_NAMES = re.compile(r"'[^']*'|\([^)]*\)|\d+|[\w.]+\.[\w.]+")


class Slow(BaseException):
    """A function took longer than :data:`SECONDS`."""


def _ring(*_: object) -> None:
    raise Slow


def example(function: Callable[..., Any]) -> dict[str, Any] | None:
    """The arguments of the first call of the function in its own documentation."""
    signature = inspect.signature(function)
    for found in re.finditer(r"^\s*>>> (.*(?:\n\s*\.\.\. .*)*)", function.__doc__ or "", re.M):
        try:
            tree = ast.parse(re.sub(r"\n\s*\.\.\. ?", "\n", found.group(1)))
        except SyntaxError:
            continue
        for node in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
            if getattr(node.func, "id", getattr(node.func, "attr", "")) != function.__name__:
                continue
            with contextlib.suppress(ValueError, TypeError):
                values = [ast.literal_eval(argument) for argument in node.args]
                named = {k.arg: ast.literal_eval(k.value) for k in node.keywords if k.arg}
                return dict(signature.bind(*values, **named).arguments)
    return None


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _shape(value: object) -> tuple[int, ...] | None:
    """The shape of a list of numbers, or of rows of numbers."""
    if not isinstance(value, list | tuple) or not value:
        return None
    if all(map(_number, value)):
        return (len(value),)
    rows = {_shape(row) for row in value}
    row = rows.pop()
    return (len(value), *row) if not rows and row is not None and len(row) == 1 else None


def found_in(source: Sources, symbol: str, own: Mapping[str, Any] | None, signature: Any) -> Any:
    """The reading of a function, for its example or with a guess for the length of its arrays."""
    given = own or {}
    shapes = {k: shape for k, v in given.items() if (shape := _shape(v)) is not None}
    options: dict[str, Any] = {
        "known": {
            k: v for k, v in given.items() if not _number(v) and not isinstance(v, list | tuple)
        },
        "free": [
            k for k, v in given.items() if _number(v) and signature.parameters[k].default is None
        ],
    }
    for _ in range(12):
        try:
            return read(source.index, symbol, shapes=shapes, inline=True, **options), shapes
        except Unreadable as error:
            array = _LENGTH.match(error.reason)
            if own is not None or array is None or array[1] in shapes:
                raise
            shapes[array[1]] = (6,) if array[1] in ("state", "u_", "u0", "x0") else (3,)
    raise Unreadable("too many arrays of unknown length")


def arguments(
    own: Mapping[str, Any] | None, shapes: Mapping[str, Sequence[int]], signature: Any, name: str
) -> Iterator[dict[str, Any]]:
    """The example and variations of its numbers, or random numbers of sizes near 1."""
    pick = random.Random(name)

    def varied(value: Any, first: bool) -> Any:
        if isinstance(value, list | tuple):
            return type(value)(varied(v, first) for v in value)
        if first or not _number(value) or (isinstance(value, int) and value < 20):
            return value
        return value * pick.uniform(0.6, 1.6)

    def one() -> float:
        return float(round(10 ** pick.uniform(-0.7, 0.7), 6))

    needed = [
        p.name
        for p in signature.parameters.values()
        if p.default is p.empty and p.kind in (0, 1, 3)
    ]
    for k in range(POINTS):
        if own is not None:
            yield {a: varied(v, k == 0) for a, v in own.items()}
        else:
            yield {
                a: np.array(
                    [pick.choice((-1, 1)) * one() for _ in range(math.prod(shapes[a]))]
                ).reshape(shapes[a])
                if a in shapes
                else one()
                for a in needed
            }


def _inputs(reading: Reading, values: Mapping[str, Any], signature: Any) -> dict[str, Fraction]:
    """The values by the names of the inputs: ``r[0]`` is a number of ``r``."""
    out: dict[str, Fraction] = {}
    for name, value in values.items():
        if _number(value):
            out[name] = Fraction(repr(value))
        elif isinstance(value, list | tuple | np.ndarray):
            array = np.asarray(value)
            if array.dtype.kind in "if":
                for place in np.ndindex(*array.shape):
                    index = "".join(f"[{i}]" for i in place)
                    out[name + index] = Fraction(repr(float(array[place])))
    for step in reading.steps:
        if step.op == "input" and step.name not in out:
            default = getattr(signature.parameters.get(step.name), "default", None)
            if _number(default):
                out[step.name] = Fraction(repr(default))
    return out


def _numbers(value: Any) -> list[float]:
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list | tuple):
        return [number for part in value for number in _numbers(part)]
    if isinstance(value, np.ndarray):
        return [number for part in value.ravel() for number in _numbers(part)]
    if isinstance(value, complex | np.complexfloating):
        return [math.nan]  # a root of a negative number, which has no value for the reader
    return [float(value)] if _number(value) or isinstance(value, np.generic) else []


def compared(
    reading: Reading, function: Callable[..., Any], values: Mapping[str, Any], signature: Any
) -> tuple[str, float, Any]:
    """``agrees``, ``apart`` or why the two could not be compared, with how far apart they are."""

    def at(step: int) -> float:
        return float(exactly(Program(reading.steps, step).needed(), point))

    def holds(condition: Condition) -> bool:
        test = condition.test
        sides = (
            exactly(Program(reading.steps, i).needed(), point) for i in (test.left, test.right)
        )
        left, right = sides
        return (left < right if test.relation == "<" else left == right) == test.holds

    point = _inputs(reading, values, signature)
    if any(s.op == "input" and s.name not in point for s in reading.steps):
        return "an input without a value", 0.0, None
    copies = {k: v.copy() if hasattr(v, "copy") else v for k, v in values.items()}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            real = function(**copies)
    except Exception as error:
        real = error
    try:
        (way,) = [w for w in reading.ways if all(map(holds, w.conditions))]
        found = [] if way.raises else [at(result.step) for result in way.results]
    except (ArithmeticError, LookupError, ValueError):
        return "the formula has no value there", 0.0, None
    if isinstance(real, Exception) or way.raises:
        if isinstance(real, Exception) and way.raises:
            return "agrees", 0.0, None
        return ("apart", math.inf, way.raises) if way.raises else ("it raises", 0.0, None)
    numbers = _numbers(real)
    if len(numbers) != len(found) or any(map(math.isnan, numbers)):
        return "another kind of result", 0.0, None
    pairs = list(zip(found, numbers, strict=True))
    small = OF_ZERO * max(map(abs, numbers), default=0.0)
    off = max(
        (abs(a - b) / max(abs(a), abs(b)) for a, b in pairs if abs(a - b) > small), default=0.0
    )
    return ("agrees" if off < NEAR else "apart"), off, (found[:3], numbers[:3])


def look_at(source: Sources, package: str, report: dict[str, Any]) -> None:
    """Read and run every public function of an installed package."""
    functions, points, reasons = Counter[str](), Counter[str](), Counter[str]()
    apart: dict[str, Any] = {}
    for symbol in (f.symbol for f in source.functions if f.symbol.startswith(package + ".")):
        module, _, name = symbol.rpartition(".")
        if any(part.startswith("_") or part == "tests" for part in symbol.split(".")):
            continue
        try:
            function = getattr(importlib.import_module(module), name)
        except Exception:
            functions["cannot be imported"] += 1
            continue
        function = getattr(function, "py_func", function)  # what numba compiled
        if not inspect.isfunction(function):
            continue
        signature, own = inspect.signature(function), example(function)
        signal.setitimer(signal.ITIMER_REAL, SECONDS)
        try:
            reading, shapes = found_in(source, symbol, own, signature)
            found = [
                compared(reading, function, values, signature)
                for values in arguments(own, shapes, signature, symbol)
            ]
        except Unreadable as error:
            functions["not read"] += 1
            reasons[_NAMES.sub("..", error.reason)] += 1
            continue
        except Slow:
            functions[f"more than {SECONDS} seconds"] += 1
            continue
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        kinds = Counter(kind for kind, _, _ in found)
        points.update(kinds)
        functions["apart" if kinds["apart"] else "agree" if kinds["agrees"] else "read"] += 1
        if kinds["apart"]:
            worst = max((f for f in found if f[0] == "apart"), key=lambda f: f[1])
            apart[symbol] = {
                "points": kinds["apart"],
                "most": worst[1],
                "read and run": worst[2],
            }
    report[package] = {
        "functions": dict(functions),
        "points": dict(points),
        "apart": apart,
        "reasons": dict(reasons.most_common()),
    }
    print(f"{package}: {dict(functions)}\n  points: {dict(points)}", flush=True)
    for symbol, row in apart.items():
        print(f"  apart: {symbol}: {row['points']} points, at most {row['most']:.1e}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("packages", nargs="+", metavar="PACKAGE")
    parser.add_argument("--output", type=Path, help="write the report as JSON")
    options = parser.parse_args()
    warnings.simplefilter("ignore")
    signal.signal(signal.SIGALRM, _ring)
    report: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as folder:
        # what is read is a copy of the source; what runs is what is installed
        for top in {package.partition(".")[0] for package in options.packages}:
            place = Path(str(importlib.import_module(top).__file__)).parent
            shutil.copytree(place, Path(folder, "src", top))
        source = Sources.of(ProjectConfig(root=Path(folder), roots=("src",)))
        for package in options.packages:
            look_at(source, package, report)
    if options.output is not None:
        options.output.write_text(json.dumps(report, indent=1, default=str) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
