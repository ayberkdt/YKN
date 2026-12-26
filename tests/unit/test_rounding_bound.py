"""The bound of a rounding error: no error seen may exceed it, and it is as sharp as published."""

from __future__ import annotations

import decimal
import math
import random
from collections.abc import Callable
from contextlib import suppress
from decimal import Decimal
from fractions import Fraction

import pytest

from ykn.rounding import (
    ACCURACY,
    Bounder,
    Builder,
    Program,
    Step,
    Test,
    Undecided,
    exactly,
    prove,
    run,
    unreachable,
)
from ykn.rounding.bound import Elsewhere
from ykn.rounding.intervals import Interval

Box = dict[str, Interval]


class Term:
    """Writes the steps of an expression as Python carries it out."""

    def __init__(self, builder: Builder, step: int) -> None:
        self.builder, self.step = builder, step

    def _of(self, other: object) -> Term:
        if isinstance(other, Term):
            return other
        value = Fraction(repr(other)) if isinstance(other, float) else Fraction(str(other))
        return Term(self.builder, self.builder.number(value))

    def do(self, op: str, *others: object) -> Term:
        args = [self.step, *(self._of(o).step for o in others)]
        return Term(self.builder, self.builder.apply(op, *args))

    def __add__(self, o: object) -> Term:
        return self.do("add", o)

    def __radd__(self, o: object) -> Term:
        return self._of(o).do("add", self)

    def __sub__(self, o: object) -> Term:
        return self.do("subtract", o)

    def __rsub__(self, o: object) -> Term:
        return self._of(o).do("subtract", self)

    def __mul__(self, o: object) -> Term:
        return self.do("multiply", o)

    def __rmul__(self, o: object) -> Term:
        return self._of(o).do("multiply", self)

    def __truediv__(self, o: object) -> Term:
        return self.do("divide", o)

    def __rtruediv__(self, o: object) -> Term:
        return self._of(o).do("divide", self)

    def __neg__(self) -> Term:
        return self.do("negate")

    def __pow__(self, n: int | Fraction) -> Term:
        return Term(self.builder, self.builder.power(self.step, n))


def program(write: Callable[..., Term], names: str) -> Program:
    builder = Builder()
    result = write(*(Term(builder, builder.input(name)) for name in names.split()))
    return Program(tuple(builder.steps), result.step)


def sin(x: Term) -> Term:
    return x.do("sin")


def cos(x: Term) -> Term:
    return x.do("cos")


# --- random programs ------------------------------------------------------------------------------

decimal_digits = decimal.Context(prec=120, Emin=-999999, Emax=999999)
UNARY = (*("negate", "absolute", "sqrt"), *(n for n in ACCURACY if n not in {"power", "raise"}))
UNARY = tuple(n for n in UNARY if n not in {"hypot", "atan2"})
BINARY = ("add", "subtract", "multiply", "divide") * 3 + (
    "maximum",
    "minimum",
    "hypot",
    "atan2",
    "raise",
)
EXPONENTS = (2, 3, 0, 1, -1, -2, Fraction(1, 2), Fraction(3, 2), Fraction(-7, 3), 5)


def random_number(pick: random.Random) -> Fraction:
    return pick.choice(
        [
            Fraction(pick.randint(-9, 9)),
            Fraction(pick.randint(-999, 999), pick.choice([10, 100, 1000])),
            Fraction(2) ** pick.randint(-6, 6),
            Fraction(pick.uniform(-3, 3)),
        ]
    )


