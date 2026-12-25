"""The theorems of Uncertis as theories (``adoption/uncertis_theories.md``).

They are proved in that project with Lean and Mathlib, so what the search has to find is known.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import pytest

from ykn.reporting.theory import Study, lean_file, ordered
from ykn.theory.conserved import conserved
from ykn.theory.document import load

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "adoption" / "uncertis_theories.md"
FILES = sorted((ROOT / "adoption" / "uncertis_theories").glob("*.theory.toml"))


@cache
def _study(path: Path) -> Study:
    return Study(load(path))


@pytest.mark.parametrize("path", FILES, ids=[p.name.partition(".")[0] for p in FILES])
def test_every_theorem_follows(path: Path) -> None:
    study = _study(path)
    for name in study.theory.results:
        found = study.frontier(name)
        assert found.whole, name
        assert found.complete, name


def test_the_table_of_the_note_counts_the_results() -> None:
    text = NOTE.read_text(encoding="utf-8")
    rows = re.findall(r"^\| \[`(\w+)`\]\(\S+\) \| .* \| (\d+) \| (\d+) \|$", text, re.MULTILINE)
    counted = {name: int(results) for name, _, results in rows}
    assert counted == {p.name.partition(".")[0]: len(_study(p).theory.results) for p in FILES}
    # with the file that is not here: six theorems, seven results
    assert sum(int(theorems) for _, theorems, _ in rows) + 6 == 49
    assert sum(counted.values()) + 7 == 55
    assert "49 teorem ve 55 sonuç" in text


def test_all_equations_are_written_as_theorems() -> None:
    _, payload = lean_file([_study(p) for p in FILES])
    results = [r for p in FILES for r in _study(p).theory.results.values()]
    assert len(payload["theorems"]) == sum(not ordered(r) for r in results) == 35
    assert set(payload["left_out"].values()) == {"only equations are written as theorems"}


def test_the_wobble_stays_the_same_while_a_motor_spins_the_body() -> None:
    """The theorem takes all three equations of Euler; two of them are enough."""
    study = _study(ROOT / "adoption/uncertis_theories/rigid_body.theory.toml")
    theory = study.theory
    [way] = study.frontier("transverse_conserved").ways
    assert way == ("axis_2", "axis_3")
    given = {"driven", "axis_2", "axis_3"}
    found = conserved(theory, given, ("I1", "I2", "I3", "w1", "w2", "w3"), 4)
    assert found.complete
    assert [q.text for q in found.quantities] == ["I1*I2*w2^2 + I1*I3*w3^2 - I2^2*w2^2 - I3^2*w3^2"]
