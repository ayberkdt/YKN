"""``ykn slips`` on a small project: what it prints, its codes, its data."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main
from ykn.slips.rules import RULES

FILES = {
    "pyproject.toml": '[project]\nname = "optics"\n\n[tool.ykn]\nroots = ["src"]\n',
    "src/optics/__init__.py": "",
    "src/optics/surface.py": '''"""Reflection at a surface."""

import math


def cross(n0, n1, theta0, theta1):
    above = n0 * math.cos(theta1) - n1 * math.cos(theta0)
    return above / (n1 * math.cos(theta1) + n1 * math.cos(theta0))


def focus(radius, index):
    return radius / (index - 1)


class Plate:
    def thickness(self, top, bottom):
        return top.z - top.z

    def same(self, top):
        return top.z - top.z  # ykn: meant
''',
    "src/optics/beam.py": """from optics.surface import focus


def doublet(radius, index):
    return 1 / focus(index, radius) + 1 / focus(-radius, index)


def waist(waist_um, z_mm):
    return waist_um + z_mm
""",
    "src/optics/tests/test_beam.py": "def test_same(x):\n    assert x.a() == x.a()\n",
    "scripts/plot.py": "extent = min(width, width)\n",
}


@pytest.fixture
def optics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, text in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def ykn(capsys: pytest.CaptureFixture[str], *args: str, code: int = 1) -> str:
    assert main(["slips", *args]) == code
    out, err = capsys.readouterr()
    return err if code == 2 else out


def data(capsys: pytest.CaptureFixture[str], *args: str, code: int = 1) -> Any:
    assert main(["slips", *args, "--json"]) == code
    return json.loads(capsys.readouterr().out)


def places(answer: Any) -> list[tuple[str, str, int]]:
    return [
        (slip["rule"], slip["path"].rpartition("/")[2], slip["line"]) for slip in answer["slips"]
    ]


def test_a_project(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ykn(capsys) == (
        "src/optics/beam.py:5  optics.beam.doublet\n"
        "  focus(index, radius)\n"
        "  radius gets what is called index, and index what is called radius (swapped)\n"
        "\n"
        "src/optics/beam.py:9  optics.beam.waist\n"
        "  waist_um + z_mm\n"
        "  waist_um and z_mm are counted differently (two-units)\n"
        "\n"
        "src/optics/surface.py:8  optics.surface.cross\n"
        "  n1 * math.cos(theta1); n1 * math.cos(theta0)\n"
        "  n1 stands in both, and there is n0 (left-over)\n"
        "\n"
        "src/optics/surface.py:17  optics.surface.Plate.thickness\n"
        "  top.z - top.z\n"
        "  top.z stands twice (same-twice)\n"
        "\n"
        "4 questions about 3 files; which name is right only the author knows\n"
        "where it is meant so, end the line with the comment  # ykn: meant\n"
        "1 is answered in the source\n"
    )


def test_the_data(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    answer = data(capsys)
    assert answer["command"] == "slips"
    assert answer["files"] == 3
    assert answer["counts"].keys() == RULES.keys()
    assert sum(answer["counts"].values()) == len(answer["slips"]) == 4
    assert answer["meant"] == 1
    assert answer["not_read"] == []
    assert answer["slips"][3] == {
        "rule": "same-twice",
        "path": "src/optics/surface.py",
        "line": 17,
        "symbol": "optics.surface.Plate.thickness",
        "text": "top.z - top.z",
        "why": "top.z stands twice",
    }


@pytest.mark.parametrize(
    ("asked", "found"),
    [
        ([], ["beam", "beam", "surface", "surface"]),
        (["src/optics/surface.py"], ["surface", "surface"]),
        (["src/optics"], ["beam", "beam", "surface", "surface", "test_beam"]),
        (["optics.surface"], ["surface", "surface"]),
        (["optics.surface.Plate"], ["surface"]),
        (["optics.surface.cross", "optics.beam.waist"], ["beam", "surface"]),
        (["doublet"], ["beam"]),
        (["scripts/plot.py"], ["plot"]),  # no module of the project, and Python all the same
        (["src/optics/tests"], ["test_beam"]),
        (["."], ["beam", "beam", "plot", "surface", "surface", "test_beam"]),
        (["--only", "swapped", "--only", "two-units"], ["beam", "beam"]),
        (["--jobs", "2"], ["beam", "beam", "surface", "surface"]),
    ],
)
def test_what_can_be_asked(
    optics: Path, capsys: pytest.CaptureFixture[str], asked: list[str], found: list[str]
) -> None:
    assert sorted(path[:-3] for _, path, _ in places(data(capsys, *asked))) == found


def test_nothing_to_ask(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    said = ykn(capsys, "optics.surface.Plate.same", code=0)
    assert said == (  # there are two questions about the rest of the file
        "no place in optics.surface.Plate.same contradicts itself in a way that is looked for\n"
        "that says nothing about whether the numbers are right\n"
        "1 is answered in the source\n"
    )


def test_what_was_asked_about_is_named(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cross, focus, doublet = "optics.surface.cross", "optics.surface.focus", "optics.beam.doublet"
    assert "\n1 question about optics.surface.cross; which " in ykn(capsys, "cross")
    assert f"\n2 questions about {cross} and {doublet}; which " in ykn(capsys, cross, doublet)
    assert f"no place in {focus} or {doublet} contra" in ykn(
        *(capsys, focus, doublet, "--only", "two-units"), code=0
    )
    many = [focus, "Plate.thickness", doublet, "waist"]
    assert "\n3 questions about what is named; which " in ykn(capsys, *many)
    assert "is answered" not in ykn(capsys, "Plate.thickness")
    assert "\n2 questions about 1 file; which " in ykn(capsys, "src/optics/surface.py")


def test_a_file_that_is_no_python(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (optics / "src/optics/broken.py").write_text("def f(:\n", encoding="utf-8")
    (optics / "src/optics/marked.py").write_bytes(b"\xef\xbb\xbfx = min(a, a)\n")
    answer = data(capsys)
    assert answer["not_read"] == [
        {"path": "src/optics/broken.py", "why": "it is no Python of this version"}
    ]
    assert ("same-twice", "marked.py", 1) in places(answer)
    assert "not read: src/optics/broken.py: it is no Python of this version\n" in ykn(capsys)


def test_mistakes(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert "no function 'optics.mirror' in src" in ykn(capsys, "optics.mirror", code=2)
    assert "argument --only: one of same-twice" in ykn(capsys, "--only", "typo", code=2)


def test_nothing_of_the_project_is_run(optics: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (optics / "src/optics/beam.py").write_text("raise SystemExit('run')\n", encoding="utf-8")
    assert re.search(r"^2 questions about 3 files", ykn(capsys), re.MULTILINE)
