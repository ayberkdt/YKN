"""``ykn graph``: what rests on what, as text, as a picture and as a page (ADR-0044)."""

from __future__ import annotations

import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main
from ykn.reporting.graph import MOST_DRAWN
from ykn.reporting.graph_page import MOST_LISTED

pytestmark = pytest.mark.usefixtures("child_finds_ykn")

EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"
SVG = "{http://www.w3.org/2000/svg}"


@pytest.fixture
def orbits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The example without its claims: a project that never heard of ykn."""
    root = tmp_path / "orbits"
    for name in ("src", "pyproject.toml"):
        source = EXAMPLE / name
        copy = shutil.copytree if source.is_dir() else shutil.copyfile
        root.mkdir(exist_ok=True)
        copy(source, root / name)
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    text = text.partition("[tool.ykn]")[0]
    (root / "pyproject.toml").write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _files(root: Path) -> set[str]:
    found = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    return {name for name in found if "__pycache__" not in name}


def _out(capsys: pytest.CaptureFixture[str], *argv: str, code: int = 0) -> str:
    capsys.readouterr()
    assert main(["graph", *argv]) == code
    said = capsys.readouterr()
    return said.out if code == 0 else said.err


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    return dict(json.loads(_out(capsys, *argv, "--json")))


TEXT = """\
orbits: 8 functions compute something, or rest on one that does: none has a claim yet.

What rests on what (below each of the functions, what it rests on):
  coverage                 no claim, no test
    altitude               no claim, no test
      position             no claim, no test
        eccentric_anomaly  no claim, no test
        mean_motion        no claim, no test
          period           no claim, no test
    horizon                no claim, no test
  speed                    no claim, no test
    position               as above

Where to start: no claim yet, and the most rests on the first
  orbits.kepler.period: 5 others rest on it, and no test reaches it
