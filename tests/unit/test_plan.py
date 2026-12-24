"""What ``verification plan`` asks for first: mend a record, run a skipped test (ADR-0036)."""

from __future__ import annotations

import ast
import inspect
from collections.abc import Mapping
from typing import Any

import pytest

from ykn import cli
from ykn._core.diagnostics import Diagnostic
from ykn.evidence import audit
from ykn.evidence.coverage import MENDS, PLAN_ACTIONS, coverage, gaps, plan
from ykn.evidence.skeletons import compile_tests

CLAIM = "pkg.arith.double#exact"
POINTS = {"n": {"points": [1, 2]}}


def _record(identity: str = "EV-1", **fields: Any) -> dict[str, Any]:
    row = {
        "evidence_id": identity,
        "kind": "code_test",
        "outcome": "pass",
        "applicability": "applicable",
        "scope": POINTS,
        "counted": True,
        "excluded": None,
        "excluded_by": None,
        "excluded_also": [],
        "disputed": [],
        "oracle_kind": "none",
        "shared_dependencies": None,
        "effective_trust": "self_declared",
        "study": None,
        "test": f"tests/test_double.py::test_{identity}",
        "skip_reason": None,
        **fields,
    }
    if row["excluded_by"] is not None:
        row |= {"counted": False, "excluded": f"{row['excluded_by']}: why"}
    return row


