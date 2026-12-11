"""``ykn trace show`` and ``ykn trace lineage`` end to end (ROADMAP P4).

Runs are recorded in a temporary project with ``persist_to`` and read back
by the CLI; nothing is imported from the project and the network is never
used.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main
from ykn.tracing import ScientificSession
from ykn.tracing.events import report_schema_problems

RUN = "RUN-00000000000000c1"


def _catalog() -> Catalog:
    methods = [
        {
            "method_id": f"cli.m.{n}",
            "spec": {
                "capabilities": {"pure": n != "impure"},
                "citations": [{"reference_id": f"REF-{n.upper()}", "locator": None}],
                "implementations": [],
            },
        }
        for n in ("f", "g", "impure")
    ]
    return Catalog({"digest": "sha256:" + "c" * 64, "methods": methods}, "<memory>")


def _record(runs: Path) -> None:
    with ScientificSession(_catalog(), run_id=RUN, clock=lambda: None, persist_to=runs) as s:
        x = s.input([1, 2], semantic="data.x")
        y = s.apply("cli.m.f", sum, inputs=(x,))
        z = s.apply("cli.m.impure", len, inputs=(x,))
        s.apply("cli.m.g", len, inputs=(x,))
        s.output("y", y)
        s.output("z", z)


def _json(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    out = capsys.readouterr().out
    document: dict[str, Any] = json.loads(out)
    for name in ENVELOPE_FIELDS:
        assert name in document
    return document


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    _record(tmp_path / ".science" / "runs")
    return tmp_path


def test_lineage_of_a_complete_output(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trace", "lineage", RUN, "y", "--json"]) == ExitCode.OK
    report = _json(capsys)["report"]
    assert report_schema_problems(report) == []
    assert report["trace_complete"] is True
    assert report["methods"] == ["cli.m.f"]
    assert report["known_sources"] == ["REF-F"]


def test_lineage_of_an_incomplete_output_exits_3(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["trace", "lineage", RUN, "z", "--json"]) == ExitCode.INCOMPLETE
    report = _json(capsys)["report"]
    assert report["reasons"] == ["purity_undeclared"]
    assert report["possible_methods"] == ["cli.m.f"]
    assert report["diagnostics"][0]["code"] == "SE5001"
    assert main(["trace", "lineage", RUN, "z"]) == ExitCode.INCOMPLETE
    text = capsys.readouterr().out
    assert "INCOMPLETE" in text
    assert "SE5001" in text


def test_executed_scope_and_show(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trace", "lineage", RUN, "--scope", "executed", "--json"]) == ExitCode.OK
    report = _json(capsys)["report"]
    assert report["lineage_scope"] == "executed"
    assert report["methods"] == ["cli.m.f", "cli.m.g", "cli.m.impure"]
    assert main(["trace", "show", RUN, "--json"]) == ExitCode.OK
    shown = _json(capsys)
    assert shown["counts"] == {"input": 1, "operation": 3, "boundary": 0, "output": 2}
    assert shown["outputs"] == {"y": "TV-000002", "z": "TV-000003"}
    assert shown["status"] == "completed"
    assert shown["recorded_catalog_digest"] == "sha256:" + "c" * 64
    path = project / ".science" / "runs" / f"{RUN}.json"
    assert main(["trace", "show", str(path)]) == ExitCode.OK
    assert RUN in capsys.readouterr().out


def test_usage_errors(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trace", "lineage", RUN, "nope", "--json"]) == ExitCode.USAGE_ERROR
    assert _json(capsys)["error"]["kind"] == "output_not_found"
    assert main(["trace", "lineage", RUN]) == ExitCode.USAGE_ERROR
    assert main(["trace", "lineage", RUN, "y", "--scope", "executed"]) == ExitCode.USAGE_ERROR
    assert main(["trace", "show", "RUN-ffffffffffffffff", "--json"]) == ExitCode.USAGE_ERROR
    assert _json(capsys)["error"]["kind"] == "run_not_found"
    bad = project / "bad.json"
    bad.write_text('{"schema_version": "1.0"}')
    assert main(["trace", "show", str(bad), "--json"]) == ExitCode.USAGE_ERROR
    assert _json(capsys)["error"]["kind"] == "run_invalid"
    assert main(["trace"]) == ExitCode.USAGE_ERROR


def test_runs_directory_from_the_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nruns = "out/runs"\n')
    _record(tmp_path / "out" / "runs")
    assert main(["trace", "lineage", RUN, "y"]) == ExitCode.OK
    capsys.readouterr()
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nruns = "../elsewhere"\n')
    assert main(["trace", "show", RUN]) == ExitCode.USAGE_ERROR
