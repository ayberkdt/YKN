"""Scope algebra (ROADMAP P3.2, provenance/04_evidence.md "Kapsam cebiri").

The first block is ported unchanged from ``prototypes/test_prototypes.py``
(the prototype ``prototypes/scope.py`` is deleted); the rest covers the
constraints added in P3: version ranges and quantities with units.
"""

from __future__ import annotations

import pytest

from ykn.evidence.scope import (
    InvalidUnit,
    applicability,
    constraint_kind,
    contains,
    parse_version,
    validate_scope,
)

INF, NAN = float("inf"), float("nan")

#: What a rejection message names (every malformed input is rejected with a reason).
MALFORMED = r"constraint|any|interval|list|strings|version|quantity|unit|dimension|scope"

# --- ported from the prototype ------------------------------------------------------


def test_tested_points_do_not_cover_an_interval() -> None:
    tested = {"dimension": {"points": [2, 3, 6]}}
    assert contains(tested, {"dimension": {"points": [3, 6]}}) == "true"
    assert contains(tested, {"dimension": {"interval": [2, 6]}}) == "false"
    assert (
        contains({"dimension": {"interval": [2, 6]}}, {"dimension": {"interval": [3, 5]}}) == "true"
    )
    assert (
        contains({"dimension": {"interval": [2, 6]}}, {"dimension": {"interval": [3, 7]}})
        == "false"
    )


def test_silence_is_unknown_and_any_false_dominates() -> None:
    evidence = {"backend": {"set": ["numpy"]}}
    assert (
        contains(evidence, {"backend": {"set": ["numpy"]}, "dtype": {"set": ["float64"]}})
        == "unknown"
    )
    assert contains(evidence, {}) == "unknown"
    assert (
        contains(evidence, {"backend": {"set": ["jax"]}, "dtype": {"set": ["float64"]}}) == "false"
    )
    assert contains({"backend": {"any": True}}, {"backend": {"set": ["jax"]}}) == "true"
    assert contains(evidence, {"backend": {"any": True}}) == "false"


def test_revision_mismatch_is_stale_even_when_scope_matches() -> None:
    scope = {"backend": {"set": ["numpy"]}}
    assert applicability(scope, scope, evidence_revision="r1", subject_revision="r2") == "stale"
    assert (
        applicability(scope, scope, evidence_revision="r1", subject_revision="r1") == "applicable"
    )


@pytest.mark.parametrize(
    "constraint",
    [
        {"any": False},
        {"any": 1},
        {"set": "abc"},
        {"points": 3},
        {"interval": [1]},
        {"interval": ["a", "b"]},
        {},
    ],
)
def test_malformed_constraints_are_rejected(constraint: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=MALFORMED):
        contains({"x": constraint}, {"x": {"set": [1]}})
    with pytest.raises(ValueError, match=MALFORMED):
        contains({"x": {"set": [1]}}, {"x": constraint})


@pytest.mark.parametrize(
    "constraint",
    [
        {"interval": [0, INF]},
        {"interval": [-INF, 0]},
        {"interval": [NAN, 1]},
        {"interval": [False, True]},
        {"points": [NAN]},
        {"points": [INF]},
        {"set": [True]},
        {"set": [[1]]},
        {"set": [None]},
        {"points": [1, {"a": 1}]},
    ],
)
def test_scope_values_are_finite_scalars(constraint: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=MALFORMED):
        contains({"x": constraint}, {"x": {"set": [1]}})
    with pytest.raises(ValueError, match=MALFORMED):
        contains({"x": {"set": [1]}}, {"x": constraint})


def test_scope_equality_is_numeric_for_numbers_and_never_crosses_types() -> None:
    assert contains({"x": {"set": [1]}}, {"x": {"set": [1.0]}}) == "true"
    assert contains({"x": {"set": [1]}}, {"x": {"set": ["1"]}}) == "false"
    assert contains({"x": {"set": ["1"]}}, {"x": {"points": [1]}}) == "false"
    assert contains({"x": {"interval": [0, 2]}}, {"x": {"set": ["1"]}}) == "unknown"


# --- additions of P3 ----------------------------------------------------------------


def test_an_unknown_revision_is_never_applicable() -> None:
    scope = {"backend": {"set": ["numpy"]}}
    assert applicability(scope, scope, evidence_revision=None, subject_revision="r") == "unknown"
    assert applicability(scope, scope, evidence_revision="r", subject_revision=None) == "unknown"
    with pytest.raises(ValueError, match=MALFORMED):  # malformed input is rejected even then
        applicability({"x": {}}, scope, evidence_revision=None, subject_revision=None)


def test_out_of_scope_needs_matching_revisions() -> None:
    ev, req = {"n": {"interval": [0, 10]}}, {"n": {"interval": [5, 20]}}
    assert applicability(ev, req, evidence_revision="r", subject_revision="r") == "out_of_scope"


