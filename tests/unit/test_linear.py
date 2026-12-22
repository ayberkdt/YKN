"""Exact linear inequalities (ADR-0029): each answer is checked by substitution here as well."""

from __future__ import annotations

import random
from collections.abc import Sequence
from fractions import Fraction as F

import pytest

from ykn.evidence import linear
from ykn.evidence.linear import Conflict, Derived, Row, eliminate, follows, point, row


def _row(terms: dict[str, int | str], op: str, value: int | str) -> Row:
    (only,) = row({n: F(c) for n, c in terms.items()}, op, F(value))
    return only


def _sum(rows: Sequence[Row], times: dict[int, F]) -> tuple[dict[str, F], F, bool]:
    """The sum of ``times[i] * rows[i]``, written independently of the module."""
    names = {n for i in times for n in rows[i].terms}
    left = {n: sum((t * rows[i].terms.get(n, F(0)) for i, t in times.items()), F(0)) for n in names}
    assert all(t >= 0 for t in times.values())
    bound = sum((t * rows[i].bound for i, t in times.items()), F(0))
    return (
        {n: c for n, c in left.items() if c},
        bound,
        any(rows[i].strict and t > 0 for i, t in times.items()),
    )


def _holds(rows: Sequence[Row], at: dict[str, F]) -> bool:
    for r in rows:
        value = sum((c * at.get(n, F(0)) for n, c in r.terms.items()), F(0))
        if value > r.bound or (r.strict and value == r.bound):
            return False
    return True


def test_an_error_budget_is_added_up_exactly() -> None:
    rows = [
        _row({"acc": 1}, "<=", "1/1000000000"),
        _row({"pos": 1, "acc": -500_000_000}, "<=", "1/5"),
    ]
    found = follows(rows, _row({"pos": 1}, "<=", 1))
    assert found == Derived({0: F(500_000_000), 1: F(1)}, F(7, 10))
    # one tenth less room and it no longer follows; the point shows why
    where = follows(rows, _row({"pos": 1}, "<=", "69/100"))
    assert isinstance(where, dict)
    assert _holds(rows, where)
    assert where["pos"] > F(69, 100)


def test_strict_rows_are_kept_apart() -> None:
    open_, closed = _row({"x": 1}, "<", 1), _row({"x": 1}, "<=", 1)
    assert isinstance(follows([open_], _row({"x": 1}, "<", 1)), Derived)
    assert follows([closed], _row({"x": 1}, "<", 1)) == {"x": F(1)}
    assert isinstance(follows([open_], closed), Derived)
    # x < y, y < x + 1 has a point; x < y, y < x has none; x <= y, y <= x has one
    apart = [_row({"x": 1, "y": -1}, "<", 0), _row({"y": 1, "x": -1}, "<", 1)]
    found = point(apart)
    assert isinstance(found, dict)
    assert _holds(apart, found)
    both = [_row({"x": 1, "y": -1}, "<", 0), _row({"y": 1, "x": -1}, "<", 0)]
    assert point(both) == Conflict({0: F(1, 2), 1: F(1, 2)})
    assert isinstance(
        point([_row({"x": 1, "y": -1}, "<=", 0), _row({"y": 1, "x": -1}, "<=", 0)]), dict
    )


def test_a_strict_row_shows_a_strict_goal_that_a_closed_one_does_not() -> None:
    """Both rows bound 2*x by 2; only the second keeps it below."""
    rows = [_row({"x": 1}, "<=", 1), _row({"x": 1}, "<", 1)]
    assert follows(rows, _row({"x": 2}, "<", 2)) == Derived({1: F(2)}, F(2), True)
    assert follows(rows[:1], _row({"x": 2}, "<", 2)) == {"x": F(1)}


def test_a_row_and_its_denial_divide_the_line() -> None:
    for op, at_bound in (("<=", True), ("<", False), (">=", True), (">", False)):
        found = _row({"x": 2}, op, 3)
        for value in (F(1), F(3, 2), F(2)):
            inside = at_bound if value == F(3, 2) else (value < F(3, 2)) is (op[0] == "<")
            assert found.holds({"x": value}) is inside, (op, value)
            assert found.denied().holds({"x": value}) is not inside, (op, value)
    assert _row({"x": 1}, "<=", 0).holds({})  # a variable without a value is zero


