"""Identifier grammar against architecture/03_data_model.md."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ykn._core.errors import SchemaError
from ykn._core.identifiers import PATTERNS, IdKind, is_valid, split_claim_id, validate

ROOT = Path(__file__).resolve().parents[2]

# Data model table row label -> identifier kind.
DOC_ROWS = {
    "`method_id`": IdKind.METHOD_ID,
    "`operation`": IdKind.OPERATION,
    "`reference_id`": IdKind.REFERENCE_ID,
    "koşul kimliği": IdKind.CONDITION_ID,
    "`evidence_id`": IdKind.EVIDENCE_ID,
    "özet (digest)": IdKind.DIGEST,
    "kural kimliği": IdKind.RULE_ID,
    "tanı kodu": IdKind.DIAGNOSTIC_CODE,  # noqa: RUF001 (Turkish dotless i)
}


def _doc_patterns() -> dict[str, str]:
    text = (ROOT / "architecture" / "03_data_model.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([^|]+?) \| `(\^[^`]+\$)`[^|]*\|", text, re.MULTILINE)
    return dict(rows)


def test_patterns_match_the_data_model_table() -> None:
    doc = _doc_patterns()
    for label, kind in DOC_ROWS.items():
        if kind is IdKind.OPERATION:
            # The table writes "same format as method_id" for operation.
            assert PATTERNS[kind] == doc["`method_id`"]
        else:
            assert PATTERNS[kind] == doc[label], label
    assert set(PATTERNS) == set(IdKind)


def test_claim_id_pattern_is_method_id_plus_name() -> None:
    method = PATTERNS[IdKind.METHOD_ID]
    assert PATTERNS[IdKind.CLAIM_ID] == method[:-1] + r"#[a-z][a-z0-9_]*$"


VALID = {
    IdKind.METHOD_ID: ["example.uq.linear_covariance", "a.b", "a.b.c.d.e.f"],
    IdKind.OPERATION: ["uq.covariance.propagate"],
    IdKind.REFERENCE_ID: ["REF-JCGM-100-2008", "REF-X"],
    IdKind.CONDITION_ID: ["C.covariance_psd", "A.finite_second_moments"],
    IdKind.CLAIM_ID: ["example.uq.linear_covariance#linear_identity"],
    IdKind.EVIDENCE_ID: ["EV-3f9a0c1d2b4e5f60"],
    IdKind.DIGEST: ["sha256:" + "0" * 64],
    IdKind.RULE_ID: ["SSS-PRV-004"],
    IdKind.DIAGNOSTIC_CODE: ["SE3002", "SE1001", "SE6999"],
}

INVALID = {
    IdKind.METHOD_ID: ["a", "a.b.c.d.e.f.g", "A.b", "a..b", "1a.b", "a.b-c", "a.b ", "a.b\n"],
    IdKind.OPERATION: ["uq"],
    IdKind.REFERENCE_ID: ["REF-", "ref-x", "REF-a", "REF--X", "REF-X\n"],
    IdKind.CONDITION_ID: ["B.x", "C.", "C.X", "C.x.y"],
    IdKind.CLAIM_ID: ["a.b", "a.b#", "a#b", "a.b#C", "a.b#c#d"],
    IdKind.EVIDENCE_ID: ["EV-3F9A0C1D2B4E5F60", "EV-123", "EV-3f9a0c1d2b4e5f601"],
    IdKind.DIGEST: ["sha256:" + "0" * 63, "SHA256:" + "0" * 64, "sha256:" + "G" * 64],
    IdKind.RULE_ID: ["SSS-PR-004", "SSS-PRV-04", "sss-prv-004"],
    IdKind.DIAGNOSTIC_CODE: ["SE0001", "SE7001", "SE100", "E1001"],
}


@pytest.mark.parametrize("kind", list(IdKind))
def test_valid_and_invalid_examples(kind: IdKind) -> None:
    for value in VALID[kind]:
        assert is_valid(kind, value), value
        assert validate(kind, value) == value
    for value in INVALID[kind]:
        assert not is_valid(kind, value), value
        with pytest.raises(SchemaError) as info:
            validate(kind, value)
        assert info.value.code == "SE1001"


def test_non_strings_are_invalid_and_unknown_kinds_raise() -> None:
    assert not is_valid(IdKind.METHOD_ID, None)
    assert not is_valid("method_id", 12)
    assert is_valid("method_id", "a.b")
    with pytest.raises(ValueError, match="no_such_kind"):
        is_valid("no_such_kind", "a.b")


def test_split_claim_id() -> None:
    assert split_claim_id("example.uq.linear_covariance#linear_identity") == (
        "example.uq.linear_covariance",
        "linear_identity",
    )
    with pytest.raises(SchemaError):
        split_claim_id("example.uq#")
