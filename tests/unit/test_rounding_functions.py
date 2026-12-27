"""Elementary functions from integers: against known digits, identities, decimals and mpmath."""

from __future__ import annotations

import math
import random
from decimal import Context, Decimal, localcontext
from fractions import Fraction

import pytest

from ykn.rounding.bound import ACCURACY, Bounder, wrong_here
from ykn.rounding.functions import (
    FUNCTIONS,
    enclose,
    near,
    pi,
    power,
    quadrant,
    to_float_down,
    to_float_up,
)
from ykn.rounding.program import Program, Step, exactly

INF = math.inf


def value(found: tuple[int, int]) -> Fraction:
    n, s = found
    return Fraction(n, 1 << s) if s >= 0 else Fraction(n << -s)


def off(found: tuple[int, int], exact: Fraction | Decimal) -> Fraction:
    """The relative error, in proportion to the value that was found."""
    n = value(found)
    return abs(n - Fraction(exact)) / abs(n)


# Digits as printed in tables (OEIS A000796, A049469, A049470, A002162, A001113).
DIGITS = {
    ("sin", 1): "0.84147098480789650665250232163029899962256306079837",
    ("cos", 1): "0.54030230586813971740093660744297660373231042061792",
    ("log", 2): "0.69314718055994530941723212145817656807550013436025",
    ("exp", 1): "2.71828182845904523536028747135266249775724709369995",
}


def test_against_printed_digits() -> None:
    printed = Fraction("3.14159265358979323846264338327950288419716939937510")
    assert abs(Fraction(pi(160), 1 << 160) - printed) < Fraction(1, 10**47)
    for (name, x), digits in DIGITS.items():
        assert off(near(name, Fraction(x), 150), Fraction(digits)) < Fraction(1, 1 << 150), name


def arguments(name: str, count: int, seed: int = 7) -> list[float]:
    pick = random.Random(f"{name}{seed}")
    out = []
    for k in range(count):
        x = pick.uniform(1, 2) * 2.0 ** pick.uniform(-30, 9 if k % 3 else 2)
        x = x if pick.random() < 0.5 else -x
        if name in ("asin", "acos"):
            x = pick.uniform(-1, 1) if k % 2 else math.copysign(1 - abs(x) % 1e-6, x)
        elif name == "atanh":
            x = pick.uniform(-1, 1) if k % 2 else math.copysign(1 - abs(x) % 1e-6, x)
            x = math.nextafter(x, 0.0) if abs(x) == 1 else x
        elif name == "acosh":
            x = 1 + abs(x) * (1 if k % 2 else 2.0**-40)
        elif name in ("log", "log2", "log10"):
            x = abs(x) if k % 2 else 1 + x * 2.0**-11
            x = abs(x) or 1.5
        elif name == "log1p" and x <= -1:
            x = -1 + 2.0 ** -pick.uniform(0, 50)
        elif name in ("sin", "cos", "tan") and k % 4 == 0:
            x = round(x) * math.pi / 2 or 1e22  # where nearly everything cancels
        out.append(x)
    return out


@pytest.mark.parametrize("name", FUNCTIONS)
def test_the_functions_agree_with_each_other(name: str) -> None:
    """Every function has an identity with others that would show an error in the last bits."""
    bits, tiny = 120, Fraction(1, 1 << 112)

    def at(function: str, x: Fraction) -> Fraction:
        return value(near(function, x, bits + 30))

    for x in map(Fraction, arguments(name, 60)):
        if x == 0:
            continue
        found = value(near(name, x, bits))
        if name in ("sin", "cos"):
            other = at("cos" if name == "sin" else "sin", x)
            pairs = [(found**2, 1 - other**2)]
        elif name == "tan":
            pairs = [(found * at("cos", x), at("sin", x))]
        elif name in ("asin", "acos", "atan", "asinh", "acosh", "atanh"):
            pairs = [(at(name.removeprefix("a"), found), x)]
        elif name in ("sinh", "cosh", "tanh", "expm1"):
            up = at("exp", x)
            down = 1 / up
            formula = {
                "sinh": (up - down) / 2,
                "cosh": (up + down) / 2,
                "tanh": (up - down) / (up + down),
                "expm1": up - 1,
            }[name]
            if abs(x) < Fraction(1, 1000):
                continue  # the formula cancels; the test with decimals looks there
            pairs = [(found, formula)]
        elif name == "exp":
            pairs = [(at("log", found), x), (found * at("exp", -x), Fraction(1))]
        elif name == "log1p":
            pairs = [(found, at("log", 1 + x))]
        elif name in ("log2", "log10"):
            base = Fraction(2 if name == "log2" else 10)
            pairs = [(found * at("log", base), at("log", x))]
        else:
            pairs = [(at("exp", found), x)]
        for one, two in pairs:
            assert abs(one - two) <= tiny * max(abs(two), Fraction(1, 1000)), (name, float(x))


