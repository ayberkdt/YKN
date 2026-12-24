"""``Claim``, ``Evidence`` and ``EvidenceEvent`` records and their validators (ROADMAP P3.1).

Formats: ``schemas/claim.schema.json``, ``schemas/evidence.schema.json`` and
``schemas/evidence_event.schema.json``. The base install has no dependencies,
so the runtime validators are written by hand (architecture/01_repository.md);
``tests/unit/test_evidence_records.py`` runs them and ``jsonschema`` over the
same example set and requires the same verdict.

``*_schema_problems`` accept and reject exactly what the schemas do on the
tested example set, except in these documented places, where they are
stricter:

* patterns are applied with :func:`re.fullmatch` (``jsonschema`` uses
  ``re.search``, where ``$`` accepts a trailing newline);
* integers must be JSON integers: ``1.0`` is refused although JSON Schema
  counts it as an integer, because hashed records carry no floats (ADR-0004);
* ``date-time`` values are checked (RFC 3339 with a time zone); ``jsonschema``
  checks formats only when an optional package is installed.

``*_cross_problems`` add what the schemas cannot express:

* ``evidence_id`` and ``event_id`` are derived from the content
  (architecture/03_data_model.md): the record's id must be the first 16
  hexadecimal digits of the SHA-256 of the canonical bytes of every other field,
  the optional ``attestation`` block included (its code covers every field but
  ``evidence_id`` and itself, :mod:`ykn.evidence.attestation`);
* a ``pass``, ``fail`` or ``inconclusive`` record names its artifact file:
  ``artifact_uri`` is a project-relative POSIX path that stays inside the
  project, and it comes with ``artifact_digest`` (a digest without a file to
  check it against proves nothing);
* interval bounds are ordered and a ``version_range`` is not empty;
* a claim about a method names the method of its ``claim_id``; its
  requirement nests at most :data:`ykn.evidence.support.MAX_DEPTH` levels and
  its condition ids are unique;
* a ``created`` event carries the record it creates under the same
  ``evidence_id``; a ``superseded`` event names a different replacement.

Every problem carries a diagnostic code: ``SE1001`` for a schema problem, and
``SE4008`` for a unit outside the unit grammar (the "invalid unit" case of
provenance/04_evidence.md), so that the audit can report it as its own
diagnostic.

The records never carry a ``verified`` field or ``support``: support is
derived at query time (SSS-PRV-005).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Final

from ykn._core.canonical import canonical_bytes, evidence_id
from ykn._core.enums import EvidenceKind, Outcome, Trust
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn._core.identifiers import misfit
from ykn.evidence.scope import (
    DECIMAL_PATTERN,
    MAX_DIMENSIONS,
    MAX_LISTED,
    MAX_NAME,
    UNIT_PATTERN,
    VERSION_PATTERN,
    number,
    parse_version,
    plain,
)
from ykn.evidence.support import MAX_DEPTH

__all__ = [
    "ATTESTATION_FIELDS",
    "ATTESTATION_SCHEME",
    "CASE_KINDS",
    "CLAIM_FIELDS",
    "CLAIM_REQUIRED",
    "EVENT_ACTIONS",
    "EVENT_FIELDS",
    "EVIDENCE_FIELDS",
    "EVIDENCE_REQUIRED",
    "ORACLE_KINDS",
    "POINT_KINDS",
    "RAN",
    "SCHEMA_VERSION",
    "SUBJECT_KINDS",
    "TESTED_KINDS",
    "Claim",
    "Evidence",
    "EvidenceEvent",
    "Oracle",
    "RecordProblem",
    "claim_cross_problems",
    "claim_schema_problems",
    "content_id",
    "event_cross_problems",
    "event_schema_problems",
    "evidence_cross_problems",
    "evidence_schema_problems",
    "names_no_case",
    "ranged_dimensions",
    "untested_ranges",
    "validate_claim",
    "validate_event",
    "validate_evidence",
]

#: The ``schema_version`` const of the three schemas.
SCHEMA_VERSION: Final = "1.0"

#: ``oracle.kind`` values (``schemas/evidence.schema.json``, ``$defs/oracle_kind``).
ORACLE_KINDS: Final = (
    "hand_derivation",
    "symbolic_or_high_precision",
    "independent_implementation",
    "certified_bound",
    "experimental",
    "formal_proof",
    "human_review",
    "exact_solution",
    "manufactured_solution",
    "manufactured_universe",
    "none",
)
#: ``action`` values of an evidence event.
EVENT_ACTIONS: Final = ("created", "superseded", "revoked", "disputed")
#: ``subject.kind`` values of a claim.
SUBJECT_KINDS: Final = ("method", "implementation", "output")
#: Outcomes of a check that actually ran; the schema requires revision, digest,
#: producer and time for them.
RAN: Final = frozenset({"pass", "fail", "inconclusive"})
#: Kinds whose record covers only the values it ran: their scope never holds a range
#: (``interval`` or ``quantity``), because tested points do not cover an interval
#: (provenance/04_evidence.md, SSS-PRV-006). The schema enforces it (``allOf``).
POINT_KINDS: Final = frozenset({"code_test", "benchmark"})
#: Every kind that runs the method at chosen values. An ``independent_numerical_test`` that
#: states a range is still read, because logs hold such records, but no new one is made and
#: a passing one is not counted (``SE4023``, ADR-0033).
TESTED_KINDS: Final = POINT_KINDS | {"independent_numerical_test"}
#: Kinds whose record is about the cases it names. The others are about the statement itself:
#: a proof, a derivation, a review.
CASE_KINDS: Final = TESTED_KINDS | {
    "convergence_study",
    "experimental_validation",
    "certified_numeric_bound",
}
_RANGES: Final = frozenset({"interval", "quantity"})

EVIDENCE_REQUIRED: Final = (
    "schema_version",
    "evidence_id",
    "claim_id",
    "kind",
    "outcome",
    "subject_revision",
    "scope",
    "oracle",
    "artifact_uri",
    "artifact_digest",
    "trust",
    "producer",
    "reviewer",
    "executed_at",
)
EVIDENCE_FIELDS: Final = (*EVIDENCE_REQUIRED, "limitations", "attestation")
#: Fields of an ``attestation`` block (``schemas/evidence.schema.json``).
ATTESTATION_FIELDS: Final = ("scheme", "key_id", "mac")
#: The only attestation scheme.
ATTESTATION_SCHEME: Final = "hmac-sha256"
CLAIM_REQUIRED: Final = (
    "schema_version",
    "claim_id",
    "subject",
    "proposition",
    "scope",
    "requirement",
)
CLAIM_FIELDS: Final = (
    *CLAIM_REQUIRED[:4],
    "conditions",
    "scope",
    "intended_use",
    "criterion",
    "tolerance",
    "requirement",
    "oracle",
    "limitations",
)
EVENT_FIELDS: Final = (
    "schema_version",
    "event_id",
    "action",
    "evidence_id",
    "evidence",
    "replaced_by",
    "reason",
    "source",
    "recorded_at",
)

_CLAIM_ID: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+#[a-z][a-z0-9_]*$")
_EVIDENCE_ID: Final = re.compile(r"^EV-[0-9a-f]{16}$")
_EVENT_ID: Final = re.compile(r"^EE-[0-9a-f]{16}$")
_DIGEST: Final = re.compile(r"^sha256:[0-9a-f]{64}$")
_CONDITION: Final = re.compile(r"^[AC]\.[a-z][a-z0-9_]*$")
_VERSION: Final = re.compile(VERSION_PATTERN)
_UNIT: Final = re.compile(UNIT_PATTERN)
_DECIMAL: Final = re.compile(DECIMAL_PATTERN)
_DATE_TIME: Final = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?([Zz]|[+-][0-9]{2}:[0-9]{2})$"
)
_KINDS: Final = frozenset(k.value for k in EvidenceKind)
_OUTCOMES: Final = frozenset(o.value for o in Outcome)
_TRUSTS: Final = frozenset(t.value for t in Trust)
_CONSTRAINTS: Final = ("any", "set", "interval", "points", "version_range", "quantity")


@dataclass(frozen=True, slots=True)
class RecordProblem:
    """One reason a record is invalid: a JSONPath-like location, a message and a code."""

    path: str
    message: str
    code: str = "SE1001"

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


# --- primitive checks (JSON Schema semantics, see the module docstring) -------------


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _string(
    out: list[RecordProblem],
    path: str,
    value: object,
    *,
    min_len: int = 0,
    max_len: int | None = None,
    pattern: re.Pattern[str] | None = None,
    nullable: bool = False,
    code: str = "SE1001",
) -> None:
    if value is None and nullable:
        return
    if not isinstance(value, str):
        out.append(RecordProblem(path, "expected a string" + (" or null" if nullable else "")))
        return
    if len(value) < min_len:
        out.append(RecordProblem(path, f"shorter than {min_len} character(s)"))
    if max_len is not None and len(value) > max_len:
        out.append(RecordProblem(path, f"longer than {max_len} characters", code))
    if pattern is not None and pattern.fullmatch(value) is None:
        out.append(RecordProblem(path, misfit(value, pattern.pattern), code))


def _date_time(out: list[RecordProblem], path: str, value: object) -> None:
    if value is None:
        return
    if not isinstance(value, str):
        out.append(RecordProblem(path, "expected a date-time string or null"))
        return
    if _DATE_TIME.fullmatch(value) is None:
        out.append(RecordProblem(path, "not an RFC 3339 date-time with a time zone"))
        return
    try:
        datetime.fromisoformat(value.replace("z", "Z").replace("t", "T"))
    except ValueError:
        out.append(RecordProblem(path, "not a valid calendar date-time"))


def _enum(out: list[RecordProblem], path: str, value: object, allowed: Sequence[str]) -> None:
    if not isinstance(value, str) or value not in allowed:
        out.append(RecordProblem(path, f"{value!r} is not one of {sorted(allowed)}"))


def _object(
    out: list[RecordProblem],
    path: str,
    value: object,
    required: Sequence[str],
    allowed: Sequence[str],
) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        out.append(RecordProblem(path, "expected an object"))
        return None
    for key in required:
        if key not in value:
            out.append(RecordProblem(path, f"missing required field {key!r}"))
    for key in sorted(value, key=str):
        if key not in allowed:
            out.append(RecordProblem(path, f"unexpected field {key!r}"))
    return value


def _array(
    out: list[RecordProblem], path: str, value: object, *, min_items: int = 0, max_items: int
) -> list[Any] | None:
    if not isinstance(value, list):
        out.append(RecordProblem(path, "expected an array"))
        return None
    if len(value) < min_items:
        out.append(RecordProblem(path, f"fewer than {min_items} item(s)"))
    if len(value) > max_items:
        out.append(RecordProblem(path, f"more than {max_items} items"))
    return value


# --- shared parts ---------------------------------------------------------------------


def _ends(out: list[RecordProblem], path: str, value: object) -> None:
    """The two ends of a range: JSON integers or decimal strings, because a record holds no
    float (ADR-0004, ADR-0042)."""
    items = _array(out, path, value, min_items=2, max_items=2)
    for i, item in enumerate(items or ()):
        if not (_is_int(item) or (isinstance(item, str) and _DECIMAL.fullmatch(item))):
            why = "expected an integer or a decimal string such as '0.5' (SE-CJ1)"
            out.append(RecordProblem(f"{path}[{i}]", why))


def _scalars(out: list[RecordProblem], path: str, value: object, max_items: int) -> None:
    items = _array(out, path, value, min_items=1, max_items=max_items)
    for i, item in enumerate(items or ()):
        if not (isinstance(item, str) or _is_int(item)):
            why = "expected text, an integer or a decimal string such as '0.5'"
            out.append(RecordProblem(f"{path}[{i}]", why))


def _constraint(out: list[RecordProblem], path: str, value: object) -> None:
    obj = _object(out, path, value, (), _CONSTRAINTS)
    if obj is None:
        return
    if len(obj) != 1:
        out.append(RecordProblem(path, "a constraint has exactly one kind"))
    for key in obj:
        item = obj[key]
        where = f"{path}.{key}"
        if key == "any":
            if item is not True:
                out.append(RecordProblem(where, "expected true"))
        elif key in MAX_LISTED:
            _scalars(out, where, item, MAX_LISTED[key])
        elif key == "interval":
            _ends(out, where, item)
        elif key == "version_range":
            items = _array(out, where, item, min_items=2, max_items=2)
            if items is not None and len(items) >= 1:
                _string(out, f"{where}[0]", items[0], max_len=100, pattern=_VERSION)
            if items is not None and len(items) >= 2:
                _string(out, f"{where}[1]", items[1], max_len=100, pattern=_VERSION, nullable=True)
        elif key == "quantity":
            quantity = _object(out, where, item, ("interval", "unit"), ("interval", "unit"))
            if quantity is not None:
                if "interval" in quantity:
                    _ends(out, f"{where}.interval", quantity["interval"])
                if "unit" in quantity:
                    _string(
                        out,
                        f"{where}.unit",
                        quantity["unit"],
                        max_len=40,
                        pattern=_UNIT,
                        code="SE4008",
                    )


def _scope(out: list[RecordProblem], path: str, value: object) -> None:
    if not isinstance(value, dict):
        out.append(RecordProblem(path, "expected an object"))
        return
    if len(value) > MAX_DIMENSIONS:
        out.append(RecordProblem(path, f"more than {MAX_DIMENSIONS} dimensions"))
    for name in sorted(value, key=str):
        if not isinstance(name, str) or not 1 <= len(name) <= MAX_NAME:
            why = f"dimension name {name!r} is not 1 to {MAX_NAME} characters"
            out.append(RecordProblem(path, why))
            continue
        _constraint(out, f"{path}.{name}", value[name])


def _exact(scope: object) -> object:
    """A scope with its floats written as decimal strings; anything else as it is."""
    return plain(scope) if isinstance(scope, dict) else scope


def _scope_order(out: list[RecordProblem], path: str, scope: object) -> None:
    """Ordered bounds and nonempty version ranges (beyond the schema)."""
    if not isinstance(scope, dict):
        return
    for name, constraint in scope.items():
        if not isinstance(constraint, dict) or len(constraint) != 1:
            continue
        ((kind, value),) = constraint.items()
        where = f"{path}.{name}.{kind}"
        pair = value.get("interval") if kind == "quantity" and isinstance(value, dict) else value
        if kind in ("interval", "quantity") and isinstance(pair, list) and len(pair) == 2:
            low, high = number(pair[0]), number(pair[1])
            if low is not None and high is not None and low > high:
                out.append(RecordProblem(where, "interval bounds are not ordered"))
        if kind == "version_range" and isinstance(value, list) and len(value) == 2:
            first, last = parse_version(value[0]), parse_version(value[1])
            if first is not None and last is not None and not first < last:
                out.append(RecordProblem(where, "the version range is empty"))


def ranged_dimensions(scope: object) -> list[str]:
    """The dimensions of ``scope`` constrained by a range (``interval`` or ``quantity``)."""
    if not isinstance(scope, Mapping):
        return []
    return sorted(
        str(name)
        for name, constraint in scope.items()
        if isinstance(constraint, Mapping) and _RANGES & set(constraint)
    )


def names_no_case(kind: object, scope: object, target: object) -> bool:
    """Whether neither a record of cases nor the claim it is for says which cases are meant.

    Two empty scopes contradict each other nowhere, so
    :func:`ykn.evidence.scope.contains` answers ``"true"`` for them. That is no coverage: where
    the test ran and where the claim is meant to hold are both unknown (ADR-0041).
    """
    return kind in CASE_KINDS and not scope and not target


def untested_ranges(kind: object, scope: object, path: str = "$.scope") -> list[RecordProblem]:
    """What a record of a tested kind states that no test can have run (SSS-PRV-006)."""
    if kind not in TESTED_KINDS:
        return []
    record = f"{'an' if str(kind).startswith('i') else 'a'} {kind} record"
    return [
        RecordProblem(
            f"{path}.{name}",
            f"{record} covers the values it ran, not a range: "
            "write points or set, not interval or quantity",
        )
        for name in ranged_dimensions(scope)
    ]


def _point_scope(out: list[RecordProblem], path: str, kind: object, scope: object) -> None:
    """A ``code_test`` or ``benchmark`` record states tested points, never a range."""
    if kind in POINT_KINDS:
        out.extend(untested_ranges(kind, scope, path))


def _requirement(out: list[RecordProblem], path: str, item: object, depth: int) -> None:
    if depth > MAX_DEPTH:
        out.append(RecordProblem(path, f"requirements nest deeper than {MAX_DEPTH} levels"))
        return
    if (
        not isinstance(item, dict)
        or len(item) != 1
        or not set(item) <= {"kind", "all_of", "any_of"}
    ):
        out.append(RecordProblem(path, "a requirement is exactly one of kind, all_of or any_of"))
        return
    ((key, value),) = item.items()
    if key == "kind":
        _enum(out, f"{path}.kind", value, sorted(_KINDS))
        return
    items = _array(out, f"{path}.{key}", value, min_items=1, max_items=16)
    for i, sub in enumerate(items or ()):
        _requirement(out, f"{path}.{key}[{i}]", sub, depth + 1)


def content_id(prefix: str, record: Mapping[str, Any], id_field: str) -> str:
    """``prefix`` and the first 16 hex digits of the SHA-256 of the canonical bytes of

    every field of ``record`` except ``id_field`` (the same record, the same id).
    """
    body = {key: value for key, value in record.items() if key != id_field}
    return prefix + hashlib.sha256(canonical_bytes(body)).hexdigest()[:16]


def _same_id(out: list[RecordProblem], path: str, record: Mapping[str, Any], prefix: str) -> None:
    field_name = "evidence_id" if prefix == "EV-" else "event_id"
    recorded = record.get(field_name)
    if not isinstance(recorded, str):
        return
    try:
        expected = (
            evidence_id(record) if prefix == "EV-" else content_id(prefix, record, field_name)
        )
    except (TypeError, ValueError) as exc:
        out.append(RecordProblem(path, f"not hashable under SE-CJ1: {exc}"))
        return
    if recorded != expected:
        out.append(
            RecordProblem(
                f"{path}.{field_name}",
                f"{recorded} is not derived from the content (expected {expected})",
            )
        )


# --- Evidence ---------------------------------------------------------------------------


def evidence_schema_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """Every way ``document`` fails ``schemas/evidence.schema.json`` (module notes)."""
    out: list[RecordProblem] = []
    doc = _object(out, path, document, EVIDENCE_REQUIRED, EVIDENCE_FIELDS)
    if doc is None:
        return out
    if "schema_version" in doc and doc["schema_version"] != SCHEMA_VERSION:
        out.append(RecordProblem(f"{path}.schema_version", f"expected {SCHEMA_VERSION!r}"))
    if "evidence_id" in doc:
        _string(out, f"{path}.evidence_id", doc["evidence_id"], pattern=_EVIDENCE_ID)
    if "claim_id" in doc:
        _string(out, f"{path}.claim_id", doc["claim_id"], max_len=200, pattern=_CLAIM_ID)
    if "kind" in doc:
        _enum(out, f"{path}.kind", doc["kind"], sorted(_KINDS))
    if "outcome" in doc:
        _enum(out, f"{path}.outcome", doc["outcome"], sorted(_OUTCOMES))
    for key in ("subject_revision", "artifact_digest"):
        if key in doc:
            _string(out, f"{path}.{key}", doc[key], pattern=_DIGEST, nullable=True)
    if "scope" in doc:
        _scope(out, f"{path}.scope", doc["scope"])
        _point_scope(out, f"{path}.scope", doc.get("kind"), doc["scope"])
    if "oracle" in doc:
        oracle = _object(
            out,
            f"{path}.oracle",
            doc["oracle"],
            ("kind", "revision"),
            ("kind", "revision", "shared_dependencies"),
        )
        if oracle is not None:
            if "kind" in oracle:
                _enum(out, f"{path}.oracle.kind", oracle["kind"], ORACLE_KINDS)
            if "revision" in oracle:
                _string(
                    out, f"{path}.oracle.revision", oracle["revision"], max_len=200, nullable=True
                )
            if "shared_dependencies" in oracle:
                items = _array(
                    out,
                    f"{path}.oracle.shared_dependencies",
                    oracle["shared_dependencies"],
                    max_items=32,
                )
                for i, item in enumerate(items or ()):
                    _string(out, f"{path}.oracle.shared_dependencies[{i}]", item, max_len=120)
    if "artifact_uri" in doc:
        _string(out, f"{path}.artifact_uri", doc["artifact_uri"], max_len=500, nullable=True)
    if "trust" in doc:
        _enum(out, f"{path}.trust", doc["trust"], sorted(_TRUSTS))
    for key in ("producer", "reviewer"):
        if key in doc:
            _string(out, f"{path}.{key}", doc[key], max_len=120, nullable=True)
    if "executed_at" in doc:
        _date_time(out, f"{path}.executed_at", doc["executed_at"])
    if "limitations" in doc:
        items = _array(out, f"{path}.limitations", doc["limitations"], max_items=32)
        for i, item in enumerate(items or ()):
            _string(out, f"{path}.limitations[{i}]", item, max_len=500)
    if "attestation" in doc:
        block = _object(
            out, f"{path}.attestation", doc["attestation"], ATTESTATION_FIELDS, ATTESTATION_FIELDS
        )
        if block is not None:
            if "scheme" in block and block["scheme"] != ATTESTATION_SCHEME:
                out.append(
                    RecordProblem(f"{path}.attestation.scheme", f"expected {ATTESTATION_SCHEME!r}")
                )
            if "key_id" in block:
                _string(
                    out, f"{path}.attestation.key_id", block["key_id"], max_len=120, nullable=True
                )
            if "mac" in block:
                _string(out, f"{path}.attestation.mac", block["mac"], pattern=_DIGEST)
        if "trust" in doc and doc["trust"] != "ci_attested":
            out.append(
                RecordProblem(f"{path}.attestation", "only a ci_attested record is attested")
            )
    # The conditional blocks (allOf) of the schema.
    if doc.get("outcome") in RAN:
        for key in ("subject_revision", "artifact_digest", "producer", "executed_at"):
            if key in doc and doc[key] is None:
                out.append(
                    RecordProblem(f"{path}.{key}", f"required for outcome {doc['outcome']!r}")
                )
    if (
        doc.get("trust") == "independently_reviewed"
        and "reviewer" in doc
        and doc["reviewer"] is None
    ):
        out.append(RecordProblem(f"{path}.reviewer", "required for independently_reviewed"))
    return out


def _artifact_path_problem(uri: str) -> str | None:
    if not uri or uri != uri.strip() or "\\" in uri or "\x00" in uri or ":" in uri:
        return "not a project-relative POSIX path"
    pure = PurePosixPath(uri)
    if pure.is_absolute() or ".." in pure.parts or uri.startswith("~"):
        return "must stay inside the project"
    return None


def evidence_cross_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """The rules of an evidence record that the schema cannot express (module notes)."""
    if not isinstance(document, dict):
        return []
    out: list[RecordProblem] = []
    _same_id(out, path, document, "EV-")
    uri, digest = document.get("artifact_uri"), document.get("artifact_digest")
    if document.get("outcome") in RAN and uri is None:
        out.append(
            RecordProblem(
                f"{path}.artifact_uri",
                f"a {document['outcome']!r} record names its artifact file",
            )
        )
    if (uri is None) != (digest is None):
        out.append(
            RecordProblem(f"{path}.artifact_uri", "artifact_uri and artifact_digest go together")
        )
    if isinstance(uri, str):
        problem = _artifact_path_problem(uri)
        if problem is not None:
            out.append(RecordProblem(f"{path}.artifact_uri", problem))
    _scope_order(out, f"{path}.scope", document.get("scope"))
    return out


def validate_evidence(document: object) -> list[RecordProblem]:
    """Schema and cross-field problems of an evidence record; empty when it is valid."""
    return evidence_schema_problems(document) + evidence_cross_problems(document)


# --- Claim ------------------------------------------------------------------------------


def claim_schema_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """Every way ``document`` fails ``schemas/claim.schema.json`` (module notes)."""
    out: list[RecordProblem] = []
    doc = _object(out, path, document, CLAIM_REQUIRED, CLAIM_FIELDS)
    if doc is None:
        return out
    if "schema_version" in doc and doc["schema_version"] != SCHEMA_VERSION:
        out.append(RecordProblem(f"{path}.schema_version", f"expected {SCHEMA_VERSION!r}"))
    if "claim_id" in doc:
        _string(out, f"{path}.claim_id", doc["claim_id"], max_len=200, pattern=_CLAIM_ID)
    if "subject" in doc:
        subject = _object(out, f"{path}.subject", doc["subject"], ("kind", "id"), ("kind", "id"))
        if subject is not None:
            if "kind" in subject:
                _enum(out, f"{path}.subject.kind", subject["kind"], SUBJECT_KINDS)
            if "id" in subject:
                _string(out, f"{path}.subject.id", subject["id"], min_len=1, max_len=300)
    if "proposition" in doc:
        _string(out, f"{path}.proposition", doc["proposition"], min_len=1, max_len=1000)
    if "conditions" in doc:
        items = _array(out, f"{path}.conditions", doc["conditions"], max_items=64)
        for i, item in enumerate(items or ()):
            _string(out, f"{path}.conditions[{i}]", item, max_len=80, pattern=_CONDITION)
    if "scope" in doc:
        # the author of a claim writes 0.5; what is kept is "0.5" (ADR-0042)
        _scope(out, f"{path}.scope", _exact(doc["scope"]))
    for key, limit in (("intended_use", 500), ("criterion", 500), ("tolerance", 100)):
        if key in doc:
            _string(out, f"{path}.{key}", doc[key], max_len=limit, nullable=True)
    if "requirement" in doc:
        _requirement(out, f"{path}.requirement", doc["requirement"], 1)
    if "oracle" in doc and doc["oracle"] is not None:
        oracle = _object(
            out, f"{path}.oracle", doc["oracle"], ("kind", "revision"), ("kind", "revision")
        )
        if oracle is not None:
            if "kind" in oracle:
                _enum(out, f"{path}.oracle.kind", oracle["kind"], ORACLE_KINDS)
            if "revision" in oracle:
                _string(
                    out, f"{path}.oracle.revision", oracle["revision"], max_len=200, nullable=True
                )
    if "limitations" in doc:
        items = _array(out, f"{path}.limitations", doc["limitations"], max_items=32)
        for i, item in enumerate(items or ()):
            _string(out, f"{path}.limitations[{i}]", item, min_len=1, max_len=500)
    return out


def claim_cross_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """The rules of a claim that the schema cannot express (module notes)."""
    if not isinstance(document, dict):
        return []
    out: list[RecordProblem] = []
    claim_id, subject = document.get("claim_id"), document.get("subject")
    if (
        isinstance(claim_id, str)
        and "#" in claim_id
        and isinstance(subject, dict)
        and subject.get("kind") == "method"
        and isinstance(subject.get("id"), str)
        and subject["id"] != claim_id.partition("#")[0]
    ):
        out.append(
            RecordProblem(
                f"{path}.subject.id",
                f"a claim about a method names the method of its claim_id "
                f"({claim_id.partition('#')[0]!r})",
            )
        )
    conditions = document.get("conditions")
    if isinstance(conditions, list):
        seen: set[object] = set()
        for i, item in enumerate(conditions):
            if isinstance(item, str) and item in seen:
                out.append(RecordProblem(f"{path}.conditions[{i}]", f"duplicate {item!r}"))
            if isinstance(item, str):
                seen.add(item)
    _scope_order(out, f"{path}.scope", _exact(document.get("scope")))
    return out


def validate_claim(document: object) -> list[RecordProblem]:
    """Schema and cross-field problems of a claim; empty when it is valid."""
    return claim_schema_problems(document) + claim_cross_problems(document)


# --- EvidenceEvent ----------------------------------------------------------------------


def event_schema_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """Every way ``document`` fails ``schemas/evidence_event.schema.json`` (module notes)."""
    out: list[RecordProblem] = []
    doc = _object(out, path, document, EVENT_FIELDS, EVENT_FIELDS)
    if doc is None:
        return out
    if "schema_version" in doc and doc["schema_version"] != SCHEMA_VERSION:
        out.append(RecordProblem(f"{path}.schema_version", f"expected {SCHEMA_VERSION!r}"))
    if "event_id" in doc:
        _string(out, f"{path}.event_id", doc["event_id"], pattern=_EVENT_ID)
    if "action" in doc:
        _enum(out, f"{path}.action", doc["action"], EVENT_ACTIONS)
    if "evidence_id" in doc:
        _string(out, f"{path}.evidence_id", doc["evidence_id"], pattern=_EVIDENCE_ID)
    if "evidence" in doc and doc["evidence"] is not None:
        out.extend(evidence_schema_problems(doc["evidence"], f"{path}.evidence"))
    if "replaced_by" in doc:
        _string(out, f"{path}.replaced_by", doc["replaced_by"], pattern=_EVIDENCE_ID, nullable=True)
    if "reason" in doc:
        _string(out, f"{path}.reason", doc["reason"], min_len=1, max_len=500)
    if "source" in doc:
        _string(out, f"{path}.source", doc["source"], min_len=1, max_len=200)
    if "recorded_at" in doc:
        _date_time(out, f"{path}.recorded_at", doc["recorded_at"])
    action = doc.get("action")
    if action == "created" or action not in EVENT_ACTIONS:
        if "evidence" in doc and not isinstance(doc["evidence"], dict):
            out.append(RecordProblem(f"{path}.evidence", "a created event carries the record"))
        if action == "created" and doc.get("replaced_by") is not None:
            out.append(RecordProblem(f"{path}.replaced_by", "expected null"))
    elif doc.get("evidence") is not None:
        out.append(RecordProblem(f"{path}.evidence", f"expected null for {action!r}"))
    if action == "superseded" or action not in EVENT_ACTIONS:
        if "replaced_by" in doc and not isinstance(doc["replaced_by"], str):
            out.append(
                RecordProblem(f"{path}.replaced_by", "a superseded event names the replacement")
            )
    elif action != "created" and doc.get("replaced_by") is not None:
        out.append(RecordProblem(f"{path}.replaced_by", f"expected null for {action!r}"))
    return out


def event_cross_problems(document: object, path: str = "$") -> list[RecordProblem]:
    """The rules of an event that the schema cannot express (module notes)."""
    if not isinstance(document, dict):
        return []
    out: list[RecordProblem] = []
    _same_id(out, path, document, "EE-")
    record = document.get("evidence")
    if isinstance(record, dict):
        out.extend(evidence_cross_problems(record, f"{path}.evidence"))
        if record.get("evidence_id") != document.get("evidence_id"):
            out.append(
                RecordProblem(f"{path}.evidence_id", "differs from the evidence_id of the record")
            )
    if (
        document.get("action") == "superseded"
        and document.get("replaced_by") is not None
        and document.get("replaced_by") == document.get("evidence_id")
    ):
        out.append(RecordProblem(f"{path}.replaced_by", "a record cannot replace itself"))
    return out


def validate_event(document: object) -> list[RecordProblem]:
    """Schema and cross-field problems of an evidence event; empty when it is valid."""
    return event_schema_problems(document) + event_cross_problems(document)


# --- immutable records --------------------------------------------------------------------


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list | tuple):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def _raise(kind: str, problems: list[RecordProblem]) -> None:
    if problems:
        shown = "; ".join(str(p) for p in problems[:5]) + (" ..." if len(problems) > 5 else "")
        if any(p.code == "SE4008" for p in problems):
            raise EvidenceMismatch(f"invalid {kind}: {shown}", code="SE4008")
        raise SchemaError(f"invalid {kind}: {shown}")


@dataclass(frozen=True, slots=True)
class Oracle:
    """The oracle of a check: kind, revision and dependencies shared with the tested code."""

    kind: str
    revision: str | None
    shared_dependencies: tuple[str, ...] | None = None  # None: the field is absent

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "revision": self.revision}
        if self.shared_dependencies is not None:
            out["shared_dependencies"] = list(self.shared_dependencies)
        return out


@dataclass(frozen=True, slots=True)
class Evidence:
    """One check's result (``schemas/evidence.schema.json``); immutable.

    Build one with :meth:`create` (which derives ``evidence_id``) or read one
    with :meth:`from_dict` (which validates and raises :class:`SchemaError`).
    """

    evidence_id: str
    claim_id: str
    kind: str
    outcome: str
    subject_revision: str | None
    scope: Mapping[str, Any]
    oracle: Oracle
    artifact_uri: str | None
    artifact_digest: str | None
    trust: str
    producer: str | None
    reviewer: str | None
    executed_at: str | None
    limitations: tuple[str, ...] | None = None  # None: the field is absent
    attestation: Mapping[str, Any] | None = None  # None: the field is absent

    @classmethod
    def from_dict(cls, document: object) -> Evidence:
        problems = validate_evidence(document)
        _raise("evidence record", problems)
        assert isinstance(document, dict)
        oracle = document["oracle"]
        return cls(
            evidence_id=document["evidence_id"],
            claim_id=document["claim_id"],
            kind=document["kind"],
            outcome=document["outcome"],
            subject_revision=document["subject_revision"],
            scope=_freeze(document["scope"]),
            oracle=Oracle(
                oracle["kind"],
                oracle["revision"],
                None
                if "shared_dependencies" not in oracle
                else tuple(oracle["shared_dependencies"]),
            ),
            artifact_uri=document["artifact_uri"],
            artifact_digest=document["artifact_digest"],
            trust=document["trust"],
            producer=document["producer"],
            reviewer=document["reviewer"],
            executed_at=document["executed_at"],
            limitations=None if "limitations" not in document else tuple(document["limitations"]),
            attestation=None if "attestation" not in document else _freeze(document["attestation"]),
        )

    @classmethod
    def create(cls, **fields: Any) -> Evidence:
        """Validate ``fields`` (every field but ``evidence_id`` and ``schema_version``)

        and return the record with its content-derived ``evidence_id``.
        """
        body: dict[str, Any] = {"schema_version": SCHEMA_VERSION, **fields}
        oracle = body.get("oracle")
        if isinstance(oracle, Oracle):
            body["oracle"] = oracle.to_dict()
        body = _thaw(body)
        try:
            body["evidence_id"] = evidence_id(body)
        except (TypeError, ValueError) as exc:
            raise SchemaError(
                f"invalid evidence record: not hashable under SE-CJ1: {exc}"
            ) from None
        return cls.from_dict(body)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "evidence_id": self.evidence_id,
            "claim_id": self.claim_id,
            "kind": self.kind,
            "outcome": self.outcome,
            "subject_revision": self.subject_revision,
            "scope": _thaw(self.scope),
            "oracle": self.oracle.to_dict(),
            "artifact_uri": self.artifact_uri,
            "artifact_digest": self.artifact_digest,
            "trust": self.trust,
            "producer": self.producer,
            "reviewer": self.reviewer,
            "executed_at": self.executed_at,
        }
        if self.limitations is not None:
            out["limitations"] = list(self.limitations)
        if self.attestation is not None:
            out["attestation"] = _thaw(self.attestation)
        return out


@dataclass(frozen=True, slots=True)
class Claim:
    """A proposition, its target scope and its requirement (``schemas/claim.schema.json``)."""

    claim_id: str
    subject_kind: str
    subject_id: str
    proposition: str
    scope: Mapping[str, Any]
    requirement: Mapping[str, Any]
    conditions: tuple[str, ...] = ()
    intended_use: str | None = None
    criterion: str | None = None
    tolerance: str | None = None
    oracle: Oracle | None = None
    limitations: tuple[str, ...] = ()

    @property
    def method_id(self) -> str:
        return self.claim_id.partition("#")[0]

    @classmethod
    def from_dict(cls, document: object) -> Claim:
        problems = validate_claim(document)
        _raise("claim", problems)
        assert isinstance(document, dict)
        oracle = document.get("oracle")
        return cls(
            claim_id=document["claim_id"],
            subject_kind=document["subject"]["kind"],
            subject_id=document["subject"]["id"],
            proposition=document["proposition"],
            scope=_freeze(plain(document["scope"])),
            requirement=_freeze(document["requirement"]),
            conditions=tuple(document.get("conditions", ())),
            intended_use=document.get("intended_use"),
            criterion=document.get("criterion"),
            tolerance=document.get("tolerance"),
            oracle=None if oracle is None else Oracle(oracle["kind"], oracle["revision"]),
            limitations=tuple(document.get("limitations", ())),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "claim_id": self.claim_id,
            "subject": {"kind": self.subject_kind, "id": self.subject_id},
            "proposition": self.proposition,
            "scope": _thaw(self.scope),
            "requirement": _thaw(self.requirement),
        }
        if self.conditions:
            out["conditions"] = list(self.conditions)
        for key in ("intended_use", "criterion", "tolerance"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.oracle is not None:
            out["oracle"] = {"kind": self.oracle.kind, "revision": self.oracle.revision}
        if self.limitations:
            out["limitations"] = list(self.limitations)
        return out


@dataclass(frozen=True, slots=True)
class EvidenceEvent:
    """One step of an evidence record's life: created, superseded, revoked or disputed.

    The log of events is append-only; derived indexes are rebuilt from it
    (:mod:`ykn.evidence.store`).
    """

    event_id: str
    action: str
    evidence_id: str
    evidence: Evidence | None
    replaced_by: str | None
    reason: str
    source: str
    recorded_at: str | None

    @classmethod
    def from_dict(cls, document: object) -> EvidenceEvent:
        problems = validate_event(document)
        _raise("evidence event", problems)
        assert isinstance(document, dict)
        record = document["evidence"]
        return cls(
            event_id=document["event_id"],
            action=document["action"],
            evidence_id=document["evidence_id"],
            evidence=None if record is None else Evidence.from_dict(record),
            replaced_by=document["replaced_by"],
            reason=document["reason"],
            source=document["source"],
            recorded_at=document["recorded_at"],
        )

    @classmethod
    def create(
        cls,
        action: str,
        evidence_id: str,
        *,
        reason: str,
        source: str,
        evidence: Evidence | None = None,
        replaced_by: str | None = None,
        recorded_at: str | None = None,
    ) -> EvidenceEvent:
        """Validate the fields and return the event with its content-derived ``event_id``."""
        body: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "action": action,
            "evidence_id": evidence_id,
            "evidence": None if evidence is None else evidence.to_dict(),
            "replaced_by": replaced_by,
            "reason": reason,
            "source": source,
            "recorded_at": recorded_at,
        }
        try:
            body["event_id"] = content_id("EE-", body, "event_id")
        except (TypeError, ValueError) as exc:
            raise SchemaError(f"invalid evidence event: not hashable under SE-CJ1: {exc}") from None
        return cls.from_dict(body)

    @classmethod
    def created(
        cls, evidence: Evidence, *, reason: str, source: str, recorded_at: str | None = None
    ) -> EvidenceEvent:
        return cls.create(
            "created",
            evidence.evidence_id,
            reason=reason,
            source=source,
            evidence=evidence,
            recorded_at=recorded_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "event_id": self.event_id,
            "action": self.action,
            "evidence_id": self.evidence_id,
            "evidence": None if self.evidence is None else self.evidence.to_dict(),
            "replaced_by": self.replaced_by,
            "reason": self.reason,
            "source": self.source,
            "recorded_at": self.recorded_at,
        }
