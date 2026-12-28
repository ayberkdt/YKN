"""One function cannot hold up all the others, whatever the system (ADR-0056)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from ykn._core import patience as clock
from ykn._core.config import ProjectConfig
from ykn._core.patience import TooLong, go_on, patience
from ykn.catalog.build import SourceFile
from ykn.catalog.calls import CallIndex
from ykn.cli import main
from ykn.reading.project import Sources


class Clock:
    """A clock that goes on by a second whenever somebody looks at it."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        self.now += 1.0
        return self.now


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> Clock:
    own = Clock()
    monkeypatch.setattr(clock, "time", own)
    return own


def test_without_a_limit_nothing_ends(quick: Clock) -> None:
    turns(1000)
    assert quick.now == 0.0, "it does not even look at the clock"


def test_the_time_is_up(quick: Clock) -> None:
    with patience(5):
        turns(5)
        with pytest.raises(TooLong, match=r"^it takes longer than 5 seconds$"):
            go_on()
    go_on()  # behind it there is no limit any more


def turns(count: int) -> None:
    for _ in range(count):
        go_on()


@pytest.mark.parametrize(("outside", "inside"), [(3, 100), (100, 3), (3, None)])
def test_what_is_inside_gets_no_more_than_the_whole_has(
    quick: Clock, outside: float, inside: float | None
) -> None:
    with patience(outside), patience(inside), pytest.raises(TooLong, match="than 3 seconds"):
        turns(10)


def test_every_thread_has_its_own() -> None:
    """A signal reaches the main thread only; this does not care where it is."""
    said: list[str] = []

    def work(seconds: float | None) -> None:
        try:
            with patience(seconds):
                end = time.monotonic() + 0.3
                while time.monotonic() < end:
                    go_on()
            said.append("done")
        except TooLong as late:
            said.append(str(late))

    threads = [threading.Thread(target=work, args=(own,)) for own in (0.05, None)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(said) == ["done", "it takes longer than 0.05 seconds"]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', "utf-8")
    many = "\n".join(f"    x = x + {k}" for k in range(60))
    source = f'''def long(x):
    """``y = x + 1770``"""
{many}
    return x


def short(x):
    """``y = 2*x``"""
    return x + x
'''
    (tmp_path / "src" / "own.py").write_text(source, "utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_function_that_takes_too_long_is_left_aside(
    project: Path, quick: Clock, capsys: pytest.CaptureFixture[str]
) -> None:
    """The others are asked as before, and what was left aside is said."""
    assert main(["docs", "--all", "--seconds", "50"]) == 0
    said = capsys.readouterr().out
    assert "  own.long: it takes longer than 50 seconds (--seconds gives it more)\n" in said
    assert "  own.short\n" in said
    assert main(["docs", "own.long", "--seconds", "50"]) == 3
    assert "not read: it takes longer than 50 seconds" in capsys.readouterr().out


def test_with_time_enough_it_is_asked_like_any_other(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["docs", "own.long", "--seconds", "999"]) == 0
    assert "the code computes it, by exact algebra" in capsys.readouterr().out


def test_exact_algebra_that_takes_too_long_leaves_the_rest_as_it_is(
    project: Path, quick: Clock, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def endless(*_: object) -> None:
        while True:
            go_on()

    monkeypatch.setattr("ykn.commands.docs.derived", endless)
    assert main(["docs", "short", "--seconds", "900"]) == 0
    said = capsys.readouterr().out
    assert "the code computes it, at 12 random inputs" in said
    assert "in exact algebra it takes longer than 900 seconds" in said


def test_reading_one_function_ends_as_well(
    project: Path, quick: Clock, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["read", "long", "--seconds", "20"]) == 3
    said = capsys.readouterr().err
    assert "long is left aside: it takes longer than 20 seconds (--seconds gives it more)" in said
    assert main(["read", "long"]) == 0


def test_modules_that_import_each_other_with_a_star() -> None:
    """Each of twelve modules takes everything of the other eleven, as in qutip 5.

    Along every way that leads through them a name would be looked for some 10^8 times.
    """
    names = [f"m{k}" for k in range(12)]
    files = {
        f"src/pkg/{name}.py": "".join(
            f"from .{other} import *\n" for other in names if other != name
        )
        for name in names
    }
    files["src/pkg/__init__.py"] = "from .m0 import *\n"
    files["src/pkg/m7.py"] += "from numpy import *\n\ndef own(x):\n    return x\n"
    index = CallIndex([SourceFile(path, "src", text.encode()) for path, text in files.items()])
    with patience(10):
        begin = time.monotonic()
        assert (index.meaning("pkg", "own").kind, index.meaning("pkg", "own").name) == (
            "project",
            "pkg.m7.own",
        )
        assert index.meaning("pkg.m3", "own").name == "pkg.m7.own"
        assert index.meaning("pkg", "sin").kind == "external"
        assert index.meaning("pkg", "sin").name == "numpy.sin"
        assert index.meaning("pkg", "len").kind in ("builtin", "unknown")
        assert time.monotonic() - begin < 5


def test_what_no_module_has_is_unknown_and_not_endless(tmp_path: Path) -> None:
    (tmp_path / "src" / "two").mkdir(parents=True)
    own = tmp_path / "src" / "two"
    (own / "__init__.py").write_text("from .a import *\n", "utf-8")
    (own / "a.py").write_text("from .b import *\nfrom .b import lost\n", "utf-8")
    (own / "b.py").write_text("from .a import *\nfrom .a import lost\n", "utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path, roots=("src",))).index
    assert index.meaning("two", "nowhere").kind == "unknown"
    assert index.meaning("two", "lost").kind == "unknown"
