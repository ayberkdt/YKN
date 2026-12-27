"""``evidence audit``: derive the support of every claim and apply a policy (ROADMAP P3.5).

The two policies of architecture/02_sdk_design.md, row by row:

=================================================  ===========  ======================
check                                              development  release
=================================================  ===========  ======================
unclassified public symbol (``SE3003``)            warning      error
undefined ``reference_id`` (``SE2001``),           error        error
duplicate id (``SE3005``, ``SE2005``, ``SE2006``)
link without a locator (``SE2003``)                warning      error
``review: pending`` (``SE2007``)                   accepted     error in a method of
                                                                the release claim set
missing or stale required evidence                 warning      error
(``SE4005``, ``SE4002``; also ``SE4003``,
``SE4006``, ``SE4007`` for out of scope,
oracle mismatch, revoked)
``self_declared`` evidence                         accepted     does not satisfy a
                                                                requirement
method with an ``unknown`` condition               accepted     accepted; the method is
                                                                not counted supported
dirty work tree (``SE4011``)                       accepted     error
``ci_attested`` whose attestation does not         warning      error; counted as
verify (``SE4012``)                                             ``self_declared``
``independently_reviewed`` without a matching      warning      error; counted as
review document (``SE4013``)                                    ``self_declared``
a record that needs a verification study has       warning      error; not counted
none (``SE4015``)
a passing study whose verdict is conditional       warning      error; not counted
(``SE4016``)
a passing independent test that does not state     warning      error; not counted
its independence (``SE4017``)
a passing independent test that states a range     warning      error; not counted under
(``SE4023``)                                                    either
support that one shared dependency can take away   warning      error
(``SE4018``)
a log without something a checkpoint, a run        error        error
manifest or an expected head lists (``SE4019``)
a failing run that no record names (``SE4020``)    warning      error; counts against
                                                                the claim under both
a composition that does not hold (``SE4021``)      warning      error
an open doubt about a claim or a composition       warning      error; not supported under
(``SE4022``)                                                    either
a supported claim with a marked test that has no   warning      error
verdict on the current code, or a test file that
the run could not collect (``SE4024``)
a claim that does not say for which cases it       warning      error; not supported by
holds (``SE4025``)                                              a test under either
=================================================  ===========  ======================

Verification studies (ADR-0018): a ``convergence_study`` record, or one whose oracle is
``manufactured_universe``, is counted only with the raw numbers of its study in its pytest
run artifact; the audit recomputes the verdict (:mod:`ykn.evidence.order`). A ``pass`` the
numbers do not show, or a study that does not fit the record's kind and oracle, is
``SE4014`` (an error under both policies; the record is not counted). A ``pass`` whose study
is ``conditional`` (its numbers pass, but an assumption they cannot show is unstated:
independent NEES samples, independent V&V 20 errors; ADR-0021) is ``SE4016``: a warning
under ``development``, where the record still counts towards support but raises no
assurance dimension, and an error under ``release``, where it is not counted.

A test covers the values it ran (SSS-PRV-006). A ``code_test`` or ``benchmark`` record that
states a range is refused when it is read; an older ``independent_numerical_test`` may state
one, and its ``pass`` is ``SE4023`` and not counted, because which values it ran is not known
(ADR-0033). A failing one still counts: the failure lies somewhere in the range. A range in a
passing ``convergence_study`` or ``experimental_validation`` record is taken, and listed in
the notes: between the cases it ran it rests on the judgment of its author.

A claim says for which cases it holds: its target scope, in the claim file or in the contract
(ADR-0041). Without one a failure anywhere counts against it, and a test does not show it,
whatever cases the test names (``SE4025``). Only what is about the statement itself, a proof, a
derivation or a review, supports a claim without a scope.

A ``fail`` is judged by where it lies, not by what it covers (ADR-0022,
:func:`ykn.evidence.regions.refutes`): a claim is about every case of its target, so a
failing case inside it is an applicable ``fail`` even though one point covers no interval.
A failure that may lie in the target (a dimension not stated, a scope that only overlaps)
is ``unknown`` and keeps the claim from being ``supported``. Trust is asked only of evidence
that supports: a failing record counts under ``release`` whoever recorded it.

A failure is not undone by losing its paperwork (ADR-0028). A failing record counts even
when its artifact is missing or changed (``SE4001``). The artifact of a failing run that no
record names is read as the record it should have (``SE4020``). When the log is known to be
incomplete, because an event file cannot be read or something a checkpoint lists is gone
(``SE4019``, :mod:`ykn.evidence.checkpoints`), a failing record may be missing and no claim
is ``supported``. A run manifest (:mod:`ykn.evidence.manifests`, ADR-0037) lists the marked
tests of a run: a claim whose test was skipped, deselected or stopped and has no verdict on
the current code since is reported (``SE4024``); its support rests on the other tests. So is
a file that the run could not collect: nobody knows which claims its tests are about.
A failing record that was revoked or superseded stops counting; the notes name it.

An ``independent_numerical_test`` says in its name that the oracle is independent of the
tested code (SSS-TST-002). Its record names an oracle and states what the oracle shares with
that code, an empty list included; otherwise a ``pass`` is ``SE4017``. A stated dependency is
a common cause: an error in it is in both, and the test passes. The audit asks which one
dependency would leave the requirement of a claim unmet if it were wrong
(:mod:`ykn.evidence.assumptions`, ADR-0023) and reports it as ``SE4018`` unless the project
accepts it. A reference that the method cites and the oracle names is such a dependency
whether or not the record states it. A passing record that rests on a name in
``withdrawn-assumptions`` does not count.

A composition document (``[tool.ykn] compositions``) argues from component claims to a claim
about the whole; the audit checks the argument and that every component claim is supported
(:mod:`ykn.evidence.composition`, ADR-0029). It adds no evidence and changes no claim.
A recorded doubt (``[tool.ykn] doubts``, :mod:`ykn.evidence.doubts`, ADR-0030) keeps its claim
from being ``supported`` until records that count answer it or a person accepts it.

Integrity findings are errors under both policies: a changed or missing
artifact file (``SE4001``), a record with an invalid unit (``SE4008``), an
applicable ``fail`` that leaves the requirement unmet (``SE4004``). Under
``development`` an unknown reviewer (``SE4009``) and a conflict of positive
and negative evidence (``SE4010``) are warnings; under ``release`` they are
errors.

Trust under ``release`` (provenance/04_evidence.md, "Güven düzeyleri"):
``ci_attested`` records satisfy the automatic kinds (:data:`AUTOMATIC_KINDS`)
only when their HMAC attestation verifies with the key in the auditor's
``YKN_ATTESTATION_KEY`` (:mod:`ykn.evidence.attestation`); an unverified one
counts as ``self_declared`` and is reported as ``SE4012`` (a warning under
``development``, where trust does not decide counting, and an error under
``release``). A record that states ``ci_attested`` must point at a pytest run
artifact that agrees with it field by field, under both policies (``SE4001``
otherwise; :func:`ykn.evidence.runs.mismatch`). Only
``independently_reviewed`` records, by a reviewer listed in ``[tool.ykn]
reviewers`` who is not the producer, whose artifact is a review document by
that reviewer for the same claim, kind, outcome and subject revision
(:func:`_review_problem`), satisfy the kinds that need a person
(:data:`REVIEW_KINDS`); an unknown reviewer is ``SE4009``, a missing or
inconsistent review document ``SE4013``, and either way the record counts as
``self_declared``. ``self_declared`` records satisfy nothing. Under
``development`` a positive formal proof still needs a reviewed mapping
between the theorem and the claim.

The release claim set is every claim the audit evaluates: the
``required_claims`` of the methods in the catalog and the claims of the claim
files. A claim file can narrow a claim (target scope, expected oracle) but
not change its requirement.

What the audit reads: the project configuration, the source tree (the catalog
is built in memory, as ``catalog check`` does; nothing is imported or run),
the reference store, the claim files, the evidence log with its artifact
files, and the ``.git`` directory. It writes nothing; the CLI writes the
report. A test file that exists is never evidence: only records in the log
count, and a pass only when its artifact file still has the recorded digest.
With ``static-dependencies = true`` the subject revisions also cover the
static call closure of every implementation (``ykn.evidence.subject``); an
incomplete closure of a claimed method is listed in the notes, never an error.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn._core.config import (
    POLICIES,
    ConfigError,
    ProjectConfig,
    assumption_key,
    project_path,
)
from ykn._core.diagnostics import Diagnostic, sort_diagnostics
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn.catalog.build import Inputs, collect_inputs
from ykn.catalog.reasoning import declared_conditions
from ykn.citations.check import MAX_SIDECAR_BYTES, expand_sidecars
from ykn.citations.store import load_references, read_json_file
from ykn.evidence.assumptions import INDEPENDENT_KINDS, Support, rests_on
from ykn.evidence.attestation import key_from_environ, verify
from ykn.evidence.checkpoints import LogCheck, check_log
from ykn.evidence.composition import evaluate, joint_confidence
from ykn.evidence.doubts import UNSETTLED, judge, read_doubts
from ykn.evidence.manifests import TestFiles, left_out, run_notes
from ykn.evidence.monitoring import expires
from ykn.evidence.order import check_study, encode, fits, other_function, scope_misfit
from ykn.evidence.records import (
    CASE_KINDS,
    TESTED_KINDS,
    Claim,
    Evidence,
    names_no_case,
    ranged_dimensions,
)
from ykn.evidence.regions import MAX_REGIONS, refutes, region_text
from ykn.evidence.regions import parts as cut_target
from ykn.evidence.runs import (
    NOT_A_RUN,
    mismatch,
    run_session,
    run_skip_reason,
    run_study,
    run_test_file,
    run_test_id,
    unrecorded_failures,
)
from ykn.evidence.scope import applicability, contains, scenario_text
from ykn.evidence.store import (
    DEFAULT_EVIDENCE_DIR,
    EvidenceLog,
    EvidenceState,
    LogContents,
    artifact_problem,
    derive_states,
)
from ykn.evidence.studybase import Invalid
from ykn.evidence.subject import (
    Digests,
    closure_notes,
    file_digests,
    implementations,
    static_index,
    subject_revision,
)
from ykn.evidence.support import (
    PARTIAL,
    claim_status,
    held_between,
    met_in_parts,
    obligations,
    satisfied,
)
from ykn.evidence.worktree import WorkTreeState, work_tree_state

if TYPE_CHECKING:
    from ykn.reading.project import Sources

__all__ = [
    "AUTOMATIC_KINDS",
    "EXCLUSIONS",
    "FORMAL_REVIEW_SCHEMA",
    "LEAF_CODES",
    "POLICY_TABLE",
    "REVIEW_KINDS",
    "REVIEW_SCHEMA",
    "AuditIncomplete",
    "AuditReport",
    "known_claims",
    "run_audit",
    "severity",
]

#: Evidence kinds a CI run can produce from raw output.
AUTOMATIC_KINDS: Final = frozenset(
    {
        "reference_existence",
        "formal_proof",
        "code_test",
        "independent_numerical_test",
        "convergence_study",
        "certified_numeric_bound",
        "experimental_validation",
        "benchmark",
    }
)
#: Evidence kinds that need a person: only an independent review satisfies them under release.
REVIEW_KINDS: Final = frozenset(
    {"source_text_review", "equation_to_code_review", "analytic_derivation", "data_license_review"}
)

#: Kinds that run at chosen cases and may state the range between them (ADR-0033).
_SAMPLED_KINDS: Final = frozenset({"convergence_study", "experimental_validation"})

#: Severity of each audit code per policy; ``None`` means accepted (not reported).
_SEVERITY: Final[Mapping[str, tuple[str | None, str | None]]] = {
    "SE3003": ("warning", "error"),
    "SE3002": ("warning", "warning"),
    "SE2001": ("error", "error"),
    "SE2003": ("warning", "error"),
    "SE2004": ("warning", "error"),
    "SE2007": (None, "error"),
    "SE4001": ("error", "error"),
    "SE4002": ("warning", "error"),
    "SE4003": ("warning", "error"),
    "SE4004": ("error", "error"),
    "SE4005": ("warning", "error"),
    "SE4006": ("warning", "error"),
    "SE4007": ("warning", "error"),
    "SE4008": ("error", "error"),
    "SE4009": ("warning", "error"),
    "SE4010": ("warning", "error"),
    "SE4011": (None, "error"),
    "SE4012": ("warning", "error"),
    "SE4013": ("warning", "error"),
    "SE4014": ("error", "error"),
    "SE4015": ("warning", "error"),
    "SE4016": ("warning", "error"),
    "SE4017": ("warning", "error"),
    "SE4018": ("warning", "error"),
    "SE4019": ("error", "error"),
    "SE4020": ("warning", "error"),
    "SE4021": ("warning", "error"),
    "SE4022": ("warning", "error"),
    "SE4023": ("warning", "error"),
    "SE4024": ("warning", "error"),
    "SE4025": ("warning", "error"),
}

#: The policy table of architecture/02_sdk_design.md as data: row, codes, development, release.
POLICY_TABLE: Final = (
    ("unclassified public symbol", ("SE3003",), "warning", "error"),
    (
        "undefined reference_id, duplicate id",
        ("SE2001", "SE3005", "SE2005", "SE2006"),
        "error",
        "error",
    ),
    ("link without a locator", ("SE2003",), "warning", "error"),
    ("review: pending", ("SE2007",), "accepted", "error in the release claim set"),
    ("missing or stale required evidence", ("SE4005", "SE4002"), "warning", "error"),
    ("self_declared evidence", (), "accepted", "does not satisfy a requirement"),
    ("method with an unknown condition", (), "accepted", "accepted; not counted supported"),
    ("dirty work tree", ("SE4011",), "accepted", "error"),
    ("ci_attested record whose attestation does not verify", ("SE4012",), "warning", "error"),
    (
        "independently_reviewed record without a matching review document",
        ("SE4013",),
        "warning",
        "error",
    ),
    ("record that needs a verification study without one", ("SE4015",), "warning", "error"),
    ("passing study whose verdict is conditional", ("SE4016",), "warning", "error"),
    ("independent test that does not state its independence", ("SE4017",), "warning", "error"),
    ("independent test that states a range", ("SE4023",), "warning", "error"),
    ("support that one shared dependency can take away", ("SE4018",), "warning", "error"),
    (
        "log without something a checkpoint, a run manifest or a head lists",
        ("SE4019",),
        "error",
        "error",
    ),
    ("failing run that no record names", ("SE4020",), "warning", "error"),
    ("composition that does not hold", ("SE4021",), "warning", "error"),
    ("open doubt about a claim or a composition", ("SE4022",), "warning", "error"),
    ("marked test without a verdict on the current code", ("SE4024",), "warning", "error"),
    ("claim that does not say for which cases it holds", ("SE4025",), "warning", "error"),
)

#: Codes that explain why one leaf of a requirement is unmet, most specific first.
LEAF_CODES: Final = ("SE4007", "SE4006", "SE4002", "SE4003", "SE4005")
#: Why the audit does not count a record, one word each (``excluded_by`` of its row, ADR-0036).
EXCLUSIONS: Final = (
    "artifact",  # its raw data is missing or was changed
    "study",  # its study is missing, conditional or not verified
    "independence",  # it does not say what its oracle shares with the tested code
    "range",  # it is a test and states a range
    "oracle_revision",  # the claim names another revision of the oracle
    "alignment",  # nobody reviewed that the theorem states the claim
    "trust",  # who recorded it does not satisfy the policy
    "withdrawn",  # it rests on an assumption the project has withdrawn
    "revoked",
    "superseded",
)

_MAX_CLAIM_FILES: Final = 10_000

#: The applicability of a failing record, by where its failing case lies (ADR-0022).
_FAILURE_APPLICABILITY: Final[Mapping[str, str]] = {
    "true": "applicable",
    "false": "out_of_scope",
    "unknown": "unknown",
}


def severity(code: str, policy: str) -> str | None:
    """``error``, ``warning`` or ``None`` (accepted) for ``code`` under ``policy``.

    Codes not in the audit table keep the severity they were found with; this
    function returns ``"error"`` for them.
    """
    if policy not in POLICIES:
        raise ValueError(f"policy must be one of {list(POLICIES)}, not {policy!r}")
    pair = _SEVERITY.get(code)
    if pair is None:
        return "error"
    return pair[0] if policy == "development" else pair[1]


class AuditIncomplete(Exception):
    """An input could not be read; the audit did not complete (exit code 3)."""

    def __init__(self, message: str, diagnostics: Sequence[Diagnostic] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.diagnostics = tuple(diagnostics)


@dataclass
class AuditReport:
    """The result of one audit. :meth:`to_dict` is the ``audit.json`` payload."""

    policy: str
    catalog_digest: str | None
    work_tree: WorkTreeState
    claims: list[dict[str, Any]]
    methods: list[dict[str, Any]]
    compositions: list[dict[str, Any]]
    orphans: list[str]
    diagnostics: list[Diagnostic]
    log_events: int = 0
    log_check: LogCheck | None = None
    expected_heads: tuple[str, ...] = ()
    evidence_dir: str = DEFAULT_EVIDENCE_DIR
    notes: list[str] = field(default_factory=list)
    as_of: str | None = None
    #: The catalog entries it was made with, by method id; no part of :meth:`to_dict`.
    entries: Mapping[str, Mapping[str, Any]] = field(default_factory=dict, repr=False)

    @property
    def errors(self) -> int:
        return sum(d.severity == "error" for d in self.diagnostics)

    @property
    def warnings(self) -> int:
        return sum(d.severity == "warning" for d in self.diagnostics)

    @property
    def schema_errors(self) -> int:
        return sum(d.severity == "error" and d.code.startswith("SE1") for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for claim in self.claims:
            counts[claim["support"]] = counts.get(claim["support"], 0) + 1
        found = {d.code for d in self.diagnostics}
        table = [
            {
                "check": row,
                "codes": list(codes),
                "development": dev,
                "release": rel,
                "applied": self.policy,
                "findings": sum(d.code in codes for d in self.diagnostics),
            }
            for row, codes, dev, rel in POLICY_TABLE
        ]
        return {
            "policy": self.policy,
            "as_of": self.as_of,
            "catalog_digest": self.catalog_digest,
            "evidence_dir": self.evidence_dir,
            "log": None
            if self.log_check is None
            else {
                "events": self.log_events,
                "checkpoints": self.log_check.checkpoints,
                "heads": list(self.log_check.heads),
                "unlisted_events": len(self.log_check.unlisted),
                "runs": [
                    {
                        "run_id": run.run_id,
                        "finished_at": run.finished_at,
                        "restricted_to": run.restriction() or None,
                        "marked_tests": len(run.tests),
                        "not_collected": dict(run.document["not_collected"]),
                    }
                    for run in self.log_check.runs
                ],
                "expected_heads": list(self.expected_heads),
            },
            "work_tree": self.work_tree.to_dict(),
            "summary": {
                "claims": len(self.claims),
                "support": dict(sorted(counts.items())),
                "methods": len(self.methods),
                "methods_supported": sum(m["supported"] for m in self.methods),
                "events": self.log_events,
                "orphan_evidence": len(self.orphans),
                "errors": self.errors,
                "warnings": self.warnings,
                "codes": sorted(found),
            },
            "policy_table": table,
            "methods": self.methods,
            "claims": self.claims,
            "compositions": self.compositions,
            "orphan_evidence": self.orphans,
            "notes": self.notes,
            "diagnostics": [d.as_dict() for d in self.diagnostics],
        }


# --- inputs -----------------------------------------------------------------------------


@dataclass
class _ClaimSource:
    claim: Claim
    path: str
    origin: list[str]


def _contract_claims(entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    claims = entry["spec"].get("required_claims")
    return [c for c in claims if isinstance(c, dict)] if isinstance(claims, list) else []


def known_claims(config: ProjectConfig, catalog: Mapping[str, Any]) -> frozenset[str]:
    """The ids of the claims of a project, from its contracts and its claim files."""
    ignored: list[Diagnostic] = []
    methods = {str(entry["method_id"]): entry for entry in catalog["methods"]}
    return frozenset(_gather_claims(methods, _claim_files(config, ignored)[0], ignored))


def _claim_files(
    config: ProjectConfig, found: list[Diagnostic]
) -> tuple[list[tuple[str, dict[str, Any]]], bool]:
    """``(path, claim document)`` pairs from the claim files, and whether I/O failed."""
    out: list[tuple[str, dict[str, Any]]] = []
    io_failed = False
    files = expand_sidecars(config.root, config.claims, found)[:_MAX_CLAIM_FILES]
    for rel in files:
        document, failed = read_json_file(config.root, rel, MAX_SIDECAR_BYTES, found)
        io_failed |= failed
        if document is None:
            continue
        items = document if isinstance(document, list) else [document]
        for item in items:
            if isinstance(item, dict):
                out.append((rel, item))
            else:
                found.append(Diagnostic("SE1001", "error", rel, None, "a claim is a JSON object"))
    return out, io_failed


def _compositions(
    config: ProjectConfig,
    claims: Sequence[Mapping[str, Any]],
    methods: Mapping[str, Mapping[str, Any]],
    policy: str,
    found: list[Diagnostic],
) -> list[dict[str, Any]]:
    """The composition documents of the project judged against the claims (ADR-0029)."""
    known = {str(claim["claim_id"]): claim for claim in claims}
    conditions = {
        claim_id: declared_conditions(methods.get(claim["method_id"], {}))
        for claim_id, claim in known.items()
    }
    out: dict[str, dict[str, Any]] = {}
    for rel in expand_sidecars(config.root, config.compositions, found)[:_MAX_CLAIM_FILES]:
        document, failed = read_json_file(config.root, rel, MAX_SIDECAR_BYTES, found)
        if failed:
            raise AuditIncomplete("a composition file could not be read", found)
        if document is None:
            continue
        try:
            if not isinstance(document, dict):
                raise Invalid("a composition is a JSON object")
            row = evaluate(document, known, conditions)
            if row["composition_id"] in out:
                raise Invalid(f"{row['composition_id']} is defined in more than one file")
        except Invalid as exc:
            found.append(Diagnostic("SE1001", "error", rel, None, str(exc)))
            continue
        out[row["composition_id"]] = {"path": rel, **row}
        if row["verdict"] != "holds":
            why = f"{row['verdict']}: " + "; ".join(row["reasons"])
            _report(found, policy, "SE4021", rel, row["composition_id"], why)
    return [out[name] for name in sorted(out)]


def _doubts(
    config: ProjectConfig, claims: Sequence[Mapping[str, Any]], found: list[Diagnostic]
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """The judged doubts by the claim or composition they are about, and unreadable files."""
    counting = {
        str(record["evidence_id"])
        for claim in claims
        for record in claim["evidence"]
        if record["supports"]
    }
    targets = {str(claim["claim_id"]): claim["scope"] for claim in claims}
    seen: set[str] = set()
    unread: list[str] = []
    out: dict[str, list[dict[str, Any]]] = {}
    for rel in expand_sidecars(config.root, config.doubts, found)[:_MAX_CLAIM_FILES]:
        document, failed = read_json_file(config.root, rel, MAX_SIDECAR_BYTES, found)
        if failed:
            raise AuditIncomplete("a file of doubts could not be read", found)
        if document is None:
            unread.append(rel)
            continue
        try:
            for doubt in read_doubts(document):
                if doubt["id"] in seen:
                    raise Invalid(f"doubt {doubt['id']} is recorded twice")
                seen.add(doubt["id"])
                about = doubt["about"]
                judged = judge(doubt, counting, targets.get(about))
                out.setdefault(about, []).append({"path": rel, **judged})
        except Invalid as exc:
            unread.append(rel)
            found.append(Diagnostic("SE1001", "error", rel, None, str(exc)))
    return out, unread


def _hold(
    row: dict[str, Any],
    name: str,
    doubts: dict[str, list[dict[str, Any]]],
    policy: str,
    found: list[Diagnostic],
) -> list[str]:
    """Attach the doubts about ``name`` to its row; why the unsettled ones hold it back."""
    row["doubts"] = doubts.pop(name, [])
    held = []
    for doubt in row["doubts"]:
        if doubt["state"] in UNSETTLED:
            held.append(str(doubt["why"]))
            _report(found, policy, "SE4022", doubt["path"], name, held[-1])
    return held


def _contradicts(contract: Claim, file: Claim) -> str | None:
    """What a claim file states otherwise than the contract of the method, or ``None``."""
    stated, given = contract.to_dict(), file.to_dict()
    if stated["requirement"] != given["requirement"]:
        return "requirement"
    both = stated["scope"] and given["scope"]
    return "scope" if both and stated["scope"] != given["scope"] else None


def _gather_claims(
    methods: Mapping[str, Mapping[str, Any]],
    files: list[tuple[str, dict[str, Any]]],
    found: list[Diagnostic],
) -> dict[str, _ClaimSource]:
    claims: dict[str, _ClaimSource] = {}
    for method_id, entry in sorted(methods.items()):
        where = str(entry.get("location") or "").rsplit(":", 1)[0] or "."
        for item in _contract_claims(entry):
            claim_id = item.get("claim_id")
            if not isinstance(claim_id, str) or claim_id in claims:
                continue
            document = {
                "schema_version": "1.0",
                "claim_id": claim_id,
                "subject": {"kind": "method", "id": method_id},
                "proposition": item.get("proposition"),
                "scope": item.get("scope", {}),
                "requirement": item.get("requirement"),
            }
            try:
                claims[claim_id] = _ClaimSource(Claim.from_dict(document), where, ["contract"])
            except (SchemaError, EvidenceMismatch):
                continue  # the catalog already reports an invalid contract (SE1001)
    seen_files: set[str] = set()
    for rel, document in files:
        claim_id = document.get("claim_id")
        try:
            claim = Claim.from_dict(document)
        except (SchemaError, EvidenceMismatch) as exc:
            found.append(
                Diagnostic(
                    exc.code,
                    "error",
                    rel,
                    claim_id if isinstance(claim_id, str) else None,
                    exc.message,
                )
            )
            continue
        if claim.claim_id in seen_files:
            found.append(
                Diagnostic(
                    "SE1001",
                    "error",
                    rel,
                    claim.claim_id,
                    "claim defined in more than one claim file",
                )
            )
            continue
        seen_files.add(claim.claim_id)
        known = claims.get(claim.claim_id)
        if known is not None and (other := _contradicts(known.claim, claim)) is not None:
            why = f"the claim file states another {other} than the method contract"
            found.append(Diagnostic("SE1001", "error", rel, claim.claim_id, why))
            continue
        if known is not None and known.claim.scope and not claim.scope:
            claim = replace(claim, scope=known.claim.scope)
        if claim.method_id not in methods:
            found.append(
                Diagnostic(
                    "SE1001",
                    "error",
                    rel,
                    claim.claim_id,
                    f"method {claim.method_id} is not in the catalog",
                )
            )
        origin = [*(known.origin if known else []), "claim_file"]
        claims[claim.claim_id] = _ClaimSource(claim, rel, origin)
    return claims


# --- per-record checks ------------------------------------------------------------------


@dataclass
class _Judged:
    state: EvidenceState
    evidence: Evidence
    path: str
    excluded: str | None = None  # why the record does not count, or None
    excluded_by: str | None = None  # the same as one word of a fixed list (:data:`EXCLUSIONS`)
    also: list[str] = field(default_factory=list)  # what else would keep it from counting
    settled: bool = False  # it was withdrawn: nothing else matters
    code: str | None = None  # the leaf code that exclusion maps to
    applicability: str = "unknown"
    trust: str = "self_declared"  # effective trust after the reviewer check
    formal_review: bool = False
    outdated: str | None = None  # why a record of the current subject is stale all the same
    test: str | None = None  # the pytest id of the test that made it
    file: tuple[str, str] | None = None  # the path and the digest of the file that held the test
    skip_reason: str | None = None  # what the test said when it was skipped
    study: dict[str, Any] | None = None  # the recomputed verdict of its verification study
    found: tuple[str, ...] = ()  # dependencies the audit found shared, beside the stated ones
    failed_at: list[dict[str, Any]] | None = None  # scopes of the counterexamples of a search

    def exclude(self, by: str, why: str, code: str | None = None, *, final: bool = False) -> None:
        """Do not count the record; ``by`` is one of :data:`EXCLUSIONS`.

        The first reason is told in full, and later ones by their word, so that whoever mends
        the record mends all of it at once.
        """
        if final or self.excluded is None:
            self.excluded, self.excluded_by, self.code = why, by, code
            self.also, self.settled = [], final
        elif not self.settled and by not in (self.excluded_by, *self.also):
            self.also.append(by)


def _stated(evidence: Evidence) -> tuple[str, ...]:
    return evidence.oracle.shared_dependencies or ()


#: What a reference id can be cut out of the free text of an oracle revision with.
_REFERENCE: Final = re.compile(r"(?<![A-Za-z0-9-])REF-[A-Z0-9]+(?:-[A-Z0-9]+)*(?![A-Za-z0-9-])")


def _unstated(
    evidence: Evidence, entry: Mapping[str, Any] | None, study: Mapping[str, Any] | None
) -> tuple[str, ...]:
    """What the record rests on beside the shared dependencies that it states.

    These are references the oracle names and the method cites too, because an error there is in
    both, what the slopes of a ``cover`` study rest on, and what a ``formula`` study took for
    granted: the audit rechecks all the rest.
    """
    links = entry["spec"].get("citations") if entry is not None else None
    cited = {
        link.get("reference_id")
        for link in (links if isinstance(links, list) else [])
        if isinstance(link, Mapping)
    }
    found = set(_REFERENCE.findall(evidence.oracle.revision or "")) & cited
    if study is not None and isinstance(basis := study["values"].get("slope_basis"), str):
        found.add(basis)
    if study is not None and study["kind"] == "formula":
        found.update(study["values"].get("granted", ()))
    stated = {assumption_key(name) for name in _stated(evidence)}
    return tuple(sorted(name for name in found if assumption_key(name) not in stated))


def _how_to_say_where(entry: Mapping[str, Any] | None) -> str:
    """How the claim of a method says where it holds, with an input of its own as the example."""
    ports = entry["spec"].get("inputs") if entry is not None else None
    names = [p.get("name") for p in ports if isinstance(p, dict)] if isinstance(ports, list) else []
    name = next((n for n in names if isinstance(n, str)), "n")
    return f'state its scope, such as {{"{name}": {{"points": [1, 2]}}}}'


def _condition_ids(entry: Mapping[str, Any] | None) -> list[str] | None:
    """The ids of a method's conditions, or ``None`` when it does not state them."""
    declared = entry["spec"].get("conditions") if entry is not None else None
    if not isinstance(declared, list):
        return None
    return sorted(
        c["id"] for c in declared if isinstance(c, Mapping) and isinstance(c.get("id"), str)
    )


