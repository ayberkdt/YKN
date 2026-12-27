"""Numbers at one point for a theory about fields, one order of changes after the other (ADR-0054).

A quantity that depends on place and time changes in four ways at a point, in ten ways of the
second order and in twenty of the third, and every equation comes with its own changes. Solved in
letters, as :func:`ykn.theory.models.plan` does it, such equations soon have thousands of terms.
But how an equation changes is linear in the highest changes that it speaks of. So the numbers are
put in from below: first for the quantities themselves, then the first changes solve linear
equations with numbers in them, and then the higher ones do. As soon as all that is left is linear
it is solved together: two equations can say something of the second changes that only shows when
the third ones are compared.

What a definition defines is worked out at the end. What another equation says of it is said of
what defines it.

``div(E) = rho/eps`` speaks of the first changes of ``E`` and of ``rho`` itself. If numbers for
``rho'`` were chosen with the other first changes, those that come after them could not make up for
it: Maxwell's equations fix ``rho'`` by the second changes of the fields. So ``rho`` counts as one
order higher than it is written (:func:`_raised`), as long as the equations stay linear.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from random import Random
from typing import Final, Generic, TypeVar

from ykn.theory.circular import PI, Plain
from ykn.theory.formulas import Reader
from ykn.theory.models import (
    KNOWN,
    PLAIN_SIZES,
    TRIES,
    Model,
    Step,
    Value,
    breaks,
    conditions_of,
    drawn,
    names_about,
    plan,
    replaced,
    shortest,
    sign_at,
    solve,
    solved_for,
)
from ykn.theory.models import find as find_at_once
from ykn.theory.polynomials import ONE, Monomial, Number, Polynomial, TooLarge, name
from ykn.theory.proofs import OPPOSITE, Ground, Key, Premise
from ykn.theory.signs import STRICT, fits

__all__ = ["Jets", "Reckoning", "find", "jets"]

#: How many sets of values one search tries, and how often the values of one order are drawn when
#: an equation in them needs a root.
_ATTEMPTS: Final = 60
_REDRAWN: Final = 24
#: How likely a value that may be 0 is 0, attempt by attempt.
_CHANCES: Final = (0.0, 0.5, 0.8)
#: How many models are compared before the one that is shortest to write is given, and in how
#: many attempts after the first one.
_COMPARED: Final = 6
_MORE: Final = 6
#: An equation with more terms than this is not worked with.
_MOST_TERMS: Final = 4000
#: With more equations than this, solving them in letters is not even tried.
_FEW: Final = 30
#: The most orders that a quantity counts as higher than it is written.
_MOST_RAISED: Final = 3

V = TypeVar("V", int, Plain)
#: ``{"x": 2, "": 5}`` is ``2*x + 5``.
_Row = dict[str, V]


@dataclass(frozen=True, slots=True)
class Reckoning(Generic[V]):
    """How numbers are reckoned with: as they are, or modulo a prime."""

    of: Callable[[Number], V]
    kept: Callable[[V], V]
    inverse: Callable[[V], V]


_EXACT: Final[Reckoning[Plain]] = Reckoning(Fraction, lambda value: value, lambda value: 1 / value)


def _linear_from(first: int, equation: Polynomial, order: Callable[[str], int]) -> bool:
    """Whether no term has two factors of this order or a higher one."""
    return all(sum(p for n, p in m if order(n) >= first) <= 1 for m in equation.terms)


class Jets:
    """The equations of a theory about fields, in the order in which numbers are put into them."""

    def __init__(
        self,
        equations: Iterable[Polynomial],
        defined: Sequence[Step],
        order: Callable[[str], int],
        signs: Mapping[str, str],
    ) -> None:
        self.defined = tuple(defined)
        self.signs = signs
        own = [e for e in equations if e]
        names = {n for e in own for n in e.names()}
        names |= {n for step in defined for p in (step.factor, step.rest) for n in p.names()}
        names -= {step.name for step in defined}
        most = max(map(order, names), default=0)
        #: By order: the names, and the equations in which nothing is of a higher order.
        self.levels: list[tuple[list[str], list[Polynomial]]] = [([], []) for _ in range(most + 1)]
        for quantity in sorted(names):
            self.levels[order(quantity)][0].append(quantity)
        for equation in own:
            level = max(map(order, equation.names()), default=0)
            self.levels[level][1].append(equation)
        for first in range(1, most + 1):
            last = [e for _, equations in self.levels[first:] for e in equations]
            if all(_linear_from(first, equation, order) for equation in last):
                together = sorted({n for names, _ in self.levels[first:] for n in names})
                self.levels[first:] = [(together, last)]
                break

    def point(
        self,
        how: Reckoning[V],
        draw: Callable[[str], V],
        fill: Callable[[Sequence[Step], dict[str, V]], bool],
        start: Mapping[str, V],
        random: Random,
        attempt: int = 0,
    ) -> dict[str, V] | None:
        """Values for which the equations hold, or ``None`` when this attempt finds none.

        ``draw`` gives the value of a quantity that is free, ``fill`` works out what equations
        that are not linear give.
        """
        values: dict[str, V] = dict(start)
        for names, equations in self.levels:
            rows: list[_Row[V]] = []
            curved: list[dict[Monomial, V]] = []
            for equation in equations:
                left = _put(equation, values, how)
                if all(sum(p for _, p in m) <= 1 for m in left):
                    rows.append({m[0][0] if m else "": v for m, v in left.items()})
                else:
                    curved.append(left)
            solved: dict[str, _Row[V]] | None = self._reduced(rows, how, random)
            if solved is None:
                return None
            steps: list[Step] | None = []
            if curved:
                steps = self._curved(curved, solved, how, random, attempt)
            if steps is None:
                return None
            done = values.keys() | solved.keys() | {step.name for step in steps}
            free = [n for n in names if n not in done]
            for _ in range(_REDRAWN if steps else 1):
                values |= {n: draw(n) for n in free}
                if not steps or fill(steps, values):
                    break
            else:
                return None
            for quantity in reversed(solved):
                values[quantity] = _total(solved[quantity], values, how)
        for step in self.defined:
            factor = _put(step.factor, values, how).get((), how.of(0))
            if not factor:
                return None
            rest = _put(step.rest, values, how).get((), how.of(0))
            values[step.name] = how.kept(-rest * how.inverse(factor))
        return values

    def _reduced(
        self, rows: Sequence[_Row[V]], how: Reckoning[V], random: Random
    ) -> dict[str, _Row[V]] | None:
        """Each equation solved for one name; ``None`` if they disagree.

        A name is written by names that are free and by those that are solved for after it.
        """
        met: dict[str, int] = {}
        for row in rows:
            for quantity in row:
                met[quantity] = met.get(quantity, 0) + 1

        def cost(quantity: str) -> tuple[bool, int, float]:
            # what has a sign is better chosen than worked out
            return self.signs.get(quantity, "any") != "any", met.get(quantity, 0), random.random()

        solved: dict[str, _Row[V]] = {}
        for row in sorted(rows, key=len):
            left = _without(row, solved, how)
            free = [n for n in left if n]
            if not free:
                if left:
                    return None
                continue
            pivot = min(free, key=cost)
            scale = how.inverse(-left.pop(pivot))
            solved[pivot] = {n: how.kept(value * scale) for n, value in left.items()}
        return solved

    def _curved(
        self,
        equations: Iterable[Mapping[Monomial, V]],
        solved: Mapping[str, _Row[V]],
        how: Reckoning[V],
        random: Random,
        attempt: int,
    ) -> list[Step] | None:
        """Steps that solve what is not linear, once the linear equations are put into it."""
        linear = []
        for quantity, row in solved.items():
            rest = _polynomial({((n, 1),) if n else (): -value for n, value in row.items()})
            if rest is None:
                return None
            linear.append(Step(quantity, 1, ONE, rest))
        left = []
        for equation in equations:
            whole = _polynomial(equation)
            if whole is None:
                return None
            for step in linear:
                whole = replaced(whole, step)
            whole = _polynomial({m: how.kept(how.of(c)) for m, c in whole.terms.items()})
            if whole is None or whole.constant():
                return None
            left += [whole] if whole else []
        return plan(left, _Signs(self.signs), random, attempt, given=KNOWN)


class _Signs(dict[str, str]):
    """Signs by name, ``any`` for a name of which nothing is known."""

    def __missing__(self, key: str) -> str:
        return "any"


def _polynomial(terms: Mapping[Monomial, V]) -> Polynomial | None:
    """The polynomial with these terms; none where pi is in a coefficient."""
    plain = {m: c for m, c in terms.items() if isinstance(c, int | Fraction)}
    return Polynomial(plain) if len(plain) == len(terms) else None


def _total(row: Mapping[str, V], values: Mapping[str, V], how: Reckoning[V]) -> V:
    total = how.of(0)
    for quantity, factor in row.items():
        total = how.kept(total + (factor * values[quantity] if quantity else factor))
    return total


def _put(polynomial: Polynomial, values: Mapping[str, V], how: Reckoning[V]) -> dict[Monomial, V]:
    """The polynomial with the values that are known put into it."""
    out: dict[Monomial, V] = {}
    for monomial, coefficient in polynomial.terms.items():
        number, left = how.of(coefficient), []
        for quantity, power in monomial:
            known = values.get(quantity)
            if known is None:
                left.append((quantity, power))
            else:
                number = how.kept(number * known**power)
        key = tuple(left)
        out[key] = how.kept(out[key] + number) if key in out else number
    return {key: number for key, number in out.items() if number}


def _without(row: Mapping[str, V], solved: Mapping[str, _Row[V]], how: Reckoning[V]) -> _Row[V]:
    """A row without the names that are solved for, which are written one after the other."""
    out = dict(row)
    for quantity, own in solved.items():
        value = out.pop(quantity, None)
        if value is None:
            continue
        for other, factor in own.items():
            number = how.kept(value * factor)
            known = out.get(other)
            if known is not None:
                number = how.kept(known + number)
            if number:
                out[other] = number
            else:
                out.pop(other, None)
    return out


# --- the equations of a ground ---------------------------------------------------------------


def jets(
    ground: Ground, premises: Sequence[Premise], more: Iterable[Polynomial] = ()
) -> Jets | None:
    """The premises in this order; ``None`` for a theory without fields, or one that grows."""
    reader = ground.theory.reader
    if not reader.fields or ground.small:
        return None
    steps: list[Step] = []
    others = list(more)
    plain = []  # where the equations stand that are not the change of another one
    for premise in premises:
        if premise.key == OPPOSITE or not premise.zero:
            continue
        quantity = _defined(ground, premise)
        step = solved_for(premise.zero, quantity) if quantity else None
        if step is None or step.power != 1:
            plain += [] if Key.of(premise.key) != Key(Key.of(premise.key).entry) else [len(others)]
            others.append(premise.zero)
        else:
            steps.append(step)
    in_turn = _in_turn(steps)
    for step in reversed(in_turn):
        for i, equation in enumerate(others):
            if step.name in equation.names():
                try:
                    others[i] = replaced(equation, step)
                except TooLarge:
                    return None
                if len(others[i].terms) > _MOST_TERMS:
                    return None
    names = {n for p in premises for n in p.zero.names()}
    signs = {n: ground.sign(name(n))[0] for n in sorted(names)}
    order = _Order(reader, _raised(reader, (others[i] for i in plain)))
    return Jets(others, in_turn, order, signs)


class _Order:
    """The order of a name: how often something changes, and by how much its quantity is raised."""

    def __init__(self, reader: Reader, raised: Mapping[str, int]) -> None:
        self.reader = reader
        self.raised = raised
        self._known: dict[str, int] = {}

    def __call__(self, quantity: str) -> int:
        if quantity not in self._known:
            self._known[quantity] = max(
                (
                    order + self.raised.get(base, 0)
                    for base, order in _inside(self.reader, quantity)
                ),
                default=0,
            )
        return self._known[quantity]


def _inside(reader: Reader, quantity: str) -> list[tuple[str, int]]:
    """The quantity whose change a name stands for, and its order; for a function all of them."""
    if quantity in reader.calls:
        _, argument = reader.calls[quantity]
        names = argument.top.names() | argument.bottom().names()
        return [own for n in sorted(names) for own in _inside(reader, n)]
    base, along, times = reader.parted(quantity)
    return [(base, len(along) + times)]


def _raised(reader: Reader, equations: Iterable[Polynomial]) -> dict[str, int]:
    """By how much quantities count as higher than they are written."""
    #: By equation and term: what is multiplied there, and how often.
    every = [
        [[(_inside(reader, n), power) for n, power in m] for m in equation.terms]
        for equation in equations
    ]
    raised: dict[str, int] = {}

    def highest(terms: list[list[tuple[list[tuple[str, int]], int]]], by: dict[str, int]) -> int:
        inside = (own for term in terms for names, _ in term for own in names)
        return max((order + by.get(base, 0) for base, order in inside), default=0)

    def linear(terms: list[list[tuple[list[tuple[str, int]], int]]], by: dict[str, int]) -> bool:
        most = highest(terms, by)
        return all(
            sum(p for names, p in term if any(o + by.get(b, 0) == most for b, o in names)) <= 1
            for term in terms
        )

    for _ in range(_MOST_RAISED):
        before = dict(raised)
        for terms in every:
            orders: dict[str, int] = {}
            for base, order in (own for term in terms for names, _ in term for own in names):
                orders[base] = max(orders.get(base, 0), order)
            for base in sorted(orders.keys() & reader.varying):
                lack = highest(terms, raised) - orders[base] - raised.get(base, 0)
                more = raised | {base: raised.get(base, 0) + lack}
                if not lack or more[base] > _MOST_RAISED:
                    continue
                if all(linear(e, more) for e in every if linear(e, raised)):
                    raised = more
        if raised == before:
            break
    return raised


def _defined(ground: Ground, premise: Premise) -> str:
    """The quantity that a premise defines, or nothing."""
    own = ground.theory.assumptions.get(premise.origin or "")
    if own is None or own.basis != "definition":
        return ""
    key = Key.of(premise.key)
    left = ground.formulas[key.entry].left
    return ground.theory.reader.changed(left.text, key.along, key.times)


def _in_turn(steps: Sequence[Step]) -> list[Step]:
    """Definitions in an order in which each one uses only what stands before it."""
    waiting = {step.name: step for step in steps}
    out: list[Step] = []
    while waiting:
        ready = [
            step
            for step in waiting.values()
            if not (step.rest.names() | step.factor.names()) & waiting.keys()
        ]
        if not ready:  # a circle, which no theory that was read has
            raise ValueError(f"definitions in a circle: {', '.join(sorted(waiting))}")
        for step in ready:
            del waiting[step.name]
        out += ready
    return out


def find(
    ground: Ground, premises: Sequence[Premise], tries: int = TRIES, zero: Collection[str] = ()
) -> Model | None:
    """Values for which the premises and conditions hold and the goal, if there is one, fails.

    The same question as :func:`ykn.theory.models.find` answers, which is asked for everything
    that has no fields in it.
    """
    goal = ground.goal
    more = [name(n) for n in sorted(zero)]
    if goal is not None and goal.relation == "!=":  # it fails where the two sides are equal
        more.append(goal.zero)
    own = jets(ground, premises, more)
    if own is None:
        return find_at_once(ground, premises, tries, zero)
    equations = [p.zero for p in premises if p.key != OPPOSITE and p.zero] + more
    order = sorted(names_about(ground, equations))
    checks = conditions_of(ground, order)
    signs = {n: ground.sign(name(n))[0] for n in order}
    random = Random(20540)
    start: dict[str, Plain] = {n: PI for n in KNOWN if n in order}
    found: list[Model] = []

    def fill(steps: Sequence[Step], values: dict[str, Plain]) -> bool:
        every: dict[str, Value] = dict(values)
        if not solve(steps, every, _Signs(signs), random, roots=False):
            return False
        for step in steps:
            value = every[step.name]
            assert isinstance(value, Plain)
            values[step.name] = value
        return True

    left = _ATTEMPTS * tries // TRIES
    for attempt in range(left):
        if not left:
            break
        left -= 1
        chance = _CHANCES[attempt % len(_CHANCES)]

        def draw(quantity: str, chance: float = chance) -> Plain:
            sign = signs.get(quantity, "any")
            if sign not in STRICT and random.random() < chance:
                return Fraction(0)
            return drawn(sign, random, none=False, sizes=PLAIN_SIZES)

        try:
            values = own.point(_EXACT, draw, fill, start, random, attempt // len(_CHANCES))
        except TooLarge:
            continue
        if values is None:
            continue
        every: dict[str, Value] = {n: values[n] if n in values else draw(n) for n in order}
        if all(fits(sign_at(c.polynomial, every), c.sign) for c in checks) and (
            goal is None or breaks(ground, every)
        ):
            model = Model(every)
            if not model.problems(ground, premises):
                left = left if found else min(left, _MORE)
                found.append(model)
                if len(found) == _COMPARED:
                    break
    if not found and len(equations) <= _FEW:
        return find_at_once(ground, premises, tries, zero)
    return shortest(found, ground)
