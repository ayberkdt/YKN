"""The report of ``ykn test``: three groups of claims, and one next step for each gap (ADR-0043)."""

from __future__ import annotations

from typing import Any

import pytest

from ykn.reporting.progress import MOST, progress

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
        "outdated": None,
        **fields,
    }
    if row["excluded_by"] is not None:
        row |= {"counted": False, "excluded": f"{row['excluded_by']}: why"}
    return row


def _claim(*records: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "claim_id": CLAIM,
        "method_id": "pkg.arith.double",
        "proposition": "doubles exactly",
        "support": "unsupported",
        "scope": POINTS,
        "requirement": {"kind": "code_test"},
        "evidence": list(records),
        "doubts": [],
        "held": [],
        **fields,
    }


def _next(claim: dict[str, Any]) -> str:
    lines = " ".join(" ".join(progress([claim])).split())
    assert lines.count(" next: ") == 1
    return lines.partition(" next: ")[2]


FAILS = {"outcome": "fail"}
SKIPPED = {"outcome": "not_run"}
REVIEW = {"all_of": [{"kind": "code_test"}, {"kind": "source_text_review"}]}


@pytest.mark.parametrize(
    ("claim", "says"),
    [
        (
            _claim(_record(**FAILS), support="contradicted"),
            "it fails in tests/test_double.py for n = 1; n = 2: find out whether the code, the "
            "expected value or the claim is wrong",
        ),
        (
            _claim(_record(**FAILS, test=None), support="contradicted"),
            "it fails for n = 1; n = 2: find out whether the code, the expected value or the "
            "claim is wrong",
        ),
        (
            _claim(_record(**FAILS, outdated="its test is gone"), support="contradicted"),
            "it failed for n = 1; n = 2, and its test is gone: run that test again; if it was "
            "wrong and is gone: ykn evidence revoke EV-1 --reason ...",
        ),
        (
            _claim(_record(), scope=None),
            "say in the claim for which cases it holds (its scope); its tests ran for n = 1 or 2",
        ),
        (_claim(scope=None), "say in the claim for which cases it holds (its scope)"),
        (
            _claim(_record(**SKIPPED, skip_reason="not filled in yet")),
            "write what is still ... in tests/test_double.py",
        ),
        (
            _claim(
                _record(**SKIPPED, skip_reason="needs scipy"),
                _record("EV-2", **SKIPPED, skip_reason="slow"),
            ),
            "run its test, which has no verdict yet (needs scipy; slow): "
            "tests/test_double.py::test_EV-1; tests/test_double.py::test_EV-2",
        ),
        (
            _claim(_record(**SKIPPED)),
            "run its test, which has no verdict yet: tests/test_double.py::test_EV-1",
        ),
        (
            _claim(_record(applicability="stale")),
            "the code or its test has changed since it was shown; run the test again: "
            "tests/test_double.py::test_EV-1",
        ),
        (
            _claim(_record(excluded_by="trust")),
            "a test passed and does not count: record it in CI with the attestation key, or have "
            "someone else review it",
        ),
        (
            _claim(_record(scope={"m": {"points": [1]}})),
            "a test may show it for n = 1; n = 2 and does not say so: name each input with "
            "observe_scenario(...) in the test",
        ),
        (_claim(), "it needs a test for n = 1 or 2"),
        (_claim(_record(), requirement=REVIEW), "it needs a reading of the source"),
        (
            _claim(scope={"n": {"interval": [1, 9000]}}, requirement={"kind": "formal_proof"}),
            "it needs a machine-checked proof for n from 1 to 9000",
        ),
        (
            _claim(_record(), support="review_required", held=["doubt D-1 is open: too few"]),
            "settle this: doubt D-1 is open: too few",
        ),
        (
            _claim(_record(disputed=["by A"]), support="review_required"),
            f"see what speaks against it: ykn verification explain --claim '{CLAIM}'",
        ),
        (
            _claim(_record(**FAILS), _record("EV-2"), support="review_required"),
            "it fails in tests/test_double.py for n = 1; n = 2: find out whether the code, the "
            "expected value or the claim is wrong",
        ),
    ],
)
def test_a_gap_has_one_next_step(claim: dict[str, Any], says: str) -> None:
    assert _next(claim) == says


def test_the_groups_in_their_order() -> None:
    shown = _claim(_record(), claim_id="a#shown", support="supported")
    wrong = _claim(_record(**FAILS), claim_id="a#wrong", support="contradicted")
    asks = _claim(_record(), claim_id="a#asks", support="review_required", held=["it is open"])
    claims = [wrong, asks, _claim(claim_id="a#hole"), shown]
    lines = progress(claims)
    assert [line for line in lines if line and not line.startswith(" ")] == [
        "Shown (1)",
        "Not shown yet (1)",
        "Something speaks against it (2)",
    ]
    assert lines[:3] == [
        "Shown (1)",
        "  doubles exactly",
        "    Shown in both cases, n = 1 or 2.  [a#shown]",
    ]
    assert lines[3] == ""  # and what is shown has nothing to do next
    assert lines[-1] == "    next: settle this: it is open"
    assert progress([]) == []


def test_many_claims_are_counted_and_not_all_listed() -> None:
    claims = [_claim(claim_id=f"a#c{i}") for i in range(MOST + 3)]
    lines = progress(claims)
    assert lines[0] == f"Not shown yet ({MOST + 3})"
    assert sum("[a#c" in line for line in lines) == MOST
    assert lines[-1] == "  ... and 3 more: ykn verification coverage"
    assert not any("more" in line for line in progress(claims[:MOST]))


def test_lines_for_a_terminal() -> None:
    long = "the total of the terms of the series " * 6
    scope = {"a": {"points": [1234567.5]}}
    claims = [
        _claim(_record(scope=scope), proposition=long, scope=scope, support="supported"),
        _claim(_record(disputed=["x"]), claim_id="a" * 90 + "#b", support="review_required"),
    ]
    lines = progress(claims)
    assert all(len(line) <= 92 for line in lines if "a" * 90 not in line)
    assert "    Shown for a = 1234567.5.  [pkg.arith.double#exact]" in lines  # can be copied
    assert f"          ykn verification explain --claim '{'a' * 90}#b'" in lines  # in one piece
    assert "\N{NO-BREAK SPACE}" not in "".join(lines)
