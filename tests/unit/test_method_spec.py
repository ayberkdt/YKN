"""The ``MethodSpec`` record and its hand-written validator (ROADMAP P2.1).

The central test runs ``schemas/method.schema.json`` (with ``jsonschema``) and
:func:`ykn.contracts.schema_problems` over the same example set and requires
the same verdict on every example. The places where the hand-written validator
is deliberately stricter are tested separately, as are the cross-field rules
that the schema cannot express.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn._core.errors import SchemaError
from ykn.contracts import (
    METHOD_FIELDS,
    REQUIRED_FIELDS,
    MethodSpec,
    cross_field_problems,
    schema_problems,
    validate_method,
)
from ykn.contracts.spec import schema_version_for

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = loads_strict((ROOT / "schemas/examples/method.example.json").read_text(encoding="utf-8"))

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _validator() -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas/method.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


VALIDATOR = _validator()

Mutation = Callable[[dict[str, Any]], object]


def _set(path: str, value: object) -> Mutation:
    def apply(doc: dict[str, Any]) -> object:
        *parents, last = path.split(".")
        target: Any = doc
        for part in parents:
            target = target[int(part)] if part.isdigit() else target[part]
        if last.isdigit():
            target[int(last)] = value
        else:
            target[last] = value
        return doc

    return apply


def _drop(path: str) -> Mutation:
    def apply(doc: dict[str, Any]) -> object:
        *parents, last = path.split(".")
        target: Any = doc
        for part in parents:
            target = target[int(part)] if part.isdigit() else target[part]
        del target[int(last) if last.isdigit() else last]
        return doc

    return apply


def _replace(value: object) -> Mutation:
    return lambda doc: value


def _nested(depth: int) -> dict[str, Any]:
    node: dict[str, Any] = {"kind": "formal_proof"}
    for _ in range(depth):
        node = {"all_of": [node]}
    return node


def _scoped(scope: object, version: str = "1.3") -> Mutation:
    """A contract whose first claim says for which cases it holds (ADR-0041)."""

    def apply(doc: dict[str, Any]) -> object:
        doc["schema_version"] = version
        doc["required_claims"][0]["scope"] = scope
        return doc

    return apply


# (name, mutation); each example is judged by both validators.
CASES: list[tuple[str, Mutation]] = [
    ("example as is", lambda d: d),
    ("not an object", _replace([])),
    ("a string", _replace("method")),
    ("empty object", _replace({})),
    *[(f"missing {f}", _drop(f)) for f in REQUIRED_FIELDS],
    ("no summary", _drop("summary")),
    ("no capabilities", _drop("capabilities")),
    ("no limitations", _drop("limitations")),
    ("extension field", _set("x_vendor", {"anything": [1, "two"]})),
    ("unknown field", _set("verified", True)),
    ("bad extension name", _set("x_Vendor", 1)),
    ("schema version 2.0", _set("schema_version", "2.0")),
    ("method id one part", _set("method_id", "linear")),
    ("method id upper case", _set("method_id", "Example.uq.linear")),
    ("method id seven parts", _set("method_id", "a.b.c.d.e.f.g")),
    ("method id six parts", _set("method_id", "a.b.c.d.e.f")),
    ("method id not a string", _set("method_id", 3)),
    ("revision zero", _set("revision", 0)),
    ("revision string", _set("revision", "1")),
    ("revision bool", _set("revision", True)),
    ("revision large", _set("revision", 10**6)),
    ("operation bad", _set("operation", "uq")),
    ("summary empty", _set("summary", "")),
    ("summary 200", _set("summary", "s" * 200)),
    ("summary 201", _set("summary", "s" * 201)),
    ("implementations empty", _set("implementations", [])),
    ("implementation extra field", _set("implementations.0.extra", 1)),
    ("implementation missing backend", _drop("implementations.0.backend")),
    ("implementation bad symbol", _set("implementations.0.symbol", "pkg..f")),
    ("implementation digest ok", _set("implementations.0.source_digest", "sha256:" + "a" * 64)),
    ("implementation digest bad", _set("implementations.0.source_digest", "sha256:" + "A" * 64)),
    ("implementation backend empty", _set("implementations.0.backend", "")),
    ("33 implementations", _set("implementations", [EXAMPLE["implementations"][0]] * 33)),
    ("citation reviewed without locator", _set("citations.0.review", "equation_read")),
    (
        "citation with locator reviewed",
        lambda d: d["citations"][0].update({"locator": "eq. (13)", "review": "equation_read"}) or d,
    ),
    ("citation locator empty", _set("citations.0.locator", "")),
    ("citation bad reference", _set("citations.0.reference_id", "REF-lower")),
    ("citation bad relation", _set("citations.0.relation", "cites")),
    ("citation independence", _set("citations.0.reviewer_independence", "independent")),
    ("citation independence bad", _set("citations.0.reviewer_independence", "peer")),
    ("citation missing relation", _drop("citations.0.relation")),
    ("citation note long", _set("citations.0.note", "n" * 501)),
    ("citation equation null", _set("citations.0.equation_id", None)),
    ("inputs empty", _set("inputs", [])),
    ("outputs empty", _set("outputs", [])),
    ("port bad name", _set("inputs.0.name", "Jacobian")),
    ("port missing shape", _drop("inputs.0.shape")),
    ("port shape bool", _set("inputs.0.shape", [True])),
    ("port shape nested", _set("inputs.0.shape", [["n"]])),
    ("port shape 9 axes", _set("inputs.0.shape", ["n"] * 9)),
    ("port shape scalar", _set("inputs.0.shape", [])),
    ("port mutated string", _set("inputs.0.mutated", "no")),
    ("port frame", _set("inputs.0.frame", "ecef")),
    ("port dtype", _set("inputs.0.dtype", "float64")),
    ("port extra", _set("inputs.0.extra", None)),
    ("port bad semantic", _set("inputs.0.semantic", "Covariance")),
    ("conditions empty", _set("conditions", [])),
    ("executable without checker", _set("conditions.0.checker", None)),
    ("executable with A id", _set("conditions.0.id", "A.shape_compatible")),
    ("analytic with C id", _set("conditions.2.id", "C.finite_second_moments")),
    ("analytic with checker", _set("conditions.2.checker", "shape.compatible")),
    ("condition bad kind", _set("conditions.0.kind", "symbolic")),
    ("condition empty description", _set("conditions.0.description", "")),
    ("checker one part", _set("conditions.0.checker", "shape")),
    ("capabilities empty", _set("capabilities", {})),
    ("capability float", _set("capabilities.tolerance", 0.5)),
    ("capability null", _set("capabilities.tolerance", None)),
    ("capability list", _set("capabilities.backends", ["numpy"])),
    ("capability int", _set("capabilities.max_dimension", 64)),
    ("33 capabilities", _set("capabilities", {f"c{i}": True for i in range(33)})),
    ("limitation empty", _set("limitations", [""])),
    ("limitations none", _set("limitations", [])),
    ("claims empty", _set("required_claims", [])),
    ("claim bad id", _set("required_claims.0.claim_id", "example.uq.linear_covariance")),
    ("claim missing requirement", _drop("required_claims.0.requirement")),
    ("requirement kind", _set("required_claims.0.requirement", {"kind": "formal_proof"})),
    ("requirement bad kind", _set("required_claims.0.requirement", {"kind": "vibes"})),
    ("requirement empty all_of", _set("required_claims.0.requirement", {"all_of": []})),
    ("requirement empty object", _set("required_claims.0.requirement", {})),
    (
        "requirement two forms",
        _set(
            "required_claims.0.requirement",
            {"kind": "formal_proof", "all_of": [{"kind": "formal_proof"}]},
        ),
    ),
    ("requirement typo", _set("required_claims.0.requirement", {"kind": "code_test", "x": 1})),
    ("requirement list", _set("required_claims.0.requirement", [{"kind": "formal_proof"}])),
    (
        "requirement 17 items",
        _set("required_claims.0.requirement", {"any_of": [{"kind": "formal_proof"}] * 17}),
    ),
    ("requirement nested 32", _set("required_claims.0.requirement", _nested(31))),
    ("claim with a scope", _scoped({"x": {"points": [1, 2]}})),
    ("claim with a scope in 1.2", _scoped({"x": {"points": [1, 2]}}, "1.2")),
    ("claim with a scope in 1.0", _scoped({"x": {"points": [1, 2]}}, "1.0")),
    ("claim with an empty scope", _scoped({})),
    ("claim with a decimal", _scoped({"x": {"points": ["0.5", 0.25]}})),
    ("claim with a decimal range", _scoped({"x": {"interval": ["0.5", 1.5]}})),
    ("claim with a unit", _scoped({"x": {"quantity": {"interval": [0.5, 2], "unit": "m"}}})),
    ("claim with a bad unit", _scoped({"x": {"quantity": {"interval": [0, 2], "unit": "m s"}}})),
    ("claim with a range of text", _scoped({"x": {"interval": ["low", "high"]}})),
    ("claim with a scope in a list", _scoped([{"x": {"points": [1]}}])),
    ("claim with two kinds", _scoped({"x": {"points": [1], "set": [1]}})),
    ("claim with no kind", _scoped({"x": {}})),
    ("claim with an unknown kind", _scoped({"x": {"values": [1]}})),
    ("claim with nothing listed", _scoped({"x": {"points": []}})),
    ("claim with a truth value", _scoped({"x": {"points": [True]}})),
    ("claim with versions", _scoped({"x": {"version_range": ["1.2", None]}})),
    ("claim with bad versions", _scoped({"x": {"version_range": ["1.2rc1", None]}})),
    ("claim with any", _scoped({"x": {"any": True}})),
    ("claim with a name of 80", _scoped({"x" * 80: {"any": True}})),
    ("claim with a name of 81", _scoped({"x" * 81: {"any": True}})),
    ("claim with no name", _scoped({"": {"any": True}})),
    ("claim with 32 dimensions", _scoped({f"d{i}": {"any": True} for i in range(32)})),
    ("claim with 33 dimensions", _scoped({f"d{i}": {"any": True} for i in range(33)})),
    ("claim with a set of 256", _scoped({"x": {"set": list(range(256))}})),
    ("claim with a set of 257", _scoped({"x": {"set": list(range(257))}})),
    ("claim with 4096 points", _scoped({"x": {"points": list(range(4096))}})),
    ("claim with 4097 points", _scoped({"x": {"points": list(range(4097))}})),
    ("lifecycle stable", _set("lifecycle", "stable")),
    ("lifecycle bad", _set("lifecycle", "retired")),
]


@pytest.mark.parametrize(("name", "mutate"), CASES, ids=[c[0] for c in CASES])
def test_schema_and_validator_agree(name: str, mutate: Mutation) -> None:
    document = mutate(copy.deepcopy(EXAMPLE))
    schema_ok = not list(VALIDATOR.iter_errors(document))
    problems = schema_problems(document)
    assert schema_ok == (problems == []), (name, [str(p) for p in problems])


def test_the_example_set_covers_both_verdicts() -> None:
    verdicts = [not list(VALIDATOR.iter_errors(m(copy.deepcopy(EXAMPLE)))) for _, m in CASES]
    assert verdicts.count(True) >= 20
    assert verdicts.count(False) >= 40


@pytest.mark.parametrize(
    ("name", "mutate"),
    [
        ("trailing newline in a pattern", _set("method_id", "example.uq.linear\n")),
        ("integer as a float", _set("revision", 1.0)),
        ("shape axis as a float", _set("inputs.0.shape", ["n", 2.0])),
        ("requirement deeper than 32", _set("required_claims.0.requirement", _nested(33))),
    ],
)
def test_documented_stricter_places(name: str, mutate: Mutation) -> None:
    document = mutate(copy.deepcopy(EXAMPLE))
    assert not list(VALIDATOR.iter_errors(document)), name  # the schema accepts it ...
    assert schema_problems(document), name  # ... the validator does not


def _two_conditions_same_id(doc: dict[str, Any]) -> object:
    doc["conditions"][1]["id"] = "C.shape_compatible"
    return doc


def _citation_conflict(doc: dict[str, Any]) -> object:
    doc["citations"].append({**doc["citations"][0], "relation": "approximates"})
    return doc


def _citation_duplicate(doc: dict[str, Any]) -> object:
    doc["citations"].append(dict(doc["citations"][0]))
    return doc


@pytest.mark.parametrize(
    ("name", "mutate", "fragment"),
    [
        (
            "claim of another method",
            _set("required_claims.0.claim_id", "example.uq.other#linear_identity"),
            "belong",
        ),
        (
            "duplicate claim id",
            _set("required_claims.1.claim_id", "example.uq.linear_covariance#linear_identity"),
            "duplicate",
        ),
        ("duplicate condition id", _two_conditions_same_id, "duplicate"),
        ("duplicate input name", _set("inputs.1.name", "jacobian"), "duplicate"),
        (
            "duplicate implementation",
            lambda d: (
                d["implementations"].append({**d["implementations"][0], "backend": "jax"}) or d
            ),
            "duplicate",
        ),
        ("conflicting citation", _citation_conflict, "SE2002"),
        ("identical citation twice", _citation_duplicate, "duplicate link"),
    ],
)
def test_cross_field_rules(name: str, mutate: Mutation, fragment: str) -> None:
    document = mutate(copy.deepcopy(EXAMPLE))
    assert not list(VALIDATOR.iter_errors(document)), name
    assert schema_problems(document) == []
    problems = cross_field_problems(document)
    assert problems, name
    assert any(fragment in p.message for p in problems), [str(p) for p in problems]
    assert validate_method(document)
    with pytest.raises(SchemaError) as caught:
        MethodSpec.from_dict(document)
    assert caught.value.code == "SE1001"


def test_missing_fields_are_flagged_as_missing() -> None:
    document = {k: v for k, v in EXAMPLE.items() if k not in {"conditions", "required_claims"}}
    missing = sorted(p.path for p in validate_method(document) if p.missing)
    assert missing == ["$.conditions", "$.required_claims"]


def _without_null_options(document: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(document)
    for key in ("inputs", "outputs", "citations"):
        for item in out[key]:
            for name in ("unit", "frame", "dtype", "equation_id"):
                if item.get(name, "") is None:
                    del item[name]
    return out


def test_round_trip_and_accessors() -> None:
    spec = MethodSpec.from_dict(EXAMPLE)
    assert spec.to_dict() == _without_null_options(EXAMPLE)
    assert MethodSpec.from_dict(spec.to_dict()) == spec
    assert spec.capability("deterministic") is True
    assert spec.capability("positive_weights") is None
    assert spec.condition("A.finite_second_moments").checker is None  # type: ignore[union-attr]
    assert spec.condition("C.missing") is None
    assert [c.executable for c in spec.conditions] == [True, True, False]
    assert set(EXAMPLE) <= set(METHOD_FIELDS)


def test_a_contract_keeps_where_its_claims_hold() -> None:
    """Numbers come back the way a record writes them, and the version says that they are there."""
    document = _scoped({"e": {"points": [0.5, 1.0, "0.250"]}, "n": {"set": [1, 0.1]}})(
        copy.deepcopy(EXAMPLE)
    )
    first, second = MethodSpec.from_dict(document).required_claims[:2]
    assert first.to_dict()["scope"] == {
        "e": {"points": ["0.5", 1, "0.25"]},
        "n": {"points": [1, "0.1"]},
    }
    assert (second.scope, "scope" in second.to_dict()) == (None, False)
    again = MethodSpec.from_dict(document).to_dict()
    assert MethodSpec.from_dict(again).to_dict() == again
    assert schema_version_for([], document["required_claims"]) == "1.3"
    old = {**document, "schema_version": "1.2"}
    (problem,) = schema_problems(old)
    assert str(problem) == "$.schema_version: claims that state a scope need '1.3' (ADR-0041)"


def test_extensions_are_kept_but_frozen() -> None:
    spec = MethodSpec.from_dict({**EXAMPLE, "x_vendor": {"a": [1]}})
    assert spec.to_dict()["x_vendor"] == {"a": [1]}
    with pytest.raises(TypeError):
        spec.extensions["x_vendor"] = 1  # type: ignore[index]


def test_from_dict_reports_at_most_ten_problems() -> None:
    document = copy.deepcopy(EXAMPLE)
    document["inputs"] = [{"name": f"Bad{i}", "semantic": "x", "shape": []} for i in range(20)]
    with pytest.raises(SchemaError, match=r"and 10 more"):
        MethodSpec.from_dict(document)
