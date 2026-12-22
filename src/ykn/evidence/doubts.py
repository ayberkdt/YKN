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

Whether a record answers the doubt is that person's judgement; the audit only checks that the
record still counts.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from typing import Any, Final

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
        if set(item) != wanted:
            raise Invalid(f"{at} is {status}, so it has the fields {', '.join(sorted(wanted))}")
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
    return list(document["doubts"])


def judge(doubt: Mapping[str, Any], counting: Collection[str]) -> dict[str, Any]:
    """The doubt with its ``state`` and, while it is unsettled, ``why``.

    ``counting`` are the ids of the passing records the audit counts for some claim.
    """
    state, why = str(doubt["status"]), None
    if state == "open":
        why = f"doubt {doubt['id']} is open: {doubt['doubt']}"
    elif state == "answered" and (gone := sorted(set(doubt["evidence"]) - set(counting))):
        state = "reopened"
        why = (
            f"doubt {doubt['id']} is open again, because {', '.join(gone)} no longer counts: "
            f"{doubt['doubt']}"
        )
    return {**doubt, "state": state, "why": why}
