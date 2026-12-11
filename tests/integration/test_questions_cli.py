"""``ykn method questions`` (ROADMAP P5.2, agents/01_discovery.md).

The key acceptance rule is that a known input is never asked again: once a
condition appears in ``--known`` (with any answer, ``unknown`` included) it
leaves the question list. Every ``--json`` answer is validated against
``schemas/questions_response.schema.json``. The scanned project is never
imported.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.catalog.query import QueryError
from ykn.catalog.questions import generate_questions, parse_known
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main

ROOT = Path(__file__).resolve().parents[2]
jsonschema = pytest.importorskip("jsonschema")
SCHEMA = json.loads((ROOT / "schemas/questions_response.schema.json").read_text("utf-8"))
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)


def _condition(cid: str, kind: str, checker: str | None = None) -> str:
    return (
        f'{{"id": "{cid}", "kind": "{kind}", "description": "{cid} holds", '
        f'"checker": {json.dumps(checker) if checker else None}}}'
    )


def _method(name: str, conditions: list[str], capabilities: str) -> str:
    return f"""
@scientific_method(
    "example.q.{name}",
    operation="uq.covariance.propagate",
    summary="method {name}",
    inputs=[{{"name": "x", "semantic": "covariance", "shape": ["n", "n"], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "covariance", "shape": ["n", "n"], "unit": None}}],
    conditions=[{", ".join(conditions)}],
    capabilities={capabilities},
    limitations=[],
    required_claims=[
        {{"claim_id": "example.q.{name}#exact", "proposition": "exact",
          "requirement": {{"kind": "formal_proof"}}}},
    ],
)
@source("REF-A", where="eq. 1")
def {name}(x):
    return x
