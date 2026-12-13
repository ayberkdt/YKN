"""Constraints declared in decorators reach ``method assumptions`` (ADR-0013).

A project that is never imported declares ``n >= 30`` on one method and
``n <= 10`` on another; the catalog writes those contracts as schema 1.1, the
joined assumptions report the conflict and ask for review, and the CLI prints
the two constraints. Contracts without constraints stay 1.0.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import load_catalog
from ykn.catalog.reasoning import assumptions
from ykn.cli import ExitCode, main


def _method(name: str, conditions: str) -> str:
    return f"""
@scientific_method(
    "cs.m.{name}",
    operation="stats.mean.estimate",
    summary="method {name}",
    inputs=[{{"name": "x", "semantic": "sample", "shape": ["n"], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "mean", "shape": [], "unit": None}}],
    conditions={conditions},
    capabilities={{"pure": True}},
    limitations=[],
    required_claims=[],
)
@source("REF-A", where="eq. 1")
def {name}(x):
    return x
"""


def _cond(cid: str, constraints: list[dict[str, Any]] | None) -> str:
    extra = f', "constraints": {json.dumps(constraints)}' if constraints else ""
    return (
        f'{{"id": "{cid}", "kind": "analytic", "description": "{cid} holds", '
        f'"checker": None{extra}}}'
    )


MODULE = (
    'raise RuntimeError("never import this module")\n'
    "from ykn import scientific_method, source\n"
    + _method("big", f"[{_cond('A.large_sample', [{'terms': {'n': 1}, 'op': '>=', 'value': 30}])}]")
    + _method(
        "small", f"[{_cond('A.small_sample', [{'terms': {'n': 1}, 'op': '<=', 'value': 10}])}]"
    )
    + _method(
        "pair", f"[{_cond('A.budget', [{'terms': {'n': 1, 'm': 1}, 'op': '<=', 'value': 40}])}]"
    )
    + _method("plain", f"[{_cond('A.iid', None)}]")
)


@pytest.fixture
def catalog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "cs.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["catalog", "build"]) == ExitCode.OK
    return load_catalog(tmp_path / ".science" / "catalog.json")


def test_contracts_with_constraints_are_schema_1_1(catalog: Any) -> None:
    versions = {
        m: catalog.method(f"cs.m.{m}")["spec"]["schema_version"]
        for m in ("big", "small", "pair", "plain")
    }
    assert versions == {"big": "1.1", "small": "1.1", "pair": "1.1", "plain": "1.0"}


def test_conflicting_constraints_ask_for_review(catalog: Any) -> None:
    known = {"A.large_sample": "pass", "A.small_sample": "pass"}
    found = assumptions(catalog, ["cs.m.big", "cs.m.small"], known)
    assert found["constraints"]["status"] == "unsat"
    assert found["review_required"] is True
    assert found["status"] == "unknown"  # every condition passes, yet not pass
    assert [c["constraint"] for c in found["constraints"]["conflict"]] == ["n >= 30", "n <= 10"]
    alone = assumptions(
        catalog, ["cs.m.big", "cs.m.plain"], {"A.large_sample": "pass", "A.iid": "pass"}
    )
    assert alone["constraints"]["status"] == "sat"
    assert (alone["review_required"], alone["status"]) == (False, "pass")


def test_a_failed_condition_stays_fail(catalog: Any) -> None:
    found = assumptions(catalog, ["cs.m.big", "cs.m.small"], {"A.large_sample": "fail"})
    assert (found["review_required"], found["status"]) == (True, "fail")


def test_several_variables_wait_for_a_solver(catalog: Any) -> None:
    found = assumptions(catalog, ["cs.m.big", "cs.m.pair"])
    assert found["constraints"]["status"] == "unknown"
    assert found["review_required"] is False


def test_the_command_line_prints_the_conflict(
    catalog: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert main(["method", "assumptions", "cs.m.big", "cs.m.small"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "CONSTRAINT CONFLICT, review required (intervals):" in out
    assert "A.large_sample: n >= 30" in out
    assert "A.small_sample: n <= 10" in out
    main(["method", "assumptions", "cs.m.big", "cs.m.small", "--json"])
    document = json.loads(capsys.readouterr().out)
    assert document["review_required"] is True


def test_the_command_line_says_how_to_decide_several_variables(
    catalog: Any, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from ykn.adapters import solver as solver_module

    monkeypatch.setattr(solver_module.importlib.util, "find_spec", lambda _: None)
    capsys.readouterr()
    main(["method", "assumptions", "cs.m.big", "cs.m.pair"])
    out = capsys.readouterr().out
    assert "constraints: 2 undecided; constraints over several variables need a solver" in out
    assert "pip install 'ykn[solver]'" in out


def test_with_z3_the_command_line_decides_several_variables(
    catalog: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("z3")
    capsys.readouterr()
    main(["method", "assumptions", "cs.m.big", "cs.m.pair", "--json"])
    found = json.loads(capsys.readouterr().out)["constraints"]
    # n >= 30 and n + m <= 40: n = 30, m = 0 satisfies both.
    assert (found["status"], found["decided_by"]) == ("sat", "z3")
