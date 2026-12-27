"""Theories as people write them: quantities, named assumptions and results (ADR-0045).

A theory is one TOML file, ``*.theory.toml``::

    schema = "ykn-theory/1"
    title = "Two bodies on circles around their centre of mass"

    [quantities]
    G = { means = "gravitational constant", unit = "m^3/(kg*s^2)", sign = "positive" }

    [assumptions.gravity]
    says = "F = G*m1*m2/(d1 + d2)^2"
    basis = "law"
    means = "the bodies attract each other as two points do"

    [results.kepler]
    says = "w^2*(d1 + d2)^3 = G*(m1 + m2)"

The rules make what is taken for granted visible. Every assumption says why it is there
(:data:`BASES`). A quantity that changes with time says so, and the others are held constant. An
equation holds at all times, so its rate of change holds too; one that holds at one moment, such as
``r' = 0`` where an orbit is nearest, says ``momentary = true``. A definition gives a new name to an
expression and can do nothing else: one that also says something about quantities which already have
a meaning is an assumption in disguise and is refused.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from functools import cached_property
from pathlib import Path
from typing import Any, Final

from ykn._core.config import ProjectConfig, project_path
from ykn._core.errors import SchemaError
from ykn._core.identifiers import FORMS, PATTERNS, IdKind, is_valid
from ykn._core.text import alike
from ykn.theory.formulas import FUNCTIONS, Formula, FormulaError, Ratio, Reader
from ykn.theory.notation import AXES, Node
from ykn.theory.polynomials import Monomial, TooLarge
from ykn.theory.signs import evident_sign

__all__ = [
    "BASES",
    "SCHEMA",
    "SIGNS",
    "STARTER",
    "SUFFIX",
    "Assumption",
    "CodeLink",
    "Quantity",
    "Result",
    "Theory",
    "load",
    "loads",
    "theory_files",
]

SCHEMA: Final = "ykn-theory/1"
SUFFIX: Final = ".theory.toml"
MAX_BYTES: Final = 512 * 1024
MAX_ENTRIES: Final = 200
#: Most theory files of one project.
MAX_FILES: Final = 200
MAX_TEXT: Final = 2000

#: Why an assumption is made. ``definition`` and ``mathematics`` cannot be wrong about the world,
#: so nobody asks what happens without them.
BASES: Final[Mapping[str, str]] = {
    "law": "a law of nature that is tested elsewhere",
    "idealization": "known not to hold exactly; made to keep the theory simple",
    "condition": "says which case is looked at",
    "measurement": "a measured relation or value",
    "hypothesis": "proposed; nobody knows yet whether it holds",
    "truncation": "a power of something small that is dropped",
    "definition": "gives a new name to an expression",
    "mathematics": "a theorem of mathematics",
}
#: The bases of assumptions that are always there.
FIXED: Final = frozenset({"definition", "mathematics"})
SIGNS: Final = ("any", "nonzero", "nonnegative", "positive")

#: A small theory to start from.
STARTER: Final = """schema = "ykn-theory/1"
title = "A stone that falls"
about = "Change this file into your own theory. Every line is checked by: ykn theory check"

# What the formulas are about. A quantity that changes with time says varies = true;
# the others are held constant.
[quantities]
g = { means = "acceleration of free fall", unit = "m/s^2", sign = "positive" }
h = { means = "height", unit = "m", varies = true }
v = { means = "speed upwards", unit = "m/s", varies = true }

# What is taken for granted. basis says why: law, idealization, condition, measurement,
# hypothesis, truncation, definition or mathematics. x' is the rate of change of x.
[assumptions.speed]
says = "v = h'"
basis = "definition"

[assumptions.fall]
says = "v' = -g"
basis = "idealization"
means = "nothing but gravity acts on the stone; no air"

