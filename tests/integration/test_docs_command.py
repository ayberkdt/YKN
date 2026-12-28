"""``ykn docs`` on the example project and on the samples: what it prints, its codes, its data."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.calls import CallIndex
from ykn.cli import main
from ykn.reading.docs import Documented, of_function

ROOT = Path(__file__).resolve().parents[2]
ORBITS = ROOT / "examples" / "orbits"
SAMPLES = ROOT / "tests" / "fixtures" / "reading"


@pytest.fixture
def orbits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "orbits"
    shutil.copytree(ORBITS, project, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.chdir(project)
    return project


def ykn(capsys: pytest.CaptureFixture[str], *args: str, code: int = 0) -> str:
    assert main(["docs", *args]) == code
    out, err = capsys.readouterr()
    return out if code != 2 else err


def data(capsys: pytest.CaptureFixture[str], *args: str, code: int = 0) -> Any:
    assert main(["docs", *args, "--json"]) == code
    return json.loads(capsys.readouterr().out)


def test_every_formula_of_the_example_is_what_its_function_computes(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ykn(capsys) == (
        "3 functions have a formula in the docstring. It is\n"
        "  3  what the code computes\n"
        "\n"
        "1 of those that agree speaks of something that only the code explains\n"
        "\n"
        "that was looked at with random inputs; ykn docs NAME asks exact algebra as well\n"
        "every function, with the reason: ykn docs --all\n"
    )


def test_one_function(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ykn(capsys, "speed") == (
        "orbits.ground.speed\n"
        "  src/orbits/ground.py:25, read without running it\n"
        "\n"
        "  line 26: v^2 = mu*(2/r - 1/a)\n"
        "    the code computes it, by exact algebra\n"
        "    r is distance\n"
        "\n"
        "the docstring does not say what distance is in the code\n"
        "\n"
        "under which conditions: ykn read orbits.ground.speed"
        ' --is "v^2 = mu*(2/distance - 1/a)"\n'
    )


def test_the_proposed_question_can_be_asked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every question that ``ykn docs NAME`` proposes, with the answer that it was given."""
    monkeypatch.chdir(SAMPLES)
    answers = []
    for row in data(capsys, "samples.said", "samples.customs", code=1)["functions"]:
        for equation in filter(lambda each: each["asks"], row["equations"]):
            assert equation["verdict"] in ("same", "units")
            asks = equation["asks"]
            given = [f"--with={name}={value}" for name, value in asks["with"].items()]
            given += [f"--where={fact}" for fact in asks["where"]]
            given += [f"--free={name}" for name in row["free"]]
            main(["read", row["symbol"], *given, "--is", asks["is"], "--json"])
            found = json.loads(capsys.readouterr().out)["comparisons"]
            mine = {one["verdict"] for one in found if equation["when"] in (None, one["when"])}
            answers += [(row["symbol"], one) for one in mine]
    assert [one for one in answers if one[1] != "same"] == [("samples.said.turned", "differs")]
    assert len(answers) == 61


