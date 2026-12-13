"""Bound certificate format and its independent checker (experimental; ROADMAP P6.2).

Experimental: no stability promise (ROADMAP.md, section "Ilk surum ve ertelenenler").

A certificate states a worst-case error bound for a target node of a finite
computation graph (provenance/06_quantitative.md):

    B_v = eps_v + sum_{u in parents(v)} L_vu * B_u        (inputs: B_r = E_r)

and every precondition the bound rests on: the error norm and units, the
domain, the method revision of each operation, an evidence reference for each
local bound ``eps_v`` and Lipschitz constant ``L_vu``, the branch status of
each operation, the graph digest, the claimed bounds, the arithmetic mode and
the status of the two formal proofs (the recurrence and this checker).
``schemas/bound_certificate.schema.json`` is its JSON Schema.

Independence. This module re-verifies a certificate from its own content. It
does not import :mod:`ykn.experimental.bounds` (the producer); its number
parser, propagation, rounding test and scope containment are written here a
second time, and ``tests/unit/test_certificate.py`` asserts the import graph.
Arithmetic is exact (:class:`fractions.Fraction`); binary floats are rejected.

Verdicts (``certificate_status`` in the data model):

``rejected``
    The certificate is malformed or wrong: a schema violation, an unknown
    version, a float, a negative value, an incomplete or cyclic graph, a unit
    or norm mismatch, a digest mismatch, a claimed bound below the recomputed
    one or rounded the wrong way, or a non-deterministic estimate kind.
``unknown``
    A precondition could not be decided: a local value is unknown or
    unbounded, a computed bound overflows the checker limit, a branch is
    uncertain or may be crossed, the coverage of the domain by the cited
    evidence cannot be decided (different units, incomparable constraints,
    unknown revision), or the error norm is not one the checker knows to
    satisfy the triangle inequality (:data:`TRIANGLE_NORMS`, ``SE6016``).
    Never ``certified``.
``heuristic``
    The arithmetic and structure are re-checked, but some backing is missing:
    a local value or input error has no applicable evidence (missing, stale,
    out of scope, not passed, or an empirical kind), or a formal proof is not
    established.
``certified``
    Every check passed and the certificate cites, for both the recurrence and
    the checker, a passing ``formal_proof`` record whose revision is the
    digest of the checked-in Lean proof (:data:`PROOF_REVISIONS`) and whose
    scope covers the domain. No Lean proof of the checker is checked in, so
    with the shipped digests no certificate is ``certified``; the
    correspondence between the Lean model and Python remains open too.

Preconditions the certificate states without backing (an input error without
evidence, an operation declared branch-free, ``D_v`` a product set or convex
for an operation with several parents) are listed as ``assumed``; they do not
block ``certified``.

What the checker does not do: it does not establish H2-H4 (the evidence
entries do), it does not compare the embedded evidence summaries with an
evidence log, and it does not run Lean. Each of these is listed in the
report's ``limitations``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn._core.enums import CertificateStatus, EvidenceKind, Outcome
from ykn._core.errors import DIAGNOSTIC_CODES, YknError

__all__ = [
    "BACKING_KINDS",
    "CHECKER_VERSION",
    "LIMITATIONS",
    "PROOF_REVISIONS",
    "SCHEMA_VERSION",
    "TRIANGLE_NORMS",
    "CertificateReport",
    "Finding",
    "Precondition",
    "check_certificate",
    "check_certificate_text",
    "graph_digest",
    "structure_problems",
]

#: The only certificate schema version this checker reads.
SCHEMA_VERSION: Final = "1.0"
#: The checker version a certificate must name.
CHECKER_VERSION: Final = "1"

#: Evidence kinds that can back a deterministic local bound or constant.
BACKING_KINDS: Final = frozenset({"analytic_derivation", "formal_proof", "certified_numeric_bound"})

#: Error norms the checker accepts. The recurrence (formal/Recurrence.lean,
#: ``YKN.recurrence``) needs a node distance satisfying the triangle inequality,
#: ``d(a, c) <= d(a, b) + d(b, c)``; each of these does: ``abs`` is ``|x - y|`` on
#: real numbers, ``l1``, ``l2`` and ``linf`` are ``sum |x_i - y_i|``,
#: ``sqrt(sum (x_i - y_i)^2)`` and ``max |x_i - y_i|``. Any other name (a relative
#: error, for one, does not satisfy it) leaves the bound ``unknown`` (``SE6016``).
TRIANGLE_NORMS: Final = frozenset({"abs", "l1", "l2", "linf"})

#: The revision a ``formal_proof`` record must name for each proof: the digest of
#: the checked-in Lean file, ``sha256:`` and the SHA-256 of its bytes with CRLF
#: read as LF (``tests/unit/test_certificate.py`` recomputes it). The recurrence
#: is proved in formal/Recurrence.lean; no Lean proof of the checker exists
#: (``None``), so its proof cannot be established.
PROOF_REVISIONS: Final[Mapping[str, str | None]] = {
    "recurrence": "sha256:07bff35b908b7bb80e9d1c007e67bc77db529e4fb505f3cdddd55adc164605de",
    "checker": None,
}

MAX_BYTES: Final = 4 * 1024 * 1024
MAX_NODES: Final = 10_000
MAX_EVIDENCE: Final = 10_000
MAX_INPUTS: Final = 64
MAX_REFS: Final = 32
MAX_DIMENSIONS: Final = 64
MAX_MEMBERS: Final = 256
MAX_NUMBER_CHARS: Final = 100
MAX_DECIMAL_PLACES: Final = 50
#: A computed bound whose numerator or denominator exceeds this many bits is an overflow.
MAX_BITS: Final = 4096

LIMITATIONS: Final = (
    "H2-H4 are taken from the cited evidence entries; the checker does not re-derive them",
    "evidence entries are summaries embedded in the certificate; they are not compared "
    "with an evidence log",
    "a formal proof counts only through a passing formal_proof record whose revision is the "
    "digest of the checked-in Lean file; the checker does not run Lean, and no Lean proof of "
    "the checker is checked in, so the checker proof is not established",
    "preconditions marked assumed (an input error without evidence, an operation declared "
    "branch-free, D_v a product set or convex for an operation with several parents) are "
    "the certificate's own statements and are not checked",
    "input-error evidence is matched on kind, outcome and scope; an input node names no "
    "revision, so the record's subject_revision is not compared",
    "the error norm is accepted by name (abs, l1, l2, linf satisfy the triangle "
    "inequality); that the computation measures its errors in that norm is not checked",
)

_REJECT: Final = frozenset(
    {
        "SE1002",
        "SE1003",
        "SE6001",
        "SE6003",
        "SE6004",
        "SE6005",
        "SE6006",
        "SE6007",
        "SE6008",
        "SE6009",
        "SE6010",
        "SE6013",
        "SE6014",
    }
)
_UNKNOWN: Final = frozenset({"SE6002", "SE6012", "SE6016"})
_HEURISTIC: Final = frozenset({"SE6011", "SE6015"})

_NODE_ID: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_DIMENSION: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_NORM: Final = re.compile(r"[a-z][a-z0-9_]{0,31}")
_METHOD_ID: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}")
_CLAIM_ID: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}#[a-z][a-z0-9_]*")
_EVIDENCE_ID: Final = re.compile(r"EV-[0-9a-f]{16}")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_UNIT: Final = re.compile(
    r"1|[A-Za-z]{1,12}(\^?-?[0-9]{1,2})?([./*][A-Za-z]{1,12}(\^?-?[0-9]{1,2})?){0,7}"
)
# Nonnegative values of a certificate: decimal or ratio, no sign, no exponent.
_DECIMAL: Final = re.compile(r"(0|[1-9][0-9]*)(\.([0-9]+))?")
_RATIO: Final = re.compile(r"(0|[1-9][0-9]*)/([1-9][0-9]*)")
# Scope and domain coordinates may be negative.
_SIGNED: Final = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?|-?(0|[1-9][0-9]*)/[1-9][0-9]*")

_TOP_KEYS: Final = frozenset(
    {
        "schema_version",
        "checker_version",
        "estimate_kind",
        "target",
        "norm",
        "combination",
        "arithmetic",
        "domain",
        "nodes",
        "evidence",
        "graph_digest",
        "bounds",
        "proof",
    }
)
_INPUT_KEYS: Final = frozenset({"id", "role", "unit", "norm", "error"})
_OPERATION_KEYS: Final = frozenset(
    {"id", "role", "unit", "norm", "method", "inputs", "eps", "lipschitz", "branches"}
)
_BRANCH_STATUSES: Final = ("none", "covered", "uncertain", "crossing")
_PROOF_STATUSES: Final = ("pending", "proved")
_CONSTRAINT_KINDS: Final = ("any", "set", "interval", "points", "quantity")

_KINDS: Final = frozenset(k.value for k in EvidenceKind)
_OUTCOMES: Final = frozenset(o.value for o in Outcome)

_UNBOUNDED: Final = "unbounded"
_UNKNOWN_VALUE: Final = "unknown"

#: A bound: an exact rational, or ``"unbounded"`` or ``"unknown"``.
Value = Fraction | str


@dataclass(frozen=True, slots=True)
class Finding:
    """One finding: a diagnostic code, a location in the certificate and a message."""

    code: str
    path: str
    message: str

    def __post_init__(self) -> None:
        if self.code not in DIAGNOSTIC_CODES:
            raise TypeError(f"unknown diagnostic code {self.code!r}")

    def __str__(self) -> str:
        return f"{self.path}: {self.code}: {self.message}"

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True, slots=True)
class Precondition:
    """One explicit precondition of the bound and how it stands.

    ``status`` is ``checked`` (re-verified by this checker), ``established``
    (backed by applicable evidence), ``assumed`` (stated by the certificate,
    not backed), ``not_established``, ``unknown`` or ``pending``.
    """

    name: str
    subject: str
    status: str
    evidence: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "subject": self.subject,
            "status": self.status,
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True, slots=True)
class CertificateReport:
    """The checker's verdict on one certificate."""

    status: str
    estimate_kind: str | None
    target: str | None
    target_bound: str | None
    bounds: Mapping[str, str | None]
    preconditions: tuple[Precondition, ...]
    findings: tuple[Finding, ...]

    @property
    def codes(self) -> frozenset[str]:
        return frozenset(f.code for f in self.findings)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "checker_version": CHECKER_VERSION,
            "status": self.status,
            "estimate_kind": self.estimate_kind,
            "target": self.target,
            "target_bound": self.target_bound,
            "bounds": dict(self.bounds),
            "preconditions": [p.as_dict() for p in self.preconditions],
            "findings": [f.as_dict() for f in self.findings],
            "limitations": list(LIMITATIONS),
        }


