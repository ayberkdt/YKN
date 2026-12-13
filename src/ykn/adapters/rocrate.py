"""RO-Crate 1.1 metadata of an export package (ROADMAP P5.1).

provenance/08_interop.md maps the run graph to a Workflow Run RO-Crate. The
package is described by ``ro-crate-metadata.json``: the metadata descriptor,
the root data entity (``./``, a ``Dataset``), one ``File`` entity per payload
file, the selected references and, after the Process Run Crate profile, one
``CreateAction`` per traced operation with the method as ``instrument`` and
the traced values as ``object`` and ``result``.

Input is the plain snapshot dictionary and the list of written files; only the
standard library is used and nothing above ``_core`` is imported.

:func:`check_rocrate` applies the structural rules of the RO-Crate 1.1
specification that can be checked without the RO-Crate validator (which is
not installed); a package that only passes these checks is labelled
``partial``, never ``validated``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any, Final
from urllib.parse import quote

__all__ = [
    "CRATE_CONTEXT",
    "CRATE_PROFILE",
    "METADATA_FILE",
    "PROCESS_RUN_PROFILE",
    "ROCRATE_CHECKS",
    "check_rocrate",
    "to_rocrate",
]

METADATA_FILE: Final = "ro-crate-metadata.json"
CRATE_PROFILE: Final = "https://w3id.org/ro/crate/1.1"
CRATE_CONTEXT: Final = "https://w3id.org/ro/crate/1.1/context"
PROCESS_RUN_PROFILE: Final = "https://w3id.org/ro/wfrun/process/0.5"
_DATE: Final = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})?)?$"
)
_URI: Final = re.compile(r"^[a-z][a-z0-9+.-]*:")
_KIND_TYPE: Final[Mapping[str, str]] = {
    "article": "ScholarlyArticle",
    "book": "Book",
    "software": "SoftwareSourceCode",
    "dataset": "Dataset",
    "thesis": "Thesis",
    "report": "Report",
    "standard": "CreativeWork",
    "other": "CreativeWork",
}
_STATUS: Final[Mapping[str, str]] = {
    "ok": "http://schema.org/CompletedActionStatus",
    "error": "http://schema.org/FailedActionStatus",
}

ROCRATE_CHECKS: Final = (
    "@context is the RO-Crate 1.1 context and @graph is a flat list of entities",
    "every entity has a unique string @id and an @type",
    "the metadata descriptor conformsTo RO-Crate 1.1 and is about the root ./",
    "the root data entity is a Dataset with name, description, datePublished and license",
    "datePublished is an ISO 8601 date or date-time",
    "every hasPart item is a File or Dataset entity with a relative path inside the crate",
    "every listed file exists in the package directory (when the directory is given)",
    "every local @id reference resolves to an entity of the graph",
    "every CreateAction has an instrument; the root conformsTo the Process Run Crate profile",
)


def _ref(target: str) -> dict[str, str]:
    return {"@id": target}


def _local(kind: str, *parts: str) -> str:
    return "#" + "-".join([kind, *(quote(p, safe=".-_") for p in parts)])


def to_rocrate(
    snapshot: Mapping[str, Any],
    files: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """``ro-crate-metadata.json`` for a package of ``files``.

    Each file is a mapping with ``path``, ``bytes`` and ``media_type``.
    """
    export = snapshot.get("export", {})
    project = snapshot.get("project", {})
    entities: dict[str, dict[str, Any]] = {}

    def add(entity: dict[str, Any]) -> None:
        entities.setdefault(entity["@id"], entity)

    name = project.get("name") or "project"
    root: dict[str, Any] = {
        "@id": "./",
        "@type": "Dataset",
        "name": f"YKN evidence export of {name}",
        "description": (
            "Metadata-only export of the method catalog, citations, evidence records and "
            "traced runs (provenance/08_interop.md); raw inputs are not included."
        ),
        "datePublished": export.get("generated_at"),
        "conformsTo": [_ref(PROCESS_RUN_PROFILE)],
        "hasPart": [],
        "mentions": [],
    }
    license_id = project.get("license")
    if isinstance(license_id, str) and re.fullmatch(r"[A-Za-z0-9.+-]{1,64}", license_id):
        url = f"https://spdx.org/licenses/{license_id}"
        root["license"] = _ref(url)
        add({"@id": url, "@type": "CreativeWork", "name": license_id})
    add(
        {
            "@id": METADATA_FILE,
            "@type": "CreativeWork",
            "conformsTo": _ref(CRATE_PROFILE),
            "about": _ref("./"),
        }
    )
    for item in sorted(files, key=lambda f: str(f["path"])):
        path = str(item["path"])
        if path == METADATA_FILE:
            continue
        root["hasPart"].append(_ref(path))
        entity: dict[str, Any] = {"@id": path, "@type": "File", "name": path}
        if item.get("media_type"):
            entity["encodingFormat"] = item["media_type"]
        if item.get("bytes") is not None:
            entity["contentSize"] = str(item["bytes"])
        add(entity)

    citations = []
    for ref in snapshot.get("references", []):
        if not ref.get("selected"):
            continue
        doi = (ref.get("identifiers") or {}).get("doi")
        rid = (
            f"https://doi.org/{doi}" if isinstance(doi, str) else _local("ref", ref["reference_id"])
        )
        entity = {
            "@id": rid,
            "@type": _KIND_TYPE.get(str(ref.get("kind")), "CreativeWork"),
            "name": ref.get("title"),
            "identifier": ref["reference_id"],
            "author": list(ref.get("authors", [])),
        }
        if ref.get("year") is not None:
            entity["datePublished"] = str(ref["year"])
        add(entity)
        citations.append(_ref(rid))
    if citations:
        root["citation"] = sorted(citations, key=lambda r: r["@id"])

    for run in snapshot.get("runs", []):
        rid = run["run_id"]
        values: dict[str, str] = {}
        for event in run.get("events", []):
            if event["kind"] == "input":
                values[event["value"]["value_id"]] = _value(add, rid, event["value"])
        for event in run.get("events", []):
            if event["kind"] != "operation":
                continue
            instrument = _local("method", event["method_id"])
            add({"@id": instrument, "@type": "SoftwareApplication", "name": event["method_id"]})
            outputs = [_value(add, rid, out) for out in event.get("outputs", [])]
            for out, vid in zip(event.get("outputs", []), outputs, strict=True):
                values[out["value_id"]] = vid
            action: dict[str, Any] = {
                "@id": _local("action", rid, event["event_id"]),
                "@type": "CreateAction",
                "name": f"{event['method_id']} in {rid}",
                "instrument": _ref(instrument),
                "object": [_ref(values[v]) for v in event.get("inputs", []) if v in values],
                "result": [_ref(v) for v in outputs],
            }
            if event.get("status") in _STATUS:
                action["actionStatus"] = _ref(_STATUS[event["status"]])
            for key, prop in (("started_at", "startTime"), ("ended_at", "endTime")):
                if isinstance(event.get(key), str):
                    action[prop] = event[key]
            add(action)
            root["mentions"].append(_ref(action["@id"]))
    if not root["mentions"]:
        del root["mentions"]
    add(root)
    # Process Run Crate 0.5, MUST 2.1: the profile is a contextual CreativeWork.
    add(
        {
            "@id": PROCESS_RUN_PROFILE,
            "@type": "CreativeWork",
            "name": "Process Run Crate",
            "version": "0.5",
        }
    )
    graph = [entities[k] for k in sorted(entities, key=_order)]
    return {"@context": CRATE_CONTEXT, "@graph": graph}


def _order(entity_id: str) -> tuple[int, str]:
    first = {METADATA_FILE: 0, "./": 1}
    return first.get(entity_id, 2), entity_id


def _value(add: Any, run_id: str, value: Mapping[str, Any]) -> str:
    vid = _local("value", run_id, value["value_id"])
    entity = {
        "@id": vid,
        "@type": "PropertyValue",
        "name": value.get("semantic") or value["value_id"],
        "propertyID": value["value_id"],
    }
    if isinstance(value.get("digest"), str):
        entity["value"] = value["digest"]
    add(entity)
    return vid


# --- structural check -------------------------------------------------------------------


def _types(entity: Mapping[str, Any]) -> set[str]:
    value = entity.get("@type")
    if isinstance(value, str):
        return {value}
    if isinstance(value, list) and all(isinstance(t, str) for t in value):
        return set(value)
    return set()


def _refs(value: object) -> Iterable[str]:
    for item in value if isinstance(value, list) else [value]:
        if isinstance(item, dict) and isinstance(item.get("@id"), str):
            yield item["@id"]


def _safe_path(path: str) -> bool:
    if _URI.match(path) or path.startswith(("/", "#")) or "\\" in path:
        return False
    parts = PurePosixPath(path).parts
    return bool(parts) and ".." not in parts


def check_rocrate(document: object, package_dir: Path | None = None) -> list[str]:
    """Problems found by the structural rules :data:`ROCRATE_CHECKS`; empty when none."""
    if not isinstance(document, dict) or set(document) != {"@context", "@graph"}:
        return ["top level must be an object with exactly @context and @graph"]
    problems: list[str] = []
    context = document["@context"]
    contexts = context if isinstance(context, list) else [context]
    if CRATE_CONTEXT not in contexts:
        problems.append(f"@context must include {CRATE_CONTEXT}")
    graph = document["@graph"]
    if not isinstance(graph, list):
        return [*problems, "@graph must be a list"]
    by_id: dict[str, Mapping[str, Any]] = {}
    for index, entity in enumerate(graph):
        if not isinstance(entity, dict) or not isinstance(entity.get("@id"), str):
            problems.append(f"@graph[{index}]: an entity is an object with a string @id")
            continue
        eid = entity["@id"]
        if eid in by_id:
            problems.append(f"{eid}: @id is not unique")
        if not _types(entity):
            problems.append(f"{eid}: @type is missing")
        for key, value in entity.items():
            items = value if isinstance(value, list) else [value]
            for item in items:
                if isinstance(item, dict) and set(item) - {"@id"} and key not in ("@context",):
                    problems.append(f"{eid}: {key} nests an entity; the graph must be flat")
        by_id[eid] = entity
    descriptor = by_id.get(METADATA_FILE)
    if descriptor is None:
        problems.append(f"the metadata descriptor {METADATA_FILE} is missing")
    else:
        if "CreativeWork" not in _types(descriptor):
            problems.append("the metadata descriptor is a CreativeWork")
        if not any(r.startswith(CRATE_PROFILE) for r in _refs(descriptor.get("conformsTo"))):
            problems.append(f"the metadata descriptor must conformTo {CRATE_PROFILE}")
        if list(_refs(descriptor.get("about"))) != ["./"]:
            problems.append("the metadata descriptor must be about ./")
    root = by_id.get("./")
    if root is None:
        problems.append("the root data entity ./ is missing")
        return problems
    if "Dataset" not in _types(root):
        problems.append("the root data entity is a Dataset")
    for key in ("name", "description", "datePublished", "license"):
        if key not in root:
            problems.append(f"the root data entity has no {key}")
    published = root.get("datePublished")
    if "datePublished" in root and not (isinstance(published, str) and _DATE.match(published)):
        problems.append("datePublished is not an ISO 8601 date or date-time")
    for part in _refs(root.get("hasPart")):
        entity = by_id.get(part)
        if entity is None:
            problems.append(f"hasPart {part} is not an entity of the graph")
            continue
        if not _types(entity) & {"File", "Dataset"}:
            problems.append(f"hasPart {part} is neither a File nor a Dataset")
        if not _safe_path(part):
            problems.append(f"hasPart {part} is not a relative path inside the crate")
        elif package_dir is not None and not (package_dir / part).exists():
            problems.append(f"hasPart {part} does not exist in the package")
    for eid, entity in by_id.items():
        for key, value in entity.items():
            if key in ("@id", "@type"):
                continue
            for target in _refs(value):
                local = target.startswith("#") or not _URI.match(target)
                if local and target not in by_id:
                    problems.append(f"{eid}: {key} -> {target} does not resolve")
        if "CreateAction" in _types(entity) and not list(_refs(entity.get("instrument"))):
            problems.append(f"{eid}: a CreateAction needs an instrument")
    actions = [e for e, ent in by_id.items() if "CreateAction" in _types(ent)]
    if actions:
        if PROCESS_RUN_PROFILE not in set(_refs(root.get("conformsTo"))):
            problems.append(f"the root must conformTo {PROCESS_RUN_PROFILE} when it has actions")
        profile = by_id.get(PROCESS_RUN_PROFILE)
        if profile is None or "CreativeWork" not in _types(profile):
            problems.append(f"{PROCESS_RUN_PROFILE} must be a CreativeWork entity in the graph")
        missing = sorted(set(actions) - set(_refs(root.get("mentions"))))
        if missing:
            problems.append(f"the root does not mention {len(missing)} action(s)")
    return problems
