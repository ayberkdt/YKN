"""Numbers that satisfy some assumptions: examples and counterexamples (ADR-0045).

A result that does not follow from some assumptions is best shown not to: here are numbers for
which every one of them holds and the result does not. Such numbers are easy to check, and
:meth:`Model.problems` checks them by exact evaluation. The search for them is a search: when it
finds nothing, nothing is said.

A theory about change speaks of functions of time. A model of it is a state at one instant: the
values of the quantities and of their rates of change. It satisfies the assumptions and as many
of their rates of change as the search used.

Where powers of small quantities are dropped, the values are expansions, such as ``a = 1 + e``
(:mod:`ykn.theory.expansions`). The assumptions then hold up to what is dropped, and the result
fails by something that is not.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from random import Random
from typing import Final

from ykn.theory.circular import PI, OfPi, Plain, of_polynomial, root_of, sign_of
from ykn.theory.expansions import Expansion, Kept
from ykn.theory.polynomials import (
    ZERO,
    Number,
    Polynomial,
    TooLarge,
    constant,
    digits,
    lengthy,
    name,
    whole_root,
)
from ykn.theory.proofs import OPPOSITE, Ground, Premise, target
from ykn.theory.signs import STRICT, Condition, fits

__all__ = [
    "KNOWN",
    "PLAIN_SIZES",
    "TRIES",
    "Model",
    "Root",
    "Step",
    "Value",
    "breaks",
    "conditions_of",
    "drawn",
    "find",
    "names_about",
    "plain_value",
    "plan",
    "replaced",
    "shortest",
    "sign_at",
    "solve",
    "solved_for",
]

#: How many sets of values one search tries.
TRIES: Final = 600
_PLANS: Final = 12
#: How often values are drawn for each set that is tried: many have a root that is no fraction.
_DRAWS: Final = 20
#: How many models are compared before the one that is shortest to write is given.
_COMPARED: Final = 12
#: Where powers are dropped, from how many orders of solving.
_ORDERS: Final = 2
#: An order that leads to longer equations than this is given up.
_MOST_TERMS: Final = 200
#: The precision, in bits, up to which the sign of an expression with roots is looked for.
_BITS: Final = 512

#: The names whose value nobody may choose.
KNOWN: Final = frozenset({"pi"})
#: The values that are tried, the plain ones first.
_SIZES: Final = tuple(
    Fraction(n) for n in (1, 2, 3, 4, 5, 1, 2, 3, 6, 8, 9, 10, 12, 16, 25)
) + tuple(Fraction(a, b) for a, b in ((1, 2), (1, 3), (3, 2), (1, 4), (2, 3), (3, 4), (5, 2)))

#: The values that are tried first: what is worked out from them is short to read as well.
PLAIN_SIZES: Final = (
    Fraction(1),
    Fraction(1),
    Fraction(2),
    Fraction(3),
    Fraction(4),
    Fraction(1, 2),
)


@dataclass(frozen=True, slots=True)
class Root:
    """The positive real number whose power ``power`` is ``of``, or its negative."""

    of: Plain
    power: int
    negative: bool = False

    def __str__(self) -> str:
        of = digits(self.of) if isinstance(self.of, Fraction) else str(self.of)
        inner = f"sqrt({of})" if self.power == 2 else f"({of})^(1/{self.power})"
        return f"-{inner}" if self.negative else inner

    def between(self, bits: int) -> tuple[Fraction, Fraction]:
        """Two fractions, about ``2^-bits`` apart, with the number between them."""
        ends = (self.of, self.of) if isinstance(self.of, Fraction) else self.of.between(4 * bits)
        low, high = self._below(ends[0], bits), self._below(ends[1], bits) + Fraction(1, 1 << bits)
        return (-high, -low) if self.negative else (low, high)

    def _below(self, of: Fraction, bits: int) -> Fraction:
        """The largest number with so many bits whose power is at most ``of``."""
        scale = 1 << bits
        low, high = 0, scale * (ceil(of) + 1)
        while high - low > 1:  # low^k <= of * scale^k < high^k
            middle = (low + high) // 2
            if Fraction(middle, scale) ** self.power <= of:
                low = middle
            else:
                high = middle
        return Fraction(low, scale)


#: Where powers of small quantities are dropped, a value is a polynomial in these quantities.
Value = Plain | Root | Expansion


@dataclass(frozen=True, slots=True)
class Model:
    """Values by name. They are fractions, or roots of fractions where nothing else will do.

    pi is pi. Values that are worked out with it are reckoned exactly as well.
    """

    values: Mapping[str, Value]
    #: The reckoning with expansions, when the values are expansions.
    kept: Kept | None = None

    def problems(self, ground: Ground, premises: Sequence[Premise]) -> list[str]:
        """What the values break; nothing for a model of the premises that breaks the goal."""
        if self.kept is not None:
            return _problems_to_order(ground, premises, _expansions(self.values))
        out = [
            p.key for p in premises if p.key != OPPOSITE and sign_at(p.zero, self.values) != "zero"
        ]
        for condition in conditions_of(ground, self.values):
            if not fits(sign_at(condition.polynomial, self.values), condition.sign):
                out.append(condition.says)
        if ground.goal is not None and not breaks(ground, self.values):
            out.append("the goal holds")
        if self.values.get("pi", PI) != PI:
            out.append("pi")
        return out


def sign_at(polynomial: Polynomial, values: Mapping[str, Value]) -> str:
    """``positive``, ``negative`` or ``zero``; ``any`` when the precision did not decide it.

    Powers of a root are taken out first, so an equation that holds gives 0 exactly.
    """
    if (ratio := _ratio(polynomial, values)) is not None:
        return "zero" if not ratio[0] else "positive" if ratio[0] > 0 else "negative"
    parts: dict[tuple[tuple[str, int], ...], Plain] = {}
    for monomial, coefficient in polynomial.terms.items():
        number: Plain = Fraction(coefficient)
        left = []
        for quantity, power in monomial:
            value = values[quantity]
            if not isinstance(value, Root):
                number *= _plain_number(value) ** power
                continue
            whole, rest = divmod(power, value.power)
            number *= value.of**whole * (-1 if value.negative and whole * value.power % 2 else 1)
            if rest:
                left.append((quantity, rest))
        key = tuple(left)
        parts[key] = parts.get(key, Fraction(0)) + number
    parts = {key: number for key, number in parts.items() if number}
    if not parts:
        return "zero"
    if set(parts) == {()}:
        return sign_of(parts[()])
    bits = 32
    with suppress(ArithmeticError):
        while bits <= _BITS:
            low, high = _enclosed(parts, values, bits)
            if low > 0:
                return "positive"
            if high < 0:
                return "negative"
            bits *= 2
    return "any"


def _plain_number(value: Value) -> Plain:
    assert isinstance(value, Fraction | OfPi)
    return value


def _enclosed(
    parts: Mapping[tuple[tuple[str, int], ...], Plain], values: Mapping[str, Value], bits: int
) -> tuple[Fraction, Fraction]:
    """Two fractions with the sum between them."""
    low = high = Fraction(0)
    for key, number in parts.items():
        ends = (number, number) if isinstance(number, Fraction) else number.between(bits)
        for quantity, power in key:
            value = values[quantity]
            assert isinstance(value, Root)
            for _ in range(power):
                products = [a * b for a in ends for b in value.between(bits)]
                ends = (min(products), max(products))
        low, high = low + ends[0], high + ends[1]
    return low, high


def conditions_of(ground: Ground, names: Iterable[str]) -> list[Condition]:
    """The conditions of the ground, and the declared signs of the names."""
    own = [Condition(Polynomial({((n, 1),): 1}), ground.declared(n), "declared", n) for n in names]
    return [c for c in own if c.sign != "any"] + ground.asked


def breaks(ground: Ground, values: Mapping[str, Value]) -> bool:
    """Whether the goal fails for these values."""
    goal = ground.goal
    assert goal is not None
    seen = sign_at(goal.zero if goal.relation in ("=", "!=") else target(goal), values)
    return (
        seen
        in {
            "=": ("positive", "negative"),
            "!=": ("zero",),
            ">": ("negative", "zero"),
            ">=": ("negative",),
            "<": ("positive", "zero"),
            "<=": ("positive",),
        }[goal.relation]
    )


# --- the search ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Step:
    """``factor * name^power + rest = 0`` gives the value of ``name``."""

    name: str
    power: int
    factor: Polynomial
    rest: Polynomial


#: What an equation gives for a name, ``None`` when it gives nothing.
Known = dict[tuple[Polynomial, str], Step | None]


def find(
    ground: Ground, premises: Sequence[Premise], tries: int = TRIES, zero: Collection[str] = ()
) -> Model | None:
    """Values for which the premises and conditions hold and the goal, if there is one, fails.

    With ``zero`` only values are looked for in which these quantities are 0. The same question
    gets the same answer: the values are drawn from a fixed sequence.
    """
    if ground.small:
        return _find_to_order(ground, premises, tries)
    random = Random(20450)
    equations = [p.zero for p in premises if p.key != OPPOSITE and p.zero]
    goal = ground.goal
    if goal is not None and goal.relation == "!=":  # it fails where the two sides are equal
        equations.append(goal.zero)
    equations += [name(n) for n in sorted(zero)]
    order = sorted(names_about(ground, equations))
    signs = {n: ground.sign(name(n))[0] for n in order}
    checks = conditions_of(ground, order)
    circle: dict[str, Value] = {n: PI for n in KNOWN if n in order}
    apart = {c.polynomial.primitive()[1] for c in ground.conditions if c.sign in STRICT}
    found: list[Model] = []
    known: Known = {}
    for attempt in range(2 * _PLANS):
        roots = attempt >= _PLANS  # fractions first, then roots of them as well
        turn = attempt % _PLANS
        try:
            steps = plan(
                equations,
                signs,
                random,
                turn,
                roots=roots,
                given=KNOWN,
                apart=apart,
                known=known,
            )
        except TooLarge:
            steps = None
        if steps is None:
            continue
        solved = {s.name for s in steps}
        given = [n for n in order if n not in solved and n not in KNOWN]
        sizes = PLAIN_SIZES if attempt < _PLANS // 2 else _SIZES
        left = every = tries // _PLANS
        for draws in range(_DRAWS * every):
            if left == every and draws == 4 * every:
                break  # none of them had values
            # in every other attempt some quantities are 0: that makes roots of sums come out
            none = attempt % 2 == 1
            values: dict[str, Value] = {n: drawn(signs[n], random, none, sizes) for n in given}
            values |= circle
            if not solve(steps, values, signs, random, roots=roots):
                continue
            left -= 1
            if left < 0:
                break
            if all(fits(sign_at(c.polynomial, values), c.sign) for c in checks) and (
                goal is None or breaks(ground, values)
            ):
                model = Model({n: values[n] for n in order})
                if not model.problems(ground, premises):
                    found.append(model)
                    if len(found) == _COMPARED:
                        break
        if found:
            return shortest(found, ground)
    return None


def names_about(ground: Ground, equations: Sequence[Polynomial]) -> set[str]:
    """The names that need a value: those of the equations, of the goal and of every condition."""
    names = {n for e in equations for n in e.names()}
    names |= {n for c in ground.asked for n in c.polynomial.names()}
    if ground.goal is not None:
        names |= ground.goal.zero.names() | target(ground.goal).names()
    return names | {n for f in ground.facts(names) for n in f.zero.names()}


def shortest(models: Iterable[Model], ground: Ground) -> Model | None:
    """The model that is the easiest to read, above all in what the goal is about.

    One with a number that is too long to be written is no example for anybody.
    """
    shown = ground.goal.zero.names() if ground.goal is not None else frozenset()

    def length(model: Model) -> int:
        return sum(
            (len(str(v)) + 6 * isinstance(v, Root)) * (4 if n in shown else 1)
            for n, v in model.values.items()
        )

    return min(filter(_readable, models), key=length, default=None)


def _readable(model: Model) -> bool:
    for value in model.values.values():
        inner = value.of if isinstance(value, Root) else value
        parts: Iterable[Number] = (inner,) if isinstance(inner, Fraction) else ()
        if isinstance(inner, Polynomial):
            parts = inner.terms.values()
        elif isinstance(inner, OfPi):
            parts = (*inner.top, *inner.below)
        if any(map(lengthy, parts)):
            return False
    return True


def drawn(sign: str, random: Random, none: bool, sizes: Sequence[Fraction] = _SIZES) -> Fraction:
    if none and sign not in STRICT and random.random() < 0.5:
        return Fraction(0)
    size = random.choice(sizes)
    if sign in ("negative", "nonpositive"):
        return -size
    if sign in ("any", "nonzero"):
        return size if random.random() < 0.6 else -size
    return size


def plan(
    equations: Sequence[Polynomial],
    signs: Mapping[str, str],
    random: Random,
    attempt: int = 0,
    *,
    roots: bool = False,
    given: Collection[str] = (),
    apart: Collection[Polynomial] | None = None,
    known: Known | None = None,
    inside: Mapping[str, Collection[str]] | None = None,
) -> list[Step] | None:
    """An order in which the equations give the values of some names from those of the others.

    The first attempt takes the simplest step every time. Some orders give no values, so later
    attempts take another step now and then. With ``roots`` a quantity whose square is given can
    be replaced where only its square is met. The values of ``given`` are never worked out.

    ``(a - b)*x = (a - b)*c`` gives ``x = c`` by dividing, and that leaves out ``a = b``. When it
    is said what is not 0 (``apart``), later attempts look at such a case now and then.

    What an equation gives for a name is kept in ``known``: every attempt asks for it again.
    ``inside`` says which names have to have a value before a given one does: those in its
    argument, for a function that is worked out. No step then waits for itself.
    """
    known = {} if known is None else known
    behind = {own: frozenset(names) for own, names in (inside or {}).items()}
    left = [_plain(e, signs) for e in equations]
    steps: list[Step] = []
    while left:
        choices = []
        where: dict[str, list[int]] = {}
        for i, equation in enumerate(left):
            for quantity in sorted(equation.names()):  # the order of a set changes from run to run
                if quantity not in given:
                    where.setdefault(quantity, []).append(i)
        for quantity, places in where.items():
            for i in places:
                if (asked := (left[i], quantity)) not in known:
                    known[asked] = solved_for(*asked)
                step = known[asked]
                if step is None:
                    continue
                if step.power > 1 and any(
                    not roots or dict(m).get(quantity, 0) % step.power
                    for j in places
                    if j != i
                    for m in left[j].terms
                ):
                    continue
                if not step.rest and signs[quantity] in STRICT:
                    continue
                if behind and _waits(quantity, step, behind):
                    continue
                cost = (
                    step.power,
                    _doubt(step.factor, signs, apart or ()),
                    -quantity.count("'") if behind else 0,  # the last rates first: nothing waits
                    len(places) > 1,
                    not step.rest,
                    signs[quantity] != "any",
                    len(places) * len(left[i].terms),
                    random.random(),
                )
                choices.append((cost, i, step))
        if not choices:
            return None
        choices.sort(key=lambda c: c[0])
        other = random.random() < min(attempt, 5) / 10
        cost, i, step = choices[random.randrange(len(choices)) if other else 0]
        others = [e for j, e in enumerate(left) if j != i]
        if apart is not None and attempt and cost[1] and random.random() < 0.3:
            others += [step.factor, step.rest]
        else:
            steps.append(step)
            if inside is not None:
                behind[step.name] = step.factor.names() | step.rest.names()
            others = [replaced(e, step) for e in others]
        left = [_plain(e, signs) for e in others if e]
        if any(e.constant() is not None or len(e.terms) > _MOST_TERMS for e in left):
            return None
    return steps


def _waits(quantity: str, step: Step, behind: Mapping[str, Collection[str]]) -> bool:
    """Whether what a step works a quantity out from needs the value of that quantity."""
    waiting, met = [*step.factor.names(), *step.rest.names()], set[str]()
    while waiting:
        own = waiting.pop()
        if own == quantity:
            return True
        if own not in met:
            met.add(own)
            waiting += behind.get(own, ())
    return False


def _doubt(factor: Polynomial, signs: Mapping[str, str], apart: Collection[Polynomial]) -> int:
    """0 for what is known not to be 0, 1 for another product and 2 for another sum."""
    if factor.primitive()[1] in apart:
        return 0
    if len(factor.terms) > 1:
        return 2
    return int(any(signs[n] not in STRICT for n in factor.names()))


def solved_for(equation: Polynomial, quantity: str) -> Step | None:
    """The equation as ``factor * quantity^power + rest``, if it is of that form."""
    power = equation.degree(quantity)
    inside = {m: c for m, c in equation.terms.items() if any(n == quantity for n, _ in m)}
    if any(dict(m)[quantity] != power for m in inside):
        return None
    rest = Polynomial({m: c for m, c in equation.terms.items() if m not in inside})
    return Step(quantity, power, Polynomial(inside).over(((quantity, power),)), rest)


def replaced(equation: Polynomial, step: Step) -> Polynomial:
    """The equation with ``-rest/factor`` for the power of the name that a step gives."""
    degree = equation.degree(step.name) // step.power
    if not degree:
        return equation
    out = ZERO
    for monomial, coefficient in equation.terms.items():
        times = dict(monomial).get(step.name, 0) // step.power
        rest = Polynomial({tuple((n, p) for n, p in monomial if n != step.name): coefficient})
        out = out + rest * (-step.rest) ** times * step.factor ** (degree - times)
    return out


def _plain(equation: Polynomial, signs: Mapping[str, str]) -> Polynomial:
    """Without a number and without the names in front of it that are not 0."""
    _, equation = equation.primitive()
    shared = tuple((n, p) for n, p in equation.common() if signs.get(n) in STRICT)
    return equation.over(shared) if shared else equation


def solve(
    steps: Sequence[Step],
    values: dict[str, Value],
    signs: Mapping[str, str],
    random: Random,
    *,
    roots: bool,
) -> bool:
    """Work out the other values, last step first; ``False`` when that is not possible.

    With ``roots`` a value may be a root that is no fraction, if no later step needs it.
    """
    for step in reversed(steps):
        factor, rest = plain_value(step.factor, values), plain_value(step.rest, values)
        if factor is None or rest is None or (rest and not factor):
            return False
        if not factor:  # 0*x = 0 holds for every x: the case that dividing would leave out
            values[step.name] = drawn(signs[step.name], random, none=False)
            continue
        value = _root(-rest / factor, step.power, signs[step.name] if roots else None)
        if value is None:
            return False
        values[step.name] = value
    return True


def plain_value(polynomial: Polynomial, values: Mapping[str, Value]) -> Plain | None:
    """The value of a polynomial, if it is a number that needs no root."""
    if (ratio := _ratio(polynomial, values)) is not None:
        return Fraction(*ratio)
    total: Plain = Fraction(0)
    for monomial, coefficient in polynomial.terms.items():
        term: Plain = Fraction(coefficient)
        for quantity, power in monomial:
            value = values[quantity]
            if isinstance(value, Root):
                whole, rest = divmod(power, value.power)
                if rest:
                    return None
                term = term * value.of**whole * (-1 if value.negative and power % 2 else 1)
            else:
                term = term * _plain_number(value) ** power
        total = total + term
    return total


def _ratio(polynomial: Polynomial, values: Mapping[str, Value]) -> tuple[int, int] | None:
    """The value as a numerator and a positive denominator, which may share factors.

    The search asks for more values than for anything else, and most of them are thrown away:
    in whole numbers they take a quarter of the time that sums of fractions do. ``None`` when a
    root is left, or when a value has pi in it.
    """
    above, below = 0, 1
    for monomial, coefficient in polynomial.terms.items():
        up, down = coefficient.numerator, coefficient.denominator
        for quantity, power in monomial:
            value = values[quantity]
            if isinstance(value, Root):
                whole, rest = divmod(power, value.power)
                if rest:
                    return None
                if value.negative and power % 2:
                    up = -up
                value, power = value.of, whole
            if not isinstance(value, Fraction):
                return None
            up *= value.numerator**power
            down *= value.denominator**power
        above, below = above * down + up * below, below * down
    return above, below


def _root(number: Plain, power: int, sign: str | None) -> Plain | Root | None:
    """The real number whose power is ``number``: a plain one, or with a ``sign`` a root."""
    if power == 1:
        return number
    if (own := sign_of(number)) == "any":
        return None
    if own == "negative":
        if power % 2 == 0:
            return None
        inner = _root(-number, power, sign)
        if isinstance(inner, Root):
            return Root(inner.of, inner.power, negative=True)
        return None if inner is None else -inner
    down = sign in ("negative", "nonpositive") and power % 2 == 0
    found: Plain | None = None
    if isinstance(number, OfPi):
        found = root_of(number, power)
    else:
        above, below = whole_root(number.numerator, power), whole_root(number.denominator, power)
        if above is not None and below is not None:
            found = Fraction(above, below)
    if found is not None:
        return -found if down else found
    return None if sign is None else Root(number, power, negative=down)


# --- expansions in small quantities ----------------------------------------------------------


def _expansions(values: Mapping[str, Value]) -> dict[str, Expansion]:
    out = {}
    for quantity, value in values.items():
        assert not isinstance(value, Root | OfPi)
        out[quantity] = constant(value) if isinstance(value, Fraction) else value
    return out


def _find_to_order(ground: Ground, premises: Sequence[Premise], tries: int) -> Model | None:
    """The same search with expansions: a value is worked out up to what is dropped."""
    kept, goal = ground.kept, ground.goal
    if not kept.finite:
        return None
    random = Random(20451)
    # e*u = e*a says that u and a differ by something small, so u = a is a case of it
    equations = [_without_small(p.zero, kept) for p in _exact(ground, premises) if p.zero]
    if goal is not None and goal.relation == "!=":
        equations.append(goal.zero)
    order = sorted(names_about(ground, equations) - kept.small - KNOWN)
    signs = {n: ground.sign(name(n))[0] for n in order} | dict.fromkeys(kept.small, "any")
    signs |= dict.fromkeys(KNOWN, "positive")
    best: list[Model] = []  # the shortest one of an order of solving can still be long to read
    for attempt in range(2 * _PLANS):
        try:
            steps = plan(equations, signs, random, attempt // 2, given=kept.small | KNOWN)
        except TooLarge:
            continue
        if steps is None:
            continue
        found: list[Model] = []
        solved = {s.name for s in steps}
        for _ in range(tries // (2 * _PLANS)):
            values = {
                n: constant(drawn(signs[n], random, attempt % 2 == 1, PLAIN_SIZES))
                for n in order
                if n not in solved
            }
            if _solve_to_order(ground, steps, values, signs, random) and not _problems_to_order(
                ground, premises, values
            ):
                found.append(Model({n: values[n] for n in order}, kept))
                if len(found) == _COMPARED // 2:
                    break
        best += [m for m in [shortest(found, ground)] if m is not None]
        if len(best) == _ORDERS:
            break
    return shortest(best, ground)


def _without_small(equation: Polynomial, kept: Kept) -> Polynomial:
    small = tuple((n, p) for n, p in equation.common() if n in kept.small)
    return equation.over(small) if small else equation


def _solve_to_order(
    ground: Ground,
    steps: Sequence[Step],
    values: dict[str, Expansion],
    signs: Mapping[str, str],
    random: Random,
) -> bool:
    kept = ground.kept
    small = sorted(kept.small)
    for step in reversed(steps):
        rest, factor = (kept.value(p, values) for p in (step.rest, step.factor))
        quotient = kept.over(-rest, factor)
        value = None if quotient is None else kept.root(quotient, step.power)
        if value is None:
            return False
        down = step.power % 2 == 0 and signs[step.name] in ("negative", "nonpositive")
        values[step.name] = -value if down else value
        if random.random() < 0.2:  # where only something small is said, there is room for more
            values[step.name] += name(random.choice(small)) * random.choice((-2, -1, 1, 2))
    return True


def _exact(ground: Ground, premises: Sequence[Premise]) -> list[Premise]:
    """The premises that are equations, without the rules about what is dropped."""
    return [p for p in premises if p.key != OPPOSITE and p.key not in ground.dropping]


def _problems_to_order(
    ground: Ground, premises: Sequence[Premise], values: Mapping[str, Expansion]
) -> list[str]:
    kept, goal = ground.kept, ground.goal
    out = [p.key for p in _exact(ground, premises) if kept.value(p.zero, values)]
    out += [c.says for c in conditions_of(ground, values) if not _fits_to_order(ground, c, values)]
    if goal is not None and bool(kept.value(goal.zero, values)) != (goal.relation == "="):
        out.append("the goal holds")
    return out


def _fits_to_order(ground: Ground, own: Condition, values: Mapping[str, Expansion]) -> bool:
    """Whether an expression has its sign where the small quantities are 0.

    What a theory gives a sign is not small, so ``b > 0`` does not hold for ``b = 2*e``. Only
    what speaks of small quantities alone, such as ``e > 0``, can have a sign and be small.
    """
    value = ground.kept.value(own.polynomial, values)
    first = of_polynomial(ground.kept.leading(value))  # pi may still be in it
    if first or not value:
        return fits(sign_of(first), own.sign)
    return not ground.kept.leading(own.polynomial)
