"""Hand-written workflow templates: ``ykn workflow``."""

from __future__ import annotations

import argparse
import hashlib
import re
from typing import TYPE_CHECKING

from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.catalog.query import DEFAULT_LIMIT as FIND_DEFAULT_LIMIT
from ykn.catalog.query import MAX_LIMIT as FIND_MAX_LIMIT
from ykn.catalog.query import QueryError
from ykn.catalog.workflows import (
    DEFAULT_CANDIDATES_PER_STEP,
    WorkflowTemplate,
    load_templates,
    plan_workflow,
)
from ykn.commands.catalog import open_catalog
from ykn.commands.methods import read_known
from ykn.commands.shell import (
    CommandError,
    ExitCode,
    Reply,
    catalog_option,
    clip,
    config_option,
    plain,
)

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _templates() -> list[WorkflowTemplate]:
    try:
        return load_templates()
    except (SchemaError, OSError) as exc:
        raise CommandError(
            f"the workflow templates are invalid: {exc}", kind="template_invalid"
        ) from None


def _template(template_id: str) -> WorkflowTemplate:
    for template in _templates():
        if template.template_id == template_id:
            return template
    raise CommandError(f"no workflow template {template_id!r}", kind="unknown_template")


def _cmd_workflow_list(args: argparse.Namespace) -> Reply:
    templates = _templates()
    ids = [t.template_id for t in templates]
    binding = hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()[:16]
    offset = 0
    if args.cursor is not None:
        match = re.fullmatch(r"w1\.([1-9][0-9]{0,4})\.([0-9a-f]{16})", args.cursor)
        if match is None or match.group(2) != binding:
            raise CommandError(
                "the cursor belongs to another template list; list again without --cursor",
                kind="bad_cursor",
            )
        offset = int(match.group(1))
    page = templates[offset : offset + args.limit]
    end = offset + len(page)
    following = f"w1.{end}.{binding}" if end < len(templates) else None
    payload = {
        "command": "workflow list",
        "limit": args.limit,
        "total": len(templates),
        "templates": [t.summary() for t in page],
    }
    lines = [f"{t.template_id}: {t.document['title']}" for t in page]
    if following:
        lines.append(f"more: --cursor {following}")
    return Reply(ExitCode.OK, payload, lines, [], following)


def _cmd_workflow_show(args: argparse.Namespace) -> Reply:
    template = _template(args.id)
    payload = {"command": "workflow show", "template": dict(template.document)}
    lines = [f"{template.template_id}: {template.document['title']}"]
    for step in template.document["steps"]:
        lines.append(f"  {step['step_id']} [{step['kind']}] {step.get('operation', '')}")
    return Reply(ExitCode.OK, payload, lines)


def _cmd_workflow_plan(args: argparse.Namespace) -> Reply:
    template = _template(args.id)
    known = read_known(args.known)
    warnings: list[str] = []
    catalog: Catalog | None
    try:
        catalog, warnings = open_catalog(args)
    except CommandError as exc:
        if exc.kind != "catalog_not_found":
            raise
        catalog = None
        warnings = [clip(f"no code catalog: {exc.message}; every operation step is blocked")]
    try:
        plan = plan_workflow(template, catalog, known=known, candidates_per_step=args.candidates)
    except QueryError as exc:
        raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    payload = {"command": "workflow plan", "limit": args.candidates, "plan": plan}
    lines = [f"{template.template_id}: {plan['status']} (nothing was run)"]
    for step in plan["steps"]:
        best = step["candidates"][0]["method_id"] if step["candidates"] else "-"
        lines.append(f"  {step['step_id']}: {step['status']}  best candidate {best}")
        lines.extend(f"      {r}" for r in step["reasons"])
    for problem in plan["template_problems"]:
        lines.append(f"template problem: {problem}")
    for node in plan["assessment_nodes"]:
        lines.append(f"assess [{node['assessment']}] {node['node_id']}")
    return Reply(
        ExitCode.OK, payload, lines, warnings, None, None if catalog is None else catalog.digest
    )


def _template_limit(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or not 1 <= int(text) <= FIND_MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {FIND_MAX_LIMIT}")
    return int(text)


def add_workflow(commands: Commands) -> None:
    text = "hand-written workflow templates and their deterministic plans (nothing is run)"
    group = commands.add_parser("workflow", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")
    text = "the packaged workflow templates"
    sub = actions.add_parser("list", help=text, description=text)
    sub.add_argument(
        "--limit",
        type=_template_limit,
        default=FIND_DEFAULT_LIMIT,
        help=f"templates per page, 1 to {FIND_MAX_LIMIT} (default: {FIND_DEFAULT_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    plain(sub, "workflow list", _cmd_workflow_list)
    text = "one workflow template"
    sub = actions.add_parser("show", help=text, description=text)
    sub.add_argument("id", metavar="TEMPLATE_ID")
    plain(sub, "workflow show", _cmd_workflow_show)
    text = (
        "candidate methods per step and the assessment nodes; incompatible gates block the "
        "plan; no step is run"
    )
    sub = actions.add_parser("plan", help=text, description=text)
    sub.add_argument("id", metavar="TEMPLATE_ID")
    sub.add_argument("--known", default=None, metavar="FILE", help="known conditions (JSON)")
    sub.add_argument(
        "--candidates",
        type=_template_limit,
        default=DEFAULT_CANDIDATES_PER_STEP,
        help=f"candidates per step, 1 to {FIND_MAX_LIMIT} (default: {DEFAULT_CANDIDATES_PER_STEP})",
    )
    catalog_option(sub, "catalog file")
    config_option(sub)
    plain(sub, "workflow plan", _cmd_workflow_plan)
