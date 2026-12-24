"""Forged evidence under ``ykn evidence audit --policy release``, end to end.

These are the adversarial checks of the evidence audit turned into regression
tests: a project whose method is deliberately wrong (it triples instead of
doubling) sits in a clean Git work tree, and a record is written straight
into the log (bypassing ``record_manual``, which would demote it). Before the
fix both forgeries passed ``release`` with exit code 0. The positive control
shows that a record the plugin would write, signed with the auditor's key,
still passes, so the failures are not caused by the fixture.

The attestation key is a synthetic test value.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, collect_inputs
from ykn.cli import ExitCode, main
from ykn.evidence.attestation import ENV_KEY, ENV_KEY_ID, AttestationKey, sign
from ykn.evidence.records import Evidence
from ykn.evidence.runs import ARTIFACT_SCHEMA
from ykn.evidence.store import EvidenceLog
from ykn.evidence.subject import subject_revision

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="git is not installed")

KEY = "synthetic-test-attestation-key-0123456789"
CLAIM = "pkg.arith.double#exact"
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
MODULE = """from ykn import scientific_method, source

@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="doubles a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    revision=1,
    required_claims=[
        {"claim_id": "pkg.arith.double#exact", "proposition": "doubles exactly",
         "requirement": {"kind": "KIND"}, "scope": {"x": {"points": [1]}}},
    ],
)
@source("REF-A", where="eq. 1", review="equation_read")
def double(x):
    return 3 * x  # deliberately WRONG: triples
"""


def _git(root: Path, *args: str) -> None:
    assert GIT is not None
    subprocess.run(
        [GIT, "-c", "user.name=a", "-c", "user.email=a@b", "-c", "core.autocrlf=false", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _project(root: Path, kind: str, toml: str = "") -> str:
    """Write and commit the project; return the subject revision of its method."""
    (root / "src" / "pkg").mkdir(parents=True)
    files = {
        "pyproject.toml": '[tool.ykn]\nroots = ["src"]\nreferences = ["refs.json"]\n' + toml,
        "refs.json": json.dumps([REFERENCE]),
        "src/pkg/__init__.py": "",
        "src/pkg/arith.py": MODULE.replace("KIND", kind),
        ".gitignore": ".science/catalog.json\n",
        "tests/test_double.py": "def test_double():\n    assert True  # asserts nothing\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(text.encode("utf-8"))  # LF, whatever the platform
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "init")
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings)
    assert built.catalog is not None
    revision = subject_revision(built.catalog["methods"][0])
    assert revision is not None
    return revision


def _commit_and_audit(
    root: Path, capsys: pytest.CaptureFixture[str], policy: str
) -> tuple[int, dict[str, Any]]:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "evidence", "--allow-empty")
    code = main(["evidence", "audit", "--policy", policy, "--json"])
    return code, json.loads(capsys.readouterr().out)


def _codes(document: dict[str, Any]) -> dict[str, str]:
    return {d["code"]: d["severity"] for d in document["diagnostics"]}


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv(ENV_KEY, KEY)  # the auditor holds the key; the forger does not
    monkeypatch.delenv(ENV_KEY_ID, raising=False)
    return root


def _fields(revision: str, **changes: Any) -> dict[str, Any]:
    return {
        "claim_id": CLAIM,
        "kind": "code_test",
        "outcome": "pass",
        "subject_revision": revision,
        "scope": {"x": {"points": [1]}},
        "oracle": {"kind": "none", "revision": None},
        "trust": "ci_attested",
        "producer": "ci",
        "reviewer": None,
        "executed_at": "2026-12-13T10:00:00Z",
        **changes,
    }


def test_a_forged_ci_attested_text_artifact_fails_release(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """attack_evidence.py: a hand-written ci_attested pass whose artifact says "trust me"."""
    revision = _project(workdir, "code_test")
    log = EvidenceLog(workdir)
    uri, digest = log.write_artifact(b"trust me, it passed", "txt")
    forged = Evidence.create(**_fields(revision, artifact_uri=uri, artifact_digest=digest))
    log.record(forged, reason="forged", source="me", at=None)
    code, document = _commit_and_audit(workdir, capsys, "release")
    assert document["work_tree"]["status"] == "clean", document["work_tree"]
    assert code == ExitCode.POLICY_VIOLATION
    assert document["claims"][0]["support"] == "unsupported"
    assert _codes(document) == {"SE4001": "error", "SE4005": "error"}


def test_a_forged_run_artifact_without_the_key_fails_release(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same forgery with a well-formed run artifact: only the attestation is missing."""
    revision = _project(workdir, "code_test")
    log = EvidenceLog(workdir)
    fields = _fields(revision)
    test = (workdir / "tests" / "test_double.py").read_bytes()
    artifact = {
        "schema": ARTIFACT_SCHEMA,
        "phases": {"setup": {"outcome": "passed"}, "call": {"outcome": "passed"}},
        "test_file": {
            "path": "tests/test_double.py",
            "digest": "sha256:" + hashlib.sha256(test).hexdigest(),
        },
        **{k: fields[k] for k in ("claim_id", "kind", "outcome", "subject_revision")},
        **{k: fields[k] for k in ("scope", "oracle", "executed_at")},
    }
    uri, digest = log.write_artifact(json.dumps(artifact).encode())
    fields.update(artifact_uri=uri, artifact_digest=digest)
    forged = Evidence.create(**fields)
    wrong_key = AttestationKey(b"a guessed key, not the auditor's one", None)
    log.record(forged, reason="forged", source="me", at=None)
    log.record(
        Evidence.create(**fields, attestation=sign(forged.to_dict(), wrong_key)),
        reason="forged with a guessed key",
        source="me",
        at=None,
    )
    code, document = _commit_and_audit(workdir, capsys, "release")
    assert code == ExitCode.POLICY_VIOLATION
    assert _codes(document) == {"SE4005": "error", "SE4012": "error"}
    rows = document["claims"][0]["evidence"]
    assert {(r["effective_trust"], r["counted"]) for r in rows} == {("self_declared", False)}
    # development stays lenient, but says so
    code, document = _commit_and_audit(workdir, capsys, "development")
    assert (code, _codes(document)) == (ExitCode.OK, {"SE4012": "warning"})


