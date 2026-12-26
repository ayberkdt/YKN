"""Raw run artifacts written by the pytest plugin, and their agreement with a record.

An evidence record produced from a test run points at an artifact file: the
raw outcome of every test phase, the claim and scope the test was mapped to,
the subject revision, the commit and the environment (SSS-TST-008). The record
is derived from the artifact, never the other way round. :func:`mismatch`
checks that a record still says what its artifact says; a record whose
artifact disagrees (a ``pass`` written over a failing run, say) is reported as
``SE4001`` and not counted.

Outcome mapping from pytest phases (``setup``, ``call``, ``teardown``):

=====================================================  ================
phases                                                 evidence outcome
=====================================================  ================
every phase passed                                     ``pass``
the test body failed, or an ``xfail`` test failed       ``fail``
setup or teardown raised (an error, not a verdict)     ``inconclusive``
an ``xfail`` test passed unexpectedly (not strict)     ``inconclusive``
skipped                                                ``not_run``
=====================================================  ================
"""

from __future__ import annotations

import functools
import re
from collections.abc import Mapping
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.config import project_path
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn.evidence.records import Evidence
from ykn.evidence.store import EvidenceLog, EvidenceState, artifact_problem

__all__ = [
    "ARTIFACT_SCHEMA",
    "map_outcome",
    "mismatch",
    "run_session",
    "run_skip_reason",
    "run_study",
    "run_test_file",
    "run_test_id",
    "unrecorded_failures",
]

#: What :func:`run_study` returns for data that is not a run artifact.
NOT_A_RUN: Final = object()

#: The ``schema`` value of a pytest run artifact.
ARTIFACT_SCHEMA: Final = "ykn-pytest-artifact/1"
_DIGEST: Final = re.compile(r"^sha256:[0-9a-f]{64}$")


