"""pi in a theory is the number and nothing that somebody may choose (V-174)."""

from __future__ import annotations

import math
from fractions import Fraction
from random import Random

import pytest

from ykn._core.errors import SchemaError
from ykn._core.numbers import pi, pi_between
from ykn.theory.circular import PI, OfPi, Plain, circular, of_polynomial, root_of, sign_of
from ykn.theory.document import loads
from ykn.theory.models import Model, Root, find, sign_at
from ykn.theory.polynomials import Polynomial, constant, name
from ykn.theory.proofs import Ground
from ykn.theory.study import Study, number

# --- numbers with pi in them ---------------------------------------------------------------------


def _size(value: Plain) -> float:
    if isinstance(value, Fraction):
        return float(value)
    low, high = value.between(80)
    return float((low + high) / 2)


def _drawn(random: Random, depth: int = 3) -> tuple[Plain, float]:
    """A number that is made of pi and small fractions, exactly and as a float."""
    if not depth or random.random() < 0.2:
        if random.random() < 0.5:
            return PI, math.pi
        plain = Fraction(random.randint(-9, 9), random.randint(1, 6))
        return plain, float(plain)
    (one, a), (two, b) = _drawn(random, depth - 1), _drawn(random, depth - 1)
    kind = random.choice("+-*/^")
    if kind == "/" and two:
        return one / two, a / b
    if kind == "^":
        return one**2, a**2
    return {"+": (one + two, a + b), "-": (one - two, a - b)}.get(kind, (one * two, a * b))


def test_the_arithmetic_is_that_of_the_real_number() -> None:
    random = Random(174)
    made = [_drawn(random) for _ in range(600)]
    assert sum(isinstance(value, OfPi) for value, _ in made) > 250
    for value, near in made:
        assert _size(value) == pytest.approx(near, rel=1e-6, abs=1e-6)
    for (one, _), (two, _), (three, _) in zip(made, made[1:], made[2:], strict=False):
        # equal numbers are written in one way, however they were made
        assert one + two == two + one
        assert (one + two) * three == one * three + two * three
        assert (one - two) + two == one
        if two:
            assert one / two * two == one
        assert isinstance(one, Fraction) or one != Fraction(0)


def test_the_sign_is_that_of_the_real_number() -> None:
    # the best fractions near pi, on both sides of it
    for near in ("3", "22/7", "333/106", "355/113", "103993/33102", "245850922/78256779"):
        apart = PI - Fraction(near)
        assert isinstance(apart, OfPi)
        assert sign_of(apart) == ("negative" if Fraction(near) > pi_between(100)[1] else "positive")
    low, high = pi_between(64)
    assert high - low < Fraction(1, 1 << 64)
    assert sign_of(PI - high) == "negative"
    assert sign_of(PI - low) == sign_of((PI - high) ** 2) == "positive"
    assert [sign_of(Fraction(n)) for n in (-1, 0, 1)] == ["negative", "zero", "positive"]
    assert Fraction(pi(4000), 1 << 4000) - Fraction(pi(100), 1 << 100) < Fraction(1, 1 << 98)


def test_what_cannot_be_told_from_0_is_no_number_that_is_used() -> None:
    close = PI - Fraction(pi(40_000), 1 << 40_000)
    assert sign_of(close) == "any"
    assert sign_at(name("x"), {"x": close}) == "any"
    with pytest.raises(ArithmeticError, match="bits of pi"):
        (1 / close).between(8)  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (PI, "pi"),
        (-PI, "-pi"),
        (PI * 2, "2*pi"),
        (PI / 2, "pi/2"),
        (1 / PI, "1/pi"),
        (Fraction(3, 4) / PI**2, "3/(4*pi^2)"),
        ((PI + 1) / 2, "(pi + 1)/2"),
        (PI**2 - 3 * PI + 2, "pi^2 - 3*pi + 2"),
        ((PI**2 - 1) / (PI - 1), "pi + 1"),
        ((1 - PI) / (2 * PI + 4), "(-pi + 1)/(2*pi + 4)"),
        (PI - PI, "0"),
        (PI / PI, "1"),
    ],
)
def test_how_they_are_written(value: Plain, text: str) -> None:
    assert str(value) == text


