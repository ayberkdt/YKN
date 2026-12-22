"""Marks that stand in the text of a test file (ADR-0037), compared with what pytest collects."""

from __future__ import annotations

from pathlib import Path

import pytest

from ykn.evidence.marks import written_tests

pytest_plugins = ["pytester"]

# Every way to write a mark that is read, and some that are not marks at all.
SOURCE = '''
import sys
import unittest

import pytest
from pytest import mark

CLAIM = "pkg.f#named"
TWICE = "pkg.f#one"
if sys.version_info > (4,):
    TWICE = "pkg.f#other"
else:
    BELOW = "pkg.f#below"
KIND: str = "convergence_study"
LATER = mark.ykn_claim(BELOW, kind=KIND)

pytestmark = [mark.filterwarnings("ignore"), mark.ykn_claim("pkg.f#module")]


@pytest.mark.ykn_claim("pkg.f#plain")
def test_plain():
    """mentions @pytest.mark.ykn_claim("pkg.f#text")"""


@mark.ykn_claim(CLAIM, kind="hand_derivation")
@LATER
def test_named():
    pass


@pytest.mark.parametrize("x", [1, pytest.param(2, marks=mark.ykn_claim("pkg.f#case"))])
def test_cases(x):
    pass


@mark.ykn_claim("pkg.f#class")
class TestClass:
    pytestmark = mark.ykn_claim("pkg.f#inside")

    @mark.ykn_claim("pkg.f#method")
    async def test_method(self):
        pass

    class TestInner:
        def test_inner(self):
            pass

    def helper(self):
        pass


class Cases(unittest.TestCase):
    @mark.ykn_claim("pkg.f#unittest")
    def test_case(self):
        pass


class Helper:
    @mark.ykn_claim("pkg.f#nowhere")
    def test_nothing(self):
        pass


try:
    import no_such_module
except ImportError:
    @mark.ykn_claim("pkg.f#fallback")
    def test_fallback():
        pass


@mark.ykn_claim("pkg.f#helper")
def helper():
    pass
'''


def _written(root: Path) -> set[tuple[str, str, str | None]]:
    return {(t.test, t.claim_id, t.kind) for t in written_tests(root)[0]}


def test_the_marks_that_are_read_are_those_that_pytest_collects(
    pytester: pytest.Pytester,
) -> None:
    pytester.path.joinpath("test_a.py").write_text(SOURCE, encoding="utf-8")
    pytester.path.joinpath("pytest.ini").write_text(
        "[pytest]\nmarkers = ykn_claim: a claim\n", encoding="utf-8"
    )

    found: set[tuple[str, str, str | None]] = set()

    class Look:
        def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
            for item in items:
                name = item.nodeid.partition("[")[0]
                for mark in item.iter_markers("ykn_claim"):
                    found.add((name, mark.args[0], mark.kwargs.get("kind", "code_test")))

    pytester.inline_run("--collect-only", "-q", plugins=[Look()])
    assert len(found) == 18  # the mark of the module on seven tests, and eleven others
    assert _written(pytester.path) == found
    assert written_tests(pytester.path)[1] == []


@pytest.mark.parametrize(
    ("claim", "unread"),
    [
        ("f'pkg.{name}#c'", True),
        ("NAME", True),  # assigned twice
        ("", True),
        ("'pkg.f#c', kind=chosen()", False),  # the claim is known, the kind is not
    ],
)
def test_a_computed_claim_names_the_file(claim: str, unread: bool, tmp_path: Path) -> None:
    text = "NAME = 'a#b'\nNAME = 'c#d'\n@pytest.mark.ykn_claim(...)\ndef test_x(): pass\n"
    (tmp_path / "x_test.py").write_text(text.replace("...", claim), encoding="utf-8")
    assert written_tests(tmp_path)[1] == (["x_test.py"] if unread else [])
    assert _written(tmp_path) == (set() if unread else {("x_test.py::test_x", "pkg.f#c", None)})


def test_one_computed_mark_does_not_hide_the_others(tmp_path: Path) -> None:
    text = (
        "@pytest.mark.ykn_claim('pkg.f#c', kind=chosen())\n@pytest.mark.ykn_claim('pkg.f#c')\n"
        "@pytest.mark.ykn_claim(NAME)\ndef test_x(): pass\n"
    )
    (tmp_path / "test_a.py").write_text(text, encoding="utf-8")
    test = ("test_a.py::test_x", "pkg.f#c")
    assert _written(tmp_path) == {(*test, None), (*test, "code_test")}
    assert written_tests(tmp_path)[1] == ["test_a.py"]


def test_only_the_files_that_pytest_looks_at_are_read(tmp_path: Path) -> None:
    text = "@pytest.mark.ykn_claim('pkg.f#c')\ndef test_x(): pass\n"
    places = {
        "test_a.py": True,
        "tests/deep/b_test.py": True,
        "conftest.py": False,
        "tests/helpers.py": False,
        "test_notes.txt": False,
        ".hidden/test_c.py": False,
        "build/test_c.py": False,
        "node_modules/x/test_c.py": False,
        "pkg.egg-info/test_c.py": False,
        "mine/test_c.py": False,  # an environment under a name of its own
    }
    for name in (*places, "mine/pyvenv.cfg"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert {t.file for t in written_tests(tmp_path)[0]} == {n for n, read in places.items() if read}


def test_a_file_that_cannot_be_parsed_is_named_when_it_has_the_marker(tmp_path: Path) -> None:
    (tmp_path / "test_a.py").write_text("ykn_claim(", encoding="utf-8")
    (tmp_path / "test_b.py").write_text("(", encoding="utf-8")
    (tmp_path / "test_c.py").write_bytes(b"ykn_claim \x00")
    (tmp_path / "test_d.py").write_bytes(b"# ykn_claim" + b" " * (2 * 1024 * 1024))
    assert written_tests(tmp_path) == ([], ["test_a.py", "test_c.py"])
    assert written_tests(tmp_path / "nowhere") == ([], [])