# What should follow. YKN finds the derivation, or numbers for which it fails.
[results.energy]
says = "(v^2/2 + g*h)' = 0"
means = "the energy stays constant"
"""

_QUANTITY: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_FUNCTION: Final = re.compile(r"[^\W\d]\w*(\.[^\W\d]\w*)+")
_PIN: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}@[1-9][0-9]*")


@dataclass(frozen=True, slots=True)
class Quantity:
    name: str
    means: str = ""
    unit: str | None = None
    sign: str = "any"
    varies: bool = False
    time: bool = False
    measured: bool = False
    between: tuple[Fraction, Fraction] | None = None
    #: How many components it has; 0 for a number.
    vector: int = 0
    #: It depends on the place, and may depend on time.
    field: bool = False
    #: It is a place itself: ``x``, ``y`` or ``z``.
    place: bool = False


#: The only quantity that a theory may use without declaring it, and it is no other than the number.
PI: Final = Quantity(
    "pi", "circumference of a circle divided by its diameter", unit="1", sign="positive"
)


@dataclass(frozen=True, slots=True)
class Assumption:
    name: str
    formula: Formula
    basis: str
    means: str = ""
    source: str | None = None
    #: The note that records it (``id@rev``), and the condition under which methods state it.
    note: str | None = None
    condition: str | None = None
    #: The assumption this one is another choice for; it is not in force until it is asked for.
    instead_of: str | None = None
    #: How far the two sides of the equation can be apart in reality.
    off_by: Fraction | None = None
    #: It holds at one moment, so its rate of change says nothing.
    momentary: bool = False

    @property
    def fixed(self) -> bool:
        return self.basis in FIXED


@dataclass(frozen=True, slots=True)
class Result:
    name: str
    formula: Formula
    means: str = ""
    #: The assumptions and earlier results it is derived from; empty: every assumption in force.
    using: tuple[str, ...] = ()
    #: For an inequality: an expression that the left side minus the right side is equal to, and
    #: whose sign shows, such as a sum of squares.
    because: str | None = None
    source: str | None = None
    note: str | None = None


@dataclass(frozen=True, slots=True)
class CodeLink:
    """A function of a project that computes something of the theory (ADR-0051)."""

    name: str
    function: str
    #: What it returns, in the quantities of the theory. The key is empty for a single number,
    #: ``[0]`` for the first of several, else the name of the part of what is returned.
    gives: Mapping[str, str]
    #: What its inputs and named constants are in the theory. One that is left out means the
    #: quantity of the same name. An element of an array is called ``r[0]``.
    takes: Mapping[str, str]
    #: How long the arguments are that are arrays.
    shapes: Mapping[str, tuple[int, ...]]
    #: Arguments with a value, such as ``degree = 3``: the function is read for it.
    given: Mapping[str, object]
    #: As in a result: what the formula of the function is derived from.
    using: tuple[str, ...] = ()
    #: The claim that shows what the function returns where its source cannot be read.
    claim: str | None = None
    means: str = ""
    #: ``gives`` as it was typed: ``r''`` and not its three components.
    typed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Theory:
    title: str
    #: The numbers. A vector ``r`` is here as ``r.x``, ``r.y`` and ``r.z``, and in ``vectors``.
    quantities: Mapping[str, Quantity]
    assumptions: Mapping[str, Assumption]
    results: Mapping[str, Result]
    reader: Reader = field(compare=False)
    about: str = ""
    #: Where it was read from, for messages.
    where: str = "theory"
    #: Results of which a derivation is known that drops nothing (:attr:`near`).
    exact: frozenset[str] = frozenset()
    #: Functions that compute something of it.
    code: Mapping[str, CodeLink] = field(default_factory=dict)
    #: The file as it was read, for :meth:`extended`.
    table: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)
    #: The vectors as they were declared.
    vectors: Mapping[str, Quantity] = field(default_factory=dict)

    def declared(self, name: str) -> Quantity | None:
        """What was declared of a name: of a number, a vector, or what ``u_xx'`` is a change of."""
        base = self.reader.parted(name)[0]
        found = (
            table.get(own) for own in (name, base) for table in (self.vectors, self.quantities)
        )
        return next((own for own in found if own is not None), None)

    def quantity(self, name: str) -> Quantity:
        """The same for a name in a formula that was read."""
        found = self.declared(name)
        assert found is not None, name
        return found

    def in_force(self) -> tuple[str, ...]:
        """The assumptions that hold unless somebody asks for another choice."""
        return tuple(a.name for a in self.assumptions.values() if a.instead_of is None)

    @cached_property
    def momentary(self) -> frozenset[str]:
        """The assumptions that hold at one moment, and the results that may rest on one.

        A result that holds at all times although something momentary is in force says with
        ``using`` what it rests on.
        """
        out = {a.name for a in self.assumptions.values() if a.momentary}
        in_force = out & set(self.in_force())
        for result in self.results.values():  # each one rests on what comes before it
            if out & set(result.using) if result.using else in_force:
                out.add(result.name)
        return frozenset(out)

    @cached_property
    def near(self) -> frozenset[str]:
        """The results that may hold only up to a power that is dropped.

        Such a result is no equation between numbers. ``a = (1 + e)^2`` gives ``a = 1 + 2*e`` where
        ``e^2`` is dropped; the two together would make ``e`` zero, and the rates of change of the
        second one's sides differ by ``2*e*e'``. An inequality is never derived in this way.
        """
        out: set[str] = set()
        in_force = self.dropping(self.in_force())
        for result in self.results.values():  # each one rests on what comes before it
            if result.name in self.exact or result.formula.relation not in ("=", "!="):
                continue
            if self.dropping(result.using) or out & set(result.using) if result.using else in_force:
                out.add(result.name)
        return frozenset(out)

    def knowing(self, exact: Collection[str]) -> Theory:
        """The same theory, when derivations of these results are known that drop nothing."""
        return self if self.exact == frozenset(exact) else replace(self, exact=frozenset(exact))

    def dropping(self, names: Collection[str]) -> frozenset[str]:
        """Those among the names that only say which power of something small is dropped."""
        every = {a.name for a in self.assumptions.values() if a.basis == "truncation"}
        return frozenset(every & frozenset(names))

    def dropped(self, names: Collection[str]) -> list[Monomial]:
        """The products that these assumptions drop."""
        dropping = sorted(self.dropping(names))
        return [m for n in dropping for m in self.assumptions[n].formula.zero.terms]

    def changes(self, formula: Formula) -> bool:
        """Whether a formula is about something that changes with time."""
        names = formula.left.names() | formula.right.names()
        return any(own.varies or own.time for own in map(self.quantity, names))

    def plus(
        self, name: str, text: str, basis: str = "hypothesis", *, once: bool = False
    ) -> Theory:
        """The theory with one more assumption, which holds at all times or at one moment."""
        formula = self.read(text)
        own = Assumption(name, formula, basis, momentary=once and self.changes(formula))
        return replace(self, assumptions={**self.assumptions, name: own})

    def extended(
        self,
        quantities: Iterable[Quantity] = (),
        assumptions: Iterable[tuple[str, str, str]] = (),
        results: Iterable[tuple[str, str, Sequence[str]]] = (),
        signs: Mapping[str, str] | None = None,
    ) -> Theory:
        """The theory of the file with more in it than the file says.

        An assumption is ``(name, formula, basis)`` and a result ``(name, formula, using)``. Their
        names may have a dot, which no name in a file has. ``signs`` narrows what is declared of a
        quantity.
        """
        more = {q.name: q for q in quantities}
        if "pi" not in self.quantities:
            more["pi"] = PI
        theory = _theory(self.table, self.where, more, signs or {})
        added = {
            name: Assumption(name, theory.read(text), basis) for name, text, basis in assumptions
        }
        every = {**theory.assumptions, **added}
        theory = replace(theory, assumptions=every)
        further = {name: Result(name, theory.read(text), using=(*u,)) for name, text, u in results}
        return replace(theory, results={**theory.results, **further})

    def read(self, text: str) -> Formula:
        """A formula over the quantities of this theory."""
        with self._readable():
            return self.reader.read(text)

    def expression(self, text: str) -> Ratio:
        """The value of an expression over the quantities of this theory."""
        with self._readable():
            return self.reader.expression(text)

    @contextmanager
    def _readable(self) -> Iterator[None]:
        try:
            yield
        except (FormulaError, TooLarge) as error:
            raise SchemaError(f"{self.where}: {error}") from None


