"""A claim is shown when every part of its target is (ADR-0032).

The oracle is the definition written again: a claim about every case of its target needs, for
each case, one passing record of each kind the requirement asks for that holds the case.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from ykn.evidence.assumptions import Support, rests_on, without
from ykn.evidence.composition import joint_confidence
from ykn.evidence.order import check_study
from ykn.evidence.regions import parts
from ykn.evidence.support import (
    PARTIAL,
    claim_status,
    held_between,
    met_by,
    met_in_parts,
    met_over,
    obligations,
    satisfied,
)

KINDS = ["code_test", "benchmark", "formal_proof"]


def _leaf(kind: str) -> dict[str, Any]:
    return {"kind": kind}


def _formula(rng: random.Random, depth: int) -> dict[str, Any]:
    if depth == 0 or rng.random() < 0.35:
        return _leaf(rng.choice(KINDS))
    form = rng.choice(["all_of", "any_of"])
    return {form: [_formula(rng, depth - 1) for _ in range(rng.randint(1, 3))]}


def _needs(requirement: dict[str, Any], kinds: set[str]) -> bool:
    if "kind" in requirement:
        return requirement["kind"] in kinds
    if "all_of" in requirement:
        return all(_needs(r, kinds) for r in requirement["all_of"])
    return any(_needs(r, kinds) for r in requirement["any_of"])


def _unmet(requirement: dict[str, Any], kinds: set[str]) -> set[str]:
    """The kinds asked for in vain where only ``kinds`` are there."""
    if _needs(requirement, kinds):
        return set()
    if "kind" in requirement:
        return {requirement["kind"]}
    ((_, parts),) = requirement.items()
    return set().union(*(_unmet(part, kinds) for part in parts))


def _completions(requirement: dict[str, Any], kinds: set[str]) -> list[list[str]]:
    """The smallest sets of kinds that would meet the requirement together with ``kinds``."""
    every = [set(c) for n in range(len(KINDS) + 1) for c in itertools.combinations(KINDS, n)]
    enough = [s for s in every if _needs(requirement, kinds | s)]
    smallest = [sorted(s) for s in enough if not any(o < s for o in enough)]
    return sorted(smallest, key=lambda s: (len(s), s))


def _pass(kind: str = "code_test", place: str = PARTIAL, **fields: Any) -> dict[str, Any]:
    return {"kind": kind, "outcome": "pass", "applicability": place, **fields}


# --- the rule --------------------------------------------------------------------------------


def test_two_halves_support_what_neither_does() -> None:
    halves = [_pass(), _pass()]
    assert claim_status(_leaf("code_test"), halves, [[0], [1]]) == ("supported", [])
    assert claim_status(_leaf("code_test"), halves) == ("unsupported", ["code_test: pass/partial"])
    hole = claim_status(_leaf("code_test"), halves, [[0], [], [1]])
    assert hole == ("unsupported", ["code_test: pass/partial"])


def test_a_part_needs_every_kind_and_another_part_may_be_shown_differently() -> None:
    items = [_pass("code_test"), _pass("benchmark"), _pass("code_test")]
    both = {"all_of": [_leaf("code_test"), _leaf("benchmark")]}
    either = {"any_of": [_leaf("code_test"), _leaf("benchmark")]}
    apart = [[0], [1]]  # the test holds one part and the benchmark the other
    assert claim_status(both, items, apart)[0] == "unsupported"
    assert claim_status(either, items, apart)[0] == "supported"
    assert claim_status(both, items, [[0, 1], [1, 2]])[0] == "supported"


@pytest.mark.parametrize(
    ("place", "met", "unmet"),
    [
        ("applicable", "review_required", "contradicted"),
        ("unknown", "review_required", "unsupported"),
        ("out_of_scope", "supported", "unsupported"),
    ],
)
def test_a_failure_weighs_as_much_against_a_joined_support(
    place: str, met: str, unmet: str
) -> None:
    items = [_pass(), _pass(), {**_pass(place=place), "outcome": "fail"}]
    assert claim_status(_leaf("code_test"), items, [[0], [1]])[0] == met
    assert claim_status(_leaf("code_test"), items, [[0], [1], []])[0] == unmet


def test_a_dispute_matters_only_where_the_support_is_built_on_the_record() -> None:
    disputed = [_pass(disputed=True), _pass()]
    status, reasons = claim_status(_leaf("code_test"), disputed, [[0], [1]])
    assert (status, reasons) == ("review_required", ["code_test: disputed pass"])
    # a record of the whole target stands without the parts, disputed or not
    whole = [*disputed, _pass(place="applicable")]
    assert claim_status(_leaf("code_test"), whole, [[0, 2], [1, 2]]) == ("supported", [])


def test_only_a_pass_shows_a_part() -> None:
    items = [_pass(), {**_pass(), "outcome": "fail", "applicability": "out_of_scope"}]
    assert not met_in_parts(_leaf("code_test"), items, [[0], [1]])
    assert not met_in_parts(_leaf("code_test"), items, [])
    with pytest.raises(ValueError, match="kind"):
        met_in_parts({"kind": ""}, items, [[0]])


def test_the_formula_over_kinds_agrees_with_its_definition() -> None:
    rng = random.Random(1)
    answers = []
    for _ in range(500):
        requirement = _formula(rng, 3)
        kinds = {k for k in KINDS if rng.random() < 0.5}
        assert met_by(requirement, kinds) == _needs(requirement, kinds)
        answers.append(met_by(requirement, kinds))
    assert min(answers.count(True), answers.count(False)) > 100


# --- against the definition, case by case -----------------------------------------------------


def _grid(rng: random.Random, full: bool) -> dict[str, Any]:
    def some(values: list[Any]) -> list[Any]:
        return values if full else rng.sample(values, rng.randint(1, len(values)))

    return {"n": {"points": some([1, 2, 3])}, "b": {"set": some(["np", "jax"])}}


def test_a_requirement_is_met_when_every_case_has_what_it_asks_for() -> None:
    rng = random.Random(2)
    target = _grid(rng, full=True)
    cases = list(itertools.product(target["n"]["points"], target["b"]["set"]))
    joined = met = between = 0
    for _ in range(1500):
        requirement = _formula(rng, 2)
        records = [
            _pass(rng.choice(KINDS), scope=_grid(rng, rng.random() < 0.15))
            for _ in range(rng.randint(0, 7))
        ]
        for record in records:
            whole = all(
                n in record["scope"]["n"]["points"] and b in record["scope"]["b"]["set"]
                for n, b in cases
            )
            record["applicability"] = "applicable" if whole else PARTIAL
        expected = all(
            _needs(
                requirement,
                {
                    r["kind"]
                    for r in records
                    if n in r["scope"]["n"]["points"] and b in r["scope"]["b"]["set"]
                },
            )
            for n, b in cases
        )
        assert met_over(requirement, target, records)[0] == expected
        cut = [p["by"] for p in parts(target, [r["scope"] for r in records])["parts"]]
        assert claim_status(requirement, records, cut)[0] == (
            "supported" if expected else "unsupported"
        )
        # what is missing is what no record or set of records shows at every case
        there = {
            kind
            for kind in KINDS
            if all(
                any(
                    r["kind"] == kind
                    and n in r["scope"]["n"]["points"]
                    and b in r["scope"]["b"]["set"]
                    for r in records
                )
                for n, b in cases
            )
        }
        assert held_between(records, cut) == there
        lines = satisfied(requirement, records, there)[1]
        assert {line.partition(":")[0] for line in lines} == _unmet(requirement, there)
        assert obligations(requirement, records, there) == (_completions(requirement, there), False)
        assert claim_status(requirement, records, cut)[1] == ([] if expected else lines)
        assert met_over(requirement, target, records)[1] == ([] if expected else lines)
        met += expected
        joined += expected and claim_status(requirement, records)[0] == "unsupported"
        between += not expected and lines != satisfied(requirement, records)[1]
    assert met > 100
    assert joined > 40  # many of them stand only because parts are asked
    assert between > 5  # and some lack less than whole records alone would say


def test_an_empty_or_too_large_target_is_judged_by_whole_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    halves = [_pass(scope={"n": {"points": [n]}}) for n in (1, 2)]
    target = {"n": {"points": [1, 2]}}
    assert met_over(_leaf("code_test"), target, halves) == (True, [])
    assert met_over(_leaf("code_test"), {}, halves) == (False, ["code_test: pass/partial"])
    monkeypatch.setattr("ykn.evidence.regions.MAX_CELLS", 1)
    assert met_over(_leaf("code_test"), target, halves) == (False, ["code_test: pass/partial"])
    assert met_over(_leaf("code_test"), target, [_pass(place="applicable", scope=target)])[0]


# --- what a joined support rests on -----------------------------------------------------------


def test_an_assumption_that_breaks_one_part_breaks_the_claim() -> None:
    """Every subset of the assumptions is tried in every part."""
    rng = random.Random(3)
    names = ["a", "b", "c", "d"]
    subsets = [frozenset(c) for n in range(5) for c in itertools.combinations(names, n)]

    def smallest(sets: list[frozenset[str]]) -> list[list[str]]:
        out = [s for s in sets if not any(o < s for o in sets)]
        return sorted((sorted(s) for s in out), key=lambda s: (len(s), s))

    seen = 0
    for _ in range(300):
        requirement = _formula(rng, 2)
        supports: list[Support] = [
            (rng.choice(KINDS), frozenset(rng.sample(names, rng.randint(0, 2))))
            for _ in range(rng.randint(1, 5))
        ]
        cut = [
            sorted(rng.sample(range(len(supports)), rng.randint(1, len(supports))))
            for _ in range(rng.randint(1, 4))
        ]

        def stands(
            wrong: frozenset[str],
            requirement: dict[str, Any] = requirement,
            supports: list[Support] = supports,
            cut: list[list[int]] = cut,
        ) -> bool:
            return all(
                _needs(requirement, {supports[i][0] for i in part if not supports[i][1] & wrong})
                for part in cut
            )

        found = rests_on(requirement, supports, parts=cut)
        assert found["met"] == stands(frozenset())
        everything = frozenset(names)
        assert found["environments"] == smallest([s for s in subsets if stands(everything - s)])
        if found["met"]:
            broken = smallest([s for s in subsets if not stands(s)])
            assert found["cut_sets"] == broken
            assert found["single_points"] == [s[0] for s in broken if len(s) == 1]
            seen += bool(broken)
    assert seen > 60


def test_a_shared_routine_in_one_part_is_a_single_point_of_failure() -> None:
    kind = "independent_numerical_test"
    supports: list[Support] = [(kind, frozenset({"LAPACK"})), (kind, frozenset())]
    alone = rests_on(_leaf(kind), supports)  # two records of the same cases: one is enough
    assert (alone["single_points"], alone["unaccepted"]) == ([], [])
    apart = rests_on(_leaf(kind), supports, parts=[[0], [1]])
    assert (apart["single_points"], apart["unaccepted"]) == (["LAPACK"], ["LAPACK"])
    accepted = rests_on(_leaf(kind), supports, parts=[[0], [1]], accepted=["LAPACK"])
    assert (accepted["single_points"], accepted["unaccepted"]) == (["LAPACK"], [])


def test_giving_up_an_assumption_asks_every_part_again() -> None:
    def row(n: int, *shared: str, place: str = PARTIAL) -> dict[str, Any]:
        scope = {"n": {"points": [1, 2] if place == "applicable" else [n]}}
        return {
            **_pass(place=place, scope=scope),
            "evidence_id": f"EV-{n}-{len(shared)}",
            "counted": True,
            "shared_dependencies": list(shared),
        }

    claim: dict[str, Any] = {
        "requirement": _leaf("code_test"),
        "scope": {"n": {"points": [1, 2]}},
        "rests_on": {"met": True},
        "evidence": [row(1, "LAPACK"), row(2)],
    }
    left = without(claim, ["LAPACK"])
    assert (left["lost"], left["holds"], left["unmet"]) == (["EV-1-1"], False, ["code_test"])
    claim["evidence"].append(row(1))  # the first case shown again without it
    assert without(claim, ["lapack"])["holds"] is True
    # a record of the whole target goes, and the parts still stand
    claim["evidence"] = [row(1), row(2), row(9, "LAPACK", place="applicable")]
    assert (without(claim, ["LAPACK"])["lost"], without(claim, ["LAPACK"])["holds"]) == (
        ["EV-9-1"],
        True,
    )


def test_the_confidences_of_joined_records_add_up() -> None:
    def study(confidence: str | None) -> dict[str, Any]:
        return {"study": {"values": {} if confidence is None else {"confidence": confidence}}}

    assert joint_confidence([study("0.95")] * 4) == {"records": 4, "at_least": "0.8"}
    assert joint_confidence([study("0.95")] * 30) == {"records": 30, "at_least": "0"}
    assert joint_confidence([study(None), {"study": None}]) is None


def test_a_passed_test_bounds_no_probability_of_being_wrong() -> None:
    """A filter that states half its real covariance passes NEES at 95 % with three runs."""
    runs = [
        {"error": [2.0 * x, 2.0 * y], "covariance": [[1.0, 0.0], [0.0, 1.0]], "run": name}
        for name, x, y in (("a", 1.0, 0.0), ("b", 0.0, 1.0), ("c", -1.0, 0.0))
    ]
    found = check_study(
        {
            "kind": "nees",
            "statistic": "nees",
            "confidence": 0.95,
            "samples": runs,
            "independence": "independent_runs",
        }
    )
    assert (found["verdict"], found["values"]["mean"]) == ("verified", 4.0)  # and not 2
    assert found["values"]["confidence"] == 0.95
    # one minus that confidence is not how likely it is that the filter is wrong
    assert joint_confidence([{"study": found}]) is None
    interval = {"study": {"kind": "validation", "values": {"confidence": "0.95"}}}
    assert joint_confidence([{"study": found}, interval]) == {"records": 1, "at_least": "0.95"}
