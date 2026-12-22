"""The append-only evidence event log and its derived index (architecture/02_sdk_design.md).

Layout under the evidence directory (``[tool.ykn] evidence``, default
:data:`DEFAULT_EVIDENCE_DIR`)::

    events/EE-<16 hex>.json      one EvidenceEvent per file, named by its event_id
    artifacts/<64 hex>.<ext>     raw outputs, named by the SHA-256 of their bytes
    runs/RUN-<16 hex>.json       what a run did with every marked test (ykn.evidence.manifests)
    checkpoints/CP-<16 hex>.json which events and runs there were (ykn.evidence.checkpoints)
    index.json                   derived; rebuilt from events/ whenever it is stale

Persistence rules (the "Kalicilik" section):

* The log is append-only. An event is never rewritten or deleted; a record is
  retired by a later ``revoked`` or ``superseded`` event, and challenged by a
  ``disputed`` one. Files are content-addressed, so writing the same event
  twice is a no-op, and a file whose name or content does not match its
  ``event_id`` is reported, never trusted.
* Every file is written to a temporary file in the same directory (a dot
  name ending in ``.tmp``), flushed, and moved into place with
  :func:`os.replace`, which is atomic. Readers list only final names, so a
  half-written file is never read. Two writers racing on one name write the
  same bytes, because the name is derived from the content.
* The derived state does not depend on the order in which events are read:
  ``revoked`` and ``superseded`` are absorbing, ``disputed`` is a flag. No
  ordering by local clock is claimed (provenance/04_evidence.md).
* ``index.json`` records a digest of the log (every event file name and the
  digest of its bytes). :meth:`EvidenceLog.index` rebuilds the index when the
  digest differs, the file is missing, or it does not parse; deleting it loses
  nothing.

Nothing here runs a test or judges a claim; :mod:`ykn.evidence.audit` does the latter.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import loads_strict
from ykn._core.config import ConfigError, project_path
from ykn._core.diagnostics import Diagnostic, sort_diagnostics
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn.evidence.records import Evidence, EvidenceEvent, untested_ranges

__all__ = [
    "DEFAULT_EVIDENCE_DIR",
    "INDEX_GENERATOR",
    "MAX_ARTIFACT_BYTES",
    "MAX_EVENTS",
    "MAX_EVENT_BYTES",
    "EvidenceLog",
    "EvidenceState",
    "LogContents",
    "artifact_problem",
    "derive_states",
    "write_once",
    "write_replace",
]

#: Where the log lives, relative to the project root, when ``[tool.ykn] evidence`` is unset.
DEFAULT_EVIDENCE_DIR: Final = ".science/evidence"
#: Version of the index layout and derivation rules.
INDEX_GENERATOR: Final = "ykn-evidence-index/1"
#: Largest event file read.
MAX_EVENT_BYTES: Final = 1024 * 1024
#: Most event files read from one log.
MAX_EVENTS: Final = 1_000_000
#: Largest artifact file whose digest is checked.
MAX_ARTIFACT_BYTES: Final = 64 * 1024 * 1024

_EVENT_NAME: Final = re.compile(r"^EE-[0-9a-f]{16}\.json$")
_ARTIFACT_NAME: Final = re.compile(r"^[0-9a-f]{64}\.json$")
_EXTENSION: Final = re.compile(r"^[a-z0-9]{1,8}$")


def _temp_write(directory: Path, name: str, data: bytes) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=f".{name}-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return temp


def write_once(path: Path, data: bytes) -> bool:
    """Write ``data`` to the content-addressed ``path`` atomically; never overwrite.

    Returns ``False`` when the file already holds exactly ``data`` (nothing is
    written) and ``True`` when it was written. An existing file with other
    bytes raises :class:`EvidenceMismatch` (``SE4001``): an append-only file
    was changed.
    """
    if path.exists():
        if path.read_bytes() == data:
            return False
        raise EvidenceMismatch(f"{path.name}: an append-only file exists with other content")
    temp = _temp_write(path.parent, path.name, data)
    try:
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return True


def write_replace(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` atomically (for derived files such as the index)."""
    temp = _temp_write(path.parent, path.name, data)
    try:
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _json_bytes(document: Mapping[str, Any]) -> bytes:
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, indent=1, allow_nan=False)
    return (text + "\n").encode("utf-8")