@pytest.mark.parametrize("name", ["exp", "log", "log10", "expm1", "log1p"])
def test_against_decimals(name: str) -> None:
    with localcontext(Context(prec=90, Emin=-99999, Emax=99999)):
        for x in arguments(name, 80, seed=2):
            d = Decimal(x)
            exact = {
                "exp": lambda d=d: d.exp(),
                "log": lambda d=d: d.ln(),
                "log10": lambda d=d: d.log10(),
                "expm1": lambda d=d: d.exp() - 1,
                "log1p": lambda d=d: (1 + d).ln(),
            }[name]()
            if exact:
                assert off(near(name, x, 100), exact) < Fraction(1, 1 << 100), (name, x)


def test_powers_against_decimals() -> None:
    pick = random.Random(5)
    with localcontext(Context(prec=90, Emin=-99999, Emax=99999)):
        for _ in range(200):
            x, y = 2.0 ** pick.uniform(-20, 20), pick.choice([0.5, 1.5, pick.uniform(-9, 9)])
            exact = (Decimal(x).ln() * Decimal(y)).exp()
            assert off(power(x, y, 90), exact) < Fraction(1, 1 << 90), (x, y)
    assert power(1.0, 7.5, 60) == power(3.0, 0.0, 60) == (1, 0)


@pytest.mark.parametrize("name", FUNCTIONS)
def test_two_floats_hold_the_value_and_the_c_library_is_as_exact_as_assumed(name: str) -> None:
    """The accuracy of the C library is an assumption; here it is looked at on this machine."""
    for x in arguments(name, 400, seed=3):
        if name in ("exp", "sinh", "cosh", "expm1") and abs(x) > 700:
            continue
        low, high = enclose(name, x)
        exact = value(near(name, x, 90))
        assert Fraction(low) <= exact <= Fraction(high), (name, x)
        assert high <= math.nextafter(math.nextafter(low, INF), INF), (name, x)
        error = abs(Fraction(getattr(math, name)(x)) - exact)
        ulp = Fraction(math.ulp(max(abs(low), abs(high))))
        assert error <= Fraction(ACCURACY[name]) * ulp, (name, x, float(error / ulp))


def test_inverse_hyperbolic_functions_near_their_ends() -> None:
    """Their series there, worked out by hand: ``atanh(x) = x + x^3/3 + ...`` and so on."""
    small = Fraction(1, 1 << 60)
    for name, sign in (("asinh", Fraction(-1, 6)), ("atanh", Fraction(1, 3))):
        assert off(near(name, small, 200), small + sign * small**3) < Fraction(1, 1 << 200)
        assert near(name, -small, 90) == tuple(
            sign * n for sign, n in zip((-1, 1), near(name, small, 90), strict=True)
        )
    # acosh(1 + d)^2 = 2 d - d^2 / 3 + 4 d^3 / 45 - ...
    square = value(near("acosh", 1 + small, 200)) ** 2
    assert abs(square / (2 * small - small**2 / 3) - 1) < Fraction(1, 1 << 119)
    for name, x in (("acosh", 0.5), ("acosh", -3.0), ("atanh", 1.0), ("atanh", -2.0)):
        with pytest.raises(ValueError, match=name):
            near(name, x, 60)
    assert enclose("asinh", 1e308)[0] == pytest.approx(math.log(2) + math.log(1e308))


