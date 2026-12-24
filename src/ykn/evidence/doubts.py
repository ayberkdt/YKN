"""Recorded doubts about a claim or a composition (ADR-0030).

A record can be disputed, but a reason why a claim might be wrong although every record
passes belongs to no record: "all test points lie on the training grid". Such a doubt is
written down and stays with the claim until it is dealt with::

    {"schema": "ykn-doubts/1",
     "doubts": [
        {"id": "D-grid", "about": "lunar.surrogate#accuracy",
         "doubt": "every test point may lie on the training grid",
         "raised_by": "second reader", "status": "open"},
        {"id": "D-long-arc", "about": "lunar.position_error",
         "doubt": "the error growth was fitted on arcs shorter than a day",
         "raised_by": "advisor", "status": "answered",
         "answer": "a test over two days gives the same bound",
         "evidence": ["EV-0123456789abcdef"], "answered_by": "Ayberk"}]}

``answered`` names the records that answer it, and lasts as long as they count: when one goes
stale or is revoked, the doubt is open again. ``accepted`` is for a doubt that a person leaves
standing, with the reason. While a doubt is open the claim is not ``supported`` (``SE4022``).

A doubt about some cases only says so in ``scope``, written like the scope of a claim::

    "scope": {"altitude": {"quantity": {"interval": [100, 200], "unit": "km"}}}

A claim is about every case of its target, so it is still not ``supported`` while the doubt is
open; but at a point outside the scope the doubt keeps nobody from relying on what was shown.
A doubt whose scope shares no case with the target of the claim no longer concerns it
(``outside``): narrowing the claim to where it was shown is an answer.

Whether a record answers the doubt is that person's judgement; the audit only checks that the
record still counts.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from typing import Any, Final

from ykn.evidence.regions import meets
from ykn.evidence.scope import plain, scenario_text, validate_scope
from ykn.evidence.studybase import Invalid

__all__ = ["DOUBTS_SCHEMA", "UNSETTLED", "judge", "read_doubts"]

DOUBTS_SCHEMA: Final = "ykn-doubts/1"
#: The states in which a doubt keeps its claim from being supported.
UNSETTLED: Final = frozenset({"open", "reopened"})
_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}")
_EVIDENCE: Final = re.compile(r"EV-[0-9a-f]{16}")
_ASKED: Final = ("id", "about", "doubt", "raised_by", "status")
#: The further fields of each status.
_FIELDS: Final[Mapping[str, tuple[str, ...]]] = {
    "open": (),
    "answered": ("answer", "answered_by", "evidence"),
    "accepted": ("answer", "answered_by"),
}


def read_doubts(document: object) -> list[dict[str, Any]]:
    """The doubts of one document; :class:`~ykn.evidence.studybase.Invalid` if malformed."""
    if (
        not isinstance(document, dict)
        or document.get("schema") != DOUBTS_SCHEMA
        or set(document) != {"schema", "doubts"}
        or not isinstance(document["doubts"], list)
    ):
        raise Invalid(f"not a {DOUBTS_SCHEMA} document with a list of doubts")
    for index, item in enumerate(document["doubts"]):
        at = f"doubts[{index}]"
        status = item.get("status") if isinstance(item, dict) else None
        if not isinstance(status, str) or status not in _FIELDS:
            raise Invalid(f"{at}.status must be one of {', '.join(_FIELDS)}")
        wanted = {*_ASKED, *_FIELDS[status]}
        if set(item) - {"scope"} != wanted:
            raise Invalid(f"{at} is {status}, so it has the fields {', '.join(sorted(wanted))}")
        try:
            validate_scope(item.get("scope", {"any": {"any": True}}))
        except ValueError as exc:
            raise Invalid(f"{at}.scope is no scope: {exc}") from None
        if item.get("scope", True) == {}:
            raise Invalid(f"{at}.scope is empty: leave it out for a doubt about every case")
        for name in sorted(wanted - {"evidence"}):
            if not isinstance(item[name], str) or not 0 < len(item[name].strip()) <= 1000:
                raise Invalid(f"{at}.{name} must be a text of at most 1000 characters")
        if _ID.fullmatch(item["id"]) is None:
            raise Invalid(f"{at}.id must be a short name without spaces")
        named = item.get("evidence", ["EV-" + "0" * 16])
        if (
            not isinstance(named, list)
            or not named
            or not all(isinstance(e, str) and _EVIDENCE.fullmatch(e) for e in named)
        ):
            raise Invalid(f"{at}.evidence must list the evidence ids that answer it")
    return [
        {**item, "scope": plain(item["scope"])} if "scope" in item else item
        for item in document["doubts"]
    ]


def judge(
    doubt: Mapping[str, Any], counting: Collection[str], target: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """The doubt with its ``state`` and, while it is unsettled, ``why``.

    ``counting`` are the ids of the passing records the audit counts for some claim, ``target``
    is the scope of the claim it is about (``None``: it is about no claim).
    """
    state, why = str(doubt["status"]), None
    scope = doubt.get("scope")
    where = f" at {scenario_text(scope)}" if scope else ""
    if state == "open":
        why = f"doubt {doubt['id']} is open{where}: {doubt['doubt']}"
    elif state == "answered" and (gone := sorted(set(doubt["evidence"]) - set(counting))):
        state = "reopened"
        why = (
            f"doubt {doubt['id']} is open again{where}, because {', '.join(gone)} no longer "
            f"counts: {doubt['doubt']}"
        )
    if state in UNSETTLED and scope and target is not None and meets(target, scope) == "false":
        state, why = "outside", None
    return {**doubt, "state": state, "why": why}
