"""Formulas and polynomials of the theory layer (ADR-0045), against other arithmetic.

What a formula is read as is compared with what Python makes of the same text in fractions, and a
rate of change with numbers that carry their own rate (dual numbers). Neither knows the reader.
"""

from __future__ import annotations

import math
import random
import re
import time
from fractions import Fraction
from math import isqrt

import pytest

from ykn.theory.formulas import FormulaError, Ratio, Reader, parse, parse_expression
from ykn.theory.polynomials import (
    ONE,
    ZERO,
    Polynomial,
    TooLarge,
    constant,
    name,
    whole_root,
)
from ykn.theory.signs import fits, written_sign

NAMES = ("a", "b", "c", "x")


def _expression(rng: random.Random, depth: int, *, divide: bool = True) -> str:
    """A random formula as somebody could type it."""
    kind = rng.randrange(9) if depth else rng.randrange(2)
    if kind == 0:
        return rng.choice(NAMES)
    if kind == 1:
        return rng.choice(("1", "2", "3", "0.5", "1.25", "7", "2e-1"))
    left = _expression(rng, depth - 1, divide=divide)
    if kind == 2:
        return f"({left})^{rng.randint(0, 3)}"
    if kind == 3:
        return f"-({left})"
    right = _expression(rng, depth - 1, divide=divide)
    sign = "/" if divide and kind == 4 else rng.choice("+-*")
    return f"({left}){sign}({right})" if rng.random() < 0.6 else f"{left}{sign}({right})"


def _by_python(text: str, values: dict[str, Fraction]) -> Fraction:
    """The same text, read by Python in fractions."""
    source = re.sub(r"(?<![\w.])(\d+\.?\d*(?:e-?\d+)?)", r"F('\1')", text)
    source = re.sub(r"\^F\('(\d+)'\)", r"**\1", source)
    out = eval(source, {"F": Fraction}, dict(values))
    return Fraction(out)


def _at(value: Ratio, values: dict[str, Fraction]) -> Fraction:
    top, bottom = (p.at(values).constant() for p in (value.top, value.bottom()))
    assert top is not None
    assert bottom
    return Fraction(top) / bottom


def test_a_formula_has_the_value_that_python_gives_it() -> None:
    rng = random.Random(1)
    reader = Reader(dict.fromkeys(NAMES, "any"))
    compared = 0
    for _ in range(1500):
        text = _expression(rng, rng.randint(1, 4))
        values = {n: Fraction(rng.randint(-9, 9), rng.randint(1, 5)) for n in NAMES}
        try:
            value, expected = reader.expression(text), _by_python(text, values)
        except (FormulaError, ZeroDivisionError):
            continue
        assert _at(value, values) == expected, text
        compared += 1
    assert compared > 1000


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("2 - 3 - 4", -5),
        ("12/3/2", 2),
        ("-2^2", -4),
        ("(-2)^2", 4),
        ("2*-3", -6),
        ("2^-1", Fraction(1, 2)),
        ("2^(-2)", Fraction(1, 4)),
        ("2**3", 8),
        ("1 - -1", 2),
        ("0.1 + 0.2", Fraction(3, 10)),
        (".5*2", 1),
        ("1.5e3", 1500),
        ("sqrt(9/4)", Fraction(3, 2)),
        ("sqrt(1/4)", Fraction(1, 2)),
        ("sqrt(0)", 0),
        ("sin(0)", 0),
        ("cos(0)", 1),
        ("tan(0)", 0),
        ("exp(0)", 1),
        ("log(1)", 0),
    ],
)
def test_the_order_of_operations_is_that_of_a_book(text: str, value: Fraction | int) -> None:
    got = Reader({}).expression(text)
    assert got.top.constant() == value
    assert not got.below