def test_roots() -> None:
    assert root_of(4 * PI**2, 2) == 2 * PI  # type: ignore[arg-type]
    assert root_of(8 / PI**3, 3) == 2 / PI  # type: ignore[arg-type]
    assert root_of(PI, 2) is None
    assert root_of(2 * PI**2, 2) is None  # type: ignore[arg-type]
    assert root_of(PI**2 + 1, 2) is None  # type: ignore[arg-type]
    low, high = Root(PI, 2).between(60)
    assert low < Fraction(math.sqrt(math.pi)) + Fraction(1, 1 << 50)
    assert low**2 < pi_between(80)[0] < pi_between(80)[1] < high**2
    assert high - low < Fraction(1, 1 << 58)
    down = Root(PI, 2, negative=True).between(60)
    assert down == (-high, -low)


def test_a_polynomial_with_only_pi_in_it() -> None:
    circle = name("pi")
    assert of_polynomial(circle * circle * Fraction(1, 2) - circle) == PI**2 / 2 - PI
    assert of_polynomial(constant(Fraction(2, 3))) == Fraction(2, 3)
    assert of_polynomial(Polynomial()) == 0
    with pytest.raises(ZeroDivisionError):
        circular((1,), (0, 0))


def test_a_sum_of_roots_and_pi() -> None:
    values = {"pi": PI, "s": Root(PI, 2), "t": Root(Fraction(2), 2)}
    s, t, circle = name("s"), name("t"), name("pi")
    assert sign_at(s * s - circle, values) == "zero"
    assert sign_at(s * s * s - circle * s, values) == "zero"
    assert sign_at(s - t, values) == "positive"  # 1.772 and 1.414
    assert sign_at(s * t * 2 - constant(5), values) == "positive"  # 5.013
    assert sign_at(t * t * circle - s * s * 2, values) == "zero"


# --- theories ------------------------------------------------------------------------------------

HEAD = """schema = "ykn-theory/1"
title = "A circle"
[quantities]
r = { means = "radius", unit = "m", sign = "positive" }
S = { means = "area", unit = "m^2", sign = "positive" }
u = { means = "circumference", unit = "m", sign = "positive" }
q = { means = "area of the square around it", unit = "m^2" }
e = { means = "something small", unit = "1", sign = "nonnegative" }
x = { means = "any number", unit = "1" }
[assumptions.area]
says = "S = pi*r^2"
basis = "law"
[assumptions.around]
says = "u = 2*pi*r"
basis = "law"
[assumptions.square]
says = "q = 4*r^2"
basis = "law"
"""


def _study(result: str, more: str = "") -> Study:
    return Study(loads(f'{HEAD}{more}[results.it]\nsays = "{result}"\n'))


@pytest.mark.parametrize(
    "result",
    [
        "S < q",  # said to fail before, because pi could be 4
        "S > 3*r^2",
        "S < 22/7*r^2",
        "355*r > 113*u/2",
        "4*S = u*2*r",
        "S/q = pi/4",
        "S/q > 0.785",
        "u^2 = 4*pi*S",
        "r = sqrt(S/pi)",
        "q - S = (4 - pi)*r^2",
        "r^2 = (q - S)/(4 - pi)",
        "S != 3*r^2",
    ],
)
def test_what_follows_for_the_number_pi(result: str) -> None:
    found = _study(result).frontier("it")
    assert found.whole.verdict == "derived"
    assert found.ways


@pytest.mark.parametrize(
    "result",
    [
        "S > q",
        "S = 3*r^2",
        "S = 3.14159*r^2",
        "u = 6*r",
        "S > 22/7*r^2",
        "r = sqrt(S)/2",
        "u*r = S",
    ],
)
def test_what_does_not_follow_has_an_example_with_pi(result: str) -> None:
    study = _study(result)
    whole = study.frontier("it").whole
    assert whole.verdict == "fails"
    model = whole.model
    assert model is not None
    assert model.values["pi"] == PI
    ground = study.ground("it", study.among("it"))
    about = [p for p in ground.premises.values() if p.zero.names() <= model.values.keys()]
    assert model.problems(ground, about) == []
    # the same once more in floats: every assumption holds, and the result does not
    at = {
        n: float(sum(v.between(80)) / 2) if isinstance(v, OfPi | Root) else float(v)  # type: ignore[arg-type]
        for n, v in model.values.items()
    }
    at.setdefault("r", (at.get("S", 0) / math.pi) ** 0.5 or at.get("u", 0) / 2 / math.pi)
    assert at.get("S", math.pi * at["r"] ** 2) == pytest.approx(math.pi * at["r"] ** 2)
    assert at.get("u", 2 * math.pi * at["r"]) == pytest.approx(2 * math.pi * at["r"])
    assert study.example(study.result("it").formula, model).startswith("with ")


