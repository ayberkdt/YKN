"""Quantitative condition constraints (ADR-0013).

The contract field and its schema version, the exact one-variable interval
decision, the solver hand-off, and (when the optional ``z3-solver`` is
installed) the z3 adapter. Expected answers are worked out by hand in the
comments, not taken from the code under test.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn.adapters import solver as solver_module
from ykn.adapters.solver import z3_solver
from ykn.catalog.constraints import Atom, check, check_conditions, collect
from ykn.contracts.spec import (
    CONSTRAINT_SCHEMA_VERSION,
    SCHEMA_VERSION,
    VARIABLE_SCHEMA_VERSION,
    Condition,
    Constraint,
    MethodSpec,
    Variable,
    validate_method,
)

ROOT = Path(__file__).resolve().parents[2]


def example() -> dict[str, Any]:
    document: dict[str, Any] = loads_strict(
        (ROOT / "schemas" / "examples" / "method.example.json").read_text(encoding="utf-8")
    )
    return document


def k(terms: dict[str, float], op: str, value: float) -> dict[str, Any]:
    return {"terms": terms, "op": op, "value": value}


def with_constraints(*constraints: dict[str, Any], version: str = "1.1") -> dict[str, Any]:
    document = example()
    document["schema_version"] = version
    document["conditions"][2]["constraints"] = list(constraints)
    return document


def with_variables(variables: Any, version: str = "1.2") -> dict[str, Any]:
    document = with_constraints(k({"n": 1}, ">=", 30), version=version)
    document["conditions"][2]["variables"] = variables
    return document


SAMPLES = {"n": {"quantity": "stats.sample_size", "unit": "1", "domain": "integer"}}


def atoms(*items: tuple[str, dict[str, float], str, float]) -> list[Atom]:
    return [Atom(cid, Constraint.from_dict(k(t, op, v))) for cid, t, op, v in items]


# --- the contract field ------------------------------------------------------------------


def test_a_contract_with_constraints_round_trips_as_1_1() -> None:
    document = with_constraints(k({"n": 1}, ">=", 30), k({"a": 2, "b": -1}, "<=", 0.5))
    spec = MethodSpec.from_dict(document)
    assert spec.schema_version == CONSTRAINT_SCHEMA_VERSION
    record = spec.to_dict()
    assert record["schema_version"] == "1.1"
    assert record["conditions"] == document["conditions"]
    assert MethodSpec.from_dict(record).to_dict() == record
    condition = spec.condition("A.finite_second_moments")
    assert condition is not None
    assert [str(c) for c in condition.constraints] == ["n >= 30", "2*a - b <= 0.5"]


def test_a_contract_without_constraints_is_unchanged() -> None:
    document = example()
    spec = MethodSpec.from_dict(document)
    assert spec.schema_version == SCHEMA_VERSION
    record = spec.to_dict()
    assert record["schema_version"] == "1.0"
    assert record["conditions"] == document["conditions"]
    assert "constraints" not in spec.to_dict()["conditions"][0]


def test_constraints_need_schema_version_1_1() -> None:
    problems = validate_method(with_constraints(k({"n": 1}, ">=", 30), version="1.0"))
    assert [p.path for p in problems] == ["$.schema_version"]
    assert "ADR-0013" in problems[0].message
    assert validate_method({**example(), "schema_version": "2.0"})[0].path == "$.schema_version"


def test_declared_variables_round_trip_as_1_2() -> None:
    document = with_variables(SAMPLES)
    spec = MethodSpec.from_dict(document)
    assert spec.schema_version == VARIABLE_SCHEMA_VERSION
    condition = spec.condition("A.finite_second_moments")
    assert condition is not None
    assert condition.variables == (("n", Variable("stats.sample_size", "1", "integer")),)
    record = spec.to_dict()
    assert record["conditions"] == document["conditions"]
    assert MethodSpec.from_dict(record).to_dict() == record


def test_declared_variables_need_schema_version_1_2() -> None:
    problems = validate_method(with_variables(SAMPLES, version="1.1"))
    assert [p.path for p in problems] == ["$.schema_version"]
    assert "ADR-0014" in problems[0].message


@pytest.mark.parametrize(
    ("variables", "path"),
    [
        ({"m": {"quantity": "stats.sample_size"}}, "variables.m"),  # used by no constraint
        ({"n": {"quantity": "Samples"}}, "variables.n.quantity"),
        ({"n": {"quantity": "stats.sample_size", "domain": "complex"}}, "variables.n.domain"),
        ({"n": {"unit": "1"}}, "variables.n"),  # the quantity is required
        ({}, "variables"),
        ({"n": {"quantity": "stats.n", "base": 2}}, "variables.n"),
    ],
)
def test_bad_variables(variables: Any, path: str) -> None:
    problems = validate_method(with_variables(variables))
    assert problems, variables
    assert any(p.path.endswith(path) for p in problems), problems


@pytest.mark.parametrize(
    ("constraint", "path"),
    [
        (k({"n": 0}, ">=", 1), "terms.n"),  # a zero coefficient says nothing
        (k({"n": True}, ">=", 1), "terms.n"),  # a bool is not a number
        (k({"N": 1}, ">=", 1), "terms"),
        (k({}, ">=", 1), "terms"),
        (k({"n": 1}, "!=", 1), "op"),  # disequality is not a convex set
        (k({"n": 1}, ">=", float("inf")), "value"),
        ({"terms": {"n": 1}, "op": ">="}, "constraints[0]"),
    ],
)
def test_bad_constraints(constraint: dict[str, Any], path: str) -> None:
    problems = validate_method(with_constraints(constraint))
    assert problems, constraint
    assert all(p.path.startswith("$.conditions[2].constraints[0]") for p in problems)
    assert any(p.path.endswith(path) for p in problems)


def test_the_json_schema_agrees() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    referencing = pytest.importorskip("referencing")
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        resource = referencing.Resource.from_contents(schema)
        resources += [(path.name, resource), (schema["$id"], resource)]
    schema = json.loads((ROOT / "schemas" / "method.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(
        schema, registry=referencing.Registry().with_resources(resources)
    )
    cases = [
        with_constraints(k({"n": 1}, ">=", 30)),
        with_constraints(k({"n": 1}, ">=", 30), version="1.0"),
        with_constraints(k({"n": 0}, ">=", 30)),
        with_constraints(k({"n": 1}, "!=", 30)),
        {**example(), "schema_version": "1.1"},
        example(),
        with_variables(SAMPLES),
        with_variables(SAMPLES, version="1.1"),
        with_variables({"n": {"quantity": "Samples"}}),
        with_variables({"n": {"quantity": "stats.n", "domain": "complex"}}),
        {**example(), "schema_version": "1.2"},
    ]
    for document in cases:
        assert validator.is_valid(document) == (validate_method(document) == []), document


# --- deciding ----------------------------------------------------------------------------


def test_no_constraints() -> None:
    assert check([])["status"] == "none"


@pytest.mark.parametrize(
    ("items", "status"),
    [
        ([("A.big", {"n": 1}, ">=", 30), ("A.small", {"n": 1}, "<=", 10)], "unsat"),
        ([("A.big", {"n": 1}, ">=", 30), ("A.small", {"n": 1}, "<=", 30)], "sat"),  # n = 30
        ([("A.big", {"n": 1}, ">", 30), ("A.small", {"n": 1}, "<=", 30)], "unsat"),
        ([("A.big", {"n": -1}, "<=", -30), ("A.small", {"n": 1}, "<", 10)], "unsat"),  # n >= 30
        ([("A.big", {"n": 2}, ">=", 60), ("A.small", {"n": 1}, "<", 30)], "unsat"),
        ([("A.one", {"n": 1}, "==", 1), ("A.two", {"n": 1}, "==", 2)], "unsat"),
        ([("A.big", {"n": 1}, ">=", 30), ("A.small", {"m": 1}, "<=", 10)], "sat"),
        ([("A.tenth", {"x": 10}, "<=", 1), ("A.over", {"x": 1}, ">", 0.1)], "unsat"),  # exact
    ],
)
def test_one_variable_constraints_are_decided_exactly(
    items: list[tuple[str, dict[str, float], str, float]], status: str
) -> None:
    found = check(atoms(*items))
    assert found["status"] == status
    assert found["decided_by"] == "intervals"
    if status == "unsat":
        assert {c["condition_id"] for c in found["conflict"]} == {items[0][0], items[1][0]}


def test_the_conflict_is_the_tightest_pair() -> None:
    found = check(
        atoms(
            ("A.loose", {"n": 1}, ">=", 5),
            ("A.big", {"n": 1}, ">=", 30),
            ("A.small", {"n": 1}, "<=", 10),
        )
    )
    assert [c["condition_id"] for c in found["conflict"]] == ["A.big", "A.small"]
    assert [c["constraint"] for c in found["conflict"]] == ["n >= 30", "n <= 10"]


def test_several_variables_without_a_solver_are_unknown() -> None:
    found = check(atoms(("A.sum", {"a": 1, "b": 1}, "<=", 1), ("A.a", {"a": 1}, ">=", 1)))
    assert found["status"] == "unknown"
    assert "ykn[solver]" in found["note"]
    # a one-variable conflict is still found next to them
    found = check(
        atoms(
            ("A.sum", {"a": 1, "b": 1}, "<=", 1),
            ("A.a", {"a": 1}, ">=", 1),
            ("A.b", {"a": 1}, "<", 1),
        )
    )
    assert found["status"] == "unsat"


def test_the_solver_answers_for_several_variables() -> None:
    seen: list[int] = []

    def fake(items: Any) -> tuple[str, list[int]]:
        seen.append(len(items))
        return "unsat", [1, 0, 7]

    found = check(atoms(("A.sum", {"a": 1, "b": 1}, "<=", 1), ("A.a", {"a": 1}, ">=", 2)), fake)
    assert seen == [2]
    assert found["decided_by"] == "z3"
    assert [c["condition_id"] for c in found["conflict"]] == ["A.sum", "A.a"]  # 7 dropped
    found = check(atoms(("A.sum", {"a": 1, "b": 1}, "<=", 1)), lambda _: ("maybe", [0]))
    assert (found["status"], found["conflict"]) == ("unknown", [])


def test_collect_takes_each_condition_once() -> None:
    from ykn._core.enums import ConditionKind

    big = Condition(
        "A.big", ConditionKind.ANALYTIC, "n large", None, (Constraint((("n", 1),), ">=", 30),)
    )
    assert len(collect([big, big])) == 1
    # one id, two definitions: both count, the conflict is found (F0.2)
    small = Condition(
        "A.big", ConditionKind.ANALYTIC, "n small", None, (Constraint((("n", 1),), "<=", 10),)
    )
    assert len(collect([big, small])) == 2
    assert check_conditions([big, small])["status"] == "unsat"


def test_identity_comes_from_the_declared_quantity() -> None:
    from ykn._core.enums import ConditionKind

    def one(cid: str, name: str, op: str, value: int, variable: Variable | None) -> Condition:
        declared = ((name, variable),) if variable else ()
        return Condition(
            cid,
            ConditionKind.ANALYTIC,
            cid,
            None,
            (Constraint(((name, 1),), op, value),),
            declared,
        )

    size = Variable("stats.sample_size")
    dim = Variable("uq.dimension")
    # two names, one quantity: one variable
    assert (
        check_conditions([one("A.a", "n", ">=", 30, size), one("A.b", "k", "<=", 10, size)])[
            "status"
        ]
        == "unsat"
    )
    # one name, two quantities: two variables
    assert (
        check_conditions([one("A.a", "n", ">=", 30, size), one("A.b", "n", "<=", 10, dim)])[
            "status"
        ]
        == "sat"
    )
    # one name, undeclared, two conditions: possible only
    found = check_conditions([one("A.a", "n", ">=", 30, None), one("A.b", "n", "<=", 10, None)])
    assert (found["status"], len(found["possible_conflict"])) == ("unknown", 2)
    # half declared: the bare n may be the declared quantity, so the conflict is possible
    found = check_conditions([one("A.a", "n", ">=", 30, size), one("A.b", "n", "<=", 10, None)])
    assert (found["status"], len(found["possible_conflict"])) == ("unknown", 2)
    assert found["shared_names"] == {"n": ["A.a", "A.b"]}
    # undeclared names that cannot conflict stay sat
    found = check_conditions([one("A.a", "n", ">=", 3, None), one("A.b", "n", "<=", 10, None)])
    assert (found["status"], found["possible_conflict"]) == ("sat", [])


@pytest.mark.parametrize(
    ("low", "high", "status"),
    [
        ((">", 3), ("<", 4), "unsat"),  # sat over the reals
        ((">=", 3.5), ("<=", 3.9), "unsat"),
        ((">=", 3.5), ("<=", 4), "sat"),  # 4
        (("==", 2.5), (">=", 0), "unsat"),
        ((">", -1), ("<", 1), "sat"),  # 0
    ],
)
def test_integer_variables_are_decided_over_the_integers(
    low: tuple[str, float], high: tuple[str, float], status: str
) -> None:
    whole = frozenset({"c"})
    items = [
        Atom("A.low", Constraint((("c", 1),), *low), whole),
        Atom("A.high", Constraint((("c", 1),), *high), whole),
    ]
    assert check(items)["status"] == status
    real = [Atom(a.condition_id, a.constraint) for a in items]
    if status == "unsat" and low == (">", 3):
        assert check(real)["status"] == "sat"


def test_without_z3_there_is_no_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(solver_module.importlib.util, "find_spec", lambda _: None)
    assert z3_solver() is None


# --- z3 (only where the optional extra is installed) -------------------------------------


def test_z3_finds_a_conflict_over_several_variables() -> None:
    pytest.importorskip("z3")
    solve = z3_solver()
    assert solve is not None
    # a + b <= 1 with a >= 1 and b >= 1 forces a + b >= 2: no real solution.
    items = atoms(
        ("A.sum", {"a": 1, "b": 1}, "<=", 1),
        ("A.a", {"a": 1}, ">=", 1),
        ("A.b", {"b": 1}, ">=", 1),
        ("A.other", {"c": 1}, ">=", 0),
    )
    found = check(items, solve)
    assert found["status"] == "unsat"
    assert found["decided_by"] == "z3"
    assert {c["condition_id"] for c in found["conflict"]} == {"A.sum", "A.a", "A.b"}
    # with b >= 0 instead, a = 1, b = 0 satisfies all.
    relaxed = copy.copy(items)
    relaxed[2] = atoms(("A.b", {"b": 1}, ">=", 0))[0]
    assert check(relaxed, solve)["status"] == "sat"


def test_z3_uses_exact_rationals() -> None:
    pytest.importorskip("z3")
    solve = z3_solver()
    assert solve is not None
    # The double 0.1 is Fraction(3602879701896397, 2**55), slightly above 1/10, and
    # z3 gets that exact value. x > it gives 10*x > 1, so with y >= 0 the first
    # constraint 10*x + y <= 1 cannot hold. A float solver could call this sat.
    found = check(
        atoms(
            ("A.p", {"x": 10, "y": 1}, "<=", 1),
            ("A.y", {"y": 1}, ">=", 0),
            ("A.x", {"x": 1}, ">", 0.1),
        ),
        solve,
    )
    assert found["status"] == "unsat"
