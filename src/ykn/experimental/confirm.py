"""Confirm an impact report's output alarms by a re-run (``revalidate confirm``).

:func:`ykn.experimental.impact.analyze_impact` predicts; it flags every output
a changed node can reach. This module takes that report and the comparison of
the recorded run (``before``) with a run of the same workflow after the change
(``after``, :func:`ykn.tracing.compare.compare_runs`) and splits the flagged
outputs of that run:

- ``cleared``: the re-run reproduced the output bit for bit; it needs no
  revalidation for the recorded inputs.
- ``confirmed``: the output changed.
- ``still_flagged``: the comparison could not decide (no digest, a missing
  output, an incomplete run, or a nondeterministic output).

Only outputs of the ``before`` run are touched; claims, notes and outputs of
other runs stay as the report has them, because a re-run of one workflow says
nothing about them. A cleared output is cleared for the recorded inputs only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ykn.experimental.impact import needs_revalidation

__all__ = ["confirm_impact"]


def confirm_impact(report: Mapping[str, Any], comparison: Mapping[str, Any]) -> dict[str, Any]:
    """Split the flagged outputs of ``comparison['before']``; see the module docstring."""
    run_id = comparison["before"]
    outcome = {row["output"]: row for row in comparison["outputs"]}
    prefix = f"output:{run_id}/"
    rows = []
    for result in report["results"]:
        node = result["node"]
        if not node.startswith(prefix) or not needs_revalidation(result):
            continue
        row = outcome.get(node.removeprefix(prefix))
        found = "undetermined" if row is None else row["outcome"]
        verdict = {"unchanged": "cleared", "changed": "confirmed"}.get(found, "still_flagged")
        rows.append(
            {
                "node": node,
                "predicted": result["status"],
                "rerun": found,
                "verdict": verdict,
                "reason": "output not in the comparison" if row is None else row["reason"],
            }
        )
    counts = {
        v: sum(r["verdict"] == v for r in rows) for v in ("confirmed", "still_flagged", "cleared")
    }
    return {
        "run": run_id,
        "after": comparison["after"],
        "repeat": comparison.get("repeat"),
        "outputs": rows,
        "counts": counts,
        "needs_revalidation": sorted(r["node"] for r in rows if r["verdict"] != "cleared"),
        "untouched": sorted(
            r["node"]
            for r in report["results"]
            if needs_revalidation(r) and not r["node"].startswith(prefix)
        ),
        "note": "cleared for the recorded inputs only; claims, notes and other runs keep "
        "the predicted status",
    }
