"""The shared parity tables of the native kernel agree with the Python reference.

``native/tests/parity/*.json`` hold inputs and the answers of
``ykn.evidence.scope`` and ``ykn.evidence.support``; the Rust test
``native/crates/kernel/tests/parity.rs`` reads the same files (ADR-0009: the
Python implementation stays the reference of a native port). This test guards
the tables: an answer may change only together with the reference.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.evidence.regions import parts, refutes
from ykn.evidence.scope import applicability, contains
from ykn.evidence.support import claim_status

TABLES = Path(__file__).resolve().parents[2] / "native" / "tests" / "parity"


def _cases(name: str) -> list[dict[str, Any]]:
    doc = json.loads((TABLES / name).read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = doc["cases"]
    return cases


SCOPE = _cases("scope_cases.json")
DECISION = _cases("decision_cases.json")


def _outcome(call: Any) -> dict[str, Any]:
    try:
        value = call()
    except Exception as exc:  # the class name is part of the table
        return {"raises": type(exc).__name__}
    return {"expected": value}


def _answer(case: dict[str, Any]) -> dict[str, Any]:
    if case["op"] == "contains":
        return _outcome(lambda: contains(case["evidence"], case["request"]))
    if case["op"] == "parts":  # the distinct sets of scopes that cover a part (ADR-0032)

        def cut() -> list[list[int]] | None:
            found = parts(case["target"], case["scopes"])
            return None if found["limit"] else sorted(p["by"] for p in found["parts"])

        return _outcome(cut)
    if case["op"] == "refutes":  # the request is the claim's target (ADR-0022)
        return _outcome(lambda: refutes(case["request"], case["evidence"]))
    assert case["op"] == "applicability", case["id"]
    return _outcome(
        lambda: applicability(
            case["evidence"],
            case["request"],
            evidence_revision=case["evidence_revision"],
            subject_revision=case["subject_revision"],
        )
    )


def _decision(case: dict[str, Any]) -> dict[str, Any]:
    def call() -> dict[str, Any]:
        covering = case.get("parts", ())
        status, reasons = claim_status(case["requirement"], case["evidence"], covering)
        return {"status": status, "reasons": reasons}

    return _outcome(call)


def _recorded(case: dict[str, Any]) -> dict[str, Any]:
    keys = [k for k in ("expected", "raises") if k in case]
    assert len(keys) == 1, case["id"]
    return {keys[0]: case[keys[0]]}


def test_tables_are_large_enough_and_unique() -> None:
    assert len(SCOPE) >= 60
    assert len(DECISION) >= 40
    for cases in (SCOPE, DECISION):
        ids = [c["id"] for c in cases]
        assert len(ids) == len(set(ids))
        assert all(c.get("doc") for c in cases)


@pytest.mark.parametrize("case", SCOPE, ids=[c["id"] for c in SCOPE])
def test_scope_table_matches_reference(case: dict[str, Any]) -> None:
    assert _answer(case) == _recorded(case)


@pytest.mark.parametrize("case", DECISION, ids=[c["id"] for c in DECISION])
def test_decision_table_matches_reference(case: dict[str, Any]) -> None:
    assert _decision(case) == _recorded(case)
