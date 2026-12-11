"""The note layer: axiomatic memory notes, their files and the queries on them.

Standard library only; imports nothing but :mod:`ykn._core` (ROADMAP M1).
See memory/01_axiomatic_notes.md for the rules and
memory/03_store_and_retrieval.md for the file format.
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

__all__ = [
    "ATTEMPT_OUTCOMES",
    "BASES",
    "MAX_NOTE_BYTES",
    "NOTE_KINDS",
    "STANDINGS",
    "Defect",
    "FileDefect",
    "LoadedStore",
    "NoteFile",
    "NoteStore",
    "attempts_for",
    "check_note",
    "check_store",
    "dependents",
    "expected_file_name",
    "find_defects",
    "footprint",
    "format_key",
    "load_store",
    "parse_note",
    "parse_pin",
    "standing",
]
