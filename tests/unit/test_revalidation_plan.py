"""P7.2 plan builder (greedy and exact) and gate G7 (no green without support)."""

from __future__ import annotations

import itertools
import random
from typing import Any

import pytest

from ykn._core.errors import SchemaError
from ykn.experimental.plan import (
    MAX_EXACT_ACTIONS,
    actions_problems,
    assess_execution,
    build_plan,
    parse_actions,
    requirements_from_report,
)


def report(needs: dict[str, list[str]], *, suite: bool = False) -> dict[str, Any]:
    """A minimal impact report: node -> needs (an empty list means supported)."""
    results = [
        {
            "node": node,
            "status": "stale_evidence" if n else "supported",
            "needs": n,
        }
        for node, n in sorted(needs.items())
    ]
    return {
        "results": results,
        "full_suite_required": suite,
        "full_suite_reasons": ["global unknown"] if suite else [],
    }


def action(
    action_id: str,
    covers: list[tuple[str, str]],
    cpu: int = 0,
    human: int = 0,
    kind: str = "test",
    requires: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "action_id": action_id,
        "kind": kind,
        "cost": {"cpu_ms": cpu, "human_min": human},
        "covers": [{"node": n, "need": need} for n, need in covers],
        "requires": list(requires),
        "files": [],
    }


def actions(*items: dict[str, Any], suite_cpu: int = 1_000_000) -> dict[str, Any]:
    document = {
        "schema_version": "1.0",
        "actions": [action("suite", [], cpu=suite_cpu, kind="full_suite"), *items],
    }
    return parse_actions(document)


# --- the greedy counterexample and the exact search -------------------------------------


def set_cover_trap() -> tuple[dict[str, Any], dict[str, Any]]:
    """Greedy takes the big action first (29 + 15); the optimum is the two halves (20 + 20)."""
    nodes = [f"claim:a.m#c{i}" for i in range(4)]
    rep = report({n: ["rerun"] for n in nodes})
    acts = actions(
        action("big", [(n, "rerun") for n in nodes[:3]], cpu=29),
        action("left", [(n, "rerun") for n in nodes[:2]], cpu=20),
        action("right", [(n, "rerun") for n in nodes[2:]], cpu=20),
        action("last", [(nodes[3], "rerun")], cpu=15),
    )
    return rep, acts


def test_greedy_is_suboptimal_and_exact_is_optimal() -> None:
    rep, acts = set_cover_trap()
    greedy = build_plan(rep, acts, strategy="greedy")
    exact = build_plan(rep, acts, strategy="exact")
    assert greedy["selected"] == ["big", "last"]
    assert greedy["cost"] == {"cpu_ms": 44, "human_min": 0}
    assert exact["selected"] == ["left", "right"]
    assert exact["cost"] == {"cpu_ms": 40, "human_min": 0}
    assert exact["exact"]["optimal"] is True
    assert greedy["covered"]
    assert exact["covered"]
    assert not greedy["full_suite_included"]


def test_size_limit_falls_back_to_the_greedy_plan() -> None:
    rep, acts = set_cover_trap()
    plan = build_plan(rep, acts, strategy="exact", max_exact_actions=2)
    assert plan["selected"] == ["big", "last"]
    assert plan["exact"]["optimal"] is None
    assert "size limit" in plan["exact"]["reason"]
    assert MAX_EXACT_ACTIONS == 40


def test_search_budget_falls_back_to_the_greedy_plan() -> None:
    rep, acts = set_cover_trap()
    plan = build_plan(rep, acts, strategy="exact", max_expansions=1)
    assert plan["exact"]["optimal"] is None
    assert "budget" in plan["exact"]["reason"]
    assert plan["covered"]


def test_human_minutes_come_before_cpu() -> None:
    node = "claim:a.m#c"
    rep = report({node: ["review"]})
    acts = actions(
        action("long_review", [(node, "review")], human=30),
        action("short_review", [(node, "review")], human=10, cpu=10**9),
    )
    for strategy in ("greedy", "exact"):
        assert build_plan(rep, acts, strategy=strategy)["selected"] == ["short_review"]


def test_prerequisites_are_selected_and_paid_for() -> None:
    node = "claim:a.m#c"
    rep = report({node: ["rerun"]})
    acts = actions(
        action("build", [], cpu=50),
        action("cheap_but_needs_build", [(node, "rerun")], cpu=10, requires=("build",)),
        action("standalone", [(node, "rerun")], cpu=40),
    )
    for strategy in ("greedy", "exact"):
        assert build_plan(rep, acts, strategy=strategy)["selected"] == ["standalone"]
    acts = actions(
        action("build", [], cpu=5),
        action("cheap_but_needs_build", [(node, "rerun")], cpu=10, requires=("build",)),
        action("standalone", [(node, "rerun")], cpu=40),
    )
    plan = build_plan(rep, acts, strategy="exact")
    assert plan["selected"] == ["build", "cheap_but_needs_build"]
    assert plan["cost"]["cpu_ms"] == 15


# --- the full suite -----------------------------------------------------------------------


def test_full_suite_strategy_and_mandatory_flag() -> None:
    rep, acts = set_cover_trap()
    plan = build_plan(rep, acts, strategy="full_suite")
    assert plan["selected"] == ["suite"]
    assert plan["covered"]  # the suite re-runs every test
    plan = build_plan(rep, acts, strategy="exact", mandatory_full_suite=True)
    assert plan["selected"] == ["suite"]
    assert any("mandatory" in r for r in plan["full_suite_reasons"])


def test_impact_that_requires_the_full_suite_forces_it() -> None:
    rep = report({"output:RUN-1/x": ["full_suite"]}, suite=True)
    plan = build_plan(rep, actions(), strategy="greedy")
    assert plan["full_suite_included"]
    assert plan["covered"]
    assert plan["full_suite_reasons"] == ["impact: global unknown"]


