"""What a command runs and where it writes is what ``architecture/01_repository.md`` says.

A copy of the example gets notes, two traced runs and the records of its claims. From then on each
module of it leaves a mark when Python runs it. Every command is asked once. One that reads must
leave every file as it was; one that writes may add or change only what is named here; and only the
two that the document names, and pytest itself, run anything of the project.
"""

# ruff: noqa: RUF001 (words of the Turkish document)
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Final

import pytest

from ykn.catalog.build import load_catalog
from ykn.catalog.cache import CACHE_ENV
from ykn.citations.verify import HttpResponse
from ykn.cli import build_parser, main
from ykn.commands.shell import ExitCode
from ykn.tracing import ScientificSession

ROOT = Path(__file__).parents[2]
PERIOD: Final = "orbits.kepler.period"
HORIZON: Final = "orbits.ground.horizon"
CLAIM: Final = f"{PERIOD}#main"
THEORY: Final = "theories/kepler.theory.toml"
NOTE: Final = "example.stats.normal_interval"
FLOW: Final = "orbit.covariance_frame_propagation"
VALUES: Final = ("--for", "t=0,100", "--for", "a=7000,9000", "--for", "e=0,0.1")
FIRST, SECOND = "RUN-0000000000000001", "RUN-0000000000000002"

# every command that only reads, with arguments that make it do its work
READS: Final[dict[str, tuple[str, ...]]] = {
    "check": ("--offline",),
    "show": (NOTE,),
    "why": (PERIOD,),
    "impact": ("third_law",),
    "search": ("interval",),
    "bundle": (NOTE, "--question", "interval", "--budget", "2000"),
    "catalog check": (),
    "evidence audit": (),
    "verification coverage": (),
    "verification gaps": (),
    "verification matrix": (),
    "verification explain": ("--claim", CLAIM),
    "verification plan": (),
    "verification graph": (),
    "verification assumptions": (),
    "verification compositions": (),
    "verification compile": (),
    "verification case": ("--about", CLAIM),
    "verification assertable": ("--claim", CLAIM),
    "method find": ("--operation", "orbits.horizon"),
    "method search": ("period",),
    "method show": (HORIZON,),
    "method compare": (PERIOD, HORIZON),
    "method questions": (HORIZON,),
    "method assumptions": (HORIZON,),
    "method alternatives": (HORIZON, "--without", "A.sphere"),
    "method compose": (HORIZON, HORIZON),
    "workflow list": (),
    "workflow show": (FLOW,),
    "workflow plan": (FLOW,),
    "trace show": (FIRST,),
    "trace diff": (FIRST, SECOND),
    "trace lineage": (FIRST, "y"),
    "trace assumptions": (FIRST, "y"),
    "scan": (),
    "graph": (),
    "theory check": (THEORY,),
    "theory code": (),
    "theory needs": (THEORY, "radius"),
    "theory missing": (THEORY, "T^2*mu = a^3"),
    "theory laws": (THEORY, "--among", "T,a,mu"),
    "theory constant": (THEORY,),
    "theory lean": (THEORY,),
    "read": ("period", "--is", "T = 2*pi*sqrt(a^3/mu)"),
    "docs": (),
    "slips": (),
    "doctor": (),
    "mcp": (),
    "lsp": (),
}
# every command that writes, and the only files that it may add or change
WRITES: Final[dict[str, tuple[tuple[str, ...], str]]] = {
    "refs verify": (("--online", "--cache", "answers"), r"answers/.*"),
    "index build": ((), r"notes/\.ykn/index\.sqlite"),
    "catalog build": (("--output", "built.json"), r"built\.json"),
    "evidence checkpoint": ((), r"\.science/evidence/checkpoints/CP-\w+\.json"),
    "evidence revoke": (
        ("RECORD", "--reason", "a test"),
        r"\.science/evidence/events/EE-\w+\.json",
    ),
    "export": (("--output", "package"), r"package/.*"),
    "init": ((), r"pyproject\.toml|\.gitignore|notes/.*"),
    "start": (
        ("speed", *VALUES, "--says", "it is right"),
        r"(claims|tests)/[^/]*speed[^/]*|pyproject\.toml",
    ),
    "theory new": (("mine",), r"mine\.theory\.toml"),
    "theory page": ((THEORY,), r"kepler\.html"),
}
RUNS_THE_PROJECT: Final = {"test", "verification adequacy"}
"""They run its tests; what they write is followed in their own tests."""


def leaves(parser: argparse.ArgumentParser, at: str = "") -> Iterator[str]:
    """Every command, with its action when it has some."""
    below = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    if not below:
        yield at
    for actions in below:
        for name, inner in actions.choices.items():
            yield from leaves(inner, f"{at} {name}".strip())


def nowhere(url: str) -> HttpResponse:
    """The network of a test: every service answers that it does not know this DOI."""
    return HttpResponse(404, b"")


