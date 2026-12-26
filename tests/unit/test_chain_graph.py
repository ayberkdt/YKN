"""What falls when something is withdrawn, across theories, functions, claims and notes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.dependence import Dependence, dependence
from ykn.catalog.survey import read_project
from ykn.chain.code import Links
from ykn.chain.graph import Chain, Key, Node, Records, stem
from ykn.memory.notes import NoteStore
from ykn.reading.project import Sources
from ykn.theory.document import load

ROOT = Path(__file__).parents[1] / "fixtures" / "linked"


def claim(claim_id: str, support: str = "supported", conditions: tuple[str, ...] = ()) -> Any:
    return {
        "claim_id": claim_id,
        "method_id": claim_id.partition("#")[0],
        "proposition": f"{claim_id} says something",
        "support": support,
        "rests_on": {"conditions": list(conditions)},
        "evidence": [{"test": "tests/test_a.py::test_a", "supports": support == "supported"}],
    }


NOTES = NoteStore(
    [
        {"id": "g.point", "kind": "axiom", "rev": 1, "statement": "Points.", "basis": "assumption"},
        {"id": "g.weight", "kind": "result", "rev": 1, "statement": "W.", "uses": ["g.point@1"]},
        {"id": "g.other", "kind": "axiom", "rev": 1, "statement": "More.", "basis": "assumption"},
    ]
)


def functions() -> Dependence:
    names = [f"motion.circle.{n}" for n in ("newton_root", "flattened", "asks_for_more")]
    return dependence(read_project(ROOT, roots=("src",)), names)


@pytest.fixture(scope="module")
def chain() -> Chain:
    sources = Sources.of(load_config(cwd=ROOT))
    links = [
        Links(sources, load(ROOT / f"{name}.theory.toml", f"theories/{name}.theory.toml"))
        for name in ("circle", "flat")
    ]
    methods = ("motion.circle.newton_root", "motion.circle.rate")
    return Chain(
        Records(
            links,
            functions(),
            [
                claim("motion.circle.newton_root#main"),
                claim("motion.circle.rate#main", conditions=("A.point_mass",)),
            ],
            {name: name for name in methods},
            {"motion.circle.rate": ["huygens1673"]},
            NOTES,
        )
    )


def fallen(chain: Chain, *keys: Key) -> set[Key]:
    return set(chain.fallen(keys)) - chain.as_one(keys)


def test_the_name_of_a_theory_is_that_of_its_file(chain: Chain) -> None:
    assert [stem(links.theory) for links in chain.records.links] == ["circle", "flat"]


@pytest.mark.parametrize(
    ("asked", "found"),
    [
        ("circle:gravity", [("assumption", "circle:gravity")]),
        ("gravity", [("assumption", "circle:gravity")]),
        ("code.root", [("code", "flat:code.root")]),
        ("weight", [("result", "flat:weight")]),
        ("newton_root", [("function", "motion.circle.newton_root")]),
        ("circle.newton_root", [("function", "motion.circle.newton_root")]),
        ("motion.circle.newton_root#main", [("claim", "motion.circle.newton_root#main")]),
        ("a.point_mass", [("condition", "a.point_mass")]),
        ("A.point_mass", [("condition", "a.point_mass")]),
        ("huygens1673", [("source", "huygens1673")]),
        ("g.point", [("note", "g.point@1")]),
        ("g.point@1", [("note", "g.point@1")]),
        ("nothing", []),
    ],
)
def test_a_name_is_found_whole_or_by_its_end(chain: Chain, asked: str, found: list[Key]) -> None:
    assert chain.find(asked) == found


def test_a_name_can_mean_several_things(chain: Chain) -> None:
    assert ("function", "motion.circle.speed") in chain.find("speed")
    assert "gravity" in chain.near("gravty")


def test_an_assumption_takes_down_what_needs_it_and_no_more(chain: Chain) -> None:
    down = fallen(chain, ("assumption", "circle:circle"))
    assert ("code", "circle:code.period") in down
    assert ("function", "motion.circle.period") in down
    assert ("claim", "motion.circle.rate#main") in down
    assert ("code", "circle:code.power") not in down  # it needs gravity alone
    assert ("claim", "motion.circle.newton_root#main") not in down


def test_a_result_falls_with_its_assumption_and_the_condition_that_records_it(chain: Chain) -> None:
    point = ("assumption", "flat:point")
    assert chain.as_one([point]) == {point, ("condition", "a.point_mass")}
    down = fallen(chain, point)
    assert ("result", "flat:weight") in down
    assert ("claim", "motion.circle.rate#main") in down  # its method states the condition


def test_a_source_takes_down_what_cites_it(chain: Chain) -> None:
    down = fallen(chain, ("source", "newton1687"))
    assert {("assumption", "flat:point"), ("result", "flat:weight")} <= down
    assert ("function", "motion.circle.rate") in fallen(chain, ("source", "huygens1673"))


def test_what_is_taken_at_its_word_carries_what_rests_on_it(chain: Chain) -> None:
    assert ("code", "circle:code.uses_it") in fallen(chain, ("code", "circle:code.until_small"))
    root = fallen(chain, ("claim", "motion.circle.newton_root#main"))
    assert ("code", "flat:code.root") in root


def test_a_wrong_entry_holds_nothing_up(chain: Chain) -> None:
    """``half_period`` computes something else, so the theory says nothing of the function."""
    assert chain.node(("function", "motion.circle.half_period")).ways == ()
    assert ("function", "motion.circle.half_period") not in fallen(
        chain, ("assumption", "circle:gravity")
    )


def test_notes_are_part_of_it(chain: Chain) -> None:
    assert fallen(chain, ("note", "g.point@1")) == {("note", "g.weight@1")}
    assert chain.node(("note", "g.weight@1")).stands == "is grounded"


def test_what_is_not_there_is_open(chain: Chain) -> None:
    assert chain.node(("claim", "gone#main")).state == "open"
    assert chain.node(("note", "gone.note@1")).state == "open"


# --- the bookkeeping alone ------------------------------------------------------------------------


class Drawn(Chain):
    """A chain of nodes that are given."""

    def __init__(self, ways: dict[str, tuple[set[str], ...]], same: list[set[str]]) -> None:
        super().__init__(Records())
        self.ways = {
            ("function", n): Node(
                "function", n, ways=tuple(frozenset(("function", k) for k in way) for way in own)
            )
            for n, own in ways.items()
        }
        self.same = {
            ("function", n): frozenset(("function", k) for k in group)
            for group in same
            for n in group
        }

    def whole(self) -> dict[Key, Node]:
        return self.ways


def falls(ways: dict[str, tuple[set[str], ...]], *names: str, same: list[set[str]] = []) -> str:  # noqa: B006
    gone = Drawn(ways, same).fallen([("function", n) for n in names])
    return "".join(sorted(n for _, n in gone))


def test_the_second_way_holds_until_it_is_gone_too() -> None:
    ways: dict[str, tuple[set[str], ...]] = {
        "a": (), "b": (), "c": (), "r": ({"a", "b"}, {"c"}), "s": ({"r"},),
    }  # fmt: skip
    assert falls(ways, "a") == "a"
    assert falls(ways, "a", "c") == "acrs"
    assert falls(ways, "c") == "c"


def test_a_circle_does_not_hold_itself_up() -> None:
    ways: dict[str, tuple[set[str], ...]] = {"a": (), "f": ({"g", "a"},), "g": ({"f"},)}
    assert falls(ways, "a") == "afg"
    assert falls({**ways, "g": ({"f"}, set[str]())}, "a") == "af"  # g also stands alone


def test_the_same_thing_falls_under_both_names() -> None:
    ways: dict[str, tuple[set[str], ...]] = {"a": (), "b": (), "x": ({"b"},), "y": ({"x"},)}
    assert falls(ways, "a", same=[{"a", "b"}]) == "abxy"


def misses(ways: dict[str, tuple[set[str], ...]], same: list[set[str]] = []) -> dict[str, str]:  # noqa: B006
    gone = Drawn(ways, same).fallen([("function", "a")])
    return {n: "".join(sorted(k for _, k in missing)) for (_, n), missing in gone.items()}


def test_all_that_is_missing_is_named_whichever_went_first() -> None:
    ways: dict[str, tuple[set[str], ...]] = {
        "a": (), "f": ({"a", "g"},), "g": ({"a", "h"},), "h": ({"g"}, {"a"}),
    }  # fmt: skip
    assert misses(ways) == {"a": "", "f": "ag", "g": "ah", "h": "ag"}
    # what falls because the same thing is written down elsewhere misses that
    alike: dict[str, tuple[set[str], ...]] = {"a": (), "x": ({"a"},), "y": (set[str](),)}
    assert misses(alike, [{"x", "y"}]) == {"a": "", "x": "a", "y": "x"}
