"""``ykn lsp``: what stands in an editor beside the code and the theory (ADR-0053)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main
from ykn.servers.lsp import Editor, path_of
from ykn.servers.rpc import Framed, Pipe

EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"
KEPLER, THEORY = "src/orbits/kepler.py", "theories/kepler.theory.toml"
#: A theory that is checked in no time, for the tests that look again and again.
SMALL = """schema = "ykn-theory/1"
title = "Kepler's third law"

[quantities]
mu = { means = "gravitational parameter", unit = "km^3/s^2", sign = "positive" }
a  = { means = "semi-major axis", unit = "km", sign = "positive" }
n  = { means = "mean motion", unit = "rad/s", sign = "positive" }
T  = { means = "orbital period", unit = "s", sign = "positive" }

[assumptions.third_law]
says = "n^2*a^3 = mu"
basis = "law"

[assumptions.round]
says = "T = 2*pi/n"
basis = "definition"

[results.squares]
says = "T^2*mu = 4*pi^2*a^3"

[code.period]
function = "orbits.kepler.period"
gives = "T"
"""


class Kept(Pipe):
    """A pipe that keeps what the server writes."""

    def __init__(self) -> None:
        super().__init__(io.BytesIO(), io.BytesIO())
        self.said: list[dict[str, Any]] = []

    def write(self, message: Any) -> None:
        self.said.append(json.loads(json.dumps(message)))


class Talk:
    """An editor that has a project open; it asks and hears the answers."""

    def __init__(self, root: Path, **workspace: Any) -> None:
        self.root, self.pipe = root, Kept()
        self.editor = Editor(self.pipe, Path.cwd(), "1")
        capabilities = {"workspace": workspace}
        params = {"processId": None, "rootUri": root.as_uri(), "capabilities": capabilities}
        self.begun = self.ask("initialize", **params)["result"]
        self.tell("initialized")

    def ask(self, method: str, **params: Any) -> dict[str, Any]:
        said = self.editor.answer({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        assert said is not None
        return said

    def tell(self, method: str, **params: Any) -> None:
        assert self.editor.answer({"jsonrpc": "2.0", "method": method, "params": params}) is None

    def uri(self, name: str) -> str:
        return (self.root / name).as_uri()

    def open(self, name: str, text: str | None = None) -> None:
        text = (self.root / name).read_text(encoding="utf-8") if text is None else text
        self.tell("textDocument/didOpen", textDocument={"uri": self.uri(name), "text": text})

    def write(self, name: str, text: str) -> None:
        """The text in the editor changes; the file does not."""
        changes = [{"text": "not this one"}, {"text": text}]
        document = {"uri": self.uri(name)}
        self.tell("textDocument/didChange", textDocument=document, contentChanges=changes)

    def save(self, name: str, text: str) -> None:
        self.write(name, text)
        (self.root / name).write_text(text, encoding="utf-8")
        self.tell("textDocument/didSave", textDocument={"uri": self.uri(name)})
        self.editor.look()

    def notes(self, name: str) -> list[tuple[int, str]]:
        found = self.ask("textDocument/codeLens", textDocument={"uri": self.uri(name)})["result"]
        return [(n["range"]["start"]["line"] + 1, n["command"]["title"]) for n in found]

    def under(self, name: str, line: int, character: int) -> str | None:
        """What stands under the pointer; lines are counted from 1 here."""
        position = {"line": line - 1, "character": character}
        found = self.ask(
            "textDocument/hover", textDocument={"uri": self.uri(name)}, position=position
        )
        return None if found["result"] is None else str(found["result"]["contents"]["value"])

    def remarks(self, name: str) -> list[tuple[int, int, str]] | None:
        """The last remarks that the editor was told for a file: line, severity and text."""
        for message in reversed(self.pipe.said):
            told = message.get("method") == "textDocument/publishDiagnostics"
            if told and message["params"]["uri"] == self.uri(name):
                return [
                    (d["range"]["start"]["line"] + 1, d["severity"], d["message"])
                    for d in message["params"]["diagnostics"]
                ]
        return None


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The example project with the records of one run."""
    root = tmp_path_factory.mktemp("editor") / "orbits with ünicode"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    here, before = Path.cwd(), os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = str(Path(__file__).parents[2] / "src")
    os.chdir(root)
    try:
        assert main(["test", "--json"]) == 0
        os.chdir(here)
        yield root
    finally:
        os.chdir(here)
        os.environ.pop("PYTHONPATH")
        if before is not None:
            os.environ["PYTHONPATH"] = before


