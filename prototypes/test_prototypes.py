"""Tests of the executable specification. Run from the repository root:

    python -m pytest prototypes -q
"""

from __future__ import annotations

import inspect
import json
from fractions import Fraction
from pathlib import Path

import pytest
from bounds import check_certificate, compute_bounds
from canon import canonical_bytes, digest, evidence_id, loads_strict
from claims import claim_status
from logic3 import Check, all_of, any_of, match_status
from scan import scan_source
from scimeta_shim import infrastructure, metadata_of, scientific_method, source
from scope import applicability, contains

ROOT = Path(__file__).resolve().parent.parent
P, F, U, NA = Check.PASS, Check.FAIL, Check.UNKNOWN, Check.NOT_APPLICABLE


# --- decorators -------------------------------------------------------------

def test_decorators_return_the_same_callable_and_keep_the_signature() -> None:
    def kernel(jacobian: object, covariance: object, *, check: bool = True) -> object:
        return jacobian

    before = inspect.signature(kernel)
    decorated = scientific_method("example.uq.linear_covariance", operation="uq.covariance.propagate")(
        source("REF-JCGM-100-2008", where=None)(kernel)
    )
    assert decorated is kernel
    assert inspect.signature(decorated) == before
    meta = metadata_of(kernel)
    assert meta is not None and meta["method"]["method_id"] == "example.uq.linear_covariance"


def test_source_order_does_not_change_metadata_and_duplicates_are_idempotent() -> None:
    def a() -> None: ...
    def b() -> None: ...

    one = source("REF-A", where="eq. 1", review="equation_read")
    two = source("REF-B", where="sec. 2")
    one(two(a))
    two(one(one(b)))
    assert metadata_of(a) == metadata_of(b)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"reference_id": " ", "where": "eq. 1"},
        {"reference_id": "REF-A", "where": ""},
        {"reference_id": "REF-A", "where": "eq. 1", "review": "read"},
        {"reference_id": "REF-A", "where": "eq. 1", "relation": "proves"},
        {"reference_id": "REF-A", "where": None, "review": "equation_read"},
    ],
)
def test_invalid_links_are_rejected(kwargs: dict[str, object]) -> None:
    reference_id = kwargs.pop("reference_id")
    with pytest.raises(ValueError):
        source(reference_id, **kwargs)  # type: ignore[arg-type]


def test_conflicts_are_errors() -> None:
    def f() -> None: ...

    source("REF-A", where="eq. 1", review="pending")(f)
    with pytest.raises(ValueError, match="conflicting"):
        source("REF-A", where="eq. 1", review="equation_read")(f)
    scientific_method("example.a.b", operation="x.y")(f)
    with pytest.raises(ValueError, match="exactly one"):
        scientific_method("example.a.c", operation="x.y")(f)
    with pytest.raises(ValueError):
        infrastructure("serializes metadata")(f)


def test_objects_without_attribute_storage_get_a_clear_error() -> None:
    with pytest.raises(TypeError, match="sidecar manifest"):
        source("REF-A", where="eq. 1")(len)


# --- three-valued logic -----------------------------------------------------

@pytest.mark.parametrize(
    ("values", "conj", "disj"),
    [
        ([P, P], P, P),
        ([P, F], F, P),
        ([P, U], U, P),
        ([F, U], F, U),
        ([F, F], F, F),
        ([U, U], U, U),
        ([P, NA], P, P),
        ([NA, NA], NA, NA),
        ([], NA, NA),
    ],
)
def test_connectives(values: list[Check], conj: Check, disj: Check) -> None:
    assert all_of(values) is conj
    assert any_of(values) is disj


def test_unknown_is_never_compatible() -> None:
    assert match_status([P, U]) == "conditional"
    assert match_status([U, F]) == "incompatible"
    assert match_status([P, NA]) == "compatible"


# --- scope ------------------------------------------------------------------

def test_tested_points_do_not_cover_an_interval() -> None:
    tested = {"dimension": {"points": [2, 3, 6]}}
    assert contains(tested, {"dimension": {"points": [3, 6]}}) == "true"
    assert contains(tested, {"dimension": {"interval": [2, 6]}}) == "false"
    assert contains({"dimension": {"interval": [2, 6]}}, {"dimension": {"interval": [3, 5]}}) == "true"
    assert contains({"dimension": {"interval": [2, 6]}}, {"dimension": {"interval": [3, 7]}}) == "false"


def test_silence_is_unknown_and_any_false_dominates() -> None:
    evidence = {"backend": {"set": ["numpy"]}}
    assert contains(evidence, {"backend": {"set": ["numpy"]}, "dtype": {"set": ["float64"]}}) == "unknown"
    assert contains(evidence, {}) == "unknown"
    assert contains(evidence, {"backend": {"set": ["jax"]}, "dtype": {"set": ["float64"]}}) == "false"
    assert contains({"backend": {"any": True}}, {"backend": {"set": ["jax"]}}) == "true"
    assert contains(evidence, {"backend": {"any": True}}) == "false"


