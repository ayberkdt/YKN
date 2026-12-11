"""P7 schemas: examples, invalid examples and agreement with the hand-written validators."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn.experimental.cli import outcomes_problems
from ykn.experimental.events import event_problems, parse_events
from ykn.experimental.graph import graph_problems, load_graph
from ykn.experimental.impact import analyze_impact
from ykn.experimental.plan import actions_problems, assess_execution, build_plan, parse_actions

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schemas" / "examples"
jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _registry() -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources += [(path.name, resource), (schema["$id"], resource)]
    return referencing.Registry().with_resources(resources)


REGISTRY = _registry()


def validator(name: str, pointer: str | None = None) -> Any:
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    if pointer is not None:
        schema = {"$ref": schema["$id"] + pointer}
    return jsonschema.Draft202012Validator(
        schema, registry=REGISTRY, format_checker=jsonschema.FormatChecker()
    )


def example(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def errors(name: str, document: Any, pointer: str | None = None) -> list[str]:
    return [e.message for e in validator(name, pointer).iter_errors(document)]


VALID = [
    ("change_events.schema.json", "change_events.example.json", None),
    ("revalidation_graph.schema.json", "revalidation_graph.example.json", None),
    ("revalidation_actions.schema.json", "revalidation_actions.example.json", None),
    ("impact_report.schema.json", "impact_report.example.json", None),
    ("revalidation_plan.schema.json", "revalidation_plan.example.json", None),
    (
        "revalidation_plan.schema.json",
        "revalidation_plan.outcomes.example.json",
        "#/$defs/outcomes",
    ),
    (
        "revalidation_plan.schema.json",
        "revalidation_plan.assessment.example.json",
        "#/$defs/assessment",
    ),
]
INVALID = [
    ("change_events.schema.json", "change_events.policy_with_target.invalid.json"),
    ("revalidation_graph.schema.json", "revalidation_graph.evidence_without_outcome.invalid.json"),
    ("revalidation_actions.schema.json", "revalidation_actions.two_full_suites.invalid.json"),
    ("impact_report.schema.json", "impact_report.unknown_without_needs.invalid.json"),
    (
        "revalidation_plan.schema.json",
        "revalidation_plan.uncovered_without_full_suite.invalid.json",
    ),
]


@pytest.mark.parametrize(("schema", "name", "pointer"), VALID)
def test_examples_validate(schema: str, name: str, pointer: str | None) -> None:
    assert errors(schema, example(name), pointer) == []


@pytest.mark.parametrize(("schema", "name"), INVALID)
def test_invalid_examples_are_rejected(schema: str, name: str) -> None:
    assert errors(schema, example(name)) != []


def test_every_p7_example_is_listed() -> None:
    prefixes = (
        "change_events.",
        "revalidation_graph.",
        "revalidation_actions.",
        "impact_report.",
        "revalidation_plan.",
    )
    listed = {n for _, n, _ in VALID} | {n for _, n in INVALID}
    present = {p.name for p in EXAMPLES.iterdir() if p.name.startswith(prefixes)}
    assert present == listed


def test_generated_examples_are_what_the_code_produces() -> None:
    """The report, plan and assessment examples are regenerated from the input examples."""
    graph = load_graph(example("revalidation_graph.example.json"))
    events = parse_events(example("change_events.example.json"))
    actions = parse_actions(example("revalidation_actions.example.json"))
    report = analyze_impact(graph, events)
    assert report == example("impact_report.example.json")
    plan = build_plan(report, actions, strategy="exact")
    assert plan == example("revalidation_plan.example.json")
    outcomes = example("revalidation_plan.outcomes.example.json")["outcomes"]
    assert assess_execution(plan, outcomes) == example("revalidation_plan.assessment.example.json")


# --- the hand-written validators agree with the schemas -------------------------------------


def _event_mutations() -> list[Any]:
    base = example("change_events.example.json")
    out: list[Any] = []

    def mutate(fn: Any) -> None:
        doc = copy.deepcopy(base)
        fn(doc)
        out.append(doc)

    mutate(lambda d: d.update(schema_version="2.0"))
    mutate(lambda d: d.update(extra=1))
    mutate(lambda d: d["events"][0].update(kind="code_edited"))
    mutate(lambda d: d["events"][0].update(target="dependency:numpy"))
    mutate(lambda d: d["events"][0].update(target="method"))
    mutate(lambda d: d["events"][0].update(target=None))
    mutate(lambda d: d["events"][0].pop("reason"))
    mutate(lambda d: d["events"][0].update(reason=""))
    mutate(lambda d: d["events"][0].update(old=""))
    mutate(lambda d: d["events"][0].update(old=None, new=None))
    mutate(lambda d: d["events"][0].update(scope={"backend": {"set": ["numpy"]}}))
    mutate(lambda d: d["events"][0].update(scope=[1]))
    mutate(lambda d: d["events"][0].update(extra=True))
    mutate(
        lambda d: d["events"][0].update(
            exclusions=[{"node": "claim:a.b#c", "basis": "scope_disjoint", "reason": "r"}]
        )
    )
    mutate(
        lambda d: d["events"][0].update(
            exclusions=[{"node": "claim:a.b#c", "basis": "trust_me", "reason": "r"}]
        )
    )
    mutate(lambda d: d["events"][0].update(exclusions=[{"node": "claim:a.b#c"}]))
    mutate(
        lambda d: d["events"].append(
            {
                "kind": "policy_changed",
                "target": None,
                "old": "development",
                "new": "release",
                "reason": "release",
            }
        )
    )
    mutate(
        lambda d: d["events"].append(
            {
                "kind": "evidence_revoked",
                "target": "evidence:EV-0000000000000001",
                "old": None,
                "new": None,
                "reason": "revoked",
            }
        )
    )
    mutate(
        lambda d: d["events"].append(
            {
                "kind": "note_revised",
                "target": "reference:REF-A",
                "old": "1",
                "new": "2",
                "reason": "r",
            }
        )
    )
    mutate(lambda d: d.update(events={}))
    return out


@pytest.mark.parametrize("document", _event_mutations())
def test_event_validator_agrees_with_the_schema(document: Any) -> None:
    by_schema = errors("change_events.schema.json", document) == []
    assert (event_problems(document) == []) == by_schema


def _graph_mutations() -> list[tuple[Any, bool]]:
    """(document, stricter): stricter marks documented rules the schema cannot express."""
    base = example("revalidation_graph.example.json")
    out: list[tuple[Any, bool]] = []

    def mutate(fn: Any, stricter: bool = False) -> None:
        doc = copy.deepcopy(base)
        fn(doc)
        out.append((doc, stricter))

    mutate(lambda d: None)
    mutate(lambda d: d.update(graph_complete="yes"))
    mutate(lambda d: d["nodes"][0].update(kind="paper"))
    mutate(lambda d: d["nodes"][0].pop("dependencies_complete"))
    mutate(lambda d: d["nodes"][0].update(evidence_kind="code_test"))
    mutate(lambda d: d["nodes"][0].update(requirement={"kind": "code_test"}))
    mutate(lambda d: d["edges"][0].update(certain=1))
    mutate(lambda d: d["edges"][0].update(relation="Uses"))
    mutate(lambda d: d["edges"][0].pop("relation"))
    mutate(lambda d: d.update(nodes=[*d["nodes"], d["nodes"][0]]), stricter=True)
    mutate(lambda d: d["nodes"][0].update(id="method:x.y"), stricter=True)
    mutate(lambda d: d["edges"][0].update(to="method:not.there"), stricter=True)
    mutate(lambda d: d["edges"][0].update(to=d["edges"][0]["from"]), stricter=True)
    mutate(lambda d: d.update(edges=[*d["edges"], d["edges"][0]]), stricter=True)
    for node in base["nodes"]:
        if node["kind"] == "evidence":
            idx = base["nodes"].index(node)
            mutate(lambda d, i=idx: d["nodes"][i].update(outcome="passed"))
            mutate(lambda d, i=idx: d["nodes"][i].update(applicability="fresh"))
            break
    for node in base["nodes"]:
        if node["kind"] == "claim":
            idx = base["nodes"].index(node)
            mutate(lambda d, i=idx: d["nodes"][i].update(requirement={"all_of": []}))
            mutate(lambda d, i=idx: d["nodes"][i].update(bound="yes"))
            mutate(lambda d, i=idx: d["nodes"][i].pop("requirement"))
            break
    return out


@pytest.mark.parametrize(("document", "stricter"), _graph_mutations())
def test_graph_validator_agrees_with_the_schema(document: Any, stricter: bool) -> None:
    by_schema = errors("revalidation_graph.schema.json", document) == []
    by_hand = graph_problems(document) == []
    if stricter:
        assert by_schema
        assert not by_hand
    else:
        assert by_hand == by_schema


def _action_mutations() -> list[tuple[Any, bool]]:
    base = example("revalidation_actions.example.json")
    out: list[tuple[Any, bool]] = []

    def mutate(fn: Any, stricter: bool = False) -> None:
        doc = copy.deepcopy(base)
        fn(doc)
        out.append((doc, stricter))

    mutate(lambda d: None)
    mutate(lambda d: d["actions"].pop(0))
    mutate(lambda d: d["actions"][1].update(kind="audit"))
    mutate(lambda d: d["actions"][1]["cost"].update(cpu_ms=-1))
    mutate(lambda d: d["actions"][1]["cost"].update(cpu_ms=1.5))
    mutate(lambda d: d["actions"][1]["cost"].pop("human_min"))
    mutate(lambda d: d["actions"][1]["covers"][0].update(need="sometimes"))
    mutate(lambda d: d["actions"][0]["covers"].append({"node": "claim:a.b#c", "need": "rerun"}))
    mutate(lambda d: d["actions"][1].update(requires="full_suite"))
    mutate(lambda d: d["actions"][1].update(requires=["full_suite"]))
    mutate(lambda d: d["actions"][1].update(requires=["nothing"]), stricter=True)
    mutate(lambda d: d["actions"][2].update(action_id=d["actions"][1]["action_id"]), stricter=True)
    mutate(
        lambda d: (
            d["actions"][1].update(requires=[d["actions"][2]["action_id"]]),
            d["actions"][2].update(requires=[d["actions"][1]["action_id"]]),
        ),
        stricter=True,
    )
    return out


@pytest.mark.parametrize(("document", "stricter"), _action_mutations())
def test_actions_validator_agrees_with_the_schema(document: Any, stricter: bool) -> None:
    by_schema = errors("revalidation_actions.schema.json", document) == []
    by_hand = actions_problems(document) == []
    if stricter:
        assert by_schema
        assert not by_hand
    else:
        assert by_hand == by_schema


@pytest.mark.parametrize(
    "document",
    [
        {"schema_version": "1.0", "outcomes": {"a": "pass", "b": "not_run"}},
        {"schema_version": "1.0", "outcomes": {"a": "green"}},
        {"schema_version": "1.0", "outcomes": {"": "pass"}},
        {"schema_version": "1.0", "outcomes": []},
        {"schema_version": "1.0"},
        {"schema_version": "1.0", "outcomes": {}, "extra": 1},
    ],
)
def test_outcomes_validator_agrees_with_the_schema(document: Any) -> None:
    by_schema = errors("revalidation_plan.schema.json", document, "#/$defs/outcomes") == []
    assert (outcomes_problems(document) == []) == by_schema
