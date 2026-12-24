"""The method contract record ``MethodSpec`` and its validator (ROADMAP P2.1).

Field list: provenance/02_contracts.md; format: ``schemas/method.schema.json``.
The runtime validator is written by hand (the base install has no
dependencies, architecture/01_repository.md); ``tests/unit/test_method_spec.py``
keeps it in step with the schema.

:func:`schema_problems` accepts and rejects exactly what the schema accepts and
rejects on the tested example set, except in these documented places, where
it is stricter:

* patterns are applied with :func:`re.fullmatch`, so a trailing newline never
  matches (``jsonschema`` uses ``re.search``, where ``$`` accepts one);
* integers must be JSON integers: ``1.0`` is refused although JSON Schema
  counts it as an integer, because hashed records carry no floats (ADR-0004);
* a requirement may nest at most :data:`MAX_REQUIREMENT_DEPTH` levels.

:func:`cross_field_problems` adds the rules that the schema cannot express:

* every ``claim_id`` belongs to this method (``<method_id>#<name>``);
* condition ids, claim ids, implementation symbols and port names (within
  ``inputs`` and within ``outputs``) are unique;
* a reference and locator pair is cited once: a second, identical link is a
  duplicate, a second, different link a conflict (SE2002);
* a non-executable condition (``A.``) names no checker: only executable
  conditions are evaluated, and only by trusted checkers (SSS-PRV-003).

:func:`validate_method` applies both. A problem whose ``missing`` flag is set is
an absent top-level field; the catalog uses it to tell an incomplete contract
(a method declared only with ``@scientific_method(id, operation=...)``) from an
invalid one.

:meth:`MethodSpec.to_dict` omits optional port and citation fields whose value
is ``null``: absent and ``null`` mean the same there, so a record read back
from its own output compares equal.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from ykn._core.enums import ConditionKind, EvidenceKind, Lifecycle, Relation, Review
from ykn._core.enums import ReviewerIndependence as Independence
from ykn._core.errors import SchemaError
from ykn._core.identifiers import misfit
from ykn._core.scope import plain, too_large, validate_scope

__all__ = [
    "MAX_REQUIREMENT_DEPTH",
    "METHOD_FIELDS",
    "REQUIRED_FIELDS",
    "SCHEMA_VERSION",
    "Citation",
    "Claim",
    "Condition",
    "Constraint",
    "Implementation",
    "MethodSpec",
    "Port",
    "Problem",
    "Requirement",
    "Variable",
    "cross_field_problems",
    "schema_problems",
    "validate_method",
]

#: The ``schema_version`` of a contract without quantitative constraints.
SCHEMA_VERSION: Final = "1.0"
#: The ``schema_version`` a contract needs once a condition declares
#: ``constraints`` (ADR-0013); a 1.0 reader rejects such a contract instead of
#: silently dropping them.
CONSTRAINT_SCHEMA_VERSION: Final = "1.1"
#: The ``schema_version`` a contract needs once a condition declares the
#: ``variables`` of its constraints as named quantities (ADR-0014).
VARIABLE_SCHEMA_VERSION: Final = "1.2"
#: The ``schema_version`` a contract needs once a claim states where it holds (ADR-0041); an
#: older reader refuses it instead of taking the claim for one without a scope.
SCOPE_SCHEMA_VERSION: Final = "1.3"
#: Every accepted ``schema_version`` of ``schemas/method.schema.json``.
SCHEMA_VERSIONS: Final = (
    SCHEMA_VERSION,
    CONSTRAINT_SCHEMA_VERSION,
    VARIABLE_SCHEMA_VERSION,
    SCOPE_SCHEMA_VERSION,
)
#: What a contract holds that needs each later version, and the decision that added it.
_SINCE: Final = {
    CONSTRAINT_SCHEMA_VERSION: "conditions with constraints need '1.1' (ADR-0013)",
    VARIABLE_SCHEMA_VERSION: "conditions with declared variables need '1.2' (ADR-0014)",
    SCOPE_SCHEMA_VERSION: "claims that state a scope need '1.3' (ADR-0041)",
}
#: The domains a declared variable may range over (ADR-0014).
VARIABLE_DOMAINS: Final = ("real", "integer")
#: Most constraints one condition declares, and most variables in one constraint.
MAX_CONSTRAINTS: Final = 16
MAX_TERMS: Final = 8
#: The comparison operators of a constraint.
CONSTRAINT_OPS: Final = ("<", "<=", "==", ">=", ">")
#: Deepest nesting of ``all_of``/``any_of`` accepted (stricter than the schema).
MAX_REQUIREMENT_DEPTH: Final = 32

#: Required top-level fields, in schema order.
REQUIRED_FIELDS: Final = (
    "schema_version",
    "method_id",
    "revision",
    "operation",
    "implementations",
    "citations",
    "inputs",
    "outputs",
    "conditions",
    "required_claims",
    "lifecycle",
)
#: Every named top-level field, in schema order (``x_*`` extensions aside).
METHOD_FIELDS: Final = (
    "schema_version",
    "method_id",
    "revision",
    "operation",
    "summary",
    "implementations",
    "citations",
    "inputs",
    "outputs",
    "conditions",
    "capabilities",
    "limitations",
    "required_claims",
    "lifecycle",
)

_DOTTED: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}$")
_SYMBOL: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_DIGEST: Final = re.compile(r"^sha256:[0-9a-f]{64}$")
_REFERENCE: Final = re.compile(r"^REF-[A-Z0-9]+(-[A-Z0-9]+)*$")
_PORT_NAME: Final = re.compile(r"^[a-z_][a-z0-9_]*$")
_SEMANTIC: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
_CONDITION: Final = re.compile(r"^[AC]\.[a-z][a-z0-9_]*$")
_CHECKER: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_CLAIM: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+#[a-z][a-z0-9_]*$")
_EXTENSION: Final = re.compile(r"^x_[a-z0-9_]+$")
_VARIABLE: Final = re.compile(r"^[a-z][a-z0-9_]*$")

_REVIEWS: Final = frozenset(m.value for m in Review)
_INDEPENDENCE: Final = frozenset(m.value for m in Independence)
_RELATIONS: Final = frozenset(m.value for m in Relation)
_KINDS: Final = frozenset(m.value for m in ConditionKind)
_LIFECYCLES: Final = frozenset(m.value for m in Lifecycle)
_EVIDENCE: Final = frozenset(m.value for m in EvidenceKind)


@dataclass(frozen=True, slots=True)
class Problem:
    """One reason a record is not a valid ``MethodSpec``.

    ``path`` is a JSONPath-like location (``$.conditions[0].id``); ``missing``
    is true only for an absent required top-level field.
    """

    path: str
    message: str
    missing: bool = False

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


# --- primitive checks (JSON Schema semantics, see the module docstring) -------------


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _string(
    out: list[Problem],
    path: str,
    value: object,
    *,
    min_len: int = 0,
    max_len: int | None = None,
    pattern: re.Pattern[str] | None = None,
    nullable: bool = False,
) -> None:
    if value is None and nullable:
        return
    if not isinstance(value, str):
        out.append(Problem(path, "expected a string" + (" or null" if nullable else "")))
        return
    if len(value) < min_len:
        out.append(Problem(path, f"shorter than {min_len} character(s)"))
    if max_len is not None and len(value) > max_len:
        out.append(Problem(path, f"longer than {max_len} characters"))
    if pattern is not None and pattern.fullmatch(value) is None:
        out.append(Problem(path, misfit(value, pattern.pattern)))


def _enum(out: list[Problem], path: str, value: object, allowed: frozenset[str]) -> None:
    if not isinstance(value, str) or value not in allowed:
        out.append(Problem(path, f"{value!r} is not one of {sorted(allowed)}"))


def _object(
    out: list[Problem],
    path: str,
    value: object,
    required: Sequence[str],
    allowed: Sequence[str],
) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        out.append(Problem(path, "expected an object"))
        return None
    for key in required:
        if key not in value:
            out.append(Problem(path, f"missing required field {key!r}"))
    for key in sorted(value, key=str):
        if key not in allowed:
            out.append(Problem(path, f"unexpected field {key!r}"))
    return value


def _array(
    out: list[Problem], path: str, value: object, *, min_items: int = 0, max_items: int
) -> list[Any] | None:
    if not isinstance(value, list):
        out.append(Problem(path, "expected an array"))
        return None
    if len(value) < min_items:
        out.append(Problem(path, f"fewer than {min_items} item(s)"))
    if len(value) > max_items:
        out.append(Problem(path, f"more than {max_items} items"))
    return value


# --- parts ---------------------------------------------------------------------------


def _implementation(out: list[Problem], path: str, item: object) -> None:
    obj = _object(out, path, item, ("symbol", "backend", "source_digest"), _IMPL_FIELDS)
    if obj is None:
        return
    if "symbol" in obj:
        _string(out, f"{path}.symbol", obj["symbol"], max_len=300, pattern=_SYMBOL)
    if "backend" in obj:
        _string(out, f"{path}.backend", obj["backend"], min_len=1, max_len=40)
    if "source_digest" in obj:
        _string(out, f"{path}.source_digest", obj["source_digest"], pattern=_DIGEST, nullable=True)


_IMPL_FIELDS: Final = ("symbol", "backend", "source_digest")
_CITATION_FIELDS: Final = (
    "reference_id",
    "locator",
    "review",
    "reviewer_independence",
    "relation",
    "equation_id",
    "note",
)


def _citation(out: list[Problem], path: str, item: object) -> None:
    required = ("reference_id", "locator", "review", "relation")
    obj = _object(out, path, item, required, _CITATION_FIELDS)
    if obj is None:
        return
    if "reference_id" in obj:
        _string(out, f"{path}.reference_id", obj["reference_id"], max_len=80, pattern=_REFERENCE)
    if "locator" in obj:
        _string(out, f"{path}.locator", obj["locator"], min_len=1, max_len=200, nullable=True)
    if "review" in obj:
        _enum(out, f"{path}.review", obj["review"], _REVIEWS)
    if "reviewer_independence" in obj:
        _enum(out, f"{path}.reviewer_independence", obj["reviewer_independence"], _INDEPENDENCE)
    if "relation" in obj:
        _enum(out, f"{path}.relation", obj["relation"], _RELATIONS)
    if "equation_id" in obj:
        _string(out, f"{path}.equation_id", obj["equation_id"], max_len=120, nullable=True)
    if "note" in obj:
        _string(out, f"{path}.note", obj["note"], max_len=500)
    # if locator is null then review is pending (the schema's if/then)
    if obj.get("locator", 0) is None and "review" in obj and obj["review"] != "pending":
        out.append(Problem(f"{path}.review", "a citation without a locator can only be 'pending'"))


_PORT_FIELDS: Final = ("name", "semantic", "shape", "unit", "frame", "dtype", "mutated")


def _port(out: list[Problem], path: str, item: object) -> None:
    obj = _object(out, path, item, ("name", "semantic", "shape"), _PORT_FIELDS)
    if obj is None:
        return
    if "name" in obj:
        _string(out, f"{path}.name", obj["name"], max_len=80, pattern=_PORT_NAME)
    if "semantic" in obj:
        _string(out, f"{path}.semantic", obj["semantic"], max_len=160, pattern=_SEMANTIC)
    if "shape" in obj:
        shape = _array(out, f"{path}.shape", obj["shape"], max_items=8)
        for i, axis in enumerate(shape or ()):
            if not (isinstance(axis, str) or _is_int(axis)):
                out.append(Problem(f"{path}.shape[{i}]", "expected a string or an integer"))
    for key, limit in (("unit", 40), ("frame", 80), ("dtype", 40)):
        if key in obj:
            _string(out, f"{path}.{key}", obj[key], max_len=limit, nullable=True)
    if "mutated" in obj and not isinstance(obj["mutated"], bool):
        out.append(Problem(f"{path}.mutated", "expected a boolean"))


_CONDITION_FIELDS: Final = ("id", "kind", "description", "checker")
_CONDITION_ALLOWED: Final = (*_CONDITION_FIELDS, "constraints", "variables")
_CONSTRAINT_FIELDS: Final = ("terms", "op", "value")
_VARIABLE_FIELDS: Final = ("quantity", "unit", "domain")


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _constraint(out: list[Problem], path: str, item: object) -> None:
    obj = _object(out, path, item, _CONSTRAINT_FIELDS, _CONSTRAINT_FIELDS)
    if obj is None:
        return
    if "terms" in obj:
        terms = obj["terms"]
        if not isinstance(terms, dict) or not 1 <= len(terms) <= MAX_TERMS:
            out.append(
                Problem(f"{path}.terms", f"expected an object of 1 to {MAX_TERMS} variables")
            )
        else:
            for name in sorted(terms, key=str):
                if not isinstance(name, str) or _VARIABLE.fullmatch(name) is None:
                    out.append(Problem(f"{path}.terms", f"{name!r} is not a variable name"))
                elif not _number(terms[name]) or terms[name] == 0:
                    out.append(
                        Problem(f"{path}.terms.{name}", "a coefficient is a finite non-zero number")
                    )
    if "op" in obj:
        _enum(out, f"{path}.op", obj["op"], frozenset(CONSTRAINT_OPS))
    if "value" in obj and not _number(obj["value"]):
        out.append(Problem(f"{path}.value", "expected a finite number"))


def _variables(out: list[Problem], path: str, item: object, used: set[str]) -> None:
    if not isinstance(item, dict) or not 1 <= len(item) <= MAX_TERMS * MAX_CONSTRAINTS:
        out.append(Problem(path, "expected an object of declared variables"))
        return
    for name in sorted(item, key=str):
        where = f"{path}.{name}"
        if not isinstance(name, str) or _VARIABLE.fullmatch(name) is None:
            out.append(Problem(path, f"{name!r} is not a variable name"))
            continue
        if name not in used:
            out.append(Problem(where, "declared but used by no constraint of this condition"))
        obj = _object(out, where, item[name], ("quantity",), _VARIABLE_FIELDS)
        if obj is None:
            continue
        if "quantity" in obj:
            _string(out, f"{where}.quantity", obj["quantity"], max_len=160, pattern=_DOTTED)
        if "unit" in obj:
            _string(out, f"{where}.unit", obj["unit"], max_len=40, nullable=True)
        if "domain" in obj:
            _enum(out, f"{where}.domain", obj["domain"], frozenset(VARIABLE_DOMAINS))


def schema_version_for(conditions: object, claims: object = None) -> str:
    """The ``schema_version`` a contract with these ``conditions`` and ``claims`` needs."""

    def some(items: object, field_name: str) -> bool:
        return isinstance(items, list) and any(
            isinstance(item, dict) and field_name in item for item in items
        )

    if some(claims, "scope"):
        return SCOPE_SCHEMA_VERSION
    if some(conditions, "variables"):
        return VARIABLE_SCHEMA_VERSION
    return CONSTRAINT_SCHEMA_VERSION if some(conditions, "constraints") else SCHEMA_VERSION


def _condition(out: list[Problem], path: str, item: object) -> None:
    obj = _object(out, path, item, _CONDITION_FIELDS, _CONDITION_ALLOWED)
    if obj is None:
        return
    if "constraints" in obj:
        items = _array(
            out, f"{path}.constraints", obj["constraints"], min_items=1, max_items=MAX_CONSTRAINTS
        )
        for i, constraint in enumerate(items or ()):
            _constraint(out, f"{path}.constraints[{i}]", constraint)
    if "variables" in obj:
        used = {
            name
            for c in obj.get("constraints") or ()
            if isinstance(c, dict) and isinstance(c.get("terms"), dict)
            for name in c["terms"]
        }
        _variables(out, f"{path}.variables", obj["variables"], used)
    if "id" in obj:
        _string(out, f"{path}.id", obj["id"], max_len=80, pattern=_CONDITION)
    if "kind" in obj:
        _enum(out, f"{path}.kind", obj["kind"], _KINDS)
    if "description" in obj:
        _string(out, f"{path}.description", obj["description"], min_len=1, max_len=500)
    if "checker" in obj:
        _string(
            out, f"{path}.checker", obj["checker"], max_len=120, pattern=_CHECKER, nullable=True
        )
    # if kind is executable: checker is a string and id starts with C.; else id starts with A.
    executable = obj.get("kind", "executable") == "executable"
    identifier = obj.get("id")
    if executable:
        if "checker" in obj and not isinstance(obj["checker"], str):
            out.append(Problem(f"{path}.checker", "an executable condition names its checker"))
        if isinstance(identifier, str) and not identifier.startswith("C."):
            out.append(Problem(f"{path}.id", "an executable condition id starts with 'C.'"))
    elif isinstance(identifier, str) and not identifier.startswith("A."):
        out.append(Problem(f"{path}.id", "a non-executable condition id starts with 'A.'"))


def _requirement(out: list[Problem], path: str, item: object, depth: int) -> None:
    if depth > MAX_REQUIREMENT_DEPTH:
        out.append(Problem(path, f"requirements nest deeper than {MAX_REQUIREMENT_DEPTH} levels"))
        return
    if (
        not isinstance(item, dict)
        or len(item) != 1
        or not set(item)
        <= {
            "kind",
            "all_of",
            "any_of",
        }
    ):
        out.append(Problem(path, "a requirement is exactly one of kind, all_of or any_of"))
        return
    ((key, value),) = item.items()
    if key == "kind":
        _enum(out, f"{path}.kind", value, _EVIDENCE)
        return
    items = _array(out, f"{path}.{key}", value, min_items=1, max_items=16)
    for i, sub in enumerate(items or ()):
        _requirement(out, f"{path}.{key}[{i}]", sub, depth + 1)


_CLAIM_FIELDS: Final = ("claim_id", "proposition", "requirement", "scope")


def _claim(out: list[Problem], path: str, item: object) -> None:
    obj = _object(out, path, item, _CLAIM_FIELDS[:3], _CLAIM_FIELDS)
    if obj is None:
        return
    if "claim_id" in obj:
        _string(out, f"{path}.claim_id", obj["claim_id"], max_len=200, pattern=_CLAIM)
    if "proposition" in obj:
        _string(out, f"{path}.proposition", obj["proposition"], min_len=1, max_len=1000)
    if "requirement" in obj:
        _requirement(out, f"{path}.requirement", obj["requirement"], 1)
    if "scope" in obj:
        scope = plain(obj["scope"]) if isinstance(obj["scope"], dict) else obj["scope"]
        try:
            validate_scope(scope)
        except ValueError as exc:
            out.append(Problem(f"{path}.scope", str(exc)))
        else:
            if (why := too_large(scope)) is not None:
                out.append(Problem(f"{path}.scope", why))


def schema_problems(document: object) -> list[Problem]:
    """Every way ``document`` fails ``schemas/method.schema.json`` (see the module notes)."""
    out: list[Problem] = []
    if not isinstance(document, dict):
        return [Problem("$", "expected an object")]
    for key in REQUIRED_FIELDS:
        if key not in document:
            out.append(Problem(f"$.{key}", "missing required field", missing=True))
    for key in sorted(document, key=str):
        if key not in METHOD_FIELDS and not (
            isinstance(key, str) and _EXTENSION.fullmatch(key) is not None
        ):
            out.append(Problem("$", f"unexpected field {key!r}"))
    doc = document
    if "schema_version" in doc and doc["schema_version"] not in SCHEMA_VERSIONS:
        out.append(
            Problem(
                "$.schema_version",
                f"expected one of {list(SCHEMA_VERSIONS)}",
            )
        )
    elif "schema_version" in doc:
        needed = schema_version_for(doc.get("conditions"), doc.get("required_claims"))
        if SCHEMA_VERSIONS.index(doc["schema_version"]) < SCHEMA_VERSIONS.index(needed):
            out.append(Problem("$.schema_version", _SINCE[needed]))
    for key in ("method_id", "operation"):
        if key in doc:
            _string(out, f"$.{key}", doc[key], max_len=160, pattern=_DOTTED)
    if "revision" in doc and not (_is_int(doc["revision"]) and doc["revision"] >= 1):
        out.append(Problem("$.revision", "expected an integer of at least 1"))
    if "summary" in doc:
        _string(out, "$.summary", doc["summary"], min_len=1, max_len=200)
    parts: tuple[tuple[str, int, int, Any], ...] = (
        ("implementations", 0, 32, _implementation),
        ("citations", 0, 64, _citation),
        ("inputs", 0, 64, _port),
        ("outputs", 1, 64, _port),
        ("conditions", 0, 64, _condition),
        ("required_claims", 0, 32, _claim),
    )
    for key, low, high, check in parts:
        if key in doc:
            items = _array(out, f"$.{key}", doc[key], min_items=low, max_items=high)
            for i, item in enumerate(items or ()):
                check(out, f"$.{key}[{i}]", item)
    if "capabilities" in doc:
        caps = doc["capabilities"]
        if not isinstance(caps, dict):
            out.append(Problem("$.capabilities", "expected an object"))
        else:
            if len(caps) > 32:
                out.append(Problem("$.capabilities", "more than 32 properties"))
            for name in sorted(caps, key=str):
                value = caps[name]
                if not (isinstance(value, bool | str) or _is_int(value)):
                    out.append(
                        Problem(f"$.capabilities.{name}", "expected a boolean, integer or string")
                    )
    if "limitations" in doc:
        items = _array(out, "$.limitations", doc["limitations"], max_items=32)
        for i, item in enumerate(items or ()):
            _string(out, f"$.limitations[{i}]", item, min_len=1, max_len=500)
    if "lifecycle" in doc:
        _enum(out, "$.lifecycle", doc["lifecycle"], _LIFECYCLES)
    return out


def _dicts(document: Mapping[str, Any], key: str) -> list[tuple[int, dict[str, Any]]]:
    value = document.get(key)
    if not isinstance(value, list):
        return []
    return [(i, item) for i, item in enumerate(value) if isinstance(item, dict)]


def _unique(out: list[Problem], document: Mapping[str, Any], key: str, name: str) -> None:
    seen: dict[object, int] = {}
    for i, item in _dicts(document, key):
        value = item.get(name)
        if not isinstance(value, str):
            continue
        if value in seen:
            out.append(
                Problem(
                    f"$.{key}[{i}].{name}", f"duplicate {value!r} (also $.{key}[{seen[value]}])"
                )
            )
        else:
            seen[value] = i


def cross_field_problems(document: object) -> list[Problem]:
    """The rules between fields that the schema cannot express (module notes)."""
    if not isinstance(document, dict):
        return []
    out: list[Problem] = []
    method_id = document.get("method_id")
    for i, claim in _dicts(document, "required_claims"):
        claim_id = claim.get("claim_id")
        if (
            isinstance(method_id, str)
            and isinstance(claim_id, str)
            and "#" in claim_id
            and claim_id.partition("#")[0] != method_id
        ):
            out.append(
                Problem(
                    f"$.required_claims[{i}].claim_id",
                    f"{claim_id!r} does not belong to method {method_id!r}",
                )
            )
    _unique(out, document, "conditions", "id")
    _unique(out, document, "required_claims", "claim_id")
    _unique(out, document, "implementations", "symbol")
    _unique(out, document, "inputs", "name")
    _unique(out, document, "outputs", "name")
    links: dict[tuple[str, object], tuple[int, dict[str, Any]]] = {}
    for i, link in _dicts(document, "citations"):
        reference_id, locator = link.get("reference_id"), link.get("locator")
        if not isinstance(reference_id, str) or not isinstance(locator, str | None):
            continue
        pair = (reference_id, locator)
        if pair in links:
            first, other = links[pair]
            what = "duplicate link" if other == link else "conflicting links (SE2002)"
            out.append(
                Problem(
                    f"$.citations[{i}]",
                    f"{what} for {reference_id} at {locator!r} (also $.citations[{first}])",
                )
            )
        else:
            links[pair] = (i, link)
    for i, condition in _dicts(document, "conditions"):
        if condition.get("kind") != "executable" and condition.get("checker") is not None:
            out.append(
                Problem(
                    f"$.conditions[{i}].checker",
                    "only an executable condition names a checker; this one is not run",
                )
            )
    return out


def validate_method(document: object) -> list[Problem]:
    """Schema and cross-field problems of ``document``; empty when it is valid."""
    return schema_problems(document) + cross_field_problems(document)


# --- the record ----------------------------------------------------------------------


def _optional(out: dict[str, Any], key: str, value: object) -> None:
    if value is not None:
        out[key] = value


@dataclass(frozen=True, slots=True)
class Implementation:
    """Import symbol, backend and source digest of one implementation."""

    symbol: str
    backend: str
    source_digest: str | None

    def to_dict(self) -> dict[str, Any]:
        return {"symbol": self.symbol, "backend": self.backend, "source_digest": self.source_digest}


@dataclass(frozen=True, slots=True)
class Citation:
    """A citation link of the contract (provenance/01_citations.md)."""

    reference_id: str
    locator: str | None
    review: str
    relation: str
    reviewer_independence: str | None = None
    equation_id: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "reference_id": self.reference_id,
            "locator": self.locator,
            "review": self.review,
            "relation": self.relation,
        }
        _optional(out, "reviewer_independence", self.reviewer_independence)
        _optional(out, "equation_id", self.equation_id)
        _optional(out, "note", self.note)
        return out


@dataclass(frozen=True, slots=True)
class Port:
    """A semantic input or output: type, shape axes, unit, frame, dtype, mutation."""

    name: str
    semantic: str
    shape: tuple[str | int, ...]
    unit: str | None = None
    frame: str | None = None
    dtype: str | None = None
    mutated: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "semantic": self.semantic,
            "shape": list(self.shape),
        }
        _optional(out, "unit", self.unit)
        _optional(out, "frame", self.frame)
        _optional(out, "dtype", self.dtype)
        _optional(out, "mutated", self.mutated)
        return out


@dataclass(frozen=True, slots=True)
class Constraint:
    """A linear constraint ``sum(coefficient * variable) op value`` (ADR-0013).

    Variables are named per condition; what a name stands for is declared in
    the condition's ``variables`` (ADR-0014). ``terms`` is sorted by variable
    name.
    """

    terms: tuple[tuple[str, int | float], ...]
    op: str
    value: int | float

    @classmethod
    def from_dict(cls, item: Mapping[str, Any]) -> Constraint:
        return cls(tuple(sorted(item["terms"].items())), item["op"], item["value"])

    def to_dict(self) -> dict[str, Any]:
        return {"terms": dict(self.terms), "op": self.op, "value": self.value}

    def __str__(self) -> str:
        parts = []
        for name, coefficient in self.terms:
            sign = "-" if coefficient < 0 else "+"
            size = abs(coefficient)
            factor = "" if size == 1 else f"{size:g}*"
            parts.append(f"{sign} {factor}{name}")
        text = " ".join(parts).removeprefix("+ ")
        if text.startswith("- "):
            text = "-" + text[2:]
        return f"{text} {self.op} {self.value:g}"


@dataclass(frozen=True, slots=True)
class Variable:
    """What a constraint variable stands for (ADR-0014).

    Two variables are the same quantity only when they name the same
    ``quantity``; the variable name itself carries no meaning across
    conditions. ``unit`` is compared as written; ``domain`` is ``real`` or
    ``integer``.
    """

    quantity: str
    unit: str | None = None
    domain: str = "real"

    @classmethod
    def from_dict(cls, item: Mapping[str, Any]) -> Variable:
        return cls(item["quantity"], item.get("unit"), item.get("domain", "real"))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"quantity": self.quantity}
        _optional(out, "unit", self.unit)
        if self.domain != "real":
            out["domain"] = self.domain
        return out


@dataclass(frozen=True, slots=True)
class Condition:
    """A condition: id, kind, description, (executable only) checker id,
    (ADR-0013) optional quantitative constraints and (ADR-0014) the quantities
    their variables stand for."""

    id: str
    kind: ConditionKind
    description: str
    checker: str | None
    constraints: tuple[Constraint, ...] = ()
    variables: tuple[tuple[str, Variable], ...] = ()

    @property
    def executable(self) -> bool:
        return self.kind is ConditionKind.EXECUTABLE

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "description": self.description,
            "checker": self.checker,
            **(
                {"constraints": [c.to_dict() for c in self.constraints]} if self.constraints else {}
            ),
            **(
                {"variables": {name: v.to_dict() for name, v in self.variables}}
                if self.variables
                else {}
            ),
        }


@dataclass(frozen=True, slots=True)
class Requirement:
    """An evidence requirement: a kind leaf, or an ``all_of``/``any_of`` node."""

    kind: EvidenceKind | None = None
    all_of: tuple[Requirement, ...] = ()
    any_of: tuple[Requirement, ...] = ()

    @classmethod
    def from_dict(cls, item: Mapping[str, Any]) -> Requirement:
        if "kind" in item:
            return cls(kind=EvidenceKind(item["kind"]))
        if "all_of" in item:
            return cls(all_of=tuple(cls.from_dict(sub) for sub in item["all_of"]))
        return cls(any_of=tuple(cls.from_dict(sub) for sub in item["any_of"]))

    def to_dict(self) -> dict[str, Any]:
        if self.kind is not None:
            return {"kind": self.kind.value}
        if self.all_of:
            return {"all_of": [sub.to_dict() for sub in self.all_of]}
        return {"any_of": [sub.to_dict() for sub in self.any_of]}


@dataclass(frozen=True, slots=True)
class Claim:
    """A required claim: id, proposition, evidence requirement and where it is to hold.

    ``scope`` is ``None`` when the contract does not say it; a claim file can (ADR-0041).
    """

    claim_id: str
    proposition: str
    requirement: Requirement
    scope: Mapping[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "claim_id": self.claim_id,
            "proposition": self.proposition,
            "requirement": self.requirement.to_dict(),
        }
        if self.scope is not None:
            out["scope"] = _thaw(self.scope)
        return out


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


@dataclass(frozen=True, slots=True)
class MethodSpec:
    """A validated method contract (``schemas/method.schema.json``).

    Build one with :meth:`from_dict`, which runs :func:`validate_method` and
    raises :class:`ykn._core.errors.SchemaError` (``SE1001``) listing every
    problem. :meth:`to_dict` returns a record that validates again; an absent
    optional field and a ``null`` one are the same (the optional nullable
    fields are written only when set).
    """

    method_id: str
    revision: int
    operation: str
    implementations: tuple[Implementation, ...]
    citations: tuple[Citation, ...]
    inputs: tuple[Port, ...]
    outputs: tuple[Port, ...]
    conditions: tuple[Condition, ...]
    required_claims: tuple[Claim, ...]
    lifecycle: Lifecycle
    summary: str | None = None
    capabilities: tuple[tuple[str, bool | int | str], ...] = ()
    limitations: tuple[str, ...] = ()
    has_capabilities: bool = False
    has_limitations: bool = False
    extensions: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_dict(cls, document: object) -> MethodSpec:
        problems = validate_method(document)
        if problems:
            shown = "; ".join(str(p) for p in problems[:10])
            more = f" (and {len(problems) - 10} more)" if len(problems) > 10 else ""
            raise SchemaError(f"not a valid MethodSpec: {shown}{more}")
        assert isinstance(document, dict)
        doc = document

        def ports(key: str) -> tuple[Port, ...]:
            return tuple(
                Port(
                    name=p["name"],
                    semantic=p["semantic"],
                    shape=tuple(p["shape"]),
                    unit=p.get("unit"),
                    frame=p.get("frame"),
                    dtype=p.get("dtype"),
                    mutated=p.get("mutated"),
                )
                for p in doc[key]
            )

        return cls(
            method_id=doc["method_id"],
            revision=doc["revision"],
            operation=doc["operation"],
            implementations=tuple(
                Implementation(i["symbol"], i["backend"], i["source_digest"])
                for i in doc["implementations"]
            ),
            citations=tuple(
                Citation(
                    reference_id=c["reference_id"],
                    locator=c["locator"],
                    review=c["review"],
                    relation=c["relation"],
                    reviewer_independence=c.get("reviewer_independence"),
                    equation_id=c.get("equation_id"),
                    note=c.get("note"),
                )
                for c in doc["citations"]
            ),
            inputs=ports("inputs"),
            outputs=ports("outputs"),
            conditions=tuple(
                Condition(
                    c["id"],
                    ConditionKind(c["kind"]),
                    c["description"],
                    c["checker"],
                    tuple(Constraint.from_dict(k) for k in c.get("constraints", ())),
                    tuple(
                        (name, Variable.from_dict(v))
                        for name, v in sorted((c.get("variables") or {}).items())
                    ),
                )
                for c in doc["conditions"]
            ),
            required_claims=tuple(
                Claim(
                    c["claim_id"],
                    c["proposition"],
                    Requirement.from_dict(c["requirement"]),
                    _freeze(plain(c["scope"])) if "scope" in c else None,
                )
                for c in doc["required_claims"]
            ),
            lifecycle=Lifecycle(doc["lifecycle"]),
            summary=doc.get("summary"),
            capabilities=tuple(sorted(doc.get("capabilities", {}).items())),
            limitations=tuple(doc.get("limitations", ())),
            has_capabilities="capabilities" in doc,
            has_limitations="limitations" in doc,
            extensions=MappingProxyType(
                {k: _freeze(v) for k, v in sorted(doc.items()) if k.startswith("x_")}
            ),
            schema_version=doc["schema_version"],
        )

    def capability(self, name: str) -> bool | int | str | None:
        """The declared value of capability ``name``, or ``None`` if it is not declared."""
        return dict(self.capabilities).get(name)

    def condition(self, condition_id: str) -> Condition | None:
        return next((c for c in self.conditions if c.id == condition_id), None)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "method_id": self.method_id,
            "revision": self.revision,
            "operation": self.operation,
        }
        _optional(out, "summary", self.summary)
        out["implementations"] = [i.to_dict() for i in self.implementations]
        out["citations"] = [c.to_dict() for c in self.citations]
        out["inputs"] = [p.to_dict() for p in self.inputs]
        out["outputs"] = [p.to_dict() for p in self.outputs]
        out["conditions"] = [c.to_dict() for c in self.conditions]
        if self.has_capabilities or self.capabilities:
            out["capabilities"] = dict(self.capabilities)
        if self.has_limitations or self.limitations:
            out["limitations"] = list(self.limitations)
        out["required_claims"] = [c.to_dict() for c in self.required_claims]
        out["lifecycle"] = self.lifecycle.value
        for key, value in self.extensions.items():
            out[key] = _thaw(value)
        return out
