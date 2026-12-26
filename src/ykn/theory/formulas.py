"""Formulas as people write them, read into exact algebra (ADR-0045).

``F = G*m1*m2/(d1 + d2)^2`` is read as the polynomial ``F*(d1 + d2)^2 - G*m1*m2`` that has to be
zero, and as the remark that the formula divides by ``d1 + d2``. What a formula relies on without
saying it comes with it: what it divides by, and which quantities were held constant when a rate
of change was taken.

The language is small. Names, numbers (``0.1`` is one tenth), ``+ - * / ^ ( )``, the functions of
:data:`FUNCTIONS`, one relation, and ``'`` for the rate of change: ``x'`` is the rate of ``x`` and
``(v^2/2 - mu/r)'`` the rate of the whole expression. A formula is text of an audited project: it
is parsed here and never evaluated as code.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from math import comb, isqrt
from typing import Final

from ykn.theory.polynomials import MAX_DIGITS, ONE, ZERO, Polynomial, constant, lengthy, name
from ykn.theory.signs import fits, written_sign

__all__ = [
    "FUNCTIONS",
    "RELATIONS",
    "Fact",
    "Formula",
    "FormulaError",
    "Node",
    "Ratio",
    "Reader",
    "Sized",
    "TooManyRates",
    "parse",
    "parse_expression",
]

RELATIONS: Final = ("=", "!=", ">", ">=", "<", "<=")
#: Functions of one argument. What is known about them is in :meth:`Reader.facts`.
FUNCTIONS: Final = ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "exp", "log")
#: What undoes which: ``asin(x)`` is the angle from -pi/2 to pi/2 whose sine is ``x``.
_INVERSE: Final = {"asin": "sin", "acos": "cos", "atan": "tan"}

MAX_LENGTH: Final = 2000
MAX_DEPTH: Final = 40
MAX_TREE: Final = 150
MAX_POWER: Final = 24
MAX_RATES: Final = 4
#: The highest degree of a formula once its products are multiplied out, and its most terms.
MAX_DEGREE: Final = 200
MAX_TERMS: Final = 2000

_TOKEN: Final = re.compile(
    r"\s*(?:(?P<number>(?:[0-9]{1,40}(?:\.[0-9]{0,40})?|\.[0-9]{1,40})(?:[eE][+-]?[0-9]{1,3})?)"
    r"|(?P<name>[A-Za-z_][A-Za-z_0-9]*)|(?P<sign>\*\*|!=|>=|<=|[-+*/^()=<>']))"
)


class FormulaError(ValueError):
    """The text is no formula of this language, or uses a quantity that nobody declared."""


class TooManyRates(FormulaError):
    """A rate of change of a rate of change, more often than can be written."""


# --- the text as a tree --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Node:
    """A part of a formula as it was written.

    ``kind`` is ``number``, ``name``, ``call`` (``text`` is the function), ``add``,
    ``subtract``, ``negate``, ``times``, ``over``, ``power`` or ``rate`` (``power`` says which,
    or how many times).
    """

    kind: str
    parts: tuple[Node, ...] = ()
    text: str = ""
    power: int = 1

    def names(self) -> frozenset[str]:
        if self.kind == "name":
            return frozenset({self.text})
        return frozenset(n for part in self.parts for n in part.names())


@dataclass(slots=True)
class _Text:
    text: str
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
        if text.take("("):
            if token not in FUNCTIONS:
                known = ", ".join(FUNCTIONS)
                raise FormulaError(
                    f"{token!r} is no function here ({known}); write a product with '*' in "
                    f"{text.text!r}"
                )
            out = Node("call", (_sum(text),), text=token)
            if not text.take(")"):
                raise text.fail("')'")
        else:
            out = Node("name", text=token)
    else:
        raise text.fail("a quantity, a number or '('")
    times = 0
    while text.take("'"):
        times += 1
    if times > MAX_RATES:
        raise FormulaError(f"at most {MAX_RATES} rates of change in a row in {text.text!r}")
    return Node("rate", (out,), power=times) if times else out


def parse(text: str) -> tuple[Node, str, Node]:
    """``(left, relation, right)`` of a formula; a formula without a relation is refused."""
    source = _Text(text)
    left = _sum(source)
    relation = source.take(*RELATIONS)
    if relation is None:
        raise source.fail("one of " + " ".join(RELATIONS))
    right = _sum(source)
    if source.next()[0] != "end":
        raise source.fail("the end of the formula")
    return _shallow(left), relation, _shallow(right)


def parse_expression(text: str) -> Node:
    """An expression without a relation."""
    source = _Text(text)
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


# --- values --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Ratio:
    """A polynomial over a product of powers of polynomials, none of which is a constant."""

    top: Polynomial
    below: tuple[tuple[Polynomial, int], ...] = ()

    def __str__(self) -> str:
        if not self.below:
            return str(self.top)
        above = f"({self.top})" if len(self.top.terms) > 1 else str(self.top)
        parts = [
            (f"({f})" if len(f.terms) > 1 else str(f)) + (f"^{p}" if p > 1 else "")
            for f, p in self.below
        ]
        under = "*".join(parts)
        return f"{above}/({under})" if len(parts) > 1 else f"{above}/{under}"

    def inverse(self) -> Ratio:
        """1 divided by this one, with the factors below written as they are everywhere."""
        scale, factors = factors_of(self.top)
        return ratio(self.bottom() * (1 / scale), factors)

    def bottom(self) -> Polynomial:
        out = ONE
        for factor, power in self.below:
            out = out * factor**power
        return out


def ratio(top: Polynomial, below: Mapping[Polynomial, int] | None = None) -> Ratio:
    """``top`` over the product, with the factors of the product taken out of ``top``."""
    kept: dict[Polynomial, int] = {}
    for factor, power in (below or {}).items():
        while power and top:
            less = top.divided(factor)
            if less is None:
                break
            top, power = less, power - 1
        if power and top:
            kept[factor] = power
    return Ratio(top, tuple(sorted(kept.items(), key=lambda item: str(item[0]))))


def _add(one: Ratio, two: Ratio) -> Ratio:
    a, b = dict(one.below), dict(two.below)
    both = {f: max(a.get(f, 0), b.get(f, 0)) for f in [*a, *b]}
    first, second = one.top, two.top
    for factor, power in both.items():
        first = first * factor ** (power - a.get(factor, 0))
        second = second * factor ** (power - b.get(factor, 0))
    return ratio(first + second, both)


def _times(one: Ratio, two: Ratio) -> Ratio:
    below = dict(one.below)
    for factor, power in two.below:
        below[factor] = below.get(factor, 0) + power
    return ratio(one.top * two.top, below)


def factors_of(polynomial: Polynomial) -> tuple[Fraction, dict[Polynomial, int]]:
    """``(c, {factor: power})`` with a product equal to ``polynomial``: names, then the rest."""
    scale, rest = polynomial.primitive()
    shared = rest.common()
    out = {name(quantity): power for quantity, power in shared}
    rest = rest.over(shared)
    if rest.constant() is None:
        out[rest] = 1
    else:
        scale *= rest.terms[()]
    return scale, out


# --- reading -------------------------------------------------------------------------------


#: Something with the sign it has to have: ``(a + b, "nonnegative")`` for ``sqrt(a + b)``.
Sized = tuple[Polynomial, str]


@dataclass(frozen=True, slots=True)
class Fact:
    """Something mathematics says about a function that a formula uses: ``zero`` is 0.

    It holds where the function has a meaning. ``where`` says what that takes; ``None`` when the
    function has a meaning everywhere.
    """

    says: str
    zero: Polynomial
    where: Sized | None = None


@dataclass(frozen=True, slots=True)
class Formula:
    """A formula that was read. It holds when ``difference`` stands in ``relation`` to 0."""

    text: str
    left: Node
    relation: str
    right: Node
    difference: Ratio
    #: What the text divides by. It has no meaning where one of these is 0.
    divides_by: tuple[Polynomial, ...]
    #: The quantities that were taken to be constant when a rate of change was formed.
    held: frozenset[str]
    #: What stands in a root or a logarithm, with the sign it needs. Without that sign the text
    #: has no meaning either. What shows its sign by the way it is written is left out.
    inside: tuple[Sized, ...] = ()
    #: The quantities whose declared signs it takes to show that.
    relies_on: frozenset[str] = frozenset()

    @property
    def zero(self) -> Polynomial:
        """For an equation: the polynomial that is 0 exactly where it holds and has a meaning."""
        return self.difference.top


@dataclass(slots=True)
class _Used:
    divides_by: dict[Polynomial, None] = field(default_factory=dict)
    held: set[str] = field(default_factory=set)
    inside: dict[Sized, None] = field(default_factory=dict)
    relies_on: set[str] = field(default_factory=set)


#: The sign that the argument of a function must have.
_NEEDS: Final[Mapping[str, str]] = {"sqrt": "nonnegative", "log": "positive"}
#: Functions of ``-x`` that are the same as of ``x``, or their negative.
_MIRRORED: Final = ("sin", "cos", "tan", "asin", "atan")


class Reader:
    """Reads formulas over declared quantities.

    ``signs`` maps every declared quantity to ``positive``, ``nonnegative``, ``nonzero`` or
    ``any``. ``varying`` are the ones that change with time and ``time`` is the name of time
    itself, if a formula mentions it. Every other quantity is constant.
    """

    def __init__(
        self,
        signs: Mapping[str, str],
        varying: Collection[str] = (),
        time: str | None = None,
    ) -> None:
        self.signs = dict(signs)
        self.varying = frozenset(varying)
        self.time = time
        #: The functions in the formulas read so far: the name they have in a polynomial, the
        #: function and its argument.
        self.calls: dict[str, tuple[str, Ratio]] = {}
        #: Those whose argument was once written so that its sign shows, as in
        #: ``sqrt((x - 1)^2 + y^2)``, and the quantities whose declared signs that takes. They
        #: have a meaning wherever these quantities have their signs.
        self._plain: dict[str, tuple[str, ...]] = {}

    def read(self, text: str) -> Formula:
        left, relation, right = parse(text)
        used = _Used()
        difference = _add(
            self._value(left, used),
            _times(Ratio(constant(-1)), self._value(right, used)),
        )
        return Formula(
            text,
            left,
            relation,
            right,
            difference,
            tuple(used.divides_by),
            frozenset(used.held),
            tuple(used.inside),
            frozenset(used.relies_on),
        )

    def expression(self, text: str) -> Ratio:
        """The value of a formula without a relation."""
        return self._value(parse_expression(text), _Used())

    def value(self, node: Node) -> Ratio:
        """The value of a part of a formula that was read before."""
        return self._value(node, _Used())

    # --- what is known without an assumption ----------------------------------------------

    def sign(self, quantity: str) -> str:
        """The sign that a name has by its declaration, or as a function of any argument."""
        if quantity in self.calls:
            function, argument = self.calls[quantity]
            inner = self._angle_of(argument) if function in ("sin", "cos") else None
            if inner is not None:  # cos(asin(x)), sin(acos(x)) and cos(atan(x))
                known = {("cos", "asin"), ("sin", "acos")}
                if (function, inner[0]) in known:
                    return "nonnegative"
                return "positive" if (function, inner[0]) == ("cos", "atan") else "any"
            return {"exp": "positive", "sqrt": "nonnegative", "acos": "nonnegative"}.get(
                function, "any"
            )
        return self.signs.get(quantity, "any")

    def _angle_of(self, argument: Ratio) -> tuple[str, Ratio] | None:
        """``("asin", x)`` when the argument of a function is ``asin(x)`` itself."""
        if argument.below or len(argument.top.terms) != 1:
            return None
        names = argument.top.names()
        if len(names) != 1:
            return None
        (own,) = names
        function, inner = self.calls.get(own, ("", argument))
        plain = argument.top == name(own) and function in _INVERSE
        return (function, inner) if plain else None

    def _inverse_fact(self, quantity: str, function: str, argument: Ratio) -> Fact | None:
        """``sin(asin(x)) = x`` and what goes with it."""
        found = self._angle_of(argument)
        if found is None:
            return None
        inverse, x = found
        top, bottom, own = x.top, x.bottom(), name(quantity)
        if _INVERSE[inverse] == function:
            return Fact(f"{quantity} = {x}", own * bottom - top)
        if inverse == "atan":  # tan is known; cos(atan(x)) = 1/sqrt(1 + x^2) and sin = x cos
            if function == "cos":
                zero = own**2 * (bottom**2 + top**2) - bottom**2
                return Fact(f"{quantity}^2 = 1/(1 + ({x})^2)", zero)
            cosine = self._call("cos", argument)
            return Fact(f"{quantity} = ({x})*{cosine}", own * bottom - top * cosine)
        zero = (own**2 - ONE) * bottom**2 + top**2
        return Fact(f"{quantity}^2 = 1 - ({x})^2", zero)

    def facts(self, names: Iterable[str]) -> list[Fact]:
        """What mathematics says about the functions among ``names``, and about theirs."""
        out: dict[str, Fact] = {}
        waiting, seen = list(names), set()
        while waiting:
            quantity = waiting.pop()
            if quantity in seen or quantity not in self.calls:
                continue
            seen.add(quantity)
            function, argument = self.calls[quantity]
            inner = str(argument)
            waiting += argument.top.names() | argument.bottom().names()
            if function == "sqrt":
                zero = name(quantity) ** 2 * argument.bottom() - argument.top
                out[quantity] = Fact(f"{quantity}^2 = {inner}", zero, self._needs(quantity))
            elif function == "tan":
                sine, cosine = self._call("sin", argument), self._call("cos", argument)
                zero = name(quantity) * cosine - sine
                out[quantity] = Fact(f"{quantity} = {sine}/{cosine}", zero, (cosine, "nonzero"))
                waiting += sine.names() | cosine.names()
            elif function in ("sin", "cos"):
                own = self._inverse_fact(quantity, function, argument)
                if own is not None:
                    out[quantity] = own
                    waiting += [n for n in own.zero.names() if n != quantity]
                    continue
                pair = (f"sin({inner})", f"cos({inner})")
                if all(p in seen or p in waiting for p in pair):
                    zero = name(pair[0]) ** 2 + name(pair[1]) ** 2 - ONE
                    out[inner] = Fact(f"{pair[0]}^2 + {pair[1]}^2 = 1", zero)
        return [out[key] for key in sorted(out)]

    def _needs(self, quantity: str) -> Sized | None:
        """What a root or a logarithm needs of its argument, unless that has it anyway."""
        function, argument = self.calls[quantity]
        if function in ("asin", "acos"):
            room = argument.bottom() ** 2 - argument.top**2  # -1 <= x <= 1
            return (room, "nonnegative") if room.constant() is None else None
        inner = argument.top * argument.bottom()
        if function not in _NEEDS or quantity in self._plain or inner.constant() is not None:
            return None
        return inner, _NEEDS[function]

    def shown(self, node: Node, unsigned: Collection[str] = ()) -> str:
        """The sign that an expression shows by the way it is written.

        The declared signs of the quantities ``unsigned`` are not used.
        """
        if node.kind == "name":
            return "any" if node.text in unsigned else self.sign(node.text)
        inner = [self.shown(part, unsigned) for part in node.parts]
        if node.kind == "call":
            root = inner[0] if inner[0] == "positive" else "nonnegative"
            return {"exp": "positive", "sqrt": root}.get(node.text, "any")
        return written_sign(node.kind, node.text, node.power, inner)

    def _relies(self, node: Node, wanted: str) -> tuple[str, ...]:
        """The quantities without whose declared signs an expression does not show its own."""
        spared: set[str] = set()
        for quantity in sorted(node.names()):
            if fits(self.shown(node, {*spared, quantity}), wanted):
                spared.add(quantity)
        return tuple(sorted(node.names() - spared))

    def relied_on(self, names: Iterable[str]) -> set[str]:
        """The quantities whose declared signs give the functions among ``names`` a meaning."""
        out, waiting, seen = set[str](), list(names), set[str]()
        while waiting:
            quantity = waiting.pop()
            if quantity in seen or quantity not in self.calls:
                continue
            seen.add(quantity)
            _, argument = self.calls[quantity]
            waiting += argument.top.names() | argument.bottom().names()
            out |= set(self._plain.get(quantity, ()))
        return out

    # --- rates of change ------------------------------------------------------------------

    def rate(self, polynomial: Polynomial) -> tuple[Ratio, frozenset[str], tuple[Polynomial, ...]]:
        """The rate of change of a polynomial, what it holds constant and what it divides by."""
        used = _Used()
        out = self._rate(Ratio(polynomial), used)
        return out, frozenset(used.held), tuple(used.divides_by)

    def _rate(self, value: Ratio, used: _Used) -> Ratio:
        out = self._rate_of(value.top, used)
        out = ratio(out.top, _joined(out.below, value.below))
        for factor, power in value.below:  # (t/f^k)' = t'/f^k - k t f'/f^(k + 1)
            inner = self._rate_of(factor, used)
            lost = _times(Ratio(value.top * constant(-power)), inner)
            out = _add(out, ratio(lost.top, _joined(lost.below, value.below, ((factor, 1),))))
        return out

    def _rate_of(self, polynomial: Polynomial, used: _Used) -> Ratio:
        out = Ratio(ZERO)
        for quantity in sorted(polynomial.names()):
            own = self._rate_of_name(quantity, used)
            out = _add(out, _times(Ratio(polynomial.derivative(quantity)), own))
        return out

    def _rate_of_name(self, quantity: str, used: _Used) -> Ratio:
        base = quantity.rstrip("'")
        if quantity == self.time:
            return Ratio(ONE)
        if base in self.varying:
            if len(quantity) - len(base) >= MAX_RATES:
                raise TooManyRates(f"more than {MAX_RATES} rates of change of {base!r}")
            return Ratio(name(quantity + "'"))
        if quantity not in self.calls:
            used.held.add(quantity)
            return Ratio(ZERO)
        function, argument = self.calls[quantity]
        inner = self._rate(argument, used)
        if function == "sin":
            return _times(Ratio(self._call("cos", argument)), inner)
        if function == "cos":
            return _times(Ratio(-self._call("sin", argument)), inner)
        if function == "exp":
            return _times(Ratio(name(quantity)), inner)
        if function == "tan":
            return _times(Ratio(ONE + name(quantity) ** 2), inner)
        if function in _INVERSE:  # asin(a)' = a'/cos(asin(a)), and atan(a)' = a' cos(atan(a))^2
            angle = Ratio(name(quantity))
            if function == "atan":
                return _times(Ratio(self._call("cos", angle) ** 2), inner)
            side = self._call("cos" if function == "asin" else "sin", angle)
            used.divides_by.setdefault(side)
            slope = _times(inner, ratio(ONE, {side: 1}))
            return slope if function == "asin" else _times(Ratio(constant(-1)), slope)
        # sqrt(a)' = a'/(2 sqrt(a)) and log(a)' = a'/a
        if function == "sqrt":
            under: Mapping[Polynomial, int] = {name(quantity): 1}
            own = Ratio(constant(Fraction(1, 2)))
        else:
            scale, under = factors_of(argument.top)
            own = Ratio(argument.bottom() * (1 / scale))
        for factor in under:
            used.divides_by.setdefault(factor)
        return _times(_times(own, inner), ratio(ONE, under))

    # --- values ---------------------------------------------------------------------------

    def _value(self, node: Node, used: _Used) -> Ratio:
        out = self._value_of(node, used)
        for part in (out.top, *(factor for factor, _ in out.below)):
            if any(map(lengthy, part.terms.values())):
                raise FormulaError(f"a number in a formula has at most {MAX_DIGITS} digits")
        return out

    def _value_of(self, node: Node, used: _Used) -> Ratio:
        kind, parts = node.kind, node.parts
        if kind == "number":
            return Ratio(constant(Fraction(node.text)))
        if kind == "name":
            if node.text not in self.signs:
                raise FormulaError(f"{node.text!r} is not among the quantities")
            return Ratio(name(node.text))
        if kind == "over":
            return self._over(self._value(parts[0], used), parts[1], used)
        values = [self._value(part, used) for part in parts]
        first = values[0]
        if kind == "add":
            return _add(first, values[1])
        if kind == "subtract":
            return _add(first, _times(Ratio(constant(-1)), values[1]))
        if kind == "negate":
            return _times(Ratio(constant(-1)), first)
        if kind == "times":
            if len(first.top.terms) * len(values[1].top.terms) > 100 * MAX_TERMS:
                raise FormulaError(f"a formula has at most {MAX_TERMS} terms")
            return _times(first, values[1])
        if kind == "power":
            if first.top.degree() * node.power > MAX_DEGREE:
                raise FormulaError(f"the degree of a formula is at most {MAX_DEGREE}")
            if comb(max(len(first.top.terms), 1) + node.power - 1, node.power) > MAX_TERMS:
                raise FormulaError(f"a formula has at most {MAX_TERMS} terms")
            return ratio(first.top**node.power, {f: p * node.power for f, p in first.below})
        if kind == "rate":
            for _ in range(node.power):
                first = self._rate(first, used)
            return first
        out = self._call(node.text, first, used)
        for quantity in out.names() if node.text in _NEEDS else ():
            if quantity not in self._plain and fits(self.shown(parts[0]), _NEEDS[node.text]):
                self._plain[quantity] = self._relies(parts[0], _NEEDS[node.text])
            used.relies_on |= set(self._plain.get(quantity, ()))
            needs = self._needs(quantity)
            if needs is not None:
                used.inside.setdefault(needs)
        if node.text in ("asin", "acos"):
            for quantity in out.names():
                needs = self._needs(quantity)
                if needs is not None:
                    used.inside.setdefault(needs)
        return Ratio(out)

    def _over(self, value: Ratio, node: Node, used: _Used) -> Ratio:
        """``value`` over a written expression, factor by factor as it was written."""
        if node.kind == "times":
            return self._over(self._over(value, node.parts[0], used), node.parts[1], used)
        if node.kind == "power":
            for _ in range(node.power):
                value = self._over(value, node.parts[0], used)
            return value
        by = self._value(node, used)
        if not by.top:
            raise FormulaError("a formula divides by 0")
        scale, factors = factors_of(by.top)
        for factor in factors:
            used.divides_by.setdefault(factor)
        return _times(
            value, _times(Ratio(by.bottom() * (1 / scale)), Ratio(ONE, _in_order(factors)))
        )

    def _call(self, function: str, argument: Ratio, used: _Used | None = None) -> Polynomial:
        fixed = argument.top.constant() if not argument.below else None
        if fixed is not None:
            known = _at_number(function, Fraction(fixed))
            if known is not None:
                return constant(known)
        sign = 1
        if function in _MIRRORED and argument.top.primitive()[0] < 0:
            argument = Ratio(-argument.top, argument.below)  # sin(-a) = -sin(a)
            sign = 1 if function == "cos" else -1
        key = f"{function}({argument})"
        if function == "log" and key not in self.calls:
            other = f"log({argument.inverse()})"
            if other in self.calls:  # log(1/x) = -log(x), whichever was met first
                return name(other) * -1
        self.calls.setdefault(key, (function, argument))
        if function == "tan" and used is not None:
            used.divides_by.setdefault(self._call("cos", argument))
        return name(key) * sign


def _in_order(factors: Mapping[Polynomial, int]) -> tuple[tuple[Polynomial, int], ...]:
    return tuple(sorted(factors.items(), key=lambda item: str(item[0])))


def _joined(*families: Iterable[tuple[Polynomial, int]]) -> dict[Polynomial, int]:
    out: dict[Polynomial, int] = {}
    for family in families:
        for factor, power in family:
            out[factor] = out.get(factor, 0) + power
    return out


def _at_number(function: str, value: Fraction) -> Fraction | None:
    """The value of a function at a number, where it is a fraction that everybody knows."""
    if function == "sqrt":
        if value < 0:
            raise FormulaError(f"sqrt({value}) is not a real number")
        above, below = isqrt(value.numerator), isqrt(value.denominator)
        exact = above**2 == value.numerator and below**2 == value.denominator
        return Fraction(above, below) if exact else None
    if function == "log":
        if value <= 0:
            raise FormulaError(f"log({value}) is not a real number")
        return Fraction(0) if value == 1 else None
    if function == "acos":
        return Fraction(0) if value == 1 else None
    if value:
        return None
    return Fraction(1 if function in ("cos", "exp") else 0)
