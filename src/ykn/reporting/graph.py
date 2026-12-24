"""What rests on what in a project, and what is shown of it (``ykn graph``, ADR-0044).

The functions and the calls between them come from the source
(:func:`ykn.catalog.dependence.dependence`), so a graph can be drawn before anything is claimed.
Where claims are made, the audit says how each one stands. This module joins the two, chooses how
much of a project fits into one picture (:func:`drawn`) and writes it as text;
:mod:`ykn.reporting.graph_page` draws it.

A line is left out of the picture when others imply it: if ``a`` rests on ``b`` and ``b`` on
``c``, that ``a`` calls ``c`` as well adds nothing for a reader. Modules often rest on each other;
between them the lines go the way of most calls, and those against it are counted and not drawn.
The list of every function names all of its direct calls.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from ykn.catalog.dependence import Dependence
from ykn.catalog.survey import SurveyedFunction
from ykn.evidence.audit import AuditReport
from ykn.evidence.coverage import coverage
from ykn.reporting.layout import sequence
from ykn.reporting.wording import stands

__all__ = [
    "MODULE_STATES",
    "MOST_DRAWN",
    "STATES",
    "Claimed",
    "Drawing",
    "Graph",
    "Node",
    "claims_by_function",
    "drawn",
    "module_of_function",
    "outline",
    "rows",
    "summary",
    "why_start",
]

#: Most nodes of one picture. Beyond it the functions of a module become one node.
MOST_DRAWN: Final = 70
#: The states of a function, the worst first, and what they say of it.
STATES: Final = {
    "fails": "a test speaks against a claim about it",
    "asks": "someone has to decide about a claim",
    "hole": "a claim about it is not shown yet",
    "shown": "what is claimed about it is shown",
    "quiet": "no claim; a test reaches it",
    "bare": "no claim, and no test reaches it",
}
#: The same of a module.
MODULE_STATES: Final = {
    "fails": "a test speaks against a claim in this module",
    "asks": "someone has to decide about a claim in this module",
    "part": "a module with claims, not all of it shown",
    "shown": "a module of which every function is shown",
    "quiet": "a module without a claim",
}


@dataclass(frozen=True, slots=True)
class Claimed:
    """A claim about a function, as the audit finds it."""

    claim_id: str
    says: str
    stands: str
    mark: str


@dataclass(frozen=True)
class Graph:
    """The functions of a project, what each rests on, and what is claimed about them."""

    title: str
    of: Dependence
    claims: Mapping[str, Sequence[Claimed]] = field(default_factory=dict)  # by function
    starts: Sequence[str] = ()  # the functions that a first claim is easy for

    @property
    def elsewhere(self) -> int:
        """How many claims are about something that is no function of the graph."""
        return sum(len(c) for name, c in self.claims.items() if name not in self.of.functions)

    def around(self, names: Collection[str]) -> Graph:
        """The part with ``names``, everything that they rest on and everything on them."""
        of = self.of.around(names)
        claims = {name: said for name, said in self.claims.items() if name in of.functions}
        return Graph(self.title, of, claims, [name for name in self.starts if name in of.functions])

    def mark(self, name: str) -> str:
        """The state of a function: the worst of its claims, or whether a test reaches it."""
        marks = {claimed.mark for claimed in self.claims.get(name, ())}
        if marks:
            return next(mark for mark in STATES if mark in marks)
        return "quiet" if self.of.functions[name].tested else "bare"

    def counts(self) -> Counter[str]:
        return Counter(map(self.mark, self.of.functions))


def claims_by_function(report: AuditReport) -> dict[str, list[Claimed]]:
    """The claims of an audit by the import name of the function that they are about."""
    symbols = {name: str(entry.get("symbol")) for name, entry in report.entries.items()}
    rows = {row["claim_id"]: row for row in coverage(report.claims)["claims"]}
    found: dict[str, list[Claimed]] = {}
    for claim in report.claims:
        said, mark = stands(claim, rows[claim["claim_id"]].get("scenarios") or [])
        claimed = Claimed(claim["claim_id"], claim["proposition"], said, mark)
        found.setdefault(symbols.get(claim["method_id"], ""), []).append(claimed)
    return found


# --- what is drawn -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Node:
    """A function, or a module with the functions that it stands for."""

    name: str
    label: str
    place: str  # what stands below the label: the module, or how many functions
    mark: str
    functions: tuple[str, ...]

    @property
    def group(self) -> bool:
        return self.functions != (self.name,)


@dataclass(frozen=True)
class Drawing:
    nodes: Mapping[str, Node]
    edges: tuple[tuple[str, str], ...]
    by_name: frozenset[tuple[str, str]]  # the edges that only the name of a method suggests
    alone: tuple[str, ...]  # functions that are not in the picture: no line would lead to them
    against: int = 0  # between modules: the lines that run against the others, not drawn

    @property
    def grouped(self) -> bool:
        return any(node.group for node in self.nodes.values())


def module_of_function(function: SurveyedFunction) -> str:
    """The module of a function: what is before its name, and before its class for a method."""
    return function.symbol.rsplit(".", 2 if function.kind == "method" else 1)[0]


def _group(module: str) -> str:
    return f"{module}."  # a function may have the name of a module


def _levels(graph: Graph, focus: Collection[str]) -> Iterator[dict[str, str]]:
    """What each function is drawn as, from the finest picture to the coarsest."""
    modules = {name: module_of_function(f) for name, f in graph.of.functions.items()}
    yield {name: name for name in modules}
    if focus:
        used_by = graph.of.used_by()
        near = {n for name in focus for n in (*graph.of.rests_on[name], *used_by[name])} | {*focus}
        for kept in (near, focus):
            yield {name: name if name in kept else _group(m) for name, m in modules.items()}
    for depth in range(max((m.count(".") for m in modules.values()), default=0), -1, -1):
        yield {name: _group(".".join(m.split(".")[: depth + 1])) for name, m in modules.items()}


def drawn(graph: Graph, focus: Collection[str] = ()) -> Drawing:
    """The finest picture of ``graph`` that has at most :data:`MOST_DRAWN` nodes.

    The functions of ``focus`` are drawn as such as long as they fit.
    """
    held: dict[str, list[str]] = {}
    sure: set[tuple[str, str]] = set()
    edges: Counter[tuple[str, str]] = Counter()
    alone: tuple[str, ...] = ()
    for level in _levels(graph, focus):
        held, alone = {}, ()
        for name, node in level.items():
            held.setdefault(node, []).append(name)
        edges = Counter(
            (level[a], level[b])
            for a, below in graph.of.rests_on.items()
            for b in below
            if level[a] != level[b]
        )
        sure = {
            (level[a], level[b])
            for a, below in graph.of.rests_on.items()
            for b in below
            if (a, b) not in graph.of.by_name
        }
        if len(held) > MOST_DRAWN:  # what stands alone need not be in the picture
            linked = {end for edge in edges for end in edge}
            alone = tuple(n for node, names in held.items() if node not in linked for n in names)
            held = {node: names for node, names in held.items() if node in linked}
        if len(held) <= MOST_DRAWN:
            break
    modules = [module_of_function(f) for f in graph.of.functions.values()]
    top = _shared(modules) if len(set(modules)) > 1 else None
    nodes = {node: _node(graph, node, tuple(names), top) for node, names in held.items()}
    kept = _one_way(list(nodes), edges) if any(n.group for n in nodes.values()) else list(edges)
    # what is certain is not left out for a way that only a name suggests
    firm = _told(nodes, [edge for edge in kept if edge in sure])
    told = [e for e in _told(nodes, kept) if e not in sure]
    lines = [edge for edge in kept if edge in {*firm, *told}]
    return Drawing(nodes, tuple(lines), frozenset(told), alone, len(edges) - len(kept))


def _one_way(names: Sequence[str], edges: Mapping[tuple[str, str], int]) -> list[tuple[str, str]]:
    """The edges that go along with most calls: without them there is no cycle."""
    number = {name: i for i, name in enumerate(names)}
    weights = {(number[a], number[b]): float(count) for (a, b), count in edges.items()}
    rank = {node: place for place, node in enumerate(sequence(len(names), weights))}
    return [(a, b) for a, b in edges if rank[number[a]] < rank[number[b]]]


def _shared(modules: Sequence[str]) -> str:
    """The package that all of ``modules`` are in, with a dot, or nothing."""
    parts = [m.split(".") for m in modules]
    count = 0
    while all(len(p) > count + 1 and p[count] == parts[0][count] for p in parts):
        count += 1
    return "".join(f"{part}." for part in parts[0][:count]) if parts else ""


def _node(graph: Graph, node: str, names: tuple[str, ...], top: str | None) -> Node:
    if names == (node,):
        function = graph.of.functions[node]
        module = module_of_function(function)
        place = "" if top is None else module.removeprefix(top)
        return Node(node, node.removeprefix(f"{module}."), place, graph.mark(node), names)
    marks = Counter(map(graph.mark, names))
    many = f"{len(names)} function{'s' if len(names) > 1 else ''}"
    said = [
        f"{marks[m]} {word}" for m, word in (("shown", "shown"), ("hole", "not yet")) if marks[m]
    ]
    mark = next((m for m in ("fails", "asks") if marks[m]), "quiet")
    if mark == "quiet" and said:
        mark = "shown" if marks["shown"] == len(names) else "part"
    label = node.removesuffix(".").removeprefix(top or "")
    return Node(node, label, ", ".join([many, *said]), mark, names)


def _told(nodes: Mapping[str, Node], edges: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """The edges without those that others imply; inside a cycle all of them stay."""
    after: dict[str, list[str]] = {name: [] for name in nodes}
    for a, b in edges:
        after[a].append(b)
    below: dict[str, set[str]] = {}
    for name in nodes:
        seen: set[str] = set()
        stack = list(after[name])
        while stack:
            at = stack.pop()
            if at not in seen:
                seen.add(at)
                stack += after[at]
        below[name] = seen
    return [
        (a, b)
        for a, b in edges
        if a in below[b]
        or not any(
            c != b and b in below[c] and c not in below[b] and a not in below[c] for c in after[a]
        )
    ]


# --- as text -----------------------------------------------------------------------------------


def _many(count: int, one: str, several: str) -> str:
    return f"{count} {one if count == 1 else several}"


def summary(graph: Graph) -> str:
    """How many functions there are, and how they stand."""
    counts, total = graph.counts(), len(graph.of.functions)
    if not total:
        return "no function was seen to compute something."
    none = counts["quiet"] + counts["bare"]
    said = [
        f"{counts[mark]} {word}"
        for mark, word in (
            ("shown", "shown"),
            ("hole", "not shown yet"),
            ("fails", "with a test against it"),
            ("asks", "waiting for a decision"),
        )
        if counts[mark]
    ]
    if not said:
        said = ["none has a claim yet"]
    elif none:
        said.append(f"{none} without a claim")
    compute = _many(total, "function computes something", "functions compute something")
    text = f"{compute}, or rest{'s' if total == 1 else ''} on one that does: {', '.join(said)}."
    if others := graph.elsewhere:
        text += f" {_many(others, 'claim is', 'claims are')} about something else."
    return text


def outline(drawing: Drawing, most: int = 60) -> list[str]:
    """The picture as an indented list: below a name stands what it rests on."""
    after: dict[str, list[str]] = {name: [] for name in drawing.nodes}
    into: Counter[str] = Counter()
    for a, b in drawing.edges:
        after[a].append(b)
        into[b] += 1
    rows: list[tuple[str, str]] = []
    told: set[str] = set()
    brief = {**STATES, "shown": "shown", "hole": "not shown yet"}
    brief |= {"quiet": "no claim", "bare": "no claim, no test"}

    def tell(start: str) -> None:
        stack = [(start, 0)]
        while stack:
            name, depth = stack.pop()
            node = drawing.nodes[name]
            again = name in told and bool(after[name])
            state = node.place if node.group else brief[node.mark]
            rows.append((f"{'  ' * depth}{node.label}", "as above" if again else state))
            if name not in told:
                told.add(name)
                stack += [(other, depth + 1) for other in reversed(after[name])]

    for name in drawing.nodes:
        if not into[name]:
            tell(name)
    for name in drawing.nodes:  # what is only reached from a cycle
        if name not in told:
            tell(name)
    wide = max((len(name) for name, _ in rows[:most]), default=0)
    lines = [f"  {name:<{wide}}  {state}" for name, state in rows[:most]]
    if len(rows) > most:
        lines.append(f"  ... {len(rows) - most} more line(s)")
    return lines


def why_start(function: SurveyedFunction) -> str:
    """Why a claim about ``function`` is worth beginning with."""
    count = function.dependents
    rests = f"{_many(count, 'other rests', 'others rest')} on it, and " if count else ""
    return f"{rests}{'a test reaches it' if function.tested else 'no test reaches it'}"


def rows(graph: Graph) -> list[dict[str, Any]]:
    """The graph for a program: every function with its state and its direct calls."""
    used_by = graph.of.used_by()
    return [
        {
            "function": name,
            "path": f.path,
            "line": f.line,
            "state": graph.mark(name),
            "claims": [c.claim_id for c in graph.claims.get(name, ())],
            "rests_on": list(graph.of.rests_on[name]),
            "used_by": used_by[name],
            "reached_by_tests": f.tested,
            "computes": f.numeric,
        }
        for name, f in graph.of.functions.items()
    ]
