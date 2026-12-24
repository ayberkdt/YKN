"""What a graph says and what is drawn of it (ADR-0044): written out by hand, and random."""

from __future__ import annotations

import itertools
import random
import re
import xml.etree.ElementTree as ET
from collections.abc import Collection, Iterable, Mapping, Sequence

import pytest

from ykn.catalog.dependence import Dependence
from ykn.catalog.survey import SurveyedFunction
from ykn.reporting.graph import (
    MOST_DRAWN,
    Claimed,
    Drawing,
    Graph,
    drawn,
    module_of_function,
    outline,
    summary,
    why_start,
)
from ykn.reporting.graph_page import graph_page, graph_svg

Pairs = Collection[tuple[str, str]]


def _graph(
    names: Iterable[str],
    calls: Pairs = (),
    by_name: Pairs = (),
    claims: Mapping[str, Sequence[str]] | None = None,
    tested: Collection[str] = (),
    methods: Collection[str] = (),
) -> Graph:
    """Functions by import name, who calls whom, and the marks of the claims about each."""
    functions = {
        name: SurveyedFunction(
            name,
            "src/x.py",
            1,
            "method" if name in methods else "function",
            True,
            tested=name in tested,
        )
        for name in names
    }
    rests_on = {n: tuple(sorted(b for a, b in {*calls, *by_name} if a == n)) for n in functions}
    said = {
        name: [Claimed(f"{name}#c{i}", "it holds", mark, mark) for i, mark in enumerate(marks)]
        for name, marks in (claims or {}).items()
    }
    return Graph("x", Dependence(functions, rests_on, frozenset(by_name)), said)


def _reach(names: Iterable[str], edges: Pairs) -> set[tuple[str, str]]:
    """Every pair with a way from the first to the second, found by joining steps."""
    ways = set(edges)
    while True:
        more = {(a, d) for a, b in ways for c, d in edges if b == c} - ways
        if not more:
            return ways
        ways |= more


def _random(seed: int, circular: bool) -> tuple[list[str], set[tuple[str, str]], random.Random]:
    rng = random.Random(seed)
    names = [f"m.f{i}" for i in range(rng.randint(2, 14))]
    pairs = [(a, b) for a, b in itertools.permutations(names, 2) if circular or a < b]
    return names, set(rng.sample(pairs, min(len(pairs), rng.randint(0, 3 * len(names))))), rng


# --- which lines are drawn ---------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(150))
def test_a_line_is_left_out_when_others_lead_the_same_way(seed: int) -> None:
    names, edges, _ = _random(seed, circular=False)
    # without a cycle there is one smallest set of lines with the same ways
    needed = {edge for edge in edges if edge not in _reach(names, edges - {edge})}
    found = drawn(_graph(names, edges))
    assert set(found.edges) == needed
    assert len(found.edges) == len(needed)
    assert (found.by_name, found.against, found.alone) == (frozenset(), 0, ())


@pytest.mark.parametrize("seed", range(150))
def test_the_lines_of_a_cycle_all_stay(seed: int) -> None:
    names, edges, _ = _random(seed, circular=True)
    ways = _reach(names, edges)
    found = set(drawn(_graph(names, edges)).edges)
    assert _reach(names, found) == ways
    assert {(a, b) for a, b in edges if (b, a) in ways} <= found


@pytest.mark.parametrize("seed", range(150))
def test_what_is_certain_is_not_left_out_for_a_guess(seed: int) -> None:
    names, edges, rng = _random(seed, circular=seed % 2 == 0)
    guessed = {edge for edge in edges if rng.random() < 0.4}
    found = drawn(_graph(names, edges - guessed, guessed))
    # who follows the full lines alone gets as far as the certain calls lead, and no further
    assert _reach(names, set(found.edges) - found.by_name) == _reach(names, edges - guessed)
    assert _reach(names, set(found.edges)) == _reach(names, edges)
    assert found.by_name <= guessed
    assert found.by_name <= set(found.edges)
    if seed % 2:  # and no line is there without need
        firm = edges - guessed
        for edge in set(found.edges) - found.by_name:
            assert edge not in _reach(names, firm - {edge})
        for edge in found.by_name:
            assert edge not in _reach(names, edges - {edge})


