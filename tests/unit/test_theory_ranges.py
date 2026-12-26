"""Signs that show in the numbers between which something lies, and roots of the same number."""

from __future__ import annotations

import math
import random
from fractions import Fraction

import pytest

from ykn.theory.document import Theory, loads
from ykn.theory.polynomials import Polynomial
from ykn.theory.proofs import Ground
from ykn.theory.search import derive
from ykn.theory.signs import _Range, fits
from ykn.theory.study import Study

HEAD = 'schema = "ykn-theory/1"\ntitle = "t"\n'


def theory(quantities: str, *assumptions: str, results: tuple[str, ...] = ()) -> Theory:
    text = HEAD + "[quantities]\n" + quantities
    for k, says in enumerate(assumptions):
        text += f'\n[assumptions.a{k}]\nsays = "{says}"\nbasis = "condition"\n'
    for k, says in enumerate(results):
        text += f'\n[results.r{k}]\nsays = "{says}"\n'
    return loads(text)


def sign(text: str, quantities: str, *assumptions: str) -> str:
    own = theory(quantities, *assumptions)
    value = own.expression(text)
    return Ground(own, own.in_force()).sign(value.top)[0]


SIGNS = 'e = { sign = "nonnegative" }\na = { sign = "positive" }\nx = {}\n'


@pytest.mark.parametrize(
    ("text", "assumptions", "expected"),
    [
        ("1 - e", ["e < 1"], "positive"),
        ("1 - e", ["e <= 1"], "nonnegative"),
        ("1 - e^2", ["e < 1"], "positive"),
        ("1 - e*cos(x)", ["e < 1"], "positive"),
        ("1 - e*cos(x)", ["e <= 1"], "nonnegative"),
        ("1 - e*cos(x)", [], "any"),
        ("1 + e*sin(x)", ["e < 1"], "positive"),
        ("2 - cos(x) - sin(x)", [], "nonnegative"),
        ("3 - cos(x)^2", [], "positive"),
        ("a - a*e*cos(x)", ["e < 1"], "positive"),
        ("a*e*cos(x) - a - e", ["e < 1"], "negative"),
        ("e^2 - 2*e + 1", ["e < 1"], "any"),  # a square, but not by its range
        ("x - 1", ["x > 2"], "positive"),
        ("x - 1", ["x > 1"], "positive"),
        ("x - 1", ["x >= 1"], "nonnegative"),
        ("x^2 - 4", ["x > 2"], "positive"),
        ("x - 3", ["x > 2"], "any"),
        ("5 - x", ["x < 2"], "positive"),
        ("1 - 2*e", ["e < 1"], "any"),
    ],
)
def test_the_numbers_between_which_the_parts_lie_give_a_sign(
    text: str, assumptions: list[str], expected: str
) -> None:
    assert sign(text, SIGNS, *assumptions) == expected


def test_the_reasons_name_the_condition_and_what_mathematics_says() -> None:
    own = theory(SIGNS, "e < 1")
    value = own.expression("1 - e*cos(x)")
    _, why = Ground(own, own.in_force()).sign(value.top)
    assert {c.says for c in why} == {"e >= 0", "-e + 1 > 0", "cos(x)^2 <= 1"}
    assert {c.kind for c in why} == {"declared", "stated", "mathematics"}


def test_a_range_is_never_smaller_than_what_it_holds() -> None:
    """Products, powers and sums of ranges against numbers drawn from them."""
    pick = random.Random(7)

    def drawn() -> _Range:
        ends = sorted(Fraction(pick.randint(-4, 4), pick.choice((1, 2))) for _ in range(2))
        low = None if pick.random() < 0.2 else ends[0]
        high = None if pick.random() < 0.2 else ends[1]
        same = low is not None and low == high
        return _Range(
            low,
            high,
            low is not None and (same or pick.random() < 0.5),
            high is not None and (same or pick.random() < 0.5),
        )

    def inside(r: _Range) -> Fraction:
        low = r.low if r.low is not None else (r.high or 0) - pick.choice((1, 50, 1000))
        high = r.high if r.high is not None else low + pick.choice((1, 50, 1000))
        ends = [v for v, there in ((r.low, r.with_low), (r.high, r.with_high)) if there]
        if ends and pick.random() < 0.4:
            found = pick.choice(ends)
            assert found is not None
            return found
        share = Fraction(pick.randint(1, 999), 1000)
        return low + (high - low) * share

    def holds(r: _Range, value: Fraction) -> bool:
        above = r.low is None or value > r.low or (value == r.low and r.with_low)
        return above and (r.high is None or value < r.high or (value == r.high and r.with_high))

    for _ in range(20000):
        a, b = drawn(), drawn()
        x, y = inside(a), inside(b)
        if not (holds(a, x) and holds(b, y)):
            continue  # an open range between two equal ends holds nothing
        assert holds(a * b, x * y), (a, b, x, y)
        assert holds(a + b, x + y), (a, b, x, y)
        power = pick.randint(1, 4)
        assert holds(a.power(power), x**power), (a, x, power)
        if holds(b, x):
            assert holds(a.both(b), x), (a, b, x)


