"""Rounding errors of the programs of FPBench, bounded by ``ykn.rounding`` (ADR-0049).

    git clone https://github.com/FPBench/FPBench     # MIT licence; the files stay outside
    python benchmarks/rounding_fpbench.py FPBench [--only doppler1 ...] [--boxes 2000]

Every program without a loop or a branch whose inputs have finite ranges is read from its FPCore
text. For each the script prints the bound that is proven for all inputs, the largest error seen at
random inputs, and, where Magron, Constantinides and Donaldson (arXiv:1507.03331, table II) give
them, the bound of FPTaylor with improved rounding and the largest error that they saw in ten
million samples. As in that table, inputs are real numbers that are rounded to floats.

A bound below the largest error seen would show a defect: the script then says so and ends with 1.
The numbers depend on nothing but the arguments; the times are those of the machine.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
import time
from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

from ykn.rounding import Builder, Program, exactly, prove, run

#: Table II of arXiv:1507.03331: FPTaylor with improved rounding, and the largest error seen.
PUBLISHED: Final = {
    "rigidBody1": (2.95e-13, 2.28e-13),
    "rigidBody2": (3.61e-11, 2.19e-11),
    "kepler0": (7.47e-14, 2.23e-14),
    "kepler1": (2.87e-13, 7.58e-14),
    "kepler2": (1.58e-12, 3.03e-13),
    "sine": (4.44e-16, 2.85e-16),
    "sineOrder3": (7.95e-16, 3.34e-16),
    "sqroot": (5.02e-16, 4.45e-16),
    "himmilbeau": (1.01e-12, 1.47e-13),
    "doppler1": (1.29e-13, 7.11e-14),
    "doppler2": (2.39e-13, 1.14e-13),
    "doppler3": (6.96e-14, 4.27e-14),
    "verhulst": (2.50e-16, 2.23e-16),
    "carbonGas": (7.77e-09, 4.11e-09),
    "predatorPrey": (1.60e-16, 1.47e-16),
    "turbine1": (1.67e-14, 1.07e-14),
    "turbine2": (2.01e-14, 1.43e-14),
    "turbine3": (9.58e-15, 5.33e-15),
    "jetEngine": (1.03e-11, 5.46e-12),
}
_OPS: Final = {"+": "add", "-": "subtract", "*": "multiply", "/": "divide"}
_FUNCTIONS: Final = {
    **{name: name for name in ("sqrt", "hypot", "atan2", "exp", "log", "sin", "cos", "tan")},
    **{name: name for name in ("asin", "acos", "atan", "sinh", "cosh", "tanh")},
    **{name: name for name in ("expm1", "log1p", "log2", "log10")},
    "fabs": "absolute",
    "fmax": "maximum",
    "fmin": "minimum",
}


class Skipped(Exception):
    """The program uses something that is not a list of operations."""


def expressions(text: str) -> Iterator[Any]:
    """The s-expressions of an FPCore file."""
    text = re.sub(r";[^\n]*", "", text)
    stack: list[list[Any]] = [[]]
    for token in re.findall(r'"[^"]*"|[()\[\]]|[^\s()\[\]"]+', text):
        if token in "([":
            stack.append([])
        elif token in ")]":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token)
    yield from stack[0]


def number(token: str) -> Fraction | None:
    try:
        return Fraction(token)
    except (ValueError, ZeroDivisionError):
        return None


def ranges(names: list[str], condition: Any) -> dict[str, tuple[float, float]]:
    """The box of a precondition; what it says beyond a box is left out."""
    low: dict[str, Fraction] = {}
    high: dict[str, Fraction] = {}

    def add(part: Any) -> None:
        if not isinstance(part, list) or not part:
            return
        if part[0] == "and":
            for inner in part[1:]:
                add(inner)
        elif part[0] in ("<", "<=", ">", ">="):
            chain = part[1:] if part[0] in ("<", "<=") else part[:0:-1]
            for a, b in pairwise(chain):
                if isinstance(a, list) or isinstance(b, list):
                    continue
                x, y = number(a), number(b)
                if x is not None and b in names:
                    low[b] = max(low.get(b, x), x)
                if y is not None and a in names:
                    high[a] = min(high.get(a, y), y)

    add(condition)
    if any(name not in low or name not in high for name in names):
        raise Skipped("no finite range")
    return {name: (float(low[name]), float(high[name])) for name in names}


def compiled(builder: Builder, tree: Any, names: dict[str, int]) -> int:
    if isinstance(tree, str):
        if tree in names:
            return names[tree]
        if tree in ("PI", "E"):
            return builder.constant(tree.lower())
        value = number(tree)
        if value is None:
            raise Skipped(f"{tree} is not known")
        return builder.number(value)
    head, *rest = tree
    if head in ("let", "let*"):
        inner = dict(names)
        for name, value in rest[0]:
            inner[name] = compiled(builder, value, inner if head == "let*" else names)
        return compiled(builder, rest[1], inner)
    if head == "!":  # an annotation, then the expression
        return compiled(builder, rest[-1], names)
    if head == "pow" and isinstance(rest[1], str) and number(rest[1]) is not None:
        exponent = number(rest[1])
        assert exponent is not None
        return builder.power(compiled(builder, rest[0], names), exponent)
    args = [compiled(builder, part, names) for part in rest] if head != "while" else []
    if head == "-" and len(args) == 1:
        return builder.apply("negate", args[0])
    if head in _OPS:
        out = args[0]
        for arg in args[1:]:
            out = builder.apply(_OPS[head], out, arg)
        return out
    if head in _FUNCTIONS:
        return builder.apply(_FUNCTIONS[head], *args)
    raise Skipped(f"{head} is not an operation")


def cores(folder: Path) -> Iterator[tuple[str, Program, dict[str, tuple[float, float]]]]:
    seen: set[str] = set()
    for path in sorted((folder / "benchmarks").glob("*.fpcore")):
        for core in expressions(path.read_text(encoding="utf-8")):
            rest = core[1:]
            if rest and isinstance(rest[0], str):
                rest = rest[1:]
            args, rest = [a if isinstance(a, str) else a[-1] for a in rest[0]], rest[1:]
            facts = {}
            while len(rest) > 1 and isinstance(rest[0], str) and rest[0].startswith(":"):
                facts[rest[0]] = rest[1]
                rest = rest[2:]
            name = str(facts.get(":name", "")).strip('"')
            if facts.get(":precision", "binary64") not in ("binary64", "real") or name in seen:
                continue
            builder = Builder()
            try:
                box = ranges(args, facts.get(":pre"))
                inputs = {arg: builder.input(arg) for arg in args}
                result = compiled(builder, rest[0], inputs)
            except Skipped:
                continue
            seen.add(name)
            yield name, Program(tuple(builder.steps), result).needed(), box


def largest(program: Program, box: dict[str, tuple[float, float]], count: int) -> float:
    """The largest error at random real inputs, each rounded to a float before the program runs."""
    pick, worst = random.Random(1), 0.0
    for _ in range(count):
        exact = {}
        for name, (low, high) in box.items():
            if name in program.inputs:
                share = Fraction(pick.getrandbits(90), 1 << 90)
                exact[name] = Fraction(low) + share * (Fraction(high) - Fraction(low))
        try:
            found = run(program, {name: float(value) for name, value in exact.items()})
            worst = max(worst, abs(float(Decimal(found) - exactly(program, exact))))
        except (ArithmeticError, ValueError):
            continue
    return worst


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--boxes", type=int, default=2000)
    parser.add_argument("--samples", type=int, default=1000)
    args = parser.parse_args()
    bad = open_ones = count = 0
    print(f"{'program':28}{'proven':>10}{'seen':>10}{'FPTaylor':>10}{'boxes':>7}{'s':>6}")
    for name, program, box in cores(args.folder):
        if args.only and name not in args.only:
            continue
        start = time.perf_counter()
        found = prove(program, box, boxes=args.boxes, rounded=True)
        took = time.perf_counter() - start
        seen = largest(program, box, args.samples)
        published = PUBLISHED.get(name)
        count += 1
        open_ones += bool(found.open)
        bad += seen > found.error
        print(
            f"{name[:27]:28}{found.error:10.2e}{seen:10.2e}"
            f"{published[0] if published else '':>10}{found.boxes:7}{took:6.1f}"
            + ("   DEFECT: more was seen" if seen > found.error else "")
            + (f"   open: {found.open[0].reason}" if found.open else "")
        )
    print(f"{count} programs, {open_ones} without a bound, {bad} with a defect")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
