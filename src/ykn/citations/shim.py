"""Which version of the M1 shim is a vendored copy? (decisions/ADR-0002)

A project in integration mode M1 copies ``ykn/citations/scimeta.py`` into its
own package as ``_scimeta.py``. Copies drift: a project may keep an old
version, edit the file or bump ``PROTOCOL_VERSION`` on its own. This module
compares a copy with the shim shipped in this package and with every committed
version listed in ``ykn/resources/known_shims.json``.

The comparison is on a normalised digest (line endings unified, trailing
spaces dropped), so a checkout with ``core.autocrlf`` is not a change. Standard
library only; nothing is imported or executed from the copy.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

__all__ = ["ShimCopy", "classify_copy", "known_versions", "protocol_version", "shim_digest"]

SHIM: Final = Path(__file__).resolve().parent / "scimeta.py"
KNOWN: Final = Path(__file__).resolve().parent.parent / "resources" / "known_shims.json"
_VERSION: Final = re.compile(
    r"""^PROTOCOL_VERSION(?:[ \t]*:[^=\n]*)?[ \t]*=[ \t]*["']([^"'\n]+)["']""", re.M
)


def shim_digest(data: bytes) -> str:
    """``sha256:`` of the text with LF line ends, no trailing spaces, one final newline."""
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    lines = "\n".join(line.rstrip() for line in text.split("\n")).strip("\n") + "\n"
    return "sha256:" + hashlib.sha256(lines.encode("utf-8")).hexdigest()


def protocol_version(text: str) -> str | None:
    """The ``PROTOCOL_VERSION`` string assigned at module level, if any."""
    match = _VERSION.search(text)
    return match.group(1) if match else None


def known_versions() -> list[dict[str, Any]]:
    """Committed shim versions, oldest first; empty if the resource is missing."""
    if not KNOWN.is_file():
        return []
    document = json.loads(KNOWN.read_text(encoding="utf-8"))
    rows = document.get("versions", []) if isinstance(document, dict) else []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("digest"), str)]


@dataclass(frozen=True)
class ShimCopy:
    """The verdict on one copy.

    ``status`` is ``current`` (same as the shipped shim), ``outdated`` (an
    earlier committed version), ``modified`` (same protocol, contents not of
    any committed version) or ``unknown_protocol`` (a ``PROTOCOL_VERSION`` no
    committed shim ever had, or none at all).
    """

    path: str
    status: str
    protocol_version: str | None
    digest: str
    matches: str | None
    message: str


def classify_copy(path: str, data: bytes) -> ShimCopy:
    """Compare one copy's bytes with the shipped shim and the known versions."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ShimCopy(path, "unknown_protocol", None, "", None, "not UTF-8 text")
    digest = shim_digest(data)
    version = protocol_version(text)
    shipped = SHIM.read_bytes()
    shipped_version = protocol_version(shipped.decode("utf-8"))
    known = known_versions()
    by_digest = {row["digest"]: row for row in known}
    protocols = {row.get("protocol_version") for row in known} | {shipped_version}
    if digest == shim_digest(shipped):
        return ShimCopy(path, "current", version, digest, "shipped", "same as the shipped shim")
    if version is None or version not in protocols:
        message = (
            f"PROTOCOL_VERSION {version!r} was never published; the record format of this "
            f"copy is unknown to ykn {shipped_version!r} readers"
        )
        return ShimCopy(path, "unknown_protocol", version, digest, None, message)
    if digest in by_digest:
        source = str(by_digest[digest].get("source"))
        message = f"an earlier shim ({source}); copy the shipped scimeta.py over it"
        return ShimCopy(path, "outdated", version, digest, source, message)
    message = (
        "same PROTOCOL_VERSION but contents of no published shim; validation may differ "
        "from ykn's (ADR-0002); copy the shipped scimeta.py over it or record the change"
    )
    return ShimCopy(path, "modified", version, digest, None, message)