@functools.lru_cache(maxsize=1)  # the audit asks each artifact several questions in a row
def _document(data: bytes) -> dict[str, Any] | None:
    """The run artifact in ``data``, or ``None``. Shared between callers: never change it."""
    try:
        document = loads_strict(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(document, dict) or document.get("schema") != ARTIFACT_SCHEMA:
        return None
    return document


def run_test_file(data: bytes) -> tuple[str, str] | None:
    """``(path, digest)`` of the test module a run artifact names, or ``None``.

    The plugin records the project-relative POSIX path of the file that holds
    the marked test and the SHA-256 of its bytes at collection; the audit
    makes the record ``stale`` when that file has changed since
    (provenance/04_evidence.md, SSS-PRV-006).
    """
    document = _document(data)
    entry = document.get("test_file") if document is not None else None
    if not isinstance(entry, dict):
        return None
    path, digest = entry.get("path"), entry.get("digest")
    if not isinstance(path, str) or not path or not isinstance(digest, str):
        return None
    if _DIGEST.fullmatch(digest) is None:
        return None
    return path, digest


def run_test_id(data: bytes) -> str | None:
    """The pytest id of the test a run artifact is about, or ``None``."""
    document = _document(data)
    name = document.get("nodeid") if document is not None else None
    return name if isinstance(name, str) and name else None


def run_session(data: bytes) -> str | None:
    """The run that wrote an artifact (``ykn.evidence.manifests``), or ``None``."""
    document = _document(data)
    session = document.get("session") if document is not None else None
    return session if isinstance(session, str) else None


def run_skip_reason(data: bytes) -> str | None:
    """What a skipped test said, or ``None``."""
    document = _document(data)
    phases = document.get("phases") if document is not None else None
    for phase in phases.values() if isinstance(phases, dict) else ():
        if isinstance(phase, dict) and isinstance(phase.get("reason"), str):
            return str(phase["reason"])
    return None


def run_study(data: bytes) -> object:
    """The ``study`` block of a run artifact, ``None`` when it has none (ADR-0018).

    :data:`NOT_A_RUN` when ``data`` is not a pytest run artifact at all.
    """
    document = _document(data)
    if document is None:
        return NOT_A_RUN
    return document.get("study")


def map_outcome(phases: Mapping[str, Mapping[str, Any]]) -> str:
    """The evidence outcome of a test from the pytest outcome of each phase (module table)."""
    setup = phases.get("setup", {}).get("outcome")
    call = phases.get("call", {})
    teardown = phases.get("teardown", {}).get("outcome")
    if call.get("xfailed"):
        return "fail"  # the expected failure happened: the claimed property does not hold
    if call.get("xpassed"):
        return "inconclusive"  # marked as known to fail, yet passed: not a verdict either way
    if setup == "skipped" or call.get("outcome") == "skipped":
        return "not_run"
    if setup == "failed":
        return "inconclusive"
    if call.get("outcome") == "failed":
        return "inconclusive" if call.get("not_shown") else "fail"
    if teardown == "failed":
        return "inconclusive"
    if setup == "passed" and call.get("outcome") == "passed" and teardown in ("passed", None):
        return "pass"
    return "inconclusive"


def mismatch(evidence: Evidence, data: bytes, *, strict: bool = False) -> str | None:
    """Why ``evidence`` does not agree with the run artifact ``data``, or ``None``.

    Artifacts of :data:`ARTIFACT_SCHEMA` are compared field by field: claim,
    kind, outcome, subject revision, the outcome derived from the phases, and
    scope, oracle and execution time when the artifact states them. Other
    artifacts (a review report, a proof log) are checked by digest alone,
    unless ``strict``: a record that states ``trust: ci_attested`` can only
    have been written by the pytest plugin, so its artifact must be a run
    artifact that states every one of those fields and its test file
    (:func:`run_test_file`), and anything else is a mismatch.
    """
    document = _document(data)
    if document is None:
        if strict:
            return f"a ci_attested record must point at a pytest run artifact ({ARTIFACT_SCHEMA})"
        return None  # not a run artifact; the digest check is all there is
    record = evidence.to_dict()
    names = ["claim_id", "kind", "outcome", "subject_revision"]
    names += [n for n in ("scope", "oracle", "executed_at") if strict or n in document]
    for name in names:
        if name not in document:
            return f"the run artifact does not state {name}"
        if document[name] != record[name]:
            return (
                f"the run artifact says {name} = {document[name]!r}, "
                f"the record says {record[name]!r}"
            )
    if strict and run_test_file(data) is None:
        return "the run artifact does not name its test file (test_file with path and digest)"
    phases = document.get("phases")
    if (
        not isinstance(phases, dict)
        or not all(isinstance(phase, dict) for phase in phases.values())
        or map_outcome(phases) != evidence.outcome
    ):
        return "the phases in the run artifact do not give the recorded outcome"
    return None


def _failing_run(data: bytes, uri: str, digest: str) -> Evidence | None:
    """The record of the failing run in the artifact ``data``; ``None`` for anything else."""
    document = _document(data)
    phases = document.get("phases") if document is not None else None
    if document is None or not isinstance(phases, dict):
        return None
    if not all(isinstance(p, dict) for p in phases.values()) or map_outcome(phases) != "fail":
        return None
    names = ("claim_id", "kind", "subject_revision", "scope", "oracle", "executed_at")
    try:
        return Evidence.create(
            **{name: document.get(name) for name in names},
            outcome="fail",
            artifact_uri=uri,
            artifact_digest=digest,
            trust="self_declared",
            producer="ykn.evidence.runs",
            reviewer=None,
            limitations=["derived from a run artifact that no record names"],
        )
    except (SchemaError, EvidenceMismatch):
        return None


def unrecorded_failures(log: EvidenceLog, states: Mapping[str, EvidenceState]) -> list[Evidence]:
    """A record for every failing run whose artifact is in ``log`` but which no record names.

    A record is derived from its artifact, so one that was deleted can be derived again
    (ADR-0028). A run that did not fail supports nothing without its record.
    """
    named = {s.evidence.artifact_digest for s in states.values() if s.evidence is not None}
    out = []
    for uri, digest in log.artifact_files():
        if digest in named or artifact_problem(log.root, uri, digest) is not None:
            continue
        evidence = _failing_run(project_path(log.root, uri).read_bytes(), uri, digest)
        if evidence is not None:
            out.append(evidence)
    return out