def random_program(pick: random.Random) -> Program:
    builder = Builder()
    pool = [builder.input(name) for name in "xyz"[: pick.randint(1, 3)]]
    pool += [builder.number(random_number(pick)) for _ in range(pick.randint(0, 2))]
    if pick.random() < 0.2:
        pool.append(builder.constant(pick.choice(["pi", "e"])))

    def operand() -> int:
        return pool[-1 - min(int(pick.expovariate(0.5)), len(pool) - 1)]

    for _ in range(pick.randint(1, pick.choice([3, 8, 25]))):
        kind = pick.random()
        if kind < 0.35:
            pool.append(builder.apply(pick.choice(UNARY), operand()))
        elif kind < 0.45:
            pool.append(builder.power(operand(), pick.choice(EXPONENTS)))
        elif kind < 0.53:
            op = pick.choice(["total", "dot", "fsum", "hypot"])
            count = pick.randint(1, 4) * (2 if op == "dot" else 1)
            pool.append(builder.apply(op, *(operand() for _ in range(count))))
        else:
            pool.append(builder.apply(pick.choice(BINARY), operand(), operand()))
    return Program(tuple(builder.steps), pool[-1]).needed()


def random_box(pick: random.Random, names: tuple[str, ...]) -> Box:
    box = {}
    for name in names:
        low = pick.choice([0.0, float(pick.randint(-3, 3)), pick.uniform(-4, 4)])
        if pick.random() < 0.2:
            low = pick.uniform(-1, 1) * 10.0 ** pick.randint(-12, 6)
        width = 10.0 ** pick.uniform(-9, 0.7)
        box[name] = (low, low + (0.0 if pick.random() < 0.05 else width))
    return box


@pytest.mark.parametrize("seed", range(12))
def test_no_error_exceeds_its_bound(seed: int) -> None:
    pick = random.Random(seed)
    decided = 0
    for _ in range(150):
        todo = random_program(pick)
        box = random_box(pick, todo.inputs)
        bounds = []
        with suppress(Undecided):
            bounds.append(Bounder(todo).on(box))
        if pick.random() < 0.4:
            wider = prove(todo, box, boxes=pick.choice([1, 3, 15]))
            if not wider.open:
                bounds.append(wider)  # type: ignore[arg-type]  # the same fields are looked at
        if not bounds:
            continue
        decided += 1
        for _ in range(6):
            at = {n: pick.choice([lo, hi, pick.uniform(lo, hi)]) for n, (lo, hi) in box.items()}
            try:
                found, exact = run(todo, at), exactly(todo, at)
            except (OverflowError, decimal.Overflow):
                continue
            with decimal.localcontext(decimal_digits):
                error = abs(Decimal(found) - exact) - Decimal("1e-45") * (1 + abs(exact))
                for bound in bounds:
                    assert error <= Decimal(bound.error), (todo, box, at)
                    assert exact == 0 or error <= abs(exact) * Decimal(bound.relative)
                    low, high = bound.value
                    assert low <= found <= high, (todo, box, at)
    assert decided > 60


# --- how sharp it is -----------------------------------------------------------------------------

SPACE = {"u": (-100.0, 100.0), "v": (20.0, 20000.0), "t": (-30.0, 50.0)}


def doppler(u: Term, v: Term, t: Term) -> Term:
    t1 = 331.4 + 0.6 * t
    return (-t1 * v) / ((t1 + u) * (t1 + u))


def turbine(v: Term, w: Term, r: Term) -> Term:
    return 3 + 2 / (r * r) - 0.125 * (3 - 2 * v) * (w * w * r * r) / (1 - v) - 4.5


def sine(x: Term) -> Term:
    x3 = x * x * x
    return x - x3 / 6 + x3 * x * x / 120 - x3 * x * x * x * x / 5040


@pytest.mark.parametrize(
    ("write", "box", "published"),
    [
        (doppler, SPACE, 1.29e-13),
        (turbine, {"v": (-4.5, -0.3), "w": (0.4, 0.9), "r": (3.8, 7.8)}, 1.67e-14),
        (
            lambda a, b, c: -(a * b) - 2 * b * c - a - c,
            dict.fromkeys(("a", "b", "c"), (-15.0, 15.0)),
            2.95e-13,
        ),
        (lambda x: 4 * x / (1 + x / 1.11), {"x": (0.1, 0.3)}, 2.50e-16),
        (lambda x: 4 * x * x / (1 + (x / 1.11) * (x / 1.11)), {"x": (0.1, 0.3)}, 1.60e-16),
        (sine, {"x": (-1.57079632679, 1.57079632679)}, 4.44e-16),
    ],
    ids=["doppler1", "turbine1", "rigidBody1", "verhulst", "predatorPrey", "sine"],
)
def test_as_sharp_as_published(write: Callable[..., Term], box: Box, published: float) -> None:
    """FPTaylor with improved rounding, table II of arXiv:1507.03331; inputs are rounded there."""
    found = prove(program(write, " ".join(box)), box, rounded=True)
    assert found.error <= published * 1.005  # printed with three digits
    assert found.floor <= found.error <= 1.05 * found.floor or found.boxes >= 1999
    assert not found.open


