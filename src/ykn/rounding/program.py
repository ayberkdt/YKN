"""A computation as a list of steps, as floats carry it out and as it is meant.

A :class:`Step` is one operation on earlier steps. A :class:`Program` is the list with the step
that is the result. What each step means is a real number; :func:`run` says what the steps give in
the floats of this machine, :func:`exactly` what they give in decimals that are long enough.

The steps are what :mod:`ykn.reading` finds in the source of a function and what
:mod:`ykn.rounding.bound` proves a bound for. Two steps with the same operation on the same operands
are one step: a computer rounds them in the same way.
"""

from __future__ import annotations

import decimal
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import cache
from typing import Final

from ykn.rounding.functions import near, pi
from ykn.rounding.special import SPECIAL, special

__all__ = [
    "BASIC",
    "CONSTANTS",
    "LIBRARY",
    "SELECTING",
    "SPECIAL",
    "SUMS",
    "Builder",
    "Program",
    "Step",
    "Test",
    "exactly",
    "in_floats",
    "run",
    "some_steps",
    "value_of",
]

#: Operations of IEEE 754: the result is the float that is nearest to the exact one.
BASIC: Final = ("add", "subtract", "multiply", "divide", "sqrt")
#: Functions of the C library; how near their results are is not fixed by a standard.
LIBRARY: Final = (
    "exp",
    "log",
    "sin",
    "cos",
    "tan",
    "asin",
    "acos",
    "atan",
    "sinh",
    "cosh",
    "tanh",
    "asinh",
    "acosh",
    "atanh",
    "expm1",
    "log1p",
    "log2",
    "log10",
    "power",  # the exponent is a number that is a float, kept in ``value``
    "raise",  # x ** y
    "hypot",  # of any number of sides
    "atan2",
)
#: Sums of any number of operands. ``total`` and ``dot`` (``a b + c d + ...``, the operands in
#: pairs) are added in an order that the caller does not know; ``fsum`` rounds the exact sum once.
SUMS: Final = ("total", "dot", "fsum")
#: Operations without any rounding: the result is one of the operands, or its negative.
SELECTING: Final = ("negate", "absolute", "maximum", "minimum")
#: The exact difference of two floats, which no computer forms: what a comparison looks at.
GAP: Final = "gap"
#: Numbers that no decimal ends.
CONSTANTS: Final = {"pi": math.pi, "e": math.e}


@dataclass(frozen=True, slots=True)
class Step:
    """One operation.

    ``op`` is ``input``, ``number``, ``constant``, one of the lists above or ``call``: a function
    that is not looked into and stands for whatever it returns.
    """

    op: str
    args: tuple[int, ...] = ()
    #: The value of a number, or the exponent of a ``power``.
    value: Fraction | None = None
    #: The name of an input, a constant or a called function; a number may have one too.
    name: str = ""


@dataclass(frozen=True, slots=True)
class Test:
    """A comparison that decides whether the steps are the ones that are carried out.

    ``relation`` is ``<`` or ``=``; ``holds`` says which way it went.
    """

    relation: str
    left: int
    right: int
    holds: bool

    __test__ = False  # no test of pytest


@dataclass(frozen=True, slots=True)
class Program:
    """Steps in an order in which each comes after its operands, and the step of the result.

    With ``tests`` it is one way through a function: the steps count where all of them went as
    they say.
    """

    steps: tuple[Step, ...]
    result: int
    tests: tuple[Test, ...] = ()

    @property
    def inputs(self) -> tuple[str, ...]:
        return tuple(s.name for s in self.steps if s.op == "input")

    def needed(self) -> Program:
        """The same result without the steps that neither it nor a test uses."""
        keep = {self.result, *(i for t in self.tests for i in (t.left, t.right))}
        for i in range(max(keep), -1, -1):
            if i in keep:
                keep.update(self.steps[i].args)
        order = {old: new for new, old in enumerate(sorted(keep))}
        steps = tuple(
            Step(s.op, tuple(order[a] for a in s.args), s.value, s.name)
            for i, s in enumerate(self.steps)
            if i in keep
        )
        tests = tuple(Test(t.relation, order[t.left], order[t.right], t.holds) for t in self.tests)
        return Program(steps, order[self.result], tests)

    def at(self, step: int) -> Program:
        """The steps of another result, without the tests."""
        return Program(self.steps, step).needed()

    def gap(self, test: Test) -> Program:
        """The difference of the two sides of a test, computed as they are."""
        steps = (*self.steps, Step(GAP, (test.left, test.right)))
        return Program(steps, len(self.steps)).needed()


