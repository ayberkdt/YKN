"""Read explicit text blobs at a local commit. Never check out or run a filter."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import unicodedata
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from .api import MAX_MANIFEST, Document, Workspace, WorkspaceError, _digest

MAX_TEXT = 131072


def _read(repo: Path, *args: str) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "--literal-pathspecs", "-C", str(repo), *args],
            env=env,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise WorkspaceError(2, "local Git object unavailable") from exc


def ingest_git(
    db: Workspace,
    repo: Path | str,
    commit: str,
    paths: Sequence[str],
    *,
    dry_run: bool = True,
) -> Document:
    """Each commit/path pair is immutable. Review is a separate user action."""
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", commit):
        raise WorkspaceError(2, "full lowercase Git commit required")
    if not 1 <= len(paths) <= 256 or len(paths) != len(set(paths)):
        raise WorkspaceError(2, "select between 1 and 256 distinct files")
    root = Path(repo).resolve(strict=True)
    if not (root / ".git").exists() or _read(root, "cat-file", "-t", commit) != b"commit\n":
        raise WorkspaceError(2, "checkout root and commit required")
    records = []
    objects = {}
    total = 0
    for name in paths:
        path = PurePosixPath(name)
        if (
            not name
            or len(name.encode()) > 900
            or path.is_absolute()
            or str(path) != name
            or any(p.startswith(".") for p in path.parts)
            or any(c in name for c in "\\:\0")
            or any(ord(c) < 32 for c in name)
        ):
            raise WorkspaceError(2, "invalid Git source path")
        entry = _read(root, "ls-tree", "-z", commit, "--", name)
        head, sep, filename = entry.partition(b"\t")
        if not sep or filename != name.encode() + b"\0":
            raise WorkspaceError(2, "exact Git source path required")
        mode, kind, oid = head.split()
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise WorkspaceError(2, "expected regular file")
        blob = oid.decode("ascii")
        size = int(_read(root, "cat-file", "-s", blob))
        total += size
        if not 0 < size <= MAX_TEXT or total > MAX_MANIFEST:
            raise WorkspaceError(2, "Git source size limit")
        data = _read(root, "cat-file", "blob", blob)
        if size != len(data):
            raise WorkspaceError(4, "Git blob size mismatch")
        digest = _digest(data)
        objects[digest] = data
        locator = f"git:{commit}:{name}"
        records.append(
            {
                "id": "git." + hashlib.sha256((db.project + "\n" + locator).encode()).hexdigest(),
                "kind": "source",
                "rev": 1,
                "locator": locator,
                "text": unicodedata.normalize("NFC", data.decode("utf8").replace("\r\n", "\n")),
                "artifact": digest,
                "meta": {"commit": commit, "path": name, "blob": blob},
            }
        )
    preview = db.stage(records)
    if dry_run:
        return preview
    for data in objects.values():
        db.put(data)
    return db.stage(records, dry_run=False)
