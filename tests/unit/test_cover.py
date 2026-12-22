"""The ``cover`` study: points and declared slopes show a property in a box (ADR-0035)."""

from __future__ import annotations

import contextlib
import itertools
import math
import random
from fractions import Fraction
from typing import Any

import pytest

from ykn.evidence.cover import MAX_POINTS, refinement
from ykn.evidence.order import check_study, encode, fits, scope_misfit
from ykn.evidence.pytest_plugin import cover


def _study(pairs: Any, **fields: Any) -> dict[str, Any]:
    """A study in one dimension on [0, 4] with slope 1, from ``(x, margin)`` pairs."""
    study: dict[str, Any] = {
        "kind": "cover",
        "statement": "the margin is not negative",
        "box": {"x": [0, 4]},
        "slopes": {"x": 1},
        "slope_basis": "derived by hand",
        "evaluation_error": 0,
        "points": [
            {"at": at if isinstance(at, dict) else {"x": at}, "margin": m} for at, m in pairs
        ],
        **fields,
    }
    return encode({k: v for k, v in study.items() if v is not ...})


def _check(pairs: Any, **fields: Any) -> dict[str, Any]:
    return check_study(_study(pairs, **fields))


def _asked(margin: Any, box: Any, slopes: Any, error: float) -> list[tuple[Any, float]]:
    """The points :func:`refinement` asks for until it is satisfied, each with its margin."""
    found: list[tuple[Any, float]] = []
    counted = []

    def run() -> Any:
        counted.append((yield from refinement(box, slopes, error)))

    search = run()
    point = next(search, None)
    while point is not None:
        found.append((point, margin(**point)))
        with contextlib.suppress(StopIteration):
            point = search.send(found[-1][1])
            continue
        point = None
    assert counted == [len(found)]
    return found


#: Both ends of the box with a margin of zero: they test the slope and reach nothing else.
ENDS = [(0, 0), (4, 0)]


# --- the covering -------------------------------------------------------------------------------


def test_neighbourhoods_that_touch_cover_the_box() -> None:
    found = _check([(1, 1), (3, 1)])  # [0, 2] and [2, 4]
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    assert found["values"]["covered"] is True
    assert found["values"]["uncovered_at"] is None
    assert found["values"]["min_margin"] == 1.0
    assert found["values"]["at"] == {"x": 1.0}


@pytest.mark.parametrize(
    ("points", "low", "high"),
    [
        ([(1, 0.75), (3, 1)], 0, 0.25),  # before the first
        ([(1, 1), (3, 0.875)], 2, 2.125),  # between them
        ([(1, 1), (2.5, 1)], 3.5, 4),  # behind the last
        ([(4, 1), (0.5, 0)], 0, 3),
    ],
)
def test_a_hole_is_named(points: Any, low: float, high: float) -> None:
    found = _check(points)
    assert found["verdict"] == "not_verified"
    assert found["values"]["covered"] is False
    hole = found["values"]["uncovered_at"]["x"]
    assert low <= hole <= high
    assert "lies in the neighbourhood of no point" in found["reasons"][0]


def test_the_slope_sets_how_far_a_margin_reaches() -> None:
    assert _check([(2, 2), *ENDS])["verdict"] == "verified"
    assert _check([(2, 2), *ENDS], slopes={"x": 1.25})["verdict"] == "not_verified"
    assert _check([(2, 2.5), *ENDS], slopes={"x": 1.25})["verdict"] == "verified"
    # no slope: what holds at one point holds at every point
    assert _check([(3, 0), (4, 0)], slopes={"x": 0})["verdict"] == "verified"


def test_the_evaluation_error_is_taken_off_every_margin() -> None:
    assert _check([(2, 2.5), *ENDS], evaluation_error=0.5)["verdict"] == "verified"
    assert _check([(2, 2.5), *ENDS], evaluation_error=0.501)["verdict"] == "not_verified"


