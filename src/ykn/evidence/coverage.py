"""Scientific verification coverage of a claim's target scope (ADR-0015).

Code coverage says which lines ran. This module says which *scenarios* of a
claim's target scope some evidence record covers on its own, and with what
form of evidence. It reads what ``evidence audit`` already decided (the
counted records of each claim and their scopes) and never widens a scope.

The target scope of a claim (its ``scope``, see :mod:`ykn.evidence.scope`) is
split into scenarios: every combination of the listed values of its ``set``
and ``points`` dimensions, with each ``interval``, ``any``, ``version_range``
or ``quantity`` dimension kept whole. A scenario is

- ``covered`` when a counted passing record's scope contains it
  (:func:`ykn.evidence.scope.contains` is ``"true"``) and no counted record
  that contains it failed;
- ``failed`` when a counted record that contains it failed;
- ``unknown`` when no record is known to contain it but some record may
  (containment ``"unknown"``, for example a dimension the record does not
  state);
- ``uncovered`` otherwise.

Records are never combined: a test at 3 dimensions and 1 sigma and a test at 6
dimensions and 3 sigma cover those two scenarios and not 6 dimensions at
1 sigma. Tested points never cover an interval. Each covering record is given
its *form*:

=========================  ====================================================
form                       evidence kinds
=========================  ====================================================
``proof``                  ``formal_proof``, ``analytic_derivation``
``certified_region``       ``certified_numeric_bound``
``physical_validation``    ``experimental_validation``
``convergence``            ``convergence_study``
``tested_points``          ``code_test``, ``independent_numerical_test``,
                           ``benchmark``
=========================  ====================================================

Review kinds (reference, source text, equation to code, data licence) are
about the method, not a region of inputs; they are listed per claim under
``region_free`` and cover no scenario. A covered scenario is not a validated
one: the form says what the record shows there, and a passing test at a point
says nothing about its neighbours. No single coverage percentage is
reported.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn.evidence.scope import contains

__all__ = [
    "FORM_OF_KIND",
    "MAX_SCENARIOS",
    "STATUSES",
    "claim_coverage",
    "coverage",
    "gaps",
    "matrix_rows",
    "scenarios",
]

#: The form of evidence each kind gives for the scenarios its scope contains.
FORM_OF_KIND: Final = {
    "formal_proof": "proof",
    "analytic_derivation": "proof",
    "certified_numeric_bound": "certified_region",
    "experimental_validation": "physical_validation",
    "convergence_study": "convergence",
    "code_test": "tested_points",
    "independent_numerical_test": "tested_points",
    "benchmark": "tested_points",
}
#: Scenario statuses, in the order they are counted.
STATUSES: Final = ("failed", "uncovered", "unknown", "covered")
#: Most scenarios one claim is split into.
MAX_SCENARIOS: Final = 4096

_SPLIT: Final = ("set", "points")


def scenarios(target: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The scenarios of a target scope (module docstring); ``[{}]`` for an empty scope.

    Raises :class:`ValueError` past :data:`MAX_SCENARIOS`.
    """
    axes: list[list[tuple[str, Any]]] = []
    count = 1
    for name in sorted(target):
        constraint = target[name]
        kind = next(iter(constraint)) if isinstance(constraint, Mapping) and constraint else None
        if kind in _SPLIT:
            values = list(constraint[kind])
            axes.append([(name, {kind: [v]}) for v in values])
            count *= max(len(values), 1)
        else:
            axes.append([(name, constraint)])
        if count > MAX_SCENARIOS:
            raise ValueError(f"the target scope has more than {MAX_SCENARIOS} scenarios")
    return [dict(combo) for combo in itertools.product(*axes)]


def _contained(record: Mapping[str, Any], scenario: Mapping[str, Any]) -> str:
    try:
        return contains(record.get("scope") or {}, scenario)
    except ValueError:
        return "unknown"


