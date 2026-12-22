"""Run manifests without pytest: what is read, what is lost, what is left out (ADR-0037)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import digest
from ykn.evidence.manifests import (
    NO_SELECTION,
    RUN_SCHEMA,
    Run,
    TestFiles,
    left_out,
    lost_failures,
    read_runs,
    run_notes,
    write_run,
)
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import file_digests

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
        "rootdir": ".",
        "selection": dict(NO_SELECTION),
        "collected": {},
        "not_collected": {},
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


def _asked(**fields: Any) -> dict[str, Any]:
    return {**NO_SELECTION, **fields}


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "ykn-run/2"},
        {"more": 1},
        {"session": "ABC"},
        {"session": 7},
        {"finished_at": None},
        {"not_collected": ["a.py"]},
        {"not_collected": {"a.py": 1}},
        {"collected": ["a.py"]},
        {"collected": {"a.py": "sha256:short"}},
        {"collected": {"a.py": None}},
        {"rootdir": 1},
        {"rootdir": "/tmp"},
        {"rootdir": "../elsewhere"},
        {"selection": []},
        {"selection": {"targets": [], "keyword": "", "markers": ""}},
        {"selection": _asked(targets="a.py")},
        {"selection": _asked(keyword=None)},
        {"selection": _asked(options=[None])},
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


OTHER = "sha256:" + "c" * 64


def test_only_tests_without_a_verdict_on_this_code_are_left_out() -> None:
    rows = [
        _row("t::passed"),
        _row("t::failed", outcome="fail"),
        _row("t::skipped", outcome="not_run", reason="slow"),
        _row("t::odd", outcome="inconclusive"),
        _row("t::away", outcome="deselected"),
        _row("t::ran_elsewhere", outcome="deselected"),
        _row("t::moved_on", subject_revision=OTHER),
        _row("t::moved_on_and_ran", subject_revision=OTHER),
        _row("t::moved_on_and_ran"),
        _row("t::moved_on_and_left", outcome="fail", subject_revision=OTHER),
        _row("t::moved_on_and_left", outcome="deselected"),
        _row("t::moved_on_and_judged", subject_revision=None),
    ]
    found = left_out(rows, CODE, {"t::ran_elsewhere", "t::moved_on_and_judged"})
    assert [(t["test"], t["outcome"], t["reason"]) for t in found] == [
        ("t::away", "deselected", None),
        ("t::moved_on", "not_run", "its last recorded run was on other code"),
        ("t::moved_on_and_left", "deselected", None),
        ("t::odd", "inconclusive", None),
        ("t::skipped", "not_run", "slow"),
    ]
    assert left_out(rows, None, set()) == []


class Project:
    """Test files on disk and the runs that looked at them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.documents: list[dict[str, Any]] = []

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def run(self, *rows: dict[str, Any], whole: tuple[str, ...] = (), **fields: Any) -> None:
        base = fields.get("rootdir", ".")
        held = {n: file_digests(self.root, [str(Path(base, n).as_posix())]) for n in whole}
        fields["collected"] = {
            name: next(iter((found or {}).values())) for name, found in held.items()
        }
        self.documents.append(_document(*rows, at=len(self.documents) + 1, **fields))

    def files(self) -> TestFiles:
        runs = [
            Run(f"RUN-{i}", f"runs/{i}", "", document) for i, document in enumerate(self.documents)
        ]
        return TestFiles(reversed(runs), self.root)

    def marked(self) -> list[tuple[str, str]]:
        """``(test, outcome)`` of the one claim, in order."""
        return [(r["test"], r["outcome"]) for r in self.files().marked_tests().get("pkg.f#c", ())]

    def unseen(self) -> list[str]:
        return [unseen.what for unseen in self.files().unseen()]


@pytest.fixture
def project(tmp_path: Path) -> Project:
    found = Project(tmp_path)
    found.write("test_a.py", "first")
    return found


CHANGED = "no run has collected test_a.py whole as it is now"
X, Y = "test_a.py::test_x", "test_a.py::test_y"