# --- reading a file ------------------------------------------------------------------------


class _Table:
    """One table of the file, with messages that say where the reader is."""

    def __init__(self, where: str, table: object, known: Sequence[str]) -> None:
        self.where = where
        if not isinstance(table, dict):
            raise SchemaError(f"{where} is a table")
        self.table = table
        for key in table:
            if key not in known:
                meant = alike(str(key), known, 1)
                hint = f"; did you mean {meant[0]!r}?" if meant else f"; known: {', '.join(known)}"
                raise SchemaError(f"{where}: unknown key {key!r}{hint}")

    def fail(self, key: str, message: str) -> SchemaError:
        return SchemaError(f"{self.where}.{key}: {message}")

    def text(self, key: str, needed: bool = False) -> str:
        value = self.table.get(key)
        if value is None and not needed:
            return ""
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
            raise self.fail(key, f"a text of at most {MAX_TEXT} characters is needed")
        return value.strip()

    def pin(self, key: str) -> str | None:
        """A note in one of its revisions."""
        text = self.text(key)
        if text and _PIN.fullmatch(text) is None:
            raise self.fail(key, "names a note with its revision, such as orbit.point_masses@1")
        return text or None

    def condition(self, key: str) -> str | None:
        text = self.text(key)
        if text and not is_valid(IdKind.CONDITION_ID, text):
            raise self.fail(key, f"{text!r} is not {FORMS[PATTERNS[IdKind.CONDITION_ID]]}")
        return text or None

    def claim(self, key: str) -> str | None:
        text = self.text(key)
        if text and not is_valid(IdKind.CLAIM_ID, text):
            raise self.fail(key, f"{text!r} is not {FORMS[PATTERNS[IdKind.CLAIM_ID]]}")
        return text or None

    def flag(self, key: str) -> bool:
        value = self.table.get(key, False)
        if not isinstance(value, bool):
            raise self.fail(key, "is true or false")
        return value

    def size(self, key: str) -> int:
        """How many components a vector has: ``true`` for three."""
        value = self.table.get(key, False)
        if value is False:
            return 0
        if value is True or value == 3:
            return 3
        if value == 2:
            return 2
        raise self.fail(key, "is the number of components: 2 or 3")

    def choice(self, key: str, among: Sequence[str], default: str | None = None) -> str:
        value = self.table.get(key, default)
        if value not in among:
            said = f"{value!r} is not one of" if value is not None else "is one of"
            raise self.fail(key, f"{said} {', '.join(among)}")
        return str(value)

    def number(self, key: str) -> Fraction | None:
        value = self.table.get(key)
        return None if value is None else self._number(key, value)

    def _number(self, key: str, value: object) -> Fraction:
        if isinstance(value, int) and not isinstance(value, bool):
            return Fraction(value)
        if isinstance(value, Decimal) and value.is_finite():
            exponent = value.as_tuple().exponent
            if isinstance(exponent, int) and abs(exponent) <= 400:
                return Fraction(value)
        raise self.fail(key, "is a finite number")

    def pair(self, key: str) -> tuple[Fraction, Fraction] | None:
        value = self.table.get(key)
        if value is None:
            return None
        if not isinstance(value, list) or len(value) != 2:
            raise self.fail(key, "is a pair [lowest, highest]")
        low, high = (self._number(key, v) for v in value)
        if low > high:
            raise self.fail(key, "the lowest value comes first")
        return low, high

    def names(self, key: str) -> tuple[str, ...]:
        value = self.table.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise self.fail(key, "is a list of names")
        if len(set(value)) != len(value):
            raise self.fail(key, "names something twice")
        return tuple(value)


