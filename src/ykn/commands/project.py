"""A project as a whole: ``ykn scan``, ``init`` and ``doctor``."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, ProjectConfig, load_config, with_settings
from ykn._core.files import write_whole
from ykn.catalog.build import collect_inputs, guess_roots
from ykn.catalog.survey import render_text, survey
from ykn.citations.shim import classify_copy
from ykn.commands.catalog import cmd_catalog_check
from ykn.commands.check import cmd_check
from ykn.commands.evidence import cmd_evidence_audit
from ykn.commands.shell import (
    CommandError,
    ExitCode,
    Reply,
    config_option,
    elapsed_printer,
    plain,
    project_config,
    worst_code,
)

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


_IGNORED: Final = (".science/", ".ykn/")


_DOCTOR_RANK: Final = {"ok": 0, "skipped": 0, "warn": 1, "fail": 2}


def _cmd_scan(args: argparse.Namespace) -> Reply:
    """Survey a repository without configuration or decorators (``ykn.catalog.survey``)."""
    root = Path(args.path)
    if not root.is_dir():
        raise CommandError(f"not a directory: {root.as_posix()}", kind="bad_usage")
    report = survey(root, progress=None if args.quiet else elapsed_printer())
    if args.output is not None:
        target = Path(args.output)
        try:
            target.write_text(
                json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            raise CommandError(
                f"the report could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    lines = render_text(report, limit=args.limit)
    if args.output is not None:
        lines.insert(-1, f"Full report: {Path(args.output).as_posix()}")
    return Reply(ExitCode.OK, {"command": "scan", **report}, lines)


def _cmd_init(args: argparse.Namespace) -> Reply:
    """Add a minimal ``[tool.ykn]`` table, a note store and ignore lines to a project."""
    root = Path(args.path)
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        raise CommandError(
            f"no pyproject.toml in {root.as_posix()}; ykn reads its settings from there",
            kind="no_pyproject",
        )
    try:
        declared = load_config(pyproject).declared
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    if declared:
        raise CommandError(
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
    missing = not_ignored(root)
    steps = [
        f"append [tool.ykn] (roots {roots}, notes 'notes') to {pyproject.as_posix()}",
        f"create {(root / 'notes').as_posix()}/",
    ]
    if missing:
        steps.append(f"add {', '.join(missing)} to {gitignore.as_posix()} (ADR-0003)")
    if not args.dry_run:
        write_whole(pyproject.resolve(), text.encode("utf-8"))
        (root / "notes").mkdir(exist_ok=True)
        ignore(root, missing)
    after = [
        "ykn start              a first claim about one function, and its test",
        "ykn test               run it and say what is shown",
        "ykn doctor             check the settings",
    ]
    lines = [("would " if args.dry_run else "") + s for s in steps]
    lines += ["next:"] + [f"  {s}" for s in after]
    payload = {"command": "init", "dry_run": args.dry_run, "changes": steps, "next": after}
    return Reply(ExitCode.OK, payload, lines)


def not_ignored(root: Path) -> list[str]:
    """The directories that ykn writes and that ``.gitignore`` does not name yet (ADR-0003)."""
    gitignore = root / ".gitignore"
    present = gitignore.read_text(encoding="utf-8").splitlines() if gitignore.is_file() else []
    return [line for line in _IGNORED if line not in present]


def ignore(root: Path, missing: Sequence[str]) -> None:
    gitignore = root / ".gitignore"
    if missing:
        old = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
        sep = "" if not old or old.endswith("\n") else "\n"
        with gitignore.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(sep + "\n".join(missing) + "\n")


def _doctor_step(
    name: str, handler: Any, namespace: argparse.Namespace
) -> tuple[ExitCode, dict[str, Any], list[str]]:
    try:
        reply: Reply = handler(namespace)
    except CommandError as exc:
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


def _cmd_doctor(args: argparse.Namespace) -> Reply:
    """Run every configured offline check once and say what to do next."""
    config = project_config(args)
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
                cmd_check,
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
                cmd_catalog_check,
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
            "evidence", cmd_evidence_audit, argparse.Namespace(**base, policy=None, output=None)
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
    code = worst_code(ExitCode(r["exit_code"]) for r in rows if r["status"] == "fail")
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
    return Reply(code, {"command": "doctor", "checks": rows}, lines, warnings)


def add_scan(commands: Commands) -> None:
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


def add_init(commands: Commands) -> None:
    text = "set up [tool.ykn], a note store and .gitignore lines in a project (once)"
    sub = commands.add_parser("init", help=text, description=text)
    sub.add_argument("path", nargs="?", default=".", metavar="DIR", help="project directory")
    sub.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    plain(sub, "init", _cmd_init)


def add_doctor(commands: Commands) -> None:
    text = "run every configured offline check once and say what to do next"
    sub = commands.add_parser("doctor", help=text, description=text)
    config_option(sub)
    plain(sub, "doctor", _cmd_doctor)
