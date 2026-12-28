"""What the names of a formula from a docstring stand for in code, and its values (ADR-0055).

``\\rho_l`` is ``rhol`` in the code, ``\\Delta P`` is ``dP`` and ``x_i`` is one number of ``x``.
A name is found by the strictest rule under which there is any: as it stands, without what
separates its parts, without its capitals. What the docstring itself says that a name is goes
before what the code works out under that name, because that is what is to be checked, and after an
argument, because nothing can be said against that.
"""

from __future__ import annotations

import ast
import decimal
import random
import re
from collections import Counter
from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from functools import cached_property
from typing import Any, Final

from ykn._core.patience import go_on
from ykn.reading.books import ASKED, INDICES, Formula
from ykn.reading.compare import algebraic
from ykn.reading.formula import own_name, short_name
from ykn.reading.function import Reading, Way
from ykn.reading.names import VECTOR, Names, Thing
from ykn.reading.points import constant, draw, ranges
from ykn.reading.vectors import names_of
from ykn.rounding.program import Step, Test, in_floats, more_steps, value_of
from ykn.theory.notation import Node

__all__ = [
    "CONTEXT",
    "DIGITS",
    "UNSEEN",
    "Case",
    "Impossible",
    "Meaning",
    "Open",
    "Point",
    "Scope",
    "Unfit",
    "Value",
    "asked_for",
    "goes",
    "numbers",
    "points",
    "unseen_steps",
]

DIGITS: Final = 40
CONTEXT: Final = decimal.Context(prec=DIGITS, Emin=-999999, Emax=999999)
#: How many inputs a formula is worked out at, and how many are drawn for that at most.
_POINTS: Final = 12
#: How many examples of a docstring are among them at most.
_EXAMPLES: Final = 3
_DRAWS: Final = 600
_LENGTHS: Final = frozenset({"n", "N", "m", "M"})
#: Code with more steps than this is not asked for the parts of its sums.
_MOST_WEIGHED: Final = 3000
#: A whole power below this is one of whole numbers, also of a negative base.
_MOST_RAISED: Final = 1_000_000
#: A sum in a formula with more terms than this is not worked out.
_MOST_TERMS: Final = 300
#: Of more inputs than this only those are drawn that somebody asks for.
_MANY: Final = 40
#: Two numbers with a smaller difference are the same thing that a function is asked for.
_ALIKE: Final = Decimal("1e-12")
#: Two floats that differ by this part of the larger one are surely two numbers.
_SURE: Final = 1e-6
#: A part of a sum with less than this share says nothing about itself.
UNSEEN: Final = Decimal("1e-6")

#: Behind the name of an angle: what it is inside of a sine, a cosine or a tangent. ``alpha/180``
#: beside ``sin(alpha)`` means degrees there and radians here.
TURNING: Final = "°"
_OF_AN_ANGLE: Final = frozenset({"sin", "cos", "tan"})

#: A value of a formula: a number, or several in a row.
Value = Decimal | list["Value"]
#: For which inputs a formula is meant: comparisons, all of which hold.
Case = tuple[tuple[Node, str, Node], ...]