def test_constraint_kind_names_every_kind() -> None:
    assert constraint_kind({"any": True}) == "any"
    assert constraint_kind({"version_range": ["1.2", None]}) == "version_range"
    assert constraint_kind({"quantity": {"interval": [0, 1], "unit": "m/s^2"}}) == "quantity"
    with pytest.raises(ValueError, match=MALFORMED):
        constraint_kind({"set": [1], "points": [1]})
    with pytest.raises(ValueError, match=MALFORMED):
        validate_scope({"": {"any": True}})
    with pytest.raises(ValueError, match=MALFORMED):
        validate_scope([("x", {"any": True})])


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1", (1,)), ("1.2.0", (1, 2)), ("1.10", (1, 10)), ("0.0", (0,)), ("2.0.1", (2, 0, 1))],
)
def test_versions_compare_numerically_without_trailing_zeros(
    text: str, expected: tuple[int, ...]
) -> None:
    assert parse_version(text) == expected


@pytest.mark.parametrize("text", ["1.2rc1", "v1.2", "1..2", "", "1.2.", 1, None, "1.2+local"])
def test_only_release_versions_are_versions(text: object) -> None:
    assert parse_version(text) is None


@pytest.mark.parametrize(
    "value",
    [
        ["2.0", "1.0"],
        ["1.0", "1.0.0"],
        ["1.0rc1", None],
        [None, "2.0"],
        ["1.0"],
        "1.0",
        ["1.0", "2.0", "3.0"],
    ],
)
def test_malformed_or_empty_version_ranges_are_rejected(value: object) -> None:
    with pytest.raises(ValueError, match=MALFORMED):
        constraint_kind({"version_range": value})


def test_version_range_containment() -> None:
    ev = {"numpy": {"version_range": ["1.24", "3"]}}
    assert contains(ev, {"numpy": {"version_range": ["1.26", "2.1"]}}) == "true"
    assert contains(ev, {"numpy": {"version_range": ["1.24.0", "3.0"]}}) == "true"
    assert contains(ev, {"numpy": {"version_range": ["1.20", "2"]}}) == "false"
    assert contains(ev, {"numpy": {"version_range": ["2", None]}}) == "false"
    assert contains({"numpy": {"version_range": ["1", None]}}, ev) == "true"
    assert contains(ev, {"numpy": {"set": ["2.0.1", "1.24"]}}) == "true"
    assert contains(ev, {"numpy": {"set": ["3.0"]}}) == "false"  # the upper end is excluded
    assert contains(ev, {"numpy": {"points": ["1.23.9"]}}) == "false"
    assert contains(ev, {"numpy": {"set": ["2.0", "2.0rc1"]}}) == "unknown"
    assert contains(ev, {"numpy": {"set": [2]}}) == "unknown"


def test_discrete_versions_never_cover_a_range_and_domains_do_not_mix() -> None:
    tested = {"numpy": {"set": ["1.26", "2.0", "2.1"]}}
    assert contains(tested, {"numpy": {"version_range": ["1.26", "2.2"]}}) == "false"
    assert contains({"n": {"interval": [1, 3]}}, {"n": {"version_range": ["1", "2"]}}) == "unknown"
    assert contains({"n": {"version_range": ["1", "2"]}}, {"n": {"interval": [1, 1]}}) == "unknown"
    assert contains({"n": {"any": True}}, {"n": {"version_range": ["1", None]}}) == "true"
    assert contains({"n": {"version_range": ["1", None]}}, {"n": {"any": True}}) == "false"


def test_quantity_containment_compares_units_as_written() -> None:
    ev = {"g": {"quantity": {"interval": [0, 20], "unit": "m/s^2"}}}
    assert contains(ev, {"g": {"quantity": {"interval": [9, 10], "unit": "m/s^2"}}}) == "true"
    assert contains(ev, {"g": {"quantity": {"interval": [9, 30], "unit": "m/s^2"}}}) == "false"
    assert contains(ev, {"g": {"quantity": {"interval": [0, 1], "unit": "km/s^2"}}}) == "unknown"
    assert contains(ev, {"g": {"interval": [9, 10]}}) == "unknown"
    assert contains({"g": {"interval": [0, 20]}}, ev) == "unknown"


@pytest.mark.parametrize("unit", ["metre per second", "m//s", "", "m^", "x" * 41, 3, "m/s^123"])
def test_an_invalid_unit_is_its_own_error(unit: object) -> None:
    with pytest.raises(InvalidUnit):
        constraint_kind({"quantity": {"interval": [0, 1], "unit": unit}})


@pytest.mark.parametrize("unit", ["m", "1", "kg.m^2", "m/s^2", "s^-1", "N*m", "mol/L"])
def test_valid_units(unit: str) -> None:
    assert constraint_kind({"quantity": {"interval": [0, 1], "unit": unit}}) == "quantity"


@pytest.mark.parametrize(
    "value",
    [{"interval": [1, 0], "unit": "m"}, {"interval": [0, 1]}, {"unit": "m"}, [0, 1]],
)
def test_malformed_quantities_are_rejected(value: object) -> None:
    with pytest.raises(ValueError, match=MALFORMED):
        constraint_kind({"quantity": value})
