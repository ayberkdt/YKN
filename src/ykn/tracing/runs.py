"""Run files: ``.science/runs/<run_id>.json``, written atomically, checked on read.

architecture/01_repository.md lists ``.science/runs/`` among the generated
directories that Git ignores. A run file is written once, when its session
ends: to a temporary file in the same directory, then renamed over the
target (:func:`os.replace`), so a reader never sees half a file. Reading
checks the size limit, strict JSON (no duplicate keys, no ``NaN``), the
schema (:func:`ykn.tracing.events.run_schema_problems`) and the graph rules
(:func:`ykn.tracing.events.graph_problems`); any failure is a
:class:`ykn._core.errors.SchemaError`.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.errors import SchemaError
from ykn.tracing.events import graph_problems, run_schema_problems

__all__ = ["DEFAULT_RUNS", "MAX_RUN_BYTES", "load_run", "resolve_run", "run_bytes", "save_run"]

#: Default runs directory, relative to the project root.
DEFAULT_RUNS: Final = ".science/runs"
#: Largest run file read, in bytes.
MAX_RUN_BYTES: Final = 256 * 1024 * 1024

_RUN_ID: Final = re.compile(r"RUN-[0-9a-f]{16}")


def run_bytes(document: Mapping[str, Any]) -> bytes:
    """The bytes written for a run document: sorted keys, one space indent, final newline."""
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, indent=1, allow_nan=False)
    return (text + "\n").encode("utf-8")


def save_run(document: Mapping[str, Any], runs_dir: Path) -> Path:
    """Check ``document`` and write it to ``runs_dir/<run_id>.json`` atomically."""
    problems = run_schema_problems(document)
    if not problems:
        problems = graph_problems(document)
    if problems:
        raise SchemaError(f"run document is invalid: {problems[0]}")
    runs_dir = Path(runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)
    path = runs_dir / f"{document['run_id']}.json"
    handle, temp = tempfile.mkstemp(prefix=".run-", suffix=".tmp", dir=runs_dir)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(run_bytes(document))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path


def resolve_run(ref: str, runs_dir: Path) -> Path:
    """The file of run ``ref``: a ``RUN-…`` id looked up in ``runs_dir``, else a path."""
    if _RUN_ID.fullmatch(ref):
        return Path(runs_dir) / f"{ref}.json"
    return Path(ref)


def load_run(path: Path) -> dict[str, Any]:
    """Read and check one run file (module notes).

    A missing or unreadable file raises :class:`OSError`; a malformed one
    :class:`SchemaError` (``SE1003`` when too large, ``SE1002`` for duplicate
    keys or ``NaN``, ``SE1001`` otherwise).
    """
    if path.stat().st_size > MAX_RUN_BYTES:
        raise SchemaError(f"{path}: larger than {MAX_RUN_BYTES} bytes", code="SE1003")
    try:
        document = loads_strict(path.read_bytes().decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise SchemaError(f"{path}: not UTF-8: {exc}") from None
    except json.JSONDecodeError as exc:
        raise SchemaError(f"{path}: not JSON: {exc}") from None
    problems = run_schema_problems(document)
    if not problems:
        problems = graph_problems(document)
    if problems:
        shown = "; ".join(str(p) for p in problems[:3])
        more = f" (and {len(problems) - 3} more)" if len(problems) > 3 else ""
        raise SchemaError(f"{path}: not a valid run: {shown}{more}")
    assert isinstance(document, dict)
    return document
