"""Enumerations of the project: their members, and what each of them is equal to."""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ykn.reading.values import (
    Known,
    Named,
    NumberMember,
    Opaque,
    Param,
    Real,
    Seq,
    TextMember,
    Unreadable,
    Value,
    Word,
    member_behind,
    said_with,
)

if TYPE_CHECKING:
    from ykn.reading.interpreter import Interpreter

__all__ = ["UNKNOWN", "Enumeration", "bases_of", "enumeration", "member", "of_member"]

#: The members of these are equal to themselves alone.
_THEMSELVES: Final = frozenset({"enum.Enum", "enum.Flag"})
#: The members of these are their values as well: numbers or texts.
_VALUES: Final = frozenset({"enum.IntEnum", "enum.IntFlag", "enum.StrEnum"})
_MIXED: Final = frozenset({"int", "str", "float"})
#: Stands for a class above another one that is not read.
UNKNOWN: Final = "?"


@dataclass(frozen=True, slots=True)
class Enumeration:
    """A class whose attributes are the values that something can have."""

    symbol: str
    #: Whether a member is equal to nothing but itself.
    themselves: bool
    #: What each name was given, in the order of the source.
    values: Mapping[str, Value]

    @property
    def last(self) -> str:
        return self.symbol.rpartition(".")[2]

    def members(self, reader: Interpreter) -> Iterator[Value]:
        """The members in order. A second name for a value is no member of its own."""
        seen = []
        for name in self.values:
            found = self.member(reader, name)
            if found is not None and found not in seen:
                seen.append(found)
                yield found

    def member(self, reader: Interpreter, name: str) -> Value | None:
        value = self.values.get(name)
        if value is None:
            return None
        own = _key(reader, value)
        first = next(n for n, v in self.values.items() if n == name or _key(reader, v) == own)
        made = Named("member", f"{self.symbol}.{first}")
        if self.themselves:
            return made
        if isinstance(value, Known) and isinstance(value.value, str):
            return Known(TextMember(value.value, made))
        if isinstance(value, Known) and isinstance(value.value, int):
            return Known(NumberMember(value.value, made))
        return Opaque(f"{self.last}.{name} is a member of a kind that is not read", reader._line)

    def pick(self, reader: Interpreter, asked: Value) -> Value:
        """``Mode("fast")``: the member with a value."""
        own = member_behind(asked)
        if own is not None and own.name.rpartition(".")[0] == self.symbol:
            return asked
        if isinstance(asked, Param):
            first = next(iter(self.values.values()), None)
            known = isinstance(first, Known) and first.value not in (None, "")
            one = said_with(first) if known else f"{self.last}.{next(iter(self.values), '')}"
            told = f" (say which one with --with {asked.name}={one})"
            raise Unreadable(f"{asked.name} is a value of {self.last}{told}", reader._line)
        if not isinstance(asked, Real | Opaque) or reader.exact(asked) is not None:
            if isinstance(asked, Known) and isinstance(asked.value, Word):
                for name in self.values:
                    found = self.member(reader, name)
                    meant = None if found is None else member_behind(found)
                    if found is not None and meant is not None and asked.value.names(meant):
                        return found
            key = _key(reader, asked)
            for name, value in self.values.items():
                if _key(reader, value) == key:
                    found = self.member(reader, name)
                    assert found is not None
                    return found
        raise Unreadable(f"which member of {self.last} is meant is not known", reader._line)


def _key(reader: Interpreter, value: Value) -> object:
    """Equal values have equal keys. What is not read is equal to nothing else."""
    if isinstance(value, Known):
        return value.value
    if isinstance(value, Seq):
        return tuple(_key(reader, item) for item in value.items)
    exact = reader.exact(value)
    return ("unread", id(value)) if exact is None else exact


def enumeration(reader: Interpreter, symbol: str) -> Enumeration | None:
    """The class of the project with this import name, if it is an enumeration."""
    if symbol not in reader.enumerations:
        reader.enumerations[symbol] = _read(reader, symbol)
    return reader.enumerations[symbol]


def member(reader: Interpreter, symbol: str, name: str) -> Value | None:
    """The member with a name, if the class is an enumeration and has it."""
    found = enumeration(reader, symbol)
    return None if found is None else found.member(reader, name)


def _read(reader: Interpreter, symbol: str) -> Enumeration | None:
    kinds = bases_of(reader, symbol)
    if not kinds & (_THEMSELVES | _VALUES):
        return None
    body = reader.class_body(symbol)
    assert body is not None
    names = [
        target.id
        for statement in body[0].body
        for target in _targets(statement)
        if isinstance(target, ast.Name) and not target.id.startswith("_")
    ]
    values = {name: reader.class_value(symbol, name) for name in dict.fromkeys(names)}
    return Enumeration(
        symbol,
        not kinds & (_VALUES | _MIXED),
        {name: value for name, value in values.items() if value is not None},
    )


def _targets(statement: ast.stmt) -> list[ast.expr]:
    if isinstance(statement, ast.Assign):
        return statement.targets
    return [statement.target] if isinstance(statement, ast.AnnAssign) and statement.value else []


def bases_of(reader: Interpreter, symbol: str, depth: int = 0) -> set[str]:
    """The names of all classes above one of the project; :data:`UNKNOWN` for what is not read."""
    body = reader.class_body(symbol)
    if body is None or depth > 8:
        return {UNKNOWN}
    out = set()
    for base in body[0].bases:
        inner = base.value if isinstance(base, ast.Subscript) else base  # Generic[T]
        value = reader.quietly(inner, body[1])
        out.add(value.name if isinstance(value, Named) else UNKNOWN)
        if out & (_THEMSELVES | _VALUES):
            out.add("enum.Enum")
        if isinstance(value, Named) and value.kind == "project":
            out |= bases_of(reader, value.name, depth + 1)
    return out


def of_member(reader: Interpreter, member: Named, name: str) -> Value | None:
    """``value`` and ``name`` of a member; ``None`` for what its class has to say."""
    symbol, _, own = member.name.rpartition(".")
    found = enumeration(reader, symbol)
    assert found is not None
    if name in ("value", "_value_"):
        return found.values[own]
    return Known(own) if name in ("name", "_name_") else None
