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

Code catalog and method discovery (ROADMAP P2, provenance/03_registry.md,
agents/01_discovery.md). The catalog is read statically, never by importing
project code, and is not tracked in Git (ADR-0003); its default path is
``[tool.ykn] catalog``, else ``.science/catalog.json``:

* ``catalog build [--root DIR]... [--output FILE]``: scan the roots and write
  the catalog; ``2`` on conflicting declarations (``SE3005``, ``SE2002``;
  nothing is written), ``3`` if an input could not be read.
* ``catalog check [--catalog FILE | --digest SHA256]``: build in memory and
  compare digests; ``1`` when the catalog is stale or was edited (``SE3006``),
  ``2`` when there is no catalog.
* ``method find --operation OP [--require NAME=VALUE]... [--known
  COND=CHECK[:REASON]]... [--include-conditional] [--include-incompatible]
  [--limit N] [--cursor C]``: candidates in the shape of
  ``schemas/find_response.schema.json``; only ``compatible`` ones unless asked,
  and ``unknown`` never yields ``compatible`` (gate G2). A stale catalog is a
  ``catalog_stale`` warning; a catalog that fails its own digest is ``2``.
  The catalog is also rebuilt from the sources and its digest compared (a
  hand-edited catalog with a recomputed digest is a ``catalog_stale`` warning
  too); ``--no-rebuild-check`` skips that rebuild.
* ``method show ID [--detail SECTIONS]`` and ``method compare A B``, with the
  same ``--no-rebuild-check``.

Evidence (ROADMAP P3, provenance/04_evidence.md, architecture/02_sdk_design.md):

* ``evidence audit [--policy development|release] [--output FILE]``: derive
  the support of every claim (method contracts and ``[tool.ykn] claims``)
  from the evidence log (``[tool.ykn] evidence``, else ``.science/evidence``)
  and apply the policy table; ``--output`` also writes the report as JSON
  (atomically). ``2`` on a schema error (``SE1xxx``), ``1`` on any other
  error under the policy, ``3`` if an input could not be read, ``0``
  otherwise. Nothing is imported or run; a test file is never evidence.
  ``--expect-head DIGEST`` names a head of the log kept outside it (ADR-0028).
* ``evidence checkpoint``: list the events no checkpoint lists yet and print
  the head of the log. ``1``, and nothing is written, when the log does not
  agree with its checkpoints or an event file cannot be used.
* ``evidence revoke EV-ID --reason TEXT``: withdraw one record. Nothing is
  deleted; the audit names a withdrawn failure and the reason in its notes.

Tracing (ROADMAP P4, provenance/05_tracing.md). Runs are recorded by an
opt-in ``ykn.tracing.ScientificSession`` and stored as
``<runs>/<run_id>.json`` (``[tool.ykn] runs``, else ``.science/runs``; not
tracked in Git). Both commands only read a run file:

* ``trace show RUN``: status, counts, outputs and the executed methods of a
  run (``RUN`` is a ``RUN-…`` id looked up in the runs directory, or a path);
* ``trace lineage RUN OUTPUT [--scope output_lineage|executed]``: the
  lineage report (``schemas/lineage_report.schema.json``) of one output, or
  with ``--scope executed`` (no ``OUTPUT``) the call-level baseline. ``0``
  when the trace is complete, ``3`` when it is incomplete (the report is
  still printed, with ``SE5001``), ``2`` for an unknown run or output or an
  invalid run file.

``show`` and ``search --method-id`` resolve a note's ``method_id`` against the
catalog when one is found (``code_link``); without a catalog the link stays
``pending``.

Theories (ADR-0045 to 0047). A theory is a ``*.theory.toml`` file; nothing in it is run as code:

* ``theory check [PATH]... [--store DIR] [--config FILE]``: whether units fit, the assumptions
  can all hold and every result follows from them; ``0`` when all of them stand, ``1`` when one
  does not, ``2`` for a file that is no theory. Without a path it checks those of ``[tool.ykn]
  theories``, as ``check --offline`` and ``doctor`` do, else those below the current directory;
* ``theory needs``, ``missing``, ``laws`` and ``constant`` answer a question and return ``0``
  whatever the answer is; ``3`` when the question is too large;
* ``theory new``, ``lean`` and ``page`` write a file.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import sys
import time
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime
from enum import IntEnum
from itertools import islice
from pathlib import Path, PurePath, PurePosixPath
from typing import Any, Final, TextIO

