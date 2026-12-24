"""Text from a project, shown to a reader: nothing in it is obeyed by a terminal."""

from __future__ import annotations

import json
import sys
import unicodedata

import pytest

from ykn._core.text import alike, visible, visible_json
from ykn.reporting.markdown import md_escape

TURNS = {*range(0x202A, 0x202F), *range(0x2066, 0x206A)}  # the bidirectional controls


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("lunar.a#b: \x1b[1A\x1b[2Ksupported", r"lunar.a#b: \x1b[1A\x1b[2Ksupported"),
        ("a\rb", r"a\rb"),
        ("a\x9b31m\x7f\x00", r"a\x9b31m\x7f\x00"),
        ("detr\u202eoppus", r"detr\u202eoppus"),
        ("caf\udce9.py \ufffe", r"caf\udce9.py \ufffe"),
        ("line\n\ttab\r\nend", None),
        ("h\u0131z s\u0131n\u0131r\u0131 \u2264 3 \u00b5m \U0001f680 \u200b\u00a0", None),
        ("", None),
    ],
)
def test_what_a_terminal_would_obey_is_shown(text: str, shown: str | None) -> None:
    assert visible(text) == (text if shown is None else shown)
    assert visible(visible(text)) == visible(text)
    written = visible_json(json.dumps({text: text}, ensure_ascii=False))
    assert json.loads(written) == {text: text}
    assert visible(written) == written
    assert written.encode("utf-8")


def test_every_character_is_kept_or_escaped() -> None:
    for code in range(sys.maxunicode + 1):
        char = chr(code)
        obeyed = unicodedata.category(char) == "Cc" and char not in "\t\n"
        hidden = obeyed or 0xD800 <= code < 0xE000 or code in TURNS or code in (0xFFFE, 0xFFFF)
        assert visible(char) == (ascii(char)[1:-1] if hidden else char)


def test_markdown_shows_them_too() -> None:
    assert md_escape("a\x1b[2J\r\n b") == "a\\\\x1b\\[2J b"


@pytest.mark.parametrize(
    ("asked", "found"),
    [
        ("anomaly", ["lib.kepler.mean_anomaly", "lib.kepler.true_anomaly"]),
        ("kepler.Anomaly", ["lib.kepler.mean_anomaly", "lib.kepler.true_anomaly"]),
        ("perod", ["lib.kepler.period", "lib.moon.period"]),  # nothing has this in its name
        ("mean_motoin", ["lib.kepler.mean_motion"]),
        ("e", ["lib.kepler.mean_anomaly", "lib.kepler.true_anomaly", "lib.kepler.period"]),
        ("xyz", []),
        ("", []),
        ("lib.", []),
    ],
)
def test_the_names_that_a_wrong_one_can_mean(asked: str, found: list[str]) -> None:
    names = ("mean_anomaly", "true_anomaly", "period", "mean_motion")
    listed = [*(f"lib.kepler.{name}" for name in names), "lib.moon.period"]
    assert alike(asked, listed) == found
    assert alike(asked, listed, most=1) == found[:1]
