"""``ykn theory`` from the command line: what it answers, writes and refuses (ADR-0045 to 0047)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main

ROOT = Path(__file__).parents[2]
EXAMPLES = ROOT / "examples" / "theories"
BODIES = (EXAMPLES / "two_bodies.theory.toml").as_posix()


def ask(capsys: pytest.CaptureFixture[str], *words: str) -> tuple[int, str, str]:
    code = main(["theory", *words])
    said = capsys.readouterr()
    return code, said.out, said.err


def payload(capsys: pytest.CaptureFixture[str], *words: str) -> dict[str, Any]:
    code, out, _ = ask(capsys, *words, "--json")
    body: dict[str, Any] = json.loads(out)
    assert body["command"] == " ".join(["theory", words[0]])
    return body | {"code": code}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _note(folder: Path, name: str, kind: str, **more: Any) -> None:
    folder.mkdir(exist_ok=True)
    head = {"id": f"orbit.{name}", "kind": kind, "rev": 1, "statement": "Said here.", **more}
    path = folder / f"orbit.{name}@1.md"
    path.write_text(f"---\n{json.dumps(head)}\n---\n\nText.\n", encoding="utf-8")


def test_a_first_theory(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = ask(capsys, "new", "stone")
    assert code == 0
    assert out.splitlines() == [
        "wrote stone.theory.toml",
        "Next: change it, then run: ykn theory check stone.theory.toml",
    ]
    code, out, _ = ask(capsys, "check")  # here
    assert code == 0
    assert "follows: energy: (v^2/2 + g*h)' = 0" in out
    before = Path("stone.theory.toml").read_bytes()
    code, _, err = ask(capsys, "new", "stone.theory.toml")
    assert code == 2
    assert "exists already" in err
    assert Path("stone.theory.toml").read_bytes() == before


def test_the_examples_stand(capsys: pytest.CaptureFixture[str]) -> None:
    body = payload(capsys, "check", str(EXAMPLES))
    assert body["code"] == 0
    assert len(body["theories"]) == len(list(EXAMPLES.glob("*.theory.toml")))
    for row in body["theories"]:
        assert row["holds"], row["theory"]
        assert row["units"] == []
        assert row["implied"] == {}
        assert row["together"]["contradictions"] == []
        assert all(r["verdict"] == "derived" for r in row["results"])
        assert all(r["ways_complete"] for r in row["results"]), row["theory"]


def test_a_theory_that_does_not_stand(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = Path(BODIES).read_text(encoding="utf-8")
    path = project / "own.theory.toml"
    path.write_text(text.replace("G*(m1 + m2)", "G*(m1 - m2)"), encoding="utf-8")
    code, out, _ = ask(capsys, "check", path.as_posix())
    assert code == 1
    assert "does NOT follow: kepler: w^2*a^3 = G*(m1 - m2)" in out
    assert "the left side is" in out
    path.write_text(text.replace("w^2*a^3 = G*(m1 + m2)", "w^2*a^2 = G*(m1 + m2)"), "utf-8")
    code, out, _ = ask(capsys, "check", path.as_posix())
    assert code == 1
    assert "units do not fit: results.kepler: compares" in out
    path.write_text(text.replace("[quantities]", "[quantity]"), encoding="utf-8")
    code, out, _ = ask(capsys, "check", path.as_posix())
    assert code == 2
    assert "unknown key 'quantity'; did you mean 'quantities'?" in out


def test_what_a_result_needs(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = ask(capsys, "needs", BODIES, "faster")
    assert code == 0
    assert "from gravity, reaction, circle_2" in out
    assert "not needed: circle_1" in out
    body = payload(capsys, "needs", BODIES, "w^2*a^3 = G*(m1 + m2)")
    assert body["ways"] == [["gravity", "reaction", "circle_1", "circle_2"]]
    assert body["assumptions"][0]["off"] == {"gravity": "a^2*(m1 + m2)/(m1*m2)"}
    assert body["assumptions"][0]["instead"][0]["becomes"].startswith("w^2*a^3 = G*(m1 + m2) + ")
    code, out, _ = ask(capsys, "needs", BODIES, "w^2*a^3 = G*m1")
    assert code == 0
    assert "it does NOT follow, from" in out
    assert out.splitlines()[-1] == f'Next: ykn theory missing {BODIES} "w^2*a^3 = G*m1"'


@pytest.mark.parametrize(
    ("words", "said"),
    [
        (["needs", BODIES, "keple"], "no result is called 'keple'; there is kepler"),
        (["needs", BODIES, "w^2*b = 1"], "'b' is not among the quantities"),
        (["needs", BODIES, "w^2*a = "], "expected a quantity"),
        # what follows the name are the words of the system; Windows has others
        (["needs", "nowhere.theory.toml", "x"], "nowhere.theory.toml: "),
        (["missing", BODIES, "kepler", "--without", "gravty"], "there is gravity"),
        (["laws", BODIES, "--among", "a,b"], "no quantity is called 'b'"),
        (["laws", (EXAMPLES / "jacobi.theory.toml").as_posix()], "measured = true"),
        (["constant", BODIES, "--of", "q"], "'q' is not among the quantities"),
        (["lean", "."], "no *.theory.toml file below ."),
        (["page", "nowhere.theory.toml"], "nowhere.theory.toml: "),
    ],
)
def test_a_question_that_cannot_be_answered(
    words: Sequence[str], said: str, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = ask(capsys, *words)
    assert code == 2
    assert out == ""
    assert said in err
    assert "Traceback" not in err
    body = payload(capsys, *words)
    assert said in body["error"]["message"]


def test_what_else_follows_and_what_is_missing(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = ask(capsys, "laws", BODIES)
    assert code == 0
    assert "d1^3*w^2*(m1 + m2)^2 = G*m2^3\n      not stated in this file" in out
    body = payload(capsys, "laws", BODIES, "--without", "reaction", "--among", "w,a,G,m1,m2")
    assert body["laws"] == []
    body = payload(capsys, "missing", BODIES, "kepler", "--without", "reaction", "--most", "3")
    assert body["gaps"][0] == {"kind": "known", "says": "reaction"}
    assert len([g for g in body["gaps"] if g["kind"] == "equation"]) == 3
    moon = (EXAMPLES / "moon_frame.theory.toml").as_posix()
    body = payload(capsys, "constant", moon, "--of", "x,y,x',y',z',U,w", "--degree", "4")
    assert body["complete"]
    assert [row["says"] for row in body["constant"]] == [
        "w",
        "x^2*w^2 + y^2*w^2 - x'^2 - y'^2 - z'^2 + 2*U",
    ]


def test_pages_and_theorems_are_files(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = ask(capsys, "page", BODIES)
    assert (code, out) == (0, "wrote two_bodies.html\n")
    assert Path("two_bodies.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    code, out, _ = ask(capsys, "lean", BODIES, "--output", "own.lean")
    assert code == 0
    assert out.splitlines()[:2] == [
        "wrote own.lean",
        "2 theorem(s); check them with: lean own.lean",
    ]
    code, printed, _ = ask(capsys, "lean", BODIES)
    assert printed.strip() == Path("own.lean").read_text(encoding="utf-8").strip()
    code, _, err = ask(capsys, "page", BODIES, "--output", ".")
    assert code == 3
    assert "could not be written" in err


def test_a_page_does_not_take_the_place_of_a_file_by_itself(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    own = Path("two_bodies.html")
    own.write_text("my own page", encoding="utf-8")
    code, out, err = ask(capsys, "page", BODIES)
    assert (code, out) == (2, "")
    assert "two_bodies.html exists already" in err
    assert "--output two_bodies.html" in err
    assert own.read_text(encoding="utf-8") == "my own page"
    assert ask(capsys, "page", BODIES, "--output", "two_bodies.html")[0] == 0  # asked for
    assert own.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ('[assumptions.big]\nsays = "x = 1e999^24"\nbasis = "law"\n', "at most 1000 digits"),
        ("y = { between = [0, 1" + "0" * 5000 + "] }\n", "big.theory.toml: "),
    ],
)
def test_a_number_that_is_too_long_is_a_defect_of_the_file(
    line: str, said: str, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\nx = {}\n' + line
    Path("big.theory.toml").write_text(text, encoding="utf-8")
    code, out, err = ask(capsys, "check", "big.theory.toml")
    assert code == 2
    assert said in out + err
    assert "Traceback" not in out + err


def test_theories_are_part_of_the_checks_of_a_project(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The settings name the theories; the notes and the conditions say the same as they do."""
    (project / "theories").mkdir()
    text = Path(BODIES).read_text(encoding="utf-8")
    for own, note in (("gravity", "points"), ("reaction", "pairs"), ("circle_1", "circles")):
        head = f"[assumptions.{own}]\n"
        text = text.replace(head, f'{head}note = "orbit.{note}@1"\ncondition = "A.{note}"\n')
    text = text.replace("[results.kepler]\n", '[results.kepler]\nnote = "orbit.kepler@1"\n')
    (project / "theories" / "two.theory.toml").write_text(text, encoding="utf-8")
    settings = '[tool.ykn]\nnotes = "notes"\ntheories = ["theories"]\n'
    (project / "pyproject.toml").write_text(settings, encoding="utf-8")
    for note in ("points", "pairs", "circles"):
        _note(project / "notes", note, "axiom", basis="assumption")
    _note(project / "notes", "kepler", "result", uses=["orbit.points@1", "orbit.pairs@1"])
    code, out, _ = ask(capsys, "check")
    assert code == 1
    assert "theories/two.theory.toml: Two bodies" in out
    assert "notes differ: kepler: it rests on circle_1 (orbit.circles@1)" in out
    assert "notes: kepler: it rests on circle_2, for which no note is named" in out
    assert main(["check", "--offline"]) == 1
    assert "notes differ: kepler" in capsys.readouterr().out
    assert main(["doctor", "--json"]) != 0
    rows = {r["check"]: r for r in json.loads(capsys.readouterr().out)["checks"]}
    assert "0 of 1 theories stand" in rows["notes, citations and theories"]["summary"]

    uses = ["orbit.points@1", "orbit.pairs@1", "orbit.circles@1"]
    _note(project / "notes", "kepler", "result", uses=uses)
    assert ask(capsys, "check")[0] == 0
    assert main(["check", "--offline"]) == 0
    capsys.readouterr()

    assert main(["verification", "assumptions", "--without", "A.points"]) == 0
    out = capsys.readouterr().out
    assert "still follows: balance of theories/two.theory.toml: m1*d1 = m2*d2" in out
    assert "LOST: kepler of theories/two.theory.toml" in out
    withdrawn = settings + 'withdrawn-assumptions = ["A.points"]\n'
    (project / "pyproject.toml").write_text(withdrawn, encoding="utf-8")
    code, out, _ = ask(capsys, "check")
    assert code == 1
    assert "withdrawn: kepler needs gravity, which the settings no longer hold" in out


def test_notes_that_were_not_looked_at_are_said(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = Path(BODIES).read_text(encoding="utf-8")
    text = text.replace("[results.kepler]\n", '[results.kepler]\nnote = "orbit.kepler@1"\n')
    Path("own.theory.toml").write_text(text, encoding="utf-8")
    code, out, _ = ask(capsys, "check", "own.theory.toml")
    assert code == 0
    assert "it names notes that were not looked at: give --store DIR" in out
    code, _, err = ask(capsys, "check", "own.theory.toml", "--store", "nowhere")
    assert code == 2
    assert "nowhere" in err


def test_the_answers_do_not_depend_on_the_run(tmp_path: Path) -> None:
    """The order of a set changes with every run of Python; what is said does not."""
    path = tmp_path / "near.theory.toml"
    shutil.copy(EXAMPLES / "near_circle.theory.toml", path)
    said = set()
    for seed in ("0", "1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(ROOT / "src")}
        run = subprocess.run(
            [sys.executable, "-m", "ykn", "theory", "needs", path.as_posix(), "advance"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=300,
        )
        said.add(run.stdout)
    assert len(said) == 1