@dataclass
class EvidenceState:
    """What the log says about one evidence record, independent of event order."""

    evidence_id: str
    evidence: Evidence | None = None
    revoked: list[str] = field(default_factory=list)  # reasons
    superseded_by: list[str] = field(default_factory=list)
    disputed: list[str] = field(default_factory=list)  # reasons
    events: list[str] = field(default_factory=list)
    recorded: bool = True  # False: derived by the audit from a run artifact (ADR-0028)

    @property
    def status(self) -> str:
        """``revoked``, ``superseded``, ``active``, ``unrecorded`` or ``missing``.

        ``missing``: no ``created`` event; ``unrecorded``: only its run artifact exists.
        """
        if self.evidence is None:
            return "missing"
        if not self.recorded:
            return "unrecorded"
        if self.revoked:
            return "revoked"
        if self.superseded_by:
            return "superseded"
        return "active"

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "status": self.status,
            "evidence": None if self.evidence is None else self.evidence.to_dict(),
            "revoked": sorted(self.revoked),
            "superseded_by": sorted(self.superseded_by),
            "disputed": sorted(self.disputed),
            "events": sorted(self.events),
        }


def derive_states(
    events: Iterable[tuple[str, EvidenceEvent]],
) -> tuple[dict[str, EvidenceState], list[Diagnostic]]:
    """Fold ``(path, event)`` pairs into one state per ``evidence_id`` (order-free).

    An event about a record that no ``created`` event introduces, and a
    replacement that is never created, are errors (``SE1001``): the log is
    inconsistent.
    """
    states: dict[str, EvidenceState] = {}
    found: list[Diagnostic] = []
    where: dict[str, str] = {}
    listed = sorted(events, key=lambda pair: pair[1].event_id)
    for path, event in listed:
        state = states.setdefault(event.evidence_id, EvidenceState(event.evidence_id))
        state.events.append(event.event_id)
        where.setdefault(event.evidence_id, path)
        if event.action == "created":
            assert event.evidence is not None
            state.evidence = event.evidence
            where[event.evidence_id] = path
        elif event.action == "revoked":
            state.revoked.append(event.reason)
        elif event.action == "superseded":
            assert event.replaced_by is not None
            state.superseded_by.append(event.replaced_by)
        else:
            state.disputed.append(event.reason)
    for evidence_id, state in sorted(states.items()):
        if state.evidence is None:
            found.append(
                Diagnostic(
                    "SE1001",
                    "error",
                    where[evidence_id],
                    evidence_id,
                    "events refer to an evidence record that no 'created' event introduces",
                )
            )
        for replacement in state.superseded_by:
            target = states.get(replacement)
            if target is None or target.evidence is None:
                found.append(
                    Diagnostic(
                        "SE1001",
                        "error",
                        where[evidence_id],
                        evidence_id,
                        f"superseded by {replacement}, which is not in the log",
                    )
                )
    return states, found


@dataclass(frozen=True)
class LogContents:
    """The events read from a log, with the files that could not be used."""

    events: tuple[tuple[str, EvidenceEvent], ...]  # (project-relative path, event)
    diagnostics: tuple[Diagnostic, ...]
    io_failed: bool
    log_digest: str


def artifact_problem(root: Path, uri: str, expected: str) -> str | None:
    """Why the artifact at ``uri`` does not back a record with digest ``expected``,

    or ``None`` when the file exists inside the project and its bytes have that
    SHA-256 (``SE4001`` otherwise: missing, unreadable, outside, or changed).
    """
    try:
        path = project_path(root, uri)
    except ConfigError as exc:
        return f"artifact path is not allowed: {exc}"
    try:
        if path.is_symlink() or not path.is_file():
            return f"artifact file {uri} is missing"
        if path.stat().st_size > MAX_ARTIFACT_BYTES:
            return f"artifact file {uri} is larger than {MAX_ARTIFACT_BYTES} bytes"
        actual = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        return f"artifact file {uri} cannot be read: {exc.strerror}"
    if actual != expected:
        return f"artifact file {uri} has digest {actual}, the record says {expected}"
    return None


