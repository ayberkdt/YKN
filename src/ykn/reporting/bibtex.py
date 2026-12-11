"""BibTeX output of the selected references (provenance/08_interop.md, "Kaynakçada").

Only the user's selection is written: the lineage set is not a bibliography by
itself. Publications, software and data keep separate entry types; no field
is invented (a missing year or edition stays missing). Records that share a
DOI are written once, under the first ``reference_id``; their citation
locations stay in ``citations.json``. Values are written in braces with the
LaTeX special characters escaped; DOI, URL and arXiv identifiers are verbatim
fields and are left out (with a warning) if they hold a brace.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

__all__ = ["ENTRY_TYPES", "escape", "to_bibtex"]

#: Reference kind -> BibTeX/BibLaTeX entry type.
ENTRY_TYPES: Final[Mapping[str, str]] = {
    "article": "article",
    "book": "book",
    "software": "software",
    "dataset": "dataset",
    "thesis": "thesis",
    "report": "report",
    "standard": "misc",
    "other": "misc",
}

_SPECIAL: Final[Mapping[str, str]] = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape(text: str) -> str:
    """``text`` with LaTeX special characters escaped and line breaks folded."""
    folded = " ".join(text.split())
    return "".join(_SPECIAL.get(ch, ch) for ch in folded)


def _author(name: str) -> str:
    value = escape(name)
    # "and" inside one name would split it; braces keep it one name.
    return "{" + value + "}" if " and " in f" {name.lower()} " else value


def to_bibtex(
    references: Iterable[Mapping[str, Any]],
    *,
    generator: str,
    selection: str,
) -> tuple[str, list[str]]:
    """The ``references.bib`` text and the warnings (duplicate DOIs, dropped fields)."""
    warnings: list[str] = []
    chosen = sorted(
        (r for r in references if r.get("selected")), key=lambda r: str(r["reference_id"])
    )
    seen_doi: dict[str, str] = {}
    entries: list[str] = []
    for ref in chosen:
        rid = str(ref["reference_id"])
        identifiers = ref.get("identifiers") or {}
        doi = identifiers.get("doi")
        if isinstance(doi, str):
            key = doi.strip().casefold().removeprefix("https://doi.org/")
            if key in seen_doi:
                warnings.append(f"{rid} shares DOI {doi} with {seen_doi[key]}; written once")
                continue
            seen_doi[key] = rid
        fields: list[tuple[str, str]] = []
        authors = [a for a in ref.get("authors", []) if isinstance(a, str)]
        if authors:
            fields.append(("author", " and ".join(_author(a) for a in authors)))
        fields.append(("title", escape(str(ref.get("title", "")))))
        if isinstance(ref.get("year"), int):
            fields.append(("year", str(ref["year"])))
        if isinstance(ref.get("edition"), str):
            fields.append(("edition", escape(ref["edition"])))
        if isinstance(identifiers.get("isbn"), str):
            fields.append(("isbn", escape(identifiers["isbn"])))
        for name, value in (
            ("doi", identifiers.get("doi")),
            ("url", identifiers.get("url")),
            ("eprint", identifiers.get("arxiv")),
        ):
            if not isinstance(value, str):
                continue
            if "{" in value or "}" in value:
                warnings.append(f"{rid}: {name} holds a brace and was left out")
                continue
            fields.append((name, value))
            if name == "eprint":
                fields.append(("archiveprefix", "arXiv"))
        kind = ENTRY_TYPES.get(str(ref.get("kind")), "misc")
        body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)
        entries.append(f"@{kind}{{{rid},\n{body}\n}}\n")
    header = (
        f"% references.bib written by {generator}\n"
        f"% selection: {selection}; {len(entries)} entr{'y' if len(entries) == 1 else 'ies'}\n"
        "% the lineage set is not a bibliography by itself; the user chose these records\n"
    )
    return header + ("\n" if entries else "") + "\n".join(entries), warnings