def _undeclared(evidence: Evidence) -> str | None:
    """Why a passing independent test does not show its independence, or ``None`` (SSS-TST-002)."""
    if evidence.kind not in INDEPENDENT_KINDS or evidence.outcome != "pass":
        return None
    if evidence.oracle.kind == "none":
        return "it names no oracle (oracle kind none)"
    if evidence.oracle.shared_dependencies is None:
        return (
            "it does not say what the oracle shares with the tested code "
            "(oracle shared_dependencies; [] states that it shares nothing)"
        )
    return None


def _sources(config: ProjectConfig, inputs: Inputs) -> Sources:
    from ykn.reading.project import Sources  # an audit without such a study does not need it

    return Sources.of(config, inputs)


def _study_check(
    evidence: Evidence,
    data: bytes | None,
    root: Path,
    read: Digests,
    sources: Callable[[], Sources],
    code: Collection[str],
    same_code: bool,
) -> tuple[str | None, dict[str, Any] | None]:
    """``(code, summary)``: ``SE4014``, ``SE4015`` or ``None``, and the recomputed verdict.

    An ``enclosure`` study names the certificate file of its tool; the audit hashes that
    project file and compares it with the stated digest (ADR-0020, external review). A
    ``formula`` study is about the source of a function: the audit reads it (ADR-0052). The
    function has to be one that the claim is about, of those that ``code`` names. A record of
    earlier code (``same_code`` is false) spoke of a source that is gone; it is stale, and what
    the source of today says is nothing against it.
    """
    oracle = evidence.to_dict()["oracle"]["kind"]
    # only a pass needs its numbers rechecked: a failing run counts without them (ADR-0022)
    needed = evidence.outcome == "pass" and (
        evidence.kind == "convergence_study" or oracle == "manufactured_universe"
    )
    study = run_study(data) if data is not None else NOT_A_RUN
    if study is NOT_A_RUN or study is None:
        return ("SE4015" if needed else None), None
    if _of_earlier_code(study, same_code):
        reason = "it is about the source as it was then, and that has changed"
        return None, {
            "kind": "formula",
            "verdict": "stale",
            "reasons": [reason],
            "oracle": oracle,
            "values": {},
        }
    found = check_study(study, sources)
    summary = {
        "kind": found["kind"],
        "verdict": found["verdict"],
        "reasons": found["reasons"],
        "oracle": oracle,
        # the declared thresholds and the computed values, so a loose bound shows in the report
        "values": encode(found["values"]),
    }
    if found["kind"] == "enclosure" and found["verdict"] == "verified":
        path, stated = found["values"]["certificate_path"], found["values"]["certificate"]
        current = file_digests(root, [path], read) if isinstance(path, str) else None
        if current is None or current[path] != f"sha256:{stated}":
            summary["reasons"] = [
                f"the certificate {path!r} is missing from the project or does not match "
                "the stated SHA-256"
            ]
            summary["verdict"] = "invalid"
    misfit = fits(found["kind"], evidence.kind, oracle)
    if misfit is None:
        misfit = scope_misfit(found, evidence.to_dict()["scope"])
    if misfit is None:
        misfit = other_function(found, code)
    if misfit is not None:
        summary["reasons"] = [f"the study does not fit a {evidence.kind} record: {misfit}"]
        summary["verdict"] = "invalid"
    if evidence.outcome == "pass" and summary["verdict"] == "conditional":
        return "SE4016", summary
    if evidence.outcome == "pass" and summary["verdict"] != "verified":
        return "SE4014", summary
    return None, summary


