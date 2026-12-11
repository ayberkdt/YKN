"""The append-only evidence log and its derived index (ROADMAP P3, the persistence rules)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.errors import EvidenceMismatch
from ykn.evidence.records import Evidence, EvidenceEvent
from ykn.evidence.store import (
    INDEX_GENERATOR,
    EvidenceLog,
    artifact_problem,
    derive_states,
    write_once,
)

CLAIM = "pkg.mod.method#holds"


def _evidence(
    log: EvidenceLog, *, outcome: str = "pass", data: bytes = b"raw", **extra: Any
) -> Evidence:
    uri, digest = log.write_artifact(data, "txt")
    fields: dict[str, Any] = {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": outcome,
        "subject_revision": "sha256:" + "a" * 64,
        "scope": {"n": {"points": [1, 2]}},
        "oracle": {"kind": "none", "revision": None},
        "artifact_uri": uri,
        "artifact_digest": digest,
        "trust": "ci_attested",
        "producer": "test",
        "reviewer": None,
        "executed_at": "2026-12-11T10:00:00Z",
    }
    fields.update(extra)
    return Evidence.create(**fields)


def test_record_writes_one_file_per_event_and_is_idempotent(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    evidence = _evidence(log)
    first = log.record(evidence, reason="run", source="test", at="2026-12-11T10:00:01Z")
    again = log.record(evidence, reason="run", source="test", at="2026-12-11T10:00:01Z")
    assert first == again
    assert first.parent == tmp_path / ".science/evidence/events"
    contents = log.read()
    assert contents.diagnostics == ()
    assert [e.action for _, e in contents.events] == ["created"]
    assert contents.events[0][1].evidence == evidence


def test_artifacts_are_content_addressed(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    uri, digest = log.write_artifact(b"hello", "txt")
    assert uri == ".science/evidence/artifacts/" + digest.removeprefix("sha256:") + ".txt"
    assert log.write_artifact(b"hello", "txt") == (uri, digest)
    assert artifact_problem(tmp_path, uri, digest) is None
    with pytest.raises(ValueError, match="extension"):
        log.write_artifact(b"x", "../x")


def test_an_append_only_file_is_never_overwritten(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    assert write_once(target, b"one") is True
    assert write_once(target, b"one") is False
    with pytest.raises(EvidenceMismatch) as caught:
        write_once(target, b"two")
    assert caught.value.code == "SE4001"
    assert target.read_bytes() == b"one"


def test_artifact_problems(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    uri, digest = log.write_artifact(b"hello", "txt")
    (tmp_path / uri).write_bytes(b"tampered")
    assert "has digest" in (artifact_problem(tmp_path, uri, digest) or "")
    (tmp_path / uri).unlink()
    assert "missing" in (artifact_problem(tmp_path, uri, digest) or "")
    assert "not allowed" in (artifact_problem(tmp_path, "../x.txt", digest) or "")


def test_half_written_and_foreign_files_are_never_read(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    log.record(_evidence(log), reason="run", source="test", at=None)
    events = log.events_dir
    (events / ".EE-0000000000000000.json-abc.tmp").write_text("{", encoding="utf-8")
    (events / "notes.txt").write_text("hello", encoding="utf-8")
    contents = log.read()
    assert contents.diagnostics == ()
    assert len(contents.events) == 1


def test_a_renamed_or_edited_event_is_reported_not_trusted(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    path = log.record(_evidence(log), reason="run", source="test", at=None)
    renamed = path.with_name("EE-0000000000000000.json")
    path.rename(renamed)
    contents = log.read()
    assert contents.events == ()
    assert [d.code for d in contents.diagnostics] == ["SE4001"]
    document = json.loads(renamed.read_text(encoding="utf-8"))
    document["evidence"]["outcome"] = "fail"
    renamed.write_text(json.dumps(document), encoding="utf-8")
    contents = log.read()
    assert contents.events == ()
    assert [d.code for d in contents.diagnostics] == ["SE1001"]  # ids no longer match the content


def test_broken_event_files_are_schema_errors(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    log.events_dir.mkdir(parents=True)
    (log.events_dir / "EE-0000000000000001.json").write_text("{", encoding="utf-8")
    (log.events_dir / "EE-0000000000000002.json").write_bytes(b"\xff")
    (log.events_dir / "EE-0000000000000003.json").write_text('{"a": 1, "a": 2}', encoding="utf-8")
    contents = log.read()
    assert [d.code for d in contents.diagnostics] == ["SE1001", "SE1001", "SE1002"]


def test_states_are_independent_of_event_order(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    old = _evidence(log, data=b"old")
    new = _evidence(log, data=b"new")
    other = _evidence(log, data=b"other")
    for item in (old, new, other):
        log.record(item, reason="run", source="test", at=None)
    log.supersede(old.evidence_id, new.evidence_id, reason="rerun", source="test")
    log.revoke(other.evidence_id, reason="wrong oracle", source="reviewer")
    log.dispute(new.evidence_id, reason="suspicious tolerance", source="reviewer")
    events = list(log.read().events)
    forward, _ = derive_states(events)
    backward, _ = derive_states(reversed(events))
    assert {k: v.to_dict() for k, v in forward.items()} == {
        k: v.to_dict() for k, v in backward.items()
    }
    assert forward[old.evidence_id].status == "superseded"
    assert forward[other.evidence_id].status == "revoked"
    assert forward[new.evidence_id].status == "active"
    assert forward[new.evidence_id].disputed == ["suspicious tolerance"]


def test_dangling_events_are_inconsistent_logs(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    evidence = _evidence(log)
    log.record(evidence, reason="run", source="test", at=None)
    log.revoke("EV-0123456789abcdef", reason="r", source="s")
    log.supersede(evidence.evidence_id, "EV-fedcba9876543210", reason="r", source="s")
    states, found = derive_states(log.read().events)
    assert states["EV-0123456789abcdef"].status == "missing"
    assert sorted(d.code for d in found) == ["SE1001", "SE1001"]


def test_manual_records_are_always_self_declared(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    document = _evidence(log).to_dict()
    recorded = log.record_manual(document, source="a person")
    assert recorded.trust == "self_declared"
    assert recorded.limitations is not None
    assert "recorded as self_declared" in recorded.limitations[-1]
    assert log.read().events[0][1].evidence == recorded


def test_the_index_is_derived_and_rebuilt_when_stale(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    log.record(_evidence(log, data=b"1"), reason="run", source="test", at=None)
    index, rebuilt = log.index()
    assert rebuilt is True
    assert index["generator"] == INDEX_GENERATOR
    assert len(index["evidence"]) == 1
    assert log.index() == (index, False)
    log.record(_evidence(log, data=b"2"), reason="run", source="test", at=None)
    index, rebuilt = log.index()
    assert rebuilt is True
    assert len(index["evidence"]) == 2
    log.index_path.write_text("not json", encoding="utf-8")
    assert log.index()[1] is True
    log.index_path.unlink()
    assert log.index()[0] == index  # deleting the index loses nothing


def test_index_matches_a_fresh_rebuild(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    evidence = _evidence(log)
    log.record(evidence, reason="run", source="test", at=None)
    log.revoke(evidence.evidence_id, reason="r", source="s")
    written = log.rebuild_index()
    assert json.loads(log.index_path.read_text(encoding="utf-8")) == written
    assert written["evidence"][0]["status"] == "revoked"


def test_event_create_round_trip() -> None:
    event = EvidenceEvent.create("disputed", "EV-0123456789abcdef", reason="r", source="s")
    assert EvidenceEvent.from_dict(event.to_dict()) == event


def test_the_evidence_directory_stays_in_the_project(tmp_path: Path) -> None:
    from ykn._core.config import ConfigError

    with pytest.raises(ConfigError):
        EvidenceLog(tmp_path, "../elsewhere")
