"""Arrays as NumPy has them: views, rows that are stretched to fit, and whole numbers (ADR-0050).

A part of an array is no copy. After ``v = state[3:]`` a new ``v[0]`` is a new ``state[3]`` too, and
``x += 1`` changes every array that shows the same numbers. So an array has a :class:`Cell` for
each of its numbers, and a part of it has the same cells. Where NumPy sometimes makes a copy and
sometimes does not, as in ``reshape``, the cells may be read but no longer be changed.

An array of whole numbers cuts off the fraction of what is put into it: after
``x = np.array([0, 0])`` and ``x[0] = 1.5`` there is a 1. That is hardly ever meant, so it is not
read but reported.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from itertools import product as every
from typing import Final

from ykn.reading.values import (
    Cell,
    Closure,
    Known,
    Method,
    Named,
    Opaque,
    Param,
    Record,
    Seq,
    Unreadable,
    Value,
    as_float,
    length_unknown,
)

__all__ = [
    "along",
    "array_of",
    "elementwise",
    "flat",
    "is_whole",
    "joined",
    "put",
    "reshaped",
    "shape_of",
    "squeezed",
    "transposed",
    "write",
]

Shape = tuple[int, ...]
#: More numbers than this in one array are not followed.
_MOST: Final = 20_000
_CUT: Final = "an array of whole numbers cuts off the fraction of what is put into it"


def shape_of(value: Value | Cell, line: int = 0) -> Shape:
    """How long an array is, its rows and so on; ``()`` for a number."""
    if not isinstance(value, Seq):
        return ()
    inner = {shape_of(part, line) for part in value.parts} if value.kind != "array" else set()
    if value.kind == "array" and value.parts:
        inner = {shape_of(value.parts[0], line)}  # its rows were compared when it was made
    if len(inner) > 1:
        raise Unreadable("an array with rows of different lengths", line)
    return (len(value.parts), *(inner.pop() if inner else ()))


def is_whole(value: Value) -> bool:
    """Whether NumPy would keep it as whole numbers."""
    if isinstance(value, Seq):
        return value.whole if value.kind == "array" else all(map(is_whole, value.items))
    return isinstance(value, Known) and isinstance(value.value, int)


def array_of(value: Value, line: int, *, whole: bool | None = None) -> Value:
    """A new array with the same numbers; a number stays what it is."""
    if not isinstance(value, Seq):
        _number(value, line)
        return value
    shape_of(value, line)
    whole = is_whole(value) if whole is None else whole
    return Seq([array_of(part, line, whole=whole) for part in value.items], "array", whole=whole)


def _number(value: Value, line: int) -> None:
    """What is not read may stand in an array: that matters only where it is used."""
    no_text = isinstance(value, Known) and not isinstance(value.value, bool | int | float)
    if no_text or isinstance(value, Record | Named | Method | Closure):
        raise Unreadable("an array of something that is no number", line)


def _cells(value: Value | Cell) -> Iterator[Cell]:
    if isinstance(value, Cell):
        yield value
    elif isinstance(value, Seq):
        for part in value.parts:
            yield from _cells(part)


def flat(value: Value) -> list[Value]:
    """The numbers of an array one after the other, row by row."""
    if not isinstance(value, Seq):
        return [value]
    return [number for item in value.items for number in flat(item)]


# --- element by element -----------------------------------------------------------------------


def _common(shapes: Sequence[Shape], line: int) -> Shape:
    """The shape to which all of them are stretched: what has the length 1 goes with any length."""
    out = []
    for k in range(1, max(map(len, shapes), default=0) + 1):
        lengths = {shape[-k] for shape in shapes if len(shape) >= k}
        if len(lengths - {1}) > 1:
            raise Unreadable("arrays of different lengths are combined", line)
        out.append(max(lengths - {1}, default=1))
    return tuple(reversed(out))


def _at(value: Value, shape: Shape, index: Sequence[int]) -> Value:
    """The number of a stretched array at a place."""
    if not shape:
        return value
    for length, i in zip(shape, index[len(index) - len(shape) :], strict=True):
        assert isinstance(value, Seq)
        part = value.parts[0 if length == 1 else i]
        value = part.value if isinstance(part, Cell) else part
    return value


def elementwise(
    run: Callable[..., Value], values: Sequence[Value], line: int, *, whole: bool = False
) -> Value:
    """A function of numbers for arrays of any shapes that go together."""
    shapes = [shape_of(value, line) for value in values]
    target = _common(shapes, line)
    size = 1
    for n in target:
        size *= n
    if size > _MOST:
        raise Unreadable(f"an array with more than {_MOST} numbers", line)

    def build(index: tuple[int, ...]) -> Value:
        if len(index) == len(target):
            return run(*(_at(v, s, index) for v, s in zip(values, shapes, strict=True)))
        rows = [build((*index, i)) for i in range(target[len(index)])]
        return Seq(rows, "array", whole=whole)

    return build(())


# --- changing ---------------------------------------------------------------------------------


def put(cell: Cell, value: Value, line: int, *, whole: bool) -> None:
    """A new number in the place of another."""
    if isinstance(value, Seq):
        raise Unreadable("a sequence is put where an array has a number", line)
    _number(value, line)
    if cell.fixed:
        raise Unreadable(cell.fixed, line)
    if whole and not is_whole(value) and not isinstance(value, Opaque):
        raise Unreadable(_CUT, line)
    cell.value = value if whole else as_float(value)


def write(target: Seq, value: Value, line: int) -> None:
    """``target[...] = value``: every array that shows the same numbers has the new ones."""
    own, shape = shape_of(target, line), shape_of(value, line)
    while len(shape) > len(own) and shape[0] == 1:
        assert isinstance(value, Seq)
        value, shape = value.items[0], shape[1:]
    if _common([own, shape], line) != own:
        raise Unreadable("an array is put where it does not fit", line)
    # all of them are looked up before the first one changes, as NumPy does it
    news = [_at(value, shape, index) for index in every(*map(range, own))]
    for cell, new in zip(_cells(target), news, strict=True):
        put(cell, new, line, whole=target.whole)


# --- the same numbers in another order ----------------------------------------------------------


def transposed(value: Seq, line: int) -> Seq:
    """``a.T``, which has the same cells."""
    shape = shape_of(value, line)
    if len(shape) < 2:
        return Seq(value.parts, "array", whole=value.whole)
    cells = dict(zip(every(*map(range, shape)), _cells(value), strict=True))

    def build(index: tuple[int, ...]) -> Seq | Cell:
        if len(index) == len(shape):
            return cells[index[::-1]]
        rows = [build((*index, i)) for i in range(shape[::-1][len(index)])]
        return Seq(rows, "array", whole=value.whole)

    out = build(())
    assert isinstance(out, Seq)
    return out


def reshaped(value: Seq, shape: Sequence[int], line: int, *, copy: bool = False) -> Seq:
    """The numbers row by row in another shape; one length may be -1.

    Without ``copy`` NumPy gives the same cells or new ones, by how the array lies in memory. So
    from here on they are only read.
    """
    cells = list(_cells(value))
    known = 1
    for n in shape:
        known *= n if n != -1 else 1
    full = [len(cells) // known if n == -1 and known else n for n in shape]
    size = 1
    for n in full:
        size *= n
    if list(shape).count(-1) > 1 or min(full, default=1) < 0 or size != len(cells):
        raise Unreadable("an array is given a shape that does not fit", line)
    if copy:
        cells = [Cell(cell.value) for cell in cells]
    for cell in cells if not copy else []:
        cell.fixed = "an array is changed of which NumPy may have made a copy (ravel or reshape)"
    parts: list[Cell | Seq] = list(cells)
    for n in reversed(full[1:]):
        rows = [parts[i : i + n] for i in range(0, len(parts), n)] if n else []
        parts = [Seq(row, "array", whole=value.whole) for row in rows]
    return Seq(parts, "array", whole=value.whole)


def squeezed(value: Value) -> Value:
    """Without the lengths that are 1; it has the same cells."""
    if not isinstance(value, Seq):
        return value

    def inner(part: Value | Cell) -> Seq | Cell:
        if isinstance(part, Seq):
            parts = [inner(own) for own in part.parts]
            return parts[0] if len(parts) == 1 else Seq(parts, "array", whole=value.whole)
        assert isinstance(part, Cell)
        return part

    out = inner(value)
    return out.value if isinstance(out, Cell) else out


# --- rows and columns ---------------------------------------------------------------------------


def _axis(axis: int, count: int, line: int) -> int:
    if not -count <= axis < count:
        raise Unreadable("an axis that the array does not have", line)
    return axis % count


def along(value: Value, axis: int, run: Callable[[list[Value]], Value], line: int) -> Value:
    """What a function of a row gives for every row along an axis."""
    value = array_of(value, line)
    shape = shape_of(value, line)
    axis = _axis(axis, len(shape), line)
    rest = shape[:axis] + shape[axis + 1 :]

    def build(index: tuple[int, ...]) -> Value:
        if len(index) == len(rest):
            places = [(*index[:axis], i, *index[axis:]) for i in range(shape[axis])]
            return run([_at(value, shape, place) for place in places])
        rows = [build((*index, i)) for i in range(rest[len(index)])]
        # the sum of whole numbers is one, their mean is not
        return Seq(rows, "array", whole=bool(rows) and all(map(is_whole, rows)))

    return build(())


def joined(values: Sequence[Value], axis: int, line: int, *, new: bool = False) -> Value:
    """Arrays one after the other along an axis; along a new one they become its rows."""
    if not values:
        raise Unreadable("no arrays are put together", line)
    for value in values:
        if isinstance(value, Opaque):
            raise Unreadable(value.reason, value.line, value.path, value.array)
        if isinstance(value, Param):
            raise length_unknown(value.name, line)
    shapes = [shape_of(value, line) for value in values]
    count = len(shapes[0]) + new
    if any(len(shape) != count - new for shape in shapes) or count == 0:
        raise Unreadable("arrays of different kinds are put together", line)
    axis = _axis(axis, count, line)
    if new and len(set(shapes)) > 1:
        raise Unreadable("arrays of different lengths are put together", line)
    apart = {shape[:axis] + shape[axis + (not new) :] for shape in shapes}
    if len(apart) > 1:
        raise Unreadable("arrays of different lengths are put together", line)
    whole = all(map(is_whole, values))

    def build(parts: Sequence[Value], depth: int) -> Value:
        if depth < axis:
            rows = zip(*(_items(part) for part in parts), strict=True)
            return Seq([build(row, depth + 1) for row in rows], "array", whole=whole)
        items = list(parts) if new else [item for part in parts for item in _items(part)]
        return Seq([array_of(item, line, whole=whole) for item in items], "array", whole=whole)

    return build(values, 0)


def _items(value: Value) -> list[Value]:
    assert isinstance(value, Seq)
    return value.items
