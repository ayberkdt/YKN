"""Points at which the assumptions of a theory hold, in decimals of sixty digits.

:mod:`ykn.theory.models` finds values in fractions and takes ``sin(E)`` for a number of its own,
because it is none. Here every function has its true value, so a function of a project can be
asked at such a point: what does it return, and what does the theory say? That shows a mistake
where algebra has no answer. It is no derivation: agreement at every point that was tried is
reported as just that.
"""

from __future__ import annotations

import decimal
from collections.abc import Collection, Iterator, Mapping
from contextlib import AbstractContextManager
from fractions import Fraction
from random import Random
from typing import Final

from ykn.rounding.program import Program, Step, exactly
from ykn.theory.document import Result, Theory
from ykn.theory.formulas import Formula, Ratio
from ykn.theory.models import Step as Solving
from ykn.theory.models import plan
from ykn.theory.polynomials import Polynomial, TooLarge
from ykn.theory.proofs import MAX_RATE, OPPOSITE, Ground, relates
from ykn.theory.search import needed

__all__ = ["APART", "DIGITS", "Points", "refuted"]

DIGITS: Final = 60
#: Two values that are farther apart than this part of them are different values.
APART: Final = decimal.Decimal("1e-20")
_PLANS: Final = 24
_DRAWS: Final = 40
_SIZES: Final = (1, 2, 3, 5, 7, 11, 13, 17)

Values = dict[str, decimal.Decimal]
#: Values that were chosen, and the steps that work out the others from them.
_Made = tuple[Values, Mapping[str, Solving]]


class _Unknown(ArithmeticError):
    """A value that does not exist here, or that is not known yet."""


