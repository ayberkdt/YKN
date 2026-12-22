"""Exact union coverage of a target scope (ADR-0021, roadmap WP00).

Expected answers are derived by hand from the closed-interval semantics, and the random
cases are checked against an independent oracle: on a grid of eighths every piece of the
target holds a point of the grid of sixteenths, so the union covers the target exactly
when :func:`ykn.evidence.scope.contains` (a separate, single-record implementation) says
some record covers each of those points.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from ykn.evidence import regions
from ykn.evidence.regions import meets, parts, refutes, region_text, union_coverage
from ykn.evidence.scope import contains


def _iv(lo: float, hi: float) -> dict[str, Any]:
    return {"interval": [lo, hi]}


def test_a_narrow_record_does_not_cover_a_wide_claim() -> None:
    # adversarial fixture A01: evidence e in [0, 0.1], claim e in [0, 0.9]
    found = union_coverage({"e": _iv(0.0, 0.9)}, [{"e": _iv(0.0, 0.1)}])
    assert found["decision"] == "false"
    assert found["uncovered_regions"] == [{"e": {"interval": [0.1, 0.9], "closed": [False, True]}}]


def test_adjacent_closed_intervals_cover_their_union() -> None:
    found = union_coverage({"e": _iv(0.0, 0.9)}, [{"e": _iv(0.5, 0.9)}, {"e": _iv(0.0, 0.5)}])
    assert found["decision"] == "true"
    assert (found["uncovered"], found["unknown"]) == (0, 0)


def test_two_disjoint_regions_keep_the_hole_between_them() -> None:
    # adversarial fixture A02
    found = union_coverage({"e": _iv(0.0, 0.9)}, [{"e": _iv(0.0, 0.3)}, {"e": _iv(0.6, 0.9)}])
    assert found["decision"] == "false"
    assert found["uncovered_regions"] == [{"e": {"interval": [0.3, 0.6], "closed": [False, False]}}]


def test_tested_endpoints_never_cover_the_interval_between_them() -> None:
    found = union_coverage({"e": _iv(0.0, 0.9)}, [{"e": {"points": [0.0, 0.9]}}])
    assert found["decision"] == "false"
    point = union_coverage({"e": _iv(0.5, 0.5)}, [{"e": {"points": [0.5]}}])
    assert point["decision"] == "true"


def test_a_gap_of_one_point_is_found() -> None:
    # [0, 0.5) is not expressible, so two records that both miss 0.5 exactly
    found = union_coverage(
        {"e": _iv(0.0, 1.0)}, [{"e": _iv(0.0, 0.4)}, {"e": _iv(0.6, 1.0)}, {"e": {"points": [0.5]}}]
    )
    assert found["decision"] == "false"
    assert found["uncovered_regions"] == [
        {"e": {"interval": [0.4, 0.5], "closed": [False, False]}},
        {"e": {"interval": [0.5, 0.6], "closed": [False, False]}},
    ]


def test_units_are_never_converted_and_silence_is_not_coverage() -> None:
    metres = {"L": {"quantity": {"interval": [0, 1000], "unit": "m"}}}
    km = {"L": {"quantity": {"interval": [0, 10], "unit": "km"}}}
    assert union_coverage(metres, [km])["decision"] == "unknown"
    assert union_coverage({"e": _iv(0, 1)}, [{}])["decision"] == "unknown"
    same = {"L": {"quantity": {"interval": [0, 1000], "unit": "m"}}}
    assert union_coverage(metres, [same])["decision"] == "true"


def test_a_record_restricting_a_dimension_the_target_leaves_open_is_unknown() -> None:
    found = union_coverage({"e": _iv(0, 1)}, [{"e": _iv(0, 1), "dtype": {"set": ["float64"]}}])
    assert found["decision"] == "unknown"
    assert (
        union_coverage({"e": _iv(0, 1)}, [{"e": _iv(0, 1), "x": {"any": True}}])["decision"]
        == "true"
    )


def test_unknown_is_not_turned_into_coverage_by_a_partial_cover() -> None:
    found = union_coverage(
        {"e": _iv(0, 1), "n": {"set": [1, 2]}},
        [{"e": _iv(0, 1), "n": {"set": [1]}}, {"e": _iv(0, 1)}],
    )
    # e splits into {0}, (0, 1), {1}; n into 1 and 2: six cells, the n = 1 half covered,
    # the n = 2 half only by a record silent on n
    assert found["decision"] == "unknown"
    assert (found["covered"], found["unknown"], found["cells"]) == (3, 3, 6)


def test_order_and_repetition_do_not_change_the_answer() -> None:
    records = [{"e": _iv(0.0, 0.3)}, {"e": _iv(0.2, 0.7)}, {"e": {"points": [0.9]}}]
    target = {"e": _iv(0.0, 0.9)}
    first = union_coverage(target, records)
    for shuffled in itertools.permutations(records):
        assert union_coverage(target, list(shuffled)) == first
    assert union_coverage(target, records + records) == first


def test_two_dimensions_need_every_cell() -> None:
    square = {"x": _iv(0, 1), "y": _iv(0, 1)}
    halves = [{"x": _iv(0, 0.5), "y": _iv(0, 1)}, {"x": _iv(0.5, 1), "y": _iv(0, 1)}]
    assert union_coverage(square, halves)["decision"] == "true"
    # an L shape misses the open upper-right quadrant and parts of its edges
    ell = [{"x": _iv(0, 0.5), "y": _iv(0, 1)}, {"x": _iv(0, 1), "y": _iv(0, 0.5)}]
    found = union_coverage(square, ell)
    assert found["decision"] == "false"
    assert {"x": {"open_interval": [0.5, 1]}, "y": {"open_interval": [0.5, 1]}} in found[
        "uncovered_regions"
    ]


def test_version_ranges_join_at_their_bounds() -> None:
    target = {"v": {"version_range": ["1.0", "3.0"]}}
    joined = [{"v": {"version_range": ["2", None]}}, {"v": {"version_range": ["1", "2.0"]}}]
    assert union_coverage(target, joined)["decision"] == "true"
    gap = [{"v": {"version_range": ["1", "1.5"]}}, {"v": {"version_range": ["1.6", None]}}]
    found = union_coverage(target, gap)
    assert found["decision"] == "false"
    assert found["uncovered_regions"] == [{"v": {"versions_from": "1.5", "below": "1.6"}}]
    listed = [{"v": {"set": ["1.0", "2.0"]}}]
    assert union_coverage(target, listed)["decision"] == "false"
    numbers = [{"v": _iv(1, 3)}]
    assert union_coverage(target, numbers)["decision"] == "unknown"


def test_listed_values_and_any() -> None:
    target = {"backend": {"set": ["numpy", "jax"]}}
    assert (
        union_coverage(target, [{"backend": {"set": ["jax"]}}, {"backend": {"set": ["numpy"]}}])[
            "decision"
        ]
        == "true"
    )
    assert union_coverage({"d": {"any": True}}, [{"d": _iv(0, 1)}])["decision"] == "false"
    assert union_coverage({"d": {"any": True}}, [{"d": {"any": True}}])["decision"] == "true"
    assert union_coverage({}, [{}])["decision"] == "true"
    assert union_coverage({}, [])["decision"] == "false"
    assert union_coverage({"e": _iv(0, 1)}, [])["decision"] == "false"


def test_too_many_cells_is_unknown_not_a_guess(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(regions, "MAX_CELLS", 8)
    target = {"x": _iv(0, 1), "y": _iv(0, 1)}
    records = [{"x": _iv(0, 0.5), "y": _iv(0, 0.5)}, {"x": _iv(0, 1), "y": _iv(0, 1)}]
    found = union_coverage(target, records)
    assert found["decision"] == "unknown"
    assert found["limit"] is not None
    assert "cells" in found["limit"]


def test_malformed_scopes_raise() -> None:
    with pytest.raises(ValueError, match="ordered"):
        union_coverage({"e": {"interval": [1, 0]}}, [])
    with pytest.raises(ValueError, match="finite"):
        union_coverage({"e": _iv(0, 1)}, [{"e": {"interval": [0, float("nan")]}}])


def test_meets() -> None:
    target = {"e": _iv(0.0, 0.9)}
    assert meets(target, {"e": _iv(0.5, 2.0)}) == "true"
    assert meets(target, {"e": _iv(1.0, 2.0)}) == "false"
    assert meets(target, {"e": {"points": [0.95]}}) == "false"
    assert meets(target, {"e": {"points": [0.9]}}) == "true"
    assert meets(target, {}) == "unknown"  # where it ran is not stated
    assert meets(target, {"e": _iv(0, 1), "n": {"set": [3]}}) == "true"
    assert meets({"n": {"set": [1, 2]}}, {"n": {"set": [3]}}) == "false"
    km = {"e": {"quantity": {"interval": [0, 1], "unit": "km"}}}
    assert meets({"e": {"quantity": {"interval": [0, 1], "unit": "m"}}}, km) == "unknown"
    assert meets({"v": {"version_range": ["1", "2"]}}, {"v": {"version_range": ["2", None]}}) == (
        "false"
    )
    assert meets({"v": {"version_range": ["1", "2"]}}, {"v": {"set": ["1.5"]}}) == "true"


# --- an independent oracle on a grid --------------------------------------------------------


def _grid_interval(rng: random.Random) -> dict[str, Any]:
    a, b = sorted(rng.sample(range(9), 2))
    return _iv(a / 8, b / 8)


def _oracle(target: dict[str, Any], records: list[dict[str, Any]]) -> str:
    """Every sixteenth-grid point of the target covered by one record's ``contains``."""
    axes = []
    for name in sorted(target):
        lo, hi = target[name]["interval"]
        axes.append([(name, k / 16) for k in range(17) if lo <= k / 16 <= hi])
    for combo in itertools.product(*axes):
        request = {name: {"points": [value]} for name, value in combo}
        if not any(contains(r, request) == "true" for r in records):
            return "false"
    return "true"


