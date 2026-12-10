"""Axiomatic memory notes. See memory/01_axiomatic_notes.md.

A note is a declaration: it has a kind, a statement and an explicit list of
pinned dependencies (``id@rev``). Nothing is used that is not declared, the
dependency graph is well founded, and holes are visible: a note with a gap,
or one that rests on a conjecture, is ``incomplete`` and so is everything
built on it. Standing is always derived, never stored.

This module checks structure only. Whether a statement is true is a question
for evidence (claims.py), not for the dependency graph.
"""

from __future__ import annotations

import re
from typing import Any

Note = dict[str, Any]

NOTE_KINDS = frozenset(
    {"axiom", "definition", "result", "method", "observation", "conjecture", "attempt", "decision", "question"}
)
BASES = frozenset({"source", "assumption", "measurement"})
STANDINGS = ("grounded", "incomplete", "stale")
ATTEMPT_OUTCOMES = frozenset({"pass", "fail", "inconclusive"})

_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}$")
_PIN = re.compile(r"^([a-z][a-z0-9_.]*)@([1-9][0-9]*)$")
_REF = re.compile(r"^REF-[A-Z0-9]+(-[A-Z0-9]+)*$")
_DERIVED = frozenset({"result", "method"})  # kinds that must rest on something
_UNESTABLISHED = frozenset({"conjecture", "question"})  # kinds that ground nothing


def _pin(text: Any) -> tuple[str, int] | None:
    match = _PIN.match(text) if isinstance(text, str) else None
    return (match.group(1), int(match.group(2))) if match and _ID.match(match.group(1)) else None


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def _shape(note: Any) -> list[str]:
    """Defects of one note taken alone."""
    if not isinstance(note, dict) or not isinstance(note.get("id"), str) or not _ID.match(note["id"]):
        shown = note.get("id") if isinstance(note, dict) else note
        return [f"{shown}: invalid id"]
    name, kind, defects = note["id"], note.get("kind"), []
    known = {"id", "kind", "rev", "statement", "uses", "gaps", "basis", "sources", "goal", "outcome"}
    if set(note) - known:
        defects.append(f"{name}: unknown fields {sorted(set(note) - known)}")
    if kind not in NOTE_KINDS:
        return [*defects, f"{name}: unknown kind {kind!r}"]
    rev, statement = note.get("rev"), note.get("statement")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        defects.append(f"{name}: rev is a positive integer")
    if not isinstance(statement, str) or not statement.strip():
        defects.append(f"{name}: statement is a nonempty string")
    uses, gaps = note.get("uses", []), note.get("gaps", [])
    if not isinstance(uses, list) or any(_pin(u) is None for u in uses) or len(set(uses)) != len(uses):
        defects.append(f"{name}: uses is a list of distinct 'id@rev' pins")
        uses = []
    if not _strings(gaps):
        defects.append(f"{name}: gaps is a list of nonempty strings")
    if kind in _DERIVED and not uses:
        defects.append(f"{name}: a {kind} declares what it uses")
    if kind == "axiom":
        if uses or gaps:
            defects.append(f"{name}: an axiom is taken as given; it has no uses and no gaps")
        if note.get("basis") not in BASES:
            defects.append(f"{name}: an axiom states its basis")
    elif "basis" in note:
        defects.append(f"{name}: only an axiom has a basis")
    sources = note.get("sources", [])
    if not isinstance(sources, list) or any(not isinstance(s, str) or not _REF.match(s) for s in sources):
        defects.append(f"{name}: sources is a list of reference ids")
    elif note.get("basis") == "source" and not sources:
        defects.append(f"{name}: an axiom taken from a source names the source")
    if kind == "attempt":
        if _pin(note.get("goal")) is None or note.get("outcome") not in ATTEMPT_OUTCOMES:
            defects.append(f"{name}: an attempt has a goal pin and an outcome")
    elif "goal" in note or "outcome" in note:
        defects.append(f"{name}: only an attempt has a goal and an outcome")
    return defects