def test_revision_mismatch_is_stale_even_when_scope_matches() -> None:
    scope = {"backend": {"set": ["numpy"]}}
    assert applicability(scope, scope, evidence_revision="r1", subject_revision="r2") == "stale"
    assert applicability(scope, scope, evidence_revision="r1", subject_revision="r1") == "applicable"


# --- claims -----------------------------------------------------------------

REQ = {"all_of": [{"kind": "independent_numerical_test"}, {"any_of": [{"kind": "formal_proof"}, {"kind": "analytic_derivation"}]}]}


def _ev(kind: str, outcome: str, applicability_: str = "applicable") -> dict[str, str]:
    return {"kind": kind, "outcome": outcome, "applicability": applicability_}


def test_supported_requires_applicable_passes() -> None:
    good = [_ev("independent_numerical_test", "pass"), _ev("analytic_derivation", "pass")]
    assert claim_status(REQ, good) == ("supported", [])
    stale = [_ev("independent_numerical_test", "pass", "stale"), _ev("analytic_derivation", "pass")]
    status, reasons = claim_status(REQ, stale)
    assert status == "unsupported" and reasons == ["independent_numerical_test: pass/stale"]
    assert claim_status(REQ, [])[0] == "unsupported"


def test_negative_evidence_stays_visible() -> None:
    mixed = [
        _ev("independent_numerical_test", "pass"),
        _ev("analytic_derivation", "pass"),
        _ev("convergence_study", "fail"),
    ]
    assert claim_status(REQ, mixed)[0] == "review_required"
    assert claim_status(REQ, [_ev("independent_numerical_test", "fail")])[0] == "contradicted"
    out_of_scope_fail = [*mixed[:2], _ev("convergence_study", "fail", "out_of_scope")]
    assert claim_status(REQ, out_of_scope_fail)[0] == "supported"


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


# --- canonical JSON ---------------------------------------------------------

def test_canonical_form_ignores_insertion_order_and_unicode_form() -> None:
    one = {"b": 1, "a": ["é", {"y": None, "x": True}]}
    two = {"a": ["é", {"x": True, "y": None}], "b": 1}
    assert canonical_bytes(one) == canonical_bytes(two)
    assert digest(one) == digest(two)
    assert evidence_id({"evidence_id": "EV-x", **one}) == evidence_id(one)


def test_floats_duplicates_and_nonfinite_numbers_are_rejected() -> None:
    with pytest.raises(TypeError):
        canonical_bytes({"tolerance": 1e-12})
    with pytest.raises(ValueError):
        loads_strict('{"a": 1, "a": 2}')
    with pytest.raises(ValueError):
        loads_strict('{"a": NaN}')


# --- static scan ------------------------------------------------------------

FIXTURE = '''
raise RuntimeError("importing this module must never happen")
from ._scimeta import source as src, scientific_method
import scimeta as sm

@scientific_method("example.uq.linear_covariance", operation="uq.covariance.propagate")
@src("REF-JCGM-100-2008", where=None)
def propagate_covariance(jacobian, covariance):
    return jacobian @ covariance @ jacobian.T

@src(KEY, where="eq. 1")
def dynamic(x):
    return x

@sm.infrastructure("formats a report; no scientific computation")
def render(x):
    return str(x)

def unclassified(x):
    return x

def _private(x):
    return x

class Model:
    @src("REF-B", where="sec. 3", review="locator_checked")
    def density(self, a):
        return a
    def __repr__(self):
        return "Model"
'''


def test_scanner_extracts_literals_without_executing_the_module() -> None:
    records = {r["symbol"]: r for r in scan_source(FIXTURE, "pkg/mod.py")}
    assert set(records) == {"propagate_covariance", "dynamic", "render", "unclassified", "Model.density"}
    assert [d["decorator"] for d in records["propagate_covariance"]["declarations"]] == [
        "scientific_method",
        "source",
    ]
    assert records["dynamic"]["code"] == "SE3002"
    assert records["unclassified"]["code"] == "SE3003"
    assert records["Model.density"]["declarations"][0]["kwargs"]["review"] == "locator_checked"
    assert scan_source("def broken(:\n", "bad.py")[0]["code"] == "SE3001"
    assert scan_source("x = 1\n" + "#" * 2_000_001, "huge.py")[0]["code"] == "SE3004"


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


