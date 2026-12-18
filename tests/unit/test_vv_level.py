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


# --- the assurance profile (ADR-0020) ---------------------------------------------------------


def _studied(
    kind: str, study: str, oracle: str, outcome: str = "pass", **fields: Any
) -> dict[str, Any]:
    verdict = "verified" if outcome == "pass" else "not_verified"
    return _record(
        kind, outcome, oracle_kind=oracle, study={"kind": study, "verdict": verdict}, **fields
    )


def test_each_dimension_is_judged_on_its_own() -> None:
    from ykn.evidence.coverage import ASSURANCE_DIMENSIONS, assurance_profile

    records = [
        _studied("code_test", "metamorphic", "none"),
        _studied("code_test", "mca", "none", "fail"),
        _studied("experimental_validation", "crps", "experimental"),
        _studied("certified_numeric_bound", "enclosure", "certified_bound"),
    ]
    profile = assurance_profile({"evidence": records})
    assert list(profile) == list(ASSURANCE_DIMENSIONS)
    assert profile == {
        "code_verification": "met",
        "solution_verification": "open",
        "numerical_reliability": "failing",
        "formal_assurance": "claimed",  # rigor not reviewed: a claim
        "uncertainty_calibration": "open",  # a crps on measurements validates, not calibrates
        "physical_validation": "met",
        "applicability": "met",
        "current_validation": "met",
    }


def test_synthetic_scores_calibrate_and_never_validate() -> None:
    from ykn.evidence.coverage import assurance_profile

    universe = _studied("code_test", "crps", "manufactured_universe")
    profile = assurance_profile({"evidence": [universe]})
    assert profile["uncertainty_calibration"] == "met"
    assert profile["physical_validation"] == "open"
    assert vv_level({"evidence": [universe]})["uq_checked"] is True


def test_validation_that_went_stale_shows_in_current_validation() -> None:
    from ykn.evidence.coverage import assurance_profile

    old = _studied("experimental_validation", "validation", "experimental", applicability="stale")
    profile = assurance_profile({"evidence": [old]})
    assert profile["physical_validation"] == "open"
    assert profile["current_validation"] == "stale"


def test_new_measured_studies_reach_validated() -> None:
    base = [
        _record("code_test"),
        _order(),
        _studied("convergence_study", "gauss_richardson", "none"),
    ]
    for study in ("validation_set", "crps", "energy_score"):
        top = _studied("experimental_validation", study, "experimental")
        assert vv_level({"evidence": [*base, top]})["level"] == 4, study


def test_a_measured_crps_does_not_check_uncertainty() -> None:
    # found in review: uq_checked was set by a CRPS against measurements
    measured = _studied("experimental_validation", "crps", "experimental")
    assert vv_level({"evidence": [measured]})["uq_checked"] is False


def test_a_failing_measured_record_fails_physical_validation_as_on_the_ladder() -> None:
    from ykn.evidence.coverage import assurance_profile

    good = _studied("experimental_validation", "validation", "experimental")
    bad = _studied("experimental_validation", "nees", "experimental", "fail")
    claim = {"evidence": [good, bad]}
    assert vv_level(claim)["rungs"]["validated"] is False
    assert assurance_profile(claim)["physical_validation"] == "failing"


def test_only_a_stale_passing_validation_makes_current_validation_stale() -> None:
    from ykn.evidence.coverage import assurance_profile

    for broken in (
        {"outcome": "fail"},
        {"disputed": ["someone"]},
        {"counted": False},
    ):
        old = _studied(
            "experimental_validation", "validation", "experimental", applicability="stale"
        )
        old.update(broken)
        assert assurance_profile({"evidence": [old]})["current_validation"] != "stale", broken


def test_formal_assurance_is_met_only_through_an_independent_review() -> None:
    from ykn.evidence.coverage import assurance_profile

    tool = _studied("certified_numeric_bound", "enclosure", "certified_bound")
    assert assurance_profile({"evidence": [tool]})["formal_assurance"] == "claimed"
    tool["effective_trust"] = "independently_reviewed"
    assert assurance_profile({"evidence": [tool]})["formal_assurance"] == "met"
    proof = _record("formal_proof", effective_trust="ci_attested")
    assert assurance_profile({"evidence": [proof]})["formal_assurance"] == "claimed"