def test_an_input_that_nobody_thought_of(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``atan(y/x)`` for ``atan2(y, x)``: right for the usual inputs, and for no negative ``x``."""
    monkeypatch.chdir(SAMPLES)
    said = ykn(capsys, "samples.said.turned")
    assert "    the code computes it, at 12 random inputs\n    not at every input: at y = " in said
    assert '\nin exact algebra: ykn read samples.said.turned --is "phi = atan(y/x)"\n' in said
    (row,) = data(capsys, "samples.said.turned")["functions"]
    assert (row["verdict"], row["equations"][0]["derived"]) == ("same", False)
    assert row["equations"][0]["note"].startswith("not at every input: at y = ")


def test_what_belongs_to_the_question(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(SAMPLES)
    for name, command in (
        ("drag", 'samples.said.drag --where "Re < 1" --is "C_D = 24/Re"'),
        ("samples.said.swapped", 'samples.said.swapped --free p --free x --is "r = q*p/(p + 2*x)"'),
        ("at_rest", 'samples.said.at_rest --with v=0 --is "E = m*g*h"'),
        ("vis_viva", 'samples.said.vis_viva --is "v = sqrt(2*(MU/r - MU/(2*a)))"'),
        (
            "one_of_these",
            'samples.said.one_of_these --where "angle < 60" --is "K = (1.1 - 0.7*Q)*(1 + Q^2)"',
        ),
    ):
        assert ykn(capsys, name).endswith(f"\nunder which conditions: ykn read {command}\n"), name


def test_in_other_units(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(SAMPLES)
    said = ykn(capsys, "samples.said.sag")
    assert (
        "    the code computes it in other units, by exact algebra\n    with P/1000 for P\n" in said
    )
    asks = 'ykn read samples.said.sag --is "K = 0.2 + 0.03*P_2 + 0.05*log(P_2)"'
    assert said.endswith(f"\nunder which conditions: {asks}\n")


def test_what_is_only_seen_at_random_inputs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A constant with fewer digits is another number, so algebra has nothing to derive."""
    monkeypatch.chdir(SAMPLES)
    said = ykn(capsys, "samples.said.rounded")
    assert re.search(r"but for the digits of a constant, at \d+ random inputs\n", said)


def test_a_slip_in_the_code_is_found(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = orbits / "src/orbits/kepler.py"
    text = module.read_text(encoding="utf-8")
    module.write_text(
        text.replace("return 2 * math.pi / period", "return math.pi / period"), "utf-8"
    )
    said = ykn(capsys, code=1)
    assert "  1  not what the code computes\n  2  what the code computes\n" in said
    assert "orbits.kepler.mean_motion  src/orbits/kepler.py:13\n" in said
    assert "  line 14: n = sqrt(mu/a^3)\n" in said
    assert "    the code gives 0.5 times the formula, at every input\n" in said
    row = next(r for r in data(capsys, code=1)["functions"] if r["verdict"] == "differs")
    assert row["symbol"] == "orbits.kepler.mean_motion"
    (equation,) = row["equations"]
    assert equation["factor"] == "0.5"
    assert 2 * float(equation["code_gives"]) == pytest.approx(float(equation["formula_gives"]))


def test_what_can_be_named(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A function, a module, a class or a file."""
    assert [row["symbol"] for row in data(capsys, "orbits.ground")["functions"]] == [
        "orbits.ground.horizon",
        "orbits.ground.speed",
    ]
    assert len(data(capsys, "src/orbits/kepler.py")["functions"]) == 1
    assert data(capsys, "speed", "mean_motion")["counts"]["same"] == 2
    assert "no function here has a formula" in ykn(capsys, "orbits.kepler.period", "position")
    assert ykn(capsys, "period", code=3) == (
        "orbits.kepler.period has no formula in its docstring\n"
    )
    assert "nothing_like_that" in ykn(capsys, "nothing_like_that", code=2)


def test_nothing_of_the_project_is_run(orbits: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = orbits / "src/orbits/ground.py"
    module.write_text("raise SystemExit(9)\n" + module.read_text("utf-8"), "utf-8")
    assert "3  what the code computes" in ykn(capsys)


def test_the_samples(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.chdir(SAMPLES)
    said = ykn(capsys, "samples.said", "--all", code=1)
    assert "  line 26: \\dot{A} = \\sqrt{\\mu a}\n    the code: twice = sqrt(mu*a)/2\n" in said
    assert "    the code gives 0.5 times the formula, at every input\n" in said
    assert "  samples.said.sag: with P/1000 for P\n" in said
    assert "  samples.said.unknown: alpha is no name of the code\n" in said
    _, _, some = said.partition("\n1 of the rest holds at some inputs and not at others:\n\n")
    assert some.startswith("samples.said.heat_given_up  src/samples/said.py:")
    assert re.search(
        r"Q = C \(T_in - T_out\)\n    at T_in = .*: the code gives (.*), .* -\1\n", some
    )
    counts = data(capsys, "samples.said", code=1)["counts"]
    assert counts == {
        "differs": 19,
        "same": 42,
        "near": 1,
        "units": 6,
        "partly": 9,
        "open": 19,
        "unread": 0,
    }
    assert "not compared\n    alpha is no name of the code\n" in ykn(capsys, "unknown", code=3)


def test_the_others_say_what_a_letter_means(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A single function is asked, and those beside it that use the same letter are read as well."""
    monkeypatch.chdir(SAMPLES)
    said = ykn(capsys, "surface", code=1)
    assert "    epsilon is voidage, as in 2 other functions; taking Phi_s for sphericity\n" in said
    assert [row["symbol"] for row in data(capsys, "surface", code=1)["functions"]] == [
        "samples.customs.surface"
    ]
    assert data(capsys, "samples.customs", code=1)["counts"]["differs"] == 1


def test_several_processes_say_the_same(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(SAMPLES)
    alone = data(capsys, "samples.said", "--jobs", "1", code=1)
    assert data(capsys, "samples.said", "--jobs", "2", code=1) == alone


def test_one_failure_does_not_end_the_work_on_the_others(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing(index: CallIndex, symbol: str, **more: Any) -> Documented | None:
        if symbol.endswith(".drag"):
            raise KeyError("rho")
        return of_function(index, symbol, **more)

    monkeypatch.setattr("ykn.commands.docs.of_function", failing)
    names = ["samples.said.period", "samples.said.drag"]
    rows = data(capsys, "--project", str(SAMPLES), "--jobs", "1", *names)["functions"]
    said = {row["symbol"].rpartition(".")[2]: (row["verdict"], row["reason"]) for row in rows}
    assert said == {
        "period": ("same", None),
        "drag": ("unread", "ykn itself failed on it (KeyError: 'rho')"),
    }
