"""A read-only snapshot of a project for export (ROADMAP P5.1, provenance/08_interop.md).

The snapshot is one plain dictionary in the SE-CJ1 data model (no binary
floats; decimals stay strings): the method catalog built in memory, the
reference store, the citation links, the evidence log (every record with its
revocation, supersession and dispute state), the audit's derived claim
support, the recorded runs with the lineage report of each output, the
environment, and what was left out. Reading changes nothing: the catalog is
not written, the evidence index is derived in memory (never rebuilt on disk)
and no project code is imported or run.

Privacy profiles (provenance/08_interop.md): the package holds metadata only.
``public`` removes every traced value digest, parameter digest and raw value,
because the digest of a small or guessable value reveals it; ``private`` keeps
digests. Raw values are never exported in this version.
"""

from __future__ import annotations

import platform
import sys
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import normalize
from ykn._core.config import ConfigError, ProjectConfig, project_path
from ykn._core.enums import PrivacyProfile
from ykn._core.errors import SchemaError
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.citations.store import load_references
from ykn.evidence.audit import run_audit
from ykn.evidence.store import DEFAULT_EVIDENCE_DIR, EvidenceLog
from ykn.evidence.worktree import WorkTreeState
from ykn.tracing.lineage import lineage_report
from ykn.tracing.runs import DEFAULT_RUNS, load_run, resolve_run

__all__ = [
    "EXPORT_GENERATOR",
    "EXPORT_SCHEMA_VERSION",
    "MAX_RUNS",
    "ExportError",
    "build_snapshot",
]

EXPORT_SCHEMA_VERSION: Final = "1.0"
EXPORT_GENERATOR: Final = "ykn-export/1"
#: Most runs in one package; more are left out and the package says so.
MAX_RUNS: Final = 64
_REDACTED: Final = ("value digests", "parameter digests", "raw values")


