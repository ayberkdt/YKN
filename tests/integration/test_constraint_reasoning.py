"""Constraints declared in decorators reach ``method assumptions`` (ADR-0013, ADR-0014).

A project that is never imported declares ``n >= 30`` on one method and
``k <= 10`` on another, both as the quantity ``stats.sample_size``; the catalog
writes those contracts as schema 1.2, the joined assumptions report the
conflict and ask for review, and the CLI prints the two constraints. The same
variable name standing for two quantities is two variables; an undeclared name
shared by two conditions gives only a possible conflict; one condition id
defined twice keeps both definitions; a quantity declared with two units is not
compared. Contracts without constraints stay 1.0.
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


def _cond(
    cid: str,
    constraints: list[dict[str, Any]] | None,
    variables: dict[str, dict[str, str]] | None = None,
) -> str:
    extra = f', "constraints": {json.dumps(constraints)}' if constraints else ""
    if variables:
        extra += f', "variables": {json.dumps(variables)}'
    return (
        f'{{"id": "{cid}", "kind": "analytic", "description": "{cid} holds", '
        f'"checker": None{extra}}}'
    )


def _one(cid: str, name: str, op: str, value: float, quantity: dict[str, str] | None = None) -> str:
    variables = {name: quantity} if quantity else None
    return f"[{_cond(cid, [{'terms': {name: 1}, 'op': op, 'value': value}], variables)}]"


SAMPLES = {"quantity": "stats.sample_size", "domain": "integer"}
DIMENSION = {"quantity": "uq.dimension", "domain": "integer"}
COUNT = {"quantity": "stats.count", "domain": "integer"}

MODULE = (
    'raise RuntimeError("never import this module")\n'
    "from ykn import scientific_method, source\n"
    + _method("big", _one("A.large_sample", "n", ">=", 30, SAMPLES))
    + _method("small", _one("A.small_sample", "k", "<=", 10, SAMPLES))
    + _method(
        "pair", f"[{_cond('A.budget', [{'terms': {'n': 1, 'm': 1}, 'op': '<=', 'value': 40}])}]"
    )
    + _method("plain", f"[{_cond('A.iid', None)}]")
    + _method("lowdim", _one("A.low_dimension", "n", "<=", 3, DIMENSION))
    + _method("barehigh", _one("A.bare_high", "n", ">=", 30))
    + _method("barelow", _one("A.bare_low", "n", "<=", 10))
    + _method("twina", _one("A.valid_dimension", "n", ">=", 10))
    + _method("twinb", _one("A.valid_dimension", "n", "<=", 5))
    + _method("above", _one("A.above_three", "c", ">", 3, COUNT))
    + _method("below", _one("A.below_four", "c", "<", 4, COUNT))
    + _method("metres", _one("A.short_m", "x", "<=", 5, {"quantity": "geo.length", "unit": "m"}))
    + _method("kms", _one("A.long_km", "x", ">=", 1, {"quantity": "geo.length", "unit": "km"}))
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


def test_contract_schema_versions_follow_what_conditions_declare(catalog: Any) -> None:
    versions = {
        m: catalog.method(f"cs.m.{m}")["spec"]["schema_version"]
        for m in ("big", "small", "pair", "plain")
    }
    assert versions == {"big": "1.2", "small": "1.2", "pair": "1.1", "plain": "1.0"}


def test_conflicting_constraints_ask_for_review(catalog: Any) -> None:
    known = {"A.large_sample": "pass", "A.small_sample": "pass"}
    found = assumptions(catalog, ["cs.m.big", "cs.m.small"], known)
    assert found["constraints"]["status"] == "unsat"
    assert found["review_required"] is True
    assert found["status"] == "unknown"  # every condition passes, yet not pass
    assert [c["constraint"] for c in found["constraints"]["conflict"]] == ["n >= 30", "k <= 10"]
    alone = assumptions(
        catalog, ["cs.m.big", "cs.m.plain"], {"A.large_sample": "pass", "A.iid": "pass"}
    )
    assert alone["constraints"]["status"] == "sat"
    assert (alone["review_required"], alone["status"]) == (False, "pass")


def test_one_name_for_two_quantities_is_two_variables(catalog: Any) -> None:
    # n >= 30 samples and n <= 3 dimensions: no conflict, n is not one quantity
    known = {"A.large_sample": "pass", "A.low_dimension": "pass"}
    found = assumptions(catalog, ["cs.m.big", "cs.m.lowdim"], known)
    assert found["constraints"]["status"] == "sat"
    assert (found["review_required"], found["status"]) == (False, "pass")


def test_an_undeclared_shared_name_gives_only_a_possible_conflict(catalog: Any) -> None:
    known = {"A.bare_high": "pass", "A.bare_low": "pass"}
    found = assumptions(catalog, ["cs.m.barehigh", "cs.m.barelow"], known)
    quantitative = found["constraints"]
    assert (quantitative["status"], quantitative["conflict"]) == ("unknown", [])
    assert [c["constraint"] for c in quantitative["possible_conflict"]] == ["n >= 30", "n <= 10"]
    assert quantitative["shared_names"] == {"n": ["A.bare_high", "A.bare_low"]}
    assert "ADR-0014" in quantitative["note"]
    assert (found["review_required"], found["status"]) == (True, "unknown")


def test_one_condition_id_defined_twice_keeps_both_definitions(catalog: Any) -> None:
    found = assumptions(catalog, ["cs.m.twina", "cs.m.twinb"], {"A.valid_dimension": "pass"})
    row = found["conditions"][0]
    assert (row["conflict"], row["differs_in"]) == (True, ["constraints"])
    # both definitions count: n >= 10 and n <= 5 under one id is a conflict, not a pass
    assert found["constraints"]["status"] == "unsat"
    assert (found["review_required"], found["status"]) == (True, "unknown")


def test_integer_quantities_are_decided_over_the_integers(catalog: Any) -> None:
    found = assumptions(catalog, ["cs.m.above", "cs.m.below"])
    # c > 3 and c < 4 hold together over the reals, never over the integers
    assert found["constraints"]["status"] == "unsat"
    assert [c["constraint"] for c in found["constraints"]["conflict"]] == ["c > 3", "c < 4"]


def test_a_quantity_with_two_units_is_not_compared(catalog: Any) -> None:
    known = {"A.short_m": "pass", "A.long_km": "pass"}
    found = assumptions(catalog, ["cs.m.metres", "cs.m.kms"], known)
    quantitative = found["constraints"]
    assert quantitative["status"] == "unknown"
    assert quantitative["problems"] == ["quantity geo.length is declared with units km, m"]
    assert (found["review_required"], found["status"]) == (True, "unknown")


def test_undecided_constraints_keep_the_status_from_pass(catalog: Any) -> None:
    # without a solver, n + m <= 40 is not decided: the conditions all pass, yet not pass
    found = assumptions(catalog, ["cs.m.pair"], {"A.budget": "pass"})
    assert found["constraints"]["status"] == "unknown"
    assert (found["review_required"], found["status"]) == (False, "unknown")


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
    assert "A.small_sample: k <= 10" in out
    capsys.readouterr()
    main(["method", "assumptions", "cs.m.barehigh", "cs.m.barelow"])
    out = capsys.readouterr().out
    assert "POSSIBLE CONSTRAINT CONFLICT, review required:" in out
    assert "no condition declares it" in out
    capsys.readouterr()
    main(["method", "assumptions", "cs.m.twina", "cs.m.twinb"])
    assert "CONFLICT: declared with different constraints" in capsys.readouterr().out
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
