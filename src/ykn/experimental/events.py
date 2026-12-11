"""Change events for impact analysis (experimental; ROADMAP P7.1).

Experimental: no stability promise (ROADMAP.md, "Ilk surum ve ertelenenler").

A change event (provenance/07_revalidation.md, "Degisiklik olaylari") names
what changed, its old and new version, the node of the dependency graph it
changed, the affected scope and the reason. ``schemas/change_events.schema.json``
is the JSON Schema of a document of events; :func:`event_problems` is its
hand-written counterpart (``tests/unit/test_revalidation_schemas.py`` checks
that both accept and reject the same documents).

Every kind has a default effect on what rests on the changed node:

``invalidate``
    Evidence reached by the change turns ``stale``; a result that needs it
    needs a re-run (code, contract, dependency or backend version, data or
    calibration, proof assumption). A corrected equation also invalidates
    the equation-to-code review it reaches.
``review``
    Dependent results need a person to look again (a corrected or retracted
    source, a corrected equation, a revised note). A source correction does
    not mean the mathematics is wrong.
``remove``
    The evidence record no longer counts (a revoked record, a corrupted
    file: ``SE4001``).
``policy``
    Every claim is re-evaluated under the new policy.

An event whose ``old`` and ``new`` are both given and equal changes nothing
(``effective: false``): a comment-only edit keeps the AST digest of the
scanner. A retraction, a revocation and a corruption are always effective.
A missing version (``null``) is never taken as "unchanged".

``exclusions`` are the only way to drop a candidate (step 2 of the
algorithm): each names a node and a justification (``scope_disjoint`` or
``irrelevant_dependency``). The checker cannot verify a justification, so
the certified profile ignores every exclusion.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from ykn._core.canonical import normalize
from ykn._core.enums import ChangeKind, DependencyNode
from ykn._core.errors import SchemaError

__all__ = [
    "EFFECTS",
    "EVENTS_SCHEMA_VERSION",
    "EXCLUSION_BASES",
    "MAX_EVENTS",
    "TARGET_KINDS",
    "ChangeEvent",
    "Exclusion",
    "event_problems",
    "events_document",
    "node_kind",
    "parse_events",
]

EVENTS_SCHEMA_VERSION: Final = "1.0"
#: Most events in one document.
MAX_EVENTS: Final = 1000
_MAX_TEXT: Final = 500
_MAX_VERSION: Final = 200
_MAX_EXCLUSIONS: Final = 64

#: Node ids are ``<dependency_node kind>:<name>``.
NODE_ID: Final = re.compile(r"(" + "|".join(k.value for k in DependencyNode) + r"):[!-~]{1,200}")

#: Change kind -> node kinds it may target (``None``: the event names no node).
TARGET_KINDS: Final[Mapping[str, frozenset[str] | None]] = MappingProxyType(
    {
        ChangeKind.CODE_CHANGED: frozenset({"implementation", "method"}),
        ChangeKind.CONTRACT_CHANGED: frozenset({"method"}),
        ChangeKind.DEPENDENCY_CHANGED: frozenset({"dependency"}),
        ChangeKind.REFERENCE_CORRECTED: frozenset({"reference"}),
        ChangeKind.REFERENCE_RETRACTED: frozenset({"reference"}),
        ChangeKind.EQUATION_CORRECTED: frozenset({"equation"}),
        ChangeKind.DATA_CHANGED: frozenset({"dataset"}),
        ChangeKind.ASSUMPTION_CHANGED: frozenset({"assumption"}),
        ChangeKind.EVIDENCE_CORRUPTED: frozenset({"evidence"}),
        ChangeKind.EVIDENCE_REVOKED: frozenset({"evidence"}),
        ChangeKind.NOTE_REVISED: frozenset({"note"}),
        ChangeKind.POLICY_CHANGED: None,
    }
)

#: Change kind -> default effect (the table of provenance/07_revalidation.md).
EFFECTS: Final[Mapping[str, str]] = MappingProxyType(
    {
        ChangeKind.CODE_CHANGED: "invalidate",
        ChangeKind.CONTRACT_CHANGED: "invalidate",
        ChangeKind.DEPENDENCY_CHANGED: "invalidate",
        ChangeKind.REFERENCE_CORRECTED: "review",
        ChangeKind.REFERENCE_RETRACTED: "review",
        ChangeKind.EQUATION_CORRECTED: "review",
        ChangeKind.DATA_CHANGED: "invalidate",
        ChangeKind.ASSUMPTION_CHANGED: "invalidate",
        ChangeKind.EVIDENCE_CORRUPTED: "remove",
        ChangeKind.EVIDENCE_REVOKED: "remove",
        ChangeKind.NOTE_REVISED: "review",
        ChangeKind.POLICY_CHANGED: "policy",
    }
)

_ALWAYS_EFFECTIVE: Final = frozenset(
    {
        ChangeKind.REFERENCE_RETRACTED,
        ChangeKind.EVIDENCE_CORRUPTED,
        ChangeKind.EVIDENCE_REVOKED,
    }
)

EXCLUSION_BASES: Final = ("scope_disjoint", "irrelevant_dependency")
_EVENT_FIELDS: Final = frozenset({"kind", "target", "old", "new", "scope", "reason", "exclusions"})
_EXCLUSION_FIELDS: Final = frozenset({"node", "basis", "reason"})


def node_kind(node_id: str) -> str:
    """The ``dependency_node`` kind of a node id (the part before the first colon)."""
    return node_id.split(":", 1)[0]


@dataclass(frozen=True, slots=True)
class Exclusion:
    """A candidate dropped from one event's reach, with its justification."""

    node: str
    basis: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"node": self.node, "basis": self.basis, "reason": self.reason}


