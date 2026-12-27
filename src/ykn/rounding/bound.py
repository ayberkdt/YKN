"""How far the result of a computation in floats can be from the exact one: a proven bound.

Let ``f`` be the function that the steps of a program mean and ``F(x, r)`` the same steps with an
error ``r[j]`` added to the result of step ``j``. What a computer gives is ``F(x, r)`` for some
errors that IEEE 754 limits: ``|r[j]| <= E[j]``. By the mean value theorem ::

    F(x, r) - f(x) = sum over j of  dF/dr[j] (x, t r) * r[j]      for some 0 <= t <= 1

so the size of the difference is at most ``sum(A[j] * E[j])``, where ``A[j]`` is the largest size of
that derivative anywhere between. One pass forward encloses every value and gives ``E``, one pass
backward gives ``A`` (reverse differentiation). Nothing is neglected: the enclosures hold the
values with every smaller error too, so there is no remainder of second order.

A second pass forward follows the errors in proportion to the values: the proportions of the
factors of a product add up, whatever the factors are. For a formula of products, quotients, roots
and sums of numbers with one sign that is sharp over any range, where the first way has to divide
the box. Each result has the smaller of the two bounds.

A box in which the enclosures are too wide is divided (:mod:`ykn.rounding.search`).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from typing import Final

from ykn.rounding import linear
from ykn.rounding.functions import enclose, near, pi
from ykn.rounding.intervals import (
    ONE,
    ZERO,
    Interval,
    Undecided,
    absolute,
    add,
    angle,
    apply,
    divide,
    hypot,
    magnitude,
    meet,
    multiply,
    negate,
    of,
    power_of,
    raised,
    slope,
    square,
    square_root,
    subtract,
    widen,
)
from ykn.rounding.linear import Linear, Shares
from ykn.rounding.program import CONSTANTS, LIBRARY, SELECTING, SPECIAL, Program, Step, Test

__all__ = ["ACCURACY", "Bounder", "Box", "Elsewhere", "Local"]

Box = Mapping[str, Interval]

#: Largest error taken for a function of the C library, in units in the last place of the result.
#: An assumption, not a theorem: no standard fixes these errors and no proof covers them. The
#: numbers are the largest errors that Gladman, Innocente, Mather, Ozaki and Zimmermann found in the
#: libraries of Linux (GNU, Musl), macOS and Windows ("Accuracy of Mathematical Functions ...",
#: August 2026, table 3), rounded up to the next half; ``log2`` is off by 1.08 on Windows with
#: Python 3.11. NumPy's own tests allow no more. For ``asinh``, ``acosh`` and ``atanh`` the largest
#: number of any library in the table is taken. What the table calls a bug is in :data:`BROKEN`.
ACCURACY: Final[dict[str, float]] = {
    "exp": 1.5,
    "log": 1.0,
    "sin": 1.0,
    "cos": 1.0,
    "tan": 4.0,
    "asin": 1.0,
    "acos": 1.5,
    "atan": 1.0,
    "sinh": 3.0,
    "cosh": 3.0,
    "tanh": 3.0,
    "asinh": 2.5,
    "acosh": 3.5,
    "atanh": 3.0,
    "expm1": 3.5,
    "log1p": 1.5,
    "log2": 2.0,
    "log10": 2.0,
    "power": 1.0,
    "raise": 1.0,
    "hypot": 1.5,
    "atan2": 2.0,
}

#: Inputs at which a library that was released gives a wrong number, and which library that was. The
#: same authors found that the ``sinh`` of GNU libc 2.44 is off by more than 1e19 units there.
BROKEN: Final[dict[str, tuple[float, str]]] = {
    "sinh": (float.fromhex("0x1.2b705c15abeb9p+5"), "GNU libc 2.44"),
}


@cache
def wrong_here(function: str) -> str:
    """Why no bound holds for a function on this machine; empty when nothing is known against it."""
    if function in SPECIAL:
        return f"how near the C library comes to {function} is not known here, so no bound holds"
    if function not in BROKEN:
        return ""
    x, library = BROKEN[function]
    low, high = enclose(function, x)
    value = getattr(math, function)(x)
    slack = ACCURACY[function] * math.ulp(high)
    if low - slack <= value <= high + slack:
        return ""
    return (
        f"{function}({x:.6g}) is {low:.6g}, and the C library of this machine gives {value:.6g}: "
        f"the error of {library}, for which no bound holds"
    )


#: Half the distance between two floats next to 0: the largest rounding error below normal floats.
_LEAST: Final = 5e-324
_NORMAL: Final = 2.0**-1022
#: The largest relative error of one rounding.
_UNIT: Final = 2.0**-53
_MINUS: Final[Interval] = (-1.0, -1.0)
#: Whole powers up to this are followed as products.
_MOST_TIMES: Final = 64
_QUARTER_TURN: Final = 1.57


@dataclass(frozen=True, slots=True)
class Local:
    """What is known in one box."""

    #: No result is farther from the exact one than this.
    error: float
    #: Every exact result, and every one computed, lies in here.
    value: Interval
    #: How much of the bound comes from each step.
    parts: tuple[float, ...]
    #: How strongly the result follows each input, at most: |df/dx|.
    follows: dict[str, float]
    #: The largest error in proportion to the exact result, as the proportions give it.
    ratio: float = math.inf

    @property
    def relative(self) -> float:
        """The largest error in proportion to the exact result; infinite where that may be 0."""
        least = absolute(self.value)[0]
        return min(self.ratio, _up(self.error / least)) if least > 0.0 else math.inf


class Elsewhere(Exception):
    """No point of the box goes the way that the tests of the program describe."""


def _up(value: float) -> float:
    return math.nextafter(value, math.inf)


def _down(value: float) -> float:
    return math.nextafter(value, -math.inf)


def _product(a: float, b: float) -> float:
    """The product of two sizes, rounded up."""
    return _up(a * b) if a and b else 0.0


def _both(a: float, b: float) -> float:
    """``(1 + a) (1 + b) - 1``: one error in proportion after the other, rounded up."""
    return _up(_up(a + b) + _product(a, b)) if a and b else a or b


def _repeated(a: float, times: int) -> float:
    out = 0.0
    for _ in range(times):
        out = _both(out, a)
    return out


def _stretched(value: Interval, ratio: float) -> Interval:
    """All that differs from a number in ``value`` by at most so much in proportion."""
    low, high = value
    least = _down(low - _product(ratio, abs(low)))
    most = _up(high + _product(ratio, abs(high)))
    return max(least, 0.0) if low >= 0.0 else least, min(most, 0.0) if high <= 0.0 else most


def _below(a: float) -> float:
    """``1 / (1 - a) - 1``: what an error in the denominator does to a quotient."""
    return _up(a / math.nextafter(1.0 - a, 0.0)) if a < 0.5 else math.inf


def _total(sizes: Iterable[float]) -> float:
    total = 0.0
    for size in sizes:
        if size:
            total = _up(total + size)
    return total


class _Forward:
    """Encloses the steps one after the other."""

    def __init__(
        self,
        program: Program,
        box: Box,
        accuracy: Mapping[str, float],
        inputs: Mapping[str, float],
        rounded: bool,
    ) -> None:
        self.steps = program.steps
        self.program_inputs, self.program_tests = program.inputs, program.tests
        #: The share that stands for the place of each input in its interval.
        self.own: dict[str, int] = {}
        self.accuracy = accuracy
        self.inputs = inputs
        self.rounded = rounded
        self.tests: dict[int, list[Test]] = {}
        for test in program.tests:
            self.tests.setdefault(max(test.left, test.right), []).append(test)
        self.shares = Shares()
        #: With and without the rounding error of the step itself.
        self.values: list[Interval] = []
        self.exact: list[Interval] = []
        self.errors: list[float] = []
        self.linear: list[Linear] = []
        #: Whether both the exact value and the one computed are at least 0. Rounding never changes
        #: a sign, but an enclosure that is widened by an error may reach below 0.
        self.above: list[bool] = []
        #: The largest error of a value in proportion to the exact one, with all that it carries.
        self.ratios: list[float] = []
        for i, step in enumerate(program.steps):
            self._step(step, box)
            self.above.append(self._nonnegative(step, self.exact[i]))
            self.ratios.append(self._ratio(i, step))
            if self.errors[i] and self.ratios[i] < math.inf:
                # Each value is within this proportion of the exact one: over a wide range that
                # says more about the small values than the largest error of all does.
                near = _stretched(self.exact[i], self.ratios[i])
                self.values[i] = meet(self.values[i], near)
            for test in self.tests.get(i, ()):
                apart = _possible(test, self._signed(test.left), self._signed(test.right))
                if not (apart and _possible(test, self._gap(test), ZERO)):
                    raise Elsewhere

    def _between(self, test: Test) -> Linear:
        """The left side of a test minus the right one, without what both have in common."""
        left, right = self.linear[test.left], self.linear[test.right]
        return linear.combine(left, 1.0, right, -1.0, self.shares)

    def _gap(self, test: Test) -> Interval:
        try:
            return linear.interval(self._between(test))
        except Undecided:
            return -math.inf, math.inf

    def pulls(self) -> dict[str, float]:
        """How much each input moves the sides of the tests apart, in proportion to the rest."""
        out = dict.fromkeys(self.program_inputs, 0.0)
        for test in self.program_tests:
            between = self._between(test)
            whole = sum(map(abs, between.shares.values())) + between.rest
            for name, share in self.own.items():
                if whole > 0.0:
                    out[name] += abs(between.shares.get(share, 0.0)) / whole
        return out

    def _signed(self, i: int) -> Interval:
        """The values of a step, without those that its sign rules out."""
        low, high = self.values[i]
        return (max(low, 0.0), high) if self.above[i] else (low, high)

    def _step(self, step: Step, box: Box) -> None:
        if step.op == "input":
            value = box[step.name]
            error = self.inputs.get(step.name, 0.0)
            if self.rounded:
                error = _up(error + max(math.ulp(_before(magnitude(value))) / 2, _LEAST))
            line = linear.spread(value, self.shares)
            self.own.update((step.name, share) for share in line.shares)
            self._keep(value, line, error)
            return
        folded = self._folded(step)
        if folded is not None:
            self._keep(folded[0], linear.known(folded[0]), folded[1])
            return
        plain = self._plain(step)
        try:
            line = self._line(step, plain)
        except Undecided:  # no tangent, as that of a root at 0; the plain values still hold
            line = linear.known(plain)
        value = meet(plain, linear.interval(line))
        self._keep(value, line, self._error(step, value))

    def _keep(self, value: Interval, line: Linear, error: float) -> None:
        self.exact.append(value)
        self.errors.append(error)
        self.values.append(widen(value, error) if error else value)
        self.linear.append(linear.shifted(line, error))

    def _folded(self, step: Step) -> tuple[Interval, float] | None:
        """The value and the error of a number, or of an operation on two floats that are known."""
        if step.op == "constant":
            return _CONSTANT[step.name]
        if step.op == "number":
            assert step.value is not None
            return _of_number(step.value)
        if step.op not in ("add", "subtract", "multiply", "divide"):
            return None
        a, b = (self.values[i] for i in step.args)
        if a[0] != a[1] or b[0] != b[1]:
            return None
        x, y = Fraction(a[0]), Fraction(b[0])
        if step.op == "divide":
            return _of_number(x / y) if y else None
        return _of_number(x + y if step.op == "add" else x - y if step.op == "subtract" else x * y)

    def _plain(self, step: Step) -> Interval:
        """The values of the operation on the intervals of its operands."""
        args = [self.values[a] for a in step.args]
        match step.op:
            case "add":
                return add(args[0], args[1])
            case "subtract":
                return subtract(args[0], args[1]) if step.args[0] != step.args[1] else ZERO
            case "multiply":
                same = step.args[0] == step.args[1]
                return square(args[0]) if same else multiply(args[0], args[1])
            case "divide":
                return divide(args[0], args[1])
            case "negate":
                return negate(args[0])
            case "absolute":
                return absolute(args[0])
            case "maximum":
                return max(args[0][0], args[1][0]), max(args[0][1], args[1][1])
            case "minimum":
                return min(args[0][0], args[1][0]), min(args[0][1], args[1][1])
            case "power":
                assert step.value is not None
                if step.value.denominator == 1:
                    return power_of(args[0], int(step.value))
                return raised(args[0], of(step.value))
            case "raise":
                return raised(args[0], args[1])
            case "hypot":
                return hypot(args)
            case "atan2":
                return angle(args[0], args[1])
            case "gap":
                return subtract(args[0], args[1])
            case "total" | "fsum":
                return _sum(args)
            case "dot":
                return _sum(self._products(step))
            case "sqrt" if self.above[step.args[0]]:
                # The root of max(x, 0): the same for what is exact and for what is computed.
                return square_root((max(args[0][0], 0.0), args[0][1]))
            case _:
                return apply(step.op, args[0])

    def _nonnegative(self, step: Step, value: Interval) -> bool:
        op, args = step.op, [self.above[a] for a in step.args]
        if op == "input":
            return self.values[-1][0] >= 0.0
        if op in ("absolute", "sqrt", "exp", "cosh", "hypot", "constant"):
            return True
        if op in ("add", "divide", "minimum", "total", "fsum", "raise"):
            return all(args) or value[0] >= 0.0
        if op in ("multiply", "dot"):
            pairs = zip(step.args[::2], step.args[1::2], strict=True)
            return all(a == b or (self.above[a] and self.above[b]) for a, b in pairs)
        if op == "power":
            assert step.value is not None
            return args[0] or step.value % 2 == 0
        if op == "maximum":
            return any(args)
        return op in ("number", "subtract") and value[0] >= 0.0

    def _products(self, step: Step) -> list[Interval]:
        pairs = zip(step.args[::2], step.args[1::2], strict=True)
        return [
            square(self.values[a]) if a == b else multiply(self.values[a], self.values[b])
            for a, b in pairs
        ]

    def _line(self, step: Step, plain: Interval) -> Linear:
        """The same as a linear function of what the operands share."""
        shares = self.shares
        args = [self.linear[a] for a in step.args]
        ranges = [self.values[a] for a in step.args]
        match step.op:
            case "add":
                return linear.combine(args[0], 1.0, args[1], 1.0, shares)
            case "subtract" | "gap":
                return linear.combine(args[0], 1.0, args[1], -1.0, shares)
            case "total" | "fsum" | "dot":
                if step.op == "dot":
                    args = [
                        linear.product(self.linear[a], self.linear[b], shares)
                        for a, b in zip(step.args[::2], step.args[1::2], strict=True)
                    ]
                line = linear.known(ZERO)
                for arg in args:
                    line = linear.combine(line, 1.0, arg, 1.0, shares)
                return line
            case "negate":
                return linear.combine(args[0], -1.0, linear.known(ZERO), 1.0, shares)
            case "multiply":
                return linear.product(args[0], args[1], shares)
            case "divide":
                below = linear.curve(
                    args[1],
                    ranges[1],
                    lambda x: divide(ONE, x),
                    lambda x, _: negate(divide(ONE, square(x))),
                    lambda x: divide((2.0, 2.0), power_of(x, 3)),
                    shares,
                )
                return linear.product(args[0], below, shares)
            case "absolute" if ranges[0][0] >= 0.0:
                return args[0]
            case "absolute" if ranges[0][1] <= 0.0:
                return linear.combine(args[0], -1.0, linear.known(ZERO), 1.0, shares)
            case "power" if step.value is not None and step.value.denominator == 1:
                n = int(step.value)
                if n in (0, 1):
                    return args[0] if n else linear.known(plain)
                return linear.curve(
                    args[0],
                    ranges[0],
                    lambda x: power_of(x, n),
                    lambda x, _: multiply(of(n), power_of(x, n - 1)),
                    lambda x: multiply(of(n * (n - 1)), power_of(x, n - 2)),
                    shares,
                )
            case "sqrt" | "exp" | "log" | "sin" | "cos" | "tan" | "atan" | "log2" | "log10":
                return linear.curve(
                    args[0],
                    ranges[0],
                    lambda x: apply(step.op, x),
                    lambda x, y: slope(step.op, x, y),
                    lambda x: _bend(step.op, x),
                    shares,
                )
        return linear.known(plain)

    def _error(self, step: Step, value: Interval) -> float:
        """The largest rounding error of the operation when its exact result is in ``value``."""
        op = step.op
        if op in SELECTING or op == "gap":
            return 0.0
        most = magnitude(value)
        if op == "total":
            sizes = [magnitude(self.values[a]) for a in step.args]
            return _in_any_order(sizes, len(sizes) - 1, 0.0)
        if op == "dot":
            sizes = [magnitude(product) for product in self._products(step)]
            return _in_any_order(sizes, len(sizes), _LEAST)
        if op == "power" and step.value in (0, 1):
            return 0.0
        if op in LIBRARY:
            return _up(self.accuracy[op] * math.ulp(most))
        if op in ("add", "subtract"):
            if self._cancels(step):
                return 0.0
            # Below twice the least normal float the sum of two floats is a float.
            return math.ulp(_before(most)) / 2 if most > 2 * _NORMAL else 0.0
        if op in ("multiply", "divide") and self._shifts(step):
            return 0.0 if absolute(value)[0] >= _NORMAL or value == ZERO else _LEAST
        return max(math.ulp(_before(most)) / 2, _LEAST)

    def _ratio(self, i: int, step: Step) -> float:
        """The error of a step in proportion to its exact value, by those of its operands."""
        op, value = step.op, self.exact[i]
        if op in ("input", "number", "constant"):
            least = absolute(value)[0]
            error = self.errors[i]
            return 0.0 if not error else _up(error / least) if least > 0.0 else math.inf
        carried = self._carried(step, [self.ratios[a] for a in step.args], value)
        if not carried < 0.5:
            return math.inf
        if self.errors[i] == 0.0:
            return carried
        if op in ("add", "subtract", "sqrt", "fsum"):
            own = _UNIT  # a sum below the normal floats is exact, and no root lies there
        elif absolute(value)[0] < _NORMAL:
            return math.inf
        elif op in LIBRARY:
            own = _up(self.accuracy[op] * 2 * _UNIT)
        else:
            own = _UNIT if op in ("multiply", "divide") else math.inf
        return _both(carried, own)

    def _carried(self, step: Step, ratios: Sequence[float], value: Interval) -> float:
        """What the errors of the operands make of an operation without an error of its own.

        A function that starts at 0 and grows ever more slowly, such as the arctangent, makes an
        error in proportion no larger: ``f(c x)`` lies between ``f(x)`` and ``c f(x)``.
        """
        most = max(ratios, default=0.0)
        if most == 0.0 or not most < 0.5:
            return most
        match step.op:
            case "multiply":
                return _both(ratios[0], ratios[1])
            case "divide":
                return _both(ratios[0], _below(ratios[1]))
            case "negate" | "absolute" | "hypot":
                return most
            case "sqrt":
                return _up(most / (2.0 - 2 * most))
            case "maximum" | "minimum" if all(self.above[a] for a in step.args):
                return most
            case "power" if step.value is not None and step.value.denominator == 1:
                times = abs(int(step.value))
                if times > _MOST_TIMES:
                    return math.inf
                return _repeated(most if step.value > 0 else _below(most), times)
            case "total" | "fsum" if all(self.above[a] for a in step.args):
                return most
            case "add" | "subtract":
                return self._carried_by_sum(step, ratios, most)
            case "atan" | "tanh" | "asinh":
                return most
            case "log1p" if self.above[step.args[0]]:
                return most
            case "sin" if magnitude(self.values[step.args[0]]) <= _QUARTER_TURN:
                return most
            case "exp":  # exp(d) - 1 <= d / (1 - d)
                return _below(_product(most, magnitude(self.values[step.args[0]])))
            case "log" if absolute(value)[0] > 0.0:  # |log(1 + d)| <= d / (1 - d)
                return _up(_below(most) / absolute(value)[0])
        return math.inf

    def _carried_by_sum(self, step: Step, ratios: Sequence[float], most: float) -> float:
        """In a sum of numbers with one sign the larger proportion; else what cancels adds to it."""
        a, b = (self.values[i] for i in step.args)
        if step.op == "add":
            b = negate(b)
        if a[1] <= 0.0 and b[1] <= 0.0:  # -(|a| - |b|)
            a, b = negate(a), negate(b)
        if (a[0] >= 0.0 and b[1] <= 0.0) or (a[1] <= 0.0 and b[0] >= 0.0):
            return most
        if a[0] < 0.0 or b[0] < 0.0:
            return math.inf
        low, high = (a, b) if a[0] > b[1] else (b, a)
        ratio = tuple(ratios) if a[0] > b[1] else tuple(reversed(ratios))
        # (r a + s b) / (a - b) is largest where a is smallest and b is largest.
        left = math.nextafter(low[0] - high[1], 0.0)
        if left <= 0.0:
            return math.inf
        return _up(_up(_product(ratio[0], low[0]) + _product(ratio[1], high[1])) / left)

    def _cancels(self, step: Step) -> bool:
        """The difference of two floats within a factor 2 of each other is a float (Sterbenz)."""
        a, b = (self.values[i] for i in step.args)
        if ZERO in (a, b):
            return True
        if step.op == "add":
            b = negate(b)
        if a[1] < 0.0 and b[1] < 0.0:
            a, b = negate(a), negate(b)
        return a[0] > 0.0 and b[0] > 0.0 and a[1] <= 2 * b[0] and b[1] <= 2 * a[0]

    def _shifts(self, step: Step) -> bool:
        """A product or quotient with a power of two only moves the exponent."""
        operands = [self.values[i] for i in step.args]
        if step.op == "divide":
            operands = operands[1:]
        return any(a[0] == a[1] and (a[0] == 0.0 or _is_power_of_two(a[0])) for a in operands)


def _sum(terms: Sequence[Interval]) -> Interval:
    total = ZERO
    for term in terms:
        total = add(total, term)
    return total


def _in_any_order(sizes: Sequence[float], roundings: int, least: float) -> float:
    """The error of a sum in which every term passes at most so many roundings.

    ``|error| <= n u / (1 - n u) * sum(|terms|)`` whatever the order is and whether or not a
    product and an addition are rounded together (Higham, Accuracy and Stability, section 4.2).
    """
    if roundings <= 0:
        return 0.0
    share = roundings * _UNIT
    total = math.fsum(sizes) * (1 + 1e-15)
    return _up(_up(share / (1 - share)) * total * (1 + 1e-15) + least * len(sizes))


def _possible(test: Test, a: Interval, b: Interval) -> bool:
    if test.relation == "<":
        return a[0] < b[1] if test.holds else a[1] >= b[0]
    if test.holds:
        return a[0] <= b[1] and b[0] <= a[1]
    return not a[0] == a[1] == b[0] == b[1]


def _before(value: float) -> float:
    """The float below, for which the distance to its neighbours is what matters.

    A result that is exactly a power of two needs no rounding; those below it are half as far apart.
    """
    return math.nextafter(value, 0.0)


def _is_power_of_two(value: float) -> bool:
    return abs(math.frexp(value)[0]) == 0.5


def _of_number(exact: Fraction) -> tuple[Interval, float]:
    """The interval of a number and how far its float is from it."""
    value = of(exact)
    if value[0] == value[1]:
        return value, 0.0
    return value, of(abs(Fraction(float(exact)) - exact))[1]


def _of_constant(name: str) -> tuple[Interval, float]:
    n, s = (pi(200), 200) if name == "pi" else near("exp", 1.0, 200)
    value, error = _of_number(Fraction(n, 1 << s))
    return value, _up(error)  # what the 200 bits leave out is far below one step of a float


_CONSTANT: Final = {name: _of_constant(name) for name in CONSTANTS}


def _bend(op: str, x: Interval) -> Interval:
    """The second derivative of a function on an interval."""
    match op:
        case "sqrt":
            return negate(divide(ONE, multiply((4.0, 4.0), multiply(x, square_root(x)))))
        case "exp":
            return apply("exp", x)
        case "log":
            return negate(divide(ONE, square(x)))
        case "log2" | "log10":
            return multiply(slope(op, ONE, ZERO), negate(divide(ONE, square(x))))
        case "sin":
            return negate(apply("sin", x))
        case "cos":
            return negate(apply("cos", x))
        case "tan":
            t = apply("tan", x)
            return multiply(multiply((2.0, 2.0), t), add(ONE, square(t)))
        case _:  # atan
            return divide(multiply((-2.0, -2.0), x), square(add(ONE, square(x))))


def _partials(step: Step, forward: _Forward, i: int) -> list[Interval]:
    """The derivative of a step by each of its operands."""
    args = [forward.values[a] for a in step.args]
    value = forward.exact[i]
    match step.op:
        case "add":
            return [ONE, ONE]
        case "subtract":
            return [ONE, _MINUS]
        case "negate":
            return [_MINUS]
        case "multiply":
            return [args[1], args[0]]
        case "divide":
            first = divide(ONE, args[1])
            return [first, negate(multiply(first, value))]
        case "absolute":
            return [ONE if args[0][0] >= 0 else _MINUS if args[0][1] <= 0 else (-1.0, 1.0)]
        case "maximum" | "minimum":
            a, b = args if step.op == "maximum" else (negate(args[0]), negate(args[1]))
            first = ONE if a[0] > b[1] else ZERO if a[1] < b[0] else (0.0, 1.0)
            return [first, subtract(ONE, first)]
        case "power":
            assert step.value is not None
            if step.value.denominator != 1:
                return [divide(multiply(of(step.value), value), args[0])]
            n = int(step.value)
            return [multiply(of(n), power_of(args[0], n - 1)) if n else ZERO]
        case "raise":
            return [
                divide(multiply(args[1], value), args[0]),
                multiply(value, apply("log", args[0])),
            ]
        case "hypot":
            return [_side(a, value) for a in args]
        case "atan2":
            far = add(square(args[0]), square(args[1]))
            return [divide(args[1], far), negate(divide(args[0], far))]
        case "gap":
            return [ONE, _MINUS]
        case "total" | "fsum":
            return [ONE] * len(args)
        case "dot":
            return [args[i ^ 1] for i in range(len(args))]  # each by its partner
        case _:
            return [slope(step.op, args[0], value)]


def _side(a: Interval, root: Interval) -> Interval:
    """``x / hypot(x, y)``, which is never beyond 1; at the origin it may be anything up to 1."""
    if root[0] <= 0.0:
        return -1.0, 1.0
    return meet(divide(a, root), (-1.0, 1.0))


@dataclass(frozen=True, slots=True)
class _Way:
    """How one step reaches the step ``gate`` that everything it does to the result goes through."""

    gate: int
    #: For each step that uses it: that step, which operands it is, and the steps up to the gate.
    uses: tuple[tuple[int, tuple[int, ...], tuple[int, ...]], ...]


def ways(steps: Sequence[Step], target: int) -> tuple[_Way | None, ...]:
    """For every step the next one that all its paths to the target have in common.

    The derivative of the target by a step is the product of the derivatives from gate to gate.
    Taking the size of each factor by itself keeps what cancels within one of them together: in an
    iteration that converges, every turn makes the errors of the turns before it smaller.
    """
    users: list[dict[int, list[int]]] = [{} for _ in range(target + 1)]
    for j in range(target, -1, -1):
        if j == target or users[j]:  # what the target does not use has no way to it
            for place, a in enumerate(steps[j].args):
                users[a].setdefault(j, []).append(place)
    gate = [target] * (target + 1)
    depth = [0] * (target + 1)
    found: list[_Way | None] = [None] * (target + 1)
    for i in range(target - 1, -1, -1):
        if not users[i]:
            continue
        common = -1
        for j in users[i]:
            common = j if common < 0 else _meeting(common, j, gate, depth)
        gate[i], depth[i] = common, depth[common] + 1
        uses = []
        for j, places in users[i].items():
            path, at = [], j
            while at != common:
                path.append(at)
                at = gate[at]
            uses.append((j, tuple(places), tuple(path)))
        found[i] = _Way(common, tuple(uses))
    return tuple(found)


def _meeting(a: int, b: int, gate: list[int], depth: list[int]) -> int:
    while a != b:
        if depth[a] >= depth[b]:
            a = gate[a]
        else:
            b = gate[b]
    return a


class Bounder:
    """Bounds of one program: what does not depend on the box is worked out once.

    An input is a float and exact unless ``errors`` gives it a largest error or ``rounded`` says
    that every input is a real number which is rounded to a float first.
    """

    def __init__(
        self,
        program: Program,
        accuracy: Mapping[str, float] = ACCURACY,
        errors: Mapping[str, float] | None = None,
        rounded: bool = False,
    ) -> None:
        self.program = program.needed()
        self.rounded = rounded
        for step in self.program.steps:
            if step.op == "call":
                raise ValueError(f"nothing is known about the result of {step.name}")
            if why := wrong_here(step.op):
                raise ValueError(why)
        self.accuracy = accuracy
        self.errors = errors or {}
        self._ways: dict[int, tuple[_Way | None, ...]] = {}
        self._never = self._contradicts_itself()

    def _contradicts_itself(self) -> bool:
        """Whether two tests ask opposite things of the same two numbers, as ``a < b < a`` does."""
        left: dict[tuple[int, int], set[str]] = {}
        for test in self.program.tests:
            if not (self._as_given(test.left) and self._as_given(test.right)):
                continue  # what is computed can go one way in floats and the other as it is meant
            i, j, outcome = test.left, test.right, {"<"} if test.relation == "<" else {"="}
            if i > j:
                i, j, outcome = j, i, {">"} if test.relation == "<" else {"="}
            allowed = outcome if test.holds else {"<", "=", ">"} - outcome
            left[i, j] = left.get((i, j), {"<", "=", ">"}) & allowed
        return not all(left.values())

    def _as_given(self, i: int) -> bool:
        """An input, or a number that is a float: the same in floats and as it is meant."""
        step = self.program.steps[i]
        if step.op == "input":
            return not self.rounded and step.name not in self.errors
        return step.op == "number" and step.value == Fraction(float(step.value or 0))

    def reaches(self, box: Box) -> dict[str, float] | None:
        """``None`` when no point of the box goes this way, which is certain.

        Else how much each input has to do with the tests: dividing the box along the first of
        them is most likely to settle it.
        """
        try:
            cut = self._cut(box)
            return _Forward(self.program, cut, self.accuracy, self.errors, self.rounded).pulls()
        except Elsewhere:
            return None
        except Undecided:
            return dict.fromkeys(self.program.inputs, 0.0)

    def on(self, box: Box) -> Local:
        """A bound for every point of a box that goes this way.

        Raises :class:`Undecided` when the box has to be divided and :class:`Elsewhere` when no
        point of it goes this way.
        """
        steps, result = self.program.steps, self.program.result
        forward = _Forward(self.program, self._cut(box), self.accuracy, self.errors, self.rounded)
        partials, steep = self._partials(forward)
        sizes = self._sizes(result, partials)
        parts = [_product(size, forward.errors[i]) for i, size in enumerate(sizes)]
        total = _total(parts)
        if not total < math.inf:
            raise Undecided("a value may be too large for a float")
        follows = {
            step.name: math.inf if i in steep else sizes[i] if i <= result else 0.0
            for i, step in enumerate(steps)
            if step.op == "input"
        }
        value = forward.values[result]
        if forward.above[result]:
            value = max(value[0], 0.0), value[1]
        ratio = forward.ratios[result]
        if ratio < math.inf:
            total = min(total, _product(ratio, magnitude(value)))
        return Local(total, value, tuple(parts), follows, ratio)

    def _partials(self, forward: _Forward) -> tuple[list[list[Interval]], set[int]]:
        """The derivatives of every step by its operands, and the steps that a steep one uses.

        The graph of a function can be steep without end at a point of the box, as that of a root
        at 0. An operand without an error does no harm there. The error of another is followed to
        the root and goes on from it as an error of the root: ``|sqrt(a) - sqrt(b)|`` is at most
        ``sqrt(|a - b|)``.
        """
        steps, result = self.program.steps, self.program.result
        used = self._ways_to(result)
        partials: list[list[Interval]] = []
        noisy: list[bool] = []
        steep: set[int] = set()
        for i, step in enumerate(steps):
            carried = any(noisy[a] for a in step.args)
            noisy.append(carried or forward.errors[i] > 0.0)
            partials.append([])
            if not step.args or i > result or (i < result and used[i] is None):
                continue
            try:
                partials[i] = _partials(step, forward, i)
            except Undecided:
                if carried and step.op != "sqrt":
                    raise
                if carried:
                    sizes = self._sizes(step.args[0], partials)
                    before = _total(
                        _product(s, e) for s, e in zip(sizes, forward.errors, strict=False)
                    )
                    forward.errors[i] = _up(forward.errors[i] + _up(math.sqrt(before)))
                partials[i] = [ZERO] * len(step.args)
                steep.update(step.args)
        for i in range(len(steps) - 1, -1, -1):
            if i in steep:
                steep.update(steps[i].args)
        return partials, steep

    def _ways_to(self, target: int) -> tuple[_Way | None, ...]:
        if target not in self._ways:
            self._ways[target] = ways(self.program.steps, target)
        return self._ways[target]

    def _sizes(self, target: int, partials: Sequence[Sequence[Interval]]) -> list[float]:
        """The largest size of the derivative of one step by every step before it."""
        found = self._ways_to(target)
        near = [ONE] * (target + 1)  # the derivative of its gate by each step
        sizes = [0.0] * target + [1.0]
        for i in range(target - 1, -1, -1):
            way = found[i]
            if way is None:
                continue
            here: Interval | None = None
            for j, places, path in way.uses:
                share = partials[j][places[0]]
                for place in places[1:]:
                    share = add(share, partials[j][place])
                for between in path:
                    share = multiply(share, near[between])
                here = share if here is None else add(here, share)
            assert here is not None  # a way has at least one use
            near[i] = here
            sizes[i] = _product(magnitude(here), sizes[way.gate])
        return sizes

    def _cut(self, box: Box) -> Box:
        """The part of the box that the tests leave which compare inputs with each other or numbers.

        Inputs are floats, so such a test goes the same way for the floats and as it is meant.
        """
        if self._never:
            raise Elsewhere
        steps = self.program.steps
        out = dict(box)
        for test in self.program.tests:
            sides = []
            for i in (test.left, test.right):
                step = steps[i]
                if step.op == "input" and step.name not in self.errors and not self.rounded:
                    sides.append(out[step.name])
                elif step.op == "number" and step.value is not None:
                    sides.append(of(step.value))
            if len(sides) < 2:
                continue
            a, b = sides
            if test.relation == "<" and test.holds:
                a = a[0], min(a[1], math.nextafter(b[1], -math.inf))
                b = max(b[0], math.nextafter(a[0], math.inf)), b[1]
            elif test.relation == "<":
                a, b = (max(a[0], b[0]), a[1]), (b[0], min(b[1], a[1]))
            elif test.holds:
                a = b = max(a[0], b[0]), min(a[1], b[1])
            for i, side in ((test.left, a), (test.right, b)):
                if side[0] > side[1]:
                    raise Elsewhere
                if steps[i].op == "input":
                    out[steps[i].name] = side
        return out
