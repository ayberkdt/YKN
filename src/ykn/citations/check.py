"""The offline citation check (ROADMAP P1.3 and P1.4).

Inputs come from the project configuration (:mod:`ykn._core.config`): the
reference store files (``references``) and the M0 method sidecars
(``sidecars``), whose ``citations`` lists are the links checked against the
store. The check reads files only; it opens no connection, imports no project
code and executes nothing (architecture/02_sdk_design.md, component table).

Links written with the ``@source`` decorator in source code are not read
here: extracting them without importing the code is the static scanner's job
(ROADMAP P2.2, provenance/03_registry.md). Runtime metadata is never used,
because no policy decision rests on it (provenance/01_citations.md). In P1 a
sidecar is checked for what the citation check needs only (an object with a
valid ``method_id`` and a well-formed ``citations`` list); the full method
record is validated in P2.1.

Diagnostics and their severity under the two policies:

=========  ========================================================  ===========  =========
code       finding                                                   development  release
=========  ========================================================  ===========  =========
SE1001-3   malformed, oversized or unreadable input                  error        error
SE2001     a link names a ``reference_id`` that is not defined       error        error
SE2002     links disagree for the same reference and locator         error        error
SE2003     a link has no locator                                     warning      error
SE2004     a stored ``bibliographic_check`` is ``conflict``          warning      error
SE2005/6   duplicate or conflicting reference records                error        error
SE3005     the same ``method_id`` in two sidecars                    error        error
=========  ========================================================  ===========  =========
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Final

from ykn._core.config import POLICIES, ConfigError, ProjectConfig, check_relative
from ykn._core.diagnostics import Diagnostic, sort_diagnostics
from ykn._core.enums import Relation, Review, ReviewerIndependence
from ykn._core.identifiers import PATTERNS, IdKind, is_valid, misfit
from ykn._core.links import is_link
from ykn.citations.store import ReferenceStore, load_references, read_json_file

__all__ = [
    "MAX_SIDECARS",
    "MAX_SIDECAR_BYTES",
    "CitationLink",
    "CitationReport",
    "Outcome",
    "Sidecar",
    "check_citations",
    "expand_sidecars",
    "report_dict",
    "validate_citation",
]

#: Largest sidecar file read, in bytes.
MAX_SIDECAR_BYTES: Final = 1024 * 1024
#: Most sidecar files matched by the configured patterns.
MAX_SIDECARS: Final = 10_000

_CITATION_FIELDS: Final = frozenset(
    {
        "reference_id",
        "locator",
        "review",
        "reviewer_independence",
        "relation",
        "equation_id",
        "note",
    }
)
_REVIEWS: Final = frozenset(r.value for r in Review)
_RELATIONS: Final = frozenset(r.value for r in Relation)
_INDEPENDENCE: Final = frozenset(r.value for r in ReviewerIndependence)


class Outcome(Enum):
    """The worst finding of a check, in the order of the CLI exit codes."""

    OK = 0
    POLICY_VIOLATION = 1
    SCHEMA_ERROR = 2
    INCOMPLETE = 3


@dataclass(frozen=True, slots=True)
class CitationLink:
    """One entry of a method's ``citations`` list."""

    reference_id: str
    locator: str | None
    review: str
    relation: str
    reviewer_independence: str | None = None
    equation_id: str | None = None
    note: str = ""


@dataclass(frozen=True)
class Sidecar:
    """The part of an M0 method sidecar that the citation check reads."""

    path: str
    method_id: str
    citations: tuple[CitationLink, ...]


@dataclass(frozen=True)
class CitationReport:
    """Result of :func:`check_citations`."""

    policy: str
    store: ReferenceStore
    sidecars: tuple[Sidecar, ...]
    sidecar_files: tuple[str, ...]
    diagnostics: tuple[Diagnostic, ...]
    io_failed: bool

    @property
    def errors(self) -> int:
        return sum(d.severity == "error" for d in self.diagnostics)

    @property
    def warnings(self) -> int:
        return sum(d.severity == "warning" for d in self.diagnostics)

    @property
    def outcome(self) -> Outcome:
        """``INCOMPLETE`` > ``SCHEMA_ERROR`` (SE1xxx) > ``POLICY_VIOLATION`` > ``OK``."""
        if self.io_failed:
            return Outcome.INCOMPLETE
        errors = [d for d in self.diagnostics if d.severity == "error"]
        if any(d.code.startswith("SE1") for d in errors):
            return Outcome.SCHEMA_ERROR
        return Outcome.POLICY_VIOLATION if errors else Outcome.OK