"""


def test_a_project_without_settings_is_drawn_and_not_touched(
    orbits: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _files(orbits)
    text = _out(capsys)
    assert text.startswith(TEXT)
    assert text.endswith(
        "next: ykn start orbits.kepler.period\ndraw it: ykn graph --output graph.html\n"
    )
    assert _files(orbits) == before
    found = _json(capsys)
    assert found["start"][0] == "orbits.kepler.period"
    rows = {row["function"]: row for row in found["functions"]}
    assert rows["orbits.kepler.position"] == {
        "function": "orbits.kepler.position",
        "path": "src/orbits/kepler.py",
        "line": 26,
        "state": "bare",
        "claims": [],
        "rests_on": ["orbits.kepler.eccentric_anomaly", "orbits.kepler.mean_motion"],
        "used_by": ["orbits.ground.altitude", "orbits.ground.speed"],
        "reached_by_tests": False,
        "computes": True,
    }
    assert _files(orbits) == before


@pytest.mark.parametrize(
    ("about", "left"),
    [
        ("mean_motion", "altitude coverage mean_motion period position speed"),
        ("orbits.ground.horizon", "coverage horizon"),
        (
            "src/orbits/kepler.py",
            "altitude coverage eccentric_anomaly mean_motion period position speed",
        ),
        ("orbits.ground", None),
        ("ground", None),
    ],
)
def test_the_part_that_a_name_means(
    orbits: Path, capsys: pytest.CaptureFixture[str], about: str, left: str | None
) -> None:
    functions = _json(capsys, "--about", about)["functions"]
    names = [row["function"].rpartition(".")[2] for row in functions]
    assert sorted(names) == (left.split() if left else sorted(names))
    assert len(names) == (len(left.split()) if left else 8)
    text = _out(capsys, "--about", about)
    assert f"draw it: ykn graph --about {about} --output graph.html" in text
    # what it offers for a next claim is in the part, and so is what the page leads to
    offered = _json(capsys, "--about", about)["start"]
    assert offered
    assert {name.rpartition(".")[2] for name in offered} <= set(names)
    _page(orbits, capsys, "--about", about)


@pytest.mark.parametrize(
    ("argv", "says"),
    [
        (
            ("--about", "anomaly"),
            "; did you mean orbits.kepler.eccentric_anomaly?",
        ),
        (("--about", "nothing"), "no computing function or module 'nothing' in the project\n"),
        (("--output", "graph.png"), "--output ends in .html or .svg"),
        (("missing",), "not a directory: missing"),
    ],
)
def test_what_cannot_be_drawn_is_said(
    orbits: Path, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...], says: str
) -> None:
    assert says in _out(capsys, *argv, code=2)


def test_a_project_with_nothing_to_draw(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "read.py").write_text("def read(path):\n    return open(path).read()\n", "utf-8")
    said = _out(capsys, str(tmp_path), "--output", str(tmp_path / "graph.html"))
    assert "no function was seen to compute something" in said
    page = ET.fromstring((tmp_path / "graph.html").read_text("utf-8").partition("\n")[2])
    assert page.find(f".//{SVG}svg") is None
    (tmp_path / "graph.html").unlink()
    assert "What rests on what" not in _out(capsys, str(tmp_path))


# --- with claims -------------------------------------------------------------------------------


def _claim(root: Path, name: str, at: int, state: str) -> None:
    """A claim about a function of kepler.py; its test passes, fails or is skipped."""
    side = {
        "schema_version": "1.3",
        "method_id": f"orbits.{name}",
        "implementations": [{"symbol": f"orbits.kepler.{name}"}],
        "citations": [],
        "required_claims": [
            {
                "claim_id": f"orbits.{name}#main",
                "proposition": f"what is said of {name} & <b>more</b>",
                "scope": {"a": {"points": [at]}},
                "requirement": {"kind": "code_test"},
            }
        ],
    }
    (root / "claims").mkdir(exist_ok=True)
    (root / f"claims/{name}.method.json").write_text(json.dumps(side), encoding="utf-8")
    body = {"pass": "assert True", "fail": "assert False", "skip": "pytest.skip('later')"}[state]
    (root / "tests").mkdir(exist_ok=True)
    (root / f"tests/test_{name}.py").write_text(
        "import pytest\nfrom ykn.evidence.pytest_plugin import observe\n"
        f"from orbits.kepler import {name}\n\n\n"
        f"@pytest.mark.ykn_claim('orbits.{name}#main')\ndef test_it():\n"
        f"    observe('a', {at})\n    assert {name}\n    {body}\n",
        encoding="utf-8",
    )


@pytest.fixture
def claimed(orbits: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    with (orbits / "pyproject.toml").open("a", encoding="utf-8") as handle:
        handle.write('[tool.ykn]\nroots = ["src"]\nsidecars = ["claims/*.method.json"]\n')
    _claim(orbits, "period", 1, "pass")
    _claim(orbits, "position", 2, "skip")
    _claim(orbits, "eccentric_anomaly", 3, "fail")
    assert main(["test"]) == 1
    capsys.readouterr()
    return orbits


def test_each_function_has_the_state_of_its_claims(
    claimed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    states = {row["function"]: row["state"] for row in _json(capsys)["functions"]}
    assert {name.removeprefix("orbits."): state for name, state in states.items()} == {
        "ground.altitude": "bare",
        "ground.coverage": "bare",
        "ground.horizon": "bare",
        "ground.speed": "bare",
        "kepler.eccentric_anomaly": "fails",
        "kepler.mean_motion": "quiet",  # the test of position reaches it
        "kepler.period": "shown",
        "kepler.position": "hole",
    }
    text = _out(capsys)
    assert ": 1 shown, 1 not shown yet, 1 with a test against it, 5 without a claim." in text
    assert re.search(r"^ +position +not shown yet$", text, re.M)
    assert "ykn start orbits.kepler.mean_motion" in text  # the first one without a claim


def _page(root: Path, capsys: pytest.CaptureFixture[str], *argv: str) -> ET.Element:
    _out(capsys, "--output", "graph.html", *argv)
    text = (root / "graph.html").read_text(encoding="utf-8")
    head, _, rest = text.partition("\n")
    assert head == "<!DOCTYPE html>"
    return ET.fromstring(rest)


def _words(element: ET.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def test_the_page_has_the_picture_and_every_function(
    claimed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = _page(claimed, capsys)
    ids = {e.get("id") for e in page.iter() if e.get("id")}
    links = [e.get("href") or "" for e in page.iter() if e.get("href")]
    assert links
    assert all(link[:1] == "#" and link[1:] in ids for link in links)  # each leads somewhere
    nodes = {
        _words(node.find(f"{SVG}title")).partition(":")[0]: node  # type: ignore[arg-type]
        for node in page.iter(f"{SVG}a")
    }
    assert len(nodes) == 8
    assert (nodes["orbits.kepler.period"].get("class") or "").split()[:2] == ["node", "shown"]
    items = {_words(e[1][0]): _words(e) for e in page.iter("li") if e.get("id")}
    assert "what is said of period & <b>more</b>" in items["period"]
    assert "Shown for a = 1." in items["period"]
    assert "Used by mean_motion." in items["period"]
    assert "Contradicted" in items["eccentric_anomaly"]
    assert "Rests on orbits.kepler.position. Used by coverage." in items["altitude"]
    key = next(e for e in page.iter("div") if e.get("class") == "key")
    assert len(key) == 5  # only the marks that the picture has


def test_pointing_at_a_function_brings_out_its_neighbourhood(
    claimed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = _page(claimed, capsys)
    names = {}
    for node in page.iter(f"{SVG}a"):
        title = _words(node.find(f"{SVG}title"))  # type: ignore[arg-type]
        kinds = {int(word[1:]) for word in (node.get("class") or "").split() if word[0] == "r"}
        names[title.partition(":")[0].rpartition(".")[2]] = (
            int((node.get("id") or "n")[1:]),
            kinds,
        )
    number = names["mean_motion"][0]
    assert {name for name, (_, near) in names.items() if number in near} == {
        "coverage",
        "altitude",
        "speed",
        "position",
        "mean_motion",
        "period",
    }
    style = "".join("".join(e.itertext()) for e in page.iter("style"))
    assert f".map:has(#n{number}:is(:hover, :focus-visible)) .r{number}" in style


def test_page_and_picture_run_and_load_nothing(
    claimed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _out(capsys, "--output", "graph.html")
    _out(capsys, "--output", "graph.svg")
    page = (claimed / "graph.html").read_text(encoding="utf-8")
    picture = (claimed / "graph.svg").read_text(encoding="utf-8")
    assert "default-src 'none'; style-src 'unsafe-inline'" in page
    for text in (page, picture):
        assert "<script" not in text
        assert not re.search(r"\b(src|onclick|onload)=|url\((?!#)|@import", text)
        assert set(re.findall(r"https?://[^\"' <]+", text)) == {"http://www.w3.org/2000/svg"}
        assert "<b>" not in text
    root = ET.fromstring(picture)
    assert root.tag == f"{SVG}svg"
    assert root.find(f".//{SVG}a") is None  # a picture leads nowhere
    assert len(root.findall(f"{SVG}g")) == 8


def test_a_claim_about_something_else_is_counted(
    claimed: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = (claimed / "claims/period.method.json").read_text(encoding="utf-8")
    text = text.replace("kepler.period", "kepler.MU_EARTH").replace("orbits.period", "orbits.mu")
    (claimed / "claims/mu.method.json").write_text(text, encoding="utf-8")
    assert "1 claim is about something else." in _out(capsys)


# --- large projects ----------------------------------------------------------------------------


def _large(root: Path, modules: int, functions: int) -> None:
    """Modules of functions, each of which rests on its namesake in the next module."""
    for m in range(modules):
        path = root / "src" / "big" / f"part{m // 10}" / f"m{m}.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        after = m + 1 < modules
        lines = [f"from big.part{(m + 1) // 10} import m{m + 1}\n"] if after else []
        for n in range(functions):
            below = f"m{m + 1}.f{m + 1}_{n}(x)" if after else "x"
            lines.append(f"def f{m}_{n}(x):\n    return {below} * 3 + x * 2 - 1\n")
        path.write_text("\n\n".join(lines), encoding="utf-8")
    for directory in (root / "src/big", *(root / "src/big").iterdir()):
        (directory / "__init__.py").write_text("", encoding="utf-8")


def test_a_large_project_is_drawn_by_its_modules(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _large(tmp_path, 12, 8)
    monkeypatch.chdir(tmp_path)
    page = _page(tmp_path, capsys)
    labels = [_words(e) for e in page.iter(f"{SVG}text") if e.get("class") == "name"]
    assert labels[:2] == ["part0.m0", "part0.m1"]
    assert len(labels) == 12
    assert "ykn graph --about MODULE" in _words(page)
    assert sum(1 for e in page.iter("li") if (e.get("id") or "x")[0] == "f") == 96
    # one module: its functions, with the rest of the project around them
    page = _page(tmp_path, capsys, "--about", "big.part0.m3")
    names = [_words(e) for e in page.iter(f"{SVG}text") if e.get("class") == "name"]
    assert len([name for name in names if name.startswith("f3_")]) == 8
    assert len(names) <= MOST_DRAWN


def test_a_very_large_project_lists_what_asks_for_something(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _large(tmp_path, 90, 12)
    assert MOST_LISTED < 90 * 12
    monkeypatch.chdir(tmp_path)
    page = _page(tmp_path, capsys)
    # ninety modules are too many as well: their packages stand for them
    labels = [_words(e) for e in page.iter(f"{SVG}text") if e.get("class") == "name"]
    assert labels == [f"part{i}" for i in range(9)]
    listed = [e for e in page.iter("li") if (e.get("id") or "x")[0] == "f"]
    assert len(listed) == 5  # where to start
    heads = [_words(e) for e in page.iter("h2")]
    assert "big.part0.m0 12 functions" in heads
    ids = {e.get("id") for e in page.iter() if e.get("id")}
    assert all((e.get("href") or "#")[1:] in ids for e in page.iter() if e.get("href"))


def test_modules_that_rest_on_each_other_are_drawn_the_way_of_most_calls(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _large(tmp_path, 9, 9)
    back = tmp_path / "src/big/part0/m2.py"
    with back.open("a", encoding="utf-8") as handle:
        handle.write("\n\nfrom big.part0 import m1\n\n\ndef again(x):\n    return m1.f1_2(x) * 2\n")
    monkeypatch.chdir(tmp_path)
    page = _page(tmp_path, capsys)
    assert len([e for e in page.iter(f"{SVG}path") if "line" in (e.get("class") or "")]) == 8
    note = next(_words(e) for e in page.iter("p") if e.get("class") == "note")
    assert "One line between modules that rest on each other, with fewer calls, not drawn." in note
