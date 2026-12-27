"""What a field does not lose: densities and how they flow (ADR-0054).

A quantity that is spread over the place is conserved when a volume loses only what flows through
its surface: ``rho' + div(J) = 0``. For ``u' = -6*u*u_x - u_xxx`` such densities are ``u``, ``u^2``
and ``u^3 - u_x^2/2``. They are found together with their flow: sums of products with unknown
numbers in front stand for both, and at random points where the assumptions hold, modulo a prime,
the equation is a linear one for these numbers. Every solution is then proved like any other
result.

Constants such as ``eps`` and ``mu`` are no factors of the products. The numbers in front depend on
them: how, is seen when one constant after the other is doubled.

A density that is a divergence itself says nothing: what a volume has of it is seen at its surface,
whatever the assumptions are. Those are left out.

The question and other ways to answer it: W. Hereman, P. J. Adams, H. L. Eklund, M. S. Hickman and
B. M. Herbst, "Direct Methods and Symbolic Software for Conservation Laws of Nonlinear Equations",
arXiv:0803.0083.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement
from random import Random
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.formulas import Formula
from ykn.theory.jets import jets
from ykn.theory.polynomials import Monomial, Polynomial, name
from ykn.theory.proofs import Ground
from ykn.theory.samples import PRIME, Samples, fraction, kernel, null_space, value_at
from ykn.theory.search import Answer, needed, prove, spared

__all__ = ["Currents", "Density", "currents"]

#: Most products of one kind, for a density and its flow together.
MAX_UNKNOWN: Final = 420
#: Most products that are formed at all.
_MAX_PRODUCTS: Final = 20_000
#: How many more points than unknown numbers are looked at.
_SURE: Final = 6
#: Powers of a constant that are recognized.
_POWERS: Final = range(-8, 9)

Row = list[int]


@dataclass(frozen=True, slots=True)
class Density:
    """Something that is not lost, and what of it flows along each direction."""

    text: str
    flow: Mapping[str, str]
    #: ``(density)' + d(flow along x, x) + ... = 0``
    formula: Formula
    answer: Answer


@dataclass(frozen=True, slots=True)
class Currents:
    """The densities among sums of products of the building blocks."""

    blocks: tuple[str, ...]
    degree: int
    densities: tuple[Density, ...]
    #: What the flows are made of, and up to which degree. One that is not has not been found.
    flowing: tuple[str, ...]
    most: int
    #: What else was left out.
    doubts: tuple[str, ...] = ()


def currents(
    theory: Theory, names: Collection[str], of: Sequence[str] = (), degree: int = 2
) -> Currents:
    """The densities up to a degree in the blocks ``of`` that are conserved."""
    names = frozenset(names) - theory.dropping(names) - theory.momentary
    return _Search(theory, names, of, degree).run()


@dataclass(slots=True)
class _Solution:
    """The numbers of a density and of its flow, for one choice of the constants."""

    lead: Monomial
    density: dict[Monomial, int]
    flow: dict[str, dict[Monomial, int]]


class _Search:
    def __init__(
        self, theory: Theory, names: frozenset[str], of: Sequence[str], degree: int
    ) -> None:
        self.theory, self.names, self.degree = theory, names, degree
        self.reader = reader = theory.reader
        self.ground = Ground(theory, names)
        self.equations = [p.zero for p in self.ground.premises.values() if p.origin is not None]
        self.directions = sorted(reader.directions) or ["x"]
        chosen = [n for text in of for n in reader.components(text)]
        self.blocks = tuple(chosen or self._state())
        bases = {reader.parted(n)[0] for n in self.blocks}
        met = {n for e in self.equations for n in e.names()}
        most = max((len(reader.parted(n)[1]) for n in met), default=0)
        order = max(len(reader.parted(n)[1]) for n in self.blocks) + max(most - 1, 0)
        others = {reader.parted(n)[0] for n in met} & reader.fields - self._defined()
        self.flowing = self._changed(sorted(bases | others), order)
        self.flowing += [n for n in self.blocks if n not in self.flowing]
        self.constants = sorted(
            q.name
            for q in theory.quantities.values()
            if not (q.varies or q.time or q.place or q.name in self._defined())
            and q.name in met | set(self.blocks)
        )
        # u' = u^2*u_x puts two more factors into the rate of a product, and so into its flow
        self.most = degree + max((self._degree(e) for e in self.equations), default=1) - 1
        self.doubts: dict[str, None] = {}

    def _defined(self) -> set[str]:
        """What a definition gives: it is made of the other quantities."""
        own = [a for n, a in self.theory.assumptions.items() if n in self.names]
        return {
            part.left.text for a in own if a.basis == "definition" for _, part in a.formula.each
        }

    def _state(self) -> list[str]:
        """The fields, with their rates where the equations are about how these change."""
        met = {n for e in self.equations for n in e.names()}
        out = []
        for own in self.theory.quantities.values():
            if own.field and own.name in {self.reader.parted(n)[0] for n in met} - self._defined():
                out += [own.name] + [own.name + "'"] * (own.name + "''" in met)
        if len(self.directions) == 1:
            out += [f"{n}_{self.directions[0]}" for n in out if not n.endswith("'")]
        return out

    def _changed(self, bases: Iterable[str], order: int) -> list[str]:
        """Quantities with their changes along the directions, up to so many."""
        out = []
        for base in bases:
            if base not in self.reader.fields:
                out.append(base)
                continue
            for total in range(order + 1):
                for along in combinations_with_replacement(self.directions, total):
                    out.append(self.reader.changed(base, "".join(along), 0))
        return out

    def _degree(self, equation: Polynomial) -> int:
        """The most fields that are multiplied, once a common factor is divided away."""
        varying = self.reader.varying
        sizes = [
            sum(p for n, p in m if self.reader.parted(n)[0] in varying) for m in equation.terms
        ]
        return max(sizes, default=0) - (min(sizes, default=1) - 1 if min(sizes, default=1) else 0)

    # --- products and their kinds ---------------------------------------------------------------

    def _scalings(self) -> list[dict[str, Fraction]]:
        """The ways to scale fields, time and place that keep the equations, and all constants."""
        reader = self.reader
        bases = sorted(
            {reader.parted(n)[0] for e in self.equations for n in e.names()}
            | {reader.parted(n)[0] for n in (*self.blocks, *self.flowing)}
        )
        names = [*bases, "'", *self.directions]
        place = {n: i for i, n in enumerate(names)}

        def row(monomial: Monomial) -> list[Fraction]:
            out = [Fraction(0)] * len(names)
            for quantity, power in monomial:
                base, along, times = reader.parted(quantity)
                out[place[base]] += power
                out[place["'"]] += power * times
                for axis in along:
                    out[place[axis]] += power
            return out

        rows = [[Fraction(int(n == own)) for n in names] for own in self.constants]
        rows += [[Fraction(int(n == own)) for n in names] for own in reader.calls if own in place]
        for equation in self.equations:
            first, *others = map(row, equation.terms)
            rows += [[a - b for a, b in zip(o, first, strict=True)] for o in others]
        return [dict(zip(names, own, strict=True)) for own in null_space(rows, len(names))]

    def _weight(self, monomial: Monomial, extra: str) -> tuple[Fraction, ...]:
        """How a product scales, with a rate of change or a change along a direction on top."""
        out = []
        for scaling in self.scalings:
            total = scaling[extra]
            for quantity, power in monomial:
                base, along, times = self.reader.parted(quantity)
                total += power * (scaling[base] + times * scaling["'"])
                total += power * sum((scaling[axis] for axis in along), Fraction(0))
            out.append(total)
        return tuple(out)

    def _products(self, blocks: Sequence[str], degree: int) -> list[Monomial]:
        out: list[Monomial] = []
        for total in range(1, degree + 1):
            for chosen in combinations_with_replacement(blocks, total):
                if len(out) == _MAX_PRODUCTS:
                    self.doubts[f"only the first {_MAX_PRODUCTS} products were looked at"] = None
                    return out
                powers: dict[str, int] = {}
                for quantity in chosen:
                    powers[quantity] = powers.get(quantity, 0) + 1
                out.append(tuple(sorted(powers.items())))
        return out

    # --- points ---------------------------------------------------------------------------------

    def _samples(self, given: Mapping[str, int]) -> Samples:
        """Points at which the assumptions hold, all with the same constants."""
        about = set[str]()
        for block in self.blocks:
            about |= self._rate(((block, 1),), "").names()
        for block in self.flowing:
            for axis in self.directions:
                about |= self._rate(((block, 1),), axis).names()
        about |= {*self.blocks, *self.flowing, *self.constants}
        order = max(len(self.reader.parted(n)[1]) for n in self.blocks)
        premises = needed(self.ground, order, about)
        signs = {n: self.ground.sign(name(n))[0] for n in sorted(about)}
        return Samples(
            [p.zero for p in premises],
            about,
            signs,
            jets=jets(self.ground, premises),
            given=given,
        )

    def _rate(self, monomial: Monomial, along: str) -> Polynomial:
        key = (monomial, along)
        if key not in self._rates:
            value, _, _ = self.reader.rate(Polynomial({monomial: 1}), along)
            self._rates[key] = value.top
        return self._rates[key]

    # --- the search -----------------------------------------------------------------------------

    def run(self) -> Currents:
        self._rates: dict[tuple[Monomial, str], Polynomial] = {}
        self.scalings = self._scalings()
        kinds: dict[tuple[Fraction, ...], list[Monomial]] = {}
        for product in self._products(self.blocks, self.degree):
            if any(self.reader.parted(n)[0] in self.reader.fields for n, _ in product):
                kinds.setdefault(self._weight(product, "'"), []).append(product)
        flows: dict[tuple[Fraction, ...], list[tuple[str, Monomial]]] = {}
        for product in self._products(self.flowing, self.most):
            for axis in self.directions:
                flows.setdefault(self._weight(product, axis), []).append((axis, product))
        random = Random(54)
        first = {n: random.randrange(2, PRIME) for n in self.constants}
        choices = [first] + [{**first, n: 2 * first[n] % PRIME} for n in self.constants]
        points = [self._samples(given) for given in choices]
        if not all(samples.found for samples in points):
            return self._found([], "no point was found at which the assumptions hold")
        densities: list[tuple[tuple[int, int, int], Density]] = []
        for weight, products in sorted(kinds.items(), key=lambda kind: (len(kind[1]), kind[0])):
            # of several flows for a density the one with the lowest changes is found
            own = sorted(flows.get(weight, []), key=lambda flow: (self._cost(flow[1]), flow))
            if len(products) + len(own) > MAX_UNKNOWN:
                self.doubts[f"more than {MAX_UNKNOWN} products of one kind were left out"] = None
                continue
            each = [self._solved(samples, products, own) for samples in points]
            if None in each:
                self.doubts["too few points were found at which the assumptions hold"] = None
                continue
            for solutions in zip(*(s for s in each if s is not None), strict=False):
                density = self._density(solutions, choices)
                if density is not None:
                    densities.append((max(map(self._cost, solutions[0].density)), density))
        densities.sort(key=lambda own: own[0])  # plain ones first
        return self._found(density for _, density in densities)

    def _found(self, densities: Iterable[Density], doubt: str = "") -> Currents:
        doubts = [doubt] if doubt else list(self.doubts)
        return Currents(
            self.blocks, self.degree, tuple(densities), tuple(self.flowing), self.most, (*doubts,)
        )

    def _solved(
        self, samples: Samples, products: Sequence[Monomial], flows: Sequence[tuple[str, Monomial]]
    ) -> list[_Solution] | None:
        """The densities of one kind, each with a flow, for the constants of the samples."""
        count = len(products) + len(flows) + _SURE
        if not samples.more(count):
            return None
        points = samples.points[:count]
        own = [Polynomial({m: 1}) for m in products]
        # products that are 0 or the same under the assumptions are looked at once
        table = [[value_at(p, point) for p in own] for point in points]
        dependent = {max(i for i, v in enumerate(k) if v) for k in kernel(table, len(own))}
        free = [i for i in range(len(own)) if i not in dependent]
        rates = [self._rate(products[i], "") for i in free]
        spread = [self._rate(product, axis) for axis, product in flows]
        rows = [[value_at(p, point) for p in (*spread, *rates)] for point in points]
        known = [list(row) for row in self._divergences([products[i] for i in free])]
        vectors = kernel(rows, len(flows) + len(free))
        out = []
        for vector in self._simplest(vectors, [products[i] for i in free]):
            numbers = vector[len(flows) :]
            if _dependent(known, numbers):
                continue
            known.append(numbers)
            density = {products[i]: v for i, v in zip(free, numbers, strict=True) if v}
            lead = max(density, key=lambda m: (sum(p for _, p in m), m))
            scale = pow(density[lead], -1, PRIME)
            flow: dict[str, dict[Monomial, int]] = {axis: {} for axis in self.directions}
            for (axis, product), v in zip(flows, vector[: len(flows)], strict=True):
                if v:
                    flow[axis][product] = v * scale % PRIME
            out.append(_Solution(lead, {m: v * scale % PRIME for m, v in density.items()}, flow))
        return out

    def _simplest(self, vectors: Sequence[Row], products: Sequence[Monomial]) -> list[Row]:
        """The same solutions with as few high changes as possible, plain ones first.

        ``u^3 + u*u_xx/2`` and ``u^3 - u_x^2/2`` differ by a divergence; the second one is meant.
        """

        start = len(vectors[0]) - len(products) if vectors else 0
        left = [list(v) for v in vectors]
        done: list[Row] = []
        for i in sorted(range(len(products)), key=lambda i: self._cost(products[i]), reverse=True):
            place = start + i
            pivot = next((v for v in left if v[place]), None)
            if pivot is None:
                continue
            left = [v for v in left if v is not pivot]
            scale = pow(pivot[place], -1, PRIME)
            pivot = [v * scale % PRIME for v in pivot]
            left = [_less(v, pivot, place) for v in left]
            done = [*(_less(v, pivot, place) for v in done), pivot]
        plain = {tuple(v): self._leading(v[start:], products) for v in done}
        return sorted(done, key=lambda v: plain[tuple(v)])

    def _leading(
        self, numbers: Sequence[int], products: Sequence[Monomial]
    ) -> tuple[tuple[int, int, int], Monomial]:
        """The product with the highest changes that a density has."""
        own = [m for m, v in zip(products, numbers, strict=True) if v]
        return max((self._cost(m), m) for m in own)

    def _cost(self, monomial: Monomial) -> tuple[int, int, int]:
        """How high the changes in a product are."""
        each = [(self.reader.parted(n), p) for n, p in monomial]
        changes = [len(along) + times for (_, along, times), _ in each]
        total = sum(c * p for c, (_, p) in zip(changes, each, strict=True))
        return max(changes, default=0), total, sum(p for _, p in monomial)

    def _divergences(self, products: Sequence[Monomial]) -> list[Row]:
        """The densities that are the divergence of something, whatever the assumptions are."""
        candidates = self._products(self.flowing, self.degree)
        kinds = {self._plain_weight(m) for m in products}
        parts = [
            self._rate(product, axis)
            for product in candidates
            for axis in self.directions
            if self._weight(product, axis) in kinds
        ]
        terms = sorted({m for p in parts for m in p.terms} | set(products))
        if not parts:
            return []
        # a combination of the products that is one of the divergences, term by term
        rows = [
            [int(product == m) for product in products]
            + [-_residue(p.terms.get(m, 0)) % PRIME for p in parts]
            for m in terms
        ]
        return [v[: len(products)] for v in kernel(rows, len(products) + len(parts))]

    def _plain_weight(self, monomial: Monomial) -> tuple[Fraction, ...]:
        clock = [scaling["'"] for scaling in self.scalings]
        return tuple(a - b for a, b in zip(self._weight(monomial, "'"), clock, strict=True))

    # --- from numbers modulo a prime to a formula -------------------------------------------------

    def _density(
        self, solutions: Sequence[_Solution], choices: Sequence[Mapping[str, int]]
    ) -> Density | None:
        """The density behind the numbers that belong to each choice of the constants."""
        first = solutions[0]
        parts = [first.density, *(first.flow[axis] for axis in self.directions)]
        others = [
            [own.density, *(own.flow[axis] for axis in self.directions)] for own in solutions[1:]
        ]
        sums: list[list[tuple[Monomial, Fraction, dict[str, int]]]] = []
        for k, part in enumerate(parts):
            terms: list[tuple[Monomial, Fraction, dict[str, int]]] = []
            for monomial, value in part.items():
                found = self._constant(value, [o[k].get(monomial, 0) for o in others], choices[0])
                if found is None:
                    said = "the numbers of a density depend on the constants in an unusual way"
                    self.doubts[said] = None
                    return None
                terms.append((monomial, *found))
            sums.append(terms)
        # eps*mu*E^2 + B^2 and not E^2 + B^2/eps/mu
        for constant in self.constants:
            least = min(powers.get(constant, 0) for _, _, powers in sums[0])
            for _, _, powers in (term for terms in sums for term in terms):
                powers[constant] = powers.get(constant, 0) - least
        texts = [_written(terms) for terms in sums]
        whole = f"({texts[0]})'" + "".join(
            f" + d({text}, {axis})"
            for axis, text in zip(self.directions, texts[1:], strict=True)
            if text != "0"
        )
        formula = self.theory.read(f"{whole} = 0")
        answer = prove(self.theory, self.names, formula)
        if not answer:
            self.doubts[f"no derivation was found for {texts[0]}"] = None
            return None
        flow = dict(zip(self.directions, texts[1:], strict=True))
        return Density(texts[0], flow, formula, spared(self.theory, self.names, formula, answer))

    def _constant(
        self, value: int, others: Sequence[int], given: Mapping[str, int]
    ) -> tuple[Fraction, dict[str, int]] | None:
        """A number with the powers of the constants in it, from its values for twice each one."""
        powers = {}
        for constant, other in zip(self.constants, others, strict=True):
            ratio = other * pow(value, -1, PRIME) % PRIME
            power = next((k for k in _POWERS if pow(2, k, PRIME) == ratio), None)
            if power is None:
                return None
            if power:
                powers[constant] = power
        for constant, power in powers.items():
            value = value * pow(given[constant], -power, PRIME) % PRIME
        number = fraction(value)
        return None if number is None else (number, powers)


def _residue(value: Fraction | int) -> int:
    return value.numerator * pow(value.denominator, -1, PRIME) % PRIME


def _less(vector: Row, pivot: Row, place: int) -> Row:
    """A vector without the part of the pivot in it."""
    times = vector[place]
    if not times:
        return vector
    return [(a - times * b) % PRIME for a, b in zip(vector, pivot, strict=True)]


def _dependent(rows: Sequence[Row], vector: Row) -> bool:
    """Whether a vector is a sum of multiples of others."""
    columns = [list(c) for c in zip(*rows, vector, strict=True)]
    return any(k[-1] for k in kernel(columns, len(rows) + 1))


def _written(terms: Iterable[tuple[Monomial, Fraction, Mapping[str, int]]]) -> str:
    """A sum with constants in front of its products, and below them."""
    out = ""
    order = sorted(terms, key=lambda t: (-sum(p for _, p in t[0]), t[0]))
    for monomial, number, powers in order:
        up = [f"{c}^{p}" if p > 1 else c for c, p in powers.items() if p > 0]
        down = [f"{c}^{-p}" if p < -1 else c for c, p in powers.items() if p < 0]
        up += [f"{n}^{p}" if p > 1 else n for n, p in monomial]
        size = abs(number)
        top = [str(size)] if size != 1 or not up else []
        under = "*".join(down)
        text = "*".join(top + up) + (
            f"/({under})" if len(down) > 1 else f"/{under}" if down else ""
        )
        sign = "-" if number < 0 else "+"
        out += f" {sign} {text}" if out else ("-" if number < 0 else "") + text
    return out or "0"