def test_the_present_content_of_a_file_says_which_tests_it_has(project: Project) -> None:
    project.run(_row(X), _row(Y), whole=("test_a.py",))
    project.write("test_a.py", "second")  # test_y may still be in it, and others too
    assert (project.marked(), project.unseen()) == ([(X, "pass"), (Y, "pass")], [CHANGED])
    project.run(_row(X))  # the run asked for this test alone
    assert (len(project.marked()), project.unseen()) == (3, [CHANGED])
    project.run(_row(X), whole=("test_a.py",))
    assert (project.marked(), project.unseen()) == ([(X, "pass")] * 3, [])
    project.write("test_a.py", "first")  # back to what the first run saw
    assert (len(project.marked()), project.unseen()) == (4, [])


def test_the_newest_run_that_saw_the_file_whole_counts(project: Project) -> None:
    """A conftest can take a mark away and give it back while the file stays the same."""
    project.run(_row(X), _row(Y), whole=("test_a.py",))
    project.run(_row(X), whole=("test_a.py",))
    assert [test for test, _ in project.marked()] == [X, X]
    project.run(_row(Y), whole=("test_a.py",))
    assert [test for test, _ in project.marked()] == [Y, Y]


def test_a_test_goes_with_its_file(project: Project) -> None:
    project.run(_row(X), whole=("test_a.py",))
    (project.root / "test_a.py").unlink()
    assert (project.marked(), project.unseen()) == ([], [])
    project.run(not_collected={"test_a.py": None})
    assert project.unseen() == []


def test_the_same_name_under_another_root_directory_is_another_file(project: Project) -> None:
    project.write("sub/test_a.py", "first")
    project.run(_row(X), whole=("test_a.py",))
    project.run(_row(Y), whole=("test_a.py",), rootdir="sub")
    # both are called as they are from the project
    assert {test for test, _ in project.marked()} == {X, f"sub/{Y}"}
    assert project.files().named({Y}) == {Y, f"sub/{Y}"}  # a record says what its run said
    (project.root / "sub/test_a.py").unlink()
    assert {test for test, _ in project.marked()} == {X}
    assert project.unseen() == []
    # where the files of a run lie outside the project, nothing can be said about them
    project.run(_row("test_c.py::t"), rootdir=None, not_collected={"test_d.py": None})
    assert {test for test, _ in project.marked()} == {X}
    assert project.unseen() == []


def test_a_file_that_failed_is_unknown_until_a_run_sees_it(project: Project) -> None:
    failed = "test_a.py could not be collected"
    project.run(not_collected={"test_a.py": None})
    assert project.unseen() == [failed]
    (unseen,) = project.files().unseen()
    assert (unseen.path, unseen.claims, unseen.marked) == ("runs/0", frozenset(), True)
    project.run(_row("test_b.py::t"))
    assert project.unseen()[0] == failed
    project.run(_row(X))
    assert project.unseen()[0] == CHANGED
    project.run(whole=("test_a.py",))
    assert project.unseen() == []
    # what one machine cannot import another one can: the content is known already
    project.run(not_collected={"test_a.py": None})
    assert project.unseen() == []
    project.write("test_a.py", "second")
    assert project.unseen() == [failed]


def test_a_skipped_file_counts_when_it_looks_marked(project: Project) -> None:
    said = "test_a.py was skipped as a whole (no numpy)"
    project.run(not_collected={"test_a.py": "no numpy"})
    (unseen,) = project.files().unseen()
    assert (unseen.what, unseen.marked) == (said, False)
    project.write("test_a.py", "@pytest.mark.ykn_claim('pkg.f#c')")
    assert project.files().unseen()[0].marked
    project.write("test_a.py", "a conftest marks it")
    project.run(_row(X), whole=("test_a.py",))
    project.write("test_a.py", "a conftest marks it still")
    project.run(not_collected={"test_a.py": "no numpy"})
    (unseen,) = project.files().unseen()
    assert (unseen.what, unseen.marked, unseen.claims) == (said, True, {"pkg.f#c"})


