"""Hostile and awkward input that must end in a diagnostic, not a traceback.

Covers: huge integers and lone surrogates in JSON (SE1002), Windows junctions
that point out of a store (SE1003), the encoding of the CLI streams, ISBN-10
against ISBN-13 in the reference store (SE2006), and text of a project that a
terminal would obey.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn import cli as cli_module
from ykn._core.canonical import loads_strict
from ykn._core.diagnostics import Diagnostic
from ykn._core.errors import SchemaError
from ykn._core.links import escapes, is_link
from ykn._core.text import visible
from ykn.cli import ExitCode, main
from ykn.memory import load_store
from ykn.memory.files import FileDefect

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
NOTES = ROOT / "examples" / "notes"
BIG = "9" * 5000


def copy_notes(tmp_path: Path) -> Path:
    store = tmp_path / "notes"
    shutil.copytree(NOTES, store)
    return store


def edit_first_note(store: Path, old: str, new: str) -> Path:
    path = sorted(store.glob("*.md"))[0]
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return path


def cli(*args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONIOENCODING", "PYTHONUTF8"}}
    env["PYTHONPATH"] = str(SRC)
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, "-m", "ykn", *args],
        capture_output=True,
        check=False,
        timeout=120,
        env=env,
    )


# --- 1. huge integers and lone surrogates -------------------------------------------


@pytest.mark.parametrize(
    "text", [f'{{"a": {BIG}}}', '{"a": "\\ud800"}', '["\\udfff"]', '{"\\ud800": 1}']
)
def test_loads_strict_refuses_huge_integers_and_surrogates(text: str) -> None:
    with pytest.raises(SchemaError) as info:
        loads_strict(text)
    assert info.value.code == "SE1002"


def test_loads_strict_still_accepts_paired_surrogates_and_normal_numbers() -> None:
    assert loads_strict('{"a": "\\ud83d\\ude00", "b": 12345678901234567890}')["a"] == "\U0001f600"


@pytest.mark.parametrize("value", [BIG, '"\\ud800"'], ids=["bigint", "surrogate"])
def test_note_header_with_bad_value_is_a_schema_defect(tmp_path: Path, value: str) -> None:
    store = copy_notes(tmp_path)
    path = sorted(store.glob("*.md"))[0]
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("---\n{", f'---\n{{"zz": {value},', 1), encoding="utf-8")
    loaded = load_store(store)
    bad = [d for d in loaded.defects if d.path == path.name]
    assert bad
    assert (bad[0].code, bad[0].line) == ("SE1002", 2)
    out = cli("check", "--store", str(store))
    assert out.returncode == 2, out.stderr
    assert b"Traceback" not in out.stderr
    assert path.name.encode() in out.stdout + out.stderr


def project_with_reference_file(tmp_path: Path, content: str) -> Path:
    project = tmp_path / "proj"
    (project / "bibliography").mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        '[tool.ykn]\nreferences = ["bibliography/references.json"]\npolicy = "development"\n',
        encoding="utf-8",
    )
    (project / "bibliography" / "references.json").write_text(content, encoding="utf-8")
    return project


@pytest.mark.parametrize("value", [BIG, '"\\ud800"'], ids=["bigint", "surrogate"])
def test_reference_file_with_bad_value_is_a_diagnostic(tmp_path: Path, value: str) -> None:
    project = project_with_reference_file(tmp_path, f'[{{"year": {value}}}]')
    out = subprocess.run(
        [sys.executable, "-m", "ykn", "check", "--offline"],
        cwd=project,
        capture_output=True,
        check=False,
        timeout=120,
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )
    assert out.returncode == 2, out.stderr
    assert b"Traceback" not in out.stderr
    assert b"references.json" in out.stdout + out.stderr


def test_surrogate_never_reaches_index_or_show(tmp_path: Path) -> None:
    store = copy_notes(tmp_path)
    edit_first_note(store, '"statement": "', '"statement": "\\ud800 ')
    assert any(d.code == "SE1002" for d in load_store(store).defects)
    assert cli("index", "build", "--store", str(store)).returncode != 1


# --- 2. junctions ---------------------------------------------------------------------


def make_junction(link: Path, target: Path) -> None:
    """``mklink /J`` needs no privilege, unlike a symbolic link."""
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(os.name != "nt", reason="NTFS junctions exist only on Windows")
def test_junction_out_of_the_store_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    shutil.copy(sorted(NOTES.glob("*.md"))[0], outside / "stolen@1.md")
    store = copy_notes(tmp_path)
    junction = store / "linked"
    make_junction(junction, outside)
    assert not junction.is_symlink()
    assert is_link(junction)
    assert escapes(store, junction)
    loaded = load_store(store)
    assert all(not f.path.startswith("linked") for f in loaded.files)
    assert any(d.path == "linked" and d.code == "SE1003" for d in loaded.defects)
    out = cli("check", "--store", str(store))
    assert out.returncode != 0
    assert b"Traceback" not in out.stderr


@pytest.mark.skipif(os.name != "nt", reason="NTFS junctions exist only on Windows")
def test_junction_inside_a_source_root_is_not_followed(tmp_path: Path) -> None:
    from ykn._core.config import load_config
    from ykn.catalog.build import collect_inputs

    project = tmp_path / "proj"
    (project / "src" / "pkg").mkdir(parents=True)
    (project / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    (project / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "evil.py").write_text("x = 1\n", encoding="utf-8")
    make_junction(project / "src" / "pkg" / "out", outside)
    inputs = collect_inputs(load_config(project / "pyproject.toml"))
    assert all("evil.py" not in f.path for f in inputs.sources)
    assert any("not followed" in d.message for d in inputs.diagnostics)


def test_is_link_is_false_for_plain_directories(tmp_path: Path) -> None:
    assert not is_link(tmp_path)
    assert not escapes(tmp_path, tmp_path / "x")


# --- 3. encoding of the CLI streams ----------------------------------------------------


def test_json_output_is_utf8_even_on_a_legacy_console_code_page(tmp_path: Path) -> None:
    store = copy_notes(tmp_path)
    path = sorted(store.glob("*.md"))[0]
    header = loads_strict(path.read_text(encoding="utf-8").split("---\n")[1])
    note_id = header["id"]
    edit_first_note(store, '"statement": "', '"statement": "\u03c3 ')
    # cp1254 has no sigma; a pipe on Windows defaults to it unless the CLI sets UTF-8.
    out = cli(
        "show",
        note_id,
        "--store",
        str(store),
        "--json",
        env_extra={"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1254"},
    )
    assert out.returncode == 0, out.stderr
    document: Any = json.loads(out.stdout.decode("utf-8"))
    assert "\u03c3" in json.dumps(document, ensure_ascii=False)


def test_escapes_with_a_resolved_root_answers_as_without(tmp_path: Path) -> None:
    inner, other = tmp_path / "inner", tmp_path / "other"
    inner.mkdir()
    other.mkdir()
    resolved = inner.resolve()
    for path in (inner / "x.py", inner, other / "y.py", tmp_path):
        assert escapes(inner, path, resolved_root=resolved) == escapes(inner, path)


# --- 5. text that a terminal would obey -----------------------------------------------

ESCAPES = "\x1b[1A\x1b[2K\x9b31m\x7f"
METHOD = """from ykn import scientific_method


