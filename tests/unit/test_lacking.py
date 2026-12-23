"""Where a claim still misses evidence of a kind, and how the assurance case says it (ADR-0030).

The oracle is the definition written again: a kind is missing at a case of the target when a
smallest set of kinds that would complete the requirement there contains it.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from ykn.evidence.coverage import ASSURANCE_DIMENSIONS, lacking, unexamined
from ykn.evidence.regions import region_text
from ykn.reporting.case import _places

KINDS = ["code_test", "benchmark", "formal_proof"]
LEAF = {"kind": "code_test"}


def _claim(requirement: dict[str, Any], scope: dict[str, Any], *records: Any) -> dict[str, Any]:
    rows = [
        {
            "evidence_id": f"EV-{i}",
            "kind": kind,
            "outcome": outcome,
            "applicability": place,
            "counted": place != "not counted",
            "scope": held,
        }
        for i, (kind, outcome, place, held) in enumerate(records)
    ]
    return {"claim_id": "a.b#c", "scope": scope, "requirement": requirement, "evidence": rows}


def _needs(requirement: dict[str, Any], kinds: set[str]) -> bool:
    if "kind" in requirement:
        return requirement["kind"] in kinds
    ((how, parts),) = requirement.items()
    return (all if how == "all_of" else any)(_needs(part, kinds) for part in parts)


def _formula(rng: random.Random, depth: int) -> dict[str, Any]:
    if depth == 0 or rng.random() < 0.35:
        return {"kind": rng.choice(KINDS)}
    how = rng.choice(["all_of", "any_of"])
    return {how: [_formula(rng, depth - 1) for _ in range(rng.randint(1, 3))]}


def _missing_kinds(requirement: dict[str, Any], there: set[str]) -> set[str]:
    sets = [
        set(extra)
        for size in range(len(KINDS) + 1)
        for extra in itertools.combinations(KINDS, size)
        if _needs(requirement, there | set(extra))
    ]
    smallest = [s for s in sets if not any(other < s for other in sets)]
    return set().union(*smallest) if set() not in sets else set()


def test_the_cases_are_those_of_the_definition() -> None:
    rng = random.Random(17)
    target = {"n": {"points": [1, 2, 3]}, "b": {"set": ["np", "jax"]}}
    cases = set(itertools.product([1, 2, 3], ["np", "jax"]))
    some = whole = 0
    for _ in range(1200):
        requirement = _formula(rng, 2)
        records = []
        for _ in range(rng.randint(0, 6)):
            held = {
                "n": {"points": rng.sample([1, 2, 3], rng.randint(1, 3))},
                "b": {"set": rng.sample(["np", "jax"], rng.randint(1, 2))},
            }
            outcome = rng.choice(["pass", "pass", "pass", "inconclusive"])
            place = rng.choice(["partial", "partial", "stale", "not counted"])
            records.append((rng.choice(KINDS), outcome, place, held))
        claim = _claim(requirement, target, *records)
        for kind in KINDS:
            expected = {
                (n, b)
                for n, b in cases
                if kind
                in _missing_kinds(
                    requirement,
                    {
                        k
                        for k, outcome, place, held in records
                        if (outcome, place) == ("pass", "partial")
                        and n in held["n"]["points"]
                        and b in held["b"]["set"]
                    },
                )
            }
            scopes, regions = lacking(claim, kind)
            assert regions == []
            listed = [
                case for s in scopes for case in itertools.product(s["n"]["points"], s["b"]["set"])
            ]
            assert len(listed) == len(set(listed))
            assert set(listed) == expected, (requirement, records, kind)
            some += 0 < len(expected) < len(cases)
            whole += expected == cases
    assert some > 300
    assert whole > 300


def _where(claim: dict[str, Any], kind: str = "code_test") -> str:
    return _places(*lacking(claim, kind))


def _part(kind: str, **held: Any) -> tuple[str, str, str, dict[str, Any]]:
    return (kind, "pass", "partial", held)


def test_what_the_records_leave_of_a_range() -> None:
    target = {"x": {"interval": [0, 10]}, "b": {"set": ["np", "jax"]}}
    low, high = {"interval": [0, 3]}, {"interval": [5, 10]}
    numpy, both = {"set": ["np"]}, {"set": ["np", "jax"]}
    halves = [_part("code_test", x=x, b=both) for x in (low, high)]
    assert _where(_claim(LEAF, target, *halves)) == "b = np, x in (3, 5); b = jax, x in (3, 5)"
    one = _claim(LEAF, target, _part("code_test", x=low, b=numpy))
    rest = "b = np, x in (3, 10); b = np, x = 10"
    assert _where(one) == f"b within {{jax}}, x within [0, 10]; {rest}"
    # a range that another kind covers in part is still missing whole
    two = {"all_of": [LEAF, {"kind": "benchmark"}]}
    other = _claim(two, target, _part("code_test", x=low, b=both))
    assert _where(other, "benchmark") == "b within {np, jax}, x within [0, 10]"
    full = [_part("code_test", x=x, b=both) for x in (low, {"interval": [3, 10]})]
    assert _where(_claim(LEAF, target, *full)) == ""
    assert _where(_claim(two, target, *full)) == ""
    assert _where(_claim(two, target, *full), "benchmark") == "b within {np, jax}, x within [0, 10]"


def test_only_the_first_places_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    target = {"i": {"points": [1, 2, 3, 4, 5]}, "j": {"points": [1, 2, 3, 4, 5]}}

    def but_the_diagonal(size: int) -> dict[str, Any]:
        held = [(i, j) for i in range(1, 6) for j in range(1, 6) if i != j or i > size]
        points = [{"i": {"points": [i]}, "j": {"points": [j]}} for i, j in held]
        return _claim(LEAF, target, *(_part("code_test", **p) for p in points))

    said = [f"i within {{{i}}}, j within {{{i}}}" for i in range(1, 6)]
    assert _where(but_the_diagonal(3)) == "; ".join(said[:3])
    assert _where(but_the_diagonal(4)) == "; ".join(said[:3]) + "; and 1 more"
    assert _where(but_the_diagonal(5)) == "; ".join(said[:3]) + "; and 2 more"
    monkeypatch.setattr("ykn.evidence.coverage.MAX_SCENARIOS", 24)
    assert _where(but_the_diagonal(3)) == ""  # too many cases to go through


def test_a_region_is_named_as_the_audit_names_it() -> None:
    claim = _claim(LEAF, {"x": {"interval": [0, 1]}}, _part("code_test", x={"interval": [0, 0.5]}))
    scopes, (region,) = lacking(claim, "code_test")
    assert (scopes, region_text(region)) == ([], "x in (0.5, 1]")


def test_what_no_record_of_a_claim_speaks_of() -> None:
    def record(study: str | None, kind: str = "code_test", **more: Any) -> dict[str, Any]:
        return {"kind": kind, "study": study and {"kind": study}, "counted": False, **more}

    every = [name for name in ASSURANCE_DIMENSIONS if name != "applicability"]
    assert unexamined({"evidence": []}) == every
    assert unexamined({"evidence": [record(None), record(None, "formal_proof")]}) == [
        name for name in every if name != "formal_assurance"
    ]
    # a record speaks of a dimension also when it does not count, and one of several is enough
    some = [record(None), record("order"), record("mca")]
    assert unexamined({"evidence": some}) == [
        name for name in every if name not in ("code_verification", "numerical_reliability")
    ]
    # measurements are what a model in use is compared with
    measured = record("validation", "experimental_validation", oracle_kind="experimental")
    assert unexamined({"evidence": [measured]}) == every[:5]