from ykn import __version__
from ykn._core.canonical import loads_strict
from ykn._core.config import (
    CONFIG_FILE,
    POLICIES,
    ConfigError,
    ProjectConfig,
    assumption_key,
    load_config,
    project_path,
    with_settings,
)
from ykn._core.diagnostics import Diagnostic
from ykn._core.enums import Check
from ykn._core.errors import SchemaError, StaleCatalog
from ykn._core.files import write_whole
from ykn._core.identifiers import IdKind, is_valid
from ykn._core.text import alike, visible, visible_json
from ykn.adapters.http import UrllibTransport
from ykn.adapters.mutation import analyse as analyse_mutants
from ykn.adapters.pytest_run import FAILED, NONE_FOUND, PASSED, has_pytest, run_marked
from ykn.adapters.solver import z3_solver
from ykn.catalog.build import (
    DEFAULT_CATALOG,
    Catalog,
    collect_inputs,
    freshness,
    guess_roots,
    import_root,
    load_catalog,
    module_of,
    posix_path,
    write_catalog,
)
from ykn.catalog.cache import FileScanCache
from ykn.catalog.cache import default_directory as default_scan_cache
from ykn.catalog.dependence import dependence
from ykn.catalog.query import (
    DEFAULT_LIMIT as FIND_DEFAULT_LIMIT,
)
from ykn.catalog.query import (
    MAX_LIMIT as FIND_MAX_LIMIT,
)
from ykn.catalog.query import (
    SECTIONS,
    QueryError,
    compare_methods,
    find_methods,
    show_method,
)
from ykn.catalog.questions import DEFAULT_QUESTION_LIMIT, generate_questions, parse_known
from ykn.catalog.reasoning import Rules, alternatives, assumptions, compose, parse_rules
from ykn.catalog.search import DEFAULT_RESULTS as SEARCH_DEFAULT_RESULTS
from ykn.catalog.search import MAX_RESULTS as SEARCH_MAX_RESULTS
from ykn.catalog.search import search as search_code_and_catalog
from ykn.catalog.signatures import Function
from ykn.catalog.survey import read_project, render_text, survey
from ykn.catalog.workflows import (
    DEFAULT_CANDIDATES_PER_STEP,
    WorkflowTemplate,
    load_templates,
    plan_workflow,
)
from ykn.citations.check import CitationReport, check_citations, report_dict
from ykn.citations.shim import classify_copy
from ykn.citations.store import json_depth, load_references
from ykn.citations.verify import DEFAULT_MAX_AGE_DAYS, Transport, verify_references
from ykn.evidence.assumptions import INDEPENDENT_KINDS, without
from ykn.evidence.audit import AuditIncomplete, run_audit
from ykn.evidence.checkpoints import add_checkpoint, check_log
from ykn.evidence.coverage import (
    ASSURANCE_DIMENSIONS,
    MENDS,
    STATUSES,
    assertion,
    coverage,
    explain,
    gaps,
    graph,
    matrix_rows,
    plan,
    read_at,
    statistical_level,
)
from ykn.evidence.first_claim import (
    WITHIN,
    Opening,
    Value,
    answered,
    converse,
    draft,
    read_values,
    split_input,
)
from ykn.evidence.marks import MARKER
from ykn.evidence.monitoring import read_time
from ykn.evidence.mutation import OPERATORS as MUTATION_OPERATORS
from ykn.evidence.mutation import mutants as make_mutants
from ykn.evidence.regions import region_text
from ykn.evidence.runs import unrecorded_failures
from ykn.evidence.scope import scenario_text, value_key
from ykn.evidence.skeletons import compile_tests
from ykn.evidence.store import (
    DEFAULT_EVIDENCE_DIR,
    EvidenceLog,
    derive_states,
)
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
from ykn.reporting.case import (
    UnknownSubject,
    build_case,
    case_markdown,
    gsn_remarks,
    to_gsn,
    unknown_name,
)
from ykn.reporting.graph import (
    Graph,
    claims_by_function,
    drawn,
    module_of_function,
    outline,
    rows,
    summary,
    why_start,
)
from ykn.reporting.graph_page import graph_page, graph_svg
from ykn.reporting.package import FORMATS, parse_formats, write_package
from ykn.reporting.page import case_page
from ykn.reporting.progress import progress
from ykn.reporting.snapshot import ExportError, build_snapshot
from ykn.reporting.theory import (
    Study,
    check_theory,
    constant_quantities,
    find_laws,
    find_missing,
    lean_file,
    what_it_needs,
)
from ykn.reporting.theory_links import against_notes, has_notes, without_condition
from ykn.reporting.theory_page import theory_page
from ykn.theory.document import STARTER, SUFFIX, load
from ykn.theory.polynomials import TooLarge
from ykn.tracing.compare import compare_runs
from ykn.tracing.lineage import LINEAGE_SCOPES, LineageError, lineage_report
from ykn.tracing.runs import DEFAULT_RUNS, load_run, resolve_run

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
    out.write(visible_json(text) + "\n")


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
    catalog_digest: str | None = None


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
    notes_store = args.store or _project_notes(config)
    citations = bool(config.references or config.sidecars)
    if not citations and notes_store is None and not config.theories:
        raise _CommandError(
            "nothing to check offline: configure references, sidecars, notes or theories in "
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
        "theories": None,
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
    if config.theories:
        theories = _theories_check(config, _project_theories(config), notes_store)
        codes.append(theories.code)
        payload["theories"] = theories.payload
        lines += theories.lines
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
    warnings: list[str] = []
    link_line = ""
    if "method_id" in header:
        link, link_line, warnings = _code_link(header["method_id"], args.catalog)
        payload["code_link"] = link
    lines = [f"{name}@{key[1]} ({header['kind']})  file: {note_file.path}"]
    if key[1] != current:
        lines.append(f"older revision; current is @{current}")
    lines += [f"standing: {state}", *_bullets(reasons), f"statement: {header['statement']}"]
    for name in ("basis", "goal", "outcome"):
        if name in header:
            lines.append(f"{name}: {header[name]}")
    if "method_id" in header:
        lines.append(f"method_id: {header['method_id']} {link_line}")
    for name in ("uses", "gaps", "sources"):
        if header.get(name):
            lines += [f"{name}:", *_bullets(header[name])]
    if note_file.body.strip():
        lines += ["", note_file.body.strip("\n")]
    return _Reply(ExitCode.OK, payload, lines, warnings)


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
        catalog, problem = _note_catalog(args.catalog)
        if catalog is None:
            warnings.append(
                f"catalog_pending: {problem}; method_id is matched in the notes only, "
                "not checked against code"
            )
        elif catalog.method(args.method_id) is None:
            warnings.append(
                f"catalog_missing_method: {args.method_id} is not declared in the code catalog "
                f"{catalog.path} ({catalog.digest})"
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


# --- catalog and method discovery (P2) ------------------------------------------------------

_MAX_WARNING: Final = 300
_CHECKS: Final = frozenset(c.value for c in Check)


def _clip(text: str) -> str:
    return text if len(text) <= _MAX_WARNING else text[: _MAX_WARNING - 3] + "..."


def _catalog_path(config: ProjectConfig, given: str | None) -> Path:
    """``--catalog`` as typed (relative to the working directory), else the configured
    path, else :data:`DEFAULT_CATALOG`, both relative to the project."""
    if given is not None:
        return Path(given)
    try:
        return project_path(config.root, config.catalog or DEFAULT_CATALOG)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None


def _note_catalog(given: str | None) -> tuple[Catalog | None, str]:
    """The catalog a note command links to, or ``None`` and why (never an error)."""
    try:
        config = load_config()
    except (ConfigError, OSError) as exc:
        if given is None:
            return None, f"no code catalog: the configuration could not be read ({exc})"
        config = ProjectConfig(root=Path.cwd())
    try:
        path = _catalog_path(config, given)
    except _CommandError as exc:
        return None, f"no code catalog: {exc.message}"
    if not path.is_file():
        return None, f"no code catalog at {path.as_posix()} (run 'ykn catalog build')"
    try:
        return load_catalog(path), ""
    except (SchemaError, StaleCatalog, OSError) as exc:
        return None, f"the code catalog {path.as_posix()} cannot be used: {exc}"


def _code_link(method_id: str, given: str | None) -> tuple[dict[str, Any], str, list[str]]:
    catalog, problem = _note_catalog(given)
    if catalog is None:
        warnings = [] if problem.startswith("no code catalog") else [_clip(problem)]
        return (
            {"method_id": method_id, "catalog": "pending"},
            "(no code catalog; link unchecked)",
            warnings,
        )
    entry = catalog.method(method_id)
    link: dict[str, Any] = {
        "method_id": method_id,
        "catalog": "found" if entry is not None else "not_declared",
        "catalog_path": catalog.path,
        "catalog_digest": catalog.digest,
    }
    if entry is None:
        return (
            link,
            f"(not declared in the code catalog {catalog.path})",
            [_clip(f"catalog_missing_method: {method_id} is not declared in {catalog.path}")],
        )
    link.update(
        {
            "symbol": entry.get("symbol"),
            "location": entry.get("location"),
            "operation": entry.get("operation"),
            "complete": entry.get("complete"),
        }
    )
    return link, f"-> {entry.get('symbol')} at {entry.get('location')}", []


def _collect(config: ProjectConfig, roots: Sequence[str] | None) -> Any:
    try:
        inputs = collect_inputs(config, roots=roots)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    if inputs.io_failed:
        raise _CommandError(
            "some inputs could not be read; nothing was built",
            kind="inputs_unreadable",
            code=ExitCode.INCOMPLETE,
            diagnostics=inputs.diagnostics,
            warnings=config.warnings,
        )
    return inputs


def _scan_cache() -> FileScanCache | None:
    """The user's scan cache (``$YKN_SCAN_CACHE``; ``off`` disables it), never the project's."""
    directory = default_scan_cache()
    if directory is None:
        return None
    cache = FileScanCache(directory)
    cache.prune()  # at most once a day; keeps the directory from growing without bound
    return cache


def _build(config: ProjectConfig, inputs: Any, cache: FileScanCache | None = None) -> Any:
    result = inputs.build(cache=cache)
    if result.conflicts:
        raise _CommandError(
            f"{len(result.conflicts)} conflicting declaration(s); nothing was written",
            kind="conflicting_declarations",
            diagnostics=result.conflicts,
            warnings=config.warnings,
        )
    return result


def _cmd_catalog_build(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    cache = _scan_cache()
    result = _build(config, _collect(config, args.root), cache)
    catalog = result.catalog
    assert catalog is not None
    target = Path(args.output) if args.output is not None else _catalog_path(config, None)
    try:
        write_catalog(catalog, target)
    except OSError as exc:
        raise _CommandError(
            f"the catalog could not be written: {exc}",
            kind="catalog_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    summary = catalog["summary"]
    payload = {
        "command": "catalog build",
        "catalog": target.as_posix(),
        "summary": summary,
        "inputs": len(catalog["inputs"]),
        "diagnostics": catalog["diagnostics"],
    }
    lines = [str(d) for d in result.diagnostics]
    statuses = ", ".join(f"{n} {k}" for k, n in summary["symbols"].items()) or "no symbols"
    lines.append(
        f"catalog {target.as_posix()}: {summary['methods']} method(s); symbols: {statuses}; "
        f"{len(result.diagnostics)} diagnostic(s)"
    )
    lines.append(f"digest: {catalog['digest']}  (not tracked in Git, ADR-0003)")
    if cache is not None:
        payload["scan_cache"] = {
            "reused": cache.hits,
            "scanned": cache.misses,
            "directory": cache.directory.as_posix(),
        }
        lines.append(
            f"scan cache: {cache.hits} file(s) reused, {cache.misses} scanned "
            "(YKN_SCAN_CACHE=off disables it)"
        )
    return _Reply(ExitCode.OK, payload, lines, list(config.warnings), None, catalog["digest"])


def _cmd_catalog_check(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    path: Path | None = None
    catalog: Catalog | None = None
    diagnostics: list[Diagnostic] = []
    if args.digest is not None:
        if not is_valid(IdKind.DIGEST, args.digest):
            raise _CommandError(f"not a digest: {args.digest!r}", kind="bad_usage")
        recorded = args.digest
    else:
        path = _catalog_path(config, args.catalog)
        if not path.is_file():
            raise _CommandError(
                f"no catalog at {path.as_posix()}; run 'ykn catalog build'",
                kind="catalog_not_found",
            )
        try:
            catalog = load_catalog(path)
        except StaleCatalog as exc:
            diagnostics.append(Diagnostic(exc.code, "error", path.as_posix(), None, exc.message))
            recorded = None
        except SchemaError as exc:
            raise _CommandError(exc.message, kind="catalog_unreadable") from None
        except OSError as exc:
            raise _CommandError(
                f"the catalog could not be read: {exc}",
                kind="catalog_unreadable",
                code=ExitCode.INCOMPLETE,
            ) from None
        else:
            recorded = catalog.digest
    roots = args.root
    if roots is None and catalog is not None:
        roots = list(catalog.document["settings"]["roots"])
    inputs = _collect(config, roots)
    result = _build(config, inputs)
    assert result.catalog is not None
    current = result.catalog["digest"]
    changes: list[str] = []
    if recorded is not None and recorded != current:
        where = path.as_posix() if path is not None else "--digest"
        if catalog is not None:
            changes = freshness(catalog, inputs)
        message = f"catalog digest {recorded} does not match the working tree ({current})"
        diagnostics.append(Diagnostic("SE3006", "error", where, None, message))
    code = ExitCode.POLICY_VIOLATION if diagnostics else ExitCode.OK
    payload = {
        "command": "catalog check",
        "catalog": None if path is None else path.as_posix(),
        "recorded": recorded,
        "current": current,
        "fresh": not diagnostics,
        "changes": changes,
        "diagnostics": [d.as_dict() for d in diagnostics],
    }
    lines = [str(d) for d in diagnostics] + [f"  {c}" for c in changes]
    lines.append(
        "catalog is fresh" if not diagnostics else "catalog is stale; run 'ykn catalog build'"
    )
    return _Reply(code, payload, lines, list(config.warnings))


def _audit(args: argparse.Namespace) -> tuple[Any, Any]:
    config = _config(args)
    try:
        report = run_audit(
            config,
            policy=args.policy,
            as_of=getattr(args, "as_of", None),
            expected_heads=getattr(args, "expect_head", None) or (),
        )
        return report, config
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except AuditIncomplete as exc:
        raise _CommandError(
            exc.message,
            kind="inputs_unreadable",
            code=ExitCode.INCOMPLETE,
            diagnostics=exc.diagnostics,
            warnings=config.warnings,
        ) from None


def _audit_claims(
    args: argparse.Namespace,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    return _asked_claims(args, *_audit(args))


def _asked_claims(
    args: argparse.Namespace, report: Any, config: Any
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    claims = [c for c in report.claims if args.claim is None or c["claim_id"] == args.claim]
    if args.claim is not None and not claims:
        raise _CommandError(unknown_name(args.claim, report.claims), kind="unknown_claim")
    errors = [str(d) for d in report.diagnostics if d.severity == "error"]
    return claims, errors, list(config.warnings)


def _verification(args: argparse.Namespace) -> tuple[dict[str, Any], list[str], list[str]]:
    claims, errors, warnings = _audit_claims(args)
    return coverage(claims), errors, warnings


def _moment(text: str) -> datetime:
    try:
        return read_time(text, "the date")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _head(text: str) -> str:
    if not is_valid(IdKind.DIGEST, text):
        raise argparse.ArgumentTypeError(f"expected sha256:<64 hex>, got {text!r}")
    return text


def _at(text: str) -> tuple[str, str]:
    name, sep, value = text.partition("=")
    if not sep or not name:
        raise argparse.ArgumentTypeError(f"expected NAME=VALUE, got {text!r}")
    return name, value


def _matches(scenario: Mapping[str, Any], at: Mapping[str, Any]) -> bool:
    """Does the scenario fix every dimension of ``at`` (typed by ``read_at``) to its value?"""
    for name, value in at.items():
        constraint = scenario.get(name)
        if not isinstance(constraint, Mapping) or not constraint:
            return False
        ((kind, listed),) = constraint.items()
        if kind not in ("set", "points") or len(listed) != 1:
            return False
        if value_key(value, kind) != value_key(listed[0], kind):
            return False
    return True


def _at_pairs(args: argparse.Namespace) -> dict[str, str]:
    """The ``--at NAME=VALUE`` pairs; a name given twice is refused, not silently overridden."""
    names = [name for name, _ in (args.at or [])]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise _CommandError(f"--at gives {repeated[0]} more than once", kind="bad_usage")
    return dict(args.at or [])


def _need(item: Mapping[str, Any]) -> str:
    if item["requirement_met"]:
        return "requirement met"
    if item["missing"]:
        return "requirement not met; needs " + " or ".join("+".join(a) for a in item["missing"])
    return "requirement not readable"


def _cmd_verification_explain(args: argparse.Namespace) -> _Reply:
    claims, errors, warnings = _audit_claims(args)
    claim = claims[0]
    found = coverage([claim])["claims"][0]
    if "error" in found:
        raise _CommandError(found["error"], kind="target_too_large")
    at = read_at(found.get("target") or {}, _at_pairs(args))
    rows = [r for r in found["scenarios"] if _matches(r["scenario"], at)]
    if not at:
        rows = [r for r in rows if r["status"] != "covered"] or rows
    if not rows:
        raise _CommandError("no scenario of the claim matches --at", kind="unknown_scenario")
    rows.sort(key=lambda r: STATUSES.index(r["status"]))
    explained = [explain(claim, r["scenario"]) for r in rows[:_DIFF_LINES]]
    lines: list[str] = []
    for item, row in zip(explained, rows, strict=False):
        lines.append(f"{scenario_text(item['scenario'])}: {row['status'].upper()}, {_need(item)}")
        for record in item["records"]:
            lies = record["refutes"]  # a fail is judged by where it lies (ADR-0022)
            if not record["counted"]:
                why = f"not counted ({record['not_counted_because']})"
            elif lies is not None:
                why = {
                    "true": "fails in it",
                    "false": "fails elsewhere",
                    "unknown": "may fail in it",
                }[lies]
            elif record["part"]:
                why = "contains a part"
            else:
                why = {
                    "true": "contains",
                    "false": "does not contain",
                    "unknown": "may contain",
                }[record["contains"]]
            dims = ", ".join(f"{n} {v}" for n, v in record["dimensions"].items() if v != "true")
            lines.append(
                f"  {record['evidence_id']} {record['kind']} {record['outcome']}: {why}"
                + (f" ({dims})" if dims and record["counted"] and lies is None else "")
            )
        if not item["records"]:
            lines.append("  no record for this claim")
    if len(rows) > _DIFF_LINES:
        lines.append(f"... {len(rows) - _DIFF_LINES} more scenario(s) (--at picks one)")
    payload = {
        "command": "verification explain",
        "audit_errors": errors,
        "claim_id": claim["claim_id"],
        "scenarios": explained,
    }
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _bound_text(bound: Mapping[str, Any]) -> str:
    parts = [f"{s['times']} x ({s['of']})" for s in bound["from"]]
    return f"{bound['bound']} = " + " + ".join(parts) if parts else str(bound["bound"])


def _cmd_verification_compositions(args: argparse.Namespace) -> _Reply:
    report, config = _audit(args)
    wanted = args.composition
    rows = [r for r in report.compositions if wanted in (None, r["composition_id"])]
    if wanted is not None and not rows:
        raise _CommandError(f"no composition {wanted!r}", kind="unknown_composition")
    lines: list[str] = []
    for row in rows:
        lines += [f"{row['composition_id']}: {row['verdict'].upper()}", f"  {row['proposition']}"]
        for part in row["components"]:
            lines.append(f"  {part['claim_id']} is {part['support']}: {part['proposition']}")
            lines.append(f"    guarantees {'; '.join(part['guarantee'])}")
            for need in part["needs"]:
                known = " and ".join(b["bound"] for b in need["bounds"]) or "NOT SHOWN"
                lines.append(f"    needs {need['constraint']}: {known}")
            if part["silent_on"]:
                lines.append(f"    says nothing about {', '.join(part['silent_on'])}")
        for goal in row["guarantee"]:
            known = "; ".join(_bound_text(b) for b in goal["bounds"]) or "NOT SHOWN"
            lines.append(f"  promises {goal['constraint']}: {known}")
        lines += [f"  because {reason}" for reason in row["reasons"]]
        if row["conditions"]:
            lines.append(f"  if the conditions {', '.join(row['conditions'])} hold")
        if row["conditions_not_declared"]:
            unknown = ", ".join(row["conditions_not_declared"])
            lines.append(f"  the methods of {unknown} declare no conditions")
        if row["joint_confidence"] is not None:
            joint = row["joint_confidence"]
            lines.append(
                f"  the {joint['records']} interval(s) or bound(s) behind it with a stated "
                f"confidence all hold with probability at least {joint['at_least']}"
            )
    lines.append(
        "a guarantee is what its author reads in the claim: compare it with the text above it"
        if rows
        else "no composition is configured ([tool.ykn] compositions)"
    )
    holds = all(r["verdict"] == "holds" for r in rows)
    payload = {
        "command": "verification compositions",
        "audit_errors": [str(d) for d in report.diagnostics if d.severity == "error"],
        "compositions": rows,
    }
    code = ExitCode.OK if holds else ExitCode.POLICY_VIOLATION
    return _Reply(code, payload, lines, list(config.warnings))


def _cmd_verification_compile(args: argparse.Namespace) -> _Reply:
    report, config = _audit(args)
    claims, errors, warnings = _asked_claims(args, report, config)
    source, count = compile_tests(coverage(claims), claims, report.entries)
    lines = source.splitlines() or ["no evidence gap is open"]
    written = None
    if args.output is not None and count:
        path = Path(args.output)
        if path.exists():
            raise _CommandError(
                f"{args.output} exists; it is not overwritten", kind="output_exists"
            )
        try:
            write_whole(path, source.encode("utf-8"))
        except OSError as exc:
            raise _CommandError(
                f"the skeletons could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
        written = args.output
        lines = [
            f"{count} test skeleton(s) written to {written}",
            "each is skipped, and is no evidence, until every ... in it is replaced",
        ]
    elif args.output is not None:
        lines.append(f"no gap asks for a new test: {args.output} was not written")
    else:
        lines = _readable(
            lines,
            args.claim,
            f"{count} test skeleton(s)",
            "name a claim with --claim ID ('ykn verification plan' lists them), or write the "
            "module with --output FILE",
        )
    payload = {
        "command": "verification compile",
        "audit_errors": errors,
        "output": written,
        "skeletons": count,
        "source": source,
    }
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_case(args: argparse.Namespace) -> _Reply:
    report, config = _audit(args)
    try:
        case = build_case(report.to_dict(), args.about or ())
    except UnknownSubject as exc:
        raise _CommandError(str(exc), kind="unknown_subject") from None
    text = case_markdown(case)
    lines = text.splitlines()
    warnings = list(config.warnings)
    if args.output is not None:
        path = Path(args.output)
        if path.suffix == ".json":
            text = json.dumps(case, indent=2, ensure_ascii=False) + "\n"
        elif path.suffix in (".yaml", ".yml"):  # JSON is YAML 1.2, so no YAML writer is needed
            drawn = to_gsn(case)
            warnings += gsn_remarks(case, drawn)
            text = json.dumps(drawn, indent=2, ensure_ascii=False) + "\n"
        elif path.suffix == ".html":
            text = case_page(report.to_dict(), args.about or (), report.entries)
        elif path.suffix != ".md":
            raise _CommandError("--output ends in .html, .md, .json or .gsn.yaml", kind="bad_usage")
        try:
            write_whole(path, text.encode("utf-8"))
        except OSError as exc:
            raise _CommandError(
                f"the case could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
        what = "a page" if path.suffix == ".html" else f"{len(case['elements'])} element(s)"
        lines = [f"{what} written to {args.output}", f"{len(case['open'])} open point(s)"]
    else:
        lines = _readable(
            lines,
            args.about,
            f"{len(case['elements'])} element(s), {len(case['open'])} open point(s)",
            "name a claim or composition with --about ID, or write the case with --output FILE",
        )
    payload = {"command": "verification case", "output": args.output, "case": case}
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_assertable(args: argparse.Namespace) -> _Reply:
    report, config = _audit(args)
    wanted = list(dict.fromkeys(args.claim))
    claims = {c["claim_id"]: c for c in report.claims}
    unknown = [c for c in wanted if c not in claims]
    if unknown:
        raise _CommandError(unknown_name(unknown[0], report.claims), kind="unknown_claim")
    errors = [str(d) for d in report.diagnostics if d.severity == "error"]
    raw = _at_pairs(args)
    found = coverage([claims[c] for c in wanted])
    answers = []
    for row in found["claims"]:
        if "error" in row:
            raise _CommandError(row["error"], kind="target_too_large")
        answers.append(assertion(row, read_at(row.get("target") or {}, raw), args.require or ()))
    # A record the audit cannot read is not counted, and it may be the one that failed here:
    # with any audit error nothing is established.
    if errors:
        for answer in answers:
            if answer["may_assert"]:
                answer["verdict"] = "not_established"
                answer["may_assert"] = False
                answer["reasons"].append("the audit reports error(s)")
                answer["say"] = (
                    f"{answer['claim_id']} is not established while the audit reports errors."
                )
    allowed = not errors and all(a["may_assert"] for a in answers)
    lines = []
    for answer in answers:
        lines.append(f"[{answer['verdict'].replace('_', ' ')}] {answer['say']}")
    if errors:
        lines.append(f"the audit reports {len(errors)} error(s); an unreadable record")
        lines.append("may be a failure here. run 'ykn evidence audit'; the first error:")
        first = errors[0] if len(errors[0]) <= 78 else errors[0][:75] + "..."
        lines.append(f"  {first}")  # in full under audit_errors (--json)
    lines.append(
        "state no more than the line above says"
        if allowed
        else "do not state these claims as established; use the wording above"
    )
    payload = {
        "command": "verification assertable",
        "audit_errors": errors,
        "may_assert": allowed,
        "answers": answers,
    }
    code = ExitCode.OK if allowed else ExitCode.POLICY_VIOLATION
    return _Reply(code, payload, lines, list(config.warnings))


def _cmd_verification_plan(args: argparse.Namespace) -> _Reply:
    found, errors, warnings = _verification(args)
    steps = plan(found)
    limit = _DIFF_LINES * 2
    closing = sum(step["action"] != "raise_level" for step in steps)
    lines = [f"{closing} step(s) to close the evidence gaps"]
    if closing < len(steps):
        lines[0] += f"; {len(steps) - closing} claim(s) without a gap have a next level"
    if len(steps) > limit:  # too many to read one by one: what kinds of work there are
        tally = Counter((step["action"], *step.get("reasons", ())) for step in steps)
        for (action, *reasons), count in tally.items():
            hints = "; and ".join(MENDS[reason] for reason in reasons)
            why = f" ({', '.join(reasons)}): {hints}" if reasons else ""
            lines.append(f"  {count} x {action.replace('_', ' ')}{why}")
    for number, step in enumerate(steps[:limit], start=1):
        # the claim on the step line, what to do under it: ids are long, keep lines short
        lines.append(f"  {number}. {step['action'].replace('_', ' ').upper()}  {step['claim_id']}")
        if "evidence" in step:
            where = "; ".join(scenario_text(s) for s in step["scenarios"][:3])
            more = len(step["scenarios"]) - 3
            lines.append(f"     {', '.join(step.get('tests') or step['evidence'])}")
            lines.append(f"     at {where}" + (f" and {more} more" if more > 0 else ""))
            if step["action"] == "mend_record":
                lines.append(f"     it passed and does not count: {step['hints'][0]}")
                lines.extend(f"     and also: {hint}" for hint in step["hints"][1:])
            elif step["action"] == "run_skipped":
                said = f" ({'; '.join(step['why'][:3])})" if step["why"] else ""
                lines.append(f"     no verdict yet{said}: run it with --ykn-evidence, where")
                lines.append("     what it needs is installed")
        elif step["action"] == "state_target":
            lines.append("     say for which cases it holds: the scope of the claim")
            ran = [scenario_text(scope) for scope in step["ran"]]
            if ran:
                rest = f"; and {len(ran) - 3} more" if len(ran) > 3 else ""
                lines.append(f"     the tests so far ran at {'; '.join(ran[:3])}{rest}")
        elif step["action"] == "new_evidence":
            lines.append(f"     {' + '.join(step['kinds'])} ({step['scenarios']} scenario(s))")
            lines.append(f"     over {scenario_text(step['scope'])}")
            if left := [region_text(region) for region in step["open_regions"]]:
                lines.append(f"     of which this is open: {'; '.join(left[:3])}")
            if step["points_only"]:
                kinds = " or ".join(step["points_only"])
                lines.append(f"     no {kinds} covers a range; a bound or a proof can")
        elif step["action"] == "raise_level":
            lines.append(f"     level {step['level']} ({step['name']}) -> {step['next']}:")
            lines.append(f"     {step['hint']}")
        elif step["action"] == "separate_oracle":
            lines.append(f"     compare with an oracle that does not use {step['dependencies'][0]}")
            lines.extend(f"     nor {name}" for name in step["dependencies"][1:])
        else:
            lines.append(f"     {', '.join(step['kinds'])}")
    if len(steps) > limit:
        lines.append(f"  ... {len(steps) - limit} more (--json lists all)")
    lines.append("a step says what evidence would close a gap, not that it would pass")
    payload = {"command": "verification plan", "audit_errors": errors, "steps": steps}
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _undeclared_sharing(claim: Mapping[str, Any]) -> bool:
    """Whether a passing independent test of the claim says nothing about what it shares."""
    return any(
        e["kind"] in INDEPENDENT_KINDS
        and e["outcome"] == "pass"
        and e["shared_dependencies"] is None
        for e in claim["evidence"]
    )


def _asked_studies(config: ProjectConfig, asked: Sequence[str]) -> list[Study]:
    """The theories of the project, when somebody asks what an assumption takes away."""
    if not asked or not config.theories:
        return []
    with _asked_well():
        return [_study(str(path)) for path in _project_theories(config)]


def _cmd_verification_assumptions(args: argparse.Namespace) -> _Reply:
    asked = list(dict.fromkeys(args.without or ()))
    config = _config(args)
    claims: list[dict[str, Any]] = []
    errors, warnings = list[str](), list(config.warnings)
    if config.roots or not (asked and config.theories):  # a project of theories has no code
        claims, errors, warnings = _audit_claims(args)
    known = {
        assumption_key(name)
        for claim in claims
        for name in (
            *(claim["rests_on"]["conditions"] or ()),
            *claim["rests_on"]["shared_dependencies"],
        )
    }
    studies = _asked_studies(config, asked)
    known |= {
        assumption_key(own.condition)
        for study in studies
        for own in study.theory.assumptions.values()
        if own.condition
    }
    for name in asked:
        if assumption_key(name) not in known:
            raise _CommandError(f"no claim rests on {name!r}", kind="unknown_assumption")
    payload: dict[str, Any] = {"command": "verification assumptions", "audit_errors": errors}
    lines: list[str] = []
    if asked:
        answers = [without(claim, asked) for claim in claims]
        lost = [a for a in answers if a["met"] and not a["holds"]]
        lines.append(f"without {', '.join(asked)}: {len(lost)} claim(s) lose their support")
        for answer in lost:
            lines.append(f"  LOST: {answer['claim_id']} (needs {', '.join(answer['unmet'])})")
        weaker = [a for a in answers if a["holds"] and a["lost"]]
        lines.extend(f"  weaker: {a['claim_id']} (loses {', '.join(a['lost'])})" for a in weaker)
        payload.update(without=asked, answers=answers)
        results = without_condition(studies, asked)
        for row in results:
            state = "still follows" if row["holds"] else "LOST"
            lines.append(f"  {state}: {row['result']} of {row['theory']}: {row['says']}")
        payload["theories"] = results
    told: list[dict[str, Any]] = [] if asked else list(claims)
    if len(told) > _DIFF_LINES * 5:  # those that share something, and how many do not say
        told = [c for c in claims if c["rests_on"]["shared_dependencies"]]
        silent = sum(_undeclared_sharing(claim) for claim in claims)
        lines.append(f"{len(claims)} claim(s), {len(told)} with a stated shared dependency")
        lines.append(f"{silent} have an independent test that does not say what it shares (SE4017)")
    for claim in told:
        basis = claim["rests_on"]
        lines.append(f"{claim['claim_id']} (audit: {claim['support']})")
        conditions = basis["conditions"]
        if conditions is None:
            lines.append("  conditions: not stated by the method")
        elif conditions:
            lines.append(f"  conditions: {', '.join(conditions)}")
        for name in basis["shared_dependencies"]:
            notes = []
            if name in basis["accepted"]:
                notes.append("accepted")
            if name in basis["single_points"]:
                notes.append("an error in it would show in no record")
            lines.append(f"  shared with the oracle: {name}" + "".join(f"; {n}" for n in notes))
        for together in basis["cut_sets"]:
            if len(together) > 1:
                lines.append(f"  no record would show errors in all of: {', '.join(together)}")
        if basis["truncated"]:
            lines.append("  more sets than are listed (--json gives those kept)")
        if not basis["shared_dependencies"]:
            lines.append("  no shared dependency is stated")
    if not asked and len(told) < len(claims):
        lines.append(f"... {len(claims) - len(told)} more claim(s) state none (--claim picks one)")
    if not asked:
        payload["claims"] = [
            {k: claim[k] for k in ("claim_id", "method_id", "support", "rests_on")}
            for claim in claims
        ]
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _method_source(config: ProjectConfig, method_id: str) -> tuple[str, str]:
    """``(file relative to the project, qualified function name)`` of a catalog method."""
    try:
        inputs = collect_inputs(config)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    built = inputs.build()
    if built.catalog is None:
        raise _CommandError("the catalog cannot be built (ykn catalog build)", kind="bad_catalog")
    entry = next((m for m in built.catalog["methods"] if m["method_id"] == method_id), None)
    if entry is None:
        raise _CommandError(f"no method {method_id!r} in the catalog", kind="unknown_method")
    location = str(entry.get("location") or "")
    path = location.rsplit(":", 1)[0]
    symbol = str(entry.get("symbol") or "")
    source = next((s for s in inputs.sources if posix_path(s.path) == path), None)
    module = None if source is None else module_of(source)[0]
    if module is None or not symbol.startswith(module + "."):
        raise _CommandError(
            f"method {method_id!r} is not a function in a Python file ({location})",
            kind="not_a_function",
        )
    return path, symbol[len(module) + 1 :]


def _cmd_verification_adequacy(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    command = [c for c in args.test_command if c != "--"]
    if not command:
        raise _CommandError(
            "give the test command after --, such as: -- python -m pytest -q tests/test_x.py",
            kind="usage",
            code=ExitCode.USAGE_ERROR,
        )
    path, qualname = _method_source(config, args.method)
    try:
        source = (config.root / path).read_text(encoding="utf-8")
        operators = args.operators or MUTATION_OPERATORS
        canary, found_mutants = make_mutants(source, qualname, operators)
        found = analyse_mutants(
            config.root,
            path,
            qualname,
            command,
            canary,
            found_mutants,
            roots=[import_root(config.root, root) for root in config.roots],
            operators=operators,
            max_mutants=args.max_mutants,
            timeout=args.timeout,
            progress=_elapsed_printer(),  # each run may take minutes: say what is running
            sensitivity=args.sensitivity,
        )
    except (ValueError, OSError, SyntaxError) as exc:
        raise _CommandError(str(exc), kind="mutation_failed") from None
    counts = found["counts"]
    lines = [f"{args.method} ({path}, {qualname}): {found['status'].replace('_', ' ')}"]
    if found["status"] == "baseline_failed":
        lines.append(f"  the tests fail on the unchanged code: {found['baseline']['last_line']}")
    elif found["status"] == "not_exercised":
        lines.append(
            "  the tests pass even when the function raises: they do not call it, "
            "or another copy of the code ran"
        )
    elif found["status"] == "canary_inconclusive":
        lines.append(
            f"  the run with the function raising timed out ({found['canary']['seconds']:.0f}s): "
            "whether the tests reach it is not known; no mutant was run (raise --timeout?)"
        )
    else:
        lines.append(
            f"  {found['mutants_run']} of {found['mutants_found']} mutant(s) run: "
            + ", ".join(f"{counts[k]} {k}" for k in ("survived", "killed", "timeout") if counts[k])
        )
        for mutant in [m for m in found["mutants"] if m["result"] == "survived"][:_DIFF_LINES]:
            lines.append(
                f"  SURVIVED {mutant['mutant_id']} line {mutant['line']}: "
                f"{mutant['operator']} {mutant['description']}"
            )
            band = mutant.get("sensitivity")
            if band and band["noticed_at"]:
                lines.append(f"           the tests notice {band['noticed_at']}")
            elif band and band["tried"]:
                lines.append(f"           not noticed up to {band['tried'][-1]['description']}")
    lines.append("a survivor is a test gap or an equivalent mutant; equivalence is not decided")
    code = ExitCode.OK if found["status"] in ("complete", "partial") else ExitCode.INCOMPLETE
    payload = {"command": "verification adequacy", "method_id": args.method, **found}
    return _Reply(code, payload, lines, list(config.warnings))


def _dot_id(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


_DOT_STYLE: Final = {"covers": "solid", "contradicts": "bold", "may_cover": "dashed"}


def _cmd_verification_graph(args: argparse.Namespace) -> _Reply:
    claims, errors, warnings = _audit_claims(args)
    found = graph(coverage(claims), claims)
    if args.dot:
        lines = ["digraph verification {"]
        for node in found["nodes"]:
            label = node["id"]
            if node["kind"] == "scenario":
                label = f"{scenario_text(node['scope'])} ({node['status']})"
            lines.append(f"  {_dot_id(node['id'])} [label={_dot_id(label)}];")
        for edge in found["edges"]:
            style = _DOT_STYLE.get(edge["relation"], "solid")
            lines.append(
                f"  {_dot_id(edge['from'])} -> {_dot_id(edge['to'])} "
                f"[label={_dot_id(edge['relation'])}, style={style}];"
            )
        lines.append("}")
    else:
        relations: dict[str, int] = {}
        for edge in found["edges"]:
            relations[edge["relation"]] = relations.get(edge["relation"], 0) + 1
        lines = [
            f"{len(found['nodes'])} node(s), {len(found['edges'])} edge(s): "
            + ", ".join(f"{n} {r}" for r, n in sorted(relations.items())),
            "--dot prints Graphviz; --json lists nodes and edges",
        ]
    payload = {"command": "verification graph", "audit_errors": errors, **found}
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_coverage(args: argparse.Namespace) -> _Reply:
    found, errors, warnings = _verification(args)
    lines: list[str] = []
    for claim in found["claims"]:
        if "error" in claim:
            lines.append(f"{claim['claim_id']}: NOT SPLIT ({claim['error']})")
            continue
        counts = claim["counts"]
        forms = sorted({f for r in claim["scenarios"] for f in r["forms"]})
        shown_counts = ", ".join(
            f"{counts[s]} {s}" for s in ("covered", "uncovered", "unknown", "failed") if counts[s]
        )
        unmet = counts["requirement_unmet"]
        lines.append(
            f"{claim['claim_id']} (audit: {claim['support']}): "
            f"{len(claim['scenarios'])} scenario(s): {shown_counts}"
            + (f"; requirement not met at {unmet}" if unmet else "")
        )
        if forms:
            lines.append(f"  covered by: {', '.join(forms)}")
        for looked in claim["searches"]:
            tried = f"{looked['trials']} random and {looked['directed']} directed input(s)"
            if looked["outcome"] == "fail":
                lines.append(f"  search of {tried}: fails in {looked['failures']} random")
            else:
                rate, level = float(looked["failure_rate_upper"]), float(looked["confidence"])
                lines.append(f"  search of {tried}: no failure found")
                lines.append(
                    f"    failure rate in its box <= {rate:.2g} at {level:g}; not coverage"
                )
        for name in (claim.get("rests_on") or {}).get("unaccepted") or ():
            lines.append(f"  no record would show an error in {name} (shared with the oracle)")
        if (held := statistical_level(claim, claim["scenarios"])) is not None:
            lines.append(
                f"  {held['records']} statistical record(s) cover it; all hold with probability "
                f"at least {held['at_least']}"
            )
        vv = claim["vv"]
        lines.append(
            f"  V&V level {vv['level']} ({vv['name']})"
            + (f"; next: {vv['next']}" if vv["next"] else "")
            + ("; UQ checked" if vv["uq_checked"] else "")
        )
        profile = claim["assurance"]
        met = sum(state == "met" for state in profile.values())
        lines.append(f"  assurance: {met}/{len(profile)} dimensions met")
        for state in ("failing", "stale", "claimed"):
            weak = [d for d in profile if profile[d] == state]
            if weak:  # one dimension per line keeps the output within 80 columns
                lines.extend(f"    {state}: {d}" for d in weak)
        scoped = claim["assurance_scoped"]["dimensions"]
        full = sum(d["status"] == "full" and d["freshness"] == "current" for d in scoped.values())
        lines.append(
            f"  assurance over the target scope, records combined: {full}/{len(scoped)} full"
        )
        for name, decision in scoped.items():
            if decision["status"] not in ("full", "open"):
                lines.append(f"    {decision['status']}: {name} ({decision['rule']})")
        if not claim["target_declared"]:
            lines.append("  the claim does not say for which cases it holds (no target scope)")
        shown = sorted(
            (
                r
                for r in claim["scenarios"]
                if r["status"] != "covered" or r["requirement_met"] is False or args.all
            ),
            key=lambda r: STATUSES.index(r["status"]),  # failed first, covered last
        )
        for row in shown[:_DIFF_LINES]:
            who = row["by"] or row["maybe"]
            notes = [", ".join(row["forms"] or who)] if who else []
            if row["requirement_met"] is False:
                notes.append("needs " + " or ".join("+".join(a) for a in row["missing"]))
            lines.append(
                f"  {row['status'].upper()}: {scenario_text(row['scenario'])}"
                + (f"  ({'; '.join(notes)})" if notes else "")
            )
        if len(shown) > _DIFF_LINES:
            lines.append(f"  ... {len(shown) - _DIFF_LINES} more (--json lists all)")
    lines.append(
        "records are never joined to show a case; tested points cover no range; "
        "covered is not validated"
    )
    lines = _readable(lines, args.claim, _with_gaps(found), _ONE_CLAIM)
    payload = {"command": "verification coverage", "audit_errors": errors, **found}
    return _Reply(ExitCode.OK, payload, lines, warnings)


_ONE_CLAIM: Final = (
    "name a claim with --claim ID ('ykn verification gaps' lists them), or use --json"
)


def _with_gaps(found: Mapping[str, Any]) -> str:
    incomplete = {row["claim_id"] for row in gaps(found)}
    return f"{len(found['claims'])} claim(s), {len(incomplete)} with an evidence gap"


def _cmd_verification_gaps(args: argparse.Namespace) -> _Reply:
    found, errors, warnings = _verification(args)
    rows = gaps(found)
    lines = [f"{len(rows)} evidence gap(s) in {len(found['claims'])} claim(s)"]
    for row in rows[: _DIFF_LINES * 5]:
        where = f" {scenario_text(row['scenario'])}" if "scenario" in row else ""
        lines.append(f"  {row['claim_id']}: {row['gap']}{where}")
        if reasons := sorted({why for e in row.get("uncounted", ()) for why in e["reasons"]}):
            lines.append(f"    a passing record does not count here: {', '.join(reasons)}")
        elif row.get("skipped"):
            why = sorted({e["reason"] for e in row["skipped"] if e["reason"]})
            lines.append("    its test has no verdict" + (f": {'; '.join(why[:3])}" if why else ""))
        if left := [region_text(region) for region in row.get("open_regions", ())]:
            lines.append(f"    of which this is open: {'; '.join(left[:3])}")
    if len(rows) > _DIFF_LINES * 5:
        lines.append(f"  ... {len(rows) - _DIFF_LINES * 5} more (--json lists all)")
    lines.append("evidence gaps only: not literature gaps; ykn scan lists repository gaps")
    payload = {"command": "verification gaps", "audit_errors": errors, "gaps": rows}
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_matrix(args: argparse.Namespace) -> _Reply:
    found, errors, warnings = _verification(args)
    rows = matrix_rows(found)
    width = max([len(str(r["claim_id"])) for r in rows] + [5])
    lines = [
        f"{'claim':<{width}}  scenarios  covered  uncovered  unknown  failed  covered by",
        *(
            f"{r['claim_id']:<{width}}  {r['scenarios']:>9}  {r['covered']:>7}  "
            f"{r['uncovered']:>9}  {r['unknown']:>7}  {r['failed']:>6}  "
            + (", ".join(r["forms"]) or "-")
            for r in rows
        ),
    ]
    lines = _readable(lines, args.claim, _with_gaps(found), _ONE_CLAIM)
    payload = {"command": "verification matrix", "audit_errors": errors, "rows": rows}
    return _Reply(ExitCode.OK, payload, lines, warnings)


_FEW: Final = 5


def _unsaid(found: Diagnostic) -> bool:
    """Whether this is a public function that nothing is declared of, where that is allowed."""
    return (found.code, found.severity) == ("SE3003", "warning")


def _some_of_each(diagnostics: Sequence[Diagnostic]) -> list[str]:
    """Diagnostics as lines, the first few of every code: one code must not hide the others.

    The functions that nothing is said of yet are one line: a new project has mostly these.
    """
    bare = [str(d.subject) for d in diagnostics if _unsaid(d)]
    shown = [d for d in diagnostics if not _unsaid(d)] if len(bare) > 1 else diagnostics
    total = Counter(d.code for d in shown)
    seen: Counter[str] = Counter()
    lines = []
    for d in shown:
        seen[d.code] += 1
        if seen[d.code] <= _DIFF_LINES:
            lines.append(str(d))
        elif seen[d.code] == total[d.code]:
            lines.append(f"  ... {total[d.code] - _DIFF_LINES} more {d.code} (--json lists all)")
    if len(bare) > 1:
        names = ", ".join(bare[:_FEW])
        more = f" and {len(bare) - _FEW} more (--json lists all)" if len(bare) > _FEW else ""
        lines.append(
            f"warning SE3003: {len(bare)} public functions have neither a declaration nor a "
            f"decorator: {names}{more}"
        )
    return lines


def _claim_lines(claims: Sequence[Mapping[str, Any]]) -> list[str]:
    """The support of every claim; of very many claims, only those that are not supported."""
    most = _DIFF_LINES * 5
    rows = claims if len(claims) <= most else [c for c in claims if c["support"] != "supported"]
    lines = [f"{c['claim_id']}: {c['support']}" for c in rows[:most]]
    if (left := len(claims) - len(lines)) > 0:
        unmet = len(rows) - len(lines)
        lines.append(f"  ... {left} more claim(s), {unmet} not supported (--json lists all)")
    return lines


def _cmd_evidence_audit(args: argparse.Namespace) -> _Reply:
    report, config = _audit(args)
    body = report.to_dict()
    if args.output is not None:
        try:
            write_whole(Path(args.output), (json.dumps(body, indent=2) + "\n").encode("utf-8"))
        except OSError as exc:
            raise _CommandError(
                f"the report could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    if report.schema_errors:
        code = ExitCode.USAGE_ERROR
    elif report.errors:
        code = ExitCode.POLICY_VIOLATION
    else:
        code = ExitCode.OK
    # The catalog digest travels in the envelope; the payload carries the rest of the report.
    payload = {
        "command": "evidence audit",
        "output": args.output,
        **{k: v for k, v in body.items() if k != "catalog_digest"},
    }
    lines = _some_of_each(report.diagnostics)
    lines.extend(f"note: {n}" for n in report.notes)
    lines.extend(_claim_lines(report.claims))
    summary = body["summary"]
    by_code = Counter(d.code for d in report.diagnostics)
    if by_code:
        lines.append("codes: " + ", ".join(f"{code} {by_code[code]}" for code in sorted(by_code)))
    support = ", ".join(f"{count} {name}" for name, count in summary["support"].items())
    lines.append(
        f"policy {report.policy}: {summary['claims']} claim(s)"
        + (f" ({support})" if support else "")
        + f", {summary['methods_supported']}/{summary['methods']} method(s) supported, "
        f"work tree {report.work_tree.status}; "
        f"{report.errors} error(s), {report.warnings} warning(s)"
    )
    return _Reply(code, payload, lines, list(config.warnings), None, report.catalog_digest)


def _cmd_evidence_checkpoint(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    try:
        log = EvidenceLog(config.root, config.evidence or DEFAULT_EVIDENCE_DIR)
        contents = log.read()
        events = [event for _, event in contents.events]
        # a file the log cannot read would be left out of the checkpoint without a word
        unread = bool(contents.diagnostics)
        check, added = (check_log(log, events), 0) if unread else add_checkpoint(log, events)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except OSError as exc:
        raise _CommandError(
            f"the checkpoint could not be written: {exc}",
            kind="checkpoint_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    problems = [*contents.diagnostics, *check.problems]
    payload = {
        "command": "evidence checkpoint",
        "events": len(events),
        "events_added": added,
        "runs": len(check.runs),
        "checkpoints": check.checkpoints,
        "heads": list(check.heads),
        "diagnostics": [d.as_dict() for d in problems],
    }
    lines = [str(d) for d in problems]
    if problems:
        lines.append("no checkpoint was written: it would hide what the log is missing")
    elif not check.heads:
        lines.append("the evidence log is empty: there is nothing to list")
    else:
        lines.append(
            f"{added} event(s) added; {check.checkpoints} checkpoint(s) and {len(check.runs)} run "
            "manifest(s) in the log"
        )
        lines.extend(f"head {head}" for head in check.heads)
        lines.append(
            "keep the head outside the evidence directory (a paper, a release, a CI variable) and "
            "give it to 'ykn evidence audit --expect-head': only it shows that the newest "
            "checkpoints were deleted"
        )
    code = ExitCode.POLICY_VIOLATION if problems else ExitCode.OK
    return _Reply(code, payload, lines, list(config.warnings))


def _cmd_evidence_revoke(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    wrote: list[str] = []
    try:
        log = EvidenceLog(config.root, config.evidence or DEFAULT_EVIDENCE_DIR)
        states, _ = derive_states(log.read().events)
        state = states.get(args.id)
        if state is None or state.evidence is None:
            # the audit lists a failing run without a record under the id it would have
            unrecorded = {e.evidence_id: e for e in unrecorded_failures(log, states)}
            if args.id not in unrecorded:
                raise _CommandError(f"no record {args.id!r} in the log", kind="unknown_evidence")
            why = "its run artifact had no record"
            path = log.record(unrecorded[args.id], reason=why, source=args.source, at=now)
            wrote.append(log._relative(path))
        if state is None or state.status != "revoked":
            path = log.revoke(args.id, reason=args.reason, source=args.source, at=now)
            wrote.append(log._relative(path))
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except SchemaError as exc:
        raise _CommandError(exc.message, kind="bad_usage") from None
    except OSError as exc:
        raise _CommandError(
            f"the event could not be written: {exc}",
            kind="event_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    payload = {"command": "evidence revoke", "evidence_id": args.id, "written": wrote}
    line = f"{args.id} is revoked: {args.reason}" if wrote else f"{args.id} was revoked before"
    return _Reply(ExitCode.OK, payload, [line, *(f"  {p}" for p in wrote)], list(config.warnings))


def _open_catalog(args: argparse.Namespace) -> tuple[Catalog, list[str]]:
    catalog, warnings, _ = _open_catalog_and_inputs(args)
    return catalog, warnings


def _open_catalog_and_inputs(args: argparse.Namespace) -> tuple[Catalog, list[str], Any]:
    """:func:`_open_catalog` plus the inputs read for the freshness check (``None`` if unread)."""
    config = _config(args)
    path = _catalog_path(config, args.catalog)
    if not path.is_file():
        raise _CommandError(
            f"no catalog at {path.as_posix()}; run 'ykn catalog build'", kind="catalog_not_found"
        )
    try:
        catalog = load_catalog(path)
    except (SchemaError, StaleCatalog) as exc:
        raise _CommandError(f"{exc}; run 'ykn catalog build'", kind="catalog_unreadable") from None
    except OSError as exc:
        raise _CommandError(
            f"the catalog could not be read: {exc}",
            kind="catalog_unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None
    warnings = list(config.warnings)
    inputs: Any = None
    try:
        inputs = collect_inputs(config, roots=list(catalog.document["settings"]["roots"]))
    except (ConfigError, OSError) as exc:
        warnings.append(f"catalog_unchecked: freshness not checked ({exc})")
    else:
        changes = freshness(catalog, inputs)
        if changes:
            warnings.append(
                "catalog_stale: " + "; ".join(changes) + "; answers come from the catalog file "
                "(run 'ykn catalog build' or read the code)"
            )
        elif not getattr(args, "no_rebuild_check", False):
            # Equal input digests do not show that the methods in the file came from
            # those inputs: a hand-edited catalog can carry a recomputed digest.
            if len(inputs.sources) >= _LARGE_TREE:
                print(
                    f"checking the catalog against {len(inputs.sources)} source file(s) "
                    "(--no-rebuild-check skips this)",
                    file=sys.stderr,
                    flush=True,
                )
            warnings.extend(_rebuild_warnings(catalog, inputs))
    return catalog, [_clip(w) for w in warnings], inputs


def _rebuild_warnings(catalog: Catalog, inputs: Any) -> list[str]:
    """``catalog_stale`` when a rebuild from the sources does not give the catalog's digest."""
    result = inputs.build(cache=_scan_cache())
    if result.catalog is None:
        return [
            "catalog_stale: the sources no longer build (conflicting declarations); "
            "answers come from the catalog file (run 'ykn catalog build')"
        ]
    if result.catalog["digest"] != catalog.digest:
        return [
            "catalog_stale: the catalog does not match a rebuild from the sources "
            f"({catalog.digest} against {result.catalog['digest']}); it may have been edited by "
            "hand; answers come from the catalog file (run 'ykn catalog build' or read the code)"
        ]
    return []


def _require(text: str) -> tuple[str, bool | int | str]:
    name, sep, value = text.partition("=")
    if not sep or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,63}", name) is None or not value:
        raise argparse.ArgumentTypeError("NAME=VALUE, such as positive_weights=true")
    if value in {"true", "false"}:
        return name, value == "true"
    if re.fullmatch(r"-?[0-9]{1,18}", value):
        return name, int(value)
    return name, value


def _known(text: str) -> tuple[str, object]:
    name, sep, value = text.partition("=")
    check, _, reason = value.partition(":")
    if not sep or not is_valid(IdKind.CONDITION_ID, name) or check not in _CHECKS:
        raise argparse.ArgumentTypeError(
            "CONDITION=CHECK[:REASON], such as C.covariance_psd=pass; not_applicable needs a reason"
        )
    if check == "not_applicable" and not reason.strip():
        raise argparse.ArgumentTypeError("not_applicable needs the rule and its reason")
    return name, {"check": check, "reason": reason} if reason else check


def _cmd_method_find(args: argparse.Namespace) -> _Reply:
    catalog, warnings = _open_catalog(args)
    try:
        page = find_methods(
            catalog,
            operation=args.operation,
            require=dict(args.require or []),
            known=dict(args.known or []),
            include_conditional=args.include_conditional,
            include_incompatible=args.include_incompatible,
            limit=args.limit,
            cursor=args.cursor,
        )
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    warnings = [*warnings, *page.warnings][:16]
    # The JSON answer is exactly schemas/find_response.schema.json: no other field.
    payload = {"matches": list(page.matches)}
    shown = f"{len(page.matches)} of {page.total}"
    lines = [f"{shown} candidate(s) for {args.operation}; a match class is not evidence"]
    for row in page.matches:
        lines.append(f"  [{row['status']}] {row['method_id']}  {row['symbol']}  {row['location']}")
        if row["missing"]:
            lines.append(f"      unknown: {', '.join(row['missing'])}")
        if row["conflicts"]:
            lines.append(f"      conflicts: {', '.join(row['conflicts'])}")
    if page.next_cursor:
        lines.append(f"more: --cursor {page.next_cursor}")
    return _Reply(ExitCode.OK, payload, lines, warnings, page.next_cursor, catalog.digest)


def _cmd_method_search(args: argparse.Namespace) -> _Reply:
    started = time.monotonic()
    catalog, warnings, inputs = _open_catalog_and_inputs(args)
    query = " ".join(args.query)
    try:
        if inputs is None:  # the freshness check could not read them; say why once more
            config = _config(args)
            inputs = collect_inputs(config, roots=list(catalog.document["settings"]["roots"]))
    except (ConfigError, OSError) as exc:
        warnings.append(f"code_unsearched: only the catalog was searched ({exc})")
        sources: list[tuple[str, str, bytes]] = []
    else:
        sources = [
            (str(PurePath(s.path).as_posix()), str(PurePath(s.root).as_posix()), s.data)
            for s in inputs.sources
            if s.data is not None
        ]
    if time.monotonic() - started > _SLOW_SECONDS:  # a large tree: say what is still to come
        print(
            f"catalog checked ({time.monotonic() - started:.1f}s); "
            f"searching {len(sources)} source file(s)",
            file=sys.stderr,
            flush=True,
        )
    found = search_code_and_catalog(
        catalog.document, sources, query, limit=args.limit, cache=_scan_cache()
    )
    payload = {"command": "method search", "query": query, **found}
    hits = found["hits"]
    searched = found["searched"]
    words = " ".join(found["terms"]) or "?"
    lines = [
        f"{len(hits)} of {found.get('total', 0)} match(es) for {words}"
        if hits
        else f"no match for {words}",
        f"searched {searched['catalog']} catalogued method(s), "
        f"{searched['code']} other function(s)",
    ]
    for hit in hits:
        if hit["origin"] == "catalog":
            lines.append(f"  METHOD {hit['id']}  [{hit['operation']}]  {hit['location']}")
            if hit.get("summary"):
                lines.append(f"         {hit['summary']}")
        else:
            private = ", private" if hit.get("private") else ""
            lines.append(f"  CODE   {hit['id']}  {hit['location']}  (not catalogued{private})")
        if hit["missing"]:
            lines.append(f"         no match for: {', '.join(hit['missing'])}")
    if hits:
        lines.append("a match is text, not evidence: declare a CODE function before relying on it")
        lines.append("next: 'ykn method find --operation OP' lists the alternatives of a METHOD")
    else:
        lines.append("try other words or an identifier")
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_show(args: argparse.Namespace) -> _Reply:
    catalog, warnings = _open_catalog(args)
    sections = [s.strip() for s in args.detail.split(",") if s.strip()]
    try:
        found = show_method(catalog, args.id, sections or ["summary"])
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method show", **found}
    lines = [f"{args.id}  (catalog {catalog.digest})"]
    for name, value in found["sections"].items():
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
        lines += [f"{name}:", *(f"  {line}" for line in text.splitlines())]
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_compare(args: argparse.Namespace) -> _Reply:
    catalog, warnings = _open_catalog(args)
    try:
        found = compare_methods(catalog, args.a, args.b)
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method compare", **found}
    lines = [f"{args.a} vs {args.b} (no ranking; differences only)"]
    lines.append(f"same: {', '.join(found['same']) or '(none)'}")
    for name, diff in found["differences"].items():
        lines.append(f"{name}: {json.dumps(diff, ensure_ascii=False, sort_keys=True)}")
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _search_limit(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or not 1 <= int(text) <= SEARCH_MAX_RESULTS:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {SEARCH_MAX_RESULTS}")
    return int(text)


def _find_limit(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or not 1 <= int(text) <= FIND_MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {FIND_MAX_LIMIT}")
    return int(text)


def _operation(text: str) -> str:
    if len(text) > 160 or not is_valid(IdKind.OPERATION, text):
        raise argparse.ArgumentTypeError("an operation such as 'uq.covariance.propagate'")
    return text


# --- tracing (P4) -----------------------------------------------------------------


def _load_trace(
    args: argparse.Namespace, ref: str | None = None
) -> tuple[dict[str, Any], list[str]]:
    config = _config(args)
    try:
        runs_dir = project_path(config.root, args.runs or config.runs or DEFAULT_RUNS)
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    path = resolve_run(args.run if ref is None else ref, runs_dir)
    if not path.is_file():
        raise _CommandError(f"no run file at {path.as_posix()}", kind="run_not_found")
    try:
        document = load_run(path)
    except SchemaError as exc:
        raise _CommandError(str(exc), kind="run_invalid") from None
    except OSError as exc:
        raise _CommandError(
            f"the run file could not be read: {exc}",
            kind="run_unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None
    return document, list(config.warnings)


#: Most per-output lines ``trace diff`` prints (``--json`` lists every output).
_DIFF_LINES: Final = 20
#: The most lines that are printed about a whole project: about fifty test skeletons.
_LONG_TEXT: Final = 2000


def _readable(lines: list[str], asked: object, what: str, instead: str) -> list[str]:
    """``lines``, or what there is and how to ask for less, when nobody can read so many."""
    if asked or len(lines) <= _LONG_TEXT:
        return lines
    return [f"{what}: {len(lines)} lines are too many to read here", instead]


def _cmd_trace_diff(args: argparse.Namespace) -> _Reply:
    before, warnings = _load_trace(args)
    after, _ = _load_trace(args, args.after)
    repeat = None if args.repeat is None else _load_trace(args, args.repeat)[0]
    found = compare_runs(before, after, repeat)
    counts = found["counts"]
    lines = [
        f"{found['after']} against {found['before']}: "
        + ", ".join(
            f"{counts[k]} {k}" for k in ("changed", "nondeterministic", "undetermined", "unchanged")
        )
    ]
    for run, agreed in found["conditions"].items():
        off = [f"{name} {verdict}" for name, verdict in agreed.items() if verdict != "same"]
        if off:
            lines.append(
                f"  CONDITIONS DIFFER ({run} run): {', '.join(off)}; no output difference "
                "or match is attributed to the change"
            )
    reasons = {r["reason"] for r in found["outputs"]}
    common = len(reasons) == 1 and counts["undetermined"] == len(found["outputs"])
    shown = [r for r in found["outputs"] if r["outcome"] != "unchanged" or args.all]
    lines.extend(
        f"  {row['outcome'].upper()}: {row['output']}"
        + ("" if row["outcome"] in ("changed", "unchanged") or common else f" ({row['reason']})")
        for row in shown[:_DIFF_LINES]
    )
    if len(shown) > _DIFF_LINES:
        lines.append(f"  ... {len(shown) - _DIFF_LINES} more (--json lists all)")
    if common and found["outputs"]:
        lines.append(f"  reason: {found['outputs'][0]['reason']}")
    if found.get("code_inputs"):
        lines.append(
            "function inputs, compared as code not data: " + ", ".join(found["code_inputs"])
        )
    lines.append(
        "recorded inputs only, bit-identical: unchanged here is not unchanged for every input"
    )
    return _Reply(ExitCode.OK, {"command": "trace diff", **found}, lines, warnings)


def _cmd_trace_show(args: argparse.Namespace) -> _Reply:
    document, warnings = _load_trace(args)
    counts: dict[str, int] = {"input": 0, "operation": 0, "boundary": 0, "output": 0}
    boundaries: dict[str, int] = {}
    outputs: dict[str, str] = {}
    for event in document["events"]:
        counts[event["kind"]] += 1
        if event["kind"] == "boundary":
            boundaries[event["boundary"]] = boundaries.get(event["boundary"], 0) + 1
        elif event["kind"] == "output":
            outputs[event["name"]] = event["value_id"]
    executed = lineage_report(document, None, scope="executed")
    payload = {
        "command": "trace show",
        "run_id": document["run_id"],
        "label": document["label"],
        "status": document["status"],
        "run_truncated": document["truncated"],
        "recorded_catalog_digest": document["catalog_digest"],
        "counts": counts,
        "boundaries": dict(sorted(boundaries.items())),
        "outputs": dict(sorted(outputs.items())),
        "executed_methods": executed["methods"],
    }
    lines = [
        f"{document['run_id']}: {document['status']}"
        + (" (truncated)" if document["truncated"] else ""),
        f"{counts['input']} input(s), {counts['operation']} operation(s), "
        f"{counts['boundary']} boundary event(s), {counts['output']} output(s)",
    ]
    lines.extend(f"output {name}: {vid}" for name, vid in sorted(outputs.items()))
    lines.extend(f"executed: {m}" for m in executed["methods"])
    lines.extend(f"boundary {kind}: {n}" for kind, n in sorted(boundaries.items()))
    return _Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_trace_lineage(args: argparse.Namespace) -> _Reply:
    document, warnings = _load_trace(args)
    if args.scope == "executed" and args.output is not None:
        raise _CommandError("--scope executed takes no OUTPUT", kind="bad_arguments")
    if args.scope == "output_lineage" and args.output is None:
        raise _CommandError("give the OUTPUT name (or --scope executed)", kind="bad_arguments")
    try:
        report = lineage_report(document, args.output, scope=args.scope)
    except LineageError as exc:
        raise _CommandError(str(exc), kind="output_not_found") from None
    code = ExitCode.OK if report["trace_complete"] else ExitCode.INCOMPLETE
    payload = {"command": "trace lineage", "report": report}
    what = args.output if args.output is not None else "the run"
    lines = [
        f"{report['lineage_scope']} of {what} in {report['run_id']}: "
        + ("complete" if report["trace_complete"] else "INCOMPLETE")
    ]
    lines.extend(f"method: {m}" for m in report["methods"])
    lines.extend(f"source: {r}" for r in report["known_sources"])
    lines.extend(f"possible method: {m}" for m in report["possible_methods"])
    lines.extend(f"possible source: {r}" for r in report["possible_sources"])
    lines.extend(f"unknown: {u}" for u in report["unknown_dependencies"])
    lines.extend(f"assumes {a['kind']}: {a['method_id']}" for a in report["assumptions"])
    lines.extend(f"{d['code']}: {d['message']}" for d in report["diagnostics"])
    return _Reply(code, payload, lines, warnings)


def _assumption_lines(found: Mapping[str, Any], head: str) -> list[str]:
    lines = [
        f"{head}: {found['status']} ({len(found['conditions'])} condition(s); "
        "declared assumptions, not evidence)"
    ]
    for row in found["conditions"]:
        flag = (
            "  CONFLICT: declared with different " + "/".join(row["differs_in"])
            if row["conflict"]
            else ""
        )
        lines.append(
            f"  [{row['check']}] {row['condition_id']} ({'/'.join(row['assessment'])})"
            f"  by {', '.join(row['methods'])}{flag}"
        )
    lines.extend(
        f"  [{r['check']}] {r['condition_id']} implied by {r['from']}" for r in found["implied"]
    )
    lines.extend(
        f"  CONTRADICTION: {c['a']} excludes {c['b']} ({c['reason']})"
        for c in found["contradictions"]
    )
    lines.extend(
        f"  inconsistent: {c['condition_id']} would be pass and fail" for c in found["inconsistent"]
    )
    lines.extend(f"  undeclared: {u['method_id']} ({u['reason']})" for u in found["undeclared"])
    return lines + _constraint_lines(found["constraints"])


def _constraint_lines(quantitative: Mapping[str, Any]) -> list[str]:
    """The quantitative constraint answer (ADR-0013, ADR-0014) in a few lines."""
    count = quantitative["constraints"]
    lines: list[str] = []
    if quantitative["status"] == "unsat":
        lines.append(f"  CONSTRAINT CONFLICT, review required ({quantitative['decided_by']}):")
        lines.extend(
            f"    {c['condition_id']}: {c['constraint']}" for c in quantitative["conflict"]
        )
    elif quantitative.get("possible_conflict"):
        lines.append("  POSSIBLE CONSTRAINT CONFLICT, review required:")
        lines.extend(
            f"    {c['condition_id']}: {c['constraint']}" for c in quantitative["possible_conflict"]
        )
        lines.append(f"    {quantitative['note']}")
    elif quantitative.get("problems"):
        lines.append("  CONSTRAINTS NOT COMPARABLE, review required:")
        lines.extend(f"    {p}" for p in quantitative["problems"])
    elif quantitative["status"] == "sat":
        lines.append(
            f"  constraints: {count} can hold together ({quantitative['decided_by']}); not evidence"
        )
    elif quantitative["status"] == "unknown":
        lines.append(f"  constraints: {count} undecided; {quantitative.get('note', '')}")
    return lines


def _cmd_method_assumptions(args: argparse.Namespace) -> _Reply:
    known = _read_known(args.known)
    catalog, warnings = _open_catalog(args)
    try:
        found = assumptions(catalog, args.ids, known, _read_rules(args.rules), z3_solver())
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method assumptions", **found}
    lines = _assumption_lines(found, ", ".join(args.ids))
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_alternatives(args: argparse.Namespace) -> _Reply:
    known = _read_known(args.known)
    catalog, warnings = _open_catalog(args)
    try:
        found = alternatives(catalog, args.id, args.without, known)
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method alternatives", **found}
    lines = [
        f"{found['operation']} without {args.without}: "
        f"{len(found['alternatives'])} other route(s); not equivalent routes"
    ]
    for row in found["alternatives"]:
        lines.append(f"  [{row['status']}] {row['method_id']}")
        if row["unknown"]:
            lines.append(f"      unknown: {', '.join(row['unknown'])}")
        if row["failed"]:
            lines.append(f"      fails: {', '.join(row['failed'])}")
    if found["also_assume_it"]:
        lines.append(f"also assume it: {', '.join(found['also_assume_it'])}")
    if found["alternatives"]:
        lines.append(f"Next: ykn method compare {args.id} {found['alternatives'][0]['method_id']}")
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_compose(args: argparse.Namespace) -> _Reply:
    catalog, warnings = _open_catalog(args)
    try:
        found = compose(catalog, args.a, args.b, z3_solver())
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method compose", **found}
    scope = ", partial: some inputs come from elsewhere" if found["partial"] else ""
    lines = [f"{args.a} -> {args.b}: {found['status']} (as declared; nothing was run{scope})"]
    for pair in sorted(found["pairs"], key=lambda p: not p["chosen"]):
        checks = ", ".join(f"{k} {v}" for k, v in sorted(pair["checks"].items()))
        unused = "" if pair["chosen"] else "  not chosen"
        lines.append(
            f"  [{pair['status']}] {pair['output']} -> {pair['input']}  ({checks}){unused}"
        )
    if len(found["pairs"]) > len(found["chosen"]):
        how = (
            "every assignment tried"
            if found["assignment_search"] == "exhaustive"
            else "too many to try all: each input kept its own best match; "
            "a clash between them is unknown, not a failure"
        )
        chosen = ", ".join(f"{i} <- {o}" for i, o in found["chosen"].items())
        lines.append(f"chosen: {chosen} ({how})")
    if found["inputs_failed"]:
        lines.append(f"inputs that cannot be fed: {', '.join(found['inputs_failed'])}")
    if found["inputs_external"]:
        lines.append(f"inputs from elsewhere: {', '.join(found['inputs_external'])}")
    if found["condition_conflicts"]:
        lines.append(
            f"CONDITION CONFLICT, review required: {', '.join(found['condition_conflicts'])} "
            "defined differently by the two methods"
        )
    lines.extend(_constraint_lines(found["constraints"]))
    lines.append(
        f"rests on {len(found['conditions'])} condition(s): "
        + (", ".join(found["conditions"]) or "(none)")
    )
    return _Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_trace_assumptions(args: argparse.Namespace) -> _Reply:
    document, warnings = _load_trace(args)
    known = _read_known(args.known)
    try:
        report = lineage_report(document, args.output)
    except LineageError as exc:
        raise _CommandError(str(exc), kind="output_not_found") from None
    catalog, more = _open_catalog(args)
    methods = list(report["methods"]) + list(report["possible_methods"])
    try:
        found = assumptions(catalog, methods, known, _read_rules(args.rules), z3_solver())
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings + more) from None
    complete = bool(report["trace_complete"])
    code = ExitCode.OK if complete else ExitCode.INCOMPLETE
    payload = {
        "command": "trace assumptions",
        "output": args.output,
        "trace_complete": complete,
        "possible_methods": report["possible_methods"],
        **found,
    }
    lines = _assumption_lines(found, f"{args.output} in {document['run_id']}")
    if not complete:
        lines.append(
            "lineage INCOMPLETE: the output may rest on more (" + ", ".join(report["reasons"]) + ")"
        )
    return _Reply(code, payload, lines, warnings + more, None, catalog.digest)


# --- export, questions and workflow templates (P5) --------------------------------------

_MAX_KNOWN_BYTES: Final = 1024 * 1024
_RFC3339: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def _generated_at(given: str | None) -> str:
    """``--generated-at``, else ``SOURCE_DATE_EPOCH``, else the current UTC second."""
    if given is not None:
        return given
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "")
    moment = (
        datetime.fromtimestamp(int(epoch), tz=UTC)
        if re.fullmatch(r"[0-9]{1,12}", epoch)
        else datetime.now(tz=UTC)
    )
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _timestamp(text: str) -> str:
    if _RFC3339.fullmatch(text) is None:
        raise argparse.ArgumentTypeError("a UTC time such as 2026-12-11T00:00:00Z")
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise argparse.ArgumentTypeError("not a valid date and time") from None
    return text


def _cmd_export(args: argparse.Namespace) -> _Reply:
    config = _config(args)
    try:
        formats = parse_formats(args.format or [])
        snapshot = build_snapshot(
            config,
            generated_at=_generated_at(args.generated_at),
            tool_version=__version__,
            profile=args.profile,
            policy=args.policy,
            runs=args.run,
            references=args.reference,
            all_references=args.all_references,
        )
        manifest = write_package(snapshot, Path(args.output), formats, purpose=args.purpose)
    except ExportError as exc:
        raise _CommandError(
            exc.message,
            kind=exc.kind,
            code=ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR,
            warnings=config.warnings,
        ) from None
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except AuditIncomplete as exc:
        raise _CommandError(
            exc.message,
            kind="inputs_unreadable",
            code=ExitCode.INCOMPLETE,
            diagnostics=exc.diagnostics,
            warnings=config.warnings,
        ) from None
    except OSError as exc:
        raise _CommandError(
            f"the package could not be written: {exc}",
            kind="package_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    conformance = {
        name: {"status": item["status"], "problems": item["problems"]}
        for name, item in manifest["conformance"].items()
    }
    broken = any(item["problems"] for item in conformance.values())
    payload = {
        "command": "export",
        "output": Path(args.output).as_posix(),
        "formats": manifest["formats"],
        "profile": manifest["profile"],
        "run_ids": manifest["run_ids"],
        "files": [{k: f[k] for k in ("path", "sha256", "bytes")} for f in manifest["files"]],
        "conformance": conformance,
        "limits": manifest["limits"],
        "package_truncated": manifest["truncated"],
    }
    lines = [
        f"wrote {len(manifest['files'])} file(s) to {payload['output']} "
        f"(profile {manifest['profile']}, formats {', '.join(manifest['formats'])})"
    ]
    for name, item in conformance.items():
        state = "; ".join(item["problems"][:3]) or "structural checks passed"
        lines.append(f"{name}: {item['status']} ({state}; no external validator was run)")
    warnings = [*config.warnings, *(_clip(w) for w in manifest["warnings"])][:16]
    code = ExitCode.INCOMPLETE if broken else ExitCode.OK
    return _Reply(code, payload, lines, warnings, None, manifest["catalog_digest"])


def _read_known(path: str | None) -> dict[str, Any]:
    if path is None:
        return {}
    file = Path(path)
    try:
        if file.stat().st_size > _MAX_KNOWN_BYTES:
            raise _CommandError(f"{path} is larger than {_MAX_KNOWN_BYTES} bytes", kind="bad_known")
        document = loads_strict(file.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise _CommandError(f"no known file at {path}", kind="bad_known") from None
    except OSError as exc:
        raise _CommandError(
            f"the known file could not be read: {exc}", kind="bad_known", code=ExitCode.INCOMPLETE
        ) from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise _CommandError(f"{path} is not JSON: {exc}", kind="bad_known") from None
    if json_depth(document) > 32:
        raise _CommandError(f"{path} is nested too deeply", kind="bad_known")
    try:
        return parse_known(document)
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind) from None


def _read_rules(path: str | None) -> Rules | None:
    if path is None:
        return None
    file = Path(path)
    try:
        if file.stat().st_size > _MAX_KNOWN_BYTES:
            raise _CommandError(f"{path} is larger than {_MAX_KNOWN_BYTES} bytes", kind="bad_rules")
        document = loads_strict(file.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise _CommandError(f"no rules file at {path}", kind="bad_rules") from None
    except OSError as exc:
        raise _CommandError(
            f"the rules file could not be read: {exc}", kind="bad_rules", code=ExitCode.INCOMPLETE
        ) from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise _CommandError(f"{path} is not JSON: {exc}", kind="bad_rules") from None
    try:
        return parse_rules(document)
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind) from None


def _cmd_method_questions(args: argparse.Namespace) -> _Reply:
    if (args.id is None) == (args.operation is None):
        raise _CommandError("give a METHOD_ID or --operation, not both", kind="bad_arguments")
    known = _read_known(args.known)
    catalog, warnings = _open_catalog(args)
    try:
        page = generate_questions(
            catalog,
            method_id=args.id,
            operation=args.operation,
            require=dict(args.require or []),
            known=known,
            limit=args.limit,
            cursor=args.cursor,
        )
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method questions", **page.to_dict()}
    lines = [
        f"{len(page.questions)} of {page.total} question(s); an answer is an assertion, "
        "not evidence"
    ]
    for q in page.questions:
        lines.append(f"  [{q['assessment']}] {q['condition_id']} (separates {q['priority']})")
        lines.append(f"      {q['question']}")
    if page.answered_unknown:
        lines.append(f"answered unknown (not asked again): {', '.join(page.answered_unknown)}")
    for gap in page.metadata_gaps:
        lines.append(f"metadata gap: {gap['method_id']} {gap['item']}")
    if page.next_cursor:
        lines.append(f"more: --cursor {page.next_cursor}")
    return _Reply(
        ExitCode.OK,
        payload,
        lines,
        [*warnings, *page.warnings][:16],
        page.next_cursor,
        catalog.digest,
    )


def _templates() -> list[WorkflowTemplate]:
    try:
        return load_templates()
    except (SchemaError, OSError) as exc:
        raise _CommandError(
            f"the workflow templates are invalid: {exc}", kind="template_invalid"
        ) from None


def _template(template_id: str) -> WorkflowTemplate:
    for template in _templates():
        if template.template_id == template_id:
            return template
    raise _CommandError(f"no workflow template {template_id!r}", kind="unknown_template")


def _cmd_workflow_list(args: argparse.Namespace) -> _Reply:
    templates = _templates()
    ids = [t.template_id for t in templates]
    binding = hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()[:16]
    offset = 0
    if args.cursor is not None:
        match = re.fullmatch(r"w1\.([1-9][0-9]{0,4})\.([0-9a-f]{16})", args.cursor)
        if match is None or match.group(2) != binding:
            raise _CommandError(
                "the cursor belongs to another template list; list again without --cursor",
                kind="bad_cursor",
            )
        offset = int(match.group(1))
    page = templates[offset : offset + args.limit]
    end = offset + len(page)
    following = f"w1.{end}.{binding}" if end < len(templates) else None
    payload = {
        "command": "workflow list",
        "limit": args.limit,
        "total": len(templates),
        "templates": [t.summary() for t in page],
    }
    lines = [f"{t.template_id}: {t.document['title']}" for t in page]
    if following:
        lines.append(f"more: --cursor {following}")
    return _Reply(ExitCode.OK, payload, lines, [], following)


def _cmd_workflow_show(args: argparse.Namespace) -> _Reply:
    template = _template(args.id)
    payload = {"command": "workflow show", "template": dict(template.document)}
    lines = [f"{template.template_id}: {template.document['title']}"]
    for step in template.document["steps"]:
        lines.append(f"  {step['step_id']} [{step['kind']}] {step.get('operation', '')}")
    return _Reply(ExitCode.OK, payload, lines)


def _cmd_workflow_plan(args: argparse.Namespace) -> _Reply:
    template = _template(args.id)
    known = _read_known(args.known)
    warnings: list[str] = []
    catalog: Catalog | None
    try:
        catalog, warnings = _open_catalog(args)
    except _CommandError as exc:
        if exc.kind != "catalog_not_found":
            raise
        catalog = None
        warnings = [_clip(f"no code catalog: {exc.message}; every operation step is blocked")]
    try:
        plan = plan_workflow(template, catalog, known=known, candidates_per_step=args.candidates)
    except QueryError as exc:
        raise _CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "workflow plan", "limit": args.candidates, "plan": plan}
    lines = [f"{template.template_id}: {plan['status']} (nothing was run)"]
    for step in plan["steps"]:
        best = step["candidates"][0]["method_id"] if step["candidates"] else "-"
        lines.append(f"  {step['step_id']}: {step['status']}  best candidate {best}")
        lines.extend(f"      {r}" for r in step["reasons"])
    for problem in plan["template_problems"]:
        lines.append(f"template problem: {problem}")
    for node in plan["assessment_nodes"]:
        lines.append(f"assess [{node['assessment']}] {node['node_id']}")
    return _Reply(
        ExitCode.OK, payload, lines, warnings, None, None if catalog is None else catalog.digest
    )


def _template_limit(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or not 1 <= int(text) <= FIND_MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {FIND_MAX_LIMIT}")
    return int(text)


# --- onboarding: init and doctor ----------------------------------------------------

_IGNORED: Final = (".science/", ".ykn/")
_DOCTOR_RANK: Final = {"ok": 0, "skipped": 0, "warn": 1, "fail": 2}


#: From this many source files the rebuild check says on standard error that it runs.
_LARGE_TREE: Final = 200
#: Past this many seconds a command says on standard error what it is still doing.
_SLOW_SECONDS: Final = 0.4


def _elapsed_printer(after: float = 0.0) -> Callable[[str], None]:
    """A progress line on standard error, prefixed with the seconds since it was made.

    What comes in the first ``after`` seconds is not worth a line.
    """
    start = time.monotonic()

    def progress(line: str) -> None:
        if (elapsed := time.monotonic() - start) >= after:
            print(f"[{elapsed:5.1f}s] {line}", file=sys.stderr, flush=True)

    return progress


def _cmd_scan(args: argparse.Namespace) -> _Reply:
    """Survey a repository without configuration or decorators (``ykn.catalog.survey``)."""
    root = Path(args.path)
    if not root.is_dir():
        raise _CommandError(f"not a directory: {root.as_posix()}", kind="bad_usage")
    report = survey(root, progress=None if args.quiet else _elapsed_printer())
    if args.output is not None:
        target = Path(args.output)
        try:
            target.write_text(
                json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            raise _CommandError(
                f"the report could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    lines = render_text(report, limit=args.limit)
    if args.output is not None:
        lines.insert(-1, f"Full report: {Path(args.output).as_posix()}")
    return _Reply(ExitCode.OK, {"command": "scan", **report}, lines)


def _cmd_init(args: argparse.Namespace) -> _Reply:
    """Add a minimal ``[tool.ykn]`` table, a note store and ignore lines to a project."""
    root = Path(args.path)
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        raise _CommandError(
            f"no pyproject.toml in {root.as_posix()}; ykn reads its settings from there",
            kind="no_pyproject",
        )
    try:
        declared = load_config(pyproject).declared
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None
    if declared:
        raise _CommandError(
            f"{pyproject.as_posix()} already has [tool.ykn]; run 'ykn doctor'",
            kind="already_configured",
        )
    roots = guess_roots(root)
    settings = {
        "roots": roots,
        "notes": "notes",
        "policy": "development",
        "static-dependencies": True,  # a new project has no evidence that this makes stale
    }
    text, _ = with_settings(pyproject.read_bytes().decode("utf-8"), settings)
    gitignore = root / ".gitignore"
    missing = _not_ignored(root)
    steps = [
        f"append [tool.ykn] (roots {roots}, notes 'notes') to {pyproject.as_posix()}",
        f"create {(root / 'notes').as_posix()}/",
    ]
    if missing:
        steps.append(f"add {', '.join(missing)} to {gitignore.as_posix()} (ADR-0003)")
    if not args.dry_run:
        write_whole(pyproject.resolve(), text.encode("utf-8"))
        (root / "notes").mkdir(exist_ok=True)
        _ignore(root, missing)
    after = [
        "ykn start              a first claim about one function, and its test",
        "ykn test               run it and say what is shown",
        "ykn doctor             check the settings",
    ]
    lines = [("would " if args.dry_run else "") + s for s in steps]
    lines += ["next:"] + [f"  {s}" for s in after]
    payload = {"command": "init", "dry_run": args.dry_run, "changes": steps, "next": after}
    return _Reply(ExitCode.OK, payload, lines)


def _not_ignored(root: Path) -> list[str]:
    """The directories that ykn writes and that ``.gitignore`` does not name yet (ADR-0003)."""
    gitignore = root / ".gitignore"
    present = gitignore.read_text(encoding="utf-8").splitlines() if gitignore.is_file() else []
    return [line for line in _IGNORED if line not in present]


def _ignore(root: Path, missing: Sequence[str]) -> None:
    gitignore = root / ".gitignore"
    if missing:
        old = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
        sep = "" if not old or old.endswith("\n") else "\n"
        with gitignore.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(sep + "\n".join(missing) + "\n")


# --- the first claim (ADR-0043) ------------------------------------------------------


def _here(args: argparse.Namespace) -> ProjectConfig:
    """The configuration of the project; refused inside one, where a second would be made."""
    config = _config(args)
    here = config.root.resolve()
    if config.source is None and not (here / ".git").exists():
        for above in here.parents:
            if (above / CONFIG_FILE).is_file() or (above / ".git").exists():
                raise _CommandError(
                    f"the project starts in {above.as_posix()}: run this there",
                    kind="not_the_project",
                )
    return config


def _values_given(function: Function, given: Sequence[str]) -> dict[str, list[Value]]:
    values = {}
    for text in given:
        name, listed = split_input(function, text)
        values[name] = read_values(listed)
    return values


def _suggestions(opening: Opening) -> tuple[list[Function], list[str]]:
    found = opening.suggested()
    if not found:
        where = ", ".join(opening.config.roots)
        return [], [
            f"No function in {where} was seen to compute something from a few inputs.",
            "Name one: ykn start FUNCTION",
        ]
    lines = ["These functions compute something and take few inputs. Each is a good first claim:"]
    for number, (function, seen) in enumerate(found, start=1):
        others = seen.dependents
        rests = f", {others} other{'s rest' if others > 1 else ' rests'} on it" if others else ""
        lines.append(f"  {number}. {function.module}.{function.signature}")
        lines.append(f"     {function.path}:{function.line}{rests}")
        if function.summary:
            lines.append(f"     {_clip(function.summary)}")
    return [function for function, _ in found], lines


def _chosen(opening: Opening, names: Sequence[str]) -> Function:
    """Ask for one of the listed functions, by its number, or for any other by its name."""
    numbered = {str(number): name for number, name in enumerate(names, start=1)}
    while True:
        asked = input("\nWhich one? A number or a name> ").strip()
        try:
            return opening.find(numbered.get(asked, asked))
        except ValueError as exc:
            _say(f"  {exc}")


def _free_claim(opening: Opening, function: Function, name: str | None) -> str:
    """The id of the new claim; asks for a name when the first one is taken."""
    while True:
        try:
            return opening.claim_id(function, name or "main")
        except ValueError as exc:
            _say(f"\n{exc}")
            name = input("Its name, such as limit or large_a> ").strip()


def _cmd_start(args: argparse.Namespace) -> _Reply:
    """Write a first claim about one function, and the test that shows it."""
    config = _here(args)
    talk = not args.json and sys.stdin.isatty() and sys.stdout.isatty()
    try:
        opening = Opening.of(config)
        if args.function is None:
            listed, lines = _suggestions(opening)
            names = [function.symbol for function in listed]
            if not talk:
                lines += ["", f"next: ykn start {names[0]}"] if names else []
                return _Reply(ExitCode.OK, {"command": "start", "functions": names}, lines)
            _say("\n".join(lines))
            function = _chosen(opening, names)
        else:
            function = opening.find(args.function)
        values = _values_given(function, args.values or ())
        if talk:
            _say(f"\n{function.module}.{function.signature}   {function.path}:{function.line}")
            if function.summary:
                _say(f"  {_clip(function.summary)}")
            claim_id = _free_claim(opening, function, args.name_)
            answers = converse(
                function, input, _say, says=args.says, values=values, within=args.within
            )
            _say("")
        elif args.says is None:
            needed = "".join(
                f" --for {p.name}=..." for p in function.parameters if p.default is None
            )
            raise ValueError(
                "nobody is there to answer questions; give the answers as options: "
                f'ykn start {function.symbol} --says "..."{needed}'
            )
        else:
            claim_id = opening.claim_id(function, args.name_ or "main")
            answers = answered(function, args.says, values, args.within or WITHIN)
        made = draft(opening, function, answers, claim_id)
    except EOFError:
        raise _CommandError("stopped; nothing was written", kind="stopped") from None
    except ValueError as exc:
        raise _CommandError(str(exc), kind="cannot_start") from None
    ignored = _not_ignored(config.root)
    if not args.dry_run:
        try:
            for path, body in (
                (made.claim_path, made.claim_text),
                (made.test_path, made.test_text),
            ):
                target = config.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(body)
            if made.settings is not None:
                settings = config.source or config.root / CONFIG_FILE
                write_whole(settings.resolve(), made.settings.encode("utf-8"))
            _ignore(config.root, ignored)
        except OSError as exc:
            raise _CommandError(
                f"not everything could be written: {exc}",
                kind="unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    after = [
        f"write the expected values in {made.test_path}, where it says ...",
        "ykn test",
    ]
    would = "would write" if args.dry_run else "wrote"
    lines = [
        f"{would} {made.claim_path}   the claim",
        f"{would} {made.test_path}   its test, {made.cases} case{'s'[: made.cases != 1]}",
    ]
    if made.added:
        lines.append(f"{would} {', '.join(made.added)} in [tool.ykn] of {CONFIG_FILE}")
    if ignored:
        lines.append(f"{would} {', '.join(ignored)} in .gitignore")
    if args.dry_run:
        for path, body in ((made.claim_path, made.claim_text), (made.test_path, made.test_text)):
            lines += ["", f"--- {path}", *body.rstrip("\n").split("\n")]
    lines += ["", "next:", *(f"  {n}. {step}" for n, step in enumerate(after, start=1))]
    payload = {
        "command": "start",
        "dry_run": args.dry_run,
        "function": function.symbol,
        "claim_id": made.claim_id,
        "cases": made.cases,
        "files": {"claim": made.claim_path, "test": made.test_path},
        "settings": list(made.added),
        "ignored": ignored,
        "next": after,
    }
    return _Reply(ExitCode.OK, payload, lines, list(config.warnings))


def _cmd_test(args: argparse.Namespace) -> _Reply:
    """Run the marked tests of the project, record them and say what is shown."""
    config = _here(args)
    if config.source is None or not config.declared:
        raise _CommandError(
            f"{CONFIG_FILE} has no [tool.ykn]; 'ykn start' writes a first claim and its test",
            kind="not_configured",
        )
    if not has_pytest():
        raise _CommandError(
            "pytest runs the tests and is not installed here: python -m pip install pytest",
            kind="no_pytest",
            code=ExitCode.INCOMPLETE,
        )
    sys.stdout.flush()
    ran = run_marked(
        config.root,
        config.source,
        [import_root(config.root, root) for root in config.roots],
        MARKER,
        args.pytest,
        stdout=sys.stderr if args.json else None,
    )
    if ran == NONE_FOUND:
        raise _CommandError(
            "no test is marked with a claim; 'ykn start' writes a first claim and its test",
            kind="no_marked_test",
        )
    if ran not in (PASSED, FAILED):
        raise _CommandError(
            f"pytest did not finish (exit code {ran}): mend what it reports above",
            kind="pytest_failed",
            code=ExitCode.INCOMPLETE,
        )
    built = argparse.Namespace(config=args.config, root=None, output=None)
    if config.roots:
        _cmd_catalog_build(built)
    report, _ = _audit(argparse.Namespace(config=args.config, policy=None))
    against = [c for c in report.claims if c["support"] in ("contradicted", "review_required")]
    errors = [d for d in report.diagnostics if d.severity == "error" and d.code != "SE4004"]
    lines = ["", *progress(report.claims)]
    if errors:
        lines += ["", "Mistakes in the files:", *_some_of_each(errors)]
    lines += ["", "ykn graph    draws what rests on what"]
    support = Counter(claim["support"] for claim in report.claims)
    waiting = args.strict and support["unsupported"] > 0
    failed = ran == FAILED or bool(against) or bool(errors) or waiting
    payload = {
        "command": "test",
        "tests_failed": ran == FAILED,
        "support": dict(sorted(support.items())),
        "claims": [
            {k: c[k] for k in ("claim_id", "proposition", "support")} for c in report.claims
        ],
        "errors": [str(d) for d in errors],
    }
    code = ExitCode.POLICY_VIOLATION if failed else ExitCode.OK
    return _Reply(code, payload, lines, list(config.warnings))


#: Functions that a graph offers for a next claim.
_MOST_STARTS: Final = 5


def _project_name(config: ProjectConfig) -> str:
    try:
        text = (config.root / CONFIG_FILE).read_bytes().decode("utf-8")
        name = tomllib.loads(text).get("project", {}).get("name")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, AttributeError):
        name = None
    return name if isinstance(name, str) and name else config.root.resolve().name


def _about(graph: Graph, asked: str) -> list[str]:
    """The functions that a name means: one, or those of a class, a module or a package."""
    functions = graph.of.functions
    dotted = asked.removesuffix(".py").replace("/", ".")
    found = [n for n, f in functions.items() if asked == f.path or f"{n}.".startswith(f"{dotted}.")]
    if not found:  # the end of a name is enough: period, orbit.period, orbit
        found = [
            name
            for name, function in functions.items()
            if any(f".{end}".endswith(f".{dotted}") for end in (name, module_of_function(function)))
        ]
    if not found:
        modules = dict.fromkeys(map(module_of_function, functions.values()))
        near = alike(dotted, [*functions, *modules])
        hint = f"; did you mean {' or '.join(near)}?" if near else ""
        raise _CommandError(
            f"no computing function or module {asked!r} in the project{hint}", kind="unknown_name"
        )
    return found


def _cmd_graph(args: argparse.Namespace) -> _Reply:
    """What rests on what in a project, with what is shown of it (ADR-0044)."""
    root = Path(args.path)
    if not root.is_dir():
        raise _CommandError(f"not a directory: {root.as_posix()}", kind="bad_usage")
    target = None if args.output is None else Path(args.output)
    if target is not None and target.suffix not in (".html", ".svg"):
        raise _CommandError("--output ends in .html or .svg", kind="bad_usage")
    try:
        config = load_config(cwd=root)
        opening = Opening.of(config)
        claims = claims_by_function(run_audit(config)) if opening.claims else {}
    except (ConfigError, ValueError) as exc:
        raise _CommandError(str(exc), kind="bad_config") from None
    except (AuditIncomplete, OSError) as exc:
        raise _CommandError(str(exc), kind="inputs_unreadable", code=ExitCode.INCOMPLETE) from None
    progress = None if args.quiet or args.json else _elapsed_printer(_SLOW_SECONDS)
    project = read_project(root, roots=opening.config.roots, progress=progress)
    every = [function.symbol for function, _ in opening.suggested(project, most=None)]
    graph = Graph(_project_name(config), dependence(project, claims), claims, every)
    focus = [] if args.about is None else _about(graph, args.about)
    graph = graph.around(focus) if focus else graph
    graph = replace(graph, starts=graph.starts[:_MOST_STARTS])
    picture = drawn(graph, focus)
    lines = [f"{graph.title}: {summary(graph)}"]
    if target is not None:
        body = graph_page(graph, focus) if target.suffix == ".html" else graph_svg(graph, focus)
        try:
            write_whole(target, body.encode("utf-8"))
        except OSError as exc:
            raise _CommandError(
                f"the graph could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
        lines.append(f"wrote {target.as_posix()}")
    elif picture.nodes:
        what = "modules" if picture.grouped else "functions"
        lines += ["", f"What rests on what (below each of the {what}, what it rests on):"]
        lines += outline(picture)
    if target is None:
        if graph.starts:
            lines += ["", "Where to start: no claim yet, and the most rests on the first"]
            lines += [f"  {name}: {why_start(graph.of.functions[name])}" for name in graph.starts]
        lines.append("")
        if graph.starts:
            lines.append(f"next: ykn start {graph.starts[0]}")
        about = f" --about {args.about}" if args.about else ""
        lines.append(f"draw it: ykn graph{about} --output graph.html")
    payload = {
        "command": "graph",
        "title": graph.title,
        "output": args.output,
        "functions": rows(graph),
        "left_out": graph.of.left_out,
        "start": list(graph.starts),
    }
    return _Reply(ExitCode.OK, payload, lines, list(config.warnings))


def _doctor_step(
    name: str, handler: Any, namespace: argparse.Namespace
) -> tuple[ExitCode, dict[str, Any], list[str]]:
    try:
        reply: _Reply = handler(namespace)
    except _CommandError as exc:
        return exc.code, {"error": exc.kind, "message": exc.message}, list(exc.warnings)
    return reply.code, reply.payload, list(reply.warnings)


def _doctor_row(check: str, code: ExitCode, summary: str, fix: str | None) -> dict[str, Any]:
    status = "ok" if code is ExitCode.OK else "fail"
    return {
        "check": check,
        "status": status,
        "exit_code": int(code),
        "summary": summary,
        "next": None if code is ExitCode.OK else fix,
    }


def _shim_rows(config: ProjectConfig) -> list[dict[str, Any]]:
    names = {f"{m.split('.')[-1]}.py" for m in config.decorator_modules}
    try:
        inputs = collect_inputs(config)
    except ConfigError as exc:
        return [
            {
                "check": "shim copies",
                "status": "skipped",
                "exit_code": 0,
                "summary": str(exc),
                "next": None,
            }
        ]
    rows = []
    for source in inputs.sources:
        rel = PurePosixPath(str(source.path).replace("\\", "/"))
        if rel.name not in names or source.data is None:
            continue
        copy = classify_copy(rel.as_posix(), source.data)
        status = {"current": "ok", "outdated": "warn", "modified": "warn"}.get(copy.status, "fail")
        rows.append(
            {
                "check": f"shim copy {rel.as_posix()}",
                "status": status,
                "exit_code": int(ExitCode.POLICY_VIOLATION if status == "fail" else ExitCode.OK),
                "summary": f"{copy.status} (PROTOCOL_VERSION {copy.protocol_version!r})",
                "next": None if status == "ok" else copy.message,
            }
        )
    return rows


# --- theories (ADR-0045 to 0047) -------------------------------------------------------------

_MOST_THEORIES: Final = 200


def _study(path: str) -> Study:
    return Study(load(Path(path), Path(path).as_posix()))


def _project_theories(config: ProjectConfig) -> list[Path]:
    """The theory files that the settings name, as seen from here."""
    try:
        paths = [project_path(config.root, p) for p in config.theories]
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None
    here = Path.cwd()
    return _theory_files(
        [(p.relative_to(here) if p.is_relative_to(here) else p).as_posix() for p in paths]
    )


def _project_notes(config: ProjectConfig) -> str | None:
    """The directory of notes that the settings name."""
    if config.notes is None:
        return None
    try:
        return project_path(config.root, config.notes).as_posix()
    except ConfigError as exc:
        raise _CommandError(str(exc), kind="bad_config") from None


def _theories_check(config: ProjectConfig, paths: Sequence[Path], store: str | None) -> _Reply:
    """Whether theories stand, and whether notes and settings say the same as they do."""
    rows, lines, defects = list[dict[str, Any]](), list[str](), list[str]()
    notes: NoteStore | None = None
    for path in paths:
        try:
            study = _study(str(path))
            payload, said = check_theory(study)
        except (SchemaError, TooLarge) as exc:
            defects.append(exc.message if isinstance(exc, SchemaError) else f"{path}: {exc}")
            continue
        lines += said
        lost = without_condition([study], config.withdrawn_assumptions)
        lost = [row for row in lost if not row["holds"]]
        payload["withdrawn"] = lost
        payload["holds"] &= not lost
        lines += [
            f"  withdrawn: {row['result']} needs {', '.join(row['needs'])}, which the settings "
            "no longer hold"
            for row in lost
        ]
        if has_notes(study):
            if store is None:
                lines.append("  it names notes that were not looked at: give --store DIR")
            else:
                notes = _valid_store(store)[1] if notes is None else notes
                findings = against_notes(study, notes)
                payload["notes"] = [asdict(finding) for finding in findings]
                payload["holds"] &= not any(finding.wrong for finding in findings)
                lines += [
                    f"  {'notes differ' if f.wrong else 'notes'}: {f.name}: {f.text}"
                    for f in findings
                ]
        rows.append(payload)
    lines += [f"error: {text}" for text in defects]
    code = ExitCode.OK if all(row["holds"] for row in rows) else ExitCode.POLICY_VIOLATION
    code = ExitCode.USAGE_ERROR if defects else code
    return _Reply(code, {"theories": rows, "defects": defects}, lines)


@contextmanager
def _asked_well() -> Iterator[None]:
    """A theory that cannot be read, or a name that is not in it, is an answer, not a crash."""
    try:
        yield
    except SchemaError as exc:
        raise _CommandError(exc.message, kind="bad_theory") from None
    except TooLarge as exc:
        raise _CommandError(
            f"the question is too large: {exc}", kind="too_large", code=ExitCode.INCOMPLETE
        ) from None


def _theory_files(paths: Sequence[str]) -> list[Path]:
    """The theory files among the paths, and those below the directories among them."""
    out: list[Path] = []
    for text in paths:
        path = Path(text)
        if path.is_dir():
            hidden = (p for p in path.rglob(f"*{SUFFIX}") if ".git" not in p.parts)
            found = sorted(islice(hidden, _MOST_THEORIES + 1))
            if not found:
                raise _CommandError(f"no *{SUFFIX} file below {text}", kind="bad_usage")
            out += found
        else:
            out.append(path)
    if len(out) > _MOST_THEORIES:
        raise _CommandError(f"more than {_MOST_THEORIES} theories", kind="bad_usage")
    return list(dict.fromkeys(out))


def _written(target: str, text: str, what: str) -> str:
    try:
        write_whole(Path(target), text.encode("utf-8"))
    except OSError as exc:
        raise _CommandError(
            f"{what} could not be written: {exc}",
            kind="report_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    return f"wrote {Path(target).as_posix()}"


def _cmd_theory_new(args: argparse.Namespace) -> _Reply:
    """A first theory to change into one's own."""
    path = Path(args.path)
    if not path.name.endswith(SUFFIX):
        path = path.with_name(path.name + SUFFIX)
    if path.exists():
        raise _CommandError(f"{path.as_posix()} exists already", kind="bad_usage")
    line = _written(str(path), STARTER, "the theory")
    lines = [line, f"Next: change it, then run: ykn theory check {path.as_posix()}"]
    return _Reply(ExitCode.OK, {"command": "theory new", "path": path.as_posix()}, lines)


def _cmd_theory_check(args: argparse.Namespace) -> _Reply:
    """Whether the theories stand (exit code 1 when one of them does not)."""
    config = _config(args)
    paths = _theory_files(args.paths) if args.paths else _project_theories(config)
    store = args.store or _project_notes(config)
    reply = _theories_check(config, paths or _theory_files(["."]), store)
    reply.payload = {"command": "theory check", **reply.payload}
    return reply


def _cmd_theory_needs(args: argparse.Namespace) -> _Reply:
    with _asked_well():
        study = _study(args.path)
        payload, lines = what_it_needs(study, study.ask(args.result))
    return _Reply(ExitCode.OK, {"command": "theory needs", **payload}, lines)


def _cmd_theory_missing(args: argparse.Namespace) -> _Reply:
    with _asked_well():
        study = _study(args.path)
        payload, lines = find_missing(study, study.ask(args.result), args.without, args.most)
    return _Reply(ExitCode.OK, {"command": "theory missing", **payload}, lines)


def _cmd_theory_laws(args: argparse.Namespace) -> _Reply:
    with _asked_well():
        study = _study(args.path)
        payload, lines = find_laws(study, args.among, args.without, args.with_, args.most)
    return _Reply(ExitCode.OK, {"command": "theory laws", **payload}, lines)


def _cmd_theory_constant(args: argparse.Namespace) -> _Reply:
    with _asked_well():
        study = _study(args.path)
        payload, lines = constant_quantities(study, args.of, args.degree, args.without, args.with_)
    return _Reply(ExitCode.OK, {"command": "theory constant", **payload}, lines)


def _cmd_theory_lean(args: argparse.Namespace) -> _Reply:
    """The derivations as Lean theorems (Lean itself is not run)."""
    with _asked_well():
        text, payload = lean_file([_study(str(path)) for path in _theory_files(args.paths)])
    lines = [text.rstrip()]
    if args.output is not None:
        lines = [_written(args.output, text, "the theorems")]
        lines.append(f"{len(payload['theorems'])} theorem(s); check them with: lean {args.output}")
        lines += [f"  left out: {name}: {why}" for name, why in payload["left_out"].items()]
    return _Reply(ExitCode.OK, {"command": "theory lean", **payload, "text": text}, lines)


def _cmd_theory_page(args: argparse.Namespace) -> _Reply:
    target = args.output or Path(args.path).name.removesuffix(SUFFIX) + ".html"
    if args.output is None and os.path.lexists(target):  # nobody said that it may go
        raise _CommandError(
            f"{target} exists already; to write over it: --output {target}", kind="bad_usage"
        )
    with _asked_well():
        line = _written(target, theory_page(_study(args.path)), "the page")
    return _Reply(ExitCode.OK, {"command": "theory page", "path": target}, [line])


def _cmd_doctor(args: argparse.Namespace) -> _Reply:
    """Run every configured offline check once and say what to do next."""
    config = _config(args)
    rows: list[dict[str, Any]] = []
    warnings = list(config.warnings)
    if not config.declared:
        rows.append(
            {
                "check": "configuration",
                "status": "fail",
                "exit_code": int(ExitCode.USAGE_ERROR),
                "summary": "no [tool.ykn] table in pyproject.toml",
                "next": "ykn start (a first claim and the settings; ykn init: the settings)",
            }
        )
    else:
        rows.append(
            {
                "check": "configuration",
                "status": "ok",
                "exit_code": 0,
                "summary": config.source.as_posix() if config.source else "",
                "next": None,
            }
        )
        base = {"config": args.config, "json": True}
        if config.references or config.sidecars or config.notes or config.theories:
            code, body, warns = _doctor_step(
                "offline checks",
                _cmd_check,
                argparse.Namespace(**base, offline=True, policy=None, store=None),
            )
            warnings += warns
            cites, notes = body.get("citations") or {}, body.get("notes") or {}
            summary = body.get("message") or (
                f"{notes.get('notes', 0)} note(s), {len(notes.get('defects', []))} defect(s); "
                f"{cites.get('errors', 0)} citation error(s)"
            )
            what = "notes and citations"
            if theories := body.get("theories"):
                standing = [row["holds"] for row in theories["theories"]]
                what = "notes, citations and theories"
                summary += (
                    f"; {sum(standing)} of {len(standing) + len(theories['defects'])} "
                    "theories stand"
                )
            rows.append(_doctor_row(what, code, summary, "ykn check --offline"))
        if config.roots:
            code, body, warns = _doctor_step(
                "catalog",
                _cmd_catalog_check,
                argparse.Namespace(**base, catalog=None, root=None, digest=None),
            )
            warnings += warns
            summary = body.get("message") or ("fresh" if body.get("fresh") else "stale")
            fix = (
                "ykn catalog build"
                if body.get("error") in (None, "catalog_not_found")
                else ("ykn catalog check")
            )
            rows.append(_doctor_row("catalog", code, summary, fix))
            rows += _shim_rows(config)
        code, body, warns = _doctor_step(
            "evidence", _cmd_evidence_audit, argparse.Namespace(**base, policy=None, output=None)
        )
        warnings += warns
        counts = body.get("summary") or {}
        codes = Counter(
            d.get("code") for d in body.get("diagnostics", []) if d.get("severity") == "error"
        )
        top = ", ".join(f"{c} x{n}" for c, n in codes.most_common(3))
        shown = (counts.get("support") or {}).get("supported", 0)
        summary = body.get("message") or (
            f"{counts.get('claims', 0)} claim(s), {shown} shown, {counts.get('errors', 0)} "
            f"error(s) under {body.get('policy')}" + (f" ({top})" if top else "")
        )
        fix = "ykn evidence audit"
        if codes and codes.most_common(1)[0][0] == "SE3003":
            fix = (
                "mark each public function @scientific_method or @infrastructure, or narrow "
                "[tool.ykn] roots to the packages already classified (adoption/01_migration.md)"
            )
        rows.append(_doctor_row("evidence", code, summary, fix))
        if code is ExitCode.OK and counts.get("claims") == 0:  # nothing was looked at
            rows[-1].update(status="warn", summary="no claim yet", next="ykn start")
    worst = max(rows, key=lambda r: _DOCTOR_RANK[r["status"]])
    code = _worst(ExitCode(r["exit_code"]) for r in rows if r["status"] == "fail")
    lines = [
        f"{r['status']:>7}  {r['check']}: {r['summary']}"
        + (f"\n         next: {r['next']}" if r["next"] else "")
        for r in rows
    ]
    lines.append(
        "all checks pass"
        if worst["status"] == "ok"
        else f"{sum(r['status'] == 'fail' for r in rows)} failing, "
        f"{sum(r['status'] == 'warn' for r in rows)} warning(s)"
    )
    return _Reply(code, {"command": "doctor", "checks": rows}, lines, warnings)


def _say(text: object, stream: TextIO | None = None) -> None:
    """Print for a reader; the text may hold anything that the project holds."""
    print(visible(str(text)), file=stream)


@contextmanager
def _while_read() -> Iterator[None]:
    """Write to standard output for as long as somebody reads it.

    ``ykn ... | head`` closes the pipe before all is written. What was asked for is done by then:
    that is no error of the command, and its exit code stays.
    """
    try:
        yield
        sys.stdout.flush()
    except OSError as exc:
        if exc.errno not in (errno.EPIPE, errno.EINVAL):  # the second one is said on Windows
            raise
        with suppress(OSError, ValueError):  # Python writes what is left when it ends
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def _run(args: argparse.Namespace) -> int:
    """Run a command, print human or JSON output and return the exit code."""
    try:
        reply: _Reply = args.handler(args)
    except _CommandError as exc:
        with _while_read():
            _say_error(args, exc)
        return int(exc.code)
    with _while_read():
        if args.json:
            emit_json(
                reply.payload,
                warnings=reply.warnings,
                truncated=reply.next_cursor is not None,
                next_cursor=reply.next_cursor,
                catalog_digest=reply.catalog_digest,
            )
        else:
            for warning in reply.warnings:
                _say(f"warning: {warning}", sys.stderr)
            _say("\n".join(reply.lines))
    return int(reply.code)


def _say_error(args: argparse.Namespace, exc: _CommandError) -> None:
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
            _say(defect, sys.stderr)
        for diagnostic in exc.diagnostics:
            _say(diagnostic, sys.stderr)
        _say(f"ykn {args.name}: error: {exc.message}", sys.stderr)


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


def _listed(text: str) -> tuple[str, ...]:
    out = tuple(part.strip() for part in text.split(",") if part.strip())
    if not out:
        raise argparse.ArgumentTypeError("names with commas between them")
    return out


def _count(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,3}", text) is None or int(text) < 1:
        raise argparse.ArgumentTypeError("a number from 1 to 999")
    return int(text)


def _degree(text: str) -> int:
    if text not in tuple("123456"):
        raise argparse.ArgumentTypeError("a number from 1 to 6")
    return int(text)


_FIRST_STEPS: Final = """\
first steps:
  ykn start    write a first claim about one function, and the test that shows it
  ykn test     run the tests of the claims and say what is shown
  ykn graph    draw what rests on what
  ykn scan     look over a repository; needs no settings"""


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser with every subcommand registered."""
    parser = argparse.ArgumentParser(
        prog="ykn",
        description="YKN keeps what has been shown about the results of your code: each claim, "
        "the cases it\nholds for, and the tests, sources and notes that it rests on.\n\n"
        + _FIRST_STEPS,
        epilog="For the optional Rust workspace run 'ykn memory --help' (ykn-workspace wheel).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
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

    def catalog_option(sub: argparse.ArgumentParser, what: str) -> None:
        sub.add_argument(
            "--catalog",
            default=None,
            metavar="FILE",
            help=f"{what} (default: [tool.ykn] catalog, else {DEFAULT_CATALOG})",
        )

    def config_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")

    def as_of_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--as-of",
            type=_moment,
            default=None,
            metavar="DATE",
            help="judge monitoring as of this ISO date: a monitor study that ended before it "
            "is stale (the clock is never read; ADR-0027)",
        )

    def head_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--expect-head",
            type=_head,
            action="append",
            default=None,
            metavar="DIGEST",
            help="a head of the evidence log kept outside it ('ykn evidence checkpoint' prints "
            "it); the log must still have it (repeatable; ADR-0028)",
        )

    def rebuild_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--no-rebuild-check",
            action="store_true",
            help="skip rebuilding the catalog from the sources to compare digests "
            "(faster on large trees; a hand-edited catalog with a recomputed digest "
            "is then not noticed)",
        )

    def plain(sub: argparse.ArgumentParser, name: str, handler: Any) -> None:
        sub.add_argument("--json", action="store_true", help="print one JSON response")
        sub.set_defaults(handler=handler, name=name)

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
    text = "show a note, its standing and the reasons"
    sub = commands.add_parser("show", help=text, description=text)
    sub.add_argument("id", metavar="ID[@REV]")
    catalog_option(sub, "code catalog for the method_id link")
    common(sub, "show", _cmd_show)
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
    catalog_option(sub, "code catalog checked for --method-id")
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

    text = "the static code catalog (never imports project code)"
    group = commands.add_parser("catalog", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "scan the configured roots and write the catalog (not tracked in Git, ADR-0003)"
    sub = actions.add_parser("build", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--root", action="append", default=None, metavar="DIR", help="scan this root (repeatable)"
    )
    sub.add_argument(
        "--output",
        default=None,
        metavar="FILE",
        help=f"catalog file (default: [tool.ykn] catalog, else {DEFAULT_CATALOG})",
    )
    plain(sub, "catalog build", _cmd_catalog_build)
    text = "check that the catalog matches the working tree (1 when stale, SE3006)"
    sub = actions.add_parser("check", help=text, description=text)
    config_option(sub)
    catalog_option(sub, "catalog file")
    sub.add_argument(
        "--root", action="append", default=None, metavar="DIR", help="scan this root (repeatable)"
    )
    sub.add_argument(
        "--digest", default=None, metavar="SHA256", help="compare with this digest, not a file"
    )
    plain(sub, "catalog check", _cmd_catalog_check)

    text = "evidence records and the audit of claims against them"
    group = commands.add_parser("evidence", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "derive claim support from the evidence log and apply a policy (offline)"
    sub = actions.add_parser("audit", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )
    as_of_option(sub)
    head_option(sub)
    sub.add_argument(
        "--output", default=None, metavar="FILE", help="also write the report to FILE as JSON"
    )
    plain(sub, "evidence audit", _cmd_evidence_audit)
    text = "list the events of the evidence log, so that one deleted later is missed"
    sub = actions.add_parser("checkpoint", help=text, description=text)
    config_option(sub)
    plain(sub, "evidence checkpoint", _cmd_evidence_checkpoint)
    text = "withdraw a record with a reason; the record, its artifact and the reason stay"
    sub = actions.add_parser("revoke", help=text, description=text)
    sub.add_argument("id", metavar="EV-ID", help="the evidence id, as the audit reports it")
    sub.add_argument("--reason", required=True, metavar="TEXT", help="kept in the log")
    sub.add_argument(
        "--source", default="ykn evidence revoke", metavar="TEXT", help="who or what withdraws it"
    )
    config_option(sub)
    plain(sub, "evidence revoke", _cmd_evidence_revoke)

    text = "which scenarios of each claim's target scope some evidence record covers"
    group = commands.add_parser("verification", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    for name, help_text, handler in (
        (
            "coverage",
            "scenarios of each claim's target scope and the evidence form covering each",
            _cmd_verification_coverage,
        ),
        (
            "gaps",
            "evidence gaps: uncovered, unknown and contradicted scenarios",
            _cmd_verification_gaps,
        ),
        (
            "matrix",
            "one row per claim: scenarios by status and covering forms",
            _cmd_verification_matrix,
        ),
        (
            "explain",
            "why each record does or does not cover a scenario of one claim",
            _cmd_verification_explain,
        ),
        (
            "plan",
            "steps that would close the evidence gaps, cheapest first",
            _cmd_verification_plan,
        ),
        (
            "graph",
            "methods, claims, scenarios and records with typed edges",
            _cmd_verification_graph,
        ),
        (
            "assumptions",
            "what each claim's support rests on, and what is left without an assumption",
            _cmd_verification_assumptions,
        ),
    ):
        sub = actions.add_parser(name, help=help_text, description=help_text)
        config_option(sub)
        sub.add_argument(
            "--policy",
            choices=POLICIES,
            default=None,
            help="development or release (default: [tool.ykn] policy, else development)",
        )
        as_of_option(sub)
        head_option(sub)
        sub.add_argument(
            "--claim",
            default=None,
            required=name == "explain",
            metavar="ID",
            help="this claim" if name == "explain" else "only this claim",
        )
        if name == "explain":
            sub.add_argument(
                "--at",
                type=_at,
                action="append",
                metavar="NAME=VALUE",
                help="the scenario with this value (repeatable; default: those not covered)",
            )
        if name == "graph":
            sub.add_argument("--dot", action="store_true", help="print Graphviz DOT")
        if name == "assumptions":
            sub.add_argument(
                "--without",
                action="append",
                metavar="NAME",
                help="a shared dependency or a condition id that no longer holds (repeatable)",
            )
        if name == "coverage":
            sub.add_argument("--all", action="store_true", help="also list covered scenarios")
        plain(sub, f"verification {name}", handler)

    text = "do supported component claims give the claim about the whole? exit 0 if all hold"
    sub = actions.add_parser("compositions", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )
    as_of_option(sub)
    head_option(sub)
    sub.add_argument("--composition", default=None, metavar="ID", help="only this one")
    plain(sub, "verification compositions", _cmd_verification_compositions)

    text = "write pytest skeletons for the evidence gaps; each is skipped until it is written"
    sub = actions.add_parser("compile", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )
    as_of_option(sub)
    head_option(sub)
    sub.add_argument("--claim", default=None, metavar="ID", help="only this claim")
    sub.add_argument(
        "--output", default=None, metavar="FILE", help="write a new test file instead of printing"
    )
    plain(sub, "verification compile", _cmd_verification_compile)

    text = "the argument for a claim and what speaks against it, as an assurance case (GSN)"
    sub = actions.add_parser("case", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )
    as_of_option(sub)
    head_option(sub)
    sub.add_argument(
        "--about",
        action="append",
        metavar="ID",
        help="this claim or composition (repeatable; default: all of them)",
    )
    sub.add_argument(
        "--output",
        default=None,
        metavar="FILE",
        help="write FILE.html (a page for people), FILE.md, FILE.json or FILE.gsn.yaml (for "
        "gsn2x) instead of printing",
    )
    plain(sub, "verification case", _cmd_verification_case)

    text = (
        "may these claims be stated as established, here or at all? "
        "exit 0 if yes, 1 if not (a gate before an answer)"
    )
    sub = actions.add_parser("assertable", help=text, description=text)
    config_option(sub)
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )
    as_of_option(sub)
    head_option(sub)
    sub.add_argument("--claim", required=True, action="append", metavar="ID", help="repeatable")
    sub.add_argument(
        "--at",
        type=_at,
        action="append",
        metavar="NAME=VALUE",
        help="the case the answer is about (repeatable; default: the whole target)",
    )
    sub.add_argument(
        "--require",
        action="append",
        choices=ASSURANCE_DIMENSIONS,
        metavar="DIMENSION",
        help="an assurance dimension that must be full and current over the target "
        "(repeatable; ADR-0021)",
    )
    plain(sub, "verification assertable", _cmd_verification_assertable)

    text = "would the tests notice a wrong formula? mutate the method and run them (in a copy)"
    sub = actions.add_parser("adequacy", help=text, description=text)
    config_option(sub)
    sub.add_argument("--method", required=True, metavar="ID", help="the catalog method to mutate")
    sub.add_argument(
        "--operators",
        nargs="+",
        choices=MUTATION_OPERATORS,
        default=None,
        help="mutation operators (default: all)",
    )
    sub.add_argument(
        "--max-mutants", type=int, default=50, metavar="N", help="at most N mutants (default 50)"
    )
    sub.add_argument(
        "--timeout", type=float, default=300.0, metavar="S", help="seconds per test run (300)"
    )
    sub.add_argument(
        "--sensitivity",
        action="store_true",
        help="for a surviving float constant, rerun with 1%% and 10%% changes: how large a "
        "coefficient error do the tests notice? (up to two more runs per survivor)",
    )
    sub.add_argument(
        "test_command", nargs=argparse.REMAINDER, help="-- then the test command to run"
    )
    plain(sub, "verification adequacy", _cmd_verification_adequacy)

    text = "method discovery over the catalog (a match class is not evidence)"
    group = commands.add_parser("method", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "candidate methods for an operation, compatible first; unknown is never compatible"
    sub = actions.add_parser("find", help=text, description=text)
    sub.add_argument("--operation", type=_operation, required=True, metavar="OP")
    sub.add_argument(
        "--require",
        type=_require,
        action="append",
        metavar="NAME=VALUE",
        help="required capability, such as positive_weights=true (repeatable)",
    )
    sub.add_argument(
        "--known",
        type=_known,
        action="append",
        metavar="COND=CHECK[:REASON]",
        help="known condition result, such as C.covariance_psd=pass (repeatable)",
    )
    sub.add_argument("--include-conditional", action="store_true", help="also list conditional")
    sub.add_argument("--include-incompatible", action="store_true", help="also list incompatible")
    sub.add_argument(
        "--limit",
        type=_find_limit,
        default=FIND_DEFAULT_LIMIT,
        help=f"matches per page, 1 to {FIND_MAX_LIMIT} (default: {FIND_DEFAULT_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method find", _cmd_method_find)
    text = (
        "catalogued methods and uncatalogued functions matching words, ranked together "
        "(a match is text, not evidence)"
    )
    sub = actions.add_parser("search", help=text, description=text)
    sub.add_argument("query", nargs="+", metavar="WORD", help="words, identifiers or both")
    sub.add_argument(
        "--limit",
        type=_search_limit,
        default=SEARCH_DEFAULT_RESULTS,
        help=f"matches, 1 to {SEARCH_MAX_RESULTS} (default: {SEARCH_DEFAULT_RESULTS})",
    )
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method search", _cmd_method_search)
    text = "one method's contract, section by section"
    sub = actions.add_parser("show", help=text, description=text)
    sub.add_argument("id", metavar="METHOD_ID")
    sub.add_argument(
        "--detail",
        default="summary",
        metavar="SECTIONS",
        help=f"comma-separated, from: {', '.join(SECTIONS)} (default: summary)",
    )
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method show", _cmd_method_show)
    text = "differences between two methods' contracts (no ranking)"
    sub = actions.add_parser("compare", help=text, description=text)
    sub.add_argument("a", metavar="METHOD_ID")
    sub.add_argument("b", metavar="METHOD_ID")
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method compare", _cmd_method_compare)

    text = (
        "questions about the unknown conditions of one method or of an operation's "
        "candidates; a known condition is never asked again"
    )
    sub = actions.add_parser("questions", help=text, description=text)
    sub.add_argument("id", metavar="METHOD_ID", nargs="?", default=None)
    sub.add_argument("--operation", type=_operation, default=None, metavar="OP")
    sub.add_argument(
        "--known",
        default=None,
        metavar="FILE",
        help="JSON object of known conditions (COND -> check or {check, reason}), or a task "
        "contract with a 'known' member",
    )
    sub.add_argument(
        "--require",
        type=_require,
        action="append",
        metavar="NAME=VALUE",
        help="required capability (repeatable)",
    )
    sub.add_argument(
        "--limit",
        type=_find_limit,
        default=DEFAULT_QUESTION_LIMIT,
        help=f"questions per page, 1 to {FIND_MAX_LIMIT} (default: {DEFAULT_QUESTION_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    catalog_option(sub, "catalog file")
    config_option(sub)
    plain(sub, "method questions", _cmd_method_questions)

    def known_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--known",
            default=None,
            metavar="FILE",
            help="JSON object of known conditions (COND -> check or {check, reason})",
        )

    text = "the conditions one or more methods rest on, joined by condition id (not evidence)"
    sub = actions.add_parser("assumptions", help=text, description=text)
    sub.add_argument("ids", metavar="METHOD_ID", nargs="+")
    known_option(sub)
    sub.add_argument(
        "--rules",
        default=None,
        metavar="FILE",
        help="JSON rules between conditions (implies, excludes); stated, not evidence",
    )
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method assumptions", _cmd_method_assumptions)
    text = "methods of the same operation that do not rest on one condition"
    sub = actions.add_parser("alternatives", help=text, description=text)
    sub.add_argument("id", metavar="METHOD_ID")
    sub.add_argument("--without", required=True, metavar="COND", help="condition to drop")
    known_option(sub)
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method alternatives", _cmd_method_alternatives)
    text = "whether the outputs of one method can feed the inputs of another (as declared)"
    sub = actions.add_parser("compose", help=text, description=text)
    sub.add_argument("a", metavar="METHOD_ID")
    sub.add_argument("b", metavar="METHOD_ID")
    catalog_option(sub, "catalog file")
    config_option(sub)
    rebuild_option(sub)
    plain(sub, "method compose", _cmd_method_compose)

    text = "hand-written workflow templates and their deterministic plans (nothing is run)"
    group = commands.add_parser("workflow", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "the packaged workflow templates"
    sub = actions.add_parser("list", help=text, description=text)
    sub.add_argument(
        "--limit",
        type=_template_limit,
        default=FIND_DEFAULT_LIMIT,
        help=f"templates per page, 1 to {FIND_MAX_LIMIT} (default: {FIND_DEFAULT_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    plain(sub, "workflow list", _cmd_workflow_list)
    text = "one workflow template"
    sub = actions.add_parser("show", help=text, description=text)
    sub.add_argument("id", metavar="TEMPLATE_ID")
    plain(sub, "workflow show", _cmd_workflow_show)
    text = (
        "candidate methods per step and the assessment nodes; incompatible gates block the "
        "plan; no step is run"
    )
    sub = actions.add_parser("plan", help=text, description=text)
    sub.add_argument("id", metavar="TEMPLATE_ID")
    sub.add_argument("--known", default=None, metavar="FILE", help="known conditions (JSON)")
    sub.add_argument(
        "--candidates",
        type=_template_limit,
        default=DEFAULT_CANDIDATES_PER_STEP,
        help=f"candidates per step, 1 to {FIND_MAX_LIMIT} (default: {DEFAULT_CANDIDATES_PER_STEP})",
    )
    catalog_option(sub, "catalog file")
    config_option(sub)
    plain(sub, "workflow plan", _cmd_workflow_plan)

    text = (
        "write the read-only export package (manifest, JSON, BibTeX, Markdown audit report, "
        "W3C PROV-O and RO-Crate metadata); PROV and RO-Crate are labelled partial"
    )
    sub = commands.add_parser("export", help=text, description=text)
    sub.add_argument(
        "--format",
        action="append",
        metavar="FORMAT",
        help=f"one of {', '.join(FORMATS)} (repeatable or comma-separated; default: all)",
    )
    sub.add_argument(
        "--output", default="run-evidence", metavar="DIR", help="new or empty directory"
    )
    sub.add_argument("--profile", choices=("public", "private"), default="public")
    sub.add_argument("--policy", choices=POLICIES, default=None, help="override [tool.ykn] policy")
    sub.add_argument("--run", action="append", metavar="RUN", help="export only this run")
    sub.add_argument(
        "--reference", action="append", metavar="ID", help="put this reference in references.bib"
    )
    sub.add_argument(
        "--all-references", action="store_true", help="put every store record in references.bib"
    )
    sub.add_argument(
        "--generated-at",
        type=_timestamp,
        default=None,
        metavar="TIME",
        help="generation time (default: SOURCE_DATE_EPOCH, else now), such as 2026-12-11T00:00:00Z",
    )
    sub.add_argument("--purpose", default=None, metavar="TEXT", help="intended use, for audit.md")
    config_option(sub)
    plain(sub, "export", _cmd_export)

    text = "recorded runs of a ScientificSession: summary and output lineage (offline)"
    group = commands.add_parser("trace", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")

    def runs_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("run", metavar="RUN", help="a RUN-... id in the runs directory, or a path")
        sub.add_argument(
            "--runs",
            default=None,
            metavar="DIR",
            help=f"runs directory (default: [tool.ykn] runs, else {DEFAULT_RUNS})",
        )
        config_option(sub)

    text = (
        "did each output change between two runs of the same workflow? "
        "(bit-identical digests; recorded inputs only)"
    )
    sub = actions.add_parser("diff", help=text, description=text)
    runs_option(sub)
    sub.add_argument("after", metavar="AFTER", help="the run after the change (id or path)")
    sub.add_argument(
        "--repeat",
        default=None,
        metavar="RUN",
        help="a second run of the unchanged code; outputs differing from RUN are nondeterministic",
    )
    sub.add_argument("--all", action="store_true", help="list unchanged outputs too")
    plain(sub, "trace diff", _cmd_trace_diff)
    text = "status, counts, outputs and executed methods of one run"
    sub = actions.add_parser("show", help=text, description=text)
    runs_option(sub)
    plain(sub, "trace show", _cmd_trace_show)
    text = (
        "the methods and sources one output rests on, with the completeness label "
        "(exit 3 when the trace is incomplete)"
    )
    sub = actions.add_parser("lineage", help=text, description=text)
    runs_option(sub)
    sub.add_argument("output", metavar="OUTPUT", nargs="?", default=None, help="output name")
    sub.add_argument(
        "--scope",
        choices=LINEAGE_SCOPES,
        default="output_lineage",
        help="output_lineage (default) or executed (the call-level baseline; no OUTPUT)",
    )
    plain(sub, "trace lineage", _cmd_trace_lineage)
    text = (
        "the declared conditions one output rests on, through the methods of its lineage "
        "(exit 3 when the trace is incomplete)"
    )
    sub = actions.add_parser("assumptions", help=text, description=text)
    runs_option(sub)
    sub.add_argument("output", metavar="OUTPUT", help="output name")
    sub.add_argument(
        "--known", default=None, metavar="FILE", help="JSON object of known conditions"
    )
    sub.add_argument("--rules", default=None, metavar="FILE", help="JSON rules between conditions")
    sub.add_argument("--catalog", default=None, metavar="FILE", help="catalog file")
    sub.add_argument("--no-rebuild-check", action="store_true", help="skip the rebuild comparison")
    plain(sub, "trace assumptions", _cmd_trace_assumptions)

    text = (
        "survey a repository with no configuration: public functions, references and "
        "equations in docstrings, test reach, duplicates, wide-effect helpers (unreviewed)"
    )
    sub = commands.add_parser("scan", help=text, description=text)
    sub.add_argument("path", nargs="?", default=".", metavar="DIR", help="repository directory")
    sub.add_argument("--output", metavar="FILE", default=None, help="also write the JSON report")
    sub.add_argument(
        "--limit", type=int, default=5, metavar="N", help="items shown per finding kind"
    )
    sub.add_argument("--quiet", action="store_true", help="no progress lines on stderr")
    plain(sub, "scan", _cmd_scan)

    text = "set up [tool.ykn], a note store and .gitignore lines in a project (once)"
    sub = commands.add_parser("init", help=text, description=text)
    sub.add_argument("path", nargs="?", default=".", metavar="DIR", help="project directory")
    sub.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    plain(sub, "init", _cmd_init)

    text = "write a first claim about one function and the test that shows it; asks what it needs"
    sub = commands.add_parser("start", help=text, description=text)
    sub.add_argument(
        "function",
        nargs="?",
        default=None,
        metavar="FUNCTION",
        help="its name: period, orbit.period or src/mylib/orbit.py:period (without it: ideas)",
    )
    sub.add_argument("--says", default=None, metavar="TEXT", help="what is true of its result")
    sub.add_argument(
        "--for",
        action="append",
        dest="values",
        metavar="INPUT=VALUES",
        help="the values to show it for, such as a=7000,42164 (once for each input)",
    )
    sub.add_argument(
        "--within", default=None, metavar="TOLERANCE", help=f"relative (default: {WITHIN})"
    )
    sub.add_argument(
        "--name", default=None, dest="name_", metavar="NAME", help="of the claim (default: main)"
    )
    sub.add_argument("--dry-run", action="store_true", help="show the files; write nothing")
    config_option(sub)
    plain(sub, "start", _cmd_start)

    text = "run the tests that are marked with a claim, record them and say what is shown"
    sub = commands.add_parser("test", help=text, description=text)
    sub.add_argument("pytest", nargs="*", metavar="PYTEST_ARG", help="for pytest, after --")
    sub.add_argument(
        "--strict", action="store_true", help="exit with 1 also when a claim is not shown yet"
    )
    config_option(sub)
    plain(sub, "test", _cmd_test)

    text = "draw what rests on what in a project, and what is shown of it; needs no settings"
    sub = commands.add_parser("graph", help=text, description=text)
    sub.add_argument("path", nargs="?", default=".", metavar="DIR", help="project directory")
    sub.add_argument(
        "--about",
        default=None,
        metavar="NAME",
        help="only what this function or module rests on, and what rests on it",
    )
    sub.add_argument(
        "--output",
        default=None,
        metavar="FILE",
        help="write a page (.html) or the picture alone (.svg); without it: text",
    )
    sub.add_argument("--quiet", action="store_true", help="no progress lines on stderr")
    plain(sub, "graph", _cmd_graph)

    text = "theories: which assumptions a result needs, what follows and what is missing"
    group = commands.add_parser("theory", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")

    def without_option(sub: argparse.ArgumentParser, others: bool = False) -> None:
        sub.add_argument(
            "--without",
            action="append",
            default=[],
            metavar="NAME",
            help="leave this assumption out (repeatable)",
        )
        if others:
            sub.add_argument(
                "--with",
                dest="with_",
                action="append",
                default=[],
                metavar="NAME",
                help="make this other choice for the assumption it stands in for (repeatable)",
            )

    file_help = f"theory file (*{SUFFIX})"
    text = "write a small theory to start from"
    sub = actions.add_parser("new", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=f"the new file; {SUFFIX} is added")
    plain(sub, "theory new", _cmd_theory_new)
    text = "whether units fit, the assumptions can all hold, and every result follows from them"
    sub = actions.add_parser("check", help=text, description=text)
    sub.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="theory files or directories (default: those of [tool.ykn], or here)",
    )
    sub.add_argument("--store", default=None, metavar="DIR", help="the notes that they name")
    sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")
    plain(sub, "theory check", _cmd_theory_check)
    text = "what a result needs: the part of every assumption, and what happens without it"
    sub = actions.add_parser("needs", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("result", metavar="RESULT", help="a result of the file, or any formula")
    plain(sub, "theory needs", _cmd_theory_needs)
    text = "what would make a result follow that does not"
    sub = actions.add_parser("missing", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("result", metavar="RESULT", help="a result of the file, or any formula")
    without_option(sub)
    sub.add_argument("--most", type=_count, default=8, metavar="N", help="most equations offered")
    plain(sub, "theory missing", _cmd_theory_missing)
    text = "every law that the assumptions give between some quantities"
    sub = actions.add_parser("laws", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument(
        "--among",
        type=_listed,
        default=(),
        metavar="A,B,C",
        help="the quantities (default: those marked measured = true)",
    )
    without_option(sub, others=True)
    sub.add_argument("--most", type=_count, default=40, metavar="N", help="most laws listed")
    plain(sub, "theory laws", _cmd_theory_laws)
    text = "what stays constant while everything moves, among sums of products"
    sub = actions.add_parser("constant", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument(
        "--of",
        type=_listed,
        default=(),
        metavar="A,B,1/C",
        help="what the products are made of, like x,y',1/r,log(m/m0) (default: the state, what is "
        "divided by, constants, but no functions)",
    )
    sub.add_argument(
        "--degree", type=_degree, default=2, metavar="N", help="most factors in a product (1-6)"
    )
    without_option(sub, others=True)
    plain(sub, "theory constant", _cmd_theory_constant)
    text = "write the derivations as Lean theorems, for Lean to check"
    sub = actions.add_parser("lean", help=text, description=text)
    sub.add_argument("paths", nargs="+", metavar="PATH", help="theory files or directories")
    sub.add_argument("--output", default=None, metavar="FILE", help="write a .lean file")
    plain(sub, "theory lean", _cmd_theory_lean)
    text = "draw a theory as a page: what holds, as long as what, and what happens otherwise"
    sub = actions.add_parser("page", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("--output", default=None, metavar="FILE", help="default: NAME.html, here")
    plain(sub, "theory page", _cmd_theory_page)

    text = "run every configured offline check once and say what to do next"
    sub = commands.add_parser("doctor", help=text, description=text)
    config_option(sub)
    plain(sub, "doctor", _cmd_doctor)
    return parser


def use_utf8_streams() -> None:
    """Write stdout and stderr as UTF-8, whatever the console code page is.

    Agents read the output through pipes, where Windows defaults to the ANSI
    code page (cp1254 for Turkish) and a note holding a Greek letter would crash
    ``--json``. Streams that already are UTF-8, or that cannot be
    reconfigured (a test capture object), are left alone.
    """
    for stream, errors in ((sys.stdout, "strict"), (sys.stderr, "backslashreplace")):
        reconfigure = getattr(stream, "reconfigure", None)
        encoding = getattr(stream, "encoding", None) or ""
        if reconfigure is not None and encoding.lower().replace("-", "") != "utf8":
            reconfigure(encoding="utf-8", errors=errors)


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
    use_utf8_streams()
    arguments = sys.argv[1:] if argv is None else list(argv)
    if arguments[:1] == ["memory"]:
        from importlib import import_module

        try:
            memory_main = import_module("ykn_workspace.cli").main
        except ModuleNotFoundError as exc:
            if exc.name != "ykn_workspace":
                raise
            print("ykn memory requires the optional ykn-workspace wheel", file=sys.stderr)
            return int(ExitCode.USAGE_ERROR)
        return int(memory_main(arguments[1:]))
    parser = build_parser()
    try:
        args = parser.parse_args(None if argv is None else list(argv))
    except SystemExit as exc:
        with _while_read():
            pass  # what it has printed is written here, not when Python ends
        # argparse exits 0 after --help/--version and 2 on a usage error.
        return int(ExitCode.OK if exc.code in (0, None) else ExitCode.USAGE_ERROR)
    if args.command is None:
        print(
            f"ykn: error: no command given\n\n{_FIRST_STEPS}\n\nykn --help lists every command",
            file=sys.stderr,
        )
        return int(ExitCode.USAGE_ERROR)
    if not hasattr(args, "handler"):
        print(f"ykn {args.command}: error: no action given", file=sys.stderr)
        return int(ExitCode.USAGE_ERROR)
    args.transport = transport
    args.today = today
    return _run(args)
