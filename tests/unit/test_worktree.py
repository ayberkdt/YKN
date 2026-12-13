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


# --- line-end conversion (core.autocrlf, .gitattributes) ----------------------------------------
#
# Git for Windows sets core.autocrlf=true in its system configuration, so a clean checkout has
# CRLF in the work tree and LF in the index. The fixtures below write a system configuration of
# their own (GIT_CONFIG_SYSTEM) and give the reader the same environment as the git commands, so
# that both see the same configuration; `git status` is the oracle.


def _crlf_env(tmp_path: Path, system: str | None) -> dict[str, str]:
    (tmp_path / "global.gitconfig").write_text("", encoding="utf-8")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path),
        "GIT_CONFIG_GLOBAL": str(tmp_path / "global.gitconfig"),
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }
    if system is None:
        env["GIT_CONFIG_NOSYSTEM"] = "1"
    else:
        path = tmp_path / f"system-{abs(hash(system))}.gitconfig"
        path.write_text(system, encoding="utf-8")
        env["GIT_CONFIG_SYSTEM"] = str(path)
    return env


def _run(repo: Path, env: dict[str, str], *args: str) -> str:
    assert GIT is not None
    done = subprocess.run(
        [GIT, *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    )
    return done.stdout


def _status(repo: Path, env: dict[str, str]) -> str:
    """`git status` without refreshing the index, so the reader still has to hash."""
    return _run(repo, env, "--no-optional-locks", "status", "--porcelain").strip()


def _touch(repo: Path, *names: str) -> None:
    """Move the modification time forward: the stat shortcut no longer applies."""
    later = time.time() + 5
    for name in names:
        os.utime(repo / name, (later, later))


FILES = {
    "src/a.py": b"x = 1\ny = 2\n",
    "README.md": b"# title\n\ntext\n",
    "data.bin": b"\x00\x01\x02\nnot text\n",
}

AUTOCRLF = "[core]\n\tautocrlf = true\n"


@pytest.fixture
def crlf_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """Committed with ``git -c core.autocrlf=true``, then checked out again: CRLF on disk."""
    root = tmp_path / "crlf"
    root.mkdir()
    env = _crlf_env(tmp_path, AUTOCRLF)
    _run(root, env, "init", "-q", "-b", "main")
    for name, data in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    _run(root, env, "-c", "core.autocrlf=true", "add", ".")
    _run(root, env, "-c", "core.autocrlf=true", "commit", "-q", "-m", "init")
    for name in FILES:
        (root / name).unlink()
    _run(root, env, "-c", "core.autocrlf=true", "checkout", "--", ".")
    assert (root / "src" / "a.py").read_bytes() == b"x = 1\r\ny = 2\r\n"
    assert (root / "data.bin").read_bytes() == FILES["data.bin"]  # binary: not converted
    _touch(root, *FILES)
    return root, env


def test_an_autocrlf_checkout_is_clean(crlf_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = crlf_repo
    state = work_tree_state(root, environ=env)
    assert _status(root, env) == ""
    assert state.status == "clean", state.reasons


def test_an_autocrlf_checkout_read_without_autocrlf_is_dirty(
    crlf_repo: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    """The conservative direction: without the setting the CRLF files differ from the index."""
    root, _ = crlf_repo
    plain = _crlf_env(tmp_path, None)
    state = work_tree_state(root, environ=plain)
    assert state.status == "dirty"
    assert "modified: src/a.py" in state.reasons
    assert "src/a.py" in _status(root, plain)


def test_an_edit_in_an_autocrlf_checkout_is_dirty(crlf_repo: tuple[Path, dict[str, str]]) -> None:
    root, env = crlf_repo
    (root / "src" / "a.py").write_bytes(b"x = 1\r\ny = 3\r\n")
    state = work_tree_state(root, environ=env)
    assert state.reasons == ("modified: src/a.py",)
    assert _status(root, env) == "M src/a.py"


@pytest.mark.parametrize(
    "setting",
    [
        "repository",  # git config core.autocrlf true
        "environment",  # GIT_CONFIG_COUNT
        "input",  # core.autocrlf=input converts on the way in as well
    ],
)
def test_autocrlf_is_read_from_every_configuration_source(
    crlf_repo: tuple[Path, dict[str, str]], tmp_path: Path, setting: str
) -> None:
    root, _ = crlf_repo
    env = _crlf_env(tmp_path, None)
    if setting == "repository":
        _run(root, env, "config", "core.autocrlf", "true")
    elif setting == "environment":
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf", GIT_CONFIG_VALUE_0="1")
    else:
        _run(root, env, "config", "core.autocrlf", "input")
    assert _status(root, env) == ""
    assert work_tree_state(root, environ=env).status == "clean"


def test_an_include_makes_autocrlf_unknown_and_the_answer_conservative(
    crlf_repo: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    root, _ = crlf_repo
    env = _crlf_env(tmp_path, AUTOCRLF + "[include]\n\tpath = elsewhere.gitconfig\n")
    assert _status(root, env) == ""  # git follows the (missing) include and still converts
    assert work_tree_state(root, environ=env).status == "dirty"  # the reader does not


@pytest.fixture
def lf_repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """Committed with LF and without core.autocrlf; attributes decide the conversion."""
    root = tmp_path / "attrs"
    root.mkdir()
    env = _crlf_env(tmp_path, None)
    _run(root, env, "init", "-q", "-b", "main")
    (root / ".gitattributes").write_bytes(
        b"* text=auto eol=lf\n*.dat -text\n*.raw binary\nkeep/*.txt text\n*.flt filter=demo\n"
    )
    for name in ("a.py", "b.dat", "c.raw", "keep/d.txt", "e.flt"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"one\ntwo\n")
    _run(root, env, "add", ".")
    _run(root, env, "commit", "-q", "-m", "init")
    return root, env


def _crlf_and_add(root: Path, env: dict[str, str], name: str) -> None:
    """Rewrite ``name`` with CRLF and stage it: the index keeps the converted blob (if any)

    but records the CRLF size, as after a checkout that wrote CRLF. Git compares sizes
    before content, so without the ``add`` both Git and the reader say modified.
    """
    (root / name).write_bytes(b"one\r\ntwo\r\n")
    _run(root, env, "add", name)
    _touch(root, name)


@pytest.mark.parametrize(
    ("name", "clean"),
    [
        ("a.py", True),  # text=auto: CRLF is normalised, as git add did
        ("keep/d.txt", True),  # text (a later rule)
        ("b.dat", False),  # -text: git add stages the CRLF bytes
        ("c.raw", False),  # binary macro: -text
    ],
)
def test_gitattributes_text_and_eol(
    lf_repo: tuple[Path, dict[str, str]], name: str, clean: bool
) -> None:
    root, env = lf_repo
    _crlf_and_add(root, env, name)
    state = work_tree_state(root, environ=env)
    porcelain = _status(root, env)
    assert (porcelain == "") is clean, porcelain
    assert (state.status == "clean") is clean, state.reasons


def test_an_unapplied_filter_attribute_stays_conservative(
    lf_repo: tuple[Path, dict[str, str]],
) -> None:
    root, env = lf_repo
    _crlf_and_add(root, env, "e.flt")
    assert _status(root, env) == ""  # git ignores a filter without a driver
    state = work_tree_state(root, environ=env)
    assert state.status == "dirty"
    assert state.reasons == ("modified: e.flt (filter is not applied by this reader)",)


def test_a_crlf_already_in_the_index_is_kept_with_autocrlf(tmp_path: Path) -> None:
    """Git's "safer autocrlf": a blob committed with CRLF is compared without conversion."""
    root = tmp_path / "kept"
    root.mkdir()
    plain = _crlf_env(tmp_path, None)
    _run(root, plain, "init", "-q", "-b", "main")
    (root / "w.txt").write_bytes(b"one\r\ntwo\r\n")
    _run(root, plain, "add", ".")
    _run(root, plain, "commit", "-q", "-m", "crlf")
    _touch(root, "w.txt")
    env = _crlf_env(tmp_path, AUTOCRLF)
    assert _status(root, env) == ""
    assert work_tree_state(root, environ=env).status == "clean"
    # With the text attribute every CRLF is converted, so the committed CRLF blob differs.
    (root / ".git" / "info").mkdir(exist_ok=True)
    (root / ".git" / "info" / "attributes").write_bytes(b"*.txt text\n")
    state = work_tree_state(root, environ=env)
    assert (state.status == "dirty") is ("w.txt" in _status(root, env))
