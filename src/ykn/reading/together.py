"""The formulas of the numbers of an array, as the one line that a book has (ADR-0050).

``a_0 = -mu*r_0/sqrt(r_0^2 + r_1^2 + r_2^2)^3`` and its two neighbours are ``a = -mu*r/norm(r)^3``.
To find that out the three formulas are laid over each other. Where they are the same there is a
number; where they have the first, second and third number of one array there is that array; where
the numbers go round there is a cross product. A sum of the squares of an array is ``dot(r, r)``.

What is found this way is a guess. It is written out in numbers again, and shown only if exact
algebra makes the same three formulas of it.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

from ykn.reading.formula import shown, written
from ykn.reading.function import Reading, Way
from ykn.reading.vectors import names_of
from ykn.reading.when import in_few_words
from ykn.theory.formulas import Reader
from ykn.theory.notation import FormulaError, Node, parse
from ykn.theory.polynomials import TooLarge
from ykn.theory.vectors import written_out

__all__ = ["Line", "Together"]

Arrays = Mapping[str, tuple[str, ...]]

#: Formulas with more parts than this are left as they are.
_MOST: Final = 400


@dataclass(frozen=True, slots=True)
class Line:
    """A name and its formula, for a number or for several that stand together."""

    name: str
    formula: str
    #: The names of the numbers that it speaks of.
    numbers: tuple[str, ...]
    returned: bool


class Together:
    """What a function computes on one way, said about its arrays."""

    def __init__(self, reading: Reading, way: Way) -> None:
        self._reading, self._way = reading, way
        returned = {r.name for r in way.results}
        before = {name for name, _ in way.definitions}
        #: The same number by number.
        self.numbers = [Line(n, text, (n,), n in returned) for n, text in way.definitions]
        last = [r for r in way.results if r.name not in before]
        self.numbers += [Line(r.name, r.formula, (r.name,), True) for r in last]
        names = names_of(reading, way)
        self._groups = list(_groups([line.name for line in self.numbers], names.made))
        arrays = [part for a in names.arrays for part in _cut(a, names.numbers(a))]
        self._laid = _Laid({n: numbers for n, numbers in (*arrays, *self._groups)})
        self._lines: list[Line] | None = None
        #: When the function goes this way.
        self.when = in_few_words(
            (self.short(c.text), c.bound and replace(c.bound, inside=self.short(c.bound.inside)))
            for c in way.conditions
        )

    def lines(self) -> list[Line]:
        """The definitions and then the results that are none of them."""
        if self._lines is None:
            try:
                self._lines = self._vectors()
            except RecursionError:  # a sum of thousands of terms
                self._lines = self.numbers
        return self._lines

    @property
    def shorter(self) -> bool:
        """Whether something is said about arrays that takes several lines about numbers."""
        return self.lines() != self.numbers

    def _trees(self) -> dict[str, Node]:
        notation = self._way.notation
        assert notation is not None
        steps = {name: i for i, name in notation.kept.items()}
        steps |= {r.name: r.step for r in self._way.results if r.name not in steps}
        if notation.weight(steps.values()) > _MOST:
            return {}
        return {name: shown(notation, i, top=True) for name, i in steps.items()}

    def _vectors(self) -> list[Line]:
        if not (trees := self._trees()):
            return self.numbers
        single, out = {line.name: line for line in self.numbers}, []
        for name, numbers in self._groups:
            nodes = [trees[own] for own in numbers]
            made = self._laid.line(nodes)
            rows = [(name, numbers, made)]
            if made is None:
                rows = [
                    (own, (own,), self._laid.line([node]))
                    for own, node in zip(numbers, nodes, strict=True)
                ]
            for own, whose, tree in rows:
                if tree is None:
                    out.append(single[own])
                    continue
                returned = any(single[number].returned for number in whose)
                out.append(Line(own, written(tree), whose, returned))
        return out

    def short(self, text: str) -> str:
        """A comparison with ``norm(r)`` and ``dot(r, v)`` where they are written out."""
        try:
            left, relation, right = parse(text)
        except FormulaError:
            return text
        one, two = (self._laid.line([side]) or side for side in (left, right))
        return text if (one, two) == (left, right) else f"{written(one)} {relation} {written(two)}"


def _parts(node: Node) -> Iterator[Node]:
    yield node
    for part in node.parts:
        yield from _parts(part)


def _cut(name: str, numbers: tuple[str, ...]) -> Iterator[tuple[str, tuple[str, ...]]]:
    if len(numbers) in (2, 3):
        yield name, numbers
        return
    size = next((n for n in (3, 2) if len(numbers) % n == 0 and len(numbers) > n), 0)
    if not size:
        yield from ((own, (own,)) for own in numbers)
        return
    for k in range(0, len(numbers), size):
        yield f"{name}[{k}:{k + size}]", numbers[k : k + size]


def _groups(names: Sequence[str], made: Arrays) -> Iterator[tuple[str, tuple[str, ...]]]:
    """The names, and those of an array together under its own: ``h`` for ``h_0``, ``h_1``."""
    first = {numbers[0]: (base, numbers) for base, numbers in made.items() if base not in names}
    k = 0
    while k < len(names):
        base, numbers = first.get(names[k], ("", ()))
        if numbers and tuple(names[k : k + len(numbers)]) == numbers:
            yield from _cut(base, numbers)
            k += len(numbers)
            continue
        yield names[k], (names[k],)
        k += 1


class _Laid:
    """Formulas laid over each other, with the arrays that have a name."""

    def __init__(self, arrays: Arrays) -> None:
        self.arrays = {name: numbers for name, numbers in arrays.items() if len(numbers) > 1}
        self._array = {numbers: name for name, numbers in self.arrays.items()}

    def line(self, nodes: Sequence[Node]) -> Node | None:
        """One formula for all of ``nodes``, checked; ``None`` when there is none."""
        short = [self._shorter(node) for node in nodes]
        if len(nodes) == 1:
            made: Node | None = short[0]
        else:
            laid = self._over(short)
            made = laid[0] if laid is not None and laid[1] else None
        return made if made is not None and self._same(made, nodes) else None

    def _same(self, made: Node, nodes: Sequence[Node]) -> bool:
        """Whether the formula, written out in numbers, is each of the formulas again."""
        try:
            out = written_out(made, self.arrays)
            each = (out,) if isinstance(out, Node) else out
            return len(each) == len(nodes) and all(
                one == two or self._equal(one, two) for one, two in zip(each, nodes, strict=True)
            )
        except (FormulaError, TooLarge):
            return False

    @staticmethod
    def _equal(one: Node, two: Node) -> bool:
        reader = Reader(dict.fromkeys(sorted((one.names() | two.names()) - {"pi"}), "any"))
        return not reader.read(f"{written(one)} = {written(two)}").zero

    # --- numbers ------------------------------------------------------------------------------

    def _shorter(self, node: Node) -> Node:
        """The formula of a number with ``dot`` and ``norm`` where they are written out."""
        parts = tuple(self._shorter(part) for part in node.parts)
        node = Node(node.kind, parts, node.text, node.power)
        if node.kind == "add":
            return self._products(node)
        if node.kind == "call" and node.text == "sqrt":
            (inner,) = parts
            if inner.kind == "operator" and inner.text == "dot" and len(set(inner.parts)) == 1:
                return Node("operator", inner.parts[:1], "norm")
        return node

    def _products(self, node: Node) -> Node:
        """A sum in which all products of two arrays are there, number by number."""
        terms = list(_terms(node))
        for one, first in self.arrays.items():
            for two, second in self.arrays.items():
                if len(first) != len(second) or (two, one) < (one, two):
                    continue
                wanted = [frozenset(pair) for pair in zip(first, second, strict=True)]
                places = [_place_of(terms, pair) for pair in wanted]
                if None in places or len(set(places)) < len(wanted):
                    continue
                here = [place for place in places if place is not None]
                pair = (one, two)
                product = terms[here[0]]
                if product.kind == "times" and product.parts[0].text in second:
                    pair = (two, one)
                names = tuple(Node("name", text=own) for own in pair)
                terms[min(here)] = Node("operator", names, "dot")
                terms = [t for k, t in enumerate(terms) if k == min(here) or k not in here]
        out = terms[0]
        for term in terms[1:]:
            out = Node("add", (out, term))
        return out

    # --- several numbers ----------------------------------------------------------------------

    def _over(self, nodes: Sequence[Node]) -> tuple[Node, bool] | None:
        """One formula in the place of several, and whether it is a vector."""
        first = nodes[0]
        if all(node == first for node in nodes):
            return first, False
        if all(node.kind == "name" for node in nodes):
            array = self._array.get(tuple(node.text for node in nodes))
            return None if array is None else (Node("name", text=array), True)
        if len({(n.kind, n.text, n.power, len(n.parts)) for n in nodes}) > 1:
            return None
        if (crossed := self._crossed(nodes)) is not None:
            return crossed, True
        each = [self._over(parts) for parts in zip(*(n.parts for n in nodes), strict=True)]
        if any(part is None for part in each):
            return None
        found = [part for part in each if part is not None]
        which = [vector for _, vector in found]
        fits = {
            "add": all(which),
            "subtract": all(which),
            "negate": True,
            "times": sum(which) == 1,
            "over": which == [True, False],
        }
        if not fits.get(first.kind, False):
            return None
        return Node(first.kind, tuple(part for part, _ in found), first.text, first.power), True

    def _crossed(self, nodes: Sequence[Node]) -> Node | None:
        """``x_1*y_2 - x_2*y_1`` and its neighbours as ``cross(x, y)``."""
        if len(nodes) != 3 or any(
            n.kind != "subtract" or any(part.kind != "times" for part in n.parts) for n in nodes
        ):
            return None
        ((x1, y2), (x2, y1)), ((_, y0), (x0, _)), _ = (
            (n.parts[0].parts, n.parts[1].parts) for n in nodes
        )
        one, two = (x0, x1, x2), (y0, y1, y2)
        for k, node in enumerate(nodes):
            i, j = (k + 1) % 3, (k + 2) % 3
            if (node.parts[0].parts, node.parts[1].parts) != ((one[i], two[j]), (one[j], two[i])):
                return None
        sides = self._over(one), self._over(two)
        if sides[0] is None or sides[1] is None or not (sides[0][1] and sides[1][1]):
            return None
        return Node("operator", (sides[0][0], sides[1][0]), "cross")


def _terms(node: Node) -> Iterator[Node]:
    if node.kind == "add":
        for part in node.parts:
            yield from _terms(part)
    else:
        yield node


def _place_of(terms: Sequence[Node], pair: frozenset[str]) -> int | None:
    """Where the product of two names stands in a sum."""
    for k, term in enumerate(terms):
        if term.kind == "power" and term.power == 2 and term.parts[0].kind == "name":
            names = {term.parts[0].text}
        elif term.kind == "times" and all(part.kind == "name" for part in term.parts):
            names = {part.text for part in term.parts}
        else:
            continue
        if names == pair:
            return k
    return None