def _of_earlier_code(study: object, same_code: bool) -> bool:
    return not same_code and isinstance(study, Mapping) and study.get("kind") == "formula"


def _passed_again(
    failed: _Judged, others: Collection[_Judged], current: str | None, policy: str
) -> bool:
    """Has the test of ``failed`` passed since, on the current code and file and those cases?"""
    return any(
        other.evidence.outcome == "pass"
        and other.excluded is None
        and other.outdated is None
        and _trust_counts(other.evidence.kind, other.trust, policy)
        and other.evidence.subject_revision == current
        and contains(other.evidence.scope, failed.evidence.scope) == "true"
        and _same_test(other, failed, others)
        for other in others
    )


def _same_test(later: _Judged, failed: _Judged, others: Collection[_Judged]) -> bool:
    """Is the test of ``later`` the one that ``failed``, perhaps with another expected value?

    The id of a parametrised case holds its values, so correcting the expected one gives the case
    another id. A case that the file with the failure had as well is another test.
    """
    if failed.test is None or later.test is None:
        return False
    if later.test == failed.test:
        return True
    name, case, _ = failed.test.partition("[")
    return (
        failed.outdated is not None
        and case != ""
        and later.test.startswith(f"{name}[")
        and not any(other.test == later.test and other.file == failed.file for other in others)
    )