@dataclass(slots=True)
class Builder:
    """Collects steps, each only once."""

    steps: list[Step] = field(default_factory=list)
    _known: dict[Step, int] = field(default_factory=dict)

    def add(self, step: Step) -> int:
        if step not in self._known:
            self._known[step] = len(self.steps)
            self.steps.append(step)
        return self._known[step]

    def input(self, name: str) -> int:
        return self.add(Step("input", name=name))

    def number(self, value: Fraction | int, name: str = "") -> int:
        return self.add(Step("number", value=Fraction(value), name=name))

    def constant(self, name: str) -> int:
        return self.add(Step("constant", name=name))

    def apply(self, op: str, *args: int) -> int:
        return self.add(Step(op, args))

    def power(self, base: int, exponent: Fraction | int) -> int:
        """``base ** exponent``; an exponent that is no float is rounded in a step of its own."""
        exponent = Fraction(exponent)
        if exponent.denominator.bit_count() == 1 and float(exponent) == exponent:
            return self.add(Step("power", (base,), exponent))
        return self.apply("raise", base, self.number(exponent))


# --- in floats ----------------------------------------------------------------------------------

_FLOAT: Final[dict[str, Callable[..., float]]] = {
    "add": lambda a, b: a + b,
    "subtract": lambda a, b: a - b,
    "multiply": lambda a, b: a * b,
    "divide": lambda a, b: a / b,
    "negate": lambda a: -a,
    "absolute": abs,
    "maximum": max,
    "minimum": min,
    "raise": lambda a, b: a**b,
    GAP: lambda a, b: a - b,
    "total": lambda *a: sum(a),
    "dot": lambda *a: sum(x * y for x, y in zip(a[::2], a[1::2], strict=True)),
    "fsum": lambda *a: math.fsum(a),
    **{
        name: getattr(math, name)
        for name in ("sqrt", "hypot", *LIBRARY, *SPECIAL)
        if name not in ("power", "raise")
    },
}


def run(program: Program, values: Mapping[str, float]) -> float:
    """What the steps give in floats on this machine.

    Raises what the operations raise (``ZeroDivisionError``, ``ValueError``, ``OverflowError``)
    and ``LookupError`` for a function that is not looked into.
    """
    found: dict[int, float] = {}
    in_floats(program.steps, range(len(program.steps)), values, found)
    return found[program.result]


def in_floats(
    steps: Sequence[Step],
    order: Iterable[int],
    values: Mapping[str, float | Fraction],
    found: dict[int, float],
) -> None:
    """Work out the steps of ``order`` one after the other in floats, and add them to ``found``.

    What a function returns that is not looked into is taken from ``values``: ``solve#7``.
    """
    for i in order:
        step = steps[i]
        args = [found[a] for a in step.args]
        if step.op == "input":
            found[i] = float(values[step.name])
        elif step.op == "number":
            assert step.value is not None
            found[i] = float(step.value)
        elif step.op == "constant":
            found[i] = CONSTANTS[step.name]
        elif step.op == "call":
            try:
                found[i] = float(values[f"{step.name}#{i}"])
            except KeyError:
                raise LookupError(f"nothing is known about the result of {step.name}") from None
        elif step.op == "power":
            assert step.value is not None
            whole = step.value.denominator == 1
            found[i] = args[0] ** (int(step.value) if whole else float(step.value))
        else:
            found[i] = _FLOAT[step.op](*args)
        if isinstance(found[i], complex):  # Python gives one for a root of a negative number
            raise ValueError("a complex number comes out")


# --- as it is meant ------------------------------------------------------------------------------


@cache
def _pi_decimal(digits: int) -> decimal.Decimal:
    bits = digits * 4
    with decimal.localcontext(decimal.Context(prec=digits + 5)):
        return decimal.Decimal(pi(bits)) / decimal.Decimal(1 << bits)


def exactly(
    program: Program, values: Mapping[str, float | Fraction], digits: int = 60
) -> decimal.Decimal:
    """The value that the steps mean, with ``digits`` digits in every operation.

    Not a proof: the errors of the operations are not followed. With 60 digits they are far below
    those of floats unless a result loses more than 40 digits to cancellation.
    """
    return every_step(program, values, digits)[program.result]


def every_step(
    program: Program, values: Mapping[str, float | Fraction], digits: int = 60
) -> list[decimal.Decimal]:
    """The values of all steps, as :func:`exactly` works them out."""
    context = decimal.Context(prec=digits, Emin=-999999, Emax=999999)
    with decimal.localcontext(context):
        found: list[decimal.Decimal] = []
        for step in program.steps:
            found.append(_exact_step(step, [found[i] for i in step.args], values, digits))
        return found


def some_steps(
    steps: Sequence[Step],
    wanted: Sequence[int],
    values: Mapping[str, float | Fraction],
    digits: int,
    known: Mapping[int, decimal.Decimal] | None = None,
) -> dict[int, decimal.Decimal]:
    """The values of a few steps and of everything they rest on, without those in ``known``.

    What a function returns that is not looked into is taken from ``values``, under its name and
    its number: ``solve#7``.
    """
    found = dict(known or {})
    more_steps(steps, wanted, values, digits, found)
    return found


