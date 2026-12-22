"""Run manifests without pytest: what is read, what is lost, what is left out (ADR-0037)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import digest
from ykn.evidence.manifests import (
    RUN_SCHEMA,
    left_out,
    lost_failures,
    marked_tests,
    not_collected,
    read_runs,
    run_notes,
    write_run,
)
from ykn.evidence.store import EvidenceLog

CODE = "sha256:" + "a" * 64
EV = "EV-" + "1" * 16


def _row(test: str = "test_a.py::test_x", **fields: Any) -> dict[str, Any]:
    return {
        "test": test,
        "claim_id": "pkg.f#c",
        "kind": "code_test",
        "subject_revision": CODE,
        "outcome": "pass",
        "reason": None,
        "records": {},
        **fields,
    }


def _document(*rows: dict[str, Any], at: int = 0, **fields: Any) -> dict[str, Any]:
    return {
        "session": f"{at:032x}",
        "finished_at": f"2026-12-23T10:00:{at:02}Z",
        "selection": {"targets": [], "keyword": "", "markers": ""},
        "not_collected": [],
        "tests": list(rows),
        **fields,
    }


def _runs(root: Path, *documents: dict[str, Any]) -> Any:
    log = EvidenceLog(root)
    for document in documents:
        write_run(log, document, None)
    runs, problems = read_runs(log)
    assert problems == []
    assert len(runs) == len(documents)
    return runs


ONE_FILE = {"selection": {"targets": ["test_b.py"], "keyword": "", "markers": ""}}


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "ykn-run/2"},
        {"more": 1},
        {"session": "ABC"},
        {"session": 7},
        {"finished_at": None},
        {"not_collected": "a.py"},
        {"not_collected": [1]},
        {"selection": []},
        {"selection": {"targets": [], "keyword": ""}},
        {"selection": {"targets": "a.py", "keyword": "", "markers": ""}},
        {"selection": {"targets": [], "keyword": None, "markers": ""}},
        {"tests": {}},
        {"tests": ["text"]},
        {"tests": [{**_row(), "more": 1}]},
        {"tests": [_row(test=1)]},
        {"tests": [_row(claim_id=None)]},
        {"tests": [_row(outcome="skipped")]},
        {"tests": [_row(records=[EV])]},
        {"tests": [_row(records={EV: "sha256:short"})]},
        {"tests": [_row(records={EV: CODE, EV + "2": 1})]},
        {"tests": [_row(subject_revision=1)]},
        {"tests": [_row(reason=1)]},
        {"tests": [_row(), _row(outcome=None)]},
    ],
)
def test_a_document_that_is_no_manifest_is_refused(change: dict[str, Any], tmp_path: Path) -> None:
    document = {"schema": RUN_SCHEMA, **_document(_row()), "attestation": None, **change}
    folder = tmp_path / ".science" / "evidence" / "runs"
    folder.mkdir(parents=True)
    name = f"RUN-{digest(document).removeprefix('sha256:')[:16]}.json"
    (folder / name).write_text(json.dumps(document), encoding="utf-8")
    runs, problems = read_runs(EvidenceLog(tmp_path))
    assert (runs, len(problems)) == ([], 1)
    assert "the run manifest cannot be used" in problems[0][1]
    if set(change) - {"schema", "more"}:  # nor would it be written
        with pytest.raises(ValueError, match="run manifest"):
            write_run(EvidenceLog(tmp_path), {**_document(_row()), **change}, None)


def test_a_link_and_a_foreign_file_are_not_read(tmp_path: Path) -> None:
    log = EvidenceLog(tmp_path)
    name = write_run(log, _document(_row()), None)
    folder = tmp_path / ".science" / "evidence" / "runs"
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    assert [run.run_id for run in read_runs(log)[0]] == [name]
    if os.name == "posix":
        target = tmp_path / "elsewhere.json"
        (folder / f"{name}.json").rename(target)
        (folder / f"{name}.json").symlink_to(target)
        runs, problems = read_runs(log)
        assert (runs, "a symbolic link" in problems[0][1]) == ([], True)


def test_a_failure_is_lost_when_neither_its_record_nor_its_artifact_is_there(
    tmp_path: Path,
) -> None:
    log = EvidenceLog(tmp_path)
    _, artifact = log.write_artifact(b"{}")
    gone = "sha256:" + "b" * 64

    def lost(recorded: set[str], **fields: Any) -> list[str]:
        row = _row(outcome="fail", **fields)
        runs = _runs(tmp_path / str(len(list(tmp_path.iterdir()))), _document(row))
        return [message for _, message in lost_failures(log, runs, recorded)]

    assert lost({EV}, records={EV: gone}) == []
    assert lost(set(), records={EV: artifact}) == []
    (said,) = lost(set(), records={EV: gone})
    assert said == f"test_a.py::test_x failed for pkg.f#c and its record {EV} is gone"
    (said,) = lost(set(), records={})
    assert said == "test_a.py::test_x failed for pkg.f#c and it was never recorded"
    # a method that has no revision gets no record, so none is missing
    assert lost(set(), records={}, subject_revision=None) == []


def test_only_tests_without_a_verdict_on_this_code_are_left_out(tmp_path: Path) -> None:
    rows = [
        _row("t::passed"),
        _row("t::failed", outcome="fail"),
        _row("t::skipped", outcome="not_run", reason="slow"),
        _row("t::odd", outcome="inconclusive"),
        _row("t::away", outcome="deselected"),
        _row("t::ran_elsewhere", outcome="deselected"),
        _row("t::old", outcome="deselected", subject_revision="sha256:" + "c" * 64),
        _row("t::other", outcome="deselected", claim_id="pkg.g#c"),
    ]
    marked = marked_tests(_runs(tmp_path, _document(*rows)))
    assert set(marked) == {"pkg.f#c", "pkg.g#c"}
    found = left_out(marked["pkg.f#c"], CODE, {"t::ran_elsewhere"})
    assert [(t["test"], t["outcome"], t["reason"]) for t in found] == [
        ("t::away", "deselected", None),
        ("t::odd", "inconclusive", None),
        ("t::skipped", "not_run", "slow"),
    ]
    assert left_out(marked["pkg.f#c"], None, set()) == []


def test_the_newest_run_of_the_whole_suite_says_which_tests_there_are(tmp_path: Path) -> None:
    away = _row("t::away", outcome="deselected")
    there = _row("t::there")
    whole_with = _document(away, there, at=1)
    restricted = _document(there, at=2, **ONE_FILE)
    broken = _document(there, at=3, not_collected=["test_c.py"])
    runs = _runs(tmp_path / "a", whole_with, restricted, broken)
    assert [r["test"] for r in marked_tests(runs)["pkg.f#c"]].count("t::away") == 1
    runs = _runs(tmp_path / "b", whole_with, restricted, broken, _document(there, at=4))
    assert "t::away" not in [r["test"] for r in marked_tests(runs)["pkg.f#c"]]
    # and one that came back is there again
    runs = _runs(tmp_path / "c", _document(there, at=4), whole_with, _document(away, at=5))
    assert [r["test"] for r in marked_tests(runs)["pkg.f#c"]].count("t::away") == 2


def test_a_file_stays_unknown_until_a_run_shows_it(tmp_path: Path) -> None:
    broken = _document(at=1, not_collected=["test_c.py"])

    def unknown(name: str, *more: dict[str, Any]) -> list[str]:
        return [file for _, file in not_collected(_runs(tmp_path / name, broken, *more))]

    assert unknown("alone") == ["test_c.py"]
    assert unknown("other file", _document(_row(), at=2, **ONE_FILE)) == ["test_c.py"]
    assert unknown("shown", _document(_row("test_c.py::t"), at=2, **ONE_FILE)) == []
    assert unknown("whole", _document(_row(), at=2)) == []
    assert unknown("before", _document(_row("test_c.py::t"), at=0)) == ["test_c.py"]
    again = _document(at=3, not_collected=["test_c.py"])
    assert unknown("again", _document(_row(), at=2), again) == ["test_c.py"]


def test_the_notes_count_what_no_manifest_tells(tmp_path: Path) -> None:
    runs = _runs(tmp_path, _document(_row(), at=1, **ONE_FILE))
    session = runs[0].session

    def said(*args: Any) -> list[str]:
        return [note.split(" ", 3)[-1][:40] for note in run_notes(*args, None)]

    assert len(said(runs, {session: 3})) == 2  # it was restricted, and nobody attested it
    (first, *_) = run_notes(runs, {session: 3, None: 2, "f" * 32: 1}, None)
    assert first.startswith("3 record(s) come from a run that left no manifest")
    assert list(run_notes([], {}, None)) == []
    many = [
        _document(_row(), at=i, selection={"targets": [f"t{i}.py"], "keyword": "", "markers": ""})
        for i in range(5)
    ]
    notes = list(run_notes(_runs(tmp_path / "many", *many), {}, None))
    assert "(t0.py; t1.py; t2.py; ...)" in notes[0]
