"""Release trust of native evidence: only an HMAC-attested record is believed."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID, AttestationKey
from ykn.evidence.audit import _undeclared
from ykn_workspace import Workspace
from ykn_workspace.attest import sign_evidence, verify_evidence

SECRET = "k" * 40
KEY = AttestationKey(SECRET.encode(), "ci-2026")
SHA = "sha256:" + "1" * 64
SCOPE = {"n": {"set": [2]}}


@pytest.fixture(autouse=True)
def clean_environ(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_KEY, raising=False)
    monkeypatch.delenv(ENV_KEY_ID, raising=False)


def _meta(**extra: Any) -> dict[str, Any]:
    return {
        "scope": SCOPE,
        "subject_revision": SHA,
        "outcome": "pass",
        "kind": "code_test",
        "applicability": "applicable",
        "oracle": {"kind": "none"},
        "executed_at": "2026-12-12T00:00:00Z",
        **extra,
    }


LINKS: list[dict[str, str]] = [{"relation": "supports", "target": "c@1"}]


def _workspace(
    tmp_path: Path,
    mutate: Any = None,
    key: AttestationKey | None = KEY,
    signed_links: list[dict[str, str]] | None = None,
    **extra: Any,
) -> Workspace:
    """A claim and one passing evidence ``e``, signed with ``key`` unless it is ``None``."""
    db = Workspace.open(tmp_path / "ws", create=True)
    meta = _meta(trust="ci_attested", **extra)
    artifact = {"schema": "ykn-pytest-artifact/1", "claim_id": "c", **meta}
    artifact["phases"] = {p: {"outcome": "passed"} for p in ("setup", "call", "teardown")}
    digest = db.put(json.dumps(artifact).encode())
    if key is not None:
        meta["attestation"] = sign_evidence(
            meta, digest, key, LINKS if signed_links is None else signed_links
        )
    if mutate is not None:
        mutate(meta)
    claim = {
        "id": "c",
        "rev": 1,
        "kind": "claim",
        "text": "claim c",
        "locator": "fixture.md:1",
        "meta": {"scope": SCOPE, "subject_revision": SHA, "requirement": {"kind": meta["kind"]}},
    }
    evidence = {
        "id": "e",
        "rev": 1,
        "kind": "evidence",
        "text": "evidence e",
        "locator": "fixture.md:2",
        "artifact": digest,
        "meta": meta,
        "links": LINKS,
    }
    ids = list(db.stage([claim, evidence], dry_run=False)["proposals"])
    db.commit_proposals(ids, actor="tester", idempotency_key="batch")
    return db


def _status(db: Workspace, policy: str = "release") -> tuple[str, dict[str, Any]]:
    report = db.explain("c", policy=policy)
    (entry,) = report["evidence"]
    return entry["applicability"], report


def _arm(
    monkeypatch: pytest.MonkeyPatch, secret: str = SECRET, key_id: str | None = "ci-2026"
) -> None:
    monkeypatch.setenv(ENV_KEY, secret)
    if key_id is not None:
        monkeypatch.setenv(ENV_KEY_ID, key_id)


def test_signed_evidence_is_accepted_under_release_with_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _workspace(tmp_path)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == "applicable"
    assert report["decision"]["status"] == "supported"
    assert "trust_reason" not in report["evidence"][0]


@pytest.mark.parametrize("kind", ["independent_numerical_test", "code_test"])
@pytest.mark.parametrize(
    "oracle",
    [
        {"kind": "none"},
        {"kind": "none", "shared_dependencies": []},
        {"kind": "hand_derivation"},
        {"kind": "hand_derivation", "shared_dependencies": None},
        {"kind": "hand_derivation", "shared_dependencies": []},
        {"kind": "independent_implementation", "shared_dependencies": ["lapack"]},
    ],
)
def test_the_kernel_asks_for_shared_dependencies_as_the_audit_does(
    kind: str, oracle: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0023: whatever the audit reports as ``SE4017`` counts for no release here either."""
    said = SimpleNamespace(
        kind=kind,
        outcome="pass",
        oracle=SimpleNamespace(
            kind=oracle["kind"], shared_dependencies=oracle.get("shared_dependencies")
        ),
    )
    silent = _undeclared(said) is not None  # type: ignore[arg-type]
    db = _workspace(tmp_path, kind=kind, oracle=oracle)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == ("undeclared_dependencies" if silent else "applicable")
    assert report["decision"]["status"] == ("unsupported" if silent else "supported")
    assert _status(db, "development")[0] == "applicable"


def test_key_without_key_id_accepts_any_signed_key_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _workspace(tmp_path)
    _arm(monkeypatch, key_id=None)
    assert _status(db)[0] == "applicable"


def test_no_key_in_environment_trusts_nothing(tmp_path: Path) -> None:
    db = _workspace(tmp_path)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert report["decision"]["status"] == "unsupported"
    assert ENV_KEY in report["evidence"][0]["trust_reason"]