@pytest.mark.parametrize("dimensions", [1, 2])
def test_random_unions_agree_with_a_pointwise_oracle(dimensions: int) -> None:
    rng = random.Random(20261221 + dimensions)
    names = ["x", "y"][:dimensions]
    disagreements, seen = [], set()
    for trial in range(300):
        target = {n: _grid_interval(rng) for n in names}
        records = []
        for _ in range(rng.randint(0, 4)):
            if rng.random() < 0.2:
                records.append({n: {"points": [rng.randint(0, 8) / 8]} for n in names})
            else:
                records.append({n: _grid_interval(rng) for n in names})
        found = union_coverage(target, records)["decision"]
        expected = _oracle(target, records)
        seen.add(expected)
        if found != expected:
            disagreements.append((trial, target, records, found, expected))
    assert disagreements == []
    assert seen == {"true", "false"}  # both answers were exercised


def test_a_target_of_no_dimension_is_not_covered_by_a_narrower_record() -> None:
    # second reading, 21 December: the cap was applied per piece and an empty target has none
    assert union_coverage({}, [{"b": {"set": ["x"]}}])["decision"] == "unknown"
    assert contains({"b": {"set": ["x"]}}, {}) == "unknown"  # the scope module agrees
    assert union_coverage({}, [{}])["decision"] == "true"
    assert union_coverage({}, [{"b": {"any": True}}])["decision"] == "true"
    assert union_coverage({}, [])["decision"] == "false"


