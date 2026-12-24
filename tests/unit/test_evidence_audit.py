"""``evidence audit``: derived support and the two policies (ROADMAP P3.3, P3.5).

Every row of the policy table of architecture/02_sdk_design.md is tested under
both policies, and each of the ten states of provenance/04_evidence.md gets
its own diagnostic. Projects are written to a temporary directory and never
imported; evidence is written through :class:`ykn.evidence.store.EvidenceLog`.
The work tree check is injected, except in the test that reads a real
fixture repository.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import evidence_id
from ykn._core.config import load_config
from ykn._core.errors import SchemaError
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.evidence import subject
from ykn.evidence.assumptions import without
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID, AttestationKey
from ykn.evidence.attestation import sign as attest
from ykn.evidence.audit import POLICY_TABLE, REVIEW_SCHEMA, AuditReport, run_audit, severity
from ykn.evidence.checkpoints import add_checkpoint
from ykn.evidence.coverage import FORM_OF_KIND, claim_coverage, coverage, plan
from ykn.evidence.records import CASE_KINDS, Evidence, content_id
from ykn.evidence.runs import ARTIFACT_SCHEMA
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision
from ykn.evidence.worktree import WorkTreeState

CLEAN = WorkTreeState("clean", (), "0" * 40, None)
DIRTY = WorkTreeState("dirty", ("untracked: scratch.txt",), "0" * 40, None)
METHOD = "pkg.arith.double"
CLAIM = f"{METHOD}#exact"
#: The one case that the claim of the contract is about, and that a record names by default.
AT: dict[str, Any] = {"x": {"points": [1]}}
WHERE = f', "scope": {json.dumps(AT)}'

REFERENCE = {
    "schema_version": "1.0",
    "reference_id": "REF-A",
    "aliases": [],
    "kind": "article",
    "title": "A synthetic test reference",
    "authors": ["Test Author"],
    "year": 2020,
    "edition": None,
    "identifiers": {},
    "license": None,
    "bibliographic_check": {"status": "unchecked", "checked_at": None, "source": None},
}


def _module(
    *,
    requirement: str = '{"kind": "code_test"}',
    citations: str = '@source("REF-A", where="eq. 1", review="equation_read")',
    conditions: str = "",
    revision: int = 1,
    body: str = "return 2 * x",
    extra: str = "",
) -> str:
    return f'''from ykn import scientific_method, source

@scientific_method(
    "{METHOD}",
    operation="arith.double",
    summary="doubles a number",
    inputs=[{{"name": "x", "semantic": "number", "shape": [], "unit": None}}],
    outputs=[{{"name": "y", "semantic": "number", "shape": [], "unit": None}}],
    conditions=[{conditions}],
    capabilities={{"deterministic": True}},
    limitations=[],
    revision={revision},
    required_claims=[
        {{"claim_id": "{CLAIM}", "proposition": "doubles exactly",
         "requirement": {requirement}{WHERE}}},
    ],
)
{citations}
def double(x):
    {body}
{extra}'''


def _project(root: Path, module: str | None = None, *, toml: str = "") -> Path:
    """A project with one method; one that has claim files says in them where the claim holds."""
    root.mkdir(parents=True, exist_ok=True)
    source = module or _module()
    if "claims" in toml:
        source = source.replace(WHERE, "")
    (root / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nreferences = ["refs.json"]\n' + toml, encoding="utf-8"
    )
    (root / "refs.json").write_text(json.dumps([REFERENCE]), encoding="utf-8")
    package = root / "src" / "pkg"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(source, encoding="utf-8")
    return root


def _revision(root: Path) -> str:
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    revision = subject_revision(built.catalog["methods"][0])
    assert revision is not None
    return revision


#: A synthetic attestation key, set for every test of this module (``_key`` below).
KEY = "synthetic-test-attestation-key-0123456789"
TEST_FILE = "tests/test_evidence_fixture.py"
PHASES: dict[str, dict[str, dict[str, Any]]] = {
    "pass": {"setup": {"outcome": "passed"}, "call": {"outcome": "passed"}},
    "fail": {"setup": {"outcome": "passed"}, "call": {"outcome": "failed"}},
    "inconclusive": {"setup": {"outcome": "failed"}},
    "not_run": {"setup": {"outcome": "skipped"}},
}


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_KEY, KEY)
    monkeypatch.delenv(ENV_KEY_ID, raising=False)


def _run_artifact(root: Path, body: dict[str, Any], tag: str, file: str = TEST_FILE) -> bytes:
    """A run artifact as the pytest plugin writes it (:mod:`ykn.evidence.pytest_plugin`)."""
    test = root / file
    if not test.exists():
        test.parent.mkdir(parents=True, exist_ok=True)
        test.write_bytes(b"def test_double():\n    assert 2 * 2 == 4\n")
    artifact = {
        "schema": ARTIFACT_SCHEMA,
        "nodeid": f"{file}::test_double",
        "tag": tag,
        "phases": PHASES[body["outcome"]],
        "test_file": {
            "path": test.relative_to(root).as_posix(),
            "digest": "sha256:" + hashlib.sha256(test.read_bytes()).hexdigest(),
        },
        **{
            k: body[k]
            for k in ("claim_id", "kind", "outcome", "subject_revision", "scope", "oracle")
        },
        "executed_at": body["executed_at"],
    }
    return json.dumps(artifact, sort_keys=True).encode()


def _review(body: dict[str, Any], tag: str = "") -> dict[str, Any]:
    """The review document an independent reviewer writes (``ykn-review/1``)."""
    return {
        "schema": REVIEW_SCHEMA,
        "claim_id": body["claim_id"],
        "kind": body["kind"],
        "subject_revision": body["subject_revision"],
        "reviewer": body["reviewer"],
        "verdict": body["outcome"],
        "notes": tag or "read the equation and the code side by side",
    }


def _record(
    root: Path,
    *,
    revision: str | None = None,
    tag: str = "",
    sign: bool = True,
    file: str = TEST_FILE,
    **fields: Any,
) -> Evidence:
    """Write one record. A ``ci_attested`` one gets a run artifact and, with ``sign``,

    the attestation the plugin would give it with :data:`KEY`; an
    ``independently_reviewed`` one gets a review document; other records get a JSON
    artifact. ``fields`` may name the artifact instead.
    """
    log = EvidenceLog(root)
    body: dict[str, Any] = {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": revision if revision is not None else _revision(root),
        "scope": AT,
        "oracle": {"kind": "none", "revision": None},
        "trust": "ci_attested",
        "producer": "ci",
        "reviewer": None,
        "executed_at": "2026-12-11T10:00:00Z",
    }
    body.update(fields)
    if "artifact_uri" not in body:
        if body["trust"] == "ci_attested":
            raw = _run_artifact(root, body, tag, file)
        elif body["trust"] == "independently_reviewed":
            raw = json.dumps(_review(body, tag)).encode()
        else:
            raw = json.dumps({"tag": tag, **fields}, sort_keys=True).encode()
        body["artifact_uri"], body["artifact_digest"] = log.write_artifact(raw, "json")
    evidence = Evidence.create(**body)
    if sign and body["trust"] == "ci_attested":
        key = AttestationKey(KEY.encode(), None)
        evidence = Evidence.create(**body, attestation=attest(evidence.to_dict(), key))
    log.record(evidence, reason="test", source="test", at=None)
    return evidence


def _audit(root: Path, policy: str, tree: WorkTreeState = CLEAN, *heads: str) -> AuditReport:
    config = load_config(cwd=root)
    return run_audit(config, policy=policy, work_tree=tree, expected_heads=heads)


def _codes(report: AuditReport) -> dict[str, str]:
    return {d.code: d.severity for d in report.diagnostics}


def _notes(report: AuditReport) -> list[str]:
    """The notes, without the one on runs: the records of this file are made without pytest."""
    return [note for note in report.notes if "left no manifest" not in note]


def _support(report: AuditReport, claim_id: str = CLAIM) -> str:
    return next(c["support"] for c in report.claims if c["claim_id"] == claim_id)


# --- a supported claim, and the policy table as data ------------------------------------


def test_a_ci_pass_supports_the_claim_under_both_policies(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert report.diagnostics == [], [str(d) for d in report.diagnostics]
        assert _support(report) == "supported"
        assert report.methods == [
            {
                "method_id": METHOD,
                "claims": {CLAIM: "supported"},
                "conditions_unknown": [],
                "supported": True,
            }
        ]
        body = report.to_dict()
        assert body["summary"]["support"] == {"supported": 1}
        assert len(body["policy_table"]) == len(POLICY_TABLE) == 21  # SE4025 (ADR-0041)


@pytest.mark.parametrize("origin", ["contract", "claim_file"])
def test_a_claim_with_a_compound_requirement_is_audited(tmp_path: Path, origin: str) -> None:
    """``all_of`` and ``any_of`` (SSS-PRV-005) used to end the audit with a ValueError."""
    requirement = {
        "all_of": [
            {"kind": "code_test"},
            {"any_of": [{"kind": "benchmark"}, {"kind": "convergence_study"}]},
        ]
    }
    toml = 'claims = ["claims/*.json"]\n' if origin == "claim_file" else ""
    root = _project(tmp_path, _module(requirement=json.dumps(requirement)), toml=toml)
    if origin == "claim_file":
        claim = {
            "schema_version": "1.0",
            "claim_id": CLAIM,
            "subject": {"kind": "method", "id": METHOD},
            "proposition": "doubles exactly",
            "scope": AT,
            "requirement": requirement,
        }
        (root / "claims").mkdir()
        (root / "claims" / "c.json").write_text(json.dumps(claim), encoding="utf-8")
    assert _support(_audit(root, "release")) == "unsupported"
    _record(root)
    report = _audit(root, "release")
    assert _support(report) == "unsupported"
    assert report.claims[0]["required_evidence"] == [
        "benchmark: missing",
        "convergence_study: missing",
    ]
    _record(root, kind="benchmark")
    report = _audit(root, "release")
    assert (_support(report), _codes(report)) == ("supported", {})
    _record(root, outcome="fail", tag="bad")
    assert _support(_audit(root, "release")) == "review_required"


def test_severity_table() -> None:
    assert severity("SE2003", "development") == "warning"
    assert severity("SE2003", "release") == "error"
    assert severity("SE4011", "development") is None
    assert severity("SE2007", "development") is None
    assert severity("SE9999", "release") == "error"  # not an audit code: kept as an error
    with pytest.raises(ValueError, match="policy"):
        severity("SE2003", "strict")


# --- row 1: unclassified public symbol ---------------------------------------------------


def test_row_unclassified_public_symbol_warns_in_development_and_fails_release(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path, _module(extra="\n\ndef helper(y):\n    return y\n"))
    _record(root)
    assert _codes(_audit(root, "development")) == {"SE3003": "warning"}
    assert _codes(_audit(root, "release")) == {"SE3003": "error"}


# --- row 2: undefined reference, duplicate id ---------------------------------------------


def test_row_undefined_reference_is_an_error_in_both(tmp_path: Path) -> None:
    module = _module(citations='@source("REF-NOPE", where="eq. 1", review="equation_read")')
    root = _project(tmp_path, module)
    _record(root)
    for policy in ("development", "release"):
        assert _codes(_audit(root, policy)) == {"SE2001": "error"}


def test_row_duplicate_reference_id_is_an_error_in_both(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "refs.json").write_text(json.dumps([REFERENCE, REFERENCE]), encoding="utf-8")
    _record(root)
    for policy in ("development", "release"):
        assert _codes(_audit(root, policy)) == {"SE2005": "error"}


def test_row_duplicate_method_id_is_an_error_in_both(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "src" / "pkg" / "copy.py").write_text(_module(), encoding="utf-8")
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _codes(report) == {"SE3005": "error"}
        assert report.claims == []
        assert "could not be built" in report.notes[0]


# --- row 3: link without a locator --------------------------------------------------------


def test_row_link_without_locator_warns_in_development_and_fails_release(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(citations='@source("REF-A", where=None)'))
    _record(root)
    assert _codes(_audit(root, "development")) == {"SE2003": "warning"}
    # Under release the link is also review: pending in a method with a claim.
    assert _codes(_audit(root, "release")) == {"SE2003": "error", "SE2007": "error"}


# --- row 4: review pending ---------------------------------------------------------------


def test_row_review_pending_is_accepted_in_development_and_fails_release(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(citations='@source("REF-A", where="eq. 1")'))
    _record(root)
    assert _codes(_audit(root, "development")) == {}
    assert _codes(_audit(root, "release")) == {"SE2007": "error"}


def test_review_pending_outside_the_claim_set_is_accepted(tmp_path: Path) -> None:
    module = _module(citations='@source("REF-A", where="eq. 1")')
    start, end = module.index("required_claims=["), module.index("    ],\n)\n")
    root = _project(tmp_path, module[:start] + "required_claims=[\n" + module[end:])
    assert _codes(_audit(root, "release")) == {}


# --- row 5: missing or stale required evidence ----------------------------------------------


def test_row_missing_evidence_warns_in_development_and_fails_release(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert _codes(_audit(root, "development")) == {"SE4005": "warning"}
    report = _audit(root, "release")
    assert _codes(report) == {"SE4005": "error"}
    assert _support(report) == "unsupported"
    assert report.methods[0]["supported"] is False


def test_a_test_file_is_never_evidence(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "tests").mkdir()
    (root / "tests" / "test_double.py").write_text(
        "import pytest\n\n@pytest.mark.ykn_claim('pkg.arith.double#exact')\n"
        "def test_double():\n    assert 2 * 2 == 4\n",
        encoding="utf-8",
    )
    report = _audit(root, "release")
    assert _support(report) == "unsupported"
    assert "SE4005" in _codes(report)


def test_row_stale_evidence_after_a_code_change(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    (root / "src" / "pkg" / "arith.py").write_text(_module(body="return x + x"), encoding="utf-8")
    assert _codes(_audit(root, "development")) == {"SE4002": "warning"}
    report = _audit(root, "release")
    assert _codes(report) == {"SE4002": "error"}
    assert report.claims[0]["evidence"][0]["applicability"] == "stale"


def test_layout_and_comments_do_not_make_evidence_stale(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    (root / "src" / "pkg" / "arith.py").write_text(
        _module(body="# a comment\n    return 2 * x  # same code"), encoding="utf-8"
    )
    assert _support(_audit(root, "release")) == "supported"


def test_row_stale_evidence_after_a_contract_revision(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    (root / "src" / "pkg" / "arith.py").write_text(_module(revision=2), encoding="utf-8")
    assert _codes(_audit(root, "release")) == {"SE4002": "error"}


# --- row 6: self_declared evidence ----------------------------------------------------------


def test_row_self_declared_counts_in_development_but_not_release(tmp_path: Path) -> None:
    root = _project(tmp_path)
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(b"hand-made", "txt")
    document = {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": _revision(root),
        "scope": AT,
        "oracle": {"kind": "none", "revision": None},
        "artifact_uri": uri,
        "artifact_digest": digest,
        "trust": "ci_attested",  # stated, and replaced: a hand-written record
        "producer": "a person",
        "reviewer": None,
        "executed_at": "2026-12-11T11:00:00Z",
    }
    log.record_manual(document, source="a person")
    development = _audit(root, "development")
    assert (_codes(development), _support(development)) == ({}, "supported")
    release = _audit(root, "release")
    assert _support(release) == "unsupported"
    assert _codes(release) == {"SE4005": "error"}
    row = release.claims[0]["evidence"][0]
    assert (row["trust"], row["counted"]) == ("self_declared", False)


def test_review_kinds_need_an_independent_reviewer_under_release(tmp_path: Path) -> None:
    module = _module(requirement='{"kind": "equation_to_code_review"}')
    root = _project(tmp_path, module, toml='reviewers = ["alice"]\n')
    _record(root, kind="equation_to_code_review", trust="ci_attested")
    assert _support(_audit(root, "development")) == "supported"
    assert _support(_audit(root, "release")) == "unsupported"
    _record(
        root,
        kind="equation_to_code_review",
        trust="independently_reviewed",
        reviewer="alice",
        producer="bob",
        tag="review report",
    )
    assert _support(_audit(root, "release")) == "supported"


# --- ci_attested must be verifiable (SE4012) and point at a run artifact (SE4001) ------------


def test_an_unsigned_ci_attested_record_counts_as_self_declared(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root, sign=False)
    development = _audit(root, "development")
    assert (_codes(development), _support(development)) == ({"SE4012": "warning"}, "supported")
    release = _audit(root, "release")
    assert _codes(release) == {"SE4012": "error", "SE4005": "error"}
    assert _support(release) == "unsupported"
    row = release.claims[0]["evidence"][0]
    assert (row["trust"], row["effective_trust"], row["counted"]) == (
        "ci_attested",
        "self_declared",
        False,
    )


@pytest.mark.parametrize("auditor", ["no key", "another key", "another key id"])
def test_an_attestation_the_auditor_cannot_verify_does_not_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, auditor: str
) -> None:
    root = _project(tmp_path)
    _record(root)
    assert _support(_audit(root, "release")) == "supported"
    if auditor == "no key":
        monkeypatch.delenv(ENV_KEY)
    elif auditor == "another key":
        monkeypatch.setenv(ENV_KEY, "another-synthetic-key-of-enough-length-000")
    else:
        monkeypatch.setenv(ENV_KEY_ID, "rotated")
    release = _audit(root, "release")
    assert _codes(release) == {"SE4012": "error", "SE4005": "error"}
    assert _support(release) == "unsupported"


def test_a_ci_attested_record_must_point_at_a_run_artifact(tmp_path: Path) -> None:
    """The forged record of the audit: "trust me, it passed" is not a run artifact."""
    root = _project(tmp_path)
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(b"trust me, it passed", "txt")
    _record(root, artifact_uri=uri, artifact_digest=digest)  # signed, even: still refused
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _codes(report)["SE4001"] == "error"
        assert _support(report) == "unsupported"
        assert "run artifact" in report.claims[0]["evidence"][0]["excluded"]


def test_the_audit_reads_a_test_file_once_for_all_its_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path, _module())
    for tag in ("a", "b", "c"):
        _record(root, tag=tag, scope={"n": {"points": [ord(tag)]}})
    asked = []
    read = subject._file_digest
    monkeypatch.setattr(
        subject,
        "_file_digest",
        lambda where, name, most: (asked.append(name), read(where, name, most))[1],
    )
    report = _audit(root, "development")
    assert len(report.claims[0]["evidence"]) == 3
    assert asked == [TEST_FILE]


def test_a_run_artifact_must_name_its_test_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    body = {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": _revision(root),
        "scope": AT,
        "oracle": {"kind": "none", "revision": None},
        "executed_at": "2026-12-11T10:00:00Z",
    }
    artifact = json.loads(_run_artifact(root, body, "no test file"))
    del artifact["test_file"]
    uri, digest = EvidenceLog(root).write_artifact(json.dumps(artifact).encode(), "json")
    _record(root, artifact_uri=uri, artifact_digest=digest)
    message = next(d.message for d in _audit(root, "release").diagnostics if d.code == "SE4001")
    assert "does not name its test file" in message


def test_a_run_artifact_must_agree_on_scope(tmp_path: Path) -> None:
    root = _project(tmp_path)
    body = {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": _revision(root),
        "scope": {"x": {"points": [1]}},
        "oracle": {"kind": "none", "revision": None},
        "executed_at": "2026-12-11T10:00:00Z",
    }
    uri, digest = EvidenceLog(root).write_artifact(_run_artifact(root, body, "narrow"), "json")
    _record(root, artifact_uri=uri, artifact_digest=digest, scope={"x": {"points": [1, 2, 3]}})
    message = next(d.message for d in _audit(root, "release").diagnostics if d.code == "SE4001")
    assert "scope" in message


def test_a_changed_test_file_makes_the_record_stale(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    (root / TEST_FILE).write_bytes(b"def test_double():\n    assert True\n")
    assert _codes(_audit(root, "development")) == {"SE4002": "warning"}
    report = _audit(root, "release")
    assert _codes(report) == {"SE4002": "error"}
    assert report.claims[0]["evidence"][0]["applicability"] == "stale"


# --- independently_reviewed needs a review document by the reviewer (SE4013) ------------------

REVIEW_MODULE = _module(requirement='{"kind": "equation_to_code_review"}')
REVIEWED = {
    "kind": "equation_to_code_review",
    "trust": "independently_reviewed",
    "reviewer": "alice",
    "producer": "bob",
}


def _reviewed_with(root: Path, document: dict[str, Any] | bytes) -> Evidence:
    data = document if isinstance(document, bytes) else json.dumps(document).encode()
    uri, digest = EvidenceLog(root).write_artifact(data, "json")
    return _record(root, artifact_uri=uri, artifact_digest=digest, **REVIEWED)


def test_a_review_without_a_review_document_does_not_count(tmp_path: Path) -> None:
    """The forged review of the audit: bob writes "alice says ok" and names alice."""
    root = _project(tmp_path, REVIEW_MODULE, toml='reviewers = ["alice"]\n')
    _reviewed_with(root, b"alice says ok (written by bob)")
    development = _audit(root, "development")
    assert (_codes(development), _support(development)) == ({"SE4013": "warning"}, "supported")
    release = _audit(root, "release")
    assert _codes(release) == {"SE4013": "error", "SE4005": "error"}
    assert _support(release) == "unsupported"
    row = release.claims[0]["evidence"][0]
    assert (row["effective_trust"], row["counted"]) == ("self_declared", False)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"reviewer": "carol"}, "the review is by 'carol'"),
        ({"verdict": "fail"}, "verdict 'fail'"),
        ({"claim_id": f"{METHOD}#other"}, "claim_id"),
        ({"kind": "source_text_review"}, "names kind"),
        ({"subject_revision": "sha256:" + "0" * 64}, "another subject revision"),
        ({"subject_revision": None}, "neither the reviewed evidence_id nor"),
        ({"schema": "ykn-formal-review/1"}, "not a ykn-review/1"),
        ({"evidence_id": "EV-0123456789abcdef"}, "not in the log"),
    ],
)
def test_an_inconsistent_review_document_does_not_count(
    tmp_path: Path, change: dict[str, Any], message: str
) -> None:
    root = _project(tmp_path, REVIEW_MODULE, toml='reviewers = ["alice"]\n')
    body = {"claim_id": CLAIM, "outcome": "pass", "subject_revision": _revision(root), **REVIEWED}
    document = {**_review(body), **change}
    document = {k: v for k, v in document.items() if v is not None}
    _reviewed_with(root, document)
    release = _audit(root, "release")
    assert _codes(release) == {"SE4013": "error", "SE4005": "error"}
    assert message in next(d.message for d in release.diagnostics if d.code == "SE4013")


def test_a_review_may_name_the_record_it_reviewed(tmp_path: Path) -> None:
    root = _project(tmp_path, REVIEW_MODULE, toml='reviewers = ["alice"]\n')
    tested = _record(root)  # the code_test the reviewer read alongside the equation
    body = {"claim_id": CLAIM, "outcome": "pass", "subject_revision": None, **REVIEWED}
    document = {k: v for k, v in _review(body).items() if v is not None}
    _reviewed_with(root, {**document, "evidence_id": tested.evidence_id})
    release = _audit(root, "release")
    assert (_codes(release), _support(release)) == ({}, "supported")


# --- row 7: method with an unknown condition -------------------------------------------------


def test_row_unknown_condition_is_accepted_but_not_counted_supported(tmp_path: Path) -> None:
    analytic = (
        '{"id": "A.finite", "kind": "analytic", "description": "finite input", "checker": None}'
    )
    root = _project(tmp_path, _module(conditions=analytic))
    _record(root)
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _codes(report) == {}
        assert _support(report) == "supported"
        assert report.methods[0]["conditions_unknown"] == ["A.finite"]
        assert report.methods[0]["supported"] is False
        assert any("condition" in note for note in report.notes)


# --- row 8: dirty work tree -----------------------------------------------------------------


def test_row_dirty_work_tree_is_accepted_in_development_and_fails_release(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    assert _codes(_audit(root, "development", DIRTY)) == {}
    report = _audit(root, "release", DIRTY)
    assert _codes(report) == {"SE4011": "error"}
    assert "scratch.txt" in report.diagnostics[0].message
    unknown = WorkTreeState("unknown", ("not inside a Git work tree",), None, None)
    assert _codes(_audit(root, "release", unknown)) == {"SE4011": "error"}


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_release_reads_the_real_work_tree(tmp_path: Path) -> None:
    (tmp_path / "repo").mkdir()
    root = _project(tmp_path / "repo")
    _record(root)
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }
    git = shutil.which("git")
    assert git is not None
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "fixture"]):
        subprocess.run([git, *args], cwd=root, env=env, check=True, capture_output=True)
    config = load_config(cwd=root)
    assert run_audit(config, policy="release").diagnostics == []
    (root / "scratch.txt").write_text("not committed", encoding="utf-8")
    report = run_audit(config, policy="release")
    assert _codes(report) == {"SE4011": "error"}
    assert report.work_tree.status == "dirty"


# --- the ten states of provenance/04_evidence.md ---------------------------------------------


def test_state_failed_test_contradicts(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root, outcome="fail")
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _support(report) == "contradicted"
        assert _codes(report)["SE4004"] == "error"


def test_state_out_of_scope(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    (root / "claims").mkdir()
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "doubles exactly on the stated range",
        "scope": {"x": {"interval": [0, 100]}},
        "requirement": {"kind": "code_test"},
    }
    (root / "claims" / "double.json").write_text(json.dumps(claim), encoding="utf-8")
    _record(root, scope={"x": {"points": [1, 2, 3]}})  # tested points never cover an interval
    assert _codes(_audit(root, "development")) == {"SE4003": "warning"}
    report = _audit(root, "release")
    assert _codes(report) == {"SE4003": "error"}
    assert report.claims[0]["origin"] == ["contract", "claim_file"]
    # A code_test cannot state the interval either: the record is refused (SSS-PRV-006).
    with pytest.raises(SchemaError, match="not a range"):
        _record(root, scope={"x": {"interval": [-5, 200]}})
    assert _codes(_audit(root, "release")) == {"SE4003": "error"}


def test_tested_points_support_a_claim_about_those_points(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    (root / "claims").mkdir()
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "doubles exactly at the tested points",
        "scope": {"x": {"points": [1, 2]}},
        "requirement": {"kind": "code_test"},
    }
    (root / "claims" / "double.json").write_text(json.dumps(claim), encoding="utf-8")
    _record(root, scope={"x": {"points": [1, 2, 3]}})
    assert _support(_audit(root, "release")) == "supported"


def test_state_modified_artifact_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    evidence = _record(root)
    (root / str(evidence.artifact_uri)).write_text("edited", encoding="utf-8")
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _codes(report)["SE4001"] == "error"
        assert _support(report) == "unsupported"
    (root / str(evidence.artifact_uri)).unlink()
    assert "SE4001" in _codes(_audit(root, "development"))


def test_a_run_artifact_that_disagrees_with_its_record_is_a_modified_file(tmp_path: Path) -> None:
    root = _project(tmp_path)
    log = EvidenceLog(root)
    revision = _revision(root)
    artifact = {
        "schema": "ykn-pytest-artifact/1",
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "fail",
        "subject_revision": revision,
        "phases": {
            "setup": {"outcome": "passed"},
            "call": {"outcome": "failed"},
            "teardown": {"outcome": "passed"},
        },
    }
    uri, digest = log.write_artifact(json.dumps(artifact).encode(), "json")
    forged = Evidence.create(
        claim_id=CLAIM,
        kind="code_test",
        outcome="pass",  # written over a failing run
        subject_revision=revision,
        scope={},
        oracle={"kind": "none", "revision": None},
        artifact_uri=uri,
        artifact_digest=digest,
        trust="ci_attested",
        producer="ci",
        reviewer=None,
        executed_at="2026-12-11T11:00:00Z",
    )
    log.record(forged, reason="forged", source="test", at=None)
    report = _audit(root, "development")
    assert _codes(report)["SE4001"] == "error"
    assert _support(report) == "unsupported"


def test_state_oracle_revision_mismatch(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims.json"]\n')
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "agrees with the derivation in notes v2",
        "scope": AT,
        "requirement": {"kind": "code_test"},
        "oracle": {"kind": "hand_derivation", "revision": "notes-v2"},
    }
    (root / "claims.json").write_text(json.dumps([claim]), encoding="utf-8")
    _record(root, oracle={"kind": "hand_derivation", "revision": "notes-v1"})
    assert _codes(_audit(root, "development")) == {"SE4006": "warning"}
    assert _codes(_audit(root, "release")) == {"SE4006": "error"}
    _record(root, oracle={"kind": "hand_derivation", "revision": "notes-v2"})
    assert _support(_audit(root, "release")) == "supported"


def test_state_revoked(tmp_path: Path) -> None:
    root = _project(tmp_path)
    evidence = _record(root)
    EvidenceLog(root).revoke(evidence.evidence_id, reason="wrong reference values", source="r")
    assert _codes(_audit(root, "development")) == {"SE4007": "warning"}
    report = _audit(root, "release")
    assert _codes(report) == {"SE4007": "error"}
    assert report.claims[0]["evidence"][0]["status"] == "revoked"


def test_a_superseded_record_no_longer_counts(tmp_path: Path) -> None:
    root = _project(tmp_path)
    old = _record(root)
    new = _record(root, outcome="fail", tag="rerun")
    EvidenceLog(root).supersede(old.evidence_id, new.evidence_id, reason="rerun", source="ci")
    assert _support(_audit(root, "release")) == "contradicted"


def test_state_invalid_unit(tmp_path: Path) -> None:
    root = _project(tmp_path)
    log = EvidenceLog(root)
    uri, digest = log.write_artifact(b"run", "txt")
    record: dict[str, Any] = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": _revision(root),
        "scope": {"g": {"quantity": {"interval": [9, 10], "unit": "metres per second"}}},
        "oracle": {"kind": "none", "revision": None},
        "artifact_uri": uri,
        "artifact_digest": digest,
        "trust": "ci_attested",
        "producer": "ci",
        "reviewer": None,
        "executed_at": "2026-12-11T11:00:00Z",
    }
    record["evidence_id"] = evidence_id(record)
    event = {
        "schema_version": "1.0",
        "action": "created",
        "evidence_id": record["evidence_id"],
        "evidence": record,
        "replaced_by": None,
        "reason": "r",
        "source": "s",
        "recorded_at": None,
    }
    event["event_id"] = content_id("EE-", event, "event_id")
    log.events_dir.mkdir(parents=True)
    (log.events_dir / f"{event['event_id']}.json").write_text(json.dumps(event), encoding="utf-8")
    for policy in ("development", "release"):
        codes = _codes(_audit(root, policy))
        assert codes["SE4008"] == "error"
        assert "SE4005" in codes  # the record was not read, so the evidence is missing


def test_state_unknown_reviewer(tmp_path: Path) -> None:
    module = _module(requirement='{"kind": "equation_to_code_review"}')
    root = _project(tmp_path, module, toml='reviewers = ["alice"]\n')
    _record(root, kind="equation_to_code_review", trust="independently_reviewed", reviewer="eve")
    development = _audit(root, "development")
    assert _codes(development) == {"SE4009": "warning"}
    assert _support(development) == "supported"
    release = _audit(root, "release")
    assert _codes(release) == {"SE4009": "error", "SE4005": "error"}


def test_a_reviewer_who_produced_the_record_is_not_independent(tmp_path: Path) -> None:
    module = _module(requirement='{"kind": "equation_to_code_review"}')
    root = _project(tmp_path, module, toml='reviewers = ["alice"]\n')
    _record(
        root,
        kind="equation_to_code_review",
        trust="independently_reviewed",
        reviewer="alice",
        producer="alice",
    )
    report = _audit(root, "release")
    assert "SE4009" in _codes(report)
    assert _support(report) == "unsupported"


def test_state_positive_and_negative_conflict(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    _record(root, kind="benchmark", outcome="fail")
    assert _codes(_audit(root, "development")) == {"SE4010": "warning"}
    report = _audit(root, "release")
    assert (_codes(report), _support(report)) == ({"SE4010": "error"}, "review_required")


def test_an_open_dispute_needs_review(tmp_path: Path) -> None:
    root = _project(tmp_path)
    evidence = _record(root)
    EvidenceLog(root).dispute(evidence.evidence_id, reason="tolerance too wide", source="r")
    report = _audit(root, "release")
    assert (_codes(report), _support(report)) == ({"SE4010": "error"}, "review_required")


# --- claim files and log consistency -----------------------------------------------------------


def test_a_claim_file_cannot_change_the_contract_requirement(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims.json"]\n')
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "weaker",
        "scope": {},
        "requirement": {"kind": "benchmark"},
    }
    (root / "claims.json").write_text(json.dumps(claim), encoding="utf-8")
    _record(root)
    report = _audit(root, "development")
    # the refused file does not say where the claim holds either (ADR-0041)
    assert _codes(report) == {"SE1001": "error", "SE4025": "warning"}
    assert report.claims[0]["requirement"] == {"kind": "code_test"}


def test_a_claim_about_an_unknown_method_is_reported(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims.json"]\n')
    claim = {
        "schema_version": "1.0",
        "claim_id": "pkg.other.method#x",
        "subject": {"kind": "method", "id": "pkg.other.method"},
        "proposition": "p",
        "scope": {},
        "requirement": {"kind": "code_test"},
    }
    (root / "claims.json").write_text(json.dumps(claim), encoding="utf-8")
    _record(root)
    codes = _codes(_audit(root, "development"))
    assert codes["SE1001"] == "error"


def test_evidence_for_no_known_claim_is_listed_as_orphan(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    orphan = _record(root, claim_id=f"{METHOD}#other")
    report = _audit(root, "development")
    assert report.orphans == [orphan.evidence_id]
    assert report.to_dict()["summary"]["orphan_evidence"] == 1


def test_an_inconsistent_log_is_a_schema_error(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    EvidenceLog(root).revoke("EV-0123456789abcdef", reason="r", source="s")
    assert _codes(_audit(root, "development")) == {"SE1001": "error"}


def test_the_report_is_deterministic(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    _record(root, kind="benchmark", outcome="fail")
    first = json.dumps(_audit(root, "release").to_dict(), sort_keys=True)
    assert json.dumps(_audit(root, "release").to_dict(), sort_keys=True) == first


def test_formal_success_requires_claim_mapping(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement='{"kind":"formal_proof"}'))
    _record(root, kind="formal_proof")
    report = _audit(root, "development")
    assert _support(report) == "unsupported"
    assert "alignment_required" in report.claims[0]["evidence"][0]["excluded"]


def test_formal_mapping_pins_proposition_and_proof(tmp_path: Path) -> None:
    from ykn._core.canonical import digest

    module = _module(requirement='{"kind":"formal_proof"}')
    root = _project(tmp_path, module, toml='reviewers = ["alice"]\n')
    log = EvidenceLog(root)
    uri, sha = log.write_artifact(b"synthetic fixture for mapping integrity", "txt")
    claim = dict(
        schema_version="1.0",
        claim_id=CLAIM,
        subject=dict(kind="method", id=METHOD),
        proposition="doubles exactly",
        scope=AT,
        requirement={"kind": "formal_proof"},
    )
    review = dict(
        reviewer="alice",
        schema="ykn-formal-review/1",
        claim_digest=digest(claim),
        subject_revision=_revision(root),
        decision="aligned",
        theorem="Synthetic.double",
        assumptions="integers",
        variables="x",
        units="dimensionless",
        frame="not applicable",
        domain="integers",
        conclusion="doubles exactly",
        proof_uri=uri,
        proof_digest=sha,
    )
    review_uri, review_sha = log.write_artifact(json.dumps(review).encode())
    _record(
        root,
        kind="formal_proof",
        trust="independently_reviewed",
        reviewer="alice",
        artifact_uri=review_uri,
        artifact_digest=review_sha,
    )
    assert _support(_audit(root, "development")) == "supported"
    _project(
        tmp_path,
        module.replace("doubles exactly", "another assertion"),
        toml='reviewers = ["alice"]\n',
    )
    assert _support(_audit(root, "development")) == "unsupported"
    _project(tmp_path, module, toml='reviewers = ["alice"]\n')
    (root / uri).write_bytes(b"changed")
    assert _support(_audit(root, "development")) == "unsupported"


# --- a counterexample in the target (ADR-0022) ------------------------------------------------


def _interval_claim(root: Path) -> None:
    (root / "claims").mkdir()
    (root / "claims" / "double.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "claim_id": CLAIM,
                "subject": {"kind": "method", "id": METHOD},
                "proposition": "doubles exactly",
                "scope": {"x": {"interval": [0, 9]}},
                "requirement": {"kind": "certified_numeric_bound"},
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("scope", "support", "development", "release", "applicability"),
    [
        # one failing point covers no interval, but it lies in it: before ADR-0022 the claim
        # was "supported" under both policies, without a diagnostic
        ({"x": {"points": [5]}}, "review_required", "warning", "error", "applicable"),
        ({"x": {"points": [5, 12]}}, "review_required", "warning", "error", "unknown"),
        ({}, "review_required", "warning", "error", "unknown"),
        ({"x": {"points": [12]}}, "supported", None, None, "out_of_scope"),
    ],
)
def test_a_failure_in_the_target_is_never_hidden_by_a_covering_pass(
    tmp_path: Path,
    scope: dict[str, Any],
    support: str,
    development: str | None,
    release: str | None,
    applicability: str,
) -> None:
    root = _project(
        tmp_path,
        _module(requirement='{"kind": "certified_numeric_bound"}'),
        toml='claims = ["claims/*.json"]\n',
    )
    _interval_claim(root)
    _record(
        root,
        kind="certified_numeric_bound",
        scope={"x": {"interval": [0, 9]}},
        oracle={"kind": "certified_bound", "revision": "tool 1"},
    )
    bad = _record(root, outcome="fail", scope=scope, tag="counterexample")
    for policy, severity_ in (("development", development), ("release", release)):
        report = _audit(root, policy)
        assert _support(report) == support
        assert _codes(report).get("SE4010") == severity_
        rows = {r["evidence_id"]: r for c in report.claims for r in c["evidence"]}
        assert rows[bad.evidence_id]["applicability"] == applicability


def test_a_located_failure_refutes_a_contract_claim_that_states_no_scope(tmp_path: Path) -> None:
    # nothing says where the claim is not meant to hold, so n = 5 is in it
    root = _project(tmp_path, _silent(_module()))
    _record(root)
    _record(root, outcome="fail", scope={"n": {"points": [5]}}, tag="bad")
    report = _audit(root, "release")
    assert _support(report) == "contradicted"
    assert _codes(report) == {"SE4004": "error"}


# --- a claim that does not say where it holds (ADR-0041) ---------------------------------------


def _silent(module: str) -> str:
    """The module with the contract that does not say for which cases its claim holds."""
    assert WHERE in module
    return module.replace(WHERE, "")


@pytest.mark.parametrize("scope", [{}, AT], ids=["the test is silent too", "the test names a case"])
@pytest.mark.parametrize(("policy", "level"), [("development", "warning"), ("release", "error")])
def test_no_test_shows_a_claim_that_does_not_say_where_it_holds(
    tmp_path: Path, scope: dict[str, Any], policy: str, level: str
) -> None:
    """The one that said least was believed most: silent test, silent claim, ``supported``."""
    root = _project(tmp_path, _silent(_module()))
    _record(root, scope=scope)
    report = _audit(root, policy)
    assert _support(report) == "unsupported"
    assert _codes(report) == {"SE4025": level}
    (said,) = [d.message for d in report.diagnostics]
    assert said == (
        "the claim does not say for which cases it holds, so no test can show it: "
        'state its scope, such as {"x": {"points": [1, 2]}}'
    )
    assert report.claims[0]["evidence"][0]["applicability"] == "unknown"
    # the same record, once the claim says it
    _project(root)
    _record(root)
    assert _support(_audit(root, policy)) == "supported"


@pytest.mark.parametrize("kind", sorted(CASE_KINDS))
def test_every_kind_that_is_about_cases_needs_them(tmp_path: Path, kind: str) -> None:
    root = _project(tmp_path, _silent(_module(requirement=json.dumps({"kind": kind}))))
    oracle = {"kind": "exact_solution", "revision": "1", "shared_dependencies": []}
    _record(root, kind=kind, scope={}, oracle=oracle)
    report = _audit(root, "development")
    assert (_support(report), _codes(report)["SE4025"]) == ("unsupported", "warning")


def test_a_review_and_a_proof_are_about_the_statement(tmp_path: Path) -> None:
    """Every kind is one or the other: about the cases it names, or about the claim as such."""
    assert {k for k, form in FORM_OF_KIND.items() if form != "proof"} == CASE_KINDS
    requirement = '{"any_of": [{"kind": "code_test"}, {"kind": "source_text_review"}]}'
    root = _project(tmp_path, _silent(_module(requirement=requirement)))
    _record(root, kind="code_test", scope={})
    assert _codes(_audit(root, "development")) == {"SE4005": "warning", "SE4025": "warning"}
    _record(root, kind="source_text_review", scope={}, trust="self_declared", producer="me")
    report = _audit(root, "development")
    assert (_support(report), report.diagnostics) == ("supported", [])


def test_a_claim_without_a_record_says_both(tmp_path: Path) -> None:
    root = _project(tmp_path, _silent(_module()))
    assert _codes(_audit(root, "development")) == {"SE4005": "warning", "SE4025": "warning"}


def test_the_claim_file_and_the_contract_agree_on_where(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nreferences = ["refs.json"]\nclaims = ["claims/*.json"]\n',
        encoding="utf-8",
    )
    _record(root)
    for scope, codes in (({}, {}), (AT, {}), ({"x": {"points": [1, 2]}}, {"SE1001": "error"})):
        (root / "claims").mkdir(exist_ok=True)
        claim = {
            "schema_version": "1.0",
            "claim_id": CLAIM,
            "subject": {"kind": "method", "id": METHOD},
            "proposition": "doubles exactly",
            "scope": scope,
            "requirement": {"kind": "code_test"},
        }
        (root / "claims" / "c.json").write_text(json.dumps(claim), encoding="utf-8")
        report = _audit(root, "development")
        assert (_codes(report), _support(report)) == (codes, "supported"), scope
        assert report.claims[0]["scope"] == AT
    assert "states another scope than the method contract" in report.diagnostics[0].message


def test_a_failure_of_older_code_still_does_not_count(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root)
    _record(root, outcome="fail", revision="sha256:" + "0" * 64, tag="old")
    report = _audit(root, "release")
    assert _support(report) == "supported"
    assert report.diagnostics == []


@pytest.mark.parametrize(
    ("kind", "requirement"),
    [
        ("code_test", '{"kind": "code_test"}'),
        ("equation_to_code_review", '{"kind": "equation_to_code_review"}'),
    ],
)
def test_release_never_accepts_what_development_flags(
    tmp_path: Path, kind: str, requirement: str
) -> None:
    """Trust is asked of support, not of doubt: an unattested failure was hidden by release."""
    root = _project(tmp_path, _module(requirement=requirement), toml='reviewers = ["alice"]\n')
    if kind == "code_test":
        _record(root)
    else:
        _record(
            root,
            kind=kind,
            trust="independently_reviewed",
            reviewer="alice",
            producer="bob",
            tag="review report",
        )
    assert _support(_audit(root, "release")) == "supported"
    bad = _record(root, kind=kind, outcome="fail", trust="self_declared", producer="me", tag="bad")
    for policy, level in (("development", "warning"), ("release", "error")):
        report = _audit(root, policy)
        assert _support(report) == "review_required"
        assert _codes(report) == {"SE4010": level}
        rows = {r["evidence_id"]: r for c in report.claims for r in c["evidence"]}
        assert (rows[bad.evidence_id]["counted"], rows[bad.evidence_id]["excluded"]) == (True, None)


def test_a_failing_convergence_record_counts_without_study_data(tmp_path: Path) -> None:
    # under release it was excluded for having no study (SE4015), although it failed
    root = _project(tmp_path)
    _record(root)
    _record(root, kind="convergence_study", outcome="fail", tag="bad")
    for policy, level in (("development", "warning"), ("release", "error")):
        report = _audit(root, policy)
        assert (_support(report), _codes(report)) == ("review_required", {"SE4010": level})


def test_what_release_supports_development_supports(tmp_path: Path) -> None:
    """Property over random logs: the stricter policy never gives the better answer."""
    rng = random.Random(20261222)
    seen = set()
    for case in range(40):
        folder = tmp_path / str(case)
        folder.mkdir()
        root = _project(folder)
        for number in range(rng.randint(1, 4)):
            _record(
                root,
                kind=rng.choice(["code_test", "code_test", "convergence_study", "benchmark"]),
                outcome=rng.choice(["pass", "pass", "pass", "fail", "inconclusive"]),
                trust=rng.choice(["ci_attested", "ci_attested", "self_declared"]),
                scope=rng.choice([AT, AT, {}, {"x": {"points": [3]}}]),
                tag=str(number),
            )
        development, release = (_support(_audit(root, p)) for p in ("development", "release"))
        seen.add((development, release))
        if release == "supported":
            assert development == "supported", case
    assert ("supported", "supported") in seen  # both answers occur, so the check is not empty
    assert ("review_required", "review_required") in seen


# --- what the support rests on (ADR-0023) --------------------------------------------------------

INDEPENDENT = '{"kind": "independent_numerical_test"}'


def _independent(root: Path, *, tag: str = "", **oracle: Any) -> str:
    stated = {"kind": "independent_implementation", "revision": "scipy 1.17", **oracle}
    record = _record(root, kind="independent_numerical_test", oracle=stated, tag=tag)
    return record.evidence_id


@pytest.mark.parametrize(
    ("oracle", "words"),
    [
        ({"kind": "none", "revision": None}, "names no oracle"),
        ({"kind": "none", "revision": None, "shared_dependencies": []}, "names no oracle"),
        ({}, "does not say what the oracle shares"),
    ],
)
def test_an_independent_test_states_its_independence(
    tmp_path: Path, oracle: dict[str, Any], words: str
) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    _independent(root, **oracle)
    development, release = _audit(root, "development"), _audit(root, "release")
    assert (_support(development), _codes(development)) == ("supported", {"SE4017": "warning"})
    assert (_support(release), _codes(release)) == (
        "unsupported",
        {"SE4017": "error", "SE4005": "error"},
    )
    assert words in next(d.message for d in release.diagnostics if d.code == "SE4017")


def test_an_oracle_that_shares_nothing_supports_the_claim(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    _independent(root, shared_dependencies=[])
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert (_support(report), _codes(report)) == ("supported", {})
        basis = report.claims[0]["rests_on"]
        assert (basis["environments"], basis["cut_sets"]) == ([[]], [])


def test_a_shared_dependency_is_reported_until_another_oracle_or_the_owner_clears_it(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    shared = _independent(root, shared_dependencies=["LAPACK dpotrf"])
    for policy, level in (("development", "warning"), ("release", "error")):
        report = _audit(root, policy)
        assert (_support(report), _codes(report)) == ("supported", {"SE4018": level})
        message = report.diagnostics[0].message
        assert "'LAPACK dpotrf'" in message
        assert shared in message
        row = report.claims[0]["evidence"][0]
        assert row["shared_dependencies"] == ["LAPACK dpotrf"]
    (found,) = coverage(report.claims)["claims"]
    assert {
        "claim_id": CLAIM,
        "action": "separate_oracle",
        "dependencies": ["LAPACK dpotrf"],
    } in plan({"claims": [found]})
    # the owner accepts it, in another spelling
    toml = root / "pyproject.toml"
    plain = toml.read_text(encoding="utf-8")
    toml.write_text(plain + 'accepted-common-causes = ["lapack  DPOTRF"]\n', encoding="utf-8")
    report = _audit(root, "release")
    assert _codes(report) == {}
    assert report.claims[0]["rests_on"]["accepted"] == ["LAPACK dpotrf"]
    # or a second record whose oracle does not use it
    toml.write_text(plain, encoding="utf-8")
    _independent(root, tag="hand", kind="hand_derivation", shared_dependencies=[])
    report = _audit(root, "release")
    assert _codes(report) == {}
    assert report.claims[0]["rests_on"]["single_points"] == []


def test_two_oracles_with_one_cause_are_one_point_of_failure(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    _independent(root, tag="scipy", shared_dependencies=["openblas", "lapack"])
    _independent(root, tag="matlab", revision="R2026b", shared_dependencies=["mkl", "LAPACK"])
    basis = _audit(root, "release").claims[0]["rests_on"]
    assert basis["single_points"] == ["LAPACK"]  # one name for two spellings
    assert basis["cut_sets"] == [["LAPACK"], ["mkl", "openblas"]]


def test_the_audit_finds_a_source_the_method_and_the_oracle_share(tmp_path: Path) -> None:
    # the method cites REF-A
    for number, (revision, stated, found) in enumerate(
        [
            ("derived again from REF-A, eq. 4", [], ["REF-A"]),
            ("derived again from REF-A, eq. 4", ["REF-A"], []),  # stated: nothing to add
            ("REF-A-2 and REF-B", [], []),  # other references
        ]
    ):
        folder = tmp_path / str(number)
        folder.mkdir()
        root = _project(folder, _module(requirement=INDEPENDENT))
        _independent(root, kind="hand_derivation", revision=revision, shared_dependencies=stated)
        report = _audit(root, "release")
        row = report.claims[0]["evidence"][0]
        assert (row["shared_dependencies"], row["found_dependencies"]) == (stated, found)
        assert _codes(report) == ({"SE4018": "error"} if "REF-A" in stated + found else {})


def test_a_withdrawn_assumption_takes_its_records_with_it(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    lost = _independent(root, tag="scipy", shared_dependencies=["lapack"])
    toml = root / "pyproject.toml"
    plain = toml.read_text(encoding="utf-8")
    toml.write_text(plain + 'withdrawn-assumptions = ["LAPACK", "lapak"]\n', encoding="utf-8")
    report = _audit(root, "development")
    assert (_support(report), _codes(report)) == ("unsupported", {"SE4005": "warning"})
    (row,) = [r for r in report.claims[0]["evidence"] if r["evidence_id"] == lost]
    assert row["excluded"] == "rests on the withdrawn assumption 'LAPACK'"
    # a name nothing rests on is a typo until shown otherwise
    assert any("'lapak' names nothing" in note for note in report.notes)
    # a failure still counts: doubt needs no assumption
    _record(
        root,
        kind="independent_numerical_test",
        outcome="fail",
        tag="bad",
        oracle={
            "kind": "independent_implementation",
            "revision": "x",
            "shared_dependencies": ["lapack"],
        },
    )
    assert _support(_audit(root, "development")) == "contradicted"


def test_what_is_left_without_an_assumption(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    scipy = _independent(root, tag="scipy", shared_dependencies=["lapack"])
    (claim,) = _audit(root, "release").claims
    answer = without(claim, ["LAPACK"])
    assert (answer["met"], answer["holds"], answer["lost"]) == (True, False, [scipy])
    assert answer["unmet"] == ["independent_numerical_test"]
    _independent(root, tag="hand", kind="hand_derivation", shared_dependencies=[])
    (claim,) = _audit(root, "release").claims
    answer = without(claim, ["lapack"])
    assert (answer["holds"], answer["lost"]) == (True, [scipy])


def test_the_report_carries_the_basis_through_coverage(tmp_path: Path) -> None:
    root = _project(tmp_path, _module(requirement=INDEPENDENT))
    _independent(root, shared_dependencies=["lapack"])
    (claim,) = _audit(root, "release").claims
    assert claim_coverage(claim)["rests_on"] == claim["rests_on"]
    json.dumps(claim)  # the report is JSON


# --- a failure cannot be erased (ADR-0028) ------------------------------------------------


def _created(root: Path, evidence: Evidence) -> Path:
    """The file of the ``created`` event of ``evidence``."""
    for path, event in EvidenceLog(root).read().events:
        if event.evidence_id == evidence.evidence_id and event.action == "created":
            return root / path
    raise AssertionError(f"{evidence.evidence_id} is not in the log")


def _artifact(root: Path, evidence: Evidence) -> Path:
    assert evidence.artifact_uri is not None
    return root / evidence.artifact_uri


def _checkpoint(root: Path) -> str:
    log = EvidenceLog(root)
    check, _ = add_checkpoint(log, [event for _, event in log.read().events])
    assert not check.problems
    (head,) = check.heads
    return head


@pytest.mark.parametrize("policy", ["development", "release"])
def test_deleting_the_event_of_a_failing_run_changes_nothing(tmp_path: Path, policy: str) -> None:
    root = _project(tmp_path)
    _record(root, tag="good")
    bad = _record(root, outcome="fail", tag="bad")
    assert _support(_audit(root, policy)) == "review_required"
    _created(root, bad).unlink()
    report = _audit(root, policy)
    assert _support(report) == "review_required"
    level = "warning" if policy == "development" else "error"
    assert _codes(report) == {"SE4010": level, "SE4020": level}
    rows = {row["outcome"]: row for row in report.claims[0]["evidence"]}
    assert (rows["fail"]["status"], rows["fail"]["counted"]) == ("unrecorded", True)
    assert rows["pass"]["status"] == "active"
    _created(root, _record(root, tag="other")).unlink()  # a pass without its record is no record
    assert len(_audit(root, policy).claims[0]["evidence"]) == 2


def test_an_unrecorded_failure_is_judged_like_a_recorded_one(tmp_path: Path) -> None:
    """Of older code it is stale; it is not a finding then, and the claim stays supported."""
    root = _project(tmp_path)
    old = _record(root, outcome="fail", revision="sha256:" + "0" * 64, tag="old")
    _record(root, tag="good")
    _created(root, old).unlink()
    report = _audit(root, "release")
    assert (_support(report), _codes(report)) == ("supported", {})
    assert {r["applicability"] for r in report.claims[0]["evidence"]} == {"applicable", "stale"}


@pytest.mark.parametrize("damage", ["missing", "changed"])
@pytest.mark.parametrize("policy", ["development", "release"])
def test_a_failing_record_counts_without_its_artifact(
    tmp_path: Path, policy: str, damage: str
) -> None:
    root = _project(tmp_path)
    _record(root, tag="good")
    bad = _record(root, outcome="fail", tag="bad")
    path = _artifact(root, bad)
    path.unlink() if damage == "missing" else path.write_text("{}", encoding="utf-8")
    report = _audit(root, policy)
    assert _support(report) == "review_required"
    assert _codes(report)["SE4001"] == "error"


def test_a_log_known_to_be_incomplete_supports_nothing(tmp_path: Path) -> None:
    root = _project(tmp_path)
    good, spare = _record(root, tag="good"), _record(root, tag="spare")
    head = _checkpoint(root)
    assert _support(_audit(root, "release", CLEAN, head)) == "supported"
    for path in (_created(root, spare), _artifact(root, spare)):
        path.unlink()
    for policy in ("development", "release"):
        report = _audit(root, policy)
        assert _codes(report) == {"SE4019": "error"}
        assert _support(report) == "review_required"  # what is gone may have been a failure
        assert "a failing record may be missing" in report.claims[0]["reasons"][0]
        assert report.methods[0]["supported"] is False
    # an event file that cannot be read may be a failing record as well
    _created(root, good).write_text("{", encoding="utf-8")
    _record(root, tag="new")
    assert _support(_audit(root, "development")) == "review_required"


def test_the_expected_head_shows_that_checkpoints_were_deleted(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root, tag="good")
    old = _checkpoint(root)
    bad = _record(root, outcome="fail", tag="bad")
    head = _checkpoint(root)
    newest = root / f".science/evidence/checkpoints/CP-{head[7:23]}.json"
    for path in (_created(root, bad), _artifact(root, bad), newest):
        path.unlink()
    assert _support(_audit(root, "release", CLEAN, old)) == "supported"  # nothing shows it
    report = _audit(root, "release", CLEAN, old, head)
    assert (_support(report), _codes(report)) == ("review_required", {"SE4019": "error"})
    assert report.to_dict()["log"] == {
        "events": 1,
        "checkpoints": 1,
        "heads": [old],
        "unlisted_events": 0,
        "runs": [],
        "expected_heads": [old, head],
    }


def test_release_names_what_could_be_deleted_unnoticed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert not any("checkpoint" in n for n in _audit(root, "release").notes)  # an empty log
    _record(root, tag="a")
    assert any("has no checkpoint" in n for n in _audit(root, "release").notes)
    head = _checkpoint(root)
    notes = _audit(root, "release").notes
    assert [n for n in notes if "checkpoint" in n] == [n for n in notes if "--expect-head" in n]
    assert _notes(_audit(root, "release", CLEAN, head)) == []
    _record(root, tag="b")
    (note,) = _notes(_audit(root, "release", CLEAN, head))
    assert note.startswith("1 event(s) are newer than the last checkpoint")
    assert _audit(root, "development").notes == []


def test_a_withdrawn_failure_is_named_in_the_notes(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _record(root, tag="good")
    bad = _record(root, outcome="fail", tag="bad")
    old = _record(root, outcome="fail", revision="sha256:" + "0" * 64, tag="old")
    log = EvidenceLog(root)
    for evidence in (bad, old):
        log.revoke(evidence.evidence_id, reason="the test was wrong", source="me", at=None)
    report = _audit(root, "development")
    assert (_support(report), _codes(report)) == ("supported", {})
    assert report.notes == [
        "failing records withdrawn by a later event: "
        f"{bad.evidence_id} (revoked: the test was wrong)"
    ]


def test_no_deletion_makes_a_claim_supported(tmp_path: Path) -> None:
    """Whatever is deleted from the log, a claim it did not support stays unsupported.

    Every subset of the files of a log with a failing, a revoked and a disputed record; the
    auditor knows the head. Without the head the newest checkpoints could go as well.
    """
    (tmp_path / "project").mkdir()
    root = _project(tmp_path / "project")
    log = EvidenceLog(root)
    for case in ("fail", "revoked", "disputed"):
        shutil.rmtree(log.directory, ignore_errors=True)
        if case == "fail":
            _record(root, tag="good")
            _record(root, outcome="fail", tag="bad")
        else:
            good = _record(root, tag="good").evidence_id
            change = log.revoke if case == "revoked" else log.dispute
            change(good, reason="wrong", source="me", at=None)
        head = _checkpoint(root)
        assert _support(_audit(root, "release", CLEAN, head)) != "supported"
        files = sorted(p for p in log.directory.rglob("*") if p.is_file())
        assert len(files) == {"fail": 5, "revoked": 4, "disputed": 4}[case]
        shutil.copytree(log.directory, tmp_path / case)
        for mask in range(1, 2 ** len(files)):
            for number, path in enumerate(files):
                if mask >> number & 1:
                    path.unlink()
            for policy in ("development", "release"):
                assert _support(_audit(root, policy, CLEAN, head)) != "supported", (case, mask)
            shutil.copytree(tmp_path / case, log.directory, dirs_exist_ok=True)


OTHER = "tests/test_other.py"


def _touch(root: Path, how: str) -> None:
    path = root / OTHER
    path.unlink() if how == "deleted" else path.write_bytes(path.read_bytes() + b"# touched\n")


@pytest.mark.parametrize("how", ["edited", "deleted"])
@pytest.mark.parametrize("policy", ["development", "release"])
def test_editing_or_deleting_the_failing_test_closes_nothing(
    tmp_path: Path, policy: str, how: str
) -> None:
    """The code that failed is the same code; another test passing does not answer the failure."""
    root = _project(tmp_path)
    _record(root, tag="good")
    bad = _record(root, outcome="fail", tag="bad", file=OTHER)
    _touch(root, how)
    report = _audit(root, policy)
    assert _support(report) == "review_required"
    reason = report.claims[0]["reasons"][-1]
    assert reason.startswith(f"{bad.evidence_id} failed and its test file {OTHER} ")
    row = next(r for r in report.claims[0]["evidence"] if r["outcome"] == "fail")
    assert (row["applicability"], row["outdated"] is not None) == ("applicable", True)


def _about(root: Path, scope: dict[str, Any]) -> None:
    """A claim file that gives the contract's claim the target ``scope``."""
    (root / "claims").mkdir()
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "doubles exactly",
        "scope": scope,
        "requirement": {"kind": "code_test"},
    }
    (root / "claims" / "c.json").write_text(json.dumps(claim), encoding="utf-8")