def _held(x: Fraction, balls: list[tuple[Fraction, Fraction]]) -> bool:
    return any(abs(x - centre) <= reach for centre, reach in balls)


def test_one_dimension_agrees_with_a_check_of_every_end() -> None:
    """A union of closed intervals has a hole if and only if an end or a gap's middle is out."""
    rng = random.Random(20261222)
    seen = {True: 0, False: 0}
    for _ in range(3000):
        low = Fraction(rng.randint(-8, 4), rng.choice([1, 2, 4]))
        high = low + Fraction(rng.randint(1, 16), rng.choice([1, 2, 4]))
        slope = Fraction(rng.choice([1, 1, 2, 3]), rng.choice([1, 2]))
        error = Fraction(rng.choice([0, 0, 1]), 4)
        at = [low, high, *(low + (high - low) * Fraction(rng.randint(0, 16), 16) for _ in "ab")]
        # margins that respect the slope: the lower envelope of cones is one
        heights = [Fraction(rng.randint(0, 24), 4) for _ in at]
        margins = [
            min(h + slope * abs(x - y) for h, y in zip(heights, at, strict=True)) for x in at
        ]
        found = _check(
            [(float(x), float(m)) for x, m in zip(at, margins, strict=True)],
            box={"x": [float(low), float(high)]},
            slopes={"x": float(slope)},
            evaluation_error=float(error),
        )
        balls = [
            (x, (m - error) / slope) for x, m in zip(at, margins, strict=True) if m - error >= 0
        ]
        ends = {low, high, *(c - r for c, r in balls), *(c + r for c, r in balls)}
        cuts = sorted(x for x in ends if low <= x <= high)
        probes = [*cuts, *((a + b) / 2 for a, b in itertools.pairwise(cuts))]
        covered = all(_held(x, balls) for x in probes)
        assert found["values"]["covered"] is covered
        assert (found["verdict"] == "verified") is covered
        if not covered:
            assert not _held(Fraction(found["values"]["uncovered_at"]["x"]), balls)
        seen[covered] += 1
    assert min(seen.values()) > 500


def test_several_dimensions_agree_with_points_of_the_box() -> None:
    rng = random.Random(7)
    seen = {True: 0, False: 0}
    for _ in range(300):
        names = ["a", "b", "c"][: rng.choice([2, 2, 3])]
        box = {n: [0, rng.randint(1, 4)] for n in names}
        slopes = {n: rng.choice([0, 0.5, 1, 1, 2, 3]) for n in names}
        at = [
            {n: box[n][1] * rng.randint(0, 8) / 8 for n in names} for _ in range(rng.randint(1, 10))
        ]
        at += [{**at[0], n: end} for n in names for end in box[n]]

        def apart(x: dict[str, Any], y: dict[str, Any], slopes: Any = slopes) -> Fraction:
            return sum(
                (Fraction(s) * abs(Fraction(x[n]) - Fraction(y[n])) for n, s in slopes.items()),
                Fraction(0),
            )

        # a third, so that no two neighbourhoods touch without slack
        heights = [Fraction(rng.randint(0, 24), 4) + Fraction(1, 3) for _ in at]
        margins = [min(h + apart(x, y) for h, y in zip(heights, at, strict=True)) for x in at]
        rounded = [(x, float(m)) for x, m in zip(at, margins, strict=True)]
        study = _study(rounded, box=box, slopes=slopes, evaluation_error=1e-12)
        balls = [(x, Fraction(m) - Fraction(1e-12)) for x, m in rounded]
        covered = check_study(study)["values"]["covered"]
        seen[covered] += 1
        if covered:
            for _ in range(40):
                x = {n: box[n][1] * rng.randint(0, 64) / 64 for n in names}
                assert any(apart(x, y) <= m for y, m in balls)
        else:
            hole = check_study(study)["values"]["uncovered_at"]
            assert all(box[n][0] <= hole[n] <= box[n][1] for n in names)
            assert not any(apart(hole, y) <= m for y, m in balls)
    assert min(seen.values()) > 50


