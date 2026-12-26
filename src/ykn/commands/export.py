"""The export package: ``ykn export``."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

from ykn import __version__
from ykn._core.config import POLICIES, ConfigError
from ykn.commands.shell import (
    CommandError,
    ExitCode,
    Reply,
    clip,
    config_option,
    generated_at,
    plain,
    project_config,
    timestamp,
)
from ykn.evidence.audit import AuditIncomplete
from ykn.reporting.package import FORMATS, parse_formats, write_package
from ykn.reporting.snapshot import ExportError, build_snapshot

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _cmd_export(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    try:
        formats = parse_formats(args.format or [])
        snapshot = build_snapshot(
            config,
            generated_at=generated_at(args.generated_at),
            tool_version=__version__,
            profile=args.profile,
            policy=args.policy,
            runs=args.run,
            references=args.reference,
            all_references=args.all_references,
        )
        manifest = write_package(snapshot, Path(args.output), formats, purpose=args.purpose)
    except ExportError as exc:
        raise CommandError(
            exc.message,
            kind=exc.kind,
            code=ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR,
            warnings=config.warnings,
        ) from None
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except AuditIncomplete as exc:
        raise CommandError(
            exc.message,
            kind="inputs_unreadable",
            code=ExitCode.INCOMPLETE,
            diagnostics=exc.diagnostics,
            warnings=config.warnings,
        ) from None
    except OSError as exc:
        raise CommandError(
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
    warnings = [*config.warnings, *(clip(w) for w in manifest["warnings"])][:16]
    code = ExitCode.INCOMPLETE if broken else ExitCode.OK
    return Reply(code, payload, lines, warnings, None, manifest["catalog_digest"])


def add_export(commands: Commands) -> None:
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
        type=timestamp,
        default=None,
        metavar="TIME",
        help="generation time (default: SOURCE_DATE_EPOCH, else now), such as 2026-12-11T00:00:00Z",
    )
    sub.add_argument("--purpose", default=None, metavar="TEXT", help="intended use, for audit.md")
    config_option(sub)
    plain(sub, "export", _cmd_export)