def test_a_library_that_is_known_to_be_wrong_gets_no_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ``sinh`` of GNU libc 2.44 is off by more than its own value at one known input."""
    assert wrong_here("exp") == wrong_here("sinh") == ""
    wrong_here.cache_clear()
    right = math.sinh
    monkeypatch.setattr(math, "sinh", lambda x: right(x) * (1 + 2e3))
    program = Program((Step("input", name="x"), Step("sinh", (0,))), 1)
    with pytest.raises(ValueError, match=r"the error of GNU libc 2\.44, for which no bound holds"):
        Bounder(program)
    monkeypatch.undo()
    wrong_here.cache_clear()
    assert Bounder(program).program == program


def test_exact_values_and_the_ends_of_the_floats() -> None:
    assert enclose("exp", 0.0) == enclose("cos", 0.0) == enclose("cosh", 0.0) == (1.0, 1.0)
    for name in ("sin", "tan", "asin", "atan", "sinh", "tanh", "expm1", "log1p"):
        assert enclose(name, 0.0) == enclose(name, -0.0) == (0.0, 0.0)
    assert enclose("log", 1.0) == enclose("acos", 1.0) == enclose("log2", 1.0) == (0.0, 0.0)
    largest = math.nextafter(INF, 0.0)
    assert enclose("exp", 1e9) == enclose("sinh", 1e9) == enclose("cosh", -1e9) == (largest, INF)
    assert enclose("sinh", -1e9) == (-INF, -largest)
    assert enclose("exp", -1e9) == (0.0, 5e-324)
    assert enclose("expm1", -1e9) == (-1.0, math.nextafter(-1.0, 0.0))
    assert enclose("tanh", 1e9) == (math.nextafter(1.0, 0.0), 1.0)
    assert enclose("tanh", -1e9) == (-1.0, -math.nextafter(1.0, 0.0))
    assert enclose("asin", 1.0)[0] <= math.pi / 2 <= enclose("asin", 1.0)[1]
    assert enclose("acos", -1.0)[0] <= math.pi <= enclose("acos", -1.0)[1]
    assert enclose("sin", 5e-324) == (0.0, 1e-323)
    assert enclose("log", 5e-324)[0] < -744 < enclose("log", 1.7e308)[0]
    assert value(near("tanh", Fraction(10**9), 60)) == 1
    with pytest.raises(OverflowError):
        near("exp", Fraction(10**9), 60)


@pytest.mark.parametrize("x", [-1.0, -3.0, -1e30])
def test_a_logarithm_that_does_not_exist_is_refused(x: float) -> None:
    """Until 27 December 2026 the series for ``log1p(-3)`` went on for ever (V-182)."""
    with pytest.raises(ValueError, match="the logarithm of a number that is not positive"):
        near("log1p", x, 60)


def test_where_a_function_has_no_value_neither_has_the_exact_program() -> None:
    def of(step: Step, *args: float) -> Decimal:
        inputs = tuple(Step("input", name=f"x{k}") for k in range(len(args)))
        given = {f"x{k}": x for k, x in enumerate(args)}
        return exactly(Program((*inputs, step), len(args)), given, 40)

    for name, x in (("log", 0.0), ("log2", 0.0), ("log10", 0.0), ("log1p", -1.0), ("acosh", 1e-60)):
        with pytest.raises(ValueError, match=r"logarithm|acosh"):
            of(Step(name, (0,)), x)
        with pytest.raises(ValueError, match=r"domain|expected"):
            getattr(math, name)(x)
    for below in (Fraction(-1), Fraction(-1, 2)):
        with pytest.raises(ZeroDivisionError):
            of(Step("power", (0,), value=below), 0.0)
        with pytest.raises(ZeroDivisionError):
            of(Step("raise", (0, 1)), 0.0, float(below))
    for base, by in ((0.0, 0.0), (0.0, 0.5), (0.0, 3.0), (-2.0, 3.0), (-2.0, -4.0), (4.0, 0.5)):
        assert float(of(Step("raise", (0, 1)), base, by)) == base**by


def test_floats_below_and_above() -> None:
    third = (1 << 200) // 3
    low, high = to_float_down(third, 200), to_float_up(third, 200)
    assert high == math.nextafter(low, 1.0)
    assert Fraction(low) < Fraction(third, 1 << 200) < Fraction(high)
    assert to_float_down(3, 1) == to_float_up(3, 1) == 1.5
    assert to_float_down(3, -2) == to_float_up(3, -2) == 12.0
    largest = math.nextafter(INF, 0.0)
    assert (to_float_down(1, -2000), to_float_up(1, -2000)) == (largest, INF)
    assert (to_float_down(-1, -2000), to_float_up(-1, -2000)) == (-INF, -largest)
    assert (to_float_down(1, 2000), to_float_up(1, 2000)) == (0.0, 5e-324)


def test_quadrants() -> None:
    for k in range(-9, 10):
        assert quadrant(k * math.pi / 2 + 0.1) == k
        assert quadrant((k + 1) * math.pi / 2 - 0.1) == k
    assert (quadrant(0.0), quadrant(1e-300), quadrant(-1e-300)) == (0, 0, -1)
    # The float nearest to pi lies below pi, and twice as far below for 2 pi.
    assert (quadrant(math.pi), quadrant(math.nextafter(math.pi, 4.0))) == (1, 2)


def test_against_mpmath() -> None:
    mpmath = pytest.importorskip("mpmath")
    mp = mpmath.mp.clone()
    mp.prec = 400
    for name in FUNCTIONS:
        exact = {"log2": lambda x: mp.log(x, 2)}.get(name) or getattr(mp, name)
        for x in arguments(name, 150, seed=11):
            if abs(x) > 690 and name in ("exp", "sinh", "cosh", "expm1"):
                continue
            n, s = near(name, x, 100)
            found, true = mp.mpf(n) * mp.mpf(2) ** -s, exact(mp.mpf(x))
            assert abs(found - true) <= abs(found) * mp.mpf(2) ** -100, (name, x)
