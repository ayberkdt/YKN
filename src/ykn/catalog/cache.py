"""Reuse of per-file scan results between catalog builds (incremental build).

A full build parses and scans every source file; on a tree of about a thousand files that is
most of the build. A file whose text did not change scans to the same result, so the result is
kept under a key of five parts:

* the interpreter (implementation and minor version), whose parser decides what parses;
* the digest of the scanner's own source (``scan.py``): a changed scanner invalidates all;
* the recognised decorator modules;
* the file's project-relative path (the records carry it);
* the digest of the file's text, line ends normalised.

The cache lives in the user's cache directory, never in the project. A repository is data
(SSS-AGT-005): a cache shipped inside one could carry records its sources do not declare and
defeat the rebuild check that compares the catalog against a fresh build. An entry that does
not read back as the shape a scan returns is ignored and the file is scanned again.

Every changed file adds an entry, so the directory would only grow: :meth:`FileScanCache.prune`
removes entries neither written nor read for 30 days, at most once a day. The directory may
also be deleted at any time; the next build scans every file again.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final, Protocol

from ykn.catalog import scan as _scan_module
from ykn.catalog.scan import ModuleScan

#: Environment variable naming the cache directory; ``off`` disables the cache.
CACHE_ENV: Final = "YKN_SCAN_CACHE"
_FORMAT: Final = "ykn-scan-cache/1"
_DOC_FORMAT: Final = "ykn-search-doc/1"
#: An entry neither written nor read for this long is removed by ``FileScanCache.prune``.
PRUNE_AFTER_SECONDS: Final = 30 * 24 * 3600
_PRUNE_EVERY_SECONDS: Final = 24 * 3600
_PRUNE_MARK: Final = "last-prune"
_HEX: Final = frozenset("0123456789abcdef")


def _ours(shard: str, name: str) -> bool:
    """A file this cache wrote: ``<64 hex>.json`` in its shard, or a ``tmp*.tmp`` of mkstemp."""
    if name.endswith(".json"):
        key = name[: -len(".json")]
        return len(key) == 64 and set(key) <= _HEX and key.startswith(shard)
    return name.startswith("tmp") and name.endswith(".tmp")


class ScanCache(Protocol):
    """What ``build_catalog`` asks of a cache."""

    def get(self, key: str) -> ModuleScan | None: ...

    def put(self, key: str, scan: ModuleScan) -> None: ...


def scanner_digest() -> str:
    """Digest of the scanner's source: part of every key."""
    return hashlib.sha256(Path(_scan_module.__file__).read_bytes()).hexdigest()


def interpreter() -> str:
    """``ast.parse`` accepts different syntax on different Pythons: part of every key."""
    return f"{sys.implementation.name}-{sys.version_info[0]}.{sys.version_info[1]}"


def scan_key(scanner: str, decorator_modules: Sequence[str], path: str, text_digest: str) -> str:
    material = json.dumps(
        [_FORMAT, interpreter(), scanner, sorted(decorator_modules), path, text_digest],
        separators=(",", ":"),
    )
    return hashlib.sha256(material.encode()).hexdigest()


def _to_json(scan: ModuleScan) -> dict[str, Any]:
    return {
        "format": _FORMAT,
        "path": scan.path,
        "records": list(scan.records),
        "all_status": scan.all_status,
        "all_names": list(scan.all_names),
        "reexports": [list(r) for r in scan.reexports],
        "star_imports": [list(s) for s in scan.star_imports],
    }


def _from_json(document: Any) -> ModuleScan | None:
    if not isinstance(document, dict) or document.get("format") != _FORMAT:
        return None
    try:
        records = document["records"]
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            return None
        reexports = tuple((str(a), str(b), str(c), int(d)) for a, b, c, d in document["reexports"])
        stars = tuple((str(a), int(b)) for a, b in document["star_imports"])
        return ModuleScan(
            str(document["path"]),
            tuple(records),
            str(document["all_status"]),
            tuple(str(n) for n in document["all_names"]),
            reexports,
            stars,
        )
    except (KeyError, TypeError, ValueError):
        return None


