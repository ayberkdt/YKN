"""Reporting: read-only export of a project snapshot (ROADMAP P5.1).

Specification: provenance/08_interop.md. Serialization only; nothing here
computes evidence or changes it (architecture/02_sdk_design.md). Modules:

* :mod:`ykn.reporting.snapshot`: the read-only snapshot and the privacy profiles;
* :mod:`ykn.reporting.package`: the ``run-evidence/`` package, its manifest
  and :func:`~ykn.reporting.package.read_package`;
* :mod:`ykn.reporting.bibtex`: ``references.bib``;
* :mod:`ykn.reporting.markdown`: ``audit.md``.

The PROV and RO-Crate mappings live in :mod:`ykn.adapters.prov` and
:mod:`ykn.adapters.rocrate`.
"""

from __future__ import annotations

from ykn.reporting.package import FORMATS, PackageContents, read_package, write_package
from ykn.reporting.snapshot import ExportError, build_snapshot

__all__ = [
    "FORMATS",
    "ExportError",
    "PackageContents",
    "build_snapshot",
    "read_package",
    "write_package",
]
