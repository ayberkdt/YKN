"""Whether two values are equal, or the same object, where they are not both numbers.

An input is taken for a number. Where the source compares it with a text, a function, a type or a
member of an enumeration, it is none, and nobody said which of them it is. Then the answer is a
request to say so: a way through the function that nobody chose is not taken in silence.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

from ykn.reading import objects
from ykn.reading.values import (
    TEXT_METHODS,
    Infinite,
    Known,
    Named,
    Opaque,
    Param,
    Real,
    Record,
    Seq,
    Unreadable,
    Value,
    Word,
    member_behind,
    said_with,
)

if TYPE_CHECKING:
    from ykn.reading.interpreter import Interpreter

__all__ = ["as_asked", "contains", "entry", "equal", "identical", "which_key"]


def identical(reader: Interpreter, a: Value, b: Value) -> bool:
    """``a is b``."""
    if a is b or (isinstance(a, Param) and a == b):
        return True
    a, b = member_behind(a) or a, member_behind(b) or b
    for one, other in ((a, b), (b, a)):
        if isinstance(one, Known) and one.value is None:
            if isinstance(other, Named) and reader.strange(other):
                raise reader.unknown(other)
            _is_there(reader, other)
            return isinstance(other, Known) and other.value is None
    if isinstance(a, Known) and isinstance(b, Known):
        x, y = (str(v.value) if isinstance(v.value, str) else v.value for v in (a, b))
        return type(x) is type(y) and x == y
    if isinstance(a, Named) or isinstance(b, Named):
        return _named(reader, a, b)
    for one, other in ((a, b), (b, a)):
        if isinstance(other, Real | Param) and isinstance(one, Infinite):
            reader.assume("every number is finite")
            return False
        if isinstance(other, Real | Param) and isinstance(one, Known) and not _number(one):
            _ask(reader, other, one)
            return False
    if type(a) is type(b) or isinstance(a, Real | Param) or isinstance(b, Real | Param):
        raise Unreadable("whether two things are the same object is not read", reader._line)
    return False  # a list is no text


def _number(value: Known) -> bool:
    """Whether a known value is a number that ``is`` is asked of; True is one object."""
    return isinstance(value.value, int | float) and not isinstance(value.value, bool)


def equal(reader: Interpreter, a: Value, b: Value) -> bool | None:
    """``a == b``, or ``None`` when both are numbers, or arrays, and are compared as such."""
    if isinstance(a, Named) or isinstance(b, Named):
        return _named(reader, a, b)
    for one, other in ((a, b), (b, a)):
        if not isinstance(one, Known) or isinstance(one.value, bool | int | float):
            continue
        if isinstance(other, Seq) and other.kind == "array":
            raise Unreadable("an array is compared with something else", reader._line)
        if one.value is None:
            _is_there(reader, other)
        elif isinstance(other, Real | Param):
            _ask(reader, other, one)
        return False  # a number is no text and no None
    if not isinstance(a, Seq) or not isinstance(b, Seq) or "array" in (a.kind, b.kind):
        return None
    if a.kind != b.kind:
        return False  # a list is no tuple
    if a.kind not in ("tuple", "list"):
        raise Unreadable("two iterators are compared", reader._line)
    pairs = zip(a.items, b.items, strict=False)
    return len(a.items) == len(b.items) and all(reader.compare(ast.Eq(), x, y) for x, y in pairs)


def _named(reader: Interpreter, a: Value, b: Value) -> bool:
    """Whether a function, a type or a member of an enumeration is what it is compared with."""
    for one, other in ((a, b), (b, a)):
        if not isinstance(one, Named):
            continue
        if isinstance(other, Known) and isinstance(other.value, Word):
            return other.value.names(one)
        if isinstance(other, Real | Param):
            _ask(reader, other, one)
            return False
        if isinstance(other, Seq) and other.kind == "array":
            raise Unreadable("an array is compared with something else", reader._line)
    if a == b:
        return True
    for one in (a, b):
        if isinstance(one, Named) and reader.strange(one):
            raise reader.unknown(one)
    return False


def contains(reader: Interpreter, box: Value, item: Value) -> bool:
    """``item in box``."""
    if isinstance(item, Opaque):
        raise Unreadable(item.reason, item.line, item.path, item.array)
    if isinstance(box, Param | Record) and box.kind is not None:
        return objects.holds(reader, box, item)
    if isinstance(box, Record):
        return bool(entry(reader, box, item))
    if isinstance(box, Known) and isinstance(box.value, str):
        if isinstance(item, Param):
            _ask(reader, item, box)
        if isinstance(item, Known) and isinstance(item.value, str):
            return item.value in box.value
    if isinstance(box, Seq) and box.kind in ("tuple", "list"):
        return any(reader.compare(ast.Eq(), item, other) for other in box.items)
    raise Unreadable("a membership that is not read", reader._line)


def entry(reader: Interpreter, box: Record, key: Value) -> list[Value]:
    """What a dictionary has for a key, if it has the key at all."""
    key = as_asked(reader, key)
    found = box.key(key) if box.fields else []
    if found is None:
        raise which_key(reader, key, box)
    return [box.fields[own] for own in found]


def as_asked(reader: Interpreter, key: Value) -> Value:
    """What a dictionary is asked for: of an argument its default, if that is a whole number."""
    if isinstance(key, Seq) and key.kind == "tuple":
        return Seq([as_asked(reader, part) for part in key.items], "tuple")
    whole = reader.settle(key) if isinstance(key, Param | Real) else None
    return key if whole is None else Known(whole)


def which_key(reader: Interpreter, key: Value, box: Record) -> Unreadable:
    """Why a dictionary gives nothing for a key: it is an input, and nobody said which one."""
    one = next(iter(box.fields), None)
    what = "the key"
    if isinstance(key, Seq) and isinstance(one, tuple) and len(one) == len(key.items):
        pairs = zip(key.items, one, strict=True)
        key, one = next(((k, own) for k, own in pairs if isinstance(k, Param)), (key, one))
        what = "a part of the key"
    if not isinstance(key, Param) or one is None:
        return Unreadable("a key that is not known", reader._line)
    told = f" (say which one with --with {key.name}={said_with(one)})"
    return Unreadable(f"{key.name} is {what} of a dictionary{told}", reader._line)


def _is_there(reader: Interpreter, value: Value) -> None:
    """What the source compares with None is taken to be something else, and that is said."""
    if isinstance(value, Param) and value.name not in reader.numbers:
        reader.guesses.there.add(value.name)
        reader.guess(value.name, reader.guesses.THERE)
    elif isinstance(value, Real) and reader.builder.steps[value.step].op == "call":
        reader.assume(f"{_caller(reader, value)} does not return None")


def _caller(reader: Interpreter, value: Real) -> str:
    """The function that stays a name and of which this is the result."""
    return reader.builder.steps[value.step].name.partition("(")[0]


def _ask(reader: Interpreter, value: Real | Param, other: Named | Known) -> None:
    """Ask which one an input is that is compared with something that is no number."""
    is_text = isinstance(other, Known) and isinstance(other.value, str | bytes)
    said = said_with(other)
    what = "a text" if is_text else said
    if isinstance(value, Param):
        if value.name in reader.numbers:
            return
        told = f" (say which one with --with {value.name}={said})"
        raise Unreadable(f"{value.name} is compared with {what}{told}", reader._line)
    if reader.builder.steps[value.step].op == "call":
        name = _caller(reader, value)
        whose, _, method = name.rpartition(".")
        if method in TEXT_METHODS and reader.index.definition(name) is None:
            told = f" (say which one with --with {whose}={said})"
            raise Unreadable(f"{whose} is a text{told}", reader._line)
        raise Unreadable(f"what {name} returns is compared with {what}", reader._line)
