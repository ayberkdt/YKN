"""A recorded failure inside a claim's target scope refutes the claim (ADR-0022).

Before ADR-0022 a failing record was judged by the rule for passing ones: it counted only
when its scope *contained* the whole target. A counterexample at one point of an interval
never does, so the claim stayed ``supported`` and its scenario ``covered``, under
``release`` too. The oracle for :func:`refutes` is a brute-force one: enumerate the cases a
record ran and the cases of the target, and ask where the failing case can be.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from ykn.evidence.coverage import assertion, claim_coverage, explain, gaps, graph, plan
from ykn.evidence.regions import meets, refutes
from ykn.evidence.scope import contains
from ykn.evidence.support import claim_status

TARGET = {"e": {"interval": [0, 9]}}


def _row(eid: str, kind: str, outcome: str, scope: dict[str, Any], **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "evidence_id": eid,
        "kind": kind,
        "outcome": outcome,
        "applicability": "applicable",
        "revision_known": True,
        "counted": True,
        "excluded": None,
        "disputed": [],
        "scope": scope,
        "oracle_kind": "none",
        "study": None,
        "effective_trust": "ci_attested",
    }
    row.update(fields)
    return row


def _claim(*records: dict[str, Any], target: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "claim_id": "pkg.m#c",
        "method_id": "pkg.m",
        "scope": TARGET if target is None else target,
        "support": "review_required",
        "requirement": {"kind": "certified_numeric_bound"},
        "evidence": list(records),
    }


BOUND = _row("EV-bound", "certified_numeric_bound", "pass", TARGET)


# --- where a failure lies -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("scope", "answer"),
    [
        ({"e": {"points": [5]}}, "true"),  # one point inside the interval
        ({"e": {"points": [0]}}, "true"),  # the closed end belongs to it
        ({"e": {"points": [10]}}, "false"),  # outside
        ({"e": {"points": [2, 3]}}, "true"),  # wherever it failed, it failed inside
        ({"e": {"points": [5, 50]}}, "unknown"),  # it may have failed at 50 only
        ({"e": {"interval": [3, 4]}}, "true"),
        ({"e": {"interval": [8, 12]}}, "unknown"),
        ({"e": {"interval": [0, 9]}}, "true"),
        ({"e": {"interval": [-1, 10]}}, "true"),  # contains the target: the rule before ADR-0022
        ({}, "unknown"),  # where it ran is not stated
        ({"e": {"points": [5]}, "n": {"points": [3]}}, "true"),  # the claim leaves n open
        ({"n": {"points": [3]}}, "unknown"),
        ({"e": {"quantity": {"interval": [1, 2], "unit": "m"}}}, "unknown"),  # another domain
    ],
)
def test_where_a_failure_of_a_record_lies(scope: dict[str, Any], answer: str) -> None:
    assert refutes(TARGET, scope) == answer


def test_a_claim_without_a_scope_is_refuted_by_any_located_failure() -> None:
    # a contract's required claim states no scope: it asserts the proposition everywhere
    assert refutes({}, {"n": {"points": [5]}}) == "true"
    assert refutes({}, {}) == "true"


def test_malformed_scopes_raise() -> None:
    with pytest.raises(ValueError, match="interval"):
        refutes(TARGET, {"e": {"interval": [2, 1]}})


def _cases(scope: dict[str, Any], names: list[str], domain: range) -> list[tuple[int, ...]]:
    values = []
    for name in names:
        constraint = scope.get(name)
        if constraint is None or "any" in constraint:
            values.append(list(domain))
        elif "interval" in constraint:
            lo, hi = constraint["interval"]
            values.append([v for v in domain if lo <= v <= hi])
        else:
            values.append([v for v in domain if v in constraint[next(iter(constraint))]])
    return list(itertools.product(*values))


def test_refutes_agrees_with_an_enumeration_of_the_failing_case() -> None:
    """Independent oracle: list the cases the record ran; the failing one is any of them."""
    rng = random.Random(20261222)
    domain = range(0, 5)
    names = ["a", "b"]

    def scope() -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in names:
            kind = rng.choice(["points", "set", "interval", "any"])
            if kind == "any":
                out[name] = {"any": True}
            elif kind == "interval":
                lo = rng.choice(domain)
                out[name] = {"interval": [lo, rng.choice(range(lo, 5))]}
            else:
                out[name] = {kind: rng.sample(domain, rng.randint(1, 3))}
        return out

    seen = {"true": 0, "false": 0, "unknown": 0}
    for _ in range(600):
        target, record = scope(), scope()
        inside = set(_cases(target, names, domain))
        ran = _cases(record, names, domain)
        hits = [c in inside for c in ran]
        answer = refutes(target, record)
        seen[answer] += 1
        if not any(hits):
            # intervals have cases between the integers: only listed values decide "false"
            assert answer == "false" or any("interval" in c for c in record.values()), (
                target,
                record,
            )
        elif all(hits) and contains(record, target) != "true":
            # every case the record ran lies in the target; an interval of the record between
            # listed target values, or "any" against a bounded target, runs cases outside
            wide = any(
                ("any" in record[n] and "any" not in target[n])
                or (
                    "interval" in record[n]
                    and next(iter(target[n])) in ("points", "set")
                    and record[n]["interval"][0] != record[n]["interval"][1]
                )
                for n in names
            )
            assert answer == ("unknown" if wide else "true"), (target, record)
        elif contains(record, target) == "true":
            assert answer == "true"
        else:
            assert answer == "unknown", (target, record)
        assert (answer == "false") == (meets(target, record) == "false")
    assert min(seen.values()) > 50  # every answer is exercised


# --- support ------------------------------------------------------------------------------

REQ = {"kind": "a"}
PASS = {"kind": "a", "outcome": "pass", "applicability": "applicable"}


def test_a_failure_that_may_lie_in_the_target_needs_a_review() -> None:
    maybe = {"kind": "b", "outcome": "fail", "applicability": "unknown"}
    status, reasons = claim_status(REQ, [PASS, maybe])
    assert status == "review_required"
    assert reasons == ["b: fail that may lie in the target"]
    # without support the claim stays unsupported: nothing shows that it is refuted
    status, reasons = claim_status(REQ, [maybe])
    assert status == "unsupported"
    assert reasons == ["b: fail that may lie in the target", "a: missing"]


@pytest.mark.parametrize("state", ["out_of_scope", "stale"])
def test_a_failure_elsewhere_or_of_older_code_does_not_touch_support(state: str) -> None:
    fail = {"kind": "b", "outcome": "fail", "applicability": state}
    assert claim_status(REQ, [PASS, fail]) == ("supported", [])


def test_a_definite_failure_still_dominates_a_possible_one() -> None:
    fail = {"kind": "c", "outcome": "fail", "applicability": "applicable"}
    maybe = {"kind": "b", "outcome": "fail", "applicability": "unknown"}
    assert claim_status(REQ, [PASS, maybe, fail]) == ("review_required", ["c: applicable fail"])
    assert claim_status(REQ, [maybe, fail])[0] == "contradicted"


# --- coverage and the answer gate ------------------------------------------------------------


def test_a_counterexample_fails_the_interval_scenario_that_holds_it() -> None:
    bad = _row("EV-bad", "code_test", "fail", {"e": {"points": [5]}})
    row = claim_coverage(_claim(BOUND, bad))
    (scenario,) = row["scenarios"]
    assert scenario["status"] == "failed"
    assert scenario["by"] == ["EV-bad", "EV-bound"]
    assert scenario["failures"] == [
        {"evidence_id": "EV-bad", "scope": {"e": {"points": [5]}}, "refutes": "true"}
    ]
    assert [g["gap"] for g in gaps({"claims": [row]})] == ["contradicting_evidence"]
    assert [s["action"] for s in plan({"claims": [row]})] == ["investigate_failure"]
    edges = graph({"claims": [row]}, [_claim(BOUND, bad)])["edges"]
    assert {"from": "evidence:EV-bad", "to": "scenario:pkg.m#c#0", "relation": "contradicts"} in (
        edges
    )


def test_a_failure_outside_the_target_leaves_the_scenario_covered() -> None:
    far = _row("EV-far", "code_test", "fail", {"e": {"points": [20]}})
    row = claim_coverage(_claim(BOUND, far))
    assert row["scenarios"][0]["status"] == "covered"
    assert row["scenarios"][0]["failures"] == []


def test_a_failure_of_unknown_place_makes_a_covered_scenario_unknown() -> None:
    silent = _row("EV-silent", "code_test", "fail", {"n": {"points": [3]}})
    row = claim_coverage(_claim(BOUND, silent))
    (scenario,) = row["scenarios"]
    assert scenario["status"] == "unknown"
    assert scenario["maybe"] == ["EV-silent"]
    assert scenario["failures"][0]["refutes"] == "unknown"
    (step,) = plan({"claims": [row]})
    assert (step["action"], step["evidence"]) == ("state_scope", ["EV-silent"])


def test_a_failure_at_one_listed_value_fails_only_that_scenario() -> None:
    target = {"n": {"set": [1, 2, 3]}}
    whole = _row("EV-all", "certified_numeric_bound", "pass", target)
    bad = _row("EV-bad", "code_test", "fail", {"n": {"points": [2]}})
    row = claim_coverage(_claim(whole, bad, target=target))
    assert [s["status"] for s in row["scenarios"]] == ["covered", "failed", "covered"]


def test_an_older_or_uncounted_failure_does_not_fail_a_scenario() -> None:
    old = _row("EV-old", "code_test", "fail", {"e": {"points": [5]}}, applicability="stale")
    revoked = _row("EV-gone", "code_test", "fail", {"e": {"points": [5]}}, counted=False)
    row = claim_coverage(_claim(BOUND, old, revoked))
    assert row["scenarios"][0]["status"] == "covered"


def test_the_gate_refuses_at_the_counterexample_and_near_it() -> None:
    bad = _row("EV-bad", "code_test", "fail", {"e": {"points": [5]}})
    row = claim_coverage(_claim(BOUND, bad))
    assert assertion(row, {})["verdict"] == "contradicted"
    there = assertion(row, {"e": 5})
    assert (there["verdict"], there["may_assert"]) == ("contradicted", False)
    # at e = 3 nothing failed, but the bound over [0, 9] that covers it is itself refuted
    near = assertion(row, {"e": 3})
    assert (near["verdict"], near["may_assert"]) == ("not_established", False)
    assert "EV-bad" in " ".join(near["reasons"])
    assert '{"e":{"points":[5]}}' in " ".join(near["reasons"])


def test_explain_says_where_each_failure_lies() -> None:
    bad = _row("EV-bad", "code_test", "fail", {"e": {"points": [5]}})
    far = _row("EV-far", "code_test", "fail", {"e": {"points": [20]}})
    records = {
        r["evidence_id"]: r["refutes"] for r in explain(_claim(BOUND, bad, far), TARGET)["records"]
    }
    assert records == {"EV-bound": None, "EV-bad": "true", "EV-far": "false"}
