"""The two scripts of ``templates/04_evidence_ci.md``, run in a temporary Git repository."""

from __future__ import annotations

import itertools
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import ykn
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID

ROOT = Path(__file__).resolve().parents[2]
RECIPE = (ROOT / "templates" / "04_evidence_ci.md").read_text(encoding="utf-8")
GIT, BASH = shutil.which("git"), shutil.which("bash")
pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="the recipe runs on ubuntu-latest"),
    pytest.mark.skipif(GIT is None or BASH is None, reason="git or bash is not installed"),
]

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
         "requirement": {"kind": "code_test"}, "scope": {"x": {"points": [1]}}},
    ],
)
def double(x):
    return 2 * x
"""
TEST = """import pytest

@pytest.mark.ykn_claim("pkg.arith.double#exact", scope={{"x": {{"points": [1]}}}})
def test_{name}():
    assert {what}
"""


def _fenced(language: str) -> str:
    """The one block of the recipe in this language, without its indentation."""
    (block,) = (part for part in RECIPE.split("```")[1::2] if part.startswith(language + "\n"))
    lines = block.splitlines()[1:]
    indent = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
    return "\n".join(line[indent:] for line in lines).rstrip() + "\n"


def _script(step: str) -> str:
    """The ``run: |`` text of a step."""
    lines = _fenced("yaml").split(f"- name: {step}\n", 1)[1].split("run: |\n", 1)[1].splitlines()
    margin = " " * (len(lines[0]) - len(lines[0].lstrip()))
    body = itertools.takewhile(lambda line: line.startswith(margin), lines)
    return "\n".join(line[len(margin) :] for line in body) + "\n"


class Repository:
    def __init__(self, root: Path) -> None:
        self.root, self.outside = root, root.parent
        tools = self.outside / "tools"
        tools.mkdir()
        python = tools / "python"
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        python.chmod(0o755)
        self.environ = {
            "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
            "PYTHONPATH": str(Path(ykn.__file__).parents[1]),
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOME": str(self.outside),
            "TMPDIR": str(self.outside),
            "GIT_CONFIG_NOSYSTEM": "1",
            "YKN_SCAN_CACHE": "off",
            "CI": "true",
        }

    def git(self, *args: str) -> str:
        assert GIT is not None
        who = ("-c", "user.name=a", "-c", "user.email=a@b", "-c", "commit.gpgsign=false")
        done = subprocess.run(
            [GIT, *who, *args],
            cwd=self.root,
            env=self.environ,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def commit(self, message: str = "change") -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def run(self, step: str, **more: str) -> subprocess.CompletedProcess[str]:
        """Run a step the way GitHub runs one with ``shell: bash``."""
        assert BASH is not None
        script = self.outside / "step.sh"
        script.write_text(_script(step), encoding="utf-8")
        return subprocess.run(
            [BASH, "--noprofile", "--norc", "-eo", "pipefail", str(script)],
            cwd=self.root,
            env={**self.environ, **more},
            capture_output=True,
            text=True,
        )

    def record(self) -> subprocess.CompletedProcess[str]:
        summary = self.outside / "summary.md"
        return self.run(
            "Record and audit",
            GITHUB_STEP_SUMMARY=str(summary),
            **{ENV_KEY: "a key that only this test knows 0123456789", ENV_KEY_ID: "test"},
        )

    def deliver(self) -> None:
        """What a person does: take the directory, not the commit of the runner."""
        self.git("reset", "-q", "--soft", "HEAD^")
        self.commit("Evidence of the last run")

    def kept(self, target: str = "main") -> subprocess.CompletedProcess[str]:
        return self.run("Compare with the target branch", TARGET=target)

    def events(self) -> dict[str, Path]:
        """The recorded outcomes and their files."""
        found = {}
        for path in sorted((self.root / "evidence" / "events").glob("*.json")):
            found[json.loads(path.read_text(encoding="utf-8"))["evidence"]["outcome"]] = path
        return found


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    root = tmp_path / "project"
    root.mkdir()
    repo = Repository(root)
    repo.write(
        "pyproject.toml",
        _fenced("toml")
        + 'roots = ["src"]\n[tool.pytest.ini_options]\npythonpath = ["src"]\n'
        + 'addopts = "-p ykn.evidence.pytest_plugin -p no:cacheprovider"\n',
    )
    repo.write(".gitignore", _fenced("gitignore"))
    repo.write(".gitattributes", _fenced("gitattributes"))
    repo.write("src/pkg/__init__.py", "")
    repo.write("src/pkg/arith.py", METHOD)
    repo.write("tests/test_good.py", TEST.format(name="good", what="2 * 3 == 6"))
    repo.git("init", "-q", "-b", "main")
    repo.commit("init")
    return repo


def test_a_passing_run_is_attested_listed_and_accepted_for_a_release(repo: Repository) -> None:
    done = repo.record()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "policy release: 1 claim(s) (1 supported)" in done.stdout
    (event,) = repo.events().values()
    evidence = json.loads(event.read_text(encoding="utf-8"))["evidence"]
    assert evidence["trust"] == "ci_attested"
    summary = (repo.outside / "summary.md").read_text(encoding="utf-8")
    assert "head sha256:" in summary
    assert repo.git("status", "--porcelain") == ""  # the derived index is ignored
    assert "index.json" not in repo.git("ls-files", "evidence")


def test_a_failing_run_is_recorded_all_the_same(repo: Repository) -> None:
    repo.write("tests/test_bad.py", TEST.format(name="bad", what="2 * 3 == 7"))
    repo.commit()
    done = repo.record()
    assert done.returncode == 1
    assert set(repo.events()) == {"pass", "fail"}
    assert "1 claim(s) (1 review_required)" in done.stdout  # the audit ran as well
    assert list((repo.root / "evidence" / "checkpoints").iterdir())
    assert repo.git("log", "-1", "--format=%s") == "Evidence"


def test_a_branch_may_add_evidence_and_may_not_lose_any(repo: Repository) -> None:
    repo.write("tests/test_bad.py", TEST.format(name="bad", what="2 * 3 == 7"))
    repo.commit()
    repo.record()
    repo.deliver()

    repo.git("checkout", "-qb", "more")
    repo.write("tests/test_bad.py", TEST.format(name="bad", what="2 * 3 == 6"))
    repo.commit()
    assert repo.record().returncode == 0
    repo.deliver()
    done = repo.kept()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "SE4019" not in done.stdout

    # The failure goes, and with it everything that would tell: checkpoints and manifests.
    repo.git("checkout", "-q", "main")
    repo.git("checkout", "-qb", "fewer")
    repo.events()["fail"].unlink()
    for name in ("checkpoints", "runs"):
        shutil.rmtree(repo.root / "evidence" / name)
    repo.commit()
    done = repo.kept()
    assert done.returncode == 1
    assert "SE4019" in done.stdout
    assert repo.git("worktree", "list").count("\n") == 0  # nothing is left behind


def test_a_target_branch_without_evidence_expects_nothing(repo: Repository) -> None:
    repo.git("checkout", "-qb", "first")
    repo.record()
    repo.deliver()
    done = repo.kept()
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_evidence_survives_a_checkout_that_changes_line_ends(repo: Repository) -> None:
    repo.record()
    repo.deliver()
    copy = repo.outside / "windows"
    repo.git("clone", "-q", "-c", "core.autocrlf=true", str(repo.root), str(copy))
    assert b"\r\n" in (copy / "src/pkg/arith.py").read_bytes()  # the setting does something
    repo.root = copy
    done = repo.run("Compare with the target branch", TARGET="origin/main")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "SE4001" not in done.stdout


def test_the_recipe_uses_the_actions_that_this_repository_uses() -> None:
    ours = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
    used = "".join(path.read_text(encoding="utf-8") for path in ours)
    for line in _fenced("yaml").splitlines():
        if "uses: " in line:
            assert line.split("uses: ")[1] in used, line
