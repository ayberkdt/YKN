"""Numbers that are no integers in a scope (ADR-0042).

A record holds no binary floating point number (ADR-0004). What an author writes as ``0.1`` is
kept as the decimal string ``"0.1"`` and compared as the number one tenth. The random cases are
checked against :class:`fractions.Fraction` arithmetic written here, not against the code.
"""

from __future__ import annotations

import json
import random
import re
from fractions import Fraction
from typing import Any

import pytest

from ykn._core.canonical import canonical_bytes
from ykn._core.scope import too_large
from ykn.commands.verification import _matches
from ykn.evidence.composition import scope_text
from ykn.evidence.coverage import read_at
from ykn.evidence.doubts import read_doubts
from ykn.evidence.order import scope_misfit
from ykn.evidence.regions import meets, refutes, union_coverage
from ykn.evidence.scope import (
    DECIMAL_PATTERN,
    contains,
    number,
    plain,
    range_of,
    scenario_text,
    validate_scope,
    value_key,
    written,
)
from ykn.reporting.wording import places, where


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        (0.1, "0.1"),
        (-0.1, "-0.1"),
        (0.0, 0),
        (-0.0, 0),
        (1.0, 1),
        (7000.0, 7000),
        (1e15, 10**15),
        (1e16, "1e16"),
        (1e22, "1e22"),
        (1.5e300, "1.5e300"),
        (0.0001, "0.0001"),
        (0.00001, "1e-5"),
        (1.5e-7, "1.5e-7"),
        (5e-324, "5e-324"),
        (123456.789, "123456.789"),
        (3.141592653589793, "3.141592653589793"),
        (12, 12),
        (10**30, 10**30),  # an integer stays one
        ("0.10", "0.1"),
        ("1.0", 1),
        ("-2.50e3", -2500),
        ("0.0", 0),
        ("1e2", 100),
        ("numpy", "numpy"),
        ("1", "1"),  # digits alone are text
        ("1.2.3", "1.2.3"),
        ("1E5", "1E5"),
        ("+0.5", "+0.5"),
        (True, True),
        (None, None),
    ],
)
def test_how_a_number_is_kept(value: object, kept: object) -> None:
    found = written(value)
    assert (found, type(found)) == (kept, type(kept))
    assert written(found) == found


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_what_is_no_number_is_left_for_the_check_to_refuse(value: float) -> None:
    assert number(value) is None
    assert written(value) is value
    with pytest.raises(ValueError, match="finite numbers only"):
        validate_scope(plain({"x": {"points": [value]}}))


def test_random_floats_are_kept_exactly() -> None:
    rng = random.Random(42)
    for _ in range(4000):
        value = rng.choice([-1, 1]) * rng.random() * 10.0 ** rng.randint(-30, 30)
        kept = written(value)
        if isinstance(kept, str):
            assert re.fullmatch(DECIMAL_PATTERN, kept), kept
        assert float(kept) == value  # the same float comes back ...
        assert Fraction(kept) == Fraction(repr(value))  # ... and the number is the written one
        assert canonical_bytes({"x": {"points": [kept]}})  # a record can hold it


def test_a_number_is_a_number_in_points_and_text_in_a_set() -> None:
    assert contains({"x": {"points": ["0.5"]}}, {"x": {"points": [0.5]}}) == "true"
    # another spelling of the same number, from a hand or from another tool
    other = {"x": {"points": ["0.50", "10e-1"]}}
    assert contains(other, {"x": {"points": ["0.5", 1]}}) == "true"
    assert contains({"x": {"points": [0.5, 1]}}, other) == "true"
    assert contains(other, {"x": {"interval": ["0.5", "0.5"]}}) == "true"
    assert contains(other, {"x": {"points": ["0.51"]}}) == "false"
    assert union_coverage(other, [{"x": {"points": ["5e-1", "1.0"]}}])["decision"] == "true"
    assert meets(other, {"x": {"points": ["5.0e-1"]}}) == "true"
    # versions: 1.10 is not 1.1
    versions = {"numpy": {"set": ["1.10"]}}
    assert plain(versions) == versions
    assert contains(versions, {"numpy": {"set": ["1.1"]}}) == "false"
    assert contains({"numpy": {"interval": [1, 2]}}, versions) == "unknown"
    assert meets({"numpy": {"interval": [1, 2]}}, versions) == "unknown"
    assert meets({"numpy": {"interval": [3, 4]}}, versions) == "false"
    # numbers with a float among them are cases, and stay numbers
    assert plain({"x": {"set": [1, 0.5]}}) == {"x": {"points": [1, "0.5"]}}
    assert plain({"x": {"set": ["a", 0.5]}}) == {"x": {"set": ["a", "0.5"]}}
    # one half however it is written, and text as text
    assert {value_key(v, "points") for v in ("0.5", "0.50", 0.5, "5e-1")} == {Fraction(1, 2)}
    assert value_key("0.5", "set") == "0.5"
    assert value_key(1, "set") == value_key(1.0, "set") == value_key("1.0", "points") == 1
    assert value_key("1", "points") == "1"  # digits alone: the text, never the number 1
    assert value_key(10**22, "points") == value_key(1e22, "points") == value_key("1e22", "points")
    assert value_key(True, "points") is None


