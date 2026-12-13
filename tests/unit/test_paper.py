"""``paper.md`` of the export package (external review P6)."""

from __future__ import annotations

from typing import Any

from ykn.reporting.package import FORMAT_FILES, parse_formats, render_files
from ykn.reporting.paper import to_paper


def snapshot() -> dict[str, Any]:
    cond = {"id": "A.gaussian", "kind": "analytic", "description": "inputs are Gaussian"}
    return {
        "export": {"policy": "development", "catalog_digest": "sha256:" + "a" * 64},
        "project": {"name": "demo", "version": "1.0", "commit": "abc123", "work_tree": "clean"},
        "methods": [
            {"method_id": "d.m.lin", "conditions": [cond, {"id": "A.linear", "kind": "analytic"}]},
            {"method_id": "d.m.ut", "conditions": [cond]},
        ],
        "citations": [
            {"method_id": "d.m.lin", "reference_id": "REF-A", "locator": "eq. 3", "resolved": True},
            {"method_id": "d.m.ut", "reference_id": "REF-B", "locator": None, "resolved": False},
        ],
        "lineage": [
            {
                "run_id": "RUN-1",
                "output": "mean",
                "report": {
                    "trace_complete": True,
                    "reason": None,
                    "reasons": [],
                    "methods": ["d.m.lin"],
                    "citations": [
                        {"reference_id": "REF-A", "method_id": "d.m.lin", "locator": "eq. 3"}
                    ],
                },
            },
            {
                "run_id": "RUN-1",
                "output": "cov",
                "report": {
                    "trace_complete": False,
                    "reason": "opaque_call",
                    "reasons": ["opaque_call"],
                    "methods": ["d.m.ut"],
                    "citations": [],
                },
            },
        ],
        "claims": [
            {
                "claim_id": "d.m.lin#exact",
                "support": "supported",
                "evidence": [
                    {"kind": "formal_proof", "outcome": "pass", "applicability": "applicable"}
                ],
            },
            {
                "claim_id": "d.m.ut#accurate",
                "support": "unsupported",
                "required_evidence": ["benchmark: missing"],
                "obligations": {"alternatives": [["benchmark"], ["code_test", "formal_proof"]]},
                "evidence": [{"kind": "formal_proof", "outcome": "pass", "applicability": "stale"}],
            },
        ],
        "audit": {"policy": "development"},
    }


def test_paper_tables_say_what_they_show() -> None:
    text = to_paper(snapshot())
    assert "Table 1. Lineage complete for 1 of 2 recorded results" in text
    assert "Table 2. 2 declared assumptions, 1 shared by more than one method" in text
    assert "Table 3. 1 of 2 claims supported under the development policy" in text
    assert "Table 4. 4 open items" in text


def test_problem_rows_come_first() -> None:
    lines = to_paper(snapshot()).splitlines()
    results = [line for line in lines if line.startswith("| mean") or line.startswith("| cov")]
    assert results[0].startswith("| cov")  # incomplete lineage first
    claims = [line for line in lines if line.startswith("| d.m.")]
    assert claims[0].startswith("| d.m.ut\\#accurate | unsupported")
    shared = next(line for line in lines if line.startswith("| A.gaussian"))
    assert "d.m.lin, d.m.ut" in shared


def test_matrix_cells_and_open_items() -> None:
    text = to_paper(snapshot())
    assert "| d.m.lin\\#exact | supported | pass/applicable |" in text
    assert "pass/stale" in text
    assert "benchmark or code\\_test+formal\\_proof" in text
    assert "locator pending" in text
    assert "reference not in store" in text
    assert "lineage incomplete" in text


def test_missing_values_are_a_dash_and_the_package_has_the_file() -> None:
    data = snapshot()
    data["methods"][1]["conditions"] = []
    text = to_paper(data)
    assert "| A.gaussian | analytic | inputs are Gaussian | d.m.lin |" in text
    assert parse_formats(["paper"]) == ["paper"]
    assert FORMAT_FILES["paper"] == ("paper.md",)
    files, _ = render_files(data, ["paper"])
    assert files["paper.md"].decode("utf-8") == text


def test_empty_snapshot() -> None:
    data = snapshot()
    data.update(methods=[], citations=[], lineage=[], claims=[])
    text = to_paper(data)
    assert "Table 1. No recorded result" in text
    assert "Table 4. No open item found" in text
    assert text.count("(none)") == 4
