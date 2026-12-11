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

Index and search (ROADMAP M2, memory/03_store_and_retrieval.md):

* ``index build``: write the rebuildable index (default
  ``<store>/.ykn/index.sqlite``); ``2`` on a store with defects, ``3`` if a
  file could not be read or the files changed during the build;
* ``search <text>``: the approximate path. Ranked current revisions with
  ``--kind``, ``--namespace`` and the exact ``--method-id`` filter, ``--limit``
  (at most 25) and ``--cursor``; the response is ``truncated`` with a
  ``next_cursor`` when more matches follow. A stale, missing or unreadable
  index is reported as a warning (``index_stale``, ``index_missing``,
  ``index_unreadable``) and the query is answered from the note files.

Context bundles (ROADMAP M3, memory/03_store_and_retrieval.md):

* ``bundle <id>[@rev] --budget N``: the target's dependency closure at the
  pinned revisions first, then attempts, observations, open questions,
  dependents and, with ``--question``, search candidates, within a budget of
  ``N`` estimated tokens (``ceil(utf8_bytes/4)`` of each item's canonical
  JSON; not a model tokenizer). When the basis does not fit the bundle is
  ``partial`` and lists what was left out; that is still a successful query
  (``0``). ``--body`` adds the Markdown bodies, ``--candidates`` (0 to 25,
  default 10) bounds the search candidates. The same files, Git HEAD and
  options give the same bytes; the index is never read. ``3`` if the files
  changed while the bundle was built.

A query on a store with defects, or on an id that is not on record, is a
usage or schema error (``2``).

Citations (ROADMAP P1, provenance/01_citations.md). ``check`` is the note
store check since M1 and keeps that meaning; the SDK's ``check --offline``
(architecture/02_sdk_design.md) is the same command with a flag:

* ``check --offline [--policy P] [--config FILE] [--store DIR]``: run the
  offline checks configured in ``[tool.ykn]`` of ``pyproject.toml``: the
  citation check when ``references`` or ``sidecars`` are set, the note store
  check when ``notes`` is set or ``--store`` is given. Nothing configured is a
  usage error (``2``). The worst result wins: ``3`` a file could not be read,
  ``2`` a schema error (``SE1xxx``) or note store defect, ``1`` any other
  error under the policy (``SE2xxx``, ``SE3005``), ``0`` otherwise.
* ``refs verify --online --cache DIR``: check every DOI against Crossref and
  DataCite (the only command that uses the network, and only with
  ``--online``); ``3`` if a service did not answer, ``1`` on a conflict or an
  unresolved DOI, ``0`` otherwise. The store files are never rewritten.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from pathlib import Path
from typing import Any, Final, TextIO

from ykn import __version__
from ykn._core.config import POLICIES, ConfigError, ProjectConfig, load_config, project_path
from ykn._core.diagnostics import Diagnostic
from ykn._core.identifiers import IdKind, is_valid
from ykn.adapters.http import UrllibTransport
from ykn.citations.check import CitationReport, check_citations, report_dict
from ykn.citations.store import load_references
from ykn.citations.verify import DEFAULT_MAX_AGE_DAYS, Transport, verify_references
from ykn.memory import (
    DEFAULT_CANDIDATES,
    DEFAULT_LIMIT,
    MAX_BUDGET,
    MAX_LIMIT,
    NOTE_KINDS,
    BundleError,
    Corpus,
    FileDefect,
    IndexBuildError,
    LoadedStore,
    NoteStore,
    SearchError,
    build_index,
    bundle_store,
    load_store,
    open_source,
    parse_pin,
    search,
)
from ykn.memory.search import PostingSource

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
        diagnostics: Sequence[Diagnostic] = (),
    ) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code
        self.defects = tuple(defects)
        self.warnings = tuple(warnings)
        self.diagnostics = tuple(diagnostics)


@dataclass
class _Reply:
    """What a command answers: exit code, JSON payload, human lines, warnings, cursor."""

    code: ExitCode
    payload: dict[str, Any]
    lines: list[str]
    warnings: list[str] = field(default_factory=list)
    next_cursor: str | None = None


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