def test_a_record_signed_with_the_auditors_key_passes_release(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Positive control: the fixture itself does not make release fail."""
    revision = _project(workdir, "code_test")
    log = EvidenceLog(workdir)
    fields = _fields(revision)
    test = (workdir / "tests" / "test_double.py").read_bytes()
    artifact = {
        "schema": ARTIFACT_SCHEMA,
        "phases": {"setup": {"outcome": "passed"}, "call": {"outcome": "passed"}},
        "test_file": {
            "path": "tests/test_double.py",
            "digest": "sha256:" + hashlib.sha256(test).hexdigest(),
        },
        **{k: fields[k] for k in ("claim_id", "kind", "outcome", "subject_revision")},
        **{k: fields[k] for k in ("scope", "oracle", "executed_at")},
    }
    fields["artifact_uri"], fields["artifact_digest"] = log.write_artifact(
        json.dumps(artifact).encode()
    )
    unsigned = Evidence.create(**fields)
    key = AttestationKey(KEY.encode(), None)
    log.record(
        Evidence.create(**fields, attestation=sign(unsigned.to_dict(), key)),
        reason="signed as the plugin would",
        source="test",
        at=None,
    )
    code, document = _commit_and_audit(workdir, capsys, "release")
    assert (code, document["diagnostics"]) == (ExitCode.OK, [])
    assert document["claims"][0]["support"] == "supported"


def _review_fields(revision: str, uri: str, digest: str) -> dict[str, Any]:
    return _fields(
        revision,
        kind="equation_to_code_review",
        trust="independently_reviewed",
        reviewer="alice",
        producer="bob",
        artifact_uri=uri,
        artifact_digest=digest,
    )


def test_a_forged_independent_review_fails_release(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """attack_review.py: bob writes a review record in alice's name with no review document."""
    revision = _project(workdir, "equation_to_code_review", 'reviewers = ["alice"]\n')
    log = EvidenceLog(workdir)
    uri, digest = log.write_artifact(b"alice says ok (written by bob)", "txt")
    log.record(
        Evidence.create(**_review_fields(revision, uri, digest)),
        reason="forged",
        source="me",
        at=None,
    )
    code, document = _commit_and_audit(workdir, capsys, "release")
    assert document["work_tree"]["status"] == "clean", document["work_tree"]
    assert code == ExitCode.POLICY_VIOLATION
    assert document["claims"][0]["support"] == "unsupported"
    assert _codes(document) == {"SE4005": "error", "SE4013": "error"}


def test_a_review_with_its_review_document_passes_release(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Positive control. The document is not signed: see provenance/04_evidence.md."""
    revision = _project(workdir, "equation_to_code_review", 'reviewers = ["alice"]\n')
    log = EvidenceLog(workdir)
    review = {
        "schema": "ykn-review/1",
        "claim_id": CLAIM,
        "kind": "equation_to_code_review",
        "subject_revision": revision,
        "reviewer": "alice",
        "verdict": "pass",
    }
    uri, digest = log.write_artifact(json.dumps(review).encode())
    log.record(
        Evidence.create(**_review_fields(revision, uri, digest)),
        reason="reviewed",
        source="alice",
        at=None,
    )
    code, document = _commit_and_audit(workdir, capsys, "release")
    assert (code, document["diagnostics"]) == (ExitCode.OK, [])
