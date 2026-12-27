"""Random points on which some equations hold, in arithmetic modulo a prime (ADR-0045).

What the equations of a theory say about a few quantities can be read off random solutions. A
solution in fractions is hard to come by; modulo a prime every equation ``c*x^k = rest`` has a
root half of the time or always. The points answer three questions:

- whether an equation can follow at all: where it fails, no multiple of the assumptions gives it
  (:meth:`Samples.refutes`);
- which groups of quantities the equations tie, from the directions in which a point can move
  (:meth:`Samples.tied`);
- which polynomial in a tied group is 0 (:meth:`Samples.relation`), by solving linear equations
  for its coefficients. Quantities carry units, and more generally an equation stays true when its
  quantities are scaled together, so only few monomials can stand in one law.

The first answer is certain, the others are wrong with a probability near ``1/PRIME``, and nothing
that they suggest is reported before it has a derivation.

There is no order modulo a prime, but there is something that behaves like a sign. Of a number and
its opposite exactly one is a square here, and products, quotients and roots of squares are
squares, just as those of positive numbers are positive. So a positive quantity gets a square, and
``x^2 = y^2`` gives ``x = y`` for two of them. Only a sum of squares need not be one; such a point
is thrown away.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import suppress
from fractions import Fraction
from functools import cached_property
from itertools import combinations
from math import lcm
from random import Random
from typing import Final

from ykn.theory.jets import Jets, Reckoning
from ykn.theory.models import Step, plan
from ykn.theory.polynomials import Monomial, Number, Polynomial, TooLarge, name
from ykn.theory.signs import STRICT

__all__ = [
    "PRIME",
    "Samples",
    "exponent_rows",
    "exponents",
    "fraction",
    "kernel",
    "null_space",
    "value_at",
]

#: A prime ``p = 2q + 1`` with ``q`` prime, so that every number has exactly one root of an odd
#: order. -1 is no square modulo it, and every whole number from 1 to 60 is one.
PRIME: Final = 2305843009760525759
MAX_DEGREE: Final = 9
_MOST_TERMS: Final = 40
_PLANS: Final = 10
#: How many points are tried for the first one that has the signs.
_FIRST: Final = 160
#: How many more points have to agree with an equation than were used to find it.
_SURE: Final = 16
#: At how many points it is asked which quantities are tied.
_LOOKED: Final = 6
#: How many points with zeros are tried for each order of solving.
_SPECIAL: Final = 60
#: How many points are looked at for one where every condition has its sign.
_IN_ORDER: Final = 48

Row = list[int]


class Samples:
    """Points at which the equations hold; :attr:`found` is false when none was found.

    :attr:`signed` says whether the points have the signs that were asked for. Without such a
    point the others are used, where only what must not be 0 is not 0.
    """

    def __init__(
        self,
        equations: Sequence[Polynomial],
        names: Iterable[str],
        signs: Mapping[str, str] | None = None,
        nonzero: Sequence[Polynomial] = (),
        jets: Jets | None = None,
        given: Mapping[str, int] | None = None,
        implied: Sequence[Polynomial] = (),
    ) -> None:
        self.equations = [e for e in equations if e]
        #: Equations that follow from the others, up to a sign that a point can have wrong.
        self._implied = [e for e in implied if e]
        self._jets = jets
        #: Values that are the same at every point, for a theory about fields.
        self._given = dict(given or {})
        self.names = sorted({n for e in self.equations for n in e.names()} | set(names))
        self._nonzero = [p for p in nonzero if p.names() <= set(self.names)]
        self._random = Random(45)
        # a point is one of the general case: what is not 0 is not 0 there
        self._signs = {n: (signs or {}).get(n, "any") for n in self.names}
        self._steps: list[Step] | None = None
        self.points: list[dict[str, int]] = []
        self._moved: dict[int, dict[str, Row]] = {}
        #: By group: how many points were looked at, and those at which the group is tied.
        self._here: dict[tuple[str, ...], tuple[int, list[dict[str, int]]]] = {}
        self.signed = True
        tried: list[list[Step]] = []
        if jets is not None and not self.more(1, _PLANS):
            self.signed = False
            self.more(1, _PLANS)
        for attempt in range(_PLANS if jets is None else 0):
            with suppress(TooLarge):
                self._steps = plan(self.equations, self._signs, self._random, attempt)
                if self._steps is not None:
                    tried.append(self._steps)
                    if self.more(1, _FIRST):
                        break
        if not self.points:
            self.signed = False
            for self._steps in tried:
                if self.more(1, _FIRST):
                    break
        self.found = bool(self.points)

    @cached_property
    def scalings(self) -> list[list[Fraction]]:
        """The ways to scale the quantities together that keep every equation true."""
        return null_space(exponent_rows(self.equations, self.names), len(self.names))

    def more(self, count: int, tries: int | None = None) -> bool:
        """Have at least ``count`` points."""
        if self._jets is not None:
            left = 8 * count if tries is None else tries
            while len(self.points) < count and left:
                left -= 1
                if (point := self._along(self._jets, left)) is not None:
                    self.points.append(point)
            return len(self.points) >= count
        if self._steps is None:
            return False
        solved = {s.name for s in self._steps}
        given = [n for n in self.names if n not in solved]
        left = 64 * count if tries is None else tries
        while len(self.points) < count and left:
            left -= 1
            values = {n: self._drawn(n) for n in given}
            if not self._filled(self._steps, values):
                continue
            if self._holds(values):
                self.points.append(values)
        return len(self.points) >= count

    def _along(self, jets: Jets, attempt: int, zeros: bool = False) -> dict[str, int] | None:
        """A point that is found one order of changes after the other."""

        def draw(quantity: str) -> int:
            if zeros and self._signs.get(quantity) not in STRICT and self._random.random() < 0.5:
                return 0
            return self._drawn(quantity)

        def fill(steps: Sequence[Step], values: dict[str, int]) -> bool:
            return self._filled(steps, values, special=zeros)

        with suppress(TooLarge):
            start = self._given
            values = jets.point(_MODULAR, draw, fill, start, self._random, attempt % _PLANS)
            if values is not None:
                values |= {n: draw(n) for n in self.names if n not in values}
                if self._holds(values) and all(map(self._fits, values, values.values())):
                    return values
        return None

    def _fits(self, quantity: str, value: int) -> bool:
        """Whether a value has the sign, as far as there is something like it here."""
        sign = self._signs.get(quantity, "any")
        if sign in STRICT and not value:
            return False
        return not self.signed or _signed(value, sign)

    def _drawn(self, quantity: str) -> int:
        value = self._random.randrange(1, PRIME)
        sign = self._signs.get(quantity, "any")
        if not self.signed or sign in ("any", "nonzero"):
            return value
        return value * value % PRIME * (1 if sign in ("positive", "nonnegative") else -1) % PRIME

    def _filled(self, steps: Sequence[Step], values: dict[str, int], special: bool = False) -> bool:
        """Work out the other values, last step first; ``False`` for a point that will not do."""
        for step in reversed(steps):
            factor, rest = value_at(step.factor, values), value_at(step.rest, values)
            if not factor:
                if rest or not special:
                    return False
                values[step.name] = self._drawn(step.name)  # 0*x = 0 holds for every x
                continue
            root = _root(-rest * pow(factor, -1, PRIME) % PRIME, step.power)
            if root is None:
                return False
            sign = self._signs.get(step.name, "any")
            if step.power % 2 == 0 and (
                self._random.random() < 0.5
                if sign in ("any", "nonzero")
                else sign in ("negative", "nonpositive")
            ):
                root = -root % PRIME  # both roots are one, unless there is a sign
            if sign in STRICT and not root:
                return False
            if self.signed and root and sign not in ("any", "nonzero"):
                up = pow(root, (PRIME - 1) // 2, PRIME) == 1
                if up != (sign in ("positive", "nonnegative")):
                    return False
            values[step.name] = root
        return True

    def zero(self, polynomial: Polynomial, count: int = 3) -> bool:
        """Whether the polynomial is 0 at every point that is looked at."""
        return self.more(count) and not any(value_at(polynomial, p) for p in self.points[:count])

    def refutes(self, polynomial: Polynomial, count: int = 3) -> bool:
        """Whether the polynomial is not 0 at some point where the equations hold.

        Then nothing that is not 0 at these points, times the polynomial, is a sum of multiples
        of the equations.
        """
        self.more(count)
        return any(value_at(polynomial, point) for point in self.points)

    def refutes_in_order(
        self, polynomial: Polynomial, signs: Sequence[tuple[Polynomial, str]]
    ) -> bool:
        """The same at a point where each of these polynomials has its sign as well.

        A point where ``a*(1 - e)`` is no square although it is positive takes ``-a*(1 - e)`` for
        the root of its square. So it says nothing about a derivation that uses the sign.
        """
        if not self.signed:
            return False
        for k in range(_IN_ORDER):
            if not self.more(k + 1):
                return False
            point = self.points[k]
            if value_at(polynomial, point) and all(
                _signed(value_at(own, point), sign) for own, sign in signs
            ):
                return True
        return False

    def special(
        self,
        polynomial: Polynomial,
        plans: int = _PLANS,
        signs: Sequence[tuple[Polynomial, str]] = (),
    ) -> frozenset[str] | None:
        """What is 0 at a special point where the equations hold and the polynomial is not 0.

        ``x*z = x*y`` gives ``z = y`` but where ``x`` is 0. Points of this kind are found by
        letting some of the quantities be 0. ``None`` when no such point was found. ``signs`` are
        those that the point has to have, as in :meth:`refutes_in_order`.
        """

        def refutes(point: Mapping[str, int]) -> bool:
            return bool(value_at(polynomial, point)) and all(
                _signed(value_at(own, point), sign) for own, sign in signs
            )

        for attempt in range(plans if self._jets is None else 0):
            try:
                steps = plan(self.equations, self._signs, self._random, attempt)
            except TooLarge:
                continue
            if steps is None:
                continue
            solved = {s.name for s in steps}
            for _ in range(_SPECIAL):
                values = {
                    n: 0
                    if self._signs[n] not in STRICT and self._random.random() < 0.5
                    else self._drawn(n)
                    for n in self.names
                    if n not in solved
                }
                if (
                    self._filled(steps, values, special=True)
                    and self._holds(values)
                    and refutes(values)
                ):
                    return frozenset(n for n, v in values.items() if not v)
        for attempt in range(plans if self._jets is not None else 0):
            assert self._jets is not None
            point = self._along(self._jets, attempt, zeros=True)
            if point is not None and refutes(point):
                return frozenset(n for n, v in point.items() if not v)
        return None

    def _holds(self, values: Mapping[str, int]) -> bool:
        return all(value_at(p, values) for p in self._nonzero) and not any(
            value_at(e, values) for e in (*self.equations, *self._implied)
        )

    # --- groups ---------------------------------------------------------------------------

    def tied(
        self, among: Collection[str], most: int, *, somewhere: bool = False
    ) -> list[tuple[str, ...]]:
        """The smallest groups among some quantities that the equations tie, up to a size.

        ``x^2 = y^2`` has two cases, and an equation can hold in one of them only. So a group has
        to be tied at every point that is looked at, or with ``somewhere`` at one of them.
        """
        self.more(_LOOKED)
        chosen, count = sorted(among), min(len(self.points), _LOOKED)
        places = [[i] for i in range(count)] if somewhere else [list(range(count))]
        groups = {g for at in places for g in self._tied(chosen, most, at)}
        return sorted(groups, key=lambda g: (len(g), g))

    def _tied(self, chosen: Sequence[str], most: int, at: Iterable[int]) -> list[tuple[str, ...]]:
        """The smallest groups that are tied at each of some points."""
        moves = [self._moves(i) for i in at]
        found: list[tuple[str, ...]] = []

        def grow(group: list[str], bases: list[list[tuple[int, Row]] | None], start: int) -> None:
            for i in range(start, len(chosen)):
                bigger = [*group, chosen[i]]
                after = [
                    None if basis is None else _joined(basis, own[chosen[i]])
                    for basis, own in zip(bases, moves, strict=True)
                ]
                if all(basis is None for basis in after):
                    found.append(tuple(bigger))
                elif len(bigger) < most:
                    grow(bigger, after, i + 1)

        grow([], [[] for _ in moves], 0)
        known = set(found)
        return [
            g
            for g in found
            if not any(part in known for k in range(1, len(g)) for part in combinations(g, k))
        ]

    def _moves(self, i: int) -> dict[str, Row]:
        """How each quantity changes along each direction in which a point can move."""
        if i not in self._moved:
            point = self.points[i]
            rows = [
                [value_at(e.derivative(n), point) if n in e.names() else 0 for n in self.names]
                for e in self.equations
            ]
            ways = kernel(rows, len(self.names))
            self._moved[i] = {n: [w[k] for w in ways] for k, n in enumerate(self.names)}
        return self._moved[i]

    def _where(self, group: tuple[str, ...], count: int) -> list[dict[str, int]]:
        """Points at which a group is tied: those of the cases that an equation of it is about."""
        looked, out = self._here.get(group, (0, []))
        while len(out) < count and looked < 4 * count and self.more(looked + 1):
            basis: list[tuple[int, Row]] | None = []
            for quantity in group:
                if basis is not None:
                    basis = _joined(basis, self._moves(looked)[quantity])
            if basis is None:
                out.append(self.points[looked])
            looked += 1
        self._here[group] = looked, out
        return out[:count]

    # --- the equation of a group ----------------------------------------------------------

    def relation(self, group: Sequence[str], degree: int = MAX_DEGREE) -> Polynomial | None:
        """The polynomial of lowest degree in the quantities of a tied group that is 0."""
        order = tuple(sorted(group))
        if len(order) == 1 and not any(p[order[0]] for p in self._where(order, _LOOKED)):
            return name(order[0])
        places = [self.names.index(n) for n in order]
        scalings = [_whole([s[i] for i in places]) for s in self.scalings]
        classes: dict[tuple[int, ...], list[tuple[int, ...]]] = {}
        table: list[list[list[int]]] = []  # by point and quantity: its powers
        for total in range(degree + 1):
            changed = set()
            for powers in _powers(len(order), total):
                weight = tuple(
                    [sum([w * p for w, p in zip(s, powers, strict=True)]) for s in scalings]
                )
                classes.setdefault(weight, []).append(powers)
                changed.add(weight)
            for weight in sorted(changed):
                own = classes[weight]
                if 1 < len(own) <= _MOST_TERMS:
                    for point in self._where(order, len(own) + 2 + _SURE)[len(table) :]:
                        table.append([_all_powers(point[n], degree) for n in order])
                    found = self._combination(order, own, table)
                    if found is not None:
                        return found
        return None

    def _combination(
        self,
        order: Sequence[str],
        own: Sequence[Sequence[int]],
        table: Sequence[Sequence[Sequence[int]]],
    ) -> Polynomial | None:
        """Coefficients with which products of the quantities add up to 0 at every point."""
        count = len(own) + 2
        if len(table) < count + _SURE:
            return None

        def row(at: Sequence[Sequence[int]]) -> Row:
            out = []
            for powers in own:
                product = 1
                for known, p in zip(at, powers, strict=True):
                    if p:
                        product = product * known[p] % PRIME
                out.append(product)
            return out

        solutions = kernel([row(at) for at in table[:count]], len(own))
        if len(solutions) != 1:
            return None
        # with a root there are two cases, and a few points can all belong to one of them
        for at in table[count : count + _SURE]:
            if sum(a * b for a, b in zip(solutions[0], row(at), strict=True)) % PRIME:
                return None
        lead = next(v for v in solutions[0] if v)
        scale = pow(lead, -1, PRIME)
        terms: dict[Monomial, Number] = {}
        for powers, v in zip(own, solutions[0], strict=True):
            coefficient = fraction(v * scale % PRIME)
            if coefficient is None:
                return None
            terms[tuple((n, p) for n, p in zip(order, powers, strict=True) if p)] = coefficient
        return Polynomial(terms).primitive()[1]


def _whole(row: Sequence[Fraction]) -> list[int]:
    """The same row, scaled to whole numbers."""
    below = lcm(*(v.denominator for v in row))
    return [int(v * below) for v in row]


def _all_powers(value: int, most: int) -> list[int]:
    out = [1]
    for _ in range(most):
        out.append(out[-1] * value % PRIME)
    return out


def _joined(basis: Sequence[tuple[int, Row]], row: Row) -> list[tuple[int, Row]] | None:
    """The basis with one more row, or ``None`` when the row is a combination of the others."""
    left = row
    for lead, known in basis:
        if left[lead]:
            times = left[lead]
            left = [(a - times * b) % PRIME for a, b in zip(left, known, strict=True)]
    lead_ = next((k for k, v in enumerate(left) if v), None)
    if lead_ is None:
        return None
    scale = pow(left[lead_], -1, PRIME)
    return [*basis, (lead_, [v * scale % PRIME for v in left])]


_ZERO: Final = Fraction(0)


def _powers(count: int, total: int) -> Iterator[tuple[int, ...]]:
    """The exponents of ``count`` quantities that add up to ``total``."""
    if count == 1:
        yield (total,)
        return
    for first in range(total, -1, -1):
        for rest in _powers(count - 1, total - first):
            yield (first, *rest)


def _residue(value: Number) -> int:
    if value.denominator == 1:
        return value.numerator % PRIME
    return value.numerator * pow(value.denominator, -1, PRIME) % PRIME


_MODULAR: Final[Reckoning[int]] = Reckoning(
    _residue, lambda value: value % PRIME, lambda value: pow(value, -1, PRIME)
)


def _signed(value: int, sign: str) -> bool:
    """Whether a number behaves as one of this sign does: like a square, or like its opposite."""
    if not value:
        return sign not in STRICT
    if sign in ("any", "nonzero"):
        return True
    return (pow(value, (PRIME - 1) // 2, PRIME) == 1) == (sign in ("positive", "nonnegative"))


def value_at(polynomial: Polynomial, values: Mapping[str, int]) -> int:
    total = 0
    for monomial, coefficient in polynomial.terms.items():
        term = coefficient.numerator
        if coefficient.denominator != 1:
            term *= pow(coefficient.denominator, -1, PRIME)
        for quantity, power in monomial:
            term = term * pow(values[quantity], power, PRIME) % PRIME
        total += term
    return total % PRIME


def _root(number: int, power: int) -> int | None:
    """The number whose power this is; of two the one that is a square itself."""
    while power % 2 == 0:
        root = pow(number, (PRIME + 1) // 4, PRIME)
        if root * root % PRIME != number:
            return None
        number, power = root, power // 2
    return pow(number, pow(power, -1, PRIME - 1), PRIME)


def kernel(rows: Iterable[Sequence[int]], width: int) -> list[Row]:
    """A basis of the vectors that every row sends to 0, modulo the prime."""
    solved: list[tuple[int, Row]] = []
    for row in rows:
        left = [v % PRIME for v in row]
        for lead, known in solved:
            if left[lead]:
                times = left[lead]
                left = [(a - times * b) % PRIME for a, b in zip(left, known, strict=True)]
        place = next((i for i, v in enumerate(left) if v), None)
        if place is None:
            continue
        scale = pow(left[place], -1, PRIME)
        left = [v * scale % PRIME for v in left]
        solved = [
            (lead, [(a - known[place] * b) % PRIME for a, b in zip(known, left, strict=True)])
            for lead, known in solved
        ]
        solved.append((place, left))
    leads = {lead for lead, _ in solved}
    out = []
    for free in (i for i in range(width) if i not in leads):
        vector = [0] * width
        vector[free] = 1
        for lead, known in solved:
            vector[lead] = -known[free] % PRIME
        out.append(vector)
    return out


def fraction(number: int) -> Fraction | None:
    """The fraction with small numbers that is ``number`` modulo the prime."""
    bound = 1 << 30
    old, new, a, b = PRIME, number, 0, 1
    while new > bound:
        times = old // new
        old, new, a, b = new, old - times * new, b, a - times * b
    return Fraction(new, b) if 0 < abs(b) <= bound else None


# --- scalings --------------------------------------------------------------------------------


def exponents(polynomial: Polynomial, names: Sequence[str]) -> list[list[Fraction]]:
    """One row per term, with the power of each name."""
    place = {n: i for i, n in enumerate(names)}
    rows = []
    for monomial in polynomial.terms:
        row = [_ZERO] * len(names)
        for quantity, power in monomial:
            row[place[quantity]] = Fraction(power)
        rows.append(row)
    return rows


def exponent_rows(equations: Iterable[Polynomial], names: Sequence[str]) -> list[list[Fraction]]:
    """One row per pair of terms: a scaling keeps an equation true when it is 0 on all rows."""
    rows = []
    for equation in equations:
        first, *others = exponents(equation, names)
        rows += [[a - b for a, b in zip(row, first, strict=True)] for row in others]
    return rows


def null_space(rows: Iterable[Sequence[Fraction]], width: int) -> list[list[Fraction]]:
    """The same as :func:`kernel` in fractions."""
    solved: list[tuple[int, list[Fraction]]] = []
    for row in rows:
        left = list(row)
        for lead, known in solved:
            if left[lead]:
                times = left[lead]
                left = [a - times * b for a, b in zip(left, known, strict=True)]
        place = next((i for i, v in enumerate(left) if v), None)
        if place is None:
            continue
        scale = left[place]
        left = [v / scale for v in left]
        solved = [
            (lead, [a - known[place] * b for a, b in zip(known, left, strict=True)])
            for lead, known in solved
        ]
        solved.append((place, left))
    leads = {lead for lead, _ in solved}
    out = []
    for free in (i for i in range(width) if i not in leads):
        vector = [_ZERO] * width
        vector[free] = Fraction(1)
        for lead, known in solved:
            vector[lead] = -known[free]
        out.append(vector)
    return out
