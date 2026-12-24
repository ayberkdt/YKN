"""Error classes and diagnostic codes (architecture/02_sdk_design.md, 03_data_model.md).

Every error carries a diagnostic code of the grammar ``SE[1-6][0-9]{3}``. The
first digit names the family: 1 records, 2 citations, 3 scanning and catalog,
4 evidence, 5 tracing, 6 quantitative bounds. Each class accepts only codes of
its own family that appear in :data:`DIAGNOSTIC_CODES`.

Errors caused by user input also derive from :class:`ValueError`, so callers
that do not know this package can still catch them.
"""

from __future__ import annotations

import re
from functools import partial
from types import MappingProxyType
from typing import ClassVar, Final

DIAGNOSTIC_CODE_PATTERN: Final = r"^SE[1-6][0-9]{3}$"

#: The diagnostic code table of architecture/03_data_model.md, in English.
DIAGNOSTIC_CODES: Final = MappingProxyType(
    {
        "SE1001": "record does not conform to its schema",
        "SE1002": "duplicate JSON key or nonfinite number",
        "SE1003": "size, depth or path limit exceeded",
        "SE1004": "note store rule between notes broken (undeclared or unrecorded pin, "
        "duplicate revision, derived note resting on an attempt, cycle)",
        "SE2001": "undefined reference_id",
        "SE2002": "conflicting links for the same source and locator",
        "SE2003": "link without a locator under the release policy",
        "SE2004": "bibliographic record conflicts with the external record",
        "SE2005": "duplicate reference record: the same reference_id or alias defined "
        "more than once with identical content",
        "SE2006": "conflicting reference records: the same reference_id or alias with "
        "different content, or the same DOI, arXiv id or ISBN under different reference_ids",
        "SE2007": "citation link with review pending in a method of the release claim set "
        "under the release policy",
        "SE3001": "source file could not be parsed",
        "SE3002": "decorator argument is not a constant; not extracted",
        "SE3003": "unclassified public symbol",
        "SE3004": "source file exceeds the size limit",
        "SE3005": "duplicate method_id",
        "SE3006": "catalog digest does not match the working tree",
        "SE4001": "evidence file digest does not match the record",
        "SE4002": "required evidence is stale",
        "SE4003": "required evidence is out of scope",
        "SE4004": "claim is contradicted by an applicable fail",
        "SE4005": "required evidence is missing",
        "SE4006": "evidence oracle revision does not match the oracle the claim names",
        "SE4007": "required evidence was revoked",
        "SE4008": "invalid unit in a scope constraint",
        "SE4009": "unknown reviewer: not a configured independent reviewer, or the producer",
        "SE4010": "positive and negative evidence conflict (applicable fail or open dispute)",
        "SE4011": "work tree is not clean (or not known to be clean) under the release policy",
        "SE4012": "ci_attested record whose HMAC attestation does not verify with the "
        "auditor's key; counted as self_declared",
        "SE4013": "independently_reviewed record without a matching review document (missing, "
        "not by the record's reviewer, or about another claim, kind, outcome or revision); "
        "counted as self_declared",
        "SE4014": "a pass whose verification study does not show it: the recomputed order, "
        "grid convergence index or coverage is not verified, or the study does not fit the "
        "record's kind and oracle; not counted",
        "SE4015": "a record that needs a verification study (convergence_study, or a "
        "manufactured_universe oracle) has none in a pytest run artifact; not counted under "
        "release",
        "SE4016": "a pass whose verification study is conditional: its numbers pass, but an "
        "assumption they cannot show (independent samples or errors) is not stated; not "
        "counted under release",
        "SE4017": "a passing independent_numerical_test that does not state its independence: "
        "no oracle, or nothing said about what the oracle shares with the tested code; not "
        "counted under release",
        "SE4018": "the support of a claim rests on one dependency that the tested code and "
        "the oracle share: an error in it would show in no counted record",
        "SE4019": "the evidence log no longer has something a checkpoint or a run manifest "
        "lists, or a head its reader expects: it was deleted or changed",
        "SE4020": "the artifact of a failing run that no record names; it counts as a failing "
        "record",
        "SE4021": "a composition does not hold: a component is used where its claim was not "
        "shown, the promise does not follow, nothing meets a guarantee, or a claim is not "
        "supported",
        "SE4022": "a recorded doubt about a claim or a composition is open, or open again because "
        "the evidence that answered it no longer counts",
        "SE4023": "a passing independent_numerical_test that states a range: a test covers the "
        "values it ran; not counted",
        "SE4024": "a supported claim with a test that is marked for it and has no verdict on the "
        "current code (it was skipped, left out or never recorded), or a test file that no "
        "recorded run has collected whole as it is now",
        "SE4025": "a claim that does not say for which cases it holds, so no test can show it",
        "SE5001": "trace incomplete; lineage set reported as an upper bound, not a lower bound",
        "SE5002": "value handle belongs to another session",
        "SE6001": "certificate arithmetic or structure is invalid",
        "SE6002": "bound could not be computed (unbounded or unknown)",
        "SE6003": "unknown certificate schema version or checker version",
        "SE6004": "claimed bound is below the recomputed bound",
        "SE6005": "claimed bound rounded in the wrong direction",
        "SE6006": "binary floating-point number in a certificate",
        "SE6007": "negative local bound, input error or Lipschitz constant",
        "SE6008": "incomplete graph: dangling parent, input without a Lipschitz edge, "
        "node without a local bound, or bound without a node",
        "SE6009": "cycle in the certificate graph",
        "SE6010": "unit or norm mismatch",
        "SE6011": "local bound or constant without applicable evidence (missing, stale, "
        "out of scope, not passed, or a kind that cannot back a deterministic bound)",
        "SE6012": "domain or branch coverage not shown",
        "SE6013": "graph digest does not match the certificate graph",
        "SE6014": "estimate kind or combination rule not allowed in a deterministic certificate",
        "SE6015": "formal proof of the recurrence or of the checker not established",
        "SE6016": "error norm not known to satisfy the triangle inequality the recurrence needs",
    }
)