class Points:
    """Values of the quantities of a theory for which some of its assumptions hold.

    ``about`` names what a value is needed for besides what stands in the assumptions. With
    ``against`` a formula fails at every point. Where it is a condition its quantities leave the
    ranges that they are declared to have: ``e < 1`` cannot fail for an ``e`` up to 0.9.
    """

    def __init__(
        self, ground: Ground, about: Collection[str], against: Formula | None = None
    ) -> None:
        self._against = [own for _, own in against.each] if against is not None else []
        about = {*about, *(n for own in self._against for n in own.zero.names())} - {"pi"}
        self._beyond = {n for own in self._against if own.relation != "=" for n in own.about()}
        self._reader = ground.theory.reader
        self._quantities = ground.theory.quantities
        # An equation between quantities that change says something about their rates as well.
        chosen = needed(ground, MAX_RATE, about)
        premises = [p for p in chosen if p.origin is not None and p.key != OPPOSITE]
        self._equations = [p.zero for p in premises if p.zero]
        self._conditions = [(c.polynomial, c.sign) for c in ground.conditions]
        names = {n for e in self._equations for n in e.names()} | set(about)
        names |= {n for p, _ in self._conditions for n in p.names()}
        waiting = list(names)
        while waiting:  # what stands inside functions needs a value too
            own = waiting.pop()
            if own in self._reader.calls:
                inner = self._reader.calls[own][1]
                more = (inner.top.names() | inner.bottom().names()) - names
                names |= more
                waiting += more
        self._names = sorted(names)
        calls = {n: self._reader.calls[n][1] for n in names if n in self._reader.calls}
        self._inside = {n: a.top.names() | a.bottom().names() for n, a in calls.items()}
        self._signs = {n: ground.declared(n) for n in names}

    def found(self, count: int) -> Iterator[Values]:
        """At most ``count`` points; none when none was found."""
        for values, _ in self._made(count):
            yield values

    def refute(self, zero: Polynomial, count: int) -> bool:
        """Whether a polynomial that an equation says is 0 is something else at a point.

        What rounding leaves of a sum that is 0 is something else as well. So the same point is
        worked out in twice as many digits: a value stays what it is, and a remainder shrinks.
        """
        for values, made in self._made(count):
            try:
                with _in_digits(DIGITS):
                    first, size = self._added(zero, values)
                if abs(first) <= APART * size:
                    continue
                with _in_digits(2 * DIGITS):
                    second, _ = self._added(zero, self._worked_out(*made))
            except (ArithmeticError, ValueError):
                continue
            if abs(first - second) <= APART * abs(second):
                return True
        return False

    def _made(self, count: int) -> Iterator[tuple[Values, _Made]]:
        functions = self._inside.keys() | {"pi"}
        random = Random(60)
        for attempt in range(_PLANS):
            if not count:
                return
            try:
                steps = plan(
                    self._equations,
                    self._signs,
                    random,
                    attempt % 8,
                    roots=attempt % 2 == 1,
                    given=functions,
                    inside=self._inside,
                )
            except TooLarge:
                continue
            if steps is None:
                continue
            solved = {s.name: s for s in steps}
            for _ in range(_DRAWS):
                if not count:
                    return
                with _in_digits(DIGITS):
                    given = [n for n in self._names if n not in solved and n not in functions]
                    chosen = {n: self._draw(n, random) for n in given}
                    values = self._point(chosen, solved)
                if values is not None:
                    count -= 1
                    yield values, (chosen, solved)

    def _worked_out(self, chosen: Values, solved: Mapping[str, Solving]) -> Values:
        """All values that follow from those that were chosen."""
        values = dict(chosen)
        for own in self._names:
            self._value(own, values, solved, set())
        return values

    def _point(self, chosen: Values, solved: Mapping[str, Solving]) -> Values | None:
        """The values, when the assumptions hold for them."""
        try:
            values = self._worked_out(chosen, solved)
            if any(self.polynomial(e, values) for e in self._equations):
                return None
            signs = [(self.polynomial(p, values), sign) for p, sign in self._conditions]
        except (ArithmeticError, ValueError):
            return None
        signs += [(values[n], sign) for n, sign in self._signs.items()]
        fits = all(_fits(value, sign) for value, sign in signs) and self._fails(values)
        return values if fits else None

    def _fails(self, values: Values) -> bool:
        """Whether the formula that is not to hold does not, when there is one."""
        for own in self._against:
            value = self._quotient(own.difference, values)
            if own.relation in ("=", "!="):
                holds = bool(value) == (own.relation == "!=")
            else:
                sign = "zero" if not value else "positive" if value > 0 else "negative"
                holds = relates(own.relation, sign)
            if not holds:
                return True
        return not self._against

    def _draw(self, own: str, random: Random) -> decimal.Decimal:
        base = own.rstrip("'")
        quantity = self._quantities.get(base)
        ranged = quantity is not None and base == own and own not in self._beyond
        if quantity is not None and quantity.between is not None and ranged:
            low, high = quantity.between
            share = Fraction(random.randint(1, 999), 1000)
            return _decimal(low + (high - low) * share)
        # Numbers without a common factor: an accident such as 2 + 2 = 2*2 is then unlikely.
        size = Fraction(random.choice(_SIZES) * 1000 + random.randint(1, 999), 1000)
        size /= random.choice((1, 1, 4, 10))
        sign = self._signs.get(own, "any")
        if sign in ("negative", "nonpositive") or (
            sign in ("any", "nonzero") and random.random() < 0.4
        ):
            size = -size
        return _decimal(size)

    def _value(
        self, own: str, values: Values, solved: Mapping[str, Solving], met: set[str]
    ) -> decimal.Decimal:
        """The value of a name, with what it takes to work it out."""
        if own in values:
            return values[own]
        if own in met:
            raise _Unknown(own)
        met.add(own)
        if own == "pi":
            values[own] = exactly(Program((Step("constant", name="pi"),), 0), {}, _digits())
        elif own in self._reader.calls:
            function, argument = self._reader.calls[own]
            for inner in argument.top.names() | argument.bottom().names():
                self._value(inner, values, solved, met)
            values[own] = _applied(function, self._quotient(argument, values))
        elif own in solved:
            step = solved[own]
            for inner in step.factor.names() | step.rest.names():
                self._value(inner, values, solved, met)
            factor = self.polynomial(step.factor, values)
            if not factor:
                raise _Unknown(own)
            values[own] = self._root(step, -self.polynomial(step.rest, values) / factor)
        else:
            raise _Unknown(own)
        return values[own]

    def _root(self, step: Solving, value: decimal.Decimal) -> decimal.Decimal:
        if step.power == 1:
            return value
        if value < 0 and step.power % 2 == 0:
            raise _Unknown(step.name)
        size = abs(value) ** (decimal.Decimal(1) / step.power) if value else value
        if value < 0 or (
            step.power % 2 == 0 and self._signs[step.name] in ("negative", "nonpositive")
        ):
            return -size
        return size

    # --- values of formulas -------------------------------------------------------------------

    def polynomial(self, polynomial: Polynomial, values: Values) -> decimal.Decimal:
        """The value of a polynomial over names that have one.

        Terms that cancel in two thirds of the digits cancel altogether: the value is then 0 and
        not what rounding leaves of them.
        """
        value, size = self._added(polynomial, values)
        return value if abs(value) > size.scaleb(-_digits() * 2 // 3) else decimal.Decimal(0)

    def _added(
        self, polynomial: Polynomial, values: Values
    ) -> tuple[decimal.Decimal, decimal.Decimal]:
        """The sum of the terms as it was reckoned, and the sum of their sizes."""
        value = size = decimal.Decimal(0)
        for monomial, coefficient in polynomial.terms.items():
            term = _decimal(Fraction(coefficient))
            for own, power in monomial:
                term *= self._value(own, values, {}, set()) ** power
            value += term
            size += abs(term)
        return value, size

    def ratio(self, value: Ratio, values: Values) -> decimal.Decimal:
        with _in_digits(DIGITS):
            return self._quotient(value, values)

    def _quotient(self, value: Ratio, values: Values) -> decimal.Decimal:
        bottom = self.polynomial(value.bottom(), values)
        if not bottom:
            raise ArithmeticError("a division by 0")
        return self.polynomial(value.top, values) / bottom


def refuted(theory: Theory, names: Collection[str], result: Result, count: int = 6) -> bool:
    """Whether there are values for which the assumptions hold and an equation does not.

    ``False`` says nothing: the equation may hold, or no values were found.
    """
    formula = result.formula
    if formula.relation != "=" or theory.dropping(names) or theory.reader.fields:
        return False  # what a field is elsewhere has no value at a point
    for _, own in formula.each:
        points = Points(Ground(theory, names, own), own.zero.names() - {"pi"})
        if points.refute(own.zero, count):
            return True
    return False


def _in_digits(count: int) -> AbstractContextManager[decimal.Context]:
    return decimal.localcontext(decimal.Context(prec=count, Emin=-999999, Emax=999999))


def _digits() -> int:
    return decimal.getcontext().prec


def _applied(function: str, value: decimal.Decimal) -> decimal.Decimal:
    program = Program((Step("input", name="x"), Step(function, (0,))), 1)
    return exactly(program, {"x": Fraction(value)}, _digits())


def _decimal(value: Fraction) -> decimal.Decimal:
    return decimal.Decimal(value.numerator) / decimal.Decimal(value.denominator)


def _fits(value: decimal.Decimal, sign: str) -> bool:
    return {
        "positive": value > 0,
        "nonnegative": value >= 0,
        "negative": value < 0,
        "nonpositive": value <= 0,
        "nonzero": value != 0,
        "zero": value == 0,
    }.get(sign, True)
