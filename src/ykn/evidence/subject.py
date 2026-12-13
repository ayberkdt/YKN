"""The subject revision of a method: what evidence must have been recorded against.

``subject_revision`` (provenance/04_evidence.md, SSS-PRV-006) is compared with
the revision of the code asked about; a difference makes the evidence
``stale``. For a method in the static catalog the revision is the digest of

* the ``method_id``,
* the contract ``revision`` (an integer that grows when the meaning of the
  contract changes),
* the bytes of any explicit project-relative ``x_dependency_files`` (including
  helpers, verification sources and the registered test implementations), and
* every implementation's ``symbol``, ``backend`` and ``source_digest`` (the
  AST digest the scanner records, insensitive to layout and comments),

so both a version change (a new contract revision) and a digest change (edited
code) turn earlier evidence stale. A method with an implementation whose
source digest is unknown (a sidecar-only declaration) has no subject revision:
its evidence can never be ``applicable``, only ``unknown``.

The test that produced a record is not part of the method's subject revision
(one method has many tests, and a record must not go stale when an unrelated
test changes). It is part of the record's own revision instead: the pytest
plugin writes the path and digest of the test module into the run artifact
(:func:`ykn.evidence.runs.run_test_file`), and the audit compares them with
the file as it is now, through :func:`file_digests`; a changed or missing test
file makes the record ``stale`` (``SE4002``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ykn._core.canonical import digest
from ykn._core.config import ConfigError, project_path

__all__ = ["file_digests", "subject_revision"]


def file_digests(root: Path, files: list[str]) -> dict[str, str] | None:
    """``{path: "sha256:..."}`` for project-relative POSIX ``files``, or ``None``.

    ``None`` when a name is not a plain project-relative path, the file is
    missing, a symbolic link or junction is on the way, or the files together
    exceed 32 MiB.
    """
    # Bound the total work requested by a single, possibly untrusted sidecar.
    remaining = 32 * 1024 * 1024
    result: dict[str, str] = {}
    for name in files:
        if not isinstance(name, str) or ":" in name or "\\" in name or name in result:
            return None
        try:
            path = project_path(root, name)
            if not path.is_file() or path.relative_to(root).as_posix() != name:
                return None
            for part in [path, *path.parents]:
                if part == root:
                    break
                if part.is_symlink() or getattr(part.lstat(), "st_file_attributes", 0) & 0x400:
                    return None
            with path.open("rb") as stream:
                data = stream.read(remaining + 1)
            remaining -= len(data)
            if remaining < 0:
                return None
        except (ConfigError, OSError, RuntimeError, ValueError):
            return None
        result[name] = "sha256:" + hashlib.sha256(data).hexdigest()
    return result


def subject_revision(entry: Mapping[str, Any], *, root: Path | None = None) -> str | None:
    """The subject revision of the catalog ``entry`` of a method, or ``None`` (module notes)."""
    spec = entry.get("spec")
    if not isinstance(spec, Mapping):
        return None
    implementations = spec.get("implementations")
    if not isinstance(implementations, list) or not implementations:
        return None
    parts: list[list[str]] = []
    for item in implementations:
        if not isinstance(item, Mapping):
            return None
        fields = [item.get("symbol"), item.get("backend"), item.get("source_digest")]
        if not all(isinstance(f, str) for f in fields):
            return None
        parts.append([str(f) for f in fields])
    revision = spec.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool):
        return None
    body = {
        "method_id": entry.get("method_id"),
        "revision": revision,
        "implementations": sorted(parts),
    }
    files = spec.get("x_dependency_files", [])
    if not isinstance(files, list) or len(files) > 256:
        return None
    if files:
        if root is None or (dependencies := file_digests(root, files)) is None:
            return None
        body["dependencies"] = dependencies
    return digest(body)