def test_a_function_whose_value_is_no_fraction_stays_as_it_is_written() -> None:
    """``sqrt(4/3)`` has a square above and none below, and is not 2."""
    for text in ("sqrt(2)", "sqrt(4/3)", "sqrt(2/9)", "log(2)", "exp(1)", "cos(1)", "sin(1/2)"):
        assert Reader({}).expression(text) == Ratio(name(text)), text
    assert Reader({}).expression("sin(-1/2)") == Ratio(-name("sin(1/2)"))
    assert Reader({}).expression("cos(-1/2)") == Ratio(name("cos(1/2)"))


# --- rates of change -------------------------------------------------------------------------


class Dual:
    """A number with its rate of change; the rules are written down here a second time."""

    def __init__(self, value: Fraction, rate: Fraction = Fraction(0)) -> None:
        self.value, self.rate = value, rate

    @staticmethod
    def of(other: object) -> Dual:
        return other if isinstance(other, Dual) else Dual(Fraction(other))  # type: ignore[arg-type]

    def __add__(self, other: object) -> Dual:
        o = Dual.of(other)
        return Dual(self.value + o.value, self.rate + o.rate)

    def __neg__(self) -> Dual:
        return Dual(-self.value, -self.rate)

    def __sub__(self, other: object) -> Dual:
        return self + -Dual.of(other)

    def __mul__(self, other: object) -> Dual:
        o = Dual.of(other)
        return Dual(self.value * o.value, self.value * o.rate + self.rate * o.value)

    def __truediv__(self, other: object) -> Dual:
        o = Dual.of(other)
        rate = (self.rate * o.value - self.value * o.rate) / (o.value * o.value)
        return Dual(self.value / o.value, rate)

    def __pow__(self, power: int) -> Dual:
        out = Dual(Fraction(1))
        for _ in range(power):
            out = out * self
        return out


def test_a_rate_of_change_is_the_one_that_dual_numbers_give() -> None:
    rng = random.Random(2)
    reader = Reader(dict.fromkeys(NAMES, "any"), varying=("a", "x"))
    compared = 0
    for _ in range(700):
        text = _expression(rng, rng.randint(1, 3))
        values = {n: Fraction(rng.randint(-9, 9), rng.randint(1, 4)) for n in NAMES}
        rates = {n: Fraction(rng.randint(-5, 5)) for n in ("a", "x")}
        source = re.sub(r"(?<![\w.])(\d+\.?\d*(?:e-?\d+)?)", r"D(F('\1'))", text)
        source = re.sub(r"\^D\(F\('(\d+)'\)\)", r"**\1", source)
        duals = {n: Dual(v, rates.get(n, Fraction(0))) for n, v in values.items()}
        try:
            expected = eval(source, {"D": Dual, "F": Fraction}, duals).rate
            value = reader.expression(f"({text})'")
        except (ZeroDivisionError, FormulaError):
            continue
        numbers = values | {f"{n}'": r for n, r in rates.items()}
        assert _at(value, numbers) == expected, text
        compared += 1
    assert compared > 400


def test_the_rate_says_what_was_held_constant() -> None:
    reader = Reader({"m": "positive", "v": "any", "k": "any"}, varying=("v",))
    formula = reader.read("(m*v^2/2 + k)' = m*v*v'")
    assert formula.zero == ZERO
    assert formula.held == {"m", "k"}
    assert reader.read("m*v = k").held == frozenset()


def test_rates_of_functions() -> None:
    reader = Reader({"x": "positive", "w": "any", "t": "any"}, varying=("x",), time="t")
    for left, right in (
        ("sqrt(x)'", "x'/(2*sqrt(x))"),
        ("sin(w*t)'", "w*cos(w*t)"),
        ("cos(w*t)''", "-w^2*cos(w*t)"),
        ("tan(x)'", "(1 + tan(x)^2)*x'"),
        ("exp(-w*t)'", "-w*exp(-w*t)"),
        ("log(x)'", "x'/x"),
        ("(1/x)'", "-x'/x^2"),
        ("t'", "1"),
    ):
        assert reader.read(f"{left} = {right}").zero == ZERO, left


