"""Axiomatic memory notes (memory/01_axiomatic_notes.md).

A note is a declaration: it has a kind, a statement and an explicit list of
pinned dependencies (``id@rev``). Nothing is used that is not declared, the
dependency graph is well founded, and holes are visible: a note with a gap,
or one that rests on a conjecture, is ``incomplete`` and so is everything
built on it. Standing is always derived, never stored.

This module checks structure only. Whether a statement is true is a question
for evidence, not for the dependency graph.

Ported from ``prototypes/notes.py`` (ROADMAP M1). Two changes against the
prototype: identifiers, pins and reference ids are matched against the whole
string (``re.fullmatch``), so a trailing newline is rejected; and the length
limits of ``schemas/note.schema.json`` are enforced, so the hand-written
checker and the schema reject the same oversized notes. Every defect carries
a diagnostic code: ``SE1001`` for a note that does not conform taken alone,
``SE1004`` for a rule between notes (undeclared or unrecorded pin, duplicate
revision, a derived note resting on an attempt, a cycle, a ``method_id``
declared by two current notes).

From M2 a ``method`` note may carry ``method_id``: the identifier of the
decorated code method it describes (memory/03_store_and_retrieval.md). Only
the note side is checked here (grammar, ``method`` kind only, one current note
per ``method_id``); whether the code declares that method is a question for
the static catalog (P2), which is not written yet.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.enums import Basis, NoteKind, Standing
from ykn._core.errors import SchemaError
from ykn._core.identifiers import IdKind, is_valid

__all__ = [
    "ATTEMPT_OUTCOMES",
    "BASES",
    "NOTE_KINDS",
    "STANDINGS",
    "Defect",
    "Key",
    "Note",
    "NoteStore",
    "attempts_for",
    "check_note",
    "check_store",
    "dependents",
    "find_defects",
    "footprint",
    "format_key",
    "parse_pin",
    "standing",
]

Note = dict[str, Any]
Key = tuple[str, int]  # (id, rev): one immutable revision

NOTE_KINDS: Final = frozenset(kind.value for kind in NoteKind)
BASES: Final = frozenset(basis.value for basis in Basis)
STANDINGS: Final = tuple(state.value for state in Standing)
ATTEMPT_OUTCOMES: Final = frozenset({"pass", "fail", "inconclusive"})

#: Fields a note may carry (schemas/note.schema.json, ``additionalProperties: false``).
FIELDS: Final = frozenset(
    {
        "id",
        "kind",
        "rev",
        "statement",
        "uses",
        "gaps",
        "basis",
        "sources",
        "goal",
        "outcome",
        "method_id",
    }
)

# Length limits of schemas/note.schema.json.
MAX_ID: Final = 128
MAX_PIN: Final = 140
MAX_STATEMENT: Final = 4000
MAX_USES: Final = 64
MAX_GAPS: Final = 32
MAX_GAP: Final = 1000
MAX_SOURCES: Final = 32

SHAPE: Final = "SE1001"  # a note does not conform, taken alone
STORE_RULE: Final = "SE1004"  # a rule between notes is broken

_PIN: Final = re.compile(r"([a-z][a-z0-9_.]*)@([1-9][0-9]*)")
_DERIVED: Final = frozenset({"result", "method"})  # kinds that must rest on something
_UNESTABLISHED: Final = frozenset({"conjecture", "question"})  # kinds that ground nothing
_MAY_CITE_ATTEMPT: Final = frozenset({"attempt", "decision", "question", "conjecture"})


@dataclass(frozen=True, slots=True)
class Defect:
    """One defect of a note store.

    ``index`` is the position of the note in the checked sequence and
    ``field`` the header field the defect is about, when either is known;
    the file layer uses them to name the file and line.
    """

    message: str
    code: str = SHAPE
    index: int | None = None
    field: str | None = None

    def __str__(self) -> str:
        return self.message


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= MAX_ID and is_valid(IdKind.METHOD_ID, value)


def parse_pin(text: Any) -> Key | None:
    """Return ``(id, rev)`` of a well-formed ``id@rev`` pin, else ``None``."""
    if not isinstance(text, str) or len(text) > MAX_PIN:
        return None
    match = _PIN.fullmatch(text)
    if match is None or not _valid_id(match.group(1)):
        return None
    return match.group(1), int(match.group(2))


def format_key(key: Key) -> str:
    """Return ``id@rev``."""
    return f"{key[0]}@{key[1]}"


def _pins(note: Mapping[str, Any]) -> list[Key]:
    return [pin for pin in map(parse_pin, note.get("uses", [])) if pin]


def _one_of(value: Any, allowed: frozenset[str]) -> bool:
    return (
        isinstance(value, str) and value in allowed
    )  # a list or dict is a defect, not a TypeError


def _text(value: Any, limit: int) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def check_note(note: Any, index: int | None = None) -> list[Defect]:
    """Defects of one note taken alone (the schema's part of the rules)."""

    def bad(message: str, field: str | None) -> Defect:
        return Defect(f"{name}: {message}", SHAPE, index, field)

    if not isinstance(note, dict) or not _valid_id(note.get("id")):
        shown = note.get("id") if isinstance(note, dict) else note
        return [Defect(f"{shown}: invalid id", SHAPE, index, "id")]
    name, kind = note["id"], note.get("kind")
    defects: list[Defect] = []
    unknown = set(note) - FIELDS
    if unknown:
        first = sorted(map(str, unknown))
        defects.append(bad(f"unknown fields {first}", first[0]))
    if not _one_of(kind, NOTE_KINDS):
        return [*defects, bad(f"unknown kind {kind!r}", "kind")]
    rev, statement = note.get("rev"), note.get("statement")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        return [*defects, bad("rev is a positive integer", "rev")]
    if not _text(statement, MAX_STATEMENT):
        defects.append(
            bad(f"statement is a nonempty string of at most {MAX_STATEMENT}", "statement")
        )
    uses, gaps = note.get("uses", []), note.get("gaps", [])
    if (
        not isinstance(uses, list)
        or any(parse_pin(u) is None for u in uses)
        or len(set(uses)) != len(uses)
        or len(uses) > MAX_USES
    ):
        defects.append(bad(f"uses is a list of at most {MAX_USES} distinct 'id@rev' pins", "uses"))
        uses = []
    if (
        not isinstance(gaps, list)
        or len(gaps) > MAX_GAPS
        or not all(_text(g, MAX_GAP) for g in gaps)
    ):
        defects.append(bad("gaps is a list of nonempty strings", "gaps"))
    if kind in _DERIVED and not uses:
        defects.append(bad(f"a {kind} declares what it uses", "uses"))
    if kind == "axiom":
        if uses or gaps:
            defects.append(
                bad(
                    "an axiom is taken as given; it has no uses and no gaps",
                    "uses" if uses else "gaps",
                )
            )
        if not _one_of(note.get("basis"), BASES):
            defects.append(bad("an axiom states its basis", "basis"))
    elif "basis" in note:
        defects.append(bad("only an axiom has a basis", "basis"))
    sources = note.get("sources", [])
    if (
        not isinstance(sources, list)
        or len(sources) > MAX_SOURCES
        or any(not is_valid(IdKind.REFERENCE_ID, s) for s in sources)
    ):
        defects.append(bad("sources is a list of reference ids", "sources"))
    elif note.get("basis") == "source" and not sources:
        defects.append(bad("an axiom taken from a source names the source", "sources"))
    if kind == "attempt":
        if parse_pin(note.get("goal")) is None or not _one_of(
            note.get("outcome"), ATTEMPT_OUTCOMES
        ):
            defects.append(
                bad(
                    "an attempt has a goal pin and an outcome",
                    "goal" if "goal" in note else "outcome",
                )
            )
    elif "goal" in note or "outcome" in note:
        defects.append(
            bad(
                "only an attempt has a goal and an outcome", "goal" if "goal" in note else "outcome"
            )
        )
    if "method_id" in note:
        if kind != "method":
            defects.append(bad("only a method has a method_id", "method_id"))
        elif not _valid_id(note["method_id"]):
            defects.append(bad("method_id is a method id such as ns.area.name", "method_id"))
    return defects


def _method_id_clashes(notes: Sequence[Note], records: Mapping[Key, Note]) -> list[Defect]:
    """A method_id names at most one current note, so the link to code is unambiguous.

    Older revisions of the same note may repeat it; they are records, not claims.
    """
    heads: dict[str, int] = {}
    for name, rev in records:
        heads[name] = max(rev, heads.get(name, 0))
    owner: dict[str, str] = {}
    found: list[Defect] = []
    order = sorted(range(len(notes)), key=lambda i: (notes[i]["id"], notes[i]["rev"]))
    for i in order:
        note = notes[i]
        target = note.get("method_id")
        if target is None or heads[note["id"]] != note["rev"]:
            continue
        if target in owner:
            message = f"{note['id']}: method_id {target} is already declared by {owner[target]}"
            found.append(Defect(message, STORE_RULE, i, "method_id"))
        else:
            owner[target] = note["id"]
    return found


def _cycles(records: Mapping[Key, Note], position: Mapping[Key, int]) -> list[Defect]:
    """Depth-first search with an explicit stack: a long valid chain must not exhaust recursion."""
    found: list[Defect] = []
    done: set[Key] = set()
    for start in sorted(records):
        if start in done:
            continue
        path, on_path = [start], {start}
        stack = [iter(_pins(records[start]))]
        while stack:
            target = next(stack[-1], None)
            if target is None:
                stack.pop()
                finished = path.pop()
                on_path.discard(finished)
                done.add(finished)
            elif target in on_path:
                loop = [*path[path.index(target) :], target]
                message = "circular dependency: " + " -> ".join(map(format_key, loop))
                found.append(Defect(message, STORE_RULE, position[path[-1]], "uses"))
            elif target not in done:
                path.append(target)
                on_path.add(target)
                stack.append(iter(_pins(records[target])))
    return found


def find_defects(notes: Any) -> list[Defect]:
    """Every defect of the store, with codes and positions; empty means it may be committed.

    Single-note defects are reported first and alone; rules between notes are
    checked only once every note is well formed, and cycles only once every
    pin resolves.
    """
    if not isinstance(notes, list):
        return [Defect("store: not a list of notes", SHAPE)]
    defects = [d for i, note in enumerate(notes) for d in check_note(note, i)]
    if defects:
        return defects
    records: dict[Key, Note] = {}
    position: dict[Key, int] = {}
    for i, note in enumerate(notes):
        key = (note["id"], note["rev"])
        if key in records:
            defects.append(
                Defect(f"{format_key(key)}: declared more than once", STORE_RULE, i, "rev")
            )
        records[key] = note
        position[key] = i
    declared = {name for name, _ in records}
    for i, note in enumerate(notes):
        name, goal = note["id"], parse_pin(note.get("goal"))
        targets = [(t, "uses") for t in _pins(note)] + ([(goal, "goal")] if goal else [])
        for target, field in targets:
            if target[0] not in declared:
                defects.append(Defect(f"{name}: uses undeclared {target[0]}", STORE_RULE, i, field))
            elif target not in records:
                message = f"{name}: pins {format_key(target)}, which is not on record"
                defects.append(Defect(message, STORE_RULE, i, field))
        cites_attempt = any(records.get(t, {}).get("kind") == "attempt" for t in _pins(note))
        if cites_attempt and note["kind"] not in _MAY_CITE_ATTEMPT:
            kind = note["kind"]
            message = (
                f"{name}: a {kind} cannot rest on an attempt; "
                "record what was found as an observation"
            )
            defects.append(Defect(message, STORE_RULE, i, "uses"))
    defects += _method_id_clashes(notes, records)
    return defects or _cycles(records, position)


def check_store(notes: Any) -> list[str]:
    """Return every defect of the store as text; an empty list means it may be committed."""
    return [d.message for d in find_defects(notes)]


class NoteStore:
    """A validated, immutable set of note revisions, indexed once for queries.

    Construction raises :class:`~ykn._core.errors.SchemaError` (a
    ``ValueError``) carrying every defect when the store is not well formed:
    standing is undefined on a store that breaks the rules. Queries on an
    unknown id or revision raise ``KeyError``.
    """

    def __init__(self, notes: Iterable[Mapping[str, Any]]) -> None:
        items = [copy.deepcopy(dict(n)) if isinstance(n, Mapping) else n for n in notes]
        defects = find_defects(items)
        if defects:
            raise SchemaError("; ".join(d.message for d in defects), code=defects[0].code)
        self._records: dict[Key, Note] = {(n["id"], n["rev"]): n for n in items}
        self._heads: dict[str, int] = {}
        for name, rev in self._records:
            self._heads[name] = max(rev, self._heads.get(name, 0))
        self._users: dict[Key, list[Key]] | None = None

    # --- lookup -------------------------------------------------------------

    def __contains__(self, name: object) -> bool:
        return name in self._heads

    def __len__(self) -> int:
        return len(self._records)

    def ids(self) -> list[str]:
        """Every declared id, sorted."""
        return sorted(self._heads)

    def keys(self) -> list[Key]:
        """Every revision on record, sorted."""
        return sorted(self._records)

    def current_rev(self, name: str) -> int:
        """The highest revision of ``name`` (``KeyError`` if undeclared)."""
        return self._heads[name]

    def key(self, name: str, rev: int | None = None) -> Key:
        """The revision ``rev`` of ``name``, or its current one; ``KeyError`` if not on record."""
        key = (name, self._heads[name] if rev is None else rev)
        if key not in self._records:
            raise KeyError(format_key(key))
        return key

    def get(self, name: str, rev: int | None = None) -> Note:
        """A copy of one revision's header."""
        return copy.deepcopy(self._records[self.key(name, rev)])

    # --- queries ------------------------------------------------------------

    def _closure(self, start: Key) -> list[Key]:
        """The revision and every revision it rests on, exactly as pinned, in a stable order."""
        seen, stack = {start}, [start]
        while stack:
            for target in _pins(self._records[stack.pop()]):
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        return sorted(seen)

    def rests_on(self, name: str, rev: int | None = None) -> list[Key]:
        """Every revision that a revision rests on, directly or not, without itself."""
        start = self.key(name, rev)
        return [key for key in self._closure(start) if key != start]

    def standing(self, name: str, rev: int | None = None) -> tuple[str, list[str]]:
        """Derive (standing, reasons).

        ``stale`` dominates ``incomplete``; both keep their reasons.
        """
        stale: list[str] = []
        incomplete: list[str] = []
        for member in self._closure(self.key(name, rev)):
            note = self._records[member]
            for target in _pins(note):
                head = self._heads[target[0]]
                if target[1] != head:
                    stale.append(
                        f"{format_key(member)} pins {format_key(target)}; current is @{head}"
                    )
            incomplete += [f"{format_key(member)}: gap: {gap}" for gap in note.get("gaps", [])]
            if note["kind"] in _UNESTABLISHED:
                incomplete.append(f"{format_key(member)}: a {note['kind']} is not established")
        if stale:
            return Standing.STALE.value, stale + incomplete
        if incomplete:
            return Standing.INCOMPLETE.value, incomplete
        return Standing.GROUNDED.value, []

    def footprint(self, name: str, rev: int | None = None) -> dict[str, list[str]]:
        """What a revision ultimately rests on, read from the revisions it pins, not later ones."""
        members = [(k, self._records[k]) for k in self._closure(self.key(name, rev))]
        return {
            "axioms": [format_key(k) for k, n in members if n["kind"] == "axiom"],
            "observations": [format_key(k) for k, n in members if n["kind"] == "observation"],
            "unestablished": [format_key(k) for k, n in members if n["kind"] in _UNESTABLISHED],
            "attempts": [
                f"{format_key(k)}: {n['outcome']}" for k, n in members if n["kind"] == "attempt"
            ],
            "sources": sorted({s for _, n in members for s in n.get("sources", [])}),
            "gaps": [f"{format_key(k)}: {gap}" for k, n in members for gap in n.get("gaps", [])],
        }

    def dependents(self, name: str) -> list[str]:
        """Current notes that rest on any revision of ``name``, directly or not: what to recheck."""
        if name not in self._heads:
            raise KeyError(name)
        if self._users is None:
            users: dict[Key, list[Key]] = {}
            for key, note in self._records.items():
                for target in _pins(note):
                    users.setdefault(target, []).append(key)
            self._users = users
        seen = {key for key in self._records if key[0] == name}
        stack = list(seen)
        while stack:  # one walk over the reversed graph, whatever the size of the store
            for user in self._users.get(stack.pop(), []):
                if user not in seen:
                    seen.add(user)
                    stack.append(user)
        return sorted({k[0] for k in seen if k[0] != name and k[1] == self._heads[k[0]]})

    def attempts_for(self, name: str) -> list[tuple[str, str]]:
        """Current attempts at a goal, with their outcomes: read these before trying again."""
        if name not in self._heads:
            raise KeyError(name)
        current = [self._records[(i, rev)] for i, rev in self._heads.items()]
        tries = [n for n in current if n["kind"] == "attempt"]
        return sorted(
            (n["id"], n["outcome"]) for n in tries if (parse_pin(n["goal"]) or ("", 0))[0] == name
        )


# --- functional API of the prototype ---------------------------------------------


def standing(
    notes: Sequence[Mapping[str, Any]], name: str, rev: int | None = None
) -> tuple[str, list[str]]:
    """Derive (standing, reasons) of ``name`` (current revision unless ``rev``)."""
    return NoteStore(notes).standing(name, rev)


def footprint(
    notes: Sequence[Mapping[str, Any]], name: str, rev: int | None = None
) -> dict[str, list[str]]:
    """What a revision ultimately rests on; see :meth:`NoteStore.footprint`."""
    return NoteStore(notes).footprint(name, rev)


def dependents(notes: Sequence[Mapping[str, Any]], name: str) -> list[str]:
    """Current notes that rest on any revision of ``name``; see :meth:`NoteStore.dependents`."""
    return NoteStore(notes).dependents(name)


def attempts_for(notes: Sequence[Mapping[str, Any]], name: str) -> list[tuple[str, str]]:
    """Current attempts at ``name`` with outcomes; see :meth:`NoteStore.attempts_for`."""
    return NoteStore(notes).attempts_for(name)