"""


SHARED = _condition("A.linear", "analytic")
MODULE = (
    'raise RuntimeError("never import this module")\n'
    "from ykn import scientific_method, source\n"
    + _method("a", [SHARED, _condition("C.iid", "empirical")], '{"deterministic": True}')
    + _method(
        "b",
        [SHARED, _condition("C.psd", "executable", "covariance.psd")],
        '{"deterministic": True}',
    )
    + _method("c", [_condition("C.regime", "intended_use")], '{"deterministic": False}')
    + _method("plain", [], '{"deterministic": True}')
)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "q.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["catalog", "build"]) == ExitCode.OK
    return tmp_path


def ask(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(["method", "questions", *argv, "--json"])
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    if code == ExitCode.OK:
        errors = [e.message for e in VALIDATOR.iter_errors(document)]
        assert errors == [], errors
    return code, document


def ids(document: dict[str, Any]) -> list[str]:
    return [q["condition_id"] for q in document["questions"]]


def test_questions_for_an_operation_group_shared_conditions(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = ask(capsys, "--operation", "uq.covariance", "--limit", "25")
    assert code == ExitCode.OK
    assert ids(doc) == ["A.linear", "C.psd", "C.iid", "C.regime"]
    first = doc["questions"][0]
    assert first["affects"] == ["example.q.a", "example.q.b"]
    assert first["priority"] == 2
    assert first["assessment"] == "expert_review"
    by_id = {q["condition_id"]: q for q in doc["questions"]}
    assert by_id["C.psd"]["assessment"] == "automatic"
    assert by_id["C.psd"]["answer_type"] == "input_data"
    assert "covariance.psd" in by_id["C.psd"]["question"]
    assert by_id["C.iid"]["assessment"] == "user"
    assert by_id["C.regime"]["assessment"] == "user"
    statuses = {c["method_id"]: c["status"] for c in doc["candidates"]}
    assert statuses["example.q.plain"] == "compatible"


def test_a_known_input_is_never_asked_again(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ("--operation", "uq.covariance", "--limit", "25")
    _, before = ask(capsys, *base)
    asked = ids(before)
    for cid in asked:
        for answer in ("pass", "unknown", {"check": "not_applicable", "reason": "rule R1"}):
            known = project / "known.json"
            known.write_text(json.dumps({cid: answer}), encoding="utf-8")
            code, after = ask(capsys, *base, "--known", str(known))
            assert code == ExitCode.OK
            assert cid not in ids(after), (cid, answer)
            assert set(ids(after)) == set(asked) - {cid}
            if answer == "unknown":
                assert after["answered_unknown"] == [cid]
            else:
                assert after["answered"] == [cid]
    # Answering every question leaves nothing to ask; a task contract works too.
    contract = {"known": dict.fromkeys(asked, "pass")}
    (project / "task.json").write_text(json.dumps(contract), encoding="utf-8")
    code, done = ask(capsys, *base, "--known", str(project / "task.json"))
    assert (code, done["questions"], done["total"]) == (ExitCode.OK, [], 0)


def test_a_failed_condition_drops_its_candidate(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    known = project / "known.json"
    known.write_text(json.dumps({"C.iid": "fail"}), encoding="utf-8")
    code, doc = ask(capsys, "--operation", "uq.covariance", "--known", str(known))
    assert code == ExitCode.OK
    by_id = {q["condition_id"]: q for q in doc["questions"]}
    assert by_id["A.linear"]["affects"] == ["example.q.b"]
    assert any("incompatible" in w for w in doc["warnings"])


def test_one_method_pagination_and_cursor_binding(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = ask(capsys, "example.q.b")
    assert ids(doc) == ["C.psd", "A.linear"]
    pages: list[str] = []
    cursor: str | None = None
    while True:
        extra = ("--cursor", cursor) if cursor else ()
        code, page = ask(capsys, "--operation", "uq.covariance", "--limit", "1", *extra)
        assert code == ExitCode.OK
        assert page["truncated"] is (page["next_cursor"] is not None)
        pages += ids(page)
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert pages == ["A.linear", "C.psd", "C.iid", "C.regime"]
    _, first = ask(capsys, "--operation", "uq.covariance", "--limit", "1")
    code, doc = ask(capsys, "example.q.a", "--limit", "1", "--cursor", first["next_cursor"])
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_cursor")


def test_requirements_and_usage_errors(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = ask(capsys, "--operation", "uq.covariance", "--require", "batched=true")
    assert code == ExitCode.OK
    gaps = {(g["method_id"], g["item"]) for g in doc["metadata_gaps"]}
    assert ("example.q.plain", "capability:batched") in gaps
    assert not any(q["condition_id"].startswith("capability:") for q in doc["questions"])
    code, doc = ask(capsys, "--operation", "uq.covariance", "--require", "deterministic=true")
    assert "C.regime" not in ids(doc)
    code, doc = ask(capsys, "example.q.nope")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "unknown_method")
    code, doc = ask(capsys, "example.q.a", "--operation", "uq.covariance")
    assert code == ExitCode.USAGE_ERROR
    bad = project / "bad.json"
    for text in ('{"C.iid": "maybe"}', '{"not an id": "pass"}', "[1]", '{"a": 1, "a": 2}'):
        bad.write_text(text, encoding="utf-8")
        code, doc = ask(capsys, "example.q.a", "--known", str(bad))
        assert code == ExitCode.USAGE_ERROR, text
    unused = project / "unused.json"
    unused.write_text('{"C.other": "pass"}', encoding="utf-8")
    code, doc = ask(capsys, "example.q.a", "--known", str(unused))
    assert doc["unused_known"] == ["C.other"]
    assert main(["method", "questions", "example.q.a"]) == ExitCode.OK
    assert "C.iid" in capsys.readouterr().out


def test_library_rejects_bad_known_and_limits() -> None:
    catalog = Catalog({"digest": "sha256:" + "0" * 64, "methods": []}, "<memory>")
    with pytest.raises(QueryError):
        parse_known({"C.x": {"check": "not_applicable"}})
    with pytest.raises(QueryError):
        generate_questions(catalog, operation="uq", limit=0)
    page = generate_questions(catalog, operation="uq")
    assert page.total == 0
    assert page.next_cursor is None