@pytest.mark.parametrize(
    "text",
    [
        "sqrt(x)",
        "sqrt(3*x + y)",
        "sqrt(x/y)",
        "log(x)",
        "log(2*x)",
        "log(x^2/3)",
        "log(x*y + 1)",
        "sin(x/2)",
        "cos(x*y)",
        "sin(1 - x)",
        "tan(x/3)",
        "exp(-x/y)",
        "x*sqrt(1 + sin(y)^2)",
        "log(sqrt(x) + exp(y))/x",
    ],
)
def test_what_is_said_about_functions_is_true_of_them(text: str) -> None:
    """The rate against a difference of values, and every fact at the true values."""
    reader = Reader({"x": "any", "y": "any"}, varying=("x", "y"))
    value, rate = reader.expression(text), reader.expression(f"({text})'")

    def at(ratio: Ratio, time_: float) -> float:
        known = {"x": 0.7 + 0.3 * time_, "y": 1.1 - 0.4 * time_, "x'": 0.3, "y'": -0.4}

        def number(polynomial: Polynomial) -> float:
            total = 0.0
            for monomial, coefficient in polynomial.terms.items():
                term = float(coefficient)
                for quantity, power in monomial:
                    if quantity not in known:
                        function, argument = reader.calls[quantity]
                        inner = number(argument.top) / number(argument.bottom())
                        known[quantity] = getattr(math, function)(inner)
                    term *= known[quantity] ** power
                total += term
            return total

        return number(ratio.top) / number(ratio.bottom())

    step = 1e-5
    assert at(rate, 0.0) == pytest.approx((at(value, step) - at(value, -step)) / (2 * step))
    facts = reader.facts(reader.calls)
    assert all(abs(at(Ratio(fact.zero), 0.2)) < 1e-12 for fact in facts), facts


def test_what_is_known_about_functions() -> None:
    reader = Reader({"x": "any", "y": "any"})
    reader.read("sqrt(x/y) + sin(x) + cos(x) + tan(y) = 0")
    facts = {f.says: f.zero for f in reader.facts(reader.calls)}
    root, sine, cosine = name("sqrt(x/y)"), name("sin(x)"), name("cos(x)")
    assert facts["sqrt(x/y)^2 = x/y"] == root**2 * name("y") - name("x")
    assert facts["sin(x)^2 + cos(x)^2 = 1"] == sine**2 + cosine**2 - ONE
    assert "tan(y) = sin(y)/cos(y)" in facts
    assert "sin(y)^2 + cos(y)^2 = 1" in facts
    assert reader.sign("sqrt(x/y)") == "nonnegative"
    assert reader.sign("exp(x)") == "any"  # it was never met
    assert reader.read("sin(-x) = -sin(x)").zero == ZERO
    assert reader.read("cos(y - x) = cos(x - y)").zero == ZERO


def test_a_formula_says_what_it_divides_by() -> None:
    reader = Reader(dict.fromkeys(NAMES, "any"))
    formula = reader.read("x = a/(b*(a + b)^2) - 1/(2*c)")
    assert set(formula.divides_by) == {name("b"), name("a") + name("b"), name("c")}
    assert formula.zero.degree("x") == 1
    assert reader.read("x*b = a").divides_by == ()


def test_the_logarithm_of_an_inverse_whichever_is_met_first() -> None:
    for one, other in (
        ("log(m/(m - q*t))", "-log(1 - q*t/m)"),
        ("log((q*t - m)/(2*m))", "-log(2*m/(q*t - m))"),
        ("log(1/m)", "-log(m)"),
    ):
        for first, second in ((one, other), (other, one)):
            reader = Reader(dict.fromkeys(("m", "q", "t"), "positive"))
            assert reader.expression(first) == reader.expression(second), (first, second)