def claim_coverage(claim: Mapping[str, Any]) -> dict[str, Any]:
    """The coverage of one audit claim row (``evidence audit``'s ``claims`` entry)."""
    target = claim.get("scope") or {}
    # a record the audit does not count, or one made against another revision, covers nothing
    counted = [
        e
        for e in claim.get("evidence", ())
        if e.get("counted") and e.get("applicability") != "stale"
    ]
    regional = [e for e in counted if e.get("kind") in FORM_OF_KIND]
    region_free = sorted({str(e.get("kind")) for e in counted if e.get("kind") not in FORM_OF_KIND})
    rows = []
    for scenario in scenarios(target):
        holding = [e for e in regional if _contained(e, scenario) == "true"]
        maybe = [e for e in regional if _contained(e, scenario) == "unknown"]
        failed = [e for e in holding if e.get("outcome") == "fail"]
        passed = [e for e in holding if e.get("outcome") == "pass"]
        if failed:
            status = "failed"
        elif passed:
            status = "covered"
        elif maybe:
            status = "unknown"
        else:
            status = "uncovered"
        rows.append(
            {
                "scenario": scenario,
                "status": status,
                "forms": sorted({FORM_OF_KIND[str(e["kind"])] for e in passed}),
                "by": sorted(str(e.get("evidence_id")) for e in passed + failed),
                "maybe": sorted(str(e.get("evidence_id")) for e in maybe),
            }
        )
    counts = {s: sum(r["status"] == s for r in rows) for s in STATUSES}
    return {
        "claim_id": claim.get("claim_id"),
        "method_id": claim.get("method_id"),
        "support": claim.get("support"),
        "target": target,
        "target_declared": bool(target),
        "dimensions": sorted(target),
        "scenarios": rows,
        "counts": counts,
        "region_free": region_free,
        "considered": len(regional),
    }


def coverage(claims: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Coverage of every claim of an audit report; see the module docstring."""
    rows = []
    for claim in claims:
        try:
            rows.append(claim_coverage(claim))
        except ValueError as exc:
            rows.append(
                {
                    "claim_id": claim.get("claim_id"),
                    "method_id": claim.get("method_id"),
                    "support": claim.get("support"),
                    "target": claim.get("scope") or {},
                    "error": str(exc),
                }
            )
    return {
        "claims": rows,
        "note": "a scenario is covered when one counted record's scope contains it; records "
        "are never combined, tested points never cover an interval, and a covered scenario "
        "is not a validated one",
    }


_GAP_OF_STATUS: Final = {
    "uncovered": "missing_scenario",
    "unknown": "unknown_applicability",
    "failed": "contradicting_evidence",
}


def gaps(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The evidence gaps of a :func:`coverage` report, one row per scenario or claim.

    Only *evidence* gaps: a scenario no record covers, one whose coverage is
    unknown, one a record contradicts, and a claim without a target scope or
    without a record that covers a region. They are not literature gaps; a
    missing record says nothing about what is known elsewhere.
    """
    out: list[dict[str, Any]] = []
    for claim in report.get("claims", ()):
        cid = claim.get("claim_id")
        if "error" in claim:
            out.append({"claim_id": cid, "gap": "target_too_large", "detail": claim["error"]})
            continue
        if not claim["target_declared"]:
            out.append(
                {
                    "claim_id": cid,
                    "gap": "no_target_scope",
                    "detail": "the claim declares no scope; every record covers it trivially",
                }
            )
        if not claim["considered"]:
            out.append(
                {
                    "claim_id": cid,
                    "gap": "no_regional_evidence",
                    "detail": "no counted test, bound, proof or validation record",
                }
            )
        for row in claim["scenarios"]:
            kind = _GAP_OF_STATUS.get(row["status"])
            if kind is None:
                continue
            out.append(
                {
                    "claim_id": cid,
                    "gap": kind,
                    "scenario": row["scenario"],
                    "evidence": row["by"] or row["maybe"],
                }
            )
    return out


def matrix_rows(report: Mapping[str, Any]) -> Sequence[dict[str, Any]]:
    """One row per claim: counts of scenarios by status and the forms that cover them."""
    rows = []
    for claim in report.get("claims", ()):
        if "error" in claim:
            continue
        forms = sorted({f for r in claim["scenarios"] for f in r["forms"]})
        rows.append(
            {
                "claim_id": claim["claim_id"],
                "scenarios": len(claim["scenarios"]),
                **claim["counts"],
                "forms": forms,
            }
        )
    return rows
