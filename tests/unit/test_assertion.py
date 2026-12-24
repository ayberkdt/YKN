"""The answer gate: may a claim be stated as established (``coverage.assertion``)?"""

from __future__ import annotations

from typing import Any

import pytest

from ykn.evidence.coverage import ASSERTION_VERDICTS, assertion, read_at

TARGET = {"integrand": {"set": ["sin", "exp"]}, "n": {"points": [8, 64]}, "a": {"interval": [0, 1]}}


def _row(statuses: dict[tuple[str, int], str], support: str = "unsupported") -> dict[str, Any]:
    scenarios = []
    for (name, n), status in statuses.items():
        scenarios.append(
            {
                "scenario": {
                    "integrand": {"set": [name]},
                    "n": {"points": [n]},
                    "a": {"interval": [0, 1]},
                },
                "status": status,
                "requirement_met": status == "covered",
                "forms": ["tested_points"] if status == "covered" else [],
                "stale": ["code_test:EV-1"] if status == "uncovered" else [],
            }
        )
    return {"claim_id": "q.t#bound", "target": TARGET, "support": support, "scenarios": scenarios}


THREE = {("sin", 8): "covered", ("sin", 64): "covered", ("exp", 8): "covered"}
ROW = _row({**THREE, ("exp", 64): "uncovered"})


def test_a_covered_case_may_be_stated_only_as_a_restricted_statement() -> None:
    answer = assertion(ROW, {"integrand": "sin", "n": 8})
    assert answer["verdict"] == "established_here"
    assert answer["may_assert"] is True
    assert "not established for its whole target" in answer["say"]


@pytest.mark.parametrize("at", [{"n": "many"}, {"n": None}, {"a": "wide"}, {"a": [0]}])
def test_a_value_of_another_kind_is_nowhere_in_the_target(at: dict[str, Any]) -> None:
    answer = assertion(ROW, at)
    ((name, value),) = at.items()
    assert answer["verdict"] == "not_established"
    assert f"{name}={value!r} cannot be placed in the target's {name}" in answer["reasons"]


def test_an_uncovered_case_and_the_whole_target_may_not_be_stated() -> None:
    here = assertion(ROW, {"integrand": "exp", "n": 64})
    assert here["verdict"] == "not_established"
    assert here["may_assert"] is False
    assert any("stale" in r for r in here["reasons"])
    whole = assertion(ROW, {})
    assert whole["verdict"] == "not_established"
    assert whole["statuses"] == {"uncovered": 1, "covered": 3}


def test_a_case_outside_the_target_is_an_extrapolation_not_a_gap() -> None:
    assert assertion(ROW, {"n": 128})["verdict"] == "outside_target"
    assert assertion(ROW, {"integrand": "tan"})["verdict"] == "outside_target"
    # a point inside an interval dimension is inside the target
    assert assertion(ROW, {"integrand": "sin", "n": 8, "a": 0.5})["verdict"] == "established_here"
    assert assertion(ROW, {"a": 2})["verdict"] == "outside_target"


def test_a_value_stays_text_where_the_target_lists_text() -> None:
    # found in review: "1" was read as the number 1 and missed a set ["1"]
    target = {"grid": {"set": ["1", "2"]}, "n": {"points": [8]}, "kind": {"set": ["a"]}}
    typed = read_at(target, {"grid": "1", "n": "8", "kind": "a", "other": "x"})
    assert typed == {"grid": "1", "n": 8, "kind": "a", "other": "x"}
    # a quoted value names the same text (explain matched it, assertable did not), and a
    # mixed set is read as JSON by both
    quoted = read_at(target, {"grid": '"1"', "kind": '"a"'})
    assert quoted == {"grid": "1", "kind": "a"}
    assert read_at({"m": {"set": ["1", 1]}}, {"m": "1"}) == {"m": 1}
    assert read_at({"m": {"set": ["1", 1]}}, {"m": '"1"'}) == {"m": "1"}


def test_a_claim_without_scenarios_is_not_established_not_outside() -> None:
    # found in review: with nothing asked, an empty target was reported as an extrapolation
    empty = {"claim_id": "q.t#bound", "target": {}, "support": "unknown", "scenarios": []}
    answer = assertion(empty, {})
    assert (answer["verdict"], answer["may_assert"]) == ("not_established", False)
    assert "no target scenario" in " ".join(answer["reasons"])


def test_a_value_that_cannot_be_compared_is_refused_not_raised() -> None:
    # found in review: NaN, infinity or a boolean raised instead of refusing
    for at in ({"n": float("nan")}, {"a": float("inf")}, {"n": True}, {"n": [8]}):
        answer = assertion(ROW, at)
        assert (answer["verdict"], answer["may_assert"]) == ("not_established", False), at
    target_only = {"claim_id": "q.t#bound", "target": TARGET, "support": "unknown", "scenarios": []}
    assert assertion(target_only, {"n": 8})["verdict"] == "not_established"


def test_a_dimension_the_target_does_not_mention_is_not_established() -> None:
    answer = assertion(_row(THREE, support="supported"), {"tol": 1e-3})
    assert answer["verdict"] == "not_established"
    assert "does not mention tol" in "; ".join(answer["reasons"])


def test_a_failure_contradicts_and_full_support_establishes() -> None:
    failed = _row({**THREE, ("exp", 64): "failed"})
    assert assertion(failed, {})["verdict"] == "contradicted"
    assert assertion(failed, {"integrand": "sin"})["verdict"] == "established_here"
    full = _row({**THREE, ("exp", 64): "covered"}, support="supported")
    assert assertion(full, {})["verdict"] == "established"
    covered_but_unsupported = _row({**THREE, ("exp", 64): "covered"}, support="unsupported")
    assert assertion(covered_but_unsupported, {})["verdict"] == "not_established"


@pytest.mark.parametrize("at", [{}, {"n": 8}, {"n": 128}, {"integrand": "exp"}, {"x": 1}])
def test_every_verdict_is_listed_and_say_never_overstates(at: dict[str, Any]) -> None:
    answer = assertion(ROW, at)
    assert answer["verdict"] in ASSERTION_VERDICTS
    if not answer["may_assert"]:
        assert not answer["say"].startswith("q.t#bound is supported")
