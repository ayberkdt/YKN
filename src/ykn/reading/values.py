"""What an expression of a function stands for while its source is read.

Numbers that depend on the inputs are steps of a :class:`~ykn.rounding.program.Builder`. Whole
numbers, texts, truth values and ``None`` that do not depend on them are known as they are.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "Cell",
    "Closure",
    "Infinite",
    "Known",
    "Method",
    "Named",
    "Opaque",
    "Param",
    "Real",
    "Record",
    "Seq",
    "Unreadable",
    "Value",
    "as_float",
    "leaves",
]


class Unreadable(Exception):
    """The source does something that is not read; ``line`` says where.

    ``array`` is the input that could be read if somebody said how long it is.
    """

    def __init__(self, reason: str, line: int = 0, path: str = "", array: str = "") -> None:
        super().__init__(reason)
        self.reason, self.line, self.path, self.array = reason, line, path, array


def length_unknown(array: str, line: int) -> Unreadable:
    """An input that is an array, and nobody said how long it is."""
    said = f"{array} is a sequence whose length is not known (say it with --shape {array}=3)"
    return Unreadable(said, line, array=array)


@dataclass(frozen=True, slots=True)
class Real:
    """A number that is computed: the result of a step."""

    step: int


@dataclass(frozen=True, slots=True)
class Known:
    """A value that Python has before the function runs: 3, True, "sum", None."""

    value: object


@dataclass(frozen=True, slots=True)
class Infinite:
    """``math.inf``, or its negative: larger than every number, and none itself."""

    sign: int


@dataclass(frozen=True, slots=True)
class Param:
    """Something that comes from outside: an argument, ``self.mu``, ``state[0]``.

    It is a number as soon as it is used as one.
    """

    name: str
    #: The class of the project that it is an object of, if that is known.
    kind: str | None = None


def as_float(value: Value) -> Value:
    """A number as an array of floats keeps it: 0 becomes 0.0, which is no index and no count."""
    if isinstance(value, Known) and isinstance(value.value, int):
        near = float(value.value) if abs(value.value) < 1 << 53 else None
        return value if near is None else Known(near)
    return value


@dataclass(eq=False, slots=True)
class Cell:
    """Where an array keeps one number. Two arrays have the same cell when one shows the other."""

    value: Value
    #: Why it is only read from now on: NumPy may or may not have made a copy.
    fixed: str = ""


class Seq:
    """A tuple, a list or an array whose length is known. Lists and arrays can be changed.

    The parts of an array are cells or, for more than one dimension, arrays (:mod:`.arrays`). The
    numbers of an array are whole, each one of them, or floats, also where one of them is 0.
    """

    __slots__ = ("kind", "parts", "whole")

    def __init__(self, items: Iterable[Value | Cell], kind: str, *, whole: bool = False) -> None:
        self.kind = kind  # "tuple", "list" or "array"
        #: An array of whole numbers, which can hold no others.
        self.whole = whole
        self.parts: list[Any] = list(items)
        if kind == "array":
            self.parts = [
                p if isinstance(p, Cell | Seq) else Cell(p if whole else as_float(p))
                for p in self.parts
            ]

    @property
    def items(self) -> list[Value]:
        """The elements as they are now."""
        if self.kind != "array":
            return self.parts
        return [part.value if isinstance(part, Cell) else part for part in self.parts]


@dataclass(eq=False, slots=True)
class Record:
    """An object with named fields: a data class, a named tuple or a dictionary."""

    fields: dict[str, Value]
    kind: str | None = None  # the class of the project


@dataclass(frozen=True, slots=True)
class Named:
    """A function, class or module by its name."""

    kind: str  # "project", "module", "external" or "builtin"
    name: str


@dataclass(frozen=True, slots=True)
class Method:
    """A method with the object it is called on."""

    symbol: str
    receiver: Value


@dataclass(eq=False, slots=True)
class Closure:
    """A function that is defined inside another, with the names that it sees."""

    node: ast.FunctionDef | ast.Lambda
    module: str
    path: str
    names: Mapping[str, Value] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Opaque:
    """A value that is not read. That matters only where the result depends on it."""

    reason: str
    line: int
    path: str = ""
    array: str = ""


Value = Real | Known | Infinite | Param | Seq | Record | Named | Method | Closure | Opaque


def leaves(value: Value, label: str = "") -> Iterator[tuple[str, Value]]:
    """The numbers of a value with where they are in it: ``[0]``, ``.mu``, ``["x"]``."""
    if isinstance(value, Seq):
        for i, item in enumerate(value.items):
            yield from leaves(item, f"{label}[{i}]")
    elif isinstance(value, Record):
        for name, item in value.fields.items():
            inner = f"{label}.{name}" if value.kind else f'{label}["{name}"]'
            yield from leaves(item, inner)
    else:
        yield label, value
