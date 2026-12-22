"""What the support of a claim rests on: environments, cut sets, common causes (ADR-0023)."""

from __future__ import annotations

import itertools
import random
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ConfigError, load_config
from ykn.evidence.assumptions import (
    MAX_SETS,
    Support,
    cut_sets,
    environments,
    holds,
    rests_on,
    single_points,
    without,
)


def _leaf(kind: str) -> dict[str, Any]:
    return {"kind": kind}


# --- the formula, against an evaluator written for the test ---------------------------------


def _met(requirement: dict[str, Any], supports: list[Support], wrong: frozenset[str]) -> bool:
    """The definition, written again: a leaf needs one record that rests on nothing wrong."""
    if "kind" in requirement:
        return any(k == requirement["kind"] and not (a & wrong) for k, a in supports)
    if "all_of" in requirement:
        return all(_met(r, supports, wrong) for r in requirement["all_of"])
    return any(_met(r, supports, wrong) for r in requirement["any_of"])


def _subsets(names: list[str]) -> list[frozenset[str]]:
    return [frozenset(c) for n in range(len(names) + 1) for c in itertools.combinations(names, n)]


def _smallest(sets: list[frozenset[str]]) -> list[list[str]]:
    out = [s for s in sets if not any(o < s for o in sets)]
    return sorted((sorted(s) for s in out), key=lambda s: (len(s), s))


def test_the_worked_example_of_the_fault_tree_handbook() -> None:
    # NUREG-0492, p. VII-15: T = A + B.C has the minimal cut sets {A} and {B, C}
    requirement = {"all_of": [_leaf("code_test"), _leaf("benchmark")]}
    supports: list[Support] = [
        ("code_test", frozenset({"A"})),
        ("benchmark", frozenset({"B"})),
        ("benchmark", frozenset({"C"})),
    ]
    assert cut_sets(requirement, supports) == ([["A"], ["B", "C"]], False)
    assert single_points(requirement, supports) == ["A"]
    # the minimal path sets are the environments: what must hold for the support to stand
    assert environments(requirement, supports) == ([["A", "B"], ["A", "C"]], False)


def test_a_record_that_rests_on_nothing_takes_its_kind_out_of_every_cut() -> None:
    supports: list[Support] = [("code_test", frozenset({"A"})), ("code_test", frozenset())]
    assert cut_sets(_leaf("code_test"), supports) == ([], False)
    assert environments(_leaf("code_test"), supports) == ([[]], False)
    assert single_points(_leaf("code_test"), supports) == []


def test_an_unmet_requirement_has_no_environment_and_the_empty_cut() -> None:
    assert environments(_leaf("code_test"), []) == ([], False)
    assert cut_sets(_leaf("code_test"), []) == ([[]], False)
    assert single_points(_leaf("code_test"), [("benchmark", frozenset({"A"}))]) == []


def test_environments_and_cuts_agree_with_enumeration_and_with_each_other() -> None:
    """Oracle 1: every subset of the assumptions. Oracle 2: the duality of the two answers."""
    rng = random.Random(20261222)
    names = ["a", "b", "c", "d", "e"]
    kinds = ["code_test", "benchmark", "formal_proof"]

    def formula(depth: int) -> dict[str, Any]:
        if depth == 0 or rng.random() < 0.35:
            return _leaf(rng.choice(kinds))
        return {
            rng.choice(["all_of", "any_of"]): [formula(depth - 1) for _ in range(rng.randint(1, 3))]
        }

    met = 0
    for _ in range(400):
        requirement = formula(2)
        supports: list[Support] = [
            (rng.choice(kinds), frozenset(rng.sample(names, rng.randint(0, 3))))
            for _ in range(rng.randint(0, 6))
        ]
        everything = _subsets(names)
        broken = [s for s in everything if not _met(requirement, supports, s)]
        enough = [s for s in everything if _met(requirement, supports, frozenset(names) - s)]
        cuts, cut_short = cut_sets(requirement, supports)
        labels, label_short = environments(requirement, supports)
        assert not cut_short
        assert not label_short
        assert cuts == _smallest(broken)
        assert labels == _smallest(enough)
        if labels:
            met += 1
            # a cut set is a minimal set that meets every environment
            hits = [s for s in everything if all(s & set(e) for e in labels)]
            assert cuts == _smallest(hits)
            assert single_points(requirement, supports) == [c[0] for c in cuts if len(c) == 1]
        for wrong in rng.sample(everything, 4):
            assert holds(requirement, supports, wrong) == _met(requirement, supports, wrong)
    assert met > 150


