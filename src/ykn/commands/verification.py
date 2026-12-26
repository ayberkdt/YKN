"""What is shown of each claim, where and how: ``ykn verification``."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, ProjectConfig, assumption_key
from ykn._core.files import write_whole
from ykn.adapters.mutation import analyse as analyse_mutants
from ykn.catalog.build import collect_inputs, import_root, module_of, posix_path
from ykn.commands.evidence import (
    ONE_CLAIM,
    as_of_option,
    asked_claims,
    audit_claims,
    audited,
    head_option,
    with_gaps,
)
from ykn.commands.shell import (
    DIFF_LINES,
    CommandError,
    ExitCode,
    Reply,
    config_option,
    elapsed_printer,
    plain,
    policy_option,
    project_config,
    readable,
)
from ykn.commands.theories import asked_well, project_theories, read_study
from ykn.evidence.assumptions import INDEPENDENT_KINDS, without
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
from ykn.evidence.mutation import OPERATORS as MUTATION_OPERATORS
from ykn.evidence.mutation import mutants as make_mutants
from ykn.evidence.regions import region_text
from ykn.evidence.scope import scenario_text, value_key
from ykn.evidence.skeletons import compile_tests
from ykn.reporting.case import (
    UnknownSubject,
    build_case,
    case_markdown,
    gsn_remarks,
    to_gsn,
    unknown_name,
)
from ykn.reporting.page import case_page
from ykn.reporting.theory import Study
from ykn.reporting.theory_links import without_condition

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _verification(args: argparse.Namespace) -> tuple[dict[str, Any], list[str], list[str]]:
    claims, errors, warnings = audit_claims(args)
    return coverage(claims), errors, warnings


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
        raise CommandError(f"--at gives {repeated[0]} more than once", kind="bad_usage")
    return dict(args.at or [])


def _need(item: Mapping[str, Any]) -> str:
    if item["requirement_met"]:
        return "requirement met"
    if item["missing"]:
        return "requirement not met; needs " + " or ".join("+".join(a) for a in item["missing"])
    return "requirement not readable"


def _cmd_verification_explain(args: argparse.Namespace) -> Reply:
    claims, errors, warnings = audit_claims(args)
    claim = claims[0]
    found = coverage([claim])["claims"][0]
    if "error" in found:
        raise CommandError(found["error"], kind="target_too_large")
    at = read_at(found.get("target") or {}, _at_pairs(args))
    rows = [r for r in found["scenarios"] if _matches(r["scenario"], at)]
    if not at:
        rows = [r for r in rows if r["status"] != "covered"] or rows
    if not rows:
        raise CommandError("no scenario of the claim matches --at", kind="unknown_scenario")
    rows.sort(key=lambda r: STATUSES.index(r["status"]))
    explained = [explain(claim, r["scenario"]) for r in rows[:DIFF_LINES]]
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
    if len(rows) > DIFF_LINES:
        lines.append(f"... {len(rows) - DIFF_LINES} more scenario(s) (--at picks one)")
    payload = {
        "command": "verification explain",
        "audit_errors": errors,
        "claim_id": claim["claim_id"],
        "scenarios": explained,
    }
    return Reply(ExitCode.OK, payload, lines, warnings)


def _bound_text(bound: Mapping[str, Any]) -> str:
    parts = [f"{s['times']} x ({s['of']})" for s in bound["from"]]
    return f"{bound['bound']} = " + " + ".join(parts) if parts else str(bound["bound"])


def _cmd_verification_compositions(args: argparse.Namespace) -> Reply:
    report, config = audited(args)
    wanted = args.composition
    rows = [r for r in report.compositions if wanted in (None, r["composition_id"])]
    if wanted is not None and not rows:
        raise CommandError(f"no composition {wanted!r}", kind="unknown_composition")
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
    return Reply(code, payload, lines, list(config.warnings))


def _cmd_verification_compile(args: argparse.Namespace) -> Reply:
    report, config = audited(args)
    claims, errors, warnings = asked_claims(args, report, config)
    source, count = compile_tests(coverage(claims), claims, report.entries)
    lines = source.splitlines() or ["no evidence gap is open"]
    written = None
    if args.output is not None and count:
        path = Path(args.output)
        if path.exists():
            raise CommandError(f"{args.output} exists; it is not overwritten", kind="output_exists")
        try:
            write_whole(path, source.encode("utf-8"))
        except OSError as exc:
            raise CommandError(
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
        lines = readable(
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
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_case(args: argparse.Namespace) -> Reply:
    report, config = audited(args)
    try:
        case = build_case(report.to_dict(), args.about or ())
    except UnknownSubject as exc:
        raise CommandError(str(exc), kind="unknown_subject") from None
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
            raise CommandError("--output ends in .html, .md, .json or .gsn.yaml", kind="bad_usage")
        try:
            write_whole(path, text.encode("utf-8"))
        except OSError as exc:
            raise CommandError(
                f"the case could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
        what = "a page" if path.suffix == ".html" else f"{len(case['elements'])} element(s)"
        lines = [f"{what} written to {args.output}", f"{len(case['open'])} open point(s)"]
    else:
        lines = readable(
            lines,
            args.about,
            f"{len(case['elements'])} element(s), {len(case['open'])} open point(s)",
            "name a claim or composition with --about ID, or write the case with --output FILE",
        )
    payload = {"command": "verification case", "output": args.output, "case": case}
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_assertable(args: argparse.Namespace) -> Reply:
    report, config = audited(args)
    wanted = list(dict.fromkeys(args.claim))
    claims = {c["claim_id"]: c for c in report.claims}
    unknown = [c for c in wanted if c not in claims]
    if unknown:
        raise CommandError(unknown_name(unknown[0], report.claims), kind="unknown_claim")
    errors = [str(d) for d in report.diagnostics if d.severity == "error"]
    raw = _at_pairs(args)
    found = coverage([claims[c] for c in wanted])
    answers = []
    for row in found["claims"]:
        if "error" in row:
            raise CommandError(row["error"], kind="target_too_large")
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
    return Reply(code, payload, lines, list(config.warnings))


def _cmd_verification_plan(args: argparse.Namespace) -> Reply:
    found, errors, warnings = _verification(args)
    steps = plan(found)
    limit = DIFF_LINES * 2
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
    return Reply(ExitCode.OK, payload, lines, warnings)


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
    with asked_well():
        return [read_study(str(path)) for path in project_theories(config)]


def _cmd_verification_assumptions(args: argparse.Namespace) -> Reply:
    asked = list(dict.fromkeys(args.without or ()))
    config = project_config(args)
    claims: list[dict[str, Any]] = []
    errors, warnings = list[str](), list(config.warnings)
    if config.roots or not (asked and config.theories):  # a project of theories has no code
        claims, errors, warnings = audit_claims(args)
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
            raise CommandError(f"no claim rests on {name!r}", kind="unknown_assumption")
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
    if len(told) > DIFF_LINES * 5:  # those that share something, and how many do not say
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
    return Reply(ExitCode.OK, payload, lines, warnings)


def _method_source(config: ProjectConfig, method_id: str) -> tuple[str, str]:
    """``(file relative to the project, qualified function name)`` of a catalog method."""
    try:
        inputs = collect_inputs(config)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    built = inputs.build()
    if built.catalog is None:
        raise CommandError("the catalog cannot be built (ykn catalog build)", kind="bad_catalog")
    entry = next((m for m in built.catalog["methods"] if m["method_id"] == method_id), None)
    if entry is None:
        raise CommandError(f"no method {method_id!r} in the catalog", kind="unknown_method")
    location = str(entry.get("location") or "")
    path = location.rsplit(":", 1)[0]
    symbol = str(entry.get("symbol") or "")
    source = next((s for s in inputs.sources if posix_path(s.path) == path), None)
    module = None if source is None else module_of(source)[0]
    if module is None or not symbol.startswith(module + "."):
        raise CommandError(
            f"method {method_id!r} is not a function in a Python file ({location})",
            kind="not_a_function",
        )
    return path, symbol[len(module) + 1 :]


def _cmd_verification_adequacy(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    command = [c for c in args.test_command if c != "--"]
    if not command:
        raise CommandError(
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
            progress=elapsed_printer(),  # each run may take minutes: say what is running
            sensitivity=args.sensitivity,
        )
    except (ValueError, OSError, SyntaxError) as exc:
        raise CommandError(str(exc), kind="mutation_failed") from None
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
        for mutant in [m for m in found["mutants"] if m["result"] == "survived"][:DIFF_LINES]:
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
    return Reply(code, payload, lines, list(config.warnings))


def _dot_id(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


_DOT_STYLE: Final = {"covers": "solid", "contradicts": "bold", "may_cover": "dashed"}


def _cmd_verification_graph(args: argparse.Namespace) -> Reply:
    claims, errors, warnings = audit_claims(args)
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
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_coverage(args: argparse.Namespace) -> Reply:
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
        for row in shown[:DIFF_LINES]:
            who = row["by"] or row["maybe"]
            notes = [", ".join(row["forms"] or who)] if who else []
            if row["requirement_met"] is False:
                notes.append("needs " + " or ".join("+".join(a) for a in row["missing"]))
            lines.append(
                f"  {row['status'].upper()}: {scenario_text(row['scenario'])}"
                + (f"  ({'; '.join(notes)})" if notes else "")
            )
        if len(shown) > DIFF_LINES:
            lines.append(f"  ... {len(shown) - DIFF_LINES} more (--json lists all)")
    lines.append(
        "records are never joined to show a case; tested points cover no range; "
        "covered is not validated"
    )
    lines = readable(lines, args.claim, with_gaps(found), ONE_CLAIM)
    payload = {"command": "verification coverage", "audit_errors": errors, **found}
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_gaps(args: argparse.Namespace) -> Reply:
    found, errors, warnings = _verification(args)
    rows = gaps(found)
    lines = [f"{len(rows)} evidence gap(s) in {len(found['claims'])} claim(s)"]
    for row in rows[: DIFF_LINES * 5]:
        where = f" {scenario_text(row['scenario'])}" if "scenario" in row else ""
        lines.append(f"  {row['claim_id']}: {row['gap']}{where}")
        if reasons := sorted({why for e in row.get("uncounted", ()) for why in e["reasons"]}):
            lines.append(f"    a passing record does not count here: {', '.join(reasons)}")
        elif row.get("skipped"):
            why = sorted({e["reason"] for e in row["skipped"] if e["reason"]})
            lines.append("    its test has no verdict" + (f": {'; '.join(why[:3])}" if why else ""))
        if left := [region_text(region) for region in row.get("open_regions", ())]:
            lines.append(f"    of which this is open: {'; '.join(left[:3])}")
    if len(rows) > DIFF_LINES * 5:
        lines.append(f"  ... {len(rows) - DIFF_LINES * 5} more (--json lists all)")
    lines.append("evidence gaps only: not literature gaps; ykn scan lists repository gaps")
    payload = {"command": "verification gaps", "audit_errors": errors, "gaps": rows}
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_verification_matrix(args: argparse.Namespace) -> Reply:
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
    lines = readable(lines, args.claim, with_gaps(found), ONE_CLAIM)
    payload = {"command": "verification matrix", "audit_errors": errors, "rows": rows}
    return Reply(ExitCode.OK, payload, lines, warnings)


def add_verification(commands: Commands) -> None:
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
        policy_option(sub)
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
    policy_option(sub)
    as_of_option(sub)
    head_option(sub)
    sub.add_argument("--composition", default=None, metavar="ID", help="only this one")
    plain(sub, "verification compositions", _cmd_verification_compositions)

    text = "write pytest skeletons for the evidence gaps; each is skipped until it is written"
    sub = actions.add_parser("compile", help=text, description=text)
    config_option(sub)
    policy_option(sub)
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
    policy_option(sub)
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
    policy_option(sub)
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