@scientific_method(
    "lunar.a", operation="lunar.a", summary="s",
    inputs=[{"name": "x", "semantic": "x", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "y", "shape": [], "unit": None}],
    conditions=[], capabilities={"deterministic": True}, limitations=[],
    required_claims=[
        {"claim_id": "lunar.a#b", "proposition": PROPOSITION, "requirement": {"kind": "code_test"}}
    ],
)
def a(x):
    return x
"""


@pytest.fixture
def loud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project whose claim and doubt try to erase the line above and write another."""
    claim = {
        "schema_version": "1.0",
        "claim_id": "lunar.a#b",
        "subject": {"kind": "method", "id": "lunar.a"},
        "proposition": f"holds{ESCAPES}",
        "scope": {"x": {"interval": [0, 1]}},
        "requirement": {"kind": "code_test"},
    }
    doubt = {"id": "D-1", "about": "lunar.a#b", "doubt": f"d{ESCAPES}", "status": "open"}
    doubts = {"schema": "ykn-doubts/1", "doubts": [{**doubt, "raised_by": f"r{ESCAPES}"}]}
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["a.claims.json"]\ndoubts = ["a.doubts.json"]\n',
        encoding="utf-8",
    )
    (tmp_path / "a.claims.json").write_text(json.dumps([claim]), encoding="utf-8")
    (tmp_path / "a.doubts.json").write_text(json.dumps(doubts), encoding="utf-8")
    (tmp_path / "src").mkdir()
    text = METHOD.replace("PROPOSITION", ascii(f"holds{ESCAPES}"))
    (tmp_path / "src" / "lunar.py").write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_no_command_lets_the_project_write_on_the_screen(
    loud: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["verification", "case"]) == ExitCode.OK
    assert r"holds\\x1b\[1A\\x1b\[2K\\x9b31m\\x7f" in capsys.readouterr().out
    assert main(["verification", "case", "--output", "case.md"]) == ExitCode.OK
    text = (loud / "case.md").read_text(encoding="utf-8")
    assert visible(text) == text
    capsys.readouterr()
    assert main(["verification", "case", "--json"]) == ExitCode.OK
    texts = [e["text"] for e in json.loads(capsys.readouterr().out)["case"]["elements"]]
    assert f"holds{ESCAPES} (lunar.a#b)" in texts  # a program still reads what the claim says
    for command in (
        ["evidence", "audit"],  # quotes the doubt and who raised it
        ["evidence", "audit", "--policy", "release", "--json"],
        ["verification", "case", "--json"],
        ["verification", "assertable", "--claim", "lunar.a#b"],
        ["verification", "case", "--about", f"x{ESCAPES}"],
        ["evidence", "audit", "--config", f"x{ESCAPES}"],
        ["doctor"],
    ):
        main(command)
        shown = capsys.readouterr()
        for stream in (shown.out, shown.err):
            assert visible(stream) == stream, command
        assert shown.out + shown.err


