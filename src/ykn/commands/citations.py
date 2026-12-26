"""The reference store: ``ykn refs verify``."""

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from ykn import __version__
from ykn._core.config import ConfigError
from ykn._core.diagnostics import Diagnostic
from ykn.adapters.http import UrllibTransport
from ykn.citations.store import load_references
from ykn.citations.verify import DEFAULT_MAX_AGE_DAYS, Transport, verify_references
from ykn.commands.shell import CommandError, ExitCode, Reply, project_config

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _cmd_refs_verify(args: argparse.Namespace) -> Reply:
    if not args.online:
        raise CommandError(
            "refs verify contacts Crossref and DataCite; pass --online to allow the network",
            kind="online_required",
        )
    config = project_config(args)
    if not config.references:
        raise CommandError(
            "no reference store: set references in [tool.ykn] of pyproject.toml",
            kind="nothing_configured",
            warnings=config.warnings,
        )
    try:
        store = load_references(config.root, config.references)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    errors = [d for d in store.diagnostics if d.severity == "error"]
    if errors or store.io_failed:
        raise CommandError(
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
        raise CommandError(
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
    return Reply(code, payload, lines, list(config.warnings))


def _max_age(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,4}", text) is None or int(text) > 3650:
        raise argparse.ArgumentTypeError("an integer from 0 to 3650 (days)")
    return int(text)


def _timeout(text: str) -> float:
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,3})?", text) is None or not 1 <= float(text) <= 120:
        raise argparse.ArgumentTypeError("a number of seconds from 1 to 120")
    return float(text)


def add_refs(commands: Commands) -> None:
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
