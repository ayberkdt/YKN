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

from collections.abc import Mapping
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn.evidence.records import Evidence

__all__ = ["ARTIFACT_SCHEMA", "map_outcome", "mismatch"]

#: The ``schema`` value of a pytest run artifact.
ARTIFACT_SCHEMA: Final = "ykn-pytest-artifact/1"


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
        return "fail"
    if teardown == "failed":
        return "inconclusive"
    if setup == "passed" and call.get("outcome") == "passed" and teardown in ("passed", None):
        return "pass"
    return "inconclusive"


def mismatch(evidence: Evidence, data: bytes) -> str | None:
    """Why ``evidence`` does not agree with the run artifact ``data``, or ``None``.

    Only artifacts of :data:`ARTIFACT_SCHEMA` are compared; other artifacts
    (a review report, a proof log) are checked by digest alone.
    """
    try:
        document = loads_strict(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None  # not a run artifact; the digest check is all there is
    if not isinstance(document, dict) or document.get("schema") != ARTIFACT_SCHEMA:
        return None
    for name in ("claim_id", "kind", "outcome", "subject_revision"):
        if document.get(name) != getattr(evidence, name):
            return (
                f"the run artifact says {name} = {document.get(name)!r}, "
                f"the record says {getattr(evidence, name)!r}"
            )
    phases = document.get("phases")
    if not isinstance(phases, dict) or map_outcome(phases) != evidence.outcome:
        return "the phases in the run artifact do not give the recorded outcome"
    return None
