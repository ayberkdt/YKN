"""HMAC attestation of ``ci_attested`` records (:mod:`ykn.evidence.attestation`).

The keys here are synthetic test values. These tests show what the code
binds; what it cannot show (a stolen key, a malicious CI job) is stated in the
module and in provenance/04_evidence.md.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from ykn.evidence.attestation import (
    ENV_KEY,
    ENV_KEY_ID,
    MIN_KEY_BYTES,
    AttestationKey,
    key_from_environ,
    sign,
    verify,
)
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog

KEY = AttestationKey(b"synthetic-test-attestation-key-0123456789", "ci-test")
FIELDS: dict[str, Any] = {
    "claim_id": "pkg.arith.double#exact",
    "kind": "code_test",
    "outcome": "pass",
    "subject_revision": "sha256:" + "1" * 64,
    "scope": {"x": {"points": [1, 2]}},
    "oracle": {"kind": "none", "revision": None},
    "artifact_uri": ".science/evidence/artifacts/a.json",
    "artifact_digest": "sha256:" + "2" * 64,
    "trust": "ci_attested",
    "producer": "ykn.evidence.pytest_plugin",
    "reviewer": None,
    "executed_at": "2026-12-13T10:00:00Z",
}


def _signed(**changes: Any) -> dict[str, Any]:
    body = {**FIELDS, **changes}
    record = Evidence.create(**body)
    return Evidence.create(**body, attestation=sign(record.to_dict(), KEY)).to_dict()


def test_a_signed_record_verifies_and_ignores_its_own_id() -> None:
    record = _signed()
    assert verify(record, KEY) is None
    assert verify({**record, "evidence_id": "EV-0000000000000000"}, KEY) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("outcome", "fail"),
        ("artifact_digest", "sha256:" + "3" * 64),
        ("subject_revision", "sha256:" + "4" * 64),
        ("scope", {"x": {"points": [1, 2, 3]}}),
        ("claim_id", "pkg.arith.double#other"),
        ("limitations", ["added later"]),
    ],
)
def test_any_changed_field_breaks_the_code(field: str, value: Any) -> None:
    record = _signed()
    record[field] = value
    assert verify(record, KEY) == (
        "the attestation code does not match the record and its artifact digest"
    )


def test_the_key_id_and_scheme_are_bound() -> None:
    record = _signed()
    relabelled = copy.deepcopy(record)
    relabelled["attestation"]["key_id"] = None
    assert verify(relabelled, AttestationKey(KEY.secret, None)) is not None
    assert "key id" in str(verify(record, AttestationKey(KEY.secret, "rotated")))
    other = copy.deepcopy(record)
    other["attestation"]["scheme"] = "hmac-sha1"
    assert "scheme" in str(verify(other, KEY))


def test_without_an_attestation_or_a_key_nothing_verifies() -> None:
    assert verify(Evidence.create(**FIELDS).to_dict(), KEY) == "the record carries no attestation"
    assert "no attestation key" in str(verify(_signed(), None))
    assert verify(_signed(), AttestationKey(b"x" * MIN_KEY_BYTES, None)) is not None


def test_keys_come_from_the_environment_and_are_not_shown() -> None:
    assert key_from_environ({}) == (None, f"{ENV_KEY} is not set")
    assert key_from_environ({ENV_KEY: "short"})[1] == f"{ENV_KEY} is shorter than 32 bytes"
    key, why = key_from_environ({ENV_KEY: "k" * 32, ENV_KEY_ID: "ci-2026"})
    assert why is None
    assert key == AttestationKey(b"k" * 32, "ci-2026")
    assert "kkkk" not in repr(key)


def test_a_hand_written_record_loses_its_attestation(tmp_path: Path) -> None:
    document = _signed()
    stored = EvidenceLog(tmp_path).record_manual(document, source="a person")
    assert (stored.trust, stored.attestation) == ("self_declared", None)