def _notes_check(store: str) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    loaded = _load(store)
    code = ExitCode.OK
    if loaded.defects:
        code = ExitCode.INCOMPLETE if loaded.io_failed else ExitCode.USAGE_ERROR
    payload = {
        "store": store,
        "notes": len(loaded.files),
        "ok": loaded.ok,
        "defects": [d.as_dict() for d in loaded.defects],
    }
    lines = [str(d) for d in loaded.defects]
    lines.append(f"{store}: {len(loaded.files)} note(s), {len(loaded.defects)} defect(s)")
    return code, payload, lines, list(loaded.warnings)


def _worst(codes: Iterable[ExitCode]) -> ExitCode:
    """Combine exit codes: could not complete > usage or schema > policy > success."""
    rank = {ExitCode.OK: 0, ExitCode.POLICY_VIOLATION: 1, ExitCode.USAGE_ERROR: 2}
    return max(codes, key=lambda c: rank.get(c, 3), default=ExitCode.OK)


def _config(args: argparse.Namespace) -> ProjectConfig:
    try:
        return load_config(None if args.config is None else Path(args.config))
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None
    except OSError as exc:
        raise _CommandError(
            f"configuration could not be read: {exc}",
            kind="config_unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None


def _citation_lines(report: CitationReport) -> list[str]:
    lines = [str(d) for d in report.diagnostics]
    store = report.store
    lines.append(
        f"references: {len(store.references)} from {len(store.files)} file(s); "
        f"sidecars: {len(report.sidecars)} method(s), "
        f"{sum(len(s.citations) for s in report.sidecars)} link(s); "
        f"policy {report.policy}: {report.errors} error(s), {report.warnings} warning(s)"
    )
    return lines


def _cmd_check(args: argparse.Namespace) -> _Reply:
    if not args.offline:
        if args.policy is not None or args.config is not None:
            raise _CommandError(
                "--policy and --config belong to 'check --offline'", kind="bad_usage"
            )
        code, found, text, notes_warnings = _notes_check(args.store or DEFAULT_STORE)
        return _Reply(code, {"command": "check", **found}, text, notes_warnings)
    config = _config(args)
    warnings = list(config.warnings)
    notes_store = args.store
    if notes_store is None and config.notes is not None:
        try:
            notes_store = project_path(config.root, config.notes).as_posix()
        except ConfigError as exc:
            raise _CommandError(str(exc), kind="bad_config") from None
    citations = bool(config.references or config.sidecars)
    if not citations and notes_store is None:
        raise _CommandError(
            "nothing to check offline: configure references, sidecars or notes in "
            "[tool.ykn] of pyproject.toml, or pass --store",
            kind="nothing_configured",
            warnings=warnings,
        )
    codes: list[ExitCode] = []
    lines: list[str] = []
    payload: dict[str, Any] = {
        "command": "check",
        "mode": "offline",
        "config": None if config.source is None else config.source.as_posix(),
        "policy": args.policy or config.policy,
        "citations": None,
        "notes": None,
    }
    if citations:
        try:
            report = check_citations(config, policy=args.policy)
        except ConfigError as exc:
            raise _CommandError(str(exc), kind="bad_config", warnings=warnings) from None
        codes.append(ExitCode(report.outcome.value))
        payload["citations"] = report_dict(report)
        lines += _citation_lines(report)
    if notes_store is not None:
        code, notes_payload, notes_lines, notes_warnings = _notes_check(notes_store)
        codes.append(code)
        payload["notes"] = notes_payload
        lines += notes_lines
        warnings += notes_warnings
    return _Reply(_worst(codes), payload, lines, warnings)


# --- references (P1.5) ----------------------------------------------------------------


def _cmd_refs_verify(args: argparse.Namespace) -> _Reply:
    if not args.online:
        raise _CommandError(
            "refs verify contacts Crossref and DataCite; pass --online to allow the network",
            kind="online_required",
        )
    config = _config(args)
    if not config.references:
        raise _CommandError(
            "no reference store: set references in [tool.ykn] of pyproject.toml",
            kind="nothing_configured",
            warnings=config.warnings,
        )
    try:
        store = load_references(config.root, config.references)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None
    errors = [d for d in store.diagnostics if d.severity == "error"]
    if errors or store.io_failed:
        raise _CommandError(
            "the reference store has defects; fix them first ('ykn check --offline')",
            kind="store_has_defects",
            code=ExitCode.INCOMPLETE if store.io_failed else ExitCode.USAGE_ERROR,
            diagnostics=store.diagnostics,
            warnings=config.warnings,
        )
    transport: Transport = args.transport or UrllibTransport(
        user_agent=f"ykn/{__version__} (+https://github.com/ayberkdt/YKN)", timeout=args.timeout
    )
    today = args.today or date.today()
    cache = Path(args.cache)
    try:
        results = verify_references(
            store.references.values(), transport, cache, today=today, max_age_days=args.max_age
        )
    except OSError as exc:
        raise _CommandError(
            f"the cache could not be written: {exc}",
            kind="cache_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    diagnostics = [
        Diagnostic(
            "SE2004",
            "error",
            store.references[r.reference_id].path,
            r.reference_id,
            "; ".join(r.mismatches),
        )
        for r in results
        if r.status == "conflict"
    ]
    code = ExitCode.OK
    if counts.get("unavailable"):
        code = ExitCode.INCOMPLETE
    elif counts.get("conflict") or counts.get("unresolved"):
        code = ExitCode.POLICY_VIOLATION
    payload = {
        "command": "refs verify",
        "mode": "online",
        "config": None if config.source is None else config.source.as_posix(),
        "cache": cache.as_posix(),
        "checked_on": today.isoformat(),
        "summary": dict(sorted(counts.items())),
        "results": [r.as_dict() for r in results],
        "diagnostics": [d.as_dict() for d in diagnostics],
    }
    lines = []
    for r in results:
        origin = f" via {r.service}" if r.service else ""
        cached = " (cached)" if r.cached else ""
        lines.append(f"{r.reference_id}: {r.status}{origin}{cached}  [stored: {r.stored_status}]")
        detail = "; ".join(r.mismatches) or r.message
        if detail:
            lines.append(f"    {detail}")
    summary = ", ".join(f"{n} {status}" for status, n in sorted(counts.items())) or "nothing"
    lines.append(f"{len(results)} reference(s): {summary}; the store files were not changed")
    return _Reply(code, payload, lines, list(config.warnings))


def _cmd_show(args: argparse.Namespace) -> _Reply:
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
    if "method_id" in header:
        # The note side of the link to code; the static catalog (P2) that
        # would confirm the code declares this method is not written yet.
        payload["code_link"] = {"method_id": header["method_id"], "catalog": "pending"}
    lines = [f"{name}@{key[1]} ({header['kind']})  file: {note_file.path}"]
    if key[1] != current:
        lines.append(f"older revision; current is @{current}")
    lines += [f"standing: {state}", *_bullets(reasons), f"statement: {header['statement']}"]
    for name in ("basis", "goal", "outcome"):
        if name in header:
            lines.append(f"{name}: {header[name]}")
    if "method_id" in header:
        lines.append(f"method_id: {header['method_id']} (code catalog not written; link unchecked)")
    for name in ("uses", "gaps", "sources"):
        if header.get(name):
            lines += [f"{name}:", *_bullets(header[name])]
    if note_file.body.strip():
        lines += ["", note_file.body.strip("\n")]
    return _Reply(ExitCode.OK, payload, lines)


def _cmd_why(args: argparse.Namespace) -> _Reply:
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
    return _Reply(ExitCode.OK, payload, lines)


def _cmd_impact(args: argparse.Namespace) -> _Reply:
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
    return _Reply(ExitCode.OK, payload, lines)


# --- index and search (M2) ------------------------------------------------------


def _store_dir(store: str) -> None:
    path = Path(store)
    if not path.exists():
        raise _CommandError(f"note store not found: {path}", kind="store_not_found")
    if not path.is_dir():
        raise _CommandError(f"note store is not a directory: {path}", kind="store_not_found")


def _cmd_index_build(args: argparse.Namespace) -> _Reply:
    _valid_store(args.store)  # defects are reported exactly as by every query
    try:
        built = build_index(args.store, args.index)
    except IndexBuildError as exc:
        code = ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR
        raise _CommandError(exc.message, kind=exc.kind, code=code) from None
    payload = {
        "command": "index build",
        "store": args.store,
        "index": built.path.as_posix(),
        "store_digest": built.store_digest,
        "files": built.files,
        "notes": built.notes,
        "postings": built.postings,
    }
    lines = [f"indexed {built.notes} note revision(s) from {built.files} file(s) into {built.path}"]
    return _Reply(ExitCode.OK, payload, lines)


def _cmd_search(args: argparse.Namespace) -> _Reply:
    _store_dir(args.store)
    if not args.query and args.method_id is None:
        raise _CommandError("give a query, --method-id, or both", kind="bad_query")
    warnings: list[str] = []
    with open_source(args.store, args.index) as (state, fresh):
        source: PostingSource
        if fresh is None:
            loaded, _ = _valid_store(args.store)
            source = Corpus.from_store(loaded)
            # Only the index warning: the answer must not depend on where it came from.
            warnings += [state.warning] if state.warning else []
        else:
            source = fresh
        try:
            page = search(
                source,
                args.query or "",
                store_digest=state.current_digest,
                kind=args.kind,
                namespace=args.namespace,
                method_id=args.method_id,
                limit=args.limit,
                cursor=args.cursor,
            )
        except SearchError as exc:
            raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    if args.method_id is not None:
        warnings.append(
            "catalog_pending: the static code catalog (phase P2) is not written; "
            "method_id is matched in the notes only, not checked against code"
        )
    rows = []
    for meta, score in page.matches:
        row: dict[str, Any] = {
            "id": meta.id,
            "rev": meta.rev,
            "kind": meta.kind,
            "path": meta.path,
            "score": score,
            "statement": meta.statement,
        }
        if meta.method_id is not None:
            row["method_id"] = meta.method_id
        rows.append(row)
    payload = {
        "command": "search",
        "store": args.store,
        "query": args.query or "",
        "terms": list(page.terms),
        "filters": {"kind": args.kind, "namespace": args.namespace, "method_id": args.method_id},
        "store_digest": state.current_digest,
        "index": state.as_dict(),
        "answered_from": "files" if fresh is None else "index",
        "total": page.total,
        "matches": rows,
    }
    shown = f"{len(rows)} of {page.total}" if page.next_cursor or args.cursor else f"{page.total}"
    lines = [f"{shown} match(es); a rank is not support, and only current revisions are searched"]
    for row in rows:
        statement = row["statement"].replace("\n", " ")
        if len(statement) > 100:
            statement = statement[:97] + "..."
        lines.append(f"  {row['id']}@{row['rev']} ({row['kind']})  score {row['score']}")
        lines.append(f"      {statement}")
    if page.next_cursor:
        lines.append(f"more: --cursor {page.next_cursor}")
    return _Reply(ExitCode.OK, payload, lines, warnings, page.next_cursor)


# --- context bundles (M3) -----------------------------------------------------------


def _cmd_bundle(args: argparse.Namespace) -> _Reply:
    _store_dir(args.store)
    name, rev = args.id, None
    if "@" in args.id:
        pin = parse_pin(args.id)
        if pin is None:
            raise _CommandError(f"expected an id@rev pin: {args.id!r}", kind="bad_target")
        name, rev = pin
    try:
        loaded, bundle = bundle_store(
            args.store,
            name,
            args.budget,
            rev=rev,
            question=args.question,
            candidates=args.candidates,
            body=args.body,
        )
    except BundleError as exc:
        code = ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR
        raise _CommandError(exc.message, kind=exc.kind, code=code) from None
    if bundle is None:
        _valid_store(args.store)  # reports the defects exactly as every query does
        raise AssertionError("unreachable: the store has defects")  # pragma: no cover
    payload = {"command": "bundle", "store": args.store, "bundle": bundle}
    target, budget = bundle["target"], bundle["budget"]
    lines = [
        f"bundle for {target['id']}@{target['rev']} ({target['standing']}): {bundle['scope']}",
        f"budget: {budget['used']} of {budget['limit']} estimated tokens used; the basis "
        f"needs {budget['basis_required']} (estimate {budget['estimator']}, not a model "
        "tokenizer)",
        "items:",
    ]
    lines += _bullets(
        f"[{item['role']}] {item['id']}@{item['rev']} ({item['kind']}, {item['standing']})"
        f"  ~{item['est_tokens']}"
        for item in bundle["items"]
    )
    if bundle["omitted"]:
        lines.append("omitted:")
        lines += _bullets(
            f"[{item['role']}] {item['id']}@{item['rev']}  ~{item['est_tokens']}"
            f"  ({item['reason']})"
            for item in bundle["omitted"]
        )
    if bundle["scope"] == "partial":
        lines.append("partial: the dependency closure did not fit the budget; see omitted")
    source = bundle["source"]
    lines.append(f"store: {source['store_digest']}  commit: {source['commit'] or '(none)'}")
    lines.append(f"digest: {bundle['digest']}  (use --json for the bundle itself)")
    return _Reply(ExitCode.OK, payload, lines, list(loaded.warnings))


def _run(args: argparse.Namespace) -> int:
    """Run a note command, print human or JSON output and return the exit code."""
    try:
        reply: _Reply = args.handler(args)
    except _CommandError as exc:
        if args.json:
            error = {"kind": exc.kind, "message": exc.message}
            body = {"command": args.name, "error": error}
            if exc.defects:
                body["defects"] = [d.as_dict() for d in exc.defects]
            if exc.diagnostics:
                body["diagnostics"] = [d.as_dict() for d in exc.diagnostics]
            emit_json(body, warnings=exc.warnings)
        else:
            for defect in exc.defects:
                print(defect, file=sys.stderr)
            for diagnostic in exc.diagnostics:
                print(diagnostic, file=sys.stderr)
            print(f"ykn {args.name}: error: {exc.message}", file=sys.stderr)
        return int(exc.code)
    if args.json:
        emit_json(
            reply.payload,
            warnings=reply.warnings,
            truncated=reply.next_cursor is not None,
            next_cursor=reply.next_cursor,
        )
    else:
        for warning in reply.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        print("\n".join(reply.lines))
    return int(reply.code)


def _limit(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {MAX_LIMIT}")
    return value


def _budget(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,10}", text) is None or int(text) > MAX_BUDGET:
        raise argparse.ArgumentTypeError(f"an integer from 0 to {MAX_BUDGET} (estimated tokens)")
    return int(text)


def _candidates(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or int(text) > MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 0 to {MAX_LIMIT}")
    return int(text)


def _max_age(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,4}", text) is None or int(text) > 3650:
        raise argparse.ArgumentTypeError("an integer from 0 to 3650 (days)")
    return int(text)


def _timeout(text: str) -> float:
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,3})?", text) is None or not 1 <= float(text) <= 120:
        raise argparse.ArgumentTypeError("a number of seconds from 1 to 120")
    return float(text)


def _namespace(text: str) -> str:
    if re.fullmatch(r"[a-z][a-z0-9_]*", text) is None:
        raise argparse.ArgumentTypeError("the first part of an id, such as 'example'")
    return text


def _method_id(text: str) -> str:
    if len(text) > 128 or not is_valid(IdKind.METHOD_ID, text):
        raise argparse.ArgumentTypeError("a method id such as 'example.uq.linear_covariance'")
    return text


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser with every subcommand registered."""
    parser = argparse.ArgumentParser(
        prog="ykn",
        description="YKN: axiomatic research memory and evidence provenance.",
    )
    parser.add_argument("--version", action="version", version=f"ykn {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    def common(sub: argparse.ArgumentParser, name: str, handler: Any) -> None:
        sub.add_argument(
            "--store",
            default=DEFAULT_STORE,
            metavar="DIR",
            help=f"note store directory (default: {DEFAULT_STORE})",
        )
        sub.add_argument("--json", action="store_true", help="print one JSON response")
        sub.set_defaults(handler=handler, name=name)

    def index_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--index",
            default=None,
            metavar="FILE",
            help="index file (default: <store>/.ykn/index.sqlite)",
        )

    def add(name: str, handler: Any, help_text: str, target: str | None) -> None:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        if target is not None:
            sub.add_argument("id", metavar=target)
        common(sub, name, handler)

    text = (
        "validate every note file of the store; with --offline, run the project's offline "
        "checks configured in [tool.ykn] (references, sidecars, notes)"
    )
    sub = commands.add_parser("check", help=text, description=text)
    sub.add_argument(
        "--offline",
        action="store_true",
        help="run the configured offline checks (citations and, if configured, notes)",
    )
    sub.add_argument("--policy", choices=POLICIES, default=None, help="override [tool.ykn] policy")
    sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")
    sub.add_argument(
        "--store",
        default=None,
        metavar="DIR",
        help=f"note store directory (default without --offline: {DEFAULT_STORE})",
    )
    sub.add_argument("--json", action="store_true", help="print one JSON response")
    sub.set_defaults(handler=_cmd_check, name="check")
    add("show", _cmd_show, "show a note, its standing and the reasons", "ID[@REV]")
    add("why", _cmd_why, "standing with reasons and the footprint of a note", "ID[@REV]")
    add("impact", _cmd_impact, "current notes resting on a note, and attempts at it", "ID")

    text = "full-text search over current notes (approximate: a rank is not support)"
    sub = commands.add_parser("search", help=text, description=text)
    sub.add_argument("query", nargs="?", default="", metavar="TEXT")
    sub.add_argument("--kind", choices=sorted(NOTE_KINDS), help="only notes of this kind")
    sub.add_argument("--namespace", type=_namespace, help="only ids in this namespace (first part)")
    sub.add_argument(
        "--method-id", type=_method_id, help="only the method note linked to this method id"
    )
    sub.add_argument(
        "--limit",
        type=_limit,
        default=DEFAULT_LIMIT,
        help=f"matches per page, 1 to {MAX_LIMIT} (default: {DEFAULT_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    index_option(sub)
    common(sub, "search", _cmd_search)

    text = "context bundle for a language model: the basis of a note within a budget"
    sub = commands.add_parser("bundle", help=text, description=text)
    sub.add_argument("id", metavar="ID[@REV]")
    sub.add_argument(
        "--budget",
        type=_budget,
        required=True,
        metavar="N",
        help="budget in estimated tokens, ceil(utf8_bytes/4) per item (not a model tokenizer)",
    )
    sub.add_argument(
        "--question",
        default=None,
        metavar="TEXT",
        help="the question; also searched for candidates",
    )
    sub.add_argument(
        "--candidates",
        type=_candidates,
        default=DEFAULT_CANDIDATES,
        metavar="K",
        help=f"search candidates for --question, 0 to {MAX_LIMIT} (default: {DEFAULT_CANDIDATES})",
    )
    sub.add_argument("--body", action="store_true", help="include the Markdown body of each note")
    common(sub, "bundle", _cmd_bundle)

    text = "the reference store"
    refs = commands.add_parser("refs", help=text, description=text)
    actions = refs.add_subparsers(dest="action", metavar="<action>")
    text = "verify DOIs against Crossref and DataCite (needs --online; writes only the cache)"
    sub = actions.add_parser("verify", help=text, description=text)
    sub.add_argument("--online", action="store_true", help="allow the network (required)")
    sub.add_argument("--cache", required=True, metavar="DIR", help="dated response cache")
    sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")
    sub.add_argument(
        "--max-age",
        type=_max_age,
        default=DEFAULT_MAX_AGE_DAYS,
        metavar="DAYS",
        help=f"reuse cached answers up to this age, 0 to 3650 (default: {DEFAULT_MAX_AGE_DAYS})",
    )
    sub.add_argument(
        "--timeout", type=_timeout, default=15.0, metavar="S", help="seconds, 1 to 120 (default 15)"
    )
    sub.add_argument("--json", action="store_true", help="print one JSON response")
    sub.set_defaults(handler=_cmd_refs_verify, name="refs verify")

    text = "the rebuildable note index"
    index = commands.add_parser("index", help=text, description=text)
    actions = index.add_subparsers(dest="action", metavar="<action>")
    text = "build the index from the note files (it can be deleted and built again)"
    sub = actions.add_parser("build", help=text, description=text)
    index_option(sub)
    common(sub, "index build", _cmd_index_build)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: Transport | None = None,
    today: date | None = None,
) -> int:
    """Run the CLI and return its exit code; never raises ``SystemExit``.

    ``transport`` and ``today`` replace the network transport and the clock
    of ``refs verify`` (tests inject a fake; no test reaches the network).
    """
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
    if not hasattr(args, "handler"):
        print(f"ykn {args.command}: error: no action given", file=sys.stderr)
        return int(ExitCode.USAGE_ERROR)
    args.transport = transport
    args.today = today
    return _run(args)
