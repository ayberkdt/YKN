"""``ykn read`` on the example project: what it prints, its exit codes and its data."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main

ORBITS = Path(__file__).resolve().parents[2] / "examples" / "orbits"


@pytest.fixture
def orbits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "orbits"
    shutil.copytree(ORBITS, project, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.chdir(project)
    return project


def ykn(capsys: pytest.CaptureFixture[str], *args: str, code: int = 0) -> str:
    assert main(["read", *args]) == code
    out, err = capsys.readouterr()
    return out if code != 2 else err


def data(capsys: pytest.CaptureFixture[str], *args: str, code: int = 0) -> Any:
    assert main(["read", *args, "--json"]) == code
    return json.loads(capsys.readouterr().out)


def test_a_formula(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ykn(capsys, "period") == (
        "orbits.kepler.period(a, mu=MU_EARTH)\n"
        "  src/orbits/kepler.py:8, read without running it\n"
        "\n"
        "  period = 2*pi*sqrt(a^3/mu)\n"
        "\n"
        'compare it: ykn read period --is "<the formula of your paper>"\n'
        "how far floats stray: ykn read period --from a=1..2,mu=1..2\n"
    )


def test_nothing_of_the_project_is_run(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = orbits / "src/orbits/kepler.py"
    module.write_text(
        "raise SystemExit(9)\n" + module.read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert "2*pi*sqrt(a^3/mu)" in ykn(capsys, "period", "--from", "a=7000..8000")


def test_the_right_and_a_wrong_formula(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    said = ykn(capsys, "period", "--is", "T = 2*pi*sqrt(a^3/mu)")
    assert "the same as T = 2*pi*sqrt(a^3/mu), by exact algebra" in said
    assert "both mean something only while a^3*mu >= 0 and mu != 0" in said
    said = ykn(capsys, "period", "--is", "T = pi*sqrt(a^3/mu)", code=1)
    assert "not the same as T = pi*sqrt(a^3/mu)" in said
    assert "the code gives 2 times the formula, wherever it was tried" in said
    said = ykn(capsys, "mean_motion", "--is", "sqrt(mu/a^3)")
    assert "provided that a >= 0 and mu >= 0, which --where can say" in said
    said = ykn(capsys, "mean_motion", "--is", "sqrt(mu/a^3)", "--where", "a > 0, mu > 0")
    assert "provided" not in said


def test_a_mistake_in_the_code_is_found(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = orbits / "src/orbits/ground.py"
    text = module.read_text(encoding="utf-8")
    assert "(1 - math.cos(" in text
    module.write_text(text.replace("(1 - math.cos(", "(1 - math.sin("), encoding="utf-8")
    formula = "s = (1 - cos(horizon))/2"
    found = data(capsys, "coverage", "--keep", "horizon", "--is", formula, code=1)
    (row,) = found["comparisons"]
    assert row["verdict"] == "differs"
    assert row["code_gives"] != row["formula_gives"]


def test_the_rounding_error(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    said = ykn(capsys, "period", "--from", "a=6500..50000")
    assert "period in floats, for mu = 398600.4418, a from 6500 to 50000:" in said
    assert "so every result has at least 15 correct digits" in said
    assert "assumes the known accuracy of the C library in pow" in said
    (row,) = data(capsys, "period", "--from", "a=6500..50000")["rounding"]
    assert 0 < row["seen_at_random_points"] < row["largest_error"] < 5e-11
    assert row["largest_relative_error"] < 5e-16
    assert row["without_a_bound"] == []
    assert row["c_library"] == ["pow"]


def test_a_loop_is_followed_to_its_end(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    where = "mean=1..1.4,e=0.1..0.3"
    (row,) = data(capsys, "eccentric_anomaly", "--from", where, "--boxes", "200")["rounding"]
    assert row["largest_error"] < 1e-15
    said = ykn(capsys, "eccentric_anomaly")
    assert "angle_10 = " in said
    assert "... 7 more" in said


def test_where_there_is_no_bound(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    said = ykn(capsys, "period", "--from", "a=-1..1", "--boxes", "50", code=3)
    assert "no bound: a square root may be of a negative number, in a from" in said
    (row,) = data(capsys, "period", "--from", "a=-1..1", "--boxes", "50", code=3)["rounding"]
    assert row["largest_error"] is None
    assert row["without_a_bound"][0]["reason"] == "a square root may be of a negative number"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["perod"], "no function 'perod' in src; did you mean orbits.kepler.period or"),
        (["period", "--from", "b=1..2"], "b is no input of period; its inputs: a, mu"),
        (["horizon", "--from", "radius=1..2"], "say between which numbers height can lie"),
        (["period", "--from", "a=2..1"], "--from a: 2 is above 1"),
        (["period", "--from", "a=x..1"], "--from reads NAME=LOW..HIGH"),
        (["period", "--from", "7000"], "--from reads NAME=...: '7000'"),
        (["period", "--shape", "a=x"], "--shape reads NAME=3 or NAME=3x3"),
        (["period", "--is", "T = 2*pi*sqrt(A^3/mu)"], "A is no name of the function"),
        (["period", "--is", "x*"], "expected"),
        (["period", "--keep", "nothing"], "no function 'nothing'"),
        (["period", "--is", "T = norm(a)"], "norm() takes a vector; --shape NAME=3 says that an"),
        (["period", "--is", "T = d(a, x)"], "how something changes with the place is no value"),
        (["period", "--is", "T = a'"], "a rate of change is no value that a function returns"),
    ],
)
def test_a_question_that_cannot_be_answered(
    orbits: Path, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    assert message in ykn(capsys, *args, code=2)


SPACE = """import numpy as np