# --- every kind of constraint against membership written out ----------------------------------


def _number(text: Any) -> float:
    """A version "k.5" or "k" as the number k.5 or k, so that both domains share one oracle."""
    return float(text)


def _has(constraint: dict[str, Any], value: float) -> bool:
    if "any" in constraint:
        return True
    if "version_range" in constraint:
        low, high = constraint["version_range"]
        return _number(low) <= value and (high is None or value < _number(high))
    if "quantity" in constraint:
        constraint = constraint["quantity"]
    if "interval" in constraint:
        return bool(constraint["interval"][0] <= value <= constraint["interval"][1])
    return value in [_number(v) for v in constraint.get("points", constraint.get("set"))]


#: Bounds and listed values are whole; every range also holds a half between two of them.
SAMPLE = [k / 2 for k in range(11)]


def _constraint(rng: random.Random, domain: str) -> dict[str, Any]:
    if rng.random() < 0.1:
        return {"any": True}
    if domain == "quantity":
        low = rng.randint(0, 4)
        return {"quantity": {"interval": [low, rng.randint(low, 5)], "unit": "m"}}
    listed: list[Any] = rng.sample(range(6), rng.randint(1, 3))
    if domain == "versions":
        if rng.random() < 0.4:
            return {rng.choice(["points", "set"]): [str(v) for v in listed]}
        low = rng.randint(0, 4)
        high = rng.choice([None, str(rng.randint(low + 1, 5))])
        return {"version_range": [str(low), high]}
    if rng.random() < 0.4:
        return {rng.choice(["points", "set"]): listed}
    low = rng.randint(0, 4)
    return _iv(low, rng.randint(low, 5))


