"""Ingest a frozen, locally tested Uncertis snapshot into a new YKN workspace.

The actor imports declarations as local records, never independent reviews.
The SDK re-evaluates applicability from the source files and event log.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from ykn_workspace import Workspace

from ykn._core.config import load_config, project_path
from ykn.catalog.build import load_catalog
from ykn.evidence.audit import run_audit

PROJECT = "uncertis"
PILOT = ".science/uncertis-pilot"
Doc = dict[str, Any]


def read(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8-sig"))


def link(kind: str, target: str) -> dict[str, str]:
    return {"relation": kind, "target": target + "@1"}


def checked(root: Path, name: str, expected: str) -> bytes:
    p = project_path(root, name)
    if p.resolve() != p or p.stat().st_size > 16 * 1024 * 1024:
        raise ValueError(name)
    data = p.read_bytes()
    if "sha256:" + hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"changed input {name}")
    return data


def collect(root: Path, db: Workspace) -> tuple[list[Doc], Doc]:
    manifest = read(root / "source-manifest.json")
    for name, expected in manifest["files"].items():
        checked(root, name, expected)
    config = load_config(cwd=root)
    catalog = load_catalog(root / PILOT / "catalog.json")
    audit = run_audit(config, policy="development")
    if audit.catalog_digest != catalog.digest:
        raise ValueError("stale catalog")
    methods = {item["method_id"]: item for item in catalog.methods()}
    contracts = read(root / "science/ykn/contracts.json")
    if set(methods) != set(contracts):
        raise ValueError("pilot method set differs from catalog")
    records = []

    def add(key: str, kind: str, text: str, locator: str, **extra: Any) -> None:
        records.append(dict(id=key, rev=1, kind=kind, text=text, locator=locator, **extra))

    sources = {}
    for item in methods.values():
        spec = item["spec"]
        for ref in spec["x_research"]:
            filename = ref["path"]
            if filename in sources:
                continue
            data = checked(root, filename, manifest["files"][filename])
            key = "source." + hashlib.sha256(filename.encode()).hexdigest()[:16]
            sources[filename] = key
            title = filename
            if filename.endswith(".md"):
                title = data.decode("utf-8-sig").splitlines()[0].lstrip("# ")
            kind = {"adr": "decision", "benchmark": "run"}.get(ref["kind"], "source")
            add(key, kind, title, filename, artifact=db.put(data), meta={"category": ref["kind"]})

    for key, item in methods.items():
        spec = item["spec"]
        # Two theorems can share a source file. The full contract preserves
        # their distinct locators while the dependency graph pins that file once.
        paths = sorted({r["path"] for r in spec["x_research"]})
        links = [link("cites", sources[path]) for path in paths]
        links.extend({"relation": "related_to", "target": "note:" + pin} for pin in spec["x_notes"])
        path = item["location"].rsplit(":", 1)[0]
        deps = {p: manifest["files"][p] for p in spec["x_dependency_files"]}
        add(
            key,
            "method",
            spec["summary"],
            item["location"],
            links=links,
            artifact=db.put(checked(root, path, manifest["files"][path])),
            meta={
                "contract": spec,
                "exports": item["exports"],
                "dependencies": deps,
                "catalog_digest": catalog.digest,
                "base_commit": manifest["base_commit"],
            },
        )
    for note in read(root / "science/ykn/notes.json"):
        links = [{"relation": "uses", "target": "note:" + pin} for pin in note.get("uses", [])]
        if "goal" in note:
            links.append({"relation": "goal", "target": "note:" + note["goal"]})
        if note["id"] in methods:
            links.append(link("uses", note["id"]))
        if note.get("outcome") == "fail":
            links.append(
                link("cites", sources["docs/research/orbital-directional-cubature/README.md"])
            )
        if note["rev"] != 1:
            raise ValueError("expected the original pilot notes")
        add(
            "note:" + note["id"],
            note["kind"],
            note["statement"],
            "science/ykn/notes.json#" + note["id"],
            links=links,
            meta=note,
        )

    events = {}
    for path in sorted((root / PILOT / "evidence/events").glob("*.json")):
        event = read(path)
        if event["action"] == "created":
            events[event["evidence_id"]] = event["evidence"]
    for row in audit.claims:
        claim = row["claim_id"]
        method = row["method_id"]
        spec = methods[method]["spec"]
        item = next(r for r in spec["required_claims"] if r["claim_id"] == claim)
        add(
            claim,
            "claim",
            item["proposition"],
            row["path"] + "#" + claim,
            links=[link("uses", method)],
            meta={name: row[name] for name in ("requirement", "scope", "subject_revision")},
        )
        for state in row["evidence"]:
            ev = events[state["evidence_id"]]
            if ev["claim_id"] != claim:
                raise ValueError("incorrect evidence link")
            raw = checked(root, ev["artifact_uri"], ev["artifact_digest"])
            meta = {
                **ev,
                "applicability": state["applicability"] if state["counted"] else "excluded",
                "revoked": state["status"] == "revoked",
                "disputed": bool(state["disputed"]),
            }
            rel = "challenges" if ev["outcome"] == "fail" else "supports"
            add(
                ev["evidence_id"],
                "evidence",
                f"{ev['outcome']} {ev['kind']} {claim}",
                ev["artifact_uri"],
                links=[link(rel, claim)],
                artifact=db.put(raw),
                meta=meta,
            )
    return records, audit.to_dict()


def import_snapshot(root: Path, dest: Path) -> Doc:
    db = Workspace.open(dest, PROJECT, create=True)
    records, audit = collect(root.resolve(), db)
    proposals = db.stage(records, dry_run=False)["proposals"]
    ids = sorted(proposals)
    key = hashlib.sha256("".join(ids).encode()).hexdigest()
    receipt = db.commit_proposals(ids, actor="uncertis-local-import", idempotency_key=key)
    if not db.doctor()["ok"]:
        raise ValueError("workspace integrity failure")
    statuses = {}
    for item in audit["claims"]:
        cid = item["claim_id"]
        status = db.explain(cid)["decision"]["status"]
        if status != item["support"]:
            raise ValueError(f"kernel disagreement for {cid}: {status}")
        statuses[cid] = status
    summary = {
        "catalog_digest": audit["catalog_digest"],
        "snapshot": receipt["seq"],
        "records": dict(Counter(r["kind"] for r in records)),
        "support": statuses,
        "audit": audit["summary"],
    }
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "copy.zip"
        summary["backup"] = db.export(archive)
        copy = Workspace.restore(archive, Path(tmp) / "check", PROJECT)
        if copy.resume() != db.resume():
            raise ValueError("resume changed after restore")
        for claim in statuses:
            if copy.explain(claim) != db.explain(claim):
                raise ValueError("claim changed after restore")
        method = "uncertis.orbital_cubature_transform"
        row = copy.lookup([method])["items"][0]["record"]
        row.update(rev=2, text="Synthetic change for stale evidence test")
        update = copy.stage([row], dry_run=False)
        copy.commit_proposals(
            list(update["proposals"]), actor="fault-test", idempotency_key="mutation"
        )
        summary["impact"] = copy.impact(method + "@1")
        for claim in statuses:
            if (
                claim.startswith(method + "#")
                and copy.explain(claim)["decision"]["status"] == "supported"
            ):
                raise ValueError("stale evidence still supported")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    print(json.dumps(import_snapshot(args.snapshot, args.workspace), sort_keys=True, indent=2))
