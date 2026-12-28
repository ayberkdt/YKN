"""The words of which the names in code are made, and how two pieces of code differ in them.

``theta1`` and ``theta0`` are the word ``theta`` with another number, ``x_coord`` and ``y_coord``
the word ``coord`` with another letter. Code that was copied and changed differs from its original
in just such words, and where one of them was forgotten the difference has a hole.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

__all__ = ["Leaf", "Pair", "are_opposites", "leaves", "name_of", "parts", "same_shape"]

_CHUNKS: Final = re.compile(r"[^\W\d_]+|\d+")
#: Fields of a syntax tree that say where something stands, and not what it is.
_NO_MATTER: Final = frozenset({"ctx", "type_comment", "kind"})
#: Functions that look at the shape of what they get, and arguments that say what is made.
_OF_FORM: Final = re.compile(r"_like$|^(?:len|type|isinstance|zeros|ones|empty|full|range|arange)$")
_FORMS: Final = frozenset(
    {"dtype", "device", "shape", "ndim", "size", "index", "columns", "coords", "axis"}
)


@lru_cache(maxsize=8192)
def parts(name: str) -> tuple[str, ...]:
    """``n_col2`` as ``n``, ``col``, ``2`` and ``readHTTP`` as ``read``, ``HTTP``."""
    out: list[str] = []
    for chunk in _CHUNKS.findall(name):
        start = 0
        for i in range(1, len(chunk)):
            before, here, after = chunk[i - 1], chunk[i], chunk[i + 1 : i + 2]
            if here.isupper() and (before.islower() or (before.isupper() and after.islower())):
                out.append(chunk[start:i])
                start = i
        out.append(chunk[start:])
    return tuple(out)


def name_of(func: ast.expr) -> str:
    """The last name of what is called: ``cos`` for ``np.cos``."""
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ast.unparse(func)


#: Pairs of words that are each other's opposite: that one follows from the other is no slip.
# fmt: off
_PAIRS: Final = (
    ("min", "max"), ("minimum", "maximum"), ("low", "high"), ("lo", "hi"), ("lower", "upper"),
    ("below", "above"), ("under", "over"), ("before", "after"), ("prev", "next"),
    ("previous", "next"), ("prev", "cur"), ("previous", "current"), ("old", "new"),
    ("left", "right"), ("top", "bottom"), ("up", "down"), ("start", "end"), ("start", "stop"),
    ("begin", "end"), ("first", "last"), ("in", "out"), ("input", "output"),
    ("source", "target"), ("source", "destination"), ("src", "dst"), ("src", "dest"),
    ("range", "source"), ("forward", "backward"), ("fwd", "bwd"), ("front", "back"),
    ("true", "false"), ("yes", "no"), ("on", "off"), ("plus", "minus"), ("pos", "neg"),
    ("positive", "negative"), ("long", "short"), ("row", "col"), ("real", "fake"),
    ("true", "gen"), ("to", "from"), ("parent", "child"), ("self", "other"), ("enter", "exit"),
    ("reactant", "product"), ("open", "close"), ("width", "height"), ("more", "less"),
    ("big", "small"), ("large", "small"), ("hot", "cold"), ("buy", "sell"), ("bid", "ask"),
    ("north", "south"), ("east", "west"), ("query", "key"), ("sin", "cos"), ("num", "den"),
    ("top", "bot"), ("pre", "post"), ("x", "y"), ("h", "w"), ("n", "s"), ("e", "w"), ("q", "k"),
    ("a", "b"), ("r", "c"), ("s", "e"),
)
# fmt: on
_OPPOSITES: Final = frozenset(map(frozenset, _PAIRS))


@lru_cache(maxsize=4096)
def are_opposites(one: str, two: str) -> bool:
    """``start`` and ``end``, and so ``inputs`` and ``outputs``, ``ymin`` and ``ymax``.

    ``xlabel`` and ``ylabel`` are such a pair for their first letters.
    """
    a, b = one.lower(), two.lower()
    pairs = {(a, b), (a.removesuffix("s"), b.removesuffix("s"))}
    if len(a) > 3 and len(b) > 3:
        pairs |= {(a[1:], b[1:])} if a[0] == b[0] else set()
        pairs |= {(a[:-1], b[:-1])} if a[-1] == b[-1] else set()
        pairs |= {(a[0], b[0])} if a[1:] == b[1:] else set()
    return any(frozenset(pair) in _OPPOSITES for pair in pairs)


@dataclass(frozen=True, slots=True)
class Leaf:
    """A word of the source: a name, a key, the name of an attribute or an argument, a number."""

    text: str
    #: What it is: ``name``, ``attribute``, ``keyword``, ``text`` or ``number``.
    kind: str
    line: int
    #: Whether something gets a value under it.
    stored: bool = False
    #: Where it stands: ``function`` for the name of what is called, ``place`` for what is between
    #: square brackets, ``form`` where only the shape or the type of a thing counts, ``reference``
    #: for what is taken away, ``owner`` for the ``a`` of ``a.b``, or nothing of all that.
    role: str = ""
    #: For an attribute what it is one of: ``self.grid`` for ``self.grid.dx``.
    owner: str = ""

    @property
    def words(self) -> tuple[str, ...]:
        return parts(self.text) if self.kind != "number" else (self.text,)

    @property
    def whole(self) -> str:
        """The name with that of its owner."""
        return f"{self.owner}.{self.text}" if self.owner else self.text


#: The words of two pieces of code that stand at the same place.
Pair = tuple[Leaf, Leaf]


def leaves(node: ast.AST, modules: Collection[str] = ()) -> list[Leaf]:
    """The words of a piece of code from left to right, as :func:`same_shape` compares them."""
    return [leaf for leaf, _ in _Beside(modules).walk(node, node, "")]


def same_shape(one: ast.AST, two: ast.AST, modules: Collection[str] = ()) -> list[Pair] | None:
    """The words of two pieces of code side by side; ``None`` if they are built differently.

    ``modules`` are names that stand for modules: ``np.linalg.norm`` is a function altogether.
    """
    try:
        return list(_Beside(modules).walk(one, two, ""))
    except _Different:
        return None


class _Different(Exception):
    """Two pieces of code are built differently."""


class _Beside:
    """Goes through two pieces of code at once."""

    def __init__(self, modules: Collection[str]) -> None:
        self.modules = modules

    def walk(self, one: ast.AST, two: ast.AST, role: str) -> Iterator[Pair]:
        if type(one) is not type(two):
            raise _Different
        match one, two:
            case ast.Name(), ast.Name():
                stored = isinstance(one.ctx, ast.Store)
                yield (
                    Leaf(one.id, "name", one.lineno, stored, role),
                    Leaf(two.id, "name", two.lineno, stored, role),
                )
            case ast.Constant(), ast.Constant():
                yield from self._constants(one, two, role)
            case ast.Attribute(), ast.Attribute():
                yield from self._attributes(one, two, role)
            case ast.keyword(), ast.keyword():
                if (one.arg is None) != (two.arg is None):
                    raise _Different
                yield Leaf(one.arg or "", "keyword", 0), Leaf(two.arg or "", "keyword", 0)
                yield from self.walk(one.value, two.value, self._role(one, "value", role))
            case _:
                yield from self._fields(one, two, role)

    def _attributes(self, one: ast.Attribute, two: ast.Attribute, role: str) -> Iterator[Pair]:
        inside = role
        if role == "function" and not self._is_module(one.value):
            inside = ""  # the object whose method is called is no function: rxn1.rate(T)
        if one.attr in _FORMS:
            inside = "form"
        changed = one.attr != two.attr and isinstance(one.value, ast.Name)
        yield from self.walk(one.value, two.value, inside or ("owner" if changed else ""))
        stored = isinstance(one.ctx, ast.Store)
        yield (
            Leaf(one.attr, "attribute", one.lineno, stored, role, ast.unparse(one.value)),
            Leaf(two.attr, "attribute", two.lineno, stored, role, ast.unparse(two.value)),
        )

    def _is_module(self, node: ast.expr) -> bool:
        while isinstance(node, ast.Attribute):
            node = node.value
        return isinstance(node, ast.Name) and node.id in self.modules

    @staticmethod
    def _role(parent: ast.AST, field: str, role: str) -> str:
        """Where a part of a piece of code stands in it."""
        if role in ("form", "place"):
            return role
        match parent:
            case ast.Call(func=func):
                if field == "func":
                    return "function"
                if name_of(func) in ("int", "float", "round", "abs"):
                    return role
                return "form" if _OF_FORM.search(name_of(func)) else ""
            case ast.keyword(arg=arg) if arg in _FORMS:
                return "form"
            case ast.Subscript() if field == "slice":
                return "place"
            case ast.BinOp(op=ast.Sub()) if field == "right":
                return "reference"
        return ""

    def _fields(self, one: ast.AST, two: ast.AST, role: str) -> Iterator[Pair]:
        for name in one._fields:
            if name in _NO_MATTER:
                continue
            a, b = getattr(one, name, None), getattr(two, name, None)
            if isinstance(a, list) and isinstance(b, list):
                if len(a) != len(b):
                    raise _Different
                for x, y in zip(a, b, strict=True):
                    if isinstance(x, ast.AST) and isinstance(y, ast.AST):
                        yield from self.walk(x, y, self._role(one, name, role))
                    elif x != y:
                        raise _Different
            elif isinstance(a, ast.AST) and isinstance(b, ast.AST):
                yield from self.walk(a, b, self._role(one, name, role))
            elif a != b:
                raise _Different

    @staticmethod
    def _constants(one: ast.Constant, two: ast.Constant, role: str) -> Iterator[Pair]:
        x, y = one.value, two.value
        if type(x) is not type(y):
            raise _Different
        if isinstance(x, str) and isinstance(y, str):
            yield Leaf(x, "text", one.lineno, role=role), Leaf(y, "text", two.lineno, role=role)
        elif isinstance(x, int | float | complex) and not isinstance(x, bool):
            yield (
                Leaf(repr(x), "number", one.lineno, role=role),
                Leaf(repr(y), "number", two.lineno, role=role),
            )
        elif x != y:
            raise _Different
