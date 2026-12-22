"""Linear inequalities over named real variables, decided exactly (ADR-0029).

All in rational arithmetic:

* :func:`point`: do some values satisfy every row? The answer is such a point or the rows
  that cannot hold together.
* :func:`follows`: does a row hold wherever the others do? The answer is a sum of the others
  that gives it, or a point where they hold and it does not.
* :func:`largest`: how large can a sum of the variables get?
* :func:`eliminate`: what do the rows say about the other variables alone?

Every answer carries what shows it (Farkas and Motzkin multipliers or a point), and that is
checked by substitution before it is returned. The simplex method that finds it therefore
need not be trusted: a wrong pivot raises an error and gives no answer.

The multipliers come from the dual program ``min b.y, A'y = c, y >= 0``, which is in standard
form when the variables are free. Bland's rule makes the method end.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

__all__ = ["Conflict", "Derived", "Row", "eliminate", "follows", "largest", "point", "row"]

Point = dict[str, Fraction]
_ZERO: Final = Fraction(0)


@dataclass(frozen=True)
class Row:
    """``sum(terms[name] * name) <= bound``, or ``<`` when ``strict``."""

    terms: Mapping[str, Fraction]
    bound: Fraction
    strict: bool = False
    source: str = ""  # who states it, for the report

    def holds(self, at: Mapping[str, Fraction]) -> bool:
        value = sum((c * at.get(name, _ZERO) for name, c in self.terms.items()), _ZERO)
        return value < self.bound if self.strict else value <= self.bound

    def denied(self) -> Row:
        """The row that holds exactly where this one does not."""
        return Row({n: -c for n, c in self.terms.items()}, -self.bound, not self.strict)


@dataclass(frozen=True)
class Conflict:
    """Rows that cannot hold together: ``times`` of them sum to a false statement."""

    times: Mapping[int, Fraction]


@dataclass(frozen=True)
class Derived:
    """A row that follows: ``times`` of the others sum to its left side, at most ``bound``.

    ``strict``: below ``bound``, because a strict row is among them.
    """

    times: Mapping[int, Fraction]
    bound: Fraction
    strict: bool = False


def row(terms: Mapping[str, Fraction], op: str, value: Fraction, source: str = "") -> list[Row]:
    """The rows of one constraint ``terms op value`` (two for ``==``)."""
    up = Row(dict(terms), value, op == "<", source)
    down = Row({n: -c for n, c in terms.items()}, -value, op == ">", source)
    return {"<": [up], "<=": [up], ">": [down], ">=": [down], "==": [up, down]}[op]


def _combined(rows: Sequence[Row], times: Mapping[int, Fraction]) -> Row:
    """The sum of ``times[i] * rows[i]``: a row that follows from them."""
    terms: dict[str, Fraction] = {}
    bound, strict = _ZERO, False
    for index, factor in times.items():
        if factor < 0:
            raise ArithmeticError("a multiplier is negative")
        if factor:
            bound += factor * rows[index].bound
            strict = strict or rows[index].strict
            for name, value in rows[index].terms.items():
                terms[name] = terms.get(name, _ZERO) + factor * value
    return Row({n: c for n, c in terms.items() if c}, bound, strict)


# --- the simplex method on the dual ---------------------------------------------------------


@dataclass
class _Outcome:
    kind: str  # "optimum", "ray" (no upper bound) or "conflict" (no point)
    times: dict[int, Fraction]
    at: Point


def _pivot(table: list[list[Fraction]], basis: list[int], line: int, column: int) -> None:
    head = table[line]
    scale = head[column]
    head[:] = [v / scale for v in head]
    for k, other in enumerate(table):
        factor = other[column]
        if k != line and factor:
            other[:] = [v - factor * h if h else v for v, h in zip(other, head, strict=True)]
    basis[line] = column


def _minimize(
    table: list[list[Fraction]], basis: list[int], cost: Sequence[Fraction], columns: int
) -> int | None:
    """Pivot to a minimum over the first ``columns``; the column of a descent ray, or ``None``."""
    while True:
        entering = next(
            (
                j
                for j in range(columns)
                if j not in basis
                and cost[j]
                < sum((cost[b] * r[j] for b, r in zip(basis, table, strict=True)), _ZERO)
            ),
            None,
        )
        if entering is None:
            return None
        ratios = [
            (r[-1] / r[entering], basis[k], k) for k, r in enumerate(table) if r[entering] > 0
        ]
        if not ratios:
            return entering
        _pivot(table, basis, min(ratios)[2], entering)


def _maximize(rows: Sequence[Row], goal: Mapping[str, Fraction]) -> _Outcome:
    """The largest value of ``goal`` over the rows read as ``<=``."""
    names = sorted({n for r in rows for n in r.terms} | set(goal))
    m, n = len(rows), len(names)
    signs = [-1 if goal.get(name, _ZERO) < 0 else 1 for name in names]
    table = [
        [sign * r.terms.get(name, _ZERO) for r in rows]
        + [Fraction(int(k == i)) for k in range(n)]
        + [sign * goal.get(name, _ZERO)]
        for i, (name, sign) in enumerate(zip(names, signs, strict=True))
    ]
    basis = [m + i for i in range(n)]

    def prices(cost: Sequence[Fraction]) -> Point:
        return {
            name: signs[i]
            * sum((cost[b] * r[m + i] for b, r in zip(basis, table, strict=True)), _ZERO)
            for i, name in enumerate(names)
        }

    first = [_ZERO] * m + [Fraction(1)] * n
    _minimize(table, basis, first, m)
    if any(b >= m and r[-1] for b, r in zip(basis, table, strict=True)):
        return _Outcome("ray", {}, prices(first))
    for line, chosen in enumerate(basis):  # an equation left over is a combination of others
        if chosen >= m and (j := next((j for j in range(m) if table[line][j]), None)) is not None:
            _pivot(table, basis, line, j)
    cost = [r.bound for r in rows] + [_ZERO] * n
    down = _minimize(table, basis, cost, m)
    if down is not None:
        times = {b: -r[down] for b, r in zip(basis, table, strict=True) if b < m and r[down]}
        return _Outcome("conflict", {**times, down: Fraction(1)}, {})
    times = {b: r[-1] for b, r in zip(basis, table, strict=True) if b < m and r[-1]}
    return _Outcome("optimum", times, prices(cost))


# --- the questions --------------------------------------------------------------------------


def point(rows: Sequence[Row]) -> Point | Conflict:
    """Values at which every row holds, or a conflict among the rows."""
    slack = " "  # no variable has this name; it measures how strictly the strict rows hold
    one = Fraction(1)
    relaxed = [Row({**r.terms, slack: one}, r.bound) if r.strict else r for r in rows]
    found = _maximize([*relaxed, Row({slack: one}, one)], {slack: one})
    at = {n: v for n, v in found.at.items() if n != slack}
    if found.kind == "optimum" and found.at[slack] > 0:
        if not all(r.holds(at) for r in rows):
            raise ArithmeticError("the point found breaks a row")
        return at
    times = {i: t for i, t in found.times.items() if i < len(rows) and t}
    total = _combined(rows, times)
    if total.terms or total.bound > 0 or (total.bound == 0 and not total.strict):
        raise ArithmeticError("the rows found do not conflict")
    return Conflict(times)


def largest(rows: Sequence[Row], terms: Mapping[str, Fraction]) -> Derived | None:
    """The smallest bound of ``sum(terms[name] * name)`` over ``rows``; ``None`` without one."""
    found = _maximize(rows, terms)
    if found.kind != "optimum":
        return None
    total = _combined(rows, found.times)
    if total.terms != {n: c for n, c in terms.items() if c}:
        raise ArithmeticError("the multipliers found do not give the row")
    return Derived(found.times, total.bound, total.strict)


def follows(rows: Sequence[Row], goal: Row) -> Derived | Point:
    """How ``goal`` follows from ``rows`` with the smallest bound, or where it fails.

    The rows must have a point (:func:`point`); from a conflict everything follows.
    """
    found = largest(rows, goal.terms)
    if found is not None and (
        found.bound < goal.bound
        or (found.bound == goal.bound and (found.strict or not goal.strict))
    ):
        return found
    where = point([*rows, goal.denied()])
    if not isinstance(where, Conflict):
        return where
    share = where.times.get(len(rows))
    if share is None:
        raise ValueError("the rows have no point: everything follows from them")
    times = {i: t / share for i, t in where.times.items() if i < len(rows)}
    total = _combined(rows, times)
    return Derived(times, total.bound, total.strict)


def eliminate(rows: Iterable[Row], names: Iterable[str], limit: int) -> list[Row]:
    """What ``rows`` say about the variables other than ``names`` (Fourier-Motzkin).

    A point of the result can be completed to a point of ``rows``, and no other point can.
    More than ``limit`` rows on the way raise :class:`ValueError`.
    """
    left = list(rows)
    for name in names:
        above = [r for r in left if r.terms.get(name, _ZERO) > 0]
        below = [r for r in left if r.terms.get(name, _ZERO) < 0]
        left = [r for r in left if not r.terms.get(name)]
        if len(left) + len(above) * len(below) > limit:
            raise ValueError(f"eliminating {name} gives more than {limit} rows")
        for a in above:
            for b in below:
                pair = _combined([a, b], {0: 1 / a.terms[name], 1: -1 / b.terms[name]})
                left.append(Row(pair.terms, pair.bound, pair.strict, a.source))
    return left
