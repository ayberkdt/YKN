"""The subject revision of a method: what evidence must have been recorded against.

``subject_revision`` (provenance/04_evidence.md, SSS-PRV-006) is compared with
the revision of the code asked about; a difference makes the evidence
``stale``. For a method in the static catalog the revision is the digest of

* the ``method_id``,
* the contract ``revision`` (an integer that grows when the meaning of the
  contract changes), and
* every implementation's ``symbol``, ``backend`` and ``source_digest`` (the
  AST digest the scanner records, insensitive to layout and comments),

so both a version change (a new contract revision) and a digest change (edited
code) turn earlier evidence stale. A method with an implementation whose
source digest is unknown (a sidecar-only declaration) has no subject revision:
its evidence can never be ``applicable``, only ``unknown``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ykn._core.canonical import digest

__all__ = ["subject_revision"]


def subject_revision(entry: Mapping[str, Any]) -> str | None:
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
    return digest(
        {
            "method_id": entry.get("method_id"),
            "revision": revision,
            "implementations": sorted(parts),
        }
    )
