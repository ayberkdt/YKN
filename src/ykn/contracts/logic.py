"""Condition logic with an explicit unknown (provenance/02_contracts.md, SSS-PRV-003).

Ported from ``prototypes/logic3.py`` (ROADMAP P2.4). Missing information never
becomes ``pass``. ``not_applicable`` is neutral: both connectives skip it, and
it survives only when nothing else applies (or the input is empty).

A ``not_applicable`` result must name the explicit rule that makes the
condition inapplicable: :class:`ConditionResult` refuses one without a reason.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ykn._core.enums import Check, Match

__all__ = ["Check", "ConditionResult", "Match", "all_of", "any_of", "match_status"]


def _checks(values: Iterable[Check]) -> list[Check]:
    out = []
    for value in values:
        if not isinstance(value, Check):
            # A bare string such as "pass" would compare equal to Check.PASS; refuse
            # it so that an unvalidated value can never be counted as a result.
            raise TypeError(f"expected a Check, not {value!r}")
        out.append(value)
    return out


def all_of(values: Iterable[Check]) -> Check:
    """Conjunction: any FAIL -> FAIL; all applicable PASS -> PASS; else UNKNOWN."""
    applicable = [v for v in _checks(values) if v is not Check.NOT_APPLICABLE]
    if not applicable:
        return Check.NOT_APPLICABLE
    if Check.FAIL in applicable:
        return Check.FAIL
    if all(v is Check.PASS for v in applicable):
        return Check.PASS
    return Check.UNKNOWN


def any_of(values: Iterable[Check]) -> Check:
    """Disjunction: any PASS -> PASS; all applicable FAIL -> FAIL; else UNKNOWN."""
    applicable = [v for v in _checks(values) if v is not Check.NOT_APPLICABLE]
    if not applicable:
        return Check.NOT_APPLICABLE
    if Check.PASS in applicable:
        return Check.PASS
    if all(v is Check.FAIL for v in applicable):
        return Check.FAIL
    return Check.UNKNOWN


def match_status(required: Iterable[Check]) -> Match:
    """Map the conjunction of a method's conditions to a discovery class.

    ``pass`` or ``not_applicable`` -> ``compatible``; ``unknown`` ->
    ``conditional``; ``fail`` -> ``incompatible``. An ``unknown`` input can
    therefore never yield ``compatible`` (gate G2).
    """
    result = all_of(required)
    if result is Check.FAIL:
        return Match.INCOMPATIBLE
    if result is Check.UNKNOWN:
        return Match.CONDITIONAL
    return Match.COMPATIBLE


@dataclass(frozen=True, slots=True)
class ConditionResult:
    """The value of one condition with its reason.

    ``observed`` is a short, safe summary of what the checker saw (never raw
    data). ``not_applicable`` without a reason is refused (SSS-PRV-003).
    """

    condition_id: str
    check: Check
    reason: str
    observed: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.check, Check):
            raise TypeError(f"check must be a Check, not {self.check!r}")
        if not isinstance(self.reason, str):
            raise TypeError("reason must be a string")
        if self.check is Check.NOT_APPLICABLE and not self.reason.strip():
            raise ValueError(
                f"{self.condition_id}: not_applicable needs the explicit rule and its reason"
            )

    def as_dict(self) -> dict[str, str | None]:
        return {
            "condition_id": self.condition_id,
            "check": self.check.value,
            "reason": self.reason,
            "observed": self.observed,
        }
