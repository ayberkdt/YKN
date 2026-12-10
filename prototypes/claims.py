"""Evidence requirement expressions and derived claim status.

See provenance/04_evidence.md. A requirement is one of
  {"kind": "<evidence kind>"}          leaf
  {"all_of": [requirement, ...]}
  {"any_of": [requirement, ...]}
Evidence items are dicts with ``kind``, ``outcome`` and ``applicability``.
No field such as ``verified=True`` exists: status is always derived.
"""

from __future__ import annotations

from typing import Any

Requirement = dict[str, Any]
Evidence = dict[str, str]


def _counts(item: Evidence) -> bool:
    return item["applicability"] == "applicable"


def satisfied(requirement: Requirement, evidence: list[Evidence]) -> tuple[bool, list[str]]:
    """Return (satisfied, missing leaf descriptions)."""
    # Exactly one form per node: a second key would be silently ignored otherwise.
    if not isinstance(requirement, dict) or len(requirement) != 1:
        raise ValueError(f"a requirement has exactly one of kind, all_of, any_of: {requirement!r}")
    if "kind" in requirement:
        kind = requirement["kind"]
        if not isinstance(kind, str) or not kind:
            raise ValueError(f"'kind' is a nonempty string: {kind!r}")
        same = [e for e in evidence if e["kind"] == kind]
        if any(_counts(e) and e["outcome"] == "pass" for e in same):
            return True, []
        if not same:
            return False, [f"{kind}: missing"]
        states = sorted({f"{e['outcome']}/{e['applicability']}" for e in same})
        return False, [f"{kind}: {', '.join(states)}"]
    for form in ("all_of", "any_of"):
        # An empty conjunction would be vacuously satisfied: support with no evidence at all.
        if form in requirement and not (isinstance(requirement[form], list) and requirement[form]):
            raise ValueError(f"'{form}' is a nonempty list of requirements")
    if "all_of" in requirement:
        parts = [satisfied(r, evidence) for r in requirement["all_of"]]
        return all(ok for ok, _ in parts), [m for ok, miss in parts if not ok for m in miss]
    if "any_of" in requirement:
        parts = [satisfied(r, evidence) for r in requirement["any_of"]]
        if any(ok for ok, _ in parts):
            return True, []
        return False, [m for _, miss in parts for m in miss]
    raise ValueError(f"unknown requirement form: {requirement!r}")


def claim_status(requirement: Requirement, evidence: list[Evidence]) -> tuple[str, list[str]]:
    """Derive support. Applicable negative evidence is never hidden by other support."""
    ok, missing = satisfied(requirement, evidence)
    refuted = sorted(
        e["kind"] for e in evidence if _counts(e) and e["outcome"] == "fail"
    )
    if refuted and ok:
        return "review_required", [f"{k}: applicable fail" for k in refuted]
    if refuted:
        return "contradicted", [f"{k}: applicable fail" for k in refuted] + missing
    if ok:
        return "supported", []
    return "unsupported", missing