def test_text_shows_no_number_and_hides_no_failure() -> None:
    """The careful answer has two directions: a pass has to show it, a failure must be seen."""
    text, value = {"x": {"set": ["0.5"]}}, {"x": {"points": [0.5]}}
    for one, other in ((text, value), (value, text)):
        assert contains(one, other) == "false"
        assert (meets(one, other), refutes(one, other)) == ("unknown", "unknown")
    assert meets(text, {"x": {"points": [0.6]}}) == "false"
    for ends, answer in (([0, 1], "unknown"), ([0.5, 1], "unknown"), ([0, 0.5], "unknown")):
        assert meets({"x": {"interval": ends}}, text) == answer
    assert meets({"x": {"interval": [0.6, 1]}}, text) == "false"


def test_plain_reaches_every_form_and_leaves_what_is_malformed() -> None:
    scope = {
        "a": {"interval": [0.0, 0.5]},
        "b": {"quantity": {"interval": [1e-3, 2.0], "unit": "m"}},
        "c": {"any": True},
        "d": {"version_range": ["1.2", None]},
        "e": {"interval": (0.25, 1)},
    }
    assert plain(scope) == {
        "a": {"interval": [0, "0.5"]},
        "b": {"quantity": {"interval": ["0.001", 2], "unit": "m"}},
        "c": {"any": True},
        "d": {"version_range": ["1.2", None]},
        "e": {"interval": ["0.25", 1]},
    }
    validate_scope(plain(scope))
    for odd in ({"x": 0.5}, {"x": {"interval": 0.5}}, {"x": {"points": [0.5], "set": [0.5]}}):
        assert plain(odd) == odd
        with pytest.raises(ValueError, match=r"constraint|interval|kind"):
            validate_scope(plain(odd))


def _range(rng: random.Random) -> list[Any]:
    """Two ends in tenths or hundredths: sums of such floats are not what they are written as."""
    low = rng.randint(-30, 30)
    ends = [Fraction(low, 10), Fraction(low + rng.randint(0, 30), 10)]
    return [rng.choice([float(end), written(float(end))]) for end in ends]


def test_a_float_is_the_number_that_it_is_written_as() -> None:
    assert number(0.1) == Fraction(1, 10)
    assert contains({"x": {"interval": [0, "0.1"]}}, {"x": {"points": [0.1]}}) == "true"
    assert contains({"x": {"interval": [0, 0.1]}}, {"x": {"interval": ["0.1", "0.1"]}}) == "true"
    assert (number(3.0), type(number(3.0))) == (3, int)


class _Single(float):
    """A float of another library: numpy writes ``np.float64(0.1)`` for its own."""

    def __repr__(self) -> str:
        return f"lib.float64({float(self)!r})"


def test_numbers_of_a_library_are_numbers_in_a_scope() -> None:
    assert written(_Single(0.1)) == "0.1"
    assert number(_Single(0.25)) == Fraction(1, 4)
    np = pytest.importorskip("numpy")
    scope = {"x": {"points": [*np.array([0.1, 2.0]), np.int64(3), np.float32(0.5)]}}
    assert plain(scope) == {"x": {"points": ["0.1", 2, 3, "0.5"]}}
    assert plain({"n": {"set": list(np.arange(2))}}) == {"n": {"set": [0, 1]}}


def _exact(value: Any) -> Fraction:
    return Fraction(repr(value)) if isinstance(value, float) else Fraction(value)


def test_ranges_and_points_agree_with_exact_arithmetic() -> None:
    rng = random.Random(7)
    seen = set()
    for _ in range(3000):
        outer, inner = _range(rng), _range(rng)
        (a, b), (c, d) = map(_exact, outer), map(_exact, inner)
        held = a <= c and d <= b
        touching = a <= d and c <= b
        inside = {"x": {"interval": plain({"x": {"interval": inner}})["x"]["interval"]}}
        outside = {"x": {"interval": plain({"x": {"interval": outer}})["x"]["interval"]}}
        assert contains(outside, inside) == ("true" if held else "false")
        assert meets(outside, inside) == ("true" if touching else "false")
        value = {"x": {"points": plain({"x": {"points": [inner[0]]}})["x"]["points"]}}
        assert contains(outside, value) == ("true" if a <= c <= b else "false")
        assert refutes(outside, value) == ("true" if a <= c <= b else "false")
        seen.add((held, touching))
    assert seen == {(True, True), (False, True), (False, False)}


