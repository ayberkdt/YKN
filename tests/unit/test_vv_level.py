"""V&V level of a claim row (ADR-0018): which records may raise it and which lower it."""

from __future__ import annotations

from typing import Any

from ykn.evidence.coverage import vv_level


def _record(kind: str, outcome: str = "pass", **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "kind": kind,
        "outcome": outcome,
        "counted": True,
        "applicability": "applicable",
        "disputed": [],
        "oracle_kind": "none",
        "study": None,
    }
    row.update(fields)
    return row


def _order(outcome: str = "pass", **fields: Any) -> dict[str, Any]:
    study = {"kind": "order", "verdict": "verified" if outcome == "pass" else "not_verified"}
    return _record(
        "convergence_study", outcome, oracle_kind="manufactured_solution", study=study, **fields
    )


def _level(*records: dict[str, Any]) -> tuple[int, str]:
    found = vv_level({"evidence": list(records)})
    return found["level"], found["name"]


def test_a_test_and_a_verified_order_study_reach_code_verified() -> None:
    assert _level(_record("code_test"), _order()) == (2, "code_verified")


def test_a_stale_record_raises_nothing_a_partial_one_does() -> None:
    # a record covering part of the claim's scope is not "applicable" (that means the whole
    # scope) and still shows the check was done; the coverage gaps show the rest
    assert _level(
        _record("code_test", applicability="out_of_scope"),
        _order(applicability="unknown"),
    ) == (2, "code_verified")
    assert _level(_record("code_test"), _order(applicability="stale")) == (1, "tested")


def test_a_disputed_or_uncounted_record_raises_nothing() -> None:
    assert _level(_record("code_test"), _order(disputed=["ev-2"])) == (1, "tested")
    assert _level(_record("code_test"), _order(counted=False)) == (1, "tested")


def test_a_failing_record_takes_its_rung_away() -> None:
    # found in review: a counted, applicable failure left the level where it was
    assert _level(_record("code_test"), _order(), _order("fail")) == (1, "tested")
    assert _level(_record("code_test"), _record("code_test", "fail"), _order()) == (0, "none")


def test_a_rung_above_a_gap_does_not_count() -> None:
    grid = _record(
        "convergence_study", study={"kind": "grid", "verdict": "verified"}, oracle_kind="none"
    )
    found = vv_level({"evidence": [_record("code_test"), grid]})
    assert found["rungs"]["solution_verified"] is True
    assert (found["level"], found["next"]) == (1, "code_verified")


def test_synthetic_oracles_never_validate() -> None:
    fake = _record("experimental_validation", oracle_kind="manufactured_universe")
    assert vv_level({"evidence": [fake]})["rungs"]["validated"] is False
    bare = _record("experimental_validation", oracle_kind="experimental")
    assert vv_level({"evidence": [bare]})["rungs"]["validated"] is False  # ADR-0019
    study = {"kind": "validation", "verdict": "verified"}
    real = _record("experimental_validation", oracle_kind="experimental", study=study)
    assert vv_level({"evidence": [real]})["rungs"]["validated"] is True


def test_a_failing_grid_study_lowers_solution_verified_whatever_its_oracle() -> None:
    # found in review: a failing grid study on an exact_solution oracle removed code_verified
    # and left solution_verified standing
    passing = _record(
        "convergence_study",
        oracle_kind="exact_solution",
        study={"kind": "grid", "verdict": "verified"},
    )
    failing = _record(
        "convergence_study",
        "fail",
        oracle_kind="exact_solution",
        study={"kind": "grid", "verdict": "not_verified"},
    )
    alone = vv_level({"evidence": [_record("code_test"), _order(), passing]})
    assert alone["rungs"]["solution_verified"] is True
    found = vv_level({"evidence": [_record("code_test"), _order(), passing, failing]})
    assert found["rungs"]["code_verified"] is True
    assert found["rungs"]["solution_verified"] is False
    assert found["level"] == 2
