"""Exact bound propagation and the certificate producer (ROADMAP P6, experimental).

The first block is ported unchanged from ``prototypes/test_prototypes.py``
(``check_certificate`` of the prototype is ``check_claims`` here); the rest
tests the producer :func:`ykn.experimental.bounds.make_certificate`.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import pytest

from ykn._core.errors import InvalidCertificate
from ykn.experimental.bounds import check_claims, compute_bounds, make_certificate

# --- bounds (ported from the prototype tests) ----------------------------------------------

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
    assert check_claims(GRAPH, exact) == []
    assert check_claims(GRAPH, {**exact, "z": "0.014"}) != []
    assert check_claims(GRAPH, {k: v for k, v in exact.items() if k != "y"}) != []
    negative = {**GRAPH, "x": {"eps": "0.001", "parents": {"a": -2}}}
    assert "invalid graph" in check_claims(negative, exact)[0]
    cyclic = {**GRAPH, "a": {"eps": 0, "parents": {"z": 1}}}
    assert "cycle" in check_claims(cyclic, exact)[0]
    dangling = {**GRAPH, "z": {"eps": 0, "parents": {"missing": 1}}}
    assert "dangling" in check_claims(dangling, exact)[0]
    with pytest.raises(TypeError):
        compute_bounds({"a": {"error": 0.1}})


# --- regressions from the external source review of 2026-12-10 (ported) ---------------------


def test_certificate_rejects_float_and_negative_claims() -> None:
    exact = {k: str(v) for k, v in compute_bounds(GRAPH).items()}
    assert check_claims(GRAPH, exact) == []
    # 0.5 is an exact binary float and far above the required bound; it is still not accepted.
    assert check_claims(GRAPH, {**exact, "z": 0.5}) == ["z: invalid claimed bound"]
    assert check_claims(GRAPH, {**exact, "z": "not a number"}) == ["z: invalid claimed bound"]
    assert check_claims(GRAPH, {**exact, "z": None}) == ["z: invalid claimed bound"]
    assert check_claims({"r": {"error": "0"}}, {"r": "-1"}) == ["r: invalid claimed bound"]


# --- regressions from the second external review of 2026-12-10 (ported) ---------------------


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
    defects = check_claims(graph, {"a": "0", "b": "0"})  # type: ignore[arg-type]
    assert len(defects) == 1
    assert defects[0].startswith("invalid graph: ")
    with pytest.raises((TypeError, ValueError)):
        compute_bounds(graph)  # type: ignore[arg-type]


def test_claims_that_are_not_a_mapping_are_a_controlled_defect() -> None:
    assert check_claims({"a": {"error": "0"}}, ["a"]) == ["claims: not a mapping"]  # type: ignore[arg-type]
    assert check_claims({"a": {"error": "0"}}, {"a": "1/0"}) == ["a: invalid claimed bound"]


# --- new in P6.2 ------------------------------------------------------------------------------


@pytest.mark.parametrize("literal", ["1e999999999", "1" * 101, " 1", "1_000", "0x10", "inf"])
def test_huge_exponents_and_odd_literals_are_rejected_before_arithmetic(literal: str) -> None:
    with pytest.raises(ValueError, match="not a decimal or rational string"):
        compute_bounds({"a": {"error": literal}})


def _node(name: str, eps: object, parents: dict[str, object]) -> dict[str, Any]:
    return {
        "id": name,
        "role": "operation",
        "unit": "m",
        "norm": "abs",
        "method": {"method_id": f"example.bounds.{name}", "revision": None},
        "inputs": sorted(parents),
        "eps": {"value": eps, "evidence": []},
        "lipschitz": {
            p: {"value": v, "unit": {"output": "m", "input": "m"}, "evidence": []}
            for p, v in parents.items()
        },
        "branches": {"status": "none", "evidence": []},
    }


def _root(name: str, error: object) -> dict[str, Any]:
    return {
        "id": name,
        "role": "input",
        "unit": "m",
        "norm": "abs",
        "error": {"value": error, "evidence": []},
    }


def _spec(nodes: list[dict[str, Any]], arithmetic: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "target": {"claim_id": "example.bounds.t#q", "node": nodes[-1]["id"]},
        "norm": "abs",
        "arithmetic": arithmetic or {"mode": "rational"},
        "domain": {},
        "nodes": nodes,
        "evidence": [],
    }


def test_producer_writes_exact_bounds_in_rational_mode_and_rounds_up_in_outward_mode() -> None:
    nodes = [_root("a", "1/3"), _node("x", "0", {"a": "1"})]
    assert make_certificate(_spec(nodes))["bounds"] == {"a": "1/3", "x": "1/3"}
    outward = make_certificate(_spec(nodes, {"mode": "outward", "decimal_places": 3}))
    assert outward["bounds"] == {"a": "0.334", "x": "0.334"}
    exact = make_certificate(_spec([_root("a", "0.25")], {"mode": "outward", "decimal_places": 0}))
    assert exact["bounds"] == {"a": "1"}


def test_producer_never_turns_an_unknown_or_unbounded_value_into_a_finite_bound() -> None:
    nodes = [
        _root("a", None),
        _root("b", "unbounded"),
        _node("x", "0", {"a": 1}),
        _node("y", "0", {"b": 1}),
    ]
    nodes.append(_node("z", "0", {"y": 0}))
    bounds = make_certificate(_spec(nodes))["bounds"]
    assert bounds == {"a": None, "b": "unbounded", "x": None, "y": "unbounded", "z": None}


def test_producer_records_both_proofs_as_pending_by_default() -> None:
    cert = make_certificate(_spec([_root("a", "0")]))
    assert cert["proof"] == {
        "recurrence": {"status": "pending", "evidence": []},
        "checker": {"status": "pending", "evidence": []},
    }
    assert cert["estimate_kind"] == "deterministic_certified"
    assert cert["combination"] == "worst_case_sum"


@pytest.mark.parametrize(
    ("nodes", "code"),
    [
        ([_root("a", 0.5)], "SE6006"),
        ([_root("a", "-1")], "SE6007"),
        ([_root("a", -1)], "SE6007"),
        ([_root("a", "1e-3")], "SE6001"),
        ([_root("a", True)], "SE6001"),
        ([_node("x", "0", {"y": 1}), _node("y", "0", {"x": 1})], "SE6009"),
        ([_node("x", "0", {"missing": 1})], "SE6008"),
        ([_root("a", "0"), _root("a", "0")], "SE6001"),
    ],
)
def test_producer_refuses_input_it_cannot_compute(nodes: list[dict[str, Any]], code: str) -> None:
    with pytest.raises(InvalidCertificate) as info:
        make_certificate(_spec(nodes))
    assert info.value.code == code


def test_producer_refuses_an_input_without_a_lipschitz_edge() -> None:
    node = _node("x", "0", {"a": 1})
    node["inputs"] = ["a", "b"]
    with pytest.raises(InvalidCertificate) as info:
        make_certificate(_spec([_root("a", "0"), _root("b", "0"), node]))
    assert info.value.code == "SE6008"
