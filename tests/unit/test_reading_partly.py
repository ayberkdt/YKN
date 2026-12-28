"""A function of which not everything is read: what stands there, and what follows (ADR-0056).

The samples and what they say were worked out by hand. ``test_reading_partly_random.py`` runs many
programs besides, and holds what is read against what comes out.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.cli import main
from ykn.reading.docs import has_formula, of_function
from ykn.reading.function import Reading, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


def in_part(sources: Sources, name: str) -> Reading:
    return read(sources.index, f"samples.unread.{name}", partly=True)


LINES = (ROOT / "src" / "samples" / "unread.py").read_text(encoding="utf-8").splitlines()
#: What each way gives, with the conditions that are not read.
GIVES: dict[str, list[str]] = {
    "lowest": ["«np.linalg.eigvalsh(H)[0]» + k*T/2"],
    # the same text with the same values is one number, and with another value it is another
    "the_same_twice": ["«elsewhere.f(x)»*y + «elsewhere.f(x)»"],
    "of_another_value": ["«elsewhere.f(x)»*y + «elsewhere.f(x)»#2"],
    "drawn": ["x + «elsewhere.random()» - «elsewhere.random()»#2"],
    "in_a_list": ["«elsewhere.f(x)» + 2*y"],
    "taken_apart": ["2*«elsewhere.pair(x)[0]» - «elsewhere.pair(x)[1]»"],
    "either": ["«elsewhere.holds(x)»: 3*x", "not «elsewhere.holds(x)»: 4*x"],
    # asked for the second time it answers as before
    "asked_twice": ["«elsewhere.holds(x)»: 2*x + 1", "not «elsewhere.holds(x)»: 5*x - 1"],
    "with_a_number": [
        "x > 1 and «elsewhere.holds(x)»: 3*x",
        "x > 1 and not «elsewhere.holds(x)»: 4*x",
        "x <= 1: 4*x",
    ],
    "guarded": ["3*x"],
    "caught": ["«elsewhere.is_wrong(x)»: 0", "not «elsewhere.is_wrong(x)»: 3*x"],
    "turned": ["«y after for k in range(elsewhere.count(x)):» + a"],
    "beside_a_loop": ["a*x + a"],
    "left_early": ["4*x"],
    "left_a_turn": ["x + 1 + 2"],
    "until": ["3*«x after while elsewhere.holds(x):»"],
    "changed_list": ["«both[0]» + y"],
    "changed_under_another_name": ["«both[0]» + y"],
    "kept_by_assumption": ["«elsewhere.length(both)»*x"],
    "changed_beside": ["«heapq.heappop(both)» + «both[0]»"],
    "kept_list": ["x + y"],
    "changed_object": ["body_mass + «body.mass after elsewhere.load(body)»*x"],
    "set_attribute": ["3*x + «elsewhere.f(x)»"],
    "nothing_returned": ["body_mass*body_length^2/12 + «elsewhere.f(x)»"],
    "decorated": ["3*x"],
    "in_a_context": ["3*x"],
}


@pytest.mark.parametrize(("name", "says"), GIVES.items())
def test_what_is_read_stands_there_with_a_name_for_the_rest(
    sources: Sources, name: str, says: list[str]
) -> None:
    found = in_part(sources, name)
    for text, line, _ in found.unread:
        assert text.partition("(")[0] in LINES[line - 1]
    given = []
    for way in found.returning():
        formula = "; ".join(result.formula for result in way.results)
        given.append(f"{way.when}: {formula}" if way.when else formula)
    # in place of the number of a line that line
    after = re.compile(r"after line (\d+)")
    given = [after.sub(lambda m: f"after {LINES[int(m[1]) - 1].strip()}", own) for own in given]
    assert given == says
    assert found.partly


@pytest.mark.parametrize(
    ("name", "granted"),
    {
        "guarded": "not (elsewhere.is_wrong(x))",
        "caught": "nothing else is raised in the try at line",
        "kept_by_assumption": "elsewhere.length does not change both",
        "decorated": "the decorator elsewhere.cached leaves what it returns as it is",
        "in_a_context": "with elsewhere.settings changes nothing that is worked out",
    }.items(),
)
def test_what_is_taken_for_harmless_is_said(sources: Sources, name: str, granted: str) -> None:
    assert any(granted in text for text in in_part(sources, name).granted)


def test_a_way_that_is_not_followed_is_named(sources: Sources) -> None:
    (way,) = in_part(sources, "left_early").ways
    assert [LINES[n - 1].strip() for n in way.elsewhere] == ["for one in elsewhere.names(x):"]
    assert in_part(sources, "left_early").to_dict()["ways"][0]["not_followed"] == [*way.elsewhere]


def test_of_many_open_conditions_the_last_are_statements(sources: Sources) -> None:
    """There would be 128 ways. Behind the fifth condition an ``if`` is passed over as a whole."""
    ways = in_part(sources, "of_many").ways
    assert len(ways) == 32
    assert {len(way.open) for way in ways} == {5}
    assert all(way.results[0].formula.startswith("«y after line") for way in ways)


@pytest.mark.parametrize("partly", [False, True])
@pytest.mark.parametrize(
    ("name", "says", "kinds"),
    [
        (
            "of_tensors",
            "most/sqrt((image - target)^2)",
            ["image is a Tensor", "target is a Tensor"],
        ),
        ("of_a_series", "2*x + y", ["x is a Series"]),
    ],
)
def test_an_input_is_of_the_type_that_is_asked_for(
    sources: Sources, name: str, says: str, kinds: list[str], partly: bool
) -> None:
    """As a number it would only raise an error; what it is taken for is said."""
    found = read(sources.index, f"samples.unread.{name}", partly=partly)
    assert [result.formula for way in found.returning() for result in way.results] == [says]
    assert [text.partition(": ")[2] for text in found.granted] == [
        f"{kind}, read number by number" for kind in kinds
    ]


def test_a_type_that_holds_no_numbers_is_not_supposed(sources: Sources) -> None:
    with pytest.raises(Unreadable, match="it raises TypeError if x is a number"):
        read(sources.index, "samples.unread.of_a_path")


def test_what_is_called_stays_strict(tmp_path: Path) -> None:
    """Only the function that is asked about is read in part, and not what it calls."""
    source = """
        import elsewhere

        def inner(x):
            return elsewhere.f(x) + x

        def looped(x):
            y = 0
            for k in elsewhere.f(x):
                y = y + k
            return y

        def outer(x):
            return inner(x) + 2 * x

        def around(x):
            return looped(x) + 2 * x
    """
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "own.py").write_text(textwrap.dedent(source), encoding="utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path)).index
    for name, says in {"outer": "inner(x) + 2*x", "around": "looped(x) + 2*x"}.items():
        (way,) = read(index, f"own.{name}", partly=True).ways
        assert [result.formula for result in way.results] == [says]


def test_a_default_that_another_function_makes_of_something_unread(tmp_path: Path) -> None:
    """The constant of a module is worked out while no function is read, and that is no error."""
    source = """
        import elsewhere

        def half(x):
            return x / 2

        COUNT = 1
        COUNT = elsewhere.f(COUNT)
        GROUPS = half(COUNT)

        def outer(x, groups=GROUPS):
            '''It is ``y = 2 x``.'''
            return 2 * x
    """
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "own.py").write_text(textwrap.dedent(source), encoding="utf-8")
    found = of_function(Sources.of(ProjectConfig(root=tmp_path)).index, "own.outer")
    assert found is not None
    assert found.verdict == "same"


def test_a_formula_begins_with_a_number_and_a_name_of_the_code(sources: Sources) -> None:
    """Only ``rho = ...`` in the code says that ``1/2 rho`` is no half of something."""
    definition = sources.index.definition("samples.unread.drag_in_low_orbit")
    assert definition is not None
    assert has_formula(definition.nodes[0])


def test_the_strict_reader_says_no_as_before(sources: Sources) -> None:
    harmless = {"guarded", "caught", "kept_list"}  # which it takes for granted, and says it
    for name in GIVES.keys() - harmless:
        with pytest.raises(Unreadable):
            read(sources.index, f"samples.unread.{name}")


# --- docstrings ----------------------------------------------------------------------------------

#: The verdict, what the answer says, and which quantities only the code explains.
SAYS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    # nobody knows which way an input goes, and on one of the two it holds or may hold
    "size": ("partly", "on 1 of the 2 ways through the function", ()),
    "either_way": ("open", "elsewhere.is_below(x) decides, and is not read", ()),
    "inside_of_one_way": ("differs", "", ()),
    "wrong_both_ways": ("differs", "with another answer to elsewhere.is_below(x) it does not", ()),
    "right_one_way": ("partly", "on 1 of the 2 ways through the function", ()),
    "perhaps_before": ("open", "can return something else, and that is not followed", ()),
    "wrapped": ("open", "@elsewhere.in_kilopascal may change what it returns", ()),
    # there is nothing on these ways that a formula could be held against
    "no_number_at_the_end": ("same", "on 2 of its 3 ways it gives no number", ()),
    # the part that is not read is the same on both sides
    "energy": ("same", "", ("w",)),
    "drag_in_low_orbit": ("same", "", ("rho",)),
    "energy_with_a_slip": ("differs", "", ()),
    # and here it can be the whole of it
    "energy_from_elsewhere": ("open", "elsewhere.energy(H, k, T) is not read", ()),
    # a function of the formula is the one that the code calls, asked for the same
    "rope": ("same", "J_1 is j1", ()),
    "rope_with_a_slip": ("differs", "J_1 is j1", ()),
    "rope_of_another_place": ("open", "the code does not ask J_1 for this", ()),
    "window": ("same", "I_0 is i0", ()),
    "score": ("same", "", ()),
    "score_with_a_slip": ("differs", "", ()),
}


@pytest.mark.parametrize(("name", "says"), SAYS.items())
def test_a_formula_is_held_against_what_is_read(
    sources: Sources, name: str, says: tuple[str, str, tuple[str, ...]]
) -> None:
    found = of_function(sources.index, f"samples.unread.{name}")
    assert found is not None
    verdict, note, rests = says
    assert found.verdict == verdict
    assert found.rests == rests
    assert note in "; ".join([found.reason, *(equation.note for equation in found.equations)])
    # for a function that is an argument the strict reader is enough
    assert found.partly is not name.startswith("score")
    assert bool(found.unread) is (found.partly and not name.startswith("no_number"))


def test_a_formula_with_such_a_function_is_no_question_to_algebra(sources: Sources) -> None:
    for name in ("rope", "window", "score"):
        found = of_function(sources.index, f"samples.unread.{name}")
        assert found is not None
        assert [equation.asks for equation in found.equations] == [None]


# --- what a person sees ---------------------------------------------------------------------------


def _said(capsys: pytest.CaptureFixture[str], *argv: str) -> str:
    assert main([*argv, "--project", str(ROOT)]) == 0
    return capsys.readouterr().out


def test_a_way_without_a_number_is_shown(capsys: pytest.CaptureFixture[str]) -> None:
    said = _said(capsys, "read", "samples.unread.no_number_at_the_end", "--in-part")
    ways = said.partition("  when ")[2]
    assert ways.splitlines() == [
        "T = Tc:",
        "    no_number_at_the_end is infinite",
        "  when T != Tc and T < Tc:",
        "    returns nothing",
        "  when T != Tc and T >= Tc:",
        "    no_number_at_the_end = a/(T - Tc)",
    ]


def test_what_is_read_in_part_is_derived_too(capsys: pytest.CaptureFixture[str]) -> None:
    said = _said(capsys, "docs", "samples.unread.no_number_at_the_end")
    assert "    the code computes it, by exact algebra\n" in said
    # there is no list of what is not read, and no command that would be refused
    assert "read in part" not in said
    assert "ykn read" not in said


def test_what_is_not_read_is_named(capsys: pytest.CaptureFixture[str]) -> None:
    for command in (("docs",), ("read", "--in-part")):
        said = _said(capsys, *command, "samples.unread.energy")
        head, _, rest = said.partition("read in part; what is not read stands for any value:\n")
        assert head
        assert rest.lstrip().startswith("line ")
        assert "np.linalg.eigvalsh" in rest.splitlines()[0]