def _again(root: Path, **fields: Any) -> None:
    """The failing test is edited and run again (``fields`` of the new record)."""
    scope = {"n": {"points": [1, 2]}}
    _about(root, scope)
    _record(root, tag="good", scope=scope)
    _record(root, outcome="fail", tag="bad", file=OTHER, scope=scope)
    _touch(root, "edited")
    _record(root, **{"tag": "again", "file": OTHER, "scope": scope, **fields})


def test_the_same_test_passing_again_closes_its_failure(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    _again(root)
    for policy in ("development", "release"):
        assert _support(_audit(root, policy)) == "supported"
    rows = _audit(root, "release").claims[0]["evidence"]
    assert [r["applicability"] for r in rows if r["outcome"] == "fail"] == ["stale"]


@pytest.mark.parametrize(
    "fields",
    [
        {"file": TEST_FILE},  # another test
        {"scope": {"n": {"points": [1]}}},  # not on the case that failed
        {"outcome": "not_run"},  # skipped
        {"outcome": "inconclusive"},
        {"revision": "sha256:" + "0" * 64},  # other code
        {"sign": False},  # nobody vouches for the pass
    ],
    ids=["other-test", "narrower", "skipped", "inconclusive", "other-code", "unsigned"],
)
def test_what_does_not_close_a_failure(tmp_path: Path, fields: dict[str, Any]) -> None:
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    _again(root, **fields)
    assert _support(_audit(root, "release")) == "review_required"


def test_a_failure_that_no_test_names_is_closed_by_none(tmp_path: Path) -> None:
    """Its artifact is no run of a test, so no later run is known to be the same one."""
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    scope = {"n": {"points": [1, 2]}}
    _about(root, scope)
    _record(root, outcome="fail", trust="self_declared", tag="by-hand", scope=scope)
    _record(root, tag="good", scope=scope)
    _record(root, trust="self_declared", tag="also-by-hand", scope=scope)
    assert _support(_audit(root, "development")) == "review_required"


def test_a_failure_outside_the_target_needs_no_second_run(tmp_path: Path) -> None:
    root = _project(tmp_path, toml='claims = ["claims/*.json"]\n')
    _about(root, {"n": {"points": [1]}})
    _record(root, tag="good", scope={"n": {"points": [1]}})
    _record(root, outcome="fail", tag="bad", file=OTHER, scope={"n": {"points": [9]}})
    _touch(root, "deleted")
    report = _audit(root, "release")
    assert (_support(report), report.claims[0]["reasons"]) == ("supported", [])


def test_release_names_tests_that_failed_on_earlier_code_and_never_ran_again(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    _record(root, tag="good")
    head = _checkpoint(root)
    _record(root, outcome="fail", revision="sha256:" + "0" * 64, tag="old", file=OTHER)
    report = _audit(root, "release", CLEAN, _checkpoint(root), head)
    assert _support(report) == "supported"  # the code that failed is gone (ADR-0022)
    assert _notes(report) == [
        "1 test(s) failed on earlier code and have no verdict on the current code: "
        f"{OTHER}::test_double"
    ]
    _record(root, tag="ran", file=OTHER)
    assert _notes(_audit(root, "release", CLEAN, _checkpoint(root))) == []


# --- support from records that each hold a part of the target (ADR-0032) --------------------------


CLAIM_FILES = 'claims = ["claims/*.json"]\n'


def _over(root: Path, scope: dict[str, Any], requirement: dict[str, Any]) -> Path:
    """A project whose one claim is about ``scope`` and asks for ``requirement``."""
    _project(root, _module(requirement=json.dumps(requirement)), toml=CLAIM_FILES)
    (root / "claims").mkdir(exist_ok=True)
    claim = {
        "schema_version": "1.0",
        "claim_id": CLAIM,
        "subject": {"kind": "method", "id": METHOD},
        "proposition": "doubles exactly",
        "scope": scope,
        "requirement": requirement,
    }
    (root / "claims" / "double.json").write_text(json.dumps(claim), encoding="utf-8")
    return root


BOUND = {"kind": "certified_numeric_bound"}
TOOL = {"kind": "certified_bound", "revision": "arb 2.23"}


@pytest.mark.parametrize("policy", ["development", "release"])
def test_three_cases_in_three_records_support_the_claim(tmp_path: Path, policy: str) -> None:
    root = _over(tmp_path, {"n": {"points": [1, 2, 3]}}, {"kind": "code_test"})
    ids = {n: _record(root, scope={"n": {"points": [n]}}).evidence_id for n in (1, 2)}
    report = _audit(root, policy)
    assert (_support(report), set(_codes(report))) == ("unsupported", {"SE4003"})
    (said,) = [d.message for d in report.diagnostics if d.code == "SE4003"]
    assert said.count("(a part of it)") == 2
    assert said.endswith("; no record covers n = 3")
    (row,) = report.claims
    assert row["joined"] is None
    assert [(e["applicability"], e["supports"]) for e in row["evidence"]] == [
        ("partial", False)
    ] * 2

    ids[3] = _record(root, scope={"n": {"points": [3]}}).evidence_id
    report = _audit(root, policy)
    assert (_support(report), _codes(report)) == ("supported", {})
    (row,) = report.claims
    assert [(e["applicability"], e["supports"]) for e in row["evidence"]] == [("partial", True)] * 3
    assert (row["required_evidence"], row["obligations"]["alternatives"]) == ([], [[]])
    assert (row["joined"]["parts"], row["joined"]["confidence"]) == (3, None)
    shown = {part["regions"][0]["n"]["value"]: part["evidence"] for part in row["joined"]["listed"]}
    assert shown == {n: [ids[n]] for n in (1, 2, 3)}
    assert report.methods[0]["supported"] is True


def test_two_bounds_support_a_range_only_without_a_hole(tmp_path: Path) -> None:
    root = _over(tmp_path, {"x": {"interval": [0, 9]}}, BOUND)
    _record(root, kind=BOUND["kind"], oracle=TOOL, scope={"x": {"interval": [0, 3]}})
    _record(root, kind=BOUND["kind"], oracle=TOOL, scope={"x": {"interval": [5, 12]}})
    report = _audit(root, "release")
    assert _support(report) == "unsupported"
    (said,) = [d.message for d in report.diagnostics if d.code == "SE4003"]
    assert said.endswith("; no record covers x in (3, 5)")

    _record(root, kind=BOUND["kind"], oracle=TOOL, scope={"x": {"interval": [3, 5]}})
    assert _support(_audit(root, "release")) == "supported"
    # one failing case in any of the parts still refutes the whole (ADR-0022)
    _record(root, outcome="fail", scope={"x": {"points": [4]}})
    report = _audit(root, "release")
    assert (_support(report), set(_codes(report))) == ("review_required", {"SE4010"})


def test_a_part_may_be_shown_twice_and_every_part_needs_every_kind(tmp_path: Path) -> None:
    root = _over(
        tmp_path,
        {"n": {"points": [1, 2]}},
        {"all_of": [{"kind": "code_test"}, {"kind": "benchmark"}]},
    )
    _record(root, scope={"n": {"points": [1, 2]}})
    _record(root, kind="benchmark", scope={"n": {"points": [1]}})
    _record(root, kind="benchmark", scope={"n": {"points": [1]}}, tag="again")
    report = _audit(root, "development")
    assert (_support(report), report.claims[0]["obligations"]["alternatives"]) == (
        "unsupported",
        [["benchmark"]],
    )
    _record(root, kind="benchmark", scope={"n": {"points": [2]}})
    report = _audit(root, "development")
    assert _support(report) == "supported"
    # the test holds the whole target and is part of the support like the three benchmarks
    assert [e["applicability"] for e in report.claims[0]["evidence"]].count("partial") == 3
    assert all(e["supports"] for e in report.claims[0]["evidence"])


def test_a_record_that_does_not_count_shows_no_part(tmp_path: Path) -> None:
    root = _over(tmp_path, {"n": {"points": [1, 2]}}, {"kind": "code_test"})
    _record(root, scope={"n": {"points": [1]}})
    _record(root, scope={"n": {"points": [2]}}, trust="self_declared", producer="local")
    assert _support(_audit(root, "development")) == "supported"
    report = _audit(root, "release")  # nobody attested the second case
    assert _support(report) == "unsupported"
    (row,) = [e for e in report.claims[0]["evidence"] if not e["counted"]]
    assert (row["applicability"], row["supports"]) == ("out_of_scope", False)

    stale = _record(root, scope={"n": {"points": [2]}}, revision="sha256:" + "0" * 64)
    report = _audit(root, "release")
    assert _support(report) == "unsupported"
    (row,) = [e for e in report.claims[0]["evidence"] if e["evidence_id"] == stale.evidence_id]
    assert (row["applicability"], row["supports"]) == ("stale", False)


def test_a_routine_shared_in_one_part_would_hide_an_error_there(tmp_path: Path) -> None:
    kind = "independent_numerical_test"
    root = _over(tmp_path, {"n": {"points": [1, 2]}}, {"kind": kind})

    def compare(n: int, *shared: str) -> None:
        oracle = {
            "kind": "independent_implementation",
            "revision": "scipy 1.17",
            "shared_dependencies": list(shared),
        }
        _record(root, kind=kind, scope={"n": {"points": [n]}}, oracle=oracle)

    compare(1)
    compare(2, "LAPACK")
    report = _audit(root, "development")
    assert (_support(report), _codes(report)) == ("supported", {"SE4018": "warning"})
    assert report.claims[0]["rests_on"]["single_points"] == ["LAPACK"]
    compare(2)
    report = _audit(root, "development")
    assert (_support(report), _codes(report)) == ("supported", {})


def test_a_record_split_by_case_supports_exactly_what_it_did(tmp_path: Path) -> None:
    """One record of all cases or one record of each: the audit answers the same."""
    rng = random.Random(20261223)
    answers = []
    for trial in range(14):
        target = {"n": rng.sample([1, 2, 3], rng.randint(1, 3)), "b": ["np", "jax"]}
        ran = {
            "n": rng.sample([1, 2, 3], rng.randint(1, 3)),
            "b": rng.choice([["np", "jax"], ["np"]]),
        }
        found = []
        for split in (False, True):
            scope = {"n": {"points": target["n"]}, "b": {"set": target["b"]}}
            root = _over(tmp_path / f"{trial}-{split}", scope, {"kind": "code_test"})
            whole = [(ran["n"], ran["b"])]
            cases = [([n], [b]) for n in ran["n"] for b in ran["b"]] if split else whole
            for n, b in cases:
                _record(root, scope={"n": {"points": n}, "b": {"set": b}}, tag=f"{n}{b}")
            found.append(_support(_audit(root, "release")))
        assert found[0] == found[1], (target, ran)
        answers.append(found[0])
    assert set(answers) == {"supported", "unsupported"}


# --- a range that no test can have run (ADR-0033) ------------------------------------------------


def _old_record(root: Path, kind: str, scope: dict[str, Any], outcome: str = "pass") -> str:
    """A record as an older version wrote it: today no producer makes one with this scope."""
    oracle = {"kind": "independent_implementation", "revision": "scipy", "shared_dependencies": []}
    return _record(root, kind=kind, scope=scope, oracle=oracle, outcome=outcome).evidence_id


@pytest.mark.parametrize("policy", ["development", "release"])
def test_a_range_stated_by_an_independent_test_shows_nothing(tmp_path: Path, policy: str) -> None:
    kind = "independent_numerical_test"
    root = _over(tmp_path, {"x": {"interval": [0, 9]}}, {"kind": kind})
    _old_record(root, kind, {"x": {"interval": [0, 9]}})
    report = _audit(root, policy)
    severity = "warning" if policy == "development" else "error"
    assert _support(report) == "unsupported"
    assert _codes(report)["SE4023"] == severity
    (said,) = [d.message for d in report.diagnostics if d.code == "SE4023"]
    assert "states a range for x, and a test covers the values it ran" in said
    (row,) = report.claims[0]["evidence"]
    assert (row["counted"], row["supports"]) == (False, False)
    # it does not count for one of its points either: which ones it ran is not recorded
    root = _over(tmp_path / "point", {"x": {"points": [4]}}, {"kind": kind})
    _old_record(root, kind, {"x": {"interval": [0, 9]}})
    assert _support(_audit(root, policy)) == "unsupported"


def test_a_failure_somewhere_in_the_range_still_counts(tmp_path: Path) -> None:
    kind = "independent_numerical_test"
    root = _over(tmp_path, {"x": {"interval": [0, 9]}}, {"kind": kind})
    _old_record(root, kind, {"x": {"interval": [2, 5]}}, outcome="fail")
    report = _audit(root, "release")
    assert (_support(report), "SE4023" in _codes(report)) == ("contradicted", False)


def test_a_revoked_range_is_not_reported_again(tmp_path: Path) -> None:
    kind = "independent_numerical_test"
    root = _over(tmp_path, {"x": {"points": [4]}}, {"kind": kind})
    old = _old_record(root, kind, {"x": {"interval": [0, 9]}})
    EvidenceLog(root).revoke(old, reason="it ran x = 4 only", source="test")
    _old_record(root, kind, {"x": {"points": [4]}})
    report = _audit(root, "release")
    assert (_support(report), _codes(report)) == ("supported", {})


@pytest.mark.parametrize("kind", ["experimental_validation", "certified_numeric_bound"])
def test_a_range_between_measured_cases_is_named_in_the_notes(tmp_path: Path, kind: str) -> None:
    root = _over(tmp_path, {"x": {"interval": [0, 9]}}, {"kind": kind})
    oracle = {"kind": "experimental", "revision": "campaign 3"}
    record = _record(root, kind=kind, scope={"x": {"interval": [0, 9]}}, oracle=oracle)
    report = _audit(root, "release")
    assert _support(report) == "supported"
    said = [note for note in report.notes if "judgment of their author" in note]
    assert len(said) == (kind == "experimental_validation")  # a bound holds over its range
    assert all(record.evidence_id in note for note in said)


def test_no_new_record_states_such_a_range(tmp_path: Path) -> None:
    root = _project(tmp_path)
    document = {
        **_record(root, scope={"x": {"points": [1]}}).to_dict(),
        "kind": "independent_numerical_test",
        "scope": {"x": {"quantity": {"interval": [0, 9], "unit": "km"}}},
    }
    with pytest.raises(SchemaError, match=r"scope\.x: an independent_numerical_test record covers"):
        EvidenceLog(root).record_manual(document, source="test")
