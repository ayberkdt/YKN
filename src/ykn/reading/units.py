"""Changes of units that code makes before or after it computes something (ADR-0055).

A function takes pascals and the formula in its docstring wants pounds per square inch, so the
code begins with ``P = P/psi``. The formula then holds for what the argument has become, and not
for the argument. Such a step is told by its number: a power of ten, or one of the numbers below,
which are what a unit is by its definition. Any other number is a part of the formula, and half of
something is never a change of units.
"""

from __future__ import annotations

import decimal
from collections.abc import Collection, Iterator, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from typing import Final

from ykn.reading.points import numbers_in
from ykn.rounding.program import Step, some_steps

__all__ = ["ANGLES", "UNITS", "changed", "same_unit", "undone"]

_DIGITS: Final = 40
#: How far a rounded number may be from the unit that is meant: 6894.76 for psi.
_CLOSE: Final = Decimal("2e-5")
_INCH: Final = Fraction("0.0254")
_FOOT: Final = Fraction("0.3048")
_MILE: Final = Fraction("1609.344")
_POUND: Final = Fraction("0.45359237")
_GRAVITY: Final = Fraction("9.80665")
_GALLON: Final = 231 * _INCH**3
_ATMOSPHERE: Final = Fraction(101325)
_BTU: Final = Fraction("1055.05585262")
#: Units that are defined by a number of others, in SI units; angles without their factor pi.
UNITS: Final[Mapping[str, Fraction]] = {
    "minute": Fraction(60),
    "hour": Fraction(3600),
    "day": Fraction(86400),
    "week": Fraction(604800),
    "Julian year": Fraction(31557600),
    "inch": _INCH,
    "foot": _FOOT,
    "yard": 3 * _FOOT,
    "mile": _MILE,
    "nautical mile": Fraction(1852),
    "astronomical unit": Fraction(149597870700),
    "inch^2": _INCH**2,
    "foot^2": _FOOT**2,
    "inch^3": _INCH**3,
    "foot^3": _FOOT**3,
    "gallon": _GALLON,
    "barrel": 42 * _GALLON,
    "pound": _POUND,
    "ounce": _POUND / 16,
    "short ton": 2000 * _POUND,
    "long ton": 2240 * _POUND,
    "slug": _POUND * _GRAVITY / _FOOT,
    "pound-force": _POUND * _GRAVITY,  # not the kilogram-force, whose number is that of g
    "atm": _ATMOSPHERE,
    "torr": _ATMOSPHERE / 760,
    "psi": _POUND * _GRAVITY / _INCH**2,
    "calorie": Fraction("4.184"),
    "calorie (IT)": Fraction("4.1868"),
    "Btu": _BTU,
    "horsepower": 550 * _FOOT * _POUND * _GRAVITY,
    "electronvolt": Fraction("1.602176634e-19"),
    "knot": Fraction(1852, 3600),
    "mile per hour": _MILE / 3600,
    "foot per minute": _FOOT / 60,
    "foot^3 per minute": _FOOT**3 / 60,
    "gallon per minute": _GALLON / 60,
    "barrel per day": 42 * _GALLON / 86400,
    "pound per hour": _POUND / 3600,
    "pound per foot^3": _POUND / _FOOT**3,
    "foot pound-force": _FOOT * _POUND * _GRAVITY,
    "Btu per hour": _BTU / 3600,
    "Btu per (hour foot degree Fahrenheit)": _BTU / 3600 / _FOOT * Fraction(9, 5),
    "Btu per (hour foot^2 degree Fahrenheit)": _BTU / 3600 / _FOOT**2 * Fraction(9, 5),
    "degree Rankine": Fraction(5, 9),
}
ANGLES: Final[Mapping[str, Fraction]] = {
    "degree": Fraction(1, 180),
    "arcminute": Fraction(1, 180 * 60),
    "arcsecond": Fraction(1, 180 * 3600),
    "revolution per minute": Fraction(2, 60),
}
#: Units with so few digits that ten times their number is anything: 18, 36, 600.
_BY_THOUSANDS: Final = frozenset({"minute", "hour", "day", "week", "degree Rankine"})
#: What lies between two temperature scales.
_BETWEEN: Final = {Fraction("273.15"): "Celsius", Fraction("459.67"): "Fahrenheit"}


