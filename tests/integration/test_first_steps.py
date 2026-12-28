"""The documents that a newcomer follows, followed: every command, edit and output in them.

A document is read from the top. A ``console`` block holds commands after ``$`` and what they
print; a line of its own with ``...`` stands for output that is left out. A ``diff`` block names a
file and the lines to change in it, or a new file; a ``python`` block that begins with ``# src/``
is such a file. ``<!-- follow: example -->`` starts in a new copy of ``examples/orbits``,
``<!-- follow: bare -->`` in one of its code alone and ``<!-- follow: clone -->`` in this
repository.
"""

from __future__ import annotations

import ast
import builtins
import doctest
import re
import shlex
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from ykn._core.config import load_config
from ykn.cli import main
from ykn.evidence.formula import judge_formula
from ykn.reading.project import Sources

pytestmark = pytest.mark.usefixtures("child_finds_ykn")

ROOT = Path(__file__).parents[2]
EXAMPLE = ROOT / "examples" / "orbits"
STEP = re.compile(r"<!-- follow: (\w+) -->|^```(console|diff|python)\n(.*?)^```$", re.M | re.S)
#: How a question of ``ykn start`` ends; what comes after it in a document is typed.
PROMPT = re.compile(r"^(.*?> ?)(.*)$")


def _copy(kind: str, to: Path) -> Path:
    root = to / kind / "orbits"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    if kind == "bare":
        for name in ("claims", "tests", "theories"):
            shutil.rmtree(root / name)
        (root / ".gitignore").unlink()
        settings = (root / "pyproject.toml").read_text(encoding="utf-8")
        (root / "pyproject.toml").write_text(settings.partition("\n[tool.ykn]")[0], "utf-8")
    return root


