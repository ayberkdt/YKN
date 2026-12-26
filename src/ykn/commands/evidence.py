"""The audit and the log of evidence: ``ykn evidence``."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError
from ykn._core.diagnostics import Diagnostic
from ykn._core.errors import SchemaError
from ykn._core.files import write_whole
from ykn._core.identifiers import IdKind, is_valid
from ykn.commands.shell import (
    DIFF_LINES,
    CommandError,
    ExitCode,
    Reply,
    config_option,
    plain,
    policy_option,
    project_config,
)
from ykn.evidence.audit import AuditIncomplete, run_audit
from ykn.evidence.checkpoints import add_checkpoint, check_log
from ykn.evidence.coverage import gaps
from ykn.evidence.monitoring import read_time
from ykn.evidence.runs import unrecorded_failures
from ykn.evidence.store import DEFAULT_EVIDENCE_DIR, EvidenceLog, derive_states
from ykn.reporting.case import unknown_name

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def audited(args: argparse.Namespace) -> tuple[Any, Any]:
    config = project_config(args)
    try:
        report = run_audit(
            config,
            policy=args.policy,
            as_of=getattr(args, "as_of", None),
            expected_heads=getattr(args, "expect_head", None) or (),
        )
        return report, config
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


def audit_claims(
    args: argparse.Namespace,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    return asked_claims(args, *audited(args))


def asked_claims(
    args: argparse.Namespace, report: Any, config: Any
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    claims = [c for c in report.claims if args.claim is None or c["claim_id"] == args.claim]
    if args.claim is not None and not claims:
        raise CommandError(unknown_name(args.claim, report.claims), kind="unknown_claim")
    errors = [str(d) for d in report.diagnostics if d.severity == "error"]
    return claims, errors, list(config.warnings)


def _moment(text: str) -> datetime:
    try:
        return read_time(text, "the date")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _head(text: str) -> str:
    if not is_valid(IdKind.DIGEST, text):
        raise argparse.ArgumentTypeError(f"expected sha256:<64 hex>, got {text!r}")
    return text


ONE_CLAIM: Final = (
    "name a claim with --claim ID ('ykn verification gaps' lists them), or use --json"
)


def with_gaps(found: Mapping[str, Any]) -> str:
    incomplete = {row["claim_id"] for row in gaps(found)}
    return f"{len(found['claims'])} claim(s), {len(incomplete)} with an evidence gap"


_FEW: Final = 5


def _unsaid(found: Diagnostic) -> bool:
    """Whether this is a public function that nothing is declared of, where that is allowed."""
    return (found.code, found.severity) == ("SE3003", "warning")


def some_of_each(diagnostics: Sequence[Diagnostic]) -> list[str]:
    """Diagnostics as lines, the first few of every code: one code must not hide the others.

    The functions that nothing is said of yet are one line: a new project has mostly these.
    """
    bare = [str(d.subject) for d in diagnostics if _unsaid(d)]
    shown = [d for d in diagnostics if not _unsaid(d)] if len(bare) > 1 else diagnostics
    total = Counter(d.code for d in shown)
    seen: Counter[str] = Counter()
    lines = []
    for d in shown:
        seen[d.code] += 1
        if seen[d.code] <= DIFF_LINES:
            lines.append(str(d))
        elif seen[d.code] == total[d.code]:
            lines.append(f"  ... {total[d.code] - DIFF_LINES} more {d.code} (--json lists all)")
    if len(bare) > 1:
        names = ", ".join(bare[:_FEW])
        more = f" and {len(bare) - _FEW} more (--json lists all)" if len(bare) > _FEW else ""
        lines.append(
            f"warning SE3003: {len(bare)} public functions have neither a declaration nor a "
            f"decorator: {names}{more}"
        )
    return lines


def _claim_lines(claims: Sequence[Mapping[str, Any]]) -> list[str]:
    """The support of every claim; of very many claims, only those that are not supported."""
    most = DIFF_LINES * 5
    rows = claims if len(claims) <= most else [c for c in claims if c["support"] != "supported"]
    lines = [f"{c['claim_id']}: {c['support']}" for c in rows[:most]]
    if (left := len(claims) - len(lines)) > 0:
        unmet = len(rows) - len(lines)
        lines.append(f"  ... {left} more claim(s), {unmet} not supported (--json lists all)")
    return lines


def cmd_evidence_audit(args: argparse.Namespace) -> Reply:
    report, config = audited(args)
    body = report.to_dict()
    if args.output is not None:
        try:
            write_whole(Path(args.output), (json.dumps(body, indent=2) + "\n").encode("utf-8"))
        except OSError as exc:
            raise CommandError(
                f"the report could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    if report.schema_errors:
        code = ExitCode.USAGE_ERROR
    elif report.errors:
        code = ExitCode.POLICY_VIOLATION
    else:
        code = ExitCode.OK
    # The catalog digest travels in the envelope; the payload carries the rest of the report.
    payload = {
        "command": "evidence audit",
        "output": args.output,
        **{k: v for k, v in body.items() if k != "catalog_digest"},
    }
    lines = some_of_each(report.diagnostics)
    lines.extend(f"note: {n}" for n in report.notes)
    lines.extend(_claim_lines(report.claims))
    summary = body["summary"]
    by_code = Counter(d.code for d in report.diagnostics)
    if by_code:
        lines.append("codes: " + ", ".join(f"{code} {by_code[code]}" for code in sorted(by_code)))
    support = ", ".join(f"{count} {name}" for name, count in summary["support"].items())
    lines.append(
        f"policy {report.policy}: {summary['claims']} claim(s)"
        + (f" ({support})" if support else "")
        + f", {summary['methods_supported']}/{summary['methods']} method(s) supported, "
        f"work tree {report.work_tree.status}; "
        f"{report.errors} error(s), {report.warnings} warning(s)"
    )
    return Reply(code, payload, lines, list(config.warnings), None, report.catalog_digest)


def _cmd_evidence_checkpoint(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    try:
        log = EvidenceLog(config.root, config.evidence or DEFAULT_EVIDENCE_DIR)
        contents = log.read()
        events = [event for _, event in contents.events]
        # a file the log cannot read would be left out of the checkpoint without a word
        unread = bool(contents.diagnostics)
        check, added = (check_log(log, events), 0) if unread else add_checkpoint(log, events)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except OSError as exc:
        raise CommandError(
            f"the checkpoint could not be written: {exc}",
            kind="checkpoint_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    problems = [*contents.diagnostics, *check.problems]
    payload = {
        "command": "evidence checkpoint",
        "events": len(events),
        "events_added": added,
        "runs": len(check.runs),
        "checkpoints": check.checkpoints,
        "heads": list(check.heads),
        "diagnostics": [d.as_dict() for d in problems],
    }
    lines = [str(d) for d in problems]
    if problems:
        lines.append("no checkpoint was written: it would hide what the log is missing")
    elif not check.heads:
        lines.append("the evidence log is empty: there is nothing to list")
    else:
        lines.append(
            f"{added} event(s) added; {check.checkpoints} checkpoint(s) and {len(check.runs)} run "
            "manifest(s) in the log"
        )
        lines.extend(f"head {head}" for head in check.heads)
        lines.append(
            "keep the head outside the evidence directory (a paper, a release, a CI variable) and "
            "give it to 'ykn evidence audit --expect-head': only it shows that the newest "
            "checkpoints were deleted"
        )
    code = ExitCode.POLICY_VIOLATION if problems else ExitCode.OK
    return Reply(code, payload, lines, list(config.warnings))


def _cmd_evidence_revoke(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    wrote: list[str] = []
    try:
        log = EvidenceLog(config.root, config.evidence or DEFAULT_EVIDENCE_DIR)
        states, _ = derive_states(log.read().events)
        state = states.get(args.id)
        if state is None or state.evidence is None:
            # the audit lists a failing run without a record under the id it would have
            unrecorded = {e.evidence_id: e for e in unrecorded_failures(log, states)}
            if args.id not in unrecorded:
                raise CommandError(f"no record {args.id!r} in the log", kind="unknown_evidence")
            why = "its run artifact had no record"
            path = log.record(unrecorded[args.id], reason=why, source=args.source, at=now)
            wrote.append(log._relative(path))
        if state is None or state.status != "revoked":
            path = log.revoke(args.id, reason=args.reason, source=args.source, at=now)
            wrote.append(log._relative(path))
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config", warnings=config.warnings) from None
    except SchemaError as exc:
        raise CommandError(exc.message, kind="bad_usage") from None
    except OSError as exc:
        raise CommandError(
            f"the event could not be written: {exc}",
            kind="event_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    payload = {"command": "evidence revoke", "evidence_id": args.id, "written": wrote}
    line = f"{args.id} is revoked: {args.reason}" if wrote else f"{args.id} was revoked before"
    return Reply(ExitCode.OK, payload, [line, *(f"  {p}" for p in wrote)], list(config.warnings))


def as_of_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--as-of",
        type=_moment,
        default=None,
        metavar="DATE",
        help="judge monitoring as of this ISO date: a monitor study that ended before it "
        "is stale (the clock is never read; ADR-0027)",
    )


def head_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--expect-head",
        type=_head,
        action="append",
        default=None,
        metavar="DIGEST",
        help="a head of the evidence log kept outside it ('ykn evidence checkpoint' prints "
        "it); the log must still have it (repeatable; ADR-0028)",
    )


def add_evidence(commands: Commands) -> None:
    text = "evidence records and the audit of claims against them"
    group = commands.add_parser("evidence", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "derive claim support from the evidence log and apply a policy (offline)"
    sub = actions.add_parser("audit", help=text, description=text)
    config_option(sub)
    policy_option(sub)
    as_of_option(sub)
    head_option(sub)
    sub.add_argument(
        "--output", default=None, metavar="FILE", help="also write the report to FILE as JSON"
    )
    plain(sub, "evidence audit", cmd_evidence_audit)
    text = "list the events of the evidence log, so that one deleted later is missed"
    sub = actions.add_parser("checkpoint", help=text, description=text)
    config_option(sub)
    plain(sub, "evidence checkpoint", _cmd_evidence_checkpoint)
    text = "withdraw a record with a reason; the record, its artifact and the reason stay"
    sub = actions.add_parser("revoke", help=text, description=text)
    sub.add_argument("id", metavar="EV-ID", help="the evidence id, as the audit reports it")
    sub.add_argument("--reason", required=True, metavar="TEXT", help="kept in the log")
    sub.add_argument(
        "--source", default="ykn evidence revoke", metavar="TEXT", help="who or what withdraws it"
    )
    config_option(sub)
    plain(sub, "evidence revoke", _cmd_evidence_revoke)