def test_a_directory_is_unknown_as_long_as_one_of_its_files_is(project: Project) -> None:
    """A conftest that fails, or skips, takes every test below it along."""
    project.write("sub/test_c.py", "text")
    project.write("sub/deep/test_d.py", "text")
    project.write("sub/helper.py", "text")
    project.write("subway/test_e.py", "text")
    project.run(not_collected={"sub": None})
    assert project.unseen() == ["sub could not be collected"]
    project.run(whole=("sub/test_c.py", "subway/test_e.py", "test_a.py"))
    assert project.unseen() == ["sub could not be collected"]
    project.run(whole=("sub/deep/test_d.py",))
    assert project.unseen() == []
    project.run(not_collected={"sub": None})  # another machine; what is in the files is known
    assert project.unseen() == []
    project.write("test_a.py", "second")
    project.run(not_collected={".": None})
    assert project.unseen() == ["the test session could not be collected"]


def test_a_skipped_directory_counts_when_a_file_in_it_looks_marked(project: Project) -> None:
    project.write("sub/test_c.py", "text")
    project.write("sub/test_d.py", "text")
    project.run(not_collected={"sub": "no numpy"})
    (unseen,) = project.files().unseen()
    assert (unseen.what, unseen.marked) == ("sub was skipped as a whole (no numpy)", False)
    project.write("sub/test_d.py", "ykn_claim")
    assert project.files().unseen()[0].marked
    project.run(whole=("sub/test_d.py",))  # that one is known now
    assert not project.files().unseen()[0].marked


def test_a_computed_mark_is_told_once(project: Project) -> None:
    said = "no run has collected test_a.py"
    project.write("test_a.py", "@pytest.mark.ykn_claim(name())\ndef test_x(): pass")
    assert project.unseen() == [said]
    project.run(whole=("test_a.py",))
    assert project.unseen() == []
    project.run(_row(X), whole=("test_a.py",))
    project.write("test_a.py", "@pytest.mark.ykn_claim(name())\ndef test_x(): pass  # now")
    assert project.unseen() == [f"{said} whole as it is now"]


def test_a_file_that_cannot_be_read_is_not_held_against_anyone(project: Project) -> None:
    if os.name != "posix":
        pytest.skip("a symbolic link needs a privilege here")
    project.run(_row(X), whole=("test_a.py",))
    (project.root / "test_a.py").rename(project.root / "real.py")
    (project.root / "test_a.py").symlink_to(project.root / "real.py")
    assert (project.marked(), project.unseen()) == ([(X, "pass")], [])


def test_the_notes_count_what_no_manifest_tells(tmp_path: Path) -> None:
    runs = _runs(tmp_path, _document(_row(), at=1, selection=_asked(targets=["test_b.py"])))
    session = runs[0].session
    assert len(list(run_notes(runs, {session: 3}, None))) == 2  # restricted, and not attested
    (first, *_) = run_notes(runs, {session: 3, None: 2, "f" * 32: 1}, None)
    assert first.startswith("3 record(s) come from a run that left no manifest")
    assert list(run_notes([], {}, None)) == []
    asked = [
        _asked(targets=["a.py"], keyword="b", markers="c", options=["--lf"]),
        *(_asked(targets=[f"t{i}.py"]) for i in range(4)),
    ]
    many = [_document(_row(), at=i, selection=selection) for i, selection in enumerate(asked)]
    notes = list(run_notes(_runs(tmp_path / "many", *many), {}, None))
    assert "(a.py -k b -m c --lf; t0.py; t1.py; ...)" in notes[0]
    notes = list(run_notes(_runs(tmp_path / "three", *many[:3]), {}, None))
    assert "(a.py -k b -m c --lf; t0.py; t1.py)" in notes[0]
    # one run of the whole suite is enough
    whole = _runs(tmp_path / "whole", *many, _document(_row(), at=9))
    assert not any("whole test suite" in note for note in run_notes(whole, {}, None))


def test_the_notes_name_files_that_were_skipped_and_do_not_look_marked(project: Project) -> None:
    for i in range(5):
        project.write(f"test_{i}.py", "text")
    project.run(not_collected={f"test_{i}.py": "no numpy" for i in range(5)})
    files = project.files().unseen()
    (note,) = run_notes([], {}, None, files)
    assert note.startswith("test_0.py was skipped as a whole (no numpy); test_1.py ")
    assert " and 2 more: a test that a conftest marks for a claim there has no verdict" in note
    (note,) = run_notes([], {}, None, files[:3])
    assert "test_2.py was skipped as a whole (no numpy): a test" in note