def test_a_formula_says_what_its_roots_and_logarithms_need() -> None:
    reader = Reader({"a": "any", "b": "any", "p": "positive", "q": "nonnegative"})
    a, b, p = name("a"), name("b"), name("p")
    inside = {
        "a = sqrt(b)": ((b, "nonnegative"),),
        "a = log(b - a)": ((b - a, "positive"),),
        "a = sqrt(b/a)": ((a * b, "nonnegative"),),
        "a = 1/sqrt(a*b - 1)": ((a * b - ONE, "nonnegative"),),
        "a = sqrt(log(b))": ((b, "positive"), (name("log(b)"), "nonnegative")),
        "a = sqrt(q - 1)": ((name("q") - ONE, "nonnegative"),),
        # the sign shows in the way it is written, or it is a number
        "a = sqrt((a - b)^2 + 1)": (),
        "a = sqrt(p) + sqrt(q) + log(p) + log(q + 1)": (),
        "a = sqrt(2) + log(2)": (),
        "a = sqrt(exp(b)) + log(exp(b) + sqrt(p))": (),
        "a = sin(b) + cos(b) + exp(b)": (),
    }
    for text, needs in inside.items():
        assert reader.read(text).inside == needs, text
    # once the sign of a - b squared was seen, the same root in other words has it too
    assert reader.read("a = sqrt((p - b)^2)").inside == ()
    assert reader.read("a = sqrt(p^2 - 2*p*b + b^2)").inside == ()
    assert reader.read("a = sqrt(a^2 - 2*a*b + b^2)").inside != ()
    where = {f.says: f.where for f in reader.facts(reader.calls)}
    assert where["sqrt(b)^2 = b"] == (b, "nonnegative")
    assert where["sqrt(p)^2 = p"] is None
    assert where["sin(b)^2 + cos(b)^2 = 1"] is None
    # the root of something positive is positive, that of something not negative could be 0
    assert reader.read("a = log(sqrt(p))").inside == ()
    assert reader.read("a = log(sqrt(q))").inside == ((name("sqrt(q)"), "positive"),)
    assert reader.read("a = tan(p)").divides_by == (name("cos(p)"),)
    assert reader.read("a = sin(p) + cos(p)").divides_by == ()
    facts = {f.says: f.where for f in reader.facts(reader.calls)}
    assert facts["tan(p) = sin(p)/cos(p)"] == (name(f"cos({p})"), "nonzero")


def test_a_formula_says_on_which_declared_signs_its_roots_and_logarithms_rely() -> None:
    signs = {"a": "any", "b": "any", "p": "positive", "q": "nonnegative", "r": "positive"}
    signs["s"] = "nonzero"
    relies_on: dict[str, set[str]] = {
        "a = sqrt(p)": {"p"},
        "a = sqrt(p*q) + 1": {"p", "q"},
        "a = sqrt(q/p)": {"p", "q"},
        "a = sqrt(p/q)": set(),  # q could be 0, so the sign does not show: inside says more
        "a = sqrt(a^2 + p)": {"p"},  # a square needs no sign, whatever a is declared to be
        "a = sqrt(p^2 + q^2)": set(),
        "a = log(p + q)": {"p", "q"},
        "a = log(exp(p) + b^2)": set(),
        "a = log(s^2)": {"s"},
        "a = sqrt(q + sqrt(p))": {"p", "q"},
        "a = sqrt(1 + sqrt(p))": {"p"},  # the root in the root needs it
        "a = sin(p) + exp(q) + p": set(),  # these have a meaning everywhere
        "a = sqrt(p) - sqrt(p)": {"p"},  # what cancels was written all the same
        "a = sqrt(b)": set(),  # no sign shows that b has a root: inside says what it needs
        "a = sqrt(4) + p": set(),
    }
    for text, names in relies_on.items():
        reader = Reader(signs)
        formula = reader.read(text)
        assert formula.relies_on == names, text
        both = formula.difference.top.names() | formula.difference.bottom().names()
        assert reader.relied_on(both) <= names, text
    reader = Reader(signs)
    zero = reader.read("a = log(1 + sqrt(p*q)) + sqrt(b) + sqrt(s^2)").zero
    assert reader.relied_on(zero.names()) == {"p", "q"}
    assert reader.relied_on(("a", "p", "sqrt(p*q)")) == {"p", "q"}
    assert reader.relied_on(("a", "p")) == set()