def test_a_corner_may_be_reached_exactly() -> None:
    box = {"box": {"x": [0, 1], "y": [0, 1]}, "slopes": {"x": 1, "y": 1}}
    cross = [({"x": 0.5, "y": y}, 0.5) for y in (0, 1)] + [({"x": 0, "y": 0.5}, 0.5)]
    middle = {"x": 0.5, "y": 0.5}
    found = _check([(middle, 1), *cross], **box)
    assert (found["verdict"], found["values"]["largest_slope_use"]) == ("verified", 1.0)
    assert _check([(middle, 0.999), *cross], **box)["values"]["covered"] is False


def test_the_smallest_gap_is_a_gap() -> None:
    """Between 0 and 2^-150 nothing is shown: far below what a rounded sum could tell."""
    starts = [(2.0**-100, 2.0**-150), (2.0**-60, 2.0**-100), (2.0**-10, 2.0**-60), (0.5, 2.0**-10)]
    points = [(0, 0), *((c, c - start) for c, start in starts), (1, 0.5)]
    for (centre, margin), (_, start) in zip(points[1:], starts, strict=False):
        assert Fraction(centre) - Fraction(margin) == Fraction(start)  # the margins are exact
    found = _check(points, box={"x": [0, 1]})
    assert found["values"]["covered"] is False
    assert 0 < found["values"]["uncovered_at"]["x"] < 2.0**-150
    points[1] = (2.0**-100, 2.0**-100)
    assert _check(points, box={"x": [0, 1]})["verdict"] == "verified"


def test_a_hole_is_told_in_every_dimension() -> None:
    corners = [({"x": x, "y": y}, 1) for x in (0, 4) for y in (1, 3)]
    found = _check(corners, box={"x": [0, 4], "y": [1, 3]}, slopes={"x": 1, "y": 0})
    assert found["values"]["uncovered_at"] == {"x": 2.0, "y": 2.0}  # any y would do


def test_the_largest_study() -> None:
    names = [f"x{i}" for i in range(8)]
    middle = dict.fromkeys(names, 0.5)
    points = [(middle, 4), *(({**middle, n: 0}, 4) for n in names)]
    unit = {"box": {n: [0, 1] for n in names}, "slopes": dict.fromkeys(names, 1)}
    assert _check(points, **unit)["verdict"] == "verified"
    many = [(4 * i / (MAX_POINTS - 1), 1) for i in range(MAX_POINTS)]
    assert _check(many)["verdict"] == "verified"


def test_a_covering_without_slack_is_not_assumed() -> None:
    """Squares on their corners tile the box exactly; no piece of a halved box lies in one."""
    cells = [(i / 2, j / 2) for i in range(7) for j in range(7) if (i + j) % 2 == 0]
    found = _check(
        [({"x": x, "y": y}, 0.5) for x, y in cells],
        box={"x": [0, 3], "y": [0, 3]},
        slopes={"x": 1, "y": 1},
    )
    assert found["verdict"] == "not_verified"
    assert found["values"]["covered"] is None
    assert "could not be decided" in found["reasons"][0]


# --- what the points say about the declarations -------------------------------------------------


def test_margins_further_apart_than_the_slopes_allow_refute_them() -> None:
    found = _check([(1, 5), (3, 2)])  # 3 over a distance of 2
    assert found["verdict"] == "not_verified"
    assert "x = 1 and at x = 3 are further apart" in found["reasons"][0]
    assert found["values"]["largest_slope_use"] == 1.5
    # half a unit of error on each side explains it
    assert _check([(1, 5), (3, 2)], evaluation_error=0.5)["verdict"] == "verified"
    assert _check([(1, 5), (3, 2)], evaluation_error=0.49)["verdict"] == "not_verified"


def test_one_point_has_one_margin() -> None:
    found = _check([(2, 5), (2, 4)])
    assert "further apart" in found["reasons"][0]
    assert found["values"]["largest_slope_use"] is None
    assert _check([(2, 5), (2, 5), (3, 5)])["verdict"] == "verified"


