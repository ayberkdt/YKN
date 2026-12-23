"""Requirement trees and derived claim support (ROADMAP P3.3, SSS-PRV-005).

The first block is ported unchanged from ``prototypes/test_prototypes.py``
(the prototype ``prototypes/claims.py`` is deleted).
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

import pytest

from ykn.evidence.support import (
    MAX_DEPTH,
    MAX_OBLIGATIONS,
    claim_status,
    leaf_kinds,
    obligations,
    satisfied,
    validate_requirement,
)

#: What a rejection message names (every malformed input is rejected with a reason).
MALFORMED = r"requirement|kind|all_of|any_of|nest"

# --- ported from the prototype ------------------------------------------------------

REQ = {
    "all_of": [
        {"kind": "independent_numerical_test"},
        {"any_of": [{"kind": "formal_proof"}, {"kind": "analytic_derivation"}]},
    ]
}


def _ev(kind: str, outcome: str, applicability_: str = "applicable") -> dict[str, str]:
    return {"kind": kind, "outcome": outcome, "applicability": applicability_}


def test_supported_requires_applicable_passes() -> None:
    good = [_ev("independent_numerical_test", "pass"), _ev("analytic_derivation", "pass")]
    assert claim_status(REQ, good) == ("supported", [])
    stale = [_ev("independent_numerical_test", "pass", "stale"), _ev("analytic_derivation", "pass")]
    status, reasons = claim_status(REQ, stale)
    assert status == "unsupported"
    assert reasons == ["independent_numerical_test: pass/stale"]
    assert claim_status(REQ, [])[0] == "unsupported"


def test_negative_evidence_stays_visible() -> None:
    mixed = [
        _ev("independent_numerical_test", "pass"),
        _ev("analytic_derivation", "pass"),
        _ev("convergence_study", "fail"),
    ]
    assert claim_status(REQ, mixed)[0] == "review_required"
    assert claim_status(REQ, [_ev("independent_numerical_test", "fail")])[0] == "contradicted"
    out_of_scope_fail = [*mixed[:2], _ev("convergence_study", "fail", "out_of_scope")]
    assert claim_status(REQ, out_of_scope_fail)[0] == "supported"


@pytest.mark.parametrize(
    "requirement", [{"all_of": []}, {"any_of": []}, {"all_of": [{"any_of": []}]}]
)
def test_empty_requirements_are_rejected(requirement: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=MALFORMED):
        claim_status(requirement, [])


@pytest.mark.parametrize(
    "requirement",
    [
        {"kind": "code_test", "all_of": [{"kind": "formal_proof"}]},
        {"all_of": [{"kind": "code_test"}], "any_of": [{"kind": "formal_proof"}]},
        {"kind": "code_test", "typo_all_of": []},
        {"kind": 3},
        {"kind": ""},
        {"all_of": [["kind", "code_test"]]},
        {},
    ],
)
def test_a_requirement_has_exactly_one_well_formed_form(requirement: dict[str, object]) -> None:
    passing = [{"kind": "code_test", "outcome": "pass", "applicability": "applicable"}]
    with pytest.raises(ValueError, match=MALFORMED):
        claim_status(requirement, passing)


# --- additions of P3 ----------------------------------------------------------------


def test_unmet_leaves_are_described_by_kind() -> None:
    ok, unmet = satisfied(REQ, [_ev("formal_proof", "inconclusive")])
    assert not ok
    assert unmet == [
        "independent_numerical_test: missing",
        "formal_proof: inconclusive/applicable",
        "analytic_derivation: missing",
    ]


@pytest.mark.parametrize("applicability", ["stale", "out_of_scope", "unknown"])
def test_only_applicable_passes_count(applicability: str) -> None:
    req = {"kind": "code_test"}
    assert claim_status(req, [_ev("code_test", "pass", applicability)])[0] == "unsupported"
    assert claim_status(req, [_ev("code_test", "fail", applicability)])[0] == "unsupported"


@pytest.mark.parametrize("outcome", ["not_run", "inconclusive"])
def test_not_run_and_inconclusive_are_neither_support_nor_refutation(outcome: str) -> None:
    assert claim_status({"kind": "code_test"}, [_ev("code_test", outcome)]) == (
        "unsupported",
        [f"code_test: {outcome}/applicable"],
    )


def test_a_disputed_pass_needs_review() -> None:
    item: dict[str, Any] = {**_ev("code_test", "pass"), "disputed": True}
    assert claim_status({"kind": "code_test"}, [item]) == (
        "review_required",
        ["code_test: disputed pass"],
    )
    # A disputed pass that does not matter for an unmet requirement changes nothing.
    assert claim_status(REQ, [item])[0] == "unsupported"


def test_a_frozen_requirement_is_read_like_the_document() -> None:
    """A claim record keeps its requirement in read-only mappings and tuples."""
    document = {"any_of": [{"kind": "code_test"}, {"all_of": [{"kind": "benchmark"}]}]}
    frozen = MappingProxyType(
        {
            "any_of": (
                MappingProxyType({"kind": "code_test"}),
                MappingProxyType({"all_of": (MappingProxyType({"kind": "benchmark"}),)}),
            )
        }
    )
    assert leaf_kinds(frozen) == leaf_kinds(document) == ["benchmark", "code_test"]
    assert claim_status(frozen, []) == claim_status(document, [])
    with pytest.raises(ValueError, match="nonempty list"):
        validate_requirement({"any_of": ()})


def test_known_kinds_and_depth_limit() -> None:
    validate_requirement({"kind": "made_up_kind"})
    with pytest.raises(ValueError, match=MALFORMED):
        validate_requirement({"kind": "made_up_kind"}, known_kinds=True)
    validate_requirement(REQ, known_kinds=True)
    deep: dict[str, Any] = {"kind": "code_test"}
    for _ in range(MAX_DEPTH):
        deep = {"all_of": [deep]}
    with pytest.raises(ValueError, match=MALFORMED):
        validate_requirement(deep)


def test_leaf_kinds() -> None:
    assert leaf_kinds(REQ) == ["analytic_derivation", "formal_proof", "independent_numerical_test"]


def test_a_record_that_may_have_failed_here_is_named_once() -> None:
    leaf = {"kind": "code_test"}
    failed, other = _ev("code_test", "fail", "unknown"), _ev("benchmark", "fail", "unknown")
    assert claim_status(leaf, [failed]) == ("unsupported", ["code_test: fail/unknown"])
    assert claim_status(leaf, [failed, other]) == (
        "unsupported",
        ["benchmark: fail that may lie in the target", "code_test: fail/unknown"],
    )


def test_alternatives_that_were_cut_are_said() -> None:
    """Each pair doubles the ways to meet the requirement: four give 16, which is the most kept."""
    kinds = [
        *("analytic_derivation", "benchmark", "certified_numeric_bound", "code_test"),
        *("convergence_study", "data_license_review", "equation_to_code_review"),
        *("experimental_validation", "formal_proof", "independent_numerical_test"),
    ]
    pairs = [
        {"any_of": [{"kind": a}, {"kind": b}]} for a, b in zip(kinds[::2], kinds[1::2], strict=True)
    ]
    four, five = {"all_of": pairs[:4]}, {"all_of": pairs}
    ways, cut = obligations(four, [])
    assert (len(ways), cut) == (MAX_OBLIGATIONS, False)
    ways, cut = obligations(five, [])
    assert (len(ways), cut) == (MAX_OBLIGATIONS, True)
    assert ways == sorted(ways, key=lambda s: (len(s), s))
    last = {"kind": "source_text_review"}
    assert obligations({"any_of": [five, last]}, [])[1] is True
    assert obligations({"any_of": [last, five]}, [])[1] is True
    assert obligations({"all_of": [five, last]}, [])[1] is True
    assert obligations({"all_of": [last, five]}, [])[1] is True
    assert obligations({"any_of": [four, last]}, [])[1] is True  # one more than are kept
    assert obligations(five, [_ev(kinds[0], "pass")]) == (obligations({"all_of": pairs[1:]}, []))
