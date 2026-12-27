"""Vectors in a formula that is compared with a function (ADR-0050).

A paper has one line, ``a = -mu*r/norm(r)^3``, where a function takes three numbers and returns
three. This module writes such a line out in the numbers that the function has, one equation for
each: ``r`` is the array of that name, ``r.x`` and ``r[0]`` are its first number, ``y[0:3]`` the
first three of six. What ``dot``, ``cross`` and ``norm`` mean is said in one place,
:mod:`ykn.theory.vectors`.

Nothing is guessed about lengths. An array has the one that the question gives it, or the one with
which the source takes it apart; without one its name stands for nothing, and the answer says how
to ask.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from ykn._core.text import alike
from ykn.reading.formula import short_name
from ykn.reading.function import Reading, Result, Way
from ykn.theory.notation import AXES, FormulaError, Node, NoVector
from ykn.theory.vectors import Written, written_out

__all__ = ["Mismatch", "Names", "in_short", "names_of", "sides_in_numbers", "unknown_name"]

#: A name as the source has it, with fields, places and slices.
_NAME: Final = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\s?\[[^\[\]]*\])*")
_SLICE: Final = re.compile(r"(.*)\[(\d*):(\d*)\]")
_LAST: Final = re.compile(r"(.*)\[(\d+)\]")
#: How many numbers a vector has.
_SIZES: Final = (2, 3)
#: The operators that give a function something to compute.
_OF_VECTORS: Final = ("dot", "cross", "norm", "vec")
_ZERO: Final = Node("number", text="0")


class Mismatch(ValueError):
    """The question cannot be asked: a name that the function does not have, or no formula."""


@dataclass(frozen=True, slots=True)
class Names:
    """What the numbers that a function takes and returns are called in a formula."""

    function: str
    #: The name of each input in the source, such as ``r[0]`` or ``self.mu``, with its short one.
    short: Mapping[str, str]
    #: How many numbers an array has, by its name in the source.
    lengths: Mapping[str, int]
    #: The names that arrays have in a formula, with those in the source.
    arrays: Mapping[str, str]
    #: The arrays that the function makes or returns, with the names of their numbers.
    made: Mapping[str, tuple[str, ...]]
    results: tuple[Result, ...]

    def numbers(self, array: str) -> tuple[str, ...]:
        """The short names of the numbers of an array."""
        own = self.arrays[array]
        return tuple(self.short[f"{own}[{k}]"] for k in range(self.lengths[own]))

    def number(self, node: Node) -> Node:
        """A formula about the inputs whose value is a number, in the numbers that they have."""
        arrays = _arrays(self, (node,), {*self.short.values()})
        if arrays is None:
            return node
        value = _written(node, arrays)
        if not isinstance(value, Node):
            raise Mismatch("a vector is neither above nor below another one: take its norm")
        return value

    def in_short(self, text: str) -> str:
        """The formula with a name that it can have in the place of every other name."""

        def other(found: re.Match[str]) -> str:
            name = _plain(found[0])
            return self._other(name) if set(name) & {".", "["} else found[0]

        return _NAME.sub(other, text)

    def placed(self, text: str) -> set[str]:
        """The new names of which a formula names a place: ``a`` for ``a[0]`` and ``a.x``.

        Each of them stands for what is returned, so there can be one of them.
        """
        out = set()
        for found in _NAME.finditer(text):
            base = re.split(r"[.\[]", _plain(found[0]))[0]
            if base != _plain(found[0]) and base != self.function and not self._takes(base):
                out.add(base)
        return out

    def _takes(self, base: str) -> bool:
        """Whether an input has this name, or a part of it."""
        own = self.arrays.get(base, base)
        return any(re.split(r"[.\[]", name)[0] == own.partition(".")[0] for name in self.short)

    def _other(self, name: str) -> str:
        if name in self.short:
            return self.short[name]
        for array, own in self.arrays.items():
            if name == own:
                return array
        if parts := _SLICE.fullmatch(name):
            return self._cut(name, parts[1], parts[2], parts[3])
        base, dot, axis = name.rpartition(".")
        if dot and axis in ("x", "y", "z"):
            name = f"{base}[{AXES.index(axis)}]"
        if place := _LAST.fullmatch(name):
            return self._place(self.arrays.get(place[1], place[1]), int(place[2]))
        if dot:
            known = ", ".join(sorted(own for own in self.short if "." in own and "[" not in own))
            more = f"; it has {known}" if known else ""
            raise Mismatch(f"{name} is not used by {self.function}{more}")
        return name

    def _place(self, base: str, k: int) -> str:
        """The number at one place, of an array among the inputs or of what is returned."""
        if (name := f"{base}[{k}]") in self.short:
            return self.short[name]
        if base in self.lengths:
            raise Mismatch(f"{base} has {_count(self.lengths[base])}; there is no {name}")
        if not base.isidentifier() or any(own.startswith(f"{base}[") for own in self.short):
            raise Mismatch(f"{name} is not used by {self.function}")
        for result in self.results:
            if result.label == f"[{k}]":
                return result.name
        raise Mismatch(f"{name} is neither an input nor a result of {self.function}")

    def _cut(self, text: str, base: str, first: str, last: str) -> str:
        """``y[0:3]`` as the vector of three numbers that it is."""
        own, cut = self.arrays.get(base, base), slice(int(first or 0), int(last) if last else None)
        if own in self.lengths:
            names = [self.short[f"{own}[{k}]"] for k in range(self.lengths[own])[cut]]
        elif any(name.startswith(f"{base}[") for name in self.short):
            raise Mismatch(_unknown_length(base))
        elif base.isidentifier() and len(self.results) > 1:
            names = [result.name for result in self.results[cut]]
        else:
            raise Mismatch(f"{base} is no array of {self.function}")
        if len(names) not in _SIZES:
            raise Mismatch(f"{text} has {_count(len(names))}, and a vector here has 2 or 3")
        return f"vec({', '.join(names)})"


def in_short(reading: Reading, formula: str) -> str:
    """The formula with a name that it can have in the place of every other name."""
    way = next(reading.returning(), None)
    return formula if way is None else names_of(reading, way).in_short(formula)


def _plain(name: str) -> str:
    """``P[0, 1]`` as ``P[0][1]``, without blanks."""
    return re.sub(r"\s+", "", name).replace(",", "][")


def _count(numbers: int) -> str:
    return "one number" if numbers == 1 else f"{numbers} numbers"


def unknown_name(new: Sequence[str], left: Node, known: Iterable[str]) -> Mismatch:
    """What is said when a formula has several new names: one of them can be the result."""
    alone = left.text if left.kind == "name" else ""
    name = next(name for name in new if name not in ("", alone))
    near = alike(name, sorted(known), 1)
    hint = f"; did you mean {near[0]}?" if near else ""
    return Mismatch(f"{name} is no name of the function; it has {', '.join(sorted(known))}{hint}")


def _unknown_length(name: str) -> str:
    return f"how long {name} is, is not known; --shape {name}=3 says it"


def names_of(reading: Reading, way: Way) -> Names:
    """The names on one way through the function.

    A number of an array that this way never looks at has a name as well: a formula may need it,
    and then the function is wrong.
    """
    assert way.notation is not None
    notation = way.notation
    short = {own: name for name, own in reading.inputs}
    for i, name in notation.symbols.items():
        if notation.steps[i].op == "input":
            short[notation.steps[i].name] = name
    taken = {*short.values(), *notation.symbols.values(), *notation.kept.values()}
    taken |= {r.name for r in way.results}

    def free(wanted: str) -> str:
        while wanted in taken:
            wanted += "_"
        taken.add(wanted)
        return wanted

    lengths = {name: shape[0] for name, shape in reading.shapes.items() if len(shape) == 1}
    arrays = {}
    for name, length in lengths.items():
        arrays[free(short_name(name))] = name
        for own in (f"{name}[{k}]" for k in range(length)):
            if own not in short:
                short[own] = free(short_name(own))
    return Names(reading.name, short, lengths, arrays, _made(way, set(short.values())), way.results)


def _made(way: Way, inputs: set[str]) -> dict[str, tuple[str, ...]]:
    """The arrays that are no inputs: ``h`` for ``h = np.cross(r, v)``, and what is returned.

    Two numbers that the source calls ``x_0`` and ``x_1`` are no array.
    """
    assert way.notation is not None
    places: dict[str, set[int]] = {}
    for name in way.notation.names.values():
        if place := _LAST.fullmatch(name):
            places.setdefault(short_name(place[1]), set()).add(int(place[2]))
    for result in way.results:
        place = _LAST.fullmatch(result.label)
        if place and result.name.endswith(f"_{place[2]}"):
            base = result.name.removesuffix(f"_{place[2]}")
            places.setdefault(base, set()).add(int(place[2]))
    each = {base: tuple(f"{base}_{k}" for k in sorted(there)) for base, there in places.items()}
    return {
        base: names
        for base, names in each.items()
        if places[base] == set(range(len(names))) and len(names) > 1 and not inputs & set(names)
    }


# --- one equation for each number ----------------------------------------------------------------


def _parts(node: Node) -> Iterator[Node]:
    yield node
    for part in node.parts:
        yield from _parts(part)


def _arrays(
    names: Names, sides: Sequence[Node], known: set[str]
) -> dict[str, tuple[str, ...]] | None:
    """The arrays that a formula names, with their numbers.

    ``None`` stands for a formula that is about numbers only.
    """
    said = {name for side in sides for name in side.names()}
    arrays = {n: names.numbers(n) for n in sorted(said & names.arrays.keys())}
    for name in sorted(said - known - arrays.keys()):
        if any(own.startswith(f"{name}[") for own in names.short):
            raise Mismatch(_unknown_length(name))
        if name in names.made and known.issuperset(names.made[name]):
            arrays[name] = names.made[name]
    nodes = [part for side in sides for part in _parts(side)]
    operators = [part for part in nodes if part.kind == "operator"]
    if any(p.kind == "change" for p in nodes) or any(p.text not in _OF_VECTORS for p in operators):
        raise Mismatch("how something changes with the place is no value that a function returns")
    if not arrays and not operators:
        return None
    for name, numbers in arrays.items():
        if len(numbers) not in _SIZES:
            part = f"; {name}[0:3] is a part of it" if len(numbers) > max(_SIZES) else ""
            raise Mismatch(f"{name} has {_count(len(numbers))}, and a vector here has 2 or 3{part}")
    return arrays


def _written(node: Node, arrays: Mapping[str, Sequence[str]]) -> Written:
    try:
        return written_out(node, arrays)
    except NoVector as error:
        raise Mismatch(f"{error}; --shape NAME=3 says that an input is one") from None
    except FormulaError as error:
        raise Mismatch(str(error)) from None


def _meant(names: Names, part: str | None) -> tuple[Result, ...]:
    """The results that ``--part`` names: all, a slice, or those that stand together."""
    results = names.results
    if part is None:
        return results
    if cut := _SLICE.fullmatch(f"[{part.strip('[] ')}]"):
        return results[int(cut[2] or 0) : int(cut[3]) if cut[3] else None]
    wanted = part.strip("[].\"' ")

    def is_it(label: str) -> bool:
        return label.strip("[].\"'") == wanted

    together = [r for r in results if (m := _LAST.fullmatch(r.label)) and is_it(m[1])]
    found = [r for r in results if r.name == wanted or is_it(r.label)] or together
    if not found:
        raise Mismatch(f"{part} is none of its results: {', '.join(r.name for r in results)}")
    return tuple(found)


def sides_in_numbers(
    names: Names, sides: tuple[Node, Node], known: set[str], placed: set[str], part: str | None
) -> list[tuple[Node, Node]] | None:
    """The two sides for each number that a vector equation is about, or ``None`` without one.

    ``known`` are the names of the function that stand for one number each. A name that is none of
    them is the result, which is a vector where the function returns as many numbers.
    """
    arrays = _arrays(names, sides, known)
    if arrays is None:
        return None
    results = _meant(names, part)
    said = {name for side in sides for name in side.names()}
    new = sorted(said - known - arrays.keys() - {"pi"})
    if len({*new, *placed}) > 1:
        raise unknown_name(sorted({*new, *placed}), sides[0], {*known, *names.arrays})
    if len(results) in _SIZES:
        arrays |= {name: tuple(r.name for r in results) for name in new}
    one, two = (_written(side, arrays) for side in sides)
    there = ", ".join(r.name for r in results)
    asked = {r.name for r in results}
    if part is not None and not new and not asked & (_names_in(one) | _names_in(two)):
        inside = ", ".join(sorted(arrays.keys() - names.arrays.keys())) or "the inputs only"
        raise Mismatch(f"--part {part} names {there}, and the formula is about {inside}")
    if isinstance(one, Node) and isinstance(two, Node):
        return [(one, two)]
    if not isinstance(one, Node) and not isinstance(two, Node):
        if len(one) != len(two):
            raise Mismatch(f"a vector of {len(one)} numbers is never one of {len(two)}")
        return list(zip(one, two, strict=True))
    number, vector = (one, two) if isinstance(one, Node) else (two, one)
    assert not isinstance(vector, Node)
    if number == _ZERO:
        return [(own, _ZERO) for own in vector]
    size = len(vector)
    if part is not None and len(results) != size:
        raise Mismatch(f"--part {part} names {there}, and the formula is about {size} numbers")
    if len(results) == size:
        raise Mismatch(
            f"one side is a number and the other a vector; --part says which of {there} is meant"
        )
    more = f"; --part 0:{size} names {size} of them: {there}" if len(results) > size else ""
    raise Mismatch(
        f"{names.function} returns {_count(len(results))} and the formula is about {size}{more}"
    )


def _names_in(side: Written) -> frozenset[str]:
    if isinstance(side, Node):
        return side.names()
    return frozenset(name for own in side for name in own.names())
