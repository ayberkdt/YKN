"""Formulas about vectors and fields, written out in components (ADR-0054).

``r'' = -mu*r/norm(r)^3`` is three equations for the three components of ``r``, and that is how
algebra gets it: this module turns the tree of such a formula into one tree for each component,
in which every name is a number again. ``r.x`` is a component, ``d(f, x)`` how something changes
along ``x``, and the operators are what books define them to be::

    dot(a, b) = a.x*b.x + a.y*b.y + a.z*b.z        div(v)  = d(v.x, x) + d(v.y, y) + d(v.z, z)
    norm(a)   = sqrt(dot(a, a))                    grad(f) = (d(f, x), d(f, y), d(f, z))
    cross(a, b).x = a.y*b.z - a.z*b.y              curl(v).x = d(v.z, y) - d(v.y, z)
    lap(f)    = div(grad(f)), for a vector in each component
    along(v, f) = v.x*d(f, x) + v.y*d(f, y) + v.z*d(f, z), for a vector f in each component

The components are those along three fixed directions at right angles to each other. In a plane,
``cross`` and ``curl`` are numbers: the component that points out of it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from ykn.theory.notation import AXES, FormulaError, Node, NoVector

__all__ = ["Written", "written_out"]

#: A number, or the components of a vector.
Written = Node | tuple[Node, ...]

_ZERO: Final = Node("number", text="0")


def written_out(
    node: Node, vectors: Mapping[str, Sequence[str]], size: int | None = None
) -> Written:
    """The tree of a formula with components in the place of vectors.

    ``vectors`` has the names of the components of each vector, ``size`` says in how many
    dimensions the theory is. Without one every vector has its own length.
    """
    if node.kind == "number":
        return node
    if node.kind == "name":
        if node.text in vectors:
            return tuple(Node("name", text=own) for own in vectors[node.text])
        return node
    parts = [written_out(part, vectors, size) for part in node.parts]
    if node.kind == "operator":
        return _OPERATORS[node.text](parts, AXES[: size or 0])
    if all(isinstance(part, Node) for part in parts):
        scalars = tuple(part for part in parts if isinstance(part, Node))
        return node if scalars == node.parts else _with(node, scalars)
    if node.kind in ("add", "subtract"):
        one, two = parts
        if isinstance(one, Node) or isinstance(two, Node):
            word = "added to" if node.kind == "add" else "taken from"
            raise FormulaError(f"a number cannot be {word} a vector")
        return tuple(_with(node, pair) for pair in _pairs(one, two))
    if node.kind in ("negate", "rate", "change"):
        return tuple(_with(node, (own,)) for own in _vector(parts[0], node.kind))
    if node.kind == "times":
        one, two = parts
        if isinstance(one, Node) and not isinstance(two, Node):
            return tuple(_with(node, (one, own)) for own in two)
        if isinstance(two, Node) and not isinstance(one, Node):
            return tuple(_with(node, (own, two)) for own in one)
        raise FormulaError("the product of two vectors is dot(a, b) or cross(a, b)")
    if node.kind == "over":
        above, below = parts
        if not isinstance(below, Node):
            raise FormulaError("nothing can be divided by a vector")
        return tuple(_with(node, (own, below)) for own in _vector(above, "over"))
    if node.kind == "power":
        raise FormulaError("the square of a vector is dot(a, a)")
    raise FormulaError(f"{node.text}() takes a number, not a vector")


def _with(node: Node, parts: tuple[Node, ...]) -> Node:
    return Node(node.kind, parts, node.text, node.power)


def _pairs(one: Sequence[Node], two: Sequence[Node]) -> list[tuple[Node, Node]]:
    """The components of two vectors side by side."""
    if len(one) != len(two):
        raise FormulaError(f"a vector of {len(one)} numbers does not go with one of {len(two)}")
    return list(zip(one, two, strict=True))


def _vector(value: Written, who: str) -> tuple[Node, ...]:
    if isinstance(value, Node):
        raise NoVector(f"{who}() takes a vector")
    return value


def _number(value: Written, who: str) -> Node:
    if not isinstance(value, Node):
        raise FormulaError(f"{who}() takes a number, not a vector")
    return value


def _sum(terms: Sequence[Node]) -> Node:
    out = terms[0]
    for term in terms[1:]:
        out = Node("add", (out, term))
    return out


def _times(one: Node, two: Node) -> Node:
    return Node("times", (one, two))


def _less(one: Node, two: Node) -> Node:
    return Node("subtract", (one, two))


def _along(value: Node, axis: str) -> Node:
    return Node("change", (value,), text=axis)


def _dot(parts: Sequence[Written], _: str) -> Written:
    one, two = (_vector(part, "dot") for part in parts)
    if one == two:  # a square shows that it is not negative
        return _sum([Node("power", (own,), power=2) for own in one])
    return _sum([_times(a, b) for a, b in _pairs(one, two)])


def _norm(parts: Sequence[Written], axes: str) -> Written:
    square = _dot([_vector(parts[0], "norm")] * 2, axes)
    assert isinstance(square, Node)
    return Node("call", (square,), text="sqrt")


def _cross(parts: Sequence[Written], _: str) -> Written:
    a, b = (_vector(part, "cross") for part in parts)
    _pairs(a, b)

    def across(i: int, k: int) -> Node:
        return _less(_times(a[i], b[k]), _times(a[k], b[i]))

    return across(0, 1) if len(a) == 2 else (across(1, 2), across(2, 0), across(0, 1))


def _vec(parts: Sequence[Written], axes: str) -> Written:
    if axes and len(parts) != len(axes):
        raise FormulaError(f"vec() takes {len(axes)} components here, not {len(parts)}")
    return tuple(_number(part, "vec") for part in parts)


def _grad(parts: Sequence[Written], axes: str) -> Written:
    value = _number(parts[0], "grad")
    return tuple(_along(value, axis) for axis in axes)


def _div(parts: Sequence[Written], axes: str) -> Written:
    value = _vector(parts[0], "div")
    return _sum([_along(own, axis) for own, axis in zip(value, axes, strict=True)])


def _curl(parts: Sequence[Written], axes: str) -> Written:
    value = _vector(parts[0], "curl")

    def around(i: int, k: int) -> Node:
        return _less(_along(value[k], axes[i]), _along(value[i], axes[k]))

    return around(0, 1) if len(value) == 2 else (around(1, 2), around(2, 0), around(0, 1))


def _lap(parts: Sequence[Written], axes: str) -> Written:
    def of(value: Node) -> Node:
        return _sum([_along(_along(value, axis), axis) for axis in axes])

    value = parts[0]
    return of(value) if isinstance(value, Node) else tuple(of(own) for own in value)


def _along_a_vector(parts: Sequence[Written], axes: str) -> Written:
    way, value = _vector(parts[0], "along"), parts[1]

    def of(own: Node) -> Node:
        each = zip(way, axes, strict=True)
        return _sum([_times(part, _along(own, axis)) for part, axis in each])

    return of(value) if isinstance(value, Node) else tuple(of(own) for own in value)


_OPERATORS: Final[Mapping[str, Callable[[Sequence[Written], str], Written]]] = {
    "dot": _dot,
    "cross": _cross,
    "norm": _norm,
    "vec": _vec,
    "grad": _grad,
    "div": _div,
    "curl": _curl,
    "lap": _lap,
    "along": _along_a_vector,
}


def zeros(size: int) -> tuple[Node, ...]:
    """The vector 0, which is written as the number."""
    return (_ZERO,) * size
