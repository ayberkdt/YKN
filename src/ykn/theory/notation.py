"""Formulas as text and as trees (ADR-0045, ADR-0054).

The language is small. Names, numbers (``0.1`` is one tenth), ``+ - * / ^ ( )``, the functions of
:data:`FUNCTIONS` and what is short for them (:data:`SHORT`: ``sinh(x)`` is read as
``(exp(x) - exp(-x))/2``), one relation, and ``'`` for the rate of change: ``x'`` is the rate of
``x`` and ``(v^2/2 - mu/r)'`` the rate of the whole expression.

For vectors there are ``dot(a, b)``, ``cross(a, b)``, ``norm(a)``, ``vec(a, b, c)`` and the
components ``r.x``, ``r.y``, ``r.z``. For what depends on the place there are ``grad(f)``,
``div(v)``, ``curl(v)``, ``lap(f)``, ``along(v, f)`` and ``d(f, x)``; ``u_xx`` is short for
``d(u, x, x)``.

A formula is text of an audited project: it is parsed here and never evaluated as code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

__all__ = [
    "AXES",
    "FUNCTIONS",
    "OPERATORS",
    "RELATIONS",
    "SHORT",
    "FormulaError",
    "NoVector",
    "Node",
    "TooManyRates",
    "parse",
    "parse_expression",
    "spelled_out",
    "written",
]

RELATIONS: Final = ("=", "!=", ">", ">=", "<", "<=")
#: Functions of one argument. What is known about them is in :meth:`Reader.facts`.
FUNCTIONS: Final = ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "exp", "log")
#: Functions that the others say as well; a formula with one of them is read as if it did.
SHORT: Final = ("sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "log2", "log10", "abs")
#: What takes or gives a vector, or asks how something changes with the place, with the number of
#: its arguments.
OPERATORS: Final = {
    "dot": (2,),
    "cross": (2,),
    "norm": (1,),
    "vec": (2, 3),
    "grad": (1,),
    "div": (1,),
    "curl": (1,),
    "lap": (1,),
    "along": (2,),
}
#: The directions, and the names of the places.
AXES: Final = "xyz"

MAX_LENGTH: Final = 2000
MAX_DEPTH: Final = 40
MAX_TREE: Final = 150
MAX_POWER: Final = 24
MAX_RATES: Final = 4
MAX_PLACES: Final = 8
_TOKEN: Final = re.compile(
    r"\s*(?:(?P<number>(?:[0-9]{1,40}(?:\.[0-9]{0,40})?|\.[0-9]{1,40})(?:[eE][+-]?[0-9]{1,3})?)"
    r"|(?P<name>[A-Za-z_][A-Za-z_0-9]*(?:\.[xyz](?:_[xyz]+)?(?![A-Za-z_0-9]))?)"
    r"|(?P<sign>\*\*|!=|>=|<=|[-+*/^()=<>',]))"
)


class FormulaError(ValueError):
    """The text is no formula of this language, or uses a quantity that nobody declared."""


class NoVector(FormulaError):
    """A number stands where an operator takes a vector."""


class TooManyRates(FormulaError):
    """A rate of change of a rate of change, more often than can be written."""


# --- the text as a tree --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Node:
    """A part of a formula as it was written.

    ``kind`` is ``number``, ``name``, ``call`` (``text`` is the function), ``add``,
    ``subtract``, ``negate``, ``times``, ``over``, ``power`` or ``rate`` (``power`` says which,
    or how many times). An ``operator`` is one of :data:`OPERATORS`, and ``change`` is ``d(f, x)``
    with the direction in ``text``.
    """

    kind: str
    parts: tuple[Node, ...] = ()
    text: str = ""
    power: int = 1

    def names(self) -> frozenset[str]:
        if self.kind == "name":
            return frozenset({self.text})
        return frozenset(n for part in self.parts for n in part.names())


#: Functions that a formula can have which is only worked out in numbers.
FURTHER: Final[Mapping[str, tuple[int, ...]]] = {
    **dict.fromkeys(("erf", "erfc", "gamma", "lgamma", "cbrt"), (1,)),
    **dict.fromkeys(("max", "min"), (2,)),
}


@dataclass(slots=True)
class _Text:
    text: str
    #: Whether any power is read, and the functions of :data:`FURTHER`.
    further: bool = False
    tokens: list[tuple[str, str, int]] = field(default_factory=list)
    at: int = 0
    depth: int = 0

    def __post_init__(self) -> None:
        if len(self.text) > MAX_LENGTH:
            raise FormulaError(f"a formula has at most {MAX_LENGTH} characters")
        place = 0
        while self.text[place:].strip():
            found = _TOKEN.match(self.text, place)
            if found is None:
                rest = self.text[place:].lstrip()
                raise FormulaError(f"cannot read {rest[:12]!r} in {self.text!r}")
            kind = str(found.lastgroup)
            self.tokens.append((kind, found[kind], found.start(kind)))
            place = found.end()

    def next(self) -> tuple[str, str]:
        return self.tokens[self.at][:2] if self.at < len(self.tokens) else ("end", "")

    def take(self, *signs: str) -> str | None:
        kind, text = self.next()
        if kind == "sign" and text in signs:
            self.at += 1
            return text
        return None

    def fail(self, expected: str) -> FormulaError:
        kind, text = self.next()
        found = repr(text) if kind != "end" else "the end"
        return FormulaError(f"expected {expected} before {found} in {self.text!r}")


def _sum(text: _Text) -> Node:
    text.depth += 1
    if text.depth > MAX_DEPTH:
        raise FormulaError(f"a formula nests at most {MAX_DEPTH} levels deep")
    out = _product(text)
    while sign := text.take("+", "-"):
        out = Node("add" if sign == "+" else "subtract", (out, _product(text)))
    text.depth -= 1
    return out


def _product(text: _Text) -> Node:
    minus = False
    while sign := text.take("+", "-"):
        minus ^= sign == "-"
    out = _power(text)
    while sign := text.take("*", "/"):
        out = Node("times" if sign == "*" else "over", (out, _signed(text)))
    kind, _ = text.next()
    if kind in ("name", "number") or text.next() == ("sign", "("):
        raise text.fail("'*'")
    return Node("negate", (out,)) if minus else out


def _signed(text: _Text) -> Node:
    if sign := text.take("+", "-"):
        inner = _power(text)
        return Node("negate", (inner,)) if sign == "-" else inner
    return _power(text)


def _power(text: _Text) -> Node:
    base = _atom(text)
    if not text.take("^", "**"):
        return base
    if text.further:
        return _any_power(text, base)
    inside = bool(text.take("("))
    minus = text.take("-", "+") == "-"
    kind, digits = text.next()
    if kind != "number" or not digits.isdigit():
        raise text.fail("a whole number as the power (write a root as sqrt(x))")
    text.at += 1
    if inside and not text.take(")"):
        raise text.fail("')' after a whole power (write a root as sqrt(x))")
    power = int(digits)
    if power > MAX_POWER:
        raise FormulaError(f"a power is at most {MAX_POWER} in {text.text!r}")
    if text.next() in (("sign", "^"), ("sign", "**")):
        raise text.fail("one power, not a power of a power,")
    raised = Node("power", (base,), power=power)
    return Node("over", (Node("number", text="1"), raised)) if minus else raised


def _any_power(text: _Text, base: Node) -> Node:
    """``Re^0.8`` and ``x^(1/3)``; a whole number stays the power that it is elsewhere."""
    minus = text.take("-", "+") == "-"
    if text.take("("):
        power = _sum(text)
        if not text.take(")"):
            raise text.fail("')'")
    else:
        power = _atom(text)
    if text.next() in (("sign", "^"), ("sign", "**")):
        raise text.fail("one power, not a power of a power,")
    if power.kind == "negate":
        minus, power = not minus, power.parts[0]
    if power.kind == "number" and power.text.isdigit() and int(power.text) <= MAX_POWER:
        raised = Node("power", (base,), power=int(power.text))
        return Node("over", (Node("number", text="1"), raised)) if minus else raised
    return Node("call", (base, Node("negate", (power,)) if minus else power), text="^")


def _atom(text: _Text) -> Node:
    kind, token = text.next()
    if text.take("("):
        out = _sum(text)
        if not text.take(")"):
            raise text.fail("')'")
    elif kind == "number":
        text.at += 1
        out = Node("number", text=token)
    elif kind == "name":
        text.at += 1
        out = _called(text, token) if text.take("(") else Node("name", text=token)
    else:
        raise text.fail("a quantity, a number or '('")
    times = 0
    while text.take("'"):
        times += 1
    if times > MAX_RATES:
        raise FormulaError(f"at most {MAX_RATES} rates of change in a row in {text.text!r}")
    return Node("rate", (out,), power=times) if times else out


def _called(text: _Text, function: str) -> Node:
    """A function of what stands in the brackets that were just opened."""
    further = text.further and function in FURTHER
    if function not in (*FUNCTIONS, *SHORT, *OPERATORS, "d") and not further:
        known = ", ".join((*FUNCTIONS, *SHORT, *OPERATORS, "d"))
        raise FormulaError(
            f"{function!r} is no function here ({known}); write a product with '*' in {text.text!r}"
        )
    parts = [_sum(text)]
    while text.take(","):
        parts.append(_sum(text))
    if not text.take(")"):
        raise text.fail("')'")
    if function == "d":
        directions = [part.text if part.kind == "name" else "" for part in parts[1:]]
        if not directions or any(d not in AXES for d in directions) or "" in directions:
            raise FormulaError(
                f"d(f, x) is how f changes along x, y or z, in {text.text!r}; how it changes "
                "with time is f'"
            )
        out = parts[0]
        for direction in sorted(directions):  # the order does not matter
            out = Node("change", (out,), text=direction)
        return out
    wanted = FURTHER[function] if further else OPERATORS.get(function, (1,))
    if len(parts) not in wanted:
        takes = " or ".join(map(str, wanted))
        raise FormulaError(f"{function}() takes {takes}, not {len(parts)}, in {text.text!r}")
    if function in SHORT:
        return spelled_out(function, parts[0])
    return Node("operator" if function in OPERATORS else "call", tuple(parts), text=function)


def spelled_out(function: str, x: Node) -> Node:
    """What a function of :data:`SHORT` is, in terms of :data:`FUNCTIONS`."""

    def number(n: int) -> Node:
        return Node("number", text=str(n))

    def call(name: str, inner: Node) -> Node:
        return Node("call", (inner,), text=name)

    square = Node("power", (x,), power=2)
    match function:
        case "abs":
            return call("sqrt", square)
        case "log2" | "log10":
            return Node("over", (call("log", x), call("log", number(int(function[3:])))))
        case "asinh":
            return call("log", Node("add", (x, call("sqrt", Node("add", (square, number(1)))))))
        case "acosh":
            root = call("sqrt", Node("subtract", (square, number(1))))
            return call("log", Node("add", (x, root)))
        case "atanh":
            share = Node("over", (Node("add", (number(1), x)), Node("subtract", (number(1), x))))
            return Node("over", (call("log", share), number(2)))
    up, down = call("exp", x), call("exp", Node("negate", (x,)))
    difference, total = Node("subtract", (up, down)), Node("add", (up, down))
    if function == "tanh":
        return Node("over", (difference, total))
    return Node("over", (difference if function == "sinh" else total, number(2)))


def parse(text: str, *, further: bool = False) -> tuple[Node, str, Node]:
    """``(left, relation, right)`` of a formula; a formula without a relation is refused.

    With ``further`` powers such as ``x^0.8`` and the functions of :data:`FURTHER` are read as
    well. No theory has them, but they can be worked out and compared with code.
    """
    source = _Text(text, further)
    left = _sum(source)
    relation = source.take(*RELATIONS)
    if relation is None:
        raise source.fail("one of " + " ".join(RELATIONS))
    right = _sum(source)
    if source.next()[0] != "end":
        raise source.fail("the end of the formula")
    return _shallow(left), relation, _shallow(right)


def parse_expression(text: str, *, further: bool = False) -> Node:
    """An expression without a relation; ``further`` as for :func:`parse`."""
    source = _Text(text, further)
    out = _sum(source)
    if source.next()[0] != "end":
        raise source.fail("the end of the expression")
    return _shallow(out)


def _shallow(node: Node) -> Node:
    """The tree, if whoever walks it does not get lost: a long sum is a deep tree."""
    layer, depth = [node], 0
    while layer:
        layer, depth = [part for own in layer for part in own.parts], depth + 1
        if depth > MAX_TREE:
            raise FormulaError(f"a formula has at most {MAX_TREE} terms or factors in a row")
    return node


# --- writing -------------------------------------------------------------------------------


def written(node: Node) -> str:
    """The formula as text, which :func:`parse_expression` reads back."""
    return _written(node)[0]


#: How tightly a part holds together: a sum, a product, a sign, a power, a name.
_SUM, _PRODUCT, _SIGN, _POWER, _ATOM = range(5)


def _written(node: Node) -> tuple[str, int]:
    def inside(part: Node, least: int) -> str:
        text, tight = _written(part)
        return text if tight >= least else f"({text})"

    parts = node.parts
    match node.kind:
        case "number" | "name":
            return node.text, _ATOM
        case "add" | "subtract":
            sign = "+" if node.kind == "add" else "-"
            right = inside(parts[1], _SUM if node.kind == "add" else _PRODUCT)
            right = f"({right})" if right.startswith("-") else right
            return f"{inside(parts[0], _SUM)} {sign} {right}", _SUM
        case "times":
            return f"{inside(parts[0], _PRODUCT)}*{inside(parts[1], _SIGN + 1)}", _PRODUCT
        case "over":
            return f"{inside(parts[0], _PRODUCT)}/{inside(parts[1], _POWER)}", _PRODUCT
        case "negate":
            return f"-{inside(parts[0], _PRODUCT)}", _SUM
        case "power":
            return f"{inside(parts[0], _ATOM)}^{node.power}", _POWER
        case "rate":
            return inside(parts[0], _ATOM) + "'" * node.power, _ATOM
        case "change":
            return f"d({_written(parts[0])[0]}, {node.text})", _ATOM
    if node.text == "^":  # a power that is no whole number, for what was read from code
        power, tight = _written(parts[1])
        return f"{inside(parts[0], _ATOM)}^{power if tight == _ATOM else f'({power})'}", _POWER
    return f"{node.text}({', '.join(_written(p)[0] for p in parts)})", _ATOM
