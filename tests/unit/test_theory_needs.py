"""What a result needs, and what a wrong assumption does to it (ADR-0045).

The correction of a result is claimed to be exact whatever the values are. So it is tried on
random numbers that satisfy none of the assumptions, with Python's own arithmetic.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest

from ykn.reporting.theory import ASKED, Study, what_it_needs
from ykn.theory.document import Theory, load, loads
from ykn.theory.expansions import Kept
from ykn.theory.needs import (
    MAX_WAYS,
    Decider,
    Frontier,
    corrections,
    distance,
    frontier,
    replaced,
    shortened,
    sum_outside,
    written,
)
from ykn.theory.polynomials import ONE, ZERO, Polynomial, constant, name
from ykn.theory.proofs import Ground, Used
from ykn.theory.search import Answer, derive, prove

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"


def by_python(text: str, values: dict[str, Fraction]) -> Fraction:
    """The value of an expression without functions; ``x'`` is a value of its own."""
    source = re.sub(r"(?<![\w.])(\d+\.?\d*)", r"_n('\1')", text.replace("'", "_r"))
    source = re.sub(r"\^_n\('(\d+)'\)", r"**\1", source)
    return Fraction(eval(source, {"_n": Fraction}, values))


def apart(text: str, values: dict[str, Fraction]) -> Fraction:
    left, right = text.split("=")
    return by_python(left, values) - by_python(right, values)


def numbers(theory: Theory, seed: int) -> dict[str, Fraction]:
    """Random values that satisfy nothing in particular, but what defines a quantity."""
    rng = random.Random(seed)
    values = {n: Fraction(rng.randint(1, 9), rng.randint(1, 4)) for n in theory.quantities}
    for own in theory.assumptions.values():
        if own.basis == "definition" and not theory.reader.calls.keys() & own.formula.zero.names():
            left, right = own.formula.text.split("=")
            values[left.strip()] = by_python(right, values)
    return values


@pytest.mark.parametrize(
    ("file", "result"),
    [("two_bodies", "balance"), ("two_bodies", "kepler"), ("near_circle", "advance")],
)
def test_the_correction_is_exact_whatever_the_values_are(file: str, result: str) -> None:
    study = Study(load(EXAMPLES / f"{file}.theory.toml"))
    theory = study.theory
    ground, answer = study.shortest(result, study.frontier(result).ways[0])
    assert answer.proof is not None
    off = corrections(ground, answer.proof)
    assert {c.key for c in off} == set(study.frontier(result).ways[0])
    broken: set[str] = set()
    for seed in range(12):
        values = numbers(theory, seed)
        total = Fraction(0)
        for own in off:
            size = apart(theory.assumptions[own.key].formula.text, values)
            broken |= {own.key} if size else set()
            total += by_python(written(own.factor), values) * size
        assert apart(theory.results[result].formula.text, values) == total
    assert broken == {c.key for c in off}  # none of the assumptions holds for these numbers
    # the same in one formula, with a name for what each assumption is off by
    values = numbers(theory, 99)
    for own in off:
        values[f"delta_{own.key}"] = apart(theory.assumptions[own.key].formula.text, values)
    whole = by_python(distance(theory, off), values)
    assert whole == apart(theory.results[result].formula.text, values)


@pytest.mark.parametrize(
    ("file", "result"),
    [("two_bodies", "kepler"), ("near_circle", "advance"), ("near_circle", "frequency")],
)
def test_the_shorter_words_for_a_correction_mean_the_same(file: str, result: str) -> None:
    study = Study(load(EXAMPLES / f"{file}.theory.toml"))
    ground, answer = study.shortest(result, study.frontier(result).ways[0])
    assert answer.proof is not None
    off = corrections(ground, answer.proof)
    short = shortened(ground, off)
    assert [c.key for c in short] == [c.key for c in off]
    for own, other in zip(off, short, strict=True):
        texts = written(own.factor), written(other.factor)
        assert len(texts[1]) <= len(texts[0])
        for seed in range(8):
            values = numbers(study.theory, seed)
            assert by_python(texts[0], values) == by_python(texts[1], values)
    if result == "advance":  # P^3 - 3*P^2*n + 4*P*n^2 - 2*n^3 with P = n - k
        assert "R^4*k*(k^2 + n^2)" in written({c.key: c for c in short}["flat"].factor)