def test_development_needs_no_key(tmp_path: Path) -> None:
    assert _status(_workspace(tmp_path), "development")[0] == "applicable"


def test_short_key_trusts_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _workspace(tmp_path)
    _arm(monkeypatch, secret="short")
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "shorter" in report["evidence"][0]["trust_reason"]


def test_wrong_key_stays_untrusted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _workspace(tmp_path)
    _arm(monkeypatch, secret="x" * 40)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "does not match" in report["evidence"][0]["trust_reason"]


def test_wrong_key_id_stays_untrusted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _workspace(tmp_path)
    _arm(monkeypatch, key_id="other")
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "key id" in report["evidence"][0]["trust_reason"]


def test_missing_attestation_stays_untrusted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _workspace(tmp_path, key=None)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "no attestation" in report["evidence"][0]["trust_reason"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(note="added after signing"),
        lambda m: m.update(disputed=False),
        lambda m: m.update(trust="ci_attested ", oracle={"kind": "none"}),
    ],
)
def test_tampered_meta_stays_untrusted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutate: Any
) -> None:
    # Fields the artifact does not echo, so only the attestation can catch them.
    db = _workspace(tmp_path, mutate=mutate)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert report["decision"]["status"] == "unsupported"
    assert report["evidence"][0]["trust_reason"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(executed_at="2026-12-13T00:00:00Z"),
        lambda m: m.update(scope={"n": {"set": [2, 3]}}),
    ],
)
def test_meta_that_disagrees_with_its_artifact_is_never_applicable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutate: Any
) -> None:
    # The artifact echo check already refuses these; the attestation is a second lock.
    db = _workspace(tmp_path, mutate=mutate)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status != "applicable"
    assert report["decision"]["status"] != "supported"


def test_attestation_does_not_move_to_another_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    meta = _meta(trust="ci_attested")
    block = sign_evidence(meta, "sha256:" + "2" * 64, KEY)
    assert verify_evidence({**meta, "attestation": block}, "sha256:" + "3" * 64, KEY)


def test_self_declared_is_never_trusted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def declare(meta: dict[str, Any]) -> None:
        # A valid code over the original meta; the label alone is then changed.
        meta["trust"] = "self_declared"

    db = _workspace(tmp_path, mutate=declare)
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "ci_attested" in report["evidence"][0]["trust_reason"]
    # Even signed over the label, self_declared stays untrusted.
    meta = _meta(trust="self_declared")
    meta["attestation"] = sign_evidence(meta, SHA, KEY)
    assert verify_evidence(meta, SHA, KEY) is not None


def test_other_domain_code_does_not_verify() -> None:
    """A MAC of the Python record scheme cannot be replayed on native evidence."""
    import hashlib
    import hmac

    from ykn._core.canonical import canonical_bytes
    from ykn.evidence.attestation import DOMAIN

    meta = _meta(trust="ci_attested")
    body = canonical_bytes(
        {"scheme": "hmac-sha256", "key_id": KEY.key_id, "artifact_digest": SHA, "meta": meta}
    )
    mac = "sha256:" + hmac.new(KEY.secret, DOMAIN + body, hashlib.sha256).hexdigest()
    forged = {
        **meta,
        "attestation": {"scheme": "hmac-sha256", "key_id": KEY.key_id, "mac": mac},
    }
    assert verify_evidence(forged, SHA, KEY) is not None
    assert verify_evidence({**meta, "attestation": sign_evidence(meta, SHA, KEY)}, SHA, KEY) is None


def test_attestation_does_not_move_to_another_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Signed for another claim, then recorded as support of ``c``: not trusted."""
    db = _workspace(tmp_path, signed_links=[{"relation": "supports", "target": "other@1"}])
    _arm(monkeypatch)
    status, report = _status(db)
    assert status == "unverified_trust"
    assert "links" in report["evidence"][0]["trust_reason"]
    meta = _meta(trust="ci_attested")
    block = sign_evidence(meta, SHA, KEY, LINKS)
    moved = [{"relation": "supports", "target": "other@1"}]
    assert verify_evidence({**meta, "attestation": block}, SHA, KEY, LINKS) is None
    assert verify_evidence({**meta, "attestation": block}, SHA, KEY, moved) is not None


def test_ask_and_explain_agree_under_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _workspace(tmp_path)
    # without the key neither trusts the evidence
    ask = db.ask("c", exact=True, policy="release")
    claim = next(i for i in ask["items"] if i["kind"] == "claim")
    assert claim["decision"]["status"] == db.explain("c", policy="release")["decision"]["status"]
    assert claim["decision"]["status"] != "supported"
    _arm(monkeypatch)
    ask = db.ask("c", exact=True, policy="release")
    claim = next(i for i in ask["items"] if i["kind"] == "claim")
    assert claim["decision"] == db.explain("c", policy="release")["decision"]
    assert claim["decision"]["status"] == "supported"
    assert not any(g.endswith(":c") for g in ask["gaps"])
