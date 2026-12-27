"""The formula of a function of the project, over the quantities of a theory (ADR-0051).

What was read from the source speaks of the arguments of the function. An entry of the theory says
what each of them is, and what a called function gives that has an entry of its own. This module
puts the one in the place of the other. What has no counterpart in algebra stays a name, together
with what is true of it.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

from ykn._core.errors import SchemaError
from ykn.chain.points import DIGITS, Points, Values
from ykn.reading.compare import algebraic, replaced
from ykn.reading.formula import NoFormula, algebra, number_text, written
from ykn.reading.function import Called, Condition, Reading, Result, Way
from ykn.rounding.program import Program, Step, every_step
from ykn.theory.document import CodeLink, Quantity, Theory
from ykn.theory.formulas import Node, Reader, parse_expression
from ykn.theory.polynomials import TooLarge
from ykn.theory.search import prove

__all__ = ["CLOSE", "Setting", "Translation", "Unlinked"]

#: Two values that are as close as this part of them are taken for the same. The points at which
#: they are compared hold to forty digits.
CLOSE: Final = Fraction(1, 10**38)
#: A formula with more parts than this, or with more steps, is not given to algebra.
_MOST_PARTS: Final = 600
_MOST_STEPS: Final = 12
#: At how many points a step of the function is compared with the quantities of the theory.
_ASKED: Final = 8
_RELATIONS: Final = {("<", True): "<", ("<", False): ">=", ("=", True): "=", ("=", False): "!="}


class Unlinked(Exception):
    """Something of the function has no counterpart in the theory."""


@dataclass(frozen=True)
class Setting:
    """What a translation is made from."""

    theory: Theory
    link: CodeLink
    reading: Reading
    #: The assumptions that may be used, with what always holds.
    names: frozenset[str]
    #: The other entries of the theory about a function.
    others: Callable[[str], Sequence[CodeLink]]


class Translation:
    """One result on one way through a function; without a result only what leads this way."""

    def __init__(self, setting: Setting, way: Way, result: Result | None) -> None:
        self.setting, self.way, self.result = setting, way, result
        self.theory = setting.theory
        self.steps = setting.reading.steps
        only = replace(way, results=(result,) if result is not None else ())
        self.notation, _ = algebraic(only, ())
        #: What each name of the function's formula is in the theory.
        self.table: dict[str, Node] = {}
        #: What stands for the steps whose value is not worked out from the source.
        self.stands: dict[int, Node] = {}
        #: Quantities that the theory does not have, and what is known of them.
        self.quantities: list[Quantity] = []
        self.definitions: list[tuple[str, str, str]] = []
        #: The comparisons on this way, as assumptions.
        self.assumed: list[tuple[str, str, str]] = []
        #: The constants of the source that stand for something: name, number, what for.
        self.constants: list[tuple[str, str, str]] = []
        #: The entries of called functions that are taken at their word, and what has to hold so
        #: that such a function is asked for what its entry is about.
        self.relies: list[str] = []
        self.asked: list[str] = []
        #: What has no value that is known, with the reason, and what algebra has no formula for.
        self.unknown: dict[str, str] = {}
        self.foreign: set[str] = set()
        for i, own in self.notation.symbols.items():
            self.table[own] = self._symbol(i, own)
        for i, own in self.notation.kept.items():
            self.table[own] = self._kept(i, own)
        self._conditions()

    @property
    def defined(self) -> list[str]:
        return [name for name, _, _ in self.definitions]

    # --- what the names of the source are in the theory ---------------------------------------

    def _symbol(self, i: int, own: str) -> Node:
        """An input or a named constant."""
        step = self.steps[i]
        said = _said_of(self.setting.link, step.name, own)
        if said is None and own in self.theory.quantities:
            said = own
        if said is not None:
            self.stands[i] = node = parse_expression(said)
            if step.op == "number":
                assert step.value is not None
                entry = (step.name, number_text(step.value), said)
                self.constants += [entry] if entry not in self.constants else []
            return node
        if step.op == "number":
            assert step.value is not None
            return _number(step.value)
        raise Unlinked(
            f"its input {step.name} is no quantity of the theory; takes = {{ {step.name} = "
            '"..." } says what it is'
        )

    def node(self, i: int, *, top: bool = False) -> Node:
        """The formula of a step; :class:`NoFormula` for what algebra does not have."""
        return replaced(algebra(self.notation, i, top=top), self.table)

    def _argument(self, i: int) -> Node:
        """An argument of a call, which need not be part of the formula."""
        step = self.steps[i]
        if step.op in ("input", "number") and i not in self.notation.symbols and step.name:
            return self._symbol(i, step.name.rpartition(".")[2])
        return self.node(i)

    def _new(self, wanted: str, sign: str, names: Iterable[str]) -> Node:
        """A quantity that the theory does not have; it changes if one of ``names`` does."""
        every = [*self.theory.quantities.values(), *self.quantities]
        taken = {q.name for q in every}
        own, k = wanted[:30], 1
        while own in taken:
            k += 1
            own = f"{wanted[:30]}_{k}"
        varying = {q.name for q in every if q.varies or q.time}
        self.quantities.append(Quantity(own, sign=sign, varies=bool(varying & set(names))))
        return Node("name", text=own)

    def _kept(self, i: int, own: str) -> Node:
        """A step for which algebra has no operation, or that is a name to keep things short."""
        step = self.steps[i]
        if step.op == "call":
            return self._call(i, own)
        if step.op == "atan2":
            return self._angle(own, *step.args)
        try:
            formula = self.node(i, top=True)
        except NoFormula:
            node = self._new(own, "any", self._names_in(step.args))
            self.foreign.add(node.text)
            return node
        signs = {q.name: q.sign for q in (*self.theory.quantities.values(), *self.quantities)}
        sign = Reader({**signs, "pi": "positive"}).shown(formula)
        known = sign if sign in ("positive", "nonnegative", "nonzero") else "any"
        node = self._new(own, known, formula.names())
        says = f"{node.text} = {written(formula)}"
        self.definitions.append((f"step.{node.text}", says, "definition"))
        return node

    def _names_in(self, args: Sequence[int]) -> set[str]:
        out: set[str] = set()
        for a in args:
            try:
                out |= self.node(a).names()
            except NoFormula:
                continue
        return out

    def _angle(self, own: str, y: int, x: int) -> Node:
        """``atan2(y, x)`` by what is true of it: its sine and cosine times the distance."""
        up, right = self.node(y), self.node(x)
        node = self._new(own, "any", up.names() | right.names())
        far = f"sqrt(({written(right)})^2 + ({written(up)})^2)"
        for function, side in (("sin", up), ("cos", right)):
            says = f"{far}*{function}({node.text}) = {written(side)}"
            self.definitions.append((f"step.{node.text}.{function}", says, "mathematics"))
        self.foreign.add(node.text)
        return node

    # --- called functions -----------------------------------------------------------------------

    def _call(self, i: int, own: str) -> Node:
        """What another entry of the theory says that the called function gives."""
        called = self.setting.reading.called.get(i)
        name = called.symbol if called is not None else self.steps[i].name
        why = f"nothing says what {name} returns"
        if called is not None:
            for other in self.setting.others(called.symbol):
                gives = other.gives.get(called.label)
                if gives is None:
                    continue
                asked = self._asked_for(other, called)
                if asked is None:
                    why = f"{name} is not asked for what code.{other.name} says"
                    continue
                self.relies += [other.name] if other.name not in self.relies else []
                self.asked += [text for text in asked if text not in self.asked]
                self.stands[i] = node = parse_expression(gives)
                return node
        node = self._new(own, "any", self._names_in(self.steps[i].args))
        self.unknown[node.text] = why
        return node

    def _asked_for(self, other: CodeLink, called: Called) -> list[str] | None:
        """What has to hold so that the call is the one that an entry is about, if it does."""
        out = []
        given = {name.partition("[")[0] for name, _ in called.arguments}
        if not all(name.partition("[")[0] in given for name in other.takes):
            return None
        for name, step in called.arguments:
            base = name.partition("[")[0]
            if base in other.given:
                if self.steps[step].op != "number" or self.steps[step].value != other.given[base]:
                    return None
                continue
            said = other.takes.get(name, name if name in self.theory.quantities else None)
            if said is None:
                return None
            try:
                text = f"{written(self._argument(step))} = {said}"
            except (NoFormula, Unlinked):
                return None
            if not self.holds(text):
                return None
            out.append(text)
        return out

    def holds(self, text: str) -> bool:
        """Whether an equation has a derivation from the theory."""
        try:
            theory = self.theory.extended(self.quantities, self.definitions)
            formula = theory.read(text)
        except (SchemaError, TooLarge):
            return False
        names = {*self.setting.names, *self.defined}
        return not formula.zero or bool(prove(theory, names, formula))

    # --- the comparisons on the way -------------------------------------------------------------

    def _conditions(self) -> None:
        """The comparisons with the names that are known by now."""
        self.assumed.clear()
        for k, condition in enumerate(self.way.conditions, start=1):
            self._condition(f"when.{k}", condition)

    def _condition(self, name: str, condition: Condition) -> None:
        test = condition.test
        try:
            sides = [self.node(i) for i in (test.left, test.right)]
        except NoFormula:
            self.foreign.add(condition.text)
            return
        if sides[0].names() | sides[1].names():
            relation = _RELATIONS[test.relation, test.holds]
            says = f"{written(sides[0])} {relation} {written(sides[1])}"
            self.assumed.append((name, says, "condition"))

    # --- the statement --------------------------------------------------------------------------

    def formula(self) -> str:
        """What the function returns, for algebra."""
        assert self.result is not None
        if self.unknown:
            raise NoFormula(self.doubt)
        parts = self.notation.weight([self.result.step, *self.notation.kept])
        if parts > _MOST_PARTS or len(self.definitions) > _MOST_STEPS:
            raise TooLarge("its formula is too long for algebra")
        return written(self.node(self.result.step, top=True))

    def said(self) -> str:
        """The same for a message, also where algebra has no formula."""
        assert self.result is not None
        try:
            return written(self.node(self.result.step, top=True))
        except NoFormula:
            return self.result.formula

    @property
    def doubt(self) -> str:
        """Why nothing can be derived, as far as that is known."""
        return next(iter(self.unknown.values()), "")

    def extended(self, results: Iterable[tuple[str, str, Sequence[str]]]) -> Theory:
        """The theory with what is known of the names of the function, and with some results."""
        return self.theory.extended(self.quantities, [*self.definitions, *self.assumed], results)

    def mentioned(self, gives: str) -> list[str]:
        """The quantities and rates that a statement is about, in the order of the theory."""
        names = {n for node in self.stands.values() for n in _met(node)}
        names |= set(_met(parse_expression(gives)))
        order = {n: k for k, n in enumerate(self.theory.quantities)}
        parted = {n: self.theory.reader.parted(n) for n in names}
        known = [n for n, (base, _, _) in parted.items() if base in order]
        return sorted(known, key=lambda n: (order[parted[n][0]], parted[n][1:]))

    # --- values at a point ----------------------------------------------------------------------

    def _open_steps(self) -> tuple[Step, ...]:
        """The steps, with an input in the place of each one that the theory has a name for."""
        return tuple(
            Step("input", name=f"#{k}") if k in self.stands else step
            for k, step in enumerate(self.steps)
        )

    def _inputs(self, program: Program, values: Values, at: Points) -> dict[str, Fraction]:
        nodes = {s.name: self.stands[int(s.name[1:])] for s in program.steps if s.op == "input"}
        read = self.theory.reader.value
        return {name: Fraction(at.ratio(read(node), values)) for name, node in nodes.items()}

    def _values(self, i: int, values: Values, at: Points) -> list[Fraction]:
        """The values of the steps that one step needs, that of the step itself the last."""
        program = Program(self._open_steps(), i).at(i)
        found = every_step(program, self._inputs(program, values, at), DIGITS)
        return [Fraction(value) for value in found]

    def value(self, values: Values, at: Points) -> Fraction:
        """What the function returns at a point."""
        assert self.result is not None
        return self._values(self.result.step, values, at)[-1]

    def taken(self, values: Values, at: Points) -> bool:
        """Whether the function goes this way at a point."""
        for test in (c.test for c in self.way.conditions):
            left, right = (self._values(i, values, at)[-1] for i in (test.left, test.right))
            if (left < right if test.relation == "<" else left == right) != test.holds:
                return False
        return True

    def recognize(self, points: Sequence[Values], at: Points) -> bool:
        """Call what the function works out on its way by the name that the theory has for it.

        ``hypot(x, y)`` has the value of ``r`` at every point. When ``r = sqrt(x^2 + y^2)`` also
        has a derivation, the rest of the formula is about ``r``, and what the theory knows of
        ``r`` can be used. Without a derivation the step stays what it is.
        """
        end = self.result.step if self.result is not None else -1
        ends = {end, *(i for c in self.way.conditions for i in (c.test.left, c.test.right))} - {-1}
        known = [n for n in points[0] if "(" not in n and n != "pi"] if points else []
        found = False
        for i in _reached(self._open_steps(), ends):
            if i in self.stands or not self.steps[i].args:
                continue
            name = next(self._equal(i, points[:_ASKED], known, at), None) if i != end else None
            said = self._same_call(i, at) if name is None else self._derived(name, i)
            if said is None:
                continue
            text, node = said
            own = self.notation.kept.get(i) or self.notation.fresh(name or self.steps[i].op)
            self.notation.kept[i] = own
            self.table[own] = self.stands[i] = node
            self.asked.append(text)
            found = True
        if found:
            self._conditions()
        return found

    def _equal(
        self, i: int, points: Sequence[Values], known: Sequence[str], at: Points
    ) -> Iterator[str]:
        """The quantities that have the value of a step at every point."""
        rows = []
        for values in points:
            try:
                rows.append((values, self._values(i, values, at)[-1]))
            except (ArithmeticError, ValueError, LookupError):
                continue
        if len(rows) >= _ASKED // 2:
            yield from (n for n in known if all(_close(v, values[n]) for values, v in rows))

    def _derived(self, name: str, i: int) -> tuple[str, Node] | None:
        """That a step is a quantity of the theory, if that has a derivation."""
        try:
            text = f"{name} = {written(self.node(i, top=True))}"
        except NoFormula:
            return None
        return (text, parse_expression(name)) if self.holds(text) else None

    def _same_call(self, i: int, at: Points) -> tuple[str, Node] | None:
        """That a step is a function that the theory speaks of, of something equal.

        ``log(1 - q*t/m0)`` is ``log(m/m0)`` where ``m = m0 - q*t``. Algebra knows a function by
        what is written in it, so it has to be told.
        """
        op = {"log1p": "log"}.get(self.steps[i].op, self.steps[i].op)
        calls = [own for own, (kind, _) in self.theory.reader.calls.items() if kind == op]
        if op not in ("log", "exp", "sin", "cos", "tan", "asin", "acos", "atan") or not calls:
            return None
        try:
            inner = self.node(self.steps[i].args[0])
        except NoFormula:
            return None
        text = written(inner) if self.steps[i].op == op else f"1 + ({written(inner)})"
        for own in sorted(calls):
            argument = self.theory.reader.calls[own][1]
            if own == f"{op}({self.theory.expression(text)})":
                return None  # it is written alike
            ways = [(f"{text} = {argument}", own)]
            if op == "log":
                ways.append((f"({text})*({argument}) = 1", f"-{own}"))
            for says, value in ways:
                if self._holds_at(says, at) and self.holds(says):
                    return says, parse_expression(value)
        return None

    def _holds_at(self, text: str, at: Points) -> bool:
        """Whether an equation holds at a few points: a cheap question before a search."""
        try:
            sides = [self.theory.expression(side) for side in text.split(" = ")]
        except (SchemaError, TooLarge):
            return False
        for values in at.found(3):
            try:
                one, two = (Fraction(at.ratio(side, values)) for side in sides)
            except (ArithmeticError, ValueError):
                continue
            if abs(one - two) > CLOSE * max(abs(one), abs(two)):
                return False
        return True


def _close(one: Fraction, two: Decimal) -> bool:
    return abs(one - Fraction(two)) <= CLOSE * abs(Fraction(two))


def _reached(steps: Sequence[Step], ends: Collection[int]) -> list[int]:
    """The steps that some steps need, in their order."""
    out, waiting = set(ends), list(ends)
    while waiting:
        more = set(steps[waiting.pop()].args) - out
        out |= more
        waiting += more
    return sorted(out)


def _said_of(link: CodeLink, *names: str) -> str | None:
    """What an entry says that an input is, by any of its names: ``self.mu`` or ``mu``."""
    for name in (*names, names[0].rpartition(".")[2]):
        if name in link.takes:
            return link.takes[name]
    return None


def _number(value: Fraction) -> Node:
    top, _, bottom = number_text(abs(value)).partition("/")
    node = Node("number", text=top)
    if bottom:
        node = Node("over", (node, Node("number", text=bottom)))
    return Node("negate", (node,)) if value < 0 else node


def _met(node: Node) -> Iterator[str]:
    """The names in an expression; that of a rate of change where it asks for one."""
    if node.kind == "rate" and node.parts[0].kind == "name":
        yield node.parts[0].text + "'" * node.power
    elif node.kind == "name":
        yield node.text
    else:
        for part in node.parts:
            yield from _met(part)
