"""Taking a polynomial apart into factors, where that is easy (ADR-0045).

``Emu^2 = (mp - Ev)^2`` says one of two things, and which one matters: each factor of an equation
is a case of its own. :func:`split` finds the factors of a polynomial that is of degree one or two
in some quantity, which covers the equations of most theories here. It may miss a factor; every
factor it gives is one, because the product was divided out exactly.
"""

from __future__ import annotations

from fractions import Fraction

from ykn.theory.polynomials import ONE, ZERO, Monomial, Polynomial, name, whole_root

__all__ = ["factored", "root", "split"]


def factored(polynomial: Polynomial) -> str:
    """The polynomial as people write it: as a product, where it is one."""
    if len(polynomial.terms) < 2:
        return str(polynomial)
    number, left = polynomial.primitive()
    found: list[tuple[Polynomial, int]] = []
    for factor in split(left):
        power = 0
        while (less := left.divided(factor)) is not None:
            left, power = less, power + 1
        found.append((factor, power))
    rest = left.constant()
    if rest is None or found == [(polynomial, 1)]:
        return str(polynomial)
    number *= rest
    parts = [
        (f"({factor})" if len(factor.terms) > 1 else str(factor)) + (f"^{p}" if p > 1 else "")
        for factor, p in found
    ]
    if parts == [f"({found[0][0]})"] and abs(number) == 1:
        return str(polynomial)
    front = "" if number == 1 else "-" if number == -1 else f"{number}*"
    return front + "*".join(parts)


def root(polynomial: Polynomial, power: int = 2) -> Polynomial | None:
    """The polynomial whose power this is, or ``None``."""
    if not polynomial:
        return ZERO
    order = sorted(polynomial.names())

    def rank(monomial: Monomial) -> tuple[int, ...]:
        powers = dict(monomial)
        return tuple(powers.get(n, 0) for n in order)

    lead = max(polynomial.terms, key=rank)
    first = Fraction(polynomial.terms[lead])
    if any(p % power for _, p in lead) or (first < 0 and power % 2 == 0):
        return None
    above, below = whole_root(abs(first.numerator), power), whole_root(first.denominator, power)
    if above is None or below is None:
        return None
    number = Fraction(above if first > 0 else -above, below)
    head = Polynomial({tuple((n, p // power) for n, p in lead): number})
    under, out = head ** (power - 1) * power, head
    for _ in range(len(polynomial.terms) + 1):
        left = polynomial - out**power
        if not left:
            return out
        top = max(left.terms, key=rank)
        step = Polynomial({top: left.terms[top]}).divided(under)
        if step is None:
            return None
        out = out + step
    return None


def split(polynomial: Polynomial) -> list[Polynomial]:
    """Factors whose product is the polynomial times a number; only itself when none is found."""
    _, plain = polynomial.primitive()
    shared = plain.common()
    out = [name(n) for n, _ in shared]
    waiting = [plain.over(shared)]
    while waiting:
        own = waiting.pop()
        if own.constant() is not None:
            continue
        base = next((r for k in (3, 5, 2) if (r := root(own, k)) is not None), None)
        if base is not None:
            waiting.append(base.primitive()[1])
            continue
        pair = _pair(own)
        if pair is None:
            out.append(own)
        else:
            waiting += pair
    return sorted(dict.fromkeys(out), key=lambda f: (len(f.terms), f.degree(), str(f)))


def _pair(polynomial: Polynomial) -> tuple[Polynomial, Polynomial] | None:
    for quantity in sorted(polynomial.names()):
        degree = polynomial.degree(quantity)
        if degree > 2:
            continue
        c, b, a = (_coefficient(polynomial, quantity, i) for i in range(3))
        if degree == 1:
            candidates = [b]
        else:
            square = root(b * b - a * c * 4)
            if square is None:
                continue
            line = a * name(quantity) * 2 + b
            candidates = [line - square, line + square]
        for own in candidates:
            for by in (ONE, a):
                less = own.divided(by) if by else None
                if less is None or less.constant() is not None:
                    continue
                _, factor = less.primitive()
                other = polynomial.divided(factor)
                if other is not None and other.constant() is None:
                    return factor, other.primitive()[1]
    return None


def _coefficient(polynomial: Polynomial, quantity: str, power: int) -> Polynomial:
    return Polynomial(
        {
            tuple((n, p) for n, p in m if n != quantity): c
            for m, c in polynomial.terms.items()
            if dict(m).get(quantity, 0) == power
        }
    )
