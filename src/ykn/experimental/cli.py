"""Experimental command line for impact analysis and revalidation plans (ROADMAP P7).

Experimental: no stability promise. Run it as a module::

    python -m ykn.experimental revalidate impact --graph G.json --changed C.json
                                                 [--certified] [--all] [--json]
    python -m ykn.experimental revalidate plan   --graph G.json --changed C.json --actions A.json
                                                 [--strategy greedy|exact|full_suite]
                                                 [--mandatory-full-suite] [--certified] [--json]
    python -m ykn.experimental revalidate assess --graph G.json --changed C.json --actions A.json
                                                 --outcomes O.json [plan options] [--json]
    python -m ykn.experimental design plan DESIGN.json [--budget X] [--json]

Why not ``ykn impact --changed``. architecture/02_sdk_design.md sketches
``scievidence impact --changed changed.json``, but ``ykn impact <id>`` has
been the note command (dependents of a note) since M1, and the stable
``ykn`` CLI must not import the experimental namespace (the layer table of
``tests/architecture/test_layers.py``: no layer imports ``ykn.experimental``).
So the commands live here, under ``revalidate``, and ``ykn impact <id>``
keeps its meaning.

Inputs are JSON files read strictly (duplicate keys and ``NaN`` rejected,
16 MiB at most): a dependency graph (``schemas/revalidation_graph.schema.json``),
change events (``schemas/change_events.schema.json``), actions
(``schemas/revalidation_actions.schema.json``) and outcomes
(``schemas/revalidation_plan.schema.json#/$defs/outcomes``). ``assess``
rebuilds the plan from the same inputs instead of trusting a plan file.

Exit codes (architecture/03_data_model.md): ``0`` success (``impact`` and
``plan`` answer ``0`` even with ``unknown`` results or a fallback plan: a
plan is a candidate); ``assess`` answers ``0`` only for ``green`` and ``1``
for ``red`` or ``unknown`` (gate G7: unknown is never green); ``2`` a usage
or schema error; ``3`` an input file could not be read. ``--json`` prints one
response with ``schema_version``, ``truncated``, ``next_cursor`` and
``warnings``, like every ``ykn`` command.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.enums import Outcome, PlanStrategy, RevalidationVerdict
from ykn._core.errors import YknError
from ykn._core.text import visible, visible_json
from ykn.experimental.confirm import confirm_impact, parse_cases, parse_junit
from ykn.experimental.design import parse_design, plan_experiments, sensitivity
from ykn.experimental.events import parse_events
from ykn.experimental.graph import load_graph
from ykn.experimental.impact import analyze_impact, needs_revalidation
from ykn.experimental.plan import (
    MAX_EXACT_ACTIONS,
    PLAN_SCHEMA_VERSION,
    assess_execution,
    build_plan,
    parse_actions,
)

__all__ = ["RESPONSE_SCHEMA_VERSION", "main", "outcomes_problems"]

RESPONSE_SCHEMA_VERSION: Final = "1.0"
MAX_INPUT_BYTES: Final = 16 * 1024 * 1024
_OK, _VIOLATION, _USAGE, _INCOMPLETE = 0, 1, 2, 3


class _Failure(Exception):
    def __init__(self, message: str, *, kind: str, code: int) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code


def _read(path: str, what: str) -> Any:
    file = Path(path)
    try:
        if file.is_symlink():
            raise _Failure(f"{what} {path} is a symbolic link", kind="bad_input", code=_USAGE)
        data = file.read_bytes()
    except FileNotFoundError:
        raise _Failure(f"{what} {path} not found", kind="file_not_found", code=_USAGE) from None
    except OSError as exc:
        raise _Failure(f"{what} {path}: {exc}", kind="unreadable", code=_INCOMPLETE) from None
    if len(data) > MAX_INPUT_BYTES:
        raise _Failure(
            f"{what} {path} exceeds {MAX_INPUT_BYTES} bytes", kind="too_large", code=_USAGE
        )
    try:
        return loads_strict(data)
    except YknError as exc:
        raise _Failure(f"{what} {path}: {exc}", kind="schema_error", code=_USAGE) from None
    except (ValueError, RecursionError) as exc:
        raise _Failure(
            f"{what} {path}: not JSON ({exc})", kind="schema_error", code=_USAGE
        ) from None


def outcomes_problems(document: object) -> list[str]:
    """Every way an outcomes document fails its schema."""
    if not isinstance(document, Mapping):
        return ["$: must be an object"]
    out = []
    if set(document) != {"schema_version", "outcomes"}:
        out.append("$: must have exactly schema_version and outcomes")
    if document.get("schema_version") != PLAN_SCHEMA_VERSION:
        out.append(f"$.schema_version: must be {PLAN_SCHEMA_VERSION!r}")
    outcomes = document.get("outcomes")
    allowed = {o.value for o in Outcome}
    if not isinstance(outcomes, Mapping) or len(outcomes) > 5000:
        out.append("$.outcomes: must be an object of at most 5000 action ids")
    else:
        for key, value in outcomes.items():
            if not isinstance(key, str) or not 0 < len(key) <= 300:
                out.append("$.outcomes: action ids are strings of 1 to 300 characters")
            if value not in allowed:
                out.append(f"$.outcomes[{key!r}]: must be one of {sorted(allowed)}")
    return out


def _impact(args: argparse.Namespace) -> dict[str, Any]:
    graph_doc = _read(args.graph, "graph")
    events_doc = _read(args.changed, "change events")
    try:
        graph = load_graph(graph_doc)
        events = parse_events(events_doc)
    except YknError as exc:
        raise _Failure(exc.message, kind="schema_error", code=_USAGE) from None
    return analyze_impact(graph, events, certified=args.certified)


def _plan(args: argparse.Namespace, report: Mapping[str, Any]) -> dict[str, Any]:
    try:
        actions = parse_actions(_read(args.actions, "actions"))
    except YknError as exc:
        raise _Failure(exc.message, kind="schema_error", code=_USAGE) from None
    return build_plan(
        report,
        actions,
        strategy=args.strategy,
        mandatory_full_suite=args.mandatory_full_suite,
        max_exact_actions=args.max_exact_actions,
    )


def _cmd_impact(args: argparse.Namespace) -> tuple[int, dict[str, Any], list[str], list[str]]:
    report = _impact(args)
    warnings = list(report["full_suite_reasons"])
    lines = [
        f"{r['node']}: {r['status']}" + (f" (needs {', '.join(r['needs'])})" if r["needs"] else "")
        for r in report["results"]
        if needs_revalidation(r) or args.all
    ]
    counts = ", ".join(f"{k} {v}" for k, v in report["counts"].items() if v)
    lines.append(f"{len(report['results'])} result(s): {counts or 'none'}")
    if report["full_suite_required"]:
        lines.append("full suite required")
    return _OK, {"command": "revalidate impact", "report": report}, lines, warnings


def _run(path: str, what: str) -> dict[str, Any]:
    from ykn.tracing.runs import load_run

    _read(path, what)  # the size, symlink and JSON checks
    try:
        return load_run(Path(path))
    except YknError as exc:
        raise _Failure(f"{what} {path}: {exc}", kind="schema_error", code=_USAGE) from None


def _raw(path: str, what: str) -> bytes:
    file = Path(path)
    try:
        if file.is_symlink():
            raise _Failure(f"{what} {path} is a symbolic link", kind="bad_input", code=_USAGE)
        data = file.read_bytes()
    except FileNotFoundError:
        raise _Failure(f"{what} {path} not found", kind="file_not_found", code=_USAGE) from None
    except OSError as exc:
        raise _Failure(f"{what} {path}: {exc}", kind="unreadable", code=_INCOMPLETE) from None
    if len(data) > MAX_INPUT_BYTES:
        raise _Failure(
            f"{what} {path} exceeds {MAX_INPUT_BYTES} bytes", kind="too_large", code=_USAGE
        )
    return data


def _cmd_confirm(args: argparse.Namespace) -> tuple[int, dict[str, Any], list[str], list[str]]:
    from ykn.tracing.compare import compare_runs

    runs = (args.before, args.after)
    tests = (args.cases, args.tests_before, args.tests_after)
    if runs.count(None) == 1 or 0 < tests.count(None) < 3 or (None in runs and None in tests):
        raise _Failure(
            "give --before with --after, and/or --cases with --tests-before and --tests-after",
            kind="bad_arguments",
            code=_USAGE,
        )
    if args.repeat is not None and args.before is None:
        raise _Failure("--repeat needs --before and --after", kind="bad_arguments", code=_USAGE)
    report = _impact(args)
    comparison = None
    if args.before is not None:
        repeat = None if args.repeat is None else _run(args.repeat, "repeat run")
        comparison = compare_runs(
            _run(args.before, "before run"), _run(args.after, "after run"), repeat
        )
    found_tests: dict[str, Any] = {}
    if args.cases is not None:
        try:
            found_tests = {
                "cases": parse_cases(_read(args.cases, "cases")),
                "tests_before": parse_junit(_raw(args.tests_before, "tests before")),
                "tests_after": parse_junit(_raw(args.tests_after, "tests after")),
            }
        except ValueError as exc:
            raise _Failure(str(exc)[:2000], kind="schema_error", code=_USAGE) from None
    found = confirm_impact(report, comparison, **found_tests)
    lines = [
        f"{r['node']}: {r['verdict']} (predicted {r['predicted']}; {r['reason']})"
        for r in [*found["outputs"], *found["claims"]]
        if r["verdict"] != "cleared" or args.all
    ]
    for section in ("outputs", "claims"):
        counts = found["counts"][section]
        if found[section]:
            where = f" of {found['run']}" if section == "outputs" else ""
            lines.append(
                f"{len(found[section])} flagged {section[:-1]}(s){where}: "
                f"{counts['confirmed']} confirmed, {counts['still_flagged']} still flagged, "
                f"{counts['cleared']} cleared by the re-run"
            )
    if found["untouched"]:
        lines.append(f"{len(found['untouched'])} other flagged result(s) keep the predicted status")
    lines.append("outputs: recorded inputs only; claims: what their registered tests check")
    payload = {"command": "revalidate confirm", "comparison": comparison, "confirmation": found}
    return _OK, payload, lines, list(report["full_suite_reasons"])


def _cmd_plan(args: argparse.Namespace) -> tuple[int, dict[str, Any], list[str], list[str]]:
    report = _impact(args)
    plan = _plan(args, report)
    warnings = list(plan["full_suite_reasons"])
    if not plan["covered"]:
        warnings.append(f"{len(plan['uncovered'])} requirement(s) have no supporting action")
    if plan["exact"]["attempted"] and plan["exact"]["optimal"] is None:
        warnings.append(f"exact search not completed: {plan['exact']['reason']}")
    lines = [f"run: {a}" for a in plan["selected"]]
    lines += [f"uncovered: {r}" for r in plan["uncovered"]]
    lines.append(
        f"{plan['strategy']} plan: {len(plan['selected'])} action(s), "
        f"{plan['cost']['cpu_ms']} CPU ms, {plan['cost']['human_min']} human min"
    )
    payload = {"command": "revalidate plan", "impact_digest": plan["impact_digest"], "plan": plan}
    return _OK, payload, lines, warnings


def _cmd_assess(args: argparse.Namespace) -> tuple[int, dict[str, Any], list[str], list[str]]:
    report = _impact(args)
    plan = _plan(args, report)
    outcomes_doc = _read(args.outcomes, "outcomes")
    problems = outcomes_problems(outcomes_doc)
    if problems:
        raise _Failure("; ".join(problems)[:2000], kind="schema_error", code=_USAGE)
    assessment = assess_execution(plan, outcomes_doc["outcomes"])
    code = _OK if assessment["verdict"] == RevalidationVerdict.GREEN else _VIOLATION
    lines = [f"{a['action_id']}: {a['outcome']}" for a in assessment["actions"]]
    lines += assessment["reasons"]
    lines.append(f"verdict: {assessment['verdict']}")
    payload = {"command": "revalidate assess", "plan": plan, "assessment": assessment}
    return code, payload, lines, list(assessment["reasons"])


def _cmd_design(args: argparse.Namespace) -> tuple[int, dict[str, Any], list[str], list[str]]:
    if args.budget is not None and not args.budget > 0:
        raise _Failure("--budget must be positive", kind="bad_arguments", code=_USAGE)
    try:
        design = parse_design(_read(args.design, "design"))
    except ValueError as exc:
        raise _Failure(str(exc), kind="schema_error", code=_USAGE) from None
    plan = plan_experiments(design, args.budget)
    if not 0.0 < args.sensitivity <= 0.5:
        raise _Failure("--sensitivity must be in (0, 0.5]", kind="bad_arguments", code=_USAGE)
    plan["sensitivity"] = sensitivity(design, args.budget, args.sensitivity)
    unit = plan["unit"]
    lines = [
        f"prior uncertainty {plan['prior_entropy_bits']:.3f} bits over "
        f"{len(design.priors)} hypothesis(es)",
        "ranking (gain on its own / cost):",
    ]
    lines += [
        f"  {r['experiment_id']}: {r['gain_bits']:.3f} bits, {r['cost']:g} {unit}"
        for r in plan["ranking"]
    ]
    lines += [f"redundant: {r['experiment_id']} ({r['reason']})" for r in plan["redundant"]]
    lines += [
        f"plan {i}: {s['experiment_id']} +{s['marginal_gain_bits']:.3f} bits "
        f"(total {s['cumulative_gain_bits']:.3f} bits, {s['cumulative_cost']:g} {unit})"
        for i, s in enumerate(plan["plan"], 1)
    ]
    if plan["left_out"]:
        lines.append(f"left out: {', '.join(plan['left_out'])}")
    sens = plan["sensitivity"]
    if sens["stable"]:
        lines.append(
            f"stable: no prior or error rate, alone or in pairs, moved by {sens['delta']:g}"
            " changes the plan"
        )
    else:
        found = len(sens["changes"]) + len(sens["joint_changes"])
        lines.append(f"sensitive: {found} change(s) of {sens['delta']:g} alter the plan")
        shown = [(f"{c['parameter']} {c['direction']}", c["plan"]) for c in sens["changes"]] + [
            (" and ".join(f"{n} {s}" for n, s in j["parameters"]), j["plan"])
            for j in sens["joint_changes"]
        ]
        lines += [f"  {what}: plan {', '.join(plan) or '(empty)'}" for what, plan in shown[:10]]
        if len(shown) > 10:
            lines.append(f"  ... {len(shown) - 10} more (--json lists all)")
    lines.append("priors and error rates are your numbers; a gain is not evidence")
    return _OK, {"command": "design plan", "plan": plan}, lines, []


def _emit(payload: Mapping[str, Any], warnings: Sequence[str]) -> None:
    document = {
        "schema_version": RESPONSE_SCHEMA_VERSION,
        "truncated": False,
        "next_cursor": None,
        "warnings": list(warnings),
        "experimental": True,
        **payload,
    }
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False)
    sys.stdout.write(visible_json(text) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ykn.experimental",
        description="experimental impact analysis and revalidation plans (no stability promise)",
    )
    groups = parser.add_subparsers(dest="group", metavar="<group>")
    text = "impact of change events on claims, outputs and notes; revalidation plans"
    group = groups.add_parser("revalidate", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")

    def common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--graph", required=True, metavar="FILE", help="dependency graph JSON")
        sub.add_argument("--changed", required=True, metavar="FILE", help="change events JSON")
        sub.add_argument(
            "--certified",
            action="store_true",
            help="certified profile: exclusions are ignored",
        )
        sub.add_argument("--json", action="store_true", help="print one JSON response")

    def planning(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--actions", required=True, metavar="FILE", help="actions JSON")
        sub.add_argument(
            "--strategy",
            choices=[s.value for s in PlanStrategy],
            default=PlanStrategy.GREEDY.value,
            help="greedy (default), exact (small instances) or full_suite",
        )
        sub.add_argument(
            "--mandatory-full-suite",
            action="store_true",
            help="always include the full suite (a release; SSS-REL-003)",
        )
        sub.add_argument(
            "--max-exact-actions",
            type=int,
            default=MAX_EXACT_ACTIONS,
            metavar="N",
            help=f"size limit of the exact search (default {MAX_EXACT_ACTIONS})",
        )

    text = "experiment planning by expected information gain per cost (your priors)"
    design = groups.add_parser("design", help=text, description=text)
    design_actions = design.add_subparsers(dest="action", metavar="<action>")
    sub = design_actions.add_parser("plan", help="rank experiments and choose a greedy plan")
    sub.add_argument("design", metavar="DESIGN", help="design JSON (ykn.experimental.design)")
    sub.add_argument("--budget", type=float, default=None, help="overrides the design's budget")
    sub.add_argument(
        "--sensitivity",
        type=float,
        default=0.1,
        metavar="DELTA",
        help="move each prior and error rate by this much (default 0.1)",
    )
    sub.add_argument("--json", action="store_true", help="print one JSON response")
    sub.set_defaults(handler=_cmd_design, name="design plan")

    sub = actions.add_parser("impact", help="impact report of the change events")
    common(sub)
    sub.add_argument("--all", action="store_true", help="list unaffected results too")
    sub.set_defaults(handler=_cmd_impact, name="revalidate impact")
    sub = actions.add_parser("confirm", help="clear flagged outputs and claims a re-run reproduced")
    common(sub)
    sub.add_argument("--before", default=None, metavar="FILE", help="the recorded run (graph's)")
    sub.add_argument("--after", default=None, metavar="FILE", help="the run after the change")
    sub.add_argument(
        "--cases", default=None, metavar="FILE", help="JSON list of {claim_id, cases: [test ids]}"
    )
    sub.add_argument(
        "--tests-before", default=None, metavar="JUNIT", help="JUnit XML before the change"
    )
    sub.add_argument(
        "--tests-after", default=None, metavar="JUNIT", help="JUnit XML after the change"
    )
    sub.add_argument(
        "--repeat", default=None, metavar="FILE", help="a second run of the unchanged code"
    )
    sub.add_argument("--all", action="store_true", help="list cleared outputs too")
    sub.set_defaults(handler=_cmd_confirm, name="revalidate confirm")
    sub = actions.add_parser("plan", help="candidate revalidation plan")
    common(sub)
    planning(sub)
    sub.set_defaults(handler=_cmd_plan, name="revalidate plan")
    sub = actions.add_parser("assess", help="verdict after the planned actions ran (G7)")
    common(sub)
    planning(sub)
    sub.add_argument("--outcomes", required=True, metavar="FILE", help="action outcomes JSON")
    sub.set_defaults(handler=_cmd_assess, name="revalidate assess")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the experimental CLI and return its exit code; never raises ``SystemExit``."""
    parser = build_parser()
    try:
        args = parser.parse_args(None if argv is None else list(argv))
    except SystemExit as exc:
        return _OK if exc.code in (0, None) else _USAGE
    if not hasattr(args, "handler"):
        parser.print_usage(sys.stderr)
        print(
            "python -m ykn.experimental: error: give 'revalidate impact|plan|assess' "
            "or 'design plan'",
            file=sys.stderr,
        )
        return _USAGE
    if getattr(args, "max_exact_actions", 1) < 0:
        print(f"{args.name}: error: --max-exact-actions must be >= 0", file=sys.stderr)
        return _USAGE
    try:
        code, payload, lines, warnings = args.handler(args)
    except _Failure as exc:
        if args.json:
            _emit({"command": args.name, "error": {"kind": exc.kind, "message": exc.message}}, [])
        else:
            print(visible(f"{args.name}: error: {exc.message}"), file=sys.stderr)
        return exc.code
    if args.json:
        _emit(payload, warnings)
    else:
        for warning in warnings:
            print(visible(f"warning: {warning}"), file=sys.stderr)
        for line in lines:
            print(visible(line))
    return int(code)