def test_a_wrong_answer_of_the_simplex_method_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the solver returns is checked, so a solver error is an error, not an answer."""
    rows = [_row({"x": 1}, "<=", 1), _row({"x": 1}, ">=", 0)]

    def answer(kind: str, times: dict[int, F], at: dict[str, F]) -> None:
        monkeypatch.setattr(linear, "_maximize", lambda *_: linear._Outcome(kind, times, at))

    answer("optimum", {0: F(2)}, {})  # 2x <= 2 does not bound x
    with pytest.raises(ArithmeticError, match="do not give the row"):
        follows(rows, _row({"x": 1}, "<=", 1))
    answer("optimum", {0: F(1), 1: F(-1)}, {})
    with pytest.raises(ArithmeticError, match="negative"):
        follows(rows, _row({"x": 2}, "<=", 1))
    answer("optimum", {}, {"x": F(2), " ": F(1)})
    with pytest.raises(ArithmeticError, match="breaks a row"):
        point(rows)
    for times in ({0: F(1)}, {0: F(1), 1: F(1)}, {}):  # x <= 1; 0 <= 1; 0 <= 0
        answer("conflict", times, {})
        with pytest.raises(ArithmeticError, match="do not conflict"):
            point(rows)


def test_what_is_not_bounded_does_not_follow() -> None:
    rows = [_row({"x": 1}, ">=", 0), _row({"x": 1, "y": -1}, "<=", 3)]
    where = follows(rows, _row({"x": 1}, "<=", 1000))
    assert isinstance(where, dict)
    assert _holds(rows, where)
    assert where["x"] > 1000
    where = follows([], _row({"free": 1}, "<=", 5))
    assert isinstance(where, dict)
    assert where["free"] > 5


def test_nothing_is_derived_from_a_conflict() -> None:
    rows = [_row({"x": 1}, ">=", 2), _row({"x": 1}, "<=", 1)]
    assert point(rows) == Conflict({0: F(1), 1: F(1)})
    with pytest.raises(ValueError, match="everything follows"):
        follows(rows, _row({"y": 1}, "<=", 0))
    assert point([]) == {}
    assert isinstance(point([_row({}, "<", 0)]), Conflict)  # 0 < 0
    assert point([_row({}, "<=", 0)]) == {}


def test_an_equation_is_two_rows() -> None:
    rows = row({"total": F(1), "a": F(-1), "b": F(-1)}, "==", F(0))
    rows += [_row({"a": 1}, "<=", 2), _row({"b": 1}, "<=", 3)]
    found = follows(rows, _row({"total": 1}, "<=", 5))
    assert isinstance(found, Derived)
    assert found.bound == 5


def _random_rows(rng: random.Random, names: Sequence[str], count: int) -> list[Row]:
    rows = []
    while len(rows) < count:
        terms = {n: F(rng.randint(-3, 3), rng.randint(1, 3)) for n in names if rng.random() < 0.7}
        terms = {n: c for n, c in terms.items() if c}
        if terms:
            rows.append(Row(terms, F(rng.randint(-6, 6), rng.randint(1, 2)), rng.random() < 0.3))
    return rows


def test_every_answer_on_random_systems_is_shown_by_what_it_returns() -> None:
    """A point satisfies the rows; a conflict sums to 0 <= negative (or 0 < 0). One must hold."""
    rng = random.Random(20261222)
    points = conflicts = derived = refuted = 0
    for _ in range(1500):
        names = ["x", "y", "z", "w"][: rng.randint(1, 4)]
        rows = _random_rows(rng, names, rng.randint(1, 9))
        found = point(rows)
        if isinstance(found, Conflict):
            conflicts += 1
            left, bound, strict = _sum(rows, dict(found.times))
            assert left == {}
            assert bound < 0 or (bound == 0 and strict)
            continue
        points += 1
        assert _holds(rows, found)
        (goal,) = _random_rows(rng, names, 1)
        answer = follows(rows, goal)
        if isinstance(answer, Derived):
            derived += 1
            left, bound, strict = _sum(rows, dict(answer.times))
            assert (left, bound) == (dict(goal.terms), answer.bound)
            assert bound < goal.bound or (bound == goal.bound and (strict or not goal.strict))
        else:
            refuted += 1
            assert _holds(rows, answer)
            assert not _holds([goal], answer)
    assert min(points, conflicts, derived, refuted) > 100, (points, conflicts, derived, refuted)


def test_the_bound_is_the_smallest_one() -> None:
    """The bound found is reached: one below it (strictly inside) does not follow."""
    rng = random.Random(7)
    tried = 0
    while tried < 200:
        rows = [Row(r.terms, r.bound) for r in _random_rows(rng, ["x", "y", "z"], 7)]
        if isinstance(point(rows), Conflict):
            continue
        (goal,) = _random_rows(rng, ["x", "y", "z"], 1)
        found = follows(rows, Row(goal.terms, F(10**9)))
        if isinstance(found, Derived):
            tried += 1
            assert not isinstance(follows(rows, Row(goal.terms, found.bound, True)), Derived)


def test_elimination_keeps_exactly_the_points_that_can_be_completed() -> None:
    rng = random.Random(3)
    seen = {True: 0, False: 0}
    for _ in range(300):
        rows = _random_rows(rng, ["x", "y", "z"], 6)
        shadow = eliminate(rows, ["z", "y"], 10_000)
        assert all(set(r.terms) <= {"x"} for r in shadow)
        at = F(rng.randint(-8, 8), 2)
        fixed = [*rows, *row({"x": F(1)}, "==", at)]
        can = isinstance(point(fixed), dict)
        assert _holds(shadow, {"x": at}) is can
        seen[can] += 1
    assert min(seen.values()) > 50, seen
    pairs = [_row({"x": 1, "y": s}, "<=", k) for s in (1, -1) for k in (0, 1)]
    assert len(eliminate(pairs, ["y"], 4)) == 4
    with pytest.raises(ValueError, match="more than 3 rows"):
        eliminate(pairs, ["y"], 3)