def newton(mean: Term, e: Term) -> Term:
    angle = mean + e * sin(mean)
    for _ in range(20):
        angle = angle - (angle - e * sin(angle) - mean) / (1 - e * cos(angle))
    return angle


@pytest.mark.parametrize(
    ("write", "roundings"),
    [
        (lambda a, b, c, d: 0.5 * a * (b * b) * c * d, 4),  # a half moves the exponent only
        (lambda a, b, c, d: a * b / (c * d), 3),
        (lambda a, b, c, d: (a / b + c * d).do("sqrt"), 2),  # a root halves what it is given
        (lambda a, b, c, d: a * b - c * (0 - d), 2),  # a sum of numbers with one sign
        (lambda a, b, c, d: (a * b).do("atan") * c / d, 5),  # the library is allowed two
        (lambda a, b, c, d: (a * b).do("log1p") / (c * d), 6),  # and here three
    ],
)
def test_the_proportions_in_a_product_do_not_depend_on_the_box(
    write: Callable[..., Term], roundings: float
) -> None:
    """Each factor runs over nine powers of ten, and one box is enough."""
    builder = Builder()
    whole = write(*(Term(builder, builder.input(n)) for n in "abcd"))
    todo = Program(tuple(builder.steps), whole.step)
    box = dict.fromkeys("abcd", (1e-4, 1e5))
    found = Bounder(todo).on(box)
    assert 2**-53 <= found.relative <= roundings * 2**-53 * (1 + 1e-12)
    pick = random.Random(3)
    for _ in range(3000):
        at = {n: 10 ** pick.uniform(-4, 5) for n in "abcd"}
        exact = exactly(todo, at)
        assert abs(Decimal(run(todo, at)) - exact) <= Decimal(found.relative) * abs(exact)


def test_what_cancels_makes_the_proportions_larger() -> None:
    builder = Builder()
    x, y = (Term(builder, builder.input(n)) for n in "xy")
    less = x * x * 1.1 - y * y
    todo = Program(tuple(builder.steps), less.step)
    near = Bounder(todo).on({"x": (3.0, 3.1), "y": (2.9, 3.0)})
    far = Bounder(todo).on({"x": (30.0, 31.0), "y": (2.9, 3.0)})
    assert far.relative < 5e-16 < 2e-15 < near.relative < 1e-14
    assert Bounder(todo).on({"x": (3.0, 3.1), "y": (2.9, 3.4)}).relative == math.inf


def test_a_product_next_to_the_smallest_floats_has_no_proportion() -> None:
    builder = Builder()
    x = Term(builder, builder.input("x"))
    square = x * x
    todo = Program(tuple(builder.steps), square.step)
    assert Bounder(todo).on({"x": (1e-150, 1.0)}).relative <= 2**-53
    assert Bounder(todo).on({"x": (1e-160, 1.0)}).relative > 1e-10  # it may be rounded to 49 bits


def test_an_iteration_that_converges_forgets_its_errors() -> None:
    """Twenty Newton steps for Kepler's equation; interval arithmetic alone loses every digit."""
    box = {"mean": (1.0, 1.5), "e": (0.1, 0.3)}
    todo = program(newton, "mean e")
    assert len(todo.steps) > 180
    found = prove(todo, box, boxes=300)
    assert found.error < 6e-16
    assert found.relative < 4e-16
    pick = random.Random(3)
    for _ in range(30):
        at = {name: pick.uniform(*side) for name, side in box.items()}
        assert abs(Decimal(run(todo, at)) - exactly(todo, at)) <= Decimal(found.error)
    # the first steps count for next to nothing
    assert sum(found.parts[:40]) < 1e-3 * sum(found.parts)


