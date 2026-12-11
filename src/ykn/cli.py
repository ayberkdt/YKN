"""Thin command-line interface: parse, call a service, return an exit code.

Exit codes (architecture/03_data_model.md):

* ``0`` success, including a successful query whose rows contain ``unknown``;
* ``1`` policy violation;
* ``2`` usage or schema error;
* ``3`` the operation could not complete (no network, incomplete trace,
  unreachable source).

Machine output goes to standard output as JSON; logs go to standard error.
Every JSON response carries the envelope fields ``schema_version``,
``truncated``, ``next_cursor`` and ``warnings`` (architecture/02_sdk_design.md);
commands that answer from a catalog also pass ``catalog_digest``.

Note commands (ROADMAP M1, memory/03_store_and_retrieval.md), all offline and
reading the store directory given by ``--store`` (default ``notes``):

* ``check``: validate every note file; ``0`` without defects, ``2`` with
  defects (format, schema and rules between notes are all schema errors),
  ``3`` if a file could not be read. ``check`` has no policy yet, so it never
  returns ``1``; stale notes are not defects.
* ``show <id>[@rev]``: the note, its file, its standing and the reasons;
* ``why <id>[@rev]``: standing with reasons and the footprint;
* ``impact <id>``: current dependents (with their standing) and attempts.

A query on a store with defects, or on an id that is not on record, is a
usage or schema error (``2``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from enum import IntEnum
from typing import Any, Final, TextIO

from ykn import __version__
from ykn.memory import FileDefect, LoadedStore, NoteStore, load_store, parse_pin

__all__ = [
    "ENVELOPE_FIELDS",
    "RESPONSE_SCHEMA_VERSION",
    "ExitCode",
    "build_parser",
    "emit_json",
    "envelope",
    "main",
]


class ExitCode(IntEnum):
    """Process exit codes of every ``ykn`` command."""

    OK = 0
    POLICY_VIOLATION = 1
    USAGE_ERROR = 2
    INCOMPLETE = 3


#: Version of the response envelope, matching the ``schema_version`` const of
#: the response schemas under ``schemas/``.
RESPONSE_SCHEMA_VERSION: Final = "1.0"

#: Fields every JSON response carries, set by :func:`envelope`.
ENVELOPE_FIELDS: Final = ("schema_version", "truncated", "next_cursor", "warnings")


def envelope(
    payload: Mapping[str, Any],
    *,
    truncated: bool = False,
    next_cursor: str | None = None,
    warnings: Iterable[str] = (),
    catalog_digest: str | None = None,
) -> dict[str, Any]:
    """Return ``payload`` wrapped in the response envelope.

    The payload may not set an envelope field itself; ``catalog_digest`` is
    added only when given. A truncated response must name the cursor that
    continues it, and a cursor implies truncation.
    """
    reserved = {*ENVELOPE_FIELDS, "catalog_digest"} & payload.keys()
    if reserved:
        raise ValueError(f"payload sets envelope fields: {sorted(reserved)}")
    if not isinstance(truncated, bool):
        raise TypeError("truncated must be a bool")
    if next_cursor is not None and not isinstance(next_cursor, str):
        raise TypeError("next_cursor must be a string or None")
    if truncated != (next_cursor is not None):
        raise ValueError("truncated is true exactly when next_cursor is given")
    warning_list = list(warnings)
    if not all(isinstance(w, str) for w in warning_list):
        raise TypeError("warnings must be strings")
    out: dict[str, Any] = {
        "schema_version": RESPONSE_SCHEMA_VERSION,
        "truncated": truncated,
        "next_cursor": next_cursor,
        "warnings": warning_list,
    }
    if catalog_digest is not None:
        out["catalog_digest"] = catalog_digest
    out.update(payload)
    return out


def emit_json(
    payload: Mapping[str, Any],
    *,
    stream: TextIO | None = None,
    truncated: bool = False,
    next_cursor: str | None = None,
    warnings: Iterable[str] = (),
    catalog_digest: str | None = None,
) -> None:
    """Write one enveloped JSON response and a newline to ``stream`` (default stdout).

    Keys are sorted so that the same response always has the same text;
    ``NaN`` and infinities are refused.
    """
    document = envelope(
        payload,
        truncated=truncated,
        next_cursor=next_cursor,
        warnings=warnings,
        catalog_digest=catalog_digest,
    )
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False)
    out = sys.stdout if stream is None else stream
    out.write(text + "\n")


# --- note commands (M1) ---------------------------------------------------------

DEFAULT_STORE: Final = "notes"


class _CommandError(Exception):
    """A command cannot answer; carries the exit code and, for --json, a kind."""

    def __init__(
        self,
        message: str,
        *,
        kind: str,
        code: ExitCode = ExitCode.USAGE_ERROR,
        defects: Sequence[FileDefect] = (),
        warnings: Sequence[str] = (),
    ) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code
        self.defects = tuple(defects)
        self.warnings = tuple(warnings)


def _load(store: str) -> LoadedStore:
    try:
        return load_store(store)
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise _CommandError(str(exc), kind="store_not_found") from None


def _valid_store(store: str) -> tuple[LoadedStore, NoteStore]:
    loaded = _load(store)
    if loaded.defects:
        raise _CommandError(
            f"note store {store} has {len(loaded.defects)} defect(s); run 'ykn check'",
            kind="store_has_defects",
            code=ExitCode.INCOMPLETE if loaded.io_failed else ExitCode.USAGE_ERROR,
            defects=loaded.defects,
            warnings=loaded.warnings,
        )
    return loaded, loaded.store()


def _target(text: str, notes: NoteStore, *, allow_rev: bool) -> tuple[str, int | None]:
    name, rev = text, None
    if "@" in text:
        pin = parse_pin(text)
        if pin is None or not allow_rev:
            what = "an id@rev pin" if pin is None else "an id without @rev"
            raise _CommandError(f"expected {what}: {text!r}", kind="bad_target")
        name, rev = pin
    if name not in notes:
        raise _CommandError(f"no note {name!r} in the store", kind="unknown_note")
    try:
        notes.key(name, rev)
    except KeyError:
        raise _CommandError(f"no revision {text!r} in the store", kind="unknown_note") from None
    return name, rev


def _bullets(items: Iterable[str]) -> list[str]:
    lines = [f"  - {item}" for item in items]
    return lines or ["  (none)"]


def _cmd_check(args: argparse.Namespace) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    loaded = _load(args.store)
    code = ExitCode.OK
    if loaded.defects:
        code = ExitCode.INCOMPLETE if loaded.io_failed else ExitCode.USAGE_ERROR
    payload = {
        "command": "check",
        "store": args.store,
        "notes": len(loaded.files),
        "ok": loaded.ok,
        "defects": [d.as_dict() for d in loaded.defects],
    }
    lines = [str(d) for d in loaded.defects]
    lines.append(f"{args.store}: {len(loaded.files)} note(s), {len(loaded.defects)} defect(s)")
    return code, payload, lines, list(loaded.warnings)


def _cmd_show(args: argparse.Namespace) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    loaded, notes = _valid_store(args.store)
    name, rev = _target(args.id, notes, allow_rev=True)
    key = notes.key(name, rev)
    header = notes.get(*key)
    note_file = loaded.file_of(*key)
    state, reasons = notes.standing(*key)
    current = notes.current_rev(name)
    payload = {
        "command": "show",
        "id": name,
        "rev": key[1],
        "current_rev": current,
        "path": note_file.path,
        "note": header,
        "standing": state,
        "reasons": reasons,
        "body": note_file.body,
    }
    lines = [f"{name}@{key[1]} ({header['kind']})  file: {note_file.path}"]
    if key[1] != current:
        lines.append(f"older revision; current is @{current}")
    lines += [f"standing: {state}", *_bullets(reasons), f"statement: {header['statement']}"]
    for field in ("basis", "goal", "outcome"):
        if field in header:
            lines.append(f"{field}: {header[field]}")
    for field in ("uses", "gaps", "sources"):
        if header.get(field):
            lines += [f"{field}:", *_bullets(header[field])]
    if note_file.body.strip():
        lines += ["", note_file.body.strip("\n")]
    return ExitCode.OK, payload, lines, []


def _cmd_why(args: argparse.Namespace) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    _, notes = _valid_store(args.store)
    name, rev = _target(args.id, notes, allow_rev=True)
    key = notes.key(name, rev)
    state, reasons = notes.standing(*key)
    found = notes.footprint(*key)
    payload = {
        "command": "why",
        "id": name,
        "rev": key[1],
        "standing": state,
        "reasons": reasons,
        "footprint": found,
    }
    lines = [f"{name}@{key[1]}: {state}", "reasons:", *_bullets(reasons), "footprint:"]
    for part, items in found.items():
        lines += [f" {part}:", *(f" {line}" for line in _bullets(items))]
    return ExitCode.OK, payload, lines, []


def _cmd_impact(args: argparse.Namespace) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    _, notes = _valid_store(args.store)
    name, _ = _target(args.id, notes, allow_rev=False)
    rows = []
    for user in notes.dependents(name):
        rev = notes.current_rev(user)
        rows.append({"id": user, "rev": rev, "standing": notes.standing(user)[0]})
    attempts = [{"id": i, "outcome": o} for i, o in notes.attempts_for(name)]
    payload = {
        "command": "impact",
        "id": name,
        "current_rev": notes.current_rev(name),
        "dependents": rows,
        "attempts": attempts,
    }
    lines = [f"{name}: {len(rows)} dependent note(s) to recheck"]
    lines += _bullets(f"{r['id']}@{r['rev']}  {r['standing']}" for r in rows)
    lines += [f"attempts at {name}:", *_bullets(f"{a['id']}: {a['outcome']}" for a in attempts)]
    return ExitCode.OK, payload, lines, []


def _run(args: argparse.Namespace) -> int:
    """Run a note command, print human or JSON output and return the exit code."""
    try:
        code, payload, lines, warnings = args.handler(args)
    except _CommandError as exc:
        if args.json:
            error = {"kind": exc.kind, "message": exc.message}
            body = {"command": args.command, "error": error}
            if exc.defects:
                body["defects"] = [d.as_dict() for d in exc.defects]
            emit_json(body, warnings=exc.warnings)
        else:
            for defect in exc.defects:
                print(defect, file=sys.stderr)
            print(f"ykn {args.command}: error: {exc.message}", file=sys.stderr)
        return int(exc.code)
    if args.json:
        emit_json(payload, warnings=warnings)
    else:
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        print("\n".join(lines))
    return int(code)


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser with every subcommand registered."""
    parser = argparse.ArgumentParser(
        prog="ykn",
        description="YKN: axiomatic research memory and evidence provenance.",
    )
    parser.add_argument("--version", action="version", version=f"ykn {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    def add(name: str, handler: Any, help_text: str, target: str | None) -> None:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        if target is not None:
            sub.add_argument("id", metavar=target)
        sub.add_argument(
            "--store",
            default=DEFAULT_STORE,
            metavar="DIR",
            help=f"note store directory (default: {DEFAULT_STORE})",
        )
        sub.add_argument("--json", action="store_true", help="print one JSON response")
        sub.set_defaults(handler=handler)

    add("check", _cmd_check, "validate every note file of the store", None)
    add("show", _cmd_show, "show a note, its standing and the reasons", "ID[@REV]")
    add("why", _cmd_why, "standing with reasons and the footprint of a note", "ID[@REV]")
    add("impact", _cmd_impact, "current notes resting on a note, and attempts at it", "ID")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return its exit code; never raises ``SystemExit``."""
    parser = build_parser()
    try:
        args = parser.parse_args(None if argv is None else list(argv))
    except SystemExit as exc:
        # argparse exits 0 after --help/--version and 2 on a usage error.
        return int(ExitCode.OK if exc.code in (0, None) else ExitCode.USAGE_ERROR)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("ykn: error: no command given", file=sys.stderr)
        return int(ExitCode.USAGE_ERROR)
    return _run(args)
