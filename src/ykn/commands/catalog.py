"""The static code catalog: ``ykn catalog``, and opening it for other commands."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, ProjectConfig, load_config, project_path
from ykn._core.diagnostics import Diagnostic
from ykn._core.enums import Check
from ykn._core.errors import SchemaError, StaleCatalog
from ykn._core.identifiers import IdKind, is_valid
from ykn.catalog.build import (
    DEFAULT_CATALOG,
    Catalog,
    collect_inputs,
    freshness,
    load_catalog,
    write_catalog,
)
from ykn.catalog.cache import FileScanCache
from ykn.catalog.cache import default_directory as default_scan_cache
from ykn.commands.shell import (
    LARGE_TREE,
    CommandError,
    ExitCode,
    Reply,
    catalog_option,
    clip,
    config_option,
    plain,
    project_config,
)

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


_CHECKS: Final = frozenset(c.value for c in Check)


def _catalog_path(config: ProjectConfig, given: str | None) -> Path:
    """``--catalog`` as typed (relative to the working directory), else the configured
    path, else :data:`DEFAULT_CATALOG`, both relative to the project."""
    if given is not None:
        return Path(given)
    try:
        return project_path(config.root, config.catalog or DEFAULT_CATALOG)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None


def note_catalog(given: str | None) -> tuple[Catalog | None, str]:
    """The catalog a note command links to, or ``None`` and why (never an error)."""
    try:
        config = load_config()
    except (ConfigError, OSError) as exc:
        if given is None:
            return None, f"no code catalog: the configuration could not be read ({exc})"
        config = ProjectConfig(root=Path.cwd())
    try:
        path = _catalog_path(config, given)
    except CommandError as exc:
        return None, f"no code catalog: {exc.message}"
    if not path.is_file():
        return None, f"no code catalog at {path.as_posix()} (run 'ykn catalog build')"
    try:
        return load_catalog(path), ""
    except (SchemaError, StaleCatalog, OSError) as exc:
        return None, f"the code catalog {path.as_posix()} cannot be used: {exc}"


def code_link(method_id: str, given: str | None) -> tuple[dict[str, Any], str, list[str]]:
    catalog, problem = note_catalog(given)
    if catalog is None:
        warnings = [] if problem.startswith("no code catalog") else [clip(problem)]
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
            [clip(f"catalog_missing_method: {method_id} is not declared in {catalog.path}")],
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
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    if inputs.io_failed:
        raise CommandError(
            "some inputs could not be read; nothing was built",
            kind="inputs_unreadable",
            code=ExitCode.INCOMPLETE,
            diagnostics=inputs.diagnostics,
            warnings=config.warnings,
        )
    return inputs


def scan_cache() -> FileScanCache | None:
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
        raise CommandError(
            f"{len(result.conflicts)} conflicting declaration(s); nothing was written",
            kind="conflicting_declarations",
            diagnostics=result.conflicts,
            warnings=config.warnings,
        )
    return result


def cmd_catalog_build(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    cache = scan_cache()
    result = _build(config, _collect(config, args.root), cache)
    catalog = result.catalog
    assert catalog is not None
    target = Path(args.output) if args.output is not None else _catalog_path(config, None)
    try:
        write_catalog(catalog, target)
    except OSError as exc:
        raise CommandError(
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
    return Reply(ExitCode.OK, payload, lines, list(config.warnings), None, catalog["digest"])


def cmd_catalog_check(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    path: Path | None = None
    catalog: Catalog | None = None
    diagnostics: list[Diagnostic] = []
    if args.digest is not None:
        if not is_valid(IdKind.DIGEST, args.digest):
            raise CommandError(f"not a digest: {args.digest!r}", kind="bad_usage")
        recorded = args.digest
    else:
        path = _catalog_path(config, args.catalog)
        if not path.is_file():
            raise CommandError(
                f"no catalog at {path.as_posix()}; run 'ykn catalog build'",
                kind="catalog_not_found",
            )
        try:
            catalog = load_catalog(path)
        except StaleCatalog as exc:
            diagnostics.append(Diagnostic(exc.code, "error", path.as_posix(), None, exc.message))
            recorded = None
        except SchemaError as exc:
            raise CommandError(exc.message, kind="catalog_unreadable") from None
        except OSError as exc:
            raise CommandError(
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
    return Reply(code, payload, lines, list(config.warnings))


def open_catalog(args: argparse.Namespace) -> tuple[Catalog, list[str]]:
    catalog, warnings, _ = open_catalog_and_inputs(args)
    return catalog, warnings


def open_catalog_and_inputs(args: argparse.Namespace) -> tuple[Catalog, list[str], Any]:
    """:func:`open_catalog` plus the inputs read for the freshness check (``None`` if unread)."""
    config = project_config(args)
    path = _catalog_path(config, args.catalog)
    if not path.is_file():
        raise CommandError(
            f"no catalog at {path.as_posix()}; run 'ykn catalog build'", kind="catalog_not_found"
        )
    try:
        catalog = load_catalog(path)
    except (SchemaError, StaleCatalog) as exc:
        raise CommandError(f"{exc}; run 'ykn catalog build'", kind="catalog_unreadable") from None
    except OSError as exc:
        raise CommandError(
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
            if len(inputs.sources) >= LARGE_TREE:
                print(
                    f"checking the catalog against {len(inputs.sources)} source file(s) "
                    "(--no-rebuild-check skips this)",
                    file=sys.stderr,
                    flush=True,
                )
            warnings.extend(_rebuild_warnings(catalog, inputs))
    return catalog, [clip(w) for w in warnings], inputs


def _rebuild_warnings(catalog: Catalog, inputs: Any) -> list[str]:
    """``catalog_stale`` when a rebuild from the sources does not give the catalog's digest."""
    result = inputs.build(cache=scan_cache())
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


def needed_capability(text: str) -> tuple[str, bool | int | str]:
    name, sep, value = text.partition("=")
    if not sep or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,63}", name) is None or not value:
        raise argparse.ArgumentTypeError("NAME=VALUE, such as positive_weights=true")
    if value in {"true", "false"}:
        return name, value == "true"
    if re.fullmatch(r"-?[0-9]{1,18}", value):
        return name, int(value)
    return name, value


def known_check(text: str) -> tuple[str, object]:
    name, sep, value = text.partition("=")
    check, _, reason = value.partition(":")
    if not sep or not is_valid(IdKind.CONDITION_ID, name) or check not in _CHECKS:
        raise argparse.ArgumentTypeError(
            "CONDITION=CHECK[:REASON], such as C.covariance_psd=pass; not_applicable needs a reason"
        )
    if check == "not_applicable" and not reason.strip():
        raise argparse.ArgumentTypeError("not_applicable needs the rule and its reason")
    return name, {"check": check, "reason": reason} if reason else check


def add_catalog(commands: Commands) -> None:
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
    plain(sub, "catalog build", cmd_catalog_build)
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
    plain(sub, "catalog check", cmd_catalog_check)
