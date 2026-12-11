"""P7 injected-fault evaluation: critical misses against baselines on synthetic worlds."""

from __future__ import annotations

from functools import cache
from typing import Any

import pytest

from ykn.experimental.faults import (
    FAULT_TYPES,
    METHODS,
    VARIANTS,
    evaluate,
    faults_for,
    make_world,
)
from ykn.experimental.impact import analyze_impact

SEEDS = (1, 2)


@cache
def results() -> dict[str, Any]:
    return evaluate(SEEDS)


def selection(variant: str, method: str) -> dict[str, Any]:
    out: dict[str, Any] = results()["variants"][variant]["selection"][method]
    return out


def test_worlds_and_faults_are_deterministic() -> None:
    a, b = make_world(3, "flagged"), make_world(3, "flagged")
    assert a.graph.digest == b.graph.digest
    assert [f.event for f in faults_for(a)] == [f.event for f in faults_for(b)]
    assert make_world(4, "flagged").graph.digest != a.graph.digest


def test_every_fault_type_is_injected() -> None:
    for variant in VARIANTS:
        counts = results()["variants"][variant]["faults_by_type"]
        assert set(counts) == set(FAULT_TYPES)
        assert all(n > 0 for n in counts.values())
        assert results()["variants"][variant]["faults_with_wrong_exclusion"] > 0


def test_variants_differ_only_in_hidden_dependencies() -> None:
    complete = make_world(1, "complete")
    flagged = make_world(1, "flagged")
    unflagged = make_world(1, "unflagged")
    assert all(n["dependencies_complete"] for n in complete.graph.nodes.values())
    assert any(not n["dependencies_complete"] for n in flagged.graph.nodes.values())
    assert all(n["dependencies_complete"] for n in unflagged.graph.nodes.values())
    assert set(flagged.graph.nodes) == set(unflagged.graph.nodes)


@pytest.mark.parametrize("variant", ["complete", "flagged"])
def test_certified_profile_has_no_critical_miss_when_its_assumption_holds(variant: str) -> None:
    certified = selection(variant, "ykn_certified")
    assert certified["critical_results"] > 0
    assert certified["critical_missed"] == 0
    assert certified["false_negative"] == 0


def test_certified_never_misses_more_than_static_reverse() -> None:
    for variant in VARIANTS:
        assert (
            selection(variant, "ykn_certified")["critical_missed"]
            <= selection(variant, "static_reverse")["critical_missed"]
        )


def test_wrong_exclusions_are_what_the_development_profile_misses() -> None:
    development = selection("complete", "ykn_development")
    assert development["critical_missed"] > 0
    assert selection("complete", "ykn_certified")["critical_missed"] == 0


def test_the_full_suite_misses_only_what_needs_a_review() -> None:
    for variant in VARIANTS:
        full = selection(variant, "full_suite")
        assert set(full["critical_missed_by_type"]) <= {"source"}


def test_the_naive_baselines_miss_critical_results() -> None:
    assert selection("complete", "file_heuristic")["critical_missed"] > 0
    assert selection("flagged", "dynamic_trace")["critical_missed"] > 0
    assert selection("flagged", "static_reverse")["critical_missed"] > 0


def test_broken_assumption_is_reported_not_hidden() -> None:
    # Unmarked hidden dependencies break the soundness assumption: misses appear.
    assert selection("unflagged", "ykn_certified")["critical_missed"] > 0


def test_exact_plans_are_never_dearer_than_greedy_ones() -> None:
    for variant in VARIANTS:
        plans = results()["variants"][variant]["plans_ykn_certified"]
        greedy, exact = plans["greedy"], plans["exact"]
        assert (exact["human_min"], exact["cpu_ms"]) <= (greedy["human_min"], greedy["cpu_ms"])
        stats = results()["variants"][variant]["exact_search"]
        assert stats["attempted"] == stats["optimal"] + stats["fallback"]


def test_harmless_faults_need_nothing_in_a_complete_world() -> None:
    world = make_world(1, "complete")
    for fault in faults_for(world):
        if fault.type != "harmless" or fault.event.effective:
            continue
        report = analyze_impact(world.graph, [fault.event], certified=True)
        assert {r["status"] for r in report["results"]} == {"unaffected"}


def test_evaluation_is_deterministic_and_lists_every_method() -> None:
    small = evaluate((5,), ("flagged",), per_type=2)
    assert small == evaluate((5,), ("flagged",), per_type=2)
    assert set(small["variants"]["flagged"]["selection"]) == set(METHODS)
    assert small["synthetic"] is True