@pytest.mark.parametrize("domain", ["numbers", "quantity", "versions"])
def test_meets_and_refutes_agree_with_membership(domain: str) -> None:
    rng = random.Random(f"22 December {domain}")
    seen: set[tuple[str, str]] = set()
    for _ in range(500):
        target, record = _constraint(rng, domain), _constraint(rng, domain)
        claimed = [v for v in SAMPLE if _has(target, v)]
        ran = [v for v in SAMPLE if _has(record, v)]
        shared = set(claimed) & set(ran)
        assert meets({"d": target}, {"d": record}) == ("true" if shared else "false")
        inside, whole = set(ran) <= set(claimed), set(claimed) <= set(ran)
        if "any" in record and "any" not in target:
            inside = False  # the sample is finite and the dimension is not
        if "any" in target and "any" not in record:
            whole = False
        expected = "false" if not shared else "true" if inside or whole else "unknown"
        assert refutes({"d": target}, {"d": record}) == expected, (target, record)
        seen.add((next(iter(target)), expected))
    assert {answer for _, answer in seen} == {"true", "false", "unknown"}


def _in_region(region: dict[str, Any], value: float) -> bool:
    if "point" in region or "value" in region:
        return value == _number(region.get("point", region.get("value")))
    if "versions_from" in region:
        below = region["below"]
        return _number(region["versions_from"]) <= value and (
            below is None or value < _number(below)
        )
    low, high = region["interval"]
    from_low, to_high = region["closed"]
    return (low < value or (from_low and value == low)) and (
        value < high or (to_high and value == high)
    )


@pytest.mark.parametrize("domain", ["numbers", "quantity", "versions"])
def test_what_a_union_leaves_uncovered_agrees_with_membership(domain: str) -> None:
    rng = random.Random(f"union {domain}")
    decisions = []
    for _ in range(500):
        target = _constraint(rng, domain)
        if "any" in target:
            continue
        records = [_constraint(rng, domain) for _ in range(rng.randint(0, 4))]
        found = union_coverage({"d": target}, [{"d": r} for r in records])
        claimed = [v for v in SAMPLE if _has(target, v)]
        # a range of versions is not cut at a listed one: a release tested alone stays in it
        ranges = [
            r
            for r in records
            if "version_range" not in target or "version_range" in r or r == {"any": True}
        ]
        holes = [v for v in claimed if not any(_has(r, v) for r in ranges)]
        assert found["decision"] == ("false" if holes else "true"), (target, records)
        assert found["covered"] + found["uncovered"] == found["cells"]
        assert found["unknown_regions"] == []
        if found["uncovered"] <= regions.MAX_REGIONS:
            named = [r["d"] for r in found["uncovered_regions"]]
            assert [v for v in SAMPLE if any(_in_region(r, v) for r in named)] == holes
        decisions.append(found["decision"])
    assert min(decisions.count("true"), decisions.count("false")) > 50


