"""The local reference store: ``Reference`` records read from JSON files.

A reference file is a JSON array of records of ``schemas/reference.schema.json``
(the ``references`` key of ``[tool.ykn]`` lists the files). Reading never
touches the network and never executes anything: it reads bytes and calls
:func:`ykn._core.canonical.loads_strict`.

Validation is written by hand, so that the runtime needs no ``jsonschema``
(architecture/01_repository.md); ``tests/unit/test_reference_store.py`` checks
that it accepts and rejects the same records as the schema. It is stricter
than ``jsonschema`` in three documented places only:

* patterns are applied with :func:`re.fullmatch`, so a trailing newline never
  matches (Python's ``$`` in ``re.search`` accepts one);
* ``year`` must be a JSON integer; ``2016.0`` is refused because hashed
  records carry no floats (ADR-0004);
* ``checked_at`` must be a real ``YYYY-MM-DD`` date (the schema's ``format``
  is not asserted by ``jsonschema`` by default).

Diagnostics (architecture/03_data_model.md):

* ``SE1001`` a file or record does not conform (also: file not found);
* ``SE1002`` duplicate JSON key or nonfinite number;
* ``SE1003`` size, depth, count limit or a symbolic link (SSS-SEC-004);
* ``SE2005`` the same ``reference_id`` or alias defined again with identical
  content (a duplicate);
* ``SE2006`` the same ``reference_id`` or alias with different content, an
  alias that names another record, or one DOI, arXiv id or ISBN under two
  ``reference_id`` values (a conflict). Editions and errata are separate
  records with their own identifiers and are never merged.

The first definition of a ``reference_id`` is kept; later ones only produce
diagnostics.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn._core.config import project_path
from ykn._core.diagnostics import Diagnostic, sort_diagnostics
from ykn._core.enums import BibliographicCheck
from ykn._core.errors import SchemaError
from ykn._core.identifiers import PATTERNS, IdKind, is_valid, misfit
from ykn._core.links import is_link

__all__ = [
    "MAX_JSON_DEPTH",
    "MAX_REFERENCES",
    "MAX_REFERENCE_FILE_BYTES",
    "REFERENCE_KINDS",
    "BibCheck",
    "Reference",
    "ReferenceStore",
    "json_depth",
    "load_references",
    "normalize_doi",
    "read_json_file",
    "validate_reference",
]

#: Largest reference file read, in bytes.
MAX_REFERENCE_FILE_BYTES: Final = 4 * 1024 * 1024
#: Most records in all reference files together.
MAX_REFERENCES: Final = 10_000
#: Deepest nesting of arrays and objects accepted in an input JSON file.
MAX_JSON_DEPTH: Final = 32

#: ``kind`` values of ``schemas/reference.schema.json``.
REFERENCE_KINDS: Final = frozenset(
    {"article", "book", "standard", "software", "dataset", "thesis", "report", "other"}
)

_FIELDS: Final = frozenset(
    {
        "schema_version",
        "reference_id",
        "aliases",
        "kind",
        "title",
        "authors",
        "year",
        "edition",
        "identifiers",
        "license",
        "bibliographic_check",
    }
)
_REQUIRED: Final = (
    "schema_version",
    "reference_id",
    "kind",
    "title",
    "authors",
    "year",
    "identifiers",
    "bibliographic_check",
)
_DOI: Final = re.compile(r"^10\.[0-9]{4,9}/\S+$")
_ISBN: Final = re.compile(r"^[0-9Xx-]{10,17}$")
_DATE: Final = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DOI_PREFIXES: Final = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
    "doi:",
)
_STATUSES: Final = frozenset(s.value for s in BibliographicCheck)


def normalize_doi(text: str) -> str:
    """The comparison form of a DOI: resolver prefix removed, case folded.

    provenance/01_citations.md: DOIs are compared without the
    ``https://doi.org/`` prefix and without regard to case.
    """
    value = text.strip()
    lowered = value.lower()
    for prefix in _DOI_PREFIXES:
        if lowered.startswith(prefix):
            value = value[len(prefix) :]
            break
    return value.casefold()


@dataclass(frozen=True, slots=True)
class BibCheck:
    """The stored ``bibliographic_check`` of a reference."""

    status: str
    checked_at: str | None
    source: str | None


@dataclass(frozen=True)
class Reference:
    """One validated reference record and where it was read."""

    reference_id: str
    kind: str
    title: str
    authors: tuple[str, ...]
    year: int | None
    identifiers: Mapping[str, str]
    bibliographic_check: BibCheck
    aliases: tuple[str, ...] = ()
    edition: str | None = None
    license: str | None = None
    path: str = ""
    #: ``sha256:`` digest of the record's canonical JSON (SE-CJ1).
    digest: str = ""
    record: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @property
    def doi(self) -> str | None:
        return self.identifiers.get("doi")

    def identifier_keys(self) -> list[tuple[str, str]]:
        """The identifiers in comparison form: ``(scheme, value)`` pairs."""
        keys = []
        if "doi" in self.identifiers:
            keys.append(("doi", normalize_doi(self.identifiers["doi"])))
        if "arxiv" in self.identifiers:
            arxiv = self.identifiers["arxiv"].strip().casefold()
            keys.append(("arxiv", arxiv.removeprefix("arxiv:")))
        if "isbn" in self.identifiers:
            keys.append(("isbn", normalize_isbn(self.identifiers["isbn"])))
        return keys


def normalize_isbn(value: str) -> str:
    """Comparison form of an ISBN: hyphens dropped, ISBN-10 written as ISBN-13.

    A valid ISBN-10 becomes the ISBN-13 of the same book (prefix ``978``, new
    check digit). A value whose check digit does not verify is compared as
    written (upper case, no hyphens): it is never converted, so a typo cannot
    be merged with another book.
    """
    plain = value.replace("-", "").upper()
    if len(plain) == 10 and re.fullmatch(r"[0-9]{9}[0-9X]", plain):
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(plain))
        if total % 11 == 0:
            body = "978" + plain[:9]
            check = (
                10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(body)) % 10
            ) % 10
            return body + str(check)
    return plain


def _string(value: object, *, min_len: int = 0, max_len: int) -> bool:
    return isinstance(value, str) and min_len <= len(value) <= max_len


def _string_or_null(value: object, *, max_len: int) -> bool:
    return value is None or _string(value, max_len=max_len)


def _valid_date(value: object) -> bool:
    if not isinstance(value, str) or _DATE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_identifiers(value: object, problems: list[str]) -> None:
    if not isinstance(value, dict):
        problems.append("identifiers must be an object")
        return
    extra = sorted(set(value) - {"doi", "arxiv", "isbn", "url"})
    if extra:
        problems.append(f"identifiers has unknown field(s) {extra}")
    doi = value.get("doi")
    if "doi" in value and not (_string(doi, max_len=200) and _DOI.fullmatch(str(doi))):
        problems.append("identifiers.doi must look like 10.NNNN/suffix (at most 200 characters)")
    if "arxiv" in value and not _string(value["arxiv"], max_len=40):
        problems.append("identifiers.arxiv must be a string of at most 40 characters")
    isbn = value.get("isbn")
    if "isbn" in value and not (isinstance(isbn, str) and _ISBN.fullmatch(isbn)):
        problems.append("identifiers.isbn must be 10 to 17 digits, X or hyphens")
    url = value.get("url")
    if "url" in value and not (_string(url, max_len=500) and str(url).startswith("https://")):
        problems.append("identifiers.url must be an https:// URL of at most 500 characters")


def _check_bibliographic(value: object, problems: list[str]) -> None:
    if not isinstance(value, dict):
        problems.append("bibliographic_check must be an object")
        return
    extra = sorted(set(value) - {"status", "checked_at", "source"})
    if extra:
        problems.append(f"bibliographic_check has unknown field(s) {extra}")
    missing = [k for k in ("status", "checked_at", "source") if k not in value]
    if missing:
        problems.append(f"bibliographic_check is missing {missing}")
    status = value.get("status")
    if "status" in value and status not in _STATUSES:
        problems.append(f"bibliographic_check.status {status!r} is not one of {sorted(_STATUSES)}")
    checked_at = value.get("checked_at")
    if "checked_at" in value and not (checked_at is None or _valid_date(checked_at)):
        problems.append("bibliographic_check.checked_at must be a YYYY-MM-DD date or null")
    if "source" in value and not _string_or_null(value["source"], max_len=200):
        problems.append("bibliographic_check.source must be a string of at most 200 characters")
    if status in ("confirmed", "conflict") and not (
        isinstance(checked_at, str) and isinstance(value.get("source"), str)
    ):
        problems.append(f"a {status} check needs checked_at and source")


def validate_reference(record: object) -> list[str]:
    """Return every way ``record`` violates the reference schema; empty if valid."""
    if not isinstance(record, dict):
        return [f"a reference is a JSON object, not {type(record).__name__}"]
    problems: list[str] = []
    extra = sorted(set(record) - _FIELDS)
    if extra:
        problems.append(f"unknown field(s) {extra}")
    missing = [k for k in _REQUIRED if k not in record]
    if missing:
        problems.append(f"missing field(s) {missing}")
    if "schema_version" in record and record["schema_version"] != "1.0":
        problems.append(f"schema_version must be '1.0', not {record['schema_version']!r}")
    rid = record.get("reference_id")
    if "reference_id" in record and not (
        _string(rid, max_len=80) and is_valid(IdKind.REFERENCE_ID, rid)
    ):
        said = misfit(rid, PATTERNS[IdKind.REFERENCE_ID])
        problems.append(f"reference_id {said}, at most 80 characters")
    if "aliases" in record:
        aliases = record["aliases"]
        if not (
            isinstance(aliases, list)
            and len(aliases) <= 16
            and all(_string(a, max_len=80) for a in aliases)
        ):
            problems.append("aliases must be at most 16 strings of at most 80 characters")
    if "kind" in record and record["kind"] not in REFERENCE_KINDS:
        problems.append(f"kind {record['kind']!r} is not one of {sorted(REFERENCE_KINDS)}")
    if "title" in record and not _string(record["title"], min_len=1, max_len=500):
        problems.append("title must be a string of 1 to 500 characters")
    if "authors" in record:
        authors = record["authors"]
        if not (
            isinstance(authors, list)
            and len(authors) <= 200
            and all(_string(a, min_len=1, max_len=200) for a in authors)
        ):
            problems.append("authors must be at most 200 strings of 1 to 200 characters")
    if "year" in record:
        year = record["year"]
        ok = year is None or (
            isinstance(year, int) and not isinstance(year, bool) and 1500 <= year <= 2100
        )
        if not ok:
            problems.append("year must be an integer from 1500 to 2100, or null")
    if "edition" in record and not _string_or_null(record["edition"], max_len=80):
        problems.append("edition must be a string of at most 80 characters, or null")
    if "license" in record and not _string_or_null(record["license"], max_len=80):
        problems.append("license must be a string of at most 80 characters, or null")
    if "identifiers" in record:
        _check_identifiers(record["identifiers"], problems)
    if "bibliographic_check" in record:
        _check_bibliographic(record["bibliographic_check"], problems)
    return problems


def _build(record: dict[str, Any], path: str) -> Reference:
    check = record["bibliographic_check"]
    return Reference(
        reference_id=record["reference_id"],
        kind=record["kind"],
        title=record["title"],
        authors=tuple(record["authors"]),
        year=record["year"],
        identifiers=dict(record["identifiers"]),
        bibliographic_check=BibCheck(check["status"], check["checked_at"], check["source"]),
        aliases=tuple(record.get("aliases", ())),
        edition=record.get("edition"),
        license=record.get("license"),
        path=path,
        digest=digest(record),
        record=record,
    )


def json_depth(value: object) -> int:
    """Nesting depth of arrays and objects (a scalar has depth 0), without recursion."""
    deepest = 0
    stack: list[tuple[object, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, dict):
            deepest = max(deepest, depth + 1)
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            deepest = max(deepest, depth + 1)
            stack.extend((child, depth + 1) for child in item)
    return deepest


def read_json_file(
    root: Path, rel: str, max_bytes: int, found: list[Diagnostic]
) -> tuple[object, bool]:
    """Read one JSON input file of the project under the input limits.

    Returns ``(document, io_failed)``; the document is ``None`` when a
    diagnostic was added to ``found``. ``io_failed`` is true only when the
    file exists but could not be read.
    """

    def bad(code: str, message: str) -> tuple[object, bool]:
        found.append(Diagnostic(code, "error", rel, None, message))
        return None, False

    path = project_path(root, rel)
    if is_link(path):
        return bad("SE1003", "symbolic link is not followed")
    if not path.exists():
        return bad("SE1001", "file not found")
    if not path.is_file():
        return bad("SE1001", "not a regular file")
    try:
        if path.stat().st_size > max_bytes:
            return bad("SE1003", f"file is larger than {max_bytes} bytes")
        data = path.read_bytes()
    except OSError as exc:
        found.append(Diagnostic("SE1001", "error", rel, None, f"cannot read: {exc.strerror}"))
        return None, True
    try:
        document = loads_strict(data.decode("utf-8"))
    except UnicodeDecodeError:
        return bad("SE1001", "file is not UTF-8")
    except JSONDecodeError as exc:
        return bad("SE1001", f"not valid JSON: {exc.msg} (line {exc.lineno})")
    except SchemaError as exc:
        return bad(exc.code, exc.message)
    except RecursionError:
        return bad("SE1003", "JSON nests too deeply")
    if json_depth(document) > MAX_JSON_DEPTH:
        return bad("SE1003", f"JSON nests deeper than {MAX_JSON_DEPTH} levels")
    return document, False


@dataclass(frozen=True)
class ReferenceStore:
    """Every reference read from the store files, and what was found reading them."""

    references: Mapping[str, Reference]
    aliases: Mapping[str, str]
    files: tuple[str, ...]
    diagnostics: tuple[Diagnostic, ...]
    io_failed: bool

    def __contains__(self, reference_id: object) -> bool:
        return reference_id in self.references

    def resolve(self, key: str) -> Reference | None:
        """The reference named by a ``reference_id`` or an alias, or ``None``."""
        if key in self.references:
            return self.references[key]
        target = self.aliases.get(key)
        return None if target is None else self.references[target]


def _cross_checks(
    records: Sequence[Reference],
) -> tuple[dict[str, Reference], dict[str, str], list[Diagnostic]]:
    found: list[Diagnostic] = []
    kept: dict[str, Reference] = {}

    def report(code: str, ref: Reference, message: str) -> None:
        found.append(Diagnostic(code, "error", ref.path, ref.reference_id, message))

    for ref in records:
        first = kept.get(ref.reference_id)
        if first is None:
            kept[ref.reference_id] = ref
        elif first.digest == ref.digest:
            report("SE2005", ref, f"defined again with identical content (first in {first.path})")
        else:
            report("SE2006", ref, f"defined again with different content (first in {first.path})")
    aliases: dict[str, str] = {}
    for ref in kept.values():
        seen: set[str] = set()
        for alias in ref.aliases:
            if alias in seen:
                report("SE2005", ref, f"alias {alias!r} listed twice")
                continue
            seen.add(alias)
            if alias in kept and alias != ref.reference_id:
                report("SE2006", ref, f"alias {alias!r} is the reference_id of another record")
            elif alias in aliases and aliases[alias] != ref.reference_id:
                report("SE2006", ref, f"alias {alias!r} also names {aliases[alias]}")
            else:
                aliases.setdefault(alias, ref.reference_id)
    owners: dict[tuple[str, str], str] = {}
    for ref in kept.values():
        for key in ref.identifier_keys():
            other = owners.setdefault(key, ref.reference_id)
            if other != ref.reference_id:
                report("SE2006", ref, f"{key[0]} {key[1]!r} is also the identifier of {other}")
    return kept, aliases, found


def load_references(root: Path, files: Iterable[str]) -> ReferenceStore:
    """Read and check every reference file; never raises on file content.

    A configured path that leaves the project raises
    :class:`ykn._core.config.ConfigError` (a usage error).
    """
    found: list[Diagnostic] = []
    records: list[Reference] = []
    io_failed = False
    names = tuple(files)
    total = 0
    for rel in names:
        document, failed = read_json_file(root, rel, MAX_REFERENCE_FILE_BYTES, found)
        io_failed |= failed
        if document is None:
            continue
        if not isinstance(document, list):
            found.append(
                Diagnostic("SE1001", "error", rel, None, "a reference file is a JSON array")
            )
            continue
        for index, record in enumerate(document):
            total += 1
            if total > MAX_REFERENCES:
                found.append(
                    Diagnostic("SE1003", "error", rel, None, f"more than {MAX_REFERENCES} records")
                )
                break
            problems = validate_reference(record)
            if problems:
                rid = record.get("reference_id") if isinstance(record, dict) else None
                subject = rid if isinstance(rid, str) else f"#{index}"
                for problem in problems:
                    found.append(Diagnostic("SE1001", "error", rel, subject, problem))
                continue
            assert isinstance(record, dict)
            records.append(_build(record, rel))
    kept, aliases, cross = _cross_checks(records)
    found.extend(cross)
    return ReferenceStore(kept, aliases, names, tuple(sort_diagnostics(found)), io_failed)