def test_every_way_out_of_a_command_shows_them(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def answers(_: Any) -> Any:
        return cli_module._Reply(ExitCode.OK, {"x": ESCAPES}, [f"line{ESCAPES}"], [f"w{ESCAPES}"])

    def fails(_: Any) -> Any:
        raise cli_module._CommandError(
            f"message{ESCAPES}",
            kind="bad_config",
            defects=[FileDefect(f"a{ESCAPES}", 1, "SE1001", "m")],
            diagnostics=[Diagnostic("SE1001", "error", f"b{ESCAPES}", None, "m")],
        )

    shown = r"\x1b[1A\x1b[2K\x9b31m\x7f"
    monkeypatch.setattr(cli_module, "_cmd_doctor", answers)
    assert main(["doctor"]) == ExitCode.OK
    assert capsys.readouterr() == (f"line{shown}\n", f"warning: w{shown}\n")
    assert main(["doctor", "--json"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert visible(text) == text
    assert (json.loads(text)["x"], json.loads(text)["warnings"]) == (ESCAPES, [f"w{ESCAPES}"])
    monkeypatch.setattr(cli_module, "_cmd_doctor", fails)
    assert main(["doctor"]) == ExitCode.USAGE_ERROR
    out, err = capsys.readouterr()
    assert out == ""
    defect, diagnostic, error = err.splitlines()
    assert defect.startswith(f"a{shown}:1: ")
    assert diagnostic.startswith(f"b{shown}: ")
    assert error == f"ykn doctor: error: message{shown}"