PLANE = """
schema = "ykn-theory/1"
title = "t"
[quantities]
x = { varies = true }
y = { varies = true }
u = { varies = true }
v = { varies = true }
k = { sign = "positive" }
b = {}
[assumptions.speed_x]
says = "u = x'"
basis = "definition"
[assumptions.speed_y]
says = "v = y'"
basis = "definition"
[assumptions.push_x]
says = "u' = -k*x"
basis = "law"
[assumptions.push_y]
says = "v' = -k*y"
basis = "law"
[assumptions.across_x]
says = "u' = -k*x + b*v"
basis = "condition"
instead_of = "push_x"
[assumptions.across_y]
says = "v' = -k*y - b*u"
basis = "condition"
instead_of = "push_y"
[results.energy]
says = "(u^2 + v^2 + k*(x^2 + y^2))' = 0"
"""


def test_the_weakest_condition_shows_a_wider_result() -> None:
    """The energy is kept exactly when ``u*dx + v*dy = 0``: with every force across the motion.

    Neither of the two changed equations gives the result alone; both together do.
    """
    study = Study(loads(PLANE))
    payload, lines = what_it_needs(study, "energy")
    assert payload["holds_where_zero"] == "2*u*delta_push_x + 2*v*delta_push_y"
    assert any("it holds exactly when this is 0" in line for line in lines)
    theory = study.theory
    goal = theory.results["energy"].formula
    fixed = ["speed_x", "speed_y"]
    assert derive(theory, [*fixed, "across_x", "push_y"], goal).verdict == "fails"
    assert derive(theory, [*fixed, "push_x", "across_y"], goal).verdict == "fails"
    assert derive(theory, [*fixed, "across_x", "across_y"], goal)


SPRING = """
schema = "ykn-theory/1"
title = "t"
[quantities]
x = { varies = true }
v = { varies = true }
F = { varies = true }
E = { varies = true }
D = { varies = true }
k = { sign = "positive" }
m = { sign = "positive" }
c = {}
[assumptions.speed]
says = "v = x'"
basis = "definition"
[assumptions.energy]
says = "E = m*v^2/2 + k*x^2/2"
basis = "definition"
[assumptions.newton]
says = "m*v' = F"
basis = "law"
[assumptions.spring]
says = "F = -k*x"
basis = "idealization"
[assumptions.friction]
says = "F = -k*x - c*v"
basis = "condition"
instead_of = "spring"
[results.constant]
says = "E' = 0"
[results.swing]
says = "x'' = -k*x/m"
"""


def test_another_choice_gives_another_law() -> None:
    theory = loads(SPRING)
    names = theory.in_force()
    laws = {}
    for result in theory.results.values():
        answer = prove(theory, names, result.formula, smallest=True)
        assert answer.proof is not None
        ground = Ground(theory, names, result.formula)
        off = corrections(ground, answer.proof)
        laws[result.name] = replaced(theory, result.formula, off, theory.assumptions["friction"])
    assert laws["constant"] == "E' = -c*v^2"
    assert laws["swing"] == "x'' = -k*x/m - c*v/m"
    changed = [n for n in theory.assumptions if n != "spring"]
    for text in laws.values():
        assert text is not None
        assert derive(theory, changed, theory.read(text))


def test_the_report_names_the_part_of_every_assumption() -> None:
    payload, lines = what_it_needs(Study(loads(SPRING)), "constant")
    rows = {row["assumption"]: row for row in payload["assumptions"]}
    assert payload["ways"] == [["newton", "spring"]]
    assert payload["ways_complete"]
    assert rows["newton"]["role"] == rows["spring"]["role"] == "needed"
    assert rows["newton"]["apart"] == {"newton": "v*delta"}
    assert rows["spring"]["counterexample"]
    assert rows["spring"]["instead"] == [
        {"assumption": "friction", "verdict": "fails", "becomes": "E' = -c*v^2"}
    ]
    assert payload["constant"] == ["k", "m"]
    text = "\n".join(lines)
    assert "needed: spring (idealization): F = -k*x" in text
    assert "it becomes E' = -c*v^2" in text
    assert "taken for granted: k, m constant" in text


# --- what is dropped ---------------------------------------------------------------------------


def expansion(rng: random.Random, kept: Kept, first: Fraction | None = None) -> Polynomial:
    out = constant(first if first is not None else Fraction(rng.randint(1, 9), rng.randint(1, 3)))
    for e in sorted(kept.small):
        out = out + name(e) * rng.randint(-3, 3) + name(e) ** 2 * rng.randint(-2, 2)
    return kept.cut(out)


