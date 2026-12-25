"""What holds at one moment only, such as ``v = 0`` at the top of a throw (ADR-0045).

An equation of a theory holds at all times, so its rate of change holds as well. That is wrong for
a turning point or a nearest approach: there it would say that nothing moves.
"""

from __future__ import annotations

import pytest

from ykn.reporting.theory import (
    Study,
    check_theory,
    constant_quantities,
    find_laws,
    find_missing,
    what_it_needs,
)
from ykn.reporting.theory_page import theory_page
from ykn.theory.document import Theory, loads
from ykn.theory.needs import implied
from ykn.theory.proofs import Ground, Proof, check
from ykn.theory.search import derive, needed

THROW = """
schema = "ykn-theory/1"
title = "A stone that is thrown up"
[quantities]
g = { sign = "positive" }
v0 = { sign = "positive" }
h = { varies = true }
v = { varies = true }
[assumptions.speed]
says = "v = h'"
basis = "definition"
[assumptions.fall]
says = "v' = -g"
basis = "law"
[assumptions.start]
says = "v^2 = v0^2 - 2*g*h"
basis = "condition"
means = "it leaves h = 0 with the speed v0"
[assumptions.top]
says = "v = 0"
basis = "condition"
means = "the stone turns"
momentary = true
[results.height]
says = "h = v0^2/(2*g)"
[results.falls_back]
says = "h'' < 0"
[results.energy]
says = "(v^2/2 + g*h)' = 0"
"""


def always(text: str = THROW) -> Theory:
    return loads(text.replace("momentary = true\n", ""))


def test_a_result_at_one_moment_says_at_which() -> None:
    payload, lines = check_theory(Study(loads(THROW)))
    text = "\n".join(lines)
    assert payload["holds"]
    assert payload["momentary"] == ["top"]
    assert payload["together"]["verdict"] == "possible"
    assert "follows: height: h = v0^2/(2*g)\n      from start, at the moment of top" in text
    # these two hold at all times: the second one would also follow at the top from nothing else
    assert "follows: falls_back: h'' < 0\n      from fall\n" in f"{text}\n"
    assert "follows: energy: (v^2/2 + g*h)' = 0\n      from fall" in text
    _, lines = what_it_needs(Study(loads(THROW)), "height")
    assert "  needed: top (condition, at one moment): v = 0" in lines


def test_what_holds_at_one_moment_has_no_rate_of_change() -> None:
    once, all_along = loads(THROW), always()
    names = {"speed", "fall", "top"}
    assert derive(once, names, None).verdict == "fails"  # they can hold together
    answer = derive(all_along, names, None)
    assert answer  # v = 0 at all times and v' = -g cannot
    assert answer.proof is not None
    assert "top'" in dict(answer.proof.multipliers)
    # the check refuses that derivation where the assumption holds at one moment
    _, problems = check(Ground(once, names), answer.proof)
    assert "top' is not among the assumptions" in problems
    assert Ground(once, names).premise("top'") is None
    assert "top'" not in {p.key for p in needed(Ground(once, names), 2, ["v", "v'", "v''"])}
    assert isinstance(answer.proof, Proof)


def test_a_result_that_may_rest_on_a_moment_has_none_either() -> None:
    more = '[results.rests]\nsays = "h\'\' = 0"\nusing = ["{}", "speed"]\n'
    rest = '[results.still]\nsays = "v = 0"\nusing = ["top"]\n'
    study = Study(loads(THROW + rest + more.format("still")))
    assert study.frontier("still").ways == (("top",),)
    assert not study.frontier("rests").ways
    study = Study(always(THROW + rest + more.format("still")))
    assert study.frontier("rests").ways == (("top",),)


def test_a_contradiction_that_ends_when_something_holds_at_one_moment() -> None:
    payload, lines = check_theory(Study(always()))
    text = " ".join(" ".join(lines).split())
    assert payload["together"]["contradictions"] == [["fall", "top"]]
    assert payload["together"]["gone_at_one_moment"] == [["top"]]
    assert "top is taken to hold at all times; if it holds at one moment only, momentary" in text
    page = theory_page(Study(always()))
    assert "They do not if top holds at one moment only." in page
    # a law is no such thing, and a contradiction at one moment stays one
    worse = THROW.replace(
        "momentary = true\n",
        'momentary = true\n[assumptions.no]\nsays = "v = g"\nbasis = "condition"\n',
    )
    payload, lines = check_theory(Study(loads(worse)))
    ways = [["fall", "no"], ["start", "no"], ["top", "no"]]
    assert payload["together"]["contradictions"] == ways
    assert payload["together"]["gone_at_one_moment"] == [["no"], ["start", "no"], []]


def test_a_moment_makes_nothing_constant() -> None:
    payload, lines = constant_quantities(Study(loads(THROW)), ["v", "h", "g"])
    assert [row["says"] for row in payload["constant"]] == ["v^2 + 2*h*g"]
    assert all("top" not in row["uses"] for row in payload["constant"])
    assert "  not used, holds at one moment only: top" in lines


def test_a_law_says_at_which_moment_it_holds() -> None:
    payload, lines = find_laws(Study(loads(THROW)), ["h", "g", "v0"])
    assert [row["uses"] for row in payload["laws"]] == [["start", "top"]]
    assert "      stated as height; from start, at the moment of top" in lines


def test_what_holds_at_all_times_does_not_follow_from_one_moment() -> None:
    """``h = v0^2/(2*g)`` holds at the top; as an assumption about all times it says more."""
    held = '[assumptions.held]\nsays = "h = v0^2/(2*g)"\nbasis = "condition"\n'
    text = THROW + held
    names = ("start", "top", "held")
    assert "held" not in implied(loads(text), names)
    assert implied(always(text), names)["held"] == ("start", "top")
    once = loads(text + "momentary = true\n")
    assert implied(once, names)["held"] == ("start", "top")


def test_what_is_missing_at_one_moment() -> None:
    """At all times ``h = v0^2/(2*g)`` contradicts the fall; at the top it does not."""
    payload, lines = find_missing(Study(loads(THROW)), "height", ["start"])
    assert payload["verdict"] == "fails"
    assert not any("contradicts" in line for line in lines)
    gaps = [(gap["kind"], gap["says"]) for gap in payload["gaps"]]
    assert ("known", "start") in gaps
    _, lines = find_missing(Study(always()), "height", ["start", "top"])
    assert "  it contradicts the assumptions, so adding one to them does not help" in lines


def test_the_page_says_that_it_is_one_moment() -> None:
    said = "the case that is looked at, at one moment"
    assert theory_page(Study(loads(THROW))).count(said) == 1
    assert said not in theory_page(Study(always()))


@pytest.mark.parametrize("basis", ["law", "idealization"])
def test_a_law_is_not_offered_as_a_moment(basis: str) -> None:
    text = THROW.replace(
        'says = "v = 0"\nbasis = "condition"', f'says = "v = 0"\nbasis = "{basis}"'
    )
    payload, _ = check_theory(Study(always(text)))
    assert payload["together"]["gone_at_one_moment"] == [[]]