def _edit(root: Path, block: str) -> None:
    assert root != ROOT
    lines = block.splitlines()
    path = root / lines[0].removeprefix("--- ")
    old = "\n".join(line[1:] for line in lines[1:] if line.startswith("-"))
    new = "\n".join(line[1:] for line in lines[1:] if line.startswith("+"))
    if not old:
        assert not path.exists()
        path.write_text(new + "\n", encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, block
    path.write_text(text.replace(old, new), encoding="utf-8")


def _agrees(shown: list[str], said: list[str]) -> bool:
    """Whether a block shows what was said; ``...`` alone stands for any lines, none included."""
    if not shown:
        return not said
    if shown[0] == "...":
        return any(_agrees(shown[1:], said[i:]) for i in range(len(said) + 1))
    return bool(said) and shown[0] == said[0] and _agrees(shown[1:], said[1:])


def _level(text: str) -> list[str]:
    """Lines without what differs from run to run: the seconds, spaces at the end of a line."""
    lines = re.sub(r"\bin \d+\.\d\ds\b", "in 0.00s", text).strip("\n").split("\n")
    return [line.rstrip() for line in lines]


def _commands(block: str) -> Iterator[tuple[list[str], str]]:
    for part in re.split(r"^\$ ", block, flags=re.M)[1:]:
        command, _, shown = part.partition("\n")
        yield shlex.split(command), shown


@pytest.fixture
def follow(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> Callable[[str], list[str]]:
    monkeypatch.setenv("COLUMNS", "80")

    def answered(shown: str) -> Callable[[str], str]:
        """``input`` with the answers that a block shows after each question."""
        lines = iter(shown.split("\n"))

        def answer(prompt: str = "") -> str:
            asked = prompt.lstrip("\n")
            line = next(line for line in lines if line.startswith(asked.rstrip()))
            typed = line.removeprefix(asked.rstrip()).strip()
            print(f"{prompt}{typed}")
            return typed

        return answer

    def run(text: str) -> list[str]:
        done = []
        for kind, language, block in STEP.findall(text):
            if kind:
                monkeypatch.chdir(tmp_path)  # Windows removes no directory that someone is in
                root = ROOT if kind == "clone" else _copy(kind, tmp_path)
                monkeypatch.chdir(root)
            elif language == "diff":
                _edit(root, block)
            elif language == "python":
                if named := re.match(r"# (src/\S+\.py)\n", block):
                    assert root != ROOT
                    (root / named[1]).write_text(block, encoding="utf-8")
            else:
                for argv, shown in _commands(block):
                    assert argv[0] == "ykn"
                    talks = argv == ["ykn", "start"]
                    with monkeypatch.context() as at:
                        if talks:
                            at.setattr(builtins, "input", answered(shown))
                            at.setattr(sys.stdin, "isatty", lambda: True, raising=False)
                            at.setattr(sys.stdout, "isatty", lambda: True, raising=False)
                        capfd.readouterr()
                        main(argv[1:])
                    said = "".join(capfd.readouterr())
                    assert _agrees(_level(shown), _level(said)), f"{' '.join(argv)}\n{said}"
                    done.append(" ".join(argv))
        return done

    return run


#: The guides, in Turkish and in English.
FIRST_STEPS = ("adoption/00_first_steps.md", "docs/first_steps.md")
THEORIES = ("adoption/03_theories.md", "docs/theories.md")
READING = ("adoption/05_reading_code.md", "docs/reading_code.md")
CONNECTIONS = ("adoption/04_connections.md", "docs/connections.md")


@pytest.mark.parametrize("guide", FIRST_STEPS)
def test_the_guide_for_the_first_steps(follow: Callable[[str], list[str]], guide: str) -> None:
    done = follow((ROOT / guide).read_text(encoding="utf-8"))
    assert done.count("ykn test") == 7
    assert "ykn start" in done
    assert "ykn graph" in done


@pytest.mark.parametrize("guide", THEORIES)
def test_the_guide_for_theories(follow: Callable[[str], list[str]], guide: str) -> None:
    done = follow((ROOT / guide).read_text(encoding="utf-8"))
    asked = " ".join(command.split()[2] for command in done)
    first = "check needs check needs needs laws constant constant missing needs"
    assert asked == f"{first} needs needs constant code code"


@pytest.mark.parametrize("guide", READING)
def test_the_guide_for_reading_code(follow: Callable[[str], list[str]], guide: str) -> None:
    done = follow((ROOT / guide).read_text(encoding="utf-8"))
    assert done == [
        "ykn read speed",
        "ykn read mean_motion --is n = sqrt(mu/a^3)",
        "ykn read period --is T = 2*pi*sqrt(a^2/mu)",
        r"ykn read period --is T = 2\pi\sqrt{\frac{a^3}{\mu}}",
        "ykn docs",
        "ykn docs speed",
        "ykn docs drag",
        "ykn docs deceleration",
        "ykn read deceleration --in-part",
        "ykn read rate",
        "ykn read rate --with per=day --is n = 86400*sqrt(mu/a^3)",
        "ykn read period --from a=6500..42164",
        "ykn read gravity --shape r=3",
        "ykn read gravity --shape r=3 --is a = mu*r/norm(r)^3",
        "ykn slips",
    ]


@pytest.mark.parametrize("guide", READING)
def test_the_claim_about_a_region_of_space(tmp_path: Path, guide: str) -> None:
    """The test in the guide, with the function in it, says something that is shown."""
    text = (ROOT / guide).read_text(encoding="utf-8")
    blocks = [own[1] for own in re.findall(r"^```(diff|python)\n(.*?)^```$", text, re.M | re.S)]
    function, test = (own for own in blocks if "gravity(" in own)
    root = _copy("example", tmp_path)
    _edit(root, function)
    called = ast.parse(test).body[0].body[0].value  # type: ignore[attr-defined]
    study = {own.arg: ast.literal_eval(own.value) for own in called.keywords}
    study |= {"function": called.args[0].id, "formula": ast.literal_eval(called.args[1])}
    reasons, values = judge_formula(study, Sources.of(load_config(cwd=root)))
    assert reasons == []
    assert values["symbol"] == "orbits.space.gravity"


@pytest.mark.parametrize("pair", [FIRST_STEPS, THEORIES, READING, CONNECTIONS])
def test_a_guide_shows_the_same_in_both_languages(pair: tuple[str, str]) -> None:
    """What is typed and what comes out, and as many headings and tables."""
    turkish, english = ((ROOT / name).read_text(encoding="utf-8") for name in pair)

    def shape(text: str) -> tuple[list[tuple[str, str]], list[str], int]:
        blocks = re.findall(r"^```(\w+)\n(.*?)^```$", text, re.M | re.S)
        plain = [(kind, re.sub("/home/(sen/proje|you/project)", "~", b)) for kind, b in blocks]
        words = [(kind, b if kind != "sh" else re.sub("#.*", "", b)) for kind, b in plain]
        return words, re.findall(r"^#+(?= )", text, re.M), text.count("\n|---")

    assert shape(turkish) == shape(english)


def test_the_readme_of_the_example(follow: Callable[[str], list[str]]) -> None:
    done = follow((EXAMPLE / "README.md").read_text(encoding="utf-8"))
    ranged = "ykn start period --says T = 2*pi*sqrt(a^3/mu) --for a=6500..42164 --within 1e-14"
    assert done == [
        *["ykn test"] * 3,
        f"{ranged} --name every_orbit",
        "ykn test",
        "ykn theory code",
        "ykn impact kepler:closed",
    ]


def test_the_readme(follow: Callable[[str], list[str]]) -> None:
    done = follow((ROOT / "README.md").read_text(encoding="utf-8"))
    asked = [command.split()[1] for command in done]
    assert asked == ["test", "read", "read", "docs", "slips", "theory", "why", "impact"]


def test_the_picture_in_the_readme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``ykn graph --output assets/orbits.svg`` in the example draws it again."""
    monkeypatch.chdir(_copy("example", tmp_path))
    assert main(["test"]) == 0
    assert main(["graph", "--output", "orbits.svg"]) == 0
    drawn = Path("orbits.svg").read_text(encoding="utf-8")
    assert drawn == (ROOT / "assets/orbits.svg").read_text(encoding="utf-8")


def test_the_notes_from_python() -> None:
    text = (ROOT / "memory/03_store_and_retrieval.md").read_text(encoding="utf-8")
    source = "\n".join(re.findall(r"^```python\n(.*?)^```$", text, re.M | re.S))
    example = doctest.DocTestParser().get_doctest(source, {}, "notes", None, 0)
    assert len(example.examples) == 7
    assert doctest.DocTestRunner().run(example).failed == 0


def test_a_block_is_compared_line_by_line() -> None:
    assert _agrees(["a", "...", "c"], ["a", "c"])
    assert _agrees(["...", "b", "..."], ["a", "b", "b", "c"])
    assert not _agrees(["a", "...", "c"], ["a", "c", "d"])
    assert not _agrees(["a", "c"], ["a", "b", "c"])
    assert not _agrees(["a", "b ... c"], ["a", "b and c"])  # only alone on its line


def test_the_example_is_what_the_command_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing in the example was made up beside the expected values."""
    root = _copy("bare", tmp_path)
    monkeypatch.chdir(root)
    period = ["period", "--says", "T = 2 pi sqrt(a^3 / mu)", "--for", "a=1,4", "--for", "mu=1"]
    kepler = ["eccentric_anomaly", "--says", "E - e sin E = mean"]
    kepler += ["--for", "mean=pi/2 - 0.5, pi", "--for", "e=0.5"]
    says = "at t = 0 the body is closest: a (1 - e) from the Earth"
    closest = ["position", "--says", says, "--for", "t=0", "--for", "a=1", "--for", "e=0.5"]
    for answers in (period, kepler, closest):
        assert main(["start", *answers]) == 0
    capsys.readouterr()

    def files(at: Path) -> dict[str, str]:
        listed = (p for p in at.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        return {p.relative_to(at).as_posix(): p.read_text(encoding="utf-8") for p in listed}

    made, kept = files(root), files(_copy("example", tmp_path))
    written = {name for name in kept if name.startswith("theories/")}  # by hand, as a theory is
    assert made.keys() == kept.keys() - written
    for name, text in made.items():
        lines = [line for line in kept[name].split("\n") if not line.startswith("theories = ")]
        for line in text.split("\n"):
            if line.endswith(": ...,") and line not in lines:
                begun = line.removesuffix("...,")  # the case, with a value in the place of ...
                lines = [line if other.startswith(begun) else other for other in lines]
        assert [line for line in lines if "# by hand" not in line] == text.split("\n"), name
