"""The human audit report ``audit.md`` (provenance/08_interop.md, "Rapor bölümleri").

The header carries the result identity, the generation date, the commit and
digests, the run mode (policy), the purpose, scope and tolerance; the eight
sections follow in the documented order. There is no single confidence score;
``supported`` is always relative to scope and policy, and a missing numeric
error budget is written ``not established``.

Every piece of text that comes from project files is untrusted: it is escaped
so that the report renders no HTML, runs no script and cannot inject Markdown
structure (links, images, headings, tables), and a terminal that shows the file
obeys no control character in it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn._core.text import visible

__all__ = ["md_escape", "to_markdown"]

_MD_SPECIAL: Final = frozenset("\\`*_[]|~#!")
_MAX_CELL: Final = 200
_MAX_ROWS: Final = 200


def md_escape(value: object, size: int = _MAX_CELL) -> str:
    """Plain, escaped, single-line text of ``value``: no HTML, no Markdown structure."""
    text = "" if value is None else str(value)
    text = visible(" ".join(text.split()))
    if len(text) > size:
        text = text[: size - 3] + "..."
    out = []
    for ch in text:
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch in _MD_SPECIAL:
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    count = 0
    total = 0
    for row in rows:
        total += 1
        if count < _MAX_ROWS:
            lines.append("| " + " | ".join(md_escape(cell) for cell in row) + " |")
            count += 1
    if total == 0:
        return ["(none)"]
    if total > count:
        lines.append(f"\n{total - count} more row(s) are in the JSON files of the package.")
    return lines


def to_markdown(snapshot: Mapping[str, Any], *, purpose: str | None = None) -> str:
    """The text of ``audit.md`` for ``snapshot``."""
    export = snapshot["export"]
    project = snapshot["project"]
    audit = snapshot["audit"]
    lines: list[str] = ["# Audit report", ""]
    header = [
        ("Result", ", ".join(export["run_ids"]) or "no recorded run"),
        ("Generated", export["generated_at"]),
        ("Project", f"{project.get('name') or '(unnamed)'} {project.get('version') or ''}"),
        ("Commit", project.get("commit") or "unknown"),
        ("Work tree", project.get("work_tree")),
        ("Catalog digest", export.get("catalog_digest") or "none"),
        ("Run mode (policy)", export["policy"]),
        ("Purpose", purpose or "not stated"),
        ("Scope", "per claim; see section 4"),
        ("Tolerance", "per claim scope; not stated globally"),
        ("Privacy profile", export["profile"]),
    ]
    lines += _table(["Field", "Value"], header)
    lines += [
        "",
        "No single confidence score is given. `supported` holds only within the stated "
        "scope and under the stated policy.",
        "",
        "## 1. Results and units",
        "",
    ]
    rows = []
    for item in snapshot["lineage"]:
        report = item["report"]
        value_id = report["values"][-1] if report.get("values") else None
        rows.append(
            [
                item["run_id"],
                item["output"],
                value_id,
                "unit not recorded by the trace",
                "complete" if report["trace_complete"] else f"incomplete ({report.get('reason')})",
            ]
        )
    lines += _table(["Run", "Output", "Value", "Unit", "Lineage"], rows)
    lines += ["", "## 2. Sources and equations", ""]
    lines += _table(
        ["Method", "Reference", "Locator", "Equation", "Relation", "Review", "Resolved"],
        (
            [
                c["method_id"],
                c["reference_id"],
                c.get("locator") or "pending",
                c.get("equation_id") or "",
                c.get("relation"),
                f"{c.get('review')} ({c.get('reviewer_independence') or 'unstated'})",
                "yes" if c.get("resolved") else "no",
            ]
            for c in snapshot["citations"]
        ),
    )
    lines += ["", "## 3. Conditions", ""]
    lines.append(
        "The export evaluates no condition (it has no input data); a declared condition is "
        "`unknown` unless a run recorded its check."
    )
    lines.append("")
    recorded: dict[tuple[str, str], str] = {}
    for run in snapshot["runs"]:
        for event in run["events"]:
            if event["kind"] == "operation":
                for cid, check in event.get("checks", {}).items():
                    value = check if isinstance(check, str) else check.get("check", "unknown")
                    recorded[(event["method_id"], cid)] = str(value)
    condition_rows = []
    for method in snapshot["methods"]:
        for c in method.get("conditions") or []:
            if isinstance(c, dict):
                condition_rows.append(
                    [
                        method["method_id"],
                        c.get("id"),
                        c.get("kind"),
                        recorded.get((method["method_id"], str(c.get("id"))), "unknown"),
                    ]
                )
    lines += _table(["Method", "Condition", "Kind", "Check"], condition_rows)
    lines += ["", "## 4. Evidence", ""]
    lines += _table(
        ["Evidence", "Claim", "Kind", "Outcome", "Status", "Executed", "Subject revision"],
        (
            [
                s["evidence_id"],
                (s.get("evidence") or {}).get("claim_id"),
                (s.get("evidence") or {}).get("kind"),
                (s.get("evidence") or {}).get("outcome"),
                s["status"] + (" (disputed)" if s.get("disputed") else ""),
                (s.get("evidence") or {}).get("executed_at"),
                (s.get("evidence") or {}).get("subject_revision"),
            ]
            for s in snapshot["evidence"]
        ),
    )
    log = snapshot["evidence_log"]
    head = ", ".join(log["heads"]) or "none (no checkpoint)"
    lines += ["", f"Evidence log head: {head}; events after it: {log['unlisted_events']}.", ""]
    lines += _table(
        ["Claim", "Support", "Unmet requirement"],
        (
            [c["claim_id"], c["support"], "; ".join(c.get("required_evidence", []))]
            for c in snapshot["claims"]
        ),
    )
    lines += ["", "## 5. Error budget", "", "not established", ""]
    lines += ["## 6. Completeness, exclusions and unresolved risks", ""]
    risks: list[list[object]] = []
    for item in snapshot["lineage"]:
        report = item["report"]
        if not report["trace_complete"]:
            risks.append(["trace gap", f"{item['run_id']} {item['output']}", report["reason"]])
    for d in audit["diagnostics"]:
        subject = d.get("subject") or d["path"]
        if d["code"].startswith("SE2"):
            risks.append(["source conflict", subject, f"{d['code']} {d['message']}"])
    for m in audit["methods"]:
        if not m["supported"]:
            why = "not every claim supported or a condition unknown"
            risks.append(["unsupported method", m["method_id"], why])
    for d in audit["diagnostics"]:
        subject = d.get("subject") or d["path"]
        if not d["code"].startswith("SE2"):
            risks.append([f"{d['severity']} {d['code']}", subject, d["message"]])
    for w in snapshot.get("warnings", []):
        risks.append(["export", "", w])
    redacted = ", ".join(export.get("redacted", []))
    risks.append(["excluded", "profile " + export["profile"], f"left out: {redacted}"])
    lines += _table(["Kind", "Subject", "Detail"], risks)
    env = snapshot["environment"]
    lines += ["", "## 7. Reproduction commands and environment", ""]
    lines += _table(
        ["Field", "Value"],
        [
            ["Python", f"{env['implementation']} {env['python']}"],
            ["Platform", env["platform"]],
            ["ykn", env["ykn_version"]],
            ["Commit", env.get("commit") or "unknown"],
        ],
    )
    lines.append("")
    lines += ["Commands:", ""]
    # An indented code block interprets nothing; only a line break could leave it.
    lines += [f"    {' '.join(str(cmd).split())}" for cmd in env["reproduce"]]
    lines += [
        "",
        "## 8. Affected outputs and revalidation",
        "",
        "No impact analysis is recorded (impact and revalidation planning are phase P7).",
        "",
    ]
    return "\n".join(lines)
