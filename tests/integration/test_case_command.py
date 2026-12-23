"""Doubts in the audit and the assurance case made from it (ADR-0030).

The case is checked against the validation rules that gsn2x documents (``doc/src/checks.md``
and ``src/gsn/validation.rs``, commit 9effad8), written again here. Where the GSN Community
Standard (version 1, section 1.2.5) lists fewer links than gsn2x takes, the shorter list is
used: a strategy rests on goals only. How gsn2x formats a text is written again here as well.
The tests at the end run the tool itself; they are skipped where no ``gsn2x`` is installed.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import string
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from ykn import cli
from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.evidence.audit import run_audit
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision
from ykn.evidence.worktree import WorkTreeState
from ykn.reporting import case as case_module
from ykn.reporting.case import UnknownSubject, build_case, case_markdown, gsn_remarks, to_gsn
from ykn.reporting.markdown import md_escape

CLEAN = WorkTreeState("clean", (), "0" * 40, None)
FIELD, ORBIT, WHOLE = "lunar.field#accuracy", "lunar.orbit#growth", "lunar.position"

METHOD = """
@scientific_method(
    "{method}", operation="{method}", summary="a step",
    inputs=[{{"name": "x", "semantic": "x", "shape": [], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "y", "shape": [], "unit": None}}],
    conditions=[{conditions}], capabilities={{"deterministic": True}}, limitations=[],
    required_claims=[{{"claim_id": "{claim}", "proposition": "{claim} | *holds* <b>",
        "requirement": {requirement}}}],
)
def {name}(x):
    return x
