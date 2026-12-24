"""Markup that escapes by itself, for :mod:`ykn.reporting.page`.

Text of the project never becomes markup (threat T13): whatever is not :class:`Html` already is
escaped on its way in, and characters that a reader would not see are shown (T17).
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape

from ykn._core.text import visible

__all__ = ["Html", "code", "join", "page", "raw", "tag"]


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


def page(title: str, style: str, main: Html) -> str:
    """One HTML file that runs no script and loads nothing, and that forbids the browser both."""
    policy = "default-src 'none'; style-src 'unsafe-inline'"
    head = [
        Html('<meta charset="utf-8"/>'),
        Html('<meta name="viewport" content="width=device-width, initial-scale=1"/>'),
        Html(f'<meta http-equiv="Content-Security-Policy" content="{policy}"/>'),
        tag("title", title),
        Html(f"<style>{style}</style>"),
    ]
    return f"<!DOCTYPE html>\n{tag('html', tag('head', *head), tag('body', main), lang='en')}\n"
