"""The export package ``run-evidence/`` (ROADMAP P5.1, provenance/08_interop.md).

``write_package`` renders a snapshot into a new directory::

    manifest.json            schema version, checksums, privacy profile, run ids, conformance
    references.bib           the selected references and which set they show  (bibtex)
    citations.json           citation locations and reference relations      (json)
    methods.json             method revisions and conditions                 (json)
    provenance.json          the typed run graph and lineage completeness    (json)
    evidence.json            evidence records with revocation state, claims  (json)
    error_budget.json        "not established" until phase P6               (json)
    environment.json         reproduction information                       (json)
    audit.md                 the human report                               (markdown)
    paper.md                 methods and V&V tables for a paper draft       (paper)
    prov.jsonld              W3C PROV-O mapping                             (prov)
    ro-crate-metadata.json   RO-Crate 1.1 metadata                          (ro-crate)

``revalidation.json`` is left out ("varsa"): no impact analysis exists before
phase P7; the manifest records the omission. Paths are fixed file names, so
nothing can leave the directory. Files are deterministic: the same snapshot
gives the same bytes (sorted keys, one-space indent, UTF-8, final newline).

No external validator for PROV or RO-Crate is installed, so both mappings are
labelled ``partial`` (gate G5) together with the structural checks they passed
and any problem found. :func:`read_package` re-reads a package and checks the
manifest's checksums; the round-trip tests compare identifiers, decimal
strings and revocation state across it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.enums import Conformance
from ykn._core.links import is_link
from ykn.adapters.prov import PROV_CHECKS, PROV_PROFILE, check_prov, to_prov
from ykn.adapters.rocrate import (
    METADATA_FILE,
    PROCESS_RUN_PROFILE,
    ROCRATE_CHECKS,
    check_rocrate,
    to_rocrate,
)
from ykn.reporting.bibtex import to_bibtex
from ykn.reporting.markdown import to_markdown
from ykn.reporting.paper import to_paper
from ykn.reporting.snapshot import EXPORT_SCHEMA_VERSION, ExportError

__all__ = [
    "FORMATS",
    "FORMAT_FILES",
    "MANIFEST",
    "MAX_PACKAGE_FILE_BYTES",
    "PackageContents",
    "read_package",
    "render_files",
    "write_package",
]

FORMATS: Final = ("json", "bibtex", "markdown", "paper", "prov", "ro-crate")
FORMAT_FILES: Final[Mapping[str, tuple[str, ...]]] = {
    "json": (
        "citations.json",
        "methods.json",
        "provenance.json",
        "evidence.json",
        "error_budget.json",
        "environment.json",
    ),
    "bibtex": ("references.bib",),
    "markdown": ("audit.md",),
    "paper": ("paper.md",),
    "prov": ("prov.jsonld",),
    "ro-crate": (METADATA_FILE,),
}
MANIFEST: Final = "manifest.json"
MAX_PACKAGE_FILE_BYTES: Final = 256 * 1024 * 1024
_MEDIA: Final[Mapping[str, str]] = {
    ".json": "application/json",
    ".jsonld": "application/ld+json",
    ".bib": "application/x-bibtex",
    ".md": "text/markdown",
}
_KNOWN: Final = frozenset({MANIFEST, *(f for files in FORMAT_FILES.values() for f in files)})


def _json_bytes(document: object) -> bytes:
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, indent=1, allow_nan=False)
    return (text + "\n").encode("utf-8")


def _media(name: str) -> str:
    return _MEDIA[Path(name).suffix]


def _sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def parse_formats(values: Iterable[str]) -> list[str]:
    """Validate and order the requested formats; an unknown one is an :class:`ExportError`."""
    chosen: list[str] = []
    for value in values:
        for name in value.split(","):
            name = name.strip()
            if not name:
                continue
            if name not in FORMATS:
                raise ExportError(
                    f"unsupported export format {name!r}; supported: {', '.join(FORMATS)}",
                    kind="unsupported_format",
                )
            if name not in chosen:
                chosen.append(name)
    return [f for f in FORMATS if f in chosen] or list(FORMATS)


def render_files(
    snapshot: Mapping[str, Any],
    formats: Sequence[str],
    *,
    purpose: str | None = None,
) -> tuple[dict[str, bytes], list[str]]:
    """Every payload file except the RO-Crate metadata and the manifest, and warnings."""
    files: dict[str, bytes] = {}
    warnings: list[str] = list(snapshot.get("warnings", []))
    version = {"schema_version": EXPORT_SCHEMA_VERSION}
    if "json" in formats:
        files["citations.json"] = _json_bytes(
            {
                **version,
                "citations": snapshot["citations"],
                "references": snapshot["references"],
                "bibliography_selection": snapshot["export"]["bibliography_selection"],
            }
        )
        files["methods.json"] = _json_bytes(
            {
                **version,
                "catalog_digest": snapshot["export"]["catalog_digest"],
                "methods": snapshot["methods"],
                "method_support": snapshot["audit"]["methods"],
            }
        )
        incomplete = [
            {"run_id": i["run_id"], "output": i["output"], "reason": i["report"]["reason"]}
            for i in snapshot["lineage"]
            if not i["report"]["trace_complete"]
        ]
        files["provenance.json"] = _json_bytes(
            {
                **version,
                "runs": snapshot["runs"],
                "lineage": snapshot["lineage"],
                "completeness": {
                    "outputs": len(snapshot["lineage"]),
                    "complete": len(snapshot["lineage"]) - len(incomplete),
                    "incomplete": incomplete,
                },
            }
        )
        files["evidence.json"] = _json_bytes(
            {
                **version,
                "log": snapshot["evidence_log"],
                "evidence": snapshot["evidence"],
                "claims": snapshot["claims"],
                "audit": snapshot["audit"],
            }
        )
        files["error_budget.json"] = _json_bytes({**version, **snapshot["error_budget"]})
        files["environment.json"] = _json_bytes(
            {**version, "project": snapshot["project"], **snapshot["environment"]}
        )
    if "bibtex" in formats:
        text, bib_warnings = to_bibtex(
            snapshot["references"],
            generator=snapshot["export"]["generator"],
            selection=snapshot["export"]["bibliography_selection"],
        )
        warnings.extend(bib_warnings)
        files["references.bib"] = text.encode("utf-8")
    if "markdown" in formats:
        files["audit.md"] = to_markdown(snapshot, purpose=purpose).encode("utf-8")
    if "paper" in formats:
        files["paper.md"] = to_paper(snapshot).encode("utf-8")
    if "prov" in formats:
        files["prov.jsonld"] = _json_bytes(to_prov(snapshot))
    return files, warnings


def _entries(directory: Path, names: Iterable[str]) -> list[dict[str, Any]]:
    out = []
    for name in sorted(names):
        data = (directory / name).read_bytes()
        out.append(
            {"path": name, "sha256": _sha(data), "bytes": len(data), "media_type": _media(name)}
        )
    return out


def write_package(
    snapshot: Mapping[str, Any],
    output: Path,
    formats: Sequence[str] = FORMATS,
    *,
    purpose: str | None = None,
) -> dict[str, Any]:
    """Write the package into ``output`` (absent or empty) atomically; return the manifest."""
    formats = parse_formats(formats)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ExportError(
            f"{output.as_posix()} exists and is not an empty directory; nothing was written",
            kind="output_exists",
        )
    files, warnings = render_files(snapshot, formats, purpose=purpose)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".ykn-export-", dir=output.parent))
    try:
        for name, data in files.items():
            (temp / name).write_bytes(data)
        conformance: dict[str, Any] = {}
        if "prov" in formats:
            problems = check_prov(loads_strict(files["prov.jsonld"].decode("utf-8")))
            conformance["prov"] = {
                "status": Conformance.PARTIAL.value,
                "profile": PROV_PROFILE,
                "file": "prov.jsonld",
                "external_validator": None,
                "structural_checks": list(PROV_CHECKS),
                "problems": problems,
                "reasons": [
                    "no external PROV validator was run (none is installed)",
                    "the ykn: extension terms use a placeholder namespace; no vocabulary is "
                    "published",
                ],
            }
        if "ro-crate" in formats:
            manifest_entry = {"path": MANIFEST, "bytes": None, "media_type": _media(MANIFEST)}
            listed = [*_entries(temp, files), manifest_entry]
            crate = to_rocrate(snapshot, listed)
            data = _json_bytes(crate)
            (temp / METADATA_FILE).write_bytes(data)
            # The manifest is written last; check the crate as if it were present.
            (temp / MANIFEST).write_bytes(b"{}\n")
            problems = check_rocrate(crate, temp)
            (temp / MANIFEST).unlink()
            conformance["ro-crate"] = {
                "status": Conformance.PARTIAL.value,
                "profile": "RO-Crate 1.1 with the Process Run Crate profile "
                f"({PROCESS_RUN_PROFILE})",
                "file": METADATA_FILE,
                "external_validator": None,
                "structural_checks": list(ROCRATE_CHECKS),
                "problems": problems,
                "reasons": [
                    "no RO-Crate validator was run (none is installed)",
                    "values are PropertyValue entities without content; files are not "
                    "checksummed inside the crate (manifest.json holds the checksums)",
                ],
            }
        if "bibtex" in formats:
            conformance["bibtex"] = {
                "status": Conformance.PARTIAL.value,
                "file": "references.bib",
                "external_validator": None,
                "structural_checks": [],
                "problems": [],
                "reasons": ["no independent BibTeX tool was run"],
            }
        names = [p.name for p in temp.iterdir()]
        manifest = {
            "schema_version": EXPORT_SCHEMA_VERSION,
            "generator": snapshot["export"]["generator"],
            "generated_at": snapshot["export"]["generated_at"],
            "profile": snapshot["export"]["profile"],
            "redacted": snapshot["export"]["redacted"],
            "policy": snapshot["export"]["policy"],
            "run_ids": snapshot["export"]["run_ids"],
            "catalog_digest": snapshot["export"]["catalog_digest"],
            "formats": formats,
            "files": _entries(temp, names),
            "conformance": conformance,
            "omitted": [
                {
                    "path": "revalidation.json",
                    "reason": "no impact analysis or revalidation plan exists before phase P7",
                }
            ],
            "truncated": snapshot["export"]["truncated"],
            "limits": snapshot["export"]["limits"],
            "warnings": warnings,
            "limitations": [
                "metadata only: raw inputs and files are not included",
                "conformance is partial: no external profile validator was run",
            ],
        }
        (temp / MANIFEST).write_bytes(_json_bytes(manifest))
        if output.exists():
            output.rmdir()
        os.replace(temp, output)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return manifest


@dataclass(frozen=True)
class PackageContents:
    """A package read back: the manifest, parsed documents and the problems found."""

    manifest: Mapping[str, Any]
    documents: Mapping[str, Any]
    problems: tuple[str, ...]


def read_package(directory: Path) -> PackageContents:
    """Read a package and check it against its manifest (checksums, sizes, file set).

    JSON files are parsed strictly (duplicate keys and ``NaN`` are refused);
    ``.bib`` and ``.md`` files are returned as text. Raises ``OSError`` when the
    manifest cannot be read and :class:`ExportError` when it is not a manifest.
    """
    try:
        manifest = loads_strict((directory / MANIFEST).read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ExportError(f"{MANIFEST} is not JSON: {exc}", kind="package_invalid") from None
    if not isinstance(manifest, dict) or manifest.get("schema_version") != EXPORT_SCHEMA_VERSION:
        raise ExportError(f"{MANIFEST} is not an export manifest", kind="package_invalid")
    problems: list[str] = []
    documents: dict[str, Any] = {MANIFEST: manifest}
    listed: set[str] = set()
    for entry in manifest.get("files", []):
        name = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(name, str) or name not in _KNOWN or name == MANIFEST:
            problems.append(f"manifest lists an unexpected file {name!r}")
            continue
        listed.add(name)
        path = directory / name
        if is_link(path) or not path.is_file():
            problems.append(f"{name} is missing")
            continue
        if path.stat().st_size > MAX_PACKAGE_FILE_BYTES:
            problems.append(f"{name} is larger than {MAX_PACKAGE_FILE_BYTES} bytes")
            continue
        data = path.read_bytes()
        if _sha(data) != entry.get("sha256") or len(data) != entry.get("bytes"):
            problems.append(f"{name} does not match its checksum in the manifest")
            continue
        text = data.decode("utf-8")
        if name.endswith((".json", ".jsonld")):
            try:
                documents[name] = loads_strict(text)
            except ValueError as exc:
                problems.append(f"{name} is not strict JSON: {exc}")
        else:
            documents[name] = text
    present = {p.name for p in directory.iterdir()} - {MANIFEST}
    for extra in sorted(present - listed):
        problems.append(f"{extra} is in the directory but not in the manifest")
    return PackageContents(manifest, documents, tuple(problems))
