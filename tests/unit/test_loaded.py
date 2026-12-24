"""Whether the modules of the running interpreter are the source of a project."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType

from ykn.catalog.build import SourceFile
from ykn.evidence.loaded import Loaded

CODE = b"def period(a):\n    return a\n"


def _loaded(file: str | None) -> ModuleType:
    module = ModuleType("mylib.orbit")
    module.__file__ = file
    return module


def test_only_other_code_is_another_copy(tmp_path: Path) -> None:
    root = tmp_path / "project"
    source = root / "src" / "mylib" / "orbit.py"
    source.parent.mkdir(parents=True)
    source.write_bytes(CODE)
    found = Loaded(root, [SourceFile("src/mylib/orbit.py", "src", CODE)])

    def asked(file: Path | str | None, symbol: str = "mylib.orbit.period") -> str | None:
        named = None if file is None else str(file)
        return found.other_copy([symbol], {"mylib.orbit": _loaded(named)})

    copy = tmp_path / "copy.py"
    assert asked(source) is None
    assert asked(root / "src" / ".." / "src" / "mylib" / "orbit.py") is None
    copy.write_bytes(b"# installed\r\n" + CODE.replace(b"\n", b"\r\n"))
    assert asked(copy) is None
    other = tmp_path / "other.py"
    other.write_bytes(CODE.replace(b"return a", b"return a + 0"))
    assert asked(other) == f"{other} is not the code of src/mylib/orbit.py"
    assert asked(other, "mylib.orbit.Orbit.period") == asked(other)
    broken = tmp_path / "broken.py"
    broken.write_bytes(b"def period(a:\n")
    assert asked(broken) is not None
    assert asked(tmp_path / "absent.py") is not None


def test_what_is_not_known_is_not_called_another_copy(tmp_path: Path) -> None:
    found = Loaded(tmp_path, [SourceFile("src/mylib/orbit.py", "src", CODE)])
    asked = ["mylib.orbit.period"]
    assert found.other_copy(asked, {}) is None  # the test did not import it
    assert found.other_copy(asked, {"mylib.orbit": _loaded(None)}) is None
    assert found.other_copy(["numpy.sin"], {"numpy": _loaded("/numpy.py")}) is None
    assert found.other_copy([], {}) is None
    unread = Loaded(tmp_path, [SourceFile("src/mylib/orbit.py", "src", None)])
    assert unread.other_copy(asked, {"mylib.orbit": _loaded(__file__)}) is not None
