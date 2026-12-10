"""Condition logic with an explicit unknown. See provenance/02_contracts.md.

Missing information never becomes PASS. NOT_APPLICABLE is neutral: it is
skipped by both connectives and survives only when nothing else applies.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum


class Check(Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


def all_of(values: Iterable[Check]) -> Check:
    """Conjunction: any FAIL -> FAIL; all applicable PASS -> PASS; else UNKNOWN."""
    applicable = [v for v in values if v is not Check.NOT_APPLICABLE]
    if not applicable:
        return Check.NOT_APPLICABLE
    if Check.FAIL in applicable:
        return Check.FAIL
    if all(v is Check.PASS for v in applicable):
        return Check.PASS
    return Check.UNKNOWN


def any_of(values: Iterable[Check]) -> Check:
    """Disjunction: any PASS -> PASS; all applicable FAIL -> FAIL; else UNKNOWN."""
    applicable = [v for v in values if v is not Check.NOT_APPLICABLE]
    if not applicable:
        return Check.NOT_APPLICABLE
    if Check.PASS in applicable:
        return Check.PASS
    if all(v is Check.FAIL for v in applicable):
        return Check.FAIL
    return Check.UNKNOWN


def match_status(required: Iterable[Check]) -> str:
    """Map the conjunction of a method's conditions to a discovery class."""
    result = all_of(required)
    if result is Check.FAIL:
        return "incompatible"
    if result is Check.UNKNOWN:
        return "conditional"
    return "compatible"