def _ran_since(failed: _Judged, others: Collection[_Judged], current: str | None) -> bool:
    """Has the test of ``failed`` given a verdict on the current code (or is it not known)?"""
    return (
        failed.test is None
        or current is None
        or any(
            other.evidence.outcome in ("pass", "fail")
            and other.evidence.subject_revision == current
            and _same_test(other, failed, others)
            for other in others
        )
    )


def _lost(contents: LogContents, integrity: LogCheck) -> str | None:
    """Why a failing record may be missing from what the audit sees, or ``None`` (ADR-0028)."""
    codes = sorted({d.code for d in (*contents.diagnostics, *integrity.problems)})
    if not codes:
        return None
    return f"the evidence log is incomplete ({', '.join(codes)}): a failing record may be missing"


def _blind_spots(
    contents: LogContents, integrity: LogCheck, expected: Sequence[str]
) -> Iterator[str]:
    """What could be deleted from the log without the audit noticing it."""
    if not contents.events:
        return
    if not integrity.checkpoints:
        yield (
            "the evidence log has no checkpoint, so deleting an event and its artifact would not "
            "show ('ykn evidence checkpoint')"
        )
        return
    if integrity.unlisted:
        yield (
            f"{len(integrity.unlisted)} event(s) are newer than the last checkpoint; deleting "
            "one with its artifact would not show"
        )
    if not expected:
        yield (
            "no head kept outside the log was given (--expect-head), so deleting the newest "
            "checkpoints with their events would not show"
        )


#: The studies that name the inputs at which their claim fails.
_WITH_PLACES: Final = ("falsification", "cover", "formula")


def _one_value(constraint: Mapping[str, Any] | None, value: Any) -> dict[str, Any]:
    """``value`` as a constraint, in the unit that the record states for the dimension."""
    if constraint is not None and "quantity" in constraint:
        unit = constraint["quantity"]["unit"]
        return {"quantity": {"interval": [value, value], "unit": unit}}
    return {"points": [value]}


def _failed_at(
    evidence: Evidence, data: bytes | None, sources: Callable[[], Sources], same_code: bool
) -> list[dict[str, Any]] | None:
    """The scopes of the inputs at which a failing study failed, when it names them.

    A ``falsification`` study does (ADR-0024), a ``cover`` study (ADR-0035) and a ``formula``
    study (ADR-0052).
    """
    study = run_study(data) if data is not None and evidence.outcome == "fail" else None
    if not isinstance(study, Mapping) or study.get("kind") not in _WITH_PLACES:
        return None
    if _of_earlier_code(study, same_code):
        return None
    stated = evidence.to_dict()["scope"]
    found = check_study(study, sources)["values"].get("counterexamples") or ()
    return [
        {**stated, **{n: _one_value(stated.get(n), value) for n, value in row["point"].items()}}
        for row in found
    ] or None


def _searched(study: Mapping[str, Any] | None) -> set[str]:
    """The dimensions a ``falsification`` study drew inputs from."""
    if study is None or study["kind"] != "falsification":
        return set()
    return set(study["values"].get("box") or ())


