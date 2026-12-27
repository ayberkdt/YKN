"""``ykn why``, ``ykn impact`` and ``ykn theory code`` as a person runs them."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main

ROOT = Path(__file__).parents[2]
LINKED = ROOT / "tests" / "fixtures" / "linked"
EXAMPLE = ROOT / "examples" / "orbits"


@pytest.fixture
def orbits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    to = tmp_path / "orbits"
    shutil.copytree(EXAMPLE, to, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    monkeypatch.chdir(to)
    return to


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return int(code), out, err


def answer(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, Any]:
    code, out, _ = run(capsys, *argv, "--json")
    return code, json.loads(out)


def test_code_exits_with_what_it_found(
    orbits: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    code, said = answer(capsys, "theory", "code")
    assert code == 3  # the iteration agrees, and nothing derives it
    (own,) = said["theories"]
    assert {e["entry"]: e["verdict"] for e in own["code"]} == {
        "period": "follows",
        "mean_motion": "follows",
        "eccentric_anomaly": "agrees",
        "position": "follows",
        "speed": "follows",
    }
    monkeypatch.chdir(LINKED)
    code, out, _ = run(capsys, "theory", "code", "circle.theory.toml")
    assert code == 1
    assert "does NOT follow: code.half_period: motion.circle.half_period gives T" in out
    assert "it gives 0.5 times what the theory says, wherever it was tried" in out
    code, out, _ = run(capsys, "theory", "code", "flat.theory.toml")
    assert "it agrees with the theory with oblate in the place of point" in out


def test_code_that_all_follows_exits_with_0(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = orbits / "theories" / "kepler.theory.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text[: text.index("[code.eccentric_anomaly]")], encoding="utf-8")
    assert run(capsys, "theory", "code")[0] == 0


def test_a_project_without_entries_is_told_what_one_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    code, _, err = run(capsys, "theory", "code")
    assert code == 2
    assert "[code.NAME]" in err


def test_check_fails_when_the_code_leaves_the_theory(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "check", "--offline")[0] == 0
    path = orbits / "src" / "orbits" / "kepler.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("a**3 / mu", "a**2 / mu"), encoding="utf-8")
    code, out, _ = run(capsys, "check", "--offline")
    assert code == 1
    assert "does NOT follow: code.period" in out
    # what calls it is wrong as well: the mean motion goes into the position
    assert "code.mean_motion: orbits.kepler.mean_motion gives n" in out


def test_why_goes_from_a_function_to_the_laws(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(capsys, "why", "orbits.ground.speed")
    assert code == 0
    for part in ("It gives v (speed)", "third_law  n^2*a^3 = mu", "Nothing is claimed of it"):
        assert part in out
    code, said = answer(capsys, "why", "orbits.ground.speed")
    kinds = {row["kind"] for row in said["rests_on"]}
    assert {"function", "code", "assumption"} <= kinds
    assert said["node"]["kind"] == "function"


@pytest.mark.parametrize(
    ("name", "part"),
    [
        ("kepler:energy", "It rests on"),
        ("kepler:kepler", "law: Kepler's equation"),
        ("orbits.kepler.period#main", "It is about"),
        ("eccentric_anomaly", "by the numbers it needs"),
        ("code.position", "as long as orbits.kepler.eccentric_anomaly gives E"),
    ],
)
def test_why_answers_for_every_kind(
    orbits: Path, capsys: pytest.CaptureFixture[str], name: str, part: str
) -> None:
    code, out, _ = run(capsys, "why", name)
    assert code == 0
    assert part in out


def test_a_name_with_two_meanings_and_one_with_none(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = run(capsys, "why", "speed")
    assert code == 2
    assert "kepler:speed (an assumption of a theory), orbits.ground.speed (a function)" in err
    code, _, err = run(capsys, "why", "third_lw")
    assert code == 2
    assert "did you mean third_law" in err


def test_impact_of_an_assumption(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "impact", "third_law")
    assert code == 0
    assert "Results that no longer follow\n    kepler:energy" in out
    assert "orbits.ground.speed gives v  [kepler:code.speed]" in out
    assert "Still follows without it\n    kepler:radius" in out
    code, said = answer(capsys, "impact", "third_law", "--also", "closed")
    names = {row["name"] for row in said["falls"]}
    assert "kepler:radius" in names
    assert [row["name"] for row in said["withdrawn"]] == ["kepler:closed", "kepler:third_law"]


def test_what_does_not_change_is_not_called_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``why`` once said of these that nothing shows them, and ``theory needs`` derived them."""
    monkeypatch.chdir(tmp_path)
    for name in ("jacobi", "spinning_body"):
        shutil.copy(ROOT / "examples" / "theories" / f"{name}.theory.toml", tmp_path)
    for result in ("jacobi", "spinning_body:energy", "spinning_body:momentum"):
        code, out, _ = run(capsys, "why", result)
        assert code == 0
        assert "follows from the theory" in out, out
    code, out, _ = run(capsys, "impact", "spinning_body:energy")
    assert "Results that are open already" not in out


@pytest.mark.usefixtures("child_finds_ykn")
def test_the_answer_does_not_depend_on_the_order_of_sets(orbits: Path) -> None:
    """Python orders the members of a set anew in every process unless a seed is given."""
    command = [sys.executable, "-m", "ykn", "impact", "closed", "--json"]
    said = [
        subprocess.run(
            command,
            cwd=orbits,
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout
        for seed in ("0", "1")
    ]
    assert said[0] == said[1]
    falls = json.loads(said[0])["falls"]
    (speed,) = [own for own in falls if own["name"] == "orbits.ground.speed"]
    assert {"kind": "function", "name": "orbits.kepler.position"} in speed["misses"]


def test_notes_keep_their_answers(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    notes = orbits / "notes"
    notes.mkdir()
    note = {"id": "orbit.kepler_three", "kind": "axiom", "rev": 1, "basis": "assumption"}
    note["statement"] = "n^2 a^3 = mu."
    (notes / "orbit.kepler_three@1.md").write_text(
        f"---\n{json.dumps(note)}\n---\n", encoding="utf-8"
    )
    code, said = answer(capsys, "impact", "orbit.kepler_three")
    assert (code, said["dependents"], "chain" in said) == (0, [], False)
    path = orbits / "theories" / "kepler.theory.toml"
    text = path.read_text(encoding="utf-8").replace(
        'says = "n^2*a^3 = mu"\n', 'says = "n^2*a^3 = mu"\nnote = "orbit.kepler_three@1"\n'
    )
    path.write_text(text, encoding="utf-8")
    code, said = answer(capsys, "impact", "orbit.kepler_three")
    assert "kepler:energy" in {row["name"] for row in said["chain"]["falls"]}
    code, out, _ = run(capsys, "why", "third_law")
    assert "Recorded as well as orbit.kepler_three@1 (a note)" in out
