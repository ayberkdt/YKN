"""Metadata-only decorators: the vendorable shim of integration mode M1.

Executable specification, not the SDK. A project may copy this single file
(as ``_scimeta.py``) to annotate methods without a runtime dependency.
Decorators return the *same* callable; nothing is wrapped, imported, read
from disk or sent over the network. See provenance/01_citations.md.

Trust boundary: ``metadata_of`` returns an independent copy, but the
``_scimeta`` attribute itself is ordinary Python state and any code in the
process can overwrite it. Runtime metadata is a convenience for introspection,
never evidence; the authoritative record is the static catalog built from source.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

ATTR = "_scimeta"
PROTOCOL_VERSION = "1"

REVIEW_STATUSES = frozenset(
    {"pending", "locator_checked", "equation_read", "mapping_reviewed", "disputed"}
)
RELATIONS = frozenset(
    {"implements", "approximates", "adapts", "uses_constants", "background"}
)

SourceLink = tuple[str, str | None, str, str, str]


def _meta(fn: Callable[..., Any]) -> dict[str, Any]:
    current = getattr(fn, ATTR, None)
    if current is None:
        return {"protocol": PROTOCOL_VERSION, "method": None, "sources": (), "infrastructure": None}
    return dict(current)


def _store(fn: F, meta: dict[str, Any]) -> F:
    try:
        setattr(fn, ATTR, meta)
    except (AttributeError, TypeError) as exc:
        raise TypeError(
            f"cannot attach metadata to {fn!r}; declare it in a sidecar manifest (mode M0)"
        ) from exc
    return fn


def _nonempty(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value.strip()


def source(
    reference_id: str,
    *,
    where: str | None,
    review: str = "pending",
    relation: str = "implements",
    note: str = "",
) -> Callable[[F], F]:
    """Link a callable to a reference. Repeatable; order-independent."""
    reference_id = _nonempty("reference_id", reference_id)
    if where is not None:
        where = _nonempty("where", where)
    if review not in REVIEW_STATUSES:
        raise ValueError(f"invalid review status: {review!r}")
    if relation not in RELATIONS:
        raise ValueError(f"invalid relation: {relation!r}")
    if where is None and review != "pending":
        raise ValueError("a link without a locator can only be 'pending'")
    link: SourceLink = (reference_id, where, review, relation, note)

    def decorate(fn: F) -> F:
        meta = _meta(fn)
        if meta["infrastructure"] is not None:
            raise ValueError("an infrastructure exemption cannot carry sources")
        links: tuple[SourceLink, ...] = meta["sources"]
        for other in links:
            if other == link:
                return fn  # exact duplicate is idempotent
            if other[:2] == link[:2]:
                raise ValueError(f"conflicting links for {reference_id!r} at {where!r}")
        meta["sources"] = tuple(sorted((*links, link), key=repr))
        return _store(fn, meta)

    return decorate


def scientific_method(method_id: str, *, operation: str, **spec: Any) -> Callable[[F], F]:
    """Declare the method identity. Exactly one per callable."""
    method_id = _nonempty("method_id", method_id)
    operation = _nonempty("operation", operation)

    def decorate(fn: F) -> F:
        meta = _meta(fn)
        if meta["method"] is not None:
            raise ValueError("a callable declares exactly one method_id")
        if meta["infrastructure"] is not None:
            raise ValueError("an infrastructure exemption cannot be a scientific method")
        meta["method"] = {"method_id": method_id, "operation": operation, **deepcopy(spec)}
        return _store(fn, meta)

    return decorate


def infrastructure(reason: str) -> Callable[[F], F]:
    """Exempt a public symbol that performs no scientific computation."""
    reason = _nonempty("reason", reason)

    def decorate(fn: F) -> F:
        meta = _meta(fn)
        if meta["method"] is not None or meta["sources"]:
            raise ValueError("a scientific method cannot be exempted as infrastructure")
        meta["infrastructure"] = reason
        return _store(fn, meta)

    return decorate


def metadata_of(fn: Callable[..., Any]) -> dict[str, Any] | None:
    """Return an independent deep copy of the attached metadata, or None."""
    current = getattr(fn, ATTR, None)
    return None if current is None else deepcopy(current)