def test_unsupported_requirement_falls_back_to_the_suite_and_stays_uncovered() -> None:
    node = "claim:a.m#c"
    rep = report({node: ["review"], "claim:a.m#d": ["rerun"]})
    acts = actions(action("t", [("claim:a.m#d", "rerun")], cpu=1))
    plan = build_plan(rep, acts, strategy="exact")
    assert plan["full_suite_included"]
    assert plan["covered"] is False
    assert plan["uncovered"] == [f"review:{node}"]
    assert any(r.startswith("fallback") for r in plan["full_suite_reasons"])


def test_requirements_skip_results_that_need_nothing() -> None:
    rep = report({"claim:a.m#c": [], "claim:a.m#d": ["rerun", "review"]})
    assert [r.id for r in requirements_from_report(rep)] == [
        "rerun:claim:a.m#d",
        "review:claim:a.m#d",
    ]


# --- gate G7 ------------------------------------------------------------------------------


def test_green_only_when_every_selected_action_passed_and_all_is_covered() -> None:
    rep, acts = set_cover_trap()
    plan = build_plan(rep, acts, strategy="exact")
    assert assess_execution(plan, {"left": "pass", "right": "pass"})["verdict"] == "green"
    assert assess_execution(plan, {"left": "pass", "right": "fail"})["verdict"] == "red"
    assert assess_execution(plan, {"left": "pass"})["verdict"] == "unknown"
    assert assess_execution(plan, {"left": "pass", "right": "inconclusive"})["verdict"] == "unknown"


def test_passing_tests_never_turn_missing_support_green() -> None:
    node = "claim:a.m#c"
    rep = report({node: ["review"]})
    plan = build_plan(rep, actions(), strategy="greedy")
    assessment = assess_execution(plan, {"suite": "pass"})
    assert assessment["verdict"] == "unknown"
    assert assessment["requirements"] == [{"id": f"review:{node}", "satisfied": False}]


def test_outcomes_for_other_actions_are_ignored() -> None:
    rep, acts = set_cover_trap()
    plan = build_plan(rep, acts, strategy="exact")
    assessment = assess_execution(plan, {"left": "pass", "right": "pass", "big": "fail"})
    assert assessment["verdict"] == "green"
    assert any("not in the plan" in r for r in assessment["reasons"])
    with pytest.raises(ValueError, match="unknown outcome"):
        assess_execution(plan, {"left": "green"})


def test_nothing_to_revalidate_is_green_with_no_actions() -> None:
    plan = build_plan(report({"claim:a.m#c": []}), actions(), strategy="exact")
    assert plan["selected"] == []
    assert assess_execution(plan, {})["verdict"] == "green"


# --- validation ---------------------------------------------------------------------------


def test_actions_need_exactly_one_full_suite_and_no_cycle() -> None:
    base = {"schema_version": "1.0", "actions": [action("t", [])]}
    assert actions_problems(base)
    cyclic = {
        "schema_version": "1.0",
        "actions": [
            action("suite", [], kind="full_suite"),
            action("a", [], requires=("b",)),
            action("b", [], requires=("a",)),
        ],
    }
    assert any("cycle" in p for p in actions_problems(cyclic))
    with pytest.raises(SchemaError):
        parse_actions(cyclic)


def test_unknown_strategy_is_refused() -> None:
    rep, acts = set_cover_trap()
    with pytest.raises(ValueError, match="strategy must be"):
        build_plan(rep, acts, strategy="random")


# --- exact equals brute force -------------------------------------------------------------


def brute_force(rep: dict[str, Any], acts: dict[str, Any]) -> tuple[int, int] | None:
    requirements = requirements_from_report(rep)
    names = sorted(acts)
    best: tuple[int, int] | None = None
    for size in range(len(names) + 1):
        for subset in itertools.combinations(names, size):
            chosen = set(subset)
            if any(d not in chosen for a in chosen for d in acts[a].requires):
                continue
            if all(any(acts[a].can_cover(r) for a in chosen) for r in requirements):
                cost = (
                    sum(acts[a].human_min for a in chosen),
                    sum(acts[a].cpu_ms for a in chosen),
                )
                best = cost if best is None or cost < best else best
    return best


def test_exact_matches_brute_force_on_random_instances() -> None:
    rng = random.Random(11)
    better = 0
    for _ in range(150):
        nodes = [f"claim:a.m#c{i}" for i in range(rng.randint(1, 6))]
        rep = report({n: ["rerun"] if rng.random() < 0.7 else ["review"] for n in nodes})
        requirements = [(r.node, r.need) for r in requirements_from_report(rep)]
        items = []
        for k in range(rng.randint(1, 7)):
            covers = [r for r in requirements if rng.random() < 0.4]
            prior = [f"a{j}" for j in range(k) if rng.random() < 0.15]
            items.append(
                action(
                    f"a{k}",
                    covers,
                    cpu=rng.randint(1, 50),
                    human=rng.randint(0, 2),
                    requires=tuple(prior),
                )
            )
        acts = actions(*items)
        optimum = brute_force(rep, acts)
        exact = build_plan(rep, acts, strategy="exact")
        greedy = build_plan(rep, acts, strategy="greedy")
        if optimum is None:
            assert exact["full_suite_included"]
            continue
        assert exact["exact"]["optimal"] is True
        assert exact["covered"]
        assert (exact["cost"]["human_min"], exact["cost"]["cpu_ms"]) == optimum
        greedy_cost = (greedy["cost"]["human_min"], greedy["cost"]["cpu_ms"])
        assert greedy_cost >= optimum
        better += greedy_cost > optimum
    assert better > 0
