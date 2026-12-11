"""Tests of the executable specification. Run from the repository root:

    python -m pytest prototypes -q

The scope and claim prototypes were ported to ``ykn.evidence`` in P3; their
tests moved to ``tests/unit/test_scope.py`` and ``tests/unit/test_support.py``.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest
from bounds import check_certificate, compute_bounds

from ykn._core.canonical import loads_strict

ROOT = Path(__file__).resolve().parent.parent


# --- bounds -----------------------------------------------------------------

GRAPH = {
    "a": {"error": "0.001"},
    "b": {"error": "0.01"},
    "x": {"eps": "0.001", "parents": {"a": 2}},
    "y": {"eps": "0.010", "parents": {"b": "0.1"}},
    "z": {"eps": "0.00005", "parents": {"x": 1, "y": 1}},
}


def test_worked_example_is_exact() -> None:
    bounds = compute_bounds(GRAPH)
    assert bounds["x"] == Fraction("0.003")
    assert bounds["y"] == Fraction("0.011")
    assert bounds["z"] == Fraction("0.01405")


def test_certificate_checker_rejects_optimistic_and_malformed_claims() -> None:
    exact = {k: str(v) for k, v in compute_bounds(GRAPH).items()}
    assert check_certificate(GRAPH, exact) == []
    assert check_certificate(GRAPH, {**exact, "z": "0.014"}) != []
    assert check_certificate(GRAPH, {k: v for k, v in exact.items() if k != "y"}) != []
    negative = {**GRAPH, "x": {"eps": "0.001", "parents": {"a": -2}}}
    assert "invalid graph" in check_certificate(negative, exact)[0]
    cyclic = {**GRAPH, "a": {"eps": 0, "parents": {"z": 1}}}
    assert "cycle" in check_certificate(cyclic, exact)[0]
    dangling = {**GRAPH, "z": {"eps": 0, "parents": {"missing": 1}}}
    assert "dangling" in check_certificate(dangling, exact)[0]
    with pytest.raises(TypeError):
        compute_bounds({"a": {"error": 0.1}})


# --- schemas ----------------------------------------------------------------

def _validator(name: str):  # type: ignore[no-untyped-def]
    jsonschema = pytest.importorskip("jsonschema")
    referencing = pytest.importorskip("referencing")
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(
        schema, registry=registry, format_checker=jsonschema.FormatChecker()
    )


@pytest.mark.parametrize(
    ("schema", "example"),
    [
        ("method.schema.json", "method.example.json"),
        ("evidence.schema.json", "evidence.not_run.example.json"),
        ("reference.schema.json", "reference.example.json"),
        ("find_response.schema.json", "find_response.example.json"),
    ],
)
def test_examples_validate(schema: str, example: str) -> None:
    text = (ROOT / "schemas" / "examples" / example).read_text(encoding="utf-8")
    errors = list(_validator(schema).iter_errors(loads_strict(text)))
    assert errors == [], [e.message for e in errors]


def test_a_pass_without_artifact_is_rejected_by_the_schema() -> None:
    path = ROOT / "schemas" / "examples" / "evidence.pass_without_artifact.invalid.json"
    errors = list(_validator("evidence.schema.json").iter_errors(loads_strict(path.read_text(encoding="utf-8"))))
    assert len(errors) >= 3


def test_method_schema_rejects_inconsistent_records() -> None:
    validator = _validator("method.schema.json")
    base = loads_strict((ROOT / "schemas" / "examples" / "method.example.json").read_text(encoding="utf-8"))
    reviewed_without_locator = json.loads(json.dumps(base))
    reviewed_without_locator["citations"][0]["review"] = "equation_read"
    assert list(validator.iter_errors(reviewed_without_locator))
    executable_without_checker = json.loads(json.dumps(base))
    executable_without_checker["conditions"][0]["checker"] = None
    assert list(validator.iter_errors(executable_without_checker))
    verified_flag = {**base, "verified": True}
    assert list(validator.iter_errors(verified_flag))


# --- regressions from the external source review of 2026-12-10 ---------------


def test_certificate_rejects_float_and_negative_claims() -> None:
    exact = {k: str(v) for k, v in compute_bounds(GRAPH).items()}
    assert check_certificate(GRAPH, exact) == []
    # 0.5 is an exact binary float and far above the required bound; it is still not accepted.
    assert check_certificate(GRAPH, {**exact, "z": 0.5}) == ["z: invalid claimed bound"]
    assert check_certificate(GRAPH, {**exact, "z": "not a number"}) == ["z: invalid claimed bound"]
    assert check_certificate(GRAPH, {**exact, "z": None}) == ["z: invalid claimed bound"]
    assert check_certificate({"r": {"error": "0"}}, {"r": "-1"}) == ["r: invalid claimed bound"]


# --- regressions from the second external review of 2026-12-10 ---------------

INF, NAN = float("inf"), float("nan")


@pytest.mark.parametrize(
    "graph",
    [
        {"a": {"parents": {}}},
        {"a": {"eps": "0"}},
        {"a": {}},
        {"a": 3},
        {"a": {"error": "1/0"}},
        {"a": {"error": "0"}, "b": {"eps": "0", "parents": ["a"]}},
        {"a": {"error": "0", "note": "x"}},
        {"a": {"error": "0"}, "b": {"eps": "0", "parents": {"a": "1/0"}}},
        ["a"],
    ],
)
def test_malformed_graphs_are_controlled_defects(graph: object) -> None:
    defects = check_certificate(graph, {"a": "0", "b": "0"})  # type: ignore[arg-type]
    assert len(defects) == 1 and defects[0].startswith("invalid graph: ")
    with pytest.raises((TypeError, ValueError)):
        compute_bounds(graph)  # type: ignore[arg-type]


def test_claims_that_are_not_a_mapping_are_a_controlled_defect() -> None:
    assert check_certificate({"a": {"error": "0"}}, ["a"]) == ["claims: not a mapping"]  # type: ignore[arg-type]
    assert check_certificate({"a": {"error": "0"}}, {"a": "1/0"}) == ["a: invalid claimed bound"]