def test_a_list_cut_short_says_so_and_still_gives_minimal_sets() -> None:
    # eight records with four dependencies of their own: 4^8 minimal cut sets
    supports: list[Support] = [
        ("code_test", frozenset(f"d{i}{j}" for j in range(4))) for i in range(8)
    ]
    cuts, short = cut_sets(_leaf("code_test"), supports)
    assert short
    assert 0 < len(cuts) <= MAX_SETS
    for cut in cuts:
        assert not _met(_leaf("code_test"), supports, frozenset(cut))
        assert all(_met(_leaf("code_test"), supports, frozenset(cut) - {a}) for a in cut)
    # the decision the audit reports does not depend on the list
    shared = [(kind, names | {"numpy"}) for kind, names in supports]
    assert single_points(_leaf("code_test"), shared) == ["numpy"]


def test_a_short_limit_loses_sets_and_never_invents_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """With room for two sets most answers are cut: each kept set is minimal, and it is said."""
    rng = random.Random(31)
    names = ["a", "b", "c", "d", "e"]
    kinds = ["code_test", "benchmark"]
    everything = _subsets(names)
    counts = {"cuts": 0, "labels": 0}
    for _ in range(400):
        form = rng.choice(["all_of", "any_of"])
        requirement = {
            form: [_leaf(kinds[0]), _leaf(kinds[1]), _leaf(kinds[0])][: rng.randint(1, 3)]
        }
        supports: list[Support] = [
            (rng.choice(kinds), frozenset(rng.sample(names, rng.randint(1, 3))))
            for _ in range(rng.randint(2, 6))
        ]
        broken = _smallest([s for s in everything if not _met(requirement, supports, s)])
        every = frozenset(names)
        enough = _smallest([s for s in everything if _met(requirement, supports, every - s)])
        with monkeypatch.context() as patch:
            patch.setattr("ykn.evidence.assumptions.MAX_SETS", 2)
            cuts, cut_short = cut_sets(requirement, supports)
            labels, label_short = environments(requirement, supports)
            said = rests_on(requirement, supports)["truncated"]
        for found, true, short, name in (
            (cuts, broken, cut_short, "cuts"),
            (labels, enough, label_short, "labels"),
        ):
            assert all(s in true for s in found)
            assert short or found == true
            counts[name] += short
        met = _met(requirement, supports, frozenset())
        assert said == (label_short or (met and cut_short))
    assert min(counts.values()) > 60


def _row(number: int, *shared: str, **fields: Any) -> dict[str, Any]:
    return {
        "evidence_id": f"EV-{number}",
        "kind": "code_test",
        "outcome": "pass",
        "applicability": "applicable",
        "counted": True,
        "shared_dependencies": list(shared),
        "found_dependencies": [],
        **fields,
    }


def test_what_is_left_when_an_assumption_is_given_up() -> None:
    claim: dict[str, Any] = {
        "claim_id": "pkg.f#x",
        "support": "supported",
        "requirement": {"all_of": [_leaf("code_test"), _leaf("benchmark")]},
        "rests_on": {"met": True, "conditions": ["A.smooth"]},
        "evidence": [
            _row(1, "LAPACK"),
            _row(2),
            _row(3, "lapack", outcome="fail"),
            _row(4, "lapack", counted=False),
            _row(5, "lapack", applicability="out_of_scope"),
            _row(6, kind="benchmark", found_dependencies=["REF-A"]),
        ],
    }
    # only a record that supported something can be lost, however its cause was spelled
    left = without(claim, ["Lapack"])
    assert (left["lost"], left["holds"], left["unmet"]) == (["EV-1"], True, [])
    # a cause the audit found counts like one the record states
    left = without(claim, ["REF-A"])
    assert (left["lost"], left["holds"], left["unmet"]) == (["EV-6"], False, ["benchmark"])
    # a condition of the method takes every record
    left = without(claim, ["A.smooth"])
    assert (left["lost"], left["conditions"]) == (["EV-1", "EV-2", "EV-6"], ["A.smooth"])
    assert left["unmet"] == ["benchmark", "code_test"]


def test_a_dependency_stated_by_another_kind_is_listed_but_not_held_against_the_claim() -> None:
    # a code_test that says nothing is accepted, so saying more must not cost more
    block = rests_on(_leaf("code_test"), [("code_test", frozenset({"lapack"}))])
    assert block["single_points"] == ["lapack"]
    assert block["unaccepted"] == []
    kind = "independent_numerical_test"
    block = rests_on(_leaf(kind), [(kind, frozenset({"lapack"}))])
    assert block["unaccepted"] == ["lapack"]
    block = rests_on(_leaf(kind), [(kind, frozenset({"lapack"}))], accepted={"lapack"})
    assert (block["accepted"], block["unaccepted"]) == (["lapack"], [])


# --- the configuration -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "lines",
    [
        'accepted-common-causes = ["LAPACK"]\nwithdrawn-assumptions = ["lapack"]\n',
        'accepted-common-causes = [" "]\n',
        'withdrawn-assumptions = [""]\n',
        'accepted-common-causes = "lapack"\n',
    ],
)
def test_a_contradictory_or_blank_name_is_a_configuration_error(tmp_path: Path, lines: str) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.ykn]\n" + lines, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(cwd=tmp_path)