def more_steps(
    steps: Sequence[Step],
    wanted: Sequence[int],
    values: Mapping[str, float | Fraction],
    digits: int,
    found: dict[int, decimal.Decimal],
) -> None:
    """The same, added to what was ``found`` before."""
    needed, waiting = set[int](), [i for i in wanted if i not in found]
    while waiting:
        i = waiting.pop()
        needed.add(i)
        waiting += [a for a in steps[i].args if a not in found and a not in needed]
    with decimal.localcontext(decimal.Context(prec=digits, Emin=-999999, Emax=999999)):
        for i in sorted(needed):
            step = steps[i]
            if step.op == "call":
                found[i] = _decimal(Fraction(values[f"{step.name}#{i}"]))
            else:
                found[i] = _exact_step(step, [found[a] for a in step.args], values, digits)


def value_of(step: Step, args: Sequence[decimal.Decimal], digits: int) -> decimal.Decimal:
    """What one operation gives for these numbers."""
    return _exact_step(step, args, {}, digits)


def _exact_step(
    step: Step,
    args: Sequence[decimal.Decimal],
    values: Mapping[str, float | Fraction],
    digits: int,
) -> decimal.Decimal:
    match step.op:
        case "input":
            return _decimal(Fraction(values[step.name]))
        case "number":
            assert step.value is not None
            return _decimal(step.value)
        case "constant":
            return _pi_decimal(digits) if step.name == "pi" else decimal.Decimal(1).exp()
        case "call":
            raise LookupError(f"nothing is known about the result of {step.name}")
        case "add":
            return args[0] + args[1]
        case "subtract" | "gap":
            return args[0] - args[1]
        case "total" | "fsum":
            return sum(args, decimal.Decimal(0))
        case "dot":
            pairs = zip(args[::2], args[1::2], strict=True)
            return sum((a * b for a, b in pairs), decimal.Decimal(0))
        case "multiply":
            return args[0] * args[1]
        case "divide":
            return args[0] / args[1]
        case "negate":
            return -args[0]
        case "absolute":
            return abs(args[0])
        case "maximum":
            return max(args)
        case "minimum":
            return min(args)
        case "sqrt":
            return args[0].sqrt()
        case "hypot":
            return sum((a * a for a in args), decimal.Decimal(0)).sqrt()
        case "atan2":
            return _angle(args[0], args[1], digits)
        case "power":
            assert step.value is not None
            if step.value == 0:
                return decimal.Decimal(1)  # also of 0, as in floats
            return _raised(args[0], _decimal(step.value))
        case "raise":
            return _raised(args[0], args[1])
        case "exp":
            return args[0].exp()
        case "log" | "log10" | "log2" if not args[0]:  # minus infinity is no value here
            raise ValueError("the logarithm of 0")
        case "log":
            return args[0].ln()
        case "log10":
            return args[0].log10()
        case "log2":
            return args[0].ln() / decimal.Decimal(2).ln()
        case "erf" | "erfc" | "gamma" | "lgamma" | "cbrt":
            return special(step.op, args[0], digits)
    if args[0].adjusted() > 400:
        raise OverflowError(f"{step.op} of a number beyond every float")
    if args[0].adjusted() < -digits:
        # The series starts with x, with 1, or (arccosine) with pi / 2.
        if step.op in ("cos", "cosh"):
            return decimal.Decimal(1)
        if step.op == "acosh":
            raise ValueError("acosh of a number below 1")
        return _pi_decimal(digits) / 2 if step.op == "acos" else +args[0]
    if abs(args[0]) > 5 * digits and step.op in ("sinh", "cosh", "expm1"):
        # exp(-|x|) is far below the last digit of 1, and more so of exp(|x|)
        if step.op == "expm1":
            return args[0].exp() if args[0] > 0 else decimal.Decimal(-1)
        half = abs(args[0]).exp() / 2
        return half.copy_sign(args[0]) if step.op == "sinh" else half
    n, s = near(step.op, Fraction(args[0]), digits * 4)
    if s < 0:
        return decimal.Decimal(n << -s)
    return decimal.Decimal(n) / decimal.Decimal(1 << s)


def _raised(base: decimal.Decimal, power: decimal.Decimal) -> decimal.Decimal:
    """``base ** power`` for any number as the power, as floats have it."""
    if not base:
        if power < 0:
            raise ZeroDivisionError("0 to a negative power")
        return decimal.Decimal(0 if power else 1)
    if power == power.to_integral_value() and abs(power) < 10**6:
        return base ** int(power)
    return (base.ln() * power).exp()


def _angle(y: decimal.Decimal, x: decimal.Decimal, digits: int) -> decimal.Decimal:
    """The angle of the point ``(x, y)``, as ``atan2`` gives it."""
    if x == 0 and y == 0:
        return decimal.Decimal(0)
    half = _pi_decimal(digits) / 2
    if abs(y) > abs(x):
        side = _exact_step(Step("atan"), [x / y], {}, digits)
        return half.copy_sign(y) - side
    side = _exact_step(Step("atan"), [y / x], {}, digits)
    return side if x > 0 else side + (2 * half).copy_sign(y)


def _decimal(value: Fraction) -> decimal.Decimal:
    return decimal.Decimal(value.numerator) / decimal.Decimal(value.denominator)
