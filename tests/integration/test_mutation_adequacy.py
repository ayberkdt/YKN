"""``ykn verification adequacy``: mutation analysis of one method (ADR-0016, F2).

The project is a temporary directory; its tests run in a copy made by the
command, with the interpreter running this suite. A strong test kills every
mutant of ``scale``; a weak one (only ``scale(1) > 0``) lets every mutant
survive; a test that never calls the method is caught by the
canary.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import ykn
from ykn.cli import ExitCode, main
from ykn.evidence.mutation import mutants

MODULE = '''from ykn import scientific_method


@scientific_method(
    "pkg.arith.scale",
    operation="arith.scale",
    summary="scales a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[],
)
def scale(x):
    """Scale by 2.5 and shift."""
    # a comment outside the mutated node
    return 2.5 * x + 1


KEEP = "this line must survive every mutant"
'''
STRONG = """from pkg.arith import scale


def test_scale():
    assert scale(2.0) == 6.0
    assert scale(-4.0) == -9.0
"""
# The others are plain scripts run by the interpreter (no pytest start-up per mutant).
WEAK = """from pkg.arith import scale

assert scale(1) > 0
"""
UNRELATED = """assert True
"""
BROKEN = """assert False
"""
# hangs instead of failing when the function raises: the canary run times out
HANGS = """import time
from pkg.arith import scale

try:
    scale(1)
except AssertionError:
    time.sleep(60)