def validate_citation(item: object) -> list[str]:
    """Problems of one citation entry against ``schemas/method.schema.json``."""
    if not isinstance(item, dict):
        return [f"a citation is a JSON object, not {type(item).__name__}"]
    problems = []
    extra = sorted(set(item) - _CITATION_FIELDS)
    if extra:
        problems.append(f"citation has unknown field(s) {extra}")
    missing = [k for k in ("reference_id", "locator", "review", "relation") if k not in item]
    if missing:
        problems.append(f"citation is missing {missing}")
    rid = item.get("reference_id")
    if "reference_id" in item and not (
        isinstance(rid, str) and len(rid) <= 80 and is_valid(IdKind.REFERENCE_ID, rid)
    ):
        said = misfit(rid, PATTERNS[IdKind.REFERENCE_ID])
        problems.append(f"reference_id {said}, at most 80 characters")
    locator = item.get("locator")
    if "locator" in item and not (
        locator is None or (isinstance(locator, str) and 1 <= len(locator) <= 200)
    ):
        problems.append("locator must be a string of 1 to 200 characters, or null")
    if "review" in item and item["review"] not in _REVIEWS:
        problems.append(f"review {item['review']!r} is not one of {sorted(_REVIEWS)}")
    if "relation" in item and item["relation"] not in _RELATIONS:
        problems.append(f"relation {item['relation']!r} is not one of {sorted(_RELATIONS)}")
    independence = item.get("reviewer_independence")
    if "reviewer_independence" in item and independence not in _INDEPENDENCE:
        problems.append(
            f"reviewer_independence {independence!r} is not one of {sorted(_INDEPENDENCE)}"
        )
    equation = item.get("equation_id")
    if "equation_id" in item and not (
        equation is None or (isinstance(equation, str) and len(equation) <= 120)
    ):
        problems.append("equation_id must be a string of at most 120 characters, or null")
    if "note" in item and not (isinstance(item["note"], str) and len(item["note"]) <= 500):
        problems.append("note must be a string of at most 500 characters")
    if "locator" in item and locator is None and item.get("review") != "pending":
        problems.append("a citation without a locator can only be 'pending'")
    return problems


def expand_sidecars(root: Path, patterns: Iterable[str], found: list[Diagnostic]) -> list[str]:
    """Project-relative paths of the files the sidecar patterns match, sorted.

    Symbolic links are not followed; a path that resolves out of the project
    is refused. Both are reported as ``SE1003``.
    """
    base = root.resolve()
    matched: set[str] = set()
    for pattern in patterns:
        check_relative("sidecars", pattern)
        for path in root.glob(pattern):
            rel = path.relative_to(root).as_posix()
            if is_link(path):
                found.append(
                    Diagnostic("SE1003", "error", rel, None, "symbolic link is not followed")
                )
                continue
            resolved = path.resolve()
            if base not in resolved.parents:
                found.append(Diagnostic("SE1003", "error", rel, None, "path leaves the project"))
                continue
            if path.is_file():
                matched.add(rel)
    names = sorted(matched)
    if len(names) > MAX_SIDECARS:
        found.append(
            Diagnostic("SE1003", "error", ".", None, f"more than {MAX_SIDECARS} sidecar files")
        )
        names = names[:MAX_SIDECARS]
    return names


