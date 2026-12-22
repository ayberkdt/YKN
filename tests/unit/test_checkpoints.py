"""Checkpoints of the evidence log (ADR-0028): what they list, chain and notice."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import digest
from ykn.evidence.checkpoints import CHECKPOINT_SCHEMA, LogCheck, add_checkpoint, check_log
from ykn.evidence.records import Evidence, EvidenceEvent
from ykn.evidence.store import EvidenceLog


def _add(log: EvidenceLog, name: str) -> Path:
    """Record one passing run and return its event file."""
    uri, artifact = log.write_artifact(name.encode(), "txt")
    evidence = Evidence.create(
        claim_id="pkg.mod.method#holds",
        kind="code_test",
        outcome="pass",
        subject_revision="sha256:" + "a" * 64,
        scope={},
        oracle={"kind": "none", "revision": None},
        artifact_uri=uri,
        artifact_digest=artifact,
        trust="self_declared",
        producer="test",
        reviewer=None,
        executed_at="2026-12-22T10:00:00Z",
    )
    return log.record(evidence, reason=name, source="test", at=None)


def _events(log: EvidenceLog) -> list[EvidenceEvent]:
    return [event for _, event in log.read().events]


def _checkpoint(log: EvidenceLog) -> str:
    check, _ = add_checkpoint(log, _events(log))
    assert not check.problems
    (head,) = check.heads
    return head


def _check(log: EvidenceLog, *expected: str) -> LogCheck:
    return check_log(log, _events(log), expected=expected)


def _messages(check: LogCheck) -> str:
    assert {d.code for d in check.problems} <= {"SE4019"}
    assert {d.severity for d in check.problems} <= {"error"}
    return "\n".join(str(d) for d in check.problems)


def _files(log: EvidenceLog) -> list[Path]:
    return sorted((log.directory / "checkpoints").iterdir())


def _write(log: EvidenceLog, document: Any, name: str | None = None) -> Path:
    path = log.directory / "checkpoints" / (name or f"CP-{digest(document)[7:23]}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_a_checkpoint_lists_what_is_new_and_follows_the_last_one(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    assert add_checkpoint(log, []) == (LogCheck(0, (), (), ()), 0)
    first = [_add(log, "a"), _add(log, "b")]
    assert _check(log).unlisted == tuple(sorted(p.stem for p in first))
    one = _checkpoint(log)
    assert add_checkpoint(log, _events(log))[1] == 0  # nothing new: nothing is written
    assert len(_files(log)) == 1

    third = _add(log, "c")
    assert _check(log).unlisted == (third.stem,)
    two = _checkpoint(log)
    documents = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in _files(log)}
    assert documents[f"CP-{one[7:23]}.json"]["previous"] == []
    assert documents[f"CP-{two[7:23]}.json"]["previous"] == [one]
    assert list(documents[f"CP-{two[7:23]}.json"]["events"]) == [third.stem]
    assert _check(log, one, two) == LogCheck(2, (two,), (), ())


def test_a_reader_can_recompute_the_head_with_other_tools(tmp_path: Path) -> None:
    """The head is the SHA-256 of sorted, compact JSON; ykn is not needed to check it."""
    log = EvidenceLog(tmp_path)
    event = _add(log, "a")
    head = _checkpoint(log)

    def sha(path: Path) -> str:
        document = json.loads(path.read_text(encoding="utf-8"))
        text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()

    (path,) = _files(log)
    assert sha(path) == head
    assert json.loads(path.read_text(encoding="utf-8"))["events"] == {event.stem: sha(event)}


def test_a_deleted_event_is_named(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    gone = _add(log, "a")
    _add(log, "b")
    _checkpoint(log)
    gone.unlink()
    check = _check(log)
    assert f"it lists {gone.stem}, which is gone" in _messages(check)
    # a new checkpoint would list what is left and hide what is not
    _add(log, "c")
    assert add_checkpoint(log, _events(log))[1] == 0
    assert len(_files(log)) == 1


def test_an_event_with_other_content_is_named(tmp_path: Path) -> None:
    """An event id holds 64 bits of the digest; the checkpoint holds all 256."""
    log = EvidenceLog(tmp_path)
    event = _add(log, "a")
    _write(
        log,
        {
            "schema": CHECKPOINT_SCHEMA,
            "previous": [],
            "events": {event.stem: "sha256:" + "0" * 64},
        },
    )
    assert f"it lists {event.stem} with other content" in _messages(_check(log))


def test_only_a_head_from_outside_shows_a_cut_back_log(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    _add(log, "a")
    one = _checkpoint(log)
    middle = _add(log, "b")
    two = _checkpoint(log)
    last = _add(log, "c")
    three = _checkpoint(log)

    kept = tmp_path / "copy"
    shutil.copytree(log.directory, kept)
    # the newest checkpoint goes with its event: the log is consistent with itself
    last.unlink()
    (log.directory / "checkpoints" / f"CP-{three[7:23]}.json").unlink()
    assert _check(log, one, two).problems == ()
    assert f"no checkpoint has the expected head {three}" in _messages(_check(log, three))

    # a checkpoint in the middle cannot go: the next one names it
    shutil.rmtree(log.directory)
    shutil.copytree(kept, log.directory)
    middle.unlink()
    (log.directory / "checkpoints" / f"CP-{two[7:23]}.json").unlink()
    assert f"it follows the checkpoint {two}, which is not in the log" in _messages(_check(log))


def test_two_branches_merge_without_a_conflict(tmp_path: Path) -> None:
    ours, theirs = EvidenceLog(tmp_path / "ours"), EvidenceLog(tmp_path / "theirs")
    _add(ours, "base")
    base = _checkpoint(ours)
    shutil.copytree(ours.directory, theirs.directory)
    _add(ours, "both")
    _add(theirs, "both")  # the same run recorded on both branches
    _add(ours, "ours")
    _add(theirs, "theirs")
    left, right = _checkpoint(ours), _checkpoint(theirs)
    shutil.copytree(theirs.directory, ours.directory, dirs_exist_ok=True)  # git merge

    merged = _check(ours, base, left, right)
    assert merged == LogCheck(3, tuple(sorted((left, right))), (), ())
    joined, added = add_checkpoint(ours, _events(ours))
    assert (added, joined.checkpoints, len(joined.heads)) == (0, 4, 1)
    assert _check(ours, base, left, right, *joined.heads).problems == ()


def test_line_endings_do_not_matter(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    event = _add(log, "a")
    head = _checkpoint(log)
    for path in (event, *_files(log)):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert _check(log, head) == LogCheck(1, (head,), (), ())


_GOOD = {"schema": CHECKPOINT_SCHEMA, "previous": [], "events": {}}


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("{", "cannot be used"),
        ("[]", f"not a {CHECKPOINT_SCHEMA} document"),
        ({**_GOOD, "schema": "ykn-log-checkpoint/2"}, f"not a {CHECKPOINT_SCHEMA} document"),
        ({**_GOOD, "note": "x"}, f"not a {CHECKPOINT_SCHEMA} document"),
        ({"schema": CHECKPOINT_SCHEMA, "previous": []}, f"not a {CHECKPOINT_SCHEMA} document"),
        ({**_GOOD, "previous": {}}, "previous is not a list of digests"),
        ({**_GOOD, "previous": ["sha256:12"]}, "previous is not a list of digests"),
        ({**_GOOD, "events": []}, "events does not map event ids to digests"),
        ({**_GOOD, "events": {"EE-1": "sha256:" + "0" * 64}}, "events does not map"),
        ({**_GOOD, "events": {"EE-" + "0" * 16: 1}}, "events does not map"),
        ('{"schema": "a", "schema": "b"}', "cannot be used"),
    ],
)
def test_a_malformed_checkpoint_is_a_problem(tmp_path: Path, text: Any, why: str) -> None:
    log = EvidenceLog(tmp_path)
    if isinstance(text, str):
        path = _write(log, {}, "CP-" + "0" * 16 + ".json")
        path.write_text(text, encoding="utf-8")
    else:
        _write(log, text)
    assert why in _messages(_check(log))


def test_a_renamed_or_edited_checkpoint_is_a_problem(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    event = _add(log, "a")
    _checkpoint(log)
    (path,) = _files(log)
    document = json.loads(path.read_text(encoding="utf-8"))
    del document["events"][event.stem]  # the event is taken off the list
    path.write_text(json.dumps(document), encoding="utf-8")
    event.unlink()
    assert "its name does not match its content" in _messages(_check(log))
    assert _check(log).unlisted == ()


def test_other_files_in_the_folder_are_not_read(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    _add(log, "a")
    head = _checkpoint(log)
    for name in ("README.md", ".CP-0000000000000000.json-x.tmp", "CP-00.json"):
        (log.directory / "checkpoints" / name).write_text("{", encoding="utf-8")
    assert _check(log, head).problems == ()


def test_a_linked_checkpoint_is_not_followed(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    _add(log, "a")
    _checkpoint(log)
    (path,) = _files(log)
    elsewhere = tmp_path / "elsewhere.json"
    path.rename(elsewhere)
    try:
        path.symlink_to(elsewhere)
    except OSError:
        pytest.skip("this file system has no symbolic links")
    assert "a symbolic link" in _messages(_check(log))