class Open(LookupError):
    """A name of the formula that is no name of the code."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class Unfit(ValueError):
    """Something in the formula that has no value: vectors of different lengths, a matrix."""


class Impossible(Unfit):
    """No number could make the left side what the right side is: ``1/sqrt(f) = -2``."""


class Scope:
    """What the names of a formula can stand for on one way through a function."""

    def __init__(
        self,
        reading: Reading,
        way: Way,
        symbols: Mapping[str, str] | None = None,
        renamed: Collection[str] = (),
    ) -> None:
        self.reading, self.way = reading, way
        #: The symbols that the code itself has for its inputs, and not only the docstring.
        self.renamed = renamed
        self._needed: dict[tuple[tuple[int, ...], frozenset[int]], list[int]] = {}
        self.notation, steps = algebraic(way, ())
        #: The names inside of the function that ``ykn read --is`` takes.
        self.asked: Mapping[str, int] = steps
        own = names_of(reading, way)
        inputs = {step.name: i for i, step in enumerate(reading.steps) if step.op == "input"}
        things: dict[str, Thing] = {}
        sources: dict[str, str] = {}  # k in the source is k_2 here if a constant has the name k
        for source, short in own.short.items():
            things[short] = inputs.get(source, source)
            sources[short] = short_name(source)
        for name, shape in reading.shapes.items():
            if shape:
                things[name.rpartition(".")[2]] = _several(name, shape, inputs)
        #: The names of what is worked out on the way; an input goes before it.
        steps = {**self._named_once(steps), **reading.made, **steps}
        self.inside = {name: step for name, step in steps.items() if name not in things}
        for name, text in (*reading.defaults, *reading.given):
            value = _number_in(text)
            if value is not None:
                things.setdefault(name, value)
        taken = {re.split(r"[.\[]", source)[0] for _, source in reading.inputs}
        taken |= {*reading.shapes, *(name for name, _ in (*reading.defaults, *reading.given))}
        self.arguments = {name for name, _ in reading.arguments}
        for name, _ in reading.arguments:
            if name not in taken and name not in ("self", "cls"):
                things.setdefault(name, name)
        self.inputs = Names(things, sources, symbols)
        called = {name: short_name(self.notation.names.get(i, name)) for name, i in steps.items()}
        #: What the function calls the numbers that it computes with.
        self.numbers = {name: x for name, x in way.numbers if name not in {**things, **steps}}
        self.steps = Names({**self.inside, **self.numbers}, called)
        #: What is returned: the name and the step of each number.
        self.results = [(result.name, result.step) for result in way.results]

    @cached_property
    def asks(self) -> dict[str, list[tuple[int, tuple[int, ...]]]]:
        return asked_for(self.reading)

    @cached_property
    def calls(self) -> Names:
        """The functions that the code calls and nobody looks into."""
        return Names(dict.fromkeys(self.asks, 0))

    def _named_once(self, known: Mapping[str, int]) -> dict[str, int]:
        """Names in the source that the formula does without, because it needs them only once."""
        needed = {*self.needed([result.step for result in self.way.results])}
        named = {i: name for i, name in self.notation.names.items() if i in needed}
        times = Counter(named.values())
        once = {name: i for i, name in named.items() if times[name] == 1 and name.isidentifier()}
        taken = {*known.values()}
        return {name: i for name, i in once.items() if name not in known and i not in taken}

    def find(self, name: str) -> list[Thing]:
        """What a name can stand for: an input, or else what the code works out under it."""
        found: list[Thing] = [self.inputs.things[own] for own in self.inputs.find(name)]
        return found or [self.steps.things[own] for own in self.steps.find(name)]

    def thing(self, name: str) -> Thing:
        """What a name of the code stands for."""
        things = self.inputs.things
        return things[name] if name in things else self.steps.things[name]

    def needed(self, ends: Iterable[int], given: Collection[int] = ()) -> list[int]:
        """The steps without which these are not known, and these themselves.

        What only the steps that are ``given`` need is left out.
        """
        key = tuple(ends), frozenset(given)
        if key not in self._needed:
            self._needed[key] = self._reached(*key)
        return self._needed[key]

    def _reached(self, ends: Sequence[int], given: Collection[int]) -> list[int]:
        steps, out = self.reading.steps, list(dict.fromkeys(ends))
        seen = set(out)
        for i in out:  # it grows while it is gone through
            if i in given:
                continue
            new = [a for a in dict.fromkeys(steps[i].args) if a not in seen]
            seen.update(new)
            out.extend(new)
        return out

    def moves(self, step: int) -> bool:
        """Whether a step is another number for another input."""
        steps = self.reading.steps
        return any(steps[i].op in ("input", "call") for i in self.needed([step]))

    def reduced(self, name: str) -> str:
        """The critical quantity by which the result is divided in ``P_r``; empty if it is none."""
        base = name.removesuffix("_r")
        found = self.inputs.find(f"{base}_c") if base != name and not self.find(base) else []
        return found[0] if len(found) == 1 and not self.find(name) else ""

    @cached_property
    def left_out(self) -> Names:
        """The arguments that are None in this call."""
        return Names({name: 0 for name, text in self.reading.defaults if text == "None"})

    def is_result(self, name: str) -> bool:
        """Whether a name is what the code calls the number that it returns."""
        if self.inputs.find(name):
            return False
        steps = {step for _, step in self.results}
        inside = {self.steps.things[own] for own in self.steps.find(name)}
        return bool(inside & steps) or bool(Names(dict(self.results)).find(name))

    @cached_property
    def length(self) -> int | None:
        """How many numbers the arrays have, if all of them have as many."""
        sizes = {shape[0] for shape in self.reading.shapes.values() if shape}
        return sizes.pop() if len(sizes) == 1 else None


def asked_for(reading: Reading) -> dict[str, list[tuple[int, tuple[int, ...]]]]:
    """For each function that is not looked into its steps, each with what it is asked for."""
    out: dict[str, list[tuple[int, tuple[int, ...]]]] = {}
    for step, called in reading.called.items():
        if called.arguments and not called.label:
            given = tuple(i for _, i in called.arguments)
            out.setdefault(own_name(reading.steps[step].name), []).append((step, given))
    return out


def _several(name: str, shape: Sequence[int], inputs: Mapping[str, int]) -> Thing:
    if not shape:
        return inputs.get(name, name)
    return tuple(_several(f"{name}[{k}]", shape[1:], inputs) for k in range(shape[0]))


def _number_in(text: str) -> Fraction | None:
    """The number that a default or a given value is, if it is one."""
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return Fraction(str(value))


# --- one input ------------------------------------------------------------------------------------


class Point:
    """One input of the function and what the steps of its code are there."""

    def __init__(self, scope: Scope, given: Mapping[str, Fraction], extra: random.Random) -> None:
        self.scope = scope
        self.given = given.copied() if isinstance(given, _Drawn) else dict(given)
        self._extra = extra
        self.digits = DIGITS
        #: Whether the docstring calls the function with this input.
        self.example = False
        #: The steps that were worked out until now.
        self.known: dict[int, Decimal] = {}
        self._sharper: dict[int, Point] = {}

    def sharper(self, digits: int) -> Point:
        """The same input, with every step worked out in more digits."""
        if digits not in self._sharper:
            self._sharper[digits] = self._again(digits)
        return self._sharper[digits]

    def _again(self, digits: int) -> Point:
        out = Point(self.scope, {}, self._extra)
        out.given, out.digits = self.given, digits  # what one of them draws the other one has
        return out

    def on(self, scope: Scope) -> Point:
        """The same input on another way through the function."""
        return Point(scope, self.given, self._extra)

    def altered(self, ends: Iterable[int]) -> Point:
        """The same input for code that works out other numbers at these places."""
        out = self._again(self.digits)
        out.known = dict(self.known)
        for i in ends:
            if self.scope.reading.steps[i].op != "input":
                out.known[i] = self.known.get(i, Decimal(1)) * Decimal("1.37") or Decimal(1)
        return out

    @staticmethod
    def exact(value: Fraction) -> Decimal:
        return Decimal(value.numerator) / Decimal(value.denominator)

    def of(self, thing: Thing) -> Value:
        """The value of what a name stands for."""
        if isinstance(thing, tuple):
            return [self.of(part) for part in thing]
        if isinstance(thing, Fraction):
            return self.exact(thing)
        if isinstance(thing, str):  # the code never looks at it, so any number will do
            if thing not in self.given:
                self.given[thing] = draw(self._extra, None, positive=0.9)
            return self.of(self.given[thing])
        if thing not in self.known:
            more_steps(self.scope.reading.steps, [thing], self.given, self.digits, self.known)
        return self.known[thing]


def goes(way: Way, point: Point) -> bool:
    """Whether an input goes a way through the function, by all comparisons of numbers on it."""
    for test in (condition.test for condition in way.conditions):
        gap = number(point.of(test.left)) - number(point.of(test.right))
        if ((gap < 0) if test.relation == "<" else not gap) != test.holds:
            return False
    return True


class _Drawn(dict[str, Fraction]):
    """An input for a function with very many: each number is drawn when somebody asks for it.

    It depends on its name and on the seed only, so it does not matter who asks first.
    """

    def __init__(self, seed: str, names: Collection[str], made: _Maker) -> None:
        super().__init__()
        self.seed, self.names, self.made = seed, names, made

    def __missing__(self, name: str) -> Fraction:
        if name not in self.names:
            raise KeyError(name)
        self[name] = self.made(random.Random(f"{self.seed}/{name}"), name)
        return self[name]

    def copied(self) -> _Drawn:
        out = _Drawn(self.seed, self.names, self.made)
        out.update(self)
        return out


#: What draws the number for a name.
_Maker = Callable[[random.Random, str], Fraction]


def points(
    scope: Scope,
    case: Case,
    fits: Callable[[Point], bool],
    fixed: Mapping[str, Fraction],
    seed: str,
    *,
    kind: str = "usual",
    examples: Sequence[Mapping[str, Fraction]] = (),
    settle: Callable[[Point], Mapping[str, Fraction]] | None = None,
) -> Iterator[Point]:
    """Random inputs that go this way through the function and that ``fits`` accepts.

    The ``examples`` of the docstring come first, as far as they go this way.
    ``case`` says between which numbers it is worth looking, ``fixed`` has inputs with a value.
    Of ``further`` ones there are more, small numbers and large ones, for what a few did not show;
    ``positive`` ones have no negative number, unless the way through the function wants one.
    Nobody draws an ``h`` that is just half of ``D``: what an input has to be equal to is worked
    out, on this way and for the case, which ``settle`` does.
    """
    further = kind == "further"
    way, steps = scope.way, scope.reading.steps
    pick, extra = random.Random(seed), random.Random(f"{seed}/")
    known = [(_named(a, scope), relation, _named(b, scope)) for a, relation, b in case]
    between = ranges(scope.notation, known, way)
    most = _most_asked_for(scope, case)
    if further:
        most = max(most, 4)
    names = [step.name for step in steps if step.op == "input"]
    # what a function returns that is not looked into: any number, the same on both sides
    names += [f"{step.name}#{i}" for i, step in enumerate(steps) if step.op == "call"]
    tests = [condition.test for condition in way.conditions]
    found = 0
    shown = [own for own in examples if {*own} <= {*names, *scope.arguments}][:_EXAMPLES]
    quick, equal = _Quickly(steps, tests), _equalities(scope)

    def drawn(pick: random.Random, name: str) -> Fraction:
        positive = 1.0 if kind == "positive" and "#" not in name else 0.9
        return draw(pick, between.get(name), positive=positive, most=most, small=further)

    several, given = frozenset(names), dict[str, Fraction]()
    for k in range(_DRAWS):
        go_on()
        if len(names) > _MANY:
            given = _Drawn(f"{seed}/{k}", several, drawn)
        else:
            given = {name: drawn(pick, name) for name in names}
        own = shown[k] if k < len(shown) and not further else {}
        given |= {**fixed, **own}
        try:
            for name, step in equal if not own else ():
                given[name] = Fraction(number(Point(scope, given, extra).of(step)))
            if settle is not None and not own:
                given |= settle(Point(scope, given, extra))
        except (ArithmeticError, ValueError, LookupError):
            continue
        if not own and quick.leaves(given):
            continue
        point = Point(scope, given, extra)
        point.example = bool(own)
        try:
            if goes(way, point) and fits(point):
                for _, step in scope.results:  # where the code gives nothing, nothing is said
                    point.of(step)
                yield point
                found += 1
        except (ArithmeticError, ValueError, LookupError):
            continue
        if found >= (3 * _POINTS if further else _POINTS):
            return


def _equalities(scope: Scope) -> list[tuple[str, int]]:
    """The inputs that are equal to something else on this way, each with the step of that."""
    steps, out = scope.reading.steps, []
    for test in (condition.test for condition in scope.way.conditions):
        if test.relation != "=" or not test.holds:
            continue
        for one, other in ((test.left, test.right), (test.right, test.left)):
            if steps[one].op == "input" and scope.moves(other) and one not in scope.needed([other]):
                out.append((steps[one].name, other))
                break
    return out


class _Quickly:
    """Whether an input leaves a way through the function, by floats.

    Most of the inputs that are drawn for a way with many conditions do not go it, and in forty
    digits it takes long to find that out. What floats cannot tell for sure is left to those.
    """

    def __init__(self, steps: Sequence[Step], tests: Sequence[Test]) -> None:
        self.steps, self.tests = steps, tests
        self.orders: list[list[int]] = []
        seen: set[int] = set()
        for test in tests:
            waiting, needed = [test.left, test.right], set[int]()
            while waiting:
                i = waiting.pop()
                if i not in seen and i not in needed:
                    needed.add(i)
                    waiting += steps[i].args
            seen |= needed
            self.orders.append(sorted(needed))

    def leaves(self, given: Mapping[str, Fraction]) -> bool:
        found: dict[int, float] = {}
        for test, order in zip(self.tests, self.orders, strict=True):
            try:
                in_floats(self.steps, order, given, found)
                left, right = found[test.left], found[test.right]
                sure = abs(left - right) > _SURE * max(abs(left), abs(right))
            except (ArithmeticError, ValueError, LookupError, TypeError):
                return False  # it is worked out again, and there it is an error or none
            if not sure:
                return False
            if (left < right if test.relation == "<" else left == right) != test.holds:
                return True
        return False


def _most_asked_for(scope: Scope, case: Case) -> int:
    """How many digits an input can have, for all of the code and of a case to matter.

    ``1 - v^2/c^2`` is 1 for every ``v`` of two digits, whatever stands behind the minus.
    """
    steps = scope.reading.steps
    tests = [condition.test for condition in scope.way.conditions]
    ends = [i for test in tests for i in (test.left, test.right)]
    ends += [step for _, step in scope.results]
    asked = [steps[i].value for i in scope.needed(ends)]
    asked += [_limit(side) for left, _, right in case for side in (left, right)]
    sizes = [max(abs(value), 1 / abs(value)) for value in asked if value]
    return min(max((len(str(int(size))) for size in sizes), default=1) + 1, 16)


def _limit(node: Node) -> Fraction | None:
    """The number that a case compares with, also as ``10^9``."""
    if node.kind == "call" and node.text == "^":
        base, power = map(constant, node.parts)
        if base and power is not None and power.denominator == 1 and abs(power) < 40:
            return Fraction(base ** int(power))
        return None
    if node.kind == "times":
        one, two = map(_limit, node.parts)
        return None if one is None or two is None else one * two
    return constant(node)


def _named(node: Node, scope: Scope) -> Node:
    """A name of a case as the code has it, where that is one number."""
    if node.kind != "name":
        return node
    found = scope.inputs.find(node.text)
    return Node("name", text=found[0]) if len(found) == 1 else node


# --- the value of a formula -----------------------------------------------------------------------


@dataclass(slots=True)
class Meaning:
    """One way to understand the equations of a docstring, and their values at one input."""

    scope: Scope
    #: Every equation in all ways to read it.
    equations: Sequence[tuple[Formula, ...]]
    #: The equations that say what a name is, by what stands on their left.
    defined: Mapping[str, Sequence[int]]
    #: How many names nobody knows in each of those that explain the same name.
    unclear: Mapping[int, int]
    #: For each equation the ones that belong to the same formula as it does.
    together: Sequence[range]
    #: The names that have an arrow somewhere.
    arrows: frozenset[str]
    point: Point
    #: Which reading of an equation is taken, and which of several things with one name.
    pick: Mapping[str, int] = field(default_factory=dict)
    #: Names that stand for something else than the code calls by them, and times which number.
    bound: Mapping[str, tuple[Thing, Fraction]] = field(default_factory=dict)
    #: What there was to choose, with the number of possibilities.
    options: dict[str, int] = field(default_factory=dict)
    index: dict[str, int] = field(default_factory=dict)
    #: How many terms of sums were worked out.
    terms: int = 0
    #: Whether numbers of several lists are taken together one by one, as inside of a sum.
    beside: bool = False
    #: Whether it is the argument of a sine that is worked out, or of a function like it.
    turning: bool = False
    #: The equations that are being worked out, so that none is asked for itself.
    under: list[int] = field(default_factory=list)
    #: Values that names have here and nowhere else: the result, for the name on the left.
    result: dict[str, Value] = field(default_factory=dict)
    #: Whether what is returned has a part in the equation.
    asked: bool = False
    #: The steps of the code that the equation is held against.
    against: list[int] = field(default_factory=list)
    #: What was understood by custom, and not because the code or the docstring says so.
    said: set[str] = field(default_factory=set)
    #: Whether a name was understood by what the docstring says about an argument.
    described: bool = False
    #: A name that the code does not have, and that was taken for what is returned.
    supposed: str = ""
    #: What the code works out itself and the formula speaks of, by the step.
    rests: set[int] = field(default_factory=set)
    #: Of these the ones that the formula names as a function and what it is applied to.
    answered: set[int] = field(default_factory=set)
    #: Whether the equation is about something inside of the function. Then its names mean what the
    #: code calls so, and not what other equations say about them.
    within: bool = False
    #: The parts of sums, each with the largest share that it had until now.
    weighed: dict[int, tuple[Decimal, Node]] = field(default_factory=dict)
    #: What names turned out to be that other equations explain, and by which of them.
    explained: dict[Hashable, Value] = field(default_factory=dict)
    explains: dict[str, set[Formula]] = field(default_factory=dict)

    def choose(self, key: str, count: int) -> int:
        if count > 1:
            self.options[key] = max(count, self.options.get(key, 0))
        return min(self.pick.get(key, 0), count - 1)

    def formula(self, k: int) -> Formula:
        """The reading of an equation that is taken here."""
        own = self.equations[k]
        return own[self.choose(f"reading {k}", len(own))]

    # --- names ----------------------------------------------------------------------------------

    def name(self, name: str) -> Value:
        value = self._named(name)
        if isinstance(value, list) and f"{name}{VECTOR}" in self.arrows:
            return number(self._times("dot", value, value)).sqrt()  # r beside an r with an arrow
        return value

    def knows(self, name: str) -> bool:
        """Whether a name stands for something."""
        try:
            self.name(name)
        except Open:
            return False
        except (ArithmeticError, ValueError):
            return True
        return True

    def _named(self, name: str) -> Value:
        if name in self.result:
            return self.result[name]
        inside = f"{name}{TURNING}"
        if (key := inside if self.turning and inside in self.bound else name) in self.bound:
            thing, times = self.bound[key]
            value = self._of(thing)
            return value if times == 1 else _each(lambda x: x * self.point.exact(times), value)
        if name in self.index:
            return Decimal(self.index[name])
        own = self.scope.inputs.find(name)
        if own and self.scope.inputs.symbols.get(name) == own[0] != name:
            self.said.add(f"{name} is {own[0]}")
            self.described |= name not in self.scope.renamed
        found = [self.scope.inputs.things[one] for one in own]
        said = [k for k in self.defined.get(name, ()) if k not in self.under]
        if not said and f"{name}{VECTOR}" in self.defined:
            return self._named(f"{name}{VECTOR}")
        if not found and said and not (self.within and self.scope.steps.find(name)):
            here = tuple(self.under), tuple(self.index.items()), tuple(self.result)
            place = name, here, self.turning, self.beside
            if place not in self.explained:
                self.explained[place] = self._as_said(name, said)
            return self.explained[place]
        found = found or self.scope.find(name)
        if found:
            return self._of(found[self.choose(f"name {name}", len(found))])
        part = self._part(name)
        if part is not None:
            return part
        if name == "pi":
            return value_of(Step("constant", name="pi"), [], decimal.getcontext().prec)
        if name.endswith("_r") and (reduced := self._reduced(name.removesuffix("_r"))) is not None:
            return reduced
        if name in _LENGTHS and self.scope.length is not None:
            return Decimal(self.scope.length)
        raise Open(name)

    def _of(self, thing: Thing) -> Value:
        """The value of a quantity of the code, which is what is returned or something else."""
        waiting = [thing]
        while waiting:
            one = waiting.pop()
            if isinstance(one, tuple):
                waiting += one
            elif isinstance(one, int):
                self.rests.add(one)
        self.asked |= any(thing == step for _, step in self.scope.results)
        return self.point.of(thing)

    def _reduced(self, name: str) -> Value | None:
        """``T_r`` as ``T/T_c``: a reduced quantity, wherever there is a critical one."""
        inputs = self.scope.inputs
        own, critical = inputs.find(name), inputs.find(f"{name}_c")
        if len(own) != 1 or len(critical) != 1:
            return None
        self.said.add(f"{name}_r is {own[0]}/{critical[0]}")
        a, b = (self.point.of(inputs.things[found[0]]) for found in (own, critical))
        return self._both("divide", a, b)

    def _as_said(self, name: str, said: Sequence[int]) -> Value:
        """What the docstring says that a name is, for the case that there is at this input."""
        plain, strange = [], None
        for k in self._nearest(said):
            self.under.append(k)
            try:
                case = self.formula(k).case
                if not case:
                    plain.append(k)
                elif self.holds(case):
                    return self._by(name, k)
            except Open as error:  # it is for inputs that are not given here
                strange = strange or error
            finally:
                self.under.pop()
        own = self.scope.steps.find(name)
        if len(plain) != 1 and len(own) == 1:  # the code says which of them it is on this way
            return self._of(self.scope.steps.things[own[0]])
        if not plain:
            raise strange or Unfit(f"no case of {name} is there at this input")
        k = plain[self.choose(f"name {name}", len(plain))]
        self.under.append(k)
        try:
            return self._by(name, k)
        finally:
            self.under.pop()

    def _by(self, name: str, k: int) -> Value:
        """The value of a name by the equation that explains it."""
        formula = self.formula(k)
        self.explains.setdefault(name, set()).add(formula)
        return self.value(formula.right)

    def _nearest(self, said: Sequence[int]) -> Sequence[int]:
        """Which of several equations for one name are meant where it is used, the likely one first.

        Those that belong to the same formula, if there are such and they are as clear as the rest.
        """
        if len(said) < 2 or not self.under:
            return said
        here, least = self.under[-1], min(self.unclear.get(k, 0) for k in said)
        beside = self.together[self.under[0]]
        own = [k for k in said if k in beside and self.unclear.get(k, 0) == least]
        return sorted(own or said, key=lambda k: (self.unclear.get(k, 0), k < here, abs(k - here)))

    def holds(self, case: Case) -> bool:
        for left, relation, right in case:
            gap = number(self.value(left)) - number(self.value(right))
            if not {
                "<": gap < 0,
                "<=": gap <= 0,
                ">": gap > 0,
                ">=": gap >= 0,
                "=": not gap,
                "!=": bool(gap),
            }[relation]:
                return False
        return True

    def _part(self, name: str) -> Value | None:
        """``x_i`` and ``x_2`` as a number of ``x``, and ``Tc_i`` as one of ``Tcs``."""
        base, _, label = name.rpartition("_")
        if base and label in INDICES and label not in self.index:
            return self._each_by_itself(base, label)
        if not base or not (label in self.index or label.isdigit()):
            return None
        array = self._array(base)
        if array is None:
            if label in self.index:  # a_i with a_0, a_1, ... among the arguments
                found = self.scope.find(f"{base}_{self.index[label]}")
                return self.point.of(found[0]) if len(found) == 1 else None
            return None
        if label in self.index:
            return _at(array, self.index[label] - self._first(label))
        return _at(array, int(label) - self.choose("counted from", 2))

    def _each_by_itself(self, base: str, label: str) -> Value | None:
        """``x_i`` as ``x`` in ``y_i = a*x_i``, for code that works with one number at a time."""
        left = self.formula(self.under[0]).left if self.under else None
        found = self.scope.find(base)
        if left is None or left.kind != "name" or not left.text.endswith(f"_{label}"):
            return None
        if len(found) != 1 or isinstance(found[0], tuple) or f"{base}_2" in self.scope.inside:
            return None  # endog = array_like(endog) has made another value of it
        self.said.add(f"{base}_{label} is {base}")
        self.described = True
        return self._of(found[0])

    def _array(self, base: str) -> list[Value] | None:
        for name in (base, f"{base}s"):
            for thing in self.scope.find(name):
                if isinstance(thing, tuple):
                    value = self.point.of(thing)
                    assert isinstance(value, list)
                    return value
        return None

    def _first(self, label: str) -> int:
        return self.index.get(f"{label} from", 1)

    # --- operations -----------------------------------------------------------------------------

    def value(self, node: Node) -> Value:
        parts = node.parts
        match node.kind:
            case "number":
                return Decimal(node.text)
            case "name":
                return self.name(node.text)
            case "sum" | "product":
                return self._over(node)
            case "item":
                return self._item(node)
            case "negate":
                return _each(lambda x: -x, self.value(parts[0]))
            case "over":
                return self._both("divide", self.value(parts[0]), self.value(parts[1]))
            case "add" | "subtract":
                return self._sum(node)
            case "times":
                return self._times(node.text, self.value(parts[0]), self.value(parts[1]))
            case "power":
                base = self.value(parts[0])
                if isinstance(base, list) and not self.beside and node.power == 2:
                    return self._times("dot", base, base)
                return _each(lambda x: x**node.power, base)
        return self._call(node)

    def _both(self, op: str, a: Value, b: Value) -> Value:
        """An operation between two numbers, or number by number."""
        if isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                raise Unfit("lists of different lengths are combined")
            return [self._both(op, x, y) for x, y in zip(a, b, strict=True)]
        if isinstance(a, list):
            return [self._both(op, x, b) for x in a]
        if isinstance(b, list):
            return [self._both(op, a, y) for y in b]
        return value_of(Step(op), [a, b], decimal.getcontext().prec)

    def _sum(self, node: Node) -> Value:
        """``a + b - c``, with what each of the three counts in the whole of it."""
        terms = list(_terms(node))
        values = [self.value(part) for _, part in terms]
        self._weigh("sum", [part for _, part in terms], values)
        out = values[0] if terms[0][0] else _each(lambda x: -x, values[0])
        for (plus, _), value in zip(terms[1:], values[1:], strict=True):
            out = self._both("add" if plus else "subtract", out, value)
        return out

    def _weigh(self, kind: str, parts: Sequence[Node], values: Sequence[Value]) -> None:
        if any(isinstance(value, list) for value in values):
            return
        for part, share in zip(parts, _shares(kind, numbers(values)), strict=True):
            before = self.weighed.get(id(part))
            if before is None or share > before[0]:
                self.weighed[id(part)] = share, part

    def _times(self, word: str, a: Value, b: Value) -> Value:
        if not isinstance(a, list) or not isinstance(b, list) or self.beside:
            return self._both("multiply", a, b)
        if word == "cross" and len(a) == len(b) == 3:
            (a1, a2, a3), (b1, b2, b3) = map(numbers, (a, b))
            return [a2 * b3 - a3 * b2, a3 * b1 - a1 * b3, a1 * b2 - a2 * b1]
        if word == "dot" and len(a) == len(b):
            return sum((x * y for x, y in zip(numbers(a), numbers(b), strict=True)), Decimal(0))
        raise Unfit("a product of two lists")

    def _call(self, node: Node) -> Value:
        if node.text.endswith(ASKED):
            return self._asked_for(node.text.removesuffix(ASKED), node.parts)
        name, before = node.text, self.turning
        self.turning |= name in _OF_AN_ANGLE
        try:
            args = [self.value(part) for part in node.parts]
        finally:
            self.turning = before
        if name == "^":
            base, power = args
            whole = isinstance(power, Decimal) and abs(power) < _MOST_RAISED
            if whole and power == number(power).to_integral_value():
                return _each(lambda x: x ** int(number(power)), base)
            return self._both("raise", base, power)
        if name in ("max", "min"):
            self._weigh(name, node.parts, args)
            flat = [x for arg in args for x in (numbers(arg) if isinstance(arg, list) else [arg])]
            return max(flat) if name == "max" else min(flat)
        if name in ("abs", "norm") and isinstance(args[0], list) and not self.beside:
            return number(self._times("dot", args[0], args[0])).sqrt()
        if name in ("atan2", "hypot") and len(args) == 2:
            return self._both(name, args[0], args[1])
        if len(args) != 1:
            raise Unfit(f"{name} of {len(args)} things")
        if name == "norm":
            return _each(abs, args[0])
        return _each(lambda x: _function(name, x), args[0])

    def _asked_for(self, name: str, parts: Sequence[Node]) -> Value:
        """What a function gives that nobody looks into, where the code asks it for the same."""
        args = [number(self.value(part)) for part in parts]
        for own in self.scope.calls.find(name):
            for step, given in self.scope.asks[own]:
                here = [number(self.point.of(i)) for i in given]
                if len(here) == len(args) and all(map(_alike, here, args)):
                    self.answered.add(step)
                    if own != name:
                        self.said.add(f"{name} is {own}")
                    return self._of(step)
        raise Unfit(f"the code does not ask {name} for this")

    # --- lists ----------------------------------------------------------------------------------

    def _item(self, node: Node) -> Value:
        """``x_{i+1}`` and ``x[i]``: counted as the sum around it counts, or as Python does."""
        base, *places = node.parts
        array = self._array(base.text)
        if array is None:
            raise Open(base.text)
        value: Value = array
        for place in places:
            k = number(self.value(place))
            first = [self._first(name) for name in sorted(place.names() & self.index.keys())]
            if k != k.to_integral_value() or not isinstance(value, list):
                raise Unfit("a place in a list that is no whole number")
            value = _at(value, int(k) - (first[0] if first else 0))
        return value

    def _over(self, node: Node) -> Value:
        """A sum or a product over an index, or over all numbers of the lists in it."""
        body, low, high = node.parts
        index = node.text or self._index_in(body)
        if not index:
            before, self.beside = self.beside, True
            try:
                value = self.value(body)
            finally:
                self.beside = before
            if not isinstance(value, list):
                raise Unfit("a sum of one number")
            return _gathered(node.kind, numbers(value))
        nothing = low.kind == "name" and not low.text
        first = 1 if nothing else int(number(self.value(low)))
        start = 0 if first == 0 else 1
        before_index = dict(self.index)
        self.index |= {index: first, f"{index} from": start}
        out = []
        try:
            for k in range(first, self._last(body, index, high, start) + 1):
                go_on()
                self.terms += 1
                self.index[index] = k
                out.append(number(self.value(body)))
        finally:
            self.index = before_index
        return _gathered(node.kind, out)

    def _last(self, body: Node, index: str, high: Node, start: int) -> int:
        """The last value of an index: as it is said, or as many as the lists have."""
        sizes = {len(array) for array in self._indexed(body, index)}
        size = sizes.pop() if len(sizes) == 1 else None
        if high.kind == "name" and (not high.text or not self.scope.find(high.text)):
            if size is None:
                raise Open(high.text or index)
            return size - 1 + start
        if size is not None and self.scope.length is None:
            self.index.setdefault("n", size)
        value = number(self.value(high))
        if value != value.to_integral_value() or abs(value) > _MOST_TERMS:
            raise Unfit("a sum up to something that is no whole number, or a very large one")
        return int(value)

    def _indexed(self, node: Node, index: str) -> Iterator[list[Value]]:
        """The lists of which a formula takes the number with this index."""
        base, label = "", index
        if node.kind == "item" and any(index in place.names() for place in node.parts[1:]):
            base = node.parts[0].text
        elif node.kind == "name":
            base, _, label = node.text.rpartition("_")
        array = self._array(base) if base and label == index else None
        if array is not None:
            yield array
        for part in node.parts:
            yield from self._indexed(part, index)

    def _index_in(self, body: Node) -> str:
        """The index of ``sum v_t^2 / F_t``, which nobody named: the letter below the lists."""
        labels = set()
        for name in body.names():
            base, _, label = name.rpartition("_")
            if base and label in INDICES and not self.scope.find(name) and self._array(base):
                labels.add(label)
        return labels.pop() if len(labels) == 1 else ""


def _shares(kind: str, values: Sequence[Decimal]) -> list[Decimal]:
    """How much each number counts in a sum, or whether it is the largest or the smallest."""
    if kind in ("max", "maximum", "min", "minimum"):
        taken = max(values) if kind.startswith("max") else min(values)
        return [Decimal(value == taken) for value in values]
    largest = max(map(abs, values))
    return [abs(value) / largest if largest else Decimal(0) for value in values]


def _terms(node: Node, plus: bool = True) -> Iterator[tuple[bool, Node]]:
    """The parts of a sum with their signs, also of the sums in it."""
    match node.kind:
        case "add" | "subtract":
            one, two = node.parts
            yield from _terms(one, plus)
            yield from _terms(two, plus == (node.kind == "add"))
        case "negate" if node.parts[0].kind in ("add", "subtract", "negate"):
            yield from _terms(node.parts[0], not plus)
        case _:
            yield plus, node


#: Steps that are a sum, and those that take one of several numbers.
_SUMS: Final = frozenset({"add", "subtract", "gap", "total", "fsum"})
_TAKES: Final = frozenset({"maximum", "minimum"})


def unseen_steps(
    scope: Scope,
    ends: Iterable[int],
    given: Collection[int],
    used: Sequence[Point],
    less: Decimal = UNSEEN,
) -> list[int]:
    """The parts of sums in the code that counted for nothing at any of the inputs.

    What the formula names itself is ``given``: both sides have it from the same place. Nothing is
    a share below :data:`UNSEEN`, or below ``less`` where only so many digits are compared.
    """
    steps = scope.reading.steps
    ends = list(ends)
    needed = [i for i in scope.needed(ends, given) if i not in given]
    if len(needed) > _MOST_WEIGHED:
        return []
    inner = {a for i in needed if steps[i].op in _SUMS for a in steps[i].args}
    outer = {a for i in needed if steps[i].op not in _SUMS for a in steps[i].args} | {*ends}
    most: dict[int, Decimal] = {}
    for i in needed:
        op = steps[i].op
        if op not in _SUMS | _TAKES or (op in _SUMS and i in inner and i not in outer):
            continue  # it is a part of a longer sum
        parts = steps[i].args if op in _TAKES else _parts_of(steps, i, given)
        for point in used:
            values = [point.known.get(a) for a in parts]
            if None in values:
                continue
            shares = _shares(op, [value for value in values if value is not None])
            for a, share in zip(parts, shares, strict=True):
                most[a] = max(share, most.get(a, share))
    less = max(less, UNSEEN)
    return [i for i, share in most.items() if share < less and not _nothing(steps[i])]


def _parts_of(steps: Sequence[Step], i: int, given: Collection[int]) -> tuple[int, ...]:
    """What a sum is made of, with the sums in it taken apart, and each part once."""
    out, seen = [i], {i}
    for a in out:  # it grows while it is gone through
        if a == i or (steps[a].op in _SUMS and a not in given):
            new = [b for b in dict.fromkeys(steps[a].args) if b not in seen]
            seen.update(new)
            out.extend(new)
    return tuple(a for a in out if a != i and (steps[a].op not in _SUMS or a in given))


def _nothing(step: Step) -> bool:
    return step.op == "number" and not step.value


def _alike(one: Decimal, two: Decimal) -> bool:
    return abs(one - two) <= _ALIKE * max(abs(one), abs(two))


def number(value: Value) -> Decimal:
    if isinstance(value, list):
        raise Unfit("several numbers stand where one is needed")
    return value


def numbers(values: Sequence[Value]) -> list[Decimal]:
    return [number(value) for value in values]


def _at(array: list[Value], place: int) -> Value:
    if not 0 <= place < len(array):
        raise Unfit("a number of a list that is not there")
    return array[place]


def _each(run: Any, value: Value) -> Value:
    if isinstance(value, list):
        return [_each(run, part) for part in value]
    out: Decimal = run(value)
    return out


def _gathered(kind: str, values: Sequence[Decimal]) -> Decimal:
    out = Decimal(0) if kind == "sum" else Decimal(1)
    for value in values:
        out = out + value if kind == "sum" else out * value
    return out


def _function(name: str, x: Decimal) -> Decimal:
    """A function that books have and the C library does not, by those that it has."""

    def of(function: str, value: Decimal) -> Decimal:
        return value_of(Step(function), [value], decimal.getcontext().prec)

    match name:
        case "Phi":
            return of("erfc", -x / Decimal(2).sqrt()) / 2
        case "phi":
            return (
                of("exp", -x * x / 2)
                / (2 * value_of(Step("constant", name="pi"), [], decimal.getcontext().prec)).sqrt()
            )
        case "cot":
            return of("cos", x) / of("sin", x)
        case "sec":
            return 1 / of("cos", x)
        case "csc":
            return 1 / of("sin", x)
        case "coth":
            return 1 / of("tanh", x)
        case "sign":
            return Decimal((x > 0) - (x < 0))
        case "abs":
            return abs(x)
    return of(name, x)
