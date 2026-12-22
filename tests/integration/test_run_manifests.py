"""A recorded run says what became of every marked test (ADR-0037), with real pytest runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import digest
from ykn._core.config import load_config
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID, key_from_environ, sign, verify
from ykn.evidence.audit import AuditReport, run_audit
from ykn.evidence.checkpoints import add_checkpoint, check_log
from ykn.evidence.manifests import read_runs
from ykn.evidence.store import EvidenceLog
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin", "--ykn-evidence")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)
CLAIM = "pkg.arith.double#exact"
METHOD = """
from ykn import scientific_method

@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="twice a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.arith.double#exact", "proposition": "doubles exactly",
         "requirement": {"kind": "code_test"}},
    ],
)
def double(x):
    return 2 * x
"""
HEAD = "import pytest\n\n@pytest.mark.ykn_claim('pkg.arith.double#exact')\n"
GOOD = HEAD + "def test_good():\n    pass\n"
BAD = HEAD + "def test_bad():\n    assert 1 == 2\n"


@pytest.fixture
def project(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("CI", ENV_KEY, ENV_KEY_ID):
        monkeypatch.delenv(name, raising=False)
    root = pytester.path
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(METHOD, encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\n[tool.pytest.ini_options]\npythonpath = ["src"]\n',
        encoding="utf-8",
    )
    (root / "test_good.py").write_text(GOOD, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _audit(root: Path, policy: str = "development") -> AuditReport:
    return run_audit(load_config(cwd=root), policy=policy, work_tree=CLEAN)


def _found(report: AuditReport) -> dict[str, tuple[str, str]]:
    return {d.code: (d.severity, d.message) for d in report.diagnostics}


def _only(root: Path) -> dict[str, Any]:
    (path,) = (root / ".science/evidence/runs").iterdir()
    document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()  # so that the next run stands alone again
    return document


def _outcomes(document: dict[str, Any]) -> dict[str, tuple[str, str | None]]:
    return {row["test"]: (row["outcome"], row["reason"]) for row in document["tests"]}


# --- what the plugin writes ---------------------------------------------------------------------


def test_every_marked_test_is_named_with_what_became_of_it(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_bad.py").write_text(
        BAD + HEAD.split("\n", 2)[2] + "def test_skipped():\n    pytest.skip('no  tool\\nhere')\n"
        "def test_unmarked():\n    pass\n",
        encoding="utf-8",
    )
    result = pytester.runpytest(*PLUGIN)
    result.stdout.fnmatch_lines(["run manifest RUN-*: 3 marked test(s), 1 without a verdict"])
    document = _only(project)
    assert _outcomes(document) == {
        "test_bad.py::test_bad": ("fail", None),
        "test_bad.py::test_skipped": ("not_run", "no tool here"),
        "test_good.py::test_good": ("pass", None),
    }
    assert document["selection"] == {"targets": [], "keyword": "", "markers": ""}
    assert document["not_collected"] == []
    log = EvidenceLog(project)
    records = {e.evidence_id: e.evidence for _, e in log.read().events}
    for row in document["tests"]:
        ((record, artifact),) = row["records"].items()
        evidence = records[record]
        assert evidence is not None
        assert (evidence.outcome, evidence.artifact_digest) == (row["outcome"], artifact)
        assert evidence.subject_revision == row["subject_revision"]
        raw = json.loads((project / str(evidence.artifact_uri)).read_text(encoding="utf-8"))
        assert raw["session"] == document["session"]


@pytest.mark.parametrize(
    ("argv", "selection"),
    [
        (("-k", "good"), {"targets": [], "keyword": "good", "markers": ""}),
        (("-m", "not slow"), {"targets": [], "keyword": "", "markers": "not slow"}),
        (
            ("--deselect", "test_more.py::test_slow"),
            {"targets": [], "keyword": "", "markers": ""},
        ),
    ],
)
def test_a_deselected_test_is_named(
    argv: tuple[str, ...], selection: dict[str, Any], project: Path, pytester: pytest.Pytester
) -> None:
    source = GOOD.replace("test_good", "test_slow").replace("@", "@pytest.mark.slow\n@", 1)
    (project / "test_more.py").write_text(source, encoding="utf-8")
    pytester.runpytest(*PLUGIN, *argv, "-W", "ignore")
    document = _only(project)
    assert document["selection"] == selection
    assert _outcomes(document) == {
        "test_good.py::test_good": ("pass", None),
        "test_more.py::test_slow": ("deselected", None),
    }


def test_a_run_of_one_file_says_so_and_a_broken_file_is_named(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_broken.py").write_text("import no_such_module\n" + GOOD, encoding="utf-8")
    pytester.runpytest("test_good.py", *PLUGIN)
    document = _only(project)
    assert document["selection"]["targets"] == ["test_good.py"]
    assert document["not_collected"] == []
    pytester.runpytest(*PLUGIN, "--continue-on-collection-errors")
    document = _only(project)
    assert document["not_collected"] == ["test_broken.py"]
    assert _outcomes(document) == {"test_good.py::test_good": ("pass", None)}
    # an absolute path does not carry the folders of the machine into the log
    pytester.runpytest(str(project / "test_good.py") + "::test_good", *PLUGIN)
    assert _only(project)["selection"]["targets"] == ["test_good.py::test_good"]


def test_a_run_that_stops_early_names_the_tests_it_did_not_reach(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_bad.py").write_text(BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-x")
    assert _outcomes(_only(project)) == {
        "test_bad.py::test_bad": ("fail", None),
        "test_good.py::test_good": ("not_run", "the run ended before this test did"),
    }


def test_nothing_is_written_without_a_marked_test(project: Path, pytester: pytest.Pytester) -> None:
    (project / "test_good.py").write_text("def test_plain():\n    pass\n", encoding="utf-8")
    pytester.runpytest(*PLUGIN).assert_outcomes(passed=1)
    assert not (project / ".science").exists()


# --- what the audit makes of it -----------------------------------------------------------------


@pytest.mark.parametrize(("policy", "severity"), [("development", "warning"), ("release", "error")])
def test_a_test_that_was_left_out_shows(
    policy: str,
    severity: str,
    project: Path,
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The failing test is deselected, so the log holds a pass and nothing else."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv(ENV_KEY, "a key that nobody but this test knows")
    (project / "test_bad.py").write_text(BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-k", "not bad").assert_outcomes(passed=1, deselected=1)
    report = _audit(project, policy)
    assert report.claims[0]["support"] == "supported"
    said = _found(report)["SE4024"]
    assert said == (
        severity,
        "no verdict on the current code from test_bad.py::test_bad (deselected)",
    )
    # with a verdict there is nothing left to say, whatever it is
    pytester.runpytest("test_bad.py", *PLUGIN).assert_outcomes(failed=1)
    report = _audit(project, policy)
    assert report.claims[0]["left_out"] == []
    assert "SE4024" not in _found(report)
    assert report.claims[0]["support"] == "review_required"


def test_a_suite_may_be_split_over_several_runs(project: Path, pytester: pytest.Pytester) -> None:
    (project / "test_more.py").write_text(GOOD.replace("good", "more"), encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-k", "more").assert_outcomes(passed=1, deselected=1)
    assert "SE4024" in _found(_audit(project))
    pytester.runpytest(*PLUGIN, "-k", "good").assert_outcomes(passed=1, deselected=1)
    assert _found(_audit(project)) == {}


def test_a_skip_that_support_does_not_need_shows_with_its_reason(
    project: Path, pytester: pytest.Pytester
) -> None:
    body = "def test_more():\n    pytest.skip('needs a compiler')\n"
    (project / "test_more.py").write_text(HEAD + body, encoding="utf-8")
    pytester.runpytest(*PLUGIN)
    (row,) = (r for r in _audit(project).claims[0]["evidence"] if r["outcome"] == "not_run")
    assert row["skip_reason"] == "needs a compiler"
    said = _found(_audit(project))["SE4024"][1]
    assert said.endswith("from test_more.py::test_more (not run: needs a compiler)")


def test_a_file_that_was_not_collected_shows(project: Path, pytester: pytest.Pytester) -> None:
    """Which claims its tests are about is not known, so it is said of the whole log."""
    broken = project / "test_bad.py"
    broken.write_text("import no_such_module\n" + BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "--continue-on-collection-errors")
    report = _audit(project)
    assert report.claims[0]["support"] == "supported"
    (said,) = report.diagnostics
    assert (said.code, said.severity, said.subject) == ("SE4024", "warning", None)
    assert said.message.startswith("test_bad.py could not be collected: which claims its tests")
    # a run that shows the file, or one of the whole suite, answers it; another one does not
    pytester.runpytest("test_good.py", *PLUGIN)
    assert "SE4024" in _found(_audit(project))
    broken.write_text(BAD.replace("1 == 2", "2 == 2"), encoding="utf-8")
    pytester.runpytest("test_bad.py", *PLUGIN)
    assert _found(_audit(project)) == {}


def test_new_code_asks_for_new_verdicts_and_old_manifests_are_silent(
    project: Path, pytester: pytest.Pytester
) -> None:
    (project / "test_bad.py").write_text(BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-k", "not bad")
    source = project / "src" / "pkg" / "arith.py"
    source.write_text(source.read_text("utf-8").replace("2 * x", "x * 2"), encoding="utf-8")
    claim = _audit(project).claims[0]
    assert (claim["support"], claim["left_out"]) == ("unsupported", [])


def test_a_test_that_is_gone_is_not_asked_for(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = iter(f"2026-12-23T10:00:0{second}Z" for second in range(9))
    monkeypatch.setattr("ykn.evidence.pytest_plugin._now", lambda: next(clock))
    (project / "test_more.py").write_text(GOOD.replace("good", "more"), encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-k", "good")
    (project / "test_more.py").unlink()
    pytester.runpytest(*PLUGIN, "-k", "good")  # this run was restricted: it proves nothing
    assert "SE4024" in _found(_audit(project))
    pytester.runpytest(*PLUGIN)
    assert _found(_audit(project)) == {}


def test_a_failure_cannot_be_deleted_with_its_artifact(
    project: Path, pytester: pytest.Pytester
) -> None:
    """Without a checkpoint nothing showed this before."""
    (project / "test_bad.py").write_text(BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN)
    assert _audit(project).claims[0]["support"] == "review_required"
    log = EvidenceLog(project)
    for path, event in log.read().events:
        if event.evidence is not None and event.evidence.outcome == "fail":
            (project / path).unlink()
            found = _found(_audit(project))  # its artifact still tells
            assert ("SE4020" in found, "SE4019" in found) == (True, False)
            (project / str(event.evidence.artifact_uri)).unlink()
    report = _audit(project)
    assert report.claims[0]["support"] == "review_required"
    severity, message = _found(report)["SE4019"]
    assert severity == "error"
    assert "test_bad.py::test_bad failed for pkg.arith.double#exact and its record EV-" in message
    # and no checkpoint is written over it
    check, added = add_checkpoint(log, [event for _, event in log.read().events])
    assert (added, len(check.problems)) == (0, 1)


def test_a_changed_manifest_cannot_be_used(project: Path, pytester: pytest.Pytester) -> None:
    (project / "test_bad.py").write_text(BAD, encoding="utf-8")
    pytester.runpytest(*PLUGIN, "-k", "good")
    (path,) = (project / ".science/evidence/runs").iterdir()
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"deselected"', '"pass"'), encoding="utf-8")
    severity, message = _found(_audit(project))["SE4019"]
    assert (severity, message.endswith("its name does not match its content")) == ("error", True)
    for broken in (
        "[]",
        "{}",
        text.replace("ykn-run/1", "ykn-run/2"),
        "not json",
        '{"a": 1, "a": 2}',
    ):
        path.write_text(broken, encoding="utf-8")
        assert "the run manifest cannot be used" in _found(_audit(project))["SE4019"][1]


def test_a_checkpoint_lists_the_manifests(project: Path, pytester: pytest.Pytester) -> None:
    pytester.runpytest(*PLUGIN)
    log = EvidenceLog(project)
    events = [event for _, event in log.read().events]
    check, _ = add_checkpoint(log, events)
    assert check.unlisted_runs == ()
    (listed,) = (project / ".science/evidence/checkpoints").iterdir()
    (path,) = (project / ".science/evidence/runs").iterdir()
    assert json.loads(listed.read_text("utf-8"))["runs"] == {
        path.stem: digest(json.loads(path.read_text("utf-8")))
    }
    path.unlink()
    (problem,) = check_log(log, events).problems
    assert problem.message == f"it lists the run manifest {path.stem}, which is gone or changed"


def test_release_says_what_the_manifests_leave_open(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv(ENV_KEY, "a key that nobody but this test knows")

    def notes() -> list[str]:
        return [n for n in _audit(project, "release").notes if "checkpoint" not in n]

    (project / "test_broken.py").write_text("import no_such_module\n", encoding="utf-8")
    pytester.runpytest("test_good.py", *PLUGIN)
    (note,) = notes()
    assert note.startswith("no recorded run was one of the whole test suite (test_good.py): ")
    folder = project / ".science/evidence/runs"
    (path,) = folder.iterdir()
    path.unlink()
    (note,) = notes()
    assert note.startswith("1 record(s) come from a run that left no manifest")
    pytester.runpytest(*PLUGIN, "--continue-on-collection-errors")
    assert not any("whole test suite" in note for note in notes())
    (project / "test_broken.py").unlink()
    for path in (project / ".science/evidence/runs", project / ".science/evidence/events"):
        for file in path.iterdir():
            file.unlink()
    pytester.runpytest(*PLUGIN)
    assert notes() == []
    pytester.runpytest("test_good.py", *PLUGIN)  # one run of the whole suite is enough
    assert notes() == []
    for file in (*folder.iterdir(), *(project / ".science/evidence/events").iterdir()):
        file.unlink()
    pytester.runpytest(*PLUGIN)
    # a manifest that CI did not sign could leave a test out
    (path,) = folder.iterdir()
    document = json.loads(path.read_text("utf-8")) | {"attestation": None}
    path.unlink()
    name = f"RUN-{digest(document).removeprefix('sha256:')[:16]}.json"
    (folder / name).write_text(json.dumps(document), encoding="utf-8")
    assert notes() == ["1 run manifest(s) are not attested, so a test could be missing in them"]


def test_no_code_of_a_record_passes_for_one_of_a_manifest(
    project: Path, pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv(ENV_KEY, "a key that nobody but this test knows")
    pytester.runpytest(*PLUGIN)
    key, _ = key_from_environ({ENV_KEY: "a key that nobody but this test knows"})
    assert key is not None
    ((run,), _) = read_runs(EvidenceLog(project))
    assert run.unattested(key) is None
    assert verify(run.document, key) is not None  # as an evidence record
    forged = {**run.document, "attestation": sign(run.document, key)}
    assert "does not match" in str(type(run)(run.run_id, run.path, "", forged).unattested(key))
