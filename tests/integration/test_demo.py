"""The demo project in ``examples/demo`` end to end, as its README tells a newcomer to run it.

The demo is a copy of what a user sees first; if a command or an output it shows changes, this
test fails before the README goes stale.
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

from ykn.cli import ExitCode, main

DEMO = Path(__file__).resolve().parents[2] / "examples" / "demo"
SRC = Path(__file__).resolve().parents[2] / "src"
CLAIM = "quad.rules.trapezoid#error_bound"
COVERAGE_CELL = 'run("ykn", "verification", "coverage")'


def _pytest(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), "src"])}
    env.pop("CI", None)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    command += ["-p", "ykn.evidence.pytest_plugin", *args]
    return subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, check=False)


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    capsys.readouterr()
    cut = argv.index("--") if "--" in argv else len(argv)
    assert main([*argv[:cut], "--json", *argv[cut:]]) == ExitCode.OK
    found: dict[str, Any] = json.loads(capsys.readouterr().out)
    return found


@pytest.fixture
def demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "demo"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    monkeypatch.chdir(root)
    return root


def test_the_demo_finds_the_one_scenario_its_tests_never_run(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["catalog", "build"]) == ExitCode.OK
    before = _json(capsys, "verification", "coverage")["claims"][0]
    assert before["counts"]["uncovered"] == 4

    run = _pytest(demo, "--ykn-evidence")
    assert run.returncode == 0, run.stdout + run.stderr
    assert "3 evidence record(s) written" in run.stdout

    claim = _json(capsys, "verification", "coverage")["claims"][0]
    assert claim["claim_id"] == CLAIM
    assert claim["counts"]["covered"] == 3
    (gap,) = [row for row in claim["scenarios"] if row["status"] != "covered"]
    assert gap["status"] == "uncovered"
    assert gap["scenario"] == {"integrand": {"set": ["exp"]}, "n": {"points": [64]}}
    # three of four scenarios is not the target: the claim stays unsupported
    assert claim["support"] == "unsupported"
    assert (claim["vv"]["level"], claim["vv"]["next"]) == (1, "code_verified")

    (step,) = _json(capsys, "verification", "plan")["steps"]
    assert step["action"] == "new_evidence"
    assert step["scope"] == gap["scenario"]


def test_the_readme_and_the_notebook_show_what_the_command_prints(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _pytest(demo, "--ykn-evidence").returncode == 0
    capsys.readouterr()
    assert main(["verification", "coverage"]) == ExitCode.OK
    printed = capsys.readouterr().out
    readme = (DEMO / "README.md").read_text(encoding="utf-8")
    shown = readme.split("```text\n")[1].split("```")[0]
    assert shown.startswith("quad.rules.trapezoid#error_bound (audit: unsupported)")
    assert shown in printed
    notebook = json.loads((DEMO / "walkthrough.ipynb").read_text(encoding="utf-8"))
    (cell,) = (c for c in notebook["cells"] if "".join(c["source"]) == COVERAGE_CELL)
    assert "".join(cell["outputs"][0]["text"]).strip() == printed.strip()


SEPARATE_TEST = """


@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_the_missing_scenario():
    observe_scenario(integrand="exp", n=64)
    f, exact, curvature = CASES["exp"]
    assert abs(trapezoid(f, 0.0, 1.0, 64) - exact) <= curvature / (12 * 64**2)
"""


@pytest.mark.parametrize("apart", [False, True])
def test_the_missing_scenario_supports_the_claim_from_either_test(
    apart: bool, demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = demo / "tests" / "test_rules.py"
    text = path.read_text(encoding="utf-8")
    if apart:
        text += SEPARATE_TEST
    else:
        text = text.replace('("exp", 8)):', '("exp", 8), ("exp", 64)):')
    path.write_text(text, encoding="utf-8")
    assert main(["catalog", "build"]) == ExitCode.OK
    run = _pytest(demo, "--ykn-evidence")
    assert run.returncode == 0, run.stdout + run.stderr
    claim = _json(capsys, "verification", "coverage")["claims"][0]
    assert claim["counts"]["covered"] == 4
    assert claim["support"] == "supported"  # every scenario is shown by a record (ADR-0032)
    assert (claim["joined"] or {}).get("parts") == (4 if apart else None)
    (step,) = _json(capsys, "verification", "plan")["steps"]
    assert step["action"] == "raise_level"


def test_the_compiled_skeleton_names_the_scenario_and_is_skipped(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _pytest(demo, "--ykn-evidence").returncode == 0
    written = _json(capsys, "verification", "compile", "--output", "tests/test_gaps.py")
    assert written["skeletons"] == 1
    source = (demo / "tests" / "test_gaps.py").read_text(encoding="utf-8")
    assert "from quad.rules import trapezoid" in source
    assert "found = trapezoid(f=..., a=..., b=..., n=n)" in source
    run = _pytest(demo, "tests/test_gaps.py", "--ykn-evidence")
    assert run.returncode == 0, run.stdout + run.stderr
    assert "1 skipped" in run.stdout


ORDER_TEST = """