# --- what one node stands for ------------------------------------------------------------------


def _chain(names: Sequence[str]) -> list[tuple[str, str]]:
    return list(itertools.pairwise(names))


def test_a_picture_holds_so_many_functions() -> None:
    names = [f"m.sub{i % 3}.f{i:03}" for i in range(MOST_DRAWN + 1)]
    whole = drawn(_graph(names[:-1], _chain(names[:-1])))
    assert len(whole.nodes) == MOST_DRAWN
    assert not whole.grouped
    modules = drawn(_graph(names, _chain(names)))
    assert modules.grouped
    assert [node.label for node in modules.nodes.values()] == ["sub0", "sub1", "sub2"]
    assert sorted(f for node in modules.nodes.values() for f in node.functions) == sorted(names)


def test_functions_without_a_line_make_room_for_the_others() -> None:
    names = [f"m.f{i:03}" for i in range(MOST_DRAWN + 5)]
    linked = names[:20]
    found = drawn(_graph(names, _chain(linked)))
    assert (list(found.nodes), list(found.alone)) == (linked, names[20:])
    # where all have room they are all drawn
    assert drawn(_graph(names[:MOST_DRAWN], _chain(linked))).alone == ()


def test_packages_stand_for_too_many_modules() -> None:
    names = [f"lib.p{i % 4}.m{i}.f" for i in range(MOST_DRAWN + 10)]
    found = drawn(_graph(names, _chain(names)))
    assert [node.label for node in found.nodes.values()] == ["p0", "p1", "p2", "p3"]
    assert found.nodes["lib.p0."].place == "20 functions"
    assert found.nodes["lib.p0."].group


@pytest.mark.parametrize(
    ("modules", "places"),
    [
        (("lib.a", "lib.b"), ("a", "b")),
        (("lib.a.x", "lib.a.y"), ("x", "y")),
        (("lib.a.x", "lib.b.x"), ("a.x", "b.x")),
        (("lib", "lib.a"), ("lib", "lib.a")),
        (("a", "b"), ("a", "b")),
        (("lib.a", "lib.a"), ("", "")),  # one module: its name would say nothing
    ],
)
def test_a_module_is_named_without_what_all_of_them_share(
    modules: tuple[str, str], places: tuple[str, str]
) -> None:
    names = [f"{module}.f{i}" for i, module in enumerate(modules)]
    found = drawn(_graph(names))
    assert tuple(node.place for node in found.nodes.values()) == places
    assert [node.label for node in found.nodes.values()] == ["f0", "f1"]


def test_a_method_belongs_to_the_module_of_its_class() -> None:
    graph = _graph(["lib.a.Orbit.speed", "lib.b.f"], methods=["lib.a.Orbit.speed"])
    assert module_of_function(graph.of.functions["lib.a.Orbit.speed"]) == "lib.a"
    node = drawn(graph).nodes["lib.a.Orbit.speed"]
    assert (node.label, node.place) == ("Orbit.speed", "a")


@pytest.mark.parametrize(
    ("claims", "mark", "place"),
    [
        ({}, "quiet", "3 functions"),
        ({0: ["shown"]}, "part", "3 functions, 1 shown"),
        ({0: ["hole"]}, "part", "3 functions, 1 not yet"),
        ({0: ["shown", "hole"], 1: ["shown"]}, "part", "3 functions, 1 shown, 1 not yet"),
        ({0: ["shown"], 1: ["shown"], 2: ["shown"]}, "shown", "3 functions, 3 shown"),
        ({0: ["shown"], 1: ["asks"], 2: ["shown"]}, "asks", "3 functions, 2 shown"),
        ({0: ["asks"], 1: ["fails", "shown"]}, "fails", "3 functions"),
    ],
)
def test_a_module_has_the_state_of_its_functions(
    claims: dict[int, list[str]], mark: str, place: str
) -> None:
    names = [f"lib.a.f{i}" for i in range(3)] + [f"lib.b.g{i:03}" for i in range(MOST_DRAWN)]
    calls = [("lib.a.f0", "lib.b.g000"), *_chain(names[3:])]
    said = {names[i]: marks for i, marks in claims.items()}
    node = drawn(_graph(names, calls, claims=said)).nodes["lib.a."]
    assert (node.mark, node.place) == (mark, place)


