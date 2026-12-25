"""What the rest of a project says about the assumptions of a theory (ADR-0045).

A theory can say where an assumption is also recorded: as a note of the memory
(``note = "orbit.point_masses@1"``) and as a condition under which methods make their claims
(``condition = "A.point_masses"``). Two questions can be answered then that no single record
answers:

- does the note of a result name everything that the result rests on? Until now a note was only
  checked for the form of its ``uses`` (memory/01_axiomatic_notes.md). :func:`against_notes`
  compares them with what the derivation needs.
- what falls when an assumption is withdrawn: :func:`without_condition` adds the results of the
  theories to the claims about the code (ADR-0023).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.config import assumption_key
from ykn.memory.notes import Key, NoteStore, format_key, parse_pin
from ykn.reporting.theory import Study
from ykn.theory.document import Assumption, Result

__all__ = ["Finding", "against_notes", "has_notes", "without_condition"]

#: Kinds of notes that nothing can be derived from.
_NO_GROUND: Final = frozenset({"attempt", "decision", "question", "method"})


@dataclass(frozen=True, slots=True)
class Finding:
    """Something that a theory and the notes say differently.

    ``wrong`` is false for a remark: the notes are not in conflict with the theory, they could
    say more, or less.
    """

    name: str
    text: str
    wrong: bool = True


def has_notes(study: Study) -> bool:
    return any(own.note for own in _entries(study))


def _entries(study: Study) -> list[Assumption | Result]:
    return [*study.theory.assumptions.values(), *study.theory.results.values()]


def against_notes(study: Study, notes: NoteStore) -> list[Finding]:
    """Compare a theory with the notes that it names."""
    out: list[Finding] = []
    keys: dict[str, Key] = {}
    recorded = frozenset(notes.keys())
    for own in _entries(study):
        key = parse_pin(own.note) if own.note else None
        if key is None:
            continue
        if key not in recorded:
            out.append(Finding(own.name, f"{format_key(key)} is not recorded"))
            continue
        keys[own.name] = key
        current = notes.current_rev(key[0])
        if key[1] != current:
            out.append(
                Finding(own.name, f"{format_key(key)} is old, the current one is @{current}")
            )
        kind = notes.get(*key)["kind"]
        if kind in _NO_GROUND:
            article = "an" if kind[0] in "aeiou" else "a"
            out.append(Finding(own.name, f"{format_key(key)} is {article} {kind}, no statement"))
    for name in study.theory.results:
        if name in keys:
            out += _result(study, notes, name, keys)
    return out


def _result(study: Study, notes: NoteStore, name: str, keys: dict[str, Key]) -> list[Finding]:
    """What the note of a result leaves out, and what it names without need."""
    key = keys[name]
    found = study.frontier(name)
    said = f"its note {format_key(key)}"
    if notes.get(*key)["kind"] == "conjecture":
        if not found.ways:
            return []
        return [Finding(name, f"{said} is a conjecture, and the theory derives it", wrong=False)]
    if not found.ways:
        return [Finding(name, f"{said} calls it a result, and the theory does not derive it")]
    named = {key, *notes.rests_on(*key)}
    ways = [[n for n in way if keys.get(n) not in named] for way in found.ways]
    left = min(ways, key=lambda way: (len(way), way))
    hidden: dict[Key, list[str]] = {}
    for n in left:
        if n in keys:
            hidden.setdefault(keys[n], []).append(n)
    out = [
        Finding(
            name, f"it rests on {', '.join(own)} ({format_key(pin)}), which {said} does not name"
        )
        for pin, own in hidden.items()
    ]
    untold = [n for n in left if n not in keys]
    if untold:
        text = f"it rests on {', '.join(untold)}, for which no note is named"
        out.append(Finding(name, text, wrong=False))
    idle = [
        f"{n} ({format_key(keys[n])})"
        for n in found.among
        if found.role(n) == "not needed" and keys.get(n) in named
    ]
    if idle:
        out.append(
            Finding(name, f"{said} names {', '.join(idle)}, which it does not need", wrong=False)
        )
    return out


def without_condition(studies: Iterable[Study], names: Collection[str]) -> list[dict[str, Any]]:
    """The results of theories that no longer follow when some conditions are withdrawn."""
    asked = {assumption_key(name) for name in names}
    out = []
    for study in studies:
        theory = study.theory
        gone = {
            a.name
            for a in theory.assumptions.values()
            if a.condition and assumption_key(a.condition) in asked
        }
        if not gone:
            continue
        for name, result in theory.results.items():
            found = study.frontier(name)
            if not found.ways:
                continue
            left = [way for way in found.ways if not gone & set(way)]
            out.append(
                {
                    "theory": theory.where,
                    "result": name,
                    "says": result.formula.text,
                    "holds": bool(left),
                    "needs": sorted(gone & {n for way in found.ways for n in way}),
                }
            )
    return out
