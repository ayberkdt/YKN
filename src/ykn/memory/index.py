"""The rebuildable note index (memory/03_store_and_retrieval.md, ADR-0008).

The index is a derived artifact: a SQLite file holding the documents and
postings that :class:`ykn.memory.search.Corpus` derives from the note files,
plus the digest of every file it was built from. It can be deleted at any
time; ``ykn index build`` writes it again and every query gives the same
answer as before (the M2 acceptance test).

Freshness is checked on every query by hashing the note files again (the same
walk as :func:`ykn.memory.files.load_store`) and comparing with the digests
stored at build time. When anything differs, the query reports
``index_stale`` and answers from the files instead; it never answers silently
from an old index. A missing, unreadable or incompatible index, or a Python
without :mod:`sqlite3`, is reported the same way.

Only the standard library is used. FTS5 is not needed: the tokenizer and the
ranking are defined in Python (:mod:`ykn.memory.search`) so that the answer
does not depend on how SQLite was compiled. The file is written to a temporary
name and moved into place, and opened read-only by queries.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

try:
    import sqlite3
except ImportError:  # pragma: no cover - CPython builds ship sqlite3
    sqlite3 = None  # type: ignore[assignment]

from ykn._core.canonical import digest
from ykn.memory.files import MAX_NOTE_BYTES, LoadedStore, load_store, walk_store
from ykn.memory.notes import Key
from ykn.memory.search import TOKENIZER_VERSION, Corpus, DocMeta, Posting

__all__ = [
    "DEFAULT_INDEX_DIR",
    "INDEX_FILE",
    "INDEX_FORMAT",
    "INDEX_FORMAT_VERSION",
    "BuildResult",
    "IndexBuildError",
    "IndexState",
    "SqliteSource",
    "build_index",
    "default_index_path",
    "file_digests",
    "open_source",
    "store_digest",
]

#: Directory, inside the store, of the default index; its dot keeps it out of
#: the store walk, and ``.gitignore`` keeps it out of Git.
DEFAULT_INDEX_DIR: Final = ".ykn"
INDEX_FILE: Final = "index.sqlite"
INDEX_FORMAT: Final = "ykn-note-index"
INDEX_FORMAT_VERSION: Final = "1"

_SCHEMA: Final = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE files (path TEXT PRIMARY KEY, digest TEXT NOT NULL)",
    "CREATE TABLE notes (id TEXT NOT NULL, rev INTEGER NOT NULL, kind TEXT NOT NULL,"
    " current INTEGER NOT NULL, method_id TEXT, path TEXT NOT NULL,"
    " statement TEXT NOT NULL, PRIMARY KEY (id, rev))",
    "CREATE INDEX notes_method_id ON notes (method_id)",
    "CREATE TABLE postings (term TEXT NOT NULL, id TEXT NOT NULL, rev INTEGER NOT NULL,"
    " field TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY (term, id, rev, field))"
    " WITHOUT ROWID",
)


class IndexBuildError(Exception):
    """The index cannot be built; ``kind`` names the reason, ``incomplete`` selects exit 3."""

    def __init__(self, message: str, *, kind: str, incomplete: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.incomplete = incomplete


def default_index_path(store: str | os.PathLike[str]) -> Path:
    """``<store>/.ykn/index.sqlite``."""
    return Path(store) / DEFAULT_INDEX_DIR / INDEX_FILE


# --- fingerprint of the note files -------------------------------------------------


def file_digests(root: str | os.PathLike[str]) -> dict[str, str]:
    """``path -> digest`` of every file the store walk sees, links included.

    A regular file gets ``sha256:<hex>`` of its bytes; a link, an oversized or
    an unreadable file gets a marker instead, so any of them makes an index
    built without it stale.
    """
    base = Path(root)
    candidates, links, _ = walk_store(base)
    out = {defect.path: "link" for defect in links}
    for rel, path in candidates:
        try:
            size = path.stat().st_size
            if size > MAX_NOTE_BYTES:
                out[rel] = f"oversize:{size}"
                continue
            out[rel] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            out[rel] = "unreadable"
    return dict(sorted(out.items()))


def store_digest(digests: Mapping[str, str]) -> str:
    """One ``sha256:`` digest of the whole store: canonical JSON of the sorted pairs."""
    return digest([[path, value] for path, value in sorted(digests.items())])


# --- build ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BuildResult:
    """What ``ykn index build`` wrote."""

    path: Path
    store_digest: str
    files: int
    notes: int
    postings: int


def _load_clean(store: Path) -> LoadedStore:
    try:
        loaded = load_store(store)
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise IndexBuildError(str(exc), kind="store_not_found") from None
    if loaded.defects:
        raise IndexBuildError(
            f"note store {store} has {len(loaded.defects)} defect(s); run 'ykn check'",
            kind="store_has_defects",
            incomplete=loaded.io_failed,
        )
    return loaded


def build_index(
    store: str | os.PathLike[str], index: str | os.PathLike[str] | None = None
) -> BuildResult:
    """Build the index of ``store`` at ``index`` (default :func:`default_index_path`).

    Refuses a store with defects, as every query does. The digests are taken
    before and after reading the notes; if the files changed in between, the
    build is abandoned rather than recorded as fresh.
    """
    root = Path(store)
    target = default_index_path(root) if index is None else Path(index)
    if sqlite3 is None:  # pragma: no cover - CPython builds ship it
        raise IndexBuildError(
            "this Python has no sqlite3 module", kind="index_unavailable", incomplete=True
        )
    before = file_digests(root) if root.is_dir() else {}
    loaded = _load_clean(root)
    corpus = Corpus.from_store(loaded)
    digests = file_digests(root)
    if digests != before:
        raise IndexBuildError(
            "the note files changed while the index was built; build again",
            kind="store_changed",
            incomplete=True,
        )
    whole = store_digest(digests)
    meta = {
        "format": INDEX_FORMAT,
        "format_version": INDEX_FORMAT_VERSION,
        "tokenizer_version": str(TOKENIZER_VERSION),
        "store_digest": whole,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f"{target.name}.tmp-{os.getpid()}")
    temporary.unlink(missing_ok=True)
    try:
        connection = sqlite3.connect(str(temporary))
        try:
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.executemany("INSERT INTO meta VALUES (?, ?)", sorted(meta.items()))
            connection.executemany("INSERT INTO files VALUES (?, ?)", sorted(digests.items()))
            connection.executemany(
                "INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    (d.id, d.rev, d.kind, int(d.current), d.method_id, d.path, d.statement)
                    for d in corpus.docs.values()
                ),
            )
            connection.executemany(
                "INSERT INTO postings VALUES (?, ?, ?, ?, ?)",
                ((term, key[0], key[1], field, n) for term, key, field, n in corpus.postings),
            )
            connection.commit()
        finally:
            connection.close()
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return BuildResult(target, whole, len(digests), len(corpus.docs), len(corpus.postings))


# --- query side ----------------------------------------------------------------------


@dataclass(frozen=True)
class IndexState:
    """Whether a query can use the index, and why not.

    ``state`` is ``fresh``, ``stale``, ``missing``, ``unreadable`` or
    ``unavailable``; ``warning`` is ``None`` only when fresh. ``changes``
    counts the ``added``, ``removed`` and ``changed`` files of a stale index.
    """

    path: Path
    state: str
    warning: str | None
    current_digest: str
    changes: Mapping[str, int]

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"path": self.path.as_posix(), "state": self.state}
        if self.state == "stale":
            out["changes"] = dict(self.changes)
        return out


class SqliteSource:
    """A :class:`~ykn.memory.search.PostingSource` reading an open, fresh index."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._docs: dict[Key, DocMeta] | None = None

    def documents(self) -> Mapping[Key, DocMeta]:
        if self._docs is None:
            rows = self._connection.execute(
                "SELECT id, rev, kind, current, method_id, path, statement FROM notes"
                " ORDER BY id, rev"
            )
            self._docs = {
                (r[0], r[1]): DocMeta(r[0], r[1], r[2], bool(r[3]), r[4], r[5], r[6]) for r in rows
            }
        return self._docs

    def prefix_postings(self, prefix: str) -> Iterable[Posting]:
        # BINARY collation compares UTF-8 bytes, which orders like code points;
        # no token contains U+10FFFF, so the range is exactly the prefix.
        rows = self._connection.execute(
            "SELECT term, id, rev, field, count FROM postings WHERE term >= ? AND term < ?"
            " ORDER BY term, id, rev, field",
            (prefix, prefix + "\U0010ffff"),
        )
        for term, name, rev, field, count in rows:
            yield term, (name, rev), field, count