def _entries(
    where: str, table: Mapping[str, Any], key: str, pattern: re.Pattern[str]
) -> list[tuple[str, str, Any]]:
    entries = table.get(key, {})
    if not isinstance(entries, dict) or len(entries) > MAX_ENTRIES:
        raise SchemaError(f"{where}: {key} is a table of at most {MAX_ENTRIES} entries")
    for name in entries:
        if pattern.fullmatch(name) is None:
            raise SchemaError(f"{where}: {key}: {name!r} is no name ({pattern.pattern})")
    return [(name, f"{where}: {key}.{name}", entry) for name, entry in entries.items()]


#: What a quantity can be, and what only a number can.
_OF_QUANTITY: Final = ("means", "unit", "varies", "measured", "vector", "field")
_OF_NUMBER: Final = ("sign", "time", "between", "place")


def _quantity(name: str, where: str, entry: object) -> Quantity:
    table = _Table(where, entry, (*_OF_QUANTITY, *_OF_NUMBER))
    if name in FUNCTIONS:  # one called norm can be told from norm(r) by the bracket
        raise SchemaError(f"{where}: {name!r} is the name of a function")
    out = Quantity(
        name,
        table.text("means"),
        table.text("unit") or None,
        table.choice("sign", SIGNS, "any"),
        table.flag("varies"),
        table.flag("time"),
        table.flag("measured"),
        table.pair("between"),
        table.size("vector"),
        table.flag("field"),
        table.flag("place"),
    )
    if out.vector and (own := next((key for key in _OF_NUMBER if table.table.get(key)), None)):
        raise table.fail(own, "is said of a number, not of a vector")
    if out.place and (name not in AXES or out.varies or out.field or out.time):
        raise table.fail("place", "a place is called x, y or z and does not depend on anything")
    if out.field:
        out = replace(out, varies=True)
    if name == PI.name:
        plain = Quantity(name, out.means, "1", "positive")
        if replace(out, unit=out.unit or "1", sign="positive") != plain:
            said = "pi is the number 3.14159...; give this quantity another name"
            raise SchemaError(f"{where}: {said}")
        return replace(PI, means=out.means or PI.means)
    if out.time and out.varies:
        raise table.fail("time", "time itself is not a quantity that varies with time")
    if out.between is not None and out.sign in ("positive", "nonnegative"):
        low = out.between[0]
        if low < 0 or (low == 0 and out.sign == "positive"):
            raise table.fail("between", f"the quantity is {out.sign}")
    return out