def test_no_sign_is_wrong_at_a_point() -> None:
    """Random sums of products over names with ranges, against their values at random points."""
    pick, seen = random.Random(11), 0
    names = ("e", "a", "cos(x)", "sin(x)")
    own = theory(SIGNS, "e < 1", "a > 2")
    for text in ("cos(x)", "sin(x)"):
        own.expression(text)
    ground = Ground(own, own.in_force())
    for _ in range(1500):
        terms = {}
        for _ in range(pick.randint(2, 5)):
            powers = {n: pick.randint(1, 2) for n in pick.sample(names, pick.randint(0, 3))}
            terms[tuple(sorted(powers.items()))] = pick.choice((-3, -2, -1, 1, 2, 3, 5))
        polynomial = Polynomial(terms)
        found, _ = ground.sign(polynomial)
        if found == "any" or not polynomial:
            continue
        seen += 1
        for _ in range(25):
            x = pick.uniform(-7, 7)
            values = {"e": pick.choice((0.0, pick.random())), "a": 2 + pick.expovariate(0.3) + 1e-9}
            values |= {"cos(x)": math.cos(x), "sin(x)": math.sin(x)}
            total = sum(
                c * math.prod(values[n] ** p for n, p in m) for m, c in polynomial.terms.items()
            )
            shown = "zero" if abs(total) < 1e-9 else "positive" if total > 0 else "negative"
            assert shown == "zero" or fits(shown, found), (str(polynomial), found, values)
    assert seen > 100


# --- two roots of the same number ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("signs", "follows"),
    [
        (("nonnegative", "nonnegative"), True),
        (("positive", "nonnegative"), True),
        (("positive", "positive"), True),
        (("nonnegative", "any"), False),
        (("any", "any"), False),
    ],
)
def test_equal_squares_give_equal_numbers_when_neither_is_negative(
    signs: tuple[str, str], follows: bool
) -> None:
    quantities = f'x = {{ sign = "{signs[0]}" }}\ny = {{ sign = "{signs[1]}" }}\n'
    own = theory(quantities, "x^2 = y^2", results=("x = y",))
    assert (Study(own).frontier("r0").whole.verdict == "derived") is follows


def test_the_sum_may_be_0_only_for_the_equation_itself() -> None:
    """``x + y`` is 0 where both are, so nothing else may be divided by it."""
    quantities = 'x = { sign = "nonnegative" }\ny = { sign = "nonnegative" }\nz = {}\n'
    own = theory(quantities, "z*(x + y) = 0", results=("z = 0",))
    assert Study(own).frontier("r0").whole.verdict == "fails"


def test_a_distance_on_an_ellipse_follows_from_its_coordinates() -> None:
    """The root of ``a^2*(1 - e*cos(E))^2``: that takes ``e < 1`` and that no cosine exceeds 1."""
    quantities = (
        'a = { sign = "positive" }\ne = { sign = "nonnegative" }\nE = {}\nx = {}\ny = {}\n'
        'r = { sign = "nonnegative" }\n'
    )
    says = ["x = a*(cos(E) - e)", "y = a*sqrt(1 - e^2)*sin(E)", "r = sqrt(x^2 + y^2)"]
    own = theory(quantities, *says, "e < 1", results=("r = a*(1 - e*cos(E))",))
    found = Study(own).frontier("r0")
    assert found.ways == (("a0", "a1", "a2", "a3"),)
    answer = derive(own, own.in_force(), own.results["r0"].formula)
    assert answer.used is not None
    assert "cos(E)^2 <= 1" in answer.used.mathematics
    without = theory(quantities, *says, results=("r = a*(1 - e*cos(E))",))
    assert not Study(without).frontier("r0").ways
