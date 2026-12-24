"""CLI skeleton: exit codes, --version and the JSON response envelope."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import ykn
from ykn import cli
from ykn.cli import ENVELOPE_FIELDS, ExitCode, emit_json, envelope, main

ROOT = Path(__file__).resolve().parents[2]


def test_exit_code_convention() -> None:
    assert [(c.name, int(c)) for c in ExitCode] == [
        ("OK", 0),
        ("POLICY_VIOLATION", 1),
        ("USAGE_ERROR", 2),
        ("INCOMPLETE", 3),
    ]


def test_version_prints_and_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"ykn {ykn.__version__}"


def test_help_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    assert "usage: ykn" in capsys.readouterr().out


def test_no_command_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == ExitCode.USAGE_ERROR
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no command given" in captured.err


@pytest.mark.parametrize("argv", [["--no-such-flag"], ["no-such-command"]])
def test_bad_arguments_are_usage_errors(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == ExitCode.USAGE_ERROR
    assert capsys.readouterr().out == ""


def test_main_returns_plain_int() -> None:
    assert type(main(["--version"])) is int


def test_envelope_defaults_and_payload() -> None:
    doc = envelope({"matches": []})
    assert doc == {
        "schema_version": "1.0",
        "truncated": False,
        "next_cursor": None,
        "warnings": [],
        "matches": [],
    }
    assert set(ENVELOPE_FIELDS) <= doc.keys()


def test_envelope_truncation_cursor_and_digest() -> None:
    digest = "sha256:" + "a" * 64
    doc = envelope(
        {"n": 1}, truncated=True, next_cursor="c1", warnings=("w",), catalog_digest=digest
    )
    assert doc["truncated"] is True
    assert doc["next_cursor"] == "c1"
    assert doc["warnings"] == ["w"]
    assert doc["catalog_digest"] == digest


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"truncated": True}, ValueError),
        ({"next_cursor": "c1"}, ValueError),
        ({"truncated": 1, "next_cursor": "c"}, TypeError),
        ({"truncated": True, "next_cursor": 5}, TypeError),
        ({"warnings": [3]}, TypeError),
    ],
)
def test_envelope_rejects_inconsistent_fields(kwargs: dict[str, object], error: type) -> None:
    with pytest.raises(error):
        envelope({}, **kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize("field", [*ENVELOPE_FIELDS, "catalog_digest"])
def test_payload_cannot_override_envelope(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        envelope({field: "x"})


def test_emit_json_is_one_sorted_line() -> None:
    stream = io.StringIO()
    emit_json({"b": "é", "a": 1}, stream=stream, warnings=["w"])
    text = stream.getvalue()
    assert text.endswith("\n")
    assert text.count("\n") == 1
    doc = json.loads(text)
    assert list(doc) == sorted(doc)
    assert doc["b"] == "é"
    assert "é" in text


def test_emit_json_defaults_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    emit_json({"x": None})
    assert json.loads(capsys.readouterr().out)["x"] is None


def test_emit_json_refuses_nan() -> None:
    with pytest.raises(ValueError, match="JSON compliant"):
        emit_json({"x": float("nan")}, stream=io.StringIO())


def test_module_entry_point_runs_in_a_subprocess() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-c", _RUN_MODULE, str(ROOT / "src"), "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("ykn ")


_RUN_MODULE = """
import runpy, sys
sys.path.insert(0, sys.argv[1])
sys.argv = ["ykn", *sys.argv[2:]]
runpy.run_module("ykn", run_name="__main__")
"""


def test_parser_has_a_subcommand_slot() -> None:
    parser = cli.build_parser()
    assert parser.prog == "ykn"
    assert parser.parse_args([]).command is None


@pytest.mark.parametrize(
    ("argv", "code"),
    [
        (("--help",), 0),
        (("start",), 0),
        (("graph", "--json"), 0),
        (("start", "nothing_like_this", "--json"), 2),
    ],
)
def test_a_reader_who_has_seen_enough_is_no_error(argv: tuple[str, ...], code: int) -> None:
    """``ykn ... | head`` closes the pipe before all is written."""
    with subprocess.Popen(
        [sys.executable, "-m", "ykn", *argv],
        cwd=ROOT / "examples" / "orbits",
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as run:
        assert run.stdout is not None
        assert run.stderr is not None
        run.stdout.close()
        assert run.stderr.read() == b""
    assert run.returncode == code
