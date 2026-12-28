"""Whether a function computes a formula that somebody else wrote.

Two questions are asked of the source, neither by running it. Do the two formulas have the same
value at points drawn at random, in sixty digits? One point where they differ settles the matter,
and is shown. If they agree everywhere, does the one follow from the other in exact algebra
(:mod:`ykn.theory`)? Only that counts as the same formula; agreement without a derivation is
reported as what it is.
"""

from __future__ import annotations

import contextlib
import decimal
import json
import random
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Final

from ykn._core.errors import SchemaError
from ykn.reading.books import in_plain, readings
from ykn.reading.formula import (
    FOREIGN,
    NoFormula,
    Notation,
    algebra,
    in_algebra,
    number_text,
    shown,
    written,
)
from ykn.reading.function import Condition, Reading, Result, Way
from ykn.reading.names import Names as Known
from ykn.reading.points import TURNED, Range, constant, draw, ranges
from ykn.reading.vectors import Mismatch, Names, names_of, sides_in_numbers, unknown_name
from ykn.rounding.intervals import Interval
from ykn.rounding.program import SPECIAL, Builder, Program, Step, Test, every_step, exactly
from ykn.rounding.search import unreachable
from ykn.theory.document import Theory, loads
from ykn.theory.formulas import (
    FUNCTIONS,
    FormulaError,
    Node,
    Reader,
    factors_of,
    parse,
    parse_expression,
)
from ykn.theory.notation import AXES, SHORT, spelled_out
from ykn.theory.polynomials import Polynomial, TooLarge
from ykn.theory.polynomials import name as name_of
from ykn.theory.search import derive

__all__ = [
    "Comparison",
    "Mismatch",
    "algebraic",
    "compare",
    "facts_of",
    "familiar",
    "limited",
    "not_shown",
    "replaced",
    "theory_text",
]

#: Points at which both formulas are evaluated, and how often one is drawn at most.
POINTS: Final = 24
_DRAWS: Final = 1500
_DIGITS: Final = 60
#: In how many digits a difference is looked at that is small beside what it was worked out from.
_MOST_DIGITS: Final = 1500
#: Two values that agree to this are taken for the same number.
_SAME: Final = Fraction(1, 10**40)
#: From so many digits in common on it is a rounded number that makes the difference.
_MANY: Final = 12
ROUNDED: Final = "a rounded number in one of the two would explain that"
#: Formulas with more parts than this are compared step by step, with the names of the source.
_MOST_AT_ONCE: Final = 120
_CHAIN: Final = re.compile(r"(<=|>=|!=|<|>|=)")
_SIGN_OF: Final = {">": "positive", ">=": "nonnegative", "!=": "nonzero"}


@dataclass(frozen=True, slots=True)
class Comparison:
    """The answer for one result on one way, or for a vector of them.

    ``verdict`` is ``same``, ``differs``, ``agrees`` (at every point that was tried, without a
    derivation) or ``undecided`` (no point could be tried and no derivation was found).
    """

    verdict: str
    result: str
    formula: str
    when: str = ""
    #: Where they differ: the inputs, and the two values.
    at: tuple[tuple[str, str], ...] = ()
    values: tuple[str, str] | None = None
    #: What the code gives divided by what the formula gives, where that is the same everywhere.
    factor: str | None = None
    points: int = 0
    #: What the derivation relies on: that something is not 0, or has a sign.
    conditions: tuple[str, ...] = ()
    #: Signs of the inputs that it needs and that nobody has said yet.
    provided: tuple[str, ...] = ()
    #: Names in the formula that are neither inputs nor constants: the function works them out.
    inside: tuple[str, ...] = ()
    note: str = ""
    #: For a formula about vectors the answer for each number. What stands above is then the
    #: verdict on all of them together, with the point and the values of the first that differs.
    components: tuple[Comparison, ...] = ()
    #: The names of all results that the formula is about.
    about: tuple[str, ...] = ()
    #: How a formula was understood that leaves out signs or is written in LaTeX.
    read_as: str = ""
    #: Whether powers such as ``x^0.8`` were taken as ``exp(0.8*log(x))``, which wants ``x > 0``.
    powers: bool = False


@dataclass(frozen=True, slots=True)
class Fact:
    """``left relation right`` where one side is a name and the other a number, or any two."""

    text: str
    left: Node
    relation: str
    right: Node


def _each(facts: Sequence[Fact]) -> list[tuple[Node, str, Node]]:
    return [(fact.left, fact.relation, fact.right) for fact in facts]


def facts_of(texts: Sequence[str]) -> list[Fact]:
    """``0 <= e < 1`` as two facts; a comma outside of brackets separates as a new text does."""
    out: list[Fact] = []
    for text in (part.strip() for whole in texts for part in _between_commas(whole)):
        parts = _CHAIN.split(text)
        if len(parts) < 3 or not all(part.strip() for part in parts):
            raise Mismatch(f"{text!r} is no comparison, such as a > 0 or 0 <= e < 1")
        for k in range(0, len(parts) - 2, 2):
            one = f"{parts[k].strip()} {parts[k + 1]} {parts[k + 2].strip()}"
            try:
                left, relation, right = parse(one, further=True)
            except FormulaError as error:
                raise Mismatch(str(error)) from None
            out.append(Fact(one, left, relation, right))
    return out


