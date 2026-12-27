"""Results that rest on results, and everything a derivation says that it rests on (ADR-0045).

A result that holds up to a power that is dropped is no equation between numbers. Whoever uses it
gets no more than that: nothing exact, and no rate of change.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import pytest

from ykn._core.errors import SchemaError
from ykn.reporting.theory import Study, check_theory, find_laws, lean_file, what_it_needs
from ykn.reporting.theory_page import theory_page
from ykn.theory.document import Theory, loads
from ykn.theory.needs import Decider
from ykn.theory.proofs import Ground
from ykn.theory.search import derive

E, A = "e = { varies = true }", "a = { varies = true }"


def theory_of(
    quantities: Sequence[str],
    assumptions: dict[str, str],
    results: dict[str, str | tuple[str, str]],
) -> Theory:
    """``small...`` drops a power, ``math...`` is mathematics; a pair is a formula and ``using``."""
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n' + "\n".join(quantities) + "\n"
    for own, says in assumptions.items():
        basis = {"smal": "truncation", "math": "mathematics"}.get(own[:4], "law")
        text += f'[assumptions.{own}]\nsays = "{says}"\nbasis = "{basis}"\n'
    for own, said in results.items():
        says, using = said if isinstance(said, tuple) else (said, "")
        text += f'[results.{own}]\nsays = "{says}"\n'
        if using:
            text += f"using = [{', '.join(repr(n) for n in using.split())}]\n"
    return loads(text)


# --- what is dropped, one result further ----------------------------------------------------


def test_what_is_dropped_stays_dropped_in_the_next_result() -> None:
    """``a = (1 + e)^2`` and ``a = 1 + 2*e`` are not two equations that make ``e`` zero."""
    study = Study(
        theory_of(
            [E, A, "y = {}"],
            {"small": "e^2 = 0", "square": "a = (1 + e)^2", "rest": "y = a - 1 - 2*e"},
            {
                "first": "a = 1 + 2*e",
                "zero": ("e = 0", "first square"),
                "rate": ("a' = 2*e'", "first"),
                "rate_too": ("a' = 2*e'", "first small"),
                "above": ("e >= 0", "first square"),
                "left": ("y = 0", "first rest"),
                "again": ("y + a = 1 + 2*e", "left first"),
            },
        )
    )
    assert study.frontier("first").ways == (("small", "square"),)
    for name in ("zero", "rate", "rate_too", "above"):
        assert study.frontier(name).ways == (), name
        assert study.frontier(name).whole.verdict in ("fails", "unknown", "not derivable"), name
    # up to what is dropped it does follow, and what is dropped is named, however long the chain
    assert study.frontier("left").ways == (("small", "square", "rest"),)
    assert study.frontier("again").ways == (("small", "square", "rest"),)


def test_the_same_question_has_one_answer_with_and_without_a_step_between() -> None:
    results: dict[str, str | tuple[str, str]] = {"first": "a = 1 + 2*e"}
    for i, says in enumerate(("e = 0", "a' = 2*e'", "a = 1", "a = 1 + 2*e", "a^2 = 1 + 4*e")):
        results |= {f"direct_{i}": says, f"after_{i}": (says, "first square small")}
    study = Study(theory_of([E, A], {"small": "e^2 = 0", "square": "a = (1 + e)^2"}, results))
    verdicts = {n: study.frontier(n).whole.verdict for n in results}
    for i in range(5):
        direct, after = verdicts[f"direct_{i}"], verdicts[f"after_{i}"]
        assert (direct == "derived") == (after == "derived"), results[f"direct_{i}"]
    assert [verdicts[f"direct_{i}"] for i in range(5)] == ["fails"] * 3 + ["derived"] * 2


def test_an_exact_result_stays_exact_beside_something_that_is_dropped() -> None:
    """That a theory drops a power somewhere takes nothing from a result that does not need it."""
    study = Study(
        theory_of(
            [E, A, "b = { varies = true }"],
            {"small": "e^2 = 0", "double": "b = 2*a", "one": "a = 1 + e"},
            {"twice": "b = 2 + 2*e", "rate": ("b' = 2*e'", "twice")},
        )
    )
    assert study.frontier("twice").ways == (("double", "one"),)
    assert study.frontier("rate").ways == (("double", "one"),)


def test_a_theorem_says_that_a_hypothesis_holds_up_to_what_is_dropped() -> None:
    theory = theory_of(
        [E, A, "y = {}"],
        {"small": "e^2 = 0", "square": "a = (1 + e)^2", "rest": "y = a - 1 - 2*e"},
        {
            "first": "a = 1 + 2*e",
            "left": ("y = 0", "first rest"),
            "same": ("y = a - 1 - 2*e", "rest"),
        },
    )
    text, _ = lean_file([Study(theory)])
    first, left = text.partition("theorem first")[2].split("theorem left")
    assert "a = 1 + 2 * e + e^2" in first
    assert "-- first: up to what is dropped, see the theorem first\n    (first : " in left
    assert text.count("up to what is dropped") == 1


def test_the_check_itself_takes_no_dropped_result_for_exact() -> None:
    """Whoever asks the ground directly gets the same: it is what a derivation is checked with."""
    theory = theory_of(
        [E, A],
        {"small": "e^2 = 0", "square": "a = (1 + e)^2"},
        {"first": "a = 1 + 2*e", "zero": "e = 0", "exact": ("a = (1 + e)^2", "square")},
    )
    goal = theory.results["zero"].formula
    assert Ground(theory, ["first", "square"], goal).premise("first") is None
    with_it = Ground(theory, ["first", "square", "small"], goal)
    assert with_it.premise("first") is not None
    assert with_it.premise("first'") is None
    assert with_it.premise("square'") is not None
    assert Ground(theory, ["exact"], goal).premise("exact'") is not None
    assert not derive(theory, ["first", "square"], goal)
    assert not derive(theory, ["first", "square", "small"], goal)


def test_a_step_between_counts_with_a_way_that_is_at_hand() -> None:
    """``x = 1`` holds by ``one`` or by ``two``; without ``one`` it does not rest on ``one``."""
    theory = theory_of(
        ["x = {}", "z = {}"],
        {"one": "x = 1", "two": "2*x = 2", "same": "z = x"},
        {"step": "x = 1", "end": "z = 1"},
    )
    ways = {frozenset({"one"}): frozenset[str](), frozenset({"two"}): frozenset[str]()}
    decide = Decider(theory, theory.results["end"], {"step": ways})
    for asked in (frozenset({"one", "same"}), frozenset({"two", "same"})):
        assert decide(asked)
        assert decide.uses(asked)[0] <= asked


# --- a theorem that the author wrote down ---------------------------------------------------


def test_a_theorem_of_the_author_is_named() -> None:
    """``log(2*a) = 2*log(a)`` is wrong, and only a reader who sees it can say so."""
    theory = theory_of(
        ['a = { sign = "positive" }', "c = { measured = true }", "s = { measured = true }"],
        {"math_wrong": "log(2*a) = 2*log(a)", "k": "c = log(2*a)", "m": "s = log(a)"},
        {
            "r": "c = 2*log(a)",
            "alone": "log(2*a) = 2*log(a)",
            "next": ("c + 1 = 2*log(a) + 1", "r"),
            "without": ("s + 1 = log(a) + 1", "m"),
            "nothing": "a = a",
        },
    )
    study = Study(theory)
    checked, lines = check_theory(study)
    said = "\n".join(lines)
    assert "      from k, with math_wrong taken as mathematics" in lines
    assert "      from the definitions, with math_wrong taken as mathematics" in lines
    assert "      from m" in lines
    assert said.count("from the definitions alone") == 1  # a = a
    rows = {row["result"]: row["mathematics"] for row in checked["results"]}
    assert rows == {
        "r": [["math_wrong"]],
        "alone": [["math_wrong"]],
        "next": [["math_wrong"]],
        "without": [[]],
        "nothing": [[]],
    }
    needs, lines = what_it_needs(study, "next")
    assert needs["mathematics"] == ["math_wrong"]
    assert "  taken as mathematics: math_wrong: log(2*a) = 2*log(a)" in lines
    found, lines = find_laws(study)
    assert [law["mathematics"] for law in found["laws"]] == [["math_wrong"]]
    assert any(line.endswith("with math_wrong taken as mathematics") for line in lines)
    page = theory_page(study)
    assert page.count("Taken as mathematics: ") == 3
    assert page.count("it follows from the definitions alone") == 1


def test_a_theorem_that_contradicts_is_named() -> None:
    theory = theory_of(
        ['a = { sign = "positive" }', 'b = { sign = "positive" }'],
        {"math_root": "sqrt(a + b) = sqrt(a) + sqrt(b)"},
        {},
    )
    checked, lines = check_theory(Study(theory))
    assert "      math_root cannot all hold" in lines
    assert checked["together"]["mathematics"] == [["math_root"]]
    assert "The assumption math_root cannot hold." in theory_page(Study(theory))


# --- numbers that are too long to be written -------------------------------------------------


@pytest.mark.parametrize("says", ["x = 1e999^24", "x = 1e999*1e999", "x = 1e999*(1e999*x + 1)"])
def test_a_number_that_nobody_can_read_is_refused(says: str) -> None:
    with pytest.raises(SchemaError, match="at most 1000 digits"):
        theory_of(["x = {}"], {"big": says}, {})


def test_large_numbers_that_can_be_written_are_fine() -> None:
    theory = theory_of(["x = {}", "y = {}"], {"big": "x = 1e999*y"}, {"r": "x/1e999 = y"})
    checked, _ = check_theory(Study(theory))
    assert checked["holds"]
    # the numbers that break a result can be longer than what the file says
    theory = theory_of(
        ["x = {}", "y = {}", "z = {}"],
        {"one": "x = 1e999*y^9", "two": "z = 1e999*x^9"},
        {"r": "z = y", "s": "z = x*y"},
    )
    checked, _ = check_theory(Study(theory))
    assert not checked["holds"]


def test_a_bound_beyond_the_floating_numbers_is_said() -> None:
    text = (
        'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
        "x = { between = [0, 1e400] }\ny = {}\nk = { between = [SIZE, SIZE] }\n"
        '[assumptions.one]\nsays = "y = k*x"\nbasis = "law"\noff_by = SIZE\n'
        '[results.r]\nsays = "y*k = k^2*x"\n'
    )
    for size, shown in (("1e300", "e+600"), ("1e-300", "e-600")):
        study = Study(loads(text.replace("SIZE", size)))
        needs, lines = what_it_needs(study, "r")
        assert Fraction(needs["bound"]["most"]) == Fraction(size) ** 2
        assert any("differ by at most 1" in line and line.endswith(shown) for line in lines)
        assert shown in theory_page(study)
