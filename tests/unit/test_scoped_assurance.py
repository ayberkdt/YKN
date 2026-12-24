"""The scoped assurance profile (ADR-0021, roadmap WP00) on hand-built audit claim rows.

Each test names the adversarial fixture of the roadmap it covers (A01-A03) or the WP00
acceptance criterion. The first profile (``assurance_profile``) is asserted alongside where
the two differ on purpose: it says *whether* a dimension has a verified record, the scoped
profile says *where*.
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest

from ykn.evidence.coverage import (
    ASSURANCE_DIMENSIONS,
    SCOPED_RULES,
    SCOPED_STATUSES,
    assertion,
    assurance_profile,
    claim_coverage,
    scoped_assurance,
)

TARGET = {"e": {"interval": [0.0, 0.9]}}
ORDER = {"kind": "order", "verdict": "verified"}


def _record(
    eid: str, scope: dict[str, Any], outcome: str = "pass", **fields: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "evidence_id": eid,
        "kind": "convergence_study",
        "outcome": outcome,
        "counted": True,
        "applicability": "applicable",
        "revision_known": True,
        "disputed": [],
        "oracle_kind": "manufactured_solution",
        "study": ORDER,
        "scope": scope,
        "effective_trust": "ci_attested",
    }
    row.update(fields)
    return row


def _claim(*records: dict[str, Any], target: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "claim_id": "pkg.m#c",
        "scope": TARGET if target is None else target,
        "support": "supported",
        "requirement": {"kind": "convergence_study"},
        "evidence": list(records),
    }


def _iv(lo: float, hi: float) -> dict[str, Any]:
    return {"e": {"interval": [lo, hi]}}


def _code(claim: dict[str, Any]) -> dict[str, Any]:
    decision: dict[str, Any] = scoped_assurance(claim)["dimensions"]["code_verification"]
    return decision


def test_a_narrow_study_is_partial_not_full() -> None:
    # A01: the first profile says met; over the target the study covers [0, 0.1] only
    claim = _claim(_record("ev1", _iv(0.0, 0.1), applicability="out_of_scope"))
    assert assurance_profile(claim)["code_verification"] == "met"
    decision = _code(claim)
    assert (decision["status"], decision["rule"], decision["v1"]) == ("partial", "SA004", "met")
    assert decision["uncovered_regions"] == [
        {"e": {"interval": [0.1, 0.9], "closed": [False, True]}}
    ]
    assert decision["next"].startswith("new evidence over the uncovered region")


def test_two_studies_that_together_cover_the_target_are_full() -> None:
    claim = _claim(_record("a", _iv(0.0, 0.5)), _record("b", _iv(0.5, 0.9)))
    decision = _code(claim)
    assert (decision["status"], decision["rule"]) == ("full", "SA003")
    assert decision["evidence"] == ["a", "b"]


def test_a_hole_between_two_studies_stays_open() -> None:
    # A02
    decision = _code(_claim(_record("a", _iv(0.0, 0.3)), _record("b", _iv(0.6, 0.9))))
    assert decision["status"] == "partial"
    assert decision["uncovered_regions"] == [
        {"e": {"interval": [0.3, 0.6], "closed": [False, False]}}
    ]


def test_a_current_failure_is_not_hidden_by_a_stale_pass() -> None:
    # A03
    old = _record("old", TARGET, applicability="stale")
    new = _record("new", TARGET, "fail", study={"kind": "order", "verdict": "not_verified"})
    decision = _code(_claim(old, new))
    assert (decision["status"], decision["rule"]) == ("failing", "SA001")
    assert decision["failing"] == [{"evidence_id": "new", "scope": TARGET}]


def test_a_failure_inside_part_of_the_target_blocks_full() -> None:
    passing = _record("p", TARGET)
    failing = _record(
        "f", _iv(0.8, 0.9), "fail", study={"kind": "order", "verdict": "not_verified"}
    )
    assert _code(_claim(passing, failing))["status"] == "failing"


def test_a_failure_under_another_operating_condition_is_reported_not_counted() -> None:
    passing = _record("p", TARGET)
    failing = _record(
        "f", _iv(1.0, 2.0), "fail", study={"kind": "order", "verdict": "not_verified"}
    )
    decision = _code(_claim(passing, failing))
    assert decision["status"] == "full"
    assert [n["rule"] for n in decision["notes"]] == ["SA101"]
    # a failure whose place is not stated may meet the target: fail closed
    unstated = _record("u", {}, "fail", study={"kind": "order", "verdict": "not_verified"})
    assert _code(_claim(passing, unstated))["status"] == "failing"


def test_unknown_units_and_unstated_dimensions_never_give_full() -> None:
    target = {"L": {"quantity": {"interval": [0, 1000], "unit": "m"}}}
    km = _record("k", {"L": {"quantity": {"interval": [0, 10], "unit": "km"}}})
    assert _code(_claim(km, target=target))["status"] == "unknown"
    silent = _record("s", {})
    assert _code(_claim(silent))["status"] == "unknown"


def test_a_disputed_record_is_disputed_and_a_conditional_study_counts_for_nothing() -> None:
    disputed = _record("d", TARGET, disputed=["ev-x"])
    assert _code(_claim(disputed))["status"] == "disputed"
    conditional = _record("c", TARGET, study={"kind": "order", "verdict": "conditional"})
    decision = _code(_claim(conditional))
    assert decision["status"] == "open"
    assert [n["rule"] for n in decision["notes"]] == ["SA102"]


def test_formal_assurance_needs_an_independent_review_for_full() -> None:
    proof = _record("p", TARGET, kind="formal_proof", study=None, oracle_kind="formal_proof")
    decision = scoped_assurance(_claim(proof))["dimensions"]["formal_assurance"]
    assert (decision["status"], decision["rigor"], decision["rule"]) == ("open", "claimed", "SA007")
    proof["effective_trust"] = "independently_reviewed"
    decision = scoped_assurance(_claim(proof))["dimensions"]["formal_assurance"]
    assert (decision["status"], decision["rigor"]) == ("full", "reviewed")


def test_synthetic_calibration_is_not_physical_validation() -> None:
    universe = _record(
        "u",
        TARGET,
        kind="experimental_validation",
        oracle_kind="manufactured_universe",
        study={"kind": "crps", "verdict": "verified"},
    )
    dims = scoped_assurance(_claim(universe))["dimensions"]
    assert dims["physical_validation"]["status"] == "open"
    assert dims["current_validation"]["status"] == "open"


def test_current_validation_needs_current_records_and_says_when_they_are_stale() -> None:
    measured = {"kind": "validation", "verdict": "verified"}
    old = _record(
        "v",
        TARGET,
        kind="experimental_validation",
        oracle_kind="experimental",
        study=measured,
        applicability="stale",
    )
    dims = scoped_assurance(_claim(old))["dimensions"]
    assert dims["current_validation"]["status"] == "open"
    assert dims["current_validation"]["freshness"] == "stale"
    assert dims["current_validation"]["v1"] == "stale"
    old["applicability"] = "applicable"
    dims = scoped_assurance(_claim(old))["dimensions"]
    assert (dims["current_validation"]["status"], dims["current_validation"]["rule"]) == (
        "full",
        "SA008",
    )


def test_order_and_repetition_do_not_change_the_profile_or_its_digest() -> None:
    records = [
        _record("a", _iv(0.0, 0.5)),
        _record("b", _iv(0.4, 0.9)),
        _record("c", _iv(2.0, 3.0), "fail", study={"kind": "order", "verdict": "not_verified"}),
    ]
    first = scoped_assurance(_claim(*records))
    for shuffled in itertools.permutations(records):
        assert scoped_assurance(_claim(*shuffled)) == first
    assert scoped_assurance(_claim(*records, *records))["digest"] == first["digest"]
    assert first["policy"] == "scoped-assurance/3"


def test_every_decision_uses_a_registered_rule_and_status() -> None:
    claim = _claim(_record("a", _iv(0.0, 0.1)), _record("s", {}, applicability="stale"))
    profile = scoped_assurance(claim)
    assert list(profile["dimensions"]) == list(ASSURANCE_DIMENSIONS)
    for decision in profile["dimensions"].values():
        assert decision["status"] in SCOPED_STATUSES
        assert decision["rule"] in SCOPED_RULES
        assert all(note["rule"] in SCOPED_RULES for note in decision["notes"])


# --- the answer gate -----------------------------------------------------------------------


def _row(*records: dict[str, Any]) -> dict[str, Any]:
    """A coverage row whose requirement (a code_test over the target) is met."""
    test = _record("t", TARGET, kind="code_test", study=None, oracle_kind="none")
    claim = _claim(test, *records)
    claim["requirement"] = {"kind": "code_test"}
    return claim_coverage(claim)


def test_a_required_dimension_that_is_not_full_closes_the_gate() -> None:
    row = _row(_record("a", _iv(0.0, 0.9)))
    assert assertion(row, {})["verdict"] == "established"
    assert assertion(row, {}, ["code_verification"])["verdict"] == "established"
    closed = assertion(row, {}, ["code_verification", "physical_validation"])
    assert closed["verdict"] == "not_established"
    assert any("physical_validation is open" in r for r in closed["reasons"])


def test_a_required_dimension_is_judged_at_the_asked_point() -> None:
    row = _row(_record("a", _iv(0.0, 0.1)))
    assert row["assurance_scoped"]["dimensions"]["code_verification"]["status"] == "partial"
    assert assertion(row, {}, ["code_verification"])["verdict"] == "not_established"
    assert assertion(row, {"e": 0.05}, ["code_verification"])["may_assert"] is True
    assert assertion(row, {"e": 0.5}, ["code_verification"])["may_assert"] is False


def test_the_sentence_says_how_likely_its_statistics_hold() -> None:
    def measured(eid: str, n: int, level: str | None, kind: str = "validation") -> dict[str, Any]:
        study = {"kind": kind, "verdict": "verified", "values": {"confidence": level}}
        scope = {"n": {"points": [n]}}
        return _record(eid, scope, kind="experimental_validation", study=study)

    claim = _claim(
        measured("a", 1, "0.95"),
        measured("b", 2, "0.99"),
        measured("b2", 2, None),  # states none: an audit older than ADR-0038
        measured("c", 2, "0.9", "nees"),  # a passed test says nothing of the kind
        measured("d", 1, "0.6") | {"outcome": "inconclusive"},
        measured("e", 1, "0.5") | {"applicability": "stale"},
        target={"n": {"points": [1, 2]}},
    )
    claim["requirement"] = {"kind": "experimental_validation"}
    row = claim_coverage(claim)
    assert row["levels"] == {"a": "0.95", "b": "0.99"}
    whole = assertion(row, {})
    assert (whole["verdict"], whole["confidence"]) == (
        "established",
        {"records": 2, "at_least": "0.94"},
    )
    assert whole["say"].endswith("all hold with probability at least 0.94.")
    here = assertion(row, {"n": 1})
    assert here["confidence"] == {"records": 1, "at_least": "0.95"}
    claim["support"] = "unsupported"
    restricted = assertion(claim_coverage(claim), {"n": 2})
    assert restricted["verdict"] == "established_here"
    assert restricted["say"].endswith("all hold with probability at least 0.99.")
    refused = assertion(claim_coverage(claim), {})
    assert (refused["may_assert"], refused["confidence"]) == (False, None)
    assert "probability" not in refused["say"]
    # nothing statistical behind it: no probability is made up
    assert assertion(_row(_record("a", TARGET)), {})["confidence"] is None


def test_an_unknown_required_dimension_is_refused() -> None:
    row = _row(_record("a", _iv(0.0, 0.9)))
    with pytest.raises(ValueError, match="unknown assurance dimension"):
        assertion(row, {}, ["code_verificaton"])


# --- second reading of 21 December: what the first version let through ----------------------


def test_a_record_of_unknown_revision_is_never_full_or_current() -> None:
    # the audit cannot compare a revision that is None on either side; such a record has
    # applicability "unknown" and was full and current in the first version
    blind = _record("u", TARGET, applicability="unknown", revision_known=False)
    profile = scoped_assurance(_claim(blind))["dimensions"]
    for name in ("code_verification", "applicability"):
        assert (profile[name]["status"], profile[name]["rule"]) == ("unknown", "SA005"), name
        assert profile[name]["freshness"] == "unknown"
        assert [n["rule"] for n in profile[name]["notes"]] == ["SA105"]
    assert profile["code_verification"]["v1"] == "met"  # v1 is unchanged
    gate = _row(blind)
    assert assertion(gate, {"e": 0.5}, ["code_verification"])["may_assert"] is False
    # a record without the field is treated the same: currency is never assumed
    silent = {k: v for k, v in blind.items() if k != "revision_known"}
    assert _code(_claim(silent))["status"] == "unknown"


def test_a_failure_of_unknown_revision_still_fails() -> None:
    passing = _record("a", TARGET)
    failing = _record("f", _iv(0.2, 0.3), outcome="fail", revision_known=False)
    assert _code(_claim(passing, failing))["status"] == "failing"
    argued = _record("d", TARGET, disputed=["x"], revision_known=False)
    assert _code(_claim(passing, argued))["status"] == "disputed"


# --- certificates the audit rechecks (ADR-0025) --------------------------------------------------

CERTIFICATE = {"kind": "certificate", "verdict": "verified"}
CASES = {"case": {"set": ["hilbert", "random"]}}


def _formal(claim: dict[str, Any]) -> dict[str, Any]:
    decision: dict[str, Any] = scoped_assurance(claim)["dimensions"]["formal_assurance"]
    return decision


def _certificate(eid: str, scope: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return _record(eid, scope, kind="certified_numeric_bound", study=CERTIFICATE, **fields)


def test_a_certificate_at_every_case_gives_checked_formal_assurance() -> None:
    first = _certificate("EV-1", {"case": {"set": ["hilbert"]}})
    second = _certificate("EV-2", {"case": {"set": ["random"]}})
    one = _formal(_claim(first, target=CASES))
    assert (one["status"], one["rigor"], one["rule"]) == ("partial", "checked", "SA004")
    both = _claim(first, second, target=CASES)
    found = _formal(both)
    assert (found["status"], found["rigor"], found["rule"]) == ("full", "checked", "SA003")
    assert assurance_profile(both)["formal_assurance"] == "met"
    # a tool's enclosure is still only claimed without a review
    enclosure = _record("EV-3", CASES, study={"kind": "enclosure", "verdict": "verified"})
    assert _formal(_claim(enclosure, target=CASES))["rigor"] == "claimed"


def test_a_certificate_of_one_instance_does_not_cover_a_claim_about_every_input() -> None:
    claim = _claim(_certificate("EV-1", {}), target={})
    found = _formal(claim)
    assert (found["status"], found["rigor"]) == ("partial", "checked")
    assert [n["rule"] for n in found["notes"]] == ["SA106"]
    assert "state the claim's target scope" in found["next"]
    assert assurance_profile(claim)["formal_assurance"] == "claimed"
    # a reviewed proof of the same claim is about every input
    proof = _record(
        "EV-2", {}, kind="formal_proof", study=None, effective_trust="independently_reviewed"
    )
    assert _formal(_claim(claim["evidence"][0], proof, target={}))["status"] == "full"
