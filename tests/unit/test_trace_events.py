"""Trace event, run and lineage report schemas and their hand-written validators (P4.1).

As in ``test_evidence_records.py``, the JSON schemas (run with ``jsonschema``)
and the hand-written checks of :mod:`ykn.tracing.events` see the same
examples and the same mutations and must give the same verdict. The places
where the hand-written validator is deliberately stricter, and the graph
rules a schema cannot express (dangling edge, double generation, cycle), are
tested separately.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn.tracing.events import (
    event_schema_problems,
    graph_problems,
    report_schema_problems,
    run_schema_problems,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schemas" / "examples"

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _load(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def _validator(name: str) -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


SCHEMAS: dict[str, tuple[Any, Callable[[object], list[Any]]]] = {
    "trace_event": (_validator("trace_event.schema.json"), event_schema_problems),
    "trace_run": (_validator("trace_run.schema.json"), run_schema_problems),
    "lineage_report": (_validator("lineage_report.schema.json"), report_schema_problems),
}


def _verdicts(kind: str, document: object) -> tuple[bool, bool]:
    validator, hand = SCHEMAS[kind]
    return not list(validator.iter_errors(document)), not hand(document)


VALID = [
    ("trace_event", "trace_event.input.example.json"),
    ("trace_event", "trace_event.operation.example.json"),
    ("trace_event", "trace_event.boundary.example.json"),
    ("trace_event", "trace_event.output.example.json"),
    ("trace_run", "trace_run.example.json"),
    ("lineage_report", "lineage_report.example.json"),
]
INVALID = [
    ("trace_event", "trace_event.error_with_outputs.invalid.json"),
    ("trace_event", "trace_event.sensitive_with_digest.invalid.json"),
    ("trace_run", "trace_run.unknown_status.invalid.json"),
    ("lineage_report", "lineage_report.complete_with_unknown.invalid.json"),
]


@pytest.mark.parametrize(("kind", "name"), VALID)
def test_valid_examples_are_accepted_by_both(kind: str, name: str) -> None:
    assert _verdicts(kind, _load(name)) == (True, True)


@pytest.mark.parametrize(("kind", "name"), INVALID)
def test_invalid_examples_are_rejected_by_both(kind: str, name: str) -> None:
    assert _verdicts(kind, _load(name)) == (False, False)


def test_every_trace_example_is_listed() -> None:
    listed = {name for _, name in VALID + INVALID}
    on_disk = {
        p.name
        for p in EXAMPLES.glob("*.json")
        if p.name.startswith(("trace_event.", "trace_run.", "lineage_report."))
    }
    assert on_disk == listed


def test_example_run_passes_the_graph_rules() -> None:
    assert graph_problems(_load("trace_run.example.json")) == []


# --- mutations: both validators must agree -----------------------------------------------


def _set(path: tuple[Any, ...], value: Any) -> Callable[[Any], None]:
    def apply(doc: Any) -> None:
        target = doc
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return apply


def _drop(path: tuple[Any, ...]) -> Callable[[Any], None]:
    def apply(doc: Any) -> None:
        target = doc
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return apply


MUTATIONS: list[tuple[str, str, Callable[[Any], None]]] = [
    ("trace_event", "trace_event.input.example.json", _set(("kind",), "inputs")),
    ("trace_event", "trace_event.input.example.json", _set(("seq",), -1)),
    ("trace_event", "trace_event.input.example.json", _set(("seq",), True)),
    ("trace_event", "trace_event.input.example.json", _set(("event_id",), "TE-1")),
    ("trace_event", "trace_event.input.example.json", _set(("parent",), "TV-000001")),
    ("trace_event", "trace_event.input.example.json", _set(("control",), ["TV-000001"] * 2)),
    ("trace_event", "trace_event.input.example.json", _set(("value", "semantic"), "Orbit")),
    ("trace_event", "trace_event.input.example.json", _set(("value", "semantic"), None)),
    ("trace_event", "trace_event.input.example.json", _set(("value", "type"), "")),
    ("trace_event", "trace_event.input.example.json", _set(("value", "digest"), "sha256:00")),
    ("trace_event", "trace_event.input.example.json", _set(("value", "raw"), {"json": [1]})),
    ("trace_event", "trace_event.input.example.json", _set(("value", "raw"), {"xml": 1})),
    ("trace_event", "trace_event.input.example.json", _set(("value", "raw"), [1])),
    ("trace_event", "trace_event.input.example.json", _set(("value", "extra"), 1)),
    ("trace_event", "trace_event.input.example.json", _drop(("value", "sensitive"))),
    ("trace_event", "trace_event.input.example.json", _set(("extra",), 1)),
    ("trace_event", "trace_event.input.example.json", _drop(("control",))),
    ("trace_event", "trace_event.operation.example.json", _set(("method_id",), "orbit")),
    ("trace_event", "trace_event.operation.example.json", _set(("catalog_status",), "pure")),
    ("trace_event", "trace_event.operation.example.json", _set(("implementation",), None)),
    ("trace_event", "trace_event.operation.example.json", _set(("implementation", "x"), 1)),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("citations", 0, "reference_id"), "JCGM"),
    ),
    ("trace_event", "trace_event.operation.example.json", _set(("citations",), [])),
    ("trace_event", "trace_event.operation.example.json", _set(("status",), "failed")),
    ("trace_event", "trace_event.operation.example.json", _set(("inputs",), ["TV-000001"] * 2)),
    ("trace_event", "trace_event.operation.example.json", _set(("control",), ["TV-000001"] * 2)),
    ("trace_event", "trace_event.operation.example.json", _set(("params", "names"), ["9x"])),
    ("trace_event", "trace_event.operation.example.json", _set(("params", "digest"), None)),
    ("trace_event", "trace_event.operation.example.json", _set(("checks",), {"C.x": "passed"})),
    ("trace_event", "trace_event.operation.example.json", _set(("checks",), {"X.x": "pass"})),
    ("trace_event", "trace_event.operation.example.json", _set(("checks",), {})),
    ("trace_event", "trace_event.operation.example.json", _set(("opaque",), "yes")),
    ("trace_event", "trace_event.operation.example.json", _set(("unknown_dependencies",), [""])),
    ("trace_event", "trace_event.operation.example.json", _set(("outputs", 0, "name"), "Final")),
    ("trace_event", "trace_event.operation.example.json", _set(("outputs", 0, "name"), "final")),
    ("trace_event", "trace_event.operation.example.json", _drop(("outputs", 0, "depends_on"))),
    ("trace_event", "trace_event.operation.example.json", _set(("error",), {"type": "X"})),
    ("trace_event", "trace_event.operation.example.json", _set(("started_at",), None)),
    ("trace_event", "trace_event.operation.example.json", _set(("status",), "interrupted")),
    ("trace_event", "trace_event.boundary.example.json", _set(("boundary",), "mutation")),
    ("trace_event", "trace_event.boundary.example.json", _set(("operation",), None)),
    ("trace_event", "trace_event.boundary.example.json", _set(("operation",), "TV-000001")),
    ("trace_event", "trace_event.boundary.example.json", _set(("detail",), "")),
    ("trace_event", "trace_event.boundary.example.json", _set(("values",), [])),
    ("trace_event", "trace_event.output.example.json", _set(("name",), "2nd")),
    ("trace_event", "trace_event.output.example.json", _set(("value_id",), "TE-000001")),
    ("trace_event", "trace_event.output.example.json", _drop(("parent",))),
    ("trace_run", "trace_run.example.json", _set(("run_id",), "RUN-1")),
    ("trace_run", "trace_run.example.json", _set(("truncated",), 0)),
    ("trace_run", "trace_run.example.json", _set(("status",), "open")),
    ("trace_run", "trace_run.example.json", _set(("catalog_digest",), None)),
    ("trace_run", "trace_run.example.json", _set(("catalog_digest",), "md5:00")),
    ("trace_run", "trace_run.example.json", _set(("producer",), "")),
    ("trace_run", "trace_run.example.json", _set(("limitations",), [""])),
    ("trace_run", "trace_run.example.json", _set(("events", 0, "kind"), "nothing")),
    ("trace_run", "trace_run.example.json", _set(("events",), [])),
    ("trace_run", "trace_run.example.json", _drop(("label",))),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["a.b", "a.c"], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [], "complete": False}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["a.b"]}),
    ),
    ("trace_event", "trace_event.operation.example.json", _set(("executed",), {"complete": True})),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["a.b"], "complete": "yes"}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["a.b"], "complete": 1}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": "a.b", "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [1], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [""], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["a.b", "a.b"], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["x" * 301], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": ["x" * 300], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [f"m.f{i}" for i in range(65537)], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [f"m.f{i}" for i in range(65536)], "complete": True}),
    ),
    (
        "trace_event",
        "trace_event.operation.example.json",
        _set(("executed",), {"functions": [], "complete": True, "extra": 1}),
    ),
    ("trace_event", "trace_event.operation.example.json", _set(("executed",), None)),
    ("trace_event", "trace_event.operation.example.json", _set(("executed",), [])),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["a.b", "a.c"], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": [], "complete": False}),
    ),
    ("trace_run", "trace_run.example.json", _set(("executed_outside",), {"functions": ["a.b"]})),
    ("trace_run", "trace_run.example.json", _set(("executed_outside",), {"complete": True})),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["a.b"], "complete": "yes"}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["a.b"], "complete": 1}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": "a.b", "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": [1], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": [""], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["a.b", "a.b"], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["x" * 301], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": ["x" * 300], "complete": True}),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(
            ("executed_outside",),
            {"functions": [f"m.f{i}" for i in range(65537)], "complete": True},
        ),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(
            ("executed_outside",),
            {"functions": [f"m.f{i}" for i in range(65536)], "complete": True},
        ),
    ),
    (
        "trace_run",
        "trace_run.example.json",
        _set(("executed_outside",), {"functions": [], "complete": True, "extra": 1}),
    ),
    ("trace_run", "trace_run.example.json", _set(("executed_outside",), None)),
    ("trace_run", "trace_run.example.json", _set(("executed_outside",), [])),
    ("lineage_report", "lineage_report.example.json", _set(("lineage_scope",), "all")),
    ("lineage_report", "lineage_report.example.json", _set(("lineage_scope",), "executed")),
    ("lineage_report", "lineage_report.example.json", _set(("reasons",), [])),
    ("lineage_report", "lineage_report.example.json", _set(("unknown_dependencies",), [])),
    ("lineage_report", "lineage_report.example.json", _set(("diagnostics", 0, "code"), "SE4001")),
    ("lineage_report", "lineage_report.example.json", _set(("reason",), None)),
    ("lineage_report", "lineage_report.example.json", _set(("known_sources",), ["JCGM"])),
    ("lineage_report", "lineage_report.example.json", _set(("methods",), ["a.b", "a.b"])),
    ("lineage_report", "lineage_report.example.json", _set(("output",), None)),
    ("lineage_report", "lineage_report.example.json", _set(("inputs", 0, "x"), 1)),
    ("lineage_report", "lineage_report.example.json", _drop(("citations", 0, "locator"))),
]


@pytest.mark.parametrize(("kind", "name", "mutate"), MUTATIONS)
def test_validators_agree_on_mutations(kind: str, name: str, mutate: Callable[[Any], None]) -> None:
    document = copy.deepcopy(_load(name))
    mutate(document)
    schema_ok, hand_ok = _verdicts(kind, document)
    assert schema_ok == hand_ok


def test_mutations_include_both_verdicts() -> None:
    outcomes = set()
    for kind, name, mutate in MUTATIONS:
        document = copy.deepcopy(_load(name))
        mutate(document)
        outcomes.add(_verdicts(kind, document)[1])
    assert outcomes == {True, False}


# --- deliberately stricter places ----------------------------------------------------------


@pytest.mark.parametrize("stamp", ["2026-12-11", "2026-02-30T10:00:00Z", "2026-12-11T10:00:00"])
def test_hand_written_validator_checks_date_times(stamp: str) -> None:
    document = copy.deepcopy(_load("trace_event.operation.example.json"))
    document["started_at"] = stamp
    schema_ok, hand_ok = _verdicts("trace_event", document)
    assert schema_ok
    assert not hand_ok


def test_hand_written_validator_refuses_float_integers() -> None:
    document = copy.deepcopy(_load("trace_event.input.example.json"))
    document["seq"] = 0.0
    assert event_schema_problems(document) != []


# --- graph rules ---------------------------------------------------------------------------


def _run() -> dict[str, Any]:
    return copy.deepcopy(_load("trace_run.example.json"))


def _messages(document: dict[str, Any]) -> str:
    assert run_schema_problems(document) == []
    return "; ".join(str(p) for p in graph_problems(document))


def test_graph_rejects_a_dangling_edge() -> None:
    document = _run()
    document["events"][2]["inputs"][0] = "TV-000099"
    assert "dangling edge: TV-000099" in _messages(document)


def test_graph_rejects_double_generation() -> None:
    document = _run()
    document["events"][1]["value"]["value_id"] = "TV-000001"
    assert "TV-000001 is generated twice" in _messages(document)


def test_graph_rejects_a_cycle() -> None:
    document = _run()
    # Two operations that each depend on the other's output.
    first, second = document["events"][2], document["events"][3]
    first["inputs"] = [second["outputs"][0]["value_id"]]
    first["outputs"][0]["depends_on"] = list(first["inputs"])
    second["inputs"] = [first["outputs"][0]["value_id"]]
    second["outputs"][0]["depends_on"] = list(second["inputs"])
    found = _messages(document)
    assert "cycle through" in found
    assert "forward reference" in found


def test_graph_rejects_a_self_loop() -> None:
    document = _run()
    op = document["events"][2]
    op["inputs"] = [op["outputs"][0]["value_id"]]
    op["outputs"][0]["depends_on"] = list(op["inputs"])
    assert "cycle through TV-000003" in _messages(document)


def test_graph_rejects_out_of_order_and_misnumbered_events() -> None:
    document = _run()
    document["events"][1]["seq"] = 5
    document["events"][2]["event_id"] = "TE-000009"
    found = _messages(document)
    assert "$.events[1].seq: expected 1" in found
    assert "$.events[2].event_id: expected TE-000002" in found


def test_graph_rejects_dependencies_outside_the_inputs() -> None:
    document = _run()
    document["events"][3]["outputs"][0]["depends_on"] = ["TV-000003"]
    assert "not inputs of the operation" in _messages(document)


def test_graph_rejects_a_bad_parent_and_duplicate_outputs() -> None:
    document = _run()
    document["events"][0]["parent"] = "TE-000001"  # an input event, not an operation
    document["events"][1]["parent"] = "TE-000000"
    outputs = [e for e in document["events"] if e["kind"] == "output"]
    outputs[1]["name"] = outputs[0]["name"]
    found = _messages(document)
    assert "TE-000001 is not an operation event" in found
    assert "declared twice" in found


def test_graph_rejects_a_parent_that_ended_first() -> None:
    document = _run()
    later = document["events"][-1]
    later["parent"] = "TE-000002"
    assert "did not end after its child" in _messages(document)
