"""The dependency graph of impact analysis (experimental; ROADMAP P7.1).

Experimental: no stability promise.

Nodes are ``<kind>:<name>`` with a ``dependency_node`` kind (data model). An
edge ``from -> to`` says that ``to`` rests on ``from``; walking edges forward
gives the reverse dependencies of a changed node (provenance/07_revalidation.md,
step 1). Each node says whether its own list of dependencies is known to be
complete (``dependencies_complete``); the document says whether the graph as
a whole is (``graph_complete``). An edge that may or may not be taken (a
branch not observed in a trace, a possible method of an incomplete lineage)
is ``certain: false``; impact analysis follows it all the same.

Evidence nodes carry ``evidence_kind``, ``outcome`` and ``applicability``
(and ``disputed``); claim nodes carry their ``requirement`` and, optionally,
``bound: true`` when the claim rests on a quantitative bound. Support is
derived with :func:`ykn.evidence.support.claim_status`, never stored.

``schemas/revalidation_graph.schema.json`` is the JSON Schema of the
document; :func:`graph_problems` is its hand-written counterpart and adds the
cross-field rules (unique ids, edges between known nodes, the id prefix is the
kind, a claim's requirement is well formed).

Builders reuse the layers below through their public functions, so the graph
is not a second copy of their logic:

* :meth:`GraphBuilder.add_catalog`: methods, implementations, citations and
  equations, and the claims of each contract (``ykn.catalog`` entries;
  subject revisions from :func:`ykn.evidence.subject.subject_revision`); with
  a :class:`ykn.catalog.calls.CallIndex`, also the static call closure of
  every implementation: each project function, method, class or module-level
  value it may reach is an ``implementation:<symbol>`` node with a ``calls``
  edge to its caller (``certain: false`` for a name-matched method candidate),
  and an implementation with unresolved calls is incomplete, as is its method;
* :meth:`GraphBuilder.add_evidence`: evidence records
  (:class:`ykn.evidence.records.Evidence`), stale when their subject
  revision differs from the method's current one;
* :meth:`GraphBuilder.add_run`: every output of a recorded run with its
  lineage report (:func:`ykn.tracing.lineage.lineage_report`); an incomplete
  trace makes the output's dependencies incomplete and its possible methods
  uncertain edges;
* :meth:`GraphBuilder.add_notes`: notes of a :class:`ykn.memory.notes.NoteStore`
  and the pinned dependencies of every revision, so the reach of a revised
  note is the note layer's own ``dependents``.

Nothing a builder adds is assumed complete unless the caller says so: the
static catalog lists neither the calls between methods nor library
dependencies, so its method nodes are ``dependencies_complete: false`` by
default and everything resting on them can only be ``unknown``, never
``unaffected``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import digest, normalize
from ykn._core.enums import Applicability, DependencyNode, EvidenceKind, Outcome
from ykn._core.errors import SchemaError
from ykn.catalog.calls import CallIndex, Closure
from ykn.evidence.records import Evidence
from ykn.evidence.subject import subject_revision
from ykn.evidence.support import validate_requirement
from ykn.experimental.events import NODE_ID, node_kind
from ykn.memory.notes import NoteStore, parse_pin
from ykn.tracing.lineage import lineage_report

__all__ = [
    "GRAPH_SCHEMA_VERSION",
    "MAX_EDGES",
    "MAX_NODES",
    "RESULT_KINDS",
    "DependencyGraph",
    "GraphBuilder",
    "graph_problems",
    "load_graph",
]

GRAPH_SCHEMA_VERSION: Final = "1.0"
MAX_NODES: Final = 20000
MAX_EDGES: Final = 100000
#: Node kinds whose status impact analysis reports (the "results").
RESULT_KINDS: Final = frozenset({"claim", "output", "note"})

_RELATION: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_NODE_FIELDS: Final = frozenset(
    {
        "id",
        "kind",
        "dependencies_complete",
        "label",
        "file",
        "evidence_kind",
        "outcome",
        "applicability",
        "disputed",
        "requirement",
        "bound",
    }
)
_EVIDENCE_FIELDS: Final = frozenset({"evidence_kind", "outcome", "applicability", "disputed"})
_CLAIM_FIELDS: Final = frozenset({"requirement", "bound"})
_EDGE_FIELDS: Final = frozenset({"from", "to", "relation", "certain"})
_KINDS: Final = frozenset(k.value for k in DependencyNode)
_EVIDENCE_KINDS: Final = tuple(k.value for k in EvidenceKind)
_OUTCOMES: Final = tuple(o.value for o in Outcome)
_APPLICABILITY: Final = tuple(a.value for a in Applicability)


def _text(out: list[str], path: str, value: object, limit: int) -> None:
    if not isinstance(value, str) or not value or len(value) > limit:
        out.append(f"{path}: must be a string of 1 to {limit} characters")


def _node_problems(out: list[str], path: str, node: object) -> str | None:
    if not isinstance(node, Mapping):
        out.append(f"{path}: must be an object")
        return None
    extra = sorted(set(node) - _NODE_FIELDS)
    if extra:
        out.append(f"{path}: unknown field(s) {extra}")
    missing = sorted({"id", "kind", "dependencies_complete"} - set(node))
    if missing:
        out.append(f"{path}: missing field(s) {missing}")
    node_id, kind = node.get("id"), node.get("kind")
    if "kind" in node and kind not in _KINDS:
        out.append(f"{path}.kind: must be one of {[k.value for k in DependencyNode]}")
    if "id" in node:
        if not isinstance(node_id, str) or NODE_ID.fullmatch(node_id) is None:
            out.append(f"{path}.id: must be a node id such as method:<name>")
            node_id = None
        elif kind in _KINDS and node_kind(node_id) != kind:
            out.append(f"{path}.id: the prefix of {node_id!r} must be its kind {kind!r}")
    if "dependencies_complete" in node and not isinstance(node["dependencies_complete"], bool):
        out.append(f"{path}.dependencies_complete: must be a boolean")
    for name in ("label", "file"):
        if name in node:
            _text(out, f"{path}.{name}", node[name], 500)
    present = set(node)
    if kind == "evidence":
        for name, allowed in (
            ("evidence_kind", _EVIDENCE_KINDS),
            ("outcome", _OUTCOMES),
            ("applicability", _APPLICABILITY),
        ):
            if node.get(name) not in allowed:
                out.append(f"{path}.{name}: an evidence node needs one of {list(allowed)}")
        if "disputed" in node and not isinstance(node["disputed"], bool):
            out.append(f"{path}.disputed: must be a boolean")
    elif present & _EVIDENCE_FIELDS:
        out.append(f"{path}: only evidence nodes carry {sorted(present & _EVIDENCE_FIELDS)}")
    if kind == "claim":
        if "requirement" not in node:
            out.append(f"{path}.requirement: a claim node needs its requirement")
        else:
            try:
                validate_requirement(node["requirement"], known_kinds=True)
            except (ValueError, TypeError) as exc:
                out.append(f"{path}.requirement: {exc}")
        if "bound" in node and not isinstance(node["bound"], bool):
            out.append(f"{path}.bound: must be a boolean")
    elif present & _CLAIM_FIELDS:
        out.append(f"{path}: only claim nodes carry {sorted(present & _CLAIM_FIELDS)}")
    return node_id if isinstance(node_id, str) else None


def graph_problems(document: object) -> list[str]:
    """Every way ``document`` fails the graph schema or its cross-field rules."""
    out: list[str] = []
    if not isinstance(document, Mapping):
        return ["$: must be an object"]
    extra = sorted(set(document) - {"schema_version", "graph_complete", "nodes", "edges"})
    if extra:
        out.append(f"$: unknown field(s) {extra}")
    if document.get("schema_version") != GRAPH_SCHEMA_VERSION:
        out.append(f"$.schema_version: must be {GRAPH_SCHEMA_VERSION!r}")
    if not isinstance(document.get("graph_complete"), bool):
        out.append("$.graph_complete: must be a boolean")
    nodes, edges = document.get("nodes"), document.get("edges")
    if not isinstance(nodes, list) or len(nodes) > MAX_NODES:
        out.append(f"$.nodes: must be an array of at most {MAX_NODES} nodes")
        nodes = []
    if not isinstance(edges, list) or len(edges) > MAX_EDGES:
        out.append(f"$.edges: must be an array of at most {MAX_EDGES} edges")
        edges = []
    seen: set[str] = set()
    for i, node in enumerate(nodes):
        node_id = _node_problems(out, f"$.nodes[{i}]", node)
        if node_id is not None:
            if node_id in seen:
                out.append(f"$.nodes[{i}].id: duplicate node {node_id!r}")
            seen.add(node_id)
    pairs: set[tuple[str, str]] = set()
    for i, edge in enumerate(edges):
        path = f"$.edges[{i}]"
        if not isinstance(edge, Mapping):
            out.append(f"{path}: must be an object")
            continue
        extra = sorted(set(edge) - _EDGE_FIELDS)
        missing = sorted(_EDGE_FIELDS - set(edge))
        if extra:
            out.append(f"{path}: unknown field(s) {extra}")
        if missing:
            out.append(f"{path}: missing field(s) {missing}")
        ends = []
        for name in ("from", "to"):
            value = edge.get(name)
            if name not in edge:
                continue
            if not isinstance(value, str) or NODE_ID.fullmatch(value) is None:
                out.append(f"{path}.{name}: must be a node id")
            elif value not in seen:
                out.append(f"{path}.{name}: unknown node {value!r}")
            else:
                ends.append(value)
        if len(ends) == 2:
            if ends[0] == ends[1]:
                out.append(f"{path}: an edge from a node to itself")
            elif (ends[0], ends[1]) in pairs:
                out.append(f"{path}: duplicate edge {ends[0]} -> {ends[1]}")
            pairs.add((ends[0], ends[1]))
        relation = edge.get("relation")
        if "relation" in edge and (
            not isinstance(relation, str) or _RELATION.fullmatch(relation) is None
        ):
            out.append(f"{path}.relation: must match [a-z][a-z0-9_]{{0,63}}")
        if "certain" in edge and not isinstance(edge["certain"], bool):
            out.append(f"{path}.certain: must be a boolean")
    return out


@dataclass(frozen=True)
class DependencyGraph:
    """A validated dependency graph; build it with :func:`load_graph` or a builder."""

    document: Mapping[str, Any]
    nodes: Mapping[str, Mapping[str, Any]]
    dependents: Mapping[str, tuple[tuple[str, bool], ...]]
    dependencies: Mapping[str, tuple[tuple[str, bool], ...]]
    complete: bool
    digest: str

    def kind(self, node_id: str) -> str:
        return str(self.nodes[node_id]["kind"])

    def results(self) -> list[str]:
        """Every result node (claim, output, note), sorted."""
        return sorted(n for n, node in self.nodes.items() if node["kind"] in RESULT_KINDS)

    def reach(
        self,
        start: Iterable[str],
        *,
        blocked: frozenset[str] = frozenset(),
        certain_only: bool = False,
    ) -> dict[str, bool]:
        """Nodes reachable forward from ``start`` (included) -> reached only over uncertain edges.

        A blocked node is neither entered nor passed through. With
        ``certain_only`` uncertain edges are not followed (the dynamic-trace
        baseline of the evaluation, never the impact algorithm itself).
        """
        best: dict[str, bool] = {}
        stack: list[tuple[str, bool]] = [(s, False) for s in start if s not in blocked]
        while stack:
            node, possible = stack.pop()
            if node in best and (not best[node] or possible):
                continue
            best[node] = possible
            for target, certain in self.dependents.get(node, ()):
                if target in blocked or (certain_only and not certain):
                    continue
                stack.append((target, possible or not certain))
        return best

    def incomplete_reach(self) -> set[str]:
        """Nodes resting (transitively, or themselves) on a node with incomplete dependencies."""
        roots = [n for n, node in self.nodes.items() if not node["dependencies_complete"]]
        return set(self.reach(roots))

    def evidence_of(self, claim: str) -> list[str]:
        """The evidence nodes a claim rests on directly, sorted."""
        return sorted(
            source
            for source, _ in self.dependencies.get(claim, ())
            if self.kind(source) == "evidence"
        )


def load_graph(document: object) -> DependencyGraph:
    """A :class:`DependencyGraph` from a valid document; :class:`SchemaError` otherwise."""
    problems = graph_problems(document)
    if problems:
        raise SchemaError("; ".join(problems)[:2000])
    assert isinstance(document, Mapping)
    normal = normalize(document)
    # Order carries no meaning: the digest of the same graph is the same.
    normal["nodes"] = sorted(normal["nodes"], key=lambda n: n["id"])
    normal["edges"] = sorted(normal["edges"], key=lambda e: (e["from"], e["to"]))
    nodes = {n["id"]: n for n in normal["nodes"]}
    dependents: dict[str, list[tuple[str, bool]]] = {}
    dependencies: dict[str, list[tuple[str, bool]]] = {}
    for edge in normal["edges"]:
        dependents.setdefault(edge["from"], []).append((edge["to"], edge["certain"]))
        dependencies.setdefault(edge["to"], []).append((edge["from"], edge["certain"]))
    return DependencyGraph(
        document=normal,
        nodes=nodes,
        dependents={k: tuple(sorted(v)) for k, v in dependents.items()},
        dependencies={k: tuple(sorted(v)) for k, v in dependencies.items()},
        complete=bool(normal["graph_complete"]),
        digest=digest(normal),
    )


@dataclass
class GraphBuilder:
    """Collects nodes and edges from the layers below; :meth:`build` validates the result.

    Adding a node twice keeps the first addition (its attributes and its
    ``dependencies_complete``); a later builder that only refers to the node
    does not change what is known about the node's own dependencies. Use
    :meth:`mark_incomplete` to lower it. Adding an edge twice keeps it
    certain if either addition was certain.
    """

    graph_complete: bool = False
    _nodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    _edges: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def add_node(self, node_id: str, *, complete: bool, **attributes: Any) -> str:
        if node_id not in self._nodes:
            self._nodes[node_id] = {
                "id": node_id,
                "kind": node_kind(node_id),
                "dependencies_complete": complete,
                **{k: v for k, v in attributes.items() if v is not None},
            }
        return node_id

    def add_edge(self, source: str, target: str, relation: str, *, certain: bool = True) -> None:
        if source == target:
            return
        present = self._edges.get((source, target))
        if present is None:
            self._edges[(source, target)] = {
                "from": source,
                "to": target,
                "relation": relation,
                "certain": certain,
            }
        elif certain:
            present["certain"] = True

    def mark_incomplete(self, node_id: str) -> None:
        self._nodes[node_id]["dependencies_complete"] = False

    def document(self) -> dict[str, Any]:
        """The graph document, nodes and edges in a stable order."""
        return {
            "schema_version": GRAPH_SCHEMA_VERSION,
            "graph_complete": self.graph_complete,
            "nodes": [self._nodes[k] for k in sorted(self._nodes)],
            "edges": [self._edges[k] for k in sorted(self._edges)],
        }

    def build(self) -> DependencyGraph:
        return load_graph(self.document())

    # --- the layers below ---------------------------------------------------------

    def add_catalog(
        self,
        entries: Iterable[Mapping[str, Any]],
        *,
        assume_complete: bool = False,
        root: Path | None = None,
        calls: CallIndex | None = None,
    ) -> dict[str, str | None]:
        """Methods of static catalog entries; returns ``method_id -> subject revision``.

        A method rests on its implementations, the references it cites and
        the equations named by its citations; each required claim of its
        contract rests on the method. The catalog lists neither calls between
        methods nor library dependencies, so method nodes are incomplete
        unless ``assume_complete``. Pass the same project root used by the
        audit for ``x_dependency_files``. Unknown revisions with attachments
        cannot be marked complete. Pass the audit's ``calls`` index
        (:func:`ykn.evidence.subject.static_index`) to add the static call
        closures and to compute the same revisions as the audit; a method is
        then complete only with ``assume_complete`` and complete closures.
        """
        revisions: dict[str, str | None] = {}
        for entry in entries:
            method_id = entry.get("method_id")
            spec = entry.get("spec")
            if not isinstance(method_id, str) or not isinstance(spec, Mapping):
                continue
            revisions[method_id] = subject_revision(entry, root=root, calls=calls)
            method = self.add_node(f"method:{method_id}", complete=assume_complete)
            if "x_dependency_files" in spec:
                if revisions[method_id] is None:
                    self.mark_incomplete(method)
                else:
                    for name in spec["x_dependency_files"]:
                        # Keep identity stable when the file contents change.
                        source = self.add_node(
                            "dependency:file." + digest(name).split(":")[-1],
                            complete=True,
                            file=name if len(name) <= 500 else None,
                        )
                        self.add_edge(source, method, "uses")
            location = entry.get("location")
            path = location.rsplit(":", 1)[0] if isinstance(location, str) else None
            for item in spec.get("implementations") or []:
                symbol = item.get("symbol") if isinstance(item, Mapping) else None
                if not isinstance(symbol, str):
                    self.mark_incomplete(method)
                    continue
                impl = self.add_node(
                    f"implementation:{symbol}",
                    complete=assume_complete,
                    file=path if symbol == entry.get("symbol") else None,
                )
                self.add_edge(impl, method, "implements")
                if calls is not None and not self._add_closure(
                    calls.closure(symbol), impl, assume_complete
                ):
                    self.mark_incomplete(method)
            for link in spec.get("citations") or []:
                if not isinstance(link, Mapping) or not isinstance(link.get("reference_id"), str):
                    continue
                reference = self.add_node(f"reference:{link['reference_id']}", complete=True)
                self.add_edge(reference, method, str(link.get("relation") or "cites"))
                equation_id = link.get("equation_id")
                if isinstance(equation_id, str):
                    equation = self.add_node(
                        f"equation:{link['reference_id']}/{equation_id}", complete=True
                    )
                    self.add_edge(reference, equation, "states")
                    self.add_edge(equation, method, "implements_equation")
            for claim in spec.get("required_claims") or []:
                if not isinstance(claim, Mapping) or not isinstance(claim.get("claim_id"), str):
                    continue
                node = self.add_node(
                    f"claim:{claim['claim_id']}",
                    complete=True,
                    requirement=claim.get("requirement"),
                )
                self.add_edge(method, node, "asserts")
        return revisions

    def _add_closure(self, closure: Closure, impl: str, assume_complete: bool) -> bool:
        """Nodes and ``calls`` edges of one static closure; returns whether it is complete."""
        complete = closure.complete
        open_symbols = {u.symbol for u in closure.unresolved}
        named = {closure.start: impl}
        for member in closure.members:
            node_id = f"implementation:{member.symbol}"
            if NODE_ID.fullmatch(node_id) is None:
                complete = False  # a symbol the node id grammar cannot carry
                continue
            named[member.symbol] = self.add_node(
                node_id,
                complete=assume_complete,
                file=member.path if len(member.path) <= 500 else None,
            )
            if member.symbol in open_symbols:
                self.mark_incomplete(node_id)
        for caller, callee, certain in closure.calls:
            if caller in named and callee in named:
                self.add_edge(named[callee], named[caller], "calls", certain=certain)
        if not complete:
            self.mark_incomplete(impl)
        return complete

    def add_evidence(
        self,
        records: Iterable[Evidence | Mapping[str, Any]],
        revisions: Mapping[str, str | None],
        *,
        assume_complete: bool = False,
    ) -> None:
        """Evidence records, each resting on its method and on the dependencies of its scope.

        Applicability here compares subject revisions only (a different one is
        ``stale``, an unknown one ``unknown``); scope containment is the
        evidence layer's question and is not repeated. A ``version_range``
        constraint in the scope names a library the record depends on.
        """
        for item in records:
            record = item if isinstance(item, Evidence) else Evidence.from_dict(item)
            method_id = record.claim_id.split("#", 1)[0]
            current = revisions.get(method_id)
            if record.subject_revision is None or current is None:
                applicability = "unknown"
            elif record.subject_revision == current:
                applicability = "applicable"
            else:
                applicability = "stale"
            node = self.add_node(
                f"evidence:{record.evidence_id}",
                complete=assume_complete,
                evidence_kind=record.kind,
                outcome=record.outcome,
                applicability=applicability,
                disputed=False,
            )
            method = self.add_node(f"method:{method_id}", complete=assume_complete)
            self.add_edge(method, node, "subject")
            claim = f"claim:{record.claim_id}"
            if claim in self._nodes:
                self.add_edge(node, claim, "evidence_for")
            else:
                # A record for a claim the catalog does not list: the claim's
                # requirement is unknown, so it cannot be represented soundly.
                self.mark_incomplete(node)
            for name, constraint in sorted(record.to_dict()["scope"].items()):
                if isinstance(constraint, Mapping) and "version_range" in constraint:
                    library = self.add_node(f"dependency:{name}", complete=True)
                    self.add_edge(library, node, "scope_version")

    def add_run(self, document: Mapping[str, Any]) -> list[str]:
        """Every output of a valid run document; returns the output node ids.

        An output rests on the methods and sources of its lineage report and on
        its traced inputs (``dataset:<value digest>``). An incomplete trace
        makes the output's dependencies incomplete; its possible methods and
        sources become uncertain edges. An input without a digest (a
        sensitive value) cannot be named, which also makes it incomplete.
        """
        names = sorted({e["name"] for e in document["events"] if e.get("kind") == "output"})
        made: list[str] = []
        for name in names:
            report = lineage_report(document, name)
            output = self.add_node(
                f"output:{document['run_id']}/{name}", complete=bool(report["trace_complete"])
            )
            made.append(output)
            for method_id in report["methods"]:
                self.add_edge(
                    self.add_node(f"method:{method_id}", complete=False), output, "computes"
                )
            for method_id in report["possible_methods"]:
                method = self.add_node(f"method:{method_id}", complete=False)
                self.add_edge(method, output, "may_compute", certain=False)
            for reference_id in report["known_sources"]:
                ref = self.add_node(f"reference:{reference_id}", complete=True)
                self.add_edge(ref, output, "cites")
            for reference_id in report["possible_sources"]:
                ref = self.add_node(f"reference:{reference_id}", complete=True)
                self.add_edge(ref, output, "may_cite", certain=False)
            for value in report["inputs"]:
                if value["digest"] is None:
                    self.mark_incomplete(output)
                    continue
                data = self.add_node(f"dataset:{value['digest']}", complete=True)
                self.add_edge(data, output, "input")
        return made

    def add_notes(self, store: NoteStore) -> list[str]:
        """Current notes of a valid store; returns their node ids.

        Every revision's pinned dependencies become edges between note ids, as
        the note layer's ``dependents`` walks them; the sources of a note
        become reference nodes. A note declares everything it uses
        (memory/01_axiomatic_notes.md), so note nodes are complete.
        """
        for name in store.ids():
            self.add_node(f"note:{name}", complete=True)
        # NoteStore.keys() lists revisions; it is not a mapping.
        for name, rev in store.keys():  # noqa: SIM118
            note = store.get(name, rev)
            for pin in note.get("uses", []):
                key = parse_pin(pin)
                if key is not None:
                    self.add_edge(f"note:{key[0]}", f"note:{name}", "uses")
            for source in note.get("sources", []):
                ref = self.add_node(f"reference:{source}", complete=True)
                self.add_edge(ref, f"note:{name}", "cites")
        return [f"note:{name}" for name in store.ids()]