@pytest.mark.parametrize("seed", range(20))
def test_expansions_are_reckoned_with_as_numbers_are(seed: int) -> None:
    rng = random.Random(seed)
    kept = Kept([(("e", 3),), (("d", 2),), (("d", 1), ("e", 2))])
    a, b, c = (expansion(rng, kept) for _ in range(3))
    quotient = kept.over(a, b)
    assert quotient is not None
    assert kept.cut(quotient * b) == a
    left, right = kept.over(a * c, b), kept.over(c, b)
    assert left is not None
    assert right is not None
    assert left == kept.cut(right * a)
    for power in (1, 2, 3, 5):
        whole = kept.cut(a**power)
        assert kept.root(whole, power) == a
    x, y = name("x"), name("y")
    assert kept.value(x * y + x**2, {"x": a, "y": b}) == kept.cut(a * b + a * a)
    assert kept.value(x * name("e") ** 3, {"x": a}) == ZERO


def test_an_expansion_does_not_begin_with_something_small() -> None:
    kept = Kept([(("e", 2),)])
    e = name("e")
    assert kept.over(ONE, e) is None
    assert kept.root(e, 2) is None
    assert kept.root(ONE * 2 + e, 2) is None  # the root of 2 is no fraction
    assert kept.root(-ONE + e, 2) is None
    assert kept.root(-ONE * 8, 3) == -ONE * 2
    assert kept.root(ZERO, 2) == ZERO
    assert not Kept([(("e", 1), ("d", 1))]).finite  # nothing says that a power of e is dropped
    assert Kept([(("e", 1), ("d", 1))]).over(ONE, ONE + e) is None


def test_a_product_of_two_small_things_is_dropped_only_as_a_whole() -> None:
    e, d, a = name("e"), name("d"), name("a")
    kept = Kept([(("d", 1), ("e", 1)), (("d", 2),)])
    assert kept.cut(e + d + d * e * a + e**3 + d**2) == e + d + e**3
    assert kept.small == {"d", "e"}
    assert not kept.finite  # the powers of d end, those of e do not
    assert kept.over(ONE, ONE - e) is None
    assert kept.root(ONE - e, 2) is None


NEARLY = """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = { sign = "positive" }
e = { sign = "nonnegative" }
p = {}
q = {}
s = { sign = "positive" }
u = {}
[assumptions.near]
says = "p = a*(1 - e)"
basis = "law"
[assumptions.far]
says = "q = a*(1 + e)"
basis = "law"
[assumptions.root]
says = "s^2 = 1 + e"
basis = "law"
[assumptions.weak]
says = "e*u = e*a"
basis = "law"
[assumptions.small]
says = "e^2 = 0"
basis = "truncation"
"""


@pytest.mark.parametrize(
    ("goal", "verdict", "uses"),
    [
        ("p*q = a^2", "derived", {"near", "far", "small"}),
        ("q/p = 1 + 2*e", "derived", {"near", "far", "small"}),
        ("s = 1 + e/2", "derived", {"root", "small"}),
        ("1/s = 1 - e/2", "derived", {"root", "small"}),
        ("p + q = 2*a", "derived", {"near", "far"}),
        ("e*u*p = e*a^2", "derived", {"near", "weak", "small"}),
        ("q/p = 1 + 3*e", "fails", set()),
        ("e = 0", "fails", set()),
        ("p = a", "fails", set()),
        ("p*q = a^2*(1 + e)", "fails", set()),
        ("u = a", "fails", set()),  # they differ by something small, that is all
    ],
)
def test_what_holds_to_first_order(goal: str, verdict: str, uses: set[str]) -> None:
    theory = loads(NEARLY)
    answer = derive(theory, theory.in_force(), theory.read(goal))
    assert answer.verdict == verdict
    if verdict == "derived":
        assert answer.used is not None
        assert set(answer.used.assumptions) == uses
    if answer.model is not None:
        _is_an_example(theory, goal, {n: v for n, v in answer.model.values.items()})  # type: ignore[misc]


