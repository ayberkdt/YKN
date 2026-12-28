"""Arguments of a call that stand in each other's place.

``fCP(tsr, pitch)`` calls ``def fCP(pitch, tsr)`` with both numbers in the wrong place, and
Python has nothing against it. The names say so: each of the two arguments has the name of the
other one's parameter. Which function is called is looked up in the source of the project; for one
that is called on an object of which nobody knows the class it is enough that all functions of
this name take the same.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Sequence
from itertools import combinations
from typing import Final

from ykn.catalog.calls import CallIndex
from ykn.catalog.signatures import Function
from ykn.slips.words import are_opposites, name_of, parts

__all__ = ["Calls", "as_named", "crossed_at"]

#: The names of a function's arguments by position, and how many of them have to be given.
Takes = tuple[tuple[str, ...], int]
_FUNCTION: Final = ast.FunctionDef | ast.AsyncFunctionDef


class Calls:
    """What the functions of a project take, by the way in which they are called."""

    def __init__(self, index: CallIndex, functions: Iterable[Function] = ()) -> None:
        self.index = index
        self._methods: dict[str, set[Takes]] = {}
        for own in functions:
            if own.bound:
                named = tuple(p.name for p in own.parameters)
                needed = sum(p.default is None for p in own.parameters)
                self._methods.setdefault(own.name.rpartition(".")[2], set()).add((named, needed))

    def takes(self, func: ast.expr, module: str, owner: str) -> tuple[str, Takes] | None:
        """What a call goes to, with the names of what it takes; ``None`` if nobody knows.

        ``owner`` is the class in whose method the call stands.
        """
        if isinstance(func, ast.Name):
            return self._of(self._meant(module, func.id))
        if not isinstance(func, ast.Attribute):
            return None
        value = func.value
        if isinstance(value, ast.Name) and value.id in ("self", "cls"):
            found = self.index.member(owner, func.attr) if owner else None
            symbol = found.name if found is not None and found.kind == "project" else ""
            return self._of(symbol, itself=value.id == "cls")
        root = self.index.meaning(module, value.id) if isinstance(value, ast.Name) else None
        if root is not None and root.kind == "module":
            return self._of(self._meant(root.name, func.attr))
        if root is not None and root.kind == "project":  # a class, or a value of the module
            found = self.index.member(root.name, func.attr)
            return self._of(found.name, itself=True) if found.kind == "project" else None
        if root is not None and root.kind in ("external", "builtin"):
            return None
        same = self._methods.get(func.attr, set())
        return (func.attr, next(iter(same))) if len(same) == 1 else None

    def _meant(self, module: str, name: str) -> str:
        found = self.index.meaning(module, name)
        return found.name if found.kind == "project" else ""

    def _of(self, symbol: str, *, itself: bool = False) -> tuple[str, Takes] | None:
        """What a function takes; ``itself`` for a method that is asked for by its class."""
        definition = self.index.definition(symbol) if symbol else None
        if definition is not None and definition.kind == "class":
            made = self.index.member(symbol, "__init__")
            definition = self.index.definition(made.name) if made.kind == "project" else None
        if definition is None or not isinstance(node := definition.nodes[0], _FUNCTION):
            return None
        named = [own.arg for own in (*node.args.posonlyargs, *node.args.args)]
        marks = {name_of(own) for own in node.decorator_list}
        given = "staticmethod" in marks or (itself and "classmethod" not in marks)
        skip = int(definition.kind == "method" and not given)
        needed = len(named) - len(node.args.defaults) - skip
        return definition.symbol, (tuple(named[skip:]), max(needed, 0))


def _plain(name: str) -> str:
    return re.sub(r"_", "", name).lower()


def _called(node: ast.expr) -> str:
    """The name of what is given: ``pitch`` for ``self.pitch`` as well."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def as_named(given: Sequence[ast.expr], takes: Takes) -> frozenset[str]:
    """The parameters that have got an argument with their own name."""
    pairs = zip(given, takes[0], strict=False)
    return frozenset(name for own, name in pairs if _plain(_called(own)) == _plain(name))


def crossed_at(given: Sequence[ast.expr], takes: Takes) -> tuple[str, str] | None:
    """Two parameters that have got the arguments with the names of each other."""
    named, needed = takes
    if not needed <= len(given) <= len(named) or any(isinstance(g, ast.Starred) for g in given):
        return None
    called = [_plain(_called(own)) for own in given]
    wanted = [_plain(own) for own in named]
    for i, j in combinations(range(len(given)), 2):
        crossed = called[i] == wanted[j] and called[j] == wanted[i] and called[i] != called[j]
        if crossed and called[i] and called[j] and not _turned(named[i], named[j]):
            return named[i], named[j]
    return None


def _turned(one: str, two: str) -> bool:
    """Whether it is common to give these the other way round: ``(b, a)``, ``(end, start)``."""
    first, second = {w.lower() for w in parts(one)}, {w.lower() for w in parts(two)}
    here, there = first - second, second - first
    if min(len(one), len(two)) < 3 or not here or not there:
        return True
    if all(len(word) == 1 or word.isdigit() for word in here | there):
        return True  # ring1 and ring2, x_a and x_b
    return any(are_opposites(a, b) for a in here for b in there)
