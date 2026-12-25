"""Theories against the notes and conditions of a project (ADR-0045)."""

from __future__ import annotations

from typing import Any

from ykn.memory.notes import NoteStore
from ykn.reporting.theory import Study
from ykn.reporting.theory_links import against_notes, has_notes, without_condition
from ykn.theory.document import loads

TEXT = """
schema = "ykn-theory/1"
title = "Falling"
[quantities]
g = { sign = "positive" }
v = { varies = true }
h = { varies = true }
c = {}
[assumptions.speed]
says = "v = h'"
basis = "definition"
note = "fall.speed@1"
[assumptions.gravity]
says = "v' = -g"
basis = "idealization"
note = "fall.no_air@1"
condition = "A.no_air"
[assumptions.start]
says = "c = 3"
basis = "condition"
note = "fall.start@1"
[results.energy]
says = "(v^2/2 + g*h)' = 0"
note = "fall.energy@1"
[results.push]
says = "h'' = -g"
"""


def _note(name: str, kind: str, rev: int = 1, **more: Any) -> dict[str, Any]:
    return {"id": f"fall.{name}", "kind": kind, "rev": rev, "statement": "Said here.", **more}


def _notes(**energy: Any) -> list[dict[str, Any]]:
    uses = energy.pop("uses", ["fall.no_air@1", "fall.speed@1"])
    result = {**_note("energy", "result", uses=uses), **energy}
    return [
        _note("speed", "definition"),
        _note("no_air", "axiom", basis="assumption"),
        _note("start", "axiom", basis="assumption"),
        result,
    ]


def _said(notes: list[dict[str, Any]], text: str = TEXT) -> dict[str, bool]:
    found = against_notes(Study(loads(text)), NoteStore(notes))
    return {f"{f.name}: {f.text}": f.wrong for f in found}


def test_notes_that_say_what_the_derivation_says() -> None:
    assert has_notes(Study(loads(TEXT)))
    assert _said(_notes()) == {}
    # an assumption can be named through another note
    middle = _note("middle", "result", uses=["fall.no_air@1"])
    assert _said([middle, *_notes(uses=["fall.middle@1"])]) == {}


def test_an_assumption_that_the_note_of_a_result_hides() -> None:
    said = _said(_notes(uses=["fall.speed@1"]))
    assert said == {
        "energy: it rests on gravity (fall.no_air@1), which its note fall.energy@1 does not "
        "name": True
    }


def test_what_a_note_names_without_need_is_a_remark() -> None:
    said = _said(_notes(uses=["fall.no_air@1", "fall.start@1"]))
    assert said == {
        "energy: its note fall.energy@1 names start (fall.start@1), which it does not need": False
    }


def test_an_assumption_without_a_note_is_a_remark() -> None:
    text = TEXT.replace('note = "fall.no_air@1"\n', "")
    said = _said(_notes(), text)
    assert said == {"energy: it rests on gravity, for which no note is named": False}


def test_notes_that_are_missing_old_or_of_a_wrong_kind() -> None:
    notes = [n for n in _notes() if n["id"] != "fall.start"]
    assert _said(notes) == {"start: fall.start@1 is not recorded": True}
    newer = [*_notes(), _note("no_air", "axiom", 2, basis="measurement")]
    assert _said(newer) == {"gravity: fall.no_air@1 is old, the current one is @2": True}
    tried = [n if n["id"] != "fall.start" else _note("start", "question") for n in _notes()]
    assert _said(tried) == {"start: fall.start@1 is a question, no statement": True}


def test_a_conjecture_that_the_theory_derives_and_a_result_that_it_does_not() -> None:
    conjecture = [n for n in _notes() if n["id"] != "fall.energy"]
    conjecture.append(_note("energy", "conjecture"))
    assert _said(conjecture) == {
        "energy: its note fall.energy@1 is a conjecture, and the theory derives it": False
    }
    wrong = TEXT.replace("(v^2/2 + g*h)' = 0", "(v^2/2 + 2*g*h)' = 0")
    assert _said(_notes(), wrong) == {
        "energy: its note fall.energy@1 calls it a result, and the theory does not derive it": True
    }
    assert _said(conjecture, wrong) == {}


def test_what_falls_with_a_condition() -> None:
    study = Study(loads(TEXT))
    rows = without_condition([study], ["a.NO_air"])  # spelling is compared as elsewhere
    assert {row["result"]: row["holds"] for row in rows} == {"energy": False, "push": False}
    assert rows[0]["needs"] == ["gravity"]
    assert without_condition([study], ["A.other"]) == []
    two = TEXT + '\n[assumptions.other]\nsays = "h\'\' = -g"\nbasis = "law"\n'
    rows = without_condition([Study(loads(two))], ["A.no_air"])
    assert all(row["holds"] for row in rows)
