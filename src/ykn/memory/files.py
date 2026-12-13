"""Note files and note stores on disk (memory/02_capture.md, 03_store_and_retrieval.md, ADR-0008).

A note store is a directory under version control. Every ``*.md`` file in it,
at any depth, is one note revision::

    ---
    {"id": "example.stats.mean_variance", "kind": "result", "rev": 1, ...}
    ---

    Free Markdown body for people; never read by the checks.

The file format, as fixed for M1 (written down in memory/03_store_and_retrieval.md):

* the first line is exactly ``---``; the header runs to the next line that is
  exactly ``---``; everything after that line is the body;
* the header is one JSON object, parsed with the strict parser of
  :mod:`ykn._core.canonical` (duplicate keys and ``NaN``/``Infinity`` are
  ``SE1002``); it is the only input of the checks;
* the file is UTF-8; ``\\r\\n`` line ends are read as ``\\n``;
* the file name is ``<id>@<rev>.md`` and must agree with the header;
* directories and files whose name starts with ``.`` are not part of the
  store, nor is the top-level ``proposed/`` directory (model-proposed notes
  awaiting review, memory/02_capture.md); other non-``.md`` files are ignored;
* a file larger than :data:`MAX_NOTE_BYTES`, a symbolic link and a header
  nested too deeply are ``SE1003``; links are never followed.

Parsing never executes, imports or evaluates note content and never touches
the network: it reads bytes and calls ``json.loads``.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.errors import SchemaError
from ykn._core.links import escapes, is_link
from ykn.memory.notes import Defect, NoteStore, check_note, find_defects, parse_pin

__all__ = [
    "DELIMITER",
    "MAX_NOTE_BYTES",
    "NOTE_SUFFIX",
    "PROPOSED_DIR",
    "FileDefect",
    "LoadedStore",
    "NoteFile",
    "expected_file_name",
    "load_store",
    "parse_note",
    "walk_store",
]

#: Line that opens and closes the JSON header.
DELIMITER: Final = "---"
#: Suffix of a note file.
NOTE_SUFFIX: Final = ".md"
#: Top-level directory of proposed notes, which no check or query reads.
PROPOSED_DIR: Final = "proposed"
#: Largest note file read, in bytes (architecture/04_threat_model.md, T3).
MAX_NOTE_BYTES: Final = 256 * 1024


@dataclass(frozen=True, slots=True)
class FileDefect:
    """A defect located in a file of the store.

    ``path`` is relative to the store root and uses ``/``; ``line`` counts
    from 1 and is ``None`` when no line can be named (a missing field, a
    file that cannot be read).
    """

    path: str
    line: int | None
    code: str
    message: str

    def __str__(self) -> str:
        where = self.path if self.line is None else f"{self.path}:{self.line}"
        return f"{where}: {self.code}: {self.message}"

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "line": self.line, "code": self.code, "message": self.message}


@dataclass(frozen=True, slots=True)
class NoteFile:
    """One parsed note file: its header, its body and where each header key starts."""

    path: str
    header: dict[str, Any]
    body: str
    key_lines: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class LoadedStore:
    """Every note file of a store directory and every defect found reading or checking it."""

    root: Path
    files: tuple[NoteFile, ...]
    defects: tuple[FileDefect, ...]
    warnings: tuple[str, ...]
    #: A file could not be read at all (the check did not complete: exit 3).
    io_failed: bool

    @property
    def ok(self) -> bool:
        return not self.defects

    def store(self) -> NoteStore:
        """The validated store; raises :class:`SchemaError` if any defect was found."""
        if self.defects:
            raise SchemaError("; ".join(map(str, self.defects)), code=self.defects[0].code)
        return NoteStore(f.header for f in self.files)

    def file_of(self, name: str, rev: int) -> NoteFile:
        """The file that declares ``name@rev``."""
        for note_file in self.files:
            if note_file.header.get("id") == name and note_file.header.get("rev") == rev:
                return note_file
        raise KeyError(f"{name}@{rev}")


def expected_file_name(header: Mapping[str, Any]) -> str | None:
    """``<id>@<rev>.md`` for a header with a usable id and rev, else ``None``."""
    name, rev = header.get("id"), header.get("rev")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        return None
    pin = f"{name}@{rev}"
    return pin + NOTE_SUFFIX if isinstance(name, str) and parse_pin(pin) is not None else None


def _top_level_keys(text: str, first_line: int) -> list[tuple[str, int]]:
    """``(key, file line)`` of every top-level key of a syntactically valid JSON object.

    A small scanner that only tracks strings and nesting depth; it is run on
    text that ``json`` already accepted, so it needs no error handling.
    """
    keys: list[tuple[str, int]] = []
    depth, i, line, size = 0, 0, first_line, len(text)
    while i < size:
        char = text[i]
        if char == "\n":
            line += 1
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        elif char == '"':
            start, start_line, i = i, line, i + 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            raw = text[start : i + 1]
            j = i + 1
            while j < size and text[j] in " \t\r\n":
                j += 1
            if depth == 1 and j < size and text[j] == ":":
                decoded = json.loads(raw)  # a lone string; loads_strict refuses surrogates
                keys.append((decoded, start_line))
        i += 1
    return keys


def parse_note(data: bytes | str, path: str) -> tuple[NoteFile | None, list[FileDefect]]:
    """Parse one note file. Returns the file (or ``None``) and its format defects."""

    def defect(line: int | None, message: str, code: str = "SE1001") -> list[FileDefect]:
        return [FileDefect(path, line, code, message)]

    if isinstance(data, bytes):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            return None, defect(data.count(b"\n", 0, exc.start) + 1, "file is not valid UTF-8")
    else:
        text = data
    lines = text.replace("\r\n", "\n").split("\n")
    if lines[0] != DELIMITER:
        return None, defect(1, f"a note file starts with a line {DELIMITER!r} (JSON header)")
    try:
        close = lines.index(DELIMITER, 1)
    except ValueError:
        return None, defect(1, f"the header is not closed by a line {DELIMITER!r}")
    header_text = "\n".join(lines[1:close])
    if not header_text.strip():
        return None, defect(2, "the header is empty; it is one JSON object")
    try:
        header = loads_strict(header_text)
    except JSONDecodeError as exc:
        return None, defect(
            exc.lineno + 1, f"the header is not valid JSON: {exc.msg} (column {exc.colno})"
        )
    except SchemaError as exc:  # duplicate key or nonfinite number
        line = 2
        seen: set[str] = set()
        for key, key_line in _top_level_keys(header_text, 2):
            if key in seen:
                line = key_line
                break
            seen.add(key)
        return None, defect(line, exc.message, exc.code)
    except RecursionError:
        return None, defect(2, "the header nests too deeply", "SE1003")
    if not isinstance(header, dict):
        return None, defect(2, f"the header is a JSON object, not {type(header).__name__}")
    key_lines: dict[str, int] = {}
    for key, key_line in _top_level_keys(header_text, 2):
        key_lines.setdefault(key, key_line)
    body = "\n".join(lines[close + 1 :])
    return NoteFile(path, header, body, key_lines), []


def walk_store(root: Path) -> tuple[list[tuple[str, Path]], list[FileDefect], int]:
    """Candidate note files as ``(relative path, path)``, link defects, proposed file count.

    The same walk decides what :func:`load_store` reads and what the index
    fingerprints, so the two can never disagree on which files are notes.
    """
    found: list[tuple[str, Path]] = []
    defects: list[FileDefect] = []
    proposed = 0
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(directory)
        rel_dir = here.relative_to(root)
        keep = []
        for name in sorted(dirnames):
            rel = (rel_dir / name).as_posix()
            if name.startswith("."):
                continue
            if rel == PROPOSED_DIR:
                proposed += sum(
                    1
                    for _, _, files in os.walk(here / name)
                    for f in files
                    if f.endswith(NOTE_SUFFIX)
                )
                continue
            if is_link(here / name):
                defects.append(FileDefect(rel, None, "SE1003", "symbolic link is not followed"))
                continue
            if escapes(root, here / name):
                defects.append(FileDefect(rel, None, "SE1003", "path leaves the note store"))
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            if name.startswith(".") or not name.endswith(NOTE_SUFFIX):
                continue
            rel = (rel_dir / name).as_posix()
            if is_link(here / name):
                defects.append(FileDefect(rel, None, "SE1003", "symbolic link is not followed"))
                continue
            if escapes(root, here / name):
                defects.append(FileDefect(rel, None, "SE1003", "path leaves the note store"))
                continue
            found.append((rel, here / name))
    found.sort(key=lambda item: item[0])
    return found, defects, proposed


def _locate(defect: Defect, files: list[NoteFile]) -> FileDefect:
    note_file = files[defect.index] if defect.index is not None else None
    if note_file is None:  # pragma: no cover - every store defect of a list names a note
        return FileDefect(".", None, defect.code, defect.message)
    line = note_file.key_lines.get(defect.field) if defect.field else None
    return FileDefect(note_file.path, line, defect.code, defect.message)


def load_store(root: str | os.PathLike[str]) -> LoadedStore:
    """Read and check every note file under ``root``.

    Raises ``FileNotFoundError`` or ``NotADirectoryError`` if ``root`` is not
    a directory; every other problem is returned as a :class:`FileDefect`.
    Cross-note rules are checked only when every file parsed, since a file
    that could not be read would make its dependents look undeclared.
    """
    base = Path(root)
    if not base.exists():
        raise FileNotFoundError(f"note store not found: {base}")
    if not base.is_dir():
        raise NotADirectoryError(f"note store is not a directory: {base}")
    candidates, defects, proposed = walk_store(base)
    warnings: list[str] = []
    if proposed:
        warnings.append(f"{PROPOSED_DIR}/: {proposed} proposed note file(s) not checked")
    files: list[NoteFile] = []
    unparsed = 0
    io_failed = False
    for rel, path in candidates:
        try:
            size = path.stat().st_size
            if size > MAX_NOTE_BYTES:
                defects.append(
                    FileDefect(rel, None, "SE1003", f"file is larger than {MAX_NOTE_BYTES} bytes")
                )
                unparsed += 1
                continue
            data = path.read_bytes()
        except OSError as exc:
            defects.append(
                FileDefect(rel, None, "SE1001", f"file could not be read: {exc.strerror}")
            )
            unparsed += 1
            io_failed = True
            continue
        note_file, problems = parse_note(data, rel)
        if note_file is None:
            defects += problems
            unparsed += 1
            continue
        files.append(note_file)
        expected = expected_file_name(note_file.header)
        actual = rel.rsplit("/", 1)[-1]
        if expected is not None and actual != expected:
            line = note_file.key_lines.get("id")
            message = f"file name {actual!r} does not match the header; expected {expected!r}"
            defects.append(FileDefect(rel, line, "SE1001", message))
    headers = [f.header for f in files]
    if unparsed:
        warnings.append(f"rules between notes not checked: {unparsed} file(s) could not be parsed")
        found = [d for i, h in enumerate(headers) for d in check_note(h, i)]
    else:
        found = find_defects(headers)
    defects += [_locate(d, files) for d in found]
    defects.sort(key=lambda d: (d.path, d.line or 0))
    return LoadedStore(base, tuple(files), tuple(defects), tuple(warnings), io_failed)
