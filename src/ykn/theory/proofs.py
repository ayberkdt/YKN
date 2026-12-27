"""What a derivation is here, and the check of one (ADR-0045).

A derivation is an identity between polynomials::

    factor * result^power  =  rest  +  sum of multiplier * premise

Every premise is 0 where the assumptions hold. So where they hold, ``factor * result^power`` is
``rest``, and what is known about the factor and the rest gives the result: for an equation the
factor is not 0, or 0 only where the result holds (:meth:`Ground.vanishing`), and there is no rest;
for ``result >= 0`` the factor is positive and the rest is a sum of squares and of things that are
not negative. That two sides differ is shown by supposing that they do not and deriving ``1 = 0``.

:func:`check` multiplies the identity out and compares both sides term by term, in rational
numbers. It does not know how the derivation was found and does not trust it. What it returns is
what the derivation *uses*: the assumptions, what had to be nonzero or positive, what was held
constant, and what mathematics said about functions. That is the whole of what the result rests
on. A result that needs an assumption nobody wrote down has no such identity.

When a power of a small quantity is dropped, the identity shows an equation up to what is dropped.
Then the factor must not be small and the power is 1 (:mod:`ykn.theory.expansions`). A result that
was shown in this way holds up to the same thing wherever it is used: it is a premise only where
powers are dropped, and its rate of change is none.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from fractions import Fraction
from functools import cached_property
from math import isqrt
from typing import Final

from ykn._core.numbers import pi
from ykn.theory.document import Theory
from ykn.theory.expansions import Kept
from ykn.theory.formulas import Formula, Node, Sized, TooManyRates
from ykn.theory.polynomials import ONE, ZERO, Polynomial
from ykn.theory.polynomials import name as as_quantity
from ykn.theory.signs import (
    STRICT,
    Condition,
    Signs,
    Size,
    evident_sign,
    fits,
    power_sign,
    product_sign,
    sum_sign,
    written_sign,
)

__all__ = [
    "MAX_CHANGE",
    "MAX_RATE",
    "OPPOSITE",
    "Condition",
    "Ground",
    "Key",
    "Premise",
    "Product",
    "Proof",
    "Used",
    "check",
    "relates",
    "shown_sign",
    "target",
]

#: How often an assumption is differentiated: ``gravity''`` is its second rate of change.
MAX_RATE: Final = 2
#: The same along the directions, where equations have more than two changes in them.
MAX_CHANGE: Final = 4
#: The premise that a result ``a != b`` is derived against: suppose ``a = b``, and 1 is 0.
OPPOSITE: Final = "the opposite"


@dataclass(frozen=True, slots=True)
class Premise:
    """A polynomial that is 0 where the assumptions hold.

    ``key`` is the name of an assumption or of an earlier result, with ``.x`` for a component,
    ``|x`` for how it changes along ``x`` and ``'`` for each rate of change (:class:`Key`), or
    what mathematics says about a function.
    """

    key: str
    zero: Polynomial
    #: The assumption or result it comes from; ``None`` for mathematics.
    origin: str | None
    held: frozenset[str] = frozenset()
    #: For mathematics: what must have which sign, so that the function has a meaning.
    where: Sized | None = None


@dataclass(frozen=True, slots=True)
class Key:
    """The parts of the key of a premise: ``ampere.x|yz'`` is one component, changed three times."""

    entry: str
    along: str = ""
    times: int = 0

    @classmethod
    def of(cls, text: str) -> Key:
        stem = text.rstrip("'")
        entry, _, along = stem.partition("|")
        return cls(entry, along, len(text) - len(stem))

    def __str__(self) -> str:
        return self.entry + (f"|{self.along}" if self.along else "") + "'" * self.times

    def changed(self, along: str, times: int) -> Key:
        return Key(self.entry, "".join(sorted(self.along + along)), self.times + times)


_HALF: Final = Fraction(1, 2)

#: A product of powers: ``((f, 2), (g, 1))`` is ``f^2 g``.
Product = tuple[tuple[Polynomial, int], ...]