@lru_cache(maxsize=1024)
def same_unit(value: Decimal) -> str:
    """The unit whose size a number is, or empty: 6.8947 for psi in kilopascals.

    A power of ten has the name ``10^n``; a unit times a power of ten is that unit too, and so is
    one through it.
    """
    if value <= 0:
        return ""
    with decimal.localcontext(decimal.Context(prec=_DIGITS)):
        power = value.log10().to_integral_value()
        if power and abs(value.scaleb(-int(power)) - 1) < Decimal("1e-12"):
            return f"10^{power}"
        pi = _value([Step("constant", name="pi")])
        for table, times in ((UNITS, Decimal(1)), (ANGLES, pi)):
            for name, size in table.items():
                own = Decimal(size.numerator) / Decimal(size.denominator) * times
                by = 3 if name in _BY_THOUSANDS else 1
                for ratio in (value / own, value * own):
                    steps = (ratio.log10() / by).to_integral_value()
                    if abs(ratio.scaleb(-by * int(steps)) - 1) < _CLOSE:
                        return name
    return ""


def _value(steps: Sequence[Step]) -> Decimal:
    return some_steps(steps, [len(steps) - 1], {}, _DIGITS)[len(steps) - 1]


#: How a step comes from another one: times a number, or with a number added.
_Change = tuple[int, Decimal, Decimal]


def _change(step: Step, known: Mapping[int, Decimal]) -> Iterator[_Change]:
    """The step that another one is times or plus a number, with both; for ``2*pi`` each of them."""
    if step.op not in ("multiply", "divide", "add", "subtract") or len(step.args) != 2:
        return
    one, two = step.args
    pairs = [(two, one)] if step.op in ("divide", "subtract") else [(two, one), (one, two)]
    for number, other in pairs:
        if number not in known or (step.op == "divide" and not known[number]):
            continue
        value = known[number]
        with decimal.localcontext(decimal.Context(prec=_DIGITS)):
            match step.op:
                case "multiply":
                    yield other, value, Decimal(0)
                case "divide":
                    yield other, 1 / value, Decimal(0)
                case "add":
                    yield other, Decimal(1), value
                case _:
                    yield other, Decimal(1), -value


def _unit(times: Decimal, plus: Decimal) -> str:
    """Which change of units it is to multiply by one number and to add the other one."""
    scale = _BETWEEN.get(abs(Fraction(plus)).limit_denominator(1000), "") if plus else ""
    if plus and not scale:
        return ""
    size = same_unit(times)
    if not size and times != 1:
        return ""
    return " and ".join(filter(None, (size, scale)))


def _in_decibels(times: Decimal, plus: Decimal) -> str:
    """Whether a number takes decibels to a natural logarithm: ``alpha/(10*log10(e))``."""
    with decimal.localcontext(decimal.Context(prec=_DIGITS)):
        for size in (Decimal(10).ln() / 10, Decimal(10).ln() / 20):
            if not plus and any(abs(ratio - 1) < _CLOSE for ratio in (times / size, times * size)):
                return "decibel"
    return ""


def changed(
    steps: Sequence[Step], renewed: Collection[int] = ()
) -> dict[int, list[tuple[int, str]]]:
    """For each input the steps that are that input in other units, with their names.

    The number of a decibel can be a part of a formula, unless the code goes on calling it by the
    name of the input; such steps are ``renewed``.
    """
    known = numbers_in(steps)
    of: dict[int, _Change] = {}
    out: dict[int, list[tuple[int, str]]] = {}
    for i, step in enumerate(steps):
        for before, times, plus in _change(step, known):
            start, first, added = of.get(before, (before, Decimal(1), Decimal(0)))
            if steps[start].op != "input" or (added and times != 1):
                continue
            with decimal.localcontext(decimal.Context(prec=_DIGITS)):
                of[i] = start, first * times, added + plus
            name = _unit(*of[i][1:]) or (_in_decibels(*of[i][1:]) if i in renewed else "")
            if name:
                out.setdefault(start, []).append((i, name))
    return out


def undone(steps: Sequence[Step], result: int) -> Iterator[tuple[int, str]]:
    """What a result was before its units were changed, one change after the other."""
    known = numbers_in(steps)
    waiting = [(result, Decimal(1), Decimal(0))]
    seen = {result}
    while waiting:
        step, times, plus = waiting.pop(0)
        for before, factor, added in _change(steps[step], known):
            if before in seen or (plus and factor != 1) or (added and times != 1):
                continue
            seen.add(before)
            with decimal.localcontext(decimal.Context(prec=_DIGITS)):
                whole = before, times * factor, plus + added
            waiting.append(whole)
            if name := _unit(*whole[1:]):
                yield before, name
