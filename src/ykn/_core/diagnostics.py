"""Diagnostics: one located finding with a code and a severity.

A diagnostic is data, not an exception: checks collect every finding and the
CLI maps the worst one to an exit code. The code must be one of
:data:`ykn._core.errors.DIAGNOSTIC_CODES`; the severity is ``error`` or
``warning`` (a warning never changes the exit code).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.errors import DIAGNOSTIC_CODES

__all__ = ["SEVERITIES", "Diagnostic", "sort_diagnostics"]

#: The two severities, most severe first.
SEVERITIES: Final = ("error", "warning")


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A finding located in a file.

    ``path`` is relative to the project root and uses ``/``; ``subject`` names
    the record the finding is about (a ``reference_id`` or ``method_id``), or
    is ``None``.
    """

    code: str
    severity: str
    path: str
    subject: str | None
    message: str

    def __post_init__(self) -> None:
        if self.code not in DIAGNOSTIC_CODES:
            raise TypeError(f"unknown diagnostic code {self.code!r}")
        if self.severity not in SEVERITIES:
            raise TypeError(f"unknown severity {self.severity!r}")

    def __str__(self) -> str:
        about = f" [{self.subject}]" if self.subject else ""
        return f"{self.path}: {self.severity} {self.code}{about}: {self.message}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "subject": self.subject,
            "message": self.message,
        }


def sort_diagnostics(found: Iterable[Diagnostic]) -> list[Diagnostic]:
    """Return ``found`` in a deterministic order: path, code, subject, message."""
    return sorted(found, key=lambda d: (d.path, d.code, d.subject or "", d.message, d.severity))