def _formula(table: _Table, key: str, read: Callable[[str], Formula]) -> Formula:
    text = table.text(key, needed=True)
    try:
        return read(text)
    except (FormulaError, TooLarge) as error:
        raise table.fail(key, str(error)) from None


def _assumption(name: str, where: str, entry: object, reader: Reader) -> Assumption:
    known = ("says", "means", "basis", "source", "note", "condition", "instead_of", "off_by")
    table = _Table(where, entry, (*known, "momentary"))
    formula = _formula(table, "says", reader.read)
    out = Assumption(
        name,
        formula,
        table.choice("basis", tuple(BASES)),
        table.text("means"),
        table.text("source") or None,
        table.pin("note"),
        table.condition("condition"),
        table.text("instead_of") or None,
        table.number("off_by"),
        table.flag("momentary"),
    )
    if all(own.zero.constant() is not None for _, own in formula.each):
        same = "both sides are the same expression, so it says nothing"
        what = "it is about numbers and says nothing about a quantity"
        raise table.fail("says", what if any(own.zero for _, own in formula.each) else same)
    if out.off_by is not None and (formula.relation != "=" or out.off_by < 0):
        raise table.fail("off_by", "is a distance of at least 0 between two sides of an equation")
    if out.momentary:
        if out.fixed or out.basis == "truncation":
            raise table.fail("momentary", f"a {out.basis} holds at all times")
        about = {n for _, own in formula.each for n in own.left.names() | own.right.names()}
        if not any(reader.changes(n) or n == reader.time for n in about):
            raise table.fail("momentary", "nothing in it changes with time, so it always holds")
    if out.basis == "truncation":
        if formula.parts:
            raise table.fail("says", "a truncation drops a product of small things, as in e^2 = 0")
        dropped = formula.difference.top
        if (
            formula.relation != "="
            or formula.divides_by
            or len(dropped.terms) != 1
            or dropped.degree() < 2
            or any("(" in n for n in dropped.names())
        ):
            raise table.fail("says", "a truncation drops a product of small things, as in e^2 = 0")
        if out.off_by is not None:
            raise table.fail("off_by", "what is dropped has the size of the dropped product")
    return out


def _result(name: str, where: str, entry: object, reader: Reader) -> Result:
    table = _Table(where, entry, ("says", "means", "using", "because", "source", "note"))
    formula = _formula(table, "says", reader.read)
    because = table.text("because") or None
    if because is not None:
        if formula.relation in ("=", "!="):
            raise table.fail("because", "shows the sign of an inequality")
        _formula(table, "because", lambda text: reader.read(f"{text} = 0"))
    return Result(
        name,
        formula,
        table.text("means"),
        table.names("using"),
        because,
        table.text("source") or None,
        table.pin("note"),
    )


def _spread(value: object, name: str) -> Iterator[tuple[str, object]]:
    """The elements of nested lists with their places: ``r[0]``, ``m[1][2]``."""
    if not isinstance(value, list):
        yield name, value
        return
    for k, own in enumerate(value):
        yield from _spread(own, f"{name}[{k}]")


