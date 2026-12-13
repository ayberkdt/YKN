"""HMAC attestation of native evidence records (provenance/04_evidence.md).

The Rust kernel never verifies trust: under ``release`` a passing evidence is
``unverified_trust`` unless the caller names its key in ``trusted``. This
module is the caller's check. A native evidence record is trusted only when its
``meta`` says ``"trust": "ci_attested"`` and carries::

    "attestation": {"scheme": "hmac-sha256", "key_id": "ci-2026", "mac": "sha256:<64 hex>"}

The key and its handling are those of ``ykn.evidence.attestation``
(``YKN_ATTESTATION_KEY``, at least 32 bytes, optional ``YKN_ATTESTATION_KEY_ID``).
The authenticated message is

    ``b"ykn-native-evidence-attestation/1\\n"`` + the SE-CJ1 canonical bytes of
    ``{"scheme", "key_id", "artifact_digest", "links", "meta"}``

with ``meta`` taken without its ``attestation`` member and ``links`` the sorted
``[relation, target]`` pairs of the record, so a signed evidence cannot be
moved to another claim. The domain string
differs from the one of the Python record scheme, so a code made for one
format never verifies in the other. The limits are those of the Python scheme:
whoever holds the key can sign any record, and a code says nothing about
whether the test is any good.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable, Mapping
from typing import Any, Final

from ykn._core.canonical import canonical_bytes
from ykn.evidence.attestation import ENV_KEY, SCHEME, AttestationKey

__all__ = ["DOMAIN", "message", "sign_evidence", "verify_evidence"]

DOMAIN: Final = b"ykn-native-evidence-attestation/1\n"
_TRUST: Final = "ci_attested"


def _pairs(links: Iterable[Mapping[str, Any]]) -> list[list[Any]]:
    return sorted([link.get("relation"), link.get("target")] for link in links)


def message(
    meta: Mapping[str, Any],
    artifact_digest: str,
    key_id: str | None,
    links: Iterable[Mapping[str, Any]] = (),
) -> bytes:
    """The authenticated bytes for ``meta``, its artifact and its links under ``key_id``."""
    body = {k: v for k, v in meta.items() if k != "attestation"}
    return DOMAIN + canonical_bytes(
        {
            "scheme": SCHEME,
            "key_id": key_id,
            "artifact_digest": artifact_digest,
            "links": _pairs(links),
            "meta": body,
        }
    )


def _mac(
    secret: bytes,
    meta: Mapping[str, Any],
    artifact_digest: str,
    key_id: str | None,
    links: Iterable[Mapping[str, Any]],
) -> str:
    msg = message(meta, artifact_digest, key_id, links)
    return "sha256:" + hmac.new(secret, msg, hashlib.sha256).hexdigest()


def sign_evidence(
    meta: Mapping[str, Any],
    artifact_digest: str,
    key: AttestationKey,
    links: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The ``attestation`` block for ``meta`` and the record's ``links`` (set ``trust`` first)."""
    mac = _mac(key.secret, meta, artifact_digest, key.key_id, links)
    return {"scheme": SCHEME, "key_id": key.key_id, "mac": mac}


def verify_evidence(
    meta: Mapping[str, Any],
    artifact_digest: str | None,
    key: AttestationKey | None,
    links: Iterable[Mapping[str, Any]] = (),
) -> str | None:
    """``None`` when the evidence is attested under ``key``, else the reason it is not."""
    if meta.get("trust") != _TRUST:
        return f"meta.trust is not {_TRUST!r}"
    block = meta.get("attestation")
    if not isinstance(block, Mapping):
        return "the evidence carries no attestation"
    if key is None:
        return f"the auditor has no attestation key ({ENV_KEY})"
    if not isinstance(artifact_digest, str):
        return "the evidence has no artifact to bind"
    if block.get("scheme") != SCHEME:
        return f"attestation scheme {block.get('scheme')!r} is not {SCHEME!r}"
    key_id = block.get("key_id")
    if key_id is not None and not isinstance(key_id, str):
        return "attestation key_id is not a string"
    if key.key_id is not None and key_id != key.key_id:
        return f"signed with key id {key_id!r}, the auditor holds {key.key_id!r}"
    mac = block.get("mac")
    try:
        expected = _mac(key.secret, meta, artifact_digest, key_id, links).encode("ascii")
    except (TypeError, ValueError, AttributeError):
        return "the evidence meta cannot be canonicalised"
    if not isinstance(mac, str) or not hmac.compare_digest(mac.encode("utf-8"), expected):
        return "the attestation code does not match the evidence meta, links and artifact digest"
    return None
