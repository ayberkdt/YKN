"""``ykn export`` end to end (ROADMAP P5.1, provenance/08_interop.md).

A small project is built in a temporary directory: one method citing a
reference twice, two references (one with LaTeX special characters in its
title), two evidence records of which the first is revoked and superseded by
the second, and one recorded run. The package is written, read back and
checked for identifiers, decimal strings and revocation information. No
network, no external validator; PROV and RO-Crate conformance is structural
and the package says ``partial``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.adapters.prov import check_prov
from ykn.adapters.rocrate import check_rocrate
from ykn.catalog.build import Catalog, build_catalog, collect_inputs
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision
from ykn.reporting import read_package
from ykn.tracing import ScientificSession

ROOT = Path(__file__).resolve().parents[2]
jsonschema = pytest.importorskip("jsonschema")
MANIFEST_SCHEMA = json.loads(
    (ROOT / "schemas/export_manifest.schema.json").read_text(encoding="utf-8")
)
RUN = "RUN-00000000000000e5"
WHEN = "2026-12-11T00:00:00Z"
TITLE = "Errors & {braces}: 50% of x_1 <script>"

METHOD = """from ykn import scientific_method, source


@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="doubles a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[{"id": "A.finite", "kind": "analytic", "description": "x is finite",
                 "checker": None}],
    capabilities={"deterministic": True, "pure": True},
    limitations=[],
    required_claims=[
        {"claim_id": "pkg.arith.double#exact", "proposition": "doubles exactly",
         "requirement": {"kind": "code_test"}},
    ],
)
@source("REF-A", where="eq. 1")
@source("REF-A", where="eq. 2")
def double(x):
    return 2 * x
