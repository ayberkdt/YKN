"""Recorded runs: ``ykn trace``."""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING, Any

from ykn._core.config import ConfigError, project_path
from ykn._core.errors import SchemaError
from ykn.adapters.solver import z3_solver
from ykn.catalog.query import QueryError
from ykn.catalog.reasoning import assumptions
from ykn.commands.catalog import open_catalog
from ykn.commands.methods import assumption_lines, read_known, read_rules
from ykn.commands.shell import (
    DIFF_LINES,
    CommandError,
    ExitCode,
    Reply,
    config_option,
    plain,
    project_config,
)
from ykn.tracing.compare import compare_runs
from ykn.tracing.lineage import LINEAGE_SCOPES, LineageError, lineage_report
from ykn.tracing.runs import DEFAULT_RUNS, load_run, resolve_run

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _load_trace(
    args: argparse.Namespace, ref: str | None = None
) -> tuple[dict[str, Any], list[str]]:
    config = project_config(args)
    try:
        runs_dir = project_path(config.root, args.runs or config.runs or DEFAULT_RUNS)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    path = resolve_run(args.run if ref is None else ref, runs_dir)
    if not path.is_file():
        raise CommandError(f"no run file at {path.as_posix()}", kind="run_not_found")
    try:
        document = load_run(path)
    except SchemaError as exc:
        raise CommandError(str(exc), kind="run_invalid") from None
    except OSError as exc:
        raise CommandError(
            f"the run file could not be read: {exc}",
            kind="run_unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None
    return document, list(config.warnings)


def _cmd_trace_diff(args: argparse.Namespace) -> Reply:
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
        for row in shown[:DIFF_LINES]
    )
    if len(shown) > DIFF_LINES:
        lines.append(f"  ... {len(shown) - DIFF_LINES} more (--json lists all)")
    if common and found["outputs"]:
        lines.append(f"  reason: {found['outputs'][0]['reason']}")
    if found.get("code_inputs"):
        lines.append(
            "function inputs, compared as code not data: " + ", ".join(found["code_inputs"])
        )
    lines.append(
        "recorded inputs only, bit-identical: unchanged here is not unchanged for every input"
    )
    return Reply(ExitCode.OK, {"command": "trace diff", **found}, lines, warnings)


def _cmd_trace_show(args: argparse.Namespace) -> Reply:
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
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_trace_lineage(args: argparse.Namespace) -> Reply:
    document, warnings = _load_trace(args)
    if args.scope == "executed" and args.output is not None:
        raise CommandError("--scope executed takes no OUTPUT", kind="bad_arguments")
    if args.scope == "output_lineage" and args.output is None:
        raise CommandError("give the OUTPUT name (or --scope executed)", kind="bad_arguments")
    try:
        report = lineage_report(document, args.output, scope=args.scope)
    except LineageError as exc:
        raise CommandError(str(exc), kind="output_not_found") from None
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
    return Reply(code, payload, lines, warnings)


def _cmd_trace_assumptions(args: argparse.Namespace) -> Reply:
    document, warnings = _load_trace(args)
    known = read_known(args.known)
    try:
        report = lineage_report(document, args.output)
    except LineageError as exc:
        raise CommandError(str(exc), kind="output_not_found") from None
    catalog, more = open_catalog(args)
    methods = list(report["methods"]) + list(report["possible_methods"])
    try:
        found = assumptions(catalog, methods, known, read_rules(args.rules), z3_solver())
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings + more) from None
    complete = bool(report["trace_complete"])
    code = ExitCode.OK if complete else ExitCode.INCOMPLETE
    payload = {
        "command": "trace assumptions",
        "output": args.output,
        "trace_complete": complete,
        "possible_methods": report["possible_methods"],
        **found,
    }
    lines = assumption_lines(found, f"{args.output} in {document['run_id']}")
    if not complete:
        lines.append(
            "lineage INCOMPLETE: the output may rest on more (" + ", ".join(report["reasons"]) + ")"
        )
    return Reply(code, payload, lines, warnings + more, None, catalog.digest)


def add_trace(commands: Commands) -> None:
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
