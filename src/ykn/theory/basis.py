"""The search for a proof: Buchberger's algorithm that remembers where everything came from.

Given polynomials that are 0 (the assumptions) and one that should be (the result), the search
looks for multipliers with ``factor * result = sum of multiplier * assumption``, where the factor
is a product of things that are known not to be 0. Nothing here is trusted: what it finds is
multiplied out again by :mod:`ykn.theory.proofs`, with other code.

The search differs from a textbook Buchberger run in three points, all of them for the systems
that physics writes down:

- a quantity that is not 0 is divided out of an intermediate result as soon as it divides it, and
  so is any other polynomial that is known not to be 0;
- a difference of two powers of positive things is replaced by the difference of the things:
  ``x^2 = y^2`` gives ``x = y`` when both are positive, because ``x + y`` is not 0. And where a
  sum of positive things should be 0, the assumptions contradict each other;
- intermediate results are kept as recipes. Only the ones that the finished proof uses are
  multiplied out.

Monomials are packed into one integer, 16 bits per exponent, below fields that order them; so a
product of monomials is a sum of integers, and the larger monomial is the larger integer.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from heapq import heapify, heappop, heappush
from math import gcd, lcm
from typing import Final

from ykn.theory.polynomials import Monomial, Number, Polynomial, whole_root
from ykn.theory.signs import MOST_TERMS

__all__ = ["Basis", "OutOfWork", "Recipe", "Ring", "Work"]

_BITS: Final = 16
_FULL: Final = (1 << (_BITS - 1)) - 1
#: The members of a basis keep the three highest bits of every field clear, so a product with one
#: of them shows an overflow in the highest bit before anything spills into the next field.
_SPARE: Final = 0b111 << (_BITS - 3)

#: A product of two terms costs one more for every so many bits of its number: in a search that
#: leads nowhere the numbers grow until they take all the time.
_WORD: Final = 128
#: To ask whether one product of powers divides another takes a part of that.
_CHEAP: Final = 4

#: A polynomial of the search: whole coefficients by packed monomial.
Terms = dict[int, int]


class OutOfWork(Exception):
    """The search passed its limit; it says nothing about whether there is a proof."""


@dataclass(slots=True)
class Work:
    """How much a search may do, counted in products of two terms: the same on every machine."""

    limit: int
    done: int = 0

    def spend(self, amount: int) -> None:
        self.done += amount
        if self.done > self.limit:
            raise OutOfWork


class Ring:
    """Names in an order, and polynomials over them packed into integers.

    ``blocks`` lists the names from the largest to the smallest. A block is larger than all
    later ones together, so a basis tells which of its members are free of the first blocks
    (elimination); inside a block the higher degree is larger (graded reverse lexicographic).
    """

    def __init__(self, blocks: Sequence[Sequence[str]]) -> None:
        self.names = [n for block in blocks for n in block]
        count = len(self.names)
        self.guard = sum(1 << (_BITS * i + _BITS - 1) for i in range(count))
        self.unit: dict[str, int] = {}
        place = _BITS * count
        orders = [0] * count  # the fields above the exponents, by position of the name
        position = {n: i for i, n in enumerate(self.names)}
        for block in reversed(blocks):
            # in a block: e1, e1 + e2, ..., the whole degree; the last one counts most
            for size in range(1, len(block) + 1):
                for quantity in block[:size]:
                    orders[position[quantity]] |= 1 << place
                place += _BITS
        self.over = sum(1 << (_BITS * i + _BITS - 1) for i in range(2 * count))
        self.spare = sum(_SPARE << (_BITS * i) for i in range(2 * count))
        for quantity, i in position.items():
            self.unit[quantity] = 1 << (_BITS * i) | orders[i]
        self._units = [self.unit[n] for n in self.names]

    def pack(self, monomial: Monomial) -> int:
        return sum(self.unit[n] * p for n, p in monomial)

    def powers(self, packed: int) -> list[int]:
        return [packed >> (_BITS * i) & _FULL for i in range(len(self.names))]

    def packed(self, powers: Iterable[int]) -> int:
        return sum(p * u for p, u in zip(powers, self._units, strict=True) if p)

    def terms(self, polynomial: Polynomial) -> tuple[int, Terms]:
        """``(d, terms)`` with ``terms`` equal to ``d * polynomial`` and whole coefficients."""
        below = lcm(*(c.denominator for c in polynomial.terms.values()))
        return below, {self.pack(m): int(c * below) for m, c in polynomial.terms.items()}

    def polynomial(self, terms: Mapping[int, int]) -> Polynomial:
        out: dict[Monomial, Number] = {}
        for packed, coefficient in terms.items():
            powers = zip(self.names, self.powers(packed), strict=True)
            out[tuple(sorted((n, p) for n, p in powers if p))] = coefficient
        return Polynomial(out)

    def divides(self, one: int, two: int) -> bool:
        return ((two | self.guard) - one) & self.guard == self.guard


@dataclass(slots=True)
class Recipe:
    """``scale * (product of divided) * member = sum of c * monomial * member j``."""

    scale: int
    parts: list[tuple[int, int, int]]
    divided: list[tuple[Polynomial, int]] = field(default_factory=list)


@dataclass(slots=True)
class _Member:
    terms: Terms
    lead: int
    first: int  # the coefficient of the leading monomial
    powers: list[int]
    tail: list[tuple[int, int]]
    recipe: Recipe | None  # None for a given polynomial
    given: int = -1


#: ``(remainder, scale, steps)``: ``f = sum of c * monomial * member + remainder / scale``.
Reduced = tuple[Terms, int, list[tuple[Fraction, int, int]]]


class Basis:
    """A growing set of consequences of the given polynomials.

    ``nonzero`` names what may be divided out, ``positive`` and ``negative`` the names that have a
    sign, and ``factors`` are other polynomials that are known not to be 0. ``never`` says of a
    consequence whether it cannot be 0: then the given polynomials contradict what is known.
    """

    def __init__(
        self,
        ring: Ring,
        given: Sequence[Polynomial],
        work: Work,
        *,
        nonzero: Iterable[str] = (),
        positive: Iterable[str] = (),
        negative: Iterable[str] = (),
        factors: Iterable[Polynomial] = (),
        never: Callable[[Polynomial], bool] = lambda _: False,
    ) -> None:
        self.ring = ring
        self._never = never
        self.work = work
        self.members: list[_Member] = []
        self.live: list[int] = []
        self._pairs: list[tuple[int, int, int, int]] = []
        known = [n in frozenset(nonzero) for n in ring.names]
        self._nonzero = known
        self._positive = [n in frozenset(positive) for n in ring.names]
        self._negative = [n in frozenset(negative) for n in ring.names]
        self._factors = [(f, ring.terms(f)[1]) for f in factors if len(f.terms) > 1]
        self.trivial = False
        read = {i: ring.terms(p) for i, p in enumerate(given) if p}
        self._scales = {i: scale for i, (scale, _) in read.items()}
        for i, (_, terms) in sorted(read.items(), key=lambda g: (len(g[1][1]), max(g[1][1]))):
            self._append(terms, None, i)
        self._start = list(range(len(self.members)))

    # --- members --------------------------------------------------------------------------

    def _append(self, terms: Terms, recipe: Recipe | None, given: int = -1) -> int:
        lead = max(terms)
        first = terms[lead]
        tail = [(m, c) for m, c in terms.items() if m != lead]
        self.work.spend(sum(c.bit_length() for c in terms.values()) // _WORD)
        if any(m & self.ring.spare for m in terms):
            raise OutOfWork
        powers = self.ring.powers(lead)
        self.members.append(_Member(terms, lead, first, powers, tail, recipe, given))
        return len(self.members) - 1

    def _divisor(self, monomial: int) -> int | None:
        guard, high = self.ring.guard, monomial | self.ring.guard
        for index in self.live:
            if (high - self.members[index].lead) & guard == guard:
                return index
        return None

    def reduce(self, terms: Terms, steps: list[tuple[Fraction, int, int]] | None = None) -> Reduced:
        """What is left of a polynomial when the members are taken away as often as possible."""
        work, done, scale = dict(terms), dict[int, int](), 1
        steps = [] if steps is None else steps
        heap = [-m for m in work]
        heapify(heap)
        while heap:
            monomial = -heappop(heap)
            coefficient = work.pop(monomial, 0)
            if not coefficient:
                continue
            if monomial & self.ring.over:
                raise OutOfWork
            index = self._divisor(monomial)
            if index is None:
                done[monomial] = coefficient
                continue
            member = self.members[index]
            shift = monomial - member.lead
            shared = gcd(member.first, coefficient)
            up, take = member.first // shared, coefficient // shared
            if up < 0:
                up, take = -up, -take
            if up != 1:
                scale *= up
                for table in (work, done):
                    for m in table:
                        table[m] *= up
            size = 1 + (take.bit_length() + up.bit_length()) // _WORD
            products = size * (len(member.tail) + (len(work) if up != 1 else 0) + 1)
            self.work.spend(products + len(self.live) // _CHEAP)
            for m, c in member.tail:
                place = m + shift
                before = work.get(place)
                if before is None:
                    work[place] = -take * c
                    heappush(heap, -place)
                else:
                    after = before - take * c
                    if after:
                        work[place] = after
                    else:
                        del work[place]
            steps.append((Fraction(take, scale), shift, index))
        return done, scale, steps

    # --- simplification -------------------------------------------------------------------

    def _simplified(self, terms: Terms) -> tuple[Terms, int, list[tuple[Polynomial, int]]]:
        """``(p, c, divided)`` with ``terms = c * product of divided * p``."""
        content = gcd(*terms.values())
        if terms[max(terms)] < 0:
            content = -content
        if content != 1:
            terms = {m: c // content for m, c in terms.items()}
        divided: list[tuple[Polynomial, int]] = []
        terms = self._without_monomial(terms, divided)
        for factor, own in self._factors:
            times = 0
            while len(terms) > 1:
                less = self._quotient(terms, own)
                if less is None:
                    break
                terms, times = less, times + 1
            if times:
                divided.append((factor, times))
        if len(terms) == 2:
            terms = self._root(terms, divided)
        if len(terms) > 1 and (
            self._one_sided(terms)
            or (len(terms) <= MOST_TERMS and self._never(self.ring.polynomial(terms)))
        ):  # it is 0 and it cannot be
            divided.append((self.ring.polynomial(terms), 1))
            terms = {0: 1}
        return terms, content, divided

    def _one_sided(self, terms: Terms) -> bool:
        """Whether every term is positive, or every term negative."""
        seen = None
        for m, c in terms.items():
            up = c > 0
            for i, power in enumerate(self.ring.powers(m)):
                if not power or self._positive[i] or (self._nonzero[i] and power % 2 == 0):
                    continue
                if not self._negative[i]:
                    return False
                up = not up
            if seen is not None and up != seen:
                return False
            seen = up
        return True

    def _without_monomial(self, terms: Terms, divided: list[tuple[Polynomial, int]]) -> Terms:
        shared = [_FULL if known else 0 for known in self._nonzero]
        for m in terms:
            for i, power in enumerate(self.ring.powers(m)):
                if power < shared[i]:
                    shared[i] = power
            if not any(shared):
                return terms
        monomial = self.ring.packed(shared)
        divided += [
            (Polynomial({((n, 1),): 1}), p)
            for n, p in zip(self.ring.names, shared, strict=True)
            if p
        ]
        return {m - monomial: c for m, c in terms.items()}

    def _quotient(self, terms: Terms, by: Terms) -> Terms | None:
        lead = max(by)
        first, rest, out = by[lead], dict(terms), dict[int, int]()
        while rest:
            top = max(rest)
            if rest[top] % first or not self.ring.divides(lead, top):
                return None
            shift, take = top - lead, rest[top] // first
            out[shift] = take
            self.work.spend(len(by))
            for m, c in by.items():
                left = rest.get(m + shift, 0) - take * c
                if left:
                    rest[m + shift] = left
                else:
                    rest.pop(m + shift, None)
        return out

    def _root(self, terms: Terms, divided: list[tuple[Polynomial, int]]) -> Terms:
        """``u^k - v^k`` of positive things becomes ``u - v``; the rest of it is positive."""
        (one, a), (two, b) = sorted(terms.items(), reverse=True)
        if (a > 0) == (b > 0):
            return terms
        powers = [self.ring.powers(one), self.ring.powers(two)]
        if any(p and not self._positive[i] for own in powers for i, p in enumerate(own)):
            return terms
        shared = gcd(*powers[0], *powers[1])
        for k in range(shared, 1, -1):
            if shared % k:
                continue
            u, v = whole_root(abs(a), k), whole_root(abs(b), k)
            if u is None or v is None:
                continue
            first = self.ring.packed(p // k for p in powers[0])
            second = self.ring.packed(p // k for p in powers[1])
            rest: Terms = {}
            for i in range(k):  # u^(k-1) + u^(k-2) v + ... + v^(k-1)
                m = first * (k - 1 - i) + second * i
                rest[m] = rest.get(m, 0) + u ** (k - 1 - i) * v**i
            divided.append((self.ring.polynomial(rest), 1))
            return {first: u if a > 0 else -u, second: v if b > 0 else -v}
        return terms

    # --- Buchberger -----------------------------------------------------------------------

    def _enter(self, index: int) -> None:
        """Make a member live and list the pairs it brings (Gebauer and Moeller's criteria)."""
        ring, new = self.ring, self.members[index]
        if not any(new.powers):
            self.trivial = True
            self.live = [index]
            self._pairs = []
            return
        met = []
        for place, other in enumerate(self.live):
            theirs = self.members[other].powers
            joint = [max(a, b) for a, b in zip(new.powers, theirs, strict=True)]
            both = any(a and b for a, b in zip(new.powers, theirs, strict=True))
            met.append((sum(joint), both, -place, ring.packed(joint), other))
        kept: list[tuple[int, int, int]] = []
        smallest: list[int] = []  # only these can divide what comes later: the degree grows
        for degree, both, _, joint_, other in sorted(met):
            if not any(ring.divides(s, joint_) for s in smallest):
                smallest.append(joint_)
                if both:
                    kept.append((degree, joint_, other))
        self.work.spend((len(met) * (4 + len(smallest)) + len(self._pairs)) // _CHEAP)
        old = []
        for degree, joint_, i, j in self._pairs:
            if ring.divides(new.lead, joint_):
                first = [max(a, b) for a, b in zip(new.powers, self.members[i].powers, strict=True)]
                second = [
                    max(a, b) for a, b in zip(new.powers, self.members[j].powers, strict=True)
                ]
                if ring.packed(first) != joint_ and ring.packed(second) != joint_:
                    continue
            old.append((degree, joint_, i, j))
        old += [(degree, joint_, other, index) for degree, joint_, other in kept]
        heapify(old)
        self._pairs = old
        # a member that the new one shortens is taken in again
        self._start += [i for i in self.live if ring.divides(new.lead, self.members[i].lead)]
        self.live = [i for i in self.live if not ring.divides(new.lead, self.members[i].lead)]
        self.live.append(index)
        self.live.sort(key=lambda i: len(self.members[i].terms))

    def _new(self, done: Terms, scale: int, steps: list[tuple[Fraction, int, int]]) -> None:
        """A remainder that is not 0 is a new member; ``scale * f = steps + done`` and f = 0."""
        terms, content, divided = self._simplified(done)
        # content * divided * terms = done = -(steps) * scale
        parts = [(-c * scale, m, i) for c, m, i in steps]
        below = lcm(*(c.denominator for c, _, _ in parts))
        whole = [(int(c * below), m, i) for c, m, i in parts]
        self._enter(self._append(terms, Recipe(content * below, whole, divided)))

    def begin(self) -> None:
        """Take in the given polynomials, each reduced by the others."""
        while self._start and not self.trivial:
            index = self._start.pop(0)
            done, scale, steps = self.reduce(self.members[index].terms)
            if done:
                self._new(done, scale, [*steps, (Fraction(-1), 0, index)])

    def grow(self) -> bool:
        """One more consequence. ``False`` when there is none left: the basis is complete."""
        self.begin()
        if self.trivial or not self._pairs:
            return False
        _, joint, i, j = heappop(self._pairs)
        one, two = self.members[i], self.members[j]
        shared = gcd(one.first, two.first)
        a, b = two.first // shared, one.first // shared
        up, down = joint - one.lead, joint - two.lead
        self.work.spend(len(one.tail) + len(two.tail))
        terms = {m + up: c * a for m, c in one.tail}
        for m, c in two.tail:
            left = terms.get(m + down, 0) - c * b
            if left:
                terms[m + down] = left
            else:
                terms.pop(m + down, None)
        done, scale, steps = self.reduce(terms)
        if done:
            # a*x^up*one - b*x^down*two = terms, so 0 = terms - that
            self._new(done, scale, [*steps, (Fraction(-a), up, i), (Fraction(b), down, j)])
        return True

    def complete(self) -> None:
        while self.grow():
            pass

    # --- the way back ---------------------------------------------------------------------

    def explain(
        self, steps: Sequence[tuple[Fraction, int, int]]
    ) -> tuple[Fraction, dict[Polynomial, int], dict[int, Polynomial]]:
        """``(c, factor, multipliers)`` of a sum of ``c * monomial * member``.

        ``c * factor * sum = sum of multiplier i * given i``: the recipes are multiplied out, for
        the members that the sum needs.
        """
        below = lcm(*(c.denominator for c, _, _ in steps)) if steps else 1
        last = Recipe(below, [(int(c * below), m, i) for c, m, i in steps])
        needed, waiting = set[int](), [i for _, _, i in last.parts]
        while waiting:
            index = waiting.pop()
            if index in needed:
                continue
            needed.add(index)
            recipe = self.members[index].recipe
            if recipe is not None:
                waiting += [i for _, _, i in recipe.parts]
        known: dict[int, tuple[int, dict[Polynomial, int], dict[int, Terms]]] = {}
        for index in sorted(needed):
            member = self.members[index]
            if member.recipe is None:
                known[index] = (1, {}, {member.given: {0: self._scales[member.given]}})
            else:
                known[index] = self._multiplied(member.recipe, known)
        scale, factor, multipliers = self._multiplied(last, known)
        return (
            Fraction(scale),
            factor,
            {i: self.ring.polynomial(m) for i, m in multipliers.items() if m},
        )

    def _multiplied(
        self,
        recipe: Recipe,
        known: Mapping[int, tuple[int, dict[Polynomial, int], dict[int, Terms]]],
    ) -> tuple[int, dict[Polynomial, int], dict[int, Terms]]:
        used = [known[i] for _, _, i in recipe.parts]
        together = lcm(*(scale for scale, _, _ in used)) if used else 1
        factor: dict[Polynomial, int] = {}
        for _, own, _ in used:
            for f, p in own.items():
                factor[f] = max(factor.get(f, 0), p)
        out: dict[int, Terms] = {}
        for coefficient, shift, index in recipe.parts:
            scale, own, multipliers = known[index]
            extra: Terms = {shift: coefficient * (together // scale)}
            for f, p in factor.items():
                for _ in range(p - own.get(f, 0)):
                    extra = self.times(extra, self.ring.terms(f)[1])
            for given, multiplier in multipliers.items():
                table = out.setdefault(given, {})
                for m, c in self.times(multiplier, extra).items():
                    table[m] = table.get(m, 0) + c
        for f, p in recipe.divided:
            factor[f] = factor.get(f, 0) + p
        out = {g: {m: c for m, c in table.items() if c} for g, table in out.items()}
        scale = together * recipe.scale
        shared = gcd(scale, *(c for table in out.values() for c in table.values()))
        if scale < 0:
            shared = -shared
        if shared not in (0, 1):
            scale //= shared
            out = {g: {m: c // shared for m, c in table.items()} for g, table in out.items()}
        return scale, factor, out

    def times(self, one: Terms, two: Terms) -> Terms:
        self.work.spend(len(one) * len(two))
        out: Terms = {}
        for a, c in one.items():
            for b, d in two.items():
                out[a + b] = out.get(a + b, 0) + c * d
        if any(m & self.ring.spare for m in out):
            raise OutOfWork
        return out
