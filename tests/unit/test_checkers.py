"""The checker allow-list and condition assessment (ROADMAP P2.4, SSS-PRV-003).

A contract is data: a checker identifier is looked up in a dictionary of
trusted checkers and never imported or evaluated, and no text of a contract is
ever executed.
"""

from __future__ import annotations

import builtins
import copy
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn.contracts import (
    DEFAULT_REGISTRY,
    Check,
    Checker,
    CheckerNotAllowed,
    CheckerRegistry,
    MethodSpec,
    assess,
    parse_assertion,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = loads_strict((ROOT / "schemas/examples/method.example.json").read_text(encoding="utf-8"))
P, F, U, NA = Check.PASS, Check.FAIL, Check.UNKNOWN, Check.NOT_APPLICABLE

GOOD = {
    "jacobian": {"shape": [2, 3]},
    "covariance": {"shape": [3, 3], "value": [[2, 1, 0], [1, 2, 0], [0, 0, 1]]},
}


def _spec(**changes: Any) -> MethodSpec:
    doc = copy.deepcopy(EXAMPLE)
    doc.update(changes)
    return MethodSpec.from_dict(doc)


def _by_id(results: Any) -> dict[str, Check]:
    return {r.condition_id: r.check for r in results}


@contextmanager
def _no_code_execution() -> Iterator[list[str]]:
    """Replace the builtins that run or load code with traps for the duration."""
    calls: list[str] = []
    names = ("eval", "exec", "compile", "__import__", "breakpoint")
    saved = {name: getattr(builtins, name) for name in names}

    def trap(name: str) -> Any:
        def refuse(*args: object, **kwargs: object) -> Any:
            calls.append(name)
            raise AssertionError(f"{name} called during assessment")

        return refuse

    try:
        for name in names:
            setattr(builtins, name, trap(name))
        yield calls
    finally:
        for name, value in saved.items():
            setattr(builtins, name, value)


def test_the_default_allow_list() -> None:
    assert DEFAULT_REGISTRY.ids() == ("covariance.psd", "shape.compatible")
    assert DEFAULT_REGISTRY.get("shape.compatible").cost == "cheap"
    assert DEFAULT_REGISTRY.get("covariance.psd").cost == "expensive"


@pytest.mark.parametrize(
    "checker_id",
    ["os.system", "builtins.eval", "shape.compatible ", "Shape.compatible", "", None, 3, "a.b"],
)
def test_a_checker_off_the_allow_list_is_refused(checker_id: object) -> None:
    with pytest.raises(CheckerNotAllowed):
        DEFAULT_REGISTRY.get(checker_id)
    assert checker_id not in DEFAULT_REGISTRY


def test_a_refused_checker_is_unknown_and_nothing_is_executed() -> None:
    conditions = [
        {
            "id": "C.shell",
            "kind": "executable",
            "description": "__import__('os').system('touch /tmp/ykn-pwned')",
            "checker": "os.system",
        },
        {
            "id": "A.code",
            "kind": "analytic",
            "description": "eval('1/0')",
            "checker": None,
        },
    ]
    spec = _spec(conditions=conditions)
    with _no_code_execution() as calls:
        results = assess(spec, inputs=GOOD, mode="audit")
    assert calls == []
    assert _by_id(results) == {"C.shell": U, "A.code": U}
    assert "refused" in results[0].reason
    assert "not run" in results[0].reason
    assert not Path("/tmp/ykn-pwned").exists()


def test_the_built_in_checkers_run_without_code_execution() -> None:
    spec = _spec()
    with _no_code_execution() as calls:
        results = assess(spec, inputs=GOOD, mode="audit")
    assert calls == []
    assert _by_id(results) == {
        "C.shape_compatible": P,
        "C.covariance_psd": P,
        "A.finite_second_moments": U,
    }
    assert results[0].observed == "m=2, n=3"


def test_modes_decide_what_runs() -> None:
    spec = _spec()
    assert _by_id(assess(spec, inputs=GOOD)) == {
        "C.shape_compatible": U,
        "C.covariance_psd": U,
        "A.finite_second_moments": U,
    }
    boundary = _by_id(assess(spec, inputs=GOOD, mode="boundary"))
    assert boundary["C.shape_compatible"] is P
    assert boundary["C.covariance_psd"] is U  # expensive: audit only
    with pytest.raises(ValueError, match="mode"):
        assess(spec, mode="always")


@pytest.mark.parametrize(
    ("covariance", "expected"),
    [
        ({"value": [[1, 0], [0, 1]]}, P),
        ({"value": [[0, 0], [0, 0]]}, P),
        ({"value": [[1, 2], [2, 1]]}, F),  # eigenvalue -1
        ({"value": [[1, 0.5], [0.4, 1]]}, F),  # not symmetric
        ({"value": [[1, 1e-13], [0, 1]]}, P),  # within the default tolerance
        ({"value": [[1, 0], [0]]}, F),
        ({"value": [["a", 0], [0, 1]]}, F),
        ({"value": [[float("nan"), 0], [0, 1]]}, F),
        # A tolerance the check cannot use is refused: no verdict on the matrix.
        ({"value": [[1, 0], [0, 1]], "tolerance": -1}, U),
        ({"value": [[1, 0], [0, 1]], "tolerance": "abc"}, U),
        ({"value": [[1, 0], [0, 1]], "tolerance": "nan"}, U),
        ({"value": [[1, 0], [0, 1]], "tolerance": True}, U),
        ({}, U),
    ],
)
def test_covariance_psd(covariance: dict[str, Any], expected: Check) -> None:
    spec = _spec()
    inputs = {"jacobian": {"shape": [2, 2]}, "covariance": {"shape": [2, 2], **covariance}}
    results = _by_id(assess(spec, inputs=inputs, mode="audit"))
    assert results["C.covariance_psd"] is expected


def _psd_result(covariance: object) -> Any:
    inputs = {"jacobian": {"shape": [2, 2]}, "covariance": covariance}
    results = assess(_spec(), inputs=inputs, mode="audit")  # type: ignore[arg-type]
    return next(r for r in results if r.condition_id == "C.covariance_psd")


def test_covariance_psd_tolerance_is_bounded_relative_to_the_matrix_scale() -> None:
    negative_definite = [[-1, 0], [0, -1]]
    refused = _psd_result({"value": negative_definite, "tolerance": "1e3"})
    assert refused.check is U  # audit: a tolerance of 1e3 let this matrix pass
    assert "tolerance" in refused.reason
    assert "1e-06" in refused.reason
    at_limit = _psd_result({"value": [[1, 0], [0, 1]], "tolerance": "1e-6"})
    assert at_limit.check is P
    assert _psd_result({"value": [[1, 0], [0, 1]], "tolerance": "1.1e-6"}).check is U
    # Relative to the largest entry: a tiny matrix is not judged with an absolute tolerance.
    tiny = [[1e-9, 0], [0, -1e-9]]
    assert _psd_result({"value": tiny, "tolerance": "1e-6"}).check is F


def test_malformed_input_summaries_are_unknown_and_never_raise() -> None:
    for summary in ([[1, 0], [0, 1]], "matrix", 3, None):
        result = _psd_result(summary)
        assert result.check is U, summary
        if summary is not None:
            assert "summary" in result.reason
    results = _by_id(
        assess(_spec(), inputs={"jacobian": [2, 3], "covariance": {"shape": [3, 3]}}, mode="audit")  # type: ignore[dict-item]
    )
    assert results["C.shape_compatible"] is U
    with_bad_inputs = assess(_spec(), inputs=["not", "a", "mapping"], mode="audit")  # type: ignore[arg-type]
    assert {r.check for r in with_bad_inputs if r.condition_id.startswith("C.")} == {U}


def test_a_checker_raising_anything_yields_unknown() -> None:
    def broken(*args: object) -> Any:
        raise AttributeError("no such field")

    registry = CheckerRegistry([Checker("test.broken", "cheap", "raises", broken)])
    conditions = [
        {"id": "C.broken", "kind": "executable", "description": "b", "checker": "test.broken"}
    ]
    (result,) = assess(_spec(conditions=conditions), mode="boundary", registry=registry)
    assert result.check is U
    assert "failed" in result.reason


@pytest.mark.parametrize(
    ("inputs", "expected"),
    [
        ({"jacobian": {"shape": [2, 3]}, "covariance": {"shape": [3, 3]}}, P),
        ({"jacobian": {"shape": [2, 3]}, "covariance": {"shape": [4, 4]}}, F),
        ({"jacobian": {"shape": [2]}, "covariance": {"shape": [3, 3]}}, F),
        ({"jacobian": {"shape": [2, -1]}, "covariance": {"shape": [3, 3]}}, F),
        ({"jacobian": {"shape": [2, 3]}}, U),
    ],
)
def test_shape_compatible(inputs: dict[str, Any], expected: Check) -> None:
    results = _by_id(assess(_spec(), inputs=inputs, mode="boundary"))
    assert results["C.shape_compatible"] is expected


def test_assertions_never_turn_a_failed_check_into_a_pass() -> None:
    bad = {"jacobian": {"shape": [2, 3]}, "covariance": {"shape": [4, 4]}}
    results = _by_id(
        assess(_spec(), inputs=bad, mode="boundary", assertions={"C.shape_compatible": "pass"})
    )
    assert results["C.shape_compatible"] is F
    # Where nothing ran, the caller's assertion is the value.
    results = _by_id(assess(_spec(), assertions={"A.finite_second_moments": "pass"}))
    assert results["A.finite_second_moments"] is P


def test_assertions_are_checked() -> None:
    with pytest.raises(ValueError, match="does not declare"):
        assess(_spec(), assertions={"A.other": "pass"})
    with pytest.raises(ValueError, match="reason"):
        assess(_spec(), assertions={"A.finite_second_moments": "not_applicable"})
    with pytest.raises(ValueError, match="is not one of"):
        parse_assertion("A.x", "maybe")
    with pytest.raises(ValueError, match="only check and reason"):
        parse_assertion("A.x", {"check": "pass", "extra": 1})
    with pytest.raises(ValueError, match="reason"):
        parse_assertion("A.x", {"check": "not_applicable", "reason": " "})
    with pytest.raises(TypeError):
        parse_assertion("A.x", {"check": "pass", "reason": 3})
    result = parse_assertion("A.x", {"check": "not_applicable", "reason": "rule R4"})
    assert (result.check, result.reason) == (NA, "rule R4")


def test_a_failing_or_careless_checker_yields_unknown() -> None:
    def boom(*args: object) -> Any:
        raise ValueError("cannot decide")

    def careless(*args: object) -> Any:
        return Check.NOT_APPLICABLE, " ", None

    registry = CheckerRegistry(
        [Checker("test.boom", "cheap", "raises", boom), Checker("test.na", "cheap", "na", careless)]
    )
    conditions = [
        {"id": "C.boom", "kind": "executable", "description": "b", "checker": "test.boom"},
        {"id": "C.na", "kind": "executable", "description": "n", "checker": "test.na"},
    ]
    results = assess(_spec(conditions=conditions), mode="boundary", registry=registry)
    assert _by_id(results) == {"C.boom": U, "C.na": U}
    assert "failed" in results[0].reason


def test_the_registry_is_immutable_and_rejects_bad_entries() -> None:
    def run(*args: object) -> Any:
        return Check.PASS, "ok", None

    with pytest.raises(ValueError, match="twice"):
        DEFAULT_REGISTRY.with_checkers(Checker("shape.compatible", "cheap", "dup", run))
    with pytest.raises(ValueError, match="invalid checker id"):
        Checker("noperiod", "cheap", "x", run)
    with pytest.raises(ValueError, match="cost"):
        Checker("a.b", "free", "x", run)
    with pytest.raises(TypeError):
        CheckerRegistry(["shape.compatible"])  # type: ignore[list-item]
    extended = DEFAULT_REGISTRY.with_checkers(Checker("test.ok", "cheap", "x", run))
    assert "test.ok" in extended
    assert "test.ok" not in DEFAULT_REGISTRY