@pytest.mark.parametrize(
    "constraint",
    [{"any": False}, {"any": 1}, {"set": "abc"}, {"points": 3}, {"interval": [1]}, {"interval": ["a", "b"]}, {}],
)
def test_malformed_constraints_are_rejected(constraint: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        contains({"x": constraint}, {"x": {"set": [1]}})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        contains({"x": {"set": [1]}}, {"x": constraint})  # type: ignore[dict-item]


@pytest.mark.parametrize("requirement", [{"all_of": []}, {"any_of": []}, {"all_of": [{"any_of": []}]}])
def test_empty_requirements_are_rejected(requirement: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        claim_status(requirement, [])


REBOUND = '''
from scimeta import source, scientific_method
import scimeta as sm

def source(*a, **k):
    return lambda f: f

sm = object()

@source("REF-X", where="eq. 1")
def a(): ...

@sm.source("REF-X", where="eq. 1")
def b(): ...

@scientific_method("example.a.b", operation="x.y")
def c(): ...

class K:
    scientific_method = staticmethod(lambda *a, **k: (lambda f: f))

    @scientific_method("example.a.c", operation="x.y")
    def d(self): ...

def helper():
    source = 1  # a local in a function body rebinds nothing at module scope
    return source
'''


def test_scanner_does_not_trust_rebound_decorator_names() -> None:
    records = {r["symbol"]: r for r in scan_source(REBOUND, "m.py")}
    for symbol in ("a", "b", "K.d"):
        assert records[symbol]["status"] == "unsupported", symbol
        assert records[symbol]["code"] == "SE3002"
        assert records[symbol]["declarations"] == []
    assert records["c"]["status"] == "extracted"
    assert records["c"]["declarations"][0]["decorator"] == "scientific_method"


def test_local_names_in_function_bodies_do_not_shadow() -> None:
    text = (
        "from scimeta import source\n"
        "def helper():\n    source = 1\n    return source\n"
        "@source('REF-X', where='eq. 1')\ndef f(): ...\n"
    )
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert record["status"] == "extracted"


def test_metadata_cannot_be_mutated_through_returned_or_passed_objects() -> None:
    conditions = ["C.finite"]

    @scientific_method("example.a.b", operation="x.y", conditions=conditions)
    @source("REF-X", where="eq. 1")
    def f() -> None: ...

    conditions.append("C.injected")
    view = metadata_of(f)
    assert view is not None
    view["method"]["operation"] = "tampered"
    view["method"]["conditions"].append("C.tampered")
    again = metadata_of(f)
    assert again is not None
    assert again["method"] == {"method_id": "example.a.b", "operation": "x.y", "conditions": ["C.finite"]}


# --- regressions from the second external review of 2026-12-10 ---------------

INF, NAN = float("inf"), float("nan")


@pytest.mark.parametrize(
    "requirement",
    [
        {"kind": "code_test", "all_of": [{"kind": "formal_proof"}]},
        {"all_of": [{"kind": "code_test"}], "any_of": [{"kind": "formal_proof"}]},
        {"kind": "code_test", "typo_all_of": []},
        {"kind": 3},
        {"kind": ""},
        {"all_of": [["kind", "code_test"]]},
        {},
    ],
)
def test_a_requirement_has_exactly_one_well_formed_form(requirement: dict[str, object]) -> None:
    passing = [{"kind": "code_test", "outcome": "pass", "applicability": "applicable"}]
    with pytest.raises(ValueError):
        claim_status(requirement, passing)


@pytest.mark.parametrize(
    "constraint",
    [
        {"interval": [0, INF]},
        {"interval": [-INF, 0]},
        {"interval": [NAN, 1]},
        {"interval": [False, True]},
        {"points": [NAN]},
        {"points": [INF]},
        {"set": [True]},
        {"set": [[1]]},
        {"set": [None]},
        {"points": [1, {"a": 1}]},
    ],
)
def test_scope_values_are_finite_scalars(constraint: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        contains({"x": constraint}, {"x": {"set": [1]}})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        contains({"x": {"set": [1]}}, {"x": constraint})  # type: ignore[dict-item]


def test_scope_equality_is_numeric_for_numbers_and_never_crosses_types() -> None:
    assert contains({"x": {"set": [1]}}, {"x": {"set": [1.0]}}) == "true"
    assert contains({"x": {"set": [1]}}, {"x": {"set": ["1"]}}) == "false"
    assert contains({"x": {"set": ["1"]}}, {"x": {"points": [1]}}) == "false"
    assert contains({"x": {"interval": [0, 2]}}, {"x": {"set": ["1"]}}) == "unknown"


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


@pytest.mark.parametrize(
    "tamper",
    [
        "sm.source = print",
        "del sm.source",
        "setattr(sm, 'source', print)",
        "vars(sm)['source'] = print",
        "sm.__dict__['source'] = print",
        "patch(sm)",
        "other = sm",
        "def g():\n    sm.source = print",
    ],
)
def test_scanner_does_not_trust_a_module_alias_that_escapes(tamper: str) -> None:
    text = f"import scimeta as sm\n{tamper}\n@sm.source('REF-X', where='eq. 1')\ndef f(): ...\n"
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert (record["status"], record["code"], record["declarations"]) == ("unsupported", "SE3002", [])


def test_plain_attribute_use_of_a_module_alias_stays_trusted() -> None:
    text = "import scimeta as sm\nV = sm.PROTOCOL_VERSION\n@sm.source('REF-X', where='eq. 1')\ndef f(): ...\n"
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert record["status"] == "extracted"