def test_ranges_that_meet_at_a_decimal_leave_nothing_between_them() -> None:
    parts = [{"e": {"interval": [0, "0.1"]}}, {"e": {"interval": ["0.1", "0.3"]}}]
    found = union_coverage({"e": {"interval": [0, "0.3"]}}, parts)
    assert (found["decision"], found["uncovered"], found["unknown"]) == ("true", 0, 0)
    found = union_coverage({"e": {"interval": [0, "0.31"]}}, parts)
    assert found["uncovered_regions"] == [
        {"e": {"interval": ["0.3", "0.31"], "closed": [False, True]}}
    ]


def test_a_study_box_in_floats_holds_a_record_in_decimals() -> None:
    study = {"kind": "cover", "box": {"x": [0.1, 0.3]}}
    assert scope_misfit(study, {"x": {"interval": ["0.1", "0.3"]}}) is None
    assert scope_misfit(study, {"x": {"interval": ["0.1", "0.2"]}}) is None
    assert "more than that" in str(scope_misfit(study, {"x": {"interval": ["0.1", "0.31"]}}))


def test_a_point_that_is_asked_for_is_read_the_way_records_write_it() -> None:
    target = {"x": {"points": ["0.5"]}, "v": {"set": ["1.10"]}, "n": {"set": [1, 2]}}
    assert read_at(target, {"x": "0.5", "v": "1.10", "n": "1"}) == {"x": "0.5", "v": "1.10", "n": 1}
    assert read_at(target, {"x": "0.50"}) == {"x": "0.5"}
    assert read_at(target, {"x": "5e-1"}) == {"x": "0.5"}
    assert read_at(target, {"x": '"0.50"'}) == {"x": "0.5"}
    assert read_at(target, {"v": '"1.10"'}) == {"v": "1.10"}
    assert read_at({"x": {"interval": [0, 1]}}, {"x": "1.0"}) == {"x": 1}


def test_a_scenario_is_the_one_asked_for_when_it_fixes_every_value() -> None:
    scenario = {
        "x": {"points": ["0.5"]},
        "solver": {"set": ["lu"]},
        "e": {"interval": [0, 1]},
        "two": {"points": [1, 2]},
    }
    assert _matches(scenario, {})
    assert _matches(scenario, {"x": "0.5", "solver": "lu"})
    for at in ({"x": 1}, {"solver": "qr"}, {"other": 1}, {"e": 0}, {"two": 1}):
        assert not _matches(scenario, {"solver": "lu", **at}), at


def test_a_doubt_about_a_range_with_decimals() -> None:
    doubt = {
        "id": "D-1",
        "about": "orbit.period#kepler",
        "doubt": "near a parabola the series loses digits",
        "status": "open",
        "raised_by": "a reader",
        "scope": {"e": {"interval": [0.9, 1.0]}},
    }
    (read,) = read_doubts({"schema": "ykn-doubts/1", "doubts": [doubt]})
    assert read["scope"] == {"e": {"interval": ["0.9", 1]}}
    assert doubt["scope"] == {"e": {"interval": [0.9, 1.0]}}  # the document is left as it is


def test_decimals_in_words() -> None:
    scope = {"e": {"interval": ["0.1", "0.9"]}, "tol": {"points": ["1.5e-7", 12345]}}
    assert where(scope) == "e from 0.1 to 0.9, tol = 1.5e-7 or 12\N{NARROW NO-BREAK SPACE}345"
    assert where({"numpy": {"set": ["12345.10"]}}) == "numpy = 12345.10"  # a version, not a number
    assert scope_text(scope["e"]) == "[0.1, 0.9]"
    assert scenario_text({"e": {"points": ["0.5"]}}) == "e=0.5"
    assert scenario_text(scope) == 'e interval ["0.1", "0.9"], tol points ["1.5e-7", 12345]'
    # the order of the ranges, not of their texts
    joined = [{"x": {"interval": ["10.5", 20]}}, {"x": {"interval": ["9.5", "10.5"]}}]
    assert places(joined) == "x from 9.5 to 10.5 and from 10.5 to 20"
    assert range_of({"interval": ["0.5", "0.5"]}) is None


def test_the_limits_of_a_scope() -> None:
    assert too_large({"x": {"points": [1]}}) is None
    many = {f"d{i}": {"any": True} for i in range(33)}
    assert too_large(many) == "a scope has at most 32 dimensions"
    assert too_large({"x" * 81: {"any": True}}) == "a dimension name has at most 80 characters"
    assert too_large({"x": {"set": list(range(257))}}) == "'set' lists at most 256 values: x"
    assert (
        too_large({"x": {"points": list(range(4097))}}) == "'points' lists at most 4096 values: x"
    )
    assert json.dumps(plain(many)) == json.dumps(many)
