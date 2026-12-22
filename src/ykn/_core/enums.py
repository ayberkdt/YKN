"""Shared enumerations (architecture/03_data_model.md, "Enum değerleri").

Member values and their order are exactly those of the machine-readable enum
block of the data model; ``tests/unit/test_enums.py`` compares them. Values
are English; a reader that meets an unknown value rejects the record
instead of treating it as a pass.
"""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType
from typing import Final

__all__ = [
    "ENUMS",
    "Applicability",
    "Assessment",
    "Basis",
    "BibliographicCheck",
    "BundleRole",
    "BundleScope",
    "CertificateStatus",
    "ChangeKind",
    "Check",
    "ConditionKind",
    "Conformance",
    "DependencyNode",
    "EstimateKind",
    "EvidenceKind",
    "Extraction",
    "Impact",
    "Lifecycle",
    "LineageScope",
    "Match",
    "NoteKind",
    "Outcome",
    "PlanStatus",
    "PlanStrategy",
    "PrivacyProfile",
    "Relation",
    "RevalidationVerdict",
    "Review",
    "ReviewerIndependence",
    "Standing",
    "Support",
    "Trust",
    "WorkflowStep",
]


class Review(StrEnum):
    """Review state of a citation link."""

    PENDING = "pending"
    LOCATOR_CHECKED = "locator_checked"
    EQUATION_READ = "equation_read"
    MAPPING_REVIEWED = "mapping_reviewed"
    DISPUTED = "disputed"


class ReviewerIndependence(StrEnum):
    """Who reviewed a citation link."""

    SELF = "self"
    INDEPENDENT = "independent"


class Relation(StrEnum):
    """How a method relates to a cited source."""

    IMPLEMENTS = "implements"
    APPROXIMATES = "approximates"
    ADAPTS = "adapts"
    USES_CONSTANTS = "uses_constants"
    BACKGROUND = "background"


class ConditionKind(StrEnum):
    """Kind of a method condition."""

    EXECUTABLE = "executable"
    ANALYTIC = "analytic"
    EMPIRICAL = "empirical"
    INTENDED_USE = "intended_use"


class Check(StrEnum):
    """Three-valued result of a condition check, plus not applicable."""

    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class Match(StrEnum):
    """Compatibility of a method with a query."""

    COMPATIBLE = "compatible"
    CONDITIONAL = "conditional"
    INCOMPATIBLE = "incompatible"


class EvidenceKind(StrEnum):
    """Kind of an evidence record."""

    REFERENCE_EXISTENCE = "reference_existence"
    SOURCE_TEXT_REVIEW = "source_text_review"
    EQUATION_TO_CODE_REVIEW = "equation_to_code_review"
    ANALYTIC_DERIVATION = "analytic_derivation"
    FORMAL_PROOF = "formal_proof"
    CODE_TEST = "code_test"
    INDEPENDENT_NUMERICAL_TEST = "independent_numerical_test"
    CONVERGENCE_STUDY = "convergence_study"
    CERTIFIED_NUMERIC_BOUND = "certified_numeric_bound"
    EXPERIMENTAL_VALIDATION = "experimental_validation"
    BENCHMARK = "benchmark"
    DATA_LICENSE_REVIEW = "data_license_review"


class Outcome(StrEnum):
    """What a check produced when it ran."""

    PASS = "pass"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"
    NOT_RUN = "not_run"
    UNAVAILABLE = "unavailable"


class Applicability(StrEnum):
    """Whether evidence applies to the asked revision and scope (derived)."""

    APPLICABLE = "applicable"
    PARTIAL = "partial"  # a pass that holds some parts of the claim's scope, not all (ADR-0032)
    STALE = "stale"
    OUT_OF_SCOPE = "out_of_scope"
    UNKNOWN = "unknown"


