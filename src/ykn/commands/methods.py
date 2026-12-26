"""Method discovery over the catalog: ``ykn method``."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Mapping
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.config import ConfigError
from ykn._core.identifiers import IdKind, is_valid
from ykn.adapters.solver import z3_solver
from ykn.catalog.build import collect_inputs
from ykn.catalog.query import DEFAULT_LIMIT as FIND_DEFAULT_LIMIT
from ykn.catalog.query import MAX_LIMIT as FIND_MAX_LIMIT
from ykn.catalog.query import SECTIONS, QueryError, compare_methods, find_methods, show_method
from ykn.catalog.questions import DEFAULT_QUESTION_LIMIT, generate_questions, parse_known
from ykn.catalog.reasoning import Rules, alternatives, assumptions, compose, parse_rules
from ykn.catalog.search import DEFAULT_RESULTS as SEARCH_DEFAULT_RESULTS
from ykn.catalog.search import MAX_RESULTS as SEARCH_MAX_RESULTS
from ykn.catalog.search import search as search_code_and_catalog
from ykn.citations.store import json_depth
from ykn.commands.catalog import (
    known_check,
    needed_capability,
    open_catalog,
    open_catalog_and_inputs,
    scan_cache,
)
from ykn.commands.shell import (
    SLOW_SECONDS,
    CommandError,
    ExitCode,
    Reply,
    catalog_option,
    config_option,
    plain,
    project_config,
    rebuild_option,
)

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _cmd_method_find(args: argparse.Namespace) -> Reply:
    catalog, warnings = open_catalog(args)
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
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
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
    return Reply(ExitCode.OK, payload, lines, warnings, page.next_cursor, catalog.digest)


def _cmd_method_search(args: argparse.Namespace) -> Reply:
    started = time.monotonic()
    catalog, warnings, inputs = open_catalog_and_inputs(args)
    query = " ".join(args.query)
    try:
        if inputs is None:  # the freshness check could not read them; say why once more
            config = project_config(args)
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
    if time.monotonic() - started > SLOW_SECONDS:  # a large tree: say what is still to come
        print(
            f"catalog checked ({time.monotonic() - started:.1f}s); "
            f"searching {len(sources)} source file(s)",
            file=sys.stderr,
            flush=True,
        )
    found = search_code_and_catalog(
        catalog.document, sources, query, limit=args.limit, cache=scan_cache()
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
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_show(args: argparse.Namespace) -> Reply:
    catalog, warnings = open_catalog(args)
    sections = [s.strip() for s in args.detail.split(",") if s.strip()]
    try:
        found = show_method(catalog, args.id, sections or ["summary"])
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method show", **found}
    lines = [f"{args.id}  (catalog {catalog.digest})"]
    for name, value in found["sections"].items():
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
        lines += [f"{name}:", *(f"  {line}" for line in text.splitlines())]
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_compare(args: argparse.Namespace) -> Reply:
    catalog, warnings = open_catalog(args)
    try:
        found = compare_methods(catalog, args.a, args.b)
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method compare", **found}
    lines = [f"{args.a} vs {args.b} (no ranking; differences only)"]
    lines.append(f"same: {', '.join(found['same']) or '(none)'}")
    for name, diff in found["differences"].items():
        lines.append(f"{name}: {json.dumps(diff, ensure_ascii=False, sort_keys=True)}")
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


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


def assumption_lines(found: Mapping[str, Any], head: str) -> list[str]:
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


def _cmd_method_assumptions(args: argparse.Namespace) -> Reply:
    known = read_known(args.known)
    catalog, warnings = open_catalog(args)
    try:
        found = assumptions(catalog, args.ids, known, read_rules(args.rules), z3_solver())
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "method assumptions", **found}
    lines = assumption_lines(found, ", ".join(args.ids))
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_alternatives(args: argparse.Namespace) -> Reply:
    known = read_known(args.known)
    catalog, warnings = open_catalog(args)
    try:
        found = alternatives(catalog, args.id, args.without, known)
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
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
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


def _cmd_method_compose(args: argparse.Namespace) -> Reply:
    catalog, warnings = open_catalog(args)
    try:
        found = compose(catalog, args.a, args.b, z3_solver())
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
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
    return Reply(ExitCode.OK, payload, lines, warnings, None, catalog.digest)


_MAX_KNOWN_BYTES: Final = 1024 * 1024


def read_known(path: str | None) -> dict[str, Any]:
    if path is None:
        return {}
    file = Path(path)
    try:
        if file.stat().st_size > _MAX_KNOWN_BYTES:
            raise CommandError(f"{path} is larger than {_MAX_KNOWN_BYTES} bytes", kind="bad_known")
        document = loads_strict(file.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise CommandError(f"no known file at {path}", kind="bad_known") from None
    except OSError as exc:
        raise CommandError(
            f"the known file could not be read: {exc}", kind="bad_known", code=ExitCode.INCOMPLETE
        ) from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise CommandError(f"{path} is not JSON: {exc}", kind="bad_known") from None
    if json_depth(document) > 32:
        raise CommandError(f"{path} is nested too deeply", kind="bad_known")
    try:
        return parse_known(document)
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind) from None


def read_rules(path: str | None) -> Rules | None:
    if path is None:
        return None
    file = Path(path)
    try:
        if file.stat().st_size > _MAX_KNOWN_BYTES:
            raise CommandError(f"{path} is larger than {_MAX_KNOWN_BYTES} bytes", kind="bad_rules")
        document = loads_strict(file.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise CommandError(f"no rules file at {path}", kind="bad_rules") from None
    except OSError as exc:
        raise CommandError(
            f"the rules file could not be read: {exc}", kind="bad_rules", code=ExitCode.INCOMPLETE
        ) from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise CommandError(f"{path} is not JSON: {exc}", kind="bad_rules") from None
    try:
        return parse_rules(document)
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind) from None


def _cmd_method_questions(args: argparse.Namespace) -> Reply:
    if (args.id is None) == (args.operation is None):
        raise CommandError("give a METHOD_ID or --operation, not both", kind="bad_arguments")
    known = read_known(args.known)
    catalog, warnings = open_catalog(args)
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
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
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
    return Reply(
        ExitCode.OK,
        payload,
        lines,
        [*warnings, *page.warnings][:16],
        page.next_cursor,
        catalog.digest,
    )


def add_method(commands: Commands) -> None:
    text = "method discovery over the catalog (a match class is not evidence)"
    group = commands.add_parser("method", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "candidate methods for an operation, compatible first; unknown is never compatible"
    sub = actions.add_parser("find", help=text, description=text)
    sub.add_argument("--operation", type=_operation, required=True, metavar="OP")
    sub.add_argument(
        "--require",
        type=needed_capability,
        action="append",
        metavar="NAME=VALUE",
        help="required capability, such as positive_weights=true (repeatable)",
    )
    sub.add_argument(
        "--known",
        type=known_check,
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
        type=needed_capability,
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