def test_more_boxes_never_give_a_larger_bound() -> None:
    todo = program(doppler, "u v t")
    errors = [prove(todo, SPACE, boxes=n, enough=1.0).error for n in (1, 3, 9, 33, 129, 513)]
    assert errors == sorted(errors, reverse=True)
    assert errors[-1] < errors[0] / 2
    assert prove(todo, SPACE, boxes=129) == prove(todo, SPACE, boxes=129)


# --- what needs no rounding ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("write", "box"),
    [
        (lambda x, y: x - y, {"x": (1.0, 2.0), "y": (1.0, 2.0)}),  # Sterbenz
        (lambda x, y: x + y, {"x": (-2.0, -1.0), "y": (1.0, 2.0)}),
        (lambda x, y: y - x, {"x": (-2.0, -1.0), "y": (-2.0, -1.0)}),
        (lambda x, y: x + y, {"x": (0.0, 0.0), "y": (-7.0, 3.0)}),
        (lambda x, y: x * 0.5, {"x": (1.0, 9.0), "y": (0.0, 0.0)}),
        (lambda x, y: -x / 8, {"x": (1.0, 9.0), "y": (0.0, 0.0)}),
        (lambda x, y: (-x).do("absolute"), {"x": (-1.0, 9.0), "y": (0.0, 0.0)}),
        (lambda x, y: x.do("maximum", y).do("minimum", 3), {"x": (-9.0, 9.0), "y": (0.0, 5.0)}),
        (lambda x, y: x + y, {"x": (0.0, 1e-308), "y": (0.0, 1e-308)}),  # below normal floats
        (lambda x, y: x**1 * y**0, {"x": (1.0, 9.0), "y": (1.0, 9.0)}),
        (lambda x, y: Term(x.builder, x.builder.number(3)) * 7 - 11, {"x": (0.0, 0.0)}),
    ],
)
def test_exact_operations_add_nothing(write: Callable[..., Term], box: Box) -> None:
    assert Bounder(program(write, "x y")).on({"y": (0.0, 0.0), **box}).error == 0.0


def test_numbers_and_constants_bring_their_own_error() -> None:
    builder = Builder()
    tenth = Program((Step("number", value=Fraction(1, 10)),), 0)
    missing = float(abs(Fraction(0.1) - Fraction(1, 10)))
    assert missing <= Bounder(tenth).on({}).error <= missing * (1 + 1e-15)
    assert Bounder(Program((Step("number", value=Fraction(1, 8)),), 0)).on({}).error == 0.0
    known = {"pi": "3.14159265358979323846264338327950", "e": "2.71828182845904523536028747135266"}
    for name, digits in known.items():
        found = Bounder(Program((Step("constant", name=name),), 0)).on({})
        missing = float(abs(Fraction(getattr(math, name)) - Fraction(digits)))
        assert missing <= found.error <= missing * (1 + 1e-9)
        assert found.value[0] <= getattr(math, name) <= found.value[1]
    # An exponent that is no float is a step with an error of its own.
    x = builder.input("x")
    assert builder.steps[builder.power(x, Fraction(3, 2))].op == "power"
    third = builder.steps[builder.power(x, Fraction(1, 3))]
    assert third.op == "raise"
    assert builder.steps[third.args[1]].value == Fraction(1, 3)


def test_inputs_with_an_error_of_their_own() -> None:
    todo = program(lambda x, y: x * y, "x y")
    box = {"x": (2.0, 3.0), "y": (4.0, 5.0)}
    plain = Bounder(todo).on(box)
    assert plain.error == pytest.approx(math.ulp(8.0) / 2, rel=1e-14)
    assert plain.follows == pytest.approx({"x": 5.0, "y": 3.0}, rel=1e-14)
    measured = Bounder(todo, errors={"x": 1e-3}).on(box)
    assert 5e-3 < measured.error < 5.01e-3
    rounded = Bounder(todo, rounded=True).on(box)
    assert plain.error + 5 * math.ulp(2.0) / 2 + 3 * math.ulp(4.0) / 2 <= rounded.error < 3.6e-15


