"""The reference store and its offline diagnostics (ROADMAP P1.3)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from ykn.citations.store import (
    MAX_JSON_DEPTH,
    MAX_REFERENCE_FILE_BYTES,
    load_references,
    normalize_doi,
    normalize_isbn,
    validate_reference,
)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "schemas" / "reference.schema.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads(
    (ROOT / "schemas" / "examples" / "reference.example.json").read_text(encoding="utf-8")
)


def record(**changes: Any) -> dict[str, Any]:
    out = copy.deepcopy(EXAMPLE)
    for key, value in changes.items():
        if value is ...:
            out.pop(key, None)
        else:
            out[key] = value
    return out


def schema_accepts(item: object) -> bool:
    return not list(jsonschema.Draft202012Validator(SCHEMA).iter_errors(item))


GOOD = [
    record(),
    record(aliases=...),
    record(edition=..., license=...),
    record(year=None),
    record(identifiers={}),
    record(identifiers={"isbn": "978-0-00-000000-0", "url": "https://example.invalid/x"}),
    record(identifiers={"arxiv": "2101.00001v2"}),
    record(kind="standard", authors=[]),
    record(bibliographic_check={"status": "unchecked", "checked_at": None, "source": None}),
    record(
        bibliographic_check={"status": "unavailable", "checked_at": "2026-12-11", "source": None}
    ),
]

BAD = [
    "not an object",
    record(extra=1),
    record(schema_version="2.0"),
    record(reference_id="ref-lower"),
    record(reference_id="REF-" + "A" * 80),
    record(title=""),
    record(title="x" * 501),
    record(kind="blog"),
    record(authors=[""]),
    record(authors="Smith"),
    record(year=1499),
    record(year="2016"),
    record(year=True),
    record(aliases=["a"] * 17),
    record(aliases=[1]),
    record(edition=3),
    record(license="x" * 81),
    record(identifiers={"doi": "11.1234/x"}),
    record(identifiers={"doi": "10.1234/has space"}),
    record(identifiers={"pmid": "1"}),
    record(identifiers={"isbn": "12"}),
    record(identifiers={"url": "http://example.invalid"}),
    record(identifiers=[]),
    record(bibliographic_check={"status": "verified", "checked_at": None, "source": None}),
    record(bibliographic_check={"status": "confirmed", "checked_at": None, "source": None}),
    record(bibliographic_check={"status": "conflict", "checked_at": "2026-12-11", "source": None}),
    record(bibliographic_check={"status": "unchecked", "checked_at": None}),
    record(bibliographic_check={"status": "unchecked", "checked_at": None, "source": None, "x": 1}),
    record(title=...),
    record(bibliographic_check=...),
]


@pytest.mark.parametrize("item", GOOD)
def test_valid_records_are_accepted_by_both_validators(item: object) -> None:
    assert schema_accepts(item)
    assert validate_reference(item) == []


@pytest.mark.parametrize("item", BAD)
def test_invalid_records_are_rejected_by_both_validators(item: object) -> None:
    assert not schema_accepts(item)
    assert validate_reference(item) != []


@pytest.mark.parametrize(
    "item",
    [
        record(identifiers={"doi": "10.1234/x\n"}),  # Python's `$` accepts a final newline
        record(year=2016.0),  # JSON Schema counts 2016.0 as an integer; SE-CJ1 has no floats
        record(
            bibliographic_check={"status": "unchecked", "checked_at": "2026-13-40", "source": None}
        ),
    ],
)
def test_the_three_documented_places_where_the_hand_validator_is_stricter(item: object) -> None:
    assert schema_accepts(item)
    assert validate_reference(item) != []


def test_doi_comparison_drops_the_resolver_prefix_and_case() -> None:
    assert normalize_doi("https://doi.org/10.7717/PEERJ-CS.86") == "10.7717/peerj-cs.86"
    assert normalize_doi("doi:10.7717/peerj-cs.86") == normalize_doi("10.7717/PeerJ-CS.86")


# --- store files ------------------------------------------------------------------------


def write(tmp_path: Path, name: str, content: object) -> str:
    text = content if isinstance(content, str) else json.dumps(content)
    (tmp_path / name).write_text(text, encoding="utf-8")
    return name


def codes(tmp_path: Path, *files: str) -> list[str]:
    return [d.code for d in load_references(tmp_path, files).diagnostics]


def test_a_valid_store_resolves_ids_and_aliases(tmp_path: Path) -> None:
    store = load_references(tmp_path, [write(tmp_path, "refs.json", [record()])])
    assert store.diagnostics == ()
    assert "REF-SMITH-2016-SOFTWARE-CITATION" in store
    resolved = store.resolve("smith2016software")
    assert resolved is not None
    assert resolved.reference_id == "REF-SMITH-2016-SOFTWARE-CITATION"
    assert resolved.digest.startswith("sha256:")
    assert store.resolve("REF-NOPE") is None


def test_an_identical_second_definition_is_a_duplicate(tmp_path: Path) -> None:
    a = write(tmp_path, "a.json", [record()])
    b = write(tmp_path, "b.json", [record()])
    assert codes(tmp_path, a, b) == ["SE2005"]


def test_a_different_second_definition_is_a_conflict(tmp_path: Path) -> None:
    name = write(tmp_path, "refs.json", [record(), record(year=2017)])
    store = load_references(tmp_path, [name])
    assert [d.code for d in store.diagnostics] == ["SE2006"]
    # The first definition is kept.
    assert store.references["REF-SMITH-2016-SOFTWARE-CITATION"].year == 2016


def test_one_doi_under_two_reference_ids_is_a_conflict(tmp_path: Path) -> None:
    other = record(reference_id="REF-OTHER", aliases=[])
    other["identifiers"] = {"doi": "10.7717/PEERJ-CS.86"}  # same DOI, other case
    assert codes(tmp_path, write(tmp_path, "refs.json", [record(), other])) == ["SE2006"]


def test_editions_with_their_own_identifiers_are_not_merged(tmp_path: Path) -> None:
    second = record(reference_id="REF-SMITH-2016-SECOND", aliases=[], edition="2nd")
    second["identifiers"] = {"isbn": "978-0-00-000000-1"}
    assert codes(tmp_path, write(tmp_path, "refs.json", [record(), second])) == []


@pytest.mark.parametrize(
    ("aliases_of_second", "expected"),
    [
        (["smith2016software"], ["SE2006"]),  # one alias naming two records
        (["REF-SMITH-2016-SOFTWARE-CITATION"], ["SE2006"]),  # alias equal to another id
        (["x", "x"], ["SE2005"]),  # alias listed twice in one record
    ],
)
def test_alias_collisions(
    tmp_path: Path, aliases_of_second: list[str], expected: list[str]
) -> None:
    second = record(reference_id="REF-OTHER", aliases=aliases_of_second, identifiers={})
    assert codes(tmp_path, write(tmp_path, "refs.json", [record(), second])) == expected


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("{not json", "SE1001"),
        ('{"a": 1}', "SE1001"),
        ('[{"a": 1, "a": 2}]', "SE1002"),
        ("[NaN]", "SE1002"),
        ("[" * (MAX_JSON_DEPTH + 1) + "]" * (MAX_JSON_DEPTH + 1), "SE1003"),
        ([record(year=1)], "SE1001"),
    ],
)
def test_malformed_files_get_schema_diagnostics(tmp_path: Path, content: object, code: str) -> None:
    assert code in codes(tmp_path, write(tmp_path, "refs.json", content))


def test_limits_missing_files_and_encoding(tmp_path: Path) -> None:
    assert codes(tmp_path, "missing.json") == ["SE1001"]
    big = tmp_path / "big.json"
    big.write_bytes(b"[" + b" " * MAX_REFERENCE_FILE_BYTES + b"]")
    assert codes(tmp_path, "big.json") == ["SE1003"]
    (tmp_path / "bad.json").write_bytes(b"\xff\xfe")
    assert codes(tmp_path, "bad.json") == ["SE1001"]


@pytest.mark.usefixtures("symlink_support")
def test_reference_link_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    target.write_text("[]", encoding="utf-8")
    (tmp_path / "link.json").symlink_to(target)
    assert codes(tmp_path, "link.json") == ["SE1003"]


# --- ISBN-10 and ISBN-13 of one book ---


def isbn_ref(reference_id: str, isbn: str) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "reference_id": reference_id,
        "kind": "book",
        "title": "Same book",
        "authors": ["A. Author"],
        "year": 1990,
        "identifiers": {"isbn": isbn},
        "bibliographic_check": {"status": "unchecked", "checked_at": None, "source": None},
    }


def test_isbn_normalisation() -> None:
    assert normalize_isbn("0-306-40615-2") == "9780306406157"
    assert normalize_isbn("978-0-306-40615-7") == "9780306406157"
    assert normalize_isbn("080442957x") == "9780804429573"
    # A wrong check digit is compared as written, never converted.
    assert normalize_isbn("0-306-40615-3") == "0306406153"


def test_isbn10_and_isbn13_of_one_book_conflict(tmp_path: Path) -> None:
    path = tmp_path / "refs.json"
    path.write_text(
        json.dumps(
            [
                isbn_ref("REF-A-1990-X", "0-306-40615-2"),
                isbn_ref("REF-B-1990-X", "978-0-306-40615-7"),
            ]
        ),
        encoding="utf-8",
    )
    store = load_references(tmp_path, ["refs.json"])
    assert [d.code for d in store.diagnostics] == ["SE2006"]


def test_different_isbns_do_not_conflict(tmp_path: Path) -> None:
    path = tmp_path / "refs.json"
    path.write_text(
        json.dumps(
            [
                isbn_ref("REF-A-1990-X", "0-306-40615-2"),
                isbn_ref("REF-B-1990-X", "978-0-804-42957-3"),
            ]
        ),
        encoding="utf-8",
    )
    assert load_references(tmp_path, ["refs.json"]).diagnostics == ()
