"""Re-run confirmation: ``ykn trace diff`` and ``revalidate confirm``.

The same workflow is recorded three times by a real ``ScientificSession``:
before a change, after it, and once more before it. The change keeps output
``y`` bit for bit and alters ``z``. The impact analysis flags both (it cannot
tell); the re-run clears ``y`` and confirms ``z``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.cli import ExitCode
from ykn.cli import main as ykn_main
from ykn.experimental.cli import main as experimental_main
from ykn.experimental.confirm import confirm_impact
from ykn.experimental.events import ChangeEvent
from ykn.experimental.graph import GraphBuilder
from ykn.experimental.impact import analyze_impact
from ykn.tracing import ScientificSession
from ykn.tracing.compare import compare_runs

BEFORE, AFTER, REPEAT = "RUN-00000000000000b1", "RUN-00000000000000a1", "RUN-00000000000000b2"


def _catalog() -> Catalog:
    methods = [
        {
            "method_id": f"rc.m.{n}",
            "spec": {
                "capabilities": {"pure": True},
                "citations": [{"reference_id": f"REF-{n.upper()}", "locator": None}],
                "implementations": [],
            },
        }
        for n in ("f", "g")
    ]
    return Catalog({"digest": "sha256:" + "d" * 64, "methods": methods}, "<memory>")


def scale(values: list[float]) -> list[float]:
    return [2.0 * v for v in values]


def scale_rewritten(values: list[float]) -> list[float]:
    return [v + v for v in values]  # the same bits for every finite float


def spread(values: list[float]) -> float:
    return max(values) - min(values)


def spread_changed(values: list[float]) -> float:
    return (max(values) - min(values)) / 2.0


def record(
    runs: Path,
    run_id: str,
    f: Callable[[list[float]], Any],
    g: Callable[[list[float]], Any],
    data: list[float] | None = None,
) -> dict[str, Any]:
    with ScientificSession(_catalog(), run_id=run_id, clock=lambda: None, persist_to=runs) as s:
        x = s.input(data or [1.0, 2.5, 4.0], semantic="data.x")
        s.output("y", s.apply("rc.m.f", f, inputs=(x,)))
        s.output("z", s.apply("rc.m.g", g, inputs=(x,)))
    return s.document()


@pytest.fixture
def runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, Any]]:
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / ".science" / "runs"
    return {
        "before": record(folder, BEFORE, scale, spread),
        "after": record(folder, AFTER, scale_rewritten, spread_changed),
        "repeat": record(folder, REPEAT, scale, spread),
    }


def outcomes(found: dict[str, Any]) -> dict[str, str]:
    return {row["output"]: row["outcome"] for row in found["outputs"]}


def test_compare_runs(runs: dict[str, dict[str, Any]]) -> None:
    found = compare_runs(runs["before"], runs["after"], runs["repeat"])
    assert outcomes(found) == {"y": "unchanged", "z": "changed"}
    assert found["counts"] == {
        "changed": 1,
        "nondeterministic": 0,
        "undetermined": 0,
        "unchanged": 1,
    }
    assert compare_runs(runs["before"], runs["before"])["counts"]["unchanged"] == 2


def test_a_repeat_that_differs_marks_the_output_nondeterministic(
    runs: dict[str, dict[str, Any]], tmp_path: Path
) -> None:
    noisy = record(tmp_path / "other", "RUN-00000000000000b3", scale, spread, [1.0, 2.5, 4.5])
    found = compare_runs(runs["before"], runs["after"], noisy)
    assert outcomes(found) == {"y": "nondeterministic", "z": "nondeterministic"}


def test_missing_digest_missing_output_and_incomplete_run_are_undetermined(
    runs: dict[str, dict[str, Any]],
) -> None:
    after = json.loads(json.dumps(runs["after"]))
    for event in after["events"]:
        for value in [*event.get("outputs", []), *([event] if "digest" in event else [])]:
            value["digest"] = None
    assert set(outcomes(compare_runs(runs["before"], after)).values()) == {"undetermined"}
    fewer = dict(runs["after"], events=[e for e in runs["after"]["events"] if e.get("name") != "z"])
    assert outcomes(compare_runs(runs["before"], fewer))["z"] == "undetermined"
    broken = dict(runs["after"], status="error")
    found = compare_runs(runs["before"], broken)
    assert set(outcomes(found).values()) == {"undetermined"}
    assert "not completed" in found["outputs"][0]["reason"]


def _graph_and_report(before: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    builder = GraphBuilder()
    builder.add_run(before)
    graph = builder.build()
    events = [
        ChangeEvent(
            "code_changed", "method:rc.m.f", "sha256:" + "1" * 64, "sha256:" + "2" * 64, "edit"
        )
    ]
    events.append(
        ChangeEvent(
            "code_changed", "method:rc.m.g", "sha256:" + "3" * 64, "sha256:" + "4" * 64, "edit"
        )
    )
    return graph.document, analyze_impact(graph, events)


def test_confirm_clears_only_what_the_rerun_reproduced(runs: dict[str, dict[str, Any]]) -> None:
    _, report = _graph_and_report(runs["before"])
    flagged = [
        r["node"] for r in report["results"] if r["status"] not in ("unaffected", "supported")
    ]
    assert f"output:{BEFORE}/y" in flagged
    assert f"output:{BEFORE}/z" in flagged
    found = confirm_impact(report, compare_runs(runs["before"], runs["after"], runs["repeat"]))
    verdicts = {r["node"]: r["verdict"] for r in found["outputs"]}
    assert verdicts == {f"output:{BEFORE}/y": "cleared", f"output:{BEFORE}/z": "confirmed"}
    assert found["needs_revalidation"] == [f"output:{BEFORE}/z"]
    # without a usable after-run nothing is cleared
    broken = dict(runs["after"], status="error")
    found = confirm_impact(report, compare_runs(runs["before"], broken))
    assert found["counts"]["cleared"] == 0


def test_the_command_lines(
    runs: dict[str, dict[str, Any]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert ykn_main(["trace", "diff", BEFORE, AFTER, "--repeat", REPEAT]) == ExitCode.OK
    out = capsys.readouterr().out
    assert (
        f"{AFTER} against {BEFORE}: 1 changed, 0 nondeterministic, 0 undetermined, 1 unchanged"
        in out
    )
    assert "  CHANGED: z" in out
    assert ": y" not in out  # unchanged outputs are counted, listed only with --all
    assert ykn_main(["trace", "diff", BEFORE, AFTER, "--all"]) == ExitCode.OK
    assert "  UNCHANGED: y" in capsys.readouterr().out
    graph, _ = _graph_and_report(runs["before"])
    (tmp_path / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
    events = {
        "schema_version": "1.0",
        "events": [
            {
                "kind": "code_changed",
                "target": f"method:rc.m.{m}",
                "old": "sha256:" + a * 64,
                "new": "sha256:" + b * 64,
                "reason": "edit",
            }
            for m, a, b in (("f", "1", "2"), ("g", "3", "4"))
        ],
    }
    (tmp_path / "changed.json").write_text(json.dumps(events), encoding="utf-8")
    folder = tmp_path / ".science" / "runs"
    argv = [
        "revalidate",
        "confirm",
        "--graph",
        str(tmp_path / "graph.json"),
        "--changed",
        str(tmp_path / "changed.json"),
        "--before",
        str(folder / f"{BEFORE}.json"),
        "--after",
        str(folder / f"{AFTER}.json"),
    ]
    assert experimental_main(argv) == 0
    out = capsys.readouterr().out
    assert f"output:{BEFORE}/z: confirmed" in out
    assert f"output:{BEFORE}/y" not in out  # cleared outputs are listed only with --all
    assert "2 flagged output(s) of " + BEFORE + ": 1 confirmed, 0 still flagged, 1 cleared" in out
    assert experimental_main([*argv, "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["confirmation"]["needs_revalidation"] == [f"output:{BEFORE}/z"]
