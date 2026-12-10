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
Key = tuple[str, int]  # (id, rev): one immutable revision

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
_MAY_CITE_ATTEMPT = frozenset({"attempt", "decision", "question", "conjecture"})


def _pin(text: Any) -> Key | None:
    match = _PIN.match(text) if isinstance(text, str) else None
    return (match.group(1), int(match.group(2))) if match and _ID.match(match.group(1)) else None


def _pins(note: Note) -> list[Key]:
    return [pin for pin in map(_pin, note.get("uses", [])) if pin]


def _label(key: Key) -> str:
    return f"{key[0]}@{key[1]}"


def _one_of(value: Any, allowed: frozenset[str]) -> bool:
    return isinstance(value, str) and value in allowed  # a list or dict is a defect, not a TypeError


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
        defects.append(f"{name}: unknown fields {sorted(map(str, set(note) - known))}")
    if not _one_of(kind, NOTE_KINDS):
        return [*defects, f"{name}: unknown kind {kind!r}"]
    rev, statement = note.get("rev"), note.get("statement")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        return [*defects, f"{name}: rev is a positive integer"]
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
        if not _one_of(note.get("basis"), BASES):
            defects.append(f"{name}: an axiom states its basis")
    elif "basis" in note:
        defects.append(f"{name}: only an axiom has a basis")
    sources = note.get("sources", [])
    if not isinstance(sources, list) or any(not isinstance(s, str) or not _REF.match(s) for s in sources):
        defects.append(f"{name}: sources is a list of reference ids")
    elif note.get("basis") == "source" and not sources:
        defects.append(f"{name}: an axiom taken from a source names the source")
    if kind == "attempt":
        if _pin(note.get("goal")) is None or not _one_of(note.get("outcome"), ATTEMPT_OUTCOMES):
            defects.append(f"{name}: an attempt has a goal pin and an outcome")
    elif "goal" in note or "outcome" in note:
        defects.append(f"{name}: only an attempt has a goal and an outcome")
    return defects


def _cycles(records: dict[Key, Note]) -> list[str]:
    """Depth-first search with an explicit stack: a long valid chain must not exhaust recursion."""
    found, done = [], set()
    for start in sorted(records):
        if start in done:
            continue
        path, on_path, stack = [start], {start}, [iter(_pins(records[start]))]
        while stack:
            target = next(stack[-1], None)
            if target is None:
                stack.pop()
                finished = path.pop()
                on_path.discard(finished)
                done.add(finished)
            elif target in on_path:
                found.append("circular dependency: " + " -> ".join(map(_label, [*path[path.index(target) :], target])))
            elif target not in done:
                path.append(target)
                on_path.add(target)
                stack.append(iter(_pins(records[target])))
    return found


def check_store(notes: Any) -> list[str]:
    """Return every defect of the store; an empty list means it may be committed."""
    if not isinstance(notes, list):
        return ["store: not a list of notes"]
    defects = [d for note in notes for d in _shape(note)]
    if defects:
        return defects
    records: dict[Key, Note] = {}
    for note in notes:
        key = (note["id"], note["rev"])
        if key in records:
            defects.append(f"{_label(key)}: declared more than once")
        records[key] = note
    declared = {name for name, _ in records}
    for note in notes:
        name, goal = note["id"], _pin(note.get("goal"))
        for target in [*_pins(note), *([goal] if goal else [])]:
            if target[0] not in declared:
                defects.append(f"{name}: uses undeclared {target[0]}")
            elif target not in records:
                defects.append(f"{name}: pins {_label(target)}, which is not on record")
        cites_attempt = any(records.get(target, {}).get("kind") == "attempt" for target in _pins(note))
        if cites_attempt and note["kind"] not in _MAY_CITE_ATTEMPT:
            kind = note["kind"]
            defects.append(f"{name}: a {kind} cannot rest on an attempt; record what was found as an observation")
    return defects or _cycles(records)