"""


def _reference(rid: str, kind: str, title: str, authors: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "reference_id": rid,
        "kind": kind,
        "title": title,
        "authors": authors,
        "year": extra.get("year"),
        "edition": None,
        "identifiers": extra.get("identifiers", {}),
        "license": None,
        "bibliographic_check": {"status": "unchecked", "checked_at": None, "source": None},
    }


def _make(root: Path) -> tuple[str, str]:
    (root / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.2"\nlicense = "BSD-3-Clause"\n'
        '[tool.ykn]\nroots = ["src"]\nreferences = ["refs.json"]\n'
    )
    pkg = root / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "arith.py").write_text(METHOD)
    refs = [
        _reference(
            "REF-A",
            "article",
            TITLE,
            ["Ada Lovelace", "Research Group and Friends"],
            year=2016,
            identifiers={"doi": "10.1234/abc_def"},
        ),
        _reference("REF-B", "software", "A tool", ["B Author"]),
    ]
    (root / "refs.json").write_text(json.dumps(refs))
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    log = EvidenceLog(root)

    def record(tolerance: str) -> Evidence:
        uri, digest = log.write_artifact(tolerance.encode(), "txt")
        evidence = Evidence.create(
            claim_id="pkg.arith.double#exact",
            kind="code_test",
            outcome="pass",
            subject_revision=subject_revision(built.catalog["methods"][0]),
            scope={"tolerance": {"set": [tolerance]}, "dimension": {"points": [2, 3]}},
            oracle={"kind": "none", "revision": None},
            artifact_uri=uri,
            artifact_digest=digest,
            trust="ci_attested",
            producer="ci",
            reviewer=None,
            executed_at="2026-12-11T10:00:00Z",
        )
        log.record(evidence, reason="test", source="test", at=None)
        return evidence

    first, second = record("1e-12"), record("2.5e-12")
    log.revoke(first.evidence_id, reason="wrong oracle", source="test")
    log.supersede(first.evidence_id, second.evidence_id, reason="rerun", source="test")
    catalog = Catalog(built.catalog, "<memory>")
    runs = root / ".science" / "runs"
    with ScientificSession(catalog, run_id=RUN, clock=lambda: None, persist_to=runs) as s:
        x = s.input(21, semantic="number")
        y = s.apply("pkg.arith.double", lambda v: 2 * v, inputs=(x,))
        s.output("y", y)
    return first.evidence_id, second.evidence_id


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str, str]:
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.chdir(root)
    first, second = _make(root)
    return root, first, second


def _json(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    for name in ENVELOPE_FIELDS:
        assert name in document
    return document


def _export(out: Path, *extra: str) -> int:
    return main(
        [
            "export",
            "--output",
            str(out),
            "--generated-at",
            WHEN,
            "--all-references",
            "--json",
            *list(extra),
        ]
    )


# -- an independent, brace-aware BibTeX reader (not regex based) ------------------


def _read_bibtex(text: str) -> list[dict[str, str]]:
    """Read ``@type{key, field = {value}, ...}`` entries character by character."""
    entries: list[dict[str, str]] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == "%":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text[i] != "@":
            i += 1
            continue
        j = text.index("{", i)
        entry = {"ENTRYTYPE": text[i + 1 : j].strip().lower()}
        k = text.index(",", j)
        entry["ID"] = text[j + 1 : k].strip()
        i = k + 1
        while True:
            while text[i] in " \t\r\n,":
                i += 1
            if text[i] == "}":
                i += 1
                break
            eq = text.index("=", i)
            name = text[i:eq].strip().lower()
            i = eq + 1
            while text[i] in " \t":
                i += 1
            assert text[i] == "{", f"field {name} is not braced"
            depth, start = 0, i + 1
            while True:
                c = text[i]
                if c == "\\":
                    i += 2
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            entry[name] = text[start:i]
            i += 1
        entries.append(entry)
    return entries


def _unescape(value: str) -> str:
    out, i = [], 0
    replacements = {
        "\\textless{}": "<",
        "\\textgreater{}": ">",
        "\\textasciitilde{}": "~",
        "\\textasciicircum{}": "^",
        "\\textbackslash{}": "\\",
    }
    while i < len(value):
        for token, char in replacements.items():
            if value.startswith(token, i):
                out.append(char)
                i += len(token)
                break
        else:
            if value[i] == "\\" and i + 1 < len(value):
                out.append(value[i + 1])
                i += 2
            else:
                out.append(value[i])
                i += 1
    return "".join(out)


# -- tests ------------------------------------------------------------------------


def test_round_trip_keeps_ids_decimals_and_revocation(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, first, second = project
    out = root / "pkgout"
    assert _export(out) == ExitCode.OK
    envelope = _json(capsys)
    assert envelope["command"] == "export"
    assert envelope["truncated"] is False
    assert set(envelope["conformance"]) == {"prov", "ro-crate", "bibtex"}
    assert all(c["status"] == "partial" for c in envelope["conformance"].values())
    assert all(c["problems"] == [] for c in envelope["conformance"].values())
    assert envelope["run_ids"] == [RUN]

    contents = read_package(out)
    assert not contents.problems
    manifest = contents.manifest
    validator = jsonschema.Draft202012Validator(MANIFEST_SCHEMA)
    assert [e.message for e in validator.iter_errors(manifest)] == []
    lying = {**manifest, "conformance": {"prov": {**manifest["conformance"]["prov"]}}}
    lying["conformance"]["prov"]["status"] = "validated"
    assert list(validator.iter_errors(lying)) != []  # no validator ran, so not 'validated'
    assert manifest["generated_at"] == WHEN
    assert manifest["profile"] == "public"
    assert manifest["conformance"]["prov"]["external_validator"] is None

    evidence = contents.documents["evidence.json"]
    by_id = {e["evidence_id"]: e for e in evidence["evidence"]}
    assert by_id[first]["status"] == "revoked"
    assert by_id[second]["status"] == "active"
    text = json.dumps(evidence)
    assert "wrong oracle" in text
    assert '"1e-12"' in text
    assert '"2.5e-12"' in text
    assert by_id[first]["evidence"]["scope"]["tolerance"] == {"set": ["1e-12"]}
    assert by_id[second]["evidence"]["scope"]["tolerance"] == {"set": ["2.5e-12"]}
    assert by_id[first]["superseded_by"] == [second]
    assert by_id[first]["revoked"] == ["wrong oracle"]

    methods = contents.documents["methods.json"]
    assert [m["method_id"] for m in methods["methods"]] == ["pkg.arith.double"]
    citations = contents.documents["citations.json"]
    assert {r["reference_id"] for r in citations["references"]} == {"REF-A", "REF-B"}

    prov = json.loads((out / "prov.jsonld").read_text())
    assert check_prov(prov) == []
    nodes = {n["@id"]: n for n in prov["@graph"]}
    revoked = next(n for n in nodes.values() if n.get("ykn:id") == first)
    assert "prov:wasInvalidatedBy" in revoked
    newer = next(n for n in nodes.values() if n.get("ykn:id") == second)
    assert "prov:wasRevisionOf" in newer
    assert any(n.get("ykn:id") == RUN for n in nodes.values())

    crate = json.loads((out / "ro-crate-metadata.json").read_text())
    assert check_rocrate(crate, out) == []
    audit = (out / "audit.md").read_text()
    assert first in audit
    assert "<script>" not in audit


def test_the_export_carries_the_head_of_the_log(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    assert main(["evidence", "checkpoint", "--json"]) == ExitCode.OK
    (head,) = _json(capsys)["heads"]
    assert _export(root / "pkgout") == ExitCode.OK
    log = read_package(root / "pkgout").documents["evidence.json"]["log"]
    assert (log["heads"], log["unlisted_events"]) == ([head], 0)
    assert head in (root / "pkgout" / "audit.md").read_text(encoding="utf-8")


def test_bibtex_round_trip_with_a_brace_aware_reader(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    out = root / "bib"
    assert _export(out, "--format", "bibtex") == ExitCode.OK
    capsys.readouterr()
    entries = {e["ID"]: e for e in _read_bibtex((out / "references.bib").read_text())}
    assert set(entries) == {"REF-A", "REF-B"}
    assert entries["REF-A"]["ENTRYTYPE"] == "article"
    assert entries["REF-B"]["ENTRYTYPE"] == "software"
    assert entries["REF-A"]["doi"] == "10.1234/abc_def"
    assert entries["REF-A"]["year"] == "2016"
    assert _unescape(entries["REF-A"]["title"]) == TITLE
    assert "{Research Group and Friends}" in entries["REF-A"]["author"]
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "references.bib"]


def test_paper_material_from_a_real_project(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    out = root / "paper"
    assert _export(out, "--format", "paper") == ExitCode.OK
    capsys.readouterr()
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "paper.md"]
    text = (out / "paper.md").read_text(encoding="utf-8")
    for heading in (
        "## 1. What each result rests on",
        "## 2. Model assumptions",
        "## 3. Verification and validation",
        "## 4. Before submission",
    ):
        assert heading in text
    assert "Table 3." in text
    assert "<script>" not in text
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["formats"] == ["paper"]


def test_same_input_same_bytes(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    assert _export(root / "a") == ExitCode.OK
    assert _export(root / "b") == ExitCode.OK
    capsys.readouterr()
    names = sorted(p.name for p in (root / "a").iterdir())
    assert names == sorted(p.name for p in (root / "b").iterdir())
    for name in names:
        assert (root / "a" / name).read_bytes() == (root / "b" / name).read_bytes(), name


def test_privacy_profiles(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    assert _export(root / "pub") == ExitCode.OK
    assert _export(root / "priv", "--profile", "private") == ExitCode.OK
    capsys.readouterr()
    public = (root / "pub" / "provenance.json").read_text()
    private = (root / "priv" / "provenance.json").read_text()
    run = json.loads(private)["runs"][0]
    digests = [e["value"]["digest"] for e in run["events"] if e["kind"] == "input"]
    assert digests
    assert all(d and d.startswith("sha256:") for d in digests)
    for digest in digests:
        assert digest not in public
        assert digest in private
    assert '"raw": 21' not in private
    assert '"raw": 42' not in private
    manifest = json.loads((root / "pub" / "manifest.json").read_text())
    assert "value digests" in manifest["redacted"]


def test_tampering_is_detected(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    out = root / "t"
    assert _export(out) == ExitCode.OK
    capsys.readouterr()
    (out / "audit.md").write_text("changed\n")
    (out / "extra.txt").write_text("x")
    problems = read_package(out).problems
    assert any("audit.md" in p for p in problems)
    assert any("extra.txt" in p for p in problems)


def test_usage_errors(project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]) -> None:
    root, _, _ = project
    assert _export(root / "x", "--format", "cff") == ExitCode.USAGE_ERROR
    assert _json(capsys)["error"]["kind"] == "unsupported_format"
    occupied = root / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("mine")
    assert _export(occupied) == ExitCode.USAGE_ERROR
    assert _json(capsys)["error"]["kind"] == "output_exists"
    assert (occupied / "keep.txt").read_text() == "mine"
    code = main(
        [
            "export",
            "--output",
            str(root / "y"),
            "--reference",
            "REF-NOPE",
            "--json",
            "--generated-at",
            WHEN,
        ]
    )
    assert code == ExitCode.USAGE_ERROR
    capsys.readouterr()
    assert main(["export", "--output", str(root / "z"), "--generated-at", "yesterday"]) == (
        ExitCode.USAGE_ERROR
    )
    assert not (root / "x").exists()
    assert not (root / "z").exists()


def test_text_output_names_partial_conformance(
    project: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = project
    code = main(["export", "--output", str(root / "txt"), "--generated-at", WHEN])
    assert code == ExitCode.OK
    text = capsys.readouterr().out
    assert "partial" in text


def test_source_date_epoch_sets_the_time(
    project: tuple[Path, str, str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _, _ = project
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    assert main(["export", "--output", str(root / "e"), "--format", "json", "--json"]) == 0
    capsys.readouterr()
    manifest = json.loads((root / "e" / "manifest.json").read_text())
    assert manifest["generated_at"] == "1970-01-01T00:00:00Z"