def test_neighbours_refute_the_slopes_among_many_points() -> None:
    count = 400
    at = [4 * i / (count - 1) for i in range(count)]
    margins = [3.0 if i != 137 else 2.9 for i in range(count)]
    found = _check(list(zip(at, margins, strict=True)))
    assert "further apart" in found["reasons"][0]
    margins[137] = 3.0
    assert _check(list(zip(at, margins, strict=True)))["verdict"] == "verified"


def test_a_negative_margin_is_a_counterexample() -> None:
    found = _check([(1, 1), (3, -2), (2, -0.5)])
    assert found["verdict"] == "not_verified"
    assert "fails at 2 of 3 points, worst at x = 3 (margin -2)" in found["reasons"][0]
    assert found["values"]["counterexamples"] == [
        {"point": {"x": 3.0}, "margin": -2.0},
        {"point": {"x": 2.0}, "margin": -0.5},
    ]
    assert found["values"]["covered"] is None


def test_the_points_have_to_test_every_slope() -> None:
    """One point reaches as far as the slopes say, however wrong they are."""
    found = _check([(2, 2)])
    assert found["verdict"] == "not_verified"
    assert "nothing tests the slope of x" in found["reasons"][0]
    assert "further apart" in _check([(2, 2), (0, 1)], slopes={"x": 0.1})["reasons"][0]
    plane = {"box": {"x": [0, 1], "y": [0, 1]}, "slopes": {"x": 1, "y": 0}}
    across = [({"x": 0, "y": 0}, 5), ({"x": 1, "y": 1}, 5)]
    assert "the slope of x, y:" in _check(across, **plane)["reasons"][0]
    across.append(({"x": 1, "y": 0}, 5))
    assert _check(across, **plane)["verdict"] == "verified"
    # a dimension that is said not to matter is tested like the others
    across[1] = ({"x": 1, "y": 1}, 4.5)
    assert "further apart" in _check(across, **plane)["reasons"][0]


def test_a_margin_within_its_error_is_no_counterexample_and_shows_nothing() -> None:
    found = _check([(2, -0.25), (3, -0.25)], evaluation_error=0.25)
    assert found["values"]["counterexamples"] == []
    assert found["values"]["covered"] is False
    assert _check([(2, -0.26)], evaluation_error=0.25)["values"]["counterexamples"]


def test_a_margin_that_is_no_number_is_a_failure() -> None:
    found = _check([(1, 1), (3, None)])
    assert "worst at x = 3 (margin not a finite number)" in found["reasons"][0]
    assert found["values"]["min_margin"] is None
    assert found["values"]["counterexamples"] == [{"point": {"x": 3.0}, "margin": None}]


@pytest.mark.parametrize(
    ("missing", "said"),
    [("slope_basis", "where the bounds on the slopes"), ("evaluation_error", "how exact")],
)
def test_what_is_not_declared_makes_the_verdict_conditional(missing: str, said: str) -> None:
    found = _check([(2, 2), *ENDS], **{missing: ...})
    assert found["verdict"] == "conditional"
    assert said in found["reasons"][0]
    # numbers that fail are not verified whatever is missing
    assert _check([(2, 1), *ENDS], **{missing: ...})["verdict"] == "not_verified"


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        ({"statement": " "}, "statement"),
        ({"box": {}}, "1 to 8 ranges"),
        ({"box": {f"x{i}": [0, 1] for i in range(9)}}, "1 to 8 ranges"),
        ({"box": {"x": [0]}}, "box.x must be"),
        ({"box": {"x": [4, 4]}}, "low < high"),
        ({"slopes": {}}, "one number for every range"),
        ({"slopes": {"x": 1, "y": 1}}, "one number for every range"),
        ({"slopes": {"x": -1}}, "must not be negative"),
        ({"slopes": {"x": "inf"}}, "must be finite"),
        ({"slope_basis": ""}, "slope_basis"),
        ({"evaluation_error": -1}, "must not be negative"),
        ({"points": []}, "points must be a list"),
        ({"points": [{"at": {"x": 1}}]}, "points[0] must be an object"),
        ({"points": [{"at": {"y": 1}, "margin": 1}]}, "must give a value for x"),
        ({"points": [{"at": {"x": 5}, "margin": 1}]}, "outside the box"),
        (
            {
                "box": {"x": [0, 4], "y": [0, 4]},
                "slopes": {"x": 1, "y": 1},
                "points": [{"at": {"x": 1, "y": -1}, "margin": 1}],
            },
            "outside the box",
        ),
        ({"points": [{"at": {"x": 1}, "margin": "nan"}]}, "must be finite"),
        ({"points": [{"at": {"x": 1}, "margin": 9}] * (MAX_POINTS + 1)}, "at most"),
    ],
)
def test_a_study_that_cannot_be_judged(fields: dict[str, Any], said: str) -> None:
    found = _check([(2, 2)], **fields)
    assert found["verdict"] == "invalid"
    assert said in found["reasons"][0]


