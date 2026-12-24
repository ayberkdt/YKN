"""Evidence goes stale when a helper changes, with ``static-dependencies = true``.

A small project records a passing ``code_test`` with the pytest plugin; the
audit then judges the record after edits of a private helper in another
module that the method calls. The plugin and the audit compute the subject
revision from the same index, so the fresh record is ``applicable``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ykn._core.config import load_config
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID
from ykn.evidence.audit import run_audit
from ykn.evidence.worktree import WorkTreeState

pytest_plugins = ["pytester"]

PLUGIN = ("-p", "ykn.evidence.pytest_plugin")
CLEAN = WorkTreeState("clean", (), "0" * 40, None)

METHOD = """
from ykn import scientific_method

from ._helpers import scale


@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="doubles a number",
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
    return scale(x, 2)


@scientific_method(
    "pkg.arith.apply",
    operation="arith.apply",
    summary="applies a function",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.arith.apply#identity", "proposition": "applies f",
         "requirement": {"kind": "code_test"}, "scope": {"x": {"points": [1]}}},
    ],
)
def apply(f, x):
    return f(x)
"""

HELPER = "def scale(x, k):\n    return k * x\n"

TESTS = """
import pytest

from pkg.arith import apply, double


@pytest.mark.ykn_claim("pkg.arith.double#exact", scope={"x": {"points": [1]}})
def test_double():
    assert double(3) == 6


@pytest.mark.ykn_claim("pkg.arith.apply#identity", scope={"x": {"points": [1]}})
def test_apply():
    assert apply(abs, -2) == 2
"""


def _project(root: Path, static: bool) -> None:
    key = "static-dependencies = true\n" if static else ""
    (root / "pyproject.toml").write_text(
        f'[tool.ykn]\nroots = ["src"]\n{key}', encoding="utf-8", newline="\n"
    )
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(METHOD, encoding="utf-8")
    (package / "_helpers.py").write_text(HELPER, encoding="utf-8")
    (root / "test_claims.py").write_text(TESTS, encoding="utf-8")


def _support(root: Path) -> dict[str, tuple[str, str]]:
    report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
    return {c["claim_id"]: (c["support"], c["evidence"][0]["applicability"]) for c in report.claims}


@pytest.fixture
def recorded(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Path:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv(ENV_KEY, raising=False)
    monkeypatch.delenv(ENV_KEY_ID, raising=False)
    root = pytester.path
    _project(root, static=request.param)
    monkeypatch.syspath_prepend(str(root / "src"))
    result = pytester.runpytest(*PLUGIN, "--ykn-evidence")
    result.assert_outcomes(passed=2)
    return root


@pytest.mark.parametrize("recorded", [True], indirect=True)
def test_a_helper_edit_makes_the_caller_evidence_stale(recorded: Path) -> None:
    root = recorded
    double, apply = "pkg.arith.double#exact", "pkg.arith.apply#identity"
    assert _support(root)[double] == ("supported", "applicable")
    report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
    notes = [n for n in report.notes if "static dependencies" in n]
    assert len(notes) == 1
    assert "pkg.arith.apply" in notes[0]
    assert "call through parameter f" in notes[0]
    helper = root / "src" / "pkg" / "_helpers.py"
    helper.write_text("def scale(x, k):  # same code\n\n    return (k * x)\n", encoding="utf-8")
    assert _support(root)[double] == ("supported", "applicable")
    helper.write_text("def scale(x, k):\n    return x * k\n", encoding="utf-8")
    support = _support(root)
    assert support[double] == ("unsupported", "stale")
    assert support[apply] == ("supported", "applicable")


@pytest.mark.parametrize("recorded", [False], indirect=True)
def test_without_the_key_a_helper_edit_goes_unnoticed(recorded: Path) -> None:
    """The gap the key closes: the default revision covers the implementation only."""
    root = recorded
    (root / "src" / "pkg" / "_helpers.py").write_text(
        "def scale(x, k):\n    return x * k\n", encoding="utf-8"
    )
    assert _support(root)["pkg.arith.double#exact"] == ("supported", "applicable")
    report = run_audit(load_config(cwd=root), policy="development", work_tree=CLEAN)
    assert not [n for n in report.notes if "static dependencies" in n]
