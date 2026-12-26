"""What is shown, for the places where nobody reads a terminal (ADR-0053).

:func:`markdown` is the page that GitHub shows for a run, :func:`remarks` are the notes
beside the lines of a change, and :func:`badge` is the small picture for a README. All of them
say what ``ykn test`` says (:mod:`ykn.reporting.progress`) and decide nothing.

Text of the project goes into them: it is escaped, so that a proposition is no markup, no
workflow command and no part of a picture.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, Final

from ykn._core.text import visible
from ykn.reporting.progress import Row, grouped
from ykn.reporting.wording import NO_BREAK

__all__ = ["badge", "badge_picture", "counted", "markdown", "plain_text", "remarks"]

#: Most claims that one group of the page lists, and most remarks on a change.
MOST_LISTED: Final = 50
MOST_REMARKS: Final = 20  # GitHub shows ten of a kind for a step

_SPECIAL: Final = re.compile(r"([\\`*_\[\]|~])")
_COLORS: Final = {"fails": "#c0392b", "asks": "#c0392b", "hole": "#b7791f", "shown": "#2e7d32"}


def plain_text(text: object) -> str:
    """One line; the spaces that only keep numbers together on a page are taken out."""
    said = str(text).replace("\N{NARROW NO-BREAK SPACE}", "").replace(NO_BREAK, " ")
    return visible(" ".join(said.split()))


def _escaped(text: object) -> str:
    """Text inside a line of Markdown, where only these signs mean something."""
    return _SPECIAL.sub(r"\\\1", html.escape(plain_text(text), quote=False))


def _code(text: object) -> str:
    """Text between backticks, with a fence longer than any inside it."""
    inside = plain_text(text)
    longest = max((len(run) for run in re.findall(r"`+", inside)), default=0)
    fence = "`" * (longest + 1)
    space = " " if inside.startswith("`") or inside.endswith("`") else ""
    return f"{fence}{space}{inside}{space}{fence}"


def counted(rows: Sequence[Row]) -> str:
    """``12 shown, 1 not yet``, the worst first when something speaks against a claim."""
    marks = Counter(row.mark for row in rows)
    against = marks["fails"] + marks["asks"]
    said = [f"{against} contradicted" if marks["fails"] == against else f"{against} in question"]
    said = said if against else []
    said += [f"{marks['shown']} shown"] if marks["shown"] or not rows else []
    said += [f"{marks['hole']} not yet"] if marks["hole"] else []
    return ", ".join(said)


def markdown(rows: Sequence[Row], title: str = "What is shown") -> str:
    """The claims as a page of Markdown, those with something against them first."""
    lines = [f"## {title}", "", f"{counted(rows).capitalize()}." if rows else "No claim yet."]
    for heading, listed in reversed(grouped(rows)):
        lines += ["", f"### {heading}", ""]
        for row in listed[:MOST_LISTED]:
            lines.append(f"- **{_escaped(row.claim['proposition'])}**  ")
            lines.append(f"  {_escaped(row.sentence)} {_code(row.claim_id)}")
            if row.then is not None:
                lines.append(f"  <br>Next: {_escaped(row.then)}")
        if len(listed) > MOST_LISTED:
            lines.append(f"- and {len(listed) - MOST_LISTED} more")
    lines += [
        "",
        "<sub>Shown means: for the cases that are named, by the tests of this project. "
        "It does not mean true.</sub>",
        "",
    ]
    return "\n".join(lines)


def _property(text: str) -> str:
    for sign, code in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        text = text.replace(sign, code)
    return text


def _message(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def remarks(rows: Sequence[Row], places: Mapping[str, str], root: str = "") -> list[str]:
    """Workflow commands of GitHub: a remark where the function of a claim is defined.

    ``places`` has ``path:line`` for each method id, ``root`` where the project lies in the
    repository. A claim that something speaks against is an error, one that is not shown yet a
    notice; what is shown gets no remark.
    """
    out = []
    order = {"fails": 0, "asks": 1, "hole": 2}
    for row in sorted((r for r in rows if r.mark in order), key=lambda r: order[r.mark]):
        path, _, line = places.get(row.claim_id.partition("#")[0], "").rpartition(":")
        where = f" file={_property(f'{root}{path}')},line={line}" if path and line.isdigit() else ""
        kind = "notice" if row.mark == "hole" else "error"
        title = f"title={_property(plain_text(row.claim['proposition'])[:120])}"
        said = " ".join(
            [plain_text(row.sentence), *([f"Next: {plain_text(row.then)}"] if row.then else [])]
        )
        out.append(f"::{kind}{where + ',' if where else ' '}{title}::{_message(said)}")
    return out[:MOST_REMARKS]


def badge(rows: Sequence[Row]) -> dict[str, Any]:
    """The badge as the endpoint format of shields.io."""
    worst = next(
        (m for m in ("fails", "asks", "hole", "shown") if any(r.mark == m for r in rows)), ""
    )
    color = _COLORS.get(worst, "#6b7280").removeprefix("#")
    return {
        "schemaVersion": 1,
        "label": "claims",
        "message": counted(rows) if rows else "none yet",
        "color": color,
        "isError": worst == "fails",
    }


def badge_picture(rows: Sequence[Row]) -> str:
    """The badge as an SVG that needs nothing else."""
    made = badge(rows)
    label, message = str(made["label"]), str(made["message"])
    left, right = (round(len(text) * 6.6 + 14) for text in (label, message))
    said = html.escape(f"{label}: {message}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{left + right}" height="20" role="img" '
        f'aria-label="{said}"><title>{said}</title>'
        f'<rect width="{left + right}" height="20" rx="3" fill="#374151"/>'
        f'<path d="M{left} 0h{right - 3}a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H{left}z" '
        f'fill="#{made["color"]}"/>'
        '<g fill="#fff" font-family="Verdana,DejaVu Sans,Geneva,sans-serif" font-size="11" '
        'text-anchor="middle">'
        f'<text x="{left / 2:g}" y="14" textLength="{left - 14}">{html.escape(label)}</text>'
        f'<text x="{left + right / 2:g}" y="14" textLength="{right - 14}">'
        f"{html.escape(message)}</text></g></svg>\n"
    )