# --- choosing the points ------------------------------------------------------------------------

FUNCTIONS: Any = [
    (lambda x: 1.2 - math.sin(3 * x), {"x": [0.0, 10.0]}, {"x": 3.0}),
    (
        lambda x, y: 1.5 - math.sin(x) * math.cos(2 * y),
        {"x": [0.0, 6.0], "y": [-2.0, 2.0]},
        {"x": 1.0, "y": 2.0},
    ),
    (
        lambda x, y, z: 2.0 - math.sin(x + y + z),
        {"x": [0.0, 2.0], "y": [0.0, 2.0], "z": [0.1, 2.0]},
        {"x": 1.0, "y": 1.0, "z": 1.0},
    ),
    (lambda x, y: 0.5 + 0.0 * x * y, {"x": [0.0, 1.0], "y": [0.0, 1.0]}, {"x": 0.0, "y": 0.0}),
    (lambda x, y: 1.0 - x, {"x": [0.0, 0.9], "y": [0.0, 1.0]}, {"x": 1.0, "y": 0.0}),
]


@pytest.mark.parametrize(("margin", "box", "slopes"), FUNCTIONS)
def test_the_points_it_asks_for_show_the_property(margin: Any, box: Any, slopes: Any) -> None:
    asked = _asked(margin, box, slopes, 1e-14)
    assert all(box[n][0] <= point[n] <= box[n][1] for point, _ in asked for n in box)
    found = _check(asked, box=box, slopes=slopes, evaluation_error=1e-14)
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    assert found["values"]["largest_slope_use"] <= 1.0
    # and the helper of a test does the same
    values = cover(
        margin,
        statement="the margin is not negative",
        box=box,
        slopes=slopes,
        slope_basis="derived by hand",
        evaluation_error=1e-14,
    )
    assert (values["covered"], values["points"]) == (True, len(asked))


def test_the_box_is_halved_no_further_than_the_margins_need() -> None:
    # a margin of 0.1 reaches the corners of a piece of width 1/8, not of one of width 1/4
    unit, ends = {"x": [0.0, 1.0]}, 2
    assert len(_asked(lambda x: 0.1, unit, {"x": 1.0}, 0.0)) == ends + 1 + 2 + 4 + 8
    assert len(_asked(lambda x: 0.125, unit, {"x": 1.0}, 0.0)) == ends + 1 + 2 + 4
    assert len(_asked(lambda x: 0.125, unit, {"x": 1.0}, 0.001)) == ends + 1 + 2 + 4 + 8
    assert [p["x"] for p, _ in _asked(lambda x: 0.25, unit, {"x": 1.0}, 0.0)] == [
        *(0.5, 0.0, 1.0),
        *(0.25, 0.75),
    ]
    # the side along which the margin can change most is halved first
    steep = {"x": 1.0, "y": 8.0}
    asked = _asked(lambda x, y: 1.0, {"x": [0.0, 1.0], "y": [0.0, 1.0]}, steep, 0.0)
    assert {p["x"] for p, _ in asked[5:]} == {0.5}
    assert len(asked) == 2 * ends + 1 + 2 + 4 + 8