def test_only_signs_that_are_needed_are_relied_on() -> None:
    """Without the declared sign of any quantity that is named, the root shows no sign; with
    those that are named and no others, it does."""
    rng = random.Random(20261225)
    tried = 0
    for _ in range(600):
        signs = {n: rng.choice(("any", "nonzero", "nonnegative", "positive")) for n in NAMES}
        function = rng.choice(("sqrt", "log"))
        text, wanted = _expression(rng, 3), "nonnegative" if function == "sqrt" else "positive"
        try:
            formula = Reader(signs).read(f"a = {function}({text})")
        except (FormulaError, TooLarge):
            continue
        node = parse_expression(text)
        if not fits(Reader(signs).shown(node), wanted) or not formula.difference.top.names() - {
            *NAMES
        }:
            continue
        tried += 1
        alone = {n: s if n in formula.relies_on else "any" for n, s in signs.items()}
        assert fits(Reader(alone).shown(node), wanted), text
        for quantity in formula.relies_on:
            without = {**alone, quantity: "any"}
            assert not fits(Reader(without).shown(node), wanted), (text, quantity)
    assert tried > 60


@pytest.mark.parametrize(
    ("kind", "parts", "sign"),
    [
        ("add", ("positive", "nonnegative"), "positive"),
        ("add", ("positive", "negative"), "any"),
        ("add", ("positive", "zero"), "positive"),
        ("add", ("zero", "nonpositive"), "nonpositive"),
        ("add", ("zero", "zero"), "zero"),
        ("subtract", ("positive", "negative"), "positive"),
        ("subtract", ("nonnegative", "positive"), "any"),
        ("negate", ("nonnegative",), "nonpositive"),
        ("times", ("nonzero", "nonzero"), "nonzero"),
        ("over", ("positive", "negative"), "negative"),
        ("over", ("nonnegative", "nonzero"), "any"),
        ("over", ("positive", "nonnegative"), "any"),  # nothing says that the bottom is not 0
        ("power", ("any",), "nonnegative"),
        ("call", ("positive",), "any"),
        ("name", (), "any"),
    ],
)
def test_the_sign_of_a_written_expression(kind: str, parts: tuple[str, ...], sign: str) -> None:
    assert written_sign(kind, "", 2, parts) == sign


def test_signs_that_fit() -> None:
    signs = ("positive", "nonnegative", "nonzero", "negative", "nonpositive", "zero", "any")
    wanted = {
        "positive": {"positive"},
        "nonnegative": {"positive", "nonnegative", "zero"},
        "nonzero": {"positive", "negative", "nonzero"},
        "nonpositive": {"negative", "nonpositive", "zero"},
        "negative": {"negative"},
        "zero": {"zero"},
    }
    for want, good in wanted.items():
        assert {s for s in signs if fits(s, want)} == good


@pytest.mark.parametrize(
    "text",
    [
        "",
        "x",
        "x =",
        "= x",
        "x == 1",
        "x = 1 = 2",
        "x = 2 a",
        "x = 2(a)",
        "x = a b",
        "x = (a",
        "x = a)",
        "x = a^b",
        "x = a^0.5",
        "x = a^2^3",
        "x = a^99",
        "x = sinh(a)",
        "x = sqrt()",
        "x = q",
        "x = 1/0",
        "x = 1/(a - a)",
        "x = sqrt(-1)",
        "x = log(0)",
        "x = a'''''",
        "x = __import__('os')",
        "x = a; b = 2",
        "x = a # b",
        "x = \u00b2a",
    ],
)
def test_what_is_no_formula_is_refused(text: str) -> None:
    reader = Reader(dict.fromkeys(NAMES, "any"), varying=("a",))
    with pytest.raises(FormulaError):
        reader.read(text)


