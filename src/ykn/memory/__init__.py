"""The note layer: axiomatic memory notes, their files and the queries on them.

Standard library only; imports nothing but :mod:`ykn._core` (ROADMAP M1).
See memory/01_axiomatic_notes.md for the rules and
memory/03_store_and_retrieval.md for the file format, the rebuildable index
and full-text search (ROADMAP M2).
"""

from __future__ import annotations

from ykn.memory.files import (
    MAX_NOTE_BYTES,
    FileDefect,
    LoadedStore,
    NoteFile,
    expected_file_name,
    load_store,
    parse_note,
    walk_store,
)
from ykn.memory.index import (
    BuildResult,
    IndexBuildError,
    IndexState,
    build_index,
    default_index_path,
    file_digests,
    open_source,
    store_digest,
)
from ykn.memory.notes import (
    ATTEMPT_OUTCOMES,
    BASES,
    NOTE_KINDS,
    STANDINGS,
    Defect,
    NoteStore,
    attempts_for,
    check_note,
    check_store,
    dependents,
    find_defects,
    footprint,
    format_key,
    parse_pin,
    standing,
)
from ykn.memory.search import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    Corpus,
    DocMeta,
    SearchError,
    SearchPage,
    search,
    tokens,
)

__all__ = [
    "ATTEMPT_OUTCOMES",
    "BASES",
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "MAX_NOTE_BYTES",
    "NOTE_KINDS",
    "STANDINGS",
    "BuildResult",
    "Corpus",
    "Defect",
    "DocMeta",
    "FileDefect",
    "IndexBuildError",
    "IndexState",
    "LoadedStore",
    "NoteFile",
    "NoteStore",
    "SearchError",
    "SearchPage",
    "attempts_for",
    "build_index",
    "check_note",
    "check_store",
    "default_index_path",
    "dependents",
    "expected_file_name",
    "file_digests",
    "find_defects",
    "footprint",
    "format_key",
    "load_store",
    "open_source",
    "parse_note",
    "parse_pin",
    "search",
    "standing",
    "store_digest",
    "tokens",
    "walk_store",
]
