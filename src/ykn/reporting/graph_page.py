"""The graph of a project as a picture and as a page around it (ADR-0044).

:func:`graph_svg` is the picture alone, for a README or a paper; :func:`graph_page` has the same
picture, where to start, and every function with what is claimed about it. A state has an outline
of its own (:data:`ykn.reporting.page_style.MARKS`), so that no colour has to be told from
another. Pointing at a function brings out what it rests on and what rests on it. The page runs
no script and loads nothing, and all text of the project is escaped (threats T13, T17).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from ykn.reporting.graph import (
    MODULE_STATES,
    MOST_DRAWN,
    STATES,
    Drawing,
    Graph,
    Node,
    drawn,
    module_of_function,
    summary,
    why_start,
)
from ykn.reporting.layout import Layout, Line, layout
from ykn.reporting.markup import Html, code, join, page, tag
from ykn.reporting.page_style import BASE, MARKS
from ykn.reporting.wording import some, typeset

__all__ = ["MOST_LISTED", "graph_page", "graph_svg"]

#: Beyond this many functions the page lists only those that ask for something or are drawn.
MOST_LISTED: Final = 1000

#: The picture is drawn in pixels: the sizes of the letters, how wide they get, and the mark.
_NAME: Final = 14
_PLACE: Final = 12
_WIDE_NAME: Final = 0.605 * _NAME  # the letters of a fixed pitch face are all this wide
_WIDE_PLACE: Final = 0.56 * _PLACE
_MARK: Final = 17
_BESIDE: Final = _MARK + 7
#: The space between a line and the name that it leaves, and the mark that it leads to.
_AFTER: Final = 9.0
_BEFORE: Final = 7.0
_MARGIN: Final = 14.0
_LONGEST: Final = 44  # letters of a name that are drawn

_PICTURE: Final = """
.name { font: 14px var(--code); fill: var(--ink) }
.place { font: 12px var(--words); fill: var(--soft) }
.line { fill: none; stroke: var(--line); stroke-width: 1.5 }
.maybe { stroke-dasharray: .1 5; stroke-linecap: round; stroke-width: 2 }
.arrow { fill: var(--line) }
.mark { overflow: visible; fill: none; stroke: var(--paper); stroke-width: 2.2;
  stroke-linecap: round; stroke-linejoin: round }
.mark .body { stroke: none }
.shown .mark .body { fill: var(--shown) }
.fails .mark .body { fill: var(--fails) }
.asks .mark .body { fill: var(--hole) }
.quiet .mark .body { fill: var(--soft) }
.bare .mark circle { stroke: var(--soft); stroke-width: 1.8 }
.hole .mark circle { stroke: var(--hole); stroke-width: 2.2; stroke-dasharray: 3.3 2.95 }
.part .mark circle { stroke: var(--shown); stroke-width: 2 }
.part .mark .body { fill: var(--shown) }
"""
_PAGE: Final = """
main { max-width: none; display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 74rem) minmax(0, 1fr) }
main > * { grid-column: 2 }
h1 { font: 1.9rem/1.25 var(--claims); margin-bottom: .5rem }
h2 { font: 600 1.05rem/1.4 var(--words); margin: 2.6rem 0 .7rem }
h2.brief { font-weight: 400 } h2.brief + h2.brief { margin-top: -.4rem }
.lead { max-width: 46rem }
main > .map { grid-column: 2 / -1; overflow-x: auto; padding: 0 clamp(0rem, 4vw, 2rem) .6rem;
  margin: 1.8rem calc(-1 * clamp(1.4rem, 4vw, 3.4rem)) 0 calc(-1 * clamp(0rem, 4vw, 2rem)) }
.map svg { display: block }
.map a { cursor: pointer; text-decoration: none }
.map a:focus-visible { outline: 2px solid var(--given); outline-offset: 2px }
.node, .line { transition: opacity .12s }
.map:has(a:hover) :is(.node, .line), .map:has(a:focus-visible) :is(.node, .line) { opacity: .16 }
.key { display: flex; flex-wrap: wrap; gap: .35rem 1.6rem; margin-top: 1.1rem; font-size: .93rem;
  color: var(--soft) }
.key .mark, .function .mark { width: 1.06rem; height: 1.06rem }
.key .mark { vertical-align: -.16rem; margin-right: .4rem }
.note { font-size: .93rem; color: var(--soft); margin-top: .7rem; max-width: 46rem }
.start { list-style: decimal; padding-left: 1.4rem; margin: .5rem 0 .8rem }
.start li { margin-bottom: .3rem; padding-left: .3rem }
.do { white-space: nowrap }
.do code { user-select: all }
.function { position: relative; padding: .5rem .6rem .5rem 2rem; margin-left: -.4rem;
  border-radius: .4rem; max-width: 58rem }
