"""Online verification logic with an injected fake transport (ROADMAP P1.5).

No test reaches the network: every answer comes from :class:`FakeTransport`.
The DOIs below are synthetic, under the 10.5555 test prefix, and the
answers are hand-written in the shape of Crossref and DataCite responses;
they describe no real publication.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from ykn.citations.store import BibCheck, Reference
from ykn.citations.verify import (
    CROSSREF_URL,
    DATACITE_URL,
    MAX_RESPONSE_BYTES,
    HttpResponse,
    ServiceUnavailable,
    compare,
    parse_crossref,
    parse_datacite,
    service_url,
    verify_reference,
    verify_references,
)

TODAY = date(2026, 12, 11)
DOI = "10.5555/ykn-test-1"


def reference(**changes: Any) -> Reference:
    fields: dict[str, Any] = {
        "reference_id": "REF-TEST-1",
        "kind": "article",
        "title": "A synthetic test record",
        "authors": ("Ada B. Example", "Test Working Group"),
        "year": 2020,
        "identifiers": {"doi": DOI},
        "bibliographic_check": BibCheck("unchecked", None, None),
        "path": "refs.json",
    }
    fields.update(changes)
    return Reference(**fields)


def crossref(**changes: Any) -> bytes:
    message: dict[str, Any] = {
        "DOI": DOI.upper(),
        "title": ["A Synthetic Test Record"],
        "author": [{"given": "Ada B.", "family": "Example"}, {"name": "Test Working Group"}],
        "issued": {"date-parts": [[2020, 5, 1]]},
    }
    message.update(changes)
    return json.dumps({"status": "ok", "message": message}).encode()


def datacite(**changes: Any) -> bytes:
    attributes: dict[str, Any] = {
        "doi": DOI,
        "titles": [{"title": "A synthetic test record"}],
        "creators": [
            {"name": "Example, Ada B.", "familyName": "Example"},
            {"name": "Test Working Group"},
        ],
        "publicationYear": 2020,
    }
    attributes.update(changes)
    return json.dumps({"data": {"id": DOI, "attributes": attributes}}).encode()


class FakeTransport:
    """Maps a URL to a response or an exception and records every request."""

    def __init__(self, answers: dict[str, HttpResponse | Exception]) -> None:
        self.answers = answers
        self.requests: list[str] = []

    def __call__(self, url: str) -> HttpResponse:
        self.requests.append(url)
        answer = self.answers.get(url, HttpResponse(404, b""))
        if isinstance(answer, Exception):
            raise answer
        return answer


CR = service_url(CROSSREF_URL, DOI)
DC = service_url(DATACITE_URL, DOI)


def run(tmp_path: Path, answers: dict[str, HttpResponse | Exception], **kw: Any) -> Any:
    transport = FakeTransport(answers)
    result = verify_reference(
        kw.pop("ref", reference()),
        transport,
        tmp_path / "cache",
        today=kw.pop("today", TODAY),
        **kw,
    )
    return result, transport


def test_matching_record_is_confirmed_with_a_dated_source(tmp_path: Path) -> None:
    result, transport = run(tmp_path, {CR: HttpResponse(200, crossref())})
    assert result.status == "confirmed"
    assert result.checked_at == "2026-12-11"
    assert result.source == "api.crossref.org/works/10.5555/ykn-test-1"
    assert result.service == "crossref"
    assert transport.requests == [CR]
    assert result.as_dict()["bibliographic_check"] == {
        "status": "confirmed",
        "checked_at": "2026-12-11",
        "source": "api.crossref.org/works/10.5555/ykn-test-1",
    }


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"title": ["Another title"]}, "title"),
        ({"author": [{"family": "Example"}]}, "authors"),
        ({"author": [{"family": "Other"}, {"name": "Test Working Group"}]}, "authors"),
        ({"issued": {"date-parts": [[2021]]}}, "year"),
        ({"issued": {}}, "year"),
        ({"DOI": "10.5555/ykn-test-2"}, "doi"),
    ],
)
def test_any_disagreement_is_a_conflict(
    tmp_path: Path, changes: dict[str, Any], field: str
) -> None:
    result, _ = run(tmp_path, {CR: HttpResponse(200, crossref(**changes))})
    assert result.status == "conflict"
    assert [m.split(":")[0] for m in result.mismatches] == [field]


def test_a_title_with_subtitle_matches(tmp_path: Path) -> None:
    ref = reference(title="A synthetic test record: with a subtitle")
    body = crossref(subtitle=["With a Subtitle"])
    result, _ = run(tmp_path, {CR: HttpResponse(200, body)}, ref=ref)
    assert result.status == "confirmed"


def test_a_record_without_a_year_cannot_be_confirmed(tmp_path: Path) -> None:
    result, _ = run(tmp_path, {CR: HttpResponse(200, crossref())}, ref=reference(year=None))
    assert result.status == "conflict"


def test_datacite_is_asked_when_crossref_does_not_know_the_doi(tmp_path: Path) -> None:
    result, transport = run(
        tmp_path, {CR: HttpResponse(404, b""), DC: HttpResponse(200, datacite())}
    )
    assert result.status == "confirmed"
    assert result.service == "datacite"
    assert transport.requests == [CR, DC]


def test_unknown_to_both_services_is_unresolved(tmp_path: Path) -> None:
    result, _ = run(tmp_path, {CR: HttpResponse(404, b""), DC: HttpResponse(410, b"")})
    assert result.status == "unresolved"


@pytest.mark.parametrize(
    "failure",
    [
        ServiceUnavailable("timed out"),
        TimeoutError("timed out"),
        HttpResponse(429, b""),
        HttpResponse(403, b""),
        HttpResponse(503, b""),
        HttpResponse(200, b"{not json"),
        HttpResponse(200, b"[]"),
        HttpResponse(200, b'{"message": {"title": "not a list"}}'),
        HttpResponse(200, b" " * (MAX_RESPONSE_BYTES + 1)),
    ],
)
def test_an_outage_is_unavailable_never_unresolved(
    tmp_path: Path, failure: HttpResponse | Exception
) -> None:
    result, _ = run(tmp_path, {CR: failure, DC: HttpResponse(404, b"")})
    assert result.status == "unavailable"
    assert result.message
    assert not (tmp_path / "cache").exists() or not any(
        p.name.startswith("crossref-") for p in (tmp_path / "cache").iterdir()
    )


def test_an_outage_at_datacite_after_a_crossref_404_is_unavailable(tmp_path: Path) -> None:
    result, _ = run(tmp_path, {CR: HttpResponse(404, b""), DC: HttpResponse(503, b"")})
    assert result.status == "unavailable"


def test_answers_are_cached_with_their_date_and_reused(tmp_path: Path) -> None:
    run(tmp_path, {CR: HttpResponse(200, crossref())})
    entries = list((tmp_path / "cache").iterdir())
    assert len(entries) == 1
    entry = json.loads(entries[0].read_text(encoding="utf-8"))
    assert entry["retrieved_at"] == "2026-12-11"
    assert entry["answer"] == "found"
    assert entry["doi"] == DOI
    later = TODAY + timedelta(days=10)
    result, transport = run(tmp_path, {}, today=later)
    assert transport.requests == []
    assert result.cached
    assert result.status == "confirmed"
    assert result.checked_at == "2026-12-11"  # the date the answer was read, not today


def test_old_cache_entries_are_fetched_again(tmp_path: Path) -> None:
    run(tmp_path, {CR: HttpResponse(200, crossref())})
    later = TODAY + timedelta(days=31)
    result, transport = run(tmp_path, {CR: HttpResponse(200, crossref())}, today=later)
    assert transport.requests == [CR]
    assert result.checked_at == later.isoformat()
    result, transport = run(
        tmp_path, {CR: HttpResponse(200, crossref())}, today=later, max_age_days=0
    )
    assert result.cached


def test_not_found_answers_are_cached_too(tmp_path: Path) -> None:
    run(tmp_path, {CR: HttpResponse(404, b""), DC: HttpResponse(404, b"")})
    result, transport = run(tmp_path, {})
    assert transport.requests == []
    assert result.status == "unresolved"
    assert result.cached


@pytest.mark.parametrize("garbage", ["{", "[]", '{"schema_version": "9"}'])
def test_a_corrupt_cache_entry_is_fetched_again(tmp_path: Path, garbage: str) -> None:
    run(tmp_path, {CR: HttpResponse(200, crossref())})
    entry = next((tmp_path / "cache").iterdir())
    entry.write_text(garbage, encoding="utf-8")
    result, transport = run(tmp_path, {CR: HttpResponse(200, crossref())})
    assert transport.requests == [CR]
    assert result.status == "confirmed"


def test_references_without_a_doi_are_skipped_without_a_request(tmp_path: Path) -> None:
    result, transport = run(tmp_path, {}, ref=reference(identifiers={"isbn": "978-0-00-000000-0"}))
    assert result.status == "skipped"
    assert transport.requests == []
    assert "bibliographic_check" not in result.as_dict()


def test_many_references_come_back_in_id_order(tmp_path: Path) -> None:
    refs = [reference(reference_id="REF-B"), reference(reference_id="REF-A")]
    transport = FakeTransport({CR: HttpResponse(200, crossref())})
    results = verify_references(refs, transport, tmp_path / "c", today=TODAY)
    assert [r.reference_id for r in results] == ["REF-A", "REF-B"]


def test_the_doi_is_percent_encoded_in_the_url() -> None:
    assert service_url(CROSSREF_URL, "10.5555/a b<c>") == CROSSREF_URL + "10.5555/a%20b%3Cc%3E"


def test_parsers_and_compare_directly() -> None:
    record = parse_crossref(crossref())
    assert record.authors == ("Example", "Test Working Group")
    assert record.year == 2020
    assert compare(reference(), record) == []
    other = parse_datacite(datacite(publicationYear="2019"))
    assert other.year == 2019
    assert [m.split(":")[0] for m in compare(reference(), other)] == ["year"]
    with pytest.raises(ValueError, match="attributes"):
        parse_datacite(b'{"data": {}}')
