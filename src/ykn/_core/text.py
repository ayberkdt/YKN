"""Text of an audited project on its way to a reader (threat T17, SSS-SEC-004).

Claims, file names and titles come from the project under audit, and a terminal obeys the
control characters in them: an escape sequence in a claim could erase the word
``unsupported`` on the screen and write another one. Here such a character is shown instead.
"""

from __future__ import annotations

import re
from typing import Final

__all__ = ["visible", "visible_json"]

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