@dataclass(frozen=True, slots=True)
class Proof:
    """``factor * result^power = sum of weights * root^2 + sum of multiplier * premise``."""

    factor: Product
    power: int
    rest: tuple[tuple[Product, Polynomial], ...]
    multipliers: tuple[tuple[str, Polynomial], ...]


@dataclass(frozen=True, slots=True)
class Used:
    """What a derivation rests on."""

    assumptions: tuple[str, ...]
    results: tuple[str, ...]
    conditions: tuple[Condition, ...]
    held: tuple[str, ...]
    mathematics: tuple[str, ...]


class Ground:
    """What may be used in a derivation: the premises and conditions of some assumptions.

    ``names`` are assumptions and earlier results. ``goal`` is what is to be derived; it has a
    meaning only where what it divides by is not 0, so that is a condition of the result itself.
    """

    def __init__(self, theory: Theory, names: Collection[str], goal: Formula | None = None) -> None:
        self.theory = theory
        self.goal = goal
        chosen = [n for n in [*theory.assumptions, *theory.results] if n in frozenset(names)]
        #: The assumptions that drop a power, and the reckoning without it.
        self.dropping = theory.dropping(chosen)
        if not self.dropping:  # then only what is exact can be used
            chosen = [n for n in chosen if n not in theory.near]
        self.names = tuple(chosen)
        self.kept = Kept(theory.dropped(chosen))
        self.premises: dict[str, Premise] = {}
        #: The formula behind each premise; a formula about vectors is behind several.
        self.formulas: dict[str, Formula] = {}
        self.conditions: list[Condition] = []
        if goal is not None:
            self._meaning("", goal)
        for name in chosen:
            own = theory.assumptions.get(name) or theory.results[name]
            for end, formula in own.formula.each:
                if formula.relation == "=":
                    key = name + end
                    self.premises[key] = Premise(key, formula.zero, name, formula.held)
                    self.formulas[key] = formula
                else:
                    self._condition(name, formula)
                self._meaning(name, formula)
        if goal is not None and goal.relation == "!=":
            self.premises[OPPOSITE] = Premise(OPPOSITE, goal.zero, OPPOSITE, goal.held)
        #: The premises and their rates of change that were asked for so far.
        self._rates: dict[str, Premise | None] = dict(self.premises)
        # what holds at one moment says nothing about its rate of change, and that a result fails
        # is supposed for one moment too; nor does dropping a power say anything, and what holds
        # up to e^2 has a rate that is off by e*e'
        self._unchanged = self.dropping | theory.near | theory.momentary
        # that e^2 is dropped does not make e zero
        silent = {OPPOSITE, *self.dropping}
        zeros = {p.key: p.zero for p in self.premises.values() if p.key not in silent}
        names = {*theory.quantities, *theory.reader.calls}
        names |= {n for zero in zeros.values() for n in zero.names()}
        names |= {n for c in self.conditions for n in c.polynomial.names()}
        names |= goal.difference.top.names() if goal is not None else set()
        facts = self.theory.reader.facts(names)
        names |= {n for fact in facts for n in fact.zero.names()}
        self._signs = Signs(
            names,
            theory.reader.sign,
            self.conditions,
            {
                **{key: (zero, None) for key, zero in zeros.items()},
                **{fact.says: (fact.zero, fact.where) for fact in facts},
            },
            {n: size for n in names if (size := _size(theory, n)) is not None},
        )

    def _condition(self, name: str, formula: Formula) -> None:
        """An inequality between two sides, multiplied by the square of what it divides by."""
        over = formula.difference
        polynomial = over.top if formula.relation == "!=" else over.top * over.bottom()
        sign = {"!=": "nonzero", ">": "positive", ">=": "nonnegative"}
        if formula.relation in ("<", "<="):
            polynomial = -polynomial
        known = sign[formula.relation.replace("<", ">")]
        self.conditions.append(Condition(polynomial, known, "stated", name))

    def _meaning(self, name: str, formula: Formula) -> None:
        """What has to be so for the formula to say anything."""
        for by in formula.divides_by:
            self.conditions.append(Condition(by, "nonzero", "meaning", name))
        for inner, sign in formula.inside:
            self.conditions.append(Condition(inner, sign, "meaning", name))

    @cached_property
    def asked(self) -> list[Condition]:
        """The conditions that numbers can break: ``1 + exp(x)`` is not 0, whatever ``x`` is."""
        reader = self.theory.reader

        def known(quantity: str) -> str:
            return reader.sign(quantity) if quantity in reader.calls else "any"

        return [c for c in self.conditions if not fits(evident_sign(c.polynomial, known), c.sign)]

    def premise(self, key: str) -> Premise | None:
        """The premise with this key, if the assumptions give it."""
        own = Key.of(key)
        first = self.premises.get(own.entry)
        if first is not None and own.times <= MAX_RATE and len(own.along) <= MAX_CHANGE:
            changed = bool(own.along or own.times)
            if changed and (first.key == OPPOSITE or first.origin in self._unchanged):
                return None
            if key not in self._rates:
                if own.times:
                    before, along = Key(own.entry, own.along, own.times - 1), ""
                else:
                    before, along = Key(own.entry, own.along[:-1]), own.along[-1]
                known = self.premise(str(before))
                self._rates[key] = None if known is None else self._rate(known, key, along)
            return self._rates[key]
        for fact in self.theory.reader.facts(self.theory.reader.calls):
            if fact.says == key:
                return Premise(key, fact.zero, None, where=fact.where)
        return None

    def _rate(self, before: Premise, key: str, along: str) -> Premise | None:
        """How a premise changes; none where that needs rates that cannot be written."""
        try:
            value, held, _ = self.theory.reader.rate(before.zero, along)
        except TooManyRates:
            return None
        return Premise(key, value.top, before.origin, before.held | held)

    def facts(self, names: Iterable[str]) -> list[Premise]:
        """What mathematics says about the functions among ``names``."""
        facts = self.theory.reader.facts(names)
        return [Premise(f.says, f.zero, None, where=f.where) for f in facts]

    @property
    def small(self) -> frozenset[str]:
        """The quantities of which a power is dropped."""
        return self.kept.small

    def sign(self, polynomial: Polynomial) -> tuple[str, tuple[Condition, ...]]:
        """What is known about the sign of a polynomial, and the conditions that show it."""
        return self._signs.of(polynomial)

    def size(self, polynomial: Polynomial) -> tuple[str, tuple[Condition, ...]]:
        """The sign without the small parts: what is not 0 then can be divided by."""
        return self._signs.of(self.kept.leading(polynomial))

    def declared(self, quantity: str) -> str:
        """The sign that the quantity was declared to have."""
        return self.theory.reader.sign(quantity)

    def vanishing(self, factor: Polynomial) -> tuple[Condition, ...] | None:
        """Why the goal holds where this factor is 0, if it is ``x + y`` for the goal ``x = y``.

        Neither ``x`` nor ``y`` is negative. So where their sum is 0 both of them are, and
        ``(x + y)*(x - y) = 0`` gives ``x = y`` also there. ``None`` for any other factor.
        """
        goal = self.goal
        if goal is None or goal.relation != "=" or self.small:
            return None
        whole = target(goal)
        if whole.terms.keys() != factor.terms.keys():
            return None
        sizes = {abs(Fraction(c) / Fraction(factor.terms[m])) for m, c in whole.terms.items()}
        if len(sizes) != 1:
            return None
        both = factor * sizes.pop()
        sides = [self.sign((both + whole) * _HALF), self.sign((both - whole) * _HALF)]
        for wanted in ("nonnegative", "nonpositive"):
            if all(fits(sign, wanted) for sign, _ in sides):
                return tuple(dict.fromkeys(c for _, why in sides for c in why))
        return None


