"""Dirty work tree detection read from ``.git`` (ROADMAP P3.5).

The reader in :mod:`ykn.evidence.worktree` spawns no process. These tests
build fixture repositories with the ``git`` command (skipped when it is not
installed) and compare the reader's answer with the situation they set up.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from ykn.evidence.worktree import work_tree_state

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git is not installed")


def _git(repo: Path, *args: str) -> str:
    assert GIT is not None
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(repo.parent),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }
    done = subprocess.run(
        [GIT, *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    )
    return done.stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (root / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (root / ".gitignore").write_text("*.log\nbuild/\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    # Let the index become older than any later edit in the same second.
    time.sleep(0.01)
    return root


def test_a_fresh_commit_is_clean(repo: Path) -> None:
    state = work_tree_state(repo)
    assert state.status == "clean", state.reasons
    assert state.head == _git(repo, "rev-parse", "HEAD").strip()
    assert state.top == repo.as_posix()


def test_clean_is_read_from_a_subdirectory(repo: Path) -> None:
    assert work_tree_state(repo / "src").status == "clean"


def test_packed_objects_and_refs_are_read(repo: Path) -> None:
    (repo / "src" / "b.py").write_text("y = 2\n" * 50, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "second")
    (repo / "src" / "b.py").write_text("y = 3\n" + "y = 2\n" * 50, encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "third")  # gives git a delta to pack
    _git(repo, "gc", "-q", "--aggressive")
    assert not list((repo / ".git" / "objects").glob("??/*")), "objects were not packed"
    state = work_tree_state(repo)
    assert state.status == "clean", state.reasons
    assert state.head == _git(repo, "rev-parse", "HEAD").strip()


def test_an_unstaged_edit_is_dirty(repo: Path) -> None:
    (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    state = work_tree_state(repo)
    assert state.status == "dirty"
    assert any("src/a.py" in r for r in state.reasons)


def test_an_edit_hidden_by_size_and_time_is_judged_as_git_judges_it(repo: Path) -> None:
    """Same size, mtime set back before the index: the reader may be stricter than Git.

    Whether Git takes its stat shortcut here depends on the platform's change time
    and inode fields and on timestamp granularity (on Windows CI it sometimes says
    clean, sometimes dirty). The module promises only the conservative direction:
    it never reports clean when Git reports a change.
    """
    path = repo / "src" / "a.py"
    before = path.stat()
    path.write_text("x = 9\n", encoding="utf-8")
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    state = work_tree_state(repo)  # read first: git status may refresh the index
    porcelain = _git(repo, "status", "--porcelain")
    assert state.status in ("clean", "dirty")
    if porcelain.strip():
        assert state.status == "dirty"


def test_a_staged_change_is_dirty(repo: Path) -> None:
    (repo / "src" / "a.py").write_text("x = 3\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")
    state = work_tree_state(repo)
    assert state.status == "dirty"
    assert "staged, modified: src/a.py" in state.reasons


def test_untracked_files_are_dirty_and_ignored_ones_are_not(repo: Path) -> None:
    (repo / "debug.log").write_text("noise", encoding="utf-8")
    (repo / "build").mkdir()
    (repo / "build" / "out.bin").write_bytes(b"\0")
    assert work_tree_state(repo).status == "clean"
    (repo / "notes.txt").write_text("new", encoding="utf-8")
    state = work_tree_state(repo)
    assert state.status == "dirty"
    assert state.reasons == ("untracked: notes.txt",)


def test_info_exclude_and_nested_gitignore(repo: Path) -> None:
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text("secret.txt\n", encoding="utf-8")
    (repo / "secret.txt").write_text("s", encoding="utf-8")
    (repo / "src" / ".gitignore").write_text("*.tmp\n!keep.tmp\n", encoding="utf-8")
    _git(repo, "add", "src/.gitignore")
    _git(repo, "commit", "-q", "-m", "ignore")
    (repo / "src" / "x.tmp").write_text("t", encoding="utf-8")
    assert work_tree_state(repo).status == "clean"
    (repo / "src" / "keep.tmp").write_text("t", encoding="utf-8")
    assert work_tree_state(repo).reasons == ("untracked: src/keep.tmp",)


def test_a_deleted_file_is_dirty(repo: Path) -> None:
    (repo / "src" / "a.py").unlink()
    state = work_tree_state(repo)
    assert state.status == "dirty"
    assert any("deleted" in r and "src/a.py" in r for r in state.reasons)


_NO_EXEC_BIT = pytest.mark.skipif(
    os.name == "nt", reason="Windows has no executable bit and git sets core.filemode=false"
)


@_NO_EXEC_BIT
def test_a_mode_change_is_dirty(repo: Path) -> None:
    (repo / "run.sh").chmod(0o755)
    state = work_tree_state(repo)
    assert state.status == "dirty"
    assert any("run.sh" in r for r in state.reasons)


@_NO_EXEC_BIT
def test_a_mode_change_is_ignored_when_core_filemode_is_false(repo: Path) -> None:
    _git(repo, "config", "core.filemode", "false")
    (repo / "run.sh").chmod(0o755)
    assert _git(repo, "status", "--porcelain") == ""
    assert work_tree_state(repo).status == "clean"


def test_a_merge_in_progress_is_dirty(repo: Path) -> None:
    (repo / ".git" / "MERGE_HEAD").write_text(_git(repo, "rev-parse", "HEAD"), encoding="utf-8")
    assert "operation in progress: MERGE_HEAD" in work_tree_state(repo).reasons


def test_a_merge_conflict_is_dirty(repo: Path) -> None:
    _git(repo, "checkout", "-q", "-b", "side")
    (repo / "src" / "a.py").write_text("x = 'side'\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "side")
    _git(repo, "checkout", "-q", "main")
    (repo / "src" / "a.py").write_text("x = 'main'\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "main")
    with pytest.raises(subprocess.CalledProcessError):
        _git(repo, "merge", "-q", "side")
    reasons = work_tree_state(repo).reasons
    assert "unmerged: src/a.py" in reasons


def test_a_repository_without_commits(tmp_path: Path) -> None:
    root = tmp_path / "empty"
    root.mkdir()
    _git(root, "init", "-q")
    assert work_tree_state(root).status == "clean"
    (root / "a.txt").write_text("a", encoding="utf-8")
    assert work_tree_state(root).reasons == ("untracked: a.txt",)
    _git(root, "add", "a.txt")
    assert work_tree_state(root).reasons == ("staged, new file: a.txt",)


def test_a_linked_worktree_is_read(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", "-q", str(linked), "-b", "other")
    assert (linked / ".git").is_file()
    assert work_tree_state(linked).status == "clean"
    (linked / "new.txt").write_text("n", encoding="utf-8")
    assert work_tree_state(linked).status == "dirty"


def test_outside_a_repository_is_unknown(tmp_path: Path) -> None:
    lone = tmp_path / "lone"
    lone.mkdir()
    state = work_tree_state(lone)
    if state.status != "unknown":
        pytest.skip("the temporary directory is itself inside a Git work tree")
    assert state.reasons == ("not inside a Git work tree",)


def test_a_corrupt_index_is_unknown(repo: Path) -> None:
    (repo / ".git" / "index").write_bytes(b"DIRC" + b"\0" * 40)
    assert work_tree_state(repo).status == "unknown"


def test_the_reader_agrees_with_git_status_on_this_repository() -> None:
    root = Path(__file__).resolve().parents[2]
    if not (root / ".git").exists():
        pytest.skip("not run from a Git checkout")
    porcelain = _git(root, "status", "--porcelain")
    state = work_tree_state(root)
    assert state.status in ("clean", "dirty")
    assert (state.status == "clean") == (porcelain.strip() == "")
