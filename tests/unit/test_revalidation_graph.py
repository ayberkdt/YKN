"""P7.1 events and dependency graph: parsing, validation, reach and the builders."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn._core.errors import SchemaError
from ykn.evidence.records import content_id
from ykn.evidence.subject import subject_revision
from ykn.experimental.events import (
    MAX_EVENTS,
    ChangeEvent,
    event_problems,
    events_document,
    node_kind,
    parse_events,
)
from ykn.experimental.graph import GraphBuilder, graph_problems, load_graph
from ykn.memory.files import load_store

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schemas" / "examples"


def example(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def event(kind: str, target: str | None, old: str | None = "a", new: str | None = "b") -> Any:
    return {"kind": kind, "target": target, "old": old, "new": new, "reason": "because"}


# --- events -------------------------------------------------------------------------------


def test_events_round_trip() -> None:
    document = example("change_events.example.json")
    events = parse_events(document)
    again = events_document(events)
    assert parse_events(again) == events
    assert event_problems(again) == []


@pytest.mark.parametrize(
    ("kind", "effect"),
    [
        ("code_changed", "invalidate"),
        ("dependency_changed", "invalidate"),
        ("data_changed", "invalidate"),
        ("assumption_changed", "invalidate"),
        ("contract_changed", "invalidate"),
        ("equation_corrected", "review"),
        ("evidence_corrupted", "remove"),
        ("reference_retracted", "review"),
        ("reference_corrected", "review"),
        ("note_revised", "review"),
        ("evidence_revoked", "remove"),
        ("policy_changed", "policy"),
    ],
)
def test_effect_of_each_kind(kind: str, effect: str) -> None:
    targets = {
        "code_changed": "implementation:a.b",
        "contract_changed": "method:a.b",
        "dependency_changed": "dependency:numpy",
        "data_changed": "dataset:sha256:" + "0" * 64,
        "equation_corrected": "equation:REF-A/eq1",
        "evidence_corrupted": "evidence:EV-0000000000000001",
        "reference_retracted": "reference:REF-A",
        "reference_corrected": "reference:REF-A",
        "assumption_changed": "assumption:a.b",
        "note_revised": "note:a.b",
        "evidence_revoked": "evidence:EV-0000000000000001",
        "policy_changed": None,
    }
    old, new = ("a", "b") if kind not in {"reference_retracted"} else (None, None)
    (parsed,) = parse_events(
        {"schema_version": "1.0", "events": [event(kind, targets[kind], old, new)]}
    )
    assert parsed.effect == effect
    assert parsed.effective


def test_same_old_and_new_is_a_no_op_but_retraction_never_is() -> None:
    same = ChangeEvent("code_changed", "implementation:a.b", "x", "x", "comment only")
    assert not same.effective
    unknown = ChangeEvent("code_changed", "implementation:a.b", None, "x", "first seen")
    assert unknown.effective
    retracted = ChangeEvent("reference_retracted", "reference:REF-A", "x", "x", "retracted")
    assert retracted.effective


def test_event_kinds_must_name_matching_targets() -> None:
    bad = {"schema_version": "1.0", "events": [event("code_changed", "reference:REF-A")]}
    assert event_problems(bad)
    with pytest.raises(SchemaError):
        parse_events(bad)


def test_too_many_events_are_refused() -> None:
    one = event("code_changed", "implementation:a.b")
    assert event_problems({"schema_version": "1.0", "events": [one] * (MAX_EVENTS + 1)})


def test_node_kind() -> None:
    assert node_kind("claim:a.b#c") == "claim"
    assert node_kind("equation:REF-A/eq:1") == "equation"


# --- graph ---------------------------------------------------------------------------------


def small_graph(**changes: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema_version": "1.0",
        "graph_complete": True,
        "nodes": [
            {"id": "implementation:a.f", "kind": "implementation", "dependencies_complete": True},
            {"id": "method:a.f", "kind": "method", "dependencies_complete": True},
            {"id": "method:a.g", "kind": "method", "dependencies_complete": True},
            {"id": "output:RUN-1/x", "kind": "output", "dependencies_complete": True},
        ],
        "edges": [
            {
                "from": "implementation:a.f",
                "to": "method:a.f",
                "relation": "implements",
                "certain": True,
            },
            {"from": "method:a.f", "to": "method:a.g", "relation": "calls", "certain": False},
            {"from": "method:a.g", "to": "output:RUN-1/x", "relation": "computes", "certain": True},
        ],
    }
    document.update(changes)
    return document


def test_reach_marks_paths_through_uncertain_edges_as_possible() -> None:
    graph = load_graph(small_graph())
    reach = graph.reach(["implementation:a.f"])
    assert reach == {
        "implementation:a.f": False,
        "method:a.f": False,
        "method:a.g": True,
        "output:RUN-1/x": True,
    }
    certain = graph.reach(["implementation:a.f"], certain_only=True)
    assert set(certain) == {"implementation:a.f", "method:a.f"}
    blocked = graph.reach(["implementation:a.f"], blocked={"method:a.g"})
    assert "output:RUN-1/x" not in blocked


def test_incomplete_nodes_reach_their_dependents() -> None:
    document = small_graph()
    document["nodes"][2]["dependencies_complete"] = False
    graph = load_graph(document)
    assert graph.incomplete_reach() == {"method:a.g", "output:RUN-1/x"}
    assert graph.results() == ["output:RUN-1/x"]


def test_graph_digest_ignores_order() -> None:
    a = small_graph()
    b = copy.deepcopy(a)
    b["nodes"].reverse()
    b["edges"].reverse()
    assert load_graph(a).digest == load_graph(b).digest


def test_graph_problems_name_structural_defects() -> None:
    document = small_graph()
    document["edges"].append(
        {"from": "method:a.g", "to": "method:nowhere", "relation": "calls", "certain": True}
    )
    assert any("method:nowhere" in p for p in graph_problems(document))
    with pytest.raises(SchemaError):
        load_graph(document)


def test_builder_keeps_the_first_node_and_certainty_of_edges() -> None:
    builder = GraphBuilder()
    builder.add_node("method:a.f", complete=True)
    builder.add_node("method:a.f", complete=False)
    builder.add_node("method:a.g", complete=True)
    builder.add_edge("method:a.f", "method:a.g", "calls", certain=False)
    builder.add_edge("method:a.f", "method:a.g", "calls", certain=True)
    builder.add_edge("method:a.f", "method:a.f", "calls")
    document = builder.document()
    assert document["graph_complete"] is False
    assert [n["dependencies_complete"] for n in document["nodes"]] == [True, True]
    assert document["edges"] == [
        {"from": "method:a.f", "to": "method:a.g", "relation": "calls", "certain": True}
    ]


# --- builders from the layers below ------------------------------------------------------


def reissued(record: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """The record with ``changes`` and its content-derived id recomputed."""
    out = dict(record, **changes)
    out["evidence_id"] = content_id("EV-", out, "evidence_id")
    return out


def catalog_entry() -> dict[str, Any]:
    spec = example("method.example.json")
    spec["implementations"][0]["source_digest"] = "sha256:" + "a" * 64
    return {
        "method_id": spec["method_id"],
        "symbol": spec["implementations"][0]["symbol"],
        "location": "src/example/uq.py:10",
        "spec": spec,
    }


def test_catalog_and_evidence_builders() -> None:
    entry = catalog_entry()
    builder = GraphBuilder()
    revisions = builder.add_catalog([entry])
    assert revisions == {entry["method_id"]: subject_revision(entry)}
    record = example("evidence.pass.example.json")
    stale = reissued(record, subject_revision="sha256:" + "f" * 64)
    builder.add_evidence([record], revisions)
    graph = builder.build()
    method = f"method:{entry['method_id']}"
    assert graph.nodes[method]["dependencies_complete"] is False
    assert (f"implementation:{entry['symbol']}", True) in graph.dependencies[method]
    assert graph.nodes[f"implementation:{entry['symbol']}"]["file"] == "src/example/uq.py"
    claims = [n for n in graph.nodes if n.startswith("claim:")]
    assert claims
    assert all((method, True) in graph.dependencies[c] for c in claims)
    ev = f"evidence:{record['evidence_id']}"
    # The example record carries another subject revision: stale against this catalog.
    assert graph.nodes[ev]["applicability"] == "stale"
    assert ("dependency:numpy", True) in graph.dependencies[ev]
    claim = f"claim:{record['claim_id']}"
    if claim in graph.nodes:
        assert graph.evidence_of(claim) == [ev]

    fresh = GraphBuilder()
    rev = fresh.add_catalog([entry])
    current = reissued(record, subject_revision=rev[entry["method_id"]])
    fresh.add_evidence([current, stale], rev)
    nodes = fresh.build().nodes
    assert nodes[f"evidence:{current['evidence_id']}"]["applicability"] == "applicable"
    assert nodes[f"evidence:{stale['evidence_id']}"]["applicability"] == "stale"


def test_evidence_for_an_unlisted_claim_is_incomplete() -> None:
    builder = GraphBuilder()
    record = example("evidence.pass.example.json")
    builder.add_evidence([record], {})
    node = builder.build().nodes[f"evidence:{record['evidence_id']}"]
    assert node["applicability"] == "unknown"
    assert node["dependencies_complete"] is False


def test_run_builder_follows_lineage() -> None:
    run = example("trace_run.example.json")
    builder = GraphBuilder()
    outputs = builder.add_run(run)
    graph = builder.build()
    assert outputs == [
        f"output:{run['run_id']}/final_state",
        f"output:{run['run_id']}/initial_energy",
    ]
    for output in outputs:
        upstream = graph.dependencies[output]
        assert any(u.startswith(("method:", "dataset:", "reference:")) for u, _ in upstream)
    # The example's trace crosses an opaque boundary: at least one output is incomplete.
    assert any(not graph.nodes[o]["dependencies_complete"] for o in outputs)


def test_note_builder_reach_equals_note_dependents() -> None:
    store = load_store(ROOT / "examples" / "notes").store()
    builder = GraphBuilder(graph_complete=True)
    notes = builder.add_notes(store)
    graph = builder.build()
    assert notes == [f"note:{n}" for n in store.ids()]
    for name in store.ids():
        reached = {n.split(":", 1)[1] for n in graph.reach([f"note:{name}"])} - {name}
        reached = {n for n in reached if f"note:{n}" in graph.nodes}
        assert sorted(reached) == store.dependents(name), name