def _index(notes: list[Note]) -> tuple[dict[Key, Note], dict[str, int]]:
    """Every revision by key, and the current revision of every id."""
    defects = check_store(notes)
    if defects:
        raise ValueError("; ".join(defects))
    records = {(note["id"], note["rev"]): note for note in notes}
    heads: dict[str, int] = {}
    for name, rev in records:
        heads[name] = max(rev, heads.get(name, 0))
    return records, heads


def _key(records: dict[Key, Note], heads: dict[str, int], name: str, rev: int | None) -> Key:
    key = (name, heads[name] if rev is None else rev)  # an unknown name raises KeyError here
    if key not in records:
        raise KeyError(_label(key))
    return key


def _closure(records: dict[Key, Note], start: Key) -> list[Key]:
    """The revision and every revision it rests on, exactly as pinned, in a stable order."""
    seen, stack = {start}, [start]
    while stack:
        for target in _pins(records[stack.pop()]):
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return sorted(seen)


def standing(notes: list[Note], name: str, rev: int | None = None) -> tuple[str, list[str]]:
    """Derive (standing, reasons). ``stale`` dominates ``incomplete``; both keep their reasons."""
    records, heads = _index(notes)
    stale, incomplete = [], []
    for member in _closure(records, _key(records, heads, name, rev)):
        note = records[member]
        for target in _pins(note):
            if target[1] != heads[target[0]]:
                stale.append(f"{_label(member)} pins {_label(target)}; current is @{heads[target[0]]}")
        incomplete += [f"{_label(member)}: gap: {gap}" for gap in note.get("gaps", [])]
        if note["kind"] in _UNESTABLISHED:
            incomplete.append(f"{_label(member)}: a {note['kind']} is not established")
    if stale:
        return "stale", stale + incomplete
    return ("incomplete", incomplete) if incomplete else ("grounded", [])


def footprint(notes: list[Note], name: str, rev: int | None = None) -> dict[str, list[str]]:
    """What a revision ultimately rests on, read from the revisions it pins, not from later ones."""
    records, heads = _index(notes)
    members = [(key, records[key]) for key in _closure(records, _key(records, heads, name, rev))]
    return {
        "axioms": [_label(k) for k, n in members if n["kind"] == "axiom"],
        "observations": [_label(k) for k, n in members if n["kind"] == "observation"],
        "unestablished": [_label(k) for k, n in members if n["kind"] in _UNESTABLISHED],
        "attempts": [f"{_label(k)}: {n['outcome']}" for k, n in members if n["kind"] == "attempt"],
        "sources": sorted({s for _, n in members for s in n.get("sources", [])}),
        "gaps": [f"{_label(k)}: {gap}" for k, n in members for gap in n.get("gaps", [])],
    }


def dependents(notes: list[Note], name: str) -> list[str]:
    """Current notes that rest on any revision of ``name``, directly or not: what to recheck."""
    records, heads = _index(notes)
    if name not in heads:
        raise KeyError(name)
    users: dict[Key, list[Key]] = {}
    for key, note in records.items():
        for target in _pins(note):
            users.setdefault(target, []).append(key)
    seen = {key for key in records if key[0] == name}
    stack = list(seen)
    while stack:  # one walk over the reversed graph, whatever the size of the store
        for user in users.get(stack.pop(), []):
            if user not in seen:
                seen.add(user)
                stack.append(user)
    return sorted({key[0] for key in seen if key[0] != name and key[1] == heads[key[0]]})


def attempts_for(notes: list[Note], name: str) -> list[tuple[str, str]]:
    """Current attempts at a goal, with their outcomes: read these before trying again."""
    records, heads = _index(notes)
    if name not in heads:
        raise KeyError(name)
    current = [records[(i, rev)] for i, rev in heads.items()]
    tries = [n for n in current if n["kind"] == "attempt"]
    return sorted((n["id"], n["outcome"]) for n in tries if (_pin(n["goal"]) or ("", 0))[0] == name)