def _connect_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def _read_meta(connection: sqlite3.Connection) -> tuple[dict[str, str], dict[str, str]]:
    meta = dict(connection.execute("SELECT key, value FROM meta").fetchall())
    files = dict(connection.execute("SELECT path, digest FROM files").fetchall())
    return meta, files


def _compare(built: Mapping[str, str], now: Mapping[str, str]) -> dict[str, int]:
    return {
        "added": len(now.keys() - built.keys()),
        "removed": len(built.keys() - now.keys()),
        "changed": sum(1 for p in built.keys() & now.keys() if built[p] != now[p]),
    }


@contextmanager
def open_source(
    store: str | os.PathLike[str], index: str | os.PathLike[str] | None = None
) -> Iterator[tuple[IndexState, SqliteSource | None]]:
    """Yield the index state and, when the index is fresh, a source reading it.

    The connection is read-only and closed on exit. When the source is
    ``None`` the caller answers from the files and reports ``state.warning``.
    """
    root = Path(store)
    path = default_index_path(root) if index is None else Path(index)
    now = file_digests(root)
    current = store_digest(now)

    def state(
        name: str, warning: str | None, changes: Mapping[str, int] | None = None
    ) -> IndexState:
        return IndexState(path, name, warning, current, dict(changes or {}))

    if sqlite3 is None:  # pragma: no cover - CPython builds ship it
        yield (
            state(
                "unavailable",
                "index_unavailable: this Python has no sqlite3 module; "
                "answered from the note files",
            ),
            None,
        )
        return
    if not path.is_file():
        yield (
            state(
                "missing",
                f"index_missing: no index at {path.as_posix()}; "
                "answered from the note files (run 'ykn index build')",
            ),
            None,
        )
        return
    try:
        connection: sqlite3.Connection | None = _connect_ro(path)
    except sqlite3.Error:
        connection = None
    if connection is None:
        yield (
            state(
                "unreadable",
                f"index_unreadable: {path.as_posix()} cannot be opened; "
                "answered from the note files (run 'ykn index build')",
            ),
            None,
        )
        return
    try:
        try:
            meta, built = _read_meta(connection)
        except sqlite3.Error:
            meta, built = {}, {}
        expected = {
            "format": INDEX_FORMAT,
            "format_version": INDEX_FORMAT_VERSION,
            "tokenizer_version": str(TOKENIZER_VERSION),
        }
        if any(meta.get(k) != v for k, v in expected.items()):
            yield (
                state(
                    "unreadable",
                    f"index_unreadable: {path.as_posix()} is not a note "
                    "index of this version; answered from the note files "
                    "(run 'ykn index build')",
                ),
                None,
            )
        elif meta.get("store_digest") != current or built != now:
            changes = _compare(built, now)
            summary = ", ".join(f"{n} {what}" for what, n in changes.items())
            yield (
                state(
                    "stale",
                    f"index_stale: the note files changed since the index was "
                    f"built ({summary}); answered from the note files "
                    "(run 'ykn index build')",
                    changes,
                ),
                None,
            )
        else:
            yield state("fresh", None), SqliteSource(connection)
    finally:
        connection.close()