_CODE_RE: Final = re.compile(DIAGNOSTIC_CODE_PATTERN)


class YknError(Exception):
    """Base class of every error raised by this package.

    ``family`` is the first digit of the codes the class may carry and
    ``default_code`` the code used when none is given.
    """

    family: ClassVar[str] = ""
    default_code: ClassVar[str] = ""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        chosen = self.default_code if code is None else code
        if not isinstance(chosen, str) or _CODE_RE.fullmatch(chosen) is None:
            raise TypeError(f"invalid diagnostic code {chosen!r}")
        if chosen not in DIAGNOSTIC_CODES:
            raise TypeError(f"unknown diagnostic code {chosen!r}")
        if self.family and chosen[2] != self.family:
            raise TypeError(
                f"{type(self).__name__} carries SE{self.family}xxx codes, not {chosen!r}"
            )
        super().__init__(message)
        self.code: str = chosen
        self.message: str = message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"

    def __reduce__(self) -> tuple[partial[YknError], tuple[str]]:
        # Keep the code across pickling; the default reduction would drop it.
        return partial(type(self), code=self.code), (self.message,)


class SchemaError(YknError, ValueError):
    """A record is malformed (SE1xxx)."""

    family = "1"
    default_code = "SE1001"


class UnknownReference(YknError, ValueError):
    """A citation names a reference_id that is not defined (SE2001)."""

    family = "2"
    default_code = "SE2001"


class ConflictingLinks(YknError, ValueError):
    """Two citation links disagree for the same source and locator (SE2002)."""

    family = "2"
    default_code = "SE2002"


class UnsupportedDeclaration(YknError, ValueError):
    """A declaration cannot be extracted statically (SE3xxx, default SE3002)."""

    family = "3"
    default_code = "SE3002"


class DuplicateMethodId(YknError, ValueError):
    """The same method_id is declared twice (SE3005)."""

    family = "3"
    default_code = "SE3005"


class StaleCatalog(YknError):
    """The catalog digest does not match the working tree (SE3006)."""

    family = "3"
    default_code = "SE3006"


class EvidenceMismatch(YknError, ValueError):
    """An evidence file, revision or scope does not match (SE4xxx, default SE4001)."""

    family = "4"
    default_code = "SE4001"


class IncompleteTrace(YknError):
    """A trace is incomplete (SE5xxx, default SE5001)."""

    family = "5"
    default_code = "SE5001"


class InvalidCertificate(YknError, ValueError):
    """A quantitative certificate is invalid or uncomputable (SE6xxx, default SE6001)."""

    family = "6"
    default_code = "SE6001"