def _lengths(value: object) -> tuple[int, ...] | None:
    """How long a list is, and the lists in it; ``None`` when they are not equally long."""
    if not isinstance(value, list):
        return ()
    inner = {_lengths(own) for own in value}
    if len(inner) != 1 or None in inner:
        return None
    (first,) = inner
    assert first is not None
    return (len(value), *first)


def _code(name: str, where: str, entry: object, reader: Reader) -> CodeLink:
    known = ("function", "gives", "takes", "given", "using", "claim", "means")
    table = _Table(where, entry, known)
    function = table.text("function", needed=True)
    if not _FUNCTION.fullmatch(function):
        raise table.fail("function", "is the import name of a function, such as orbits.period")

    shapes: dict[str, tuple[int, ...]] = {}

    def expressions(key: str, pairs: Iterable[tuple[str, object]], hint: str) -> dict[str, str]:
        out = {}
        for own, text in pairs:
            place = key + (own if own.startswith("[") else f".{own}" if own else "")
            if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
                raise table.fail(place, f"is an expression, as in {hint}")
            try:
                each = reader.spread(text.strip())
            except (FormulaError, TooLarge) as error:
                raise table.fail(place, str(error)) from None
            if "" in each:
                out[own] = each[""]
                continue
            if own.endswith("]"):
                raise table.fail(place, "is a vector; name one component of it, such as r.x")
            out |= {f"{own}[{k}]": part for k, part in enumerate(each.values())}
            if key == "takes":
                shapes[own] = (len(each),)
        return out

    said = table.table.get("gives")
    parts = list(_spread(said, ""))
    if isinstance(said, dict):
        parts = [p for k, own in said.items() for p in _spread(own, str(k))]
    if not parts:
        raise table.fail("gives", "names what the function returns")
    taken = table.table.get("takes", {})
    if not isinstance(taken, dict):
        raise table.fail("takes", 'names inputs, as in { a = "d1 + d2" }')
    for own, value in taken.items():
        shape = _lengths(value)
        if shape is None or 0 in shape:
            raise table.fail(f"takes.{own}", 'a vector is a list of expressions: ["x", "y"]')
        shapes |= {str(own): shape} if shape else {}
    given = table.table.get("given", {})
    if not isinstance(given, dict) or not all(
        isinstance(v, bool | int | str | Decimal) for v in given.values()
    ):
        raise table.fail("given", "sets arguments to a number, a word or a switch: { degree = 3 }")
    return CodeLink(
        name,
        function,
        expressions("gives", parts, 'gives = "m*v^2/2"'),
        expressions(
            "takes", (p for n, v in taken.items() for p in _spread(v, str(n))), '{ a = "d1 + d2" }'
        ),
        shapes,
        {str(n): Fraction(v) if isinstance(v, Decimal) else v for n, v in given.items()},
        table.names("using"),
        table.claim("claim"),
        table.text("means"),
        tuple(text.strip() for _, text in parts if isinstance(text, str)),
    )


def _numbers(where: str, declared: Mapping[str, Quantity]) -> dict[str, Quantity]:
    """The quantities with the components of each vector in its place."""
    sizes = sorted({own.vector for own in declared.values()} - {0})
    if len(sizes) > 1:
        raise SchemaError(f"{where}: all vectors of a theory have 2 components, or all have 3")
    fields = [name for name, own in declared.items() if own.field]
    out: dict[str, Quantity] = {}
    for name, own in declared.items():
        base, _, along = name.rpartition("_")
        if base in fields and along and set(along) <= set(AXES):
            said = f"this is the name of how {base} changes along {along}"
            raise SchemaError(f"{where}: quantities.{name}: {said}")
        if fields and name in AXES and not own.place:
            said = f"with fields in the theory, {name} is a place and needs place = true"
            raise SchemaError(f"{where}: quantities.{name}: {said}")
        for axis in AXES[: own.vector]:
            means = f"{own.means or name}, along {axis}"
            out[f"{name}.{axis}"] = replace(own, name=f"{name}.{axis}", means=means, vector=0)
        if not own.vector:
            out[name] = own
    return out


