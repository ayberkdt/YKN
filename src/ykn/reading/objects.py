"""What Python does with an object of a class of the project where the source treats it as a value.

``a + b`` calls ``a.__add__(b)``, ``a[0]`` calls ``a.__getitem__(0)``. Such a method is read like
any other. An object whose class has none is no number and no sequence, and is not taken for one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from ykn.reading import enums
from ykn.reading.values import Known, Named, Param, Record, Unreadable, Value

if TYPE_CHECKING:
    from ykn.reading.interpreter import Interpreter

__all__ = [
    "as_number",
    "asked",
    "called",
    "class_of",
    "compared",
    "counted",
    "elements",
    "holds",
    "operated",
    "part",
    "refuse",
    "turned",
]

#: The method of the left side, and the one of the right side that is asked after it.
_BOTH: Final = {
    "add": ("__add__", "__radd__"),
    "subtract": ("__sub__", "__rsub__"),
    "multiply": ("__mul__", "__rmul__"),
    "divide": ("__truediv__", "__rtruediv__"),
    "raise": ("__pow__", "__rpow__"),
    "product": ("__matmul__", "__rmatmul__"),
    "<": ("__lt__", "__gt__"),
    "<=": ("__le__", "__ge__"),
    ">": ("__gt__", "__lt__"),
    ">=": ("__ge__", "__le__"),
    "=": ("__eq__", "__eq__"),
}
#: Classes whose objects are numbers or tuples.
_NUMBERS: Final = frozenset({"int", "float", "numpy.float64", "fractions.Fraction"})
_TUPLES: Final = frozenset({"typing.NamedTuple"})
_NOT_DONE: Final = Named("builtin", "NotImplemented")


def class_of(reader: Interpreter, value: Value) -> str | None:
    """The class of the project that a value is an object of, unless its objects are numbers."""
    if not isinstance(value, Param | Record) or value.kind is None:
        return None
    if value.kind not in reader.number_classes:
        kinds = enums.enumeration(reader, value.kind)
        mixed = kinds is not None and not kinds.themselves
        declared = "typing.Protocol" in enums.bases_of(reader, value.kind) and (
            _method(reader, value.kind, "__float__") or _method(reader, value.kind, "__add__")
        )
        below = bool(enums.bases_of(reader, value.kind) & _NUMBERS)
        reader.number_classes[value.kind] = mixed or below or bool(declared)
    return None if reader.number_classes[value.kind] else value.kind


def _method(reader: Interpreter, kind: str, name: str) -> str | None:
    found = reader.index.member(kind, name)
    return found.name if found.kind == "project" else None


def refuse(reader: Interpreter, value: Value, use: str = "a number") -> Unreadable:
    """The reason why an object is not read where the source needs something else."""
    kind = getattr(value, "kind", None) or "its class"
    name = value.name if isinstance(value, Param) else "something"
    said = f"{name} is an object of {kind.rpartition('.')[2]} and used as {use}"
    return Unreadable(said, reader._line)


def asked(reader: Interpreter, value: Value, name: str, *others: Value) -> Value | None:
    """What a method of an object gives, or ``None`` where its class has none."""
    kind = class_of(reader, value)
    method = None if kind is None else _method(reader, kind, name)
    if method is None:
        return None
    return reader.call(Named("project", method), [value, *others], {})


def operated(reader: Interpreter, op: str, a: Value, b: Value) -> Value | None:
    """What an operator gives where one of its sides is an object, and ``None`` for numbers."""
    if class_of(reader, a) is None and class_of(reader, b) is None:
        return None
    forward, back = _BOTH[op]
    for one, other, name in ((a, b, forward), (b, a, back)):
        found = asked(reader, one, name, other)
        if found is not None and found != _NOT_DONE:
            return found
    raise refuse(reader, a if class_of(reader, a) is not None else b)


def turned(reader: Interpreter, name: str, value: Value) -> Value | None:
    """``-a`` or ``abs(a)`` of an object, and ``None`` for a number."""
    if class_of(reader, value) is None:
        return None
    found = asked(reader, value, name)
    if found is None:
        raise refuse(reader, value)
    return found


def compared(reader: Interpreter, sign: str, a: Value, b: Value) -> bool | None:
    """``a < b`` or ``a = b`` where one of both is an object, and ``None`` for numbers."""
    kinds = class_of(reader, a), class_of(reader, b)
    if kinds == (None, None):
        return None
    if sign == "=" and not any(kind and _method(reader, kind, "__eq__") for kind in kinds):
        both = isinstance(a, Record) and isinstance(b, Record) and a.kind == b.kind
        if both and isinstance(a, Record) and isinstance(b, Record) and a.kind is not None:
            names = reader.compared_by(a.kind)
            if names is not None and set(names) <= a.fields.keys() & b.fields.keys():
                return all(reader.equals(a.fields[n], b.fields[n]) for n in names)
        said = "whether two objects are equal is not read"
        raise Unreadable(said, reader._line)
    found = operated(reader, sign, a, b)
    assert found is not None
    return reader.truth(found)


def as_number(reader: Interpreter, value: Value) -> Value:
    """What ``float(a)`` gives for an object, which is what the functions of ``math`` ask for."""
    found = asked(reader, value, "__float__")
    if found is None:
        raise refuse(reader, value)
    return found


def _is_tuple(reader: Interpreter, kind: str) -> bool:
    return bool(enums.bases_of(reader, kind) & _TUPLES)


def part(reader: Interpreter, value: Param | Record, key: Value) -> Value:
    """``a[k]`` of an object."""
    found = asked(reader, value, "__getitem__", key)
    if found is not None:
        return found
    place = reader.whole(key)
    if place is None or value.kind is None or not _is_tuple(reader, value.kind):
        raise refuse(reader, value, "a sequence")
    try:
        return elements(reader, value)[place]
    except IndexError:
        raise Unreadable("an index that is not there", reader._line) from None


def elements(reader: Interpreter, value: Param | Record) -> list[Value]:
    """What a loop over an object goes through."""
    found = asked(reader, value, "__iter__")
    if found is not None:
        return reader.items(found)
    if value.kind is None or not _is_tuple(reader, value.kind):
        raise refuse(reader, value, "a sequence")
    if isinstance(value, Record):
        return list(value.fields.values())
    return reader.each_field(value)


def counted(reader: Interpreter, value: Param | Record) -> Value:
    """``len(a)`` of an object."""
    found = asked(reader, value, "__len__")
    return Known(len(elements(reader, value))) if found is None else found


def holds(reader: Interpreter, value: Param | Record, item: Value) -> bool:
    """``item in a``."""
    found = asked(reader, value, "__contains__", item)
    if found is not None:
        return reader.truth(found)
    return any(reader.equals(item, own) for own in elements(reader, value))


def called(
    reader: Interpreter, value: Param | Record, args: list[Value], keywords: dict[str, Value]
) -> Value:
    """``a(x)`` of an object."""
    method = None if value.kind is None else _method(reader, value.kind, "__call__")
    if method is None:
        raise refuse(reader, value, "a function")
    return reader.call(Named("project", method), [value, *args], keywords)
