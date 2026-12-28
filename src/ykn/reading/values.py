"""What an expression of a function stands for while its source is read.

Numbers that depend on the inputs are steps of a :class:`~ykn.rounding.program.Builder`. Whole
numbers, texts, truth values and ``None`` that do not depend on them are known as they are.
"""

from __future__ import annotations

import ast
from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

__all__ = [
    "DICTIONARY_METHODS",
    "TEXT_METHODS",
    "Cell",
    "Closure",
    "Infinite",
    "Known",
    "Method",
    "Named",
    "NumberMember",
    "Opaque",
    "Param",
    "Real",
    "Record",
    "Seq",
    "TextMember",
    "Unreadable",
    "Value",
    "Word",
    "as_float",
    "as_key",
    "as_unread",
    "leaves",
    "length_unknown",
    "matrix_name",
    "matrix_unknown",
    "member_behind",
    "said_with",
    "unread_text",
]


#: Methods of a text that give a text or an answer, whatever the program did before.
TEXT_METHODS: Final = frozenset(
    {"lower", "upper", "casefold", "capitalize", "title", "strip", "lstrip", "rstrip"}
    | {"startswith", "endswith", "replace", "removeprefix", "removesuffix"}
)


#: Methods of a dictionary that do not change it.
DICTIONARY_METHODS: Final = frozenset({"items", "keys", "values", "get", "copy"})


class Unreadable(Exception):
    """The source does something that is not read; ``line`` says where.

    ``array`` is the input that could be read if somebody said how long it is.
    """

    def __init__(self, reason: str, line: int = 0, path: str = "", array: str = "") -> None:
        super().__init__(reason)
        self.reason, self.line, self.path, self.array = reason, line, path, array


def as_unread(text: str) -> str:
    """The name of a step that stands for something in the source that is not read."""
    return f"«{text}»"


def unread_text(name: str) -> str:
    """What stands in the source where a step has such a name; empty for any other name."""
    if not name.startswith("«"):
        return ""
    return name[1:].rpartition("»")[0]


def length_unknown(array: str, line: int) -> Unreadable:
    """An input that is an array, and nobody said how long it is."""
    said = f"{array} is a sequence whose length is not known (say it with --shape {array}=3)"
    return Unreadable(said, line, array=array)


def matrix_unknown(array: str, line: int) -> Unreadable:
    """An input that has rows and columns, and nobody said how many."""
    said = f"{array} is a matrix whose size is not known (say it with --shape {array}=3x3)"
    return Unreadable(said, line, array=f"{array}[0]")


def matrix_name(name: str) -> bool:
    """Whether books would write a matrix with this name: with a capital letter."""
    return name.rpartition(".")[2][:1].isupper()


@dataclass(frozen=True, slots=True)
class Real:
    """A number that is computed: the result of a step."""

    step: int
    #: The inputs that have to be ints for this to be one; ``None`` where it is a float anyway.
    whole_if: frozenset[str] | None = field(default=None, compare=False)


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
    #: Whether ``numpy.asarray`` was called with it: then a number has a shape too, ``()``.
    converted: bool = False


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
        #: "tuple", "list" or "array"; "iterator" for what is gone through once, and "used" then.
        self.kind = kind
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
    """An object with named fields: a data class, a named tuple or a dictionary.

    The keys of a dictionary are what :func:`as_key` makes of them.
    """

    fields: dict[Any, Value]
    kind: str | None = None  # the class of the project

    def key(self, asked: Value) -> list[Hashable] | None:
        """The key of a dictionary that a value is equal to, if there is one.

        ``None`` when that is not known: the value depends on an input or is not read.
        """
        if isinstance(asked, Known) and isinstance(asked.value, Word):
            word = asked.value
            return [k for k in self.fields if k == word or (isinstance(k, Named) and word.names(k))]
        wanted = as_key(asked)
        return wanted if wanted is None or wanted[0] in self.fields else []


@dataclass(frozen=True, slots=True)
class Named:
    """A function, class or module by its name, or a member of an enumeration."""

    kind: str  # "project", "module", "external", "builtin" or "member"
    name: str


class Word(str):
    """A text that somebody gave for an argument. It can also name a function or a type."""

    meaning: Named | None

    def __new__(cls, text: str, meaning: Named | None = None) -> Word:
        word = super().__new__(cls, text)
        word.meaning = meaning
        return word

    def names(self, other: Named) -> bool:
        """Whether this is what the source calls a function, a type or a member."""
        if self.meaning is not None:
            return self.meaning == other
        return other.name == self or other.name.endswith(f".{self}")


class TextMember(str):
    """A member of a ``StrEnum`` or of another enumeration whose members are texts."""

    member: Named

    def __new__(cls, text: str, member: Named) -> TextMember:
        made = super().__new__(cls, text)
        made.member = member
        return made


class NumberMember(int):
    """A member of an ``IntEnum`` or of another enumeration whose members are numbers."""

    member: Named

    def __new__(cls, number: int, member: Named) -> NumberMember:
        made = super().__new__(cls, number)
        made.member = member
        return made


def member_behind(value: Value) -> Named | None:
    """The member of an enumeration that a value is, also where it is a text or a number too."""
    if isinstance(value, Named):
        return value if value.kind == "member" else None
    inner = value.value if isinstance(value, Known) else None
    return inner.member if isinstance(inner, TextMember | NumberMember) else None


def said_with(value: object) -> str:
    """How a value is written after ``--with NAME=``."""
    if isinstance(value, Known):
        value = member_behind(value) or value.value
    if isinstance(value, Named):
        parts = value.name.split(".")
        return ".".join(parts[-{"member": 2, "project": 1}.get(value.kind, len(parts)) :])
    if not isinstance(value, str):
        return repr(value)
    try:
        ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return str(value)
    return repr(str(value))  # without quotes "3" would be a number


def as_key(value: Value) -> list[Hashable] | None:
    """What a value is as the key of a dictionary, or ``None`` for one that is not read."""
    if isinstance(value, Named):
        return [value]
    if isinstance(value, Known) and isinstance(value.value, str | int | bytes | None):
        return [str(value.value) if isinstance(value.value, str) else value.value]
    if isinstance(value, Seq) and value.kind == "tuple":
        parts = [as_key(item) for item in value.items]
        return None if None in parts else [tuple(part[0] for part in parts if part)]
    return None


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
            key = f'"{name}"' if isinstance(name, str) else said_with(name)
            yield from leaves(item, f"{label}.{name}" if value.kind else f"{label}[{key}]")
    else:
        yield label, value
