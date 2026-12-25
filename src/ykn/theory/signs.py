"""What is known about the sign of a quantity or an expression, and why (ADR-0045).

Dividing by something is allowed when it is not 0, and ``x^2 = y^2`` gives ``x = y`` only when
both are positive. So a derivation needs signs, and a sign is an assumption like any other: it is
declared for a quantity, stated as an inequality, meant by a formula that divides by something,
or it follows from an equation all of whose other parts have one: ``F = m*d*w^2`` is positive when
``m``, ``d`` and ``w`` are. An inequality is such an equation too: ``b < p`` says that ``p`` is
``b`` and something positive, so ``p`` is positive when ``b`` is not negative.

Signs are never guessed. The sign of a sum is known only when all its terms point the same way:
``a^2 - 2*a*b + b^2`` has none here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from ykn.theory.polynomials import Polynomial, name

__all__ = [
    "STRICT",
    "Condition",
    "Equation",
    "Signs",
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
    #: divides by it, or it ``follows`` from an equation.
    kind: str
    #: The quantity, the assumption or the result; empty for the formula that is derived.
    origin: str

    @property
    def says(self) -> str:
        return f"{self.polynomial} {_WORDS[self.sign]}"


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
    """

    def __init__(
        self,
        names: Iterable[str],
        declared: Callable[[str], str],
        conditions: Sequence[Condition],
        equations: Mapping[str, Equation],
    ) -> None:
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
        return (seen, _joined(why)) if seen != "any" else self._in_parts(polynomial)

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
