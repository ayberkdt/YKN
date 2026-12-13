"""Re-run confirmation: ``ykn trace diff`` and ``revalidate confirm``.

The same workflow is recorded three times by a real ``ScientificSession``:
before a change, after it, and once more before it. The change keeps output
``y`` bit for bit and alters ``z``. The impact analysis flags both (it cannot
tell); the re-run clears ``y`` and confirms ``z``.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.cli import ExitCode
from ykn.cli import main as ykn_main
from ykn.experimental.cli import main as experimental_main
from ykn.experimental.confirm import confirm_impact, parse_cases, parse_junit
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
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with ScientificSession(
        _catalog(), run_id=run_id, clock=lambda: None, persist_to=runs, context=context
    ) as s:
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
    # the same input and code giving other bits: what a seedless random draw does
    noisy = record(
        tmp_path / "other",
        "RUN-00000000000000b3",
        lambda v: [2.0 * x + 1e-9 for x in v],
        lambda v: spread(v) + 1e-9,
    )
    found = compare_runs(runs["before"], runs["after"], noisy)
    assert outcomes(found) == {"y": "nondeterministic", "z": "nondeterministic"}


def test_runs_that_read_other_inputs_are_not_compared(
    runs: dict[str, dict[str, Any]], tmp_path: Path
) -> None:
    # same code, other data: y would look changed, and an unchanged output would look
    # like a harmless change; neither is the change's (F0.3)
    other = record(tmp_path / "other", "RUN-00000000000000c1", scale, spread, [1.0, 2.5, 4.5])
    found = compare_runs(runs["before"], other)
    assert found["conditions"]["after"]["inputs"] == "different"
    assert set(outcomes(found).values()) == {"undetermined"}
    assert "inputs are different" in found["outputs"][0]["reason"]
    assert found["basis"] == "bit_identical"


def test_declared_context_and_environment_must_match(
    runs: dict[str, dict[str, Any]], tmp_path: Path
) -> None:
    seeded = record(tmp_path / "a", "RUN-00000000000000c2", scale, spread, context={"seed": 1})
    reseeded = record(tmp_path / "b", "RUN-00000000000000c3", scale, spread, context={"seed": 2})
    same = record(tmp_path / "c", "RUN-00000000000000c4", scale, spread, context={"seed": 1})
    assert seeded["context"]["names"] == ["seed"]
    assert "1" not in json.dumps(seeded["context"]["names"])  # names only, never values
    assert set(outcomes(compare_runs(seeded, same)).values()) == {"unchanged"}
    found = compare_runs(seeded, reseeded)
    assert found["conditions"]["after"]["context"] == "different"
    assert set(outcomes(found).values()) == {"undetermined"}
    # a context on one side only cannot be shown to match
    assert compare_runs(runs["before"], seeded)["conditions"]["after"]["context"] == "unknown"
    # a run without its environment (written by an older version) cannot be shown to match
    bare = {k: v for k, v in runs["after"].items() if k != "environment"}
    found = compare_runs(runs["before"], bare)
    assert found["conditions"]["after"]["environment"] == "unknown"
    assert set(outcomes(found).values()) == {"undetermined"}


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
    for method, claim in (("f", "rc.m.f#small"), ("g", "rc.m.g#spread")):
        builder.add_edge(
            f"method:rc.m.{method}",
            builder.add_node(f"claim:{claim}", complete=True, requirement={"kind": "code_test"}),
            "asserts",
        )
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
    assert found["needs_revalidation"] == [
        "claim:rc.m.f#small",
        "claim:rc.m.g#spread",
        f"output:{BEFORE}/z",
    ]
    assert found["untouched"] == ["claim:rc.m.f#small", "claim:rc.m.g#spread"]
    # without a usable after-run nothing is cleared
    broken = dict(runs["after"], status="error")
    found = confirm_impact(report, compare_runs(runs["before"], broken))
    assert found["counts"]["outputs"]["cleared"] == 0


JUNIT = """<?xml version="1.0"?><testsuites><testsuite name="t">{}</testsuite></testsuites>"""


def junit(**outcomes: str) -> bytes:
    body = {"passed": "", "failed": "<failure/>", "skipped": "<skipped/>"}
    cases = "".join(
        f'<testcase classname="tests.t" name="{name}">{body[o]}</testcase>'
        for name, o in outcomes.items()
    )
    return JUNIT.format(cases).encode()


CASES = [
    {"claim_id": "rc.m.f#small", "cases": ["tests.t::a", "tests.t::b"], "kind": "code_test"},
    {"claim_id": "rc.m.g#spread", "cases": ["tests.t::c"]},
]


def test_claims_are_cleared_only_when_every_registered_test_repeats(
    runs: dict[str, dict[str, Any]],
) -> None:
    _, report = _graph_and_report(runs["before"])
    cases = parse_cases(CASES)
    before = parse_junit(junit(a="passed", b="passed", c="passed"))

    def verdicts(after: dict[str, str]) -> dict[str, str]:
        found = confirm_impact(report, cases=cases, tests_before=before, tests_after=after)
        assert found["outputs"] == []
        return {r["node"].removeprefix("claim:"): r["verdict"] for r in found["claims"]}

    assert verdicts(before) == {"rc.m.f#small": "cleared", "rc.m.g#spread": "cleared"}
    changed = parse_junit(junit(a="passed", b="failed", c="passed"))
    assert verdicts(changed) == {"rc.m.f#small": "confirmed", "rc.m.g#spread": "cleared"}
    skipped = parse_junit(junit(a="passed", b="passed", c="skipped"))
    assert verdicts(skipped)["rc.m.g#spread"] == "still_flagged"
    missing = parse_junit(junit(a="passed", b="passed"))  # c did not run
    assert verdicts(missing)["rc.m.g#spread"] == "still_flagged"
    # a failing test that keeps failing repeats: the claim's evidence is unchanged
    stays = parse_junit(junit(a="failed", b="passed", c="passed"))
    found = confirm_impact(report, cases=cases, tests_before=stays, tests_after=stays)
    assert found["counts"]["claims"] == {"confirmed": 0, "still_flagged": 0, "cleared": 2}
    # a claim with no registered test stays flagged
    found = confirm_impact(
        report, cases={"rc.m.f#small": []}, tests_before=before, tests_after=before
    )
    assert [r["reason"] for r in found["claims"]] == ["no registered test"]
    assert found["untouched"] == ["claim:rc.m.g#spread", f"output:{BEFORE}/y", f"output:{BEFORE}/z"]
    with pytest.raises(ValueError, match="tests_before and tests_after"):
        confirm_impact(report, cases=cases, tests_before=before)


def test_junit_and_cases_inputs_are_checked() -> None:
    assert parse_junit(junit(a="passed")) == {"tests.t::a": "passed"}
    twice = JUNIT.format(
        '<testcase classname="tests.t" name="a"/>'
        '<testcase classname="tests.t" name="a"><error/></testcase>'
        '<testcase classname="tests.t" name="a"/>'
    )
    assert parse_junit(twice.encode()) == {"tests.t::a": "failed"}  # the worse outcome stays
    with pytest.raises(ValueError, match="not XML"):
        parse_junit(b"<testsuite>")
    with pytest.raises(ValueError, match="not JUnit XML"):
        parse_junit(b"<html/>")
    assert parse_cases([{"claim_id": "a", "cases": ["x"]}, {"claim_id": "a", "cases": ["y"]}]) == {
        "a": ["x", "y"]
    }
    for bad, message in (
        ({}, "expected a list"),
        (["x"], "expected an object"),
        ([{"claim_id": "", "cases": []}], "claim_id"),
        ([{"claim_id": "a", "cases": [""]}], "list of test ids"),
    ):
        with pytest.raises(ValueError, match=message):
            parse_cases(bad)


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
    assert "2 other flagged result(s) keep the predicted status" in out
    (tmp_path / "cases.json").write_text(json.dumps(CASES), encoding="utf-8")
    (tmp_path / "before.xml").write_bytes(junit(a="passed", b="passed", c="passed"))
    (tmp_path / "after.xml").write_bytes(junit(a="passed", b="passed", c="failed"))
    tests = [
        "--cases",
        str(tmp_path / "cases.json"),
        "--tests-before",
        str(tmp_path / "before.xml"),
    ]
    tests += ["--tests-after", str(tmp_path / "after.xml")]
    assert experimental_main([*argv, *tests, "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["confirmation"]["needs_revalidation"] == [
        "claim:rc.m.g#spread",
        f"output:{BEFORE}/z",
    ]
    assert experimental_main([*argv[:6], *tests]) == 0  # claims alone, no runs
    out = capsys.readouterr().out
    assert "claim:rc.m.g#spread: confirmed" in out
    assert "2 flagged claim(s): 1 confirmed, 0 still flagged, 1 cleared by the re-run" in out
    assert "2 other flagged result(s)" in out  # the outputs, which no run covered
    # half an input pair is a usage error, not a silent partial check
    assert experimental_main([*argv[:6], "--before", str(folder / f"{BEFORE}.json")]) == 2
    assert experimental_main([*argv[:6], *tests[:4]]) == 2
    assert experimental_main(argv[:6]) == 2
    (tmp_path / "bad.xml").write_text("<html/>", encoding="utf-8")
    assert (
        experimental_main([*argv[:6], *tests[:4], "--tests-after", str(tmp_path / "bad.xml")]) == 2
    )


def test_a_function_input_is_code_and_an_unreadable_data_input_is_unknown(
    tmp_path: Path,
) -> None:
    def traced(run_id: str, data: Any, folder: str, fn: Any = spread) -> dict[str, Any]:
        with ScientificSession(
            _catalog(), run_id=run_id, clock=lambda: None, persist_to=tmp_path / folder
        ) as s:
            f = s.input(fn, semantic="model.function")
            x = s.input(data, semantic="data.x")
            s.output("y", s.apply("rc.m.f", lambda g, v: [g(v)], inputs=(f, x)))
        return s.document()

    a = traced("RUN-00000000000000d1", [1.0, 2.0], "a")
    b = traced("RUN-00000000000000d2", [1.0, 2.0], "b")
    found = compare_runs(a, b)
    # the function is code, the thing a change edits: listed, not compared as data
    assert found["code_inputs"] == ["model.function"]
    assert found["conditions"]["after"]["inputs"] == "same"
    assert outcomes(found) == {"y": "unchanged"}
    # data whose digest cannot be taken cannot be shown equal
    opaque_a = traced("RUN-00000000000000d3", object(), "c", fn=id)
    opaque_b = traced("RUN-00000000000000d4", object(), "d", fn=id)
    found = compare_runs(opaque_a, opaque_b)
    assert found["conditions"]["after"]["inputs"] == "unknown"
    assert set(outcomes(found).values()) == {"undetermined"}


def test_an_output_the_repeat_did_not_record_is_undetermined_not_nondeterministic(
    runs: dict[str, dict[str, Any]],
) -> None:
    # external review, 13 Dec 2026: a missing repeat output was called nondeterministic
    repeat = copy.deepcopy(runs["repeat"])
    events = repeat["events"]
    drop = next(i for i, e in enumerate(events) if e.get("kind") == "output" and e["name"] == "z")
    del events[drop]
    found = compare_runs(runs["before"], runs["after"], repeat)
    rows = {r["output"]: (r["outcome"], r["reason"]) for r in found["outputs"]}
    assert rows["z"] == ("undetermined", "output missing from the repeat run")
    assert rows["y"][0] == "unchanged"