def _helper(margin: Any, **fields: Any) -> dict[str, Any]:
    return cover(
        margin,
        **{
            "statement": "the margin is not negative",
            "box": {"x": [0.0, 1.0]},
            "slopes": {"x": 1.0},
            "slope_basis": "derived by hand",
            "evaluation_error": 0.0,
            **fields,
        },
    )


def test_the_helper_stops_at_the_first_counterexample() -> None:
    asked = []

    def margin(x: float) -> float:
        asked.append(x)
        return 0.05 - abs(x - 0.75) if x > 0.6 else 1.0

    with pytest.raises(AssertionError, match=r"fails at 1 of 3 points, worst at x = 1 "):
        _helper(margin)
    assert asked == [0.5, 0.0, 1.0]
    with pytest.raises(AssertionError, match="not a finite number"):
        _helper(lambda x: math.nan)
    with pytest.raises(AssertionError, match="not a finite number"):
        _helper(lambda x: -math.inf)
    with pytest.raises(ValueError, match=r"points\[0\]\.margin must be finite"):
        _helper(lambda x: math.inf)  # no finite slope allows it, and it would reach everywhere


def test_the_helper_says_when_its_points_did_not_suffice() -> None:
    values = _helper(lambda x: 0.01, max_points=5)
    assert (values["covered"], values["points"]) == (False, 5)
    for wrong in (0, MAX_POINTS + 1):
        with pytest.raises(ValueError, match="max_points"):
            _helper(lambda x: 1.0, max_points=wrong)


# --- the records it may back --------------------------------------------------------------------


def test_only_a_certified_bound_rests_on_it() -> None:
    assert fits("cover", "certified_numeric_bound", "certified_bound") is None
    for kind, oracle in (
        ("independent_numerical_test", "hand_derivation"),
        ("code_test", "none"),
        ("certified_numeric_bound", "none"),
        ("convergence_study", "exact_solution"),
    ):
        assert "a cover study backs certified_numeric_bound" in str(fits("cover", kind, oracle))


@pytest.mark.parametrize(
    ("scope", "beyond"),
    [
        ({"x": {"interval": [0, 4]}}, None),
        ({"x": {"interval": [1, 2]}, "n": {"points": [8]}}, None),
        ({"x": {"points": [0, 4]}, "platform": {"set": ["linux"]}}, None),
        ({"x": {"quantity": {"interval": [0, 4], "unit": "km"}}}, None),
        ({}, None),
        ({"x": {"interval": [0, 4.001]}}, "x"),
        ({"x": {"quantity": {"interval": [-1, 4], "unit": "km"}}}, "x"),
        ({"x": {"points": [5]}}, "x"),
        ({"x": {"set": ["large"]}}, "x"),
        ({"x": {"any": True}}, "x"),
        ({"x": {"interval": [0, 4]}, "n": {"interval": [8, 16]}}, "n"),
        ({"m": {"quantity": {"interval": [1, 2], "unit": "kg"}}, "x": {"points": [9]}}, "m, x"),
    ],
)
def test_the_record_stays_in_the_box(scope: dict[str, Any], beyond: str | None) -> None:
    study = _study([(2, 2)])
    for given in (study, check_study(study)):  # as the test reports it, as the audit reads it
        said = scope_misfit(given, scope)
        if beyond is None:
            assert said is None
        else:
            assert str(said).endswith(f"the record states more than that for {beyond}")


def test_a_study_that_says_nothing_has_no_box_to_leave() -> None:
    broken = check_study(_study([(2, 2)], slopes={}))
    assert broken["verdict"] == "invalid"
    assert scope_misfit(broken, {"x": {"interval": [0, 9]}}) is None
