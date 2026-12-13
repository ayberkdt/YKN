"""Online bibliographic verification of DOIs (ROADMAP P1.5, provenance/01_citations.md).

This module holds the logic only and opens no connection itself: every
request goes through an injected :data:`Transport` (the production transport
is :class:`ykn.adapters.http.UrllibTransport`; tests pass a fake). It runs
only on an explicit request (``ykn refs verify --online``).

For each reference with a DOI, Crossref is asked first and DataCite second
(a DOI registered with DataCite is unknown to Crossref):

================================================  ======================
observation                                       ``bibliographic_check``
================================================  ======================
title, authors, year and DOI agree                ``confirmed``
any of them disagrees or is missing               ``conflict`` (``SE2004``;
                                                  no automatic correction)
neither service knows the DOI (404 or 410)        ``unresolved``
timeout, connection error, 403, 429, 5xx,         ``unavailable``
malformed or oversized response
================================================  ======================

``unresolved`` needs a definite "not found" from both services; if either
did not answer, the result is ``unavailable``, because the service failed,
not the identifier. Each answer (found or not found, never a failure) is
written to the cache directory with the date it was retrieved; a cached answer
younger than ``max_age_days`` is reused without a request, and the
``checked_at`` reported is the retrieval date of the answer actually used.
References without a DOI are reported as ``skipped``: arXiv and ISBN
catalogues are not queried yet. The store files are never rewritten: the
result proposes a ``bibliographic_check`` for a person to copy.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.errors import SchemaError
from ykn._core.links import is_link
from ykn.citations.store import Reference, json_depth, normalize_doi

__all__ = [
    "CROSSREF_URL",
    "DATACITE_URL",
    "DEFAULT_MAX_AGE_DAYS",
    "MAX_RESPONSE_BYTES",
    "SERVICES",
    "ExternalRecord",
    "HttpResponse",
    "ServiceUnavailable",
    "Transport",
    "VerifyResult",
    "compare",
    "parse_crossref",
    "parse_datacite",
    "service_url",
    "verify_references",
]

CROSSREF_URL: Final = "https://api.crossref.org/works/"
DATACITE_URL: Final = "https://api.datacite.org/dois/"
#: Services in the order they are asked, with the base URL of a DOI lookup.
SERVICES: Final = (("crossref", CROSSREF_URL), ("datacite", DATACITE_URL))
#: Largest response body accepted, in bytes.
MAX_RESPONSE_BYTES: Final = 2 * 1024 * 1024
#: A cached answer older than this many days is fetched again.
DEFAULT_MAX_AGE_DAYS: Final = 30
#: Version of the cache entry layout.
CACHE_SCHEMA_VERSION: Final = "1.0"

_MAX_TITLES: Final = 32
_MAX_AUTHORS: Final = 2000
_MAX_TEXT: Final = 2000
_SAFE: Final = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~/")


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """What a transport returns for a request that got an HTTP answer."""

    status: int
    body: bytes


class ServiceUnavailable(Exception):
    """The service did not answer (timeout, connection or TLS failure, size limit)."""


#: ``transport(url) -> HttpResponse``; raises :class:`ServiceUnavailable`.
Transport = Callable[[str], HttpResponse]


@dataclass(frozen=True)
class ExternalRecord:
    """The fields of an external record that are compared with a reference."""

    service: str
    doi: str
    titles: tuple[str, ...]
    authors: tuple[str, ...]
    year: int | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "doi": self.doi,
            "titles": list(self.titles),
            "authors": list(self.authors),
            "year": self.year,
        }


@dataclass(frozen=True)
class VerifyResult:
    """The verification of one reference."""

    reference_id: str
    doi: str | None
    status: str
    checked_at: str | None
    source: str | None
    service: str | None = None
    cached: bool = False
    mismatches: tuple[str, ...] = ()
    message: str = ""
    stored_status: str = "unchecked"
    external: ExternalRecord | None = field(default=None, repr=False)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "reference_id": self.reference_id,
            "doi": self.doi,
            "status": self.status,
            "stored_status": self.stored_status,
            "service": self.service,
            "cached": self.cached,
            "mismatches": list(self.mismatches),
            "message": self.message,
        }
        if self.status != "skipped":
            out["bibliographic_check"] = {
                "status": self.status,
                "checked_at": self.checked_at,
                "source": self.source,
            }
        return out


def _quote(text: str) -> str:
    return "".join(chr(b) if b in _SAFE else f"%{b:02X}" for b in text.encode("utf-8"))


def service_url(base: str, doi: str) -> str:
    """The lookup URL of ``doi`` at a service; the DOI is percent-encoded."""
    return base + _quote(doi)


def _text(value: object) -> str:
    if not isinstance(value, str) or len(value) > _MAX_TEXT:
        raise ValueError("a text field is missing, not a string or too long")
    return value


def _year(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}", value):
        return int(value)
    return None


def _document(body: bytes) -> dict[str, Any]:
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("response is larger than the limit")
    document = loads_strict(body.decode("utf-8"))
    if json_depth(document) > 64:
        raise ValueError("response nests too deeply")
    if not isinstance(document, dict):
        raise ValueError("response is not a JSON object")
    return document


def parse_crossref(body: bytes) -> ExternalRecord:
    """Read a Crossref ``/works/{doi}`` answer; ``ValueError`` if malformed."""
    message = _document(body).get("message")
    if not isinstance(message, dict):
        raise ValueError("no 'message' object")
    titles_raw = message.get("title", [])
    subtitles = message.get("subtitle", [])
    if not isinstance(titles_raw, list) or not isinstance(subtitles, list):
        raise ValueError("title or subtitle is not a list")
    titles = [_text(t) for t in titles_raw[:_MAX_TITLES]]
    titles += [f"{t}: {_text(s)}" for t in titles for s in subtitles[:_MAX_TITLES]]
    authors_raw = message.get("author", [])
    if not isinstance(authors_raw, list) or len(authors_raw) > _MAX_AUTHORS:
        raise ValueError("author is not a list or too long")
    authors = []
    for author in authors_raw:
        if not isinstance(author, dict):
            raise ValueError("an author is not an object")
        name = author.get("family", author.get("name", ""))
        authors.append(_text(name))
    year = None
    for key in ("issued", "published-print", "published-online", "published", "created"):
        part = message.get(key)
        if isinstance(part, dict):
            parts = part.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                year = _year(parts[0][0])
                if year is not None:
                    break
    return ExternalRecord(
        "crossref", _text(message.get("DOI")), tuple(titles), tuple(authors), year
    )


def parse_datacite(body: bytes) -> ExternalRecord:
    """Read a DataCite ``/dois/{doi}`` answer; ``ValueError`` if malformed."""
    data = _document(body).get("data")
    attributes = data.get("attributes") if isinstance(data, dict) else None
    if not isinstance(attributes, dict):
        raise ValueError("no 'data.attributes' object")
    titles_raw = attributes.get("titles", [])
    creators = attributes.get("creators", [])
    if not isinstance(titles_raw, list) or not isinstance(creators, list):
        raise ValueError("titles or creators is not a list")
    if len(creators) > _MAX_AUTHORS:
        raise ValueError("too many creators")
    titles = []
    for entry in titles_raw[:_MAX_TITLES]:
        if not isinstance(entry, dict):
            raise ValueError("a title is not an object")
        titles.append(_text(entry.get("title")))
    authors = []
    for creator in creators:
        if not isinstance(creator, dict):
            raise ValueError("a creator is not an object")
        authors.append(_text(creator.get("familyName", creator.get("name", ""))))
    year = _year(attributes.get("publicationYear"))
    return ExternalRecord(
        "datacite", _text(attributes.get("doi")), tuple(titles), tuple(authors), year
    )


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", plain).split())


def _author_matches(recorded: str, external: str) -> bool:
    want = _norm(external).split()
    have = _norm(recorded).split()
    if not want:
        return False
    return any(have[i : i + len(want)] == want for i in range(len(have) - len(want) + 1))


def compare(ref: Reference, ext: ExternalRecord) -> list[str]:
    """The fields on which ``ref`` and ``ext`` disagree; empty means confirmed.

    Titles are compared after Unicode compatibility folding, case folding and
    removal of punctuation (the external title, or title and subtitle, must
    equal the recorded one); authors in order, the external family name (or
    the literal name of an organisation) appearing as whole words in the
    recorded author string; years and DOIs exactly (DOIs case-insensitively).
    A field that the external record lacks cannot be confirmed and is a
    mismatch.
    """
    found = []
    if _norm(ref.title) not in {_norm(t) for t in ext.titles}:
        found.append(f"title: {ext.service} has {list(ext.titles[:2])}")
    if len(ref.authors) != len(ext.authors) or not all(
        _author_matches(r, e) for r, e in zip(ref.authors, ext.authors, strict=True)
    ):
        found.append(f"authors: {ext.service} has {list(ext.authors[:5])}")
    if ref.year is None or ext.year is None or ref.year != ext.year:
        found.append(f"year: record {ref.year}, {ext.service} {ext.year}")
    if ref.doi is None or normalize_doi(ext.doi) != normalize_doi(ref.doi):
        found.append(f"doi: {ext.service} has {ext.doi!r}")
    return found


# --- dated cache ---------------------------------------------------------------------


def _cache_file(cache_dir: Path, service: str, doi: str) -> Path:
    key = hashlib.sha256(f"{service}:{normalize_doi(doi)}".encode()).hexdigest()[:32]
    return cache_dir / f"{service}-{key}.json"


def _record_from(entry: Mapping[str, Any], service: str) -> ExternalRecord | None:
    record = entry.get("record")
    if record is None:
        return None
    if not isinstance(record, dict):
        raise ValueError("record is not an object")
    titles, authors = record.get("titles"), record.get("authors")
    if not isinstance(titles, list) or not isinstance(authors, list):
        raise ValueError("titles or authors is not a list")
    year = record.get("year")
    if year is not None and _year(year) is None:
        raise ValueError("year is malformed")
    return ExternalRecord(
        service,
        _text(record.get("doi")),
        tuple(_text(t) for t in titles),
        tuple(_text(a) for a in authors),
        year,
    )


def _read_cache(
    path: Path, service: str, doi: str, today: date, max_age_days: int
) -> tuple[str, ExternalRecord | None, str] | None:
    """A fresh cached answer ``(found | not_found, record, retrieved_at)``, or ``None``."""
    try:
        if is_link(path) or not path.is_file() or path.stat().st_size > MAX_RESPONSE_BYTES:
            return None
        entry = loads_strict(path.read_bytes().decode("utf-8"))
        if not isinstance(entry, dict) or entry.get("schema_version") != CACHE_SCHEMA_VERSION:
            return None
        if entry.get("service") != service or entry.get("doi") != normalize_doi(doi):
            return None
        retrieved = date.fromisoformat(_text(entry.get("retrieved_at")))
        answer = entry.get("answer")
        if answer not in ("found", "not_found"):
            return None
        record = _record_from(entry, service)
        if (answer == "found") != (record is not None):
            return None
    except (OSError, UnicodeDecodeError, JSONDecodeError, SchemaError, ValueError, TypeError):
        return None  # an unreadable or malformed entry is fetched again
    age = (today - retrieved).days
    if not 0 <= age <= max_age_days:
        return None
    return answer, record, retrieved.isoformat()


def _write_cache(
    path: Path,
    service: str,
    doi: str,
    url: str,
    today: date,
    answer: str,
    record: ExternalRecord | None,
) -> None:
    entry = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "service": service,
        "doi": normalize_doi(doi),
        "url": url,
        "retrieved_at": today.isoformat(),
        "answer": answer,
        "record": None if record is None else record.as_dict(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(entry, sort_keys=True, ensure_ascii=False, indent=1) + "\n", "utf-8")
    os.replace(tmp, path)  # atomic: a reader never sees a half-written entry


# --- lookup -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Answer:
    answer: str  # found | not_found | unavailable
    record: ExternalRecord | None
    retrieved_at: str
    cached: bool
    url: str
    message: str = ""


def _lookup(
    service: str,
    base: str,
    doi: str,
    transport: Transport,
    cache_dir: Path,
    today: date,
    max_age_days: int,
) -> _Answer:
    url = service_url(base, doi)
    path = _cache_file(cache_dir, service, doi)
    cached = _read_cache(path, service, doi, today, max_age_days)
    if cached is not None:
        return _Answer(cached[0], cached[1], cached[2], True, url)
    stamp = today.isoformat()
    try:
        response = transport(url)
    except (ServiceUnavailable, OSError) as exc:
        return _Answer("unavailable", None, stamp, False, url, f"{service}: {exc}")
    if response.status in (404, 410):
        _write_cache(path, service, doi, url, today, "not_found", None)
        return _Answer("not_found", None, stamp, False, url, f"{service}: HTTP {response.status}")
    if response.status != 200:
        return _Answer("unavailable", None, stamp, False, url, f"{service}: HTTP {response.status}")
    parse = parse_crossref if service == "crossref" else parse_datacite
    try:
        record = parse(response.body)
    except (ValueError, UnicodeDecodeError, SchemaError) as exc:
        return _Answer(
            "unavailable", None, stamp, False, url, f"{service}: malformed response ({exc})"
        )
    _write_cache(path, service, doi, url, today, "found", record)
    return _Answer("found", record, stamp, False, url)


def _source(url: str) -> str:
    return url.removeprefix("https://")[:200]


def verify_reference(
    ref: Reference,
    transport: Transport,
    cache_dir: Path,
    *,
    today: date,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> VerifyResult:
    """Verify one reference; see the module docstring for the outcomes."""
    stored = ref.bibliographic_check.status
    if ref.doi is None:
        return VerifyResult(
            ref.reference_id,
            None,
            "skipped",
            None,
            None,
            message="no DOI; arXiv and ISBN catalogues are not queried yet",
            stored_status=stored,
        )
    answers: list[_Answer] = []
    for service, base in SERVICES:
        answer = _lookup(service, base, ref.doi, transport, cache_dir, today, max_age_days)
        answers.append(answer)
        if answer.answer == "found":
            assert answer.record is not None
            mismatches = compare(ref, answer.record)
            return VerifyResult(
                ref.reference_id,
                ref.doi,
                "conflict" if mismatches else "confirmed",
                answer.retrieved_at,
                _source(answer.url),
                service,
                answer.cached,
                tuple(mismatches),
                stored_status=stored,
                external=answer.record,
            )
    last = answers[-1]
    if all(a.answer == "not_found" for a in answers):
        status, message = "unresolved", "neither Crossref nor DataCite knows this DOI"
    else:
        status = "unavailable"
        message = "; ".join(a.message for a in answers if a.answer == "unavailable")
    return VerifyResult(
        ref.reference_id,
        ref.doi,
        status,
        last.retrieved_at,
        _source(answers[0].url),
        None,
        all(a.cached for a in answers),
        (),
        message,
        stored,
    )


def verify_references(
    references: Iterable[Reference],
    transport: Transport,
    cache_dir: Path,
    *,
    today: date,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> list[VerifyResult]:
    """Verify every reference in ``reference_id`` order."""
    ordered = sorted(references, key=lambda r: r.reference_id)
    return [
        verify_reference(r, transport, cache_dir, today=today, max_age_days=max_age_days)
        for r in ordered
    ]
