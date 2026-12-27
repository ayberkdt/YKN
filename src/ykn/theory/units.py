"""Units: whether a formula can be about quantities at all, and what their units alone allow.

A sum of metres and seconds means nothing, so every term of an equation must have the same unit.
:func:`problems` checks that for each formula of a theory. It finds slips that the algebra cannot
see: a lost factor ``c^2`` leaves a perfectly good polynomial.

:func:`groups` lists the products of some quantities that have no unit (Buckingham's Pi groups).
A law between these quantities can always be written with the groups alone. When there is a single
group, the units already fix the law up to one number.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import gcd, lcm
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.formulas import Formula, FormulaError, Node, Ratio, Reader
from ykn.theory.polynomials import whole_root
from ykn.theory.samples import null_space

__all__ = ["Unit", "Units", "groups", "mixed", "problems", "unit"]

BASE: Final = ("m", "kg", "s", "A", "K", "mol", "cd")
#: Other units as products of the base ones, with the number of base units they hold.
_NAMED: Final[Mapping[str, tuple[str, str]]] = {
    "g": ("1/1000", "kg"),
    "min": ("60", "s"),
    "h": ("3600", "s"),
    "day": ("86400", "s"),
    "yr": ("31557600", "s"),
    "au": ("149597870700", "m"),
    "rad": ("1", "1"),
    "sr": ("1", "1"),
    "Hz": ("1", "1/s"),
    "N": ("1", "kg*m/s^2"),
    "Pa": ("1", "kg/(m*s^2)"),
    "bar": ("100000", "kg/(m*s^2)"),
    "J": ("1", "kg*m^2/s^2"),
    "W": ("1", "kg*m^2/s^3"),
    "C": ("1", "A*s"),
    "V": ("1", "kg*m^2/(A*s^3)"),
    "ohm": ("1", "kg*m^2/(A^2*s^3)"),
    "F": ("1", "A^2*s^4/(kg*m^2)"),
    "T": ("1", "kg/(A*s^2)"),
    "Wb": ("1", "kg*m^2/(A*s^2)"),
    "H": ("1", "kg*m^2/(A^2*s^2)"),
    "eV": ("1602176634/10000000000000000000000000000", "kg*m^2/s^2"),
}
_PREFIXES: Final = {"n": -9, "u": -6, "m": -3, "c": -2, "k": 3, "M": 6, "G": 9, "T": 12}


@dataclass(frozen=True, slots=True)
class Unit:
    """The powers of the base units, and how many of them the unit holds."""

    powers: tuple[Fraction, ...]
    size: Fraction = Fraction(1)

    def __mul__(self, other: Unit) -> Unit:
        powers = tuple(a + b for a, b in zip(self.powers, other.powers, strict=True))
        return Unit(powers, self.size * other.size)

    def __pow__(self, power: int) -> Unit:
        return Unit(tuple(p * power for p in self.powers), self.size**power)

    def __str__(self) -> str:
        parts = [
            name if p == 1 else f"{name}^{p}" if p.denominator == 1 else f"{name}^({p})"
            for name, p in zip(BASE, self.powers, strict=True)
            if p
        ]
        return " ".join(parts) or "1"


NONE: Final = Unit(tuple(Fraction(0) for _ in BASE))


def _symbols() -> dict[str, Unit]:
    out = {own: Unit(tuple(Fraction(int(other == own)) for other in BASE)) for own in BASE}
    for symbol, (size, text) in _NAMED.items():
        made = NONE if text == "1" else _read(text, out)
        out[symbol] = Unit(made.powers, Fraction(size))
    for symbol in [s for s in out if s not in ("kg", "min", "h", "day", "yr")]:
        for prefix, power in _PREFIXES.items():
            own = out[symbol]
            out.setdefault(prefix + symbol, Unit(own.powers, own.size * Fraction(10) ** power))
    return out


def _read(text: str, symbols: Mapping[str, Unit]) -> Unit:
    reader = Reader(dict.fromkeys(symbols, "positive"))
    return _product(reader.expression(text), reader, symbols)


def _product(value: Ratio, reader: Reader, symbols: Mapping[str, Unit]) -> Unit:
    out = NONE
    for part, sign in ((value.top, 1), (value.bottom(), -1)):
        if len(part.terms) != 1:
            raise FormulaError("a unit is a product")
        ((monomial, number),) = part.terms.items()
        out = Unit(out.powers, out.size * Fraction(number) ** sign)
        for symbol, power in monomial:
            if symbol in symbols:
                out = out * symbols[symbol] ** (sign * power)
                continue
            function, argument = reader.calls[symbol]
            if function != "sqrt":
                raise FormulaError(f"a unit is no {function}")
            own = _root(_product(argument, reader, symbols))
            if own is None:
                raise FormulaError(f"{symbol} holds a number of units that is no fraction")
            out = out * own ** (sign * power)
    return out


def _root(own: Unit) -> Unit | None:
    """The unit whose square this is."""
    size = [whole_root(n, 2) for n in (own.size.numerator, own.size.denominator)]
    if size[0] is None or size[1] is None:
        return None
    return Unit(tuple(p / 2 for p in own.powers), Fraction(size[0], size[1]))


_SYMBOLS: Final = _symbols()


def unit(text: str) -> Unit:
    """Read a unit: ``m^3/(kg*s^2)``, ``kg.m^2``, ``km/s``, ``N`` or ``1``."""
    try:
        # the point between two units is a product, as other records of the project write it
        return _read(re.sub(r"(?<=[A-Za-z0-9)])\.(?=[A-Za-z(])", "*", text), _SYMBOLS)
    except FormulaError as error:
        message = re.sub(
            r"is not among the quantities", "is no unit that is known here", str(error)
        )
        raise FormulaError(message) from None


class Units:
    """The units of the quantities of a theory; ``None`` for one that states none.

    A length in metres and one in kilometres can be added: a letter stands for the length and not
    for a number. Their ``numbers`` cannot be put into one formula, so whoever does that asks for
    this to be looked at as well.
    """

    def __init__(self, theory: Theory, *, numbers: bool = False) -> None:
        self.numbers = numbers
        self.of: dict[str, Unit | None] = {}
        self.wrong: list[str] = []
        self.reader = theory.reader
        self.time = next((q.name for q in theory.quantities.values() if q.time), None)
        self.place = next((q.name for q in theory.quantities.values() if q.place), None)
        for name, quantity in (*theory.vectors.items(), *theory.quantities.items()):
            self.of[name] = None
            if quantity.unit is not None:
                try:
                    self.of[name] = unit(quantity.unit)
                except FormulaError as error:
                    said = f"quantities.{name.partition('.')[0]}: unit {quantity.unit}: {error}"
                    self.wrong += [said] if said not in self.wrong else []

    def _name(self, text: str) -> Unit | None:
        """The unit of a name, which can stand for how something changes: ``u_xx``."""
        base, along, _ = self.reader.parted(text)
        own = self.of.get(base)
        return None if own is None else own * self._metres ** -len(along)

    @property
    def _metres(self) -> Unit:
        return (self.of[self.place] if self.place else None) or _SYMBOLS["m"]

    def _operator(self, node: Node) -> Unit | None:
        """The unit of an operator on vectors or of one that asks for changes with the place."""
        inner = [self.node(part) for part in node.parts]
        if node.text == "vec":
            return self.same(inner, "puts together")
        first = inner[0]
        if node.text in ("dot", "cross", "along"):
            second = inner[1]
            if first is None or second is None:
                return None
            return first * second * (self._metres**-1 if node.text == "along" else NONE)
        if first is None or node.text == "norm":
            return first
        return first * self._metres ** (-2 if node.text == "lap" else -1)

    def node(self, node: Node) -> Unit | None:
        """The unit of an expression; ``None`` when it needs one that nobody stated."""
        kind, parts = node.kind, node.parts
        if kind == "number":
            return NONE
        if kind == "name":
            return self._name(node.text)
        if kind == "operator":
            return self._operator(node)
        if kind == "change":
            own = self.node(parts[0])
            return None if own is None else own * self._metres**-1
        inner = [self.node(part) for part in parts]
        first = inner[0]
        if kind in ("add", "subtract"):
            return self.same(inner, "adds")
        if kind == "negate" or first is None:
            return first
        if kind == "power":
            return first**node.power
        if kind == "rate":
            seconds = (self.of[self.time] if self.time else None) or _SYMBOLS["s"]
            return first * seconds**-node.power
        if kind == "call":
            if node.text == "sqrt":
                half = tuple(p / 2 for p in first.powers)
                return Unit(half, self._root(first.size))
            if self.numbers and not any(first.powers) and first.size != 1:
                raise FormulaError(
                    f"{node.text}() takes numbers in units that {_apart(first.size)}"
                )
            if any(first.powers):
                said = f"{node.text}() takes a number without a unit, not {first}"
                if node.text == "log":  # as in the rocket equation, v + ve*log(m)
                    said += "; divide by a constant with that unit, as in log(m/m0)"
                raise FormulaError(said)
            return NONE
        second = inner[1]
        if second is None:
            return None
        return first * second if kind == "times" else first * second**-1

    def _root(self, size: Fraction) -> Fraction:
        above, below = whole_root(size.numerator, 2), whole_root(size.denominator, 2)
        if above is not None and below is not None:
            return Fraction(above, below)
        if self.numbers:
            raise FormulaError(f"sqrt() takes numbers in units that {_apart(size)}")
        return Fraction(1)

    def same(self, units: Sequence[Unit | None], what: str) -> Unit | None:
        known = [u for u in units if u is not None]
        for other in known[1:]:
            if other.powers != known[0].powers:
                raise FormulaError(f"{what} {known[0]} and {other}")
            if self.numbers and other.size != known[0].size:
                raise FormulaError(
                    f"{what} numbers in units that {_apart(other.size / known[0].size)}"
                )
        return known[0] if len(known) == len(units) else None

    def formula(self, formula: Formula) -> str | None:
        """What is wrong with the units of a formula, or ``None``."""
        try:
            sides = [self.node(side) for side in formula.sides]
            zero = [s.kind == "number" and not Fraction(s.text) for s in formula.sides]
            if not any(zero):
                self.same(sides, "compares")
        except FormulaError as error:
            return str(error)
        return None


def _apart(ratio: Fraction) -> str:
    return f"differ by a factor of {float(max(ratio, 1 / ratio)):g}"


def mixed(theory: Theory, formulas: Mapping[str, Formula]) -> list[str]:
    """The formulas into which numbers in the stated units cannot be put as they are.

    That is so for ``v^2 = mu/r`` with ``v`` in ``km/s`` and ``mu`` in ``m^3/s^2``.
    """
    plain, exact = Units(theory), Units(theory, numbers=True)
    return [
        f"{name} {wrong}"
        for name, formula in formulas.items()
        if plain.formula(formula) is None and (wrong := exact.formula(formula)) is not None
    ]


def problems(theory: Theory) -> list[str]:
    """The formulas whose units do not fit, by where they stand."""
    units = Units(theory)
    out = list(units.wrong)
    for kind, table in (("assumptions", theory.assumptions), ("results", theory.results)):
        for own in table.values():
            wrong = units.formula(own.formula)
            if wrong is not None:
                out.append(f"{kind}.{own.name}: {wrong}")
    return out


def groups(theory: Theory, among: Collection[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Independent products without a unit, and the quantities that state no unit."""
    units = Units(theory)
    names = [n for n in theory.quantities if n in frozenset(among)]
    without = tuple(n for n in names if units.of[n] is None)
    known = {n: u for n in names if (u := units.of[n]) is not None}
    order = list(known)
    rows = [[known[n].powers[i] for n in order] for i in range(len(BASE))]
    out = []
    for vector in null_space(rows, len(order)):
        below = lcm(*(v.denominator for v in vector))
        whole = [int(v * below) for v in vector]
        shared = gcd(*whole)
        whole = [w // shared for w in whole]
        up = [n if w == 1 else f"{n}^{w}" for n, w in zip(order, whole, strict=True) if w > 0]
        down = [n if w == -1 else f"{n}^{-w}" for n, w in zip(order, whole, strict=True) if w < 0]
        under = down[0] if len(down) == 1 else f"({'*'.join(down)})"
        out.append(("*".join(up) or "1") + (f"/{under}" if down else ""))
    return tuple(out), without
