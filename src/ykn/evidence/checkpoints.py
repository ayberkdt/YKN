"""Checkpoints of the evidence log: which events there were (ADR-0028).

An event is named by its content, so a changed one is noticed. A deleted one is not: the
log is only shorter. A checkpoint lists the events added since the last one with their
digests and names the checkpoints it follows. Nothing it lists can go missing unnoticed.

A checkpoint is ``checkpoints/CP-<16 hex>.json``, named by its content::

    {"schema": "ykn-log-checkpoint/1",
     "previous": ["sha256:..."],             the checkpoints it follows ([] for the first)
     "events": {"EE-...": "sha256:..."}}     the events it adds and their digests

A digest is that of the canonical JSON, so line endings do not matter. The digest of a
checkpoint fixes everything before it, like a Git commit id; the digests no other
checkpoint names are the heads of the log. Two branches that both add one leave two heads
after a merge, and the next checkpoint follows both.

The newest checkpoints can be deleted together with their events. Only a head kept
somewhere else shows that (a paper, a release, a CI variable), so :func:`check_log` takes
the heads its caller expects.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn._core.diagnostics import Diagnostic
from ykn.evidence.records import EvidenceEvent
from ykn.evidence.store import MAX_EVENTS, EvidenceLog, write_once

__all__ = ["CHECKPOINT_SCHEMA", "Checkpoint", "LogCheck", "add_checkpoint", "check_log"]

CHECKPOINT_SCHEMA: Final = "ykn-log-checkpoint/1"
_MAX_BYTES: Final = 128 * MAX_EVENTS  # an entry is 100 bytes long
_FILE: Final = re.compile(r"CP-[0-9a-f]{16}\.json")
_EVENT: Final = re.compile(r"EE-[0-9a-f]{16}")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True)
class Checkpoint:
    """One checkpoint file whose name matches its content."""

    digest: str
    path: str
    previous: tuple[str, ...]
    events: Mapping[str, str]


@dataclass(frozen=True)
class LogCheck:
    """The log compared with its checkpoints; every problem is ``SE4019``."""

    checkpoints: int
    heads: tuple[str, ...]
    unlisted: tuple[str, ...]  # events newer than every checkpoint
    problems: tuple[Diagnostic, ...]


def _folder(log: EvidenceLog) -> Path:
    return log.directory / "checkpoints"


def _name(own: str) -> str:
    return f"CP-{own.removeprefix('sha256:')[:16]}.json"


def _is_digest(value: object) -> bool:
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def _parse(path: Path, shown: str) -> Checkpoint:
    """The checkpoint in ``path``; :class:`ValueError` says why it is not one."""
    if path.is_symlink() or path.stat().st_size > _MAX_BYTES:
        raise ValueError("a symbolic link or too large")
    document = loads_strict(path.read_text(encoding="utf-8"))
    if (
        not isinstance(document, dict)
        or document.get("schema") != CHECKPOINT_SCHEMA
        or set(document) != {"schema", "previous", "events"}
    ):
        raise ValueError(f"not a {CHECKPOINT_SCHEMA} document")
    previous, events = document["previous"], document["events"]
    if not isinstance(previous, list) or not all(_is_digest(p) for p in previous):
        raise ValueError("previous is not a list of digests")
    if not isinstance(events, dict) or not all(
        _EVENT.fullmatch(k) and _is_digest(v) for k, v in events.items()
    ):
        raise ValueError("events does not map event ids to digests")
    own = digest(document)
    if path.name != _name(own):
        raise ValueError("its name does not match its content")
    return Checkpoint(own, shown, tuple(previous), events)


def check_log(
    log: EvidenceLog, events: Iterable[EvidenceEvent], *, expected: Iterable[str] = ()
) -> LogCheck:
    """Compare the events read from ``log`` with its checkpoints and the ``expected`` heads."""
    problems: list[Diagnostic] = []

    def problem(path: str, message: str) -> None:
        problems.append(Diagnostic("SE4019", "error", path, None, message))

    folder = _folder(log)
    found: dict[str, Checkpoint] = {}
    for path in sorted(folder.iterdir()) if folder.is_dir() else ():
        if _FILE.fullmatch(path.name) is None:
            continue
        shown = log._relative(path)
        try:
            item = _parse(path, shown)
        except (OSError, ValueError) as exc:
            problem(shown, f"the checkpoint cannot be used: {exc}")
            continue
        found[item.digest] = item

    present = {event.event_id: event for event in events}
    listed: set[str] = set()
    for item in found.values():
        for name in item.previous:
            if name not in found:
                problem(item.path, f"it follows the checkpoint {name}, which is not in the log")
        for event_id, entry in item.events.items():
            listed.add(event_id)
            event = present.get(event_id)
            if event is None:
                problem(item.path, f"it lists {event_id}, which is gone or cannot be read")
            elif digest(event.to_dict()) != entry:
                problem(item.path, f"it lists {event_id} with other content ({entry})")
    for name in expected:
        if name not in found:
            problem(
                log._relative(folder),
                f"no checkpoint has the expected head {name}: the log was cut back, or the head "
                "belongs to another log",
            )
    followed = {name for item in found.values() for name in item.previous}
    return LogCheck(
        checkpoints=len(found),
        heads=tuple(sorted(found.keys() - followed)),
        unlisted=tuple(sorted(present.keys() - listed)),
        problems=tuple(problems),
    )


def add_checkpoint(log: EvidenceLog, events: Iterable[EvidenceEvent]) -> tuple[LogCheck, int]:
    """List the events no checkpoint lists and join the heads; ``(check after, events added)``.

    Nothing is written for an empty log, for one whose events are all under one head, or for
    one that does not agree with its checkpoints: a new checkpoint would hide what is missing.
    """
    known = list(events)
    before = check_log(log, known)
    if before.problems or (not before.unlisted and len(before.heads) < 2):
        return before, 0
    unlisted = set(before.unlisted)
    document: dict[str, Any] = {
        "schema": CHECKPOINT_SCHEMA,
        "previous": list(before.heads),
        "events": {e.event_id: digest(e.to_dict()) for e in known if e.event_id in unlisted},
    }
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, indent=1) + "\n"
    write_once(_folder(log) / _name(digest(document)), text.encode("utf-8"))
    return check_log(log, known), len(before.unlisted)