def _met(theory: Theory, node: Node) -> set[str]:
    """The names that were declared, of all that a written part speaks of: ``r`` for ``r.x``."""
    out = set[str]()
    for name in node.names():
        base, _, _ = theory.reader.parted(name)
        whole = base.partition(".")[0]
        out |= {base, whole} if whole in theory.vectors else {base}
    return out - (out - theory.vectors.keys() - theory.quantities.keys())


def _check_definitions(theory: Theory) -> None:
    """A definition gives a new name to an expression, and that is all it does."""
    defined: dict[str, str] = {}
    for own in theory.assumptions.values():
        if own.basis != "definition":
            continue
        where = f"{theory.where}: assumptions.{own.name}"
        formula = own.formula
        new = formula.left.text
        if formula.left.kind != "name" or formula.relation != "=":
            raise SchemaError(f"{where}: a definition reads: new name = expression")
        if new in _met(theory, formula.sides[1]):
            raise SchemaError(f"{where}: {new} is defined by itself")
        if new in defined:
            raise SchemaError(
                f"{where}: {new} already has a meaning from {defined[new]}; a second equation "
                "for it is an assumption, so give it another basis"
            )
        defined[new] = own.name
        quantity = theory.quantity(new)
        inside = [theory.quantity(n) for n in _met(theory, formula.sides[1])]
        if not quantity.field and any(q.field or q.place for q in inside):
            raise SchemaError(f"{where}: {new} depends on the place, so it needs field = true")
        if not quantity.varies and any(q.varies or q.time for q in inside):
            raise SchemaError(f"{where}: {new} changes with time, so it needs varies = true")
        if quantity.sign != "any":
            value = theory.reader.expression(formula.text.partition("=")[2])
            seen = {evident_sign(value.top * value.bottom(), theory.reader.sign)}
            seen.add(theory.reader.shown(formula.right))
            fits = {"positive": ("positive",), "nonnegative": ("positive", "nonnegative", "zero")}
            if seen.isdisjoint(fits.get(quantity.sign, ("positive", "negative"))):
                raise SchemaError(
                    f"{where}: that {new} is {quantity.sign} does not show in its definition; "
                    f"write it as an assumption, such as {new} > 0"
                )
    order = {
        new: _met(theory, theory.assumptions[name].formula.sides[1])
        for new, name in defined.items()
    }
    while order:
        ready = [new for new, names in order.items() if not names & order.keys()]
        if not ready:
            raise SchemaError(f"{theory.where}: definitions in a circle: {', '.join(order)}")
        for new in ready:
            del order[new]


def _check_names(theory: Theory) -> None:
    both = sorted(theory.assumptions.keys() & theory.results.keys())
    if both:
        raise SchemaError(f"{theory.where}: {both[0]} is an assumption and a result")
    for own in theory.assumptions.values():
        if own.instead_of is None:
            continue
        where = f"{theory.where}: assumptions.{own.name}.instead_of"
        other = theory.assumptions.get(own.instead_of)
        if other is None or other.instead_of is not None or other.name == own.name:
            raise SchemaError(f"{where}: names an assumption that is in force")
        if other.fixed or own.fixed:
            raise SchemaError(f"{where}: a {other.basis} has no other choice")
    earlier: set[str] = set()
    for result in theory.results.values():
        for name in result.using:
            if name in theory.assumptions or name in earlier:
                continue
            if name in theory.results:
                raise SchemaError(
                    f"{theory.where}: results.{result.name}.using: {name} comes later; a result "
                    "rests on assumptions and on results before it"
                )
            raise SchemaError(
                f"{theory.where}: results.{result.name}.using: nothing is called {name!r}"
                + _meant(name, [*theory.assumptions, *theory.results])
            )
        earlier.add(result.name)
    for link in theory.code.values():
        for name in link.using:
            if name not in theory.assumptions and name not in theory.results:
                raise SchemaError(
                    f"{theory.where}: code.{link.name}.using: nothing is called {name!r}"
                    + _meant(name, [*theory.assumptions, *theory.results])
                )