@dataclass(frozen=True, slots=True)
class ChangeEvent:
    """One change: kind, changed node, old and new version, scope and reason."""

    kind: str
    target: str | None
    old: str | None
    new: str | None
    reason: str
    scope: Mapping[str, Any] | None = None
    exclusions: tuple[Exclusion, ...] = ()

    @property
    def effect(self) -> str:
        return EFFECTS[self.kind]

    @property
    def effective(self) -> bool:
        """False only for a versioned change whose old and new versions are equal."""
        if self.kind in _ALWAYS_EFFECTIVE:
            return True
        return not (self.old is not None and self.new is not None and self.old == self.new)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "old": self.old,
            "new": self.new,
            "scope": None if self.scope is None else dict(self.scope),
            "reason": self.reason,
            "exclusions": [e.to_dict() for e in self.exclusions],
        }


def _text(out: list[str], path: str, value: object, limit: int, *, nullable: bool) -> None:
    if value is None and nullable:
        return
    if not isinstance(value, str) or not value or len(value) > limit:
        what = "null or " if nullable else ""
        out.append(f"{path}: must be {what}a string of 1 to {limit} characters")


def _exclusion_problems(out: list[str], path: str, value: object) -> None:
    if not isinstance(value, list) or len(value) > _MAX_EXCLUSIONS:
        out.append(f"{path}: must be an array of at most {_MAX_EXCLUSIONS} exclusions")
        return
    for i, item in enumerate(value):
        here = f"{path}[{i}]"
        if not isinstance(item, Mapping):
            out.append(f"{here}: must be an object")
            continue
        extra = sorted(set(item) - _EXCLUSION_FIELDS)
        missing = sorted(_EXCLUSION_FIELDS - set(item))
        if extra:
            out.append(f"{here}: unknown field(s) {extra}")
        if missing:
            out.append(f"{here}: missing field(s) {missing}")
        node = item.get("node")
        if "node" in item and (not isinstance(node, str) or NODE_ID.fullmatch(node) is None):
            out.append(f"{here}.node: must be a node id such as claim:<name>")
        if "basis" in item and item.get("basis") not in EXCLUSION_BASES:
            out.append(f"{here}.basis: must be one of {list(EXCLUSION_BASES)}")
        if "reason" in item:
            _text(out, f"{here}.reason", item.get("reason"), _MAX_TEXT, nullable=False)


