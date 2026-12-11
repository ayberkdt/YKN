"""Hand-written workflow templates and deterministic plans (ROADMAP P5.2).

Every packaged template must pass both the JSON Schema
(``schemas/workflow_template.schema.json``) and the hand-written graph rules;
broken variants (gate mismatch across an edge, double binding, a cycle, a
conversion that does not name what changes) must be rejected by the rules.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.catalog.query import QueryError
from ykn.catalog.workflows import (
    WorkflowTemplate,
    load_template,
    load_templates,
    plan_workflow,
    template_problems,
)
from ykn.resources import WORKFLOW_DIR, workflow_template_paths

ROOT = Path(__file__).resolve().parents[2]
jsonschema = pytest.importorskip("jsonschema")
SCHEMA = json.loads((ROOT / "schemas/workflow_template.schema.json").read_text("utf-8"))
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)
ORBIT = "orbit.covariance_frame_propagation"
UQ = "uq.calibration_to_quantity"


def _document(template_id: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((WORKFLOW_DIR / f"{template_id}.json").read_text("utf-8"))
    return data


def test_packaged_templates_are_valid_under_both_validators() -> None:
    paths = workflow_template_paths()
    assert [p.name for p in paths] == [f"{ORBIT}.json", f"{UQ}.json"]
    for path in paths:
        document = json.loads(path.read_text("utf-8"))
        assert [e.message for e in VALIDATOR.iter_errors(document)] == [], path.name
        assert template_problems(document) == [], path.name
    assert [t.template_id for t in load_templates()] == [ORBIT, UQ]


def _edge(document: dict[str, Any], to: str) -> dict[str, Any]:
    edge: dict[str, Any] = next(e for e in document["edges"] if e["to"] == to)
    return edge


def _frame_mismatch(d: dict[str, Any]) -> None:
    # Wire the RTN covariance straight into the ECI propagation.
    _edge(d, "propagate.covariance")["from"] = "input.state_covariance"
    d["steps"] = [s for s in d["steps"] if s["step_id"] != "to_eci"]
    d["edges"] = [e for e in d["edges"] if not e["to"].startswith("to_eci.")]


def _unit_mismatch(d: dict[str, Any]) -> None:
    d["inputs"][2]["unit"] = "km"


def _double_binding(d: dict[str, Any]) -> None:
    d["edges"].append({"from": "input.state_covariance", "to": "propagate.covariance"})


def _unbound(d: dict[str, Any]) -> None:
    d["edges"] = [e for e in d["edges"] if e["to"] != "propagate.jacobian"]


def _cycle(d: dict[str, Any]) -> None:
    d["steps"][0]["inputs"][1] = dict(d["steps"][1]["outputs"][0], name="rotation")
    d["steps"][0]["inputs"][1]["semantic"] = "covariance"
    d["steps"][0]["inputs"][1]["frame"] = "eci"
    _edge(d, "to_eci.rotation")["from"] = "propagate.covariance"


def _wrong_converts(d: dict[str, Any]) -> None:
    d["steps"][0]["converts"] = ["unit"]


def _conversion_in_operation(d: dict[str, Any]) -> None:
    d["steps"][1]["outputs"][0]["frame"] = "rtn"


def _dangling_output(d: dict[str, Any]) -> None:
    d["outputs"][0]["from"] = "propagate.nothing"


def _duplicate_step(d: dict[str, Any]) -> None:
    d["steps"].append(copy.deepcopy(d["steps"][1]))


def _unknown_step_in_edge(d: dict[str, Any]) -> None:
    _edge(d, "propagate.jacobian")["to"] = "ghost.jacobian"


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        (_frame_mismatch, "gate mismatch"),
        (_unit_mismatch, "gate mismatch"),
        (_double_binding, "bound"),
        (_unbound, "bound"),
        (_cycle, "cycle"),
        (_wrong_converts, "converts"),
        (_conversion_in_operation, "conversion"),
        (_dangling_output, "output"),
        (_duplicate_step, "defined twice"),
        (_unknown_step_in_edge, "ghost"),
    ],
)
def test_graph_rules_reject(change: Any, fragment: str) -> None:
    document = _document(ORBIT)
    change(document)
    problems = template_problems(document)
    assert any(fragment in p for p in problems), problems


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.pop("title"),
        lambda d: d.update(extra=1),
        lambda d: d["steps"][0].update(kind="magic"),
        lambda d: d["steps"][1].update(converts=["frame"]),
        lambda d: d["steps"][0].pop("converts"),
        lambda d: d.update(template_id="Bad Id"),
        lambda d: d["inputs"][0].update(semantic="Not Semantic"),
    ],
)
def test_shape_rules_agree_with_the_schema(change: Any) -> None:
    document = _document(ORBIT)
    change(document)
    assert template_problems(document) != []
    assert list(VALIDATOR.iter_errors(document)) != []


def test_load_template_rejects_bad_files(tmp_path: Path) -> None:
    good = _document(ORBIT)
    wrong_name = tmp_path / "other.json"
    wrong_name.write_text(json.dumps(good), encoding="utf-8")
    with pytest.raises(SchemaError):
        load_template(wrong_name)
    duplicate = tmp_path / f"{ORBIT}.json"
    duplicate.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(SchemaError):
        load_template(duplicate)
    broken = copy.deepcopy(good)
    _cycle(broken)
    duplicate.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(SchemaError):
        load_template(duplicate)


def _entry(method_id: str, operation: str, frame: str, conditions: list[Any]) -> dict[str, Any]:
    port = {"semantic": "covariance", "shape": ["n", "n"], "unit": None, "frame": frame}
    return {
        "method_id": method_id,
        "operation": operation,
        "complete": False,
        "missing": [],
        "problems": [],
        "location": None,
        "spec": {
            "conditions": conditions,
            "capabilities": {},
            "inputs": [
                dict(port, name="covariance"),
                {"name": "jacobian", "semantic": "linear_map", "unit": None, "frame": frame},
            ],
            "outputs": [dict(port, name="covariance")],
        },
    }


def _catalog() -> Catalog:
    analytic = {"id": "A.linear", "kind": "analytic", "description": "linear", "checker": None}
    methods = [
        _entry("m.prop.eci", "uq.covariance.propagate", "eci", [analytic]),
        _entry("m.prop.rtn", "uq.covariance.propagate", "rtn", []),
        _entry("m.rotate", "frame.covariance.rotate", "eci", []),
    ]
    methods[2]["spec"]["inputs"] = [
        {"name": "covariance", "semantic": "covariance", "unit": None, "frame": "rtn"},
        {"name": "rotation", "semantic": "frame.rotation", "unit": None, "frame": None},
    ]
    return Catalog({"digest": "sha256:" + "a" * 64, "methods": methods}, "<memory>")


def _orbit() -> WorkflowTemplate:
    return next(t for t in load_templates() if t.template_id == ORBIT)


def test_plan_without_catalog_is_blocked_and_runs_nothing() -> None:
    plan = plan_workflow(_orbit(), None)
    assert plan["status"] == "blocked"
    assert plan["executed"] is False
    assert all(s["executed"] is False for s in plan["steps"])
    assert all(s["status"] == "blocked" for s in plan["steps"])


def test_plan_with_catalog_and_known_answers() -> None:
    catalog = _catalog()
    plan = plan_workflow(_orbit(), catalog)
    assert plan == plan_workflow(_orbit(), catalog)  # deterministic
    steps = {s["step_id"]: s for s in plan["steps"]}
    assert steps["to_eci"]["candidates"][0]["method_id"] == "m.rotate"
    assert steps["to_eci"]["status"] == "needs_assessment"  # template assumption unknown
    propagate = steps["propagate"]
    assert [c["method_id"] for c in propagate["candidates"]] == ["m.prop.eci", "m.prop.rtn"]
    assert propagate["candidates"][1]["status"] == "incompatible"  # frame differs
    assert propagate["status"] == "needs_assessment"
    node_ids = {n["node_id"] for n in plan["assessment_nodes"]}
    assert node_ids == {"to_eci:A.rotation_epoch_matches", "propagate:A.linear"}
    assert plan["status"] == "needs_assessment"

    known = {"A.rotation_epoch_matches": "pass", "A.linear": "pass"}
    ready = plan_workflow(_orbit(), catalog, known=known)
    assert ready["status"] == "ready"
    assert ready["assessment_nodes"] == []

    failed = plan_workflow(_orbit(), catalog, known={"A.rotation_epoch_matches": "fail"})
    assert failed["status"] == "blocked"
    with pytest.raises(QueryError):
        plan_workflow(_orbit(), catalog, candidates_per_step=0)


def test_assessment_steps_need_review() -> None:
    uq = next(t for t in load_templates() if t.template_id == UQ)
    plan = plan_workflow(uq, None)
    step = next(s for s in plan["steps"] if s["kind"] == "assessment")
    assert step["status"] == "needs_assessment"
    node = next(n for n in plan["assessment_nodes"] if n["step_id"] == step["step_id"])
    assert node["assessment"] == "expert_review"