def _size(theory: Theory, quantity: str) -> Size | None:
    """Between which numbers mathematics puts a name, whatever the theory says."""
    if quantity == "pi":
        low = pi(80) * 10**_PLACES >> 80
        return _between("pi", low)
    function, argument = theory.reader.calls.get(quantity, ("", None))
    if function in ("sin", "cos"):
        return Size(Fraction(-1), Fraction(1), f"{quantity}^2 <= 1", ends=True)
    if function != "sqrt" or argument is None or argument.below:
        return None
    of = argument.top.constant()
    if of is None or of <= 0:
        return None
    return _between(quantity, isqrt(of.numerator * 100**_PLACES // of.denominator))


#: How many decimals are asked for of a number such as pi.
_PLACES: Final = 14


def _between(quantity: str, low: int) -> Size:
    """The size of a number that is no fraction, from its first decimals."""
    ends = [Fraction(n, 10**_PLACES) for n in (low, low + 1)]
    said = [f"{n // 10**_PLACES}.{n % 10**_PLACES:0{_PLACES}}" for n in (low, low + 1)]
    return Size(ends[0], ends[1], f"{said[0]} < {quantity} < {said[1]}")


def _holds(relation: str, factor: str, rest: str) -> bool:
    """Whether ``factor * result = rest`` gives ``result <relation> 0`` from the two signs."""
    if factor not in STRICT:
        return False
    if relation in ("=", "!="):  # for != the target is 1, derived to be 0 from the opposite
        return rest == "zero"
    if factor == "nonzero":
        return False
    return relates(relation, rest if factor == "positive" else product_sign("negative", rest))


def relates(relation: str, sign: str) -> bool:
    """Whether something with this sign stands in the relation to 0."""
    good = {
        ">": ("positive",),
        ">=": ("positive", "nonnegative", "zero"),
        "<": ("negative",),
        "<=": ("negative", "nonpositive", "zero"),
    }
    return sign in good.get(relation, ())


def shown_sign(ground: Ground, node: Node) -> tuple[str, tuple[Condition, ...]]:
    """The sign that an expression shows as it is written: a square is not negative."""
    inner = [shown_sign(ground, part) for part in node.parts]
    sign = written_sign(node.kind, node.text, node.power, [sign for sign, _ in inner])
    if sign != "any":
        return sign, tuple(dict.fromkeys(c for _, conditions in inner for c in conditions))
    value = ground.theory.reader.value(node)
    return ground.sign(value.top * value.bottom())


def target(goal: Formula | None) -> Polynomial:
    """The polynomial whose sign decides the goal; to show a contradiction it is 1."""
    if goal is None or goal.relation == "!=":
        return ONE
    over = goal.difference
    return over.top if goal.relation == "=" else over.top * over.bottom()


def check(ground: Ground, proof: Proof) -> tuple[Used, list[str]]:
    """What the derivation uses, and what is wrong with it: no problems means it holds."""
    problems: list[str] = []
    relation = ground.goal.relation if ground.goal is not None else "="
    conditions: dict[str, Condition] = {}
    small = set[str]()  # the quantities that have to be small for a sign that was used

    def sign_of(polynomial: Polynomial) -> str:
        sign, why = ground.size(polynomial)
        conditions.update({c.says: c for c in why})
        if ground.sign(polynomial)[0] != sign:
            small.update(polynomial.names() & ground.small)
        return sign

    def multiplied(product: Product, *, of_goal: bool = False) -> tuple[Polynomial, str]:
        value, sign = ONE, "positive"
        for part, power in product:
            value, own = value * part**power, ground.size(part)[0]
            why = ground.vanishing(part) if of_goal and own not in STRICT else None
            if why is not None:  # it is 0 only where the goal holds
                own = "nonzero"
                conditions.update({c.says: c for c in why})
            else:
                own = sign_of(part)
            sign = product_sign(sign, power_sign(own, power))
        return value, sign

    factor, factor_sign = multiplied(proof.factor, of_goal=True)
    left = target(ground.goal) ** proof.power * factor
    if factor_sign not in ("positive", "negative", "nonzero"):
        unclear = [
            f
            for f, _ in proof.factor
            if ground.size(f)[0] not in STRICT and ground.vanishing(f) is None
        ]
        problems.append(f"nothing says that {', '.join(map(str, unclear))} is not 0")
    right, signs = ZERO, list[str]()
    for weights, root in proof.rest:
        weight, sign = multiplied(weights)
        right = right + weight * root**2
        signs.append(product_sign(sign, power_sign(sign_of(root), 2)))
    used, held, facts = list[str](), set[str](), set[str]()
    for key, multiplier in proof.multipliers:
        premise = ground.premise(key)
        if premise is None:
            problems.append(f"{key} is not among the assumptions")
            continue
        right = right + multiplier * premise.zero
        held |= premise.held
        if premise.origin is not None:
            used.append(premise.origin)
            continue
        facts.add(key)
        if premise.where is not None:
            polynomial, wanted = premise.where
            if not fits(sign_of(polynomial), wanted):
                problems.append(f"nothing says that {key} has a meaning: {polynomial} is {wanted}")
    if left != right:
        problems.append("the two sides of the identity differ")
    if proof.power < 1 or (proof.power > 1 and relation != "="):
        problems.append(f"a power of {proof.power} shows nothing about {relation}")
    if ground.small:
        if proof.power != 1:
            problems.append("a power shows nothing where powers are dropped")
        if proof.rest or relation not in ("=", "!="):
            problems.append(f"where powers are dropped, nothing is shown about {relation}")
        if ground.goal is not None:
            problems += [
                f"the result divides by {f}, which may be small"
                for f in ground.goal.divides_by
                if ground.size(f)[0] not in STRICT
            ]
    if not _holds(relation, factor_sign, sum_sign(signs)):
        problems.append(f"the signs of the identity do not give {relation}")
    if ground.goal is not None:
        held |= ground.goal.held
        # the result has a meaning only where these have their signs
        for polynomial in (*ground.goal.divides_by, *(p for p, _ in ground.goal.inside)):
            sign_of(polynomial)
    # a root or a logarithm that the derivation speaks of has to have a meaning too
    spoken = {n for p, _ in proof.factor for n in p.names()} | left.names() | right.names()
    for key, multiplier in proof.multipliers:
        premise = ground.premise(key)
        spoken |= multiplier.names() | (premise.zero.names() if premise is not None else set())
    trusted = ground.theory.reader.relied_on(spoken)
    if ground.goal is not None:
        trusted |= ground.goal.relies_on
    for quantity in trusted:
        sign = ground.declared(quantity)
        own = Condition(as_quantity(quantity), sign, "declared", quantity)
        conditions.setdefault(own.says, own)
    facts |= {c.says for c in conditions.values() if c.kind == "mathematics"}
    conditions = {n: c for n, c in conditions.items() if c.kind != "mathematics"}
    conditions = _spared(ground, conditions, used)
    used += [c.origin for c in conditions.values() if c.kind != "declared"]
    theory = ground.theory
    for quantity in sorted(small):
        saying = [
            n
            for n in sorted(ground.dropping)
            if quantity in theory.assumptions[n].formula.zero.names()
        ]
        if not set(saying) & set(used):
            used.append(saying[0])
    return (
        Used(
            tuple(n for n in ground.names if n in used and n in theory.assumptions),
            tuple(n for n in ground.names if n in used and n in theory.results),
            tuple(conditions[key] for key in sorted(conditions)),
            tuple(sorted(held)),
            tuple(sorted(facts)),
        ),
        problems,
    )


def _spared(
    ground: Ground, conditions: dict[str, Condition], used: Collection[str]
) -> dict[str, Condition]:
    """The same conditions, each from the result itself or from a formula that is used anyway.

    ``b != 0`` can be said by several formulas that divide by ``b``. Without this, the first one
    in the file would count as used.
    """
    have, out = {"", *used}, dict(conditions)
    for says, own in sorted(conditions.items()):
        if own.kind in ("meaning", "stated"):
            same = [c for c in ground.conditions if c.says == says and c.origin in have]
            out[says] = same[0] if same else own
            have.add(out[says].origin)
    return out