def _read_sidecar(document: object, rel: str, found: list[Diagnostic]) -> Sidecar | None:
    def bad(message: str, subject: str | None = None) -> None:
        found.append(Diagnostic("SE1001", "error", rel, subject, message))

    if not isinstance(document, dict):
        bad("a method sidecar is a JSON object")
        return None
    method_id = document.get("method_id")
    if not (
        isinstance(method_id, str)
        and len(method_id) <= 128
        and is_valid(IdKind.METHOD_ID, method_id)
    ):
        bad(f"method_id {method_id!r} is missing or malformed")
        return None
    citations = document.get("citations")
    if not isinstance(citations, list) or len(citations) > 64:
        bad("citations must be a list of at most 64 entries", method_id)
        return None
    links: list[CitationLink] = []
    for index, item in enumerate(citations):
        problems = validate_citation(item)
        if problems:
            for problem in problems:
                bad(f"citations[{index}]: {problem}", method_id)
            continue
        assert isinstance(item, dict)
        links.append(
            CitationLink(
                reference_id=item["reference_id"],
                locator=item["locator"],
                review=item["review"],
                relation=item["relation"],
                reviewer_independence=item.get("reviewer_independence"),
                equation_id=item.get("equation_id"),
                note=item.get("note", ""),
            )
        )
    return Sidecar(rel, method_id, tuple(links))


def _link_checks(
    sidecars: Sequence[Sidecar], store: ReferenceStore, policy: str
) -> list[Diagnostic]:
    found: list[Diagnostic] = []
    soft = "error" if policy == "release" else "warning"
    owners: dict[str, str] = {}
    for sidecar in sidecars:
        mid = sidecar.method_id

        def report(code: str, message: str, severity: str = "error") -> None:
            found.append(Diagnostic(code, severity, sidecar.path, mid, message))  # noqa: B023

        first = owners.setdefault(mid, sidecar.path)
        if first != sidecar.path:
            report("SE3005", f"method_id is also declared in {first}")
        seen: dict[tuple[str, str | None], CitationLink] = {}
        for link in sidecar.citations:
            key = (link.reference_id, link.locator)
            other = seen.setdefault(key, link)
            if other != link:
                report("SE2002", f"conflicting links for {link.reference_id} at {link.locator!r}")
                continue
            if other is not link:
                continue  # an identical repeat is idempotent, as for the decorator
            if link.reference_id not in store:
                target = store.aliases.get(link.reference_id)
                hint = f"; it is an alias of {target}" if target else ""
                report("SE2001", f"undefined reference_id {link.reference_id}{hint}")
            if link.locator is None:
                report("SE2003", f"link to {link.reference_id} has no locator", soft)
    return found


def check_citations(config: ProjectConfig, *, policy: str | None = None) -> CitationReport:
    """Run the offline citation check of ``config``; never touches the network.

    ``policy`` overrides the configured one. A configured path that leaves the
    project raises :class:`ykn._core.config.ConfigError`.
    """
    chosen = config.policy if policy is None else policy
    if chosen not in POLICIES:
        raise ConfigError(f"policy must be one of {list(POLICIES)}, not {chosen!r}")
    store = load_references(config.root, config.references)
    found: list[Diagnostic] = list(store.diagnostics)
    soft = "error" if chosen == "release" else "warning"
    for ref in store.references.values():
        if ref.bibliographic_check.status == "conflict":
            found.append(
                Diagnostic(
                    "SE2004",
                    soft,
                    ref.path,
                    ref.reference_id,
                    "the stored bibliographic check is 'conflict'; review it by hand",
                )
            )
    files = expand_sidecars(config.root, config.sidecars, found)
    sidecars: list[Sidecar] = []
    io_failed = store.io_failed
    for rel in files:
        document, failed = read_json_file(config.root, rel, MAX_SIDECAR_BYTES, found)
        io_failed |= failed
        if document is None:
            continue
        sidecar = _read_sidecar(document, rel, found)
        if sidecar is not None:
            sidecars.append(sidecar)
    found.extend(_link_checks(sidecars, store, chosen))
    return CitationReport(
        policy=chosen,
        store=store,
        sidecars=tuple(sidecars),
        sidecar_files=tuple(files),
        diagnostics=tuple(sort_diagnostics(found)),
        io_failed=io_failed,
    )


def report_dict(report: CitationReport) -> dict[str, Any]:
    """The JSON form of a report (used by the CLI)."""
    return {
        "policy": report.policy,
        "references": {"files": list(report.store.files), "count": len(report.store.references)},
        "sidecars": {
            "files": list(report.sidecar_files),
            "methods": len(report.sidecars),
            "links": sum(len(s.citations) for s in report.sidecars),
        },
        "errors": report.errors,
        "warnings": report.warnings,
        "diagnostics": [d.as_dict() for d in report.diagnostics],
    }