def test_a_module_of_one_function_is_counted_as_one() -> None:
    names = ["lib.a.f", *(f"lib.b.g{i:03}" for i in range(MOST_DRAWN))]
    found = drawn(_graph(names, [("lib.a.f", names[1]), *_chain(names[1:])]))
    assert found.nodes["lib.a."].place == "1 function"


@pytest.mark.parametrize("seed", range(40))
def test_between_modules_the_lines_go_one_way(seed: int) -> None:
    rng = random.Random(seed)
    names = [f"lib.m{i % 6}.f{i:03}" for i in range(MOST_DRAWN + 20)]
    calls = {(rng.choice(names), rng.choice(names)) for _ in range(150)}
    found = drawn(_graph(names, calls))
    groups = [f"{name.rpartition('.')[0]}." for name in names]
    where = dict(zip(names, groups, strict=True))
    counted = [(where[a], where[b]) for a, b in calls if where[a] != where[b]]
    ways = _reach(list(found.nodes), set(found.edges))
    assert not any(a == b for a, b in ways)  # nothing leads back to where it began
    assert set(found.edges) <= set(counted)
    # every line that is not drawn follows from others or runs against them, and those are counted
    against = {edge for edge in set(counted) if edge not in ways}
    assert found.against == len(against)
    assert all((b, a) in ways for a, b in against)
    assert sum(counted.count(e) for e in against) <= sum(
        counted.count(e) for e in set(counted) - against
    )


def test_what_a_person_asks_about_is_drawn_as_it_is() -> None:
    near = [f"lib.near.f{i:02}" for i in range(10)]
    far = [f"lib.far{i % 5}.g{i:03}" for i in range(MOST_DRAWN)]
    graph = _graph([*near, *far], [*_chain(near), (near[-1], far[0]), *_chain(far)])
    found = drawn(graph, near)
    # the functions, those next to them and the modules of the rest
    assert {*near, far[0]} <= found.nodes.keys()
    assert {node.name for node in found.nodes.values() if node.group} == {
        f"lib.far{i}." for i in range(5)
    }
    # too many neighbours are drawn by their modules as well
    wide = _graph([*near, *far], [*_chain(near), *((near[0], name) for name in far)])
    found = drawn(wide, near)
    assert [node.name for node in found.nodes.values() if not node.group] == near
    # and what does not fit even so is drawn like a whole project
    assert drawn(graph, far).nodes.keys() == {"lib.near.", *(f"lib.far{i}." for i in range(5))}


# --- the words ---------------------------------------------------------------------------------


def test_the_state_of_a_function_is_the_worst_of_its_claims() -> None:
    marks = ["fails", "asks", "hole", "shown"]
    for index, worst in enumerate(marks):
        graph = _graph(["m.f"], claims={"m.f": marks[index:][::-1]})
        assert graph.mark("m.f") == worst
    assert _graph(["m.f"], tested=["m.f"]).mark("m.f") == "quiet"
    assert _graph(["m.f"]).mark("m.f") == "bare"


def test_a_part_of_a_graph_has_its_own_claims_and_starts() -> None:
    names = ["m.a", "m.b", "m.c", "m.d"]
    claims = {"m.a": ["shown"], "m.d": ["hole"], "": ["shown", "shown"]}
    graph = _graph(names, [("m.a", "m.b"), ("m.c", "m.d")], claims=claims)
    graph = Graph(graph.title, graph.of, graph.claims, ["m.c", "m.b"])
    assert graph.elsewhere == 2
    part = graph.around(["m.b"])
    assert list(part.of.functions) == ["m.a", "m.b"]
    assert (list(part.claims), part.starts, part.elsewhere) == (["m.a"], ["m.b"], 0)
    assert (part.title, part.counts()) == ("x", {"shown": 1, "bare": 1})