class Support(StrEnum):
    """Whether a claim's evidence requirement is met (derived)."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    REVIEW_REQUIRED = "review_required"


class Trust(StrEnum):
    """How an evidence record was produced."""

    SELF_DECLARED = "self_declared"
    CI_ATTESTED = "ci_attested"
    INDEPENDENTLY_REVIEWED = "independently_reviewed"


class Lifecycle(StrEnum):
    """API stability of a method."""

    EXPERIMENTAL = "experimental"
    STABLE = "stable"
    DEPRECATED = "deprecated"


class BibliographicCheck(StrEnum):
    """Status of a bibliographic record against an external record."""

    UNCHECKED = "unchecked"
    CONFIRMED = "confirmed"
    CONFLICT = "conflict"
    UNRESOLVED = "unresolved"
    UNAVAILABLE = "unavailable"


class LineageScope(StrEnum):
    """Extent of a lineage set."""

    DECLARED = "declared"
    STATIC_REACHABLE = "static_reachable"
    EXECUTED = "executed"
    OUTPUT_LINEAGE = "output_lineage"


class EstimateKind(StrEnum):
    """Kind of a quantitative estimate."""

    DETERMINISTIC_CERTIFIED = "deterministic_certified"
    PROBABILISTIC = "probabilistic"
    EMPIRICAL = "empirical"
    HEURISTIC = "heuristic"


class Impact(StrEnum):
    """Effect of a change on a method or claim."""

    UNAFFECTED = "unaffected"
    SUPPORTED = "supported"
    STALE_EVIDENCE = "stale_evidence"
    REVIEW_REQUIRED = "review_required"
    UNSUPPORTED = "unsupported"
    VIOLATED = "violated"
    UNKNOWN = "unknown"


class Extraction(StrEnum):
    """Result of statically extracting a declaration."""

    EXTRACTED = "extracted"
    UNSUPPORTED = "unsupported"
    UNCLASSIFIED = "unclassified"
    ERROR = "error"


class NoteKind(StrEnum):
    """Kind of a memory note."""

    AXIOM = "axiom"
    DEFINITION = "definition"
    RESULT = "result"
    METHOD = "method"
    OBSERVATION = "observation"
    CONJECTURE = "conjecture"
    ATTEMPT = "attempt"
    DECISION = "decision"
    QUESTION = "question"


class Basis(StrEnum):
    """Why an axiom note is accepted."""

    SOURCE = "source"
    ASSUMPTION = "assumption"
    MEASUREMENT = "measurement"


class Standing(StrEnum):
    """Derived standing of a memory note."""

    GROUNDED = "grounded"
    INCOMPLETE = "incomplete"
    STALE = "stale"


class BundleScope(StrEnum):
    """Whether the mandatory basis of a context bundle fit its budget."""

    COMPLETE = "complete"
    PARTIAL = "partial"


class BundleRole(StrEnum):
    """Why a note is in a context bundle, in priority order."""

    TARGET = "target"
    BASIS = "basis"
    ATTEMPT = "attempt"
    OBSERVATION = "observation"
    QUESTION = "question"
    DEPENDENT = "dependent"
    CANDIDATE = "candidate"


class Assessment(StrEnum):
    """Who settles an unknown condition turned into a question (agents/01_discovery.md)."""

    AUTOMATIC = "automatic"
    USER = "user"
    EXPERT_REVIEW = "expert_review"


class WorkflowStep(StrEnum):
    """Kind of a node in a hand-written workflow template (agents/01_discovery.md)."""

    OPERATION = "operation"
    CONVERSION = "conversion"
    ASSESSMENT = "assessment"


class PlanStatus(StrEnum):
    """Status of a workflow plan or one of its steps; nothing is ever run."""

    READY = "ready"
    NEEDS_ASSESSMENT = "needs_assessment"
    BLOCKED = "blocked"


class PrivacyProfile(StrEnum):
    """Profile of an export package (provenance/08_interop.md)."""

    PUBLIC = "public"
    PRIVATE = "private"


class Conformance(StrEnum):
    """Whether a mapping passed an external profile validator or is labelled partial."""

    VALIDATED = "validated"
    PARTIAL = "partial"


class CertificateStatus(StrEnum):
    """Verdict of the independent bound certificate checker (provenance/06_quantitative.md).

    ``certified`` needs every check to pass and both formal proofs (the recurrence
    and the checker) to be established; ``heuristic`` is a re-checked bound whose
    backing is incomplete; ``unknown`` means a precondition could not be decided;
    ``rejected`` means the certificate is invalid.
    """

    CERTIFIED = "certified"
    HEURISTIC = "heuristic"
    UNKNOWN = "unknown"
    REJECTED = "rejected"


class ChangeKind(StrEnum):
    """Kind of a change event for impact analysis (provenance/07_revalidation.md; experimental)."""

    CODE_CHANGED = "code_changed"
    CONTRACT_CHANGED = "contract_changed"
    DEPENDENCY_CHANGED = "dependency_changed"
    REFERENCE_CORRECTED = "reference_corrected"
    REFERENCE_RETRACTED = "reference_retracted"
    EQUATION_CORRECTED = "equation_corrected"
    DATA_CHANGED = "data_changed"
    ASSUMPTION_CHANGED = "assumption_changed"
    EVIDENCE_CORRUPTED = "evidence_corrupted"
    EVIDENCE_REVOKED = "evidence_revoked"
    NOTE_REVISED = "note_revised"
    POLICY_CHANGED = "policy_changed"


class DependencyNode(StrEnum):
    """Kind of a node of the revalidation dependency graph (experimental)."""

    REFERENCE = "reference"
    EQUATION = "equation"
    ASSUMPTION = "assumption"
    DATASET = "dataset"
    DEPENDENCY = "dependency"
    METHOD = "method"
    IMPLEMENTATION = "implementation"
    EVIDENCE = "evidence"
    CLAIM = "claim"
    OUTPUT = "output"
    NOTE = "note"


class PlanStrategy(StrEnum):
    """How a revalidation plan is chosen (experimental)."""

    GREEDY = "greedy"
    EXACT = "exact"
    FULL_SUITE = "full_suite"


class RevalidationVerdict(StrEnum):
    """Verdict after a revalidation plan ran; ``unknown`` is never green (gate G7)."""

    GREEN = "green"
    RED = "red"
    UNKNOWN = "unknown"


#: Data model enum name -> enumeration class, in data model order.
ENUMS: Final[MappingProxyType[str, type[StrEnum]]] = MappingProxyType(
    {
        "review": Review,
        "reviewer_independence": ReviewerIndependence,
        "relation": Relation,
        "condition_kind": ConditionKind,
        "check": Check,
        "match": Match,
        "evidence_kind": EvidenceKind,
        "outcome": Outcome,
        "applicability": Applicability,
        "support": Support,
        "trust": Trust,
        "lifecycle": Lifecycle,
        "bibliographic_check": BibliographicCheck,
        "lineage_scope": LineageScope,
        "estimate_kind": EstimateKind,
        "impact": Impact,
        "extraction": Extraction,
        "note_kind": NoteKind,
        "basis": Basis,
        "standing": Standing,
        "bundle_scope": BundleScope,
        "bundle_role": BundleRole,
        "assessment": Assessment,
        "workflow_step": WorkflowStep,
        "plan_status": PlanStatus,
        "privacy_profile": PrivacyProfile,
        "conformance": Conformance,
        "certificate_status": CertificateStatus,
        "change_kind": ChangeKind,
        "dependency_node": DependencyNode,
        "plan_strategy": PlanStrategy,
        "revalidation_verdict": RevalidationVerdict,
    }
)