# --- where there is no answer --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("write", "box", "reason"),
    [
        (lambda x: 1 / x, (-1.0, 1.0), "a divisor may be zero"),
        (lambda x: x.do("sqrt"), (-1.0, 1.0), "square root"),
        (lambda x: x.do("log"), (0.0, 1.0), "logarithm"),
        (lambda x: x.do("acos"), (0.5, 1.5), "arccosine"),
        (lambda x: x.do("asin"), (0.5, 1.5), "arcsine"),
        (lambda x: x.do("tan"), (1.0, 2.0), "tangent"),
        (lambda x: x.do("exp"), (700.0, 710.0), "too large"),
        (lambda x: x * x, (0.0, 1e200), "too large"),
        (lambda x: x.do("raise", 0.3), (0.0, 1.0), "power"),
        (lambda x: x.do("atan2", -1), (-1.0, 1.0), "angle"),
    ],
)
def test_a_box_with_a_point_where_nothing_is_defined(
    write: Callable[..., Term], box: Interval, reason: str
) -> None:
    todo = program(write, "x")
    with pytest.raises(Undecided, match=reason):
        Bounder(todo).on({"x": box})
    found = prove(todo, {"x": box}, boxes=200)
    assert found.error == math.inf
    assert reason in found.open[0].reason
    # the boxes that stay open lie around the point
    assert max(part.box["x"][1] - part.box["x"][0] for part in found.open) < 0.1 * (box[1] - box[0])


def test_a_root_at_zero() -> None:
    """The derivative has no limit there; the error of the root does."""
    side = (-1e-3, 2e-3)
    distance = program(lambda x, y: (x * x + y * y).do("sqrt"), "x y")
    found = prove(distance, {"x": side, "y": side})
    assert not found.open
    # the root of the error of the squares, which are at most 8e-6: sqrt(1.7e-21)
    assert found.error < 5e-11
    pick = random.Random(1)
    for _ in range(300):
        at = {name: pick.uniform(*side) * 10.0 ** -pick.randint(0, 200) for name in ("x", "y")}
        assert abs(Decimal(run(distance, at)) - exactly(distance, at)) <= Decimal(found.error)
    # an operand without an error does no harm at all
    root = Bounder(program(lambda x: x.do("sqrt"), "x")).on({"x": (0.0, 4.0)})
    assert root.error == pytest.approx(math.ulp(1.0) / 2, rel=1e-14)
    assert root.follows == {"x": math.inf}
    # below 0 there is no root, however near
    near = prove(program(lambda x: (1 - x * x).do("sqrt"), "x"), {"x": (0.0, 1.0)}, boxes=300)
    assert near.open == () or "square root" in near.open[0].reason


def test_a_function_that_is_not_looked_into() -> None:
    with pytest.raises(ValueError, match="nothing is known about the result of solve"):
        Bounder(Program((Step("input", name="x"), Step("call", (0,), name="solve")), 1))


# --- ways through a function ---------------------------------------------------------------------


def test_only_the_points_that_go_this_way_count() -> None:
    builder = Builder()
    x = Term(builder, builder.input("x"))
    root, half = x.do("sqrt"), Term(builder, builder.number(Fraction(1, 2)))
    zero = Term(builder, builder.number(0))
    above = Program(tuple(builder.steps), root.step, (Test("<", x.step, zero.step, False),))
    found = prove(above, {"x": (-4.0, 4.0)})
    assert not found.open
    assert found.value[0] >= 0.0
    assert found.error == pytest.approx(math.ulp(1.0) / 2, rel=1e-14)
    below = Program(tuple(builder.steps), half.step, (Test("<", x.step, zero.step, True),))
    assert prove(below, {"x": (-4.0, 4.0)}).error == 0.0
    nowhere = prove(below, {"x": (0.0, 4.0)})
    assert nowhere.empty
    with pytest.raises(Elsewhere):
        Bounder(below).on({"x": (0.0, 4.0)})
    same = Program(tuple(builder.steps), x.step, (Test("=", x.step, half.step, True),))
    assert prove(same, {"x": (0.0, 4.0)}).value == (0.5, 0.5)
    assert prove(same, {"x": (1.0, 4.0)}).empty


