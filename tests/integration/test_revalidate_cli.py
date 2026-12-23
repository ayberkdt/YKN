"""The experimental ``python -m ykn.experimental revalidate`` commands end to end (ROADMAP P7)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import ENVELOPE_FIELDS, ExitCode
from ykn.cli import main as ykn_main
from ykn.experimental import cli as experimental
from ykn.experimental.cli import main

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schemas" / "examples"
GRAPH = str(EXAMPLES / "revalidation_graph.example.json")
CHANGED = str(EXAMPLES / "change_events.example.json")
ACTIONS = str(EXAMPLES / "revalidation_actions.example.json")
OUTCOMES = str(EXAMPLES / "revalidation_plan.outcomes.example.json")
jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code, out, _ = run(capsys, *argv, "--json")
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    assert document["schema_version"] == "1.0"
    assert document["truncated"] is False
    assert document["next_cursor"] is None
    assert document["experimental"] is True
    return code, document


def validate(schema_name: str, document: Any, pointer: str = "") -> None:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        resource = referencing.Resource.from_contents(schema)
        resources += [(path.name, resource), (schema["$id"], resource)]
    registry = referencing.Registry().with_resources(resources)
    root = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator({"$ref": root["$id"] + pointer}, registry=registry)
    assert [e.message for e in validator.iter_errors(document)] == []


def write(tmp_path: Path, name: str, document: Any) -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


# --- impact -------------------------------------------------------------------------------


def test_what_a_terminal_would_obey_is_shown(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    name = "x\x1b[2J\x9b.json"
    command = ("revalidate", "impact", "--graph", name, "--changed", CHANGED)
    code, out, err = run(capsys, *command)
    assert code != ExitCode.OK  # no such file, or on Windows no such name
    assert out == ""
    assert r"x\x1b[2J\x9b.json" in err
    assert not {"\x1b", "\x9b"} & set(err)
    _, out, err = run(capsys, *command, "--json")
    assert err == ""
    assert not {"\x1b", "\x9b"} & set(out)
    assert name in json.loads(out)["error"]["message"]
    answer = (ExitCode.OK, {"x": name}, [f"line {name}"], [f"about {name}"])
    monkeypatch.setattr(experimental, "_cmd_impact", lambda _: answer)
    shown = r"x\x1b[2J\x9b.json"
    assert run(capsys, *command) == (0, f"line {shown}\n", f"warning: about {shown}\n")


def test_impact_text(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", CHANGED)
    assert code == 0
    assert "claim:example.orbit.propagate#implementation: stale_evidence (needs rerun)" in out
    assert "claim:example.orbit.energy#implementation" not in out
    assert out.strip().splitlines()[-1] == "full suite required"
    assert "warning:" in err
    code, out, _ = run(
        capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", CHANGED, "--all"
    )
    assert "claim:example.orbit.energy#implementation: unaffected" in out


def test_impact_json_is_schema_valid(capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run_json(capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", CHANGED)
    assert code == 0
    assert doc["command"] == "revalidate impact"
    validate("impact_report.schema.json", doc["report"])
    assert doc["warnings"] == doc["report"]["full_suite_reasons"]
    expected = json.loads((EXAMPLES / "impact_report.example.json").read_text())
    assert doc["report"] == expected


def test_certified_flag_reaches_the_report(capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run_json(
        capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", CHANGED, "--certified"
    )
    assert code == 0
    assert doc["report"]["certified_profile"] is True


# --- plan and assess ------------------------------------------------------------------------


@pytest.mark.parametrize("strategy", ["greedy", "exact", "full_suite"])
def test_plan_json_is_schema_valid(capsys: pytest.CaptureFixture[str], strategy: str) -> None:
    code, doc = run_json(
        capsys, "revalidate", "plan", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--strategy", strategy,
    )  # fmt: skip
    assert code == 0
    validate("revalidation_plan.schema.json", doc["plan"])
    assert doc["plan"]["strategy"] == strategy
    assert doc["plan"]["full_suite_included"] is True


def test_plan_text(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(
        capsys, "revalidate", "plan", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--strategy", "exact",
    )  # fmt: skip
    assert code == 0
    assert "run: full_suite" in out
    assert out.strip().splitlines()[-1].startswith("exact plan: 2 action(s)")


def test_assess_green_is_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run_json(
        capsys, "revalidate", "assess", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--strategy", "exact", "--outcomes", OUTCOMES,
    )  # fmt: skip
    assert code == 0
    assert doc["assessment"]["verdict"] == "green"
    validate("revalidation_plan.schema.json", doc["assessment"], "#/$defs/assessment")


def test_assess_red_and_unknown_are_exit_one(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    failed = write(
        tmp_path, "failed.json",
        {"schema_version": "1.0", "outcomes": {"full_suite": "fail"}},
    )  # fmt: skip
    code, doc = run_json(
        capsys, "revalidate", "assess", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--outcomes", failed,
    )  # fmt: skip
    assert code == ExitCode.POLICY_VIOLATION
    assert doc["assessment"]["verdict"] == "red"
    partial = write(
        tmp_path, "partial.json",
        {"schema_version": "1.0", "outcomes": {"full_suite": "pass"}},
    )  # fmt: skip
    code, doc = run_json(
        capsys, "revalidate", "assess", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--outcomes", partial,
    )  # fmt: skip
    assert code == 1
    assert doc["assessment"]["verdict"] == "unknown"


def test_assess_without_support_is_never_green(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """G7: no action can give the accuracy claim its review, so passing tests stay unknown."""
    document = json.loads(Path(ACTIONS).read_text())
    document["actions"] = [a for a in document["actions"] if a["kind"] != "review"]
    actions = write(tmp_path, "actions.json", document)
    passed = {a["action_id"]: "pass" for a in document["actions"]}
    everything = write(tmp_path, "all.json", {"schema_version": "1.0", "outcomes": passed})
    code, doc = run_json(
        capsys, "revalidate", "assess", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", actions, "--outcomes", everything,
    )  # fmt: skip
    assert code == 1
    assert doc["assessment"]["verdict"] == "unknown"
    assert doc["plan"]["covered"] is False


# --- errors -----------------------------------------------------------------------------


def test_usage_errors_are_exit_two(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert run(capsys, "revalidate")[0] == 2
    assert run(capsys, "revalidate", "impact", "--graph", GRAPH)[0] == 2
    assert run(capsys, "nothing")[0] == 2
    assert run(capsys, "--help")[0] == 0
    code, doc = run_json(
        capsys, "revalidate", "impact", "--graph", str(tmp_path / "missing.json"),
        "--changed", CHANGED,
    )  # fmt: skip
    assert code == 2
    assert doc["error"]["kind"] == "file_not_found"
    bad = write(tmp_path, "bad.json", {"schema_version": "1.0", "events": [{"kind": "x"}]})
    code, doc = run_json(capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", bad)
    assert code == 2
    assert doc["error"]["kind"] == "schema_error"
    duplicate = tmp_path / "dup.json"
    duplicate.write_text('{"schema_version": "1.0", "schema_version": "1.0", "events": []}')
    assert (
        run(capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", str(duplicate))[0] == 2
    )
    outcomes = write(tmp_path, "o.json", {"schema_version": "1.0", "outcomes": {"x": "green"}})
    code, _, err = run(
        capsys, "revalidate", "assess", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--outcomes", outcomes,
    )  # fmt: skip
    assert code == 2
    assert "error" in err
    code, _, _ = run(
        capsys, "revalidate", "plan", "--graph", GRAPH, "--changed", CHANGED,
        "--actions", ACTIONS, "--max-exact-actions", "-1",
    )  # fmt: skip
    assert code == 2


@pytest.mark.usefixtures("symlink_support")
def test_symlinked_input_is_refused(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    link = tmp_path / "link.json"
    link.symlink_to(CHANGED)
    code, doc = run_json(capsys, "revalidate", "impact", "--graph", GRAPH, "--changed", str(link))
    assert code == 2
    assert doc["error"]["kind"] == "bad_input"


def test_unreadable_input_is_exit_three(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    code, doc = run_json(
        capsys, "revalidate", "impact", "--graph", str(tmp_path), "--changed", CHANGED
    )
    assert code == 3
    assert doc["error"]["kind"] == "unreadable"


# --- the stable CLI is unchanged ------------------------------------------------------------


def test_ykn_impact_keeps_its_note_meaning(capsys: pytest.CaptureFixture[str]) -> None:
    store = str(ROOT / "examples" / "notes")
    code = ykn_main(["impact", "example.stats.iid_sample", "--store", store, "--json"])
    document = json.loads(capsys.readouterr().out)
    assert code == 0
    assert document["command"] == "impact"
    assert ykn_main(["impact", "--changed", CHANGED]) == ExitCode.USAGE_ERROR
    assert ykn_main(["revalidate", "impact"]) == ExitCode.USAGE_ERROR
    capsys.readouterr()


def test_module_entry_point_runs() -> None:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    done = subprocess.run(
        [sys.executable, "-m", "ykn.experimental", "revalidate", "impact",
         "--graph", GRAPH, "--changed", CHANGED, "--json"],
        capture_output=True, text=True, env=env, check=False, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["command"] == "revalidate impact"
