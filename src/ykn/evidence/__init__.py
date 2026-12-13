"""Evidence: claims, evidence records, scope algebra, derived support and the audit.

Standard library only (architecture/01_repository.md). Modules:

* :mod:`ykn.evidence.records`: ``Claim``, ``Evidence`` and ``EvidenceEvent``
  with hand-written validation that agrees with ``schemas/claim.schema.json``,
  ``schemas/evidence.schema.json`` and ``schemas/evidence_event.schema.json``;
* :mod:`ykn.evidence.scope`: conservative three-valued scope containment;
* :mod:`ykn.evidence.support`: requirement trees and derived claim support;
* :mod:`ykn.evidence.store`: the append-only event log and its derived index;
* :mod:`ykn.evidence.subject`: the subject revision of a catalog method;
* :mod:`ykn.evidence.runs`: pytest run artifacts and their agreement with records;
* :mod:`ykn.evidence.attestation`: the HMAC attestation of ``ci_attested`` records;
* :mod:`ykn.evidence.worktree`: whether the Git work tree is clean, read from ``.git``;
* :mod:`ykn.evidence.audit`: ``ykn evidence audit`` under the two policies;
* :mod:`ykn.evidence.pytest_plugin`: the pytest plugin (``-p ykn.evidence.pytest_plugin``).
"""

from __future__ import annotations

from ykn.evidence.audit import AuditIncomplete, AuditReport, run_audit
from ykn.evidence.records import Claim, Evidence, EvidenceEvent, Oracle
from ykn.evidence.scope import applicability, contains
from ykn.evidence.store import EvidenceLog, derive_states
from ykn.evidence.support import claim_status, satisfied

__all__ = [
    "AuditIncomplete",
    "AuditReport",
    "Claim",
    "Evidence",
    "EvidenceEvent",
    "EvidenceLog",
    "Oracle",
    "applicability",
    "claim_status",
    "contains",
    "derive_states",
    "run_audit",
    "satisfied",
]