# --- the parts of a target (ADR-0032) ---------------------------------------------------------


@pytest.mark.parametrize("domain", ["numbers", "quantity", "versions"])
def test_every_case_lies_in_one_part_with_the_records_that_hold_it(domain: str) -> None:
    rng = random.Random(f"parts {domain}")
    sizes = set()
    for _ in range(500):
        target = _constraint(rng, domain)
        if "any" in target:
            continue
        records = [_constraint(rng, domain) for _ in range(rng.randint(0, 4))]
        found = parts({"d": target}, [{"d": r} for r in records])
        assert found["limit"] is None
        for value in (v for v in SAMPLE if _has(target, v)):
            here = [
                p for p in found["parts"] if any(_in_region(r["d"], value) for r in p["regions"])
            ]
            holding = [
                i
                for i, r in enumerate(records)
                # a range of versions is not cut at a listed one: a release tested alone
                if _has(r, value)
                and ("version_range" not in target or "version_range" in r or "any" in r)
            ]
            assert [p["by"] for p in here] == [holding], (target, records, value)
        sizes.add(len(found["parts"]))
        whole = union_coverage({"d": target}, [{"d": r} for r in records])
        assert all(p["by"] for p in found["parts"]) == (whole["decision"] == "true")
        assert sum(p["cells"] for p in found["parts"]) == whole["cells"]
    assert sizes >= {1, 2, 3, 4}


def test_two_dimensions_are_cut_cell_by_cell() -> None:
    rng = random.Random(32)
    for _ in range(200):
        target = {n: _grid_interval(rng) for n in "xy"}
        records = [{n: _grid_interval(rng) for n in "xy"} for _ in range(rng.randint(1, 4))]
        axes = [
            [
                k / 16
                for k in range(17)
                if target[n]["interval"][0] <= k / 16 <= target[n]["interval"][1]
            ]
            for n in "xy"
        ]
        # sixteenths hold every bound (an eighth) and a point between any two of them
        expected = {
            tuple(i for i, r in enumerate(records) if _has(r["x"], x) and _has(r["y"], y))
            for x, y in itertools.product(*axes)
        }
        assert {tuple(p["by"]) for p in parts(target, records)["parts"]} == expected


def test_a_scope_that_may_cover_a_case_is_not_listed() -> None:
    target = {"x": {"points": [1, 2]}}
    silent, narrower = {}, {"x": {"points": [1, 2]}, "y": {"points": [0]}}
    (only,) = parts(target, [silent, narrower, {"y": {"any": True}}])["parts"]
    assert (only["by"], only["cells"]) == ([], 2)
    open_y = {"x": {"points": [2]}, "y": {"any": True}}
    assert [p["by"] for p in parts(target, [open_y])["parts"]] == [[], [0]]
    assert [p["by"] for p in parts({}, [{}, {"y": _iv(0, 1)}])["parts"]] == [[0]]


def test_a_target_too_large_to_cut_gives_no_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    square, whole = {"x": _iv(0, 1), "y": _iv(0, 1)}, {"x": _iv(0, 1), "y": _iv(0, 1)}
    monkeypatch.setattr(regions, "MAX_CELLS", 8)
    found = parts(square, [whole])
    assert (found["parts"], "9 cells" in str(found["limit"])) == ([], True)
    monkeypatch.undo()
    monkeypatch.setattr(regions, "MAX_WORK", 17)
    assert parts(square, [whole])["limit"] is None  # nine visits
    assert parts(square, [whole, whole])["limit"] is not None  # eighteen


