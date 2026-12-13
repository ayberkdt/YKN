"""Output-specific lineage, the call-level baseline and the completeness label (P4.2).

Specification: provenance/05_tracing.md (SSS-PRV-007). Two scopes are
computed from a run document (``schemas/trace_run.schema.json``):

``executed``
    The call-level baseline: every recorded operation of the run, whether
    or not any output depends on it.

``output_lineage``
    What one output actually rests on, found by walking back from its value
    over data and control edges: a value leads to the event that generated
    it; an operation output leads to the inputs it depends on (all inputs
    unless the operation declared a per-output mapping), to the operation's
    control values and to the handles its body read (implicit reads).
    Nested events belong to their enclosing operation: an event inside an
    operation pulls the whole operation in (its body decided to run it), and
    an operation in the lineage brings all its nested events and all its
    inputs. The walk visits each event and edge once (linear time).

The result is the lineage *within the recorded graph*. It is labelled
complete only when nothing outside the record can have added a dependency;
otherwise ``trace_complete`` is false, the report lists every reason, the
known sources, the possible sources and the unknown dependencies separately
(never dropping the unknown), and carries an ``SE5001`` diagnostic.

Reasons for ``output_lineage``:

* ``run_open``, ``run_error``, ``run_interrupted``: the run did not complete;
* ``trace_truncated``: the run reached its event limit;
* ``purity_undeclared``, ``not_in_catalog``, ``no_catalog``: an operation in
  the lineage is not declared pure, so it may read state written by any
  earlier operation (those become *possible* methods);
* ``opaque_call``: an operation in the lineage is opaque or declared unknown
  dependencies, or an untraced callable reached it;
* ``in_place_update``, ``view``, ``alias``, ``global_state``,
  ``hidden_file_read``, ``network_read``, ``randomness``,
  ``unfingerprinted_input``: a boundary event belongs to an operation of
  the lineage, touches a value of the lineage (or names neither value nor
  operation: a run-wide boundary) before a later event of the lineage, or
  touches the output value before its output gate. When such a boundary
  belongs to an operation outside the lineage (one that may have updated a
  lineage value in place), that operation and its own lineage become
  *possible*;
* ``unrecorded_flow``: a value outside the lineage was handed to unrecorded
  Python before an event of the lineage was recorded, so that event may
  depend on it without an edge (the escaped value's own lineage becomes
  *possible*).

For ``executed`` only the reasons that can hide a *call* count: the run
status, truncation, ``opaque_call`` and ``unrecorded_flow`` (Python that is
not recorded may call methods directly). Purity and value boundaries affect
data dependencies, not which calls ran.

``trace_complete`` is conditional. An effect no event records (a method
declared pure that still writes global state, or reads it) cannot be seen;
the ``output_lineage`` report lists, under ``assumptions``, every purity
declaration of an operation in the lineage that its completeness rests on
(``{"kind": "declared_pure", "method_id": ...}``). The ``executed`` scope
assumes nothing of purity and lists none.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

from ykn.tracing.events import SCHEMA_VERSION

__all__ = [
    "LINEAGE_SCOPES",
    "LineageError",
    "change_effect",
    "executed_functions",
    "lineage_report",
    "structure",
]

#: The two scopes this module computes (the data model names four).
LINEAGE_SCOPES: Final = ("executed", "output_lineage")

_VALUE_BOUNDARIES: Final = (
    "in_place_update",
    "view",
    "alias",
    "global_state",
    "hidden_file_read",
    "network_read",
    "randomness",
    "unfingerprinted_input",
)


class LineageError(ValueError):
    """The report cannot be computed as asked (unknown output or scope)."""


class _Graph:
    """Indexes over the events of a valid run document."""

    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = document
        self.events: list[Mapping[str, Any]] = list(document["events"])
        self.by_id: dict[str, Mapping[str, Any]] = {e["event_id"]: e for e in self.events}
        self.producer: dict[str, Mapping[str, Any]] = {}
        self.record: dict[str, Mapping[str, Any]] = {}
        self.children: dict[str, list[Mapping[str, Any]]] = {}
        self.outputs: dict[str, str] = {}
        for event in self.events:
            if event["kind"] == "input":
                vid = event["value"]["value_id"]
                self.producer[vid] = event
                self.record[vid] = event["value"]
            elif event["kind"] == "operation":
                for item in event["outputs"]:
                    self.producer[item["value_id"]] = event
                    self.record[item["value_id"]] = item
            elif event["kind"] == "output":
                self.outputs[event["name"]] = event["value_id"]
            if event["parent"] is not None:
                self.children.setdefault(event["parent"], []).append(event)

    def operations(self) -> list[Mapping[str, Any]]:
        return [e for e in self.events if e["kind"] == "operation"]

    def walk(self, start: Iterable[str]) -> tuple[set[str], set[str]]:
        """Values and events (inputs and operations) reached back from ``start``."""
        values: set[str] = set()
        events: set[str] = set()
        full: set[str] = set()
        value_stack = list(start)
        op_stack: list[str] = []
        while value_stack or op_stack:
            if value_stack:
                vid = value_stack.pop()
                if vid in values or vid not in self.producer:
                    continue
                values.add(vid)
                event = self.producer[vid]
                events.add(event["event_id"])
                if event["kind"] == "input":
                    value_stack.extend(event["control"])
                else:
                    value_stack.extend(self.record[vid]["depends_on"])
                    value_stack.extend(event["control"])
                    value_stack.extend(event["implicit_reads"])
                if event["parent"] is not None:
                    op_stack.append(event["parent"])
                continue
            eid = op_stack.pop()
            if eid in full:
                continue
            full.add(eid)
            event = self.by_id[eid]
            events.add(eid)
            value_stack.extend(event["inputs"])
            value_stack.extend(event["control"])
            value_stack.extend(event["implicit_reads"])
            for child in self.children.get(eid, []):
                if child["kind"] == "operation":
                    op_stack.append(child["event_id"])
                elif child["kind"] == "input":
                    value_stack.append(child["value"]["value_id"])
            if event["parent"] is not None:
                op_stack.append(event["parent"])
        return values, events


def structure(document: Mapping[str, Any], output: str | None) -> dict[str, int]:
    """Deterministic structural counts of one scope (for gate G4 measurements).

    With ``output=None`` the counts are those of the call-level baseline.
    """
    graph = _Graph(document)
    if output is None:
        ops = graph.operations()
        values = set(graph.record)
    else:
        if output not in graph.outputs:
            raise LineageError(f"no output {output!r} in run {document['run_id']}")
        values, events = graph.walk([graph.outputs[output]])
        ops = [graph.by_id[e] for e in events if graph.by_id[e]["kind"] == "operation"]
    return {
        "operations": len(ops),
        "methods": len({op["method_id"] for op in ops}),
        "values": len(values),
    }


def _sorted_ids(ids: Iterable[str]) -> list[str]:
    return sorted(set(ids))


def lineage_report(
    document: Mapping[str, Any], output: str | None, *, scope: str = "output_lineage"
) -> dict[str, Any]:
    """The lineage report (``schemas/lineage_report.schema.json``) of a valid run document.

    ``scope='output_lineage'`` needs ``output``; ``scope='executed'`` takes
    no output. An unknown output or scope raises :class:`LineageError`.
    """
    if scope not in LINEAGE_SCOPES:
        raise LineageError(f"scope must be one of {list(LINEAGE_SCOPES)}, not {scope!r}")
    graph = _Graph(document)
    target: str | None = None
    out_seq = -1
    if scope == "executed":
        if output is not None:
            raise LineageError("the executed scope covers the whole run; give no output")
        values = set(graph.record)
        in_scope = {e["event_id"] for e in graph.events if e["kind"] in ("input", "operation")}
    else:
        if output is None:
            raise LineageError("the output_lineage scope needs an output name")
        if output not in graph.outputs:
            raise LineageError(f"no output {output!r} in run {document['run_id']}")
        values, in_scope = graph.walk([graph.outputs[output]])
        target = graph.outputs[output]
        out_seq = next(
            e["seq"] for e in graph.events if e["kind"] == "output" and e["name"] == output
        )
    ops = [e for e in graph.events if e["event_id"] in in_scope and e["kind"] == "operation"]
    op_ids = {e["event_id"] for e in ops}
    last_seq = max((graph.by_id[e]["seq"] for e in in_scope), default=-1)

    reasons: set[str] = set()
    unknown: set[str] = set()
    possible_ops: set[str] = set()
    status = document["status"]
    if status != "completed":
        reasons.add(f"run_{status}")
        unknown.add(f"run status {status}: events after its end were not recorded")
    if document["truncated"]:
        reasons.add("trace_truncated")
        unknown.add("trace truncated at its event limit: later events were not recorded")
    impure_last = -1
    for op in ops:
        if op["opaque"] or op["unknown_dependencies"]:
            reasons.add("opaque_call")
            details = op["unknown_dependencies"] or ["opaque operation"]
            unknown.update(f"{op['method_id']}: {d}" for d in details)
        if scope == "output_lineage" and op["catalog_status"] != "declared_pure":
            reasons.add(op["catalog_status"])
            unknown.add(
                f"{op['method_id']}: purity not declared ({op['catalog_status']}); "
                "hidden state written by earlier operations is not seen"
            )
            impure_last = max(impure_last, op["seq"])
    if impure_last >= 0:
        possible_ops.update(
            op["event_id"]
            for op in graph.operations()
            if op["seq"] < impure_last and op["event_id"] not in op_ids
        )
    escaped: list[str] = []
    updaters: list[str] = []  # operations outside the lineage that may have updated it
    for event in graph.events:
        if event["kind"] != "boundary":
            continue
        kind = event["boundary"]
        if kind == "unrecorded_read":
            vid = event["values"][0] if event["values"] else None
            if scope == "executed":
                reasons.add("unrecorded_flow")
                unknown.add(f"{event['detail']}; unrecorded Python may call methods directly")
            elif vid is not None and vid not in values and event["seq"] < last_seq:
                reasons.add("unrecorded_flow")
                record = graph.record.get(vid, {})
                tag = f" ({record.get('semantic')})" if record.get("semantic") else ""
                unknown.add(
                    f"{vid}{tag} was handed to unrecorded Python before later events of this "
                    "lineage; they may depend on it without an edge"
                )
                escaped.append(vid)
            continue
        # A boundary matters when it belongs to an operation of the lineage,
        # touches a lineage value (or names none: run-wide) before a later
        # event of the lineage, or touches the output value before its gate;
        # an update after all of these changes nothing the output rests on.
        earlier = event["seq"] < last_seq
        before_gate = event["seq"] < out_seq
        if event["operation"] in op_ids:
            touches = True
        elif event["values"]:
            touches = (earlier and not values.isdisjoint(event["values"])) or (
                before_gate and target in event["values"]
            )
        else:
            touches = (earlier or before_gate) and event["operation"] is None
        counted = kind == "opaque_call" or (scope == "output_lineage" and kind in _VALUE_BOUNDARIES)
        if counted and touches:
            reasons.add(kind)
            unknown.add(f"{kind}: {event['detail']}")
            if event["operation"] is not None and event["operation"] not in op_ids:
                updaters.append(event["operation"])
    if escaped or updaters:
        start = list(escaped)
        for eid in updaters:
            updater = graph.by_id.get(eid)
            if updater is None or updater["kind"] != "operation":
                continue
            possible_ops.add(eid)
            start.extend([*updater["inputs"], *updater["control"], *updater["implicit_reads"]])
        _, reached = graph.walk(start)
        possible_ops.update(
            e for e in reached if graph.by_id[e]["kind"] == "operation" and e not in op_ids
        )

    citations: dict[tuple[str, str, str | None], None] = {}
    known_sources: set[str] = set()
    observed: set[str] = set()
    for op in ops:
        for cite in op["citations"]:
            known_sources.add(cite["reference_id"])
            citations[(cite["reference_id"], op["method_id"], cite["locator"])] = None
        # Methods seen running inside the operation (observe_calls): call-level
        # dependencies of its outputs, with their own citations.
        for seen in op.get("observed", ()):
            observed.add(seen["method_id"])
            for cite in seen["citations"]:
                known_sources.add(cite["reference_id"])
                citations[(cite["reference_id"], seen["method_id"], cite["locator"])] = None
    methods = {op["method_id"] for op in ops} | observed
    possible = [graph.by_id[e] for e in possible_ops]
    possible_methods = {op["method_id"] for op in possible} - methods
    possible_sources = {
        cite["reference_id"] for op in possible for cite in op["citations"]
    } - known_sources
    complete = not reasons
    assumptions = (
        []
        if scope == "executed"
        else [
            {"kind": "declared_pure", "method_id": m}
            for m in sorted(
                {op["method_id"] for op in ops if op["catalog_status"] == "declared_pure"}
            )
        ]
    )
    diagnostics = []
    if not complete:
        diagnostics.append(
            {
                "code": "SE5001",
                "message": (
                    "trace incomplete (" + ", ".join(sorted(reasons)) + "): known_sources lists "
                    "the recorded dependencies only; possible_sources and unknown_dependencies "
                    "name what may be missing"
                )[:500],
            }
        )
    inputs = [
        {
            "value_id": vid,
            "semantic": graph.record[vid]["semantic"],
            "digest": graph.record[vid]["digest"],
        }
        for vid in sorted(values)
        if graph.producer[vid]["kind"] == "input"
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": document["run_id"],
        "output": output,
        "lineage_scope": scope,
        "trace_complete": complete,
        "reason": min(reasons) if reasons else None,
        "reasons": sorted(reasons),
        "assumptions": assumptions,
        "known_sources": sorted(known_sources),
        "possible_sources": [] if complete else sorted(possible_sources),
        "unknown_dependencies": sorted(unknown),
        "methods": sorted(methods),
        "possible_methods": [] if complete else sorted(possible_methods),
        "operations": sorted(op_ids),
        "values": _sorted_ids(values),
        "inputs": inputs,
        "citations": [
            {"reference_id": r, "method_id": m, "locator": loc}
            for r, m, loc in sorted(citations, key=lambda c: (c[0], c[1], c[2] or ""))
        ],
        "diagnostics": diagnostics,
    }


def executed_functions(document: Mapping[str, Any], output: str) -> tuple[frozenset[str], bool]:
    """The functions that ran during the run of ``output``, and whether the list is complete.

    The set is the union of ``executed.functions`` over **every** operation of
    the run and of the run's ``executed_outside.functions``, not only over the
    output's lineage: operations share state the lineage does not record (a
    ``functools.cache`` filled in one operation and read in another, a module
    global), so a function absent from the lineage's operations may still have
    shaped the output. The flag is true only when every operation has an
    ``executed`` record with ``complete: true`` and ``executed_outside`` is
    present and complete; the session marks it incomplete when a matching
    module was imported before the session (import-time code and caches filled
    earlier are unseen). ``output`` must name an output of the run
    (:class:`LineageError` otherwise).
    """
    lineage_report(document, output)  # validates the document and the output name
    functions: set[str] = set()
    complete = True
    for event in document["events"]:
        if event["kind"] != "operation":
            continue
        record = event.get("executed")
        if record is None:
            complete = False
            continue
        functions.update(record["functions"])
        complete = complete and record["complete"] is True
    outside = document.get("executed_outside")
    if outside is None:
        complete = False
    else:
        functions.update(outside["functions"])
        complete = complete and outside["complete"] is True
    return frozenset(functions), complete


def change_effect(document: Mapping[str, Any], output: str, symbol: str, *, body_only: bool) -> str:
    """What an edit of ``symbol`` can do to ``output``: a conservative impact verdict.

    * ``"possibly_affected"``: ``symbol`` (``module.qualname``), or a function
      nested in it (``symbol + "."`` prefix: a closure, lambda or method
      created by its body or class), is in :func:`executed_functions`.
    * ``"shown_unaffected"``: it is not, the executed set is complete and
      ``body_only`` is true.
    * ``"undetermined"``: anything else.

    ``body_only`` says the edit is confined to the function body. A change to
    a decorator, a default value or the signature takes effect when the
    function is defined, at import time, so the body never having run does not
    show the output unaffected: the caller must pass ``False`` for such an edit
    and then gets at most ``"possibly_affected"`` or ``"undetermined"``.
    """
    functions, complete = executed_functions(document, output)
    prefix = symbol + "."
    if any(name == symbol or name.startswith(prefix) for name in functions):
        return "possibly_affected"
    if body_only and complete:
        return "shown_unaffected"
    return "undetermined"
