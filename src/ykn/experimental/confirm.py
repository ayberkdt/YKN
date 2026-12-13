"""Confirm an impact report's alarms by re-running (``revalidate confirm``).

:func:`ykn.experimental.impact.analyze_impact` predicts; it flags every output
and claim a changed node can reach. This module splits those alarms with what
a re-run after the change actually showed:

- outputs of the recorded run, from the comparison of that run (``before``)
  with a run of the same workflow after the change
  (:func:`ykn.tracing.compare.compare_runs`);
- claims, from the outcomes of the tests registered for each claim, before
  and after the change (JUnit XML, :func:`parse_junit`).

Each flagged result becomes

- ``cleared``: the re-run reproduced it (same output digest; every registered
  test of the claim ran both times with the same outcome);
- ``confirmed``: it changed (another digest; some test changed its outcome);
- ``still_flagged``: the re-run could not decide (no digest, a missing or
  nondeterministic output, an incomplete run; a claim without registered
  tests, or a test that was skipped or did not run).

Results neither source covers (notes, outputs of other runs, claims without a
test mapping) keep the predicted status and are listed under ``untouched``.
A cleared output holds for the recorded inputs only; a cleared claim holds for
what its tests check, which is the evidence the claim already rested on.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn.experimental.impact import needs_revalidation

__all__ = ["TEST_OUTCOMES", "confirm_impact", "parse_cases", "parse_junit"]

#: Outcomes :func:`parse_junit` gives a test.
TEST_OUTCOMES: Final = ("passed", "failed", "skipped")
_VERDICTS: Final = ("confirmed", "still_flagged", "cleared")


def parse_junit(data: bytes) -> dict[str, str]:
    """Test id (``classname::name``) to ``passed``, ``failed`` or ``skipped``.

    A test case with a ``failure`` or ``error`` child failed; with a
    ``skipped`` child it was skipped; otherwise it passed. A test id seen
    twice keeps the worse outcome (failed over skipped over passed).
    Raises :class:`ValueError` for a document that is not JUnit XML.
    """
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"not XML: {exc}") from None
    if root.tag not in ("testsuites", "testsuite"):
        raise ValueError(f"not JUnit XML: root element {root.tag!r}")
    rank = {"passed": 0, "skipped": 1, "failed": 2}
    out: dict[str, str] = {}
    for case in root.iter("testcase"):
        key = f"{case.get('classname', '')}::{case.get('name', '')}"
        tags = {child.tag for child in case}
        outcome = (
            "failed"
            if tags & {"failure", "error"}
            else "skipped"
            if "skipped" in tags
            else "passed"
        )
        if rank[outcome] >= rank[out.get(key, "passed")]:
            out[key] = outcome
    return out


def parse_cases(document: object) -> dict[str, list[str]]:
    """Claim id to its test ids, from ``[{"claim_id": ..., "cases": [...]}, ...]``.

    Other keys of each item are ignored, so a richer registry (such as one
    that also names the evidence kind and scope) can be passed as is.
    """
    if not isinstance(document, list):
        raise ValueError("cases: expected a list of {claim_id, cases} objects")
    out: dict[str, list[str]] = {}
    for i, item in enumerate(document):
        if not isinstance(item, Mapping):
            raise ValueError(f"cases[{i}]: expected an object")
        claim, cases = item.get("claim_id"), item.get("cases")
        if not isinstance(claim, str) or not claim:
            raise ValueError(f"cases[{i}].claim_id: expected a non-empty string")
        if not isinstance(cases, list) or not all(isinstance(c, str) and c for c in cases):
            raise ValueError(f"cases[{i}].cases: expected a list of test ids")
        out.setdefault(claim, []).extend(cases)
    return out


def _claim_row(
    node: str,
    result: Mapping[str, Any],
    tests: Sequence[str],
    before: Mapping[str, str],
    after: Mapping[str, str],
) -> dict[str, Any]:
    pairs = {t: (before.get(t, "not_run"), after.get(t, "not_run")) for t in tests}
    if not tests:
        verdict, why = "still_flagged", "no registered test"
    elif any("skipped" in p or "not_run" in p for p in pairs.values()):
        verdict, why = "still_flagged", "a registered test was skipped or did not run"
    elif any(a != b for a, b in pairs.values()):
        verdict, why = "confirmed", "a registered test changed its outcome"
    else:
        verdict, why = "cleared", "every registered test gave the same outcome"
    return {
        "node": node,
        "predicted": result["status"],
        "verdict": verdict,
        "reason": why,
        "tests": {t: {"before": a, "after": b} for t, (a, b) in sorted(pairs.items())},
    }


def _counts(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    listed = list(rows)
    return {v: sum(r["verdict"] == v for r in listed) for v in _VERDICTS}


def confirm_impact(
    report: Mapping[str, Any],
    comparison: Mapping[str, Any] | None = None,
    *,
    cases: Mapping[str, Sequence[str]] | None = None,
    tests_before: Mapping[str, str] | None = None,
    tests_after: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Split the flagged results of ``report``; see the module docstring.

    ``comparison`` covers the outputs of its ``before`` run; ``cases`` with
    ``tests_before`` and ``tests_after`` cover the claims it names.
    """
    if cases is not None and (tests_before is None or tests_after is None):
        raise ValueError("cases need both tests_before and tests_after")
    prefix = None if comparison is None else f"output:{comparison['before']}/"
    outcome = {} if comparison is None else {r["output"]: r for r in comparison["outputs"]}
    outputs: list[dict[str, Any]] = []
    claims: list[dict[str, Any]] = []
    untouched: list[str] = []
    for result in report["results"]:
        if not needs_revalidation(result):
            continue
        node = result["node"]
        if prefix is not None and node.startswith(prefix):
            row = outcome.get(node.removeprefix(prefix))
            found = "undetermined" if row is None else row["outcome"]
            verdict = {"unchanged": "cleared", "changed": "confirmed"}.get(found, "still_flagged")
            outputs.append(
                {
                    "node": node,
                    "predicted": result["status"],
                    "rerun": found,
                    "verdict": verdict,
                    "reason": "output not in the comparison" if row is None else row["reason"],
                }
            )
        elif cases is not None and node.removeprefix("claim:") in cases and node[:6] == "claim:":
            tests = cases[node.removeprefix("claim:")]
            claims.append(_claim_row(node, result, tests, tests_before or {}, tests_after or {}))
        else:
            untouched.append(node)
    return {
        "run": None if comparison is None else comparison["before"],
        "after": None if comparison is None else comparison["after"],
        "repeat": None if comparison is None else comparison.get("repeat"),
        "outputs": outputs,
        "claims": claims,
        "counts": {"outputs": _counts(outputs), "claims": _counts(claims)},
        "needs_revalidation": sorted(
            [r["node"] for r in [*outputs, *claims] if r["verdict"] != "cleared"] + untouched
        ),
        "untouched": sorted(untouched),
        "note": "outputs are cleared for the recorded inputs only, claims for what their "
        "registered tests check; untouched results keep the predicted status",
    }
