"""HMAC attestation of ``ci_attested`` evidence records (provenance/04_evidence.md).

A record that says ``trust: ci_attested`` is believed only when it carries an
``attestation`` block whose message authentication code verifies with a key
the auditor holds::

    "attestation": {"scheme": "hmac-sha256", "key_id": "ci-2026", "mac": "sha256:<64 hex>"}

The key is a shared secret, read from the environment variable
:data:`ENV_KEY` (at least :data:`MIN_KEY_BYTES` bytes, UTF-8), with an
optional label in :data:`ENV_KEY_ID`. The pytest plugin signs a record only
when it runs in CI (``CI`` true) **and** has the key; otherwise it writes
``self_declared``. ``ykn evidence audit`` reads the same variables.

What the code covers: the HMAC-SHA256, under the key, of

    ``b"ykn-evidence-attestation/1\\n"`` + the SE-CJ1 canonical bytes of
    ``{"scheme", "key_id", "artifact_digest", "record"}``

where ``record`` is every field of the evidence record except
``evidence_id`` and ``attestation`` (``evidence_id`` is derived from the
other fields, the attestation included, so it adds nothing), and
``artifact_digest`` binds the run artifact file. Changing any field, the
artifact bytes, the scheme or the key id makes verification fail.

What it does **not** protect against: anyone who holds the key (a stolen
secret, a developer with access to it, a CI job of another branch or fork
that can read it) can sign any record; a malicious or compromised CI job
signs whatever it runs, including a test that asserts nothing; the code says
nothing about the correctness of the test or of the method. It is a shared
key, not a signature: the auditor who can verify can also sign. Key rotation
and revocation are by key id and configuration, outside this module.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.canonical import canonical_bytes

__all__ = [
    "DOMAIN",
    "ENV_KEY",
    "ENV_KEY_ID",
    "MIN_KEY_BYTES",
    "SCHEME",
    "AttestationKey",
    "key_from_environ",
    "message",
    "sign",
    "verify",
]

#: The environment variable that holds the shared secret.
ENV_KEY: Final = "YKN_ATTESTATION_KEY"
#: The optional environment variable that names the key (recorded and bound in the code).
ENV_KEY_ID: Final = "YKN_ATTESTATION_KEY_ID"
#: The only scheme.
SCHEME: Final = "hmac-sha256"
#: Shortest accepted secret, in bytes (the output size of SHA-256).
MIN_KEY_BYTES: Final = 32
#: Domain separation prefix of the authenticated message.
DOMAIN: Final = b"ykn-evidence-attestation/1\n"
_MAX_KEY_ID: Final = 120


@dataclass(frozen=True)
class AttestationKey:
    """A shared secret and its optional label. ``repr`` does not show the secret."""

    secret: bytes
    key_id: str | None

    def __repr__(self) -> str:
        return f"AttestationKey(key_id={self.key_id!r})"


def key_from_environ(environ: Mapping[str, str]) -> tuple[AttestationKey | None, str | None]:
    """``(key, None)``, or ``(None, why there is no usable key)``."""
    value = environ.get(ENV_KEY, "")
    if not value:
        return None, f"{ENV_KEY} is not set"
    secret = value.encode("utf-8")
    if len(secret) < MIN_KEY_BYTES:
        return None, f"{ENV_KEY} is shorter than {MIN_KEY_BYTES} bytes"
    key_id = environ.get(ENV_KEY_ID) or None
    if key_id is not None and len(key_id) > _MAX_KEY_ID:
        return None, f"{ENV_KEY_ID} is longer than {_MAX_KEY_ID} characters"
    return AttestationKey(secret, key_id), None


def message(record: Mapping[str, Any], key_id: str | None, domain: bytes = DOMAIN) -> bytes:
    """The authenticated bytes for ``record`` under the key named ``key_id`` (module notes).

    Another kind of document names its own ``domain``, so that no code of one kind verifies as
    one of the other.
    """
    body = {k: v for k, v in record.items() if k not in ("evidence_id", "attestation")}
    return domain + canonical_bytes(
        {
            "scheme": SCHEME,
            "key_id": key_id,
            "artifact_digest": body.get("artifact_digest"),
            "record": body,
        }
    )


def _mac(secret: bytes, record: Mapping[str, Any], key_id: str | None, domain: bytes) -> str:
    signed = message(record, key_id, domain)
    return "sha256:" + hmac.new(secret, signed, hashlib.sha256).hexdigest()


def sign(
    record: Mapping[str, Any], key: AttestationKey, *, domain: bytes = DOMAIN
) -> dict[str, Any]:
    """The ``attestation`` block for ``record`` (its ``evidence_id`` and any old block ignored)."""
    mac = _mac(key.secret, record, key.key_id, domain)
    return {"scheme": SCHEME, "key_id": key.key_id, "mac": mac}


def verify(
    record: Mapping[str, Any], key: AttestationKey | None, *, domain: bytes = DOMAIN
) -> str | None:
    """Why the attestation of ``record`` does not verify with ``key``, or ``None``."""
    block = record.get("attestation")
    if not isinstance(block, Mapping):
        return "the record carries no attestation"
    if key is None:
        return f"the auditor has no attestation key ({ENV_KEY})"
    if block.get("scheme") != SCHEME:
        return f"attestation scheme {block.get('scheme')!r} is not {SCHEME!r}"
    key_id = block.get("key_id")
    if key_id is not None and not isinstance(key_id, str):
        return "attestation key_id is not a string"
    if key.key_id is not None and key_id != key.key_id:
        return f"signed with key id {key_id!r}, the auditor holds {key.key_id!r}"
    mac = block.get("mac")
    expected = _mac(key.secret, record, key_id, domain).encode("ascii")
    if not isinstance(mac, str) or not hmac.compare_digest(mac.encode("utf-8"), expected):
        return "the attestation code does not match the record and its artifact digest"
    return None
