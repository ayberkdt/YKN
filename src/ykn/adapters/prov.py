"""W3C PROV mapping of an export snapshot, as PROV-O in JSON-LD (ROADMAP P5.1).

provenance/08_interop.md maps values and files to ``prov:Entity``, operations
and reviews to ``prov:Activity``, software and persons to ``prov:Agent``;
claims and scope are a named extension. The document names W3C PROV and no
serialization; PROV-O (a W3C Recommendation, 2013-04-30) written as JSON-LD
is used because its classes, properties, domains and ranges are normative
and can be checked without a library.

Input is the plain snapshot dictionary built by :mod:`ykn.reporting.snapshot`;
this module imports nothing above ``_core`` and only the standard library, so
no dependency leaks into the core layers.

Mapping (``ykn:`` is the extension namespace; its IRI is a placeholder under
``example.invalid`` because no vocabulary has been published, one reason the
output is labelled ``partial``):

=====================================  ==========================================
YKN record                             PROV-O
=====================================  ==========================================
method implementation                  ``prov:SoftwareAgent`` + ``ykn:Method``
reference                              ``prov:Entity`` + ``ykn:Reference``;
                                       methods ``prov:wasInfluencedBy`` it
claim                                  ``prov:Entity`` + ``ykn:Claim`` (extension)
evidence record                        ``prov:Entity`` + ``ykn:Evidence``,
                                       ``prov:wasGeneratedBy`` its check activity
check or review                        ``prov:Activity`` + ``ykn:Check``,
                                       ``prov:wasAssociatedWith`` the producer
revoked evidence                       ``prov:wasInvalidatedBy`` a
                                       ``ykn:Revocation`` activity
superseding evidence                   ``prov:wasRevisionOf`` the old record
traced run / operation                 ``prov:Activity`` (+ ``ykn:Run``/``ykn:Operation``)
traced value                           ``prov:Entity`` + ``ykn:Value``; ``prov:used``,
                                       ``prov:wasGeneratedBy``, ``prov:wasDerivedFrom``
=====================================  ==========================================

:func:`check_prov` applies the structural rules that can be justified from
PROV-O and PROV-CONSTRAINTS as written; it is not an external validator.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any, Final
from urllib.parse import quote

__all__ = [
    "PROV_CONTEXT",
    "PROV_PROFILE",
    "YKN_NAMESPACE",
    "check_prov",
    "node_id",
    "to_prov",
]

PROV_PROFILE: Final = "PROV-O (W3C Recommendation 2013-04-30) serialized as JSON-LD"
PROV_NS: Final = "http://www.w3.org/ns/prov#"
XSD_NS: Final = "http://www.w3.org/2001/XMLSchema#"
RDFS_NS: Final = "http://www.w3.org/2000/01/rdf-schema#"
#: Placeholder namespace of the extension terms (no vocabulary is published).
YKN_NAMESPACE: Final = "https://example.invalid/ykn/ns#"
PROV_CONTEXT: Final[Mapping[str, str]] = {
    "prov": PROV_NS,
    "xsd": XSD_NS,
    "rdfs": RDFS_NS,
    "ykn": YKN_NAMESPACE,
}

# PROV-O classes: name -> core class it specializes (PROV-O, sections 3.1-3.3).
_CLASSES: Final[Mapping[str, str]] = {
    "prov:Entity": "prov:Entity",
    "prov:Activity": "prov:Activity",
    "prov:Agent": "prov:Agent",
    "prov:SoftwareAgent": "prov:Agent",
    "prov:Person": "prov:Agent",
    "prov:Organization": "prov:Agent",
    "prov:Plan": "prov:Entity",
    "prov:Collection": "prov:Entity",
    "prov:Bundle": "prov:Entity",
}
_ANY: Final = frozenset({"prov:Entity", "prov:Activity", "prov:Agent"})
# Object properties used here: (domain, range) as core classes (PROV-O).
_OBJECT_PROPERTIES: Final[Mapping[str, tuple[frozenset[str], frozenset[str]]]] = {
    "prov:used": (frozenset({"prov:Activity"}), frozenset({"prov:Entity"})),
    "prov:wasGeneratedBy": (frozenset({"prov:Entity"}), frozenset({"prov:Activity"})),
    "prov:wasDerivedFrom": (frozenset({"prov:Entity"}), frozenset({"prov:Entity"})),
    "prov:wasRevisionOf": (frozenset({"prov:Entity"}), frozenset({"prov:Entity"})),
    "prov:wasAttributedTo": (frozenset({"prov:Entity"}), frozenset({"prov:Agent"})),
    "prov:wasAssociatedWith": (frozenset({"prov:Activity"}), frozenset({"prov:Agent"})),
    "prov:wasInformedBy": (frozenset({"prov:Activity"}), frozenset({"prov:Activity"})),
    "prov:wasInvalidatedBy": (frozenset({"prov:Entity"}), frozenset({"prov:Activity"})),
    "prov:actedOnBehalfOf": (frozenset({"prov:Agent"}), frozenset({"prov:Agent"})),
    "prov:wasInfluencedBy": (_ANY, _ANY),
}
# Datatype properties used here: domain (PROV-O); range xsd:dateTime.
_TIME_PROPERTIES: Final[Mapping[str, str]] = {
    "prov:startedAtTime": "prov:Activity",
    "prov:endedAtTime": "prov:Activity",
    "prov:generatedAtTime": "prov:Entity",
    "prov:invalidatedAtTime": "prov:Entity",
}
_OTHER_PROPERTIES: Final = frozenset({"rdfs:label", "rdfs:comment", "rdfs:seeAlso", "prov:value"})
_DATETIME: Final = re.compile(
    r"^-?[0-9]{4,}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})?$"
)
_SAFE: Final = ".-_"

#: The rules :func:`check_prov` applies, for the conformance record.
PROV_CHECKS: Final = (
    "top level is exactly @context and @graph; @context binds prov, xsd and ykn",
    "every node has a unique @id and a list of known @type values",
    "every node has a PROV core class (Entity, Activity or Agent, or a PROV-O subclass)",
    "Entity and Activity are disjoint (PROV-CONSTRAINTS, entity-activity-disjoint)",
    "every prov: property is a PROV-O term; other prefixes are rdfs: or ykn: only",
    "object properties respect the PROV-O domain and range",
    "time properties are xsd:dateTime literals in lexical form on the PROV-O domain",
    "every reference to a ykn: node resolves inside the graph",
)


def node_id(kind: str, *parts: str) -> str:
    """The compact IRI of a node: ``ykn:<kind>/<part>/...``, parts percent-encoded."""
    return "ykn:" + "/".join([kind, *(quote(p, safe=_SAFE) for p in parts)])


def _ref(target: str) -> dict[str, str]:
    return {"@id": target}


def _time(value: object) -> dict[str, str] | None:
    if isinstance(value, str) and _DATETIME.match(value):
        return {"@value": value, "@type": "xsd:dateTime"}
    return None


def _json_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class _Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}

    def node(self, nid: str, types: Iterable[str], **props: Any) -> dict[str, Any]:
        node = self.nodes.get(nid)
        if node is None:
            node = {"@id": nid, "@type": []}
            self.nodes[nid] = node
        for t in types:
            if t not in node["@type"]:
                node["@type"].append(t)
        for key, value in props.items():
            if value is not None:
                node[key.replace("__", ":")] = value
        return node

    def link(self, nid: str, prop: str, target: str) -> None:
        node = self.nodes[nid]
        items = node.setdefault(prop, [])
        if _ref(target) not in items:
            items.append(_ref(target))

    def document(self) -> dict[str, Any]:
        graph = []
        for nid in sorted(self.nodes):
            node = self.nodes[nid]
            out: dict[str, Any] = {}
            for key in sorted(node):
                value = node[key]
                if isinstance(value, list) and key != "@type":
                    value = sorted(value, key=lambda v: _json_text(v))
                out[key] = value
            graph.append(out)
        return {"@context": dict(PROV_CONTEXT), "@graph": graph}


def _agent_for(graph: _Graph, name: str, kind: str) -> str:
    nid = node_id("agent", name)
    graph.node(nid, [kind], rdfs__label=name)
    return nid


def _value_node(
    graph: _Graph, values: dict[str, str], run_id: str, value: Mapping[str, Any]
) -> str:
    vid = value["value_id"]
    vnid = node_id("value", run_id, vid)
    graph.node(
        vnid,
        ["prov:Entity", "ykn:Value"],
        ykn__id=vid,
        ykn__semantic=value.get("semantic"),
        ykn__digest=value.get("digest"),
        ykn__sensitive=value.get("sensitive"),
    )
    values[vid] = vnid
    return vnid


def to_prov(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """The PROV-O JSON-LD document of ``snapshot`` (deterministic: sorted nodes and lists)."""
    graph = _Graph()
    export = snapshot.get("export", {})
    _agent_for(graph, str(export.get("generator", "ykn-export")), "prov:SoftwareAgent")

    for ref in snapshot.get("references", []):
        rid = ref["reference_id"]
        nid = node_id("reference", rid)
        props: dict[str, Any] = {
            "ykn__id": rid,
            "ykn__kind": ref.get("kind"),
            "rdfs__label": ref.get("title"),
            "ykn__bibliographicCheck": (ref.get("bibliographic_check") or {}).get("status"),
            "ykn__selected": bool(ref.get("selected")),
        }
        doi = (ref.get("identifiers") or {}).get("doi")
        if isinstance(doi, str):
            props["ykn__doi"] = doi
        graph.node(nid, ["prov:Entity", "ykn:Reference"], **props)

    for method in snapshot.get("methods", []):
        mid = method["method_id"]
        nid = node_id("method", mid)
        graph.node(
            nid,
            ["prov:SoftwareAgent", "ykn:Method"],
            ykn__id=mid,
            ykn__operation=method.get("operation"),
            ykn__revision=method.get("revision"),
            ykn__lifecycle=method.get("lifecycle"),
            ykn__location=method.get("location"),
        )
    for link in snapshot.get("citations", []):
        mnid = node_id("method", link["method_id"])
        rnid = node_id("reference", link["reference_id"])
        if mnid in graph.nodes and rnid in graph.nodes:
            graph.link(mnid, "prov:wasInfluencedBy", rnid)

    for claim in snapshot.get("claims", []):
        cid = claim["claim_id"]
        graph.node(
            node_id("claim", cid),
            ["prov:Entity", "ykn:Claim"],
            ykn__id=cid,
            ykn__support=claim.get("support"),
            ykn__scope=_json_text(claim.get("scope", {})),
            ykn__requirement=_json_text(claim.get("requirement", {})),
        )

    for state in snapshot.get("evidence", []):
        eid = state["evidence_id"]
        record = state.get("evidence") or {}
        enid = node_id("evidence", eid)
        graph.node(
            enid,
            ["prov:Entity", "ykn:Evidence"],
            ykn__id=eid,
            ykn__status=state.get("status"),
            ykn__kind=record.get("kind"),
            ykn__outcome=record.get("outcome"),
            ykn__trust=record.get("trust"),
            ykn__subjectRevision=record.get("subject_revision"),
            ykn__artifactDigest=record.get("artifact_digest"),
            ykn__scope=_json_text(record.get("scope", {})),
            ykn__disputed=list(state.get("disputed", [])) or None,
        )
        claim_id = record.get("claim_id")
        if isinstance(claim_id, str):
            cnid = node_id("claim", claim_id)
            if cnid not in graph.nodes:
                graph.node(cnid, ["prov:Entity", "ykn:Claim"], ykn__id=claim_id)
            graph.link(enid, "ykn:aboutClaim", cnid)
        if record:
            check = node_id("check", eid)
            graph.node(
                check,
                ["prov:Activity", "ykn:Check"],
                prov__endedAtTime=_time(record.get("executed_at")),
                ykn__producer=record.get("producer"),
            )
            graph.link(enid, "prov:wasGeneratedBy", check)
            if isinstance(record.get("producer"), str):
                graph.link(
                    check,
                    "prov:wasAssociatedWith",
                    _agent_for(graph, record["producer"], "prov:SoftwareAgent"),
                )
            if isinstance(record.get("reviewer"), str):
                graph.link(
                    check,
                    "prov:wasAssociatedWith",
                    _agent_for(graph, record["reviewer"], "prov:Agent"),
                )
        if state.get("revoked"):
            revocation = node_id("revocation", eid)
            graph.node(
                revocation,
                ["prov:Activity", "ykn:Revocation"],
                ykn__reason=sorted(state["revoked"]),
            )
            graph.link(enid, "prov:wasInvalidatedBy", revocation)
    for state in snapshot.get("evidence", []):
        for newer in state.get("superseded_by", []):
            nnid = node_id("evidence", newer)
            if nnid in graph.nodes:
                graph.link(nnid, "prov:wasRevisionOf", node_id("evidence", state["evidence_id"]))

    complete_of: dict[tuple[str, str], Mapping[str, Any]] = {
        (item["run_id"], item["output"]): item["report"] for item in snapshot.get("lineage", [])
    }
    for run in snapshot.get("runs", []):
        rid = run["run_id"]
        rnid = node_id("run", rid)
        graph.node(
            rnid,
            ["prov:Activity", "ykn:Run"],
            ykn__id=rid,
            ykn__status=run.get("status"),
            ykn__truncated=run.get("truncated"),
            prov__startedAtTime=_time(run.get("started_at")),
            prov__endedAtTime=_time(run.get("ended_at")),
        )
        producer = str(run.get("producer", "unknown producer"))
        graph.link(
            rnid, "prov:wasAssociatedWith", _agent_for(graph, producer, "prov:SoftwareAgent")
        )
        values: dict[str, str] = {}
        for event in run.get("events", []):
            if event["kind"] == "input":
                _value_node(graph, values, rid, event["value"])
        for event in run.get("events", []):
            if event["kind"] != "operation":
                continue
            onid = node_id("operation", rid, event["event_id"])
            graph.node(
                onid,
                ["prov:Activity", "ykn:Operation"],
                ykn__id=event["event_id"],
                ykn__status=event.get("status"),
                ykn__opaque=event.get("opaque"),
                prov__startedAtTime=_time(event.get("started_at")),
                prov__endedAtTime=_time(event.get("ended_at")),
            )
            graph.link(onid, "ykn:partOfRun", rnid)
            method = node_id("method", event["method_id"])
            if method not in graph.nodes:
                graph.node(method, ["prov:SoftwareAgent", "ykn:Method"], ykn__id=event["method_id"])
            graph.link(onid, "prov:wasAssociatedWith", method)
            for vid in event.get("inputs", []):
                if vid in values:
                    graph.link(onid, "prov:used", values[vid])
            for out in event.get("outputs", []):
                vnid = _value_node(graph, values, rid, out)
                graph.link(vnid, "prov:wasGeneratedBy", onid)
                for dep in out.get("depends_on", []):
                    if dep in values:
                        graph.link(vnid, "prov:wasDerivedFrom", values[dep])
        for event in run.get("events", []):
            if event["kind"] == "output" and event["value_id"] in values:
                vnid = values[event["value_id"]]
                report = complete_of.get((rid, event["name"]))
                node = graph.nodes[vnid]
                names = node.setdefault("ykn:outputName", [])
                if event["name"] not in names:
                    names.append(event["name"])
                if report is not None:
                    node["ykn:traceComplete"] = bool(report.get("trace_complete"))
    return graph.document()


# --- structural check ----------------------------------------------------------------


def _core_classes(types: Iterable[str]) -> set[str]:
    return {_CLASSES[t] for t in types if t in _CLASSES}


def check_prov(document: object) -> list[str]:
    """Problems found by the structural rules :data:`PROV_CHECKS`; empty when none."""
    problems: list[str] = []
    if not isinstance(document, dict) or set(document) != {"@context", "@graph"}:
        return ["top level must be an object with exactly @context and @graph"]
    context = document["@context"]
    if not isinstance(context, dict) or any(
        context.get(k) != v for k, v in (("prov", PROV_NS), ("xsd", XSD_NS))
    ):
        problems.append("@context must bind prov and xsd to their W3C namespaces")
    if not isinstance(context, dict) or not isinstance(context.get("ykn"), str):
        problems.append("@context must bind the ykn extension prefix")
    nodes = document["@graph"]
    if not isinstance(nodes, list):
        return [*problems, "@graph must be a list"]
    classes: dict[str, set[str]] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict) or not isinstance(node.get("@id"), str):
            problems.append(f"@graph[{index}]: a node is an object with a string @id")
            continue
        nid = node["@id"]
        if nid in classes:
            problems.append(f"{nid}: @id is not unique")
        types = node.get("@type")
        if not isinstance(types, list) or not all(isinstance(t, str) for t in types):
            problems.append(f"{nid}: @type is a list of strings")
            types = []
        for t in types:
            if t not in _CLASSES and not t.startswith("ykn:"):
                problems.append(f"{nid}: unknown class {t}")
        core = _core_classes(types)
        if not core:
            problems.append(f"{nid}: no PROV core class")
        if {"prov:Entity", "prov:Activity"} <= core:
            problems.append(f"{nid}: Entity and Activity are disjoint")
        classes[nid] = core
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("@id"), str):
            continue
        nid = node["@id"]
        for key, value in node.items():
            if key in ("@id", "@type"):
                continue
            prefix = key.split(":", 1)[0]
            if prefix not in ("prov", "rdfs", "ykn") or ":" not in key:
                problems.append(f"{nid}: property {key} has no allowed prefix")
                continue
            known_prov = {*_OBJECT_PROPERTIES, *_TIME_PROPERTIES, *_OTHER_PROPERTIES}
            if prefix == "prov" and key not in known_prov:
                problems.append(f"{nid}: {key} is not a PROV-O term used by this mapping")
                continue
            if key in _TIME_PROPERTIES:
                if _TIME_PROPERTIES[key] not in classes[nid]:
                    problems.append(f"{nid}: {key} outside its domain {_TIME_PROPERTIES[key]}")
                if not (
                    isinstance(value, dict)
                    and value.get("@type") == "xsd:dateTime"
                    and isinstance(value.get("@value"), str)
                    and _DATETIME.match(value["@value"])
                ):
                    problems.append(f"{nid}: {key} is not an xsd:dateTime literal")
                continue
            refs = value if isinstance(value, list) else [value]
            targets = [r["@id"] for r in refs if isinstance(r, dict) and "@id" in r]
            if key in _OBJECT_PROPERTIES:
                domain, rng = _OBJECT_PROPERTIES[key]
                if not classes[nid] & domain:
                    problems.append(f"{nid}: {key} outside its domain")
                if len(targets) != len(refs):
                    problems.append(f"{nid}: {key} takes node references only")
                for target in targets:
                    if target not in classes:
                        problems.append(f"{nid}: {key} -> {target} does not resolve")
                    elif not classes[target] & rng:
                        problems.append(f"{nid}: {key} -> {target} outside its range")
                continue
            for target in targets:
                if target.startswith("ykn:") and target not in classes:
                    problems.append(f"{nid}: {key} -> {target} does not resolve")
    return problems
