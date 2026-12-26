"""One graph for everything a project records: what rests on what, across all kinds (ADR-0051).

A project says its things in separate places. A theory has assumptions and results, the source has
functions, the evidence is about claims, the memory keeps notes, and sources are cited in all of
them. Each place answers its own questions. The question that matters most crosses them: this
assumption is wrong, so what has to be looked at again?

A node is one thing under its own name. It has *ways*: sets of other nodes, each of which is enough
for it. A result that follows from two different sets of assumptions stands as long as one of them
does, so a withdrawn assumption takes down less than whatever is connected to it. This is the
bookkeeping of J. de Kleer's assumption-based truth maintenance ("An assumption-based TMS",
Artificial Intelligence 28, 1986), here over records that exist anyway.

The same thing can be recorded twice: an assumption of a theory can also be a note and a condition
of a method. Such nodes are one thing for every question (:attr:`Chain.same`).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Final

from ykn._core.config import assumption_key
from ykn._core.text import alike
from ykn.catalog.dependence import Dependence
from ykn.chain.code import Computed, Links
from ykn.memory.notes import NoteStore, format_key, parse_pin
from ykn.theory.document import SUFFIX, Assumption, Result, Theory

__all__ = ["KINDS", "Chain", "Key", "Node", "Records", "stem"]

#: The kinds of nodes, in the order in which a list shows them.
KINDS: Final[Mapping[str, str]] = {
    "source": "a source that is cited",
    "condition": "a condition of methods",
    "assumption": "an assumption of a theory",
    "result": "a result of a theory",
    "code": "what a function computes of a theory",
    "function": "a function",
    "claim": "a claim",
    "note": "a note",
}

#: What a node is: its kind and its name.
Key = tuple[str, str]


@dataclass(frozen=True, slots=True)
class Node:
    kind: str
    name: str
    #: What it says, in one line.
    says: str = ""
    #: ``given`` for what nothing is asked of, ``holds``, ``open`` or ``fails``.
    state: str = "given"
    #: The same in words.
    stands: str = ""
    where: str = ""
    #: Sets of other nodes, each enough for this one. Empty for what rests on nothing.
    ways: tuple[frozenset[Key], ...] = ()
    #: What else there is to say: the basis of an assumption, the entry of a function.
    more: Mapping[str, Any] = field(default_factory=dict, compare=False)

    @property
    def key(self) -> Key:
        return self.kind, self.name


@dataclass(frozen=True)
class Records:
    """What a project has: each part can be missing."""

    links: Sequence[Links] = ()
    functions: Dependence | None = None
    #: The claims of an audit, and the import name of the function of a method.
    claims: Sequence[Mapping[str, Any]] = ()
    symbols: Mapping[str, str] = field(default_factory=dict)
    #: The sources that a method cites.
    cited: Mapping[str, Sequence[str]] = field(default_factory=dict)
    notes: NoteStore | None = None


def stem(theory: Theory) -> str:
    """The name of a theory: that of its file."""
    return PurePosixPath(theory.where.replace("\\", "/")).name.removesuffix(SUFFIX)


class Chain:
    """The nodes of a project. Nothing is worked out before it is asked for."""

    def __init__(self, records: Records) -> None:
        self.records = records
        self.theories = {stem(links.theory): links for links in records.links}
        self._nodes: dict[Key, Node] = {}
        self._claims = {str(c["claim_id"]): c for c in records.claims}
        self._claims_of: dict[str, list[str]] = {}
        for claim_id, claim in self._claims.items():
            symbol = records.symbols.get(str(claim["method_id"]), "")
            self._claims_of.setdefault(symbol, []).append(claim_id)
        self._entries: dict[str, list[tuple[str, str]]] = {}
        for name, links in self.theories.items():
            for own in links.theory.code.values():
                symbol = links.symbol(own) or own.function
                self._entries.setdefault(symbol, []).append((name, own.name))
        self.same = self._recorded_twice()

    # --- names --------------------------------------------------------------------------------

    def names(self) -> Iterator[Key]:
        """Every node there is, without working anything out."""
        found: dict[Key, None] = {}
        for name, links in self.theories.items():
            theory = links.theory
            for own in theory.assumptions.values():
                found["assumption", f"{name}:{own.name}"] = None
                if own.condition:
                    found["condition", assumption_key(own.condition)] = None
            for result in theory.results.values():
                found["result", f"{name}:{result.name}"] = None
            for link in theory.code.values():
                found["code", f"{name}:code.{link.name}"] = None
        if self.records.functions is not None:
            found |= {("function", symbol): None for symbol in self.records.functions.functions}
        found |= {("function", symbol): None for symbol in self._entries}
        for claim_id, claim in self._claims.items():
            found["claim", claim_id] = None
            for condition in claim["rests_on"]["conditions"] or ():
                found["condition", assumption_key(condition)] = None
        pins = [] if self.records.notes is None else self.records.notes.keys()
        found |= {("note", format_key(pin)): None for pin in pins}
        for source in self._sources():
            found["source", source] = None
        yield from found

    def _sources(self) -> Iterator[str]:
        for links in self.theories.values():
            for _, own in _entries(links.theory):
                if own.source:
                    yield own.source
        for keys in self.records.cited.values():
            yield from keys

    def find(self, text: str) -> list[Key]:
        """What a name can mean, best first: the whole name, else the end of one."""
        asked = text.strip()
        every = list(self.names())
        whole = [k for k in every if asked == k[1] or self._bare(k) == asked]
        if whole:
            return whole
        dotted = asked.replace(":", ".")
        return [
            k
            for k in every
            if (k[0] in ("assumption", "result", "code") and k[1].partition(":")[2] == asked)
            or (k[0] == "function" and k[1].endswith(f".{dotted}"))
            or (k[0] == "condition" and assumption_key(asked) == k[1])
        ]

    def _bare(self, key: Key) -> str:
        """A note without its revision, if that is the current one."""
        notes = self.records.notes
        if key[0] != "note" or notes is None:
            return key[1]
        pin = parse_pin(key[1])
        assert pin is not None
        return pin[0] if notes.current_rev(pin[0]) == pin[1] else key[1]

    def near(self, text: str) -> list[str]:
        """Names that look like one that means nothing."""
        names = {k[1]: None for k in self.names()}
        names |= {k[1].partition(":")[2]: None for k in self.names() if ":" in k[1]}
        return list(alike(text, list(names)))

    # --- what is recorded twice -----------------------------------------------------------------

    def _recorded_twice(self) -> dict[Key, frozenset[Key]]:
        """An assumption with its note and its condition, a result with its note."""
        groups: list[set[Key]] = []
        for name, links in self.theories.items():
            for kind, own in _entries(links.theory):
                group: set[Key] = {(kind, f"{name}:{own.name}")}
                if own.note:
                    group.add(("note", own.note))
                if isinstance(own, Assumption) and own.condition:
                    group.add(("condition", assumption_key(own.condition)))
                for other in [g for g in groups if g & group]:
                    groups.remove(other)
                    group |= other
                groups.append(group)
        return {key: frozenset(group) for group in groups if len(group) > 1 for key in group}

    # --- nodes ----------------------------------------------------------------------------------

    def node(self, key: Key) -> Node:
        if key not in self._nodes:
            kind, name = key
            self._nodes[key] = getattr(self, f"_{kind}")(name)
        return self._nodes[key]

    def _of_theory(self, name: str) -> tuple[str, Links, str]:
        theory, _, own = name.partition(":")
        return theory, self.theories[theory], own

    def _assumption(self, name: str) -> Node:
        _, links, own = self._of_theory(name)
        said = links.theory.assumptions[own]
        more = {"basis": said.basis, "means": said.means, "instead_of": said.instead_of}
        ways = (frozenset({("source", said.source)}),) if said.source else ()
        where = links.theory.where
        return Node("assumption", name, said.formula.text, "given", said.basis, where, ways, more)

    def _result(self, name: str) -> Node:
        theory, links, own = self._of_theory(name)
        said = links.theory.results[own]
        found = links.known.frontier(own)
        ways = tuple(frozenset(("assumption", f"{theory}:{n}") for n in w) for w in found.ways)
        state = "holds" if ways else "fails" if found.whole.verdict == "fails" else "open"
        stands = {
            "holds": "follows from the theory",
            "fails": "does not follow",
            "open": "is not shown",
        }[state]
        more = {"means": said.means, "complete": found.complete, "source": said.source}
        if not ways:  # nothing is known of what it needs, so it may need everything
            among = links.known.among(own)
            ways = (frozenset(("assumption", f"{theory}:{n}") for n in among),)
        return Node(
            "result", name, said.formula.text, state, stands, links.theory.where, ways, more
        )

    def _code(self, name: str) -> Node:
        theory, links, own = self._of_theory(name)
        found = links.computed(own.removeprefix("code."))
        state = {"follows": "holds", "differs": "fails", "missing": "fails"}.get(
            found.verdict, "open"
        )
        gives = ", ".join(found.link.gives.values())
        symbol = found.symbol or found.link.function
        rests = {("code", f"{theory}:code.{n}") for n in found.relies}
        if found.link.claim:
            rests.add(("claim", found.link.claim))
        ways = [{("assumption", f"{theory}:{n}") for n in way} for way in found.ways]
        if found.verdict not in ("follows", "agrees"):  # what it needs is not known
            among = found.link.using or links.theory.in_force()
            ways = [
                {
                    ("assumption" if n in links.theory.assumptions else "result", f"{theory}:{n}")
                    for n in among
                }
            ]
        every = tuple(frozenset({*way, *rests}) for way in ways)
        stands = {"follows": "follows from the theory"}.get(found.verdict) or _said(found)
        more = {"computed": found, "function": symbol}
        return Node(
            "code", name, f"{symbol} gives {gives}", state, stands, links.theory.where, every, more
        )

    def _function(self, symbol: str) -> Node:
        functions = self.records.functions
        surveyed = functions.functions.get(symbol) if functions is not None else None
        below: set[Key] = set()
        if functions is not None:
            below |= {("function", other) for other in functions.rests_on.get(symbol, ())}
        entries = [("code", f"{t}:code.{n}") for t, n in self._entries.get(symbol, ())]
        below |= {e for e in entries if self.node(e).state != "fails"}
        for claim_id in self._claims_of.get(symbol, ()):
            method = str(self._claims[claim_id]["method_id"])
            below |= {("source", key) for key in self.records.cited.get(method, ())}
        where = f"{surveyed.path}:{surveyed.line}" if surveyed is not None else ""
        if not where and entries:
            found = self.node(entries[0]).more["computed"]
            where = f"{found.path}:{found.line}" if found.path else ""
        more = {
            "computes": [name for _, name in entries],
            "claims": list(self._claims_of.get(symbol, ())),
            "tested": surveyed.tested if surveyed is not None else None,
        }
        ways = (frozenset(below),) if below else ()
        return Node("function", symbol, "", "holds", "", where, ways, more)

    def _claim(self, claim_id: str) -> Node:
        claim = self._claims.get(claim_id)
        if claim is None:
            return Node("claim", claim_id, "", "open", "is not among the claims of the project")
        support = str(claim["support"])
        state = {"supported": "holds", "contradicted": "fails"}.get(support, "open")
        stands = {
            "supported": "is shown",
            "contradicted": "is contradicted",
            "review_required": "waits for a decision",
        }.get(support, "is not shown")
        below: set[Key] = set()
        symbol = self.records.symbols.get(str(claim["method_id"]))
        if symbol:
            below.add(("function", symbol))
        for condition in claim["rests_on"]["conditions"] or ():
            below.add(("condition", assumption_key(condition)))
        tests = [str(e["test"]) for e in claim["evidence"] if e.get("supports") and e.get("test")]
        more = {"support": support, "tests": sorted(set(tests)), "method": claim["method_id"]}
        ways = (frozenset(below),) if below else ()
        return Node("claim", claim_id, str(claim["proposition"]), state, stands, "", ways, more)

    def _condition(self, name: str) -> Node:
        return Node("condition", name, stands="is taken for granted")

    def _note(self, name: str) -> Node:
        notes, pin = self.records.notes, parse_pin(name)
        recorded = [] if notes is None else notes.keys()
        if notes is None or pin is None or pin not in recorded:
            return Node("note", name, "", "open", "is not recorded")
        note = notes.get(*pin)
        standing, _ = notes.standing(*pin)
        below = {("note", text) for text in note.get("uses", ())}
        state = "holds" if standing == "grounded" else "open"
        ways = (frozenset(below),) if below else ()
        more = {"kind": note["kind"], "standing": standing}
        says = " ".join(str(note["statement"]).split())
        return Node("note", name, says, state, f"is {standing}", "", ways, more)

    def _source(self, name: str) -> Node:
        return Node("source", name)

    def ordered(self, keys: Iterable[Key]) -> list[Key]:
        """Nodes by kind and name, but those of a theory in the order of its file."""
        kinds = list(KINDS)

        def place(key: Key) -> tuple[int, str, int, str]:
            theory, _, own = key[1].partition(":")
            if theory not in self.theories or not own:
                return kinds.index(key[0]), key[1], 0, ""
            said = self.theories[theory].theory
            names = [*said.assumptions, *said.results, *(f"code.{n}" for n in said.code)]
            return kinds.index(key[0]), theory, names.index(own) if own in names else 0, own

        return sorted(keys, key=place)

    # --- questions ------------------------------------------------------------------------------

    def whole(self) -> dict[Key, Node]:
        """Every node, worked out."""
        waiting = list(self.names())
        out: dict[Key, Node] = {}
        while waiting:
            key = waiting.pop()
            if key in out:
                continue
            out[key] = node = self.node(key)
            waiting += [k for way in node.ways for k in way if k not in out]
        return out

    def as_one(self, keys: Iterable[Key]) -> set[Key]:
        """The nodes with everything that records the same."""
        return {same for key in keys for same in self.same.get(key, frozenset({key}))}

    def fallen(self, withdrawn: Collection[Key]) -> dict[Key, frozenset[Key]]:
        """What no longer stands when some nodes are withdrawn, each with what it misses.

        Something falls when each of its ways has lost a member. Functions that call each other
        do not hold each other up: they fall together when something else takes one of them down.
        """
        nodes = self.whole()
        gone = {k for k in self.as_one(withdrawn) if k in nodes}
        above: dict[Key, set[Key]] = {}
        for key, node in nodes.items():
            for way in node.ways:
                for below in way:
                    above.setdefault(below, set()).add(key)
        waiting = list(gone)
        while waiting:
            for key in above.get(waiting.pop(0), ()):
                if key not in gone and all(way & gone for way in nodes[key].ways):
                    also = [k for k in self.as_one([key]) if k in nodes and k not in gone]
                    gone |= set(also)
                    waiting += also
        first = self.as_one(withdrawn)
        return {k: frozenset() if k in first else self._misses(nodes[k], gone) for k in gone}

    def _misses(self, node: Node, gone: Collection[Key]) -> frozenset[Key]:
        """What something that fell rested on and is gone, or else what records the same."""
        if all(any(k in gone for k in way) for way in node.ways):
            return frozenset(k for way in node.ways for k in way if k in gone)
        return frozenset(k for k in self.as_one([node.key]) if k != node.key and k in gone)


def _entries(theory: Theory) -> Iterator[tuple[str, Assumption | Result]]:
    for assumption in theory.assumptions.values():
        yield "assumption", assumption
    for result in theory.results.values():
        yield "result", result


def _said(found: Computed) -> str:
    """Why nothing is shown of what a function gives."""
    points = max((s.points for s in found.statements), default=0)
    if found.verdict == "agrees":
        return f"agrees at {points} points, and nothing derives it"
    if found.verdict == "unread":
        return f"its source is not read: {found.reason}"
    if found.verdict == "differs":
        return "computes something else"
    if found.verdict == "missing":
        return "is not found"
    notes = [found.reason, *(s.note for s in found.statements if s.verdict == "open")]
    why = next((note for note in notes if note), "")
    return f"is not decided: {why}" if why else "is not decided"
