"""Put one slip into the code of a function, as a tired hand would: nothing is chosen by a person.

A slip is one of the kinds below. First a kind is drawn among those that the function has a place
for, then a place, then what stands there afterwards. Only the characters of the slip change; the
rest of the text, the docstring and the comments stay as they were.
"""

from __future__ import annotations

import ast
import random
import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from typing import Final

#: What is taken for what.
OPERATION: Final = {
    ast.Add: ("+", "-"),
    ast.Sub: ("-", "+"),
    ast.Mult: ("*", "/"),
    ast.Div: ("/", "*"),
}
COMPARISON: Final = {
    ast.Lt: ("<", ">"), ast.Gt: (">", "<"), ast.LtE: ("<=", ">="), ast.GtE: (">=", "<="),
}  # fmt: skip
CALLED: Final = {
    "sin": "cos", "cos": "sin", "tan": "sin", "arcsin": "arccos", "arccos": "arcsin",
    "asin": "acos", "acos": "asin", "sinh": "cosh", "cosh": "sinh", "log": "log10",
    "log10": "log", "log2": "log", "log1p": "log", "expm1": "exp", "min": "max", "max": "min",
    "minimum": "maximum", "maximum": "minimum", "amin": "amax", "amax": "amin", "floor": "ceil",
    "ceil": "floor", "sum": "mean", "mean": "sum", "std": "var", "var": "std", "real": "imag",
    "imag": "real", "deg2rad": "rad2deg", "rad2deg": "deg2rad", "radians": "degrees",
    "degrees": "radians", "sqrt": "square", "square": "sqrt",
}  # fmt: skip


@dataclass(frozen=True)
class Slip:
    """What changes: the kind, the place in characters and the new text."""

    kind: str
    start: int
    end: int
    old: str
    new: str


class Text:
    """A source text in which places of the syntax tree are looked up."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._starts = [0]
        for line in text.splitlines(keepends=True):
            self._starts.append(self._starts[-1] + len(line))
        self._lines = text.splitlines(keepends=True)

    def at(self, line: int, column: int) -> int:
        """The position of a line and a column in bytes, as the tree gives them."""
        return self._starts[line - 1] + len(self._lines[line - 1].encode()[:column].decode())

    def span(self, node: ast.expr) -> tuple[int, int]:
        """Where a node begins and ends."""
        assert node.end_lineno is not None
        assert node.end_col_offset is not None
        return self.at(node.lineno, node.col_offset), self.at(node.end_lineno, node.end_col_offset)


def _digits(source: str) -> Iterator[str]:
    """Other numbers that a hand writes for this one."""
    if re.fullmatch(r"\d+", source):
        number = int(source)
        yield str(number + 1)
        if number:
            yield str(number - 1)
        if number >= 10:
            yield str(number * 10)
    elif re.fullmatch(r"\d*\.\d*([eE][+-]?\d+)?|\d+[eE][+-]?\d+", source):
        mantissa, mark, exponent = re.match(r"([\d.]+)([eE]?)(.*)", source).groups()  # type: ignore[union-attr]
        figures = [i for i, c in enumerate(mantissa) if c.isdigit()]
        for i, j in pairwise(figures):
            if mantissa[i] != mantissa[j]:
                swapped = list(mantissa)
                swapped[i], swapped[j] = swapped[j], swapped[i]
                yield "".join(swapped) + mark + exponent
        value = float(source)
        if value:
            yield repr(value * 10)
            yield repr(value / 10)


def _between(text: Text, left: ast.expr, right: ast.expr, old: str) -> tuple[int, int] | None:
    """Where the sign between two operands stands."""
    start, end = text.span(left)[1], text.span(right)[0]
    part = re.sub(r"#[^\n]*", lambda m: " " * len(m.group()), text.text[start:end])
    at = part.find(old)
    return None if at < 0 else (start + at, start + at + len(old))


def places(function: ast.FunctionDef, source: str) -> dict[str, list[Slip]]:
    """Every slip that the body of a function has a place for, by kind."""
    text = Text(source)
    out: dict[str, list[Slip]] = {}

    def add(kind: str, where: tuple[int, int] | None, new: str) -> None:
        if where is not None:
            old = source[where[0] : where[1]]
            if old != new:
                out.setdefault(kind, []).append(Slip(kind, *where, old, new))

    arguments = function.args
    given = [a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)]
    body = function.body[1:] if ast.get_docstring(function) is not None else function.body
    for node in (n for statement in body for n in ast.walk(statement)):
        if isinstance(node, ast.BinOp):
            if type(node.op) in OPERATION:
                old, new = OPERATION[type(node.op)]
                add("operation", _between(text, node.left, node.right, old), new)
            if isinstance(node.op, ast.Sub | ast.Div):
                (a, b), (c, d) = text.span(node.left), text.span(node.right)
                if b <= c and "(" not in source[b:c] and ")" not in source[b:c]:
                    left, right = source[a:b], source[c:d]
                    if re.fullmatch(r"[\w.\[\]]+", left) and re.fullmatch(r"[\w.\[\]]+", right):
                        add("order", (a, d), right + source[b:c] + left)
            for side in (node.left, node.right):
                if isinstance(side, ast.Name) and side.id in given:
                    for other in given:
                        if other not in {side.id, "self"}:
                            add("name", text.span(side), other)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            start = text.span(node)[0]
            add("sign", (start, start + 1), "")
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            where = text.span(node)
            for new in _digits(source[where[0] : where[1]]):
                add("number", where, new)
        elif isinstance(node, ast.Compare) and len(node.ops) == 1:
            if type(node.ops[0]) in COMPARISON:
                old, new = COMPARISON[type(node.ops[0])]
                add("comparison", _between(text, node.left, node.comparators[0], old), new)
        elif isinstance(node, ast.Call):
            called = node.func
            if isinstance(called, ast.Attribute) and called.attr in CALLED:
                end = text.span(called)[1]
                add("function", (end - len(called.attr), end), CALLED[called.attr])
            elif isinstance(called, ast.Name) and called.id in {"min", "max"}:
                add("function", text.span(called), CALLED[called.id])
    return out


def draw(function: ast.FunctionDef, source: str, rng: random.Random) -> Iterator[tuple[Slip, str]]:
    """Slips in random order, each with the text that has it; no slip comes twice."""
    kinds = places(function, source)
    for slips in kinds.values():
        rng.shuffle(slips)
    while kinds:
        kind = rng.choice(sorted(kinds))
        slip = kinds[kind].pop()
        if not kinds[kind]:
            del kinds[kind]
        text = source[: slip.start] + slip.new + source[slip.end :]
        try:
            ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        yield slip, text