@pytest.fixture
def project(recorded: Path, tmp_path: Path) -> Path:
    """The project with a smaller theory, to be changed."""
    root = tmp_path / "orbits"
    shutil.copytree(recorded, root)
    (root / THEORY).write_text(SMALL, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def looked(recorded: Path) -> Talk:
    """An editor that has looked once; for the questions that change nothing."""
    talk = Talk(recorded)
    talk.editor.look()
    return talk


# --- the protocol --------------------------------------------------------------------------------


def _code(answer: dict[str, Any]) -> int:
    return int(answer["error"]["code"])


def test_the_order_of_a_conversation(project: Path) -> None:
    editor = Editor(Kept(), project, "1")
    assert editor.answer({"id": 1, "method": "textDocument/hover"})["error"]["code"] == -32002  # type: ignore[index]
    talk = Talk(project)
    assert talk.begun["serverInfo"] == {"name": "ykn", "version": "1"}
    assert talk.begun["capabilities"]["positionEncoding"] == "utf-16"
    assert _code(talk.ask("initialize")) == -32600
    assert _code(talk.ask("textDocument/rename")) == -32601
    assert _code(talk.ask("textDocument/hover")) == -32602  # without a document
    talk.tell("$/setTrace", value="off")
    talk.tell("textDocument/didOpen")  # a notification gets no answer, also a wrong one
    assert talk.editor.answer({"jsonrpc": "2.0", "id": "ykn-1", "result": None}) is None
    assert _code(talk.editor.answer([1]) or {}) == -32600
    assert talk.ask("shutdown")["result"] is None
    assert _code(talk.ask("textDocument/hover")) == -32600


@pytest.mark.parametrize(
    ("said", "code"),
    [
        ([{"id": 1, "method": "shutdown"}, {"method": "exit"}], 0),
        ([{"method": "exit"}], 1),
        ([], 1),
    ],
)
def test_the_exit_code_says_whether_the_editor_took_its_leave(
    project: Path, said: list[dict[str, Any]], code: int
) -> None:
    out = io.BytesIO()
    packed = Framed(io.BytesIO(), out)
    packed.write({"id": 0, "method": "initialize", "params": {"rootUri": project.as_uri()}})
    for message in said:
        packed.write(message)
    pipe = Framed(io.BytesIO(out.getvalue()), io.BytesIO())
    assert Editor(pipe, project, "1").serve() == code


def test_what_the_editor_can_do_is_used(project: Path) -> None:
    talk = Talk(
        project,
        codeLens={"refreshSupport": True},
        didChangeWatchedFiles={"dynamicRegistration": True},
    )
    talk.editor.look()
    first, *_, last = [m for m in talk.pipe.said if "id" in m]
    (watched,) = first["params"]["registrations"]
    globs = [w["globPattern"] for w in watched["registerOptions"]["watchers"]]
    assert "**/*.theory.toml" in globs
    assert "**/.science/evidence/**" in globs
    assert last["method"] == "workspace/codeLens/refresh"
    plain = Talk(project)  # an editor that can do neither is asked for neither
    plain.editor.look()
    assert [m for m in plain.pipe.said if "id" in m] == []


# --- at functions --------------------------------------------------------------------------------


def test_above_a_function_stands_what_is_shown(looked: Talk) -> None:
    said = looked.notes(KEPLER)
    assert (8, "gives T of kepler.theory.toml: follows from third_law") in said
    assert any(line == 8 and text.startswith("✓ T = 2 pi sqrt(a^3 / mu)") for line, text in said)
    assert any(line == 26 and text.startswith("○ at t = 0 the body") for line, text in said)
    assert looked.notes("src/orbits/__init__.py") == []


def test_under_the_pointer_stands_the_formula(looked: Talk) -> None:
    said = looked.under(KEPLER, 8, 5) or ""
    assert said.startswith("**orbits.kepler.period**\n\n```\nperiod = 2*pi*sqrt(a^3/mu)\n```")
    assert "- gives T of kepler.theory.toml: follows from third\\_law" in said
    # where it is called: the end of the name counts too, the bracket after it does not
    assert "**orbits.kepler.period**" in (looked.under(KEPLER, 15, 25) or "")
    assert "**orbits.kepler.position**" in (looked.under("src/orbits/ground.py", 27, 33) or "")
    assert "reads no formula here" in (looked.under(KEPLER, 18, 5) or "") or "angle" in (
        looked.under(KEPLER, 18, 5) or ""
    )
    for line, character in ((3, 8), (5, 2), (11, 0), (999, 0), (8, 400)):
        assert looked.under(KEPLER, line, character) is None


def test_a_function_of_vectors_under_the_pointer(project: Path) -> None:
    """The source does not say how long r is; the answer says that it was read for three."""
    (project / "src/orbits/space.py").write_text(
        "import numpy as np\n\n\ndef gravity(r, mu):\n"
        "    return -mu * r / np.linalg.norm(r) ** 3\n\n\ndef turn(a, b):\n"
        "    return np.cross(a, b) / (a[2] - b[7:9][0])\n",
        encoding="utf-8",
    )
    talk = Talk(project)
    talk.editor.look()
    assert talk.under("src/orbits/space.py", 4, 6) == (
        "**orbits.space.gravity**\n\nRead for r of length 3, which the source leaves open:\n\n"
        "```\ngravity = -mu*r/norm(r)^3\n```"
    )
    # where no length fits, it says for which one that is
    said = talk.under("src/orbits/space.py", 8, 5) or ""
    assert (
        "reads no formula here: an index that is not known or not there, for a of length 3 and "
        "b of length 3" in said
    )


def test_a_change_of_the_code_is_seen(project: Path) -> None:
    talk = Talk(project)
    talk.editor.look()
    assert talk.remarks(KEPLER) is None
    text = (project / KEPLER).read_text(encoding="utf-8")
    talk.open(KEPLER)
    talk.save(KEPLER, text.replace("a**3 / mu", "a**2 / mu"))
    (first, *_) = talk.remarks(KEPLER) or [(0, 0, "")]
    assert first[:2] == (8, 1)
    assert "gives T of kepler.theory.toml: it computes something else. At " in first[2]
    assert (8, "gives T of kepler.theory.toml: it computes something else") in talk.notes(KEPLER)
    # the same at the line of the theory that says what the function gives
    at = SMALL.splitlines().index("[code.period]") + 1
    assert any(line == at and severity == 1 for line, severity, _ in talk.remarks(THEORY) or [])
    talk.save(KEPLER, text)
    assert talk.remarks(KEPLER) == []
    assert talk.remarks(THEORY) == []


# --- in a theory ---------------------------------------------------------------------------------


def test_a_mistake_is_told_while_it_is_written(project: Path) -> None:
    talk = Talk(project)
    talk.editor.look()
    talk.open(THEORY)
    at = SMALL.splitlines().index("[results.squares]") + 2
    good = 'says = "T^2*mu = 4*pi^2*a^3"'
    talk.write(THEORY, SMALL.replace(good, 'says = "T^2*mu = 4*(pi^2*a^3"'))
    ((line, severity, said),) = talk.remarks(THEORY) or [(0, 0, "")]
    assert (line, severity) == (at, 1)
    assert ")" in said
    # with a mistake in the editor, a look at the saved files does not take the remark away
    talk.editor.look()
    assert talk.remarks(THEORY) == [(line, severity, said)]
    # a theory that can be read again, and is not saved yet: nothing is known of it
    wrong = SMALL.replace(good, 'says = "T^2*mu = 2*pi^2*a^3"')
    talk.write(THEORY, wrong)
    assert talk.remarks(THEORY) == []
    talk.save(THEORY, wrong)
    ((line, severity, said),) = talk.remarks(THEORY) or [(0, 0, "")]
    assert (line, severity) == (at, 1)
    assert said.startswith("it does not follow from the assumptions: ")
    assert "a = " in said
    talk.save(THEORY, SMALL.replace(good, 'says = "T^2*mu = 4*pi^2*a^2"'))
    units, algebra = talk.remarks(THEORY) or [(0, 0, ""), (0, 0, "")]
    assert units == (at, 1, "units do not fit: compares m^3 and m^2")
    assert algebra[0] == at
    # as it was
    talk.save(THEORY, SMALL)
    assert talk.remarks(THEORY) == []


def test_what_is_known_is_said_before_a_theory_is_checked(project: Path) -> None:
    talk = Talk(project)
    talk.editor.look()
    assert talk.editor.looker is not None
    (project / THEORY).write_text(SMALL.replace("law", "rule"), encoding="utf-8")  # unread now
    (first, last) = talk.editor.looker.looks(), None
    del last
    views = list(first)
    assert len(views) == 1  # nothing has to be derived for a theory that cannot be read
    assert [r.severity for r in views[0].findings[THEORY]] == ["error"]
    (project / THEORY).write_text(SMALL.replace("third law", "law"), encoding="utf-8")
    soon, then = talk.editor.looker.looks()
    assert THEORY not in soon.checked
    assert [n.text[:1] for n in soon.notes[KEPLER]] == ["✓", "✓", "○"]
    assert [n.text[:1] for n in then.notes[KEPLER]] == ["g", "✓", "✓", "○"]
    assert len(list(talk.editor.looker.looks())) == 1


def test_under_the_pointer_in_a_theory(looked: Talk) -> None:
    lines = (looked.root / THEORY).read_text(encoding="utf-8").splitlines()

    def under(line: str, word: str) -> str:
        number = next(k for k, text in enumerate(lines, start=1) if text.startswith(line))
        return looked.under(THEORY, number, lines[number - 1].index(word)) or ""

    assert under("mu =", "mu") == (
        "**mu**: gravitational parameter of the Earth\n\nin km^3/s^2, positive, constant"
    )
    law = under("[assumptions.third_law]", "third")
    assert law.startswith("**third_law** (law): `n^2*a^3 = mu`")
    assert "Results that use it: energy" in law
    said = under("[results.radius]", "radius")
    assert said.startswith("**radius**: `r = a*(1 - e*cos(E))`\n\nFollows from ")
    assert under('says = "r = a*(1 - e*cos(E))"', "e*cos").startswith("**e**: eccentricity")
    assert under("schema =", "ykn") == ""


def test_places_are_counted_as_the_protocol_does(project: Path) -> None:
    """A sign outside of the first plane takes two units."""
    talk = Talk(project)
    text = '"""\N{SATELLITE} \U0001f6f0 \U0001f6f0"""; from orbits.kepler import period\n'
    (project / "src/orbits/more.py").write_text(text, encoding="utf-8")
    talk.editor.look()
    at = text.index("period")
    assert talk.under("src/orbits/more.py", 1, at + 1) is None  # still in "import"
    assert "orbits.kepler.period" in (talk.under("src/orbits/more.py", 1, at + 3) or "")
    theory = project / THEORY
    talk.open(THEORY, theory.read_text(encoding="utf-8") + 'x = "\U0001f6f0\U0001f6f0" = 3')
    (message,) = [
        m
        for m in talk.pipe.said
        if m.get("method") == "textDocument/publishDiagnostics"
        and m["params"]["uri"] == talk.uri(THEORY)
        and "Expected" in m["params"]["diagnostics"][0]["message"]
    ]
    assert message["params"]["diagnostics"][0]["range"]["end"]["character"] == len('x = "" = 3') + 4


# --- what can go wrong ---------------------------------------------------------------------------


def test_a_project_in_the_middle_of_a_change(project: Path) -> None:
    talk = Talk(project)
    settings = project / "pyproject.toml"
    good = settings.read_text(encoding="utf-8")
    settings.write_text(good + "\n[tool.ykn", encoding="utf-8")
    talk.editor.look()
    assert isinstance(talk.notes(KEPLER), list)
    settings.write_text(good, encoding="utf-8")
    talk.editor.look()
    assert len(talk.notes(KEPLER)) == 4
    (project / KEPLER).write_text("def period(a:\n", encoding="utf-8")
    talk.editor.look()
    assert talk.notes(KEPLER) == []
    (project / THEORY).write_bytes(b"\xff\xfe")
    (project / "claims" / "orbits.kepler.period.method.json").write_text("{", encoding="utf-8")
    talk.editor.look()
    (project / THEORY).unlink()
    talk.editor.look()


def test_documents_that_are_not_of_the_project(looked: Talk, tmp_path: Path) -> None:
    other = tmp_path / "other.py"
    other.write_text("def period(a):\n    return a\n", encoding="utf-8")
    for uri in (other.as_uri(), "untitled:Untitled-1", "git:/x/y.py", "file://", "http://[x"):
        document = {"uri": uri}
        assert looked.ask("textDocument/codeLens", textDocument=document)["result"] == []
        asked = {"textDocument": document, "position": {"line": 0, "character": 4}}
        assert looked.ask("textDocument/hover", **asked)["result"] is None
        looked.tell("textDocument/didOpen", textDocument={"uri": uri, "text": "["})
        looked.tell("textDocument/didClose", textDocument=document)


def test_the_formula_in_a_docstring(project: Path) -> None:
    """Under the pointer it says whether the code computes it, and where it does not."""
    (project / "src/orbits/drag.py").write_text(
        "def drag(rho, v, A, C_d=2.2):\n"
        '    """Drag on a satellite: F = 1/2 rho v^2 C_d A."""\n'
        "    return rho * v**2 * C_d * A\n",
        "utf-8",
    )
    talk = Talk(project)
    talk.editor.look()
    said = talk.under("src/orbits/drag.py", 1, 5) or ""
    assert "drag = rho*v^2*C_d*A" in said
    assert "Line 2 of its docstring says something else: F = 1/2 rho v^2 C\\_d A. At" in said
    said = talk.under("src/orbits/ground.py", 25, 5) or ""
    assert said.endswith("The formula in its docstring says the same, and not what distance is.")
    said = talk.under("src/orbits/kepler.py", 13, 5) or ""
    assert said.endswith("The formula in its docstring says the same.")


@pytest.mark.parametrize("name", ["a.py", "with space.py", "ünï %41.py", "a+b#c.py"])
def test_the_file_of_a_uri(tmp_path: Path, name: str) -> None:
    path = tmp_path / name
    assert path_of(path.as_uri()) == path.resolve()


@pytest.mark.skipif(os.name != "nt", reason="a drive is a matter of Windows")
def test_the_drive_of_a_uri() -> None:  # pragma: no cover
    assert path_of("file:///c%3A/work/a.py") == Path("C:/work/a.py").resolve()


def test_nothing_is_written_and_the_answer_is_there_after_the_look(recorded: Path) -> None:
    """The whole server, with its threads: the notes come once the project was looked at."""
    before = {p: p.read_bytes() for p in recorded.rglob("*") if p.is_file()}
    reading, writing = os.pipe()
    seen, said = threading.Semaphore(0), Kept()

    class Watched(Framed):
        def write(self, message: Any) -> None:
            said.write(message)
            if message.get("method") == "workspace/codeLens/refresh":
                seen.release()

    with os.fdopen(reading, "rb") as incoming, os.fdopen(writing, "wb", buffering=0) as out:
        editor = Editor(Watched(incoming, io.BytesIO()), recorded, "1")
        serving = threading.Thread(target=editor.serve)
        serving.start()
        talk = Framed(io.BytesIO(), out)  # type: ignore[arg-type]
        can = {"workspace": {"codeLens": {"refreshSupport": True}}}
        params = {"rootUri": recorded.as_uri(), "capabilities": can}
        talk.write({"id": 1, "method": "initialize", "params": params})
        talk.write({"method": "initialized", "params": {}})
        assert all(seen.acquire(timeout=60) for _ in range(2))  # at once, and with the theory
        document = {"uri": (recorded / KEPLER).as_uri()}
        asked = {"textDocument": document}
        talk.write({"id": 2, "method": "textDocument/codeLens", "params": asked})
        talk.write({"id": 3, "method": "shutdown"})
        talk.write({"method": "exit"})
        serving.join(30)
        assert not serving.is_alive()
    (notes,) = [m["result"] for m in said.said if m.get("id") == 2]
    assert len(notes) == 7
    assert {p: p.read_bytes() for p in recorded.rglob("*") if p.is_file()} == before


def test_as_a_process(project: Path, child_finds_ykn: None, tmp_path: Path) -> None:
    out = io.BytesIO()
    packed = Framed(io.BytesIO(), out)
    packed.write({"id": 1, "method": "initialize", "params": {"rootUri": project.as_uri()}})
    packed.write({"id": 2, "method": "shutdown"})
    packed.write({"method": "exit"})
    done = subprocess.run(
        [sys.executable, "-m", "ykn", "lsp", "--stdio"],
        input=out.getvalue(),
        capture_output=True,
        timeout=60,
        check=False,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr.decode()
    back = Framed(io.BytesIO(done.stdout), io.BytesIO())
    assert [back.read()["id"], back.read()["id"], back.read()] == [1, 2, None]
    missing = [sys.executable, "-m", "ykn", "lsp", "--project", str(tmp_path / "nothing")]
    refused = subprocess.run(missing, capture_output=True, timeout=60, check=False, cwd=tmp_path)
    assert refused.returncode == 2
    assert b"is no directory" in refused.stderr
