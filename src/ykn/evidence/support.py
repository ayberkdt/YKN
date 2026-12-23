"""Evidence requirements and derived claim support (provenance/04_evidence.md, SSS-PRV-005).

A requirement is one of::

    {"kind": "<evidence kind>"}          a leaf
    {"all_of": [requirement, ...]}       nonempty conjunction
    {"any_of": [requirement, ...]}       nonempty disjunction

Each node has exactly one form: a second key would otherwise be silently
ignored, and an empty conjunction would be satisfied by no evidence at all.

Support is derived, never stored (architecture/03_data_model.md):

=================================================  ===========================  ===================
requirement met by applicable ``pass`` records     ``fail`` in the target       ``support``
=================================================  ===========================  ===================
yes                                                no                           ``supported``
yes                                                yes, or perhaps              ``review_required``
no                                                 yes                          ``contradicted``
no                                                 no, or perhaps               ``unsupported``
=================================================  ===========================  ===================

An evidence item here is a mapping with ``kind``, ``outcome`` and
``applicability``; an optional ``disputed`` flag marks a record with an open
dispute event. A disputed applicable ``pass`` still counts towards the
requirement, but a claim it helps to satisfy is ``review_required``: positive
and negative signals conflict and a person has to decide.

The ``applicability`` of a ``fail`` says whether the failure lies in the claim's
target, not whether the record covers it (ADR-0022;
:func:`ykn.evidence.regions.refutes`): one failing case refutes a claim about every
case. A ``fail`` whose applicability is ``unknown`` may lie in the target. It never
makes a claim ``contradicted``, but a claim that would be ``supported`` is
``review_required`` until someone finds out where it failed.

The other half of the same reading (ADR-0032): a claim about every case of its target is
shown when the target is cut into parts and each part has everything the requirement asks
for. A counted ``pass`` whose scope holds some parts and not the whole target is
``partial``; :func:`claim_status` is given the parts and the records that cover each
(:func:`ykn.evidence.regions.parts`). Within one part nothing is joined: a record covers a
part in every dimension or does not cover it. A kind whose passes hold every part between
them is not missing, whatever else keeps the claim from being shown (:func:`held_between`).

Ported from ``prototypes/claims.py`` (ROADMAP P3.3).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any, Final

from ykn._core.enums import EvidenceKind
from ykn.evidence.regions import parts as cut_target

__all__ = [
    "MAX_DEPTH",
    "PARTIAL",
    "Requirement",
    "claim_status",
    "held_between",
    "leaf_kinds",
    "met_by",
    "met_in_parts",
    "met_over",
    "obligations",
    "satisfied",
    "validate_requirement",
]

Requirement = Mapping[str, Any]

#: Deepest nesting accepted.
MAX_DEPTH: Final = 32
_KINDS: Final = frozenset(k.value for k in EvidenceKind)


def validate_requirement(requirement: object, *, known_kinds: bool = False, depth: int = 1) -> None:
    """Raise :class:`ValueError` unless ``requirement`` is well formed.

    With ``known_kinds`` a leaf must name one of the evidence kinds of the data model.
    """
    if depth > MAX_DEPTH:
        raise ValueError(f"requirements nest deeper than {MAX_DEPTH} levels")
    # Exactly one form per node: a second key would be silently ignored otherwise.
    if not isinstance(requirement, Mapping) or len(requirement) != 1:
        raise ValueError(f"a requirement has exactly one of kind, all_of, any_of: {requirement!r}")
    if "kind" in requirement:
        kind = requirement["kind"]
        if not isinstance(kind, str) or not kind:
            raise ValueError(f"'kind' is a nonempty string: {kind!r}")
        if known_kinds and kind not in _KINDS:
            raise ValueError(f"unknown evidence kind {kind!r}")
        return
    for form in ("all_of", "any_of"):
        if form in requirement:
            parts = requirement[form]
            # An empty conjunction would be vacuously satisfied: support with no evidence.
            # A frozen claim holds its lists as tuples (ykn.evidence.records).
            if not (isinstance(parts, list | tuple) and parts):
                raise ValueError(f"'{form}' is a nonempty list of requirements")
            for part in parts:
                validate_requirement(part, known_kinds=known_kinds, depth=depth + 1)
            return
    raise ValueError(f"unknown requirement form: {requirement!r}")


def leaf_kinds(requirement: Requirement) -> list[str]:
    """The evidence kinds named by the leaves of ``requirement``, sorted, without repeats."""
    validate_requirement(requirement)
    out: set[str] = set()

    def walk(node: Requirement) -> None:
        if "kind" in node:
            out.add(node["kind"])
        else:
            for part in node.get("all_of", node.get("any_of", [])):
                walk(part)

    walk(requirement)
    return sorted(out)


#: Applicability of a passing record that holds some parts of the target, not all of it.
PARTIAL: Final = "partial"
#: Applicability of a record whose place relative to the target is not known. The native
#: kernel says ``scope_unknown`` where the scopes cannot be compared.
_PLACE_UNKNOWN: Final = frozenset({"unknown", "scope_unknown"})


def _counts(item: Mapping[str, Any]) -> bool:
    return bool(item["applicability"] == "applicable")


def _satisfied(
    requirement: Requirement, evidence: Sequence[Mapping[str, Any]], held: Collection[str]
) -> tuple[bool, list[str]]:
    if "kind" in requirement:
        kind = requirement["kind"]
        same = [e for e in evidence if e["kind"] == kind]
        if kind in held or any(_counts(e) and e["outcome"] == "pass" for e in same):
            return True, []
        if not same:
            return False, [f"{kind}: missing"]
        states = sorted({f"{e['outcome']}/{e['applicability']}" for e in same})
        return False, [f"{kind}: {', '.join(states)}"]
    if "all_of" in requirement:
        parts = [_satisfied(r, evidence, held) for r in requirement["all_of"]]
        return all(ok for ok, _ in parts), [m for ok, miss in parts if not ok for m in miss]
    parts = [_satisfied(r, evidence, held) for r in requirement["any_of"]]
    if any(ok for ok, _ in parts):
        return True, []
    return False, [m for _, miss in parts for m in miss]


def satisfied(
    requirement: Requirement,
    evidence: Sequence[Mapping[str, Any]],
    held: Collection[str] = (),
) -> tuple[bool, list[str]]:
    """Return ``(satisfied, descriptions of the unmet leaves)``.

    A leaf is met by one applicable ``pass`` of its kind, or when its kind is in ``held``
    (:func:`held_between`). An unmet leaf is described as ``"<kind>: missing"`` or by the
    sorted ``outcome/applicability`` pairs of the records of that kind
    (``"independent_numerical_test: pass/stale"``).
    """
    validate_requirement(requirement)
    return _satisfied(requirement, evidence, held)


def met_by(requirement: Requirement, kinds: Collection[str]) -> bool:
    """Whether applicable passes of exactly these ``kinds`` meet a (validated) requirement."""
    if "kind" in requirement:
        return requirement["kind"] in kinds
    if "all_of" in requirement:
        return all(met_by(r, kinds) for r in requirement["all_of"])
    return any(met_by(r, kinds) for r in requirement["any_of"])


def _kinds_by_part(
    evidence: Sequence[Mapping[str, Any]], parts: Sequence[Collection[int]]
) -> set[frozenset[str]]:
    return {
        frozenset(str(evidence[i]["kind"]) for i in part if evidence[i]["outcome"] == "pass")
        for part in parts
    }


def held_between(
    evidence: Sequence[Mapping[str, Any]], parts: Sequence[Collection[int]]
) -> frozenset[str]:
    """The kinds whose passes hold every one of ``parts``, as :func:`met_in_parts` takes them."""
    kinds = _kinds_by_part(evidence, parts)
    return frozenset.intersection(*kinds) if kinds else frozenset()


def met_in_parts(
    requirement: Requirement,
    evidence: Sequence[Mapping[str, Any]],
    parts: Sequence[Collection[int]],
) -> bool:
    """Whether every part of the target has all the requirement asks for (ADR-0032).

    ``parts`` lists, for each part, the indices of the ``evidence`` items whose scopes cover
    it. Only passes count. ``False`` when no parts are given: nothing was cut.
    """
    validate_requirement(requirement)
    held = _kinds_by_part(evidence, parts)
    return bool(held) and all(met_by(requirement, kinds) for kinds in held)


def met_over(
    requirement: Requirement, target: Mapping[str, Any], records: Sequence[Mapping[str, Any]]
) -> tuple[bool, list[str]]:
    """``(met, unmet leaves)`` for passing ``records`` with a ``scope``, over a ``target``.

    A record labelled ``applicable`` holds the whole target; when those do not suffice, the
    target is cut into parts and every part is asked (ADR-0032).
    """
    met, unmet = satisfied(requirement, records)
    if not met and target:
        cut = cut_target(target, [record.get("scope") or {} for record in records])
        parts = [part["by"] for part in cut["parts"]]
        met = met_in_parts(requirement, records, parts)
        unmet = satisfied(requirement, records, held_between(records, parts))[1]
    return met, [] if met else unmet


#: Most alternatives :func:`obligations` keeps (smallest first).
MAX_OBLIGATIONS: Final = 16


def _minimal(sets: set[frozenset[str]]) -> set[frozenset[str]]:
    return {s for s in sets if not any(o < s for o in sets)}


def _bounded(sets: set[frozenset[str]]) -> tuple[set[frozenset[str]], bool]:
    kept = sorted(_minimal(sets), key=lambda s: (len(s), sorted(s)))
    return set(kept[:MAX_OBLIGATIONS]), len(kept) > MAX_OBLIGATIONS


def _obligations(
    requirement: Requirement, evidence: Sequence[Mapping[str, Any]], held: Collection[str]
) -> tuple[set[frozenset[str]], bool]:
    if "kind" in requirement:
        met, _ = _satisfied(requirement, evidence, held)
        return {frozenset() if met else frozenset({requirement["kind"]})}, False
    listed = requirement.get("all_of") or requirement["any_of"]
    parts = [_obligations(r, evidence, held) for r in listed]
    cut = any(c for _, c in parts)
    if "any_of" in requirement:
        merged, more = _bounded(set().union(*(s for s, _ in parts)))
        return merged, cut or more
    product: set[frozenset[str]] = {frozenset()}
    for sets, _ in parts:
        product, more = _bounded({a | b for a in product for b in sets})
        cut = cut or more
    return product, cut


def obligations(
    requirement: Requirement,
    evidence: Sequence[Mapping[str, Any]],
    held: Collection[str] = (),
) -> tuple[list[list[str]], bool]:
    """The smallest sets of evidence kinds whose applicable ``pass`` would meet the requirement.

    Each alternative is a sorted list of kinds still missing (those in ``held`` are not,
    :func:`held_between`); no alternative is
    a superset of another, and they are ordered by size, then by name. A met
    requirement gives ``[[]]`` (one alternative, nothing missing). At most
    :data:`MAX_OBLIGATIONS` alternatives are kept; the flag says whether any
    were cut. An obligation says what would meet the requirement, not that the
    claim would then be ``supported``: an applicable ``fail`` still makes it
    ``review_required`` (:func:`claim_status`).
    """
    validate_requirement(requirement)
    sets, cut = _obligations(requirement, evidence, held)
    ordered = sorted(sets, key=lambda s: (len(s), sorted(s)))
    return [sorted(s) for s in ordered], cut


def claim_status(
    requirement: Requirement,
    evidence: Sequence[Mapping[str, Any]],
    parts: Sequence[Collection[int]] = (),
) -> tuple[str, list[str]]:
    """Derive ``support``; negative evidence is never hidden by other support.

    ``parts`` are asked only when no applicable record or set of them meets the requirement
    over the whole target (:func:`met_in_parts`), so they never lower a claim that stands
    without them.
    """
    ok, _ = satisfied(requirement, evidence)
    joined = not ok and met_in_parts(requirement, evidence, parts)
    ok = ok or joined
    _, missing = satisfied(requirement, evidence, held_between(evidence, parts))
    refuted = sorted(e["kind"] for e in evidence if _counts(e) and e["outcome"] == "fail")
    possible = sorted(
        str(e["kind"])
        for e in evidence
        if e["applicability"] in _PLACE_UNKNOWN and e.get("outcome") == "fail"
    )
    disputed = sorted(
        e["kind"]
        for e in evidence
        if (_counts(e) or (joined and e["applicability"] == PARTIAL))
        and e["outcome"] == "pass"
        and e.get("disputed", False)
    )
    if refuted and ok:
        return "review_required", [f"{k}: applicable fail" for k in refuted]
    if refuted:
        return "contradicted", [f"{k}: applicable fail" for k in refuted] + missing
    placeless = [f"{k}: fail that may lie in the target" for k in possible]
    if ok and (possible or disputed):
        return "review_required", placeless + [f"{k}: disputed pass" for k in disputed]
    if ok:
        return "supported", []
    # an unmet leaf already lists its own fail/unknown records
    listed = {line.partition(": ")[0] for line in missing}
    extra = [line for k, line in zip(possible, placeless, strict=True) if k not in listed]
    return "unsupported", extra + missing