def _one_event(out: list[str], path: str, item: object) -> None:
    if not isinstance(item, Mapping):
        out.append(f"{path}: must be an object")
        return
    extra = sorted(set(item) - _EVENT_FIELDS)
    if extra:
        out.append(f"{path}: unknown field(s) {extra}")
    missing = sorted({"kind", "target", "old", "new", "reason"} - set(item))
    if missing:
        out.append(f"{path}: missing field(s) {missing}")
    kind = item.get("kind")
    if "kind" in item and kind not in TARGET_KINDS:
        out.append(f"{path}.kind: must be one of {[k.value for k in ChangeKind]}")
    target = item.get("target")
    if "target" in item:
        allowed = TARGET_KINDS.get(kind) if isinstance(kind, str) else None
        if kind == ChangeKind.POLICY_CHANGED:
            if target is not None:
                out.append(f"{path}.target: a policy change names no node (null)")
        elif not isinstance(target, str) or NODE_ID.fullmatch(target) is None:
            out.append(f"{path}.target: must be a node id such as method:<name>")
        elif allowed is not None and node_kind(target) not in allowed:
            out.append(f"{path}.target: {kind} targets a node of kind {sorted(allowed)}")
    for name in ("old", "new"):
        if name in item:
            _text(out, f"{path}.{name}", item.get(name), _MAX_VERSION, nullable=True)
    if "reason" in item:
        _text(out, f"{path}.reason", item.get("reason"), _MAX_TEXT, nullable=False)
    scope = item.get("scope")
    if scope is not None:
        if not isinstance(scope, Mapping):
            out.append(f"{path}.scope: must be null or an object")
        else:
            try:
                normalize(scope, f"{path}.scope")
            except (TypeError, ValueError) as exc:
                out.append(str(exc))
    if "exclusions" in item:
        _exclusion_problems(out, f"{path}.exclusions", item.get("exclusions"))


def event_problems(document: object) -> list[str]:
    """Every way ``document`` fails ``schemas/change_events.schema.json``; empty when valid."""
    out: list[str] = []
    if not isinstance(document, Mapping):
        return ["$: must be an object"]
    extra = sorted(set(document) - {"schema_version", "events"})
    if extra:
        out.append(f"$: unknown field(s) {extra}")
    if document.get("schema_version") != EVENTS_SCHEMA_VERSION:
        out.append(f"$.schema_version: must be {EVENTS_SCHEMA_VERSION!r}")
    events = document.get("events")
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        out.append(f"$.events: must be an array of at most {MAX_EVENTS} events")
        return out
    for i, item in enumerate(events):
        _one_event(out, f"$.events[{i}]", item)
    return out


def parse_events(document: object) -> list[ChangeEvent]:
    """The events of a valid document; :class:`SchemaError` (``SE1001``) listing every problem."""
    problems = event_problems(document)
    if problems:
        raise SchemaError("; ".join(problems)[:2000])
    assert isinstance(document, Mapping)
    events: list[ChangeEvent] = []
    for item in document["events"]:
        scope = item.get("scope")
        events.append(
            ChangeEvent(
                kind=item["kind"],
                target=item["target"],
                old=item["old"],
                new=item["new"],
                reason=item["reason"],
                scope=None if scope is None else MappingProxyType(dict(normalize(scope))),
                exclusions=tuple(
                    Exclusion(e["node"], e["basis"], e["reason"])
                    for e in item.get("exclusions", [])
                ),
            )
        )
    return events


def events_document(events: Sequence[ChangeEvent]) -> dict[str, Any]:
    """The JSON document of ``events`` (the inverse of :func:`parse_events`)."""
    return {"schema_version": EVENTS_SCHEMA_VERSION, "events": [e.to_dict() for e in events]}