# --- numbers ------------------------------------------------------------------------------


class _Bad(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _parse_nonnegative(value: object, *, special: bool) -> Value:
    """Parse a certificate value; raise :class:`_Bad` with a specific code."""
    if value is None and special:
        return _UNKNOWN_VALUE
    if isinstance(value, float):
        raise _Bad("SE6006", "binary floating-point number; write a decimal or ratio string")
    if isinstance(value, bool):
        raise _Bad("SE6001", "a boolean is not a number")
    if isinstance(value, int):
        if value < 0:
            raise _Bad("SE6007", f"negative value {value}")
        if value.bit_length() > MAX_BITS:
            raise _Bad("SE6001", "integer beyond the checker limit")
        return Fraction(value)
    if not isinstance(value, str):
        raise _Bad("SE6001", f"expected a number string, got {type(value).__name__}")
    if value == _UNBOUNDED and special:
        return _UNBOUNDED
    if len(value) > MAX_NUMBER_CHARS:
        raise _Bad("SE6001", f"number literal longer than {MAX_NUMBER_CHARS} characters")
    if value.startswith("-") and (_DECIMAL.fullmatch(value[1:]) or _RATIO.fullmatch(value[1:])):
        raise _Bad("SE6007", f"negative value {value}")
    if _DECIMAL.fullmatch(value) or _RATIO.fullmatch(value):
        return Fraction(value)
    raise _Bad("SE6001", f"{value!r} is not a decimal or ratio string")


def _parse_signed(value: object) -> Fraction:
    if isinstance(value, float):
        raise _Bad("SE6006", "binary floating-point number in a scope or domain")
    if isinstance(value, bool):
        raise _Bad("SE6001", "a boolean is not a number")
    if isinstance(value, int):
        if value.bit_length() > MAX_BITS:
            raise _Bad("SE6001", "integer beyond the checker limit")
        return Fraction(value)
    if isinstance(value, str) and len(value) <= MAX_NUMBER_CHARS and _SIGNED.fullmatch(value):
        return Fraction(value)
    raise _Bad("SE6001", f"{value!r} is not a decimal or ratio number")


def _render(value: Value) -> str | None:
    """Exact text of a bound: a decimal when it terminates, otherwise ``p/q``."""
    if value == _UNKNOWN_VALUE:
        return None
    if isinstance(value, str):
        return value
    den = value.denominator
    twos = fives = 0
    while den % 2 == 0:
        den //= 2
        twos += 1
    while den % 5 == 0:
        den //= 5
        fives += 1
    if den != 1:
        return f"{value.numerator}/{value.denominator}"
    places = max(twos, fives)
    scaled = value.numerator * 10**places // value.denominator
    if places == 0:
        return str(scaled)
    text = str(scaled).rjust(places + 1, "0")
    return f"{text[:-places]}.{text[-places:]}"


def _floor_places(value: Fraction, places: int) -> Fraction:
    scale = 10**places
    return Fraction((value.numerator * scale) // value.denominator, scale)


def _nearest_places(value: Fraction, places: int) -> Fraction:
    scale = 10**places
    return Fraction(round(value * scale), scale)


def _decimal_places(value: object) -> int | None:
    """Decimal places of a claimed literal; ``None`` for a ratio string."""
    if isinstance(value, int):
        return 0
    if isinstance(value, str):
        match = _DECIMAL.fullmatch(value)
        if match:
            return len(match.group(3) or "")
    return None


# --- structure (mirrors schemas/bound_certificate.schema.json) ----------------------------


class _Collector:
    def __init__(self) -> None:
        self.findings: list[Finding] = []

    def add(self, code: str, path: str, message: str) -> None:
        self.findings.append(Finding(code, path, message))

    def value(self, value: object, path: str, *, special: bool) -> None:
        try:
            _parse_nonnegative(value, special=special)
        except _Bad as bad:
            self.add(bad.code, path, bad.message)

    def keys(self, obj: object, path: str, required: frozenset[str]) -> bool:
        if not isinstance(obj, dict):
            self.add("SE6001", path, "expected an object")
            return False
        missing = sorted(required - set(obj))
        extra = sorted(set(obj) - required)
        if missing:
            self.add("SE6001", path, f"missing keys {missing}")
        if extra:
            self.add("SE6001", path, f"unknown keys {extra}")
        return not missing

    def pattern(self, value: object, regex: re.Pattern[str], path: str, what: str) -> None:
        if not isinstance(value, str) or regex.fullmatch(value) is None:
            self.add("SE6001", path, f"{what} expected, got {value!r}")

    def refs(self, value: object, path: str) -> None:
        if not isinstance(value, list) or len(value) > MAX_REFS:
            self.add("SE6001", path, f"evidence is a list of at most {MAX_REFS} evidence ids")
            return
        for i, ref in enumerate(value):
            self.pattern(ref, _EVIDENCE_ID, f"{path}[{i}]", "evidence id")
        if len(set(map(repr, value))) != len(value):
            self.add("SE6001", path, "duplicate evidence reference")


def _constraint(c: _Collector, constraint: object, path: str) -> None:
    if not isinstance(constraint, dict) or len(constraint) != 1:
        c.add("SE6001", path, "a constraint is an object with exactly one kind")
        return
    ((kind, value),) = constraint.items()
    if kind not in _CONSTRAINT_KINDS:
        c.add("SE6001", path, f"unknown constraint kind {kind!r}")
        return
    sub = f"{path}.{kind}"
    if kind == "any":
        if value is not True:
            c.add("SE6001", sub, "'any' is true")
    elif kind == "set":
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_MEMBERS:
            c.add("SE6001", sub, f"a set has 1 to {MAX_MEMBERS} members")
            return
        for i, item in enumerate(value):
            if isinstance(item, float):
                c.add("SE6006", f"{sub}[{i}]", "binary floating-point number in a set")
            elif isinstance(item, bool) or not isinstance(item, int | str):
                c.add("SE6001", f"{sub}[{i}]", "a set member is a string or an integer")
            elif isinstance(item, str) and len(item) > 200:
                c.add("SE6001", f"{sub}[{i}]", "set member longer than 200 characters")
        if len({repr(v) for v in value}) != len(value):
            c.add("SE6001", sub, "duplicate set member")
    elif kind == "points":
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_MEMBERS:
            c.add("SE6001", sub, f"points has 1 to {MAX_MEMBERS} numbers")
            return
        for i, item in enumerate(value):
            try:
                _parse_signed(item)
            except _Bad as bad:
                c.add(bad.code, f"{sub}[{i}]", bad.message)
    elif kind == "interval":
        _interval(c, value, sub)
    else:  # quantity
        if c.keys(value, sub, frozenset({"interval", "unit"})):
            assert isinstance(value, dict)
            _interval(c, value["interval"], f"{sub}.interval")
            c.pattern(value["unit"], _UNIT, f"{sub}.unit", "unit")


def _interval(c: _Collector, value: object, path: str) -> None:
    if not isinstance(value, list) or len(value) != 2:
        c.add("SE6001", path, "an interval is a pair [lo, hi]")
        return
    parsed = []
    for i, item in enumerate(value):
        try:
            parsed.append(_parse_signed(item))
        except _Bad as bad:
            c.add(bad.code, f"{path}[{i}]", bad.message)
    if len(parsed) == 2 and parsed[0] > parsed[1]:
        c.add("SE6001", path, "interval bounds are not ordered")


def _scope(c: _Collector, scope: object, path: str) -> None:
    if not isinstance(scope, dict) or len(scope) > MAX_DIMENSIONS:
        c.add("SE6001", path, f"a scope is an object of at most {MAX_DIMENSIONS} dimensions")
        return
    for name, constraint in scope.items():
        c.pattern(name, _DIMENSION, f"{path}", "dimension name")
        _constraint(c, constraint, f"{path}.{name}")


def _node(c: _Collector, node: object, path: str) -> None:
    if not isinstance(node, dict):
        c.add("SE6001", path, "a node is an object")
        return
    role = node.get("role")
    if role == "input":
        if not c.keys(node, path, _INPUT_KEYS):
            return
        if c.keys(node["error"], f"{path}.error", frozenset({"value", "evidence"})):
            c.value(node["error"]["value"], f"{path}.error.value", special=True)
            c.refs(node["error"]["evidence"], f"{path}.error.evidence")
    elif role == "operation":
        if "eps" not in node:
            c.add("SE6008", path, "operation node without a local bound eps")
        if not c.keys(node, path, _OPERATION_KEYS):
            return
        method = node["method"]
        if c.keys(method, f"{path}.method", frozenset({"method_id", "revision"})):
            c.pattern(method["method_id"], _METHOD_ID, f"{path}.method.method_id", "method_id")
            if method["revision"] is not None:
                c.pattern(method["revision"], _DIGEST, f"{path}.method.revision", "digest")
        inputs = node["inputs"]
        if not isinstance(inputs, list) or not 1 <= len(inputs) <= MAX_INPUTS:
            c.add("SE6001", f"{path}.inputs", f"inputs lists 1 to {MAX_INPUTS} node ids")
        else:
            for i, name in enumerate(inputs):
                c.pattern(name, _NODE_ID, f"{path}.inputs[{i}]", "node id")
            if len({repr(n) for n in inputs}) != len(inputs):
                c.add("SE6001", f"{path}.inputs", "duplicate input")
        if c.keys(node["eps"], f"{path}.eps", frozenset({"value", "evidence"})):
            c.value(node["eps"]["value"], f"{path}.eps.value", special=True)
            c.refs(node["eps"]["evidence"], f"{path}.eps.evidence")
        edges = node["lipschitz"]
        if not isinstance(edges, dict) or len(edges) > MAX_INPUTS:
            c.add("SE6001", f"{path}.lipschitz", "lipschitz maps a parent id to an edge")
        else:
            for parent, edge in edges.items():
                sub = f"{path}.lipschitz.{parent}"
                c.pattern(parent, _NODE_ID, sub, "node id")
                if c.keys(edge, sub, frozenset({"value", "unit", "evidence"})):
                    c.value(edge["value"], f"{sub}.value", special=True)
                    c.refs(edge["evidence"], f"{sub}.evidence")
                    if c.keys(edge["unit"], f"{sub}.unit", frozenset({"output", "input"})):
                        c.pattern(edge["unit"]["output"], _UNIT, f"{sub}.unit.output", "unit")
                        c.pattern(edge["unit"]["input"], _UNIT, f"{sub}.unit.input", "unit")
        branches = node["branches"]
        if c.keys(branches, f"{path}.branches", frozenset({"status", "evidence"})):
            status = branches["status"]
            if status not in _BRANCH_STATUSES:
                c.add("SE6001", f"{path}.branches.status", f"status is one of {_BRANCH_STATUSES}")
            c.refs(branches["evidence"], f"{path}.branches.evidence")
            if status == "covered" and branches["evidence"] == []:
                c.add("SE6001", f"{path}.branches", "covered branches cite evidence")
    else:
        c.add("SE6001", f"{path}.role", "role is 'input' or 'operation'")
        return
    c.pattern(node["id"], _NODE_ID, f"{path}.id", "node id")
    c.pattern(node["unit"], _UNIT, f"{path}.unit", "unit")
    c.pattern(node["norm"], _NORM, f"{path}.norm", "norm name")


def _evidence_entry(c: _Collector, entry: object, path: str) -> None:
    keys = frozenset({"evidence_id", "kind", "outcome", "subject_revision", "scope"})
    if not c.keys(entry, path, keys):
        return
    assert isinstance(entry, dict)
    c.pattern(entry["evidence_id"], _EVIDENCE_ID, f"{path}.evidence_id", "evidence id")
    if not isinstance(entry["kind"], str) or entry["kind"] not in _KINDS:
        c.add("SE6001", f"{path}.kind", f"unknown evidence kind {entry['kind']!r}")
    if not isinstance(entry["outcome"], str) or entry["outcome"] not in _OUTCOMES:
        c.add("SE6001", f"{path}.outcome", f"unknown outcome {entry['outcome']!r}")
    if entry["subject_revision"] is not None:
        c.pattern(entry["subject_revision"], _DIGEST, f"{path}.subject_revision", "digest")
    _scope(c, entry["scope"], f"{path}.scope")


def structure_problems(document: object) -> list[Finding]:
    """Shape findings of a certificate, the hand-written mirror of its JSON Schema.

    An empty list means the document has the shape of a certificate; it says
    nothing about its arithmetic, graph or evidence.
    """
    c = _Collector()
    if not isinstance(document, dict):
        c.add("SE6001", "$", "a certificate is a JSON object")
        return c.findings
    if document.get("schema_version") != SCHEMA_VERSION and "schema_version" in document:
        c.add(
            "SE6003", "$.schema_version", f"unknown schema version {document['schema_version']!r}"
        )
    if document.get("checker_version") != CHECKER_VERSION and "checker_version" in document:
        version = document["checker_version"]
        c.add("SE6003", "$.checker_version", f"unknown checker version {version!r}")
    present = {k for k in document if not (isinstance(k, str) and k.startswith("x_"))}
    missing = sorted(_TOP_KEYS - present)
    extra = sorted(present - _TOP_KEYS)
    if missing:
        c.add("SE6001", "$", f"missing keys {missing}")
    if extra:
        c.add("SE6001", "$", f"unknown keys {extra}")
    if missing:
        return c.findings
    kind = document["estimate_kind"]
    if kind != "deterministic_certified":
        code = "SE6014" if isinstance(kind, str) else "SE6001"
        c.add(code, "$.estimate_kind", f"only deterministic_certified is checked, not {kind!r}")
    rule = document["combination"]
    if rule != "worst_case_sum":
        code = "SE6014" if isinstance(rule, str) else "SE6001"
        c.add(code, "$.combination", f"only the worst-case sum is sound here, not {rule!r}")
    if c.keys(document["target"], "$.target", frozenset({"claim_id", "node"})):
        c.pattern(document["target"]["claim_id"], _CLAIM_ID, "$.target.claim_id", "claim_id")
        c.pattern(document["target"]["node"], _NODE_ID, "$.target.node", "node id")
    c.pattern(document["norm"], _NORM, "$.norm", "norm name")
    arithmetic = document["arithmetic"]
    if isinstance(arithmetic, dict) and arithmetic.get("mode") == "rational":
        c.keys(arithmetic, "$.arithmetic", frozenset({"mode"}))
    elif isinstance(arithmetic, dict) and arithmetic.get("mode") == "outward":
        if c.keys(arithmetic, "$.arithmetic", frozenset({"mode", "decimal_places"})):
            places = arithmetic["decimal_places"]
            if (
                isinstance(places, bool)
                or not isinstance(places, int)
                or not 0 <= places <= MAX_DECIMAL_PLACES
            ):
                c.add("SE6001", "$.arithmetic.decimal_places", "an integer from 0 to 50")
    else:
        c.add("SE6001", "$.arithmetic", "mode is 'rational' or 'outward'")
    _scope(c, document["domain"], "$.domain")
    nodes = document["nodes"]
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= MAX_NODES:
        c.add("SE6001", "$.nodes", f"nodes is a list of 1 to {MAX_NODES} nodes")
    else:
        for i, node in enumerate(nodes):
            _node(c, node, f"$.nodes[{i}]")
    evidence = document["evidence"]
    if not isinstance(evidence, list) or len(evidence) > MAX_EVIDENCE:
        c.add("SE6001", "$.evidence", f"evidence is a list of at most {MAX_EVIDENCE} entries")
    else:
        for i, entry in enumerate(evidence):
            _evidence_entry(c, entry, f"$.evidence[{i}]")
    c.pattern(document["graph_digest"], _DIGEST, "$.graph_digest", "digest")
    bounds = document["bounds"]
    if not isinstance(bounds, dict) or len(bounds) > MAX_NODES:
        c.add("SE6001", "$.bounds", "bounds maps a node id to a claimed bound")
    else:
        for name, claimed in bounds.items():
            c.pattern(name, _NODE_ID, "$.bounds", "node id")
            c.value(claimed, f"$.bounds.{name}", special=True)
    if c.keys(document["proof"], "$.proof", frozenset({"recurrence", "checker"})):
        for part in ("recurrence", "checker"):
            item = document["proof"][part]
            sub = f"$.proof.{part}"
            if c.keys(item, sub, frozenset({"status", "evidence"})):
                if item["status"] not in _PROOF_STATUSES:
                    c.add("SE6001", f"{sub}.status", "status is 'pending' or 'proved'")
                c.refs(item["evidence"], f"{sub}.evidence")
    return c.findings


# --- the graph ----------------------------------------------------------------------------


def graph_digest(nodes: Sequence[Mapping[str, Any]]) -> str:
    """The graph digest a certificate carries: SE-CJ1 digest of ``{"nodes": nodes}``."""
    return digest({"nodes": list(nodes)})


def _graph_findings(document: Mapping[str, Any], c: _Collector) -> list[str] | None:
    """Check ids, references, completeness, acyclicity, units and the digest.

    Return the node ids in a topological order, or ``None`` when the graph is
    unusable.
    """
    nodes: list[dict[str, Any]] = document["nodes"]
    by_id: dict[str, dict[str, Any]] = {}
    for i, node in enumerate(nodes):
        if node["id"] in by_id:
            c.add("SE6001", f"$.nodes[{i}].id", f"duplicate node id {node['id']!r}")
        by_id[node["id"]] = node
    evidence_ids = [e["evidence_id"] for e in document["evidence"]]
    if len(set(evidence_ids)) != len(evidence_ids):
        c.add("SE6001", "$.evidence", "duplicate evidence id")
    known = set(evidence_ids)
    for path, refs in _all_refs(document):
        for ref in refs:
            if ref not in known:
                c.add("SE6001", path, f"evidence {ref} is not in the certificate")
    target = document["target"]["node"]
    if target not in by_id:
        c.add("SE6008", "$.target.node", f"target node {target!r} is not in the graph")
    for name in sorted(set(by_id) - set(document["bounds"])):
        c.add("SE6008", "$.bounds", f"node {name!r} has no claimed bound")
    for name in sorted(set(document["bounds"]) - set(by_id)):
        c.add("SE6008", "$.bounds", f"bound for {name!r}, which is not a node")
    for i, node in enumerate(nodes):
        path = f"$.nodes[{i}]"
        if node["norm"] != document["norm"]:
            c.add("SE6010", f"{path}.norm", f"norm {node['norm']!r} != {document['norm']!r}")
        if node["role"] != "operation":
            continue
        inputs, edges = set(node["inputs"]), set(node["lipschitz"])
        for name in sorted(inputs - edges):
            c.add("SE6008", f"{path}.lipschitz", f"input {name!r} has no Lipschitz edge")
        for name in sorted(edges - inputs):
            c.add("SE6008", f"{path}.inputs", f"edge from {name!r}, which is not an input")
        for name in sorted(inputs | edges):
            if name not in by_id:
                c.add("SE6008", f"{path}.inputs", f"dangling parent {name!r}")
        for name, edge in node["lipschitz"].items():
            parent = by_id.get(name)
            unit = edge["unit"]
            if unit["output"] != node["unit"]:
                c.add(
                    "SE6010",
                    f"{path}.lipschitz.{name}.unit.output",
                    f"{unit['output']!r} != node unit {node['unit']!r}",
                )
            if parent is not None and unit["input"] != parent["unit"]:
                c.add(
                    "SE6010",
                    f"{path}.lipschitz.{name}.unit.input",
                    f"{unit['input']!r} != unit {parent['unit']!r} of {name!r}",
                )
    for dim, constraint in document["domain"].items():
        root = by_id.get(dim)
        if (
            root is not None
            and root["role"] == "input"
            and "quantity" in constraint
            and constraint["quantity"]["unit"] != root["unit"]
        ):
            c.add(
                "SE6010",
                f"$.domain.{dim}.quantity.unit",
                f"domain unit != unit {root['unit']!r} of input {dim!r}",
            )
    if graph_digest(nodes) != document["graph_digest"]:
        c.add("SE6013", "$.graph_digest", "digest does not match the nodes")
    if c.findings:
        return None
    # Kahn's algorithm; leftovers form a cycle.
    parents = {
        name: set(node["inputs"]) if node["role"] == "operation" else set()
        for name, node in by_id.items()
    }
    order: list[str] = []
    done: set[str] = set()
    pending = dict(parents)
    while pending:
        ready = sorted(name for name, ps in pending.items() if ps <= done)
        if not ready:
            c.add("SE6009", "$.nodes", f"cycle among {sorted(pending)}")
            return None
        for name in ready:
            del pending[name]
            done.add(name)
            order.append(name)
    return order


def _all_refs(document: Mapping[str, Any]) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    for i, node in enumerate(document["nodes"]):
        path = f"$.nodes[{i}]"
        if node["role"] == "input":
            out.append((f"{path}.error.evidence", node["error"]["evidence"]))
            continue
        out.append((f"{path}.eps.evidence", node["eps"]["evidence"]))
        for name, edge in node["lipschitz"].items():
            out.append((f"{path}.lipschitz.{name}.evidence", edge["evidence"]))
        out.append((f"{path}.branches.evidence", node["branches"]["evidence"]))
    for part in ("recurrence", "checker"):
        out.append((f"$.proof.{part}.evidence", document["proof"][part]["evidence"]))
    return out


# --- arithmetic ---------------------------------------------------------------------------


def _mul(a: Value, b: Value) -> Value:
    if a == _UNKNOWN_VALUE or b == _UNKNOWN_VALUE:
        return _UNKNOWN_VALUE
    if a == _UNBOUNDED or b == _UNBOUNDED:
        # 0 * unbounded is undefined: stay conservative.
        if a == 0 or b == 0:
            return _UNKNOWN_VALUE
        return _UNBOUNDED
    assert isinstance(a, Fraction)
    assert isinstance(b, Fraction)
    return a * b


def _add(a: Value, b: Value) -> Value:
    if a == _UNKNOWN_VALUE or b == _UNKNOWN_VALUE:
        return _UNKNOWN_VALUE
    if a == _UNBOUNDED or b == _UNBOUNDED:
        return _UNBOUNDED
    assert isinstance(a, Fraction)
    assert isinstance(b, Fraction)
    return a + b


def _too_large(value: Value) -> bool:
    return isinstance(value, Fraction) and (
        value.numerator.bit_length() > MAX_BITS or value.denominator.bit_length() > MAX_BITS
    )


def _propagate(document: Mapping[str, Any], order: list[str], c: _Collector) -> dict[str, Value]:
    by_index = {node["id"]: (i, node) for i, node in enumerate(document["nodes"])}
    bounds: dict[str, Value] = {}
    for name in order:
        i, node = by_index[name]
        path = f"$.nodes[{i}]"
        if node["role"] == "input":
            local = _parse_nonnegative(node["error"]["value"], special=True)
            total: Value = local
            origin = isinstance(local, str)
        else:
            local = _parse_nonnegative(node["eps"]["value"], special=True)
            total = local
            origin = isinstance(local, str)
            for parent in sorted(node["lipschitz"]):
                constant = _parse_nonnegative(node["lipschitz"][parent]["value"], special=True)
                origin = origin or isinstance(constant, str)
                total = _add(total, _mul(constant, bounds[parent]))
        if _too_large(total):
            c.add(
                "SE6002", path, f"bound of {name!r} overflows the checker limit ({MAX_BITS} bits)"
            )
            total = _UNKNOWN_VALUE
        elif origin and isinstance(total, str):
            c.add("SE6002", path, f"bound of {name!r} is {total}")
        bounds[name] = total
    return bounds


def _compare_claims(document: Mapping[str, Any], bounds: dict[str, Value], c: _Collector) -> None:
    arithmetic = document["arithmetic"]
    places = arithmetic.get("decimal_places") if arithmetic["mode"] == "outward" else None
    for name in sorted(bounds):
        literal = document["bounds"][name]
        path = f"$.bounds.{name}"
        claimed = _parse_nonnegative(literal, special=True)
        computed = bounds[name]
        if isinstance(claimed, str):
            if isinstance(computed, Fraction):
                c.add("SE6002", path, f"claimed bound is {claimed}; nothing is certified for it")
            continue
        if isinstance(computed, str):
            c.add("SE6004", path, f"finite claim {literal} for a bound that is {computed}")
            continue
        if places is not None:
            have = _decimal_places(literal)
            if have is None or have > places:
                c.add("SE6001", path, f"outward mode allows at most {places} decimal places")
                continue
        if claimed >= computed:
            continue
        exact = _render(computed)
        if places is not None and claimed in (
            _floor_places(computed, places),
            _nearest_places(computed, places),
        ):
            c.add("SE6005", path, f"{literal} rounds {exact} down; outward rounding rounds up")
        else:
            c.add("SE6004", path, f"claimed {literal} < recomputed {exact}")


# --- evidence and coverage ----------------------------------------------------------------

#: Internal marker for a domain dimension whose enlargement is not finite.
_UNDECIDED: Final = {"undecided": True}


def _enlarged_domain(
    document: Mapping[str, Any], bounds: Mapping[str, Value]
) -> dict[str, dict[str, Any]]:
    """The domain widened by each input's error bound (H4: computed inputs too).

    A dimension named after an input node holds the ideal input; the computed
    input lies within its error bound, so an interval ``[lo, hi]`` becomes
    ``[lo - E_r, hi + E_r]``. A non-finite ``E_r`` leaves the dimension undecided.
    """
    roles = {node["id"]: node["role"] for node in document["nodes"]}
    out: dict[str, dict[str, Any]] = {}
    for dim, constraint in document["domain"].items():
        if roles.get(dim) != "input" or not ({"interval", "quantity"} & set(constraint)):
            out[dim] = constraint
            continue
        error = bounds[dim]
        if not isinstance(error, Fraction):
            out[dim] = _UNDECIDED
            continue
        if "interval" in constraint:
            lo, hi = (_parse_signed(v) for v in constraint["interval"])
            out[dim] = {"interval": [lo - error, hi + error]}
        else:
            lo, hi = (_parse_signed(v) for v in constraint["quantity"]["interval"])
            unit = constraint["quantity"]["unit"]
            out[dim] = {"quantity": {"interval": [lo - error, hi + error], "unit": unit}}
    return out


def _numbers(values: Sequence[Any]) -> list[Fraction] | None:
    try:
        return [_parse_signed(v) for v in values]
    except _Bad:
        return None


def _pair(value: Sequence[Any]) -> tuple[Fraction, Fraction]:
    lo, hi = (v if isinstance(v, Fraction) else _parse_signed(v) for v in value)
    return lo, hi


def _covers(evidence: Mapping[str, Any], request: Mapping[str, Any]) -> str:
    """Whether one evidence constraint covers one domain constraint: true, false, unknown."""
    if "any" in evidence:
        return "true"
    if request is _UNDECIDED or "undecided" in request:
        return "unknown"
    if "any" in request:
        return "false"
    if "set" in evidence:
        if "set" in request:
            return "true" if all(v in evidence["set"] for v in request["set"]) else "false"
        if "points" in request:
            wanted = _numbers(request["points"])
            have = _numbers([v for v in evidence["set"] if not isinstance(v, str)])
            if wanted is None or have is None:
                return "unknown"
            return "true" if set(wanted) <= set(have) else "false"
        return "unknown"
    if "interval" in evidence:
        lo, hi = _pair(evidence["interval"])
        if "interval" in request:
            rlo, rhi = _pair(request["interval"])
            return "true" if lo <= rlo and rhi <= hi else "false"
        if "points" in request or "set" in request:
            items = request.get("points", request.get("set"))
            assert isinstance(items, list)
            if any(isinstance(v, str) and not _SIGNED.fullmatch(v) for v in items):
                return "unknown"
            values = _numbers(items)
            if values is None:
                return "unknown"
            return "true" if all(lo <= v <= hi for v in values) else "false"
        return "unknown"
    if "quantity" in evidence:
        if "quantity" not in request:
            return "unknown"
        if evidence["quantity"]["unit"] != request["quantity"]["unit"]:
            return "unknown"  # no unit conversion is attempted
        lo, hi = _pair(evidence["quantity"]["interval"])
        rlo, rhi = _pair(request["quantity"]["interval"])
        return "true" if lo <= rlo and rhi <= hi else "false"
    # points: tested points never cover a continuous interval
    tested = set(_numbers(evidence["points"]) or [])
    if "interval" in request:
        rlo, rhi = _pair(request["interval"])
        return "true" if rlo == rhi and rlo in tested else "false"
    if "points" in request:
        wanted = _numbers(request["points"])
        return "true" if wanted is not None and set(wanted) <= tested else "false"
    return "unknown"


def _scope_covers(scope: Mapping[str, Any], domain: Mapping[str, Any]) -> str:
    # Same rule as the evidence scope algebra, written independently here: every
    # dimension named by either side is judged; silence is not coverage.
    verdicts = []
    for dim in sorted(set(scope) | set(domain)):
        constraint = scope.get(dim)
        if constraint is None:
            verdicts.append("unknown")  # the evidence is silent on a domain dimension
        elif dim not in domain:
            verdicts.append("true" if "any" in constraint else "unknown")
        else:
            verdicts.append(_covers(constraint, domain[dim]))
    if "false" in verdicts:
        return "false"
    return "unknown" if "unknown" in verdicts else "true"


def _usable(
    entry: Mapping[str, Any],
    revision: str | None,
    domain: Mapping[str, Any],
    *,
    compare_revision: bool = True,
) -> tuple[str, str]:
    """Whether an evidence entry backs a local value: (usable|not|unknown, reason).

    ``compare_revision=False`` is for an input error: an input node names no
    revision to compare the record's ``subject_revision`` with (a limitation).
    """
    if entry["kind"] not in BACKING_KINDS:
        return "not", f"kind {entry['kind']} cannot back a deterministic bound"
    if entry["outcome"] != "pass":
        return "not", f"outcome is {entry['outcome']}"
    if compare_revision:
        if entry["subject_revision"] is None or revision is None:
            return "unknown", "revision unknown"
        if entry["subject_revision"] != revision:
            return "not", "stale: subject revision differs from the method revision"
    coverage = _scope_covers(entry["scope"], domain)
    if coverage == "false":
        return "not", "scope does not cover the domain"
    if coverage == "unknown":
        return "unknown", "coverage of the domain undecided"
    return "usable", ""


def _backing(
    refs: list[str],
    entries: Mapping[str, Mapping[str, Any]],
    revision: str | None,
    domain: Mapping[str, Any],
    *,
    compare_revision: bool = True,
) -> tuple[str, list[str]]:
    """Combine the cited entries: established, not_established or unknown."""
    if not refs:
        return "not_established", ["no evidence cited"]
    verdicts = [
        _usable(entries[ref], revision, domain, compare_revision=compare_revision) for ref in refs
    ]
    if any(v == "usable" for v, _ in verdicts):
        return "established", []
    reasons = [f"{ref}: {why}" for ref, (_, why) in zip(refs, verdicts, strict=True)]
    if any(v == "unknown" for v, _ in verdicts):
        return "unknown", reasons
    return "not_established", reasons


def _proof_usable(
    entry: Mapping[str, Any], expected: str, domain: Mapping[str, Any]
) -> tuple[str, str]:
    """Whether a record backs a formal proof whose checked-in revision is ``expected``."""
    if entry["kind"] != "formal_proof":
        return "not", f"kind {entry['kind']} is not formal_proof"
    if entry["outcome"] != "pass":
        return "not", f"outcome is {entry['outcome']}"
    if entry["subject_revision"] != expected:
        return "not", "revision is not the digest of the checked-in Lean proof"
    coverage = _scope_covers(entry["scope"], domain)
    if coverage == "false":
        return "not", "scope does not cover the domain"
    if coverage == "unknown":
        return "unknown", "coverage of the domain undecided"
    return "usable", ""


def _evidence_findings(
    document: Mapping[str, Any],
    bounds: Mapping[str, Value],
    c: _Collector,
    pre: list[Precondition],
    proof_revisions: Mapping[str, str | None],
) -> None:
    entries = {e["evidence_id"]: e for e in document["evidence"]}
    domain = _enlarged_domain(document, bounds)
    for i, node in enumerate(document["nodes"]):
        path = f"$.nodes[{i}]"
        name = node["id"]
        if node["role"] == "input":
            refs = node["error"]["evidence"]
            if not refs:
                pre.append(Precondition("input_error", name, "assumed"))
                continue
            status, reasons = _backing(refs, entries, None, domain, compare_revision=False)
            pre.append(Precondition("input_error", name, status, tuple(refs)))
            if status == "not_established":
                c.add("SE6011", f"{path}.error", "; ".join(reasons))
            elif status == "unknown":
                c.add("SE6012", f"{path}.error", "; ".join(reasons))
            continue
        revision = node["method"]["revision"]
        values = [("H2", name, f"{path}.eps", node["eps"]["evidence"])]
        for parent in sorted(node["lipschitz"]):
            edge = node["lipschitz"][parent]
            values.append(
                ("H3", f"{name}<-{parent}", f"{path}.lipschitz.{parent}", edge["evidence"])
            )
        for hypothesis, subject, sub, refs in values:
            status, reasons = _backing(refs, entries, revision, domain)
            pre.append(Precondition(hypothesis, subject, status, tuple(refs)))
            if status == "not_established":
                c.add("SE6011", sub, "; ".join(reasons))
            elif status == "unknown":
                c.add("SE6012", sub, "; ".join(reasons))
        if len(node["lipschitz"]) > 1:
            # H3 as a sum of separate partial constants needs D_v to be a product
            # set or convex (provenance/06_quantitative.md); the cited H3 evidence
            # is taken to state the summed form, which the checker cannot see.
            pre.append(Precondition("domain_product_or_convex", name, "assumed"))
        branches = node["branches"]
        status = branches["status"]
        if status == "none":
            pre.append(Precondition("H4.branches", name, "assumed"))
        elif status == "covered":
            backing, reasons = _backing(branches["evidence"], entries, revision, domain)
            pre.append(Precondition("H4.branches", name, backing, tuple(branches["evidence"])))
            if backing != "established":
                c.add(
                    "SE6012", f"{path}.branches", "branch coverage not shown: " + "; ".join(reasons)
                )
        else:
            pre.append(Precondition("H4.branches", name, "unknown"))
            c.add("SE6012", f"{path}.branches", f"branch status is {status}")
    for part in ("recurrence", "checker"):
        item = document["proof"][part]
        sub = f"$.proof.{part}"
        if item["status"] == "pending":
            pre.append(Precondition(f"{part}_proof", "certificate", "pending"))
            c.add("SE6015", sub, f"formal proof of the {part} is pending")
            continue
        refs = item["evidence"]
        expected = proof_revisions.get(part)
        if expected is None:
            verdicts = [("not", f"no checked-in Lean proof of the {part}")]
        elif not refs:
            verdicts = [("not", "no formal_proof evidence cited")]
        else:
            verdicts = [_proof_usable(entries[r], expected, domain) for r in refs]
        if any(v == "usable" for v, _ in verdicts):
            status = "established"
        elif any(v == "unknown" for v, _ in verdicts):
            status = "unknown"
        else:
            status = "not_established"
        pre.append(Precondition(f"{part}_proof", "certificate", status, tuple(refs)))
        why_not = "; ".join(why for v, why in verdicts if v != "usable")
        if status == "not_established":
            c.add("SE6015", sub, f"proved is claimed without applicable formal_proof: {why_not}")
        elif status == "unknown":
            c.add("SE6012", sub, f"formal proof coverage undecided: {why_not}")


# --- the verdict --------------------------------------------------------------------------


def _verdict(findings: Sequence[Finding]) -> str:
    codes = {f.code for f in findings}
    if codes & _REJECT:
        return CertificateStatus.REJECTED.value
    if codes & _UNKNOWN:
        return CertificateStatus.UNKNOWN.value
    if codes & _HEURISTIC:
        return CertificateStatus.HEURISTIC.value
    return CertificateStatus.CERTIFIED.value


def _report(
    findings: list[Finding],
    *,
    target: str | None = None,
    bounds: Mapping[str, Value] | None = None,
    preconditions: list[Precondition] | None = None,
) -> CertificateReport:
    status = _verdict(findings)
    kind = {"certified": "deterministic_certified", "heuristic": "heuristic"}.get(status)
    rendered = {k: _render(v) for k, v in sorted((bounds or {}).items())}
    return CertificateReport(
        status=status,
        estimate_kind=kind,
        target=target,
        target_bound=rendered.get(target) if target is not None and status != "rejected" else None,
        bounds=rendered if status != "rejected" else {},
        preconditions=tuple(preconditions or ()),
        findings=tuple(findings),
    )


def check_certificate(
    document: object, *, proof_revisions: Mapping[str, str | None] | None = None
) -> CertificateReport:
    """Re-verify a parsed certificate from its own content. Never raises on bad input.

    ``proof_revisions`` maps ``recurrence`` and ``checker`` to the digest a
    ``formal_proof`` record must name (default :data:`PROOF_REVISIONS`); it is
    the caller's setting, never read from the certificate.
    """
    found = structure_problems(document)
    if found:
        return _report(found)
    assert isinstance(document, dict)
    c = _Collector()
    order = _graph_findings(document, c)
    if order is None:
        return _report(c.findings)
    pre = [
        Precondition("H1", "graph", "checked"),
        Precondition("units_and_norm", "graph", "checked"),
    ]
    norm = document["norm"]
    if norm in TRIANGLE_NORMS:
        pre.append(Precondition("triangle_inequality", norm, "checked"))
    else:
        pre.append(Precondition("triangle_inequality", norm, "unknown"))
        c.add(
            "SE6016",
            "$.norm",
            f"norm {norm!r} is not one known to satisfy the triangle inequality "
            f"({', '.join(sorted(TRIANGLE_NORMS))}); the recurrence needs it",
        )
    bounds = _propagate(document, order, c)
    claims = _Collector()
    _compare_claims(document, bounds, claims)
    c.findings.extend(claims.findings)
    if not any(f.code in _REJECT for f in claims.findings):
        pre.append(Precondition("arithmetic", "bounds", "checked"))
    revisions = PROOF_REVISIONS if proof_revisions is None else proof_revisions
    _evidence_findings(document, bounds, c, pre, revisions)
    return _report(c.findings, target=document["target"]["node"], bounds=bounds, preconditions=pre)


def check_certificate_text(
    text: str | bytes, *, proof_revisions: Mapping[str, str | None] | None = None
) -> CertificateReport:
    """Parse JSON strictly (duplicate keys, ``NaN``) and check the certificate."""
    size = len(text.encode("utf-8") if isinstance(text, str) else text)
    if size > MAX_BYTES:
        return _report([Finding("SE1003", "$", f"certificate larger than {MAX_BYTES} bytes")])
    try:
        document = loads_strict(text)
    except YknError as exc:
        return _report([Finding(exc.code, "$", exc.message)])
    except (ValueError, RecursionError) as exc:
        return _report([Finding("SE6001", "$", f"not JSON: {exc}")])
    return check_certificate(document, proof_revisions=proof_revisions)