def _expiry(study: Mapping[str, Any] | None) -> datetime | None:
    """When a ``monitor`` study stops being current (ADR-0027); ``None`` for any other."""
    if study is None or study["kind"] != "monitor" or study["verdict"] == "invalid":
        return None
    return expires(study["values"])


def _worst_place(target: Mapping[str, Any], scopes: Sequence[Mapping[str, Any]]) -> str:
    """Whether one of several failures lies in ``target``: one that does is enough."""
    answers = {refutes(target, scope) for scope in scopes}
    if "true" in answers:
        return "true"
    return "unknown" if "unknown" in answers else "false"


def _cut(
    target: Mapping[str, Any], passes: Mapping[int, tuple[_Judged, dict[str, Any], frozenset[str]]]
) -> tuple[list[dict[str, Any]], str]:
    """The parts of a claim's target by which counted passes cover them, and its holes.

    ``by`` holds places in the claim's items. Nothing is cut for a claim without a target or
    one whose passes all hold it whole. The holes are a clause for a message, or empty.
    """
    if not target or all(judged.applicability == "applicable" for judged, _, _ in passes.values()):
        return [], ""
    places = list(passes)
    found = cut_target(target, [passes[i][0].evidence.scope for i in places])
    parts = [{**part, "by": [places[k] for k in part["by"]]} for part in found["parts"]]
    bare = [part for part in parts if not part["by"]]
    if len(parts) == len(bare):
        return parts, ""
    shown = [region_text(region) for part in bare for region in part["regions"]]
    if not shown:
        return parts, ""
    return parts, f"; no record covers {'; '.join(shown[:3])}" + ("; ..." if shown[3:] else "")


def _joined_support(
    parts: Sequence[Mapping[str, Any]],
    passes: Mapping[int, tuple[_Judged, dict[str, Any], frozenset[str]]],
) -> dict[str, Any]:
    """The ``joined`` block of a claim row: what each part of the target rests on."""
    listed = [
        {
            "regions": part["regions"],
            "cells": part["cells"],
            "evidence": sorted(passes[i][0].evidence.evidence_id for i in part["by"]),
        }
        for part in parts
    ]
    used = sorted({i for part in parts for i in part["by"]})
    return {
        "parts": len(listed),
        "listed": listed[:MAX_REGIONS],
        # every statistical record is wrong with its own small probability, and all of them
        # have to be right: the bound of Boole, whatever their dependence
        "confidence": joint_confidence(passes[i][1] for i in used),
    }


def _test_change(root: Path, path: str, recorded: str, read: Digests) -> str | None:
    """Why the test module named by a run artifact differs from the one that ran, or ``None``."""
    current = file_digests(root, [path], read)
    if current is None:
        return f"its test file {path} is missing or not a plain project file"
    if current[path] != recorded:
        return f"its test file {path} changed since the run"
    return None


#: ``schema`` of the review document an ``independently_reviewed`` record points at.
REVIEW_SCHEMA: Final = "ykn-review/1"
#: ``schema`` of the review of a formal proof (the claim-to-theorem mapping).
FORMAL_REVIEW_SCHEMA: Final = "ykn-formal-review/1"
_FORMAL_FIELDS: Final = (
    "theorem",
    "assumptions",
    "variables",
    "units",
    "frame",
    "domain",
    "conclusion",
    "proof_uri",
    "proof_digest",
)


def _formal_problem(
    config: ProjectConfig, claim: Claim, evidence: Evidence, doc: Mapping[str, Any]
) -> str | None:
    """A method-level interpretation must be reviewed separately from proof execution."""
    if doc.get("claim_digest") != digest(claim.to_dict()):
        return "the formal review names another claim (claim_digest)"
    if doc.get("subject_revision") != evidence.subject_revision:
        return "the formal review names another subject revision"
    if doc.get("decision") != "aligned":
        return f"the formal review decision is {doc.get('decision')!r}, not 'aligned'"
    for key in _FORMAL_FIELDS:
        if not isinstance(doc.get(key), str) or not doc[key].strip():
            return f"the formal review does not state {key}"
    problem = artifact_problem(config.root, doc["proof_uri"], doc["proof_digest"])
    return None if problem is None else f"the reviewed proof: {problem}"


def _review_problem(
    config: ProjectConfig,
    claim: Claim,
    evidence: Evidence,
    data: bytes | None,
    states: Mapping[str, EvidenceState],
) -> str | None:
    """Why the artifact of an ``independently_reviewed`` record is not its review, or ``None``.

    The record's artifact (bound by its digest) must be a JSON review document
    by the record's reviewer: :data:`FORMAL_REVIEW_SCHEMA` for a formal proof
    (:func:`_formal_problem`), :data:`REVIEW_SCHEMA` otherwise, which names the
    ``claim_id``, the evidence ``kind``, the ``verdict`` (the recorded outcome)
    and what was reviewed: the ``subject_revision`` of the record, or the
    ``evidence_id`` of a record in the log about the same claim and subject
    revision, or both (provenance/04_evidence.md, "Güven düzeyleri").
    """
    if data is None:
        return "the record names no review document"
    try:
        doc = loads_strict(data)
    except (ValueError, RecursionError):
        return "the artifact is not a JSON review document"
    formal = evidence.kind == "formal_proof"
    expected = FORMAL_REVIEW_SCHEMA if formal else REVIEW_SCHEMA
    if not isinstance(doc, dict) or doc.get("schema") != expected:
        return f"the artifact is not a {expected} review document"
    if doc.get("reviewer") != evidence.reviewer:
        return f"the review is by {doc.get('reviewer')!r}, the record names {evidence.reviewer!r}"
    if formal:
        return _formal_problem(config, claim, evidence, doc)
    for name, wanted in (("claim_id", evidence.claim_id), ("kind", evidence.kind)):
        if doc.get(name) != wanted:
            return f"the review names {name} {doc.get(name)!r}, the record {wanted!r}"
    if doc.get("verdict") != evidence.outcome:
        return f"the review verdict {doc.get('verdict')!r} is not the outcome {evidence.outcome!r}"
    reviewed, revision = doc.get("evidence_id"), doc.get("subject_revision")
    if reviewed is None and revision is None:
        return "the review names neither the reviewed evidence_id nor the subject revision"
    if revision is not None and revision != evidence.subject_revision:
        return "the review names another subject revision"
    if reviewed is not None:
        state = states.get(reviewed) if isinstance(reviewed, str) else None
        if state is None or state.evidence is None:
            return f"the reviewed record {reviewed!r} is not in the log"
        if (
            state.evidence.claim_id != evidence.claim_id
            or state.evidence.subject_revision != evidence.subject_revision
        ):
            return f"the reviewed record {reviewed} is about another claim or subject revision"
    return None


def _effective_trust(evidence: Evidence, reviewers: frozenset[str]) -> tuple[str, str | None]:
    if evidence.trust != "independently_reviewed":
        return evidence.trust, None
    reviewer = evidence.reviewer
    if reviewer is None or reviewer not in reviewers:
        return "self_declared", f"reviewer {reviewer!r} is not a configured independent reviewer"
    if reviewer == evidence.producer:
        return "self_declared", f"reviewer {reviewer!r} also produced the record"
    return "independently_reviewed", None


def _trust_counts(kind: str, trust: str, policy: str) -> bool:
    if policy == "development":
        return True
    if kind in REVIEW_KINDS:
        return trust == "independently_reviewed"
    return trust in ("ci_attested", "independently_reviewed")


# --- the audit --------------------------------------------------------------------------


def _report(
    found: list[Diagnostic], policy: str, code: str, path: str, subject: str | None, message: str
) -> None:
    level = severity(code, policy)
    if level is not None:
        found.append(Diagnostic(code, level, path, subject, message))


