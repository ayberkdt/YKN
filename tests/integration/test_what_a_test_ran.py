"""The code that a test ran, and the test that ran it, are the ones that its record names.

Both were found with a first claim made in a new project. A test that imported an installed copy
of the project was recorded for the source beside it, so broken source was ``supported``. And a
failure stayed after the wrong expected value behind it was corrected, because the value is part
of the name that pytest gives the case.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.evidence.audit import run_audit

CLAIM = "mylib.orbit.square#main"
SOURCE = '''"""Orbits."""


def square(a):
    """a times a"""
    return times(a, a)


def times(a, b):
    return a * b
'''
SIDE = """{
  "schema_version": "1.3",
  "method_id": "mylib.orbit.square",
  "implementations": [{"symbol": "mylib.orbit.square"}],
  "citations": [],
  "required_claims": [
    {
      "claim_id": "mylib.orbit.square#main",
      "proposition": "the square of a",
      "scope": {"a": {"points": [2, 3]}},
      "requirement": {"kind": "code_test"}
    }
  ]
}
"""
TEST = """import pytest
from ykn.evidence.pytest_plugin import observe

from mylib.orbit import square

CASES = [(2, {two}), (3, {three})]


@pytest.mark.ykn_claim("mylib.orbit.square#main")
@pytest.mark.parametrize("a, expected", CASES)
def test_square(a, expected):
    observe("a", a)
    assert square(a) == expected
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    for name, text in {
        "pyproject.toml": '[tool.ykn]\nroots = ["src"]\nsidecars = ["claims/*.json"]\n',
        "src/mylib/__init__.py": "",
        "src/mylib/orbit.py": SOURCE,
        "claims/square.json": SIDE,
        "tests/test_square.py": TEST.format(two=4, three=9),
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _run(root: Path, *path: Path) -> str:
    """Run the tests in their own process, with ``path`` before everything else."""
    ykn = Path(sys.modules["ykn"].__file__ or "").parents[1]
    environment = {k: v for k, v in os.environ.items() if k != "CI" and not k.startswith("YKN_")}
    environment["PYTHONPATH"] = os.pathsep.join(map(str, [*path, ykn]))
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    plugin = ("-p", "ykn.evidence.pytest_plugin", "-p", "no:cacheprovider")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *plugin, "tests", "--ykn-evidence"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode in (0, 1), done.stdout + done.stderr
    return done.stdout


def _claim(root: Path) -> dict[str, Any]:
    (claim,) = run_audit(load_config(cwd=root), policy="development").claims
    assert claim["claim_id"] == CLAIM
    return dict(claim)


# --- the code ----------------------------------------------------------------------------------


def _installed(root: Path) -> Path:
    """A copy of the source, as ``pip install .`` leaves one beside other packages."""
    copy = root.parent / "site"
    shutil.copytree(root / "src", copy)
    return copy


def test_a_test_of_an_installed_copy_says_nothing_about_the_source(project: Path) -> None:
    copy = _installed(project)
    broken = SOURCE.replace("a, a", "a, a + 1")
    (project / "src/mylib/orbit.py").write_text(broken, encoding="utf-8")
    said = _run(project, copy)
    assert "2 passed" in said
    assert "0 evidence record(s) written" in said
    assert said.count("the test ran an installed copy") == 2
    assert f"{copy / 'mylib' / 'orbit.py'} is not the code of src/mylib/orbit.py" in said
    assert _claim(project)["support"] == "unsupported"
    # the source itself fails, and that is recorded
    assert "2 evidence record(s) written" in _run(project, project / "src")
    assert _claim(project)["support"] == "contradicted"


def test_an_installed_copy_of_the_same_code_does(project: Path) -> None:
    copy = _installed(project)
    text = SOURCE.replace("    return times", "    # as it is written\n    return times")
    (project / "src/mylib/orbit.py").write_text(text, encoding="utf-8", newline="\r\n")
    assert "2 evidence record(s) written" in _run(project, copy)
    assert _claim(project)["support"] == "supported"


@pytest.mark.parametrize("followed", [True, False])
def test_the_modules_that_the_code_calls_are_compared_when_its_revision_holds_them(
    project: Path, followed: bool
) -> None:
    lines = SOURCE.split("\n\n\ndef times")
    (project / "src/mylib/orbit.py").write_text(
        "from mylib.basic import times\n" + lines[0] + "\n", encoding="utf-8"
    )
    (project / "src/mylib/basic.py").write_text(
        "def times(a, b):\n    return a * b\n", encoding="utf-8"
    )
    if followed:
        with (project / "pyproject.toml").open("a", encoding="utf-8") as handle:
            handle.write("static-dependencies = true\n")
    copy = _installed(project)
    (project / "src/mylib/basic.py").write_text(
        "def times(a, b):\n    return a * b + 1\n", encoding="utf-8"
    )
    written = 0 if followed else 2
    assert f"{written} evidence record(s) written" in _run(project, copy)


# --- the test ----------------------------------------------------------------------------------


def _expect(root: Path, two: int, three: int) -> None:
    text = TEST.format(two=two, three=three)
    (root / "tests/test_square.py").write_text(text, encoding="utf-8")


def _stands_against(root: Path) -> bool:
    """Whether a failure counts, with (``review_required``) or without support beside it."""
    return _claim(root)["support"] in ("contradicted", "review_required")


def test_a_corrected_expected_value_closes_the_failure_of_the_wrong_one(project: Path) -> None:
    _expect(project, 4, 6)
    _run(project, project / "src")
    assert _stands_against(project)
    _expect(project, 4, 9)
    assert _stands_against(project)  # it has not run yet
    _run(project, project / "src")
    assert _claim(project)["support"] == "supported"
    # and a later edit of the same file does not open it again
    with (project / "tests/test_square.py").open("a", encoding="utf-8") as handle:
        handle.write("\n# from the table of squares\n")
    _run(project, project / "src")
    claim = _claim(project)
    assert claim["support"] == "supported"
    assert [e["applicability"] for e in claim["evidence"] if e["outcome"] == "fail"] == ["stale"]


def test_the_other_cases_of_the_test_do_not_close_it(project: Path) -> None:
    _expect(project, 4, 6)
    _run(project, project / "src")
    text = TEST.format(two=4, three=9).replace("(3, 9)", "(2, 4.0)")
    (project / "tests/test_square.py").write_text(text, encoding="utf-8")
    _run(project, project / "src")  # nothing ran at 3
    assert _stands_against(project)
    said = " ".join(_claim(project)["reasons"])
    assert "it counts until the same test passes on the same cases" in said


def test_a_case_that_was_there_beside_the_failing_one_is_another_test(project: Path) -> None:
    """Two ways to compute one thing: dropping the way that fails does not mend it."""
    text = TEST.format(two=4, three=9)
    text = text.replace("CASES = [(2, 4), (3, 9)]", "CASES = [(2, 4), (3, 9), (3, 8)]")
    (project / "tests/test_square.py").write_text(text, encoding="utf-8")
    _run(project, project / "src")
    assert _stands_against(project)
    _expect(project, 4, 9)  # only the case that fails is gone; the other one passed before too
    _run(project, project / "src")
    assert _stands_against(project)
