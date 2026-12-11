"""P7.1 conservative impact analysis: every change kind, unknown edges and the two profiles."""

from __future__ import annotations

import copy
import random
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn._core.enums import Impact
from ykn.experimental.events import ChangeEvent, Exclusion, parse_events
from ykn.experimental.graph import DependencyGraph, load_graph
from ykn.experimental.impact import NO_RECOMPUTATION, analyze_impact, needs_revalidation

ROOT = Path(__file__).resolve().parents[2]
P = "method:example.orbit.propagate"
IMPL = "implementation:example.orbit.propagate"
EQ = "equation:REF-EXAMPLE-ORBIT/eq3"
REF = "reference:REF-EXAMPLE-ORBIT"
ASSUME = "assumption:example.orbit.point_mass"
C_IMPL = "claim:example.orbit.propagate#implementation"
C_ID = "claim:example.orbit.propagate#identity"
C_ACC = "claim:example.orbit.propagate#accuracy"
C_EN = "claim:example.orbit.energy#implementation"
OUT = "output:RUN-0000000000000001/final_state"
OUT_E = "output:RUN-0000000000000001/initial_energy"


def example_document() -> dict[str, Any]:
    text = (ROOT / "schemas" / "examples" / "revalidation_graph.example.json").read_text()
    document = loads_strict(text)
    assert isinstance(document, dict)
    return document


def example_graph(**node_changes: dict[str, Any]) -> DependencyGraph:
    document = example_document()
    for node in document["nodes"]:
        node.update(node_changes.get(node["id"], {}))
    return load_graph(document)


def complete_graph() -> DependencyGraph:
    """The example with the energy output's lineage declared complete."""
    return example_graph(**{OUT_E: {"dependencies_complete": True}})


def run(
    graph: DependencyGraph,
    *events: ChangeEvent,
    certified: bool = False,
) -> dict[str, dict[str, Any]]:
    report = analyze_impact(graph, list(events), certified=certified)
    return {r["node"]: r for r in report["results"]}


def change(kind: str, target: str | None, **extra: Any) -> ChangeEvent:
    old, new = extra.pop("old", "v1"), extra.pop("new", "v2")
    return ChangeEvent(kind, target, old, new, "test change", **extra)