def test_regions_are_said_in_words() -> None:
    line = {"x": _iv(0, 9)}
    said = [
        [region_text(r) for r in p["regions"]]
        for p in parts(line, [{"x": _iv(0, 3)}, {"x": _iv(5, 9)}, {"x": {"points": [4]}}])["parts"]
    ]
    assert said == [["x in [0, 3]"], ["x in (3, 4)", "x in (4, 5)"], ["x = 4"], ["x in [5, 9]"]]
    versions = {"v": {"version_range": ["1.0", None]}}
    early = {"v": {"version_range": ["1.0", "2.0"]}}
    assert [region_text(p["regions"][0]) for p in parts(versions, [early])["parts"]] == [
        "v at version 1.0 or later and below 2.0",
        "v at version 2.0 or later",
    ]
    mixed = {"x": _iv(0, 1), "b": {"set": ["jax"]}, "z": {"any": True}}
    found = parts(mixed, [{**mixed, "x": {"points": [0]}}])["parts"]
    assert region_text(found[0]["regions"][0]) == "b = jax, x = 0, z at any value"
    assert region_text(found[1]["regions"][0]) == "b = jax, x in (0, 1), z at any value"
    assert region_text({}) == "every case"


def test_domains_that_cannot_be_compared_are_unknown() -> None:
    metres = {"quantity": {"interval": [0, 1], "unit": "m"}}
    versions, numbers = {"version_range": ["1", "2"]}, _iv(0, 3)
    for one, other in ((metres, numbers), (versions, numbers), (metres, versions)):
        assert meets({"d": one}, {"d": other}) == "unknown"
        assert meets({"d": other}, {"d": one}) == "unknown"
        assert union_coverage({"d": one}, [{"d": other}])["decision"] == "unknown"
        assert union_coverage({"d": other}, [{"d": one}])["decision"] == "unknown"
    assert meets({"d": versions}, {"d": {"set": ["1.5", "numpy"]}}) == "unknown"
    # a unit is compared for this record alone: the other one still covers
    both = union_coverage({"d": metres}, [{"d": numbers}, {"d": metres}])
    assert (both["decision"], both["unknown"]) == ("true", 0)
    # what is not known is listed as such, beside what is not covered
    part = union_coverage({"d": _iv(0, 2)}, [{"d": _iv(0, 1)}, {}])
    assert part["unknown_regions"] == [{"d": {"interval": [1, 2], "closed": [False, True]}}]
    assert part["uncovered_regions"] == []
    # words among the listed values are no numbers, and one dimension may be left unknown
    words = union_coverage({"d": _iv(0, 1)}, [{"d": {"set": ["low", 1]}}])
    assert (words["decision"], words["covered"]) == ("false", 1)
    assert meets({"a": _iv(0, 1), "b": _iv(0, 1)}, {"a": _iv(0, 1)}) == "unknown"
    alone = union_coverage({"d": _iv(1, 1)}, [])
    assert alone["uncovered_regions"] == [{"d": {"point": 1}}]


def test_a_limit_counts_every_cell_as_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    target = {"x": _iv(0, 1), "y": _iv(0, 1)}
    records = [{"x": _iv(0, 0.5), "y": _iv(0, 0.5)}, {"x": _iv(0, 1), "y": _iv(0, 1)}]
    whole = union_coverage(target, records)
    assert (whole["decision"], whole["cells"], whole["limit"]) == ("true", 25, None)
    # nine cells of the small square twice (sure, perhaps), then all twenty-five twice
    for name, enough in (("MAX_CELLS", 25), ("MAX_WORK", 2 * 9 + 2 * 25)):
        with monkeypatch.context() as patch:
            patch.setattr(regions, name, enough)
            assert union_coverage(target, records) == whole
            patch.setattr(regions, name, enough - 1)
            cut = union_coverage(target, records)
        assert (cut["decision"], cut["covered"], cut["uncovered"]) == ("unknown", 0, 0)
        assert (cut["unknown"], cut["limit"] is None) == (25, False)
