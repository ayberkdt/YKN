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
