"""What a run says where nobody reads a terminal: page, remarks and badge (ADR-0053)."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping
from typing import Any

import pytest

from ykn.reporting.progress import Row
from ykn.reporting.summary import MOST_LISTED, MOST_REMARKS, badge, badge_picture, markdown, remarks


def _row(mark: str, proposition: str = "T = 2 pi/n", then: str | None = None, n: int = 1) -> Row:
    claim: Mapping[str, Any] = {
        "claim_id": f"pkg.orbit.period#c{n}",
        "proposition": proposition,
        "support": {"shown": "supported", "hole": "unsupported"}.get(mark, "contradicted"),
    }
    said = {"shown": "Shown in one case.", "hole": "Not shown yet.", "fails": "Contradicted."}
    return Row(claim, said.get(mark, "It is in question."), mark, then)


PLACES = {"pkg.orbit.period": "src/pkg/orbit.py:12"}


# --- the page ------------------------------------------------------------------------------------


def test_the_page_begins_with_what_is_wrong() -> None:
    rows = [_row("shown"), _row("fails", then="look at a = 4", n=2), _row("hole", n=3)]
    page = markdown(rows)
    assert page.startswith("## What is shown\n\n1 contradicted, 1 shown, 1 not yet.\n")
    headings = [line for line in page.splitlines() if line.startswith("### ")]
    assert headings == ["### Something speaks against it", "### Not shown yet", "### Shown"]
    assert "Next: look at a = 4" in page
    assert "It does not mean true." in page
    assert markdown([]).startswith("## What is shown\n\nNo claim yet.\n")


@pytest.mark.parametrize(
    "text",
    [
        "a*b*c is _not_ `code`",
        "<img src=x onerror=alert(1)>",
        "[here](https://example.org) & ~~there~~",
        "a | b | c",
        "one\n\n# two\n::error::three",
        "back\\slash `` two",
    ],
)
def test_text_of_the_project_is_no_markup(text: str) -> None:
    page = markdown([_row("fails", text, then=text)])
    (line,) = [own for own in page.splitlines() if own.startswith("- **")]
    inside = line.removeprefix("- **").removesuffix("**  ")
    assert "<" not in inside
    # without what is escaped nothing is left that Markdown would act on
    plain = re.sub(r"\\[\\`*_\[\]|~]|&\w+;", "", inside)
    assert not re.search(r"[\\`*_\[\]|~<>]", plain)
    assert not any(
        own.startswith(("#", "::")) for own in page.splitlines()[4:-3] if own[:2] != "##"
    )


def test_a_long_page_says_how_much_is_left() -> None:
    page = markdown([_row("hole", n=k) for k in range(MOST_LISTED + 3)])
    assert page.count("- **") == MOST_LISTED
    assert "- and 3 more" in page


# --- beside the code ------------------------------------------------------------------------------


def test_a_remark_stands_at_the_function() -> None:
    rows = [
        _row("shown"),
        _row("hole", then="write 100% of it", n=2),
        _row("fails", "a: b, c", n=3),
    ]
    said = remarks(rows, PLACES, "examples/orbits/")
    assert said == [
        "::error file=examples/orbits/src/pkg/orbit.py,line=12,title=a%3A b%2C c::Contradicted.",
        "::notice file=examples/orbits/src/pkg/orbit.py,line=12,title=T = 2 pi/n::"
        "Not shown yet. Next: write 100%25 of it",
    ]


def test_a_remark_without_a_place_is_still_said() -> None:
    assert remarks([_row("fails")], {}) == ["::error title=T = 2 pi/n::Contradicted."]
    assert remarks([_row("asks")], {"pkg.orbit.period": "generated"})[0].startswith(
        "::error title="
    )


def test_text_of_the_project_is_no_command() -> None:
    evil = "x::y\r\n::error::z\n::stop-commands::t%0A::add-mask::u"
    (said,) = remarks([_row("fails", evil, then=evil)], PLACES)
    assert "\n" not in said
    assert "\r" not in said
    assert said.startswith("::error file=src/pkg/orbit.py,line=12,title=x%3A%3Ay ")
    assert "%250A" in said  # what looks like a line break in the text stays what it was
    assert len(remarks([_row("hole", n=k) for k in range(100)], PLACES)) == MOST_REMARKS


# --- the badge -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("marks", "message"),
    [
        ((), "none yet"),
        (("shown", "shown"), "2 shown"),
        (("shown", "hole"), "1 shown, 1 not yet"),
        (("hole",), "1 not yet"),
        (("shown", "fails"), "1 contradicted, 1 shown"),
        (("fails", "asks"), "2 in question"),
    ],
)
def test_the_badge(marks: tuple[str, ...], message: str) -> None:
    rows = [_row(mark, n=k) for k, mark in enumerate(marks)]
    made = badge(rows)
    assert (made["schemaVersion"], made["label"], made["message"]) == (1, "claims", message)
    assert made["isError"] is ("fails" in marks)
    assert re.fullmatch(r"[0-9a-f]{6}", made["color"])
    json.dumps(made)
    picture = ElementTree.fromstring(badge_picture(rows))
    assert picture.get("aria-label") == f"claims: {message}"
    texts = [own.text for own in picture.iter("{http://www.w3.org/2000/svg}text")]
    assert texts == ["claims", message]


def test_the_worst_gives_the_color() -> None:
    def color(*marks: str) -> str:
        return str(badge([_row(mark, n=k) for k, mark in enumerate(marks)])["color"])

    assert color("shown", "fails") == color("asks") != color("shown", "hole") != color("shown")
