"""Recorded doubts (ADR-0030): what is read, and when a doubt is settled."""

from __future__ import annotations

from typing import Any

import pytest

from ykn.evidence.doubts import DOUBTS_SCHEMA, UNSETTLED, judge, read_doubts
from ykn.evidence.studybase import Invalid

EV = "EV-0123456789abcdef"
OPEN = {
    "id": "D-1",
    "about": "pkg.f#exact",
    "doubt": "the points lie on the grid",
    "raised_by": "a reader",
    "status": "open",
}
ACCEPTED = {**OPEN, "status": "accepted", "answer": "the grid is fine", "answered_by": "owner"}
ANSWERED = {**ACCEPTED, "status": "answered", "answer": "random points agree", "evidence": [EV]}


def _document(*doubts: Any) -> dict[str, Any]:
    return {"schema": DOUBTS_SCHEMA, "doubts": list(doubts)}


def test_the_three_states_and_the_fourth() -> None:
    document = _document(OPEN, ACCEPTED, ANSWERED)
    assert read_doubts(document) == [OPEN, ACCEPTED, ANSWERED]
    assert read_doubts(_document()) == []
    found = judge(OPEN, {EV})
    assert (found["state"], found["why"]) == (
        "open",
        "doubt D-1 is open: the points lie on the grid",
    )
    assert (judge(ACCEPTED, ())["state"], judge(ACCEPTED, ())["why"]) == ("accepted", None)
    assert (judge(ANSWERED, {EV})["state"], judge(ANSWERED, {EV})["why"]) == ("answered", None)
    # an answer lasts as long as every record it names counts
    other = "EV-" + "f" * 16
    found = judge({**ANSWERED, "evidence": [EV, other]}, {EV})
    assert found["state"] == "reopened"
    assert found["why"] == (
        f"doubt D-1 is open again, because {other} no longer counts: the points lie on the grid"
    )
    assert {"open", "reopened"} == UNSETTLED


@pytest.mark.parametrize(
    ("document", "why"),
    [
        ([], "not a ykn-doubts/1 document"),
        ({"schema": "ykn-doubts/2", "doubts": []}, "not a ykn-doubts/1 document"),
        ({**_document(), "more": 1}, "not a ykn-doubts/1 document"),
        ({"schema": DOUBTS_SCHEMA, "doubts": {}}, "not a ykn-doubts/1 document"),
        (_document("text"), "status must be one of"),
        (_document({**OPEN, "status": "closed"}), "status must be one of"),
        (_document({**OPEN, "status": ["open"]}), "status must be one of"),
        (_document({**OPEN, "answer": "it is fine"}), "is open, so it has the fields"),
        (_document({**OPEN, "status": "accepted"}), "is accepted, so it has the fields"),
        (_document({**ACCEPTED, "status": "answered"}), "is answered, so it has the fields"),
        (_document({**ACCEPTED, "evidence": [EV]}), "is accepted, so it has the fields"),
        (_document({**ANSWERED, "evidence": []}), "evidence must list"),
        (_document({**ANSWERED, "evidence": EV}), "evidence must list"),
        (_document({**ANSWERED, "evidence": [EV, "EV-1"]}), "evidence must list"),
        (_document({**ANSWERED, "evidence": [EV, 1]}), "evidence must list"),
        (_document(OPEN, {**OPEN, "doubt": "  "}), r"doubts\[1\].doubt must be a text"),
        (_document({**OPEN, "raised_by": 3}), "raised_by must be a text"),
        (_document({**OPEN, "about": "x" * 1001}), "about must be a text"),
        (_document({**OPEN, "id": "D 1"}), "id must be a short name"),
    ],
)
def test_a_malformed_file_of_doubts_is_refused(document: Any, why: str) -> None:
    with pytest.raises(Invalid, match=why):
        read_doubts(document)