def _between_commas(text: str) -> list[str]:
    """What stands between the commas that are in no bracket."""
    parts, depth = [""], 0
    for sign in text:
        depth += (sign in "([") - (sign in ")]")
        if sign == "," and depth <= 0:
            parts.append("")
        else:
            parts[-1] += sign
    return parts


def _in_numbers(names: Names, texts: Sequence[str]) -> list[Fact]:
    """Facts about the inputs, with numbers in the place of vectors: ``norm(r) > 6378``."""
    out = []
    for fact in facts_of([names.in_short(text) for text in texts]):
        left, right = (names.number(side) for side in (fact.left, fact.right))
        same = (left, right) == (fact.left, fact.right)
        text = fact.text if same else f"{written(left)} {fact.relation} {written(right)}"
        out.append(Fact(text, left, fact.relation, right))
    return out


# --- the formula as steps ------------------------------------------------------------------------


@dataclass(slots=True)
class _Compiler:
    """Turns formulas into steps next to those of the function, to evaluate both alike."""

    builder: Builder
    names: Mapping[str, int]

    def step(self, node: Node) -> int:
        b, parts = self.builder, node.parts
        match node.kind:
            case "number":
                return b.number(Fraction(node.text))
            case "name":
                if node.text == "pi":
                    return b.constant("pi")
                return self.names[node.text]
            case "power":
                return b.power(self.step(parts[0]), node.power)
            case "call":
                return self._called(node.text, parts)
            case "rate" | "change":
                raise Mismatch("a rate of change is no value that a function returns")
            case "operator":
                raise Mismatch(f"{node.text}() is about vectors, and this is about numbers")
        op = {"add": "add", "subtract": "subtract", "times": "multiply", "over": "divide"}
        if node.kind == "negate":
            return b.apply("negate", self.step(parts[0]))
        if node.kind not in op:
            raise Mismatch(f"{node.kind} is not read in a formula")
        return b.apply(op[node.kind], self.step(parts[0]), self.step(parts[1]))

    def _called(self, name: str, parts: Sequence[Node]) -> int:
        b = self.builder
        if name == "^":
            number = constant(parts[1])
            if number is not None:
                return b.power(self.step(parts[0]), number)
            return b.add(Step("raise", (self.step(parts[0]), self.step(parts[1]))))
        if name in ("max", "min"):
            out = self.step(parts[0])
            for part in parts[1:]:
                out = b.add(Step(f"{name}imum", (out, self.step(part))))
            return out
        if name not in (*FUNCTIONS, *SPECIAL):
            raise Mismatch(f"{name} is not read in a formula")
        return b.apply(name, self.step(parts[0]))


# --- the function as a theory --------------------------------------------------------------------


@dataclass(slots=True)
class _Said:
    """The quantities and the assumptions under which the formulas are compared."""

    signs: dict[str, str]
    conditions: list[str] = field(default_factory=list)
    definitions: list[tuple[str, str]] = field(default_factory=list)


def _combined(one: str, two: str) -> str:
    order = ("any", "nonzero", "nonnegative", "positive")
    if {one, two} == {"nonzero", "nonnegative"}:
        return "positive"
    return max(one, two, key=order.index)


def _say(said: _Said, left: Node, relation: str, right: Node, text: str) -> None:
    for a, b, sign in ((left, right, relation), (right, left, TURNED[relation])):
        zero = b.kind == "number" and Fraction(b.text) == 0
        if a.kind == "name" and zero and sign in _SIGN_OF and a.text in said.signs:
            said.signs[a.text] = _combined(said.signs[a.text], _SIGN_OF[sign])
            return
    if text not in said.conditions:
        said.conditions.append(text)


def algebraic(way: Way, mentioned: Collection[str]) -> tuple[Notation, dict[str, int]]:
    """The names for a comparison, and every name that the formula could have used.

    Only what the formula mentions keeps its name, and what algebra has no operation for;
    everything else is written out in terms of the inputs.
    """
    assert way.notation is not None
    notation = Notation(way.notation.steps, way.notation.names)
    ends = [r.step for r in way.results]
    tests = [c.test for c in way.conditions]
    notation.keep(ends, tests, apart=True)
    names = {name: i for i, name in {**notation.symbols, **notation.kept}.items()}
    steps = notation.steps
    notation.kept = {
        i: name for i, name in notation.kept.items() if name in mentioned or steps[i].op in FOREIGN
    }
    if notation.weight(ends) > _MOST_AT_ONCE:
        notation.kept = {i: name for name, i in names.items() if i not in notation.symbols}
    return notation, names


def _signs_of_names(notation: Notation) -> dict[str, str]:
    out = {}
    for i, name in {**notation.symbols, **notation.kept}.items():
        step = notation.steps[i]
        value = step.value if step.op == "number" else None
        out[name] = "any" if value is None else "positive" if value > 0 else "any"
    return out