@pytest.mark.parametrize(
    ("claims", "names", "says"),
    [
        ({}, 0, "no function was seen to compute something."),
        ({}, 1, "1 function computes something, or rests on one that does: none has a claim yet."),
        (
            {0: ["shown"], 1: ["hole"], 2: ["fails"], 3: ["asks"]},
            6,
            "6 functions compute something, or rest on one that does: 1 shown, 1 not shown yet, "
            "1 with a test against it, 1 waiting for a decision, 2 without a claim.",
        ),
        (
            {0: ["shown"], 1: ["shown"]},
            2,
            "2 functions compute something, or rest on one that does: 2 shown.",
        ),
        (
            {0: ["shown"], None: ["shown"]},
            1,
            "1 function computes something, or rests on one that does: 1 shown. "
            "1 claim is about something else.",
        ),
        (
            {None: ["shown", "hole"]},
            1,
            "1 function computes something, or rests on one that does: none has a claim yet. "
            "2 claims are about something else.",
        ),
    ],
)
def test_the_functions_are_summed_up(
    claims: dict[int | None, list[str]], names: int, says: str
) -> None:
    listed = {"" if at is None else f"m.f{at}": marks for at, marks in claims.items()}
    assert summary(_graph([f"m.f{i}" for i in range(names)], claims=listed)) == says


def test_why_a_function_is_a_good_start() -> None:
    def function(dependents: int, tested: bool) -> SurveyedFunction:
        return SurveyedFunction(
            "m.f", "m.py", 1, "function", True, tested=tested, dependents=dependents
        )

    assert why_start(function(0, False)) == "no test reaches it"
    assert why_start(function(1, False)) == "1 other rests on it, and no test reaches it"
    assert why_start(function(2, True)) == "2 others rest on it, and a test reaches it"


def _lines(names: Sequence[str], calls: Pairs, most: int = 60) -> list[str]:
    return [line.rstrip() for line in outline(drawn(_graph(names, calls)), most)]


def test_the_picture_as_a_list() -> None:
    assert _lines(["m.a", "m.b", "m.c"], [("m.a", "m.b"), ("m.a", "m.c"), ("m.b", "m.c")]) == [
        "  a      no claim, no test",
        "    b    no claim, no test",
        "      c  no claim, no test",
    ]
    # what was told is not told again, unless there is nothing below it
    both = [("m.a", "m.c"), ("m.b", "m.c"), ("m.c", "m.d")]
    assert _lines(["m.a", "m.b", "m.c", "m.d"], both) == [
        "  a      no claim, no test",
        "    c    no claim, no test",
        "      d  no claim, no test",
        "  b      no claim, no test",
        "    c    as above",
    ]
    assert _lines(["m.a", "m.b", "m.c"], [("m.a", "m.c"), ("m.b", "m.c")])[-1].endswith("no test")
    # functions that call each other are in it as well
    assert _lines(["m.a", "m.b"], [("m.a", "m.b"), ("m.b", "m.a")]) == [
        "  a      no claim, no test",
        "    b    no claim, no test",
        "      a  as above",
    ]


def test_a_long_list_is_cut_and_says_so() -> None:
    names = [f"m.f{i}" for i in range(9)]
    assert len(_lines(names, (), 9)) == 9
    cut = _lines(names, (), 7)
    assert (len(cut), cut[-1]) == (8, "  ... 2 more line(s)")
    assert _lines([f"m.f{i:02}" for i in range(61)], ())[-1] == "  ... 1 more line(s)"


def test_a_picture_of_nothing() -> None:
    assert drawn(_graph([])) == Drawing({}, (), frozenset(), ())
    assert outline(drawn(_graph([]))) == []


# --- the picture and the page ------------------------------------------------------------------

SVG = "{http://www.w3.org/2000/svg}"


def _page(graph: Graph, focus: Sequence[str] = ()) -> ET.Element:
    return ET.fromstring(graph_page(graph, focus).partition("\n")[2])