def status(results: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {k: v["status"] for k, v in results.items()}


# --- the example of provenance/07_revalidation.md -----------------------------------------


def test_code_change_follows_the_design_example() -> None:
    results = run(complete_graph(), change("code_changed", IMPL))
    assert status(results) == {
        C_EN: "unaffected",
        C_ACC: "stale_evidence",
        C_ID: "supported",
        C_IMPL: "stale_evidence",
        OUT: "stale_evidence",
        OUT_E: "unaffected",
    }
    assert results[C_IMPL]["needs"] == ["rerun"]
    # The identity claim keeps an independent derivation the change does not reach.
    assert results[C_ID]["needs"] == []
    assert results[C_ID]["support_after"] == "supported"
    assert results[C_ACC]["bound_effect"] == "unknown"
    assert "rerun" in results[C_ACC]["needs"]


def test_incomplete_lineage_is_unknown_never_unaffected() -> None:
    results = run(example_graph(), change("code_changed", IMPL))
    assert results[OUT_E]["status"] == "unknown"
    assert results[OUT_E]["needs"] == ["full_suite"]


def test_no_effective_event_changes_nothing() -> None:
    same = ChangeEvent("code_changed", IMPL, "sha256:a", "sha256:a", "comment only")
    report = analyze_impact(example_graph(), [same])
    assert {r["status"] for r in report["results"]} == {"unaffected"}
    assert report["full_suite_required"] is False
    assert report["events"][0]["effective"] is False
    assert analyze_impact(example_graph(), [])["counts"]["unaffected"] == 6


# --- each kind of change --------------------------------------------------------------------


def test_dependency_change_reaches_both_methods() -> None:
    results = run(complete_graph(), change("dependency_changed", "dependency:numpy"))
    assert results[C_EN]["status"] == "stale_evidence"
    assert results[C_IMPL]["status"] == "stale_evidence"
    assert results[OUT_E]["status"] == "stale_evidence"


def test_retracted_reference_needs_review_not_rerun() -> None:
    event = change("reference_retracted", REF, old=None, new=None)
    results = run(complete_graph(), event)
    for node in (C_IMPL, C_ACC, OUT):
        assert results[node]["status"] == "review_required"
        assert results[node]["needs"] == ["review"]
    assert results[C_EN]["status"] == "unaffected"


def test_corrected_equation_invalidates_only_its_review() -> None:
    results = run(complete_graph(), change("equation_corrected", EQ))
    acc = results[C_ACC]
    # The equation-to-code review turns stale; the numerical test does not.
    assert acc["status"] == "stale_evidence"
    assert acc["needs"] == ["review"]
    assert any("EV-0000000000000004: stale" in r for r in acc["reasons"])
    assert not any("EV-0000000000000003" in r for r in acc["reasons"])
    assert results[C_EN]["status"] == "unaffected"


def test_changed_assumption_invalidates_the_derivation() -> None:
    results = run(complete_graph(), change("assumption_changed", ASSUME))
    identity = results[C_ID]
    # The code test still supports the identity claim (any_of).
    assert identity["status"] == "supported"
    assert identity["support_before"] == identity["support_after"] == "supported"
    assert results[C_IMPL]["status"] == "unaffected"


def test_revoked_evidence_no_longer_counts() -> None:
    event = change("evidence_revoked", "evidence:EV-0000000000000005", old=None, new=None)
    results = run(complete_graph(), event)
    energy = results[C_EN]
    assert energy["status"] == "unsupported"
    assert energy["needs"] == ["new_evidence"]
    assert energy["support_before"] == "supported"
    assert results[C_IMPL]["status"] == "unaffected"


def test_corrupted_evidence_no_longer_counts() -> None:
    event = change("evidence_corrupted", "evidence:EV-0000000000000001", old=None, new=None)
    results = run(complete_graph(), event)
    assert results[C_IMPL]["status"] == "unsupported"
    assert results[C_ID]["status"] == "supported"


def test_policy_change_reviews_every_claim() -> None:
    results = run(complete_graph(), change("policy_changed", None))
    for node in (C_IMPL, C_ID, C_ACC, C_EN):
        assert results[node]["status"] == "review_required"
    assert results[OUT]["status"] == "unaffected"


def test_contradicting_record_is_violated() -> None:
    graph = complete_graph()
    document = copy.deepcopy(dict(graph.document))
    for node in document["nodes"]:
        if node["id"] == "evidence:EV-0000000000000005":
            node["outcome"] = "fail"
    results = run(load_graph(document), change("policy_changed", None))
    assert results[C_EN]["status"] == "violated"
    assert "review" in results[C_EN]["needs"]
    # A change that makes the failing record stale leaves no applicable failure.
    results = run(load_graph(document), change("dependency_changed", "dependency:numpy"))
    assert results[C_EN]["status"] == "unsupported"


def test_target_missing_from_the_graph_makes_everything_unknown() -> None:
    report = analyze_impact(complete_graph(), [change("code_changed", "implementation:x.y")])
    assert {r["status"] for r in report["results"]} == {"unknown"}
    assert report["full_suite_required"] is True
    assert report["events"][0]["in_graph"] is False


def test_incomplete_graph_never_says_unaffected() -> None:
    document = copy.deepcopy(dict(complete_graph().document))
    document["graph_complete"] = False
    report = analyze_impact(load_graph(document), [change("code_changed", IMPL)])
    assert "unaffected" not in {r["status"] for r in report["results"]}
    assert report["full_suite_required"] is True
    assert any("graph_complete" in r for r in report["full_suite_reasons"])


def test_review_only_change_does_not_force_the_full_suite() -> None:
    report = analyze_impact(example_graph(), [change("reference_corrected", REF)])
    unknown = [r for r in report["results"] if r["status"] == "unknown"]
    assert unknown
    assert all(r["needs"] == ["review"] for r in unknown)
    assert report["full_suite_required"] is False


# --- exclusions and the two profiles -------------------------------------------------------


def excluded() -> ChangeEvent:
    return change(
        "code_changed",
        IMPL,
        exclusions=(Exclusion(OUT, "scope_disjoint", "output uses the other branch"),),
    )


def test_exclusions_drop_candidates_in_the_development_profile() -> None:
    results = run(complete_graph(), excluded())
    assert results[OUT]["status"] == "unaffected"


def test_certified_profile_ignores_exclusions() -> None:
    report = analyze_impact(complete_graph(), [excluded()], certified=True)
    results = {r["node"]: r for r in report["results"]}
    assert results[OUT]["status"] == "stale_evidence"
    assert any("exclusion" in item for item in report["limitations"])
    assert report["certified_profile"] is True


# --- unknown edges ------------------------------------------------------------------------


def uncertain_graph(certain: bool) -> DependencyGraph:
    return load_graph(
        {
            "schema_version": "1.0",
            "graph_complete": True,
            "nodes": [
                {
                    "id": "implementation:a.f",
                    "kind": "implementation",
                    "dependencies_complete": True,
                },
                {"id": "method:a.f", "kind": "method", "dependencies_complete": True},
                {"id": "output:RUN-1/x", "kind": "output", "dependencies_complete": True},
            ],
            "edges": [
                {
                    "from": "implementation:a.f",
                    "to": "method:a.f",
                    "relation": "implements",
                    "certain": True,
                },
                {
                    "from": "method:a.f",
                    "to": "output:RUN-1/x",
                    "relation": "may_compute",
                    "certain": certain,
                },
            ],
        }
    )


@pytest.mark.parametrize("certain", [True, False])
def test_an_uncertain_edge_counts_as_a_path(certain: bool) -> None:
    results = run(uncertain_graph(certain), change("code_changed", "implementation:a.f"))
    out = results["output:RUN-1/x"]
    assert out["status"] == "stale_evidence"
    assert out["possible"] is (not certain)


def test_reports_are_deterministic() -> None:
    events = [change("code_changed", IMPL), change("reference_corrected", REF)]
    first = analyze_impact(example_graph(), events)
    second = analyze_impact(example_graph(), list(reversed(events))[::-1])
    assert first == second


def test_needs_revalidation() -> None:
    assert {Impact.UNAFFECTED.value, Impact.SUPPORTED.value} == NO_RECOMPUTATION
    assert not needs_revalidation({"status": "unaffected"})
    assert not needs_revalidation({"status": "supported"})
    assert needs_revalidation({"status": "unknown"})


# --- the conservative property on random graphs ------------------------------------------


KINDS = ["implementation", "method", "dataset", "dependency", "output"]
CHANGES = {
    "implementation": "code_changed",
    "method": "contract_changed",
    "dataset": "data_changed",
    "dependency": "dependency_changed",
}


def random_graph(rng: random.Random) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    for i in range(rng.randint(3, 14)):
        kind = rng.choice(KINDS)
        nodes.append(
            {
                "id": f"{kind}:n{i}" if kind != "output" else f"output:RUN-1/n{i}",
                "kind": kind,
                "dependencies_complete": rng.random() > 0.15,
            }
        )
    edges = []
    for a in range(len(nodes)):
        for b in range(a + 1, len(nodes)):
            if nodes[a]["kind"] != "output" and rng.random() < 0.25:
                edges.append(
                    {
                        "from": nodes[a]["id"],
                        "to": nodes[b]["id"],
                        "relation": "uses",
                        "certain": rng.random() > 0.3,
                    }
                )
    return {
        "schema_version": "1.0",
        "graph_complete": rng.random() > 0.1,
        "nodes": nodes,
        "edges": edges,
    }


def test_certified_unaffected_means_no_path_and_nothing_incomplete() -> None:
    rng = random.Random(7)
    checked = 0
    for _ in range(300):
        graph = load_graph(random_graph(rng))
        sources = [n for n in graph.nodes if graph.kind(n) in CHANGES]
        if not sources:
            continue
        targets = rng.sample(sources, k=min(len(sources), rng.randint(1, 2)))
        events = []
        for t in targets:
            others = [n for n in graph.nodes if n != t]
            exclusions = tuple(
                Exclusion(n, "irrelevant_dependency", "claimed") for n in rng.sample(others, 1)
            )
            events.append(change(CHANGES[graph.kind(t)], t, exclusions=exclusions))
        report = analyze_impact(graph, events, certified=True)
        reached = set().union(*(graph.reach([t]) for t in targets))
        incomplete = graph.incomplete_reach()
        for result in report["results"]:
            if result["status"] == "unaffected":
                checked += 1
                assert graph.complete
                assert result["node"] not in reached
                assert result["node"] not in incomplete
    assert checked > 50


def test_parse_events_and_exclusions_reach_the_analysis() -> None:
    document = {
        "schema_version": "1.0",
        "events": [
            {
                "kind": "code_changed",
                "target": IMPL,
                "old": "a",
                "new": "b",
                "reason": "r",
                "exclusions": [{"node": OUT, "basis": "scope_disjoint", "reason": "branch"}],
            }
        ],
    }
    events = parse_events(document)
    assert run(complete_graph(), *events)[OUT]["status"] == "unaffected"
    assert run(complete_graph(), *events, certified=True)[OUT]["status"] == "stale_evidence"
