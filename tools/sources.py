"""Check or refill the local archive of the sources the decisions cite.

``sources/manifest.json`` lists each source with its URL, SHA-256 digest and size. The files
live in ``sources/pdf/`` and ``sources/text/`` and stay out of the repository: their
redistribution rights were not checked. A source that was read online but not kept has no
digest (``"sha256": null``): nothing fixes the bytes that were read, so it is listed as not
archived and never counted as matching.

    python tools/sources.py verify        compare every archived file with its digest
    python tools/sources.py fetch         download the missing files that have a digest
    python tools/sources.py pin [KEY...]  download sources without a digest and record one

``fetch`` keeps a download only if its digest matches the manifest. ``pin`` writes the digest
and the size of what the URL serves today into the manifest; compare the passages named in
``read`` with the pinned file before relying on it. It never changes a recorded digest.

Exit code 0 when every archived file is present and matches (``verify``, ``fetch``) or every
requested source was pinned (``pin``), 1 otherwise, 2 for a usage error.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent / "sources"
_AGENT = "Mozilla/5.0 (compatible; source-archive)"
_LARGEST = 200 * 1024 * 1024  # bytes read from one download at most
#: ``pdf/<name>.pdf`` or ``text/<name>.<suffix>``, one plain name without a leading dot.
_FILE = re.compile(
    r"(?:pdf/[A-Za-z0-9_-][A-Za-z0-9._-]*\.pdf|text/[A-Za-z0-9_-][A-Za-z0-9._-]*\.(?:txt|md|py|go|json))"
)
_USAGE = "usage: python tools/sources.py verify | fetch | pin [KEY ...]"


def _place(name: object) -> Path | None:
    """The archive path of a manifest ``file``; ``None`` for anything else than a plain name."""
    if not isinstance(name, str) or not _FILE.fullmatch(name):
        return None
    folder, leaf = name.split("/")
    return ROOT / folder / leaf


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _download(url: str) -> bytes:
    """What ``url`` serves. Raises :class:`OSError` when it cannot be read or is too large."""
    request = urllib.request.Request(url, headers={"User-Agent": _AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        data: bytes = response.read(_LARGEST + 1)
    if len(data) > _LARGEST:
        raise OSError(f"larger than {_LARGEST} bytes")
    return data


def _check(manifest: dict[str, Any], fetch: bool) -> int:
    problems = archived = 0
    for entry in manifest["sources"]:
        key, url = entry.get("key"), entry.get("url")
        path = _place(entry.get("file"))
        if path is None:
            print(f"REFUSED  {key}: file must be pdf/<name>.pdf or text/<name>.<txt|md|py|go|json>")
            problems += 1
            archived += 1
            continue
        if entry.get("sha256") is None:
            print(f"ONLINE   {key}: read online, no archived copy")
            continue
        archived += 1
        if path.exists():
            if _digest(path.read_bytes()) != entry["sha256"]:
                print(f"DIFFERS  {key}: {path.name} does not match its digest")
                problems += 1
            continue
        if not fetch or not url:
            print(f"MISSING  {key}" + ("" if url else " (no URL recorded)"))
            problems += 1
            continue
        if not str(url).startswith("https://"):
            print(f"REFUSED  {key}: only https URLs are fetched")
            problems += 1
            continue
        try:
            data = _download(str(url))
        except OSError as error:
            print(f"FAILED   {key}: {error}")
            problems += 1
            continue
        if _digest(data) != entry["sha256"]:
            print(f"CHANGED  {key}: the download differs from the archived copy")
            problems += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"FETCHED  {key}")
    online = len(manifest["sources"]) - archived
    print(
        f"{archived - problems}/{archived} archived sources present and matching"
        + (f"; {online} read online, not archived" if online else "")
    )
    return 1 if problems else 0


def _pin(manifest: dict[str, Any], keys: list[str]) -> int:
    entries = {entry.get("key"): entry for entry in manifest["sources"]}
    unknown = [key for key in keys if key not in entries]
    if unknown:
        print(f"unknown source: {', '.join(unknown)}", file=sys.stderr)
        return 2
    wanted = keys or [k for k, e in entries.items() if e.get("sha256") is None and e.get("url")]
    problems = 0
    for key in wanted:
        entry = entries[key]
        path, url = _place(entry.get("file")), entry.get("url")
        if entry.get("sha256") is not None:
            print(f"KEPT     {key}: it already has a digest")
            continue
        if path is None or not isinstance(url, str) or not url.startswith("https://"):
            print(f"REFUSED  {key}: needs a plain file name and an https URL")
            problems += 1
            continue
        try:
            data = _download(url)
        except OSError as error:
            print(f"FAILED   {key}: {error}")
            problems += 1
            continue
        if path.suffix == ".pdf" and not data.startswith(b"%PDF-"):
            print(f"REFUSED  {key}: the download is not a PDF")
            problems += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        entry["bytes"], entry["sha256"] = len(data), _digest(data)
        print(f"PINNED   {key}: {len(data)} bytes, sha256 {entry['sha256']}")
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (ROOT / "manifest.json").write_text(text, encoding="utf-8", newline="\n")
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    if not argv or (argv[0] in ("verify", "fetch") and len(argv) != 1):
        print(_USAGE, file=sys.stderr)
        return 2
    if argv[0] not in ("verify", "fetch", "pin"):
        print(_USAGE, file=sys.stderr)
        return 2
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    if argv[0] == "pin":
        return _pin(manifest, argv[1:])
    return _check(manifest, fetch=argv[0] == "fetch")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