def _definitions(notation: Notation) -> Iterator[tuple[str, Node]]:
    for i, name in notation.kept.items():
        if notation.steps[i].op == "call":
            continue
        try:
            yield name, algebra(notation, i, top=True)
        except NoFormula:
            continue  # it stays a name of its own: nothing is known about it


def theory_text(title: str, said: _Said, result: tuple[str, str] | None = None) -> str:
    """The comparison as a theory file, which ``ykn theory check`` decides in the same way."""
    lines = ['schema = "ykn-theory/1"', f"title = {_quoted(title)}", "", "[quantities]"]
    for name, sign in said.signs.items():
        lines.append(f"{name} = {{ sign = {_quoted(sign)} }}")
    for k, (name, formula) in enumerate(said.definitions, start=1):
        lines += ["", f"[assumptions.step_{k}]", f"says = {_quoted(f'{name} = {formula}')}"]
        lines.append('basis = "definition"')
    for k, text in enumerate(said.conditions, start=1):
        lines += ["", f"[assumptions.case_{k}]", f"says = {_quoted(text)}", 'basis = "condition"']
    if result is not None:
        lines += ["", f"[results.{result[0]}]", f"says = {_quoted(result[1])}"]
    return "\n".join(lines) + "\n"


def _quoted(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


# --- the comparison ------------------------------------------------------------------------------


def compare(
    reading: Reading,
    formula: str,
    *,
    where: Sequence[str] = (),
    part: str | None = None,
    from_a_book: bool = False,
) -> list[Comparison]:
    """Whether the function computes ``formula``, for every way that returns something.

    The formula is an expression in the inputs (``2*pi*sqrt(a^3/mu)``) or an equation with one new
    name for what the function returns (``T^2 = 4*pi^2*a^3/mu``). It may be about vectors
    (``a = -mu*r/norm(r)^3``, :mod:`ykn.reading.vectors`) and then asks about each number that the
    function returns. ``where`` says what else is known about the inputs (``a > 0``), and ``part``
    which of several results is meant.

    With ``from_a_book`` signs may be left out (``2 pi sqrt(a^3/mu)``) and the formula may be
    written in LaTeX; ``read_as`` then says how it was understood. ``1/sqrt(f) = -2*log10(x)`` is
    then meant only where the right side is not negative, and ``provided`` says it.
    """
    ways = list(reading.returning())
    if not ways:
        raise Mismatch(f"{reading.name} never returns anything")
    if reading.partly:  # one of them can give infinity, or nothing at all
        ways = [way for way in ways if way.results]
    return [_compare(reading, way, formula, where, part, from_a_book) for way in ways]


def _chosen(way: Way, name: str | None, part: str | None) -> Result:
    results = way.results
    if part is not None:
        found = [r for r in results if part in (r.name, r.label, r.label.strip("[].\"'"))]
        if not found:
            raise Mismatch(f"{part} is none of its results: {', '.join(r.name for r in results)}")
        return found[0]
    if len(results) == 1:
        return results[0]
    named = [r for r in results if r.name == name]
    if named:
        return named[0]
    raise Mismatch(
        f"it returns {len(results)} numbers; say which one is meant: "
        + ", ".join(r.name for r in results)
    )


_NOTHING: Final = Node("name", text="")


def _sides(text: str, known: Collection[str], from_a_book: bool) -> tuple[Node, Node, str]:
    """The two sides of a formula; an expression has the name ``""`` on its left.

    With them comes how it was understood, if it is not written as :func:`parse` wants it.
    """
    refused: FormulaError | None = None
    for further in (False, True):
        try:
            if not _CHAIN.search(text):
                return _NOTHING, parse_expression(text, further=further), ""
            left, relation, right = parse(text, further=further)
        except FormulaError as error:
            refused = refused or error
            continue
        if relation != "=":
            raise Mismatch("a formula to compare with is an equation or an expression")
        return left, right, ""
    assert refused is not None
    found = _of_a_book(text, known) if from_a_book else None
    if found is None:
        raise Mismatch(str(refused)) from None
    return found


def _of_a_book(text: str, known: Collection[str]) -> tuple[Node, Node, str] | None:
    """The same of a formula in LaTeX or without signs of multiplication, in its usual reading."""
    names = Known(dict.fromkeys(known, 0))
    whole = text if "=" in text else f"returned = {text}"
    try:
        (found,) = readings(whole, latex="\\" in text, known=lambda name: bool(names.find(name)))
    except ValueError:  # it is not read, or there are several equations
        return None
    formula = found[0]
    if formula.case or formula.unclear:
        return None

    def own(node: Node) -> Node:
        meant = names.find(node.text) if node.kind == "name" else []
        if len(meant) == 1 and node.text != "pi":
            return Node("name", text=meant[0])
        parts = tuple(map(own, node.parts))
        if node.kind == "call" and node.text in SHORT:
            return spelled_out(node.text, parts[0])
        return Node(node.kind, parts, "" if node.kind == "times" else node.text, node.power)

    alone = formula.left is None or whole != text
    said = in_plain(formula.right)
    if formula.left is None or alone:
        return _NOTHING, own(formula.right), said
    return own(formula.left), own(formula.right), f"{in_plain(formula.left)} = {said}"


def _compare(
    reading: Reading,
    way: Way,
    text: str,
    where: Sequence[str],
    part: str | None,
    from_a_book: bool,
) -> Comparison:
    names = names_of(reading, way)
    single = {*algebraic(way, ())[1], *names.short.values(), *(r.name for r in way.results)}
    left, right, read_as = _sides(names.in_short(text), {*single, *names.arrays}, from_a_book)
    sides, placed = (left, right), names.placed(text)
    known = _in_numbers(names, where)
    each = sides_in_numbers(names, sides, single, placed, part)
    if each is None or len(each) == 1:
        sides = each[0] if each else sides
        found_one = _one(
            reading,
            way,
            names,
            text,
            sides,
            known,
            placed,
            part,
            read_as=read_as,
            lenient=from_a_book,
        )
        return replace(found_one, read_as=read_as)
    found = [
        _one(reading, way, names, text, own, known, set(), None, f"component {axis}")
        for own, axis in zip(each, AXES, strict=False)
    ]
    order = ("differs", "undecided", "agrees", "same")
    worst = min(found, key=lambda own: order.index(own.verdict))
    factors = {own.factor for own in found}
    return replace(
        worst,
        factor=factors.pop() if len(factors) == 1 else None,
        points=min(own.points for own in found),
        conditions=tuple(dict.fromkeys(c for own in found for c in own.conditions)),
        provided=tuple(dict.fromkeys(p for own in found for p in own.provided)),
        inside=tuple(dict.fromkeys(n for own in found for n in own.inside)),
        components=tuple(found),
        about=tuple(dict.fromkeys(name for own in found for name in own.about)),
    )


def _one(
    reading: Reading,
    way: Way,
    known_as: Names,
    text: str,
    sides: tuple[Node, Node],
    known: Sequence[Fact],
    placed: set[str],
    part: str | None,
    together: str = "",
    read_as: str = "",
    lenient: bool = False,
) -> Comparison:
    """The answer for an equation between two numbers.

    ``together`` is what it is called when it speaks of several results at once. A ``lenient``
    one is meant only for inputs at which both sides can be the same: where the one is a root or a
    square, the other one is not negative, and the answer says so.
    """
    left, right = sides
    spoken = left.names() | right.names()
    mentioned = spoken | {n for fact in known for n in fact.left.names() | fact.right.names()}
    notation, names = algebraic(way, mentioned)
    builder = Builder(list(reading.steps), {s: i for i, s in enumerate(reading.steps)})
    for source, short in known_as.short.items():
        if short in mentioned and short not in names:  # the function does without it on this way
            names[short] = builder.input(source)
            notation.symbols[names[short]] = short
    notation.steps = tuple(builder.steps)
    # a constant that the formula does not name is there with its number
    notation.symbols = {
        i: name
        for i, name in notation.symbols.items()
        if notation.steps[i].op == "input" or name in mentioned
    }
    results = {r.name: r for r in way.results}
    new = sorted(spoken - {"pi", *names, *results})
    if len({*new, *placed}) > 1:
        raise unknown_name(sorted({*new, *placed}), left, {*names, *known_as.arrays})
    about = {n: results[n] for n in sorted(spoken) if n in results}
    if new or not about:
        # What the function returns goes by the new name, by its own name, or stands on the left.
        asked = "".join(new) or next(iter(about), None)
        result = _chosen(way, asked, part)
        about = {asked or result.name: result}
        if left == Node("name", text=""):
            left = Node("name", text=asked or result.name)
    elif part is not None and (other := _chosen(way, None, part).name) not in about:
        raise Mismatch(f"--part {part} is {other}, and the formula is about {min(about)}")
    compiler = _Compiler(builder, {**names, **{n: r.step for n, r in about.items()}})
    for fact in known:
        _check_names(fact.left.names() | fact.right.names(), {*names, *about, "pi"}, names)
    sides_as_steps = compiler.step(left), compiler.step(right)
    limits = [(compiler.step(f.left), f.relation, compiler.step(f.right)) for f in known]
    # 1/sqrt(f) = -2*log10(x) says nothing about f where the right side is negative
    fixed = (never_negative(left), never_negative(right)) if lenient else (True, True)
    steps = tuple(builder.steps)
    seen = _at_points(reading, way, notation, steps, sides_as_steps, limits, known, fixed)
    used = sorted((left.names() | right.names()) & set(notation.kept.values()) - about.keys())
    meant = tuple(dict.fromkeys(r.name for r in about.values()))
    base = Comparison(
        "undecided",
        together if together and len(meant) > 1 else ", ".join(meant),
        text,
        way.when,
        points=seen.points,
        inside=tuple(used),
        about=meant,
    )
    if seen.differs is not None:
        return _different(base, seen, notation)
    further = _further(left) or _further(right)
    before, notation.steps = notation.steps, steps
    powers = any("^" in _functions(shown(notation, step, top=True)) for step in sides_as_steps)
    notation.steps = before
    try:
        said = _said(way, notation, known)
        needs = ""
        if seen.wants_a_sign:
            needs = f"{_side_of(read_as or text, fixed.index(False))} >= 0"
        # The name of the result gives way to what the function computes.
        if further:
            notation.steps = steps
            left, right = (algebra(notation, step, top=True) for step in sides_as_steps)
        else:
            computed = {n: algebra(notation, r.step, top=True) for n, r in about.items()}
            left, right = (replaced(side, computed) for side in (left, right))
        if needs:  # neither side is negative now, so they are equal if their squares are
            left, right = (Node("power", (side,), power=2) for side in (left, right))
        goal = f"{written(left)} = {written(right)}"
        exact = _Exact(reading.symbol, said, goal, _bounds(known, way, notation))
        found = exact.shown() or exact.shown_with_signs(sorted(notation.symbols.values()))
    except (NoFormula, SchemaError, RecursionError) as error:
        note = str(error).removeprefix(f"SE1001: {reading.symbol}: ")
        if isinstance(error, RecursionError):
            note = "the formula is nested too deeply for algebra"
        return _with(base, verdict="agrees" if seen.points else "undecided", note=note)
    if found is not None:
        if needs:
            signs = found.get("provided", ())
            assert isinstance(signs, tuple)
            found |= {"provided": (*signs, needs)}
        return _with(base, verdict="same", powers=powers, **found)
    note = f"only inputs with {needs} were tried" if needs else ""
    return _with(base, verdict="agrees" if seen.points else "undecided", note=note)


def limited(reading: Reading, facts: Sequence[str]) -> Reading:
    """The function for those inputs only that have ``facts``: a condition more on every way.

    Such a condition has the line 0. It speaks of the inputs as they are, not of computed values.
    """
    if not facts:
        return reading
    builder = Builder(list(reading.steps), {s: i for i, s in enumerate(reading.steps)})
    ways = []
    for way in reading.ways:
        tests = _tests(builder, reading, way, facts)
        said = tuple(Condition(text, test, 0) for text, test in tests)
        ways.append(replace(way, conditions=(*way.conditions, *said)))
    steps = tuple(builder.steps)
    for k, way in enumerate(ways):
        assert way.notation is not None
        ways[k] = replace(way, notation=replace(way.notation, steps=steps))
    return replace(reading, steps=steps, ways=tuple(ways))


def _tests(
    builder: Builder, reading: Reading, way: Way, texts: Sequence[str]
) -> list[tuple[str, Test]]:
    """Facts in the names of :func:`compare`, as comparisons of steps."""
    known_as = names_of(reading, way)
    facts = _in_numbers(known_as, texts)
    said = {n for f in facts for n in f.left.names() | f.right.names()}
    _, names = algebraic(way, said)
    # a way that ends early in an exception may not have come across every input
    names |= {
        n: builder.input(o) for o, n in known_as.short.items() if n not in names and n in said
    }
    compiler = _Compiler(builder, names)
    out = []
    for fact in facts:
        _check_names(fact.left.names() | fact.right.names(), {*names, "pi"}, names)
        left, right = compiler.step(fact.left), compiler.step(fact.right)
        if fact.relation in (">", "<="):
            left, right = right, left
        relation = "=" if fact.relation in ("=", "!=") else "<"
        out.append((fact.text, Test(relation, left, right, fact.relation in ("<", ">", "="))))
    return out


def not_shown(
    reading: Reading, way: Way, facts: Sequence[str], box: Mapping[str, Interval]
) -> list[str]:
    """Those of ``facts`` that some input of the box on this way may violate.

    A fact speaks of the names of :func:`compare`. It is shown when no point of the box goes the
    way on which it does not hold.
    """
    builder = Builder(list(reading.steps), {s: i for i, s in enumerate(reading.steps)})
    tests = tuple(c.test for c in way.conditions)
    out = []
    for text, test in _tests(builder, reading, way, facts):
        against = replace(test, holds=not test.holds)
        if not unreachable(Program(tuple(builder.steps), test.left, (*tests, against)), box):
            out.append(text)
    return out


def _with(base: Comparison, **changes: object) -> Comparison:
    return replace(base, **changes)  # type: ignore[arg-type]  # the fields of the same class


def _check_names(used: frozenset[str], known: set[str], names: Mapping[str, int]) -> None:
    for name in sorted(used - known):
        raise Mismatch(f"{name} is no name of the function; it has {', '.join(sorted(names))}")


def never_negative(node: Node) -> bool:
    """Whether a formula is a root, a square or the like, whatever its names stand for."""
    match node.kind:
        case "number":
            return True
        case "power":
            return node.power % 2 == 0
        case "call":
            return node.text in ("sqrt", "abs", "norm", "exp", "cosh", "hypot")
        case "times" | "over" | "add":
            return all(map(never_negative, node.parts))
    return False


def _side_of(text: str, which: int) -> str:
    """The left or the right side of an equation, as it is written."""
    return text.split("=")[which].strip()


def _functions(node: Node) -> set[str]:
    """The functions in a formula; ``^`` is that of a power which is no whole number."""
    out: set[str] = set()
    waiting = [node]
    while waiting:  # a sum of thousands of terms is a deep tree
        own = waiting.pop()
        waiting += own.parts
        if own.kind == "call":
            out.add(own.text)
    return out


def _further(node: Node) -> bool:
    """Whether a formula has something that no theory has, such as ``x^0.8``."""
    return not _functions(node) <= {*FUNCTIONS}


def replaced(node: Node, by: Mapping[str, Node]) -> Node:
    """The formula with other formulas in the place of some names."""
    if node.kind == "name":
        return by.get(node.text, node)
    return replace(node, parts=tuple(replaced(part, by) for part in node.parts))


def _said(way: Way, notation: Notation, known: Sequence[Fact]) -> _Said:
    said = _Said({"pi": "positive", **_signs_of_names(notation)})
    for condition in way.conditions:
        test = condition.test
        sides = [algebra(notation, i) for i in (test.left, test.right)]
        relation = {("<", True): "<", ("<", False): ">=", ("=", True): "=", ("=", False): "!="}
        sign = relation[test.relation, test.holds]
        _say(said, sides[0], sign, sides[1], f"{written(sides[0])} {sign} {written(sides[1])}")
    for fact in known:
        left, right = in_algebra(fact.left), in_algebra(fact.right)
        same = (left, right) == (fact.left, fact.right)
        text = fact.text if same else f"{written(left)} {fact.relation} {written(right)}"
        _say(said, left, fact.relation, right, text)
    for name, node in _definitions(notation):
        said.definitions.append((name, written(node)))
        said.signs[name] = Reader(said.signs).shown(node)
        if said.signs[name] not in ("positive", "nonnegative", "nonzero"):
            said.signs[name] = "any"
    said.conditions = [c for c in said.conditions if not _always(c, said.signs)]
    return said


def _always(text: str, signs: Mapping[str, str]) -> bool:
    """Whether a condition holds for all inputs, as ``x >= x/3*3`` does: it says nothing."""
    left, _, right = parse(text)
    if not left.names() | right.names():
        return True
    try:
        formula = Reader(signs).read(text)
    except (FormulaError, TooLarge):
        return False
    return not formula.zero and formula.relation in ("=", ">=", "<=")


@dataclass(slots=True)
class _Exact:
    """The question in exact algebra, asked with what is known and then with what may be missing."""

    title: str
    said: _Said
    goal: str
    #: Between which numbers the inputs lie.
    bounds: Mapping[str, Range]

    def shown(self, signs: Mapping[str, str] | None = None) -> dict[str, object] | None:
        said = replace(self.said, signs={**self.said.signs, **(signs or {})})
        theory = loads(theory_text(self.title, said), self.title)
        names = tuple(theory.assumptions)
        goal = theory.read(self.goal)
        found = derive(theory, names, goal)
        if found and found.used is not None:
            meant = (c.says for c in found.used.conditions if c.kind == "meaning")
            return {"conditions": tuple(dict.fromkeys(meant))}
        root = self._by_squares(theory, names, goal.zero)
        return None if root is None else {"note": root}

    def shown_with_signs(self, inputs: Sequence[str]) -> dict[str, object] | None:
        """The same when more inputs are positive; then as few of them and as little as it takes."""
        weak = ("any", "nonzero", "nonnegative")
        open_ones = {n: "positive" for n in inputs if self.said.signs.get(n) in weak}
        for name, (_, high) in self.bounds.items():
            if high is not None and high <= 0:  # it is known not to be positive
                open_ones.pop(name, None)
        found = self.shown(open_ones) if open_ones else None
        if found is None:
            return None
        for name in list(open_ones):
            for weaker in (None, "nonzero", "nonnegative"):
                fewer = {n: s for n, s in open_ones.items() if n != name}
                if weaker is not None:
                    fewer[name] = weaker
                again = self.shown(fewer)
                if again is not None:
                    open_ones, found = fewer, again
                    break
        words = {"positive": ">", "nonnegative": ">=", "nonzero": "!="}
        said = tuple(f"{name} {words[sign]} 0" for name, sign in open_ones.items())
        return {**found, "provided": said}

    def _by_squares(self, theory: Theory, names: Sequence[str], zero: Polynomial) -> str | None:
        """``a*sqrt(b) = c`` where neither ``a`` nor ``c`` is negative and the squares agree."""
        for root in sorted(zero.names()):
            function, argument = theory.reader.calls.get(root, ("", None))
            if function != "sqrt" or argument is None or zero.degree(root) != 1:
                continue
            factor = zero.derivative(root)
            rest = zero - factor * name_of(root)
            for sign in (1, -1):
                if not (
                    self._nonnegative(factor * sign, theory)
                    and self._nonnegative(rest * -sign, theory)
                ):
                    continue
                goal = theory.read(f"({factor})^2*({argument}) = ({rest})^2")
                if derive(theory, names, goal):
                    return f"the square of {root} settles it, and neither side is negative"
        return None

    def _nonnegative(self, polynomial: Polynomial, theory: Theory) -> bool:
        """A polynomial whose factors show their signs, by the ranges of what is in them."""
        if not polynomial:
            return True
        scale, factors = factors_of(polynomial)
        sign = 1 if scale > 0 else -1
        for factor, power in factors.items():
            low, high = self._range(factor, theory)
            if power % 2 == 0 or (low is not None and low >= 0):
                continue
            if high is None or high > 0:
                return False
            sign = -sign
        return sign > 0

    def _range(self, polynomial: Polynomial, theory: Theory) -> Range:
        low: Fraction | None = Fraction(0)
        high: Fraction | None = Fraction(0)
        for monomial, number in polynomial.terms.items():
            part: Range = (Fraction(number), Fraction(number))
            for name, power in monomial:
                part = _times_range(part, _power_range(self._of(name, theory), power))
            low = None if low is None or part[0] is None else low + part[0]
            high = None if high is None or part[1] is None else high + part[1]
        return low, high

    def _of(self, name: str, theory: Theory) -> Range:
        function = theory.reader.calls.get(name, ("", None))[0]
        if function in ("sin", "cos"):
            return Fraction(-1), Fraction(1)
        low, high = self.bounds.get(name, (None, None))
        if theory.reader.sign(name) in ("positive", "nonnegative"):
            low = max(low or Fraction(0), Fraction(0))
        return low, high


def _times_range(a: Range, b: Range) -> Range:
    if (Fraction(0), Fraction(0)) in (a, b):
        return Fraction(0), Fraction(0)
    ends = []
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            if x is not None and y is not None:
                ends.append((x * y, 0))
                continue
            # an end at infinity: its sign is that of the product of the two ends
            sides = [(-1 if i == 0 else 1) if x is None else (x > 0) - (x < 0)]
            sides.append((-1 if j == 0 else 1) if y is None else (y > 0) - (y < 0))
            ends.append((Fraction(0), sides[0] * sides[1]))
    low = None if any(sign < 0 for _, sign in ends) else min(v for v, _ in ends)
    high = None if any(sign > 0 for _, sign in ends) else max(v for v, _ in ends)
    return low, high


def _power_range(a: Range, power: int) -> Range:
    out: Range = (Fraction(1), Fraction(1))
    for _ in range(power):
        out = _times_range(out, a)
    if power % 2 == 0 and (out[0] is None or out[0] < 0):
        return Fraction(0), out[1]
    return out


def _bounds(known: Sequence[Fact], way: Way, notation: Notation) -> dict[str, Range]:
    names = {notation.steps[i].name: name for i, name in notation.symbols.items()}
    return {names[own]: r for own, r in ranges(notation, _each(known), way).items() if own in names}


# --- numbers -------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Seen:
    points: int = 0
    #: Whether one side cannot be negative and the other one was, at some input.
    wants_a_sign: bool = False
    differs: tuple[dict[str, Fraction], decimal.Decimal, decimal.Decimal] | None = None
    ratios: list[decimal.Decimal] = field(default_factory=list)


def _at_points(
    reading: Reading,
    way: Way,
    notation: Notation,
    steps: Sequence[Step],
    sides: tuple[int, int],
    limits: Sequence[tuple[int, str, int]],
    known: Sequence[Fact],
    fixed: tuple[bool, bool],
) -> _Seen:
    """Both sides at random points that go this way.

    The result of a function that is not looked into is an input like the others: whatever it is,
    it is the same on both sides.
    """
    seen = _Seen()
    steps = tuple(
        Step("input", name=notation.kept.get(i, step.name)) if step.op == "call" else step
        for i, step in enumerate(steps)
    )
    named = [*notation.symbols, *notation.kept]
    inputs = [steps[i].name for i in named if steps[i].op == "input"]
    between = ranges(notation, _each(known), way)
    pick = random.Random(json.dumps([reading.symbol, *(f.text for f in known)]))
    every = Program(steps, 0)
    one, two = every.at(sides[0]), every.at(sides[1])
    against = {"<": ">=", "=": "!="}
    tests = [
        (every.at(t.left), t.relation if t.holds else against[t.relation], every.at(t.right))
        for t in (c.test for c in way.conditions)
    ]
    tests += [(every.at(a), relation, every.at(b)) for a, relation, b in limits]
    for _ in range(_DRAWS):
        if seen.points >= POINTS:
            break
        point = {name: draw(pick, between.get(name)) for name in inputs}
        try:
            if not all(_holds(a, r, b, point) for a, r, b in tests):
                continue
            values = _two_numbers(one, two, point)
            if values and not all(_holds(a, r, b, point, surely=True) for a, r, b in tests):
                continue  # only rounding took the point this way
        except (ArithmeticError, ValueError, LookupError):
            continue
        if values and fixed[0] != fixed[1] and values[fixed.index(False)] < 0:
            seen.wants_a_sign = True
            continue
        seen.points += 1
        if values is None:
            continue
        if seen.differs is None:
            seen.differs = (point, *values)
        if values[1]:
            whole = decimal.Context(prec=_DIGITS)
            with decimal.localcontext(whole), contextlib.suppress(decimal.Overflow):
                seen.ratios.append(values[0] / values[1])
    return seen


def _two_numbers(
    one: Program, two: Program, point: Mapping[str, Fraction]
) -> tuple[decimal.Decimal, decimal.Decimal] | None:
    """Two values that are not the same number, or ``None``.

    What rounding leaves of a sum that is 0 is not 0 either. So a difference counts only if it is
    there in twice as many digits as well, and if these are enough to see it: ``1 - tanh(200)`` is
    0 in 120 digits, and yet no 0. :class:`ArithmeticError` says that no number of digits is.
    """
    short = [exactly(program, point, _DIGITS) for program in (one, two)]
    if _alike(*short):
        return None
    every = [every_step(program, point, 2 * _DIGITS) for program in (one, two)]
    long = [values[program.result] for program, values in zip((one, two), every, strict=True)]
    gap = _settled(short[0] - short[1], long[0] - long[1])
    if not gap:
        return None
    largest = max(abs(value) for values in every for value in values)
    wanted = largest.adjusted() - gap.adjusted() + _DIGITS
    if wanted > 2 * _DIGITS:
        if wanted > _MOST_DIGITS:
            raise ArithmeticError("the two are too near to each other to be told apart")
        long = [exactly(program, point, wanted) for program in (one, two)]
        return None if _alike(*long) else (long[0], long[1])
    return _settled(short[0], long[0]), _settled(short[1], long[1])


def _alike(one: decimal.Decimal, two: decimal.Decimal) -> bool:
    """Whether two values are the same number, but for what is lost in some tens of digits."""
    size = max(abs(one), abs(two))
    return not size or Fraction(abs(one - two)) <= _SAME * Fraction(size)


def _settled(short: decimal.Decimal, long: decimal.Decimal) -> decimal.Decimal:
    """A number that was worked out twice, in more digits the second time.

    It stays what it is. The remainder of a sum that is 0 shrinks with every digit, and is 0 here.
    """
    return long if abs(short - long) <= abs(long).scaleb(-3) else decimal.Decimal(0)


def _holds(
    a: Program, relation: str, b: Program, point: Mapping[str, Fraction], *, surely: bool = False
) -> bool:
    gap = exactly(a, point, _DIGITS) - exactly(b, point, _DIGITS)
    if surely:
        gap = _settled(gap, exactly(a, point, 2 * _DIGITS) - exactly(b, point, 2 * _DIGITS))
    return {
        "<": gap < 0,
        "<=": gap <= 0,
        ">": gap > 0,
        ">=": gap >= 0,
        "=": not gap,
        "!=": bool(gap),
    }[relation]


def _different(base: Comparison, seen: _Seen, notation: Notation) -> Comparison:
    assert seen.differs is not None
    point, one, two = seen.differs
    back = {notation.steps[i].name: name for i, name in notation.symbols.items()}
    at = tuple((back.get(name, name), number_text(value)) for name, value in point.items())
    factor = None
    if len(seen.ratios) >= 3 and len(seen.ratios) == seen.points:
        first = seen.ratios[0]
        if first and all(
            abs(r - first) <= abs(first) * decimal.Decimal("1e-35") for r in seen.ratios
        ):
            factor = familiar(first)
    note = ""
    if (same := _in_common(one, two)) >= _MANY:  # RAD = 0.017453292519943295 for pi/180
        factor, note = None, f"they agree to {same} digits: {ROUNDED}"
    return _with(
        base, verdict="differs", at=at, values=told_apart(one, two), factor=factor, note=note
    )


def _in_common(one: decimal.Decimal, two: decimal.Decimal) -> int:
    """To how many digits two numbers agree that are not the same."""
    return max(one.adjusted(), two.adjusted()) - (one - two).adjusted()


def told_apart(one: decimal.Decimal, two: decimal.Decimal) -> tuple[str, str]:
    """Two numbers in twelve digits, and in more if they would look the same then."""
    texts = short_value(one), short_value(two)
    for digits in (17, 25, 40, 80):
        if texts[0] != texts[1]:
            break
        texts = short_value(one, digits), short_value(two, digits)
    return texts


def short_value(value: decimal.Decimal, digits: int = 12) -> str:
    """So many digits, without zeros at their end."""
    text = f"{value:.{digits}g}"
    return re.sub(r"\.?0+(?=e|$)", "", text) if "." in text else text


def familiar(value: decimal.Decimal) -> str:
    """A number as a person knows it: 2, 1/3, 2*pi, sqrt(2)."""
    circle = exactly(Program((Step("constant", name="pi"),), 0), {}, _DIGITS)
    with decimal.localcontext(decimal.Context(prec=_DIGITS)):
        for name, unit in (
            ("", decimal.Decimal(1)),
            ("pi", circle),
            ("pi^2", circle * circle),
            ("1/pi", 1 / circle),
        ):
            ratio = Fraction(value / unit).limit_denominator(1000)
            if ratio and abs(Fraction(value / unit) - ratio) < Fraction(1, 10**30):
                return _times(ratio, name)
        square = Fraction(value * value).limit_denominator(1000)
        if square and abs(Fraction(value * value) - square) < Fraction(1, 10**30):
            return f"{'-' if value < 0 else ''}sqrt({number_text(square)})"
    return short_value(value)


def _times(ratio: Fraction, name: str) -> str:
    text = number_text(ratio)
    if not name:
        return text
    if name.startswith("1/"):
        return f"{text}/{name[2:]}"
    return name if ratio == 1 else f"-{name}" if ratio == -1 else f"{text}*{name}"