def test_an_error_names_the_place() -> None:
    reader = Reader(dict.fromkeys(NAMES, "any"))
    says = {
        "x = a +": "before the end",
        "x = (a": "before the end",
        "x = a)": "before ')'",
        "x = 2 a": "expected '*' before 'a'",
        "x = 2(a)": "expected '*' before '('",
    }
    for text, place in says.items():
        with pytest.raises(FormulaError, match=re.escape(f"{place} in {text!r}")):
            reader.read(text)


def test_a_formula_of_an_audited_project_cannot_keep_the_reader_busy() -> None:
    reader = Reader(dict.fromkeys(NAMES, "any"))
    hostile = [
        "(" * 3000 + "x" + ")" * 3000 + " = 1",
        "(" * 60 + "x" + ")" * 60 + " = 1",
        "(((x + a + b + c)^24)^24)^24 = 1",
        "(x + a + b + c + 1)^24*(x - a + b - c + 2)^24 = 1",
        "x = " + "+".join(["1"] * 3000),
        "x = " + "+".join(["1"] * 900),
        "x = " + "*".join(["a"] * 900),
        "x = a" + "'" * 900,
        "x = " + "9" * 1000,
    ]
    for text in hostile:
        start = time.perf_counter()
        with pytest.raises(FormulaError):
            reader.read(text)
        assert time.perf_counter() - start < 5
    assert reader.read("x = " + "-" * 1901 + "a").zero == name("x") + name("a")
    start = time.perf_counter()
    reader.read("x = " + "sqrt(" * 38 + "a" + ")" * 38)
    reader.read("x = " + "log(1 + " * 38 + "a" + ")" * 38)
    assert time.perf_counter() - start < 5


def test_a_value_is_written_as_it_is_read() -> None:
    """The text of a value is the name of a function of it, so two values never share one."""
    reader = Reader(dict.fromkeys(NAMES, "any"))
    rng = random.Random(4)
    seen = 0
    while seen < 300:
        text = _expression(rng, 3)
        try:
            value = reader.expression(text)
        except FormulaError:  # it divides by 0
            continue
        seen += 1
        assert reader.expression(str(value)) == value, text
    assert reader.expression("x^3/x") == Ratio(name("x") ** 2)
    assert str(reader.expression("(a + b)/((a - b)^2*c)")) == "(a + b)/((a - b)^2*c)"
    assert reader.read("sqrt(x/(a + b)) = sqrt(x/a + b)").zero != ZERO


def test_the_tree_of_a_formula_is_the_one_that_was_written() -> None:
    left, relation, right = parse("F = -G*m/r^2")
    assert (left.text, relation) == ("F", "=")
    assert right.kind == "negate"
    assert right.parts[0].kind == "over"
    assert right.names() == {"G", "m", "r"}
    assert parse_expression("x''").power == 2
    assert parse_expression("(x')'").kind == "rate"


# --- polynomials -----------------------------------------------------------------------------


def _polynomial(rng: random.Random, terms: int) -> Polynomial:
    out = ZERO
    for _ in range(terms):
        term = constant(Fraction(rng.randint(-6, 6), rng.randint(1, 3)))
        for quantity in NAMES:
            term = term * name(quantity) ** rng.randint(0, 2)
        out = out + term
    return out


@pytest.mark.parametrize("seed", range(12))
def test_polynomials_keep_the_laws_of_arithmetic(seed: int) -> None:
    rng = random.Random(seed)
    a, b, c = (_polynomial(rng, rng.randint(1, 5)) for _ in range(3))
    values = {n: Fraction(rng.randint(-9, 9), rng.randint(1, 5)) for n in NAMES}

    def at(p: Polynomial) -> Fraction:
        got = p.at(values).constant()
        assert got is not None
        return Fraction(got)

    assert at(a * b + c) == at(a) * at(b) + at(c)
    assert at(a - b) == at(a) - at(b)
    assert at(a**3) == at(a) ** 3
    assert a * (b + c) == a * b + a * c
    assert (a + b) - b == a
    if a and b:
        assert (a * b).divided(b) == a
        size, plain = a.primitive()
        assert plain * size == a
        assert all(isinstance(v, int) for v in plain.terms.values())
        assert plain.ordered()[0][1] > 0
    assert a.with_({"x": b}).at(values) == a.at({**values, "x": at(b)})
    assert (a * b).derivative("x") == a.derivative("x") * b + a * b.derivative("x")
    assert hash(a) == hash(_polynomial(random.Random(seed), 0) + a)