def _way(*tests: tuple[str, Term, Term, bool]) -> Program:
    first = tests[0][1]
    said = tuple(Test(relation, a.step, b.step, holds) for relation, a, b, holds in tests)
    return Program(tuple(first.builder.steps), first.step, said)


def test_a_way_that_no_input_takes() -> None:
    builder = Builder()
    x, y = (Term(builder, builder.input(n)) for n in "xy")
    zero, one = (Term(builder, builder.number(n)) for n in (0, 1))
    product, square = x * y, x * x
    box = {"x": (0.5, 2.0), "y": (0.5, 2.0)}
    below = _way(("<", product, one, True))
    assert not unreachable(below, box)
    assert unreachable(below, {"x": (1.5, 2.0), "y": (0.7, 2.0)})
    # in one box this looks possible: the box has to be divided
    apart = _way(("<", product, one, True), ("<", x, y, False), ("<", x + y, 3 * one, False))
    assert not unreachable(apart, {"x": (0.1, 3.0), "y": (0.1, 3.0)})
    assert unreachable(apart, {"x": (0.6, 2.0), "y": (0.6, 2.0)})
    # what is a square is not below 0, though its rounding error could reach there
    assert unreachable(_way(("<", square, zero, True)), {"x": (0.0, 2.0), "y": (0.5, 2.0)})


def test_a_way_that_contradicts_itself() -> None:
    builder = Builder()
    x, y = (Term(builder, builder.input(n)) for n in "xy")
    tenth = Term(builder, builder.number(Fraction(1, 10)))
    half = Term(builder, builder.number(Fraction(1, 2)))
    box = {"x": (0.0, 1.0), "y": (0.0, 1.0)}
    for others in (
        [("<", x, y, True), ("<", y, x, True)],
        [("<", x, y, True), ("=", x, y, True)],
        [("<", x, y, False), ("<", y, x, False), ("=", x, y, False)],
        [("<", x, half, True), ("<", x, half, False)],
    ):
        assert unreachable(_way(*others), box, boxes=1)
    assert not unreachable(_way(("<", x, y, False), ("<", y, x, False)), box)  # they are equal
    # 0.1 is no float: what holds for the number need not hold for the float next to it
    assert not unreachable(_way(("<", x, tenth, True), ("<", x, tenth, False)), box)
    # and what is computed may go one way in floats and the other as it is meant
    computed = [("<", x * 0.1, y, True), ("<", x * 0.1, y, False)]
    assert not unreachable(_way(*computed), box)


def test_a_test_of_computed_values_says_how_near_it_can_go_wrong() -> None:
    builder = Builder()
    x = Term(builder, builder.input("x"))
    size = x * 0.1
    limit = Term(builder, builder.number(Fraction(1, 5)))
    way = Program(tuple(builder.steps), size.step, (Test("<", size.step, limit.step, True),))
    gap = prove(way.gap(way.tests[0]), {"x": (1.0, 3.0)})
    assert 0 < gap.error < 1e-16  # farther from the limit than this, floats take the same way
    assert prove(way, {"x": (1.0, 3.0)}, boxes=60).value[1] < 0.21
    assert prove(way, {"x": (2.1, 3.0)}).empty


def test_steps_that_only_a_test_uses_do_not_count() -> None:
    builder = Builder()
    x = Term(builder, builder.input("x"))
    result = x * 3
    other = (x * 0.7) / 3
    one = Term(builder, builder.number(1))
    way = Program(tuple(builder.steps), result.step, (Test("<", other.step, one.step, True),))
    plain = Program(tuple(builder.steps), result.step)
    box = {"x": (1.0, 2.0)}
    assert Bounder(way).on(box).error == Bounder(plain).on(box).error
    assert len(way.needed().steps) == len(builder.steps) > len(plain.needed().steps)