def _is_an_example(theory: Theory, goal: str, values: dict[str, Polynomial]) -> None:
    """Put a small number in the place of ``e``: the assumptions are off by its square, the goal
    by more."""

    def distance(text: str, small: Fraction) -> Fraction:
        own = {n: Fraction(1) for n in theory.quantities}
        for n, v in values.items():
            got = v.at({"e": small}).constant()
            assert got is not None
            own[n] = Fraction(got)
        return abs(apart(text, own | {"e": small}))

    for own in theory.assumptions.values():
        if own.basis != "truncation" and own.formula.zero.names() <= {*values, "e"}:
            assert distance(own.formula.text, Fraction(1, 10**6)) <= Fraction(1000, 10**12)
    assert distance(goal, Fraction(1, 10**6)) > Fraction(1, 10**8)


def test_an_exact_result_does_not_need_what_is_dropped() -> None:
    study = Study(loads(NEARLY))
    study.ask("p + q = 2*a")
    assert study.frontier(ASKED).role("small") == "not needed"
    study.ask("p*q = a^2")
    found = study.frontier(ASKED)
    assert found.role("small") == "needed"
    assert found.without["small"].verdict == "fails"
    # dividing by e is fine as long as nothing is dropped
    positive = loads(NEARLY.replace('e = { sign = "nonnegative" }', 'e = { sign = "positive" }'))
    exact = derive(positive, positive.in_force(), positive.read("u = a"))
    assert exact
    assert exact.used is not None
    assert exact.used.assumptions == ("weak",)


def test_nothing_is_said_to_an_order_about_an_inequality() -> None:
    theory = loads(NEARLY)
    answer = derive(theory, theory.in_force(), theory.read("p*q >= a^2"))
    assert answer.verdict in ("fails", "unknown")
    assert derive(theory, theory.in_force(), theory.read("q >= a"))


def test_a_positive_quantity_is_not_small() -> None:
    """``s = e*a`` with a positive ``s``: its powers have to be dropped as well, so say so."""
    more = NEARLY.replace('says = "s^2 = 1 + e"', 'says = "s = e*a"')
    theory = loads(more)
    together = Study(theory).together()
    assert together.ways == (("root", "small"),)
    kind = loads(more.replace('s = { sign = "positive" }', "s = {}"))
    assert Study(kind).together().ways == ()


# --- all ways, against brute force ---------------------------------------------------------------


@dataclass
class Told(Decider):
    """Answers from a list of the ways that there are, and says ``unknown`` for some sets."""

    ways: tuple[frozenset[str], ...] = ()
    unclear: Callable[[frozenset[str]], bool] = lambda names: False
    rng: random.Random = field(default_factory=lambda: random.Random(1))

    def __call__(self, names: Collection[str]) -> Answer:
        asked = frozenset(names)
        if asked not in self.answers:
            inside = [way for way in self.ways if way <= asked]
            if self.unclear(asked):
                answer = Answer("unknown")
            elif inside:  # what a derivation uses is a way and perhaps more than that
                way = self.rng.choice(inside)
                more = [n for n in sorted(asked - way) if self.rng.random() < 0.3]
                answer = Answer("derived", used=Used((*sorted(way), *more), (), (), (), ()))
            else:
                answer = Answer("fails")
            self.answers[asked] = answer
        return self.answers[asked]


def _letters(count: int) -> Theory:
    names = "abcdefgh"[:count]
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
    text += "".join(f"{n} = {{}}\n" for n in names.upper())
    text += "".join(f'[assumptions.{n}]\nsays = "{n.upper()} = 0"\nbasis = "law"\n' for n in names)
    return loads(text + '[results.r]\nsays = "A = 1"\n')


@pytest.mark.parametrize("seed", range(80))
def test_the_smallest_ways_are_all_found(seed: int) -> None:
    rng = random.Random(seed)
    theory = _letters(rng.randint(3, 7))
    names = tuple(theory.assumptions)
    sets = [
        frozenset(rng.sample(names, rng.randint(1, len(names)))) for _ in range(rng.randint(0, 6))
    ]
    smallest = {s for s in sets if not any(o < s for o in sets)}
    decide = Told(theory, theory.results["r"], ways=tuple(smallest), rng=rng)
    found = frontier(decide, names)
    assert found.complete
    assert {frozenset(way) for way in found.ways} == smallest
    assert [len(way) for way in found.ways] == sorted(len(way) for way in found.ways)
    for n in names:
        count = sum(n in way for way in smallest)
        role = {0: "not needed", len(smallest): "needed"}.get(count, "one way")
        assert found.role(n) == (role if smallest else "unknown")
        if smallest and count == len(smallest):
            assert found.without[n].verdict == "fails"
        else:
            assert n not in found.without