"""
SCRIPT = [sys.executable, "tests/test_arith.py"]
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]


@pytest.fixture(autouse=True)
def importable_ykn(monkeypatch: pytest.MonkeyPatch) -> None:
    """The copy's tests import ykn: give the subprocess its absolute location (an
    installed ykn needs nothing; this suite may run from a source tree)."""
    monkeypatch.setenv("PYTHONPATH", str(Path(ykn.__file__).resolve().parents[1]))


def make_project(root: Path, test: str) -> Path:
    (root / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(MODULE, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_arith.py").write_text(test, encoding="utf-8")
    return root


def adequacy(
    capsys: pytest.CaptureFixture[str], *extra: str, command: list[str] = SCRIPT
) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(
        [
            "verification",
            "adequacy",
            "--method",
            "pkg.arith.scale",
            *extra,
            "--json",
            "--",
            *command,
        ]
    )
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    return code, document


def test_mutants_change_one_node_and_keep_the_rest_of_the_file() -> None:
    canary, found = mutants(MODULE, "scale")
    assert [(m.operator, m.description) for m in found] == [
        ("arithmetic", "+ -> -"),
        ("arithmetic", "* -> /"),
        ("constant", "2.5 -> 2.5024999999999995"),  # 2.5 * (1 + 1e-3) in binary64
        ("constant", "1 -> 2"),
    ]
    for mutant in [canary, *found]:
        assert mutant.source.startswith("from ykn import scientific_method")
        assert mutant.source.rstrip().endswith('KEEP = "this line must survive every mutant"')
        assert "scientific_method('pkg.arith.scale'" in mutant.source  # decorator kept
        compile(mutant.source, "arith.py", "exec")
    assert "raise AssertionError('ykn mutation canary')" in canary.source
    assert "Scale by 2.5 and shift." in canary.source  # the docstring is kept
    with pytest.raises(ValueError, match="no function"):
        mutants(MODULE, "missing")
    with pytest.raises(ValueError, match="unknown mutation operator"):
        mutants(MODULE, "scale", ["bogus"])


def test_a_zero_float_is_nudged_and_no_mutant_leaves_the_code_unchanged() -> None:
    # found on Uncertis (F7): 0.0 * (1 + 1e-3) is 0.0, a "mutant" no test can kill
    source = "def f(x):\n    y = 0.0\n    return y + x\n"
    _, found = mutants(source, "f", ["constant"])
    assert [m.description for m in found] == ["0.0 -> 0.001"]
    assert all(m.source != source for m in found)


def test_a_strong_test_kills_every_mutant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_project(tmp_path, STRONG)
    monkeypatch.chdir(root)
    before = (root / "src/pkg/arith.py").read_text(encoding="utf-8")
    code, doc = adequacy(capsys, command=PYTEST)
    assert code == ExitCode.OK
    assert doc["status"] == "complete"
    assert doc["counts"] == {"killed": 4, "survived": 0, "timeout": 0}
    assert doc["canary"]["status"] == "fail"
    assert (root / "src/pkg/arith.py").read_text(encoding="utf-8") == before  # never written


def test_a_method_declared_beside_a_flat_package_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No decorator in the code, and a root that is the package itself."""
    side = {
        "schema_version": "1.0",
        "method_id": "pkg.arith.scale",
        "implementations": [{"symbol": "pkg.arith.scale"}],
        "citations": [],
    }
    files = {
        "pyproject.toml": '[tool.ykn]\nroots = ["pkg"]\nsidecars = ["claims/*.json"]\n',
        "claims/scale.json": json.dumps(side),
        "pkg/__init__.py": "",
        "pkg/arith.py": "def scale(x):\n    return 2.5 * x + 1\n",
        "tests/test_arith.py": STRONG.replace("def test_scale():", "if True:"),
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code, found = adequacy(capsys)
    assert (code, found["status"]) == (ExitCode.OK, "complete")
    assert found["counts"] == {"killed": 4, "survived": 0, "timeout": 0}


def test_a_weak_test_lets_mutants_survive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(make_project(tmp_path, WEAK))
    code, doc = adequacy(capsys, "--operators", "arithmetic", "constant")
    assert code == ExitCode.OK
    survived = [m["description"] for m in doc["mutants"] if m["result"] == "survived"]
    # scale(1) > 0 holds for 2.5*1-1, 2.5/1+1, 2.5025*1+1 and 2.5*1+2: nothing is killed
    assert survived == ["+ -> -", "* -> /", "2.5 -> 2.5024999999999995", "1 -> 2"]
    assert doc["counts"] == {"killed": 0, "survived": 4, "timeout": 0}
    capsys.readouterr()
    argv = ["verification", "adequacy", "--method", "pkg.arith.scale", "--max-mutants", "1"]
    assert main([*argv, "--", *SCRIPT]) == ExitCode.OK
    captured = capsys.readouterr()
    out = captured.out
    assert "partial" in out  # one of four run
    # each run can take minutes: progress goes to standard error, never into the report
    assert "baseline: running" in captured.err
    assert "mutant 1/1 M000: survived" in captured.err
    assert "SURVIVED" in out
    assert "equivalence is not decided" in out


# notices a 10% error in the coefficient 2.5, not a 0.1% or a 1% one
TOLERANT = """from pkg.arith import scale

assert abs(scale(2.0) - 6.0) < 0.06
"""


def test_sensitivity_says_how_large_a_coefficient_error_the_tests_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, found = mutants(MODULE, "scale", ["constant"])
    assert [(e.mutant_id, e.step) for e in found[0].escalations] == [
        ("M002@0.01", 0.01),
        ("M002@0.1", 0.1),
    ]
    assert found[1].escalations == ()  # integers are not escalated
    monkeypatch.chdir(make_project(tmp_path, TOLERANT))
    code, doc = adequacy(capsys, "--operators", "constant", "--sensitivity")
    assert code == ExitCode.OK
    (survivor,) = [m for m in doc["mutants"] if m["result"] == "survived"]
    band = survivor["sensitivity"]
    assert band["step"] == 0.001
    assert [(t["step"], t["result"]) for t in band["tried"]] == [
        (0.01, "survived"),
        (0.1, "killed"),
    ]
    assert band["noticed_at"].startswith("2.5 -> 2.75")
    assert doc["counts"] == {"killed": 1, "survived": 1, "timeout": 0}  # escalations not counted
    assert doc["sensitivity_runs"] == 2
    capsys.readouterr()
    argv = ["verification", "adequacy", "--method", "pkg.arith.scale", "--operators", "constant"]
    assert main([*argv, "--sensitivity", "--", *SCRIPT]) == ExitCode.OK
    assert "the tests notice 2.5 -> 2.75" in capsys.readouterr().out
    # without the flag nothing more is run
    _, plain = adequacy(capsys, "--operators", "constant")
    assert "sensitivity_runs" not in plain
    assert all("sensitivity" not in m for m in plain["mutants"])


@pytest.mark.parametrize(
    ("test", "status"), [(UNRELATED, "not_exercised"), (BROKEN, "baseline_failed")]
)
def test_a_run_that_cannot_measure_says_so(
    test: str,
    status: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(make_project(tmp_path, test))
    code, doc = adequacy(capsys)
    assert code == ExitCode.INCOMPLETE
    assert doc["status"] == status
    assert doc["mutants"] == []


def test_a_canary_that_times_out_measures_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # external review, 14 Dec 2026: baseline pass, canary timeout, status "complete"
    monkeypatch.chdir(make_project(tmp_path, HANGS))
    code, doc = adequacy(capsys, "--timeout", "3")
    assert doc["baseline"]["status"] == "pass"
    assert doc["canary"]["status"] == "timeout"
    assert doc["status"] == "canary_inconclusive"
    assert doc["mutants"] == []
    assert code == ExitCode.INCOMPLETE


def test_a_test_command_that_cannot_start_says_why() -> None:
    from ykn.adapters.mutation import _last

    usage = [
        "ERROR: usage: pytest [options]",
        "pytest: error: unrecognized arguments: --json",
        "  inifile: None",
        "  rootdir: /tmp/x",
    ]
    assert _last(usage) == "pytest: error: unrecognized arguments: --json"
    assert _last(["...", "2 passed in 0.1s"]) == "2 passed in 0.1s"
    assert _last(["something else"]) == "something else"
    assert _last([]) == ""