.function:target { background: var(--wash) }
.function > .mark { position: absolute; left: .45rem; top: .72rem }
.function > .title code { font-size: 1rem }
.at, .links { font-size: .93rem; color: var(--soft) }
.at { margin-left: .4rem }
.claim { font: 1.08rem/1.4 var(--claims); margin-top: .1rem }
.state { font-weight: 600 }
.shown .state { color: var(--shown) } .fails .state { color: var(--fails) }
:is(.hole, .asks) .state { color: var(--hole) }
footer { margin-top: 3rem; font-size: .9rem; color: var(--soft); max-width: 46rem }
@media (prefers-reduced-motion: reduce) { .node, .line { transition: none } }
@media print { body { padding: 0 } main { display: block } main > .map { overflow: visible } }
"""


def _mark(state: str, **place: str) -> Html:
    frame = {"viewBox": "0 0 20 20", "aria-hidden": "true", **place}
    return tag("svg", Html(MARKS[state]), class_="mark", **frame)


def _short(name: str) -> str:
    return name if len(name) <= _LONGEST else f"{name[: _LONGEST - 1]}\N{HORIZONTAL ELLIPSIS}"


def _name_ends(node: Node) -> float:
    """How far to the right of its left edge the name of a node ends."""
    return _BESIDE + len(_short(node.label)) * _WIDE_NAME


def _size(node: Node) -> tuple[float, float]:
    """Room for a node with its name at the middle height, where the lines arrive."""
    below = _BESIDE + len(_short(node.place)) * _WIDE_PLACE
    return max(_name_ends(node), below), 44.0 if node.place else 26.0


def _said(number: float) -> str:
    return f"{number:.1f}".removesuffix(".0")


def _path(line: Line, begins: float) -> str:
    """The line as SVG writes it: level through a column, and a soft bend between two."""
    (_, y), (right, _), *rest = line.points
    path = f"M{_said(begins)} {_said(y)}"
    for index in range(0, len(rest), 2):
        left, down = rest[index]
        end = left - _BEFORE
        if down != y:
            start = right + _AFTER
            half = _said((start + end) / 2)
            path += f"H{_said(start)}C{half} {_said(y)} {half} {_said(down)} "
            path += f"{_said(end)} {_said(down)}"
        if index + 1 < len(rest):
            right, y = rest[index + 1]
        elif down == y:
            path += f"H{_said(end)}"
    return path


def _related(names: Sequence[str], edges: Sequence[tuple[str, str]]) -> dict[str, set[str]]:
    """For each node the ones that a path leads to."""
    after: dict[str, list[str]] = {name: [] for name in names}
    for a, b in edges:
        after[a].append(b)
    found = {}
    for name in names:
        seen, stack = {name}, [name]
        while stack:
            fresh = [other for other in after[stack.pop()] if other not in seen]
            seen.update(fresh)
            stack += fresh
        found[name] = seen
    return found


def _placed(drawing: Drawing) -> Layout:
    return layout({name: _size(node) for name, node in drawing.nodes.items()}, drawing.edges)


def _picture(drawing: Drawing, placed: Layout, anchors: Mapping[str, str] | None) -> Html:
    """The drawing as an SVG element; with ``anchors`` its nodes lead to places of a page."""
    number = {name: index for index, name in enumerate(drawing.nodes)}
    down = _related(list(number), drawing.edges)
    up = _related(list(number), [(b, a) for a, b in drawing.edges])

    def classes(kind: str, ends: Sequence[str]) -> str:
        """The nodes whose neighbourhood this belongs to: they bring it out when pointed at."""
        if anchors is None:
            return kind
        near = [n for n in number if any(all(e in side[n] for e in ends) for side in (down, up))]
        return " ".join([kind, *(f"r{number[n]}" for n in near)])

    parts = []
    for line in placed.lines:
        arrow = {"marker-start": "url(#back)"} if line.back else {}
        ends = (line.source, line.target)
        kind = "line maybe" if ends in drawing.by_name else "line"
        left = line.target if line.back else line.source
        path = _path(line, placed.boxes[left].x + _name_ends(drawing.nodes[left]) + _AFTER)
        parts.append(tag("path", class_=classes(kind, ends), d=path, **arrow))
    for name, node in drawing.nodes.items():
        box = placed.boxes[name]
        across = _said(box.x + _BESIDE)
        said = [
            tag("title", f"{name.removesuffix('.')}: {_state(node)}"),
            tag(
                "rect",
                x=_said(box.x - 3),
                y=_said(box.y - box.height / 2),
                width=_said(box.width + 6),
                height=_said(box.height),
                fill="transparent",
            ),
            _mark(
                node.mark,
                x=_said(box.x),
                y=_said(box.y - _MARK / 2),
                width=str(_MARK),
                height=str(_MARK),
            ),
            tag("text", _short(node.label), class_="name", x=across, y=_said(box.y + 4.7)),
        ]
        if node.place:
            below = _said(box.y + 19.5)
            said.append(tag("text", _short(node.place), class_="place", x=across, y=below))
        kind = classes(f"node {node.mark}", [name])
        if anchors is None:
            parts.append(tag("g", *said, class_=kind))
        else:
            to = {"href": f"#{anchors[name]}", "id": f"n{number[name]}"}
            parts.append(tag("a", *said, class_=kind, **to))
    head = Html(
        '<defs><marker id="back" viewBox="0 0 8 8" refX="1" refY="4" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path class="arrow" d="M0 0.6L7.4 4L0 7.4z"/>'
        "</marker></defs>"
    )
    wide, tall = placed.width + 2 * _MARGIN, placed.height + 2 * _MARGIN
    corner = _said(-_MARGIN)
    frame = {
        "xmlns": "http://www.w3.org/2000/svg",
        "viewBox": f"{corner} {corner} {_said(wide)} {_said(tall)}",
        "width": _said(wide),
        "height": _said(tall),
        "font-size": str(_NAME),
    }
    if anchors is None:
        style = "\n".join([BASE.partition("* {")[0], _PICTURE])
        back = tag("rect", x=corner, y=corner, width="100%", height="100%", fill="var(--paper)")
        parts = [Html(f"<style>{style}</style>"), back, head, *parts]
        frame["role"] = "img"
    else:
        parts = [head, *parts]
    return tag("svg", *parts, **frame)


def _state(node: Node) -> str:
    return f"{node.place}: {MODULE_STATES[node.mark]}" if node.group else STATES[node.mark]


def graph_svg(graph: Graph, focus: Sequence[str] = ()) -> str:
    """The picture as an SVG file; it follows the light or dark setting of who looks at it."""
    drawing = drawn(graph, focus)
    return f"{_picture(drawing, _placed(drawing), None)}\n"


# --- the page ----------------------------------------------------------------------------------


def _key(drawing: Drawing) -> Html:
    """What the marks of this picture mean."""
    used = {(node.group, node.mark) for node in drawing.nodes.values()}
    order = ("shown", "part", "hole", "fails", "asks", "quiet", "bare")
    said = [
        tag("span", _mark(mark), means[mark], class_=mark)
        for group, means in ((False, STATES), (True, MODULE_STATES))
        for mark in order
        if (group, mark) in used
    ]
    return tag("div", *said, class_="key")


def _function(graph: Graph, name: str, anchor: Mapping[str, str], above: Sequence[str]) -> Html:
    function = graph.of.functions[name]
    module = module_of_function(function)
    mark = graph.mark(name)

    def links(names: Sequence[str]) -> Html:
        said = {n: code(_brief(n, module)) for n in names}
        return join(
            [tag("a", s, href=f"#{anchor[n]}") if n in anchor else s for n, s in said.items()], ", "
        )

    rows = [
        tag(
            "p",
            code(name.removeprefix(f"{module}.")),
            " ",
            tag("span", f"{function.path}:{function.line}", class_="at"),
            class_="title",
        )
    ]
    for claimed in graph.claims.get(name, ()):
        rows.append(tag("p", typeset(claimed.says), class_="claim"))
        rows.append(tag("p", claimed.stands, class_="state"))
    pieces: list[str] = []
    if not graph.claims.get(name):
        pieces.append(f"{STATES[mark][:1].upper()}{STATES[mark][1:]}.")
    if below := graph.of.rests_on[name]:
        pieces.append(join(["Rests on ", links(below), "."]))
    if above:
        pieces.append(join(["Used by ", links(above), "."]))
    if cited := [r.removeprefix("key:") for r in function.references if ":" in r or "(" in r]:
        pieces.append(f"Its docstring cites {some(cited)}.")
    if pieces:
        rows.append(tag("p", join(pieces, " "), class_="links"))
    return tag("li", _mark(mark), *rows, class_=f"function {mark}", id=anchor[name])


def _brief(name: str, module: str) -> str:
    """A name as code of ``module`` would write it, or in full."""
    return name.removeprefix(f"{module}.")


def graph_page(graph: Graph, focus: Sequence[str] = ()) -> str:
    """The picture with what a reader needs around it, as one HTML file."""
    drawing = drawn(graph, focus)
    modules: dict[str, list[str]] = {}
    for name, function in graph.of.functions.items():
        modules.setdefault(module_of_function(function), []).append(name)
    whole = len(graph.of.functions) <= MOST_LISTED
    asking = {n for n in graph.of.functions if graph.mark(n) in ("fails", "asks", "hole")}
    asking.update(graph.starts)
    listed = [n for n in graph.of.functions if whole or n in asking or n in drawing.nodes]
    anchor = {name: f"f{index}" for index, name in enumerate(listed)}
    place = {module: f"m{index}" for index, module in enumerate(modules)}

    def leads(node: Node) -> str:
        if not node.group:
            return anchor[node.name]
        inside = node.name.removesuffix(".")
        return next(place[m] for m in modules if m == inside or m.startswith(f"{inside}."))

    title = f"What rests on what in {graph.title}"
    body = [tag("h1", title), tag("p", summary(graph), class_="lead")]
    if drawing.nodes:
        near = " ".join(
            f".map:has(#n{i}:is(:hover, :focus-visible)) .r{i} {{ opacity: 1 }}"
            for i in range(len(drawing.nodes))
        )
        placed = _placed(drawing)
        to = {name: leads(node) for name, node in drawing.nodes.items()}
        body += [
            tag("div", Html(f"<style>{near}</style>"), _picture(drawing, placed, to), class_="map"),
            _key(drawing),
            _reading(drawing, any(line.back for line in placed.lines)),
        ]
    if graph.starts:
        said = [
            tag(
                "li",
                tag("a", code(name), href=f"#{anchor[name]}"),
                f": {why_start(graph.of.functions[name])}.",
            )
            for name in graph.starts
        ]
        command = tag("span", code(f"ykn start {graph.starts[0]}"), class_="do")
        lead = "Nothing is claimed about these yet, and the first has the most resting on it."
        body += [
            tag("h2", "Where to start"),
            tag("p", lead),
            tag("ol", *said, class_="start"),
            tag("p", "This writes a claim about the first one, and its test: ", command),
        ]
    used_by = graph.of.used_by()
    if not whole:
        others = " or are in the picture" if len(asking) < len(listed) else ""
        only = f"Only the functions that ask for something{others} are listed here."
        body.append(tag("p", only, class_="note"))
    for module, names in modules.items():
        many = f"{len(names)} function{'s' if len(names) > 1 else ''}"
        shown = sum(graph.mark(name) == "shown" for name in names)
        count = tag("span", f"{many}, {shown} shown" if shown else many, class_="at")
        counted = None if whole else join([" ", count])
        items = [_function(graph, n, anchor, used_by[n]) for n in names if n in anchor]
        kind = None if items else "brief"
        body.append(tag("h2", code(module), counted, id=place[module], class_=kind))
        if items:
            body.append(tag("ul", *items))
    return page(title, BASE + _PICTURE + _PAGE, tag("main", *body, _footer(graph)))


def _reading(drawing: Drawing, back: bool) -> Html:
    """How to read the picture."""
    said: list[str] = [
        "A line leads from a result, on the left, to what it rests on, on the right.",
        "A line that follows from others is left out.",
    ]
    if drawing.by_name:
        said.append(
            "A dotted line goes by the name of a method alone: the source does not say whose it is."
        )
    if back:
        said.append("An arrow leads back: these call each other.")
    if drawing.against:
        many = "One line" if drawing.against == 1 else f"{drawing.against} lines"
        said.append(f"{many} between modules that rest on each other, with fewer calls, not drawn.")
    if alone := len(drawing.alone):
        many = "One function" if alone == 1 else f"{alone} functions"
        said.append(f"{many} without a line {'is' if alone == 1 else 'are'} not drawn.")
    if drawing.grouped:
        holds = (
            f"A picture holds {MOST_DRAWN} functions, so here a module stands for all of its own."
        )
        command = tag("span", code("ykn graph --about MODULE --output FILE.html"), class_="do")
        said += [holds, join(["To see into one: ", command])]
    return tag("p", join(said, " "), class_="note")


def _footer(graph: Graph) -> Html:
    left = graph.of.left_out
    said = [
        "Made by ykn graph from the source; nothing was run.",
        "That a test reaches a function means a path of calls, not that the test checks it.",
        "Calls through parameters and callbacks are not followed.",
    ]
    if left:
        many = "1 public function" if left == 1 else f"{left} public functions"
        said.append(f"Not here: {many} without arithmetic, resting on nothing that has any.")
    return tag("footer", " ".join(said))