def default_directory() -> Path | None:
    """The cache directory: ``$YKN_SCAN_CACHE``, else the platform's user cache, else none."""
    chosen = os.environ.get(CACHE_ENV)
    if chosen is not None:
        return None if chosen.strip().lower() in ("", "off", "0", "no") else Path(chosen)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        return Path(base) / "ykn" / "scan-cache" if base else None
    base = os.environ.get("XDG_CACHE_HOME") or (
        str(Path.home() / ".cache") if "HOME" in os.environ else None
    )
    return Path(base) / "ykn" / "scan-cache" if base else None


class FileScanCache:
    """One JSON file per entry under ``directory``; failures to read or write are ignored.

    ``hits`` and ``misses`` count lookups, so a build can say how much it reused.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.hits = 0
        self.misses = 0

    def _file(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def prune(self, *, now: float | None = None, max_age: float = PRUNE_AFTER_SECONDS) -> int:
        """Remove entries (and stray temporary files) unused for ``max_age`` seconds.

        Only files this cache writes are touched (a key-named ``.json`` in its two-hex-digit
        shard, a ``tmp*.tmp``), so a directory chosen with ``YKN_SCAN_CACHE`` that holds
        other files loses none of them; symbolic links to shards are not followed.

        Runs at most once a day, recorded by the modification time of a mark file; returns
        how many files it removed. A hit marks its entry as used (:meth:`get`,
        :meth:`get_doc`), so an entry that builds keep reading stays; one no build read for
        ``max_age`` is removed and costs one scan when next needed.
        """
        now = time.time() if now is None else now
        mark = self.directory / _PRUNE_MARK
        try:
            if now - mark.stat().st_mtime < _PRUNE_EVERY_SECONDS:
                return 0
        except OSError:
            pass  # no mark yet: prune now
        removed = 0
        try:
            shards = [
                d
                for d in self.directory.iterdir()
                if len(d.name) == 2 and set(d.name) <= _HEX and d.is_dir() and not d.is_symlink()
            ]
        except OSError:
            return 0  # no cache yet
        for shard in shards:
            with contextlib.suppress(OSError):
                for entry in shard.iterdir():
                    with contextlib.suppress(OSError):
                        if not _ours(shard.name, entry.name):
                            continue  # not written by this cache: never removed
                        if now - entry.stat().st_mtime > max_age:
                            entry.unlink()
                            removed += 1
        with contextlib.suppress(OSError):
            mark.touch()
            os.utime(mark, (now, now))
        return removed

    def _read(self, key: str) -> tuple[Any, float]:
        """The entry's document and modification time, or ``(None, 0.0)``."""
        try:
            with self._file(key).open(encoding="utf-8") as stream:
                written = os.fstat(stream.fileno()).st_mtime
                return json.loads(stream.read()), written
        except (OSError, ValueError):
            return None, 0.0

    def _used(self, key: str, written: float) -> None:
        """Mark an entry read now, so :meth:`prune` keeps what builds still read.

        Only an entry last marked more than a day ago is touched: one ``utime`` per entry a
        day instead of one per hit (about 0.2 ms each on Windows, measured).
        """
        if time.time() - written > _PRUNE_EVERY_SECONDS:
            with contextlib.suppress(OSError):
                os.utime(self._file(key))

    def get(self, key: str) -> ModuleScan | None:
        document, written = self._read(key)
        found = _from_json(document)
        if found is None:
            self.misses += 1
        else:
            self.hits += 1
            self._used(key, written)
        return found

    def put(self, key: str, scan: ModuleScan) -> None:
        try:
            text = json.dumps(_to_json(scan), separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError):
            return  # a record that is not plain JSON is scanned again next time
        if _from_json(json.loads(text)) != scan:
            return  # does not read back equal: never cache what would change the catalog
        self._write(key, text)

    def get_doc(self, key: str) -> Any:
        """A cached search document (``ykn.catalog.search``), or ``None``; not counted."""
        found, written = self._read(key)
        if isinstance(found, dict) and found.get("format") == _DOC_FORMAT:
            self._used(key, written)
            return found.get("body")
        return None

    def put_doc(self, key: str, body: Any) -> None:
        try:
            text = json.dumps(
                {"format": _DOC_FORMAT, "body": body}, separators=(",", ":"), allow_nan=False
            )
        except (TypeError, ValueError):
            return
        self._write(key, text)

    def _write(self, key: str, text: str) -> None:
        target = self._file(key)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        except OSError:
            return  # a cache that cannot be written only costs time
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(text)
            os.replace(name, target)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(name)
