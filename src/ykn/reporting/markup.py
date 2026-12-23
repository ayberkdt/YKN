"""Markup that escapes by itself, for :mod:`ykn.reporting.page`.

Text of the project never becomes markup (threat T13): whatever is not :class:`Html` already is
escaped on its way in, and characters that a reader would not see are shown (T17).
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape

from ykn._core.text import visible

__all__ = ["Html", "code", "join", "raw", "tag"]


class Html(str):
    """Markup made here."""


def raw(text: str) -> str:
    return text if isinstance(text, Html) else escape(visible(text), quote=False)


def join(pieces: Iterable[str], between: str = "") -> Html:
    return Html(between.join(map(raw, pieces)))


def tag(name: str, *children: str | None, **attributes: str | None) -> Html:
    """An element; what is ``None`` is left out, and ``class_`` is ``class``."""
    said = "".join(
        f' {key.rstrip("_")}="{escape(visible(value))}"'
        for key, value in attributes.items()
        if value is not None
    )
    return Html(f"<{name}{said}>{join(c for c in children if c is not None)}</{name}>")


def code(text: str) -> Html:
    return tag("code", text)
