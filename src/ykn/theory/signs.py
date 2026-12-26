"""What is known about the sign of a quantity or an expression, and why (ADR-0045).

Dividing by something is allowed when it is not 0, and ``x^2 = y^2`` gives ``x = y`` only when
both are positive. So a derivation needs signs, and a sign is an assumption like any other: it is
declared for a quantity, stated as an inequality, meant by a formula that divides by something,
or it follows from an equation all of whose other parts have one: ``F = m*d*w^2`` is positive when
``m``, ``d`` and ``w`` are. An inequality is such an equation too: ``b < p`` says that ``p`` is
``b`` and something positive, so ``p`` is positive when ``b`` is not negative.

Signs are never guessed. The sign of a sum is known when all its terms point the same way, or when
the numbers between which its parts lie settle it: ``1 - e*cos(E)`` is positive for ``0 <= e < 1``,
because no cosine is larger than 1. ``a^2 - 2*a*b + b^2`` has no sign here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from ykn.theory.polynomials import Monomial, Number, Polynomial, name

__all__ = [
    "MOST_TERMS",
    "STRICT",
    "Condition",
    "Equation",
    "Signs",
    "Size",
    "evident_sign",
    "fits",
    "power_sign",
    "product_sign",
    "sum_sign",
    "written_sign",
]

#: The signs of things that are not 0.
STRICT: Final = ("positive", "negative", "nonzero")
_WORDS: Final = {
    "positive": "> 0",
    "nonnegative": ">= 0",
    "nonzero": "!= 0",
    "negative": "< 0",
    "nonpositive": "<= 0",
    "zero": "= 0",
}
_OPPOSITE: Final = {
    "positive": "negative",
    "negative": "positive",
    "nonnegative": "nonpositive",
    "nonpositive": "nonnegative",
}


# --- arithmetic of signs -------------------------------------------------------------------


def sum_sign(signs: Iterable[str]) -> str:
    """The sign of a sum of things with these signs."""
    left = [s for s in signs if s != "zero"]
    if len(left) < 2:
        return left[0] if left else "zero"
    for strict, weak in (("positive", "nonnegative"), ("negative", "nonpositive")):
        if {strict, weak} >= set(left):
            return strict if strict in left else weak
    return "any"


def product_sign(one: str, two: str) -> str:
    """The sign of a product of two things with these signs."""
    if "zero" in (one, two):
        return "zero"
    if "any" in (one, two):
        return "any"
    strict = one in STRICT and two in STRICT
    if "nonzero" in (one, two):
        return "nonzero" if strict else "any"
    down = (one in ("negative", "nonpositive")) != (two in ("negative", "nonpositive"))
    if strict:
        return "negative" if down else "positive"
    return "nonpositive" if down else "nonnegative"


def power_sign(sign: str, power: int) -> str:
    """The sign of a power, which is at least 1."""
    if power % 2 or sign == "zero":
        return sign
    return "positive" if sign in STRICT else "nonnegative"


def written_sign(kind: str, text: str, power: int, parts: Sequence[str]) -> str:
    """The sign of an expression from those of its parts: a square is not negative.

    ``kind``, ``text`` and ``power`` are those of a :class:`~ykn.theory.formulas.Node`.
    """
    if kind == "number":
        return "positive" if Fraction(text) else "zero"
    if kind == "add":
        return sum_sign(parts)
    if kind == "subtract":
        return sum_sign((parts[0], product_sign("negative", parts[1])))
    if kind == "negate":
        return product_sign("negative", parts[0])
    if kind == "times" or (kind == "over" and parts[1] in STRICT):
        return product_sign(*parts)
    if kind == "power":
        return power_sign(parts[0], power)
    return "any"


def fits(seen: str, wanted: str) -> bool:
    """Whether something with the sign that was seen has the wanted one."""
    good = {
        "nonzero": STRICT,
        "nonnegative": ("positive", "nonnegative", "zero"),
        "nonpositive": ("negative", "nonpositive", "zero"),
    }
    return seen in good.get(wanted, (wanted,))


def evident_sign(polynomial: Polynomial, sign: Callable[[str], str]) -> str:
    """The sign that shows term by term, from the signs of the names."""
    terms = []
    for monomial, coefficient in polynomial.terms.items():
        own = "positive" if coefficient > 0 else "negative"
        for quantity, power in monomial:
            own = product_sign(own, power_sign(sign(quantity), power))
        if own == "any":
            return "any"
        terms.append(own)
    return sum_sign(terms)


# --- what is known, and why ----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Condition:
    """Something that has a sign, such as ``d1 + d2``, and how that is known."""

    polynomial: Polynomial
    sign: str
    #: ``declared`` for a quantity, ``stated`` as an assumption, the ``meaning`` of a formula that
    #: divides by it, it ``follows`` from an equation, or it is ``mathematics``.
    kind: str
    #: The quantity, the assumption or the result; empty for the formula that is derived. For
    #: mathematics what it says.
    origin: str

    @property
    def says(self) -> str:
        if self.kind == "mathematics":
            return self.origin
        return f"{self.polynomial} {_WORDS[self.sign]}"


@dataclass(frozen=True, slots=True)
class Size:
    """The two numbers between which mathematics puts a name, and how that is said."""

    low: Fraction
    high: Fraction
    says: str
    #: Whether it can be as large as the numbers themselves.
    ends: bool = False


@dataclass(frozen=True, slots=True)
class _Range:
    """Between which numbers something lies; ``None`` where there is no end.

    ``with_low`` and ``with_high`` say whether it can be as large as the end itself.
    """

    low: Fraction | None = None
    high: Fraction | None = None
    with_low: bool = False
    with_high: bool = False

    def __add__(self, other: _Range) -> _Range:
        low = None if self.low is None or other.low is None else self.low + other.low
        high = None if self.high is None or other.high is None else self.high + other.high
        with_low = self.with_low and other.with_low
        return _Range(low, high, with_low, self.with_high and other.with_high)

    def __mul__(self, other: _Range) -> _Range:
        ends = []
        for one, with_one, side in ((self.low, self.with_low, -1), (self.high, self.with_high, 1)):
            for two, with_two, way in (
                (other.low, other.with_low, -1),
                (other.high, other.with_high, 1),
            ):
                if one == 0 or two == 0:
                    ends.append(
                        (0, Fraction(0), (one == 0 and with_one) or (two == 0 and with_two))
                    )
                elif one is not None and two is not None:
                    ends.append((0, one * two, with_one and with_two))
                else:  # an end without a number: only its direction counts
                    up = side if one is None else 1 if one > 0 else -1
                    up *= way if two is None else 1 if two > 0 else -1
                    ends.append((up, Fraction(0), False))
        first, last = min(e[:2] for e in ends), max(e[:2] for e in ends)
        return _Range(
            None if first[0] else first[1],
            None if last[0] else last[1],
            any(e[2] for e in ends if e[:2] == first),
            any(e[2] for e in ends if e[:2] == last),
        )

    def power(self, power: int) -> _Range:
        out = self
        for _ in range(power - 1):
            out = out * self
        if power % 2 == 0 and (out.low is None or out.low < 0):
            holds_zero = _Range(Fraction(0), out.high, True, out.with_high)
            return holds_zero
        return out

    def both(self, other: _Range) -> _Range:
        """What is left when both hold."""
        low, with_low = self.low, self.with_low
        if low is None or (other.low is not None and other.low >= low):
            same = low is not None and other.low == low
            low, with_low = other.low, other.with_low and (with_low or not same)
        high, with_high = self.high, self.with_high
        if high is None or (other.high is not None and other.high <= high):
            same = high is not None and other.high == high
            high, with_high = other.high, other.with_high and (with_high or not same)
        return _Range(low, high, with_low, with_high)

    @property
    def sign(self) -> str:
        if self.low is not None and self.low >= 0:
            return "nonnegative" if self.low == 0 and self.with_low else "positive"
        if self.high is not None and self.high <= 0:
            return "nonpositive" if self.high == 0 and self.with_high else "negative"
        return "any"


_OF_SIGN: Final[Mapping[str, _Range]] = {
    "positive": _Range(low=Fraction(0)),
    "nonnegative": _Range(low=Fraction(0), with_low=True),
    "negative": _Range(high=Fraction(0)),
    "nonpositive": _Range(high=Fraction(0), with_high=True),
}
#: Longer sums are not looked at for the numbers between which they lie.
MOST_TERMS: Final = 14

#: A polynomial that is 0, and what has to have which sign for that; ``None`` when nothing has.
Equation = tuple[Polynomial, tuple[Polynomial, str] | None]

_Known = tuple[str, tuple[Condition, ...]]
_UNKNOWN: Final[_Known] = ("any", ())


def _joined(*families: Sequence[Condition]) -> tuple[Condition, ...]:
    return tuple(dict.fromkeys(c for family in families for c in family))


class Signs:
    """The signs of names and of the polynomials that the conditions are about.

    ``declared`` gives the sign of a name. ``equations`` are polynomials that are 0, by where they
    come from; what they say about signs is worked out once, until nothing new follows. That
    ``sqrt(a)^2 = a`` says something about ``a`` only once it is known that ``a`` has a root.
    ``sizes`` has the names that mathematics puts between two numbers: pi, a root of a number, a
    sine or a cosine.
    """

    def __init__(
        self,
        names: Iterable[str],
        declared: Callable[[str], str],
        conditions: Sequence[Condition],
        equations: Mapping[str, Equation],
        sizes: Mapping[str, Size] | None = None,
    ) -> None:
        self._sizes = sizes or {}
        self._ranges: dict[str, tuple[_Range, tuple[Condition, ...]]] = {}
        self._known: dict[str, _Known] = {}
        self._conditions: dict[Polynomial, _Known] = {}
        for condition in conditions:
            size, plain = condition.polynomial.primitive()
            sign = condition.sign if size > 0 else _OPPOSITE.get(condition.sign, condition.sign)
            self._learn_about(plain, (sign, (condition,)))
        said = list(equations.items())
        for i, condition in enumerate(conditions):
            if condition.sign != "nonzero" and len(condition.polynomial.terms) > 1:
                rest = f"#{i}"  # no quantity has such a name
                self._known[rest] = (condition.sign, (condition,))
                said.append((condition.origin, (condition.polynomial - name(rest), None)))
        for quantity in sorted(names):
            sign = declared(quantity)
            if sign != "any":
                own = Condition(name(quantity), sign, "declared", quantity)
                self._learn(quantity, (sign, (own,)))
        waiting = True
        while waiting:
            waiting = any([self._from_equation(origin, own) for origin, own in said])
            waiting |= any([self._from_product(plain) for plain in list(self._conditions)])
            self._ranges.clear()  # they rest on the signs

    def _learn(self, quantity: str, new: _Known) -> bool:
        """Remember a sign of a name; whether it says more than before."""
        sign, why = self._known.get(quantity, _UNKNOWN)
        both = _both(sign, new[0])
        if both == sign:
            return False
        kept = new[1] if both == new[0] else _joined(why, new[1])
        self._known[quantity] = (both, kept)
        return True

    def _learn_about(self, plain: Polynomial, new: _Known) -> bool:
        """The same for a polynomial, written without a common number."""
        if plain.constant() is not None:
            return False  # it speaks of no quantity
        monomial, *others = plain.terms
        if not others and len(monomial) == 1 and monomial[0][1] == 1:
            return self._learn(monomial[0][0], new)
        sign, why = self._conditions.get(plain, _UNKNOWN)
        both = _both(sign, new[0])
        if both == sign:
            return False
        kept = new[1] if both == new[0] else _joined(why, new[1])
        self._conditions[plain] = (both, kept)
        return True

    def _from_product(self, plain: Polynomial) -> bool:
        """``a*(2*a*x + b) > 0`` gives the sign of ``2*a*x + b`` when ``a`` has one."""
        common = plain.common()
        if not common or len(plain.terms) == 1:
            return False
        one, why = self.of(Polynomial({common: 1}))
        if one not in STRICT:
            return False
        sign, more = self._conditions[plain]
        size, rest = plain.over(common).primitive()
        sign = product_sign(sign, one if size > 0 else product_sign(one, "negative"))
        return sign != "any" and self._learn_about(rest, (sign, _joined(more, why)))

    def _from_equation(self, origin: str, equation: Equation) -> bool:
        """``c*x^k + rest = 0`` gives the sign of ``x`` when ``c`` and ``rest`` have one."""
        zero, where = equation
        meant: tuple[Condition, ...] = ()
        if where is not None:
            seen, meant = self.of(where[0])
            if not fits(seen, where[1]):
                return False
        learned = False
        for quantity in sorted(zero.names()):
            if self._known.get(quantity, _UNKNOWN)[0] in ("positive", "negative"):
                continue
            power = zero.degree(quantity)
            inside = {m: c for m, c in zero.terms.items() if any(n == quantity for n, _ in m)}
            if any(dict(m)[quantity] != power for m in inside):
                continue
            factor = Polynomial(inside).over(((quantity, power),))
            rest = Polynomial({m: -c for m, c in zero.terms.items() if m not in inside})
            one, why = self.of(factor)
            two, more = self.of(rest)
            if one not in STRICT or two == "any":
                continue
            sign = product_sign(one, two)
            if power % 2 == 0:
                sign = {"positive": "nonzero", "zero": "zero"}.get(sign, "any")
            if sign != "any":
                own = Condition(name(quantity), sign, "follows", origin)
                learned |= self._learn(quantity, (sign, _joined(why, more, meant, (own,))))
        return learned

    def of(self, polynomial: Polynomial) -> _Known:
        """The sign of a polynomial, and the conditions that show it."""
        why: list[Condition] = []

        def of_name(quantity: str) -> str:
            sign, reasons = self._known.get(quantity, _UNKNOWN)
            why.extend(reasons)
            return sign

        seen = evident_sign(polynomial, of_name)
        if seen in STRICT or seen == "zero" or not polynomial:
            return seen, _joined(why)
        size, plain = polynomial.primitive()
        if plain in self._conditions:
            sign, reasons = self._conditions[plain]
            return sign if size > 0 else _OPPOSITE.get(sign, sign), reasons
        if seen != "any":
            return seen, _joined(why)
        parts = self._in_parts(polynomial)
        return parts if parts[0] != "any" else self._between(polynomial)

    # --- between which numbers something lies -------------------------------------------------

    def _between(self, polynomial: Polynomial, depth: int = 2) -> _Known:
        """The sign that shows in the numbers between which the parts lie.

        ``-a + a*e*cos(E)`` shows none as it stands. Taken together by ``a`` it is
        ``a*(-1 + e*cos(E))``, and that does.
        """
        if not 1 < len(polynomial.terms) <= MOST_TERMS:
            return _UNKNOWN
        total, why = _Range(Fraction(0), Fraction(0), True, True), list[Condition]()
        for monomial, coefficient in polynomial.terms.items():
            size = Fraction(coefficient)
            part = _Range(size, size, True, True)
            for quantity, power in monomial:
                own, reasons = self._range_of(quantity)
                part = part * own.power(power)
                why += reasons
            total = total + part
            if total.low is None and total.high is None:
                break
        if total.sign != "any":
            return total.sign, _joined(why)
        return self._together(polynomial, depth) if depth else _UNKNOWN

    def _together(self, polynomial: Polynomial, depth: int) -> _Known:
        """The same for a sum that is ordered by the powers of one of its names."""
        for quantity in sorted(polynomial.names()):
            known, reasons = self._known.get(quantity, _UNKNOWN)
            if known == "any":
                continue
            groups: dict[int, dict[Monomial, Number]] = {}
            for monomial, coefficient in polynomial.terms.items():
                power = dict(monomial).get(quantity, 0)
                rest = tuple(own for own in monomial if own[0] != quantity)
                groups.setdefault(power, {})[rest] = coefficient
            if not any(power and len(terms) > 1 for power, terms in groups.items()):
                continue
            signs, why = list[str](), list(reasons)
            for power, terms in groups.items():
                sign, more = self._of_group(Polynomial(terms), depth - 1)
                if power:
                    sign = product_sign(power_sign(known, power), sign)
                if sign == "any":
                    break
                signs.append(sign)
                why += more
            else:
                seen = sum_sign(signs)
                if seen != "any":
                    return seen, _joined(why)
        return _UNKNOWN

    def _of_group(self, polynomial: Polynomial, depth: int) -> _Known:
        why: list[Condition] = []

        def of_name(quantity: str) -> str:
            sign, reasons = self._known.get(quantity, _UNKNOWN)
            why.extend(reasons)
            return sign

        seen = evident_sign(polynomial, of_name)
        if seen != "any":
            return seen, _joined(why)
        size, plain = polynomial.primitive()
        if plain in self._conditions:
            sign, reasons = self._conditions[plain]
            return sign if size > 0 else _OPPOSITE.get(sign, sign), reasons
        return self._between(polynomial, depth)

    def _range_of(self, quantity: str) -> tuple[_Range, tuple[Condition, ...]]:
        """Between which numbers a name lies: by its sign, by what is stated, or as a sine."""
        if quantity not in self._ranges:
            sign, why = self._known.get(quantity, _UNKNOWN)
            out = _OF_SIGN.get(sign, _Range())
            if (size := self._sizes.get(quantity)) is not None:
                own = Condition(name(quantity), "any", "mathematics", size.says)
                inside = _Range(size.low, size.high, size.ends, size.ends)
                out = out.both(inside)  # what the sign says is often said by the size as well
                why = (own,) if out == inside else _joined(why, (own,))
            for plain, (sign, reasons) in self._conditions.items():
                times = plain.terms.get(((quantity, 1),))
                if times is None or len(plain.terms) != 2 or () not in plain.terms:
                    continue
                end = -Fraction(plain.terms[()]) / Fraction(times)
                if times < 0:
                    sign = _OPPOSITE.get(sign, sign)
                if sign in ("positive", "nonnegative"):
                    side = _Range(low=end, with_low=sign == "nonnegative")
                elif sign in ("negative", "nonpositive"):
                    side = _Range(high=end, with_high=sign == "nonpositive")
                else:
                    continue
                out, why = out.both(side), _joined(why, reasons)
            self._ranges[quantity] = out, why
        return self._ranges[quantity]

    def _in_parts(self, polynomial: Polynomial) -> _Known:
        """``J*P - l + r`` is positive when ``J*P - l`` is stated to be and ``r`` is."""
        for part, (sign, reasons) in self._conditions.items():
            shares = {
                Fraction(polynomial.terms[m]) / c
                for m, c in part.terms.items()
                if m in polynomial.terms
            }
            for share in sorted(shares):
                own = sign if share > 0 else _OPPOSITE.get(sign, sign)
                why: list[Condition] = []

                def of_name(quantity: str, why: list[Condition] = why) -> str:
                    known, more = self._known.get(quantity, _UNKNOWN)
                    why.extend(more)
                    return known

                seen = sum_sign((own, evident_sign(polynomial - part * share, of_name)))
                if seen != "any":
                    return seen, _joined(reasons, why)
        return _UNKNOWN


def _both(one: str, two: str) -> str:
    """What is known when both signs are; the first one when they contradict each other."""
    if one == "any" or one == two:
        return two
    if two == "any":
        return one
    pair = {one, two}
    for strict, weak in (("positive", "nonnegative"), ("negative", "nonpositive")):
        if pair <= {strict, weak, "nonzero"}:
            return strict
    return one