@pytest.mark.ykn_claim(
    CLAIM,
    kind="convergence_study",
    scope={"integrand": {"set": ["exp"]}, "n": {"points": [8, 64]}},
    oracle={"kind": "exact_solution", "revision": "integral of exp on [0, 1] is e - 1"},
)
def test_second_order():
    from ykn.evidence.pytest_plugin import observe_order

    f, exact, _ = CASES["exp"]
    errors = [(1 / n, abs(trapezoid(f, 0.0, 1.0, n) - exact)) for n in (8, 16, 32, 64)]
    observe_order(errors, formal_order=2, tolerance=0.05)
"""


def test_an_order_study_raises_the_demo_claim_to_code_verified(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the test the README's "One rung up" section adds, with the output it shows
    with (demo / "tests" / "test_rules.py").open("a", encoding="utf-8") as stream:
        stream.write(ORDER_TEST)
    assert main(["catalog", "build"]) == ExitCode.OK
    run = _pytest(demo, "--ykn-evidence")
    assert run.returncode == 0, run.stdout + run.stderr
    claim = _json(capsys, "verification", "coverage")["claims"][0]
    assert (claim["vv"]["level"], claim["vv"]["name"]) == (2, "code_verified")
    assert claim["vv"]["next"] == "solution_verified"
    capsys.readouterr()
    assert main(["verification", "coverage"]) == ExitCode.OK
    shown = capsys.readouterr().out
    assert "  V&V level 2 (code_verified); next: solution_verified" in shown
    # a stated order of 3 is refused by the audit, whatever the test asserts
    text = (demo / "tests" / "test_rules.py").read_text(encoding="utf-8")
    (demo / "tests" / "test_rules.py").write_text(
        text.replace("formal_order=2", "formal_order=3"), encoding="utf-8"
    )
    run = _pytest(demo, "--ykn-evidence")
    assert run.returncode == 0, run.stdout + run.stderr
    capsys.readouterr()
    main(["evidence", "audit"])
    assert "SE4014" in capsys.readouterr().out


def test_the_demo_tests_miss_a_wrong_lower_bound(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the tests integrate over [0, 1] only, so "b - a" -> "b + a" goes unnoticed
    assert main(["catalog", "build"]) == ExitCode.OK
    env_path = os.pathsep.join([str(SRC), "src"])
    os.environ["PYTHONPATH"] = env_path
    try:
        report = _json(
            capsys,
            "verification",
            "adequacy",
            "--method",
            "quad.rules.trapezoid",
            "--operators",
            "arithmetic",
            "--",
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-x",
            "-p",
            "no:cacheprovider",
            "tests",
        )
    finally:
        del os.environ["PYTHONPATH"]
    assert report["status"] == "complete"
    survived = [m["description"] for m in report["mutants"] if m["result"] == "survived"]
    assert "- -> +" in survived


def test_search_finds_the_catalogued_method_and_code_that_is_not(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (demo / "src" / "quad" / "extra.py").write_text(
        'def simpson(f, a, b, n):\n    """Composite Simpson integration."""\n', "utf-8"
    )
    assert main(["catalog", "build"]) == ExitCode.OK
    found = _json(capsys, "method", "search", "composite", "integration")
    origins = {hit["id"]: hit["origin"] for hit in found["hits"]}
    assert origins == {"quad.rules.trapezoid": "catalog", "quad.extra.simpson": "code"}


def test_the_answer_gate_allows_only_what_the_records_show(
    demo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["catalog", "build"]) == ExitCode.OK
    assert _pytest(demo, "--ykn-evidence").returncode == 0
    gate = ["verification", "assertable", "--claim", CLAIM]
    capsys.readouterr()
    assert main([*gate, "--at", "integrand=sin", "--at", "n=8"]) == ExitCode.OK
    assert "[established here]" in capsys.readouterr().out
    assert main([*gate, "--at", "integrand=exp", "--at", "n=64"]) == ExitCode.POLICY_VIOLATION
    assert main([*gate, "--at", "n=128"]) == ExitCode.POLICY_VIOLATION
    assert "[outside target]" in capsys.readouterr().out
    assert main(gate) == ExitCode.POLICY_VIOLATION
    # a record the audit cannot read may be a failure at the very point: nothing is established
    capsys.readouterr()
    broken = demo / ".science" / "evidence" / "events" / "EE-0000000000000001.json"
    broken.write_text('{"outcome": "fail"}', encoding="utf-8")
    assert main([*gate, "--at", "integrand=sin", "--at", "n=8"]) == ExitCode.POLICY_VIOLATION
    out = capsys.readouterr().out
    assert "the audit reports" in out
    assert "[established" not in out  # no answer line claims more than the gate allows
    assert [line for line in out.splitlines()[1:] if len(line) > 80] == []
    broken.unlink()
    assert main([*gate, "--at", "n=8", "--at", "n=64"]) != ExitCode.OK
    assert "more than once" in capsys.readouterr().err