def check_store(notes: Any) -> list[str]:
    """Return every defect of the store; an empty list means it may be committed."""
    if not isinstance(notes, list):
        return ["store: not a list of notes"]
    defects = [d for note in notes for d in _shape(note)]
    if defects:
        return defects
    heads: dict[str, Note] = {}
    for note in notes:
        if note["id"] in heads:
            defects.append(f"{note['id']}: declared more than once")
        heads[note["id"]] = note
    for note in notes:
        pins = [*note.get("uses", []), *([note["goal"]] if "goal" in note else [])]
        for target, rev in filter(None, map(_pin, pins)):
            if target not in heads:
                defects.append(f"{note['id']}: uses undeclared {target}")
            elif rev > heads[target]["rev"]:
                defects.append(f"{note['id']}: pins {target}@{rev}, which does not exist yet")
    if defects:
        return defects
    state: dict[str, int] = {}  # 1 = on the current path, 2 = finished

    def visit(name: str, path: tuple[str, ...]) -> None:
        if state.get(name) == 2:
            return
        if state.get(name) == 1:
            defects.append("circular dependency: " + " -> ".join((*path[path.index(name) :], name)))
            return
        state[name] = 1
        for target, _ in filter(None, map(_pin, heads[name].get("uses", []))):
            visit(target, (*path, name))
        state[name] = 2

    for name in sorted(heads):
        visit(name, ())
    return defects


def _heads(notes: list[Note]) -> dict[str, Note]:
    defects = check_store(notes)
    if defects:
        raise ValueError("; ".join(defects))
    return {note["id"]: note for note in notes}


def _closure(heads: dict[str, Note], name: str) -> list[str]:
    """The note and everything it rests on, in a stable order."""
    if name not in heads:
        raise KeyError(name)
    seen, stack = [name], [name]
    while stack:
        for target, _ in filter(None, map(_pin, heads[stack.pop()].get("uses", []))):
            if target not in seen:
                seen.append(target)
                stack.append(target)
    return sorted(seen)


def standing(notes: list[Note], name: str) -> tuple[str, list[str]]:
    """Derive (standing, reasons). ``stale`` dominates ``incomplete``; both keep their reasons."""
    heads = _heads(notes)
    stale, incomplete = [], []
    for member in _closure(heads, name):
        note = heads[member]
        for target, rev in filter(None, map(_pin, note.get("uses", []))):
            if rev != heads[target]["rev"]:
                stale.append(f"{member} pins {target}@{rev}; current is @{heads[target]['rev']}")
        incomplete += [f"{member}: gap: {gap}" for gap in note.get("gaps", [])]
        if note["kind"] in _UNESTABLISHED:
            incomplete.append(f"{member}: a {note['kind']} is not established")
    if stale:
        return "stale", stale + incomplete
    return ("incomplete", incomplete) if incomplete else ("grounded", [])


def footprint(notes: list[Note], name: str) -> dict[str, list[str]]:
    """What a note ultimately rests on: the analogue of listing the axioms of a theorem."""
    heads = _heads(notes)
    members = [heads[m] for m in _closure(heads, name)]
    return {
        "axioms": [n["id"] for n in members if n["kind"] == "axiom"],
        "observations": [n["id"] for n in members if n["kind"] == "observation"],
        "unestablished": [n["id"] for n in members if n["kind"] in _UNESTABLISHED],
        "sources": sorted({s for n in members for s in n.get("sources", [])}),
        "gaps": [f"{n['id']}: {gap}" for n in members for gap in n.get("gaps", [])],
    }


def dependents(notes: list[Note], name: str) -> list[str]:
    """Every note that rests on ``name``, directly or not: what to recheck when it changes."""
    heads = _heads(notes)
    if name not in heads:
        raise KeyError(name)
    return sorted(m for m in heads if m != name and name in _closure(heads, m))


def attempts_for(notes: list[Note], name: str) -> list[tuple[str, str]]:
    """Recorded attempts at a goal, with their outcomes: read these before trying again."""
    heads = _heads(notes)
    if name not in heads:
        raise KeyError(name)
    found = [(n["id"], n["outcome"]) for n in heads.values() if n["kind"] == "attempt"]
    return sorted((i, o) for i, o in found if (_pin(heads[i]["goal"]) or ("", 0))[0] == name)
