"""Hand-written workflow templates: validation and a deterministic plan (ROADMAP P5.2).

Specification: agents/01_discovery.md (semantic workflow plan). Operations
form a graph through typed gates (``semantic``, ``unit``, ``frame``). The
first version uses hand-written templates stored as package data under
``ykn/resources/workflows/``; typed graph search is later work.

Rules enforced here, all static and deterministic:

* gates are joined only by exact match of ``semantic``, ``unit`` and
  ``frame``; a change of unit, frame or semantic happens only inside an
  explicit ``conversion`` step whose ``converts`` list names what changes,
  and an ``operation`` step may not return a quantity of an input's
  semantic in another unit or frame;
* an incompatible unit or frame on an edge stops the plan (the template is
  invalid and the plan is ``blocked``);
* every step input is bound exactly once, the graph is acyclic and every
  template output names a step output;
* an unknown assumption adds an assessment node; no step is ever run
  (``executed`` is always ``false``), and no recursion or search is done.

The format is ``schemas/workflow_template.schema.json``; :func:`template_problems`
is the hand-written equivalent kept in agreement by tests.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.enums import Check, Match, PlanStatus, WorkflowStep
from ykn._core.errors import SchemaError
from ykn._core.identifiers import IdKind, is_valid
from ykn.catalog.build import Catalog
from ykn.catalog.query import MAX_LIMIT, QueryError, classify
from ykn.catalog.questions import ASSESSMENT_OF_KIND, parse_known
from ykn.contracts.logic import all_of
from ykn.resources import workflow_template_paths

__all__ = [
    "DEFAULT_CANDIDATES_PER_STEP",
    "MAX_TEMPLATE_BYTES",
    "TEMPLATE_SCHEMA_VERSION",
    "WorkflowTemplate",
    "load_template",
    "load_templates",
    "plan_workflow",
    "template_problems",
]

TEMPLATE_SCHEMA_VERSION: Final = "1.0"
PLAN_SCHEMA_VERSION: Final = "1.0"
MAX_TEMPLATE_BYTES: Final = 256 * 1024
MAX_STEPS: Final = 32
MAX_PORTS: Final = 16
MAX_EDGES: Final = 128
MAX_ASSUMPTIONS: Final = 16
DEFAULT_CANDIDATES_PER_STEP: Final = 5

_TOP: Final = frozenset(
    {
        "schema_version",
        "template_id",
        "title",
        "description",
        "inputs",
        "steps",
        "edges",
        "outputs",
        "limitations",
    }
)
_STEP: Final = frozenset(
    {"step_id", "kind", "operation", "converts", "inputs", "outputs", "assumptions"}
)
_PORT: Final = frozenset({"name", "semantic", "unit", "frame"})
_NAME: Final = re.compile(r"^[a-z_][a-z0-9_]*$")
_SEMANTIC: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
_CONVERTIBLE: Final = ("frame", "semantic", "unit")
_KINDS: Final = frozenset(k.value for k in WorkflowStep)


@dataclass(frozen=True)
class WorkflowTemplate:
    """A validated template document and the file it came from."""

    document: Mapping[str, Any]
    path: str

    @property
    def template_id(self) -> str:
        return str(self.document["template_id"])

    def summary(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "title": self.document["title"],
            "steps": len(self.document["steps"]),
            "operations": sorted(
                {s["operation"] for s in self.document["steps"] if "operation" in s}
            ),
        }


# --- validation ---------------------------------------------------------------------


def _text(value: object, size: int, *, empty: bool = False) -> bool:
    return isinstance(value, str) and (empty or len(value) >= 1) and len(value) <= size


def _port_problems(port: object, where: str, problems: list[str]) -> None:
    if not isinstance(port, dict):
        problems.append(f"{where}: a port is an object")
        return
    extra = sorted(set(port) - _PORT)
    if extra:
        problems.append(f"{where}: unknown field(s) {extra}")
    for name in ("name", "semantic", "unit", "frame"):
        if name not in port:
            problems.append(f"{where}: missing {name}")
    if "name" in port and not (
        isinstance(port["name"], str) and len(port["name"]) <= 80 and _NAME.match(port["name"])
    ):
        problems.append(f"{where}: bad name {port.get('name')!r}")
    semantic = port.get("semantic")
    if "semantic" in port and not (
        isinstance(semantic, str) and len(semantic) <= 160 and _SEMANTIC.match(semantic)
    ):
        problems.append(f"{where}: bad semantic {semantic!r}")
    for name, size in (("unit", 40), ("frame", 80)):
        if name in port and not (port[name] is None or _text(port[name], size)):
            problems.append(f"{where}: {name} is null or a string of 1 to {size} characters")


def _ports(value: object, where: str, problems: list[str], *, minimum: int = 0) -> list[Any]:
    if not isinstance(value, list) or not minimum <= len(value) <= MAX_PORTS:
        problems.append(f"{where}: a list of {minimum} to {MAX_PORTS} ports")
        return []
    names = [p.get("name") for p in value if isinstance(p, dict)]
    for index, port in enumerate(value):
        _port_problems(port, f"{where}[{index}]", problems)
    if len(names) != len(set(map(str, names))):
        problems.append(f"{where}: port names repeat")
    return value


def _shape_problems(document: object) -> list[str]:
    problems: list[str] = []
    if not isinstance(document, dict):
        return ["$: a template is a JSON object"]
    extra = sorted(set(document) - _TOP)
    if extra:
        problems.append(f"$: unknown field(s) {extra}")
    for name in sorted(_TOP - {"limitations"} - set(document)):
        problems.append(f"$: missing {name}")
    if document.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        problems.append(f"$.schema_version: must be {TEMPLATE_SCHEMA_VERSION!r}")
    tid = document.get("template_id")
    if not (isinstance(tid, str) and len(tid) <= 160 and is_valid(IdKind.METHOD_ID, tid)):
        problems.append(f"$.template_id: a dotted id, not {tid!r}")
    if "title" in document and not _text(document["title"], 200):
        problems.append("$.title: a string of 1 to 200 characters")
    if "description" in document and not _text(document["description"], 1000):
        problems.append("$.description: a string of 1 to 1000 characters")
    if "inputs" in document:
        _ports(document["inputs"], "$.inputs", problems)
    limitations = document.get("limitations", [])
    if not isinstance(limitations, list) or len(limitations) > 16:
        problems.append("$.limitations: a list of at most 16 strings")
    elif not all(_text(x, 500) for x in limitations):
        problems.append("$.limitations: each a string of 1 to 500 characters")
    steps = document.get("steps")
    if "steps" in document and (not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS):
        problems.append(f"$.steps: a list of 1 to {MAX_STEPS} steps")
    for index, step in enumerate(steps if isinstance(steps, list) else []):
        where = f"$.steps[{index}]"
        if not isinstance(step, dict):
            problems.append(f"{where}: a step is an object")
            continue
        extra = sorted(set(step) - _STEP)
        if extra:
            problems.append(f"{where}: unknown field(s) {extra}")
        for name in ("step_id", "kind", "inputs", "outputs", "assumptions"):
            if name not in step:
                problems.append(f"{where}: missing {name}")
        sid = step.get("step_id")
        if "step_id" in step and not (
            isinstance(sid, str) and len(sid) <= 80 and _NAME.match(sid) and sid != "input"
        ):
            problems.append(f"{where}.step_id: a lower-case name other than 'input'")
        kind = step.get("kind")
        if kind not in _KINDS:
            problems.append(f"{where}.kind: one of {sorted(_KINDS)}")
        operation = step.get("operation")
        if kind in ("operation", "conversion"):
            if not (isinstance(operation, str) and is_valid(IdKind.OPERATION, operation)):
                problems.append(f"{where}.operation: a dotted operation id is required")
        elif "operation" in step:
            problems.append(f"{where}.operation: an assessment step names no operation")
        converts = step.get("converts")
        if kind == "conversion":
            if (
                not isinstance(converts, list)
                or not converts
                or len(set(map(str, converts))) != len(converts)
                or not set(map(str, converts)) <= set(_CONVERTIBLE)
            ):
                problems.append(f"{where}.converts: a non-empty set of {list(_CONVERTIBLE)}")
        elif "converts" in step:
            problems.append(f"{where}.converts: only a conversion step converts")
        if "inputs" in step:
            _ports(step["inputs"], f"{where}.inputs", problems, minimum=1)
        if "outputs" in step:
            _ports(step["outputs"], f"{where}.outputs", problems, minimum=1)
        assumptions = step.get("assumptions")
        if "assumptions" in step:
            if not isinstance(assumptions, list) or len(assumptions) > MAX_ASSUMPTIONS:
                problems.append(f"{where}.assumptions: a list of at most {MAX_ASSUMPTIONS}")
            else:
                for j, item in enumerate(assumptions):
                    at = f"{where}.assumptions[{j}]"
                    if not isinstance(item, dict) or set(item) != {"id", "description"}:
                        problems.append(f"{at}: an object with id and description only")
                        continue
                    aid = item["id"]
                    if not (isinstance(aid, str) and aid.startswith("A.")) or not is_valid(
                        IdKind.CONDITION_ID, aid
                    ):
                        problems.append(f"{at}.id: an assumption id such as 'A.name'")
                    if not _text(item["description"], 500):
                        problems.append(f"{at}.description: a string of 1 to 500 characters")
        if kind == "assessment" and isinstance(assumptions, list) and not assumptions:
            problems.append(f"{where}.assumptions: an assessment step assesses at least one")
    edges = document.get("edges")
    if "edges" in document and (not isinstance(edges, list) or len(edges) > MAX_EDGES):
        problems.append(f"$.edges: a list of at most {MAX_EDGES} edges")
    for index, edge in enumerate(edges if isinstance(edges, list) else []):
        if (
            not isinstance(edge, dict)
            or set(edge) != {"from", "to"}
            or not all(_text(edge[k], 200) for k in ("from", "to"))
        ):
            problems.append(f"$.edges[{index}]: an object with the strings from and to only")
    outputs = document.get("outputs")
    if "outputs" in document and (
        not isinstance(outputs, list) or not 1 <= len(outputs) <= MAX_PORTS
    ):
        problems.append(f"$.outputs: a list of 1 to {MAX_PORTS} outputs")
    for index, out in enumerate(outputs if isinstance(outputs, list) else []):
        if (
            not isinstance(out, dict)
            or set(out) != {"name", "from"}
            or not (isinstance(out["name"], str) and _NAME.match(out["name"]))
            or not _text(out["from"], 200)
        ):
            problems.append(f"$.outputs[{index}]: an object with a name and from only")
    return problems


def _gate(port: Mapping[str, Any]) -> tuple[Any, Any, Any]:
    return port["semantic"], port["unit"], port["frame"]


def _graph_problems(document: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    steps: dict[str, Mapping[str, Any]] = {}
    for step in document["steps"]:
        if step["step_id"] in steps:
            problems.append(f"step {step['step_id']!r} is defined twice")
        steps[step["step_id"]] = step
    sources: dict[str, Mapping[str, Any]] = {f"input.{p['name']}": p for p in document["inputs"]}
    sinks: dict[str, Mapping[str, Any]] = {}
    for sid, step in steps.items():
        for port in step["outputs"]:
            sources[f"{sid}.{port['name']}"] = port
        for port in step["inputs"]:
            sinks[f"{sid}.{port['name']}"] = port
    bound: dict[str, int] = dict.fromkeys(sinks, 0)
    follows: dict[str, set[str]] = {sid: set() for sid in steps}
    for edge in document["edges"]:
        origin, target = edge["from"], edge["to"]
        if origin not in sources:
            problems.append(
                f"edge {origin} -> {target}: {origin} is not a template input or step output"
            )
            continue
        if target not in sinks:
            problems.append(f"edge {origin} -> {target}: {target} is not a step input")
            continue
        bound[target] += 1
        a, b = _gate(sources[origin]), _gate(sinks[target])
        for label, x, y in zip(("semantic", "unit", "frame"), a, b, strict=True):
            if x != y:
                problems.append(
                    f"gate mismatch on {origin} -> {target}: {label} {x!r} != {y!r}; "
                    "add an explicit conversion step"
                )
        if not origin.startswith("input."):
            follows[origin.split(".", 1)[0]].add(target.split(".", 1)[0])
    for target, count in sorted(bound.items()):
        if count != 1:
            problems.append(f"step input {target} is bound {count} times (exactly once required)")
    for sid, step in steps.items():
        if step["kind"] == "operation":
            for port in step["outputs"]:
                same = [p for p in step["inputs"] if p["semantic"] == port["semantic"]]
                if same and all(_gate(p) != _gate(port) for p in same):
                    problems.append(
                        f"operation step {sid!r} changes the unit or frame of "
                        f"{port['semantic']!r}; that is a conversion and needs its own step"
                    )
        if step["kind"] != "conversion":
            continue
        ins = {_gate(p) for p in step["inputs"]}
        changed: set[str] = set()
        for port in step["outputs"]:
            if _gate(port) in ins:
                continue
            nearest = [
                {
                    label
                    for label, x, y in zip(_CONVERTIBLE, _key(port), _key(p), strict=True)
                    if x != y
                }
                for p in step["inputs"]
            ]
            changed |= min(nearest, key=len) if nearest else set()
        if changed != set(step["converts"]):
            problems.append(
                f"conversion step {sid!r} changes {sorted(changed)} but converts "
                f"{sorted(step['converts'])}"
            )
    # Acyclic (Kahn).
    indegree = {sid: 0 for sid in steps}
    for targets in follows.values():
        for t in targets:
            indegree[t] += 1
    ready = sorted(s for s, d in indegree.items() if d == 0)
    seen = 0
    while ready:
        current = ready.pop(0)
        seen += 1
        for t in sorted(follows[current]):
            indegree[t] -= 1
            if indegree[t] == 0:
                ready.append(t)
    if seen != len(steps):
        problems.append("the step graph has a cycle")
    names = [o["name"] for o in document["outputs"]]
    if len(names) != len(set(names)):
        problems.append("template output names repeat")
    for out in document["outputs"]:
        if out["from"] not in sources or out["from"].startswith("input."):
            problems.append(f"template output {out['name']!r}: {out['from']} is not a step output")
    return problems


def _key(port: Mapping[str, Any]) -> tuple[Any, Any, Any]:
    return port["frame"], port["semantic"], port["unit"]


def template_problems(document: object) -> list[str]:
    """Every problem of ``document`` as a template; empty when it is valid."""
    problems = _shape_problems(document)
    if problems:
        return problems
    assert isinstance(document, dict)
    return _graph_problems(document)


def load_template(path: Path) -> WorkflowTemplate:
    """Read and validate one template file; :class:`SchemaError` when invalid."""
    if path.stat().st_size > MAX_TEMPLATE_BYTES:
        raise SchemaError(f"{path.name}: larger than {MAX_TEMPLATE_BYTES} bytes", code="SE1003")
    try:
        document = loads_strict(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        if isinstance(exc, SchemaError):
            raise
        raise SchemaError(f"{path.name}: not JSON: {exc}", code="SE1001") from None
    problems = template_problems(document)
    if problems:
        raise SchemaError(f"{path.name}: {'; '.join(problems[:5])}", code="SE1001")
    assert isinstance(document, dict)
    if path.name != f"{document['template_id']}.json":
        raise SchemaError(f"{path.name}: the file is named after its template_id", code="SE1001")
    return WorkflowTemplate(document, path.name)


def load_templates(paths: Sequence[Path] | None = None) -> list[WorkflowTemplate]:
    """Every template of the package (or of ``paths``), sorted by ``template_id``."""
    found = [load_template(p) for p in (workflow_template_paths() if paths is None else paths)]
    found.sort(key=lambda t: t.template_id)
    ids = [t.template_id for t in found]
    if len(ids) != len(set(ids)):
        raise SchemaError("two templates share a template_id", code="SE1001")
    return found


# --- planning -------------------------------------------------------------------------


def _port_check(gate: Mapping[str, Any], ports: object) -> Check:
    """How well a method's ports serve one gate: exact semantic, then unit and frame."""
    best = Check.FAIL
    for port in ports if isinstance(ports, list) else []:
        if not isinstance(port, dict) or port.get("semantic") != gate["semantic"]:
            continue
        checks = []
        for name in ("unit", "frame"):
            mine, want = port.get(name), gate[name]
            if mine == want:
                checks.append(Check.PASS)
            elif mine is None or want is None:
                checks.append(Check.UNKNOWN)
            else:
                checks.append(Check.FAIL)
        result = all_of(checks)
        if result is Check.PASS:
            return Check.PASS
        if result is Check.UNKNOWN:
            best = Check.UNKNOWN
    return best


