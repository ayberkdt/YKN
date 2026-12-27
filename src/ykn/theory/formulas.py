"""Formulas as people write them, read into exact algebra (ADR-0045).

``F = G*m1*m2/(d1 + d2)^2`` is read as the polynomial ``F*(d1 + d2)^2 - G*m1*m2`` that has to be
zero, and as the remark that the formula divides by ``d1 + d2``. What a formula relies on without
saying it comes with it: what it divides by, and which quantities were held constant when a rate
of change was taken.

The language is that of :mod:`ykn.theory.notation`. A formula about vectors is one formula for each
component (:mod:`ykn.theory.vectors`).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import combinations
from math import comb, isqrt
from typing import Final

from ykn.theory.notation import (
    AXES,
    FUNCTIONS,
    MAX_PLACES,
    MAX_POWER,
    MAX_RATES,
    RELATIONS,
    FormulaError,
    Node,
    NoVector,
    TooManyRates,
    parse,
    parse_expression,
    written,
)
from ykn.theory.polynomials import MAX_DIGITS, ONE, ZERO, Polynomial, constant, lengthy, name
from ykn.theory.signs import fits, written_sign
from ykn.theory.vectors import Written, written_out, zeros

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

#: What undoes which: ``asin(x)`` is the angle from -pi/2 to pi/2 whose sine is ``x``.
_INVERSE: Final = {"asin": "sin", "acos": "cos", "atan": "tan"}

#: The highest degree of a formula once its products are multiplied out, and its most terms.
MAX_DEGREE: Final = 200
MAX_TERMS: Final = 2000
#: So many exponentials, and so many angles, are compared with each other.
_MOST_TOGETHER: Final = 12
#: The largest multiple of an angle whose sine is written with the sine of the angle.
_MOST_TURNS: Final = 8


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


def _negative(value: Ratio) -> Ratio:
    return Ratio(-value.top, value.below)


def _share(one: Ratio, two: Ratio) -> Fraction | None:
    """The fraction that one is of the other, when it is the same one for all values."""
    if one.below != two.below or one.top.terms.keys() != two.top.terms.keys():
        return None
    shares = {Fraction(size) / Fraction(two.top.terms[m]) for m, size in one.top.terms.items()}
    return shares.pop() if len(shares) == 1 else None


def _sums(values: Sequence[Ratio]) -> Iterator[tuple[Ratio, Ratio, Ratio]]:
    """``(a, b, a + b)`` for all of these that are related so."""
    for a, b in combinations(values, 2):
        total = _add(a, b)
        for own in values:
            if own not in (a, b) and _add(total, _negative(own)).top == ZERO:
                yield a, b, own


def _turned(sine: Polynomial, cosine: Polynomial, times: int) -> tuple[Polynomial, Polynomial]:
    """The sine and the cosine of a multiple of an angle, turned by the angle again and again.

    ``sin^2 = 1 - cos^2`` is put in, so that each is written with one power of the sine at most.
    """
    if times == 1:
        return sine, cosine
    # cos((k + 1) a) = 2 cos(a) cos(k a) - cos((k - 1) a), and the same for sin(k a)/sin(a)
    before, now, less, more = ONE, cosine, ZERO, ONE
    for _ in range(times - 1):
        before, now = now, cosine * now * 2 - before
        less, more = more, cosine * more * 2 - less
    return sine * more, now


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
    """A formula that was read. It holds when ``difference`` stands in ``relation`` to 0.

    One about vectors holds when each of its ``parts`` does. It has no difference itself, so
    whoever reckons goes through :attr:`each`.
    """

    text: str
    left: Node
    relation: str
    right: Node
    _difference: Ratio | None
    #: What the text divides by. It has no meaning where one of these is 0.
    divides_by: tuple[Polynomial, ...]
    #: The quantities that were taken to be constant when a rate of change was formed.
    held: frozenset[str]
    #: What stands in a root or a logarithm, with the sign it needs. Without that sign the text
    #: has no meaning either. What shows its sign by the way it is written is left out.
    inside: tuple[Sized, ...] = ()
    #: The quantities whose declared signs it takes to show that.
    relies_on: frozenset[str] = frozenset()
    #: Both sides as they were typed, where that is more than algebra can read.
    typed: tuple[Node, Node] | None = None
    #: For vectors: the formula of each component, by ``.x``, ``.y`` and ``.z``.
    parts: tuple[tuple[str, Formula], ...] = ()

    @property
    def difference(self) -> Ratio:
        if self._difference is None:
            raise TypeError(f"{self.text} is about vectors: each component has its difference")
        return self._difference

    @property
    def zero(self) -> Polynomial:
        """For an equation: the polynomial that is 0 exactly where it holds and has a meaning."""
        return self.difference.top

    @property
    def each(self) -> tuple[tuple[str, Formula], ...]:
        """The formulas that algebra reads, with the end of the name of each."""
        return self.parts or (("", self),)

    @property
    def sides(self) -> tuple[Node, Node]:
        """Both sides as they were typed."""
        return self.typed or (self.left, self.right)

    def written(self) -> tuple[str, str]:
        """Both sides as text: as they were typed, or those of one component of a vector."""
        one, two = self.sides
        left, _, right = (part.strip() for part in self.text.partition(self.relation))
        if parse_expression(left) == one and parse_expression(right) == two:
            return left, right
        return written(one), written(two)

    def about(self) -> frozenset[str]:
        """The names in what algebra reads."""
        return frozenset(n for _, own in self.each for n in own.zero.names())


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
    itself, if a formula mentions it. Every other quantity is constant. ``vectors`` has the names
    of the components of each vector, and ``fields`` are the names that depend on the place too;
    how ``u`` changes along ``x`` and ``y`` is called ``u_xy``.
    """

    def __init__(
        self,
        signs: Mapping[str, str],
        varying: Collection[str] = (),
        time: str | None = None,
        *,
        vectors: Mapping[str, Sequence[str]] | None = None,
        fields: Collection[str] = (),
    ) -> None:
        self.signs = dict(signs)
        self.varying = frozenset(varying)
        self.time = time
        self.vectors = dict(vectors or {})
        self.fields = frozenset(fields)
        #: In how many dimensions the theory is.
        self.size = len(next(iter(self.vectors.values()), AXES))
        #: The directions along which a formula asks how something changes.
        self.directions: set[str] = set()
        #: The functions in the formulas read so far: the name they have in a polynomial, the
        #: function and its argument.
        self.calls: dict[str, tuple[str, Ratio]] = {}
        #: Those whose argument was once written so that its sign shows, as in
        #: ``sqrt((x - 1)^2 + y^2)``, and the quantities whose declared signs that takes. They
        #: have a meaning wherever these quantities have their signs.
        self._plain: dict[str, tuple[str, ...]] = {}
        #: What some exponentials or angles have to do with each other, by the set of them.
        self._together: dict[tuple[str, ...], list[Fact]] = {}

    def read(self, text: str) -> Formula:
        left, relation, right = parse(text)
        one, two = self._written_out(left), self._written_out(right)
        if isinstance(one, Node) and isinstance(two, Node):
            out = self._formula(text, one, relation, two)
            return out if (one, two) == (left, right) else replace(out, typed=(left, right))
        if relation != "=":
            raise FormulaError(f"of vectors only that they are equal can be said, in {text!r}")
        nothing = zeros(1)[0]
        one = zeros(self.size) if one == nothing else one
        two = zeros(self.size) if two == nothing else two
        if isinstance(one, Node) or isinstance(two, Node):
            raise FormulaError(f"a vector is compared with a number in {text!r}")
        parts = tuple(
            (f".{axis}", self._formula(text, a, "=", b))
            for axis, a, b in zip(AXES, one, two, strict=False)
        )
        every = [own for _, own in parts]
        return Formula(
            text,
            left,
            relation,
            right,
            None,
            tuple(dict.fromkeys(by for own in every for by in own.divides_by)),
            frozenset().union(*(own.held for own in every)),
            tuple(dict.fromkeys(sized for own in every for sized in own.inside)),
            frozenset().union(*(own.relies_on for own in every)),
            parts=parts,
        )

    def _formula(self, text: str, left: Node, relation: str, right: Node) -> Formula:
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

    def _written_out(self, node: Node) -> Written:
        """The tree in components, with one name for each way in which something changes."""
        try:
            out = written_out(node, self.vectors, self.size)
        except NoVector as error:
            raise FormulaError(f"{error}; a quantity is one with vector = 3") from None
        return self._settled(out) if isinstance(out, Node) else tuple(map(self._settled, out))

    def _settled(self, node: Node) -> Node:
        """``d(u', x)`` as the rate of ``u_x``, and ``u_yx`` as ``u_xy``."""
        if node.kind == "name":
            base, along, _ = self.parted(node.text)
            self._few(base, len(along))
            self.directions.update(along)
            return Node("name", text=f"{base}_{''.join(sorted(along))}") if along else node
        parts = tuple(map(self._settled, node.parts))
        if node.kind == "change":
            self.directions.add(node.text)
            (inner,) = parts
            of = inner.parts[0] if inner.kind == "rate" else inner
            if of.kind == "name" and self.parted(of.text)[0] in self.fields:
                own = Node("name", text=self._along(of.text, node.text))
                return Node("rate", (own,), power=inner.power) if inner.kind == "rate" else own
        return node if parts == node.parts else Node(node.kind, parts, node.text, node.power)

    def parted(self, quantity: str) -> tuple[str, str, int]:
        """A name, the directions along which it changes and how often with time: ``u_xx'``."""
        stem = quantity.rstrip("'")
        base, _, along = stem.rpartition("_")
        if base in self.fields and along and set(along) <= set(AXES):
            return base, along, len(quantity) - len(stem)
        return stem, "", len(quantity) - len(stem)

    def _along(self, quantity: str, axis: str) -> str:
        """The name of how something changes along one more direction."""
        base, along, times = self.parted(quantity)
        self._few(base, len(along) + 1)
        return f"{base}_{''.join(sorted(along + axis))}" + "'" * times

    @staticmethod
    def _few(base: str, times: int) -> None:
        if times > MAX_PLACES:
            raise TooManyRates(f"more than {MAX_PLACES} changes with the place of {base!r}")

    def changed(self, quantity: str, along: str, times: int) -> str:
        """The name of how something changes along these directions and so often with time."""
        for axis in along:
            quantity = self._along(quantity, axis)
        return quantity + "'" * times

    def changes(self, quantity: str) -> bool:
        """Whether a name stands for something that varies with time."""
        return self.parted(quantity)[0] in self.varying

    def expression(self, text: str) -> Ratio:
        """The value of a formula without a relation."""
        out = self._written_out(parse_expression(text))
        if not isinstance(out, Node):
            raise FormulaError(f"{text} is a vector; name one component, such as r.x")
        return self._value(out, _Used())

    def spread(self, text: str) -> dict[str, str]:
        """An expression by the end of a name: itself, or each component of a vector."""
        out = self._written_out(parse_expression(text))
        if isinstance(out, Node):
            self._value(out, _Used())
            return {"": text}
        each = {}
        for axis, node in zip(AXES, out, strict=False):
            value = str(self._value(node, _Used()))
            each[f".{axis}"] = min(value, written(node), key=len)
        return each

    def components(self, text: str) -> tuple[str, ...]:
        """The names that a name stands for: those of its components, if it is a vector."""
        return tuple(self.vectors.get(text, (text,)))

    def gathered(self, names: Iterable[str]) -> list[str]:
        """The names with the name of a vector where all of its components are among them."""
        left = list(names)
        for vector, own in self.vectors.items():
            if set(own) <= set(left):
                first = min(map(left.index, own))
                left = [n for n in [*left[:first], vector, *left[first:]] if n not in own]
        return left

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
            elif function in ("exp", "log"):
                own = self._undone(quantity, function, argument)
                if own is not None:
                    out[quantity] = own
        inside: dict[str, dict[str, Ratio]] = {"exp": {}, "sin": {}}
        for function, argument in (self.calls[q] for q in seen if q in self.calls):
            if function in ("exp", "sin", "cos"):
                inside["exp" if function == "exp" else "sin"][str(argument)] = argument
        for kind, those in (("exp", self._of_exponentials), ("sin", self._of_angles)):
            if len(inside[kind]) < 2:
                continue
            asked = (kind, *sorted(inside[kind])[:_MOST_TOGETHER])
            if asked not in self._together:
                self._together[asked] = list(those([inside[kind][text] for text in asked[1:]]))
            for own in self._together[asked]:
                out[own.says] = own
                more = {n for n in own.zero.names() if n in self.calls} - seen
                if more:  # the cosine that belongs to a sine, with what is known of the two
                    return self.facts({*names, *seen, *more})
        return [out[key] for key in sorted(out)]

    def _undone(self, quantity: str, function: str, argument: Ratio) -> Fact | None:
        """``log(exp(x)) = x``, and ``exp(a*log(x)) = x^a`` for a fraction ``a``."""
        if argument.below or len(argument.top.terms) != 1:
            return None
        ((monomial, size),) = argument.top.terms.items()
        if len(monomial) != 1 or monomial[0][1] != 1:
            return None
        inner, x = self.calls.get(monomial[0][0], ("", argument))
        share = Fraction(size)
        if function == "log":
            if inner != "exp" or share != 1:
                return None
            return Fact(f"{quantity} = {x}", name(quantity) * x.bottom() - x.top)
        if inner != "log" or max(abs(share.numerator), share.denominator) > MAX_POWER:
            return None
        up, down = (x.top, x.bottom()) if share > 0 else (x.bottom(), x.top)
        times, root = abs(share.numerator), share.denominator
        zero = name(quantity) ** root * down**times - up**times
        power = f"({x})^{share}" if share.denominator == 1 else f"({x})^({share})"
        return Fact(f"{quantity} = {power}", zero, self._needs(monomial[0][0]))

    def _of_exponentials(self, inside: Sequence[Ratio]) -> Iterator[Fact]:
        """``exp(a + b) = exp(a)*exp(b)`` for the exponentials that a formula mentions."""
        for a, b in combinations(inside, 2):
            share = _share(a, b)
            if share is None or max(abs(share.numerator), share.denominator) > MAX_POWER:
                continue
            one, two = self._call("exp", a), self._call("exp", b)
            up, down = one**share.denominator, two ** abs(share.numerator)
            yield Fact(f"{one} = {two}^({share})", up - down if share > 0 else up * down - ONE)
        for a, b, total in _sums(inside):
            one, two, both = (self._call("exp", x) for x in (a, b, total))
            yield Fact(f"{both} = {one}*{two}", both - one * two)

    def _of_angles(self, inside: Sequence[Ratio]) -> Iterator[Fact]:
        """The sine and the cosine of ``2*a`` and of ``a + b`` by those of ``a`` and ``b``."""

        def pair(angle: Ratio) -> tuple[Polynomial, Polynomial]:
            return self._call("sin", angle), self._call("cos", angle)

        for a, b in combinations(inside, 2):
            share = _share(a, b)
            if share is None or max(abs(share.numerator), share.denominator) > _MOST_TURNS:
                continue
            # with a = p/q*b the angles q*a and p*b are one
            sides = [_turned(*pair(a), share.denominator), _turned(*pair(b), abs(share.numerator))]
            (sine, cosine), (other, beside) = sides
            yield Fact(f"sin({a}) by sin({b})", sine - other * (1 if share > 0 else -1))
            yield Fact(f"cos({a}) by cos({b})", cosine - beside)
        for a, b, total in _sums(inside):
            (s, c), (t, d), (sine, cosine) = pair(a), pair(b), pair(total)
            yield Fact(f"sin({total}) by {a} and {b}", sine - s * d - c * t)
            yield Fact(f"cos({total}) by {a} and {b}", cosine - c * d + s * t)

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

    def rate(
        self, polynomial: Polynomial, along: str = ""
    ) -> tuple[Ratio, frozenset[str], tuple[Polynomial, ...]]:
        """The rate of change of a polynomial, what it holds constant and what it divides by.

        ``along`` names a direction; without one it is the change with time.
        """
        used = _Used()
        out = self._rate(Ratio(polynomial), used, along)
        return out, frozenset(used.held), tuple(used.divides_by)

    def _rate(self, value: Ratio, used: _Used, along: str = "") -> Ratio:
        out = self._rate_of(value.top, used, along)
        out = ratio(out.top, _joined(out.below, value.below))
        for factor, power in value.below:  # (t/f^k)' = t'/f^k - k t f'/f^(k + 1)
            inner = self._rate_of(factor, used, along)
            lost = _times(Ratio(value.top * constant(-power)), inner)
            out = _add(out, ratio(lost.top, _joined(lost.below, value.below, ((factor, 1),))))
        return out

    def _rate_of(self, polynomial: Polynomial, used: _Used, along: str) -> Ratio:
        out = Ratio(ZERO)
        for quantity in sorted(polynomial.names()):
            own = self._rate_of_name(quantity, used, along)
            out = _add(out, _times(Ratio(polynomial.derivative(quantity)), own))
        return out

    def _rate_of_name(self, quantity: str, used: _Used, along: str) -> Ratio:
        base, _, times = self.parted(quantity)
        if quantity == (along or self.time) and quantity in self.signs:
            return Ratio(ONE)  # the place or the time itself
        if along and base in self.fields:
            return Ratio(name(self._along(quantity, along)))
        if not along and base in self.varying:
            if times >= MAX_RATES:
                raise TooManyRates(f"more than {MAX_RATES} rates of change of {base!r}")
            return Ratio(name(quantity + "'"))
        if quantity not in self.calls:
            if quantity != self.time and not (self.fields and quantity in AXES):
                used.held.add(quantity)  # a place and a time are no constants, only independent
            return Ratio(ZERO)
        function, argument = self.calls[quantity]
        inner = self._rate(argument, used, along)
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
            if self.parted(node.text)[0] not in self.signs:
                raise FormulaError(self._unknown(node.text))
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
        if kind == "change":
            return self._rate(first, used, node.text)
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

    def _unknown(self, text: str) -> str:
        """Why a name is none of this theory."""
        base, _, component = text.partition(".")
        if component and base in self.signs:
            return f"{base!r} is a number, so it has no component {text!r}"
        if component and base in self.vectors:
            return f"{text!r} is no component in {self.size} dimensions"
        return f"{text!r} is not among the quantities"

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

    def _norm(self, argument: Ratio) -> str:
        """``norm(r')`` when the argument of a root is the square of a vector, else nothing."""
        met = set[tuple[str, str]]()
        axes = ""
        for monomial, coefficient in argument.top.terms.items():
            if argument.below or coefficient != 1 or len(monomial) != 1 or monomial[0][1] != 2:
                return ""
            vector, _, rest = monomial[0][0].partition(".")
            axes += rest[:1]
            met.add((vector, rest[1:]))
        if len(met) != 1 or "".join(sorted(axes)) != AXES[: self.size]:
            return ""
        ((vector, marks),) = met
        return f"norm({vector}{marks})" if vector in self.vectors and not marks.strip("'") else ""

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
        key = self._norm(argument) if function == "sqrt" else ""
        key = key or f"{function}({argument})"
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