"""
REQUIREMENTS = {
    FIELD: {"kind": "certified_numeric_bound"},
    ORBIT: {
        "all_of": [
            {"kind": "certified_numeric_bound"},
            {"any_of": [{"kind": "code_test"}, {"kind": "benchmark"}]},
        ]
    },
}
SCOPES: dict[str, dict[str, Any]] = {
    FIELD: {"altitude": {"interval": [10, 200]}},
    ORBIT: {"da": {"interval": [0, 10]}},
}
COMPOSITION: dict[str, Any] = {
    "schema": "ykn-composition/1",
    "composition_id": WHOLE,
    "proposition": "the position error is at most 1 m",
    "scope": {"altitude": {"interval": [20, 100]}},
    "components": [
        {
            "claim_id": FIELD,
            "gives": ["da"],
            "guarantee": [
                {"terms": {"da": 1}, "op": ">=", "value": 0},
                {"terms": {"da": 1}, "op": "<=", "value": 1},
            ],
        },
        {
            "claim_id": ORBIT,
            "gives": ["dr"],
            "guarantee": [{"terms": {"dr": 1, "da": -0.5}, "op": "<=", "value": 0.2}],
        },
    ],
    "guarantee": [{"terms": {"dr": 1}, "op": "<=", "value": 1}],
}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nclaims = ["claims/*.claims.json"]\n'
        'compositions = ["claims/*.composition.json"]\ndoubts = ["claims/*.doubts.json"]\n'
        'accepted-common-causes = ["lapack"]\n',
        encoding="utf-8",
    )
    source = "from ykn import scientific_method\n"
    claims = []
    for claim, requirement in REQUIREMENTS.items():
        method = claim.partition("#")[0]
        smooth = '{"id": "A.smooth", "kind": "analytic", "description": "s", "checker": None}'
        source += METHOD.format(
            method=method,
            name=method.rpartition(".")[2],
            claim=claim,
            requirement=json.dumps(requirement),
            conditions=smooth if claim == FIELD else "",
        )
        claims.append(
            {
                "schema_version": "1.0",
                "claim_id": claim,
                "subject": {"kind": "method", "id": method},
                "proposition": f"{claim} | *holds* <b>",
                "scope": SCOPES[claim],
                "requirement": requirement,
            }
        )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lunar.py").write_text(source, encoding="utf-8")
    (tmp_path / "claims").mkdir()
    (tmp_path / "claims" / "lunar.claims.json").write_text(json.dumps(claims), encoding="utf-8")
    (tmp_path / "claims" / "p.composition.json").write_text(
        json.dumps(COMPOSITION), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _record(root: Path, claim: str, kind: str, outcome: str = "pass", **changes: Any) -> str:
    built = build_catalog(collect_inputs(load_config(cwd=root)).sources).catalog
    assert built is not None
    method = claim.partition("#")[0]
    entry = next(m for m in built["methods"] if m["method_id"] == method)
    log = EvidenceLog(root)
    tag = f"{claim} {kind} {outcome} {sorted(changes.items())}"
    uri, digest = log.write_artifact(tag.encode(), "txt")
    evidence = Evidence.create(
        **{
            "claim_id": claim,
            "kind": kind,
            "outcome": outcome,
            "subject_revision": subject_revision(entry),
            "scope": SCOPES[claim]
            if kind == "certified_numeric_bound"
            else {"da": {"points": [1]}},
            "oracle": {"kind": "certified_bound", "revision": "tool 1"},
            "artifact_uri": uri,
            "artifact_digest": digest,
            "trust": "self_declared",
            "producer": "test",
            "reviewer": None,
            "executed_at": "2026-12-22T10:00:00Z",
            **changes,
        }
    )
    log.record(evidence, reason="test", source="test", at=None)
    return evidence.evidence_id


def _supported(root: Path) -> tuple[str, str, str]:
    """Every claim supported; the orbit claim is about one value so that a test covers it."""
    SCOPED = {"da": {"points": [1]}}
    path = root / "claims" / "lunar.claims.json"
    claims = json.loads(path.read_text(encoding="utf-8"))
    claims[1]["scope"] = SCOPED
    path.write_text(json.dumps(claims), encoding="utf-8")
    composition = json.loads(json.dumps(COMPOSITION))
    composition["components"][0]["guarantee"][0]["value"] = 1  # da is 1, the value tested
    (root / "claims" / "p.composition.json").write_text(json.dumps(composition), encoding="utf-8")
    shared = {"kind": "certified_bound", "revision": "t", "shared_dependencies": ["lapack"]}
    return (
        _record(root, FIELD, "certified_numeric_bound", oracle=shared),
        _record(root, ORBIT, "certified_numeric_bound", scope=SCOPED),
        _record(root, ORBIT, "code_test"),
    )


def _doubt(root: Path, *doubts: dict[str, Any]) -> None:
    document = {"schema": "ykn-doubts/1", "doubts": list(doubts)}
    (root / "claims" / "x.doubts.json").write_text(json.dumps(document), encoding="utf-8")


def _open(about: str, name: str = "D-1") -> dict[str, Any]:
    return {
        "id": name,
        "about": about,
        "doubt": "the points lie on the grid",
        "raised_by": "a reader",
        "status": "open",
    }


def _report(root: Path, policy: str = "development") -> dict[str, Any]:
    return run_audit(load_config(cwd=root), policy=policy, work_tree=CLEAN).to_dict()


def _state(report: dict[str, Any]) -> dict[str, str]:
    found = {c["claim_id"]: c["support"] for c in report["claims"]}
    return {**found, **{c["composition_id"]: c["verdict"] for c in report["compositions"]}}


def _codes(report: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {d["code"]: (d["severity"], d["message"]) for d in report["diagnostics"]}


# --- doubts in the audit --------------------------------------------------------------------


def test_an_open_doubt_keeps_a_claim_and_what_rests_on_it_open(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _supported(project)
    fine = {FIELD: "supported", ORBIT: "supported", WHOLE: "holds"}
    assert _state(_report(project)) == fine
    ask = ["verification", "assertable", "--claim", ORBIT, "--at", "da=1"]
    assert main(ask) == ExitCode.OK

    _doubt(project, _open(ORBIT))
    report = _report(project)
    assert _state(report) == {FIELD: "supported", ORBIT: "review_required", WHOLE: "open"}
    why = "doubt D-1 is open: the points lie on the grid"
    assert _codes(report)["SE4022"] == ("warning", why)
    row = next(c for c in report["claims"] if c["claim_id"] == ORBIT)
    assert (row["reasons"], row["held"]) == ([why], [why])
    capsys.readouterr()
    assert main(ask) == ExitCode.POLICY_VIOLATION  # not even at a point that was tested
    assert why in capsys.readouterr().out
    # a doubt about the whole leaves its parts alone
    _doubt(project, _open(WHOLE))
    report = _report(project)
    assert _state(report) == {**fine, WHOLE: "open"}
    assert report["compositions"][0]["reasons"] == [why]


def test_a_doubt_about_some_cases_leaves_the_others_alone(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _supported(project)
    ask = ["verification", "assertable", "--claim", FIELD]
    high = {"altitude": {"interval": [150, 200]}}
    _doubt(project, {**_open(FIELD), "scope": high})
    row = next(c for c in _report(project)["claims"] if c["claim_id"] == FIELD)
    assert (row["support"], row["held_over"]) == (
        "review_required",  # the claim is about every altitude, the doubtful ones included
        [high],
    )
    assert main([*ask, "--at", "altitude=50"]) == ExitCode.OK
    capsys.readouterr()
    for at in (["--at", "altitude=150"], ["--at", "altitude=170"], []):
        assert main([*ask, *at]) == ExitCode.POLICY_VIOLATION
        assert "doubt D-1 is open at altitude interval [150, 200]" in capsys.readouterr().out
    assert main(["verification", "case", "--about", FIELD]) == ExitCode.OK
    said = capsys.readouterr().out
    assert "the points lie on the grid at altitude interval" in said

    # one about cases that the claim does not speak of is only noted
    _doubt(project, {**_open(FIELD), "scope": {"altitude": {"interval": [300, 400]}}})
    report = _report(project)
    assert (_state(report)[FIELD], _codes(report)) == ("supported", {})
    assert (
        "doubts about cases outside the target of their claim: "
        f"D-1 about {FIELD} at altitude interval [300, 400]"
    ) in report["notes"]
    capsys.readouterr()
    assert main(["verification", "case", "--about", FIELD]) == ExitCode.OK
    said = capsys.readouterr().out
    assert "D-1 about" in said  # among the notes
    assert "the points lie on the grid" not in said  # and not against the claim
    # a doubt about a composition speaks of the whole, whatever it names
    _doubt(project, {**_open(WHOLE), "scope": {"altitude": {"interval": [300, 400]}}})
    assert _state(_report(project))[WHOLE] == "open"


def test_an_answer_lasts_as_long_as_its_evidence(project: Path) -> None:
    _, _, test = _supported(project)
    answer = {"answer": "random points agree", "answered_by": "owner"}
    _doubt(project, {**_open(FIELD), **answer, "status": "answered", "evidence": [test]})
    assert _state(_report(project))[FIELD] == "supported"
    EvidenceLog(project).revoke(test, reason="wrong seed", source="owner", at=None)
    report = _report(project)
    assert _state(report)[FIELD] == "review_required"
    assert f"because {test} no longer counts" in _codes(report)["SE4022"][1]


def test_an_accepted_doubt_stays_visible(project: Path) -> None:
    _supported(project)
    answer = {"answer": "the grid is dense", "answered_by": "owner"}
    _doubt(project, {**_open(FIELD), **answer, "status": "accepted"})
    report = _report(project)
    assert (_state(report)[FIELD], _codes(report)) == ("supported", {})
    assert not any("left standing" in n for n in report["notes"])
    assert (
        f"doubts that a person left standing: D-1 about {FIELD} (by owner: the grid is dense)"
        in _report(project, "release")["notes"]
    )


def test_a_doubt_that_cannot_be_read_may_be_an_open_one(project: Path) -> None:
    _supported(project)
    path = project / "claims" / "x.doubts.json"
    for text in ("{", '{"schema": "ykn-doubts/1", "doubts": [{}]}'):
        path.write_text(text, encoding="utf-8")
        report = _report(project)
        assert _codes(report)["SE1001"][0] == "error"
        assert _state(report)[FIELD] == "review_required"
        assert "claims/x.doubts.json cannot be read" in report["claims"][0]["held"][0]
    _doubt(project, _open(FIELD), _open(ORBIT))
    assert _codes(_report(project))["SE1001"] == ("error", "doubt D-1 is recorded twice")
    _doubt(project, _open("lunar.typo#x"))
    report = _report(project)
    assert _codes(report)["SE1001"][1].startswith("doubt D-1 is about 'lunar.typo#x', no claim")


# --- the case -------------------------------------------------------------------------------


def _check_gsn(nodes: dict[str, dict[str, Any]]) -> None:
    """The rules V01-V06, V10, V12 and C01-C04, C08, C13, C14 of gsn2x, links as in the standard."""
    prefixes = ("CG", "G", "CSn", "Sn", "S", "C", "A", "J")  # as gsn2x tries them

    def kind(name: str) -> str:
        return next(p for p in prefixes if name.startswith(p))

    allowed = {
        "supportedBy": {
            "G": {"G", "S", "Sn"},
            "S": {"G"},
            "CG": {"CG", "CSn"},
        },
        "inContextOf": {"G": {"J", "A", "C"}, "S": {"J", "A", "C"}},
    }
    top = set(nodes)
    for name, node in nodes.items():
        assert set(node) <= {"text", "charWrap", "undeveloped", "challenges", "defeated", *allowed}
        assert isinstance(node["text"], str)
        assert node["text"]
        for relation, rules in allowed.items():
            listed = node.get(relation, [])
            assert len(set(listed)) == len(listed), name
            assert name not in listed
            assert {kind(other) for other in listed} <= rules.get(kind(name), set()), name
            assert set(listed) <= set(nodes)
            top -= set(listed)
        if kind(name) in ("G", "S"):
            assert bool(node.get("supportedBy")) is not node.get("undeveloped", False), name
        if "challenges" in node:
            assert kind(name) in ("CG", "CSn")
            assert node["challenges"] in set(nodes) - {name}
            top.discard(name)
        if node.get("defeated"):
            assert any(other.get("challenges") == name for other in nodes.values()), name
    (root,) = top
    assert kind(root) == "G"
    done: set[str] = set()

    def visit(name: str, path: tuple[str, ...]) -> None:
        assert name not in path, "a cycle"
        done.add(name)
        node = nodes[name]
        for other in (*node.get("supportedBy", ()), *node.get("inContextOf", ())):
            visit(other, (*path, name))
        for other, against in nodes.items():
            if against.get("challenges") == name:
                visit(other, (*path, name))

    visit(root, ())
    assert done == set(nodes)


def _texts(case: dict[str, Any], kind: str) -> list[str]:
    return [e["text"] for e in case["elements"] if e["type"] == kind]


def test_a_case_with_nothing_open(project: Path) -> None:
    field, bound, test = _supported(project)
    case = build_case(_report(project), [WHOLE])
    _check_gsn(to_gsn(case))
    assert (case["open"], case["standing"]) == ([], [])
    root = next(e for e in case["elements"] if e["id"] == case["root"])
    assert (root["about"], root["status"]) == (WHOLE, "holds")
    assert {e["about"] for e in case["elements"] if e["type"] == "Solution"} == {field, bound, test}
    assumed = _texts(case, "Assumption")
    assert "A.smooth holds: a condition of the method, not checked by the audit" in assumed
    assert any(
        t.startswith("lapack is right") and t.endswith("(accepted by the project)") for t in assumed
    )
    assert f"{ORBIT} says: dr - 0.5*da <= 0.2" in assumed
    assert f"altitude does not matter to {ORBIT}" in assumed
    assert any(
        t.startswith("dr <= 0.7 follows from 0.5 x (") for t in _texts(case, "Justification")
    )
    lines = case_markdown(case).splitlines()
    assert "None of the points the audit looks at is open." in lines
    assert f"commit {'0' * 40} (work tree clean)" in lines[2]
    contexts = _texts(case, "Context")
    assert "Where: altitude within [20, 100]" in contexts
    assert any(t.startswith("Of: lunar.field at sha256:") for t in contexts)
    lacking = next(t for t in contexts if t.startswith("Not shown for the whole target: "))
    assert "physical validation" in lacking
    assert "applicability" not in lacking
    depth = {
        n: len(x) - len(x.lstrip())
        for x in lines
        for n in ("G1", "S1", "G2", "S2", "G3", "Sn1")
        if f"- **{n}**" in x
    }
    assert depth == {"G1": 0, "S1": 2, "G2": 4, "S2": 6, "G3": 8, "Sn1": 10}
    asked = "certified_numeric_bound and (code_test or benchmark)"
    assert f"By the evidence its requirement asks for: ({asked})" in _texts(case, "Strategy")
    by_kind = {
        e["text"]: [case["elements"][_place(case, name)]["about"] for name in e["supported_by"]]
        for e in case["elements"]
        if e["type"] == "Goal" and "about" not in e
    }
    assert by_kind == {
        f"{FIELD} is shown by certified_numeric_bound over its whole target": [field],
        f"{ORBIT} is shown by certified_numeric_bound over its whole target": [bound],
        f"{ORBIT} is shown by code_test over its whole target": [test],
    }
    assert f"Record {test}: passing code_test, self_declared" in _texts(case, "Solution")


def _place(case: dict[str, Any], name: str) -> int:
    return next(i for i, e in enumerate(case["elements"]) if e["id"] == name)


def test_what_speaks_against_a_claim_is_in_its_case(project: Path) -> None:
    _supported(project)
    bad = _record(project, ORBIT, "benchmark", "fail")
    answer = {"answer": "random points agree", "answered_by": "owner"}
    _doubt(
        project,
        _open(FIELD),
        {**_open(FIELD, "D-2"), **answer, "status": "answered", "evidence": [bad]},
        {**_open(WHOLE, "D-3"), **answer, "status": "accepted"},
    )
    case = build_case(_report(project), [WHOLE])
    _check_gsn(to_gsn(case))
    against = _texts(case, "CounterGoal")
    assert "It fails in its target" in against
    assert "the points lie on the grid (D-1, raised by a reader)" in against
    assert any("(D-2, raised by a reader): reopened" in t for t in against)
    assert any(
        t.startswith(f"{bad}: benchmark failed at da within {{1}}")
        for t in _texts(case, "CounterSolution")
    )
    assert len(case["open"]) == 3
    (standing,) = case["standing"]
    assert standing["text"].endswith("Left standing: random points agree (owner)")
    text = case_markdown(case)
    assert "## Open points (3)" in text
    assert "## Doubts left standing (1)" in text
    # a point names the claim or composition it is about, not only an element of the argument
    about = {e["id"]: e.get("about") for e in case["elements"]}
    listed = [line for line in text.splitlines() if " (about " in line]
    assert len(listed) == len(case["open"]) + len(case["standing"])
    for line, point in zip(listed, [*case["open"], *case["standing"]], strict=True):
        subject = md_escape(str(about[point["about"]]), 100)
        assert line.startswith(f"- **{point['element']}** (about {point['about']}, {subject}): ")
    root = next(line for line in text.splitlines() if line.startswith("- **G1**"))
    assert "[open]" in root
    indent = {
        name: len(line) - len(line.lstrip())
        for line in text[text.index("## Argument") :].splitlines()
        for name in about
        if line.lstrip().startswith((f"- **{name}**", f"- _against it_ **{name}**"))
    }
    challenged = {e["id"]: e["challenges"] for e in case["elements"] if "challenges" in e}
    assert challenged
    assert all(indent[name] == indent[target] + 2 for name, target in challenged.items())
    assert "<b>" not in text  # text of the project is escaped
    assert "\\| \\*holds\\* &lt;b&gt;" in text


def test_a_contradicted_claim_is_defeated_by_its_failure(project: Path) -> None:
    bad = _record(project, FIELD, "certified_numeric_bound", "fail")
    _doubt(project, _open(FIELD))
    log = EvidenceLog(project)
    (log.events_dir / "EE-0000000000000000.json").write_text("{}", encoding="utf-8")
    report = _report(project)
    assert _state(report)[FIELD] == "contradicted"
    case = build_case(report, [FIELD])
    _check_gsn(to_gsn(case))
    assert next(e for e in case["elements"] if e["id"] == case["root"])["defeated"] is True
    assert [t.partition(":")[0] for t in _texts(case, "CounterSolution")] == [bad]
    against = _texts(case, "CounterGoal")
    assert sum(t.startswith("the evidence log is incomplete (SE1001)") for t in against) == 1
    assert sum("(D-1, raised by a reader)" in t for t in against) == 1
    assert len(case["open"]) == len(against) + 1  # and the evidence that is missing


def test_what_a_study_or_a_contract_does_not_state_is_said(project: Path) -> None:
    _supported(project)
    report = _report(project)
    row = next(c for c in report["claims"] if c["claim_id"] == FIELD)
    row["rests_on"]["conditions"] = None
    row["evidence"][0]["study"] = {
        "kind": "nees",
        "verdict": "conditional",
        "reasons": ["the samples are not stated to be independent"],
    }
    case = build_case(report, [FIELD])
    _check_gsn(to_gsn(case))
    assert "The conditions of lunar.field are not declared" in _texts(case, "Assumption")
    assert _texts(case, "CounterGoal") == [
        "Its numbers pass, but: the samples are not stated to be independent"
    ]
    (point,) = case["open"]
    assert next(e for e in case["elements"] if e["id"] == point["about"])["type"] == "Solution"
    row["evidence"][0]["study"]["verdict"] = "verified"
    assert build_case(report, [FIELD])["open"] == []


def test_missing_evidence_is_an_undeveloped_goal(project: Path) -> None:
    _record(project, ORBIT, "certified_numeric_bound")
    case = build_case(_report(project), [ORBIT])
    _check_gsn(to_gsn(case))
    missing = {e["id"]: e["text"] for e in case["elements"] if e.get("undeveloped")}
    assert set(missing.values()) == {
        f"{ORBIT} is shown by code_test over its whole target",
        f"{ORBIT} is shown by benchmark over its whole target",
    }
    assert {(p["element"], p["about"], p["text"]) for p in case["open"]} == {
        (name, case["root"], f"Evidence is missing: {text.split()[4]}: missing")
        for name, text in missing.items()
    }


def test_evidence_that_was_not_asked_for_and_parts_are_said(project: Path) -> None:
    _supported(project)
    report = _report(project)
    row = next(c for c in report["claims"] if c["claim_id"] == ORBIT)
    row["requirement"] = {"all_of": [{"kind": "certified_numeric_bound"}]}
    row["joined"] = {"parts": 2}
    bound, test = (r for r in row["evidence"] if r["supports"])
    if bound["kind"] != "certified_numeric_bound":
        bound, test = test, bound
    bound["applicability"] = "partial"
    case = build_case(report, [ORBIT])
    _check_gsn(to_gsn(case))
    (plan,) = _texts(case, "Strategy")
    assert plan == (
        "By the evidence its requirement asks for: certified_numeric_bound. No record holds the "
        "whole target: each of its 2 parts is shown by the records that hold it"
    )
    texts = _texts(case, "Goal")
    whole = "over its whole target, part by part"
    assert f"{ORBIT} is shown by certified_numeric_bound {whole}" in texts
    unasked = "code_test, which its requirement does not ask for,"
    assert f"{ORBIT} is shown by {unasked} over its whole target" in texts
    assert any(
        t.startswith(f"Record {bound['evidence_id']}: passing certified_numeric_bound for da")
        for t in _texts(case, "Solution")
    )
    second = json.loads(json.dumps(bound))
    second["applicability"] = "applicable"
    row["evidence"].append(second)
    texts = _texts(build_case(report, [ORBIT]), "Goal")
    assert f"{ORBIT} is shown by certified_numeric_bound over its whole target" in texts


def _shown(case: dict[str, Any], claim: str) -> dict[str, list[str] | None]:
    """The goals under the strategy of a claim: the records under each, None for a missing one."""
    named = {e["id"]: e for e in case["elements"]}
    goal = next(e for e in case["elements"] if e.get("about") == claim)
    (plan,) = goal["supported_by"]
    out: dict[str, list[str] | None] = {}
    for name in named[plan]["supported_by"]:
        part = named[name]
        assert part["text"].startswith(f"{claim} is shown by ")
        records = sorted(named[n]["about"] for n in part["supported_by"])
        assert bool(records) is not part.get("undeveloped", False)
        out[part["text"].removeprefix(f"{claim} is shown by ")] = records or None
    return out


def test_records_of_a_part_are_shown_and_the_rest_is_named(project: Path) -> None:
    low = _record(project, FIELD, "certified_numeric_bound", scope=_altitude(10, 50))
    case = build_case(_report(project), [FIELD])
    _check_gsn(to_gsn(case))
    kind = "certified_numeric_bound"
    parts, rest = f"{kind} over parts of its target", f"{kind} at altitude in (50, 200]"
    assert _shown(case, FIELD) == {parts: [low], rest: None}
    text = f"Record {low}: passing {kind} for altitude within [10, 50], self_declared"
    assert text in _texts(case, "Solution")
    (point,) = case["open"]
    assert point["text"] == f"Evidence is missing: {kind}: pass/partial, at altitude in (50, 200]"
    # two halves are the whole target
    high = _record(project, FIELD, "certified_numeric_bound", scope=_altitude(50, 200))
    report = _report(project)
    assert _state(report)[FIELD] == "supported"
    case = build_case(report, [FIELD])
    assert _shown(case, FIELD) == {
        f"{kind} over its whole target, part by part": sorted([low, high])
    }
    assert case["open"] == []
    # with a record of the whole target its parts add nothing
    whole = _record(project, FIELD, "certified_numeric_bound")
    shown = _shown(build_case(_report(project), [FIELD]), FIELD)
    assert shown == {f"{kind} over its whole target": [whole]}


def test_each_kind_says_what_it_lacks(project: Path) -> None:
    three = {"da": {"points": [1, 2, 3]}}
    path = project / "claims" / "lunar.claims.json"
    claims = json.loads(path.read_text(encoding="utf-8"))
    claims[1]["scope"] = three
    path.write_text(json.dumps(claims), encoding="utf-8")
    bound = _record(project, ORBIT, "certified_numeric_bound", scope=three)
    test = _record(project, ORBIT, "code_test")
    bench = _record(project, ORBIT, "benchmark", scope={"da": {"points": [2]}})
    law = _record(project, ORBIT, "independent_numerical_test", scope={"da": {"points": [2, 3]}})
    case = build_case(_report(project), [ORBIT])
    _check_gsn(to_gsn(case))
    unasked = "which its requirement does not ask for"
    assert _shown(case, ORBIT) == {
        "benchmark over parts of its target": [bench],
        "certified_numeric_bound over its whole target": [bound],
        "code_test over parts of its target": [test],
        f"independent_numerical_test, {unasked}, over parts of its target": [law],
        "code_test at da within {3}": None,
        "benchmark at da within {3}": None,
    }
    assert [p["text"] for p in case["open"]] == [
        "Evidence is missing: code_test: pass/partial, at da within {3}",
        "Evidence is missing: benchmark: pass/partial, at da within {3}",
    ]


def test_a_kind_shown_in_parts_is_not_asked_for_again(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    kind = "certified_numeric_bound"
    halves = [
        _record(project, ORBIT, kind, scope={"da": {"interval": span}})
        for span in ([0, 4], [4, 10])
    ]
    report = _report(project)
    row = next(c for c in report["claims"] if c["claim_id"] == ORBIT)
    assert row["support"] == "unsupported"
    assert row["required_evidence"] == ["code_test: missing", "benchmark: missing"]
    assert row["reasons"] == row["required_evidence"]
    assert row["obligations"]["alternatives"] == [["benchmark"], ["code_test"]]
    assert _shown(build_case(report, [ORBIT]), ORBIT) == {
        f"{kind} over its whole target, part by part": sorted(halves),
        "code_test over its whole target": None,
        "benchmark over its whole target": None,
    }
    assert main(["verification", "coverage", "--claim", ORBIT, "--json"]) == ExitCode.OK
    (scenario,) = json.loads(capsys.readouterr().out)["claims"][0]["scenarios"]
    assert scenario["missing"] == [["benchmark"], ["code_test"]]


def _altitude(low: int, high: int) -> dict[str, Any]:
    return {"altitude": {"interval": [low, high]}}


def test_a_part_without_a_claim_is_an_undeveloped_goal(project: Path) -> None:
    _supported(project)
    report = _report(project)
    report["claims"] = [c for c in report["claims"] if c["claim_id"] != ORBIT]
    case = build_case(report, [WHOLE])
    _check_gsn(to_gsn(case))
    (lost,) = [e for e in case["elements"] if e.get("undeveloped")]
    assert lost["text"] == f"{ORBIT} holds"
    assert {"element": lost["id"], "about": "G1", "text": f"No claim {ORBIT} is known"} in case[
        "open"
    ]


def test_a_settled_doubt_is_defeated_by_its_answer(project: Path) -> None:
    _, _, test = _supported(project)
    answer = {"answer": "random points agree", "answered_by": "owner"}
    _doubt(project, {**_open(FIELD), **answer, "status": "answered", "evidence": [test]})
    case = build_case(_report(project), [FIELD])
    _check_gsn(to_gsn(case))
    (doubt,) = [e for e in case["elements"] if e["type"] == "CounterGoal"]
    (reply,) = [e for e in case["elements"] if e["type"] == "CounterSolution"]
    assert (doubt["defeated"], reply["challenges"]) == (True, doubt["id"])
    assert reply["text"] == f"random points agree (owner): {test}"
    assert case["open"] == []


def _random_reports(project: Path) -> Iterator[dict[str, Any]]:
    """Audits of 60 random logs, some with an open doubt."""
    rng = random.Random(30)
    log = EvidenceLog(project)
    for _ in range(60):
        shutil.rmtree(log.directory, ignore_errors=True)
        if rng.random() < 0.5:
            made = list(_supported(project))
        else:
            (project / "claims" / "p.composition.json").write_text(
                json.dumps(COMPOSITION), encoding="utf-8"
            )
            made = []
        for _ in range(rng.randint(0, 4)):
            claim = rng.choice([FIELD, ORBIT])
            kind = (
                "certified_numeric_bound"
                if claim == FIELD
                else rng.choice(["code_test", "benchmark"])
            )
            made.append(_record(project, claim, kind, rng.choice(["pass", "fail", "inconclusive"])))
        for name in made:
            if rng.random() < 0.15:
                rng.choice([log.revoke, log.dispute])(name, reason="r", source="s", at=None)
        _doubt(project, *([_open(rng.choice([FIELD, ORBIT, WHOLE]))] if rng.random() < 0.3 else []))
        yield _report(project, rng.choice(["development", "release"]))


def test_a_claim_that_is_not_supported_has_an_open_point(project: Path) -> None:
    """Random logs: the case is well formed, and nothing the audit holds against a claim is lost."""
    seen: set[tuple[str, ...]] = set()
    for report in _random_reports(project):
        _check_gsn(to_gsn(build_case(report)))
        for subject, state in _state(report).items():
            case = build_case(report, [subject])
            _check_gsn(to_gsn(case))
            assert case_markdown(case)
            records = [
                r for c in report["claims"] if c["claim_id"] == subject for r in c["evidence"]
            ]
            if records:
                counted = [r for r in records if r["counted"]]
                solutions = [e["about"] for e in case["elements"] if e["type"] == "Solution"]
                assert sorted(solutions) == sorted(  # each record once
                    r["evidence_id"]
                    for r in counted
                    if (r["outcome"], r["applicability"]) == ("pass", "applicable")
                )
                failures = [t.partition(":")[0] for t in _texts(case, "CounterSolution")]
                assert sorted(failures) == sorted(
                    r["evidence_id"]
                    for r in counted
                    if r["outcome"] == "fail" and r["applicability"] in ("applicable", "unknown")
                )
            if state not in ("supported", "holds"):
                assert case["open"], (subject, state)
        seen.add(tuple(_state(report).values()))
    assert len(seen) >= 6, seen


def test_a_project_without_claims_has_an_undeveloped_case() -> None:
    report = {
        "policy": "development",
        "as_of": None,
        "catalog_digest": None,
        "work_tree": {"head": None, "status": "unknown"},
        "log": None,
        "claims": [],
        "compositions": [],
        "notes": [],
    }
    case = build_case(report)
    assert [e["id"] for e in case["elements"]] == ["G1"]
    assert to_gsn(case)["G1"]["undeveloped"] is True
    with pytest.raises(UnknownSubject, match="no claim or composition 'x'"):
        build_case(report, ["x"])


def test_a_case_too_long_to_read_is_not_printed(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The case of Uncertis without its records: 101,643 lines, 13 MB on the terminal."""
    _supported(project)
    command = ["verification", "case"]
    assert main(command) == ExitCode.OK
    printed = capsys.readouterr().out
    monkeypatch.setattr(cli, "_LONG_TEXT", len(printed.splitlines()))
    assert main(command) == ExitCode.OK
    assert capsys.readouterr().out == printed
    monkeypatch.setattr(cli, "_LONG_TEXT", len(printed.splitlines()) - 1)
    assert main(command) == ExitCode.OK
    first, second = capsys.readouterr().out.splitlines()
    counts = f" element(s), 0 open point(s): {len(printed.splitlines())} lines"
    assert first.endswith(f"{counts} are too many to read here")
    assert "--about ID" in second
    assert "--output FILE" in second
    # whoever names a subject, a file or JSON gets all of it
    assert main([*command, "--about", WHOLE]) == ExitCode.OK
    assert "## Argument" in capsys.readouterr().out
    assert main([*command, "--output", "case.md"]) == ExitCode.OK
    assert (project / "case.md").read_text(encoding="utf-8") == printed
    capsys.readouterr()
    assert main([*command, "--json"]) == ExitCode.OK
    assert case_markdown(json.loads(capsys.readouterr().out)["case"]) == printed