def state(root: Path) -> dict[str, bytes]:
    files = (p for p in root.rglob("*") if p.is_file())
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in files}


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The example with notes, runs, records and a full contract; its code leaves marks."""
    root = tmp_path_factory.mktemp("written") / "orbits"
    shutil.copytree(
        ROOT / "examples" / "orbits", root, ignore=shutil.ignore_patterns(".science", "__pycache__")
    )
    shutil.copytree(ROOT / "examples" / "notes", root / "notes")
    shutil.copy(ROOT / "tests/fixtures/citations/bibliography/references.json", root)
    with (root / "pyproject.toml").open("a", encoding="utf-8") as settings:
        settings.write('references = ["references.json"]\nnotes = "notes"\n')
    contract = json.loads((ROOT / "schemas/examples/method.example.json").read_text("utf-8"))
    about = {"kind": "analytic", "description": "the Earth is a sphere", "checker": None}
    given = {"shape": [], "unit": "km", "mutated": False}
    contract |= {
        "schema_version": "1.3",
        "method_id": HORIZON,
        "operation": "orbits.horizon",
        "summary": "Angle at the centre of the Earth between a satellite and its horizon",
        "implementations": [{"symbol": HORIZON}],
        "citations": [],
        "inputs": [{"name": "height", "semantic": "height", **given}],
        "outputs": [{"name": "angle", "semantic": "angle", "shape": [], "unit": "rad"}],
        "conditions": [{"id": "A.sphere", **about}],
        "required_claims": [],
    }
    del contract["revision"]
    (root / "claims" / f"{HORIZON}.method.json").write_text(json.dumps(contract), "utf-8")
    for path in (root / "src").rglob("*.py"):
        mark = f"\n__import__('pathlib').Path({str(root / 'ran')!r}).touch()\n"
        path.write_text(path.read_text("utf-8") + mark, "utf-8")
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--ykn-evidence"]
    path = os.pathsep.join([str(root / "src"), str(ROOT / "src")])
    ran = subprocess.run(
        command,
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env=dict(os.environ, PYTHONPATH=path),
    )
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert (root / "ran").exists(), "the mark is there when the project runs"
    (root / "ran").unlink()
    for cached in root.rglob("__pycache__"):
        shutil.rmtree(cached)
    return root


@pytest.fixture
def project(prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "orbits"
    shutil.copytree(prepared, root)
    monkeypatch.chdir(root)
    monkeypatch.setenv(CACHE_ENV, str(tmp_path / "cache"))
    assert main(["catalog", "build"]) == ExitCode.OK
    catalog = load_catalog(root / ".science" / "catalog.json")
    for name, given in ((FIRST, 1), (SECOND, 2)):
        with ScientificSession(catalog, run_id=name, persist_to=root / ".science/runs") as s:
            s.output("y", s.apply(PERIOD, abs, inputs=(s.input(given, semantic="axis"),)))
    return root


def test_every_command_is_in_one_of_the_three_lists() -> None:
    assert sorted(leaves(build_parser())) == sorted([*READS, *WRITES, *RUNS_THE_PROJECT])
    assert not READS.keys() & WRITES.keys()


@pytest.mark.parametrize("command", READS)
def test_a_command_that_reads_changes_no_file(
    command: str, project: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    before = state(project)
    if command in ("mcp", "lsp"):  # they read what an agent or an editor writes: nothing here
        asked = [sys.executable, "-m", "ykn", command]
        here = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        code = subprocess.run(asked, stdin=subprocess.DEVNULL, check=False, env=here).returncode
    else:
        code = main([*command.split(), *READS[command]])
    out, err = capfd.readouterr()
    assert code != ExitCode.USAGE_ERROR, err
    assert out or command in ("mcp", "lsp")
    assert state(project) == before


@pytest.mark.parametrize("command", WRITES)
def test_a_command_that_writes_changes_only_what_is_said(
    command: str, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    given, allowed = WRITES[command]
    if command == "evidence revoke":
        event = min((project / ".science/evidence/events").glob("EE-*.json"))
        record = json.loads(event.read_text("utf-8"))["evidence"]["evidence_id"]
        given = (record, *given[1:])
    if command == "init":
        settings = project / "pyproject.toml"
        settings.write_text(settings.read_text("utf-8").partition("[tool.ykn]")[0], "utf-8")
        given = ()
    before = state(project)
    code = main([*command.split(), *given], transport=nowhere, today=date(2026, 1, 1))
    assert code != ExitCode.USAGE_ERROR, capsys.readouterr()
    after = state(project)
    assert before.keys() <= after.keys()  # nothing is deleted
    changed = {name for name in after if after[name] != before.get(name)}
    assert all(re.fullmatch(allowed, name) for name in changed), changed
    assert changed
    assert not (project / "ran").exists()


@pytest.mark.parametrize(
    ("document", "heading", "not_run", "nothing"),
    [
        ("architecture/01_repository.md", "Ne çalışır, nereye yazılır", "Çalışmaz", "Hiçbir şey"),
        ("docs/how_it_works.md", "What runs, and what is written", "No", "Nothing"),
    ],
)
def test_the_documents_name_the_same_commands(
    document: str, heading: str, not_run: str, nothing: str
) -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    section = text.partition(f"\n## {heading}\n")[2].partition("\n## ")[0]
    rows = [row.split("|")[1:-1] for row in section.splitlines() if row.startswith("| `")]
    named = {
        re.sub(r" --.*", "", command): cells
        for cells in rows
        for command in re.findall(r"`([^`]+)`", cells[0])
    }
    writes = {name for name, cells in named.items() if cells[-1].strip() != nothing}
    assert writes - {"pytest"} == {*WRITES, *RUNS_THE_PROJECT}
    runs = {name for name, cells in named.items() if cells[1].strip() != not_run}
    assert runs - {"pytest"} == RUNS_THE_PROJECT
    assert set(named) - writes <= READS.keys()
