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
import sys
from collections.abc import Sequence
from datetime import date
from importlib import import_module
from typing import TYPE_CHECKING, Final

from ykn import __version__
from ykn.commands import HOLDS
from ykn.commands.shell import (
    ENVELOPE_FIELDS,
    RESPONSE_SCHEMA_VERSION,
    ExitCode,
    emit_json,
    envelope,
    run,
    while_read,
)

if TYPE_CHECKING:
    from ykn.citations.verify import Transport

__all__ = [
    "ENVELOPE_FIELDS",
    "RESPONSE_SCHEMA_VERSION",
    "ExitCode",
    "build_parser",
    "emit_json",
    "envelope",
    "main",
]

_FIRST_STEPS: Final = """\
first steps:
  ykn start    write a first claim about one function, and the test that shows it
  ykn test     run the tests of the claims and say what is shown
  ykn graph    draw what rests on what
  ykn scan     look over a repository; needs no settings"""


def build_parser(command: str | None = None) -> argparse.ArgumentParser:
    """The argument parser with every subcommand, or with the one named only.

    Reading the modules of every command takes longer than most commands do.
    """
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
    for name, module in HOLDS.items():
        if command == name or command not in HOLDS:
            getattr(import_module(f"ykn.commands.{module}"), f"add_{name}")(commands)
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
        try:
            memory_main = import_module("ykn_workspace.cli").main
        except ModuleNotFoundError as exc:
            if exc.name != "ykn_workspace":
                raise
            print("ykn memory requires the optional ykn-workspace wheel", file=sys.stderr)
            return int(ExitCode.USAGE_ERROR)
        return int(memory_main(arguments[1:]))
    if arguments == ["--version"]:  # no command has to be read for it
        print(f"ykn {__version__}")
        return int(ExitCode.OK)
    parser = build_parser(arguments[0] if arguments else None)
    try:
        args = parser.parse_args(arguments)
    except SystemExit as exc:
        with while_read():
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
    return run(args)