class ExportError(ValueError):
    """An export cannot be made as asked; ``kind`` names the reason, ``incomplete``
    marks an input that exists but could not be read (exit code 3)."""

    def __init__(self, message: str, *, kind: str, incomplete: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.incomplete = incomplete


def _project_metadata(root: Path) -> dict[str, Any]:
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {"name": None, "version": None, "license": None}
    project = data.get("project", {})
    project = project if isinstance(project, dict) else {}
    license_value = project.get("license")
    return {
        "name": project.get("name") if isinstance(project.get("name"), str) else None,
        "version": project.get("version") if isinstance(project.get("version"), str) else None,
        "license": license_value if isinstance(license_value, str) else None,
    }


def _redact_value(value: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(value)
    for key in ("digest", "raw"):
        if key in out:
            out[key] = None
    return out


def _redact_run(run: Mapping[str, Any], profile: str) -> dict[str, Any]:
    events = []
    for event in run["events"]:
        item = dict(event)
        if profile == PrivacyProfile.PUBLIC and event["kind"] == "input":
            item["value"] = _redact_value(event["value"])
        if event["kind"] == "operation":
            if profile == PrivacyProfile.PUBLIC:
                item["outputs"] = [_redact_value(o) for o in event["outputs"]]
                item["params"] = {**event["params"], "digest": None}
            else:
                item["outputs"] = [{**o, "raw": None} for o in event["outputs"]]
        elif event["kind"] == "input":
            item["value"] = {**item["value"], "raw": None}
        events.append(item)
    return {**run, "events": events}


def _redact_report(report: Mapping[str, Any], profile: str) -> dict[str, Any]:
    if profile != PrivacyProfile.PUBLIC:
        return dict(report)
    return {**report, "inputs": [{**i, "digest": None} for i in report.get("inputs", [])]}


def _runs(
    config: ProjectConfig, selected: Sequence[str] | None, warnings: list[str]
) -> tuple[list[dict[str, Any]], bool]:
    try:
        runs_dir = project_path(config.root, config.runs or DEFAULT_RUNS)
    except ConfigError as exc:
        raise ExportError(str(exc), kind="bad_config") from None
    if selected:
        paths = [resolve_run(r, runs_dir) for r in selected]
        for path in paths:
            if not path.is_file():
                raise ExportError(f"no run file at {path.as_posix()}", kind="run_not_found")
    elif runs_dir.is_dir():
        paths = sorted(p for p in runs_dir.glob("RUN-*.json") if p.is_file())
    else:
        paths = []
    truncated = len(paths) > MAX_RUNS
    if truncated:
        warnings.append(f"{len(paths)} runs found; only the first {MAX_RUNS} by name are exported")
        paths = paths[:MAX_RUNS]
    runs = []
    for path in paths:
        try:
            runs.append(load_run(path))
        except SchemaError as exc:
            if selected:
                raise ExportError(str(exc), kind="run_invalid") from None
            warnings.append(f"run file {path.name} is not a valid run and was left out")
        except OSError as exc:
            raise ExportError(
                f"the run file {path.name} could not be read: {exc}",
                kind="run_unreadable",
                incomplete=True,
            ) from None
    runs.sort(key=lambda r: str(r["run_id"]))
    return runs, truncated


def build_snapshot(
    config: ProjectConfig,
    *,
    generated_at: str,
    tool_version: str,
    profile: str = PrivacyProfile.PUBLIC.value,
    policy: str | None = None,
    runs: Sequence[str] | None = None,
    references: Sequence[str] | None = None,
    all_references: bool = False,
    work_tree: WorkTreeState | None = None,
) -> dict[str, Any]:
    """Collect the snapshot of the project of ``config`` (module notes).

    ``references`` selects the bibliography by ``reference_id`` or alias;
    ``all_references`` selects every record of the store. Raises
    :class:`ExportError`, :class:`ykn._core.config.ConfigError` and
    :class:`ykn.evidence.audit.AuditIncomplete`.
    """
    if profile not in {p.value for p in PrivacyProfile}:
        raise ExportError(f"profile must be public or private, not {profile!r}", kind="bad_usage")
    warnings: list[str] = []
    audit = run_audit(config, policy=policy, work_tree=work_tree)
    report = audit.to_dict()

    inputs = collect_inputs(config)
    built = build_catalog(
        inputs.sources,
        settings=inputs.settings,
        sidecars=inputs.sidecars,
        references=inputs.references,
        reference_digests=inputs.reference_digests,
        diagnostics=inputs.diagnostics,
    )
    methods: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []
    if built.catalog is None:
        warnings.append("the catalog could not be built (conflicting declarations); no method")
    else:
        for entry in built.catalog["methods"]:
            spec = entry["spec"]
            methods.append(
                {
                    "method_id": entry["method_id"],
                    "operation": entry.get("operation"),
                    "symbol": entry.get("symbol"),
                    "location": entry.get("location"),
                    "complete": entry.get("complete"),
                    "missing": entry.get("missing", []),
                    **{
                        k: spec.get(k)
                        for k in (
                            "revision",
                            "lifecycle",
                            "summary",
                            "implementations",
                            "inputs",
                            "outputs",
                            "conditions",
                            "capabilities",
                            "limitations",
                            "required_claims",
                        )
                    },
                }
            )
            links = spec.get("citations")
            for link in links if isinstance(links, list) else []:
                if isinstance(link, dict) and isinstance(link.get("reference_id"), str):
                    citations.append(
                        {
                            "method_id": entry["method_id"],
                            "reference_id": link["reference_id"],
                            "locator": link.get("locator"),
                            "review": link.get("review"),
                            "reviewer_independence": link.get("reviewer_independence"),
                            "relation": link.get("relation"),
                            "equation_id": link.get("equation_id"),
                        }
                    )

    store_refs: list[dict[str, Any]] = []
    if config.references:
        store = load_references(config.root, config.references)
        if store.io_failed:
            raise ExportError(
                "a reference file could not be read", kind="inputs_unreadable", incomplete=True
            )
        wanted: set[str] = set()
        for key in references or ():
            ref = store.resolve(key)
            if ref is None:
                raise ExportError(f"no reference {key!r} in the store", kind="unknown_reference")
            wanted.add(ref.reference_id)
        for rid in sorted(store.references):
            record = dict(store.references[rid].record)
            record["selected"] = all_references or rid in wanted
            store_refs.append(record)
    elif references:
        raise ExportError("no reference store is configured", kind="unknown_reference")
    known_refs = {r["reference_id"] for r in store_refs}
    for link in citations:
        link["resolved"] = link["reference_id"] in known_refs

    log = EvidenceLog(config.root, config.evidence or DEFAULT_EVIDENCE_DIR)
    contents = log.read()
    if contents.io_failed:
        raise ExportError(
            "an evidence event could not be read", kind="inputs_unreadable", incomplete=True
        )
    index = log.build_index(contents)  # derived in memory; the index file is not touched

    run_docs, runs_truncated = _runs(config, runs, warnings)
    lineage = []
    for run in run_docs:
        outputs = sorted({e["name"] for e in run["events"] if e["kind"] == "output"})
        for name in outputs:
            lineage.append(
                {
                    "run_id": run["run_id"],
                    "output": name,
                    "report": _redact_report(lineage_report(run, name), profile),
                }
            )
    exported_runs = [_redact_run(r, profile) for r in run_docs]

    selection = (
        "all records of the reference store"
        if all_references
        else f"chosen by the user ({sum(r['selected'] for r in store_refs)} record(s))"
    )
    if not any(r["selected"] for r in store_refs):
        warnings.append(
            "no reference was selected for the bibliography (--reference ID or --all-references)"
        )
    project = _project_metadata(config.root)
    project["commit"] = audit.work_tree.head
    project["work_tree"] = audit.work_tree.status
    snapshot = {
        "export": {
            "schema_version": EXPORT_SCHEMA_VERSION,
            "generator": EXPORT_GENERATOR,
            "generated_at": generated_at,
            "profile": profile,
            "redacted": list(_REDACTED) if profile == PrivacyProfile.PUBLIC else ["raw values"],
            "policy": audit.policy,
            "catalog_digest": audit.catalog_digest,
            "run_ids": [r["run_id"] for r in run_docs],
            "bibliography_selection": selection,
            "truncated": {"runs": runs_truncated},
            "limits": {"runs": MAX_RUNS},
        },
        "project": project,
        "methods": methods,
        "citations": sorted(
            citations, key=lambda c: (c["method_id"], c["reference_id"], str(c["locator"]))
        ),
        "references": store_refs,
        "evidence": index["evidence"],
        "evidence_log": {
            "directory": config.evidence or DEFAULT_EVIDENCE_DIR,
            "log_digest": index["log_digest"],
            # a reader can keep the head and ask for it later (ADR-0028)
            "heads": report["log"]["heads"],
            "unlisted_events": report["log"]["unlisted_events"],
            "diagnostics": index["diagnostics"],
        },
        "claims": report["claims"],
        "audit": {
            "policy": report["policy"],
            "summary": report["summary"],
            "methods": report["methods"],
            "orphan_evidence": report["orphan_evidence"],
            "notes": report["notes"],
            "diagnostics": report["diagnostics"],
            "work_tree": report["work_tree"],
        },
        "runs": exported_runs,
        "lineage": lineage,
        "error_budget": {
            "status": "not established",
            "estimates": [],
            "reason": "quantitative bounds are phase P6; no error budget is recorded",
        },
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": sys.platform,
            "ykn_version": tool_version,
            "commit": audit.work_tree.head,
            "work_tree": audit.work_tree.status,
            "reproduce": [
                "ykn catalog build",
                f"ykn evidence audit --policy {audit.policy}",
                *(f"ykn trace lineage {r['run_id']} OUTPUT" for r in run_docs[:5]),
            ],
        },
        "warnings": warnings,
    }
    result: dict[str, Any] = normalize(snapshot)
    return result
