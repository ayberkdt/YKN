"""Files are written whole, and others on the machine can read them."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from ykn._core.files import write_whole

posix = pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@posix
def test_a_new_file_has_the_usual_permissions(tmp_path: Path) -> None:
    """Found on a first run: pyproject.toml could be read by its owner alone afterwards."""
    old = os.umask(0o022)
    try:
        write_whole(tmp_path / "deep" / "new.json", b"{}\n")
        os.umask(0o077)
        write_whole(tmp_path / "private.json", b"{}\n")
    finally:
        os.umask(old)
    assert _mode(tmp_path / "deep" / "new.json") == 0o644
    assert _mode(tmp_path / "private.json") == 0o600


@posix
def test_a_file_that_is_there_keeps_its_permissions(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    path.write_bytes(b"old")
    path.chmod(0o664)
    write_whole(path, b"[tool.ykn]\r\n")
    assert (_mode(path), path.read_bytes()) == (0o664, b"[tool.ykn]\r\n")


def test_what_fails_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "kept.json"
    path.write_bytes(b"old")

    def full(*_: object) -> None:
        raise OSError("no space left on device")

    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError, match="no space"):
        write_whole(path, b"new")
    assert [p.name for p in tmp_path.iterdir()] == ["kept.json"]
    assert path.read_bytes() == b"old"


def test_a_directory_is_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``--output .`` was a ValueError once, which no command expects."""
    monkeypatch.chdir(tmp_path)
    for place in (Path(), tmp_path, Path("..")):
        with pytest.raises(IsADirectoryError):
            write_whole(place, b"")
    assert list(tmp_path.iterdir()) == []