def _mentions(table: Mapping[str, Any], name: str) -> bool:
    """Whether a formula of the file uses a name."""
    word = re.compile(rf"(?<![A-Za-z0-9_]){name}(?![A-Za-z0-9_])")
    texts: list[object] = []
    for part in ("assumptions", "results", "code"):
        entries = table.get(part)
        for entry in entries.values() if isinstance(entries, dict) else ():
            if isinstance(entry, dict):
                texts += [entry.get(key) for key in ("says", "because")]
                for key in ("gives", "takes"):
                    own = entry.get(key)
                    parts = own.values() if isinstance(own, dict) else [own]
                    texts += [text for part in parts for _, text in _spread(part, "")]
    return any(isinstance(text, str) and word.search(text) for text in texts)


def _meant(name: str, names: Sequence[str]) -> str:
    found = alike(name, names, 1)
    return f"; did you mean {found[0]!r}?" if found else ""


def loads(text: str, where: str = "theory") -> Theory:
    """Read a theory from TOML text; :class:`SchemaError` says what is wrong and where."""
    if len(text.encode()) > MAX_BYTES:
        raise SchemaError(f"{where}: a theory has at most {MAX_BYTES} bytes", code="SE1003")
    try:
        table = tomllib.loads(text, parse_float=Decimal)
    except (ValueError, RecursionError) as error:  # a number can have too many digits for Python
        raise SchemaError(f"{where}: {error}") from None
    return _theory(table, where, {}, {})


def _theory(
    table: Mapping[str, Any], where: str, more: Mapping[str, Quantity], signs: Mapping[str, str]
) -> Theory:
    known = ("schema", "title", "about", "quantities", "assumptions", "results", "code")
    top = _Table(where, table, known)
    top.choice("schema", (SCHEMA,))
    quantities = {
        name: _quantity(name, place, entry)
        for name, place, entry in _entries(where, table, "quantities", _QUANTITY)
    }
    if PI.name not in quantities and _mentions(table, PI.name):
        quantities[PI.name] = PI
    quantities |= more
    vectors = {name: own for name, own in quantities.items() if own.vector}
    quantities = _numbers(where, quantities)
    quantities |= {n: replace(quantities[n], sign=sign) for n, sign in signs.items()}
    clocks = [q.name for q in quantities.values() if q.time]
    if len(clocks) > 1:
        raise SchemaError(f"{where}: {clocks[0]} and {clocks[1]} cannot both be the time")
    reader = Reader(
        {q.name: q.sign for q in quantities.values()},
        [q.name for q in quantities.values() if q.varies],
        clocks[0] if clocks else None,
        vectors={n: [f"{n}.{axis}" for axis in AXES[: q.vector]] for n, q in vectors.items()},
        fields=[q.name for q in quantities.values() if q.field],
    )
    theory = Theory(
        top.text("title", needed=True),
        quantities,
        {
            name: _assumption(name, place, entry, reader)
            for name, place, entry in _entries(where, table, "assumptions", _NAME)
        },
        {
            name: _result(name, place, entry, reader)
            for name, place, entry in _entries(where, table, "results", _NAME)
        },
        reader,
        top.text("about"),
        where,
        code={
            name: _code(name, place, entry, reader)
            for name, place, entry in _entries(where, table, "code", _NAME)
        },
        table=table,
        vectors=vectors,
    )
    _check_names(theory)
    _check_definitions(theory)
    return theory


def theory_files(config: ProjectConfig) -> list[Path]:
    """The theory files of a project: those that its settings name, else all that are there.

    A directory stands for the theory files below it; what lies in a hidden directory does not
    count. :class:`~ykn._core.config.ConfigError` for a path that leaves the project.
    """
    named = [project_path(config.root, name) for name in config.theories] or [config.root]
    found: dict[Path, None] = {}
    for path in named:
        found.update(dict.fromkeys(sorted(_below(path)) if path.is_dir() else [path]))
    return list(found)[:MAX_FILES]


def _below(directory: Path) -> Iterator[Path]:
    for path in directory.rglob(f"*{SUFFIX}"):
        if not any(part.startswith(".") for part in path.relative_to(directory).parts):
            yield path


def load(path: Path, where: str | None = None) -> Theory:
    """Read a theory file."""
    shown = where or path.name
    try:
        if path.stat().st_size > MAX_BYTES:
            raise SchemaError(f"{shown}: a theory has at most {MAX_BYTES} bytes", code="SE1003")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        reason = error.strerror if isinstance(error, OSError) else "is not UTF-8 text"
        raise SchemaError(f"{shown}: {reason}") from None
    return loads(text, shown)
