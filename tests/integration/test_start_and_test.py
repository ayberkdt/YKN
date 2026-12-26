"""From a project that never heard of ykn to a claim that is shown (ADR-0043).

``ykn start`` and ``ykn test`` are run as a person runs them: in a copy of ``examples/orbits``
without its settings and claims, and with answers typed one after the other.
"""

from __future__ import annotations

import builtins
import json
import os
import re
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main
from ykn.commands import claims

pytestmark = pytest.mark.usefixtures("child_finds_ykn")

EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"
PERIOD = ("start", "period", "--says", "T = 2 pi sqrt(a^3 / mu)", "--for", "mu=1")
TEST = "tests/test_period_claim.py"
CLAIM = "claims/orbits.kepler.period.method.json"
RIGHT = {"(1, 1): ...": "(1, 1): 6.283185307", "(4, 1): ...": "(4, 1): 50.26548246"}


@pytest.fixture
def orbits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "orbits"
    shutil.copytree(EXAMPLE / "src", root / "src")
    text = (EXAMPLE / "pyproject.toml").read_text(encoding="utf-8").partition("[tool.ykn]")[0]
    (root / "pyproject.toml").write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".science" not in path.parts and "__pycache__" not in path.parts
    }


def _swap(path: Path, *pairs: tuple[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def _ykn(capfd: pytest.CaptureFixture[str], *argv: str, code: int = 0) -> str:
    """What ``ykn`` prints, with what pytest prints in its own process."""
    capfd.readouterr()
    assert main(list(argv)) == code
    out, err = capfd.readouterr()
    return out + err


def _after(text: str, title: str) -> str:
    """The report of ``ykn test`` from ``title`` on, with the lines joined."""
    assert title in text
    return " ".join(text[text.index(title) :].split())


# --- the whole way -----------------------------------------------------------------------------


def test_from_nothing_to_a_claim_that_is_shown(
    orbits: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    before = _files(orbits)
    said = _ykn(capfd, *PERIOD, "--for", "a=1, 4")
    assert said.splitlines()[:4] == [
        f"wrote {CLAIM}   the claim",
        f"wrote {TEST}   its test, 2 cases",
        "wrote roots, static-dependencies, sidecars in [tool.ykn] of pyproject.toml",
        "wrote .science/, .ykn/ in .gitignore",
    ]
    assert said.endswith(
        f"next:\n  1. write the expected values in {TEST}, where it says ...\n  2. ykn test\n"
    )
    after = _files(orbits)
    assert set(after) - set(before) == {CLAIM, TEST, ".gitignore"}
    # nothing that was there is changed, but for the settings, and those are added at the end
    assert {name for name in before if before[name] != after[name]} == {"pyproject.toml"}
    assert after["pyproject.toml"].startswith(before["pyproject.toml"])

    said = _ykn(capfd, "test")  # an expected value that is not there is no failure
    assert _after(said, "Not shown yet (1)").startswith(
        "Not shown yet (1) T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative) "
        "Not shown yet. [orbits.kepler.period#main] "
        f"next: write what is still ... in {TEST}"
    )

    _swap(orbits / TEST, *RIGHT.items())
    said = _ykn(capfd, "test")
    assert "2 passed" in said
    assert _after(said, "Shown (1)").startswith(
        "Shown (1) T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative) "
        "Shown in both cases, a = 1 or 4, mu = 1. [orbits.kepler.period#main]"
    )
    assert "yet" not in _after(said, "Shown (1)")


def test_a_wrong_formula_is_seen_where_it_differs(
    orbits: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """The square of ``a`` in the place of its cube: at a = 1 nobody can tell them apart."""
    _swap(orbits / "src/orbits/kepler.py", ("a**3", "a**2"))
    _ykn(capfd, *PERIOD, "--for", "a=1")
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"))
    assert "Shown for a = 1, mu = 1." in _ykn(capfd, "test")
    for name in (CLAIM, TEST):
        (orbits / name).unlink()
    _ykn(capfd, *PERIOD, "--for", "a=1, 4")
    _swap(orbits / TEST, *RIGHT.items())
    said = _after(_ykn(capfd, "test", code=1), "Something speaks against it (1)")
    assert "Contradicted: it fails in a case it speaks of." in said
    assert f"next: it fails in {TEST} for a = 4, mu = 1: find out whether the code," in said
    # with the right formula the failure is history, though its record stays
    _swap(orbits / "src/orbits/kepler.py", ("a**2 / mu", "a**3 / mu"))
    said = _ykn(capfd, "test")
    assert "Shown in both cases, a = 1 or 4, mu = 1." in " ".join(said.split())
    assert "Something" not in said


def test_code_that_changes_after_it_was_shown(
    orbits: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1, 4")
    _swap(orbits / TEST, *RIGHT.items())
    _ykn(capfd, "test")
    _swap(orbits / "src/orbits/kepler.py", ("return 2 * math.pi * math", "return math.tau * math"))
    # a run that leaves the test out finds the old records, and says that they are old
    said = _ykn(capfd, "test", "--", "-k", "4-1")
    assert "Not shown yet: only 1 of 2 cases." in " ".join(said.split())
    assert "next: the code or its test has changed since it was shown" in " ".join(said.split())
    assert "Shown (1)" in _ykn(capfd, "test")


# --- start: what a person types ----------------------------------------------------------------


def _type(monkeypatch: pytest.MonkeyPatch, *lines: str | type[BaseException]) -> list[str]:
    """Answer the questions with ``lines``, as at a terminal; what is asked is returned."""
    typed: Iterator[str | type[BaseException]] = iter(lines)
    asked: list[str] = []

    def answer(prompt: str = "") -> str:
        asked.append(prompt)
        line = next(typed)
        if isinstance(line, str):
            return line
        raise line

    monkeypatch.setattr(builtins, "input", answer)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    return asked


def test_the_questions_are_answered_one_by_one(
    orbits: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _type(monkeypatch, "9", "1", "T = 2 pi sqrt(a^3 / mu)", "1..4", "1, 4", "mu=1", "")
    assert main(["start"]) == 0
    said = capsys.readouterr().out
    for part in (
        "These functions compute something and take few inputs. Each is a good first claim:",
        "  1. orbits.kepler.period(a, mu=MU_EARTH)",
        "     src/orbits/kepler.py:8, 5 others rest on it",
        "     Orbital period of an ellipse with semi-major axis a.",
        "  no public function '9' in src",
        "What should be true of its result?",
        "so a needs a list of them",
        "this is none: expected '*' before 'pi' in 'T = 2 pi sqrt(a^3 / mu)'",
        f"wrote {CLAIM}",
    ):
        assert part in said
    assert [prompt.strip() for prompt in asked] == [
        "Which one? A number or a name>",
        "Which one? A number or a name>",
        ">",
        "a>",
        "a>",
        ">",
        "[1e-6]>",
    ]
    claim = json.loads((orbits / CLAIM).read_text(encoding="utf-8"))["required_claims"][0]
    assert claim["scope"] == {"a": {"points": [1, 4]}, "mu": {"points": [1]}}


def test_a_second_claim_is_asked_for_a_name(
    orbits: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main([*PERIOD, "--for", "a=1"]) == 0
    before = _files(orbits)
    capsys.readouterr()
    assert main([*PERIOD, "--for", "a=2"]) == 2
    assert "there is a claim orbits.kepler.period#main already" in capsys.readouterr().err
    assert _files(orbits) == before
    _type(monkeypatch, "Large a", "large_a", "it grows", "10, 100", "", "")
    assert main(["start", "period"]) == 0
    assert "'Large a' is not a name for a claim" in capsys.readouterr().out
    assert set(_files(orbits)) - set(before) == {
        "claims/orbits.kepler.period.large_a.claim.json",
        "tests/test_period_large_a_claim.py",
    }


@pytest.mark.parametrize("typed", [(), ("T = 1",), ("T = 1", "1, 4"), ("T = 1", "1", "")])
def test_nothing_is_written_when_the_answers_stop(
    orbits: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    typed: tuple[str, ...],
) -> None:
    before = _files(orbits)
    _type(monkeypatch, *typed, EOFError)
    assert main(["start", "period"]) == 2
    assert "stopped; nothing was written" in capsys.readouterr().err
    assert _files(orbits) == before


# --- start: with options -----------------------------------------------------------------------


def test_nobody_is_there_to_answer(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = _files(orbits)
    assert main(["start"]) == 0
    said = capsys.readouterr().out
    assert "  1. orbits.kepler.period(a, mu=MU_EARTH)" in said
    assert said.endswith("\nnext: ykn start orbits.kepler.period\n")
    assert main(["start", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)["functions"]
    assert listed[0] == "orbits.kepler.period"
    assert len(listed) == 5
    assert main(["start", "position"]) == 2
    assert (
        'as options: ykn start orbits.kepler.position --says "..." --for t=... --for a=... '
        "--for e=..." in " ".join(capsys.readouterr().err.split())
    )
    assert _files(orbits) == before


def test_a_dry_run_shows_the_files_and_writes_none(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(orbits)
    argv = [*PERIOD, "--for", "a=1", "--within", "0.01", "--name", "one"]
    assert main([*argv, "--dry-run"]) == 0
    said = capsys.readouterr().out
    assert _files(orbits) == before
    assert "would write claims/orbits.kepler.period.method.json   the claim" in said
    assert main(argv) == 0
    for name in (CLAIM, "tests/test_period_one_claim.py"):
        assert f"--- {name}\n{(orbits / name).read_text(encoding='utf-8')}" in said


def test_the_answers_as_json(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([*PERIOD, "--for", "a=1, 4", "--json"]) == 0
    found: dict[str, Any] = json.loads(capsys.readouterr().out)
    said = {
        "function": "orbits.kepler.period",
        "claim_id": "orbits.kepler.period#main",
        "cases": 2,
        "dry_run": False,
        "files": {"claim": CLAIM, "test": TEST},
        "settings": ["roots", "static-dependencies", "sidecars"],
        "ignored": [".science/", ".ykn/"],
    }
    assert {key: found[key] for key in said} == said


def test_a_file_that_is_there_is_not_written_over(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (orbits / "claims").mkdir()
    (orbits / CLAIM).write_text("mine", encoding="utf-8")
    before = _files(orbits)
    assert main([*PERIOD, "--for", "a=1"]) == 2
    assert f"{CLAIM} is there already; it is not overwritten" in capsys.readouterr().err
    assert _files(orbits) == before


@pytest.mark.parametrize(
    ("argv", "says"),
    [
        (("start", "perod"), "no public function 'perod' in src; did you mean "),
        (("start", "period", "--says", "x", "--for", "b=1"), "write NAME=VALUES"),
        (("start", "period", "--says", "x", "--for", "a=0..1"), "so a needs a list of them"),
        (("start", "period", "--says", "x", "--for", "a=1", "--within", "2"), "relative tolerance"),
        (("start", "period", "--says", "x"), "no values are given for a"),
    ],
)
def test_options_that_cannot_be_used_are_explained(
    orbits: Path, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...], says: str
) -> None:
    before = _files(orbits)
    assert main(list(argv)) == 2
    assert says in " ".join(capsys.readouterr().err.split())
    assert _files(orbits) == before


@pytest.mark.parametrize("command", ["start", "test"])
def test_a_project_is_not_begun_inside_another(
    orbits: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.chdir(orbits / "src" / "orbits")
    assert main([command]) == 2
    said = capsys.readouterr().err
    assert f"the project starts in {orbits.resolve().as_posix()}: run this there" in said


def test_a_directory_without_pyproject_gets_one(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copyfile(EXAMPLE / "src/orbits/kepler.py", tmp_path / "kepler.py")
    monkeypatch.chdir(tmp_path)
    _ykn(capfd, *PERIOD, "--for", "a=1")
    assert (tmp_path / "pyproject.toml").read_text("utf-8") == (
        '[tool.ykn]\nroots = ["."]\nstatic-dependencies = true\n'
        'sidecars = ["claims/*.method.json"]\n'
    )
    _swap(tmp_path / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"))
    assert "[kepler.period#main]" in _after(_ykn(capfd, "test"), "Shown (1)")


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="root may write everywhere")
def test_what_cannot_be_written_is_said(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    orbits.chmod(0o500)
    try:
        assert main([*PERIOD, "--for", "a=1"]) == 3
    finally:
        orbits.chmod(0o700)
    assert "not everything could be written" in capsys.readouterr().err


# --- test --------------------------------------------------------------------------------------


def test_what_ykn_test_needs(
    orbits: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "pyproject.toml has no [tool.ykn]; 'ykn start' writes" in _ykn(capfd, "test", code=2)
    assert main([*PERIOD, "--for", "a=1"]) == 0
    with monkeypatch.context() as at:
        at.setattr(claims, "has_pytest", lambda: False)
        assert "is not installed here: python -m pip install pytest" in _ykn(capfd, "test", code=3)
    (orbits / TEST).unlink()
    assert "no test is marked with a claim" in _ykn(capfd, "test", code=2)
    (orbits / "tests/test_broken.py").write_text("import nothing_like_this\n", encoding="utf-8")
    said = _ykn(capfd, "test", code=3)
    assert "No module named 'nothing_like_this'" in said
    assert "pytest did not finish (exit code 2): mend what it reports above" in said


def test_the_report_as_json_is_all_that_is_printed(
    orbits: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    assert main([*PERIOD, "--for", "a=1, 4"]) == 0
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"), ("(4, 1): ...", "(4, 1): 7"))
    capfd.readouterr()
    assert main(["test", "--json"]) == 1
    out, err = capfd.readouterr()
    found = json.loads(out)
    assert (found["tests_failed"], found["support"]) == (True, {"contradicted": 1})
    assert found["claims"][0]["claim_id"] == "orbits.kepler.period#main"
    assert "1 failed, 1 passed" in err


def test_a_gap_fails_where_all_has_to_be_shown(
    orbits: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1")
    assert "Not shown yet (1)" in _ykn(capfd, "test")
    assert "Not shown yet (1)" in _ykn(capfd, "test", "--strict", code=1)
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"))
    assert "Shown (1)" in _ykn(capfd, "test", "--strict")


def test_what_a_run_leaves_for_others(orbits: Path, capfd: pytest.CaptureFixture[str]) -> None:
    """The page, the badge and the remarks say the same as the report (ADR-0053)."""
    _ykn(capfd, *PERIOD, "--for", "a=1, 4")
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"), ("(4, 1): ...", "(4, 1): 7"))
    page, picture, endpoint = (orbits / name for name in ("page.md", "claims.svg", "claims.json"))
    page.write_text("what another step wrote\n", encoding="utf-8")
    asked = ("--annotate", "--summary", str(page), "--badge")
    said = _ykn(capfd, "test", *asked, str(picture), code=1)
    assert "::error file=src/orbits/kepler.py,line=8,title=T = 2 pi sqrt(a^3 / mu)" in said
    assert "Something speaks against it (1)" in said
    before, _, after = page.read_text(encoding="utf-8").partition("## What is shown\n")
    assert before == "what another step wrote\n"
    assert "1 contradicted." in after
    assert "claims: 1 contradicted" in picture.read_text(encoding="utf-8")
    # nothing runs now: the records are read, and the page gets a second report
    _swap(orbits / TEST, ("(4, 1): 7", "(4, 1): 50.26548246"))
    again = _ykn(capfd, "test", "--no-run", *asked, str(endpoint), code=1)
    assert "passed" not in again
    assert "Something speaks against it (1)" in again
    assert json.loads(endpoint.read_text(encoding="utf-8"))["message"] == "1 contradicted"
    assert page.read_text(encoding="utf-8").count("## What is shown") == 2
    assert "Shown (1)" in _ykn(capfd, "test")
    assert "Shown (1)" in _ykn(capfd, "test", "--no-run", "--strict")


def test_remarks_start_from_the_checkout(
    orbits: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1")
    monkeypatch.setenv("GITHUB_WORKSPACE", str(orbits.parent))
    said = _ykn(capfd, "test", "--no-run", "--annotate")
    assert "::notice file=orbits/src/orbits/kepler.py,line=8," in said
    monkeypatch.setenv("GITHUB_WORKSPACE", str(orbits / "tests"))  # the project lies elsewhere
    assert "::notice file=src/orbits/kepler.py," in _ykn(capfd, "test", "--no-run", "--annotate")
    assert "::notice" not in _ykn(capfd, "test", "--no-run", "--annotate", "--json")


def test_outputs_that_cannot_be_written(orbits: Path, capfd: pytest.CaptureFixture[str]) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1")
    said = _ykn(capfd, "test", "--badge", "claims.png", code=2)
    assert "--badge writes a picture (.svg)" in said
    assert "passed" not in said  # it is said before the tests run
    missing = str(orbits / "nowhere" / "page.md")
    assert "could not be written" in _ykn(capfd, "test", "--no-run", "--summary", missing, code=3)


def test_tests_of_other_things_are_not_run(orbits: Path, capfd: pytest.CaptureFixture[str]) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1")
    (orbits / "tests/test_other.py").write_text("def test_it():\n    assert False\n", "utf-8")
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"))
    assert re.search(r"1 passed, 1 deselected", _ykn(capfd, "test"))


def test_a_mistake_in_a_file_is_told_apart(orbits: Path, capfd: pytest.CaptureFixture[str]) -> None:
    _ykn(capfd, *PERIOD, "--for", "a=1")
    _swap(orbits / TEST, ("(1, 1): ...", "(1, 1): 6.283185307"))
    _swap(orbits / CLAIM, ('"kind": "code_test"', '"kind": "code_tests"'))
    said = _ykn(capfd, "test", code=1)
    assert "Mistakes in the files:" in said
    assert "code_tests" in said
