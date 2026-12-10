"""Tests of the axiomatic note core. Run: python -m pytest prototypes -q"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from notes import NOTE_KINDS, STANDINGS, attempts_for, check_store, dependents, footprint, standing

ROOT = Path(__file__).resolve().parent.parent
STORE: list[dict[str, Any]] = json.loads((ROOT / "schemas/examples/notes.example.json").read_text(encoding="utf-8"))
SCHEMA = Draft202012Validator(json.loads((ROOT / "schemas/note.schema.json").read_text(encoding="utf-8")))
P = "example.stats."


def edited(name: str, **changes: Any) -> list[dict[str, Any]]:
    """A copy of the example store with one note changed; a value of ... deletes the field."""
    store = copy.deepcopy(STORE)
    note = next(n for n in store if n["id"] == P + name)
    for key, value in changes.items():
        if value is ...:
            note.pop(key, None)
        else:
            note[key] = value
    return store


def test_the_example_store_is_valid_for_both_checkers() -> None:
    assert check_store(STORE) == []
    for note in STORE:
        assert list(SCHEMA.iter_errors(note)) == [], note["id"]
    assert set(SCHEMA.schema["properties"]["kind"]["enum"]) == NOTE_KINDS


def test_a_complete_chain_is_grounded_and_a_gap_propagates() -> None:
    assert standing(STORE, P + "mean_unbiased") == ("grounded", [])
    state, reasons = standing(STORE, P + "normal_interval")
    assert state == "incomplete" and len(reasons) == 1 and "no convergence rate" in reasons[0]
    built_on_gap = [
        *STORE,
        {"id": P + "report", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "normal_interval@1"]},
    ]
    assert standing(built_on_gap, P + "report")[0] == "incomplete"


def test_resting_on_a_conjecture_or_question_is_incomplete() -> None:
    store = [
        *STORE,
        {"id": P + "guess", "kind": "conjecture", "rev": 1, "statement": "s"},
        {"id": P + "built", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "guess@1"]},
    ]
    state, reasons = standing(store, P + "built")
    assert state == "incomplete" and reasons == [P + "guess: a conjecture is not established"]
    assert standing(STORE, P + "interval_small_n")[0] == "incomplete"


def test_a_new_revision_of_a_dependency_makes_every_dependent_stale() -> None:
    store = edited("iid_sample", rev=2, statement="X_i are exchangeable with finite variance.")
    for name in ("mean_unbiased", "mean_variance", "normal_interval"):
        state, reasons = standing(store, P + name)
        assert state == "stale", name
        assert any("iid_sample@1; current is @2" in r for r in reasons)
    assert standing(store, P + "sample_mean") == ("grounded", [])
    state, reasons = standing(store, P + "normal_interval")
    assert any("gap" in r for r in reasons), "stale does not hide the gap"


def test_footprint_lists_what_a_result_ultimately_rests_on() -> None:
    sourced = edited("iid_sample", basis="source", sources=["REF-JCGM-100-2008"])
    found = footprint(sourced, P + "normal_interval")
    assert found["axioms"] == [P + "iid_sample"]
    assert found["sources"] == ["REF-JCGM-100-2008"]
    assert found["observations"] == [] and found["unestablished"] == []
    assert found["gaps"] == [P + "normal_interval: " + STORE[4]["gaps"][0]]
    assert footprint(STORE, P + "sample_mean")["axioms"] == []


def test_dependents_and_attempts_answer_what_to_recheck_and_what_was_tried() -> None:
    assert dependents(STORE, P + "iid_sample") == [P + "mean_unbiased", P + "mean_variance", P + "normal_interval"]
    assert dependents(STORE, P + "normal_interval") == []
    assert attempts_for(STORE, P + "interval_small_n") == [(P + "try_simulation", "inconclusive")]
    assert attempts_for(STORE, P + "mean_unbiased") == []
    with pytest.raises(KeyError):
        dependents(STORE, P + "missing")


@pytest.mark.parametrize(
    ("name", "changes", "fragment"),
    [
        ("mean_unbiased", {"uses": []}, "declares what it uses"),
        ("mean_unbiased", {"uses": [P + "nowhere@1"]}, "uses undeclared"),
        ("mean_unbiased", {"uses": [P + "iid_sample@2"]}, "does not exist yet"),
        ("mean_unbiased", {"uses": [P + "iid_sample"]}, "pins"),
        ("mean_unbiased", {"uses": [P + "iid_sample@1", P + "iid_sample@1"]}, "distinct"),
        ("mean_unbiased", {"statement": "  "}, "statement"),
        ("mean_unbiased", {"rev": 0}, "rev"),
        ("mean_unbiased", {"rev": True}, "rev"),
        ("mean_unbiased", {"kind": "theorem"}, "unknown kind"),
        ("mean_unbiased", {"verified": True}, "unknown fields"),
        ("mean_unbiased", {"basis": "assumption"}, "only an axiom has a basis"),
        ("mean_unbiased", {"outcome": "pass"}, "only an attempt"),
        ("mean_unbiased", {"gaps": [""]}, "gaps"),
        ("iid_sample", {"basis": ...}, "states its basis"),
        ("iid_sample", {"basis": "source"}, "names the source"),
        ("iid_sample", {"sources": ["doi:10.1/x"]}, "reference ids"),
        ("iid_sample", {"gaps": ["later"]}, "taken as given"),
        ("iid_sample", {"uses": [P + "sample_mean@1"]}, "taken as given"),
        ("try_simulation", {"goal": ...}, "goal pin and an outcome"),
        ("try_simulation", {"outcome": "not_run"}, "goal pin and an outcome"),
        ("try_simulation", {"goal": P + "nowhere@1"}, "uses undeclared"),
    ],
)
def test_malformed_notes_are_rejected_by_both_checkers(name: str, changes: dict[str, Any], fragment: str) -> None:
    store = edited(name, **changes)
    defects = check_store(store)
    assert any(fragment in d for d in defects), defects
    with pytest.raises(ValueError):
        standing(store, P + name)
    cross_note = fragment in {"uses undeclared", "does not exist yet"}  # needs the whole store
    note = next(n for n in store if n["id"] == P + name)
    assert cross_note or list(SCHEMA.iter_errors(note)), "schema accepts what the prototype rejects"


def test_circular_and_duplicate_declarations_are_rejected() -> None:
    loop = [
        {"id": P + "a", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "b@1"]},
        {"id": P + "b", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "a@1"]},
    ]
    assert check_store(loop) == [f"circular dependency: {P}a -> {P}b -> {P}a"]
    self_use = [{"id": P + "a", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "a@1"]}]
    assert check_store(self_use) == [f"circular dependency: {P}a -> {P}a"]
    assert any("more than once" in d for d in check_store([*STORE, STORE[0]]))
    assert check_store({"not": "a list"}) == ["store: not a list of notes"]
    assert check_store([3]) == ["3: invalid id"]
    assert check_store([{"id": "NoNamespace", "kind": "axiom"}]) == ["NoNamespace: invalid id"]


def test_standing_values_are_the_documented_ones() -> None:
    model = (ROOT / "architecture/03_data_model.md").read_text(encoding="utf-8")
    assert json.dumps(list(STANDINGS)) in model