def test_a_list_of_ways_is_complete_only_when_every_answer_was_clear() -> None:
    theory = _letters(4)
    names, result = tuple(theory.assumptions), theory.results["r"]
    ways = (frozenset("ab"), frozenset("cd"))

    def found(unclear: Callable[[frozenset[str]], bool]) -> Frontier:
        return frontier(Told(theory, result, ways=ways, unclear=unclear), names)

    assert found(lambda names: False).complete
    # without a and c nothing follows, as far as is known: there could be a third way
    third = found(lambda names: names == frozenset("bd"))
    assert not third.complete
    assert set(third.ways) == {("a", "b"), ("c", "d")}
    # it is open whether b alone would do, so a way inside of {a, b} could be smaller
    assert not found(lambda names: names == frozenset("b")).complete
    nothing = found(lambda names: True)
    assert (nothing.ways, nothing.complete, nothing.role("a")) == ((), False, "unknown")


def test_a_list_of_ways_ends_at_its_limit() -> None:
    theory = _letters(8)
    names, result = tuple(theory.assumptions), theory.results["r"]
    pairs = tuple(frozenset(pair) for pair in combinations(names, 2))
    found = frontier(Told(theory, result, ways=pairs), names)
    assert len(pairs) == 28
    assert len(found.ways) == MAX_WAYS == 24
    assert not found.complete
    just = frontier(Told(theory, result, ways=pairs[: MAX_WAYS - 1]), names)
    assert just.complete
    assert len(just.ways) == MAX_WAYS - 1


# --- how a correction is read --------------------------------------------------------------------


def test_only_an_equation_has_a_correction() -> None:
    theory = loads(NEARLY)
    for goal in ("s^2 >= 1", "s != 0"):
        formula = theory.read(goal)
        answer = derive(theory, theory.in_force(), formula)
        assert answer.proof is not None, goal
        assert corrections(Ground(theory, theory.in_force(), formula), answer.proof) == ()


def test_a_correction_is_written_in_the_words_of_the_definitions() -> None:
    theory = loads("""
schema = "ykn-theory/1"
title = "t"
[quantities]
x = { sign = "positive", varies = true }
r = { sign = "positive", varies = true }
v = { varies = true }
F = { varies = true }
k = { varies = true }
[assumptions.twice]
says = "r = 2*sqrt(x)"
basis = "definition"
[assumptions.speed]
says = "v = x'"
basis = "definition"
[assumptions.force]
says = "F*x = k*sqrt(x)"
basis = "law"
[assumptions.push]
says = "k = F*x'''"
basis = "law"
""")

    def factors(goal: str) -> dict[str, str]:
        formula = theory.read(goal)
        answer = derive(theory, theory.in_force(), formula)
        assert answer.proof is not None
        ground = Ground(theory, theory.in_force(), formula)
        return {c.key: written(c.factor) for c in corrections(ground, answer.proof)}

    # for x = 4, F = 3 and k = 5 the law is off by 12 - 10 and the result by 6 - 5: 2/r of it
    assert factors("F*sqrt(x) = k") == {"force": "2/r"}
    assert factors("k*x'' = F*x''*x'''") == {"push": "v'"}
    assert factors("k*x''' = F*x'''^2") == {"push": "v''"}


@pytest.mark.parametrize(
    ("text", "outside"),
    [
        ("a + b", True),
        ("a - b", True),
        ("(a + b)*c", False),
        ("a*(b + c) - d", True),
        ("(a)*(b) + c", True),
        ("sqrt(a + b)", False),
        ("((a) - b)/c", False),
        ("a*b", False),
        ("-a", False),
    ],
)
def test_a_sum_outside_of_brackets(text: str, outside: bool) -> None:
    assert sum_outside(text) == outside


def test_an_unused_choice_or_another_quantity_gives_no_new_law() -> None:
    text = (
        SPRING + '[assumptions.wind]\nsays = "x = 0"\nbasis = "condition"\ninstead_of = "spring"\n'
    )
    theory = loads(text)
    goal = theory.results["swing"].formula
    answer = prove(theory, theory.in_force(), goal, smallest=True)
    assert answer.proof is not None
    off = corrections(Ground(theory, theory.in_force(), goal), answer.proof)
    assert replaced(theory, goal, off, theory.assumptions["wind"]) is None
    alone = [own for own in off if own.key != "spring"]
    assert replaced(theory, goal, alone, theory.assumptions["friction"]) is None
