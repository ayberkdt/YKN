"""Three-valued logic and gate G2 (ROADMAP P2.4).

The connective cases are ported from prototypes/test_prototypes.py, where they
ran against prototypes/logic3.py. The property tests check gate G2 over every
combination: an ``unknown`` value never yields ``compatible``, whether the
values come straight from :func:`match_status`, from :func:`assess` or from a
``method find`` query over a catalog.
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest

from ykn.catalog.build import Catalog, SourceFile, build_catalog
from ykn.catalog.query import find_methods
from ykn.contracts import (
    Check,
    ConditionResult,
    Match,
    MethodSpec,
    all_of,
    any_of,
    assess,
    match_status,
    require_capability,
)

P, F, U, NA = Check.PASS, Check.FAIL, Check.UNKNOWN, Check.NOT_APPLICABLE
ALL = (P, F, U, NA)


# --- ported from prototypes/test_prototypes.py ------------------------------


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


# --- package additions -------------------------------------------------------


def test_connectives_refuse_values_that_are_not_checks() -> None:
    with pytest.raises(TypeError):
        all_of(["pass"])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        any_of([True])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        match_status([None])  # type: ignore[list-item]


def test_not_applicable_needs_a_reason() -> None:
    with pytest.raises(ValueError, match="reason"):
        ConditionResult("C.x", NA, "  ")
    result = ConditionResult("C.x", NA, "rule R: no covariance input")
    assert result.as_dict()["check"] == "not_applicable"


@pytest.mark.parametrize("length", [1, 2, 3, 4])
def test_g2_match_status_over_every_combination(length: int) -> None:
    for values in itertools.product(ALL, repeat=length):
        status = match_status(values)
        if U in values:
            assert status is not Match.COMPATIBLE, values
        if F in values:
            assert status is Match.INCOMPATIBLE, values
        elif U in values:
            assert status is Match.CONDITIONAL, values
        else:
            assert status is Match.COMPATIBLE, values
        # Order never matters.
        assert match_status(reversed(values)) is status


def _spec(
    conditions: list[dict[str, Any]],
    capabilities: dict[str, Any] | None = None,
    inputs: list[dict[str, Any]] | None = None,
) -> MethodSpec:
    doc: dict[str, Any] = {
        "schema_version": "1.0",
        "method_id": "example.g2.method",
        "revision": 1,
        "operation": "test.g2",
        "summary": "g2",
        "implementations": [{"symbol": "pkg.f", "backend": "python", "source_digest": None}],
        "citations": [],
        "inputs": inputs or [],
        "outputs": [{"name": "y", "semantic": "value", "shape": [], "unit": None}],
        "conditions": conditions,
        "capabilities": capabilities or {},
        "limitations": [],
        "required_claims": [],
        "lifecycle": "experimental",
    }
    return MethodSpec.from_dict(doc)


ANALYTIC = [
    {"id": "A.one", "kind": "analytic", "description": "one", "checker": None},
    {"id": "A.two", "kind": "empirical", "description": "two", "checker": None},
]


def _assertion(check: Check) -> object:
    if check is NA:
        return {"check": "not_applicable", "reason": "rule R: not used here"}
    return check.value


def test_g2_assess_over_every_combination_of_assertions() -> None:
    spec = _spec(ANALYTIC)
    # None means: not asserted at all.
    for first, second in itertools.product((*ALL, None), repeat=2):
        given = {
            cid: _assertion(value)
            for cid, value in (("A.one", first), ("A.two", second))
            if value is not None
        }
        results = assess(spec, assertions=given)
        checks = [r.check for r in results]
        if None in (first, second) or U in (first, second):
            assert U in checks
            assert match_status(checks) is not Match.COMPATIBLE, (first, second)


def test_g2_executable_conditions_unknown_when_not_run() -> None:
    spec = _spec(
        [
            {
                "id": "C.shape",
                "kind": "executable",
                "description": "s",
                "checker": "shape.compatible",
            }
        ],
        inputs=[{"name": "x", "semantic": "value", "shape": ["n"], "unit": None}],
    )
    for mode in ("off", "boundary", "audit"):
        # No input data: the checker cannot decide, so the condition stays unknown.
        results = assess(spec, mode=mode)
        assert [r.check for r in results] == [U]
        assert match_status(r.check for r in results) is Match.CONDITIONAL
    # In mode off nothing runs, even with data.
    assert [r.check for r in assess(spec, inputs={"x": {"shape": [3]}})] == [U]
    assert [r.check for r in assess(spec, inputs={"x": {"shape": [3]}}, mode="boundary")] == [P]


def test_g2_undeclared_capability_is_unknown() -> None:
    spec = _spec([], {"deterministic": True, "batched": False})
    assert require_capability(spec, "deterministic", True) is P
    assert require_capability(spec, "batched", True) is F
    assert require_capability(spec, "deterministic", 1) is F  # type and value
    assert require_capability(spec, "positive_weights", True) is U
    assert match_status([require_capability(spec, "positive_weights", True)]) is not (
        Match.COMPATIBLE
    )


# --- G2 through method find ---------------------------------------------------------------

MODULE = """
from ykn import scientific_method

@scientific_method(
    "example.g2.method",
    operation="test.g2",
    summary="g2",
    inputs=[],
    outputs=[{"name": "y", "semantic": "value", "shape": [], "unit": None}],
    conditions=[
        {"id": "A.one", "kind": "analytic", "description": "one", "checker": None},
        {"id": "A.two", "kind": "empirical", "description": "two", "checker": None},
    ],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[],
)
def f(x):
    return x
"""


def _catalog() -> Catalog:
    source = SourceFile("src/pkg/mod.py", "src", MODULE.encode(), len(MODULE))
    result = build_catalog([source], settings={"roots": ["src"]})
    assert result.catalog is not None, result.conflicts
    entry = result.catalog["methods"][0]
    assert entry["complete"], entry
    return Catalog(result.catalog, "catalog.json")


def test_g2_method_find_over_every_combination() -> None:
    catalog = _catalog()
    for first, second, capability in itertools.product((*ALL, None), (*ALL, None), (P, F, U)):
        known = {
            cid: _assertion(value)
            for cid, value in (("A.one", first), ("A.two", second))
            if value is not None
        }
        require: dict[str, bool | int | str] = {
            P: {"deterministic": True},
            F: {"deterministic": False},
            U: {"positive_weights": True},
        }[capability]
        page = find_methods(
            catalog,
            operation="test.g2",
            known=known,
            require=require,
            include_conditional=True,
            include_incompatible=True,
            limit=25,
        )
        assert len(page.matches) == 1
        status = page.matches[0]["status"]
        values = [first, second, capability]
        if None in values or U in values:
            assert status != "compatible", (first, second, capability)
        if F in values:
            assert status == "incompatible", (first, second, capability)
        # The default query lists only compatible methods.
        strict = find_methods(catalog, operation="test.g2", known=known, require=require)
        assert [m["status"] for m in strict.matches] in ([], ["compatible"])
        assert bool(strict.matches) == (status == "compatible")