def test_the_command_writes_three_formats(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _supported(project)
    assert main(["verification", "case", "--about", WHOLE]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert printed.startswith("# Assurance case\n")
    for name in ("case.md", "case.json", "case.gsn.yaml"):
        assert main(["verification", "case", "--about", WHOLE, "--output", name]) == ExitCode.OK
        assert "0 open point(s)" in capsys.readouterr().out
    assert (project / "case.md").read_text(encoding="utf-8") == printed
    case = json.loads((project / "case.json").read_text(encoding="utf-8"))
    assert case["schema"] == "ykn-assurance-case/1"
    nodes = json.loads((project / "case.gsn.yaml").read_text(encoding="utf-8"))
    assert nodes == to_gsn(case)
    _check_gsn(nodes)
    assert main(["verification", "case", "--json"]) == ExitCode.OK
    document = json.loads(capsys.readouterr().out)
    assert document["case"]["schema"] == case["schema"]
    assert main(["verification", "case", "--output", "case.txt"]) == ExitCode.USAGE_ERROR
    assert main(["verification", "case", "--about", "lunar.none#x"]) == ExitCode.USAGE_ERROR
    (project / "file").write_text("x", encoding="utf-8")
    assert main(["verification", "case", "--output", "file/case.md"]) == ExitCode.INCOMPLETE


# --- what gsn2x makes of the texts ------------------------------------------------------------

STAR, LINE = "\N{ASTERISK OPERATOR}", "\N{MODIFIER LETTER LOW MACRON}"


def _nodes(texts: dict[str, str]) -> dict[str, dict[str, Any]]:
    """The element map for goals with these texts."""
    goal = {"supported_by": [], "in_context_of": [], "undeveloped": True}
    return to_gsn({"elements": [{"id": k, "text": v, **goal} for k, v in texts.items()]})


def _written(text: str) -> str:
    return str(_nodes({"G1": text})["G1"]["text"])


@pytest.mark.parametrize(
    ("text", "written"),
    [
        # The cost claim of Uncertis: drawn as "4.0 q 10.0" before.
        ("equals 4.0 * q * 10.0", f"equals 4.0 {STAR} q {STAR} 10.0"),
        ("C h ** 2 and *whole*", f"C h {STAR}{STAR} 2 and {STAR}whole*"),
        ("* first", f"{STAR} first"),
        ("(_x) + tests._load_ + src/*.py", f"({LINE}x) + tests.{LINE}load_ + src/{STAR}.py"),
        ("pkg.__init__", f"pkg.{LINE}{LINE}init__"),
        # The program stopped at these.
        ("\u03c3_x, s\u0131n\u0131r\u0131_x", f"\u03c3{LINE}x, s\u0131n\u0131r\u0131{LINE}x"),
        ("\u201chttps://d.org/1\u201d", "\u201c https://d.org/1\u201d"),
        ("\u0131(https://d.org/1)", "\u0131( https://d.org/1)"),
        ("*(https://d.org/1)", f"{STAR}( https://d.org/1)"),
        # An address that was hidden, and addresses that were drawn twice.
        ("[x](https://d.org/1)", "[x]( https://d.org/1)"),
        ("http://a.org/https://b.org/_c_", "http://a.org/ https://b.org/_c_"),
        ("(http://a.org/https://b.org)", "( http://a.org/ https://b.org)"),
        ("(file://a, file://b)", "( file://a, file://b)"),
        # The line may break inside the parentheses, and the address ends there.
        ("(https://d.org/1 or *b*)", f"( https://d.org/1 or {STAR}b*)"),
        # No file can hold these.
        ("a\x00b\x1b[1mc\x7f\x9b\ufffe\ud800", r"a\x00b\x1b[1mc\x7f\x9b\ufffe\ud800"),
        # Nothing to change.
        ("dr - 0.5*da <= 0.2, h**2, C_h, test_*, a_*_b", None),
        ("see https://d.org/_a_*b* (https://d.org/_a_)\n\thttps://d.org/2\nfile://a", None),
        ("one(https://d.org/1), two (http://d.org/0021-9991(90)90007-M) and file:x", None),
        ("\u0394v \u2264 3 \u00b5m, 5 % & <b> 'x' \"y\" \\ ` # |\r\n\U0001f680", None),
    ],
)
def test_a_text_that_gsn2x_would_format_is_written_another_way(
    text: str, written: str | None
) -> None:
    assert _written(text) == (text if written is None else written)


class _Stops(Exception):
    """gsn2x would end with a panic."""


def _cut(line: bytes, start: int, end: int) -> str:
    """A slice as Rust takes it of a string: a cut inside a character stops the program."""
    try:
        return line[start:end].decode()
    except UnicodeDecodeError:
        raise _Stops from None


def _unmarked(line: bytes) -> str:
    """``parse_markdown_text`` of gsn2x: the text without the marks of an emphasis."""

    def parts(char: str) -> bool:
        return char.isspace() or (char in string.punctuation and char not in "*_")

    out, last = "", 0
    opened: tuple[int, bytes] | None = None
    for found in re.finditer(rb"[*_]", line):
        at, mark = found.start(), found[0]
        if opened is None:
            first = len(line) > 1 and not parts(_cut(line, 1, 2)) if at == 0 else False
            if first or (at > 0 and parts(_cut(line, at - 1, at))):
                opened = (at, mark)
        elif mark == opened[1] and (at + 1 == len(line) or parts(_cut(line, at + 1, at + 2))):
            out += _cut(line, last, opened[0]) + _cut(line, opened[0] + 1, at)
            last, opened = at + 1, None
    return out + _cut(line, last, len(line))


def _drawn(text: str, width: int = 44) -> str:
    """The characters that gsn2x 4.3.2 draws for an element text, spaces left out.

    Written from ``util/wrap_words.rs``, ``util/markdown.rs`` and ``nodes.rs`` in
    ``src/dirgraphsvg`` (commit 9effad8); the last tests compare it with the tool.
    """
    lines = []
    for paragraph in re.split(r"\r?\n", text):
        line, indent = "", "  " if paragraph.lstrip().startswith(("*", "-")) else ""
        for word in re.findall(r"[^ \t\r]+", paragraph):
            if len(line) + len(word) > width:
                lines.append(line)
                line = indent
            elif line:
                line += " "
            line += word
        lines.append(line)
    out = ""
    for line in lines:
        raw, last = (f"\u2022{line[1:]}" if line.startswith("* ") else line).encode(), 0
        for found in re.finditer(rb"(?:https?|file)://", raw):
            at = before = found.start()
            end = after = at + len(re.findall(r"^\S*", raw[at:].decode())[0].encode())
            label = b""
            close = raw.find(b")", at)
            if at > 0 and _cut(raw, at - 1, at) == "(" and close >= 0:
                end = after = close
                start = raw.rfind(b"[", 0, max(at - 2, 0))
                if at > 1 and _cut(raw, at - 2, at - 1) == "]" and start >= 0:
                    label, before, after = raw[start + 1 : at - 2], start, close + 1
            if before > last:
                out += _unmarked(raw[last:before])
            out += _unmarked(label) if label else raw[at:end].decode()
            last = after
        out += _unmarked(raw[last:])
    return "".join(out.split())


def _plain(text: str) -> str:
    """The characters of ``text``, spaces left out and look-alikes taken for what they stand for."""
    return "".join(text.replace(STAR, "*").replace(LINE, "_").split())


def _random_texts(number: int) -> list[str]:
    parts = [*"*_*_    ab7.,-/=()[]&<\"'\\\n", "**", "* ", "- ", "](", "\u03c3", "\u0131", "\u201c"]
    parts += [
        "\u00a0",
        "\u2003",
        "&amp;",
        "https://d.org/1",
        "http://e/_f_",
        "file://g",
        "https://",
    ]
    parts += ["(https://d.org/2)", "(file://a/https://b)", "(https://d.org/a:b)", "file:", "http:"]
    parts += ["eps", STAR, LINE]
    rng = random.Random(41)
    made = ("".join(rng.choices(parts, k=rng.randint(1, 24))) for _ in range(number))
    return [text for text in made if text.strip()]


def test_gsn2x_would_draw_every_text_as_it_is_written() -> None:
    texts = _random_texts(4000)
    as_it_is = {"stops": 0, "changed": 0, "drawn": 0}
    for text in texts:
        assert _plain(_drawn(_written(text))) == _plain(text), text
        try:
            as_it_is["drawn" if _plain(_drawn(text)) == _plain(text) else "changed"] += 1
        except _Stops:
            as_it_is["stops"] += 1
    assert min(as_it_is.values()) > 500, as_it_is  # the texts are hard enough to say something


def test_the_command_says_what_gsn2x_will_do(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _supported(project)
    command = ["verification", "case", "--about", WHOLE, "--output"]
    assert main([*command, "case.gsn.yaml"]) == ExitCode.OK
    told = capsys.readouterr().err
    assert told.startswith("warning: 2 element text(s) differ from the .md and .json forms")
    assert told.count("\n") == 1
    for name in ("case.md", "case.json"):
        assert main([*command, name]) == ExitCode.OK
        assert capsys.readouterr().err == ""
    case = json.loads((project / "case.json").read_text(encoding="utf-8"))
    drawn = to_gsn(case)
    changed = [e["text"] for e in case["elements"] if drawn[e["id"]]["text"] != e["text"]]
    assert changed == [f"{claim} | *holds* <b> ({claim})" for claim in (FIELD, ORBIT)]
    # {"G1": {"text": "t", "undeveloped": true, "charWrap": 44}}: two maps, a name, three pairs
    monkeypatch.setattr(case_module, "_GSN2X_NODES", 9)
    small = {"elements": [{"id": "G1", "text": "t"}]}
    node: dict[str, Any] = {"text": "t", "undeveloped": True, "charWrap": 44}
    assert gsn_remarks(small, {"G1": node}) == []
    (told,) = gsn_remarks(small, {"G1": {**node, "supportedBy": ["G2"]}})
    assert "at most 9 YAML nodes in one file and this one has 12: name a claim" in told
    assert main([*command, "case.gsn.yaml", "--json"]) == ExitCode.OK
    assert len(json.loads(capsys.readouterr().out)["warnings"]) == 2


# --- the tool itself ----------------------------------------------------------------------------

GSN2X = shutil.which("gsn2x")
needs_gsn2x = pytest.mark.skipif(GSN2X is None, reason="gsn2x is not installed")


def _gsn2x(at: Path, *options: str) -> tuple[int, str]:
    assert GSN2X is not None
    ran = subprocess.run(
        [GSN2X, *options], cwd=at, capture_output=True, encoding="utf-8", check=False
    )
    return ran.returncode, ran.stdout + ran.stderr


def _picture(at: Path, nodes: dict[str, dict[str, Any]]) -> dict[str, str] | None:
    """What the tool draws in each element, spaces left out; None where it fails."""
    text = json.dumps(nodes, ensure_ascii=False)
    (at / "x.gsn.yaml").write_text(text, encoding="utf-8")
    code, _ = _gsn2x(at, "--no-arch", "--no-evidence", "--no-full", "--no-legend", "x.gsn.yaml")
    if code:
        return None
    svg = "{http://www.w3.org/2000/svg}"
    out = {}
    for group in ElementTree.parse(at / "x.gsn.svg").getroot().iter(f"{svg}g"):
        if group.get("id", "").startswith("node_"):
            name, *lines = ("".join(text.itertext()).strip() for text in group.iter(f"{svg}text"))
            if name.startswith(("A", "J")):  # the letter beside the ellipse
                assert lines.pop() == name[0]
            out[name] = "".join("".join(lines).split())
    return out


@needs_gsn2x
def test_gsn2x_takes_and_draws_the_cases(project: Path, tmp_path_factory: Any) -> None:
    at = tmp_path_factory.mktemp("gsn2x")
    for report in _random_reports(project):
        for about in ([], *([subject] for subject in _state(report))):
            case = build_case(report, about)
            picture = _picture(at, to_gsn(case))
            assert picture is not None
            assert {n: _plain(t) for n, t in picture.items()} == {
                e["id"]: _plain(e["text"]) for e in case["elements"]
            }
            assert _gsn2x(at, "--check", "--extended-check", "x.gsn.yaml") == (0, "")


@needs_gsn2x
def test_gsn2x_draws_what_the_rules_above_say(tmp_path: Path) -> None:
    if _gsn2x(tmp_path, "--version")[1].split() != ["gsn2x", "4.3.2"]:
        pytest.skip("the rules are those of gsn2x 4.3.2")
    texts = _random_texts(4000)
    written = _picture(tmp_path, _nodes({f"G{i}": text for i, text in enumerate(texts)}))
    assert written is not None
    assert [_plain(written[f"G{i}"]) for i in range(len(texts))] == [_plain(t) for t in texts]
    raw: dict[str, dict[str, Any]] = {}
    stops = []
    for i, text in enumerate(texts):
        node = {"text": text, "undeveloped": True, "charWrap": 44}
        try:
            _drawn(text)
            raw[f"G{i}"] = node
        except _Stops:
            stops.append(node)
    assert _picture(tmp_path, raw) == {name: _drawn(node["text"]) for name, node in raw.items()}
    assert [_picture(tmp_path, {"G1": node}) for node in stops[:40]] == [None] * 40


@needs_gsn2x
def test_gsn2x_reads_as_many_nodes_as_the_remark_says(tmp_path: Path) -> None:
    fill = case_module._GSN2X_NODES - 9  # two maps, a list and their six keys and values
    for classes, too_many in ((["c"] * fill, False), (["c"] * (fill + 1), True)):
        nodes = {"G1": {"text": "t", "undeveloped": True, "classes": classes}}
        (tmp_path / "x.gsn.yaml").write_text(json.dumps(nodes), encoding="utf-8")
        assert bool(gsn_remarks({"elements": [{"id": "G1", "text": "t"}]}, nodes)) is too_many
        assert _gsn2x(tmp_path, "--check", "x.gsn.yaml")[0] == too_many