def _said(element: ET.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def _ends(path: str) -> tuple[tuple[float, float], tuple[float, float], bool]:
    """Where a path of M, H and C begins and ends, and whether it only leads to the right."""
    x = y = 0.0
    start, right = None, True
    for letter, said in re.findall(r"([MHC])([^MHC]*)", path):
        at = [float(number) for number in said.split()]
        ahead = {"M": at[:1], "H": at, "C": at[::2]}[letter]
        assert not at[6:]
        if start is not None:
            right = right and [x, *ahead] == sorted([x, *ahead])
        x, y = ahead[-1], (y if letter == "H" else at[-1])
        start = start or (x, y)
    assert start is not None
    return start, (x, y), right


def _in_modules(seed: int, circular: bool) -> Graph:
    """A random graph of functions whose names and modules are of any length."""
    names, edges, rng = _random(seed, circular)
    modules = [f"m.{'x' * rng.randint(1, 30)}{i}" for i in range(rng.randint(1, 3))]
    new = {name: f"{rng.choice(modules)}.{'f' * rng.randint(1, 30)}{name[3:]}" for name in names}
    return _graph(new.values(), [(new[a], new[b]) for a, b in edges])


@pytest.mark.parametrize("seed", range(40))
def test_each_line_leads_from_a_name_to_the_mark_of_another(seed: int) -> None:
    graph = _in_modules(seed, circular=seed % 2 == 0)
    drawing = drawn(graph)
    picture = ET.fromstring(graph_svg(graph))
    marks, texts = {}, {}
    for name, group in zip(drawing.nodes, picture.findall(f"{SVG}g"), strict=True):
        mark, text = group.find(f"{SVG}svg"), group.find(f"{SVG}text")
        assert mark is not None
        assert text is not None
        assert text.text == name.rpartition(".")[2]
        size = float(mark.get("height", 0))
        marks[name] = (float(mark.get("x", 0)), float(mark.get("y", 0)) + size / 2)
        texts[name] = float(text.get("x", 0)) + 8.4 * len(text.text or "")
        assert marks[name][0] + size < float(text.get("x", 0))
    lines = picture.findall(f"{SVG}path")
    for (a, b), line in zip(drawing.edges, lines, strict=True):
        start, end, right = _ends(line.get("d", ""))
        back = line.get("marker-start") is not None
        left, last = (b, a) if back else (a, b)
        assert right
        assert 0 < start[0] - texts[left] < 20
        assert 0 < marks[last][0] - end[0] < 15
        assert abs(start[1] - marks[left][1]) < 0.11
        assert abs(end[1] - marks[last][1]) < 0.11
    # all of it is inside the picture
    corner, _, wide, tall = map(float, picture.get("viewBox", "").split())
    for name, (x, y) in marks.items():
        assert corner < x < texts[name] < corner + wide
        assert corner < y < corner + tall
    assert (picture.get("width"), picture.get("height")) == (f"{wide:g}", f"{tall:g}")


@pytest.mark.parametrize("seed", range(20))
def test_pointing_at_a_name_keeps_the_ways_through_it(seed: int) -> None:
    names, edges, _ = _random(seed, circular=seed % 2 == 0)
    graph = _graph(names, edges)
    drawing = drawn(graph)
    ways = {*_reach(names, edges), *((n, n) for n in names)}
    picture = _page(graph).find(f".//{SVG}svg")
    assert picture is not None

    def near(element: ET.Element) -> set[str]:
        words = (element.get("class") or "").split()
        return {names[int(word[1:])] for word in words if re.fullmatch(r"r\d+", word)}

    for name, node in zip(names, picture.findall(f"{SVG}a"), strict=True):
        assert node.get("id") == f"n{names.index(name)}"
        assert near(node) == {n for n in names if (n, name) in ways or (name, n) in ways}
    for (a, b), line in zip(drawing.edges, picture.findall(f"{SVG}path"), strict=True):
        assert near(line) == {
            n for n in names if {(n, a), (n, b)} <= ways or {(a, n), (b, n)} <= ways
        }


def test_a_long_name_is_cut_and_told_in_full() -> None:
    names = [f"m.{'a' * 44}", f"m.{'b' * 45}"]
    picture = ET.fromstring(graph_svg(_graph(names)))
    texts = [text.text for text in picture.iter(f"{SVG}text")]
    assert texts == ["a" * 44, f"{'b' * 43}\N{HORIZONTAL ELLIPSIS}"]
    titles = [title.text for title in picture.iter(f"{SVG}title")]
    assert titles == [f"{name}: no claim, and no test reaches it" for name in names]


@pytest.mark.parametrize("seed", range(20))
def test_a_name_and_its_module_have_room_beside_the_others(seed: int) -> None:
    graph = _in_modules(seed, circular=False)
    modules = {module_of_function(function) for function in graph.of.functions.values()}
    picture = ET.fromstring(graph_svg(graph))
    corner, _, wide, tall = map(float, picture.get("viewBox", "").split())
    boxes = []
    for group in picture.findall(f"{SVG}g"):
        rect = group.find(f"{SVG}rect")
        assert rect is not None
        x, y, width, height = (float(rect.get(k, "nan")) for k in ("x", "y", "width", "height"))
        assert corner < x < x + width < corner + wide
        assert corner < y < y + height < corner + tall
        boxes.append((x, y, x + width, y + height))
        texts = group.findall(f"{SVG}text")
        assert [t.get("class") for t in texts] == ["name", "place"][: len(modules)]
        lowest = y
        for text, letter, size in zip(texts, (8.4, 6.6), (10.0, 9.0), strict=False):
            left, base = float(text.get("x", "nan")), float(text.get("y", "nan"))
            assert x < left
            assert left + letter * len(text.text or "") < x + width
            assert lowest < base - size < base < y + height
            lowest = base
    for one, two in itertools.combinations(boxes, 2):
        assert one[2] < two[0] or two[2] < one[0] or one[3] < two[1] or two[3] < one[1]


def test_the_picture_alone_brings_its_colours_along() -> None:
    graph = _graph(["m.a", "m.b", "m.c"], [("m.a", "m.b")], claims={"m.a": ["shown"]})
    alone = graph_svg(graph)
    style = ET.fromstring(alone).find(f"{SVG}style")
    assert style is not None
    used = set(re.findall(r"var\((--[a-z]+)\)", alone))
    assert used
    light, dark = (style.text or "").split("prefers-color-scheme: dark")
    assert {name for name in used if f"{name}:" not in light} == set()
    colours = set(re.findall(r"(--[a-z]+): *#", light))
    assert {name for name in colours if f"{name}:" not in dark} == set()
    assert ET.fromstring(alone).get("role") == "img"
    # on the page they come from its own style, and what is in the picture can be reached
    inside = _page(graph).find(f".//{SVG}svg")
    assert inside is not None
    assert inside.find(f"{SVG}style") is None
    assert inside.get("role") is None


def test_a_line_that_only_a_name_suggests_is_dotted() -> None:
    graph = _graph(["m.a", "m.b", "m.c"], [("m.a", "m.b")], [("m.b", "m.c")])
    picture = ET.fromstring(graph_svg(graph))
    lines = [line.get("class") for line in picture.findall(f"{SVG}path")]
    assert lines == ["line", "line maybe"]


def test_a_module_in_the_picture_leads_to_its_functions() -> None:
    names = [f"m.p{10 - i % 10}.f{i:03}" for i in range(MOST_DRAWN + 2)]
    names += [f"m.q.r{i}.f" for i in range(MOST_DRAWN)]  # too many modules: packages are drawn
    page = _page(_graph(names, _chain(names)))
    heads = {head.get("id"): _said(head) for head in page.iter("h2")}
    leads = {
        _said(next(node.iter(f"{SVG}title"))).partition(":")[0]: heads[(node.get("href") or "")[1:]]
        for node in page.findall(f".//{SVG}svg/{SVG}a")
    }
    # a package leads to the first of its modules, and m.p1 not to m.p10
    assert leads == {**{f"m.p{i}": f"m.p{i}" for i in range(1, 11)}, "m.q": "m.q.r0"}


def _notes(graph: Graph, focus: Sequence[str] = ()) -> str:
    return next(_said(p) for p in _page(graph, focus).iter("p") if p.get("class") == "note")


def test_the_page_says_how_to_read_its_own_picture() -> None:
    plain = (
        "A line leads from a result, on the left, to what it rests on, on the right. "
        "A line that follows from others is left out."
    )
    names = ["m.a", "m.b", "m.c"]
    assert _notes(_graph(names, [("m.a", "m.b")])) == plain
    guess = "A dotted line goes by the name of a method alone: the source does not say whose it is."
    assert _notes(_graph(names, [("m.a", "m.b")], [("m.b", "m.c")])) == f"{plain} {guess}"
    back = "An arrow leads back: these call each other."
    assert _notes(_graph(names, [("m.a", "m.b"), ("m.b", "m.a")])) == f"{plain} {back}"
    many = [f"m.f{i:03}" for i in range(MOST_DRAWN + 2)]
    alone = f"{MOST_DRAWN} functions without a line are not drawn."
    assert _notes(_graph(many, [(many[0], many[1])])) == f"{plain} {alone}"
    one = "One function without a line is not drawn."
    assert _notes(_graph(many[1:], _chain(many[2:]))) == f"{plain} {one}"
    parts = [f"m.p{i % 2}.f{i:03}" for i in range(MOST_DRAWN + 2)]
    said = _notes(_graph(parts, _chain(parts)))
    assert "One line between modules that rest on each other, with fewer calls, not drawn." in said
    assert said.endswith("To see into one: ykn graph --about MODULE --output FILE.html")
    # two pairs of modules, each with its two directions
    pairs = [f"m.p{i % 4}.f{i:03}" for i in range(MOST_DRAWN + 6)]
    beside = [(a, b) for a, b in _chain(pairs) if a[2:4] in ("p0", "p2")]
    calls = [*beside, *((b, a) for a, b in beside)]
    assert "2 lines between modules" in _notes(_graph(pairs, calls))


def test_the_key_has_the_marks_that_are_drawn() -> None:
    def key(graph: Graph) -> list[tuple[str | None, str]]:
        box = next(e for e in _page(graph).iter("div") if e.get("class") == "key")
        return [(span.get("class"), _said(span)) for span in box]

    names = [f"m.p{i % 3}.f{i:03}" for i in range(MOST_DRAWN + 2)]
    claims = {names[0]: ["shown"], names[1]: ["fails"]}
    assert key(_graph(names[:3], claims=claims)) == [
        ("shown", "what is claimed about it is shown"),
        ("fails", "a test speaks against a claim about it"),
        ("bare", "no claim, and no test reaches it"),
    ]
    assert key(_graph(names, _chain(names), claims=claims)) == [
        ("part", "a module with claims, not all of it shown"),
        ("fails", "a test speaks against a claim in this module"),
        ("quiet", "a module without a claim"),
    ]


def test_what_the_list_says_of_a_function() -> None:
    graph = _graph(["m.a", "n.b", "n.c"], [("m.a", "n.b"), ("n.b", "n.c")], tested=["n.c"])
    graph.of.functions["n.c"].references.extend(["key:Curtis2014", "doi:10.1/x", "see text"])
    claims = {"m.a": [Claimed("m.a#main", "a <b> 3", "Not shown yet.", "hole")]}
    items = list(_page(Graph("x", graph.of, claims)).iter("li"))
    assert [[_said(p) for p in item.iter("p")] for item in items] == [
        ["a src/x.py:1", "a <b> 3", "Not shown yet.", "Rests on n.b."],
        ["b src/x.py:1", "No claim, and no test reaches it. Rests on c. Used by m.a."],
        [
            "c src/x.py:1",
            "No claim; a test reaches it. Used by b. Its docstring cites Curtis2014; doi:10.1/x.",
        ],
    ]
    assert [item.get("class") for item in items] == [
        "function hole",
        "function bare",
        "function quiet",
    ]


def test_a_large_project_lists_what_asks_for_something(monkeypatch: pytest.MonkeyPatch) -> None:
    names = [*(f"m.f{i:03}" for i in range(MOST_DRAWN)), "n.a", "n.b", "o.c"]
    marks = {"m.f000": ["shown"], "m.f001": ["hole"], "n.a": ["asks"]}
    graph = _graph(names, _chain(names), claims=marks)
    graph = Graph("x", graph.of, graph.claims, ["n.b"])

    def listed(most: int, focus: Sequence[str] = ()) -> tuple[list[str], list[str], list[str]]:
        monkeypatch.setattr("ykn.reporting.graph_page.MOST_LISTED", most)
        page = _page(graph, focus)
        ids = {e.get("id") for e in page.iter()}
        assert all((e.get("href") or "#")[1:] in ids for e in page.iter() if e.get("href"))
        items = [_said(p).split()[0] for p in page.iter("p") if p.get("class") == "title"]
        only = [_said(p) for p in page.iter("p") if _said(p).startswith("Only")]
        assert all(len(ul) for ul in page.iter("ul"))
        # the modules without a function in the list stand close together
        brief = {_said(head)[0] for head in page.iter("h2") if head.get("class") == "brief"}
        assert brief == ({"o"} if only else set())
        return items, [_said(head) for head in page.iter("h2")], only

    everything = [name.rpartition(".")[2] for name in names]
    assert listed(len(names)) == (everything, ["Where to start", "m", "n", "o"], [])
    heads = [f"m {MOST_DRAWN} functions, 1 shown", "n 2 functions", "o 1 function"]
    heads = ["Where to start", *heads]
    only = "Only the functions that ask for something are listed here."
    assert listed(len(names) - 1) == (["f001", "a", "b"], heads, [only])
    # what a person asks about is drawn as it is, with its neighbours, and so listed
    only = only.replace("something", "something or are in the picture")
    near = ["f001", "f008", "f009", "f010", "a", "b"]
    assert listed(len(names) - 1, ["m.f009"]) == (near, heads, [only])


def test_where_to_start() -> None:
    graph = _graph(["m.a", "m.b", "m.c"], [("m.a", "m.b")], tested=["m.c"])
    page = _page(Graph("x", graph.of, {}, ["m.b", "m.c"]))
    assert [_said(item) for item in next(page.iter("ol"))] == [
        "m.b: no test reaches it.",
        "m.c: a test reaches it.",
    ]
    said = [_said(p) for p in page.iter("p")]
    assert "This writes a claim about the first one, and its test: ykn start m.b" in said
    assert "Where to start" not in map(_said, _page(graph).iter("h2"))


@pytest.mark.parametrize(
    ("count", "said"),
    [
        (0, None),
        (1, "Not here: 1 public function without arithmetic, resting on nothing that has any."),
        (2, "Not here: 2 public functions without arithmetic, resting on nothing that has any."),
    ],
)
def test_the_page_says_what_is_not_on_it(count: int, said: str | None) -> None:
    graph = _graph(["m.a"])
    graph = Graph("x", Dependence(graph.of.functions, graph.of.rests_on, left_out=count))
    footer = _said(next(_page(graph).iter("footer")))
    assert footer.startswith("Made by ykn graph from the source; nothing was run.")
    assert ("Not here" in footer) == (said is not None)
    assert footer.endswith(said or "Calls through parameters and callbacks are not followed.")


def test_a_part_of_a_project_leads_nowhere_outside() -> None:
    names = ["m.a", "m.b", "m.c"]
    graph = _graph(names, [("m.a", "m.b")])
    graph = Graph("x", graph.of, {}, names)
    page = _page(graph.around(["m.a"]), ["m.a"])
    ids = {e.get("id") for e in page.iter()}
    assert all((e.get("href") or "#")[1:] in ids for e in page.iter() if e.get("href"))
    offered = [_said(item) for item in next(page.iter("ol"))]
    assert offered == ["m.a: no test reaches it.", "m.b: no test reaches it."]
