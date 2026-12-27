"""Quantities that stay constant while everything moves (ADR-0047).

Energy, angular momentum and the Jacobi constant are found, not guessed: take products of some
building blocks up to a degree, with unknown numbers in front, and ask when the rate of change of
the sum is 0 under the assumptions. That is a system of linear equations for the numbers. It is
written down at random states that satisfy the assumptions, modulo a prime, and every solution is
then proved like any other result.

The answer is complete for the products that were allowed. A quantity of that form that stays
constant has rate 0 at every state, so it is among the solutions; when each solution was proved,
there is no other one. Whatever stands in the way of that is said (:attr:`Found.doubts`).

The question is known and has been asked with numbers in floating point: Z. Liu, P. O. Sturm, S.
Bharadwaj, S. Silva and M. Tegmark, "Discovering New Interpretable Conservation Laws as Sparse
Invariants", arXiv:2305.19525.

An assumption that only drops a power is left out: what stays constant up to a small term can
drift far in a long time. So is one that holds at one moment.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement, islice
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.formulas import FUNCTIONS, Ratio
from ykn.theory.polynomials import Monomial, Number, Polynomial, name
from ykn.theory.proofs import Ground
from ykn.theory.samples import (
    PRIME,
    Samples,
    exponent_rows,
    exponents,
    fraction,
    kernel,
    null_space,
    value_at,
)
from ykn.theory.search import Answer, needed, prove, spared
from ykn.theory.signs import STRICT

__all__ = ["Conserved", "Found", "blocks", "conserved"]

MAX_PRODUCTS: Final = 6000


@dataclass(frozen=True, slots=True)
class Conserved:
    """An expression whose rate of change is 0 under the assumptions."""

    text: str
    answer: Answer


@dataclass(frozen=True, slots=True)
class Found:
    """What stays constant among sums of products of the building blocks."""

    blocks: tuple[str, ...]
    degree: int
    quantities: tuple[Conserved, ...]
    #: Why there may be other quantities of this form; empty when there is certainly none.
    doubts: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        return not self.doubts


def blocks(theory: Theory, names: Collection[str]) -> tuple[str, ...]:
    """Building blocks for a theory: its state, one over what it divides by, its constants."""
    ground = Ground(theory, names)
    own = [theory.assumptions[n].formula for n in ground.names if n in theory.assumptions]
    defined = {
        part.left.text
        for n in ground.names
        if n in theory.assumptions and theory.assumptions[n].basis == "definition"
        for _, part in theory.assumptions[n].formula.each
    }
    met = {n for f in own for n in f.about()}
    out: list[str] = []
    for quantity in theory.quantities.values():
        if quantity.varies and quantity.name not in defined:
            out.append(quantity.name)
            out += [quantity.name + "'"] * (quantity.name + "''" in met)
    under = {n for f in own for by in f.divides_by if len(by.terms) == 1 for n in by.names()}
    norms = {n for n in theory.reader.calls if n.startswith("norm(")}
    out += [f"1/{n}" for n in sorted(under) if theory.reader.changes(n) or n in norms]
    out += [q.name for q in theory.quantities.values() if not q.varies and q.name in met]
    return tuple(out)


def conserved(
    theory: Theory, names: Collection[str], of: Sequence[str] = (), degree: int = 2
) -> Found:
    """The sums of products of the blocks ``of``, up to a degree, that stay constant."""
    names = frozenset(names) - theory.dropping(names) - theory.momentary
    chosen = tuple(n for text in of for n in theory.reader.components(text))
    chosen = chosen or blocks(theory, names)
    values = [theory.expression(text) for text in chosen]
    rates = [_rate(theory, value) for value in values]
    ground = Ground(theory, names)
    about = {n for r in (*values, *rates) for n in r.top.names() | r.bottom().names()}
    zeros = [p.zero for p in needed(ground, 1, about)]
    signs = {n: ground.sign(name(n))[0] for n in about | {n for z in zeros for n in z.names()}}
    under = {n: "nonzero" for r in (*values, *rates) for f, _ in r.below for n in f.names()}
    signs |= {n: s for n, s in under.items() if signs.get(n) not in STRICT}
    samples = Samples(zeros, about, signs)
    if not samples.found:
        return Found(chosen, degree, (), ("no state was found that satisfies the assumptions",))
    out: list[Conserved] = []
    doubts: dict[str, None] = {}
    for combination in _solutions(samples, values, rates, degree, doubts):
        if not any(rates[i].top for product in combination for i in product):
            continue  # made of constants
        text = _written(chosen, combination)
        goal = theory.read(f"({text})' = 0")
        answer = prove(theory, names, goal)
        if answer:
            out.append(Conserved(text, spared(theory, names, goal, answer)))
        else:
            doubts[f"no derivation was found for {text}"] = None
    return Found(chosen, degree, tuple(out), tuple(doubts))


def _rate(theory: Theory, value: Ratio) -> Ratio:
    return theory.expression(f"({value})'")


_Product = tuple[int, ...]
_Weight = tuple[Fraction, ...]


@dataclass(frozen=True, slots=True)
class _Solution:
    """A combination of products with rate 0, its weight and the length of its longest product."""

    numbers: dict[_Product, int]
    weight: _Weight
    size: int


def _solutions(
    samples: Samples,
    values: Sequence[Ratio],
    rates: Sequence[Ratio],
    degree: int,
    doubts: dict[str, None],
) -> Iterator[dict[_Product, Fraction]]:
    """Combinations of products with rate 0 that no earlier ones give, simple ones first."""
    weights = _weights(samples, values, rates)
    known: list[_Solution] = []
    classes: dict[_Weight, list[_Product]] = {}
    products = list(
        islice(
            (
                product
                for total in range(1, degree + 1)
                for product in combinations_with_replacement(range(len(values)), total)
            ),
            MAX_PRODUCTS + 1,
        )
    )
    if len(products) > MAX_PRODUCTS:
        products.pop()
        doubts[f"only the first {MAX_PRODUCTS} products were looked at"] = None
    for product in products:
        weight = tuple(sum((w[i] for i in product), Fraction(0)) for w in weights)
        classes.setdefault(weight, []).append(product)
    for total in range(1, degree + 1):
        for weight, own in sorted(classes.items(), key=lambda c: (len(c[1]), c[0])):
            within = [p for p in own if len(p) <= total]
            if not within or len(within[-1]) < total:
                continue
            earlier = _given(known, weight, total)
            count = max(len(within), len(earlier)) + len(within) + 3
            if not samples.more(count):
                doubts["too few states were found that satisfy the assumptions"] = None
                return
            points = samples.points[:count]
            at = [[_at(v, p) for v in values] for p in points]
            change = [[_at(r, p) for r in rates] for p in points]
            # products that are the same function under the assumptions are listed once
            table = [[_product(a, product) for product in within] for a in at]
            free = _independent(table, len(within))
            rows = [
                [_change(a, c, within[i]) for i in free] for a, c in zip(at, change, strict=True)
            ]
            columns = [
                [
                    _all([sum(v * _product(a, m) for m, v in k.numbers.items()) for k in given])
                    for a in at
                ]
                for given in earlier
            ]
            narrow = [[row[i] for i in free] for row in table]
            for vector in _new(kernel(rows, len(free)), columns, narrow):
                numbers = [fraction(v) for v in vector]
                kept = {within[i]: v for i, v in zip(free, vector, strict=True) if v}
                known.append(_Solution(kept, weight, total))
                if None in numbers:
                    doubts["a combination has numbers in it that are too long to read"] = None
                    continue
                yield {
                    within[i]: n for i, n in zip(free, numbers, strict=True) if n is not None and n
                }


def _weights(
    samples: Samples, values: Sequence[Ratio], rates: Sequence[Ratio]
) -> list[list[Fraction]]:
    """How each block changes under the scalings that the equations and all rates follow.

    Such a scaling multiplies every quantity by a power of one number and time by another. The
    rate of a product then scales as the product does, over time. So products that scale
    differently cannot make up for each other, and each kind is looked at alone. That a block
    scales as its rate does is asked for: ``log(m)`` cannot scale, because its rate is ``m'/m``.
    """
    names = [*samples.names, "1/time"]
    clock = [Fraction(n == "1/time") for n in names]
    rows = exponent_rows(samples.equations, names)
    place = {n: i for i, n in enumerate(names)}
    for quantity in samples.names:
        if quantity.endswith("'") and quantity[:-1] in place:
            row = [-c for c in clock]
            row[place[quantity]] += 1
            row[place[quantity[:-1]]] -= 1
            rows.append(row)
    blocks_ = []
    for value, rate in zip(values, rates, strict=True):
        own = _pairs(value, names)
        blocks_.append(own[0])
        rows += [_less(row, own[0]) for row in own[1:]]
        if rate.top:
            rows += [_less(row, own[0], clock) for row in _pairs(rate, names)]
    return [
        [sum((a * b for a, b in zip(scaling, own, strict=True)), Fraction(0)) for own in blocks_]
        for scaling in null_space(rows, len(names))
    ]


def _pairs(value: Ratio, names: Sequence[str]) -> list[list[Fraction]]:
    """The powers of the names in each term above, less those in each term below."""
    above, below = exponents(value.top, names), exponents(value.bottom(), names)
    return [_less(a, b) for a in above for b in below]


def _less(row: Sequence[Fraction], *others: Sequence[Fraction]) -> list[Fraction]:
    return [a - sum(rest) for a, *rest in zip(row, *others, strict=True)]


def _all(numbers: Sequence[int]) -> int:
    out = 1
    for number in numbers:
        out = out * number % PRIME
    return out


def _at(value: Ratio, point: dict[str, int]) -> int:
    return value_at(value.top, point) * pow(value_at(value.bottom(), point), -1, PRIME) % PRIME


def _product(values: Sequence[int], product: _Product) -> int:
    out = 1
    for i in product:
        out = out * values[i] % PRIME
    return out


def _change(values: Sequence[int], rates: Sequence[int], product: _Product) -> int:
    """The rate of change of a product: each factor changes in turn."""
    total = 0
    for place, i in enumerate(product):
        rest = product[:place] + product[place + 1 :]
        total += rates[i] * _product(values, rest)
    return total % PRIME


def _independent(table: Sequence[Sequence[int]], width: int) -> list[int]:
    """The columns that are no combination of columns before them."""
    dependent = {max(i for i, v in enumerate(vector) if v) for vector in kernel(table, width)}
    return [i for i in range(width) if i not in dependent]


def _given(known: Sequence[_Solution], weight: _Weight, most: int) -> list[list[_Solution]]:
    """The products of earlier solutions that belong to a class."""
    zero = tuple(Fraction(0) for _ in weight)
    out: list[list[_Solution]] = [[]] if weight == zero else []
    layer: list[tuple[list[_Solution], int, _Weight, int]] = [([], 0, zero, 0)]
    while layer:
        following = []
        for given, size, total, start in layer:
            for i in range(start, len(known)):
                own = known[i]
                if size + own.size > most:
                    continue
                both = tuple(a + b for a, b in zip(total, own.weight, strict=True))
                following.append(([*given, own], size + own.size, both, i))
                if both == weight:
                    out.append([*given, own])
        layer = following
    return out


def _new(
    solutions: Sequence[Sequence[int]],
    earlier: Sequence[Sequence[int]],
    table: Sequence[Sequence[int]],
) -> Iterator[list[int]]:
    """The solutions that are no combination of the earlier ones, whose values are given."""
    columns = [list(c) for c in earlier]
    for vector in solutions:
        column = [sum(v * w for v, w in zip(vector, row, strict=True)) % PRIME for row in table]
        rows = [list(r) for r in zip(*columns, column, strict=True)]
        if any(k[-1] for k in kernel(rows, len(columns) + 1)):
            continue
        columns.append(column)
        lead = next(v for v in vector if v)
        scale = pow(lead, -1, PRIME)
        yield [v * scale % PRIME for v in vector]


def _alone(text: str) -> bool:
    """Whether a block can stand in a product as it is: a name, or a function of something."""
    if text.replace("'", "").replace(".", "").isidentifier():
        return True
    function, _, inside = text.partition("(")
    if function not in (*FUNCTIONS, "norm") or not inside.endswith(")"):
        return False
    depth = 0
    for letter in inside[:-1]:
        depth += (letter == "(") - (letter == ")")
        if depth < 0:  # the first bracket was closed before the end: log(a) + log(b)
            return False
    return True


def _written(blocks_: Sequence[str], combination: dict[_Product, Fraction]) -> str:
    """The sum as a formula in the blocks."""
    places = {f"b{i}": text for i, text in enumerate(blocks_)}
    terms: dict[Monomial, Number] = {}
    for product, number in combination.items():
        powers: dict[str, int] = {}
        for i in product:
            powers[f"b{i}"] = powers.get(f"b{i}", 0) + 1
        terms[tuple(sorted(powers.items()))] = number
    _, plain = Polynomial(terms).primitive()
    out = ""
    for monomial, coefficient in plain.ordered():
        number = Fraction(coefficient)
        size = abs(number)
        up: list[str] = []
        down: list[str] = []
        for key, power in monomial:
            text = places[key]
            under = text.removeprefix("1/")
            word = under if _alone(under) else f"({under})"
            (down if text != under else up).append(word + (f"^{power}" if power > 1 else ""))
        top = "*".join([str(size)] * (size != 1 or not up) + up)
        term = top + "".join(f"/{d}" for d in down)
        sign = "-" if number < 0 else "+"
        out += f" {sign} {term}" if out else ("-" if sign == "-" else "") + term
    return out