def gravity(r, mu):
    return -mu * r / np.linalg.norm(r) ** 3


def motion(t, y, mu):
    r, v = y[:3], y[3:]
    return np.concatenate([v, gravity(r, mu)])


def frame(r, v):
    h = np.cross(r, v)
    return h, np.cross(v, h) + 0 * h


def landed(r, radius):
    if np.linalg.norm(r) < radius:
        return True, 0.0
    return False, np.linalg.norm(r) - radius
"""


@pytest.fixture
def space(orbits: Path) -> Path:
    """The example with functions of arrays; NumPy is not needed, for nothing is run."""
    (orbits / "src/orbits/space.py").write_text(SPACE, encoding="utf-8")
    return orbits


def test_a_function_of_vectors(space: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ykn(capsys, "gravity", "--shape", "r=3") == (
        "orbits.space.gravity(r, mu)\n"
        "  src/orbits/space.py:4, read without running it\n"
        "\n"
        "  gravity = -mu*r/norm(r)^3\n"
        "\n"
        "  where r_0 to r_2 are the numbers of r\n"
        "\n"
        'compare it: ykn read gravity --shape r=3 --is "<the formula of your paper>"\n'
        "how far floats stray: ykn read gravity --shape r=3 --from r_0=1..2,r_1=1..2,r_2=1..2\n"
    )
    said = ykn(capsys, "motion", "--shape", "y=6")
    assert "  motion[0:3] = y[3:6]\n  motion[3:6] = -mu*y[0:3]/norm(y[0:3])^3\n" in said
    said = ykn(capsys, "frame", "--shape", "r=3,v=3")
    assert "  h = cross(r, v)\n  frame_1 = cross(v, h)" in said
    said = ykn(capsys, "landed", "--shape", "r=3")
    assert "  when norm(r) < radius:\n    landed_1 = 0\n    [0] is True\n" in said
    assert "    landed_1 = norm(r) - radius\n" in said
    # each number is in the data
    (way,) = data(capsys, "gravity", "--shape", "r=3")["ways"]
    assert [row["name"] for row in way["results"]] == ["gravity_0", "gravity_1", "gravity_2"]
    assert way["vectors"] == [
        {
            "name": "gravity",
            "formula": "-mu*r/norm(r)^3",
            "numbers": ["gravity_0", "gravity_1", "gravity_2"],
        }
    ]
    assert "vectors" not in data(capsys, "period")["ways"][0]


def test_a_formula_about_vectors(space: Path, capsys: pytest.CaptureFixture[str]) -> None:
    asked = ("gravity", "--shape", "r=3", "--is")
    said = ykn(capsys, *asked, "a = -mu*r/norm(r)^3")
    assert "  the same as a = -mu*r/norm(r)^3, by exact algebra\n" in said
    assert "    both mean something only while norm(r) != 0\n" in said
    said = ykn(capsys, *asked, "a = mu*r/norm(r)^3", code=1)
    assert "    gravity_0, gravity_1 and gravity_2 differ\n" in said
    assert "    the code gives -1 times the formula, wherever it was tried\n" in said
    said = ykn(capsys, *asked, "a = -mu*r/norm(r)^3 + vec(0, 0, 1)", code=1)
    assert "    gravity_2 differs\n" in said
    assert " for gravity_2, the formula " in said
    (row,) = data(capsys, *asked, "a = -mu*r/norm(r)^3 + vec(0, 0, 1)", code=1)["comparisons"]
    assert (row["verdict"], row["result"]) == ("differs", "gravity_2")
    assert [own["verdict"] for own in row["components"]] == ["same", "same", "differs"]
    (row,) = data(capsys, "period", "--is", "T = 2*pi*sqrt(a^3/mu)")["comparisons"]
    assert "components" not in row


def test_the_rounding_of_a_vector(space: Path, capsys: pytest.CaptureFixture[str]) -> None:
    box = "r[0]=6500..42164,r[1]=-42164..42164,r[2]=-42164..42164,mu=398600.4418"
    said = ykn(capsys, "gravity", "--shape", "r=3", "--from", box)
    assert "gravity_1 in floats, for r[0] from 6500 to 42164, r[1] from -42164 to 42164, " in said
    rows = data(capsys, "gravity", "--shape", "r=3", "--from", box)["rounding"]
    assert [row["result"] for row in rows] == ["gravity_0", "gravity_1", "gravity_2"]
    assert all(row["largest_error"] < 1e-16 for row in rows)


def test_one_side_that_is_zero(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The other side is 0 as well, but for the last of sixty digits: that is no difference."""
    assert "the same as" in ykn(capsys, "period", "--is", "T^2*mu - 4*pi^2*a^3 = 0")
    said = ykn(capsys, "period", "--is", "T^2*mu - 4.0000001*pi^2*a^3 = 0", code=1)
    assert "the formula 0\n" in said


def test_a_function_that_is_not_read(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = orbits / "src/orbits/ground.py"
    module.write_text(
        module.read_text(encoding="utf-8")
        + "\n\ndef whole(x, n=3, kind=None):\n    if kind == 'floor':\n"
        "        return math.floor(x)\n    return sum(x / k for k in range(1, n))\n",
        encoding="utf-8",
    )
    assert main(["read", "whole", "--with", "kind=floor"]) == 3
    error = capsys.readouterr().err
    assert "orbits.ground.whole is not read: math.floor jumps from one value to another" in error
    assert "(src/orbits/ground.py:33)" in error
    said = ykn(capsys, "whole")
    assert "whole = x + x/2" in said
    assert "read for kind=None, n=3, the default (--with and --free change that)" in said
    said = ykn(capsys, "whole", "--with", "n=4")
    assert "whole = x + x/2 + x/3" in said
    assert "read for kind=None, the default (--with and --free change that)" in said
    assert "read for n=4, as --with says" in said
    assert data(capsys, "whole", "--with", "n=4")["read_with"] == {"n": "4"}