class EvidenceLog:
    """The evidence directory of one project.

    ``root`` is the project root: artifact URIs and diagnostic paths are
    relative to it. ``directory`` is the evidence directory (absolute, or
    relative to ``root``) and must stay inside the project.
    """

    def __init__(self, root: Path, directory: str | Path = DEFAULT_EVIDENCE_DIR) -> None:
        self.root = root
        self.directory = (
            Path(directory) if Path(directory).is_absolute() else project_path(root, str(directory))
        )
        self.events_dir = self.directory / "events"
        self.artifacts_dir = self.directory / "artifacts"
        self.index_path = self.directory / "index.json"

    def _relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    # --- writing ---------------------------------------------------------------------

    def append(self, event: EvidenceEvent) -> Path:
        """Add ``event`` to the log (idempotent) and return its file."""
        path = self.events_dir / f"{event.event_id}.json"
        write_once(path, _json_bytes(event.to_dict()))
        return path

    def write_artifact(self, data: bytes, extension: str = "json") -> tuple[str, str]:
        """Store ``data`` content-addressed; return ``(artifact_uri, artifact_digest)``."""
        if _EXTENSION.fullmatch(extension) is None:
            raise ValueError(f"artifact extension {extension!r} is not 1 to 8 of [a-z0-9]")
        hexdigest = hashlib.sha256(data).hexdigest()
        path = self.artifacts_dir / f"{hexdigest}.{extension}"
        write_once(path, data)
        return self._relative(path), f"sha256:{hexdigest}"

    def artifact_uri(self, digest: str, extension: str = "json") -> str:
        """Where the artifact with this digest is, or would be."""
        return self._relative(self.artifacts_dir / f"{digest.removeprefix('sha256:')}.{extension}")

    def record(self, evidence: Evidence, *, reason: str, source: str, at: str | None) -> Path:
        """Append the ``created`` event of ``evidence``."""
        return self.append(
            EvidenceEvent.created(evidence, reason=reason, source=source, recorded_at=at)
        )

    def record_manual(
        self, document: Mapping[str, Any], *, source: str, at: str | None = None
    ) -> Evidence:
        """Record a hand-written evidence record; its trust is always ``self_declared``.

        A hand-written record is not produced by a test runner from raw output
        (SSS-TST-008), whatever trust it states: a stated ``ci_attested`` or
        ``independently_reviewed`` is replaced, and the change is noted under
        ``limitations``. An ``attestation`` block is dropped: only the pytest
        plugin attests. The reviewer field is kept as written; it only matters
        for independently reviewed records.
        """
        body = {
            k: v
            for k, v in document.items()
            if k not in {"evidence_id", "schema_version", "attestation"}
        }
        stated = body.get("trust")
        if stated != "self_declared":
            notes = list(body.get("limitations", []))
            notes.append(f"hand-written record: stated trust {stated!r} recorded as self_declared")
            body["limitations"] = notes
            body["trust"] = "self_declared"
        if impossible := untested_ranges(body.get("kind"), body.get("scope")):
            raise SchemaError(f"invalid evidence record: {impossible[0]}")
        evidence = Evidence.create(**body)
        self.record(evidence, reason="hand-written record", source=source, at=at)
        return evidence

    def revoke(self, evidence_id: str, *, reason: str, source: str, at: str | None = None) -> Path:
        return self.append(
            EvidenceEvent.create(
                "revoked", evidence_id, reason=reason, source=source, recorded_at=at
            )
        )

    def supersede(
        self, evidence_id: str, replaced_by: str, *, reason: str, source: str, at: str | None = None
    ) -> Path:
        return self.append(
            EvidenceEvent.create(
                "superseded",
                evidence_id,
                replaced_by=replaced_by,
                reason=reason,
                source=source,
                recorded_at=at,
            )
        )

    def dispute(self, evidence_id: str, *, reason: str, source: str, at: str | None = None) -> Path:
        return self.append(
            EvidenceEvent.create(
                "disputed", evidence_id, reason=reason, source=source, recorded_at=at
            )
        )

    # --- reading ---------------------------------------------------------------------

    def artifact_files(self) -> list[tuple[str, str]]:
        """``(project-relative path, digest in its name)`` of every JSON artifact."""
        if not self.artifacts_dir.is_dir():
            return []
        return [
            (self._relative(path), f"sha256:{path.stem}")
            for path in sorted(self.artifacts_dir.iterdir())
            if _ARTIFACT_NAME.fullmatch(path.name)
        ]

    def _event_files(self) -> list[Path]:
        if not self.events_dir.is_dir():
            return []
        return sorted(p for p in self.events_dir.iterdir() if _EVENT_NAME.fullmatch(p.name))

    def read(self) -> LogContents:
        """Read and validate every event file; temporary and foreign files are skipped."""
        found: list[Diagnostic] = []
        events: list[tuple[str, EvidenceEvent]] = []
        io_failed = False
        lines: list[str] = []
        files = self._event_files()
        if len(files) > MAX_EVENTS:
            found.append(
                Diagnostic(
                    "SE1003",
                    "error",
                    self._relative(self.events_dir),
                    None,
                    f"more than {MAX_EVENTS} events",
                )
            )
            files = files[:MAX_EVENTS]
        for path in files:
            rel = self._relative(path)
            try:
                if path.is_symlink():
                    found.append(
                        Diagnostic("SE1003", "error", rel, None, "symbolic link is not followed")
                    )
                    continue
                if path.stat().st_size > MAX_EVENT_BYTES:
                    found.append(
                        Diagnostic(
                            "SE1003", "error", rel, None, f"larger than {MAX_EVENT_BYTES} bytes"
                        )
                    )
                    continue
                data = path.read_bytes()
            except OSError as exc:
                found.append(
                    Diagnostic("SE1001", "error", rel, None, f"cannot read: {exc.strerror}")
                )
                io_failed = True
                continue
            lines.append(f"{path.name}:{hashlib.sha256(data).hexdigest()}")
            try:
                document = loads_strict(data.decode("utf-8"))
                event = EvidenceEvent.from_dict(document)
            except UnicodeDecodeError:
                found.append(Diagnostic("SE1001", "error", rel, None, "not UTF-8"))
                continue
            except json.JSONDecodeError as exc:
                found.append(Diagnostic("SE1001", "error", rel, None, f"not JSON: {exc}"))
                continue
            except (SchemaError, EvidenceMismatch) as exc:
                found.append(Diagnostic(exc.code, "error", rel, None, exc.message))
                continue
            if path.name != f"{event.event_id}.json":
                found.append(
                    Diagnostic(
                        "SE4001",
                        "error",
                        rel,
                        event.evidence_id,
                        f"file name does not match its event_id {event.event_id}",
                    )
                )
                continue
            events.append((rel, event))
        log_digest = "sha256:" + hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
        return LogContents(tuple(events), tuple(sort_diagnostics(found)), io_failed, log_digest)

    def _current_digest(self) -> str:
        lines = []
        for path in self._event_files():
            try:
                lines.append(f"{path.name}:{hashlib.sha256(path.read_bytes()).hexdigest()}")
            except OSError:
                lines.append(f"{path.name}:unreadable")
        return "sha256:" + hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()

    def build_index(self, contents: LogContents | None = None) -> dict[str, Any]:
        """The derived index of the log (not written)."""
        contents = self.read() if contents is None else contents
        states, found = derive_states(contents.events)
        diagnostics = sort_diagnostics([*contents.diagnostics, *found])
        return {
            "schema_version": "1.0",
            "generator": INDEX_GENERATOR,
            "log_digest": contents.log_digest,
            "evidence": [states[k].to_dict() for k in sorted(states)],
            "diagnostics": [d.as_dict() for d in diagnostics],
        }

    def rebuild_index(self) -> dict[str, Any]:
        """Build the index from the log and write it atomically."""
        index = self.build_index()
        write_replace(self.index_path, _json_bytes(index))
        return index

    def index(self) -> tuple[dict[str, Any], bool]:
        """The index, rebuilt first when stale; returns ``(index, rebuilt)``."""
        try:
            document = loads_strict(self.index_path.read_bytes().decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            document = None
        if (
            isinstance(document, dict)
            and document.get("generator") == INDEX_GENERATOR
            and document.get("log_digest") == self._current_digest()
        ):
            return document, False
        return self.rebuild_index(), True
