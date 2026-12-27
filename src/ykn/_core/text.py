"""Text of an audited project on its way to a reader (threat T17, SSS-SEC-004).

Claims, file names and titles come from the project under audit, and a terminal obeys the
control characters in them: an escape sequence in a claim could erase the word
``unsupported`` on the screen and write another one. Here such a character is shown instead.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from typing import Final

__all__ = ["alike", "in_words", "visible", "visible_json"]

#: What a terminal obeys: the control characters, except the tab and the end of a line, and
#: the characters that turn the direction of writing. And what no file can hold as text: the
#: halves of a surrogate pair (also the bytes of a file name that is not UTF-8) and U+FFFE,
#: U+FFFF.
_HIDDEN: Final = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff\ufffe\uffff]"
    "|\r(?!\n)"
)


def visible(text: str) -> str:
    """``text`` with a Python escape in the place of each character a reader would not see."""
    return _HIDDEN.sub(lambda found: ascii(found[0])[1:-1], text)


def visible_json(text: str) -> str:
    """The same for a JSON document: its strings keep their value, now written as an escape."""
    return _HIDDEN.sub(lambda found: f"\\u{ord(found[0]):04x}", text)


def in_words(names: Sequence[str], last: str = "and") -> str:
    """``a``, ``a and b``, ``a, b and c``."""
    return f" {last} ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def alike(asked: str, names: Sequence[str], most: int = 3) -> list[str]:
    """The dotted ``names`` that somebody who wrote ``asked`` can have meant, by their last part.

    Those that differ in capitals only come first, then those that have the text in them; without
    any, those that are spelled much like it.
    """
    wanted = asked.rpartition(".")[2].lower()
    last = {name: name.rpartition(".")[2].lower() for name in names}
    found = [name for name, end in last.items() if wanted and wanted in end]
    found.sort(key=lambda name: last[name] != wanted)
    if not found:
        near = difflib.get_close_matches(wanted, dict.fromkeys(last.values()), n=most, cutoff=0.6)
        found = [name for end in near for name in names if last[name] == end]
    return found[:most]