_CHECK_OF_MATCH: Final = {
    Match.COMPATIBLE: Check.PASS,
    Match.CONDITIONAL: Check.UNKNOWN,
    Match.INCOMPATIBLE: Check.FAIL,
}
_MATCH_OF_CHECK: Final = {
    Check.PASS: Match.COMPATIBLE,
    Check.NOT_APPLICABLE: Match.COMPATIBLE,
    Check.UNKNOWN: Match.CONDITIONAL,
    Check.FAIL: Match.INCOMPATIBLE,
}
_RANK: Final = {Match.COMPATIBLE: 0, Match.CONDITIONAL: 1, Match.INCOMPATIBLE: 2}


def _assumption_state(
    step: Mapping[str, Any], known: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Assessment nodes for the step's unknown assumptions, and the ids known to fail."""
    nodes: list[dict[str, Any]] = []
    failed: list[str] = []
    for item in step["assumptions"]:
        aid = item["id"]
        value = known.get(aid)
        check = value.get("check") if isinstance(value, Mapping) else value
        if check == "fail":
            failed.append(aid)
        elif check not in ("pass", "not_applicable"):
            nodes.append(
                {
                    "node_id": f"{step['step_id']}:{aid}",
                    "step_id": step["step_id"],
                    "condition_id": aid,
                    "source": "template",
                    "assessment": "user" if step["kind"] != "assessment" else "expert_review",
                    "description": item["description"],
                    "affects": [],
                    "answered_unknown": check == "unknown",
                }
            )
    return nodes, failed


def _step_candidates(
    catalog: Catalog,
    step: Mapping[str, Any],
    known: Mapping[str, Any],
    limit: int,
) -> tuple[list[dict[str, Any]], int]:
    rows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    operation = step["operation"]
    for entry in catalog.methods():
        op = entry.get("operation")
        if not (isinstance(op, str) and (op == operation or op.startswith(operation + "."))):
            continue
        conditions = entry["spec"].get("conditions")
        declared = {
            c["id"]
            for c in (conditions if isinstance(conditions, list) else [])
            if isinstance(c, dict) and isinstance(c.get("id"), str)
        }
        status, checks, _ = classify(entry, {}, {k: v for k, v in known.items() if k in declared})
        ports = {
            f"in:{g['name']}": _port_check(g, entry["spec"].get("inputs")) for g in step["inputs"]
        }
        outputs = entry["spec"].get("outputs")
        ports.update({f"out:{g['name']}": _port_check(g, outputs) for g in step["outputs"]})
        combined = _MATCH_OF_CHECK[all_of([_CHECK_OF_MATCH[status], *ports.values()])]
        unknown_conditions = sorted(
            n for n, c in checks if c is Check.UNKNOWN and not n.startswith("contract:")
        )
        row = {
            "method_id": entry["method_id"],
            "status": combined.value,
            "conditions": status.value,
            "ports": {k: v.value for k, v in sorted(ports.items())},
            "unknown_conditions": unknown_conditions[:16],
            "contract_gaps": sorted(n for n, c in checks if n.startswith("contract:"))[:16],
            "location": entry.get("location"),
        }
        rows.append(((_RANK[combined], str(entry["method_id"])), row))
    rows.sort(key=lambda r: r[0])
    return [r for _, r in rows[:limit]], len(rows)


def plan_workflow(
    template: WorkflowTemplate,
    catalog: Catalog | None,
    *,
    known: Mapping[str, Any] | None = None,
    candidates_per_step: int = DEFAULT_CANDIDATES_PER_STEP,
) -> dict[str, Any]:
    """A plan for ``template``: candidate methods per step and the assessment nodes.

    Without a catalog every operation step is ``blocked`` (no candidate can
    be named). Nothing is run; the plan is the same for the same template,
    catalog and ``known``.
    """
    if not 1 <= candidates_per_step <= MAX_LIMIT:
        raise QueryError(f"candidates per step is between 1 and {MAX_LIMIT}", kind="bad_query")
    known = parse_known(dict(known or {}))
    document = template.document
    problems = template_problems(document)
    steps_out: list[dict[str, Any]] = []
    nodes: list[dict[str, Any]] = []
    if not problems:
        for step in document["steps"]:
            own_nodes, failed = _assumption_state(step, known)
            reasons: list[str] = [f"{aid} is known to fail" for aid in failed]
            row: dict[str, Any] = {
                "step_id": step["step_id"],
                "kind": step["kind"],
                "operation": step.get("operation"),
                "executed": False,
                "candidates": [],
                "candidates_total": 0,
            }
            if step["kind"] == "assessment":
                status = (
                    PlanStatus.BLOCKED
                    if failed
                    else PlanStatus.NEEDS_ASSESSMENT
                    if own_nodes
                    else PlanStatus.READY
                )
            elif catalog is None:
                status = PlanStatus.BLOCKED
                reasons.append("no code catalog: no method can be named for the operation")
            else:
                found, total = _step_candidates(catalog, step, known, candidates_per_step)
                row["candidates"], row["candidates_total"] = found, total
                best = found[0]["status"] if found else None
                if failed:
                    status = PlanStatus.BLOCKED
                elif best is None:
                    status = PlanStatus.BLOCKED
                    reasons.append(f"no method in the catalog for operation {step['operation']}")
                elif best == Match.INCOMPATIBLE.value:
                    status = PlanStatus.BLOCKED
                    reasons.append("every candidate is incompatible (a condition or port fails)")
                elif best == Match.CONDITIONAL.value:
                    status = PlanStatus.NEEDS_ASSESSMENT
                    reasons.append("the best candidate is conditional")
                    by_condition: dict[str, list[str]] = {}
                    for cand in found:
                        if cand["status"] != Match.CONDITIONAL.value:
                            continue
                        for cid in cand["unknown_conditions"]:
                            if cid not in known:
                                by_condition.setdefault(cid, []).append(cand["method_id"])
                    kinds = _condition_kinds(catalog, found)
                    for cid, affects in sorted(by_condition.items()):
                        own_nodes.append(
                            {
                                "node_id": f"{step['step_id']}:{cid}",
                                "step_id": step["step_id"],
                                "condition_id": cid,
                                "source": "method",
                                "assessment": ASSESSMENT_OF_KIND.get(
                                    kinds.get(cid, ""), ASSESSMENT_OF_KIND["analytic"]
                                ).value,
                                "description": None,
                                "affects": sorted(affects),
                                "answered_unknown": False,
                            }
                        )
                else:
                    status = PlanStatus.NEEDS_ASSESSMENT if own_nodes else PlanStatus.READY
            row["status"] = status.value
            row["reasons"] = reasons
            row["assessment_nodes"] = [n["node_id"] for n in own_nodes]
            nodes.extend(own_nodes)
            steps_out.append(row)
    statuses = {s["status"] for s in steps_out}
    if problems or PlanStatus.BLOCKED.value in statuses:
        overall = PlanStatus.BLOCKED
    elif PlanStatus.NEEDS_ASSESSMENT.value in statuses:
        overall = PlanStatus.NEEDS_ASSESSMENT
    else:
        overall = PlanStatus.READY
    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "template_id": template.template_id,
        "status": overall.value,
        "executed": False,
        "template_problems": problems,
        "steps": steps_out,
        "assessment_nodes": nodes,
        "outputs": list(document.get("outputs", [])) if not problems else [],
        "limitations": [
            "the plan names candidates from declared metadata; a candidate is not evidence",
            "no step was run; executable conditions were not evaluated (no data was given)",
        ],
    }


def _condition_kinds(catalog: Catalog, found: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    kinds: dict[str, str] = {}
    for cand in found:
        entry = catalog.method(str(cand["method_id"]))
        raw = entry["spec"].get("conditions") if entry is not None else None
        for c in raw if isinstance(raw, list) else []:
            if not isinstance(c, dict):
                continue
            if isinstance(c.get("id"), str) and isinstance(c.get("kind"), str):
                kinds.setdefault(c["id"], c["kind"])
    return kinds
