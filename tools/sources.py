"""Check or refill the local archive of the sources the decisions cite.

``sources/manifest.json`` lists each source with its URL, SHA-256 digest and size. The PDFs
live in ``sources/pdf/`` and stay out of the repository: their redistribution rights were not
checked. ``verify`` compares every file with its digest; ``fetch`` downloads the missing ones
that have a URL and keeps a download only if its digest matches the manifest.

    python tools/sources.py verify
    python tools/sources.py fetch

Exit code 0 when every listed file is present and matches, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "sources"
_AGENT = "Mozilla/5.0 (compatible; source-archive)"
_LARGEST = 200 * 1024 * 1024  # bytes read from one download at most


def _place(name: object) -> Path | None:
    """The archive path of a manifest ``file``: ``pdf/<plain name>.pdf`` only."""
    if not isinstance(name, str) or not name.startswith("pdf/") or not name.endswith(".pdf"):
        return None
    leaf = name[len("pdf/") :]
    if not leaf or "/" in leaf or "\\" in leaf or leaf.startswith(".") or ":" in leaf:
        return None
    return ROOT / "pdf" / leaf


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main(argv: list[str]) -> int:
    if argv not in (["verify"], ["fetch"]):
        print("usage: python tools/sources.py verify|fetch", file=sys.stderr)
        return 2
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    problems = 0
    for entry in manifest["sources"]:
        path = _place(entry.get("file"))
        if path is None:
            print(f"REFUSED  {entry.get('key')}: file must be pdf/<name>.pdf")
            problems += 1
            continue
        if path.exists() and _digest(path.read_bytes()) == entry["sha256"]:
            continue
        if path.exists():
            print(f"DIFFERS  {entry['key']}: {path.name} does not match its digest")
            problems += 1
            continue
        url = entry.get("url")
        if argv == ["fetch"] and url and not str(url).startswith("https://"):
            print(f"REFUSED  {entry['key']}: only https URLs are fetched")
            problems += 1
            continue
        if argv == ["fetch"] and url:
            request = urllib.request.Request(entry["url"], headers={"User-Agent": _AGENT})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    data = response.read(_LARGEST + 1)
            except OSError as error:
                print(f"FAILED   {entry['key']}: {error}")
                problems += 1
                continue
            if len(data) > _LARGEST or _digest(data) != entry["sha256"]:
                print(f"CHANGED  {entry['key']}: the download differs from the archived copy")
                problems += 1
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"FETCHED  {entry['key']}")
            continue
        print(f"MISSING  {entry['key']}" + ("" if entry.get("url") else " (no URL recorded)"))
        problems += 1
    count = len(manifest["sources"])
    print(f"{count - problems}/{count} sources present and matching")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