def test_division_says_when_nothing_divides() -> None:
    x, a = name("x"), name("a")
    assert (x**2 - a**2).divided(x - a) == x + a
    assert (x**2 + a**2).divided(x - a) is None
    assert (x**2 + a).divided(x) is None
    assert (x * a).divided(x**2) is None
    assert (x + ONE).divided(x**2 + x) is None  # 1/x is no polynomial
    assert (x * a + a).divided(x**2 * a + x * a) is None
    assert ZERO.divided(x) == ZERO
    with pytest.raises(ZeroDivisionError):
        x.divided(ZERO)


def test_a_polynomial_is_written_as_it_is_read() -> None:
    reader = Reader(dict.fromkeys(NAMES, "any"))
    rng = random.Random(5)
    for _ in range(60):
        polynomial = _polynomial(rng, 4)
        assert reader.expression(str(polynomial)).top == polynomial
        assert reader.expression(polynomial.ascending()).top == polynomial
    assert str(ZERO) == ZERO.ascending() == "0"
    assert (ONE - name("x") ** 2).ascending() == "1 - x^2"


def test_terms_are_written_from_the_highest_power_down() -> None:
    x, y, z = name("x"), name("y"), name("z")
    assert str((x + y) ** 3 + z + ONE) == "x^3 + 3*x^2*y + 3*x*y^2 + y^3 + z + 1"
    assert str(y**2 * x + x**2 * z - y) == "x^2*z + x*y^2 - y"
    assert ((x + y) ** 2 + x + ONE).ascending() == "1 + x + x^2 + 2*x*y + y^2"


def test_the_part_that_all_terms_share_and_what_is_left() -> None:
    x, y = name("x"), name("y")
    both = x**2 * y * 4 - x**3 * 6
    assert both.common() == (("x", 2),)
    assert both.over((("x", 2),)) == y * 4 - x * 6
    assert (ZERO.common(), ZERO.degree(), ONE.degree("x"), both.degree("y")) == ((), 0, 0, 1)
    for wrong in ((("x", 3),), (("x", 1), ("y", 1)), (("z", 1),)):
        with pytest.raises(ArithmeticError):
            both.over(wrong)
    # what does not divide every term divides nothing
    assert both.divided(x * y) is None
    assert both.divided(x**3) is None
    assert both.divided(x**2 * -2) == x * 3 - y * 2


def test_a_primitive_polynomial_has_whole_numbers_and_begins_with_a_plus() -> None:
    x, y = name("x"), name("y")
    assert ZERO.primitive() == (Fraction(1), ZERO)
    assert (x * Fraction(1, 2)).primitive() == (Fraction(1, 2), x)
    assert (x * Fraction(-4, 3) + y * 2).primitive() == (Fraction(-2, 3), x * 2 - y * 3)


def test_a_product_that_is_too_long_is_refused() -> None:
    long = Polynomial({((f"x{i}", 1),): 1 for i in range(2100)})
    with pytest.raises(TooLarge):
        long * long


@pytest.mark.parametrize("power", [2, 3, 5])
def test_whole_roots(power: int) -> None:
    for value in [0, 1, 2, 7, 8, 9, 10, 27, 243, 10**30, 10**30 + 1, 3**40 * 2**15]:
        expected = next((r for r in _candidates(value, power) if r**power == value), None)
        assert whole_root(value, power) == expected


def _candidates(value: int, power: int) -> list[int]:
    if power == 2:
        return [isqrt(value)]
    near = round(value ** (1 / power))
    return [max(near + d, 0) for d in range(-2000, 2001)] if near < 10**9 else [near]
