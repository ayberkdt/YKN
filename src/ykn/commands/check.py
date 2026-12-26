"""The offline checks of a project in one command: ``ykn check``."""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING, Any

from ykn._core.config import POLICIES, ConfigError
from ykn.citations.check import CitationReport, check_citations, report_dict
from ykn.commands.notes import notes_check
from ykn.commands.shell import (
    DEFAULT_STORE,
    CommandError,
    ExitCode,
    Reply,
    project_config,
    worst_code,
)
from ykn.commands.theories import project_notes, project_theories, theories_check

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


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


def cmd_check(args: argparse.Namespace) -> Reply:
    if not args.offline:
        if args.policy is not None or args.config is not None:
            raise CommandError(
                "--policy and --config belong to 'check --offline'", kind="bad_usage"
            )
        code, found, text, notes_warnings = notes_check(args.store or DEFAULT_STORE)
        return Reply(code, {"command": "check", **found}, text, notes_warnings)
    config = project_config(args)
    warnings = list(config.warnings)
    notes_store = args.store or project_notes(config)
    citations = bool(config.references or config.sidecars)
    if not citations and notes_store is None and not config.theories:
        raise CommandError(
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
            raise CommandError(str(exc), kind="bad_config", warnings=warnings) from None
        codes.append(ExitCode(report.outcome.value))
        payload["citations"] = report_dict(report)
        lines += _citation_lines(report)
    if notes_store is not None:
        code, notes_payload, notes_lines, notes_warnings = notes_check(notes_store)
        codes.append(code)
        payload["notes"] = notes_payload
        lines += notes_lines
        warnings += notes_warnings
    if config.theories:
        theories = theories_check(config, project_theories(config), notes_store)
        codes.append(theories.code)
        payload["theories"] = theories.payload
        lines += theories.lines
    return Reply(worst_code(codes), payload, lines, warnings)


def add_check(commands: Commands) -> None:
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
    sub.set_defaults(handler=cmd_check, name="check")