def run_audit(
    config: ProjectConfig,
    *,
    policy: str | None = None,
    work_tree: WorkTreeState | None = None,
    environ: Mapping[str, str] | None = None,
    as_of: datetime | None = None,
    expected_heads: Sequence[str] = (),
) -> AuditReport:
    """Audit the project of ``config`` under ``policy`` (default: the configured one).

    ``as_of`` (with a time zone) is the date the answer is for: monitoring that ended before
    it is stale (ADR-0027). The clock is never read, so the same inputs give the same
    report; without ``as_of`` the notes list the monitoring whose end was not checked.
    ``expected_heads`` are heads of the evidence log kept outside it; the log must still
    have them (ADR-0028). ``work_tree`` replaces the work tree check (tests); by default the
    ``.git`` directory above the project root is read. ``environ`` (default
    :data:`os.environ`) is where the attestation key and the Git configuration
    variables are read. Raises :class:`ConfigError` for
    a bad configuration and :class:`AuditIncomplete` when an input exists but
    cannot be read.
    """
    environment = os.environ if environ is None else environ
    attestation_key, _ = key_from_environ(environment)
    chosen = config.policy if policy is None else policy
    if chosen not in POLICIES:
        raise ConfigError(f"policy must be one of {list(POLICIES)}, not {chosen!r}")
    if as_of is not None and as_of.tzinfo is None:
        raise ValueError("as_of needs a time zone")
    found: list[Diagnostic] = []
    notes: list[str] = []

    read: Digests = {}  # test files and declared dependencies: most of them serve many claims

    # Catalog, built in memory from the source tree (nothing is imported).
    inputs = collect_inputs(config)
    if inputs.io_failed:
        raise AuditIncomplete("some source inputs could not be read", inputs.diagnostics)
    built = inputs.build()
    methods: dict[str, Mapping[str, Any]] = {}
    catalog_digest = None
    for diagnostic in [*built.diagnostics, *built.conflicts]:
        level = (
            diagnostic.severity
            if diagnostic.code not in _SEVERITY
            else severity(diagnostic.code, chosen)
        )
        if level is not None:
            found.append(
                Diagnostic(
                    diagnostic.code, level, diagnostic.path, diagnostic.subject, diagnostic.message
                )
            )
    if built.catalog is not None:
        catalog_digest = built.catalog["digest"]
        methods = {m["method_id"]: m for m in built.catalog["methods"]}
        for symbol in built.catalog["symbols"]:
            if symbol["status"] in ("unclassified", "unsupported") and symbol["code"]:
                where = f"{symbol['path']}:{symbol['line']}"
                _report(
                    found,
                    chosen,
                    symbol["code"],
                    symbol["path"],
                    symbol["symbol"],
                    f"{where}: {symbol['message']}",
                )
    else:
        notes.append(
            "the catalog could not be built (conflicting declarations); no claim was evaluated"
        )

    # Reference store findings the catalog build does not repeat.
    if config.references:
        store = load_references(config.root, config.references)
        if store.io_failed:
            raise AuditIncomplete("the reference store could not be read", store.diagnostics)
        found.extend(store.diagnostics)
        for ref in store.references.values():
            if ref.bibliographic_check.status == "conflict":
                _report(
                    found,
                    chosen,
                    "SE2004",
                    ref.path,
                    ref.reference_id,
                    "the stored bibliographic check is 'conflict'",
                )

    # Claims: method contracts and claim files.
    files, io_failed = _claim_files(config, found)
    if io_failed:
        raise AuditIncomplete("a claim file could not be read", found)
    claims = _gather_claims(methods, files, found)
    claimed_methods = {source.claim.method_id for source in claims.values()}
    made_by = {method_id: implementations(entry) for method_id, entry in methods.items()}
    sources = cache(lambda: _sources(config, inputs))  # only for a study that is about source

    # Citation links of every method.
    for method_id, entry in sorted(methods.items()):
        where = str(entry.get("location") or "").rsplit(":", 1)[0] or "."
        links = entry["spec"].get("citations")
        for link in links if isinstance(links, list) else []:
            if not isinstance(link, dict):
                continue
            reference_id = link.get("reference_id")
            if link.get("locator") is None:
                _report(
                    found,
                    chosen,
                    "SE2003",
                    where,
                    method_id,
                    f"link to {reference_id} has no locator",
                )
            if link.get("review") == "pending" and method_id in claimed_methods:
                _report(
                    found,
                    chosen,
                    "SE2007",
                    where,
                    method_id,
                    f"link to {reference_id} is not reviewed (review: pending)",
                )

    # The evidence log.
    directory = config.evidence or DEFAULT_EVIDENCE_DIR
    log = EvidenceLog(config.root, directory)
    contents = log.read()
    if contents.io_failed:
        raise AuditIncomplete("the evidence log could not be read", contents.diagnostics)
    integrity = check_log(log, (event for _, event in contents.events), expected=expected_heads)
    found.extend((*contents.diagnostics, *integrity.problems))
    lost = _lost(contents, integrity)
    states, log_found = derive_states(contents.events)
    found.extend(log_found)
    paths = {
        event.evidence_id: path for path, event in contents.events if event.action == "created"
    }
    for evidence in unrecorded_failures(log, states):
        if evidence.claim_id in claims:
            state = EvidenceState(evidence.evidence_id, evidence, recorded=False)
            states[evidence.evidence_id] = state
            paths[evidence.evidence_id] = str(evidence.artifact_uri)
    calls = static_index(config, inputs)
    revisions = {
        key: subject_revision(entry, root=config.root, calls=calls, known=read)
        for key, entry in methods.items()
        if key in claimed_methods
    }
    reviewers = frozenset(config.reviewers)
    by_claim: dict[str, list[_Judged]] = {}
    orphans: list[str] = []
    sampled: list[str] = []  # passing records whose range their author vouches for (ADR-0033)
    sessions: Counter[str | None] = Counter()  # records by the run that made them (ADR-0037)
    for evidence_id, state in sorted(states.items()):
        if state.evidence is None:
            continue
        evidence = state.evidence
        judged = _Judged(state, evidence, paths.get(evidence_id, log.events_dir.as_posix()))
        if evidence.claim_id not in claims:
            orphans.append(evidence_id)
            continue
        by_claim.setdefault(evidence.claim_id, []).append(judged)
        trust, reviewer_problem = _effective_trust(evidence, reviewers)
        judged.trust = trust
        if reviewer_problem is not None:
            _report(
                found,
                chosen,
                "SE4009",
                judged.path,
                evidence.claim_id,
                f"{evidence_id}: {reviewer_problem}",
            )
        data: bytes | None = None
        if evidence.artifact_uri is not None and evidence.artifact_digest is not None:
            problem = artifact_problem(config.root, evidence.artifact_uri, evidence.artifact_digest)
            if problem is None:
                data = project_path(config.root, evidence.artifact_uri).read_bytes()
                problem = mismatch(evidence, data, strict=evidence.trust == "ci_attested")
                ran = run_test_file(data) if problem is None else None
                if ran is not None:
                    judged.outdated = _test_change(config.root, *ran, read)
                    judged.test, judged.file = run_test_id(data), ran
                    judged.skip_reason = run_skip_reason(data)
                    sessions[run_session(data)] += 1
            if problem is not None:
                _report(
                    found,
                    chosen,
                    "SE4001",
                    judged.path,
                    evidence.claim_id,
                    f"{evidence_id}: {problem}",
                )
                data = None
                if evidence.outcome != "fail":  # losing its raw data does not undo a failure
                    judged.exclude("artifact", f"artifact: {problem}", "SE4001")
                    continue
        functions = made_by.get(evidence.claim_id.partition("#")[0], ())
        now = revisions.get(claims[evidence.claim_id].claim.method_id)
        same_code = now is not None and evidence.subject_revision == now
        study_code, judged.study = _study_check(
            evidence, data, config.root, read, sources, functions, same_code
        )
        judged.failed_at = _failed_at(evidence, data, sources, same_code)
        if state.status in ("revoked", "superseded"):
            study_code = None  # withdrawn: its study no longer speaks for the claim
        if study_code is not None:
            if study_code == "SE4016" and judged.study is not None:
                why = (
                    f"recorded pass, but its {judged.study['kind']} study is conditional: "
                    + "; ".join(judged.study["reasons"])
                )
            elif study_code == "SE4014" and judged.study is not None:
                why = (
                    f"recorded pass, but its {judged.study['kind']} study is "
                    f"{judged.study['verdict']}: " + "; ".join(judged.study["reasons"])
                )
            else:
                why = (
                    "no verification study in a pytest run artifact, so the verdict cannot "
                    "be recomputed (observe_order, observe_grids or observe_coverage)"
                )
            if study_code == "SE4014" or chosen == "release":
                judged.exclude("study", f"study: {why}", study_code)
            where = judged.path
            _report(found, chosen, study_code, where, evidence.claim_id, f"{evidence_id}: {why}")
        silent = None if state.status in ("revoked", "superseded") else _undeclared(evidence)
        if silent is not None:
            if chosen == "release":
                judged.exclude("independence", f"independence: {silent}", "SE4017")
            _report(
                found,
                chosen,
                "SE4017",
                judged.path,
                evidence.claim_id,
                f"{evidence_id}: recorded as {evidence.kind}, but {silent}",
            )
        live = state.status not in ("revoked", "superseded") and evidence.outcome == "pass"
        ranged = ranged_dimensions(evidence.scope) if live else []
        if ranged and evidence.kind in TESTED_KINDS:
            why = (
                f"states a range for {', '.join(ranged)}, and a test covers the values it ran; "
                "which ones is not recorded, so it shows none (write points or set, SSS-PRV-006)"
            )
            judged.exclude("range", f"scope: it {why}", "SE4023")
            _report(
                found, chosen, "SE4023", judged.path, evidence.claim_id, f"{evidence_id}: {why}"
            )
        elif ranged and evidence.kind in _SAMPLED_KINDS:
            sampled.append(evidence_id)
        judged.found = _unstated(
            evidence, methods.get(claims[evidence.claim_id].claim.method_id), judged.study
        )
        if evidence.trust == "ci_attested":
            unverified = verify(evidence.to_dict(), attestation_key)
            if unverified is not None:
                judged.trust = "self_declared"
                _report(
                    found,
                    chosen,
                    "SE4012",
                    judged.path,
                    evidence.claim_id,
                    f"{evidence_id}: ci_attested is not verified ({unverified}); "
                    "counted as self_declared",
                )
        if judged.trust == "independently_reviewed":
            unreviewed = _review_problem(
                config, claims[evidence.claim_id].claim, evidence, data, states
            )
            if unreviewed is not None:
                judged.trust = "self_declared"
                _report(
                    found,
                    chosen,
                    "SE4013",
                    judged.path,
                    evidence.claim_id,
                    f"{evidence_id}: independently_reviewed without a matching review "
                    f"document ({unreviewed}); counted as self_declared",
                )
            judged.formal_review = unreviewed is None and evidence.kind == "formal_proof"
        if state.status == "revoked":
            why = "revoked: " + "; ".join(sorted(state.revoked))
            judged.exclude("revoked", why, "SE4007", final=True)
        elif state.status == "superseded":
            by = ", ".join(sorted(state.superseded_by))
            judged.exclude("superseded", f"superseded by {by}", judged.code, final=True)

    # One spelling per shared dependency, so the same cause has the same name in every claim.
    spelling: dict[str, str] = {}
    for judged in (j for listed in by_claim.values() for j in listed):
        for name in (*_stated(judged.evidence), *judged.found):
            key = assumption_key(name)
            spelling[key] = min(spelling.get(key, name), name)
    accepted = {assumption_key(n): n for n in config.accepted_common_causes}
    withdrawn = {assumption_key(n): n for n in config.withdrawn_assumptions}
    seen_names = set(spelling)
    undated: list[str] = []  # monitoring whose end was not compared with a date
    undone: list[str] = []  # failing records that a later event withdrew
    unseen: set[str] = set()  # tests that failed on earlier code and have not run since

    # Claims, one by one.
    claim_rows: list[dict[str, Any]] = []
    test_files = TestFiles(integrity.runs, config.root, read)
    marked, never_recorded = test_files.marked_tests(), test_files.never_recorded()
    if calls is not None:
        for key in sorted(revisions):
            notes.extend(closure_notes(methods[key], calls))
    for claim_id in sorted(claims):
        source = claims[claim_id]
        claim = source.claim
        current = revisions.get(claim.method_id)
        conditions = _condition_ids(methods.get(claim.method_id))
        condition_keys = {assumption_key(c) for c in conditions or ()}
        seen_names |= condition_keys
        items: list[dict[str, Any]] = []
        # the passes that count, by their place in items; those that hold only a part of the
        # target are told apart once all are known (ADR-0032)
        passes: dict[int, tuple[_Judged, dict[str, Any], frozenset[str]]] = {}
        rows: list[dict[str, Any]] = []
        kept: list[str] = []
        # passes first: whether a failure is closed depends on the passes that count
        tried = sorted(by_claim.get(claim_id, []), key=lambda j: j.evidence.outcome == "fail")
        for judged in tried:
            evidence = judged.evidence
            expected = claim.oracle
            if (
                expected is not None
                and expected.revision is not None
                and evidence.oracle.kind == expected.kind
                and evidence.oracle.revision != expected.revision
            ):
                judged.exclude(
                    "oracle_revision",
                    f"oracle revision {evidence.oracle.revision!r}, "
                    f"the claim names {expected.revision!r}",
                    "SE4006",
                )
            searched = _searched(judged.study)
            judged.applicability = applicability(
                evidence.scope,
                claim.scope,
                evidence_revision=evidence.subject_revision,
                subject_revision=current,
            )
            lies: str | None = None
            if (
                evidence.outcome != "fail"
                and judged.applicability == "applicable"
                and names_no_case(evidence.kind, evidence.scope, claim.scope)
            ):
                judged.applicability = "unknown"  # nobody said for which cases (ADR-0041)
            if (
                evidence.outcome != "fail"
                and judged.applicability == "unknown"
                and searched & set(claim.scope)
            ):
                judged.applicability = "out_of_scope"  # drawn inputs cover no stated range
            if evidence.outcome == "fail":
                places: Sequence[Mapping[str, Any]] = judged.failed_at or (evidence.scope,)
                lies = _worst_place(claim.scope, places)
                if current is not None and evidence.subject_revision == current:
                    # one failing case in the target refutes the claim (ADR-0022): where a
                    # record failed matters, not whether it covers the target
                    judged.applicability = _FAILURE_APPLICABILITY[lies]
            if (
                judged.outdated is None
                and evidence.outcome == "pass"
                and (until := _expiry(judged.study)) is not None
            ):
                if as_of is None:
                    undated.append(f"{evidence.evidence_id} until {until.isoformat()}")
                elif as_of > until:
                    judged.outdated = f"its monitoring was current until {until.isoformat()}"
            same_code = current is not None and evidence.subject_revision == current
            failing = evidence.outcome == "fail" and judged.excluded is None
            if failing and same_code and not _passed_again(judged, tried, current, chosen):
                # the code that failed is unchanged, so editing its test closes nothing (ADR-0028)
                if judged.outdated is not None and judged.applicability != "out_of_scope":
                    kept.append(
                        f"{evidence.evidence_id} failed and {judged.outdated}: it counts until "
                        "the same test passes on the same cases or the record is revoked"
                    )
            elif judged.outdated is not None:
                # the evidence revision includes the test file; monitoring ends (ADR-0027)
                judged.applicability = "stale"
            if failing and not same_code and not _ran_since(judged, tried, current):
                unseen.add(str(judged.test))
            counts_by_trust = _trust_counts(evidence.kind, judged.trust, chosen)
            if (
                evidence.kind == "formal_proof"
                and evidence.outcome == "pass"
                and not judged.formal_review
            ):
                judged.exclude(
                    "alignment", "alignment_required: missing reviewed claim-to-theorem mapping"
                )
            # trust is asked of evidence that supports: a failing run counts against the claim
            # whoever recorded it (ADR-0022), so release never accepts what development flags
            if not counts_by_trust and evidence.outcome != "fail":
                judged.exclude(
                    "trust", f"trust {judged.trust} does not satisfy {evidence.kind} under release"
                )
            shared = {assumption_key(n) for n in (*_stated(evidence), *judged.found)}
            gone = sorted((shared | condition_keys) & withdrawn.keys())
            if gone and evidence.outcome == "pass":
                judged.exclude(
                    "withdrawn", f"rests on the withdrawn assumption {withdrawn[gone[0]]!r}"
                )
            if judged.excluded is None:
                items.append(
                    {
                        "kind": evidence.kind,
                        "outcome": evidence.outcome,
                        "applicability": judged.applicability,
                        "disputed": bool(judged.state.disputed),
                    }
                )
            rows.append(
                {
                    "evidence_id": evidence.evidence_id,
                    "kind": evidence.kind,
                    "outcome": evidence.outcome,
                    "trust": evidence.trust,
                    "effective_trust": judged.trust,
                    "applicability": judged.applicability,
                    # whether the support of the claim is built on this record (ADR-0032)
                    "supports": False,
                    # for a fail: does the failing case lie in the claim's target? (ADR-0022)
                    "refutes": lies,
                    # the pytest id of the test behind it; null: its artifact is no test run
                    "test": judged.test,
                    "skip_reason": judged.skip_reason,
                    # where a search found it failing (ADR-0024); null: only its scope is known
                    "failed_at": judged.failed_at,
                    # why it is stale, or counts, although it is of the current subject
                    "outdated": judged.outdated,
                    # False: one revision is not known, so currency cannot be decided (ADR-0021)
                    "revision_known": evidence.subject_revision is not None and current is not None,
                    "scope": evidence.to_dict()["scope"],
                    "status": judged.state.status,
                    "disputed": sorted(judged.state.disputed),
                    "counted": judged.excluded is None,
                    "excluded": judged.excluded,
                    "excluded_by": judged.excluded_by,
                    "excluded_also": judged.also,
                    "oracle_kind": evidence.to_dict()["oracle"]["kind"],
                    # what the oracle shares with the tested code (ADR-0023): stated by the
                    # record (null: it says nothing), and found by the audit
                    "shared_dependencies": None
                    if evidence.oracle.shared_dependencies is None
                    else sorted(evidence.oracle.shared_dependencies),
                    "found_dependencies": list(judged.found),
                    "study": judged.study,
                }
            )
            if (
                judged.excluded is None
                and evidence.outcome == "pass"
                and judged.applicability != "stale"
            ):
                spelled = frozenset(spelling[k] for k in shared)
                passes[len(items) - 1] = (judged, rows[-1], spelled)
            lies_here = evidence.outcome == "fail" and judged.applicability in (
                "applicable",
                "unknown",
            )
            if lies_here and judged.state.status in ("revoked", "superseded"):
                undone.append(f"{evidence.evidence_id} ({judged.excluded})")
            if lies_here and judged.state.status == "unrecorded":
                _report(
                    found,
                    chosen,
                    "SE4020",
                    judged.path,
                    claim_id,
                    "this run failed and no record names it: its event was deleted, or the run "
                    "stopped before writing it; it counts as a failing record",
                )
        rows.sort(key=lambda row: str(row["evidence_id"]))
        parts, holes = _cut(claim.scope, passes)
        for index in {i for part in parts for i in part["by"]}:
            judged, row, _ = passes[index]
            if judged.applicability != "applicable":
                judged.applicability = row["applicability"] = PARTIAL
                items[index]["applicability"] = PARTIAL
        covering = [part["by"] for part in parts]
        met, _ = satisfied(claim.requirement, items)
        joined = not met and met_in_parts(claim.requirement, items, covering)
        support, reasons = claim_status(claim.requirement, items, covering)
        reasons.extend(kept)
        between = held_between(items, covering)
        _, unmet = satisfied(claim.requirement, items, between)
        routes, routes_cut = obligations(claim.requirement, items, between)
        if joined:
            unmet, routes = [], [[]]
        supports: list[Support] = []
        backed_by: dict[str, list[str]] = {}
        place: dict[int, int] = {}
        for index, (judged, row, spelled) in passes.items():
            if judged.applicability == "applicable" or (joined and row["applicability"] == PARTIAL):
                row["supports"] = True
                place[index] = len(supports)
                supports.append((judged.evidence.kind, spelled))
                for name in spelled:
                    backed_by.setdefault(name, []).append(judged.evidence.evidence_id)
        unmet_kinds = sorted({line.split(":", 1)[0] for line in unmet})
        where = source.path
        if support == "contradicted":
            _report(found, chosen, "SE4004", where, claim_id, "; ".join(reasons))
        if support == "review_required":
            _report(found, chosen, "SE4010", where, claim_id, "; ".join(reasons))
        basis = rests_on(
            claim.requirement,
            supports,
            conditions=conditions,
            accepted={spelling[k] for k in accepted if k in spelling},
            parts=[[place[i] for i in by] for by in covering] if joined else (),
        )
        for name in basis["unaccepted"]:
            _report(
                found,
                chosen,
                "SE4018",
                where,
                claim_id,
                f"the tested code and the oracle share {name!r}, and no counted record would "
                f"show an error in it ({', '.join(sorted(backed_by[name]))}); add a record whose "
                "oracle does not use it, or accept it in [tool.ykn] accepted-common-causes",
            )
        if not claim.scope and support == "unsupported" and CASE_KINDS & set(unmet_kinds):
            why = "the claim does not say for which cases it holds, so no test can show it: "
            how = _how_to_say_where(methods.get(claim.method_id))
            _report(found, chosen, "SE4025", where, claim_id, why + how)
        if support in ("unsupported", "contradicted"):
            for kind in unmet_kinds:
                same = [j for j in by_claim.get(claim_id, []) if j.evidence.kind == kind]
                codes: dict[str, list[str]] = {}
                for judged in same:
                    if judged.code in ("SE4007", "SE4006"):
                        codes.setdefault(judged.code, []).append(judged.evidence.evidence_id)
                    elif judged.excluded is None and judged.applicability == "stale":
                        codes.setdefault("SE4002", []).append(
                            judged.evidence.evidence_id
                            + (f" ({judged.outdated})" if judged.outdated else "")
                        )
                    elif not claim.scope and kind in CASE_KINDS and judged.excluded is None:
                        codes.setdefault("SE4025", [])  # said above, for the claim
                    elif judged.excluded is None and judged.applicability in (
                        "out_of_scope",
                        "unknown",
                        PARTIAL,
                    ):
                        codes.setdefault("SE4003", []).append(
                            judged.evidence.evidence_id
                            + (" (a part of it)" if judged.applicability == PARTIAL else "")
                        )
                if not codes:
                    seen_states = sorted(
                        {
                            f"{j.evidence.outcome}/{j.applicability}"
                            + (f" ({j.excluded})" if j.excluded else "")
                            for j in same
                        }
                    )
                    detail = (
                        "no record"
                        if not same
                        else "no counted applicable pass: " + "; ".join(seen_states)
                    )
                    _report(found, chosen, "SE4005", where, claim_id, f"{kind} required: {detail}")
                messages = {
                    "SE4007": "revoked",
                    "SE4006": "recorded against another oracle revision",
                    "SE4002": "stale (recorded against another subject revision, its test file "
                    f"changed or its monitoring ended; current subject revision {current})",
                    "SE4003": "not applicable to the claim's whole scope (out of scope, unknown "
                    f"or a part of it){holes}",
                }
                for code in LEAF_CODES:
                    if code in codes:
                        _report(
                            found,
                            chosen,
                            code,
                            where,
                            claim_id,
                            f"{kind} required: {', '.join(codes[code])} {messages[code]}",
                        )
        # the records of this code and of the tests as they are now
        present = [
            j for j in tried if j.evidence.subject_revision == current and j.outdated is None
        ]
        judged_tests = test_files.named(
            {str(j.test) for j in present if j.evidence.outcome in ("pass", "fail")}
        )
        recorded = {t.partition("[")[0] for t in test_files.named({str(j.test) for j in present})}
        written = [t for t in never_recorded.get(claim_id, ()) if t.test not in recorded]
        claim_rows.append(
            {
                "claim_id": claim_id,
                "method_id": claim.method_id,
                "origin": source.origin,
                "path": source.path,
                "proposition": claim.proposition,
                "support": support,
                "reasons": reasons,
                "required_evidence": unmet,
                "obligations": {"alternatives": routes, "truncated": routes_cut},
                "subject_revision": current,
                "scope": claim.to_dict()["scope"],
                "requirement": claim.to_dict()["requirement"],
                "rests_on": basis,
                # the parts of the target and what covers each, when no record or set of records
                # holds it whole but every part has all it needs (ADR-0032)
                "joined": _joined_support(parts, passes) if joined else None,
                # tests marked for the claim that have no verdict on the current code (ADR-0037)
                "left_out": left_out(marked.get(claim_id, ()), current, judged_tests, written),
                "evidence": rows,
            }
        )

    # What no record shows: a log known to be incomplete, and recorded doubts.
    doubts, unread = _doubts(config, claim_rows, found)
    accepted_doubts = sorted(
        f"{d['id']} about {name} (by {d['answered_by']}: {d['answer']})"
        for name, listed in doubts.items()
        for d in listed
        if d["state"] == "accepted"
    )
    everywhere = [lost] if lost is not None else []
    if unread:
        everywhere.append(f"the doubts in {', '.join(unread)} cannot be read; one may be open")
    for row in claim_rows:
        held = _hold(row, str(row["claim_id"]), doubts, chosen, found)
        row["held"] = everywhere + held
        # which cases each reason is about; null: every one
        scopes = [d.get("scope") for d in row["doubts"] if d["state"] in UNSETTLED]
        row["held_over"] = [None] * len(everywhere) + scopes
        if row["held"] and row["support"] == "supported":
            row["support"], row["reasons"] = "review_required", list(row["held"])
        if row["left_out"] and row["support"] == "supported":
            told = [
                f"{t['test']} ({t['outcome'].replace('_', ' ')}"
                + (f": {t['reason']})" if t["reason"] else ")")
                for t in row["left_out"]
            ]
            more = f" and {len(told) - 3} more" if len(told) > 3 else ""
            why = f"no verdict on the current code from {'; '.join(told[:3])}{more}"
            _report(found, chosen, "SE4024", str(row["path"]), str(row["claim_id"]), why)
    # A test that no run has shown cannot be named; the file that may hold it can.
    unseen_files = test_files.unseen()
    supported = {row["claim_id"] for row in claim_rows if row["support"] == "supported"}
    for file in unseen_files:
        # a claim without support is no claim that could be misread
        if file.marked and (file.claims & supported if file.claims else supported):
            why = f"{file.what}: which claims its tests are marked for is not known"
            _report(found, chosen, "SE4024", file.path, None, why)
    compositions = _compositions(config, claim_rows, methods, chosen, found)
    for row in compositions:
        held = _hold(row, str(row["composition_id"]), doubts, chosen, found)
        if held and row["verdict"] == "holds":
            row["verdict"] = "open"
        row["reasons"] += held
    for listed in doubts.values():  # what is left is about nothing the audit knows
        for doubt in listed:
            text = f"doubt {doubt['id']} is about {doubt['about']!r}, no claim or composition here"
            found.append(Diagnostic("SE1001", "error", doubt["path"], None, text))

    # Methods: supported only with every claim supported and no unknown condition.
    method_rows: list[dict[str, Any]] = []
    support_of = {row["claim_id"]: row["support"] for row in claim_rows}
    claims_of: dict[str, list[str]] = {}
    for cid in sorted(support_of):
        claims_of.setdefault(cid.partition("#")[0], []).append(cid)
    for method_id, entry in sorted(methods.items()):
        unknown = _condition_ids(entry)
        own = claims_of.get(method_id, [])
        all_supported = bool(own) and all(support_of[c] == "supported" for c in own)
        method_rows.append(
            {
                "method_id": method_id,
                "claims": {c: support_of[c] for c in own},
                "conditions_unknown": unknown,
                "supported": all_supported and unknown == [],
            }
        )
    beside = sorted(
        f"{d['id']} about {row['claim_id']} at {scenario_text(d['scope'])}"
        for row in claim_rows
        for d in row["doubts"]
        if d["state"] == "outside"
    )
    if beside:
        notes.append("doubts about cases outside the target of their claim: " + "; ".join(beside))
    if undone:
        notes.append("failing records withdrawn by a later event: " + "; ".join(sorted(undone)))
    if chosen == "release":
        notes.extend(_blind_spots(contents, integrity, expected_heads))
        skipped_files = [file for file in unseen_files if not file.marked]
        notes.extend(run_notes(integrity.runs, sessions, attestation_key, skipped_files))
        if accepted_doubts:
            notes.append("doubts that a person left standing: " + "; ".join(accepted_doubts))
        if unseen:
            notes.append(
                f"{len(unseen)} test(s) failed on earlier code and have no verdict on the current "
                "code: " + "; ".join(sorted(unseen)[:5]) + ("; ..." if len(unseen) > 5 else "")
            )
    if sampled:
        listed_ids = "; ".join(sorted(sampled)[:5]) + ("; ..." if len(sampled) > 5 else "")
        notes.append(
            f"{len(sampled)} passing convergence_study or experimental_validation record(s) state "
            "a range they ran at some cases of; between those cases it is the judgment of their "
            f"author, not a bound or a proof (SSS-PRV-006): {listed_ids}"
        )
    if undated:
        notes.append(
            "no date was given (as_of), so it was not checked that this monitoring is still "
            "current: " + "; ".join(sorted(undated))
        )
    for key, name in sorted({**accepted, **withdrawn}.items()):
        if key not in seen_names:
            table = "accepted-common-causes" if key in accepted else "withdrawn-assumptions"
            notes.append(f"[tool.ykn] {table}: {name!r} names nothing a record or claim rests on")
    if any(m["conditions_unknown"] for m in method_rows):
        notes.append(
            "the audit evaluates no condition (it has no input data): a method with conditions "
            "is accepted but not counted as supported"
        )

    tree = work_tree if work_tree is not None else work_tree_state(config.root, environ=environment)
    if tree.status != "clean":
        what = "dirty" if tree.status == "dirty" else "not known to be clean"
        shown = "; ".join(tree.reasons[:5]) + (" ..." if len(tree.reasons) > 5 else "")
        _report(found, chosen, "SE4011", ".", None, f"the work tree is {what}: {shown}")

    return AuditReport(
        policy=chosen,
        catalog_digest=catalog_digest,
        work_tree=tree,
        claims=claim_rows,
        methods=method_rows,
        compositions=compositions,
        orphans=orphans,
        diagnostics=sort_diagnostics(_unique(found)),
        log_events=len(contents.events),
        log_check=integrity,
        expected_heads=tuple(expected_heads),
        evidence_dir=directory,
        notes=notes,
        as_of=None if as_of is None else as_of.isoformat(),
        entries=methods,
    )


def _unique(found: Iterable[Diagnostic]) -> list[Diagnostic]:
    seen: set[tuple[str, str, str, str | None, str]] = set()
    out = []
    for d in found:
        key = (d.code, d.severity, d.path, d.subject, d.message)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out