def test_a_wrong_pi_contradicts() -> None:
    more = '[assumptions.engineer]\nsays = "pi = 3"\nbasis = "hypothesis"\n'
    assert _study("S = 3*r^2", more).together().ways == (("engineer",),)
    # no contradiction is derived from an inequality, but it is not said to be possible either
    more = '[assumptions.less]\nsays = "pi < 3"\nbasis = "hypothesis"\n'
    assert _study("S < 3*r^2", more).together().whole.verdict != "fails"


def test_a_factor_that_only_pi_is_in() -> None:
    more = '[assumptions.odd]\nsays = "(pi - 2)*(x - 1) = 0"\nbasis = "hypothesis"\n'
    assert _study("x = 1", more).frontier("it").ways == (("odd",),)
    more = '[assumptions.odd]\nsays = "(pi - 3)*x > 0"\nbasis = "hypothesis"\n'
    assert _study("x > 0", more).frontier("it").ways == (("odd",),)


def test_where_a_power_is_dropped() -> None:
    more = """[quantities.A]
means = "area of a ring"
unit = "m^2"
[assumptions.ring]
says = "A = pi*r^2*(1 + e)^2"
basis = "law"
[assumptions.small]
says = "e^2 = 0"
basis = "truncation"
"""
    assert _study("A = S*(1 + 2*e)", more).frontier("it").whole.verdict == "derived"
    for wrong in ("A = S*(1 + e)", "A = 3*r^2*(1 + 2*e)"):
        whole = _study(wrong, more).frontier("it").whole
        assert whole.verdict == "fails"
        assert whole.model is not None
        assert "pi" in str(whole.model.values["A"])


def test_the_derivation_says_that_it_uses_the_size_of_pi() -> None:
    used = _study("S < q").frontier("it").whole.used
    assert used is not None
    assert used.mathematics == ("3.14159265358979 < pi < 3.14159265358980",)
    exact = _study("u^2 = 4*pi*S").frontier("it").whole.used
    assert exact is not None
    assert exact.mathematics == ()


def test_pi_may_be_declared_as_what_it_is() -> None:
    declared = 'pi = { means = "the number", unit = "1", sign = "positive" }\n'
    text = HEAD.replace("[quantities]\n", f"[quantities]\n{declared}")
    theory = loads(f'{text}[results.it]\nsays = "S < q"\n')
    assert theory.quantities["pi"].means == "the number"
    assert Study(theory).frontier("it").whole.verdict == "derived"
    for other in (
        'means = "a group", unit = "m"',
        'means = "a group", varies = true',
        'means = "a group", between = [3, 4]',
    ):
        with pytest.raises(SchemaError, match=r"quantities\.pi: pi is the number 3\.14159"):
            loads(HEAD.replace("[quantities]\n", f"[quantities]\npi = {{ {other} }}\n"))


def test_an_example_names_what_stands_in_a_root() -> None:
    study = _study("r = sqrt(S)/2")
    model = study.frontier("it").whole.model
    assert model is not None
    said = study.example(study.result("it").formula, model)
    assert "S = " in said
    assert "pi = " not in said
    assert number(PI * 2) == "2*pi (about 6.283)"


def test_a_model_with_a_wrong_pi_is_refused() -> None:
    """The check of an example does not trust the search."""
    theory = _study("S < q").theory
    ground = Ground(theory, theory.in_force(), theory.results["it"].formula)
    premises = list(ground.premises.values())
    values = {"r": 1, "S": 4, "q": 4, "u": 8, "pi": 4}
    wrong = Model({n: Fraction(v) for n, v in values.items()})
    assert wrong.problems(ground, premises)
    assert find(ground, premises) is None
