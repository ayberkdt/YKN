"""The steps of a function as formulas that a person reads and that :mod:`ykn.theory` can use.

A result is written out in terms of the inputs. What is used more than once and has a name in the
source keeps that name and is written on a line of its own, as an author would do it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Final

from ykn.rounding.program import Step, Test
from ykn.theory.formulas import FUNCTIONS, Node

__all__ = ["FOREIGN", "NoFormula", "Notation", "algebra", "number_text", "shown", "size", "written"]

#: Parts that are used more than once and are larger than this get a name of their own.
MOST_REPEATED: Final = 12
#: A formula that is larger than this is cut at the names that the source has.
MOST_AT_ONCE: Final = 40

_NAME: Final = re.compile(r"[^A-Za-z0-9_]+")
_OPERATIONS: Final = {
    "add": "add",
    "subtract": "subtract",
    "multiply": "times",
    "divide": "over",
    "negate": "negate",
    "gap": "subtract",
}
#: What a function of the C library is in the functions that a theory knows.
_KNOWN: Final = frozenset(FUNCTIONS)


#: Steps that are no operation of algebra.
FOREIGN: Final = frozenset({"call", "maximum", "minimum", "atan2"})


class NoFormula(ValueError):
    """An operation that the language of theories does not have."""


def _number(value: Fraction | int) -> Node:
    value = Fraction(value)
    if value < 0:
        return Node("negate", (_number(-value),))
    text = number_text(value)
    if "/" in text:
        top, bottom = text.split("/")
        return Node("over", (Node("number", text=top), Node("number", text=bottom)))
    return Node("number", text=text)


def number_text(value: Fraction) -> str:
    """A number as a person writes it: a short decimal, a power of ten, or a fraction."""
    if value < 0:
        return "-" + number_text(-value)
    top, bottom = value.numerator, value.denominator
    if bottom == 1:
        digits = str(top)
        zeros = len(digits) - len(digits.rstrip("0"))
        if zeros >= 5 and len(digits) > 7:
            head = digits[:-zeros]
            return f"{head[0]}{'.' + head[1:] if head[1:] else ''}e{len(digits) - 1}"
        return digits
    places = 0
    rest = bottom
    for prime in (2, 5):
        count = 0
        while rest % prime == 0:
            rest //= prime
            count += 1
        places = max(places, count)
    if rest != 1 or places > 40:
        return f"{top}/{bottom}"
    digits = str(top * 10**places // bottom)
    if places - len(digits) >= 3:  # 1.2e-5
        head = digits.rstrip("0")
        power = places - len(digits) + 1
        return f"{head[0]}{'.' + head[1:] if head[1:] else ''}e-{power}"
    digits = digits.rjust(places + 1, "0")
    return f"{digits[:-places]}.{digits[-places:]}".rstrip("0")


def size(node: Node) -> int:
    return 1 + sum(map(size, node.parts))


@dataclass(slots=True)
class Notation:
    """The names of everything that a formula mentions, and the definitions that come with it."""

    steps: Sequence[Step]
    #: What the source calls the result of a step.
    names: Mapping[int, str]
    #: The steps that are kept as names, with their definitions, in the order of the source.
    kept: dict[int, str] = field(default_factory=dict)
    #: The names of inputs and constants, with what they are called in the source.
    symbols: dict[int, str] = field(default_factory=dict)
    _taken: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self._taken.add("pi")

    def fresh(self, wanted: str) -> str:
        """A name that no step has yet."""
        return self._free_name(_short(wanted))

    def _free_name(self, wanted: str) -> str:
        name, k = wanted, 1
        while name in self._taken:
            k += 1
            name = f"{wanted}_{k}"
        self._taken.add(name)
        return name

    def keep(
        self, results: Iterable[int], tests: Iterable[Test] = (), *, apart: bool = False
    ) -> None:
        """Decide which steps are written on a line of their own.

        With ``apart`` that is every step for which algebra has no operation, and every step that
        has a name in the source.
        """
        ends = [*results, *(i for t in tests for i in (t.left, t.right))]
        uses: dict[int, int] = {}
        reached = set(ends)
        for i in range(max(ends, default=-1), -1, -1):
            if i in reached:
                for a in dict.fromkeys(self.steps[i].args):
                    uses[a] = uses.get(a, 0) + 1
                    reached.add(a)
        for i in sorted(reached):
            step = self.steps[i]
            if step.op == "input" or (step.op == "number" and step.name):
                self.symbols[i] = self._free_name(_short(step.name))
        sizes: dict[int, int] = {}
        for i in sorted(reached):
            step = self.steps[i]
            if i in self.symbols or not step.args:
                sizes[i] = 1
                continue
            sizes[i] = 1 + sum(sizes[a] for a in step.args)
            repeated = uses.get(i, 0) > 1 and sizes[i] > 2
            named = i in self.names
            if apart and (step.op in FOREIGN or named):
                wanted = self.names.get(i) or step.name.partition("(")[0].rpartition(".")[2]
                self.kept[i] = self._free_name(_short(wanted or step.op))
                sizes[i] = 1
                continue
            if i in ends and uses.get(i, 0) == 0:
                continue
            named_large = named and sizes[i] > MOST_AT_ONCE
            unwieldy = named or sizes[i] > MOST_REPEATED or step.op == "call"
            if named_large or (repeated and unwieldy):
                self.kept[i] = ""
            if i in self.kept:
                self.kept[i] = self._free_name(_short(self.names.get(i, "k")))
                sizes[i] = 1

    def name(self, i: int) -> str | None:
        return self.symbols.get(i) or self.kept.get(i)

    def weight(self, ends: Iterable[int]) -> int:
        """How many parts the formulas of some steps have together when they are written out.

        Only counted, not written: a loop that uses a value twice in each turn doubles the formula
        every time.
        """
        tops = set(ends)
        reached, waiting = set(tops), list(tops)
        while waiting:
            i = waiting.pop()
            if i in tops or self.name(i) is None:
                more = set(self.steps[i].args) - reached
                reached |= more
                waiting += more
        whole: dict[int, int] = {}
        for i in sorted(reached):
            whole[i] = 1
            if i in tops or self.name(i) is None:
                named = (self.name(a) is not None for a in self.steps[i].args)
                parts = zip(self.steps[i].args, named, strict=True)
                whole[i] += sum(1 if short else whole[a] for a, short in parts)
        return sum(whole[i] for i in tops)


def _short(name: str) -> str:
    """``self.mu`` as ``mu``, ``r[0]`` as ``r_0``: a name that a formula can have."""
    if re.fullmatch(r"[a-z_]+(\\.[a-z_]+)*\\.[A-Za-z]\\w*", name) and not name.startswith("self."):
        name = name.rpartition(".")[2]
    name = name.removeprefix("self.")
    name = _NAME.sub("_", name).strip("_")
    if not name or not name[0].isalpha():
        name = f"x_{name}".rstrip("_")
    return name[:36]


# --- for people ---------------------------------------------------------------------------------


def shown(notation: Notation, i: int, *, top: bool = False) -> Node:
    """The formula of a step; with ``top`` the definition of one that has a name."""
    name = notation.name(i)
    if name is not None and not (top and i in notation.kept):
        return Node("name", text=name)
    step = notation.steps[i]

    def part(a: int) -> Node:
        return shown(notation, a)

    match step.op:
        case "number":
            assert step.value is not None
            return _number(step.value)
        case "constant":
            return Node("name", text="pi") if step.name == "pi" else _call("exp", _number(1))
        case "multiply" if step.args[0] == step.args[1]:
            return _power(part(step.args[0]), Fraction(2))
        case "power":
            assert step.value is not None
            return _power(part(step.args[0]), step.value)
        case "raise":
            return Node("call", (part(step.args[0]), part(step.args[1])), "^")
        case "total" | "fsum":
            return _sum([part(a) for a in step.args])
        case "dot":
            return _sum(_products(notation, step))
        case "hypot":
            return _call("sqrt", _sum([_power(part(a), Fraction(2)) for a in step.args]))
        case "call":
            function = step.name.partition("(")[0].rpartition(".")[2]
            tail = step.name.partition("(")[2]
            label = step.name[step.name.rindex(")") + 1 :] if ")" in step.name else ""
            if not tail and "[" in step.name:
                function, _, label = step.name.rpartition(".")[2].partition("[")
                label = "[" + label
            return Node("call", tuple(part(a) for a in step.args), function + label)
        case "maximum" | "minimum" | "absolute":
            word = {"maximum": "max", "minimum": "min", "absolute": "abs"}[step.op]
            return Node("call", tuple(part(a) for a in step.args), word)
    if step.op in _OPERATIONS:
        return _simple(_OPERATIONS[step.op], [part(a) for a in step.args])
    return Node("call", tuple(part(a) for a in step.args), step.op)


def _call(function: str, *parts: Node) -> Node:
    return Node("call", parts, function)


def _products(notation: Notation, step: Step) -> list[Node]:
    pairs = zip(step.args[::2], step.args[1::2], strict=True)
    return [
        _power(shown(notation, a), Fraction(2))
        if a == b
        else _simple("times", [shown(notation, a), shown(notation, b)])
        for a, b in pairs
    ]


def _sum(parts: Sequence[Node]) -> Node:
    out = parts[0]
    for part in parts[1:]:
        out = _simple("add", [out, part])
    return out


def _is(node: Node, text: str) -> bool:
    return node.kind == "number" and node.text == text


def _simple(kind: str, parts: list[Node]) -> Node:
    """A part of a formula without what an author would leave out: ``1*x``, ``x + 0``, ``--x``."""
    if kind == "times":
        if _is(parts[0], "1"):
            return parts[1]
        if _is(parts[1], "1"):
            return parts[0]
        if parts[0].kind == "negate":
            return _simple("negate", [_simple("times", [parts[0].parts[0], parts[1]])])
    if kind == "over" and _is(parts[1], "1"):
        return parts[0]
    if kind == "over" and parts[0].kind == "negate":
        return _simple("negate", [_simple("over", [parts[0].parts[0], parts[1]])])
    if kind in ("add", "subtract") and _is(parts[1], "0"):
        return parts[0]
    if kind == "add" and _is(parts[0], "0"):
        return parts[1]
    if kind == "subtract" and _is(parts[0], "0"):
        return _simple("negate", [parts[1]])
    if kind in ("add", "subtract") and parts[1].kind == "negate":
        return Node("subtract" if kind == "add" else "add", (parts[0], parts[1].parts[0]))
    if kind == "negate" and parts[0].kind == "negate":
        return parts[0].parts[0]
    return Node(kind, tuple(parts))


def _power(base: Node, exponent: Fraction) -> Node:
    if exponent == 0:
        return _number(1)
    if exponent < 0:
        return Node("over", (_number(1), _power(base, -exponent)))
    if exponent.denominator == 2:
        root = _call("sqrt", base)
        return root if exponent.numerator == 1 else Node("power", (root,), power=exponent.numerator)
    if exponent.denominator != 1:
        return Node("call", (base, _number(exponent)), "^")
    n = exponent.numerator
    if n == 1:
        return base
    if base.kind == "power":
        return Node("power", base.parts, power=base.power * n)
    return Node("power", (base,), power=n)


def written(node: Node) -> str:
    """The formula as text, in the language of theories where that has the operation."""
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
    if node.text == "^":
        power, tight = _written(parts[1])
        return f"{inside(parts[0], _ATOM)}^{power if tight == _ATOM else f'({power})'}", _POWER
    return f"{node.text}({', '.join(_written(p)[0] for p in parts)})", _ATOM


# --- for a theory ---------------------------------------------------------------------------------


def algebra(notation: Notation, i: int, *, top: bool = False) -> Node:
    """The formula of a step in the language of :mod:`ykn.theory`.

    Raises :class:`NoFormula` for what that language does not have.
    """
    return _known(shown(notation, i, top=top))


def _known(node: Node) -> Node:
    parts = tuple(_known(part) for part in node.parts)
    if node.kind != "call":
        return Node(node.kind, parts, node.text, node.power)
    if node.text in _KNOWN:
        return Node("call", parts, node.text)
    x = parts[0] if parts else None
    match node.text:
        case "abs" if x is not None:
            return _call("sqrt", Node("power", (x,), power=2))
        case "log1p" if x is not None:
            return _call("log", Node("add", (_number(1), x)))
        case "expm1" if x is not None:
            return Node("subtract", (_call("exp", x), _number(1)))
        case "log2" | "log10" if x is not None:
            base = _call("log", _number(2 if node.text == "log2" else 10))
            return Node("over", (_call("log", x), base))
        case "sinh" | "cosh" | "tanh" if x is not None:
            up, down = _call("exp", x), _call("exp", Node("negate", (x,)))
            difference, total = Node("subtract", (up, down)), Node("add", (up, down))
            if node.text == "tanh":
                return Node("over", (difference, total))
            top = difference if node.text == "sinh" else total
            return Node("over", (top, _number(2)))
        case "^" if len(parts) == 2:
            return _call("exp", Node("times", (parts[1], _call("log", parts[0]))))
    raise NoFormula(f"{node.text} has no formula in a theory")
