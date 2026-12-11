"""Opt-in tracing: explicit operation graphs and output-specific lineage (ROADMAP P4).

Specification: provenance/05_tracing.md. Standard library only; the layer
may import :mod:`ykn.catalog` and below and does no mathematics
(architecture/01_repository.md). Nothing is recorded unless a
:class:`ScientificSession` is open. Modules:

* :mod:`ykn.tracing.session`: ``ScientificSession`` and ``ValueHandle``;
* :mod:`ykn.tracing.events`: event, run and lineage report records and their
  hand-written validators (``schemas/trace_event.schema.json``,
  ``schemas/trace_run.schema.json``, ``schemas/lineage_report.schema.json``);
* :mod:`ykn.tracing.lineage`: output lineage, the call-level baseline and the
  completeness label;
* :mod:`ykn.tracing.fingerprint`: value digests for records and in-place
  update checks;
* :mod:`ykn.tracing.runs`: atomic run files under ``.science/runs/``.
"""

from __future__ import annotations

from ykn.tracing.lineage import LineageError, lineage_report, structure
from ykn.tracing.runs import load_run, save_run
from ykn.tracing.session import ScientificSession, TraceStateError, ValueHandle, current_session

__all__ = [
    "LineageError",
    "ScientificSession",
    "TraceStateError",
    "ValueHandle",
    "current_session",
    "lineage_report",
    "load_run",
    "save_run",
    "structure",
]
