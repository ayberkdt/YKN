"""Spec tests of the note core, ported from prototypes/test_notes.py (ROADMAP M1).

Every assertion of the prototype's tests runs here against ``ykn.memory``;
the regressions and additions of M1 follow at the end.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from ykn._core.enums import NoteKind, Standing
from ykn._core.errors import DIAGNOSTIC_CODES
from ykn.memory import (
    NOTE_KINDS,
    STANDINGS,
    Defect,
    NoteStore,
    attempts_for,
    check_store,
    dependents,
    find_defects,
    footprint,
    parse_pin,
    standing,
)

ROOT = Path(__file__).resolve().parents[2]
STORE: list[dict[str, Any]] = json.loads(
    (ROOT / "schemas/examples/notes.example.json").read_text(encoding="utf-8")
)
SCHEMA = Draft202012Validator(
    json.loads((ROOT / "schemas/note.schema.json").read_text(encoding="utf-8"))
)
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
    assert state == "incomplete"
    assert len(reasons) == 1
    assert "no convergence rate" in reasons[0]
    built_on_gap = [
        *STORE,
        {
            "id": P + "report",
            "kind": "result",
            "rev": 1,
            "statement": "s",
            "uses": [P + "normal_interval@1"],
        },
    ]
    assert standing(built_on_gap, P + "report")[0] == "incomplete"


def test_resting_on_a_conjecture_or_question_is_incomplete() -> None:
    store = [
        *STORE,
        {"id": P + "guess", "kind": "conjecture", "rev": 1, "statement": "s"},
        {"id": P + "built", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "guess@1"]},
    ]
    state, reasons = standing(store, P + "built")
    assert state == "incomplete"
    assert reasons == [P + "guess@1: a conjecture is not established"]
    assert standing(STORE, P + "interval_small_n")[0] == "incomplete"


def test_a_new_revision_of_a_dependency_makes_every_dependent_stale() -> None:
    store = revised("iid_sample", statement="X_i are exchangeable with finite variance.")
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
    assert found["axioms"] == [P + "iid_sample@1"]
    assert found["sources"] == ["REF-JCGM-100-2008"]
    assert found["observations"] == []
    assert found["unestablished"] == []
    assert found["gaps"] == [P + "normal_interval@1: " + STORE[4]["gaps"][0]]
    assert footprint(STORE, P + "sample_mean")["axioms"] == []


def test_dependents_and_attempts_answer_what_to_recheck_and_what_was_tried() -> None:
    assert dependents(STORE, P + "iid_sample") == [
        P + "mean_unbiased",
        P + "mean_variance",
        P + "normal_interval",
    ]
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
        ("mean_unbiased", {"uses": [P + "iid_sample@2"]}, "not on record"),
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
def test_malformed_notes_are_rejected_by_both_checkers(
    name: str, changes: dict[str, Any], fragment: str
) -> None:
    store = edited(name, **changes)
    defects = check_store(store)
    assert any(fragment in d for d in defects), defects
    with pytest.raises(ValueError, match=r"SE100[14]"):
        standing(store, P + name)
    cross_note = fragment in {"uses undeclared", "not on record"}  # needs the whole store
    note = next(n for n in store if n["id"] == P + name)
    assert cross_note or list(SCHEMA.iter_errors(note)), "schema accepts what the prototype rejects"


def test_circular_and_duplicate_declarations_are_rejected() -> None:
    loop = [
        {"id": P + "a", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "b@1"]},
        {"id": P + "b", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "a@1"]},
    ]
    assert check_store(loop) == [f"circular dependency: {P}a@1 -> {P}b@1 -> {P}a@1"]
    self_use = [{"id": P + "a", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "a@1"]}]
    assert check_store(self_use) == [f"circular dependency: {P}a@1 -> {P}a@1"]
    assert any("more than once" in d for d in check_store([*STORE, STORE[0]]))
    assert check_store({"not": "a list"}) == ["store: not a list of notes"]
    assert check_store([3]) == ["3: invalid id"]
    assert check_store([{"id": "NoNamespace", "kind": "axiom"}]) == ["NoNamespace: invalid id"]


def test_standing_values_are_the_documented_ones() -> None:
    model = (ROOT / "architecture/03_data_model.md").read_text(encoding="utf-8")
    assert json.dumps(list(STANDINGS)) in model


# --- Regressions for the third external review -------------------------------------------------


def note(name: str, kind: str = "result", rev: int = 1, **fields: Any) -> dict[str, Any]:
    return {"id": P + name, "kind": kind, "rev": rev, "statement": "s", **fields}


def revised(name: str, **changes: Any) -> list[dict[str, Any]]:
    """The example store plus a new revision of one note; the old revision stays on record."""
    old = next(n for n in STORE if n["id"] == P + name)
    return [*copy.deepcopy(STORE), {**copy.deepcopy(old), "rev": old["rev"] + 1, **changes}]


def test_a_pin_names_a_revision_that_is_on_record() -> None:
    store = [note("a", "axiom", rev=5, basis="assumption"), note("r", uses=[P + "a@3"])]
    assert check_store(store) == [f"{P}r: pins {P}a@3, which is not on record"]
    assert check_store([*store, note("a", "axiom", rev=3, basis="assumption")]) == []
    twice = [note("a", "axiom", basis="assumption"), note("a", "axiom", basis="assumption")]
    assert check_store(twice) == [f"{P}a@1: declared more than once"]


def test_footprint_follows_the_pinned_revision_not_the_current_one() -> None:
    store = [
        note("a", "axiom", rev=1, basis="source", sources=["REF-OLD"]),
        note("a", "axiom", rev=2, basis="source", sources=["REF-NEW"]),
        note("r", uses=[P + "a@1"]),
    ]
    found = footprint(store, P + "r")
    assert found["sources"] == ["REF-OLD"]
    assert found["axioms"] == [P + "a@1"]
    assert standing(store, P + "r") == ("stale", [f"{P}r@1 pins {P}a@1; current is @2"])
    assert footprint(store, P + "a")["sources"] == ["REF-NEW"]
    assert footprint(store, P + "a", rev=1)["sources"] == ["REF-OLD"]
    with pytest.raises(KeyError):
        footprint(store, P + "a", rev=7)


def test_a_derived_note_cannot_rest_on_an_attempt() -> None:
    base = [note("q", "question"), note("t", "attempt", goal=P + "q@1", outcome="fail")]
    for kind in ("result", "method", "definition", "observation"):
        defects = check_store([*base, note("r", kind, uses=[P + "t@1"])])
        assert defects == [
            f"{P}r: a {kind} cannot rest on an attempt; record what was found as an observation"
        ]
    decided = [*base, note("d", "decision", uses=[P + "t@1"])]
    assert check_store(decided) == []
    assert standing(decided, P + "d") == ("grounded", [])
    assert footprint(decided, P + "d")["attempts"] == [f"{P}t@1: fail"]


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": []},
        {"kind": "axiom", "basis": []},
        {"kind": "attempt", "goal": P + "x@1", "outcome": {}},
        {"kind": "axiom", "basis": "assumption", 3: 1, "z": 1},
        {"kind": "result", "uses": [[P + "a@1"]]},
        {"kind": "result", "uses": P + "a@1"},
        {"kind": "axiom", "basis": "source", "sources": [["REF-A"]]},
        {"kind": "result", "rev": 1.5, "uses": [P + "a@1"]},
        {"kind": "result", "statement": ["s"], "uses": [P + "a@1"]},
    ],
)
def test_wrong_types_are_reported_as_defects_never_raised(bad: dict[Any, Any]) -> None:
    defects = check_store([{"id": P + "x", "kind": "result", "rev": 1, "statement": "s", **bad}])
    assert defects
    assert all(isinstance(d, str) for d in defects)


def test_a_deep_chain_does_not_exhaust_the_stack() -> None:
    depth = 5000  # names sort deepest first, so a recursive walk would start at the far end
    chain = [
        note(f"n{depth - i:05d}", uses=[f"{P}n{depth - i + 1:05d}@1"]) for i in range(1, depth)
    ]
    chain.append(note(f"n{depth:05d}", "axiom", basis="assumption"))
    assert check_store(chain) == []
    assert standing(chain, f"{P}n00001") == ("grounded", [])
    assert footprint(chain, f"{P}n00001")["axioms"] == [f"{P}n{depth:05d}@1"]
    assert len(dependents(chain, f"{P}n{depth:05d}")) == depth - 1


def test_dependents_follow_old_revisions_and_report_current_notes_only() -> None:
    store = [
        note("a", "axiom", rev=1, basis="assumption"),
        note("a", "axiom", rev=2, basis="assumption"),
        note("b", uses=[P + "a@1"]),
        note("c", rev=1, uses=[P + "b@1"]),
        note("c", rev=2, uses=[P + "a@2"]),
        note("d", uses=[P + "c@1"]),
    ]
    assert check_store(store) == []
    assert dependents(store, P + "a") == [P + "b", P + "c", P + "d"]
    assert dependents(store, P + "b") == [P + "d"], (
        "c@2 no longer rests on b; d still does through c@1"
    )
    assert standing(store, P + "d")[0] == "stale"


def test_a_conjecture_promoted_to_a_result_leaves_its_users_stale_not_incomplete() -> None:
    store = [
        note("a", "axiom", basis="assumption"),
        note("g", "conjecture", rev=1),
        note("g", "result", rev=2, uses=[P + "a@1"]),
        note("r", uses=[P + "g@1"]),
    ]
    state, reasons = standing(store, P + "r")
    assert state == "stale"
    assert f"{P}g@1: a conjecture is not established" in reasons
    assert standing([*store, note("r", rev=2, uses=[P + "g@2"])], P + "r") == ("grounded", [])


# --- M1: regressions and additions of the package port ---------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"id": P + "x\n"},
        {"uses": [P + "a@1\n"]},
        {"uses": [P + "a\n@1"]},
        {"kind": "attempt", "goal": P + "a@1\n", "outcome": "fail", "uses": ...},
        {"kind": "axiom", "basis": "source", "sources": ["REF-A\n"], "uses": ...},
    ],
)
def test_identifiers_are_matched_as_whole_strings(bad: dict[str, Any]) -> None:
    """Regression: the prototype used ``re.match`` with ``$``, which accepts a trailing newline."""
    base = {"id": P + "x", "kind": "result", "rev": 1, "statement": "s", "uses": [P + "a@1"]}
    candidate = {**base, **bad}
    candidate = {k: v for k, v in candidate.items() if v is not ...}
    store = [note("a", "axiom", basis="assumption"), candidate]
    assert check_store(store) != []
    with pytest.raises(ValueError, match="SE1001"):
        NoteStore(store)


def test_parse_pin_is_strict() -> None:
    assert parse_pin("example.stats.a@12") == ("example.stats.a", 12)
    for bad in ["example.stats.a@12\n", "example.stats.a@0", "a@1", "example..a@1", 3, None]:
        assert parse_pin(bad) is None, bad


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"statement": "x" * 4001}, "statement"),
        ({"gaps": ["g" * 1001]}, "gaps"),
        ({"gaps": [f"g{i}" for i in range(33)]}, "gaps"),
        ({"id": "example." + "a" * 121}, "invalid id"),
    ],
)
def test_schema_length_limits_are_enforced(changes: dict[str, Any], fragment: str) -> None:
    candidate = {**note("x", "conjecture"), **changes}
    defects = check_store([candidate])
    assert any(fragment in d for d in defects), defects
    assert list(SCHEMA.iter_errors(candidate)), "the schema rejects it too"
    assert check_store([{**note("x", "conjecture"), "statement": "x" * 4000}]) == []


def test_too_many_uses_and_sources_are_defects() -> None:
    axioms = [note(f"a{i:02d}", "axiom", basis="assumption") for i in range(65)]
    many = note("r", uses=[f"{P}a{i:02d}@1" for i in range(65)])
    assert any("at most 64" in d for d in check_store([*axioms, many]))
    assert list(SCHEMA.iter_errors(many))
    sourced = note("s", "axiom", basis="source", sources=[f"REF-S{i}" for i in range(33)])
    assert any("reference ids" in d for d in check_store([sourced]))


def test_defects_carry_codes_positions_and_fields() -> None:
    shape = find_defects([note("a", "axiom")])
    assert shape == [Defect(f"{P}a: an axiom states its basis", "SE1001", 0, "basis")]
    loop = find_defects([note("a", uses=[P + "b@1"]), note("b", uses=[P + "a@1"])])
    assert [(d.code, d.field) for d in loop] == [("SE1004", "uses")]
    assert loop[0].index in {0, 1}
    store_rules = find_defects(edited("mean_unbiased", uses=[P + "nowhere@1"]))
    assert [(d.code, d.index, d.field) for d in store_rules] == [("SE1004", 2, "uses")]
    duplicate = find_defects([*STORE, STORE[0]])
    assert [(d.code, d.index, d.field) for d in duplicate] == [("SE1004", len(STORE), "rev")]
    for code in {d.code for d in [*shape, *loop]}:
        assert code in DIAGNOSTIC_CODES


def test_note_store_indexes_once_and_answers_every_query() -> None:
    store = NoteStore(revised("iid_sample", statement="X_i are exchangeable."))
    assert len(store) == len(STORE) + 1
    assert P + "iid_sample" in store
    assert "nowhere" not in store
    assert store.current_rev(P + "iid_sample") == 2
    assert store.key(P + "iid_sample") == (P + "iid_sample", 2)
    assert store.get(P + "iid_sample", 1)["statement"] == STORE[0]["statement"]
    assert store.ids() == sorted({n["id"] for n in STORE})
    assert store.standing(P + "mean_unbiased")[0] == "stale"
    assert store.footprint(P + "normal_interval")["axioms"] == [P + "iid_sample@1"]
    assert store.dependents(P + "iid_sample") == dependents(STORE, P + "iid_sample")
    assert store.attempts_for(P + "interval_small_n") == [(P + "try_simulation", "inconclusive")]
    with pytest.raises(KeyError):
        store.get(P + "iid_sample", 3)
    with pytest.raises(KeyError):
        store.attempts_for(P + "nowhere")


def test_note_store_does_not_share_records_with_its_input() -> None:
    notes = copy.deepcopy(STORE)
    store = NoteStore(notes)
    notes[4]["gaps"].clear()
    assert store.standing(P + "normal_interval")[0] == "incomplete"
    store.get(P + "normal_interval")["gaps"].clear()
    assert store.standing(P + "normal_interval")[0] == "incomplete"


def test_enumerations_come_from_the_core() -> None:
    assert {k.value for k in NoteKind} == NOTE_KINDS
    assert tuple(s.value for s in Standing) == STANDINGS


# --- M2: the note side of the link to code (method_id) ------------------------------

METHOD = note("mean_estimator", "method", uses=[P + "sample_mean@1"])


def test_a_method_note_may_name_its_code_method() -> None:
    linked = {**METHOD, "method_id": "example.stats.mean_estimator"}
    assert check_store([*STORE, linked]) == []
    assert list(SCHEMA.iter_errors(linked)) == []
    assert check_store([*STORE, METHOD]) == [], "method_id is optional"
    assert NoteStore([*STORE, linked]).get(P + "mean_estimator")["method_id"] == linked["method_id"]


@pytest.mark.parametrize(
    ("candidate", "fragment"),
    [
        ({**METHOD, "kind": "result", "method_id": "example.stats.x"}, "only a method"),
        ({**METHOD, "method_id": "Example.stats.x"}, "method_id is a method id"),
        ({**METHOD, "method_id": "example"}, "method_id is a method id"),
        ({**METHOD, "method_id": "example.stats.x\n"}, "method_id is a method id"),
        ({**METHOD, "method_id": "example." + "a" * 121}, "method_id is a method id"),
        ({**METHOD, "method_id": ["example.stats.x"]}, "method_id is a method id"),
    ],
)
def test_bad_method_ids_are_defects(candidate: dict[str, Any], fragment: str) -> None:
    defects = find_defects([*STORE, candidate])
    assert any(fragment in d.message for d in defects), defects
    assert {d.code for d in defects} == {"SE1001"}
    assert all(d.field == "method_id" for d in defects)
    if candidate["method_id"] != "example.stats.x\n":  # jsonschema uses re.search
        assert list(SCHEMA.iter_errors(candidate)), "the schema rejects it too"


def test_a_method_id_names_one_current_note() -> None:
    first = {**METHOD, "method_id": "example.stats.mean_estimator"}
    second = {**note("mean_other", "method", uses=[P + "sample_mean@1"]), **first, "id": P + "z"}
    defects = find_defects([*STORE, first, second])
    assert [(d.code, d.field) for d in defects] == [("SE1004", "method_id")]
    assert defects[0].message == (
        f"{P}z: method_id example.stats.mean_estimator is already declared by {P}mean_estimator"
    )
    newer = {**first, "rev": 2, "statement": "changed"}
    assert check_store([*STORE, first, newer]) == [], "older revisions may repeat it"
    moved = {**newer, "method_id": "example.stats.mean_estimator_v2"}
    assert check_store([*STORE, first, moved, second]) == [], "only current revisions count"
