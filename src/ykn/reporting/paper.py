"""``paper.md``: material for the methods and V&V sections of a paper (external review P6).

Built from the same snapshot as ``audit.md``; nothing new is evaluated. Four
tables, each under a caption that states what the table shows:

1. **What each result rests on**: for every recorded output, the methods of
   its lineage, their references with locators and equation ids, the declared
   conditions, the commit and whether the lineage is complete.
2. **Model assumptions**: the declared conditions joined by id, with their
   kind and the methods that rest on them.
3. **Verification and validation matrix**: one row per claim, one column per
   evidence kind that occurs; a cell is the outcome and applicability of the
   records of that kind (``—`` when there is none). Problem rows come first.
4. **Before submission**: the open items a reviewer would find first,
   unsupported claims (with the smallest sets of evidence that would meet
   them), citations without a locator, references missing from the store, and
   incomplete lineages.

Order is never alphabetical where a natural order exists: claims by support
(``contradicted``, ``review_required``, ``unsupported``, ``supported``), then by
id. The text is a draft for the author: support holds only in the stated scope
and under the stated policy, and the file says so.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from ykn.reporting.markdown import md_escape

__all__ = ["to_paper"]

_MAX_ROWS: Final = 200
_SUPPORT_ORDER: Final = {"contradicted": 0, "review_required": 1, "unsupported": 2, "supported": 3}
_DASH: Final = "—"


def _table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    if not rows:
        return ["(none)"]
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows[:_MAX_ROWS]:
        lines.append(
            "| " + " | ".join(md_escape(c) if c not in (None, "") else _DASH for c in row) + " |"
        )
    if len(rows) > _MAX_ROWS:
        lines.append(f"\n{len(rows) - _MAX_ROWS} more row(s) are in the JSON files of the package.")
    return lines


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _results(snapshot: Mapping[str, Any]) -> tuple[str, list[list[object]]]:
    methods = {m["method_id"]: m for m in snapshot["methods"]}
    commit = snapshot["project"].get("commit") or "unknown"
    rows: list[list[object]] = []
    complete = 0
    for item in snapshot["lineage"]:
        report = item["report"]
        complete += bool(report["trace_complete"])
        cites = sorted(
            {
                f"{c['reference_id']} ({c.get('locator') or 'locator pending'})"
                for c in report.get("citations", [])
            }
        )
        conditions = sorted(
            {
                str(c.get("id"))
                for mid in report["methods"]
                for c in (methods.get(mid, {}).get("conditions") or [])
                if isinstance(c, dict)
            }
        )
        rows.append(
            [
                f"{item['output']} ({item['run_id']})",
                ", ".join(report["methods"]),
                "; ".join(cites),
                ", ".join(conditions),
                commit,
                "complete" if report["trace_complete"] else f"incomplete: {report.get('reason')}",
            ]
        )
    rows.sort(key=lambda r: (str(r[5]) == "complete", str(r[0])))
    caption = (
        f"Table 1. Lineage complete for {complete} of {_plural(len(rows), 'recorded result')}"
        if rows
        else "Table 1. No recorded result (record runs with ScientificSession)"
    )
    return caption, rows


def _assumptions(snapshot: Mapping[str, Any]) -> tuple[str, list[list[object]]]:
    joined: dict[str, dict[str, Any]] = {}
    for method in snapshot["methods"]:
        for c in method.get("conditions") or []:
            if not isinstance(c, dict) or not isinstance(c.get("id"), str):
                continue
            row = joined.setdefault(c["id"], {"kinds": set(), "methods": [], "text": set()})
            row["kinds"].add(str(c.get("kind")))
            row["methods"].append(method["method_id"])
            if c.get("description"):
                row["text"].add(str(c["description"]))
    rows: list[list[object]] = [
        [
            cid,
            "/".join(sorted(r["kinds"])),
            " / ".join(sorted(r["text"])),
            ", ".join(sorted(r["methods"])),
        ]
        for cid, r in joined.items()
    ]
    # Most widely shared first: those are the assumptions a reader must accept.
    rows.sort(key=lambda r: (-len(str(r[3]).split(", ")), str(r[0])))
    shared = sum(1 for r in rows if ", " in str(r[3]))
    caption = (
        f"Table 2. {_plural(len(rows), 'declared assumption')}, "
        f"{shared} shared by more than one method"
        if rows
        else "Table 2. No method declares a condition"
    )
    return caption, rows


def _matrix(snapshot: Mapping[str, Any]) -> tuple[str, list[str], list[list[object]]]:
    claims = sorted(
        snapshot["claims"],
        key=lambda c: (_SUPPORT_ORDER.get(c["support"], 9), c["claim_id"]),
    )
    kinds = sorted({e["kind"] for c in claims for e in c.get("evidence", []) if "kind" in e})
    rows: list[list[object]] = []
    for claim in claims:
        cells: dict[str, set[str]] = {}
        for e in claim.get("evidence", []):
            if "kind" in e:
                cells.setdefault(e["kind"], set()).add(
                    f"{e.get('outcome')}/{e.get('applicability')}"
                )
        rows.append(
            [claim["claim_id"], claim["support"]]
            + [", ".join(sorted(cells[k])) if k in cells else None for k in kinds]
        )
    supported = sum(1 for c in claims if c["support"] == "supported")
    caption = (
        f"Table 3. {supported} of {_plural(len(claims), 'claim')} supported "
        f"under the {snapshot['audit']['policy']} policy"
        if claims
        else "Table 3. No claim is declared"
    )
    return caption, ["Claim", "Support", *kinds], rows


def _open_items(snapshot: Mapping[str, Any]) -> list[list[object]]:
    rows: list[list[object]] = []
    for claim in sorted(
        snapshot["claims"], key=lambda c: (_SUPPORT_ORDER.get(c["support"], 9), c["claim_id"])
    ):
        if claim["support"] == "supported":
            continue
        routes = (claim.get("obligations") or {}).get("alternatives") or []
        need = " or ".join("+".join(r) for r in routes[:3] if r) or "; ".join(
            claim.get("required_evidence", [])
        )
        rows.append([f"claim {claim['support']}", claim["claim_id"], need])
    for c in snapshot["citations"]:
        if not c.get("locator"):
            rows.append(
                ["locator pending", f"{c['method_id']} -> {c['reference_id']}", "page or equation"]
            )
    for c in snapshot["citations"]:
        if not c.get("resolved"):
            rows.append(
                ["reference not in store", c["reference_id"], "add it to the reference store"]
            )
    for item in snapshot["lineage"]:
        report = item["report"]
        if not report["trace_complete"]:
            rows.append(
                [
                    "lineage incomplete",
                    f"{item['output']} ({item['run_id']})",
                    ", ".join(report.get("reasons") or [str(report.get("reason"))]),
                ]
            )
    return rows


def to_paper(snapshot: Mapping[str, Any]) -> str:
    """The text of ``paper.md`` for ``snapshot``."""
    export = snapshot["export"]
    project = snapshot["project"]
    lines = [
        "# Methods and V&V material",
        "",
        f"Project {md_escape(project.get('name') or '(unnamed)')} "
        f"{md_escape(project.get('version') or '')}, commit "
        f"{md_escape(project.get('commit') or 'unknown')} "
        f"({md_escape(project.get('work_tree'))}); catalog "
        f"{md_escape(export.get('catalog_digest') or 'none')}; policy "
        f"{md_escape(export['policy'])}.",
        "",
        "A draft for the author. `supported` holds only within the stated scope and under the "
        "stated policy; a declared assumption is not checked by this file.",
        "",
        "## 1. What each result rests on",
        "",
    ]
    caption, rows = _results(snapshot)
    lines += [
        caption,
        "",
        *_table(["Result", "Methods", "Sources", "Assumptions", "Commit", "Lineage"], rows),
    ]
    lines += ["", "## 2. Model assumptions", ""]
    caption, rows = _assumptions(snapshot)
    lines += [caption, "", *_table(["Condition", "Kind", "Statement", "Methods"], rows)]
    lines += ["", "## 3. Verification and validation", ""]
    caption, headers, rows = _matrix(snapshot)
    lines += [
        caption,
        "",
        *_table(headers, rows),
        "",
        "A cell is outcome/applicability of the records of that kind; only applicable "
        "records count.",
    ]
    lines += ["", "## 4. Before submission", ""]
    rows = _open_items(snapshot)
    lines += [
        f"Table 4. {_plural(len(rows), 'open item')}" if rows else "Table 4. No open item found",
        "",
        *_table(["Item", "Where", "What would close it"], rows),
        "",
        "References: `references.bib` when the bibtex format is exported.",
        "",
    ]
    return "\n".join(lines)