def _claim(*records: Mapping[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "claim_id": CLAIM,
        "method_id": "pkg.arith.double",
        "proposition": "doubles exactly",
        "support": "unsupported",
        "scope": POINTS,
        "requirement": {"kind": "code_test"},
        "evidence": list(records),
        "doubts": [],
        **fields,
    }


def _steps(*records: Mapping[str, Any], **fields: Any) -> list[dict[str, Any]]:
    return plan(coverage([_claim(*records, **fields)]))


@pytest.mark.parametrize("reason", MENDS)
def test_a_passing_record_that_does_not_count_is_mended_not_repeated(reason: str) -> None:
    (step,) = _steps(_record(excluded_by=reason))
    assert step == {
        "claim_id": CLAIM,
        "action": "mend_record",
        "reasons": [reason],
        "hints": [MENDS[reason]],
        "evidence": ["EV-1"],
        "scenarios": [{"n": {"points": [1]}}, {"n": {"points": [2]}}],
    }


@pytest.mark.parametrize("reason", ["withdrawn", "revoked", "superseded"])
def test_what_cannot_be_mended_asks_for_new_evidence(reason: str) -> None:
    (step,) = _steps(_record(excluded_by=reason))
    assert (step["action"], step["scenarios"]) == ("new_evidence", 2)
    # nor does it help to mend something else about such a record
    (step,) = _steps(_record(excluded_by="study", excluded_also=["trust", reason]))
    assert (step["action"], step["scenarios"]) == ("new_evidence", 2)
    skipped = _record(outcome="not_run", excluded_by="trust", excluded_also=[reason])
    assert _steps(skipped)[0]["action"] == "new_evidence"


def test_everything_that_is_wrong_with_a_record_is_told_at_once() -> None:
    both = _record("EV-1", excluded_by="independence", excluded_also=["trust"])
    alone = _record("EV-2", excluded_by="trust")
    claim = _claim(both, alone)
    first, second = plan(coverage([claim]))
    assert (first["reasons"], first["evidence"]) == (["independence", "trust"], ["EV-1"])
    assert first["hints"] == [MENDS["independence"], MENDS["trust"]]
    assert (second["reasons"], second["evidence"]) == (["trust"], ["EV-2"])
    source, _ = compile_tests(coverage([claim]), [claim], {})
    said = " ".join(line.removeprefix("#").strip() for line in source.splitlines())
    assert "then run the test again; and record it in CI with the attestation key" in said
    # the values of a test would still not cover a range, whatever else is mended
    wide = {"n": {"interval": [1, 9]}}
    kind = "independent_numerical_test"
    ranged = _record(excluded_by="independence", excluded_also=["range"], kind=kind, scope=wide)
    (step,) = _steps(ranged, requirement={"kind": kind}, scope=wide)
    assert step["action"] == "new_evidence"


def test_every_reason_is_listed_and_used() -> None:
    """The words in the audit, its list of them and what the plan can mend stay together."""
    tree = ast.parse(inspect.getsource(audit))
    used = {
        call.args[0].value
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "exclude"
        and isinstance(call.args[0], ast.Constant)
    }
    assert used == set(audit.EXCLUSIONS)
    assert set(MENDS) < set(audit.EXCLUSIONS)


def test_only_what_the_record_would_hold_is_mended() -> None:
    steps = _steps(_record(excluded_by="independence", scope={"n": {"points": [1]}}))
    assert [(s["action"], s.get("scope")) for s in steps] == [
        ("mend_record", None),
        ("new_evidence", {"n": {"points": [2]}}),
    ]
    assert steps[0]["scenarios"] == [{"n": {"points": [1]}}]
    # another kind than the one that is missing helps nobody
    (step,) = _steps(_record(excluded_by="trust", kind="convergence_study"))
    assert step["action"] == "new_evidence"
    # and a failing record is no pass that waits to be counted
    (step,) = _steps(_record(excluded_by="study", outcome="unknown"))
    assert step["action"] == "new_evidence"


def test_the_values_of_a_test_never_mend_a_range() -> None:
    kind = "independent_numerical_test"
    old = _record(excluded_by="range", kind=kind, scope={"n": {"interval": [1, 9]}})
    (step,) = _steps(old, requirement={"kind": kind})
    assert (step["action"], step["reasons"]) == ("mend_record", ["range"])
    wide = {"n": {"interval": [1, 9]}}
    (step,) = _steps(old, requirement={"kind": kind}, scope=wide)
    assert (step["action"], step["points_only"]) == ("new_evidence", [kind])
    # what is wrong with a bound over a range can be mended
    bound = _record(excluded_by="study", kind="certified_numeric_bound", scope=wide)
    (step,) = _steps(bound, requirement={"kind": "certified_numeric_bound"}, scope=wide)
    assert (step["action"], step["reasons"]) == ("mend_record", ["study"])


def test_a_skipped_test_is_run_before_a_new_one_is_written() -> None:
    (step,) = _steps(_record(outcome="not_run", skip_reason="needs a compiler"))
    assert step == {
        "claim_id": CLAIM,
        "action": "run_skipped",
        "tests": ["tests/test_double.py::test_EV-1"],
        "why": ["needs a compiler"],
        "evidence": ["EV-1"],
        "scenarios": [{"n": {"points": [1]}}, {"n": {"points": [2]}}],
    }


def test_a_test_that_a_run_left_out_is_run_before_a_new_one_is_written() -> None:
    """It has no record: only the manifest of the run names it (ADR-0037)."""
    absent = {"test": "tests/test_a.py::test_x", "kind": "code_test"}
    out = [{**absent, "outcome": "deselected", "reason": None}]
    (step,) = _steps(left_out=out)
    assert (step["action"], step["evidence"]) == ("run_skipped", [])
    assert (step["tests"], step["why"]) == (["tests/test_a.py::test_x"], ["deselected"])
    # another kind than the one that is missing does not help
    (step,) = _steps(left_out=[{**out[0], "kind": "benchmark"}])
    assert step["action"] == "new_evidence"
    # a test with a record is told once
    idle = _record(outcome="not_run", skip_reason="slow")
    (step,) = _steps(idle, left_out=[{**out[0], "test": idle["test"]}])
    assert (step["evidence"], step["why"]) == (["EV-1"], ["slow"])
    claim = _claim(left_out=out)
    source, count = compile_tests(coverage([claim]), [claim], {})
    assert count == 0
    assert "python -m pytest tests/test_a.py::test_x --ykn-evidence" in source


def test_who_recorded_a_skip_does_not_matter_but_a_withdrawal_does() -> None:
    (step,) = _steps(_record(outcome="not_run", excluded_by="trust"))
    assert step["action"] == "run_skipped"
    (step,) = _steps(_record(outcome="not_run", excluded_by="revoked"))
    assert step["action"] == "new_evidence"
    (step,) = _steps(_record(outcome="not_run", applicability="stale"))
    assert step["action"] == "refresh_stale"


def test_an_old_skip_does_not_hide_that_the_test_is_skipped_now() -> None:
    """Found with a first claim whose expected values were written one after the other."""
    old = _record("EV-1", outcome="not_run", applicability="stale", skip_reason="not filled in")
    now = _record("EV-2", outcome="not_run", skip_reason="not filled in")
    (step,) = _steps(old, now)
    assert (step["action"], step["evidence"]) == ("run_skipped", ["EV-2"])
    # an older pass is worth more than a skip: the same test with nothing in its way
    (step,) = _steps({**old, "outcome": "pass"}, now)
    assert (step["action"], step["evidence"]) == ("refresh_stale", ["EV-1"])


def test_the_cheapest_way_comes_first() -> None:
    stale = _record("EV-1", applicability="stale")
    broken = _record("EV-2", excluded_by="independence")
    other = _record("EV-3", excluded_by="trust")
    idle = _record("EV-4", outcome="not_run")
    assert [s["action"] for s in _steps(stale, broken, other, idle)] == ["refresh_stale"]
    found = [(s["action"], s["evidence"]) for s in _steps(broken, other, idle)]
    assert found == [("mend_record", ["EV-2"]), ("mend_record", ["EV-3"])]
    assert [s["action"] for s in _steps(idle)] == ["run_skipped"]
    # of two kinds that are both missing, each gets its own step
    both = {"all_of": [{"kind": "code_test"}, {"kind": "certified_numeric_bound"}]}
    steps = _steps(broken, requirement=both)
    assert [(s["action"], s.get("kinds")) for s in steps] == [
        ("mend_record", None),
        ("new_evidence", ["certified_numeric_bound"]),
    ]


def test_a_review_that_does_not_count_is_mended_too() -> None:
    review = _record(kind="equation_review", scope={}, excluded_by="trust")
    (step,) = _steps(review, _record("EV-2"), requirement={"kind": "equation_review"})
    assert (step["action"], step["reasons"]) == ("mend_record", ["trust"])


def test_the_gaps_name_what_is_there_already() -> None:
    rows = gaps(coverage([_claim(_record(excluded_by="study"))]))
    assert [r["uncounted"] for r in rows if "uncounted" in r] == [
        [{"evidence_id": "EV-1", "kind": "code_test", "reasons": ["study"]}]
    ] * 2
    rows = gaps(coverage([_claim(_record(outcome="not_run"))]))
    test = "tests/test_double.py::test_EV-1"
    assert [r["skipped"] for r in rows if "skipped" in r] == [
        [{"evidence_id": "EV-1", "kind": "code_test", "test": test, "reason": None}]
    ] * 2


def test_a_module_of_skeletons_says_what_to_mend_and_writes_no_test() -> None:
    claim = _claim(_record(excluded_by="independence"))
    source, count = compile_tests(coverage([claim]), [claim], {})
    assert count == 0
    said = " ".join(line.removeprefix("#").strip() for line in source.splitlines())
    assert "passed and do not count. To mend them, say in the marker what its oracle" in said
    assert "python -m pytest tests/test_double.py::test_EV-1 --ykn-evidence" in source
    claim = _claim(_record(outcome="not_run"))
    source, count = compile_tests(coverage([claim]), [claim], {})
    assert count == 0
    assert "These tests have no verdict yet. Run them where what they need is installed:" in source


def test_every_step_has_its_place_in_the_order() -> None:
    failed = _record("EV-5", outcome="fail", scope={"n": {"points": [1]}})
    mended = _record("EV-6", excluded_by="trust", scope={"n": {"points": [2]}})
    actions = [s["action"] for s in _steps(mended, failed)]
    assert actions == ["investigate_failure", "mend_record"]
    assert actions == sorted(actions, key=PLAN_ACTIONS.index)


# --- text for many claims -----------------------------------------------------------------------


def test_one_code_does_not_hide_the_others() -> None:
    many = [Diagnostic("SE4017", "warning", "a.json", None, f"m{i}") for i in range(30)]
    few = [Diagnostic("SE4005", "error", "b.json", None, f"n{i}") for i in range(20)]
    lines = cli._some_of_each([*many, *few])
    assert len(lines) == 20 + 1 + 20
    assert lines[19] == str(many[19])
    assert lines[20] == "  ... 10 more SE4017 (--json lists all)"
    assert lines[21:] == [str(d) for d in few]
    assert cli._some_of_each([]) == []


def test_functions_that_nothing_is_said_of_are_one_line() -> None:
    def unsaid(count: int, severity: str = "warning") -> list[Diagnostic]:
        return [
            Diagnostic("SE3003", severity, "a.py", f"lib.f{i}", "no decorator")
            for i in range(count)
        ]

    other = Diagnostic("SE4005", "warning", "b.json", "lib.g#main", "no record")
    said = "warning SE3003: {} public functions have neither a declaration nor a decorator: "
    first = "lib.f0, lib.f1, lib.f2, lib.f3, lib.f4"
    assert cli._some_of_each([*unsaid(7), other]) == [
        str(other),
        f"{said.format(7)}{first} and 2 more (--json lists all)",
    ]
    assert cli._some_of_each(unsaid(5)) == [f"{said.format(5)}{first}"]
    assert cli._some_of_each(unsaid(1)) == [str(unsaid(1)[0])]
    # where each of them is a mistake, each is told with its place
    assert cli._some_of_each(unsaid(3, "error")) == [str(d) for d in unsaid(3, "error")]


def test_of_many_claims_those_without_support_are_listed() -> None:
    def rows(supported: int, unsupported: int) -> list[dict[str, Any]]:
        supports = ["supported"] * supported + ["unsupported"] * unsupported
        return [{"claim_id": f"c{i}", "support": s} for i, s in enumerate(supports)]

    assert cli._claim_lines(rows(99, 1)) == [
        *(f"c{i}: supported" for i in range(99)),
        "c99: unsupported",
    ]
    assert cli._claim_lines(rows(99, 2)) == [
        "c99: unsupported",
        "c100: unsupported",
        "  ... 99 more claim(s), 0 not supported (--json lists all)",
    ]
    lines = cli._claim_lines(rows(5, 130))
    assert len(lines) == 101
    assert lines[-1] == "  ... 35 more claim(s), 30 not supported (--json lists all)"
    assert cli._claim_lines([]) == []


# --- a claim that does not say for which cases it holds (ADR-0041) ------------------------------


def _said(text: str, *records: Mapping[str, Any], **fields: Any) -> list[dict[str, Any]]:
    """The gaps of a claim without a scope, or its plan."""
    report = coverage([_claim(*records, **{"scope": {}, **fields})])
    return gaps(report) if text == "gaps" else plan(report)


def _ran_at(number: int, **scope: Any) -> dict[str, Any]:
    return _record(f"EV-{number}", scope=scope, applicability="unknown")


def test_the_scope_comes_before_any_new_test() -> None:
    assert _said("plan") == [{"claim_id": CLAIM, "action": "state_target", "ran": []}]
    records = [
        _ran_at(1, n={"points": [1]}, solver={"set": ["lu"]}),
        _ran_at(2, n={"points": [2]}, solver={"set": ["lu"]}),
        _ran_at(3, n={"points": [2]}, solver={"set": ["lu"]}),  # said once
        _record("EV-4", outcome="fail", scope={"m": {"points": [9]}}, counted=False),
        _record("EV-5", scope={}, applicability="unknown"),
    ]
    (step,) = _said("plan", *records)
    # the cases of the records that passed, joined: what the claim could say
    assert step["ran"] == [{"n": {"points": [1, 2]}, "solver": {"set": ["lu"]}}]
    (gap,) = [g for g in _said("gaps", *records) if g["gap"] != "no_evidence"]
    assert gap == {
        "claim_id": CLAIM,
        "gap": "no_target_scope",
        "detail": "the claim does not say for which cases it holds; no test shows it",
    }


def test_ranges_and_other_dimensions_are_listed_as_they_are() -> None:
    ranged = [_ran_at(1, e={"interval": [0, 1]}), _ran_at(2, e={"interval": [1, 2]})]
    assert _said("plan", *ranged)[0]["ran"] == [r["scope"] for r in ranged]
    different = [_ran_at(1, e={"points": [0]}), _ran_at(2, n={"points": [1]})]
    assert _said("plan", *different)[0]["ran"] == [r["scope"] for r in different]


@pytest.mark.parametrize("form", ["all_of", "any_of"])
def test_what_is_about_the_statement_is_asked_for_beside_the_scope(form: str) -> None:
    both = {form: [{"kind": "code_test"}, {"kind": "source_text_review"}]}
    steps = _said("plan", _ran_at(1, n={"points": [1]}), requirement=both)
    assert steps[0]["action"] == "state_target"
    if form == "all_of":  # the review is needed as well
        assert [s["action"] for s in steps[1:]] == ["review"]
        assert steps[1]["kinds"] == ["source_text_review"]


def test_a_claim_without_a_scope_that_a_review_supports_is_missing_nothing() -> None:
    review = _record("EV-1", kind="source_text_review", scope={})
    claim = {"requirement": {"kind": "source_text_review"}, "support": "supported"}
    assert "no_target_scope" not in {g["gap"] for g in _said("gaps", review, **claim)}
    assert "state_target" not in {s["action"] for s in _said("plan", review, **claim)}
