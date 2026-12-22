"""What the support of a claim rests on, and what one wrong assumption takes away (ADR-0023).

A passing record shows its claim only while things hold that the record does not check. The
oracle may share a LAPACK routine, a table or a source paper with the tested code
(``oracle.shared_dependencies``, SSS-TST-002): an error there is in both, and the test
passes. Such a name is a *shared dependency*. The method also states the conditions
(``A.linear``) its claims are made under. Both are *assumptions* here.

A requirement is a monotone formula over evidence kinds, and each supporting record is a
kind with the set of assumptions it rests on. "What does the support rest on?" then has two
dual answers:

- the minimal *environments*: the smallest sets of assumptions under which the requirement
  is met. This is the label an assumption-based truth maintenance system keeps for a datum;
- the minimal *cut sets*: the smallest sets of assumptions whose joint failure leaves the
  requirement unmet, as in a fault tree (NUREG-0492, section VII-4). A cut set with one
  element is a single point of failure.

They determine each other: a cut set meets every environment, and a minimal cut set is a
minimal set that does. A record that rests on nothing gives the environment ``[]`` and
takes its kind out of every cut set.

When no record holds the whole target and the support comes from records that each hold a
part of it (ADR-0032), the requirement has to be met in every part: the formula becomes the
conjunction of one copy per part, each over the records that cover it. An assumption that
breaks one part breaks the claim.

:func:`holds` and :func:`single_points` evaluate the formula itself and are exact. The two
lists keep at most :data:`MAX_SETS` sets; a cut list says so, and every set it gives is
checked against the formula, so a listed set is a minimal one whether or not the list is
complete.

Pure and standard-library only.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from itertools import product
from typing import Any, Final

from ykn._core.config import assumption_key
from ykn.evidence.support import PARTIAL, met_by, met_over, validate_requirement

__all__ = [
    "INDEPENDENT_KINDS",
    "MAX_SETS",
    "Support",
    "cut_sets",
    "environments",
    "holds",
    "rests_on",
    "single_points",
    "without",
]

#: Evidence kinds whose name claims an oracle independent of the tested code.
INDEPENDENT_KINDS: Final = frozenset({"independent_numerical_test"})
#: Most sets kept in one list of environments or cut sets.
MAX_SETS: Final = 64

#: One supporting record: its evidence kind and the assumptions it rests on.
Support = tuple[str, frozenset[str]]
_Family = list[frozenset[str]]


def holds(
    requirement: Mapping[str, Any], supports: Iterable[Support], wrong: Collection[str] = ()
) -> bool:
    """Whether the records that rest on none of ``wrong`` still meet the requirement."""
    validate_requirement(requirement, depth=0)  # one level more: a conjunction over parts
    broken = frozenset(wrong)
    return met_by(requirement, {kind for kind, rests in supports if not rests & broken})


def _copy(requirement: Mapping[str, Any], mark: str) -> dict[str, Any]:
    if "kind" in requirement:
        return {"kind": mark + requirement["kind"]}
    form = "all_of" if "all_of" in requirement else "any_of"
    return {form: [_copy(part, mark) for part in requirement[form]]}


def _over_parts(
    requirement: Mapping[str, Any],
    supports: Sequence[Support],
    parts: Sequence[Collection[int]],
) -> tuple[Mapping[str, Any], list[Support]]:
    """The requirement asked in every part, and each record once per part it covers."""
    distinct = {frozenset(supports[i] for i in part): None for part in parts}
    if len(distinct) < 2:
        return requirement, sorted(*distinct, key=repr) if distinct else list(supports)
    copies = []
    records: list[Support] = []
    for number, held in enumerate(distinct):
        copies.append(_copy(requirement, f"{number}:"))
        records += [(f"{number}:{kind}", rests) for kind, rests in sorted(held, key=repr)]
    return {"all_of": copies}, records


def _minimal(sets: Iterable[frozenset[str]]) -> tuple[_Family, bool]:
    """The sets that contain no other one, smallest first, and whether some were cut."""
    kept: _Family = []
    for candidate in sorted(set(sets), key=lambda s: (len(s), sorted(s))):
        if any(small <= candidate for small in kept):
            continue
        if len(kept) == MAX_SETS:
            return kept, True
        kept.append(candidate)
    return kept, False


def _joined(families: Sequence[_Family]) -> tuple[_Family, bool]:
    """One set from every family, joined, in all ways (minimal ones)."""
    out: _Family = [frozenset()]
    cut = False
    for family in families:
        out, more = _minimal(a | b for a, b in product(out, family))
        cut = cut or more
    return out, cut


def _pooled(families: Sequence[_Family]) -> tuple[_Family, bool]:
    return _minimal(s for family in families for s in family)


def _hitting(supports: Sequence[frozenset[str]]) -> tuple[_Family, bool]:
    """The minimal sets that meet every one of ``supports`` (none when one of them is empty)."""
    out: _Family = [frozenset()]
    cut = False
    for assumptions in supports:
        out, more = _minimal(
            bigger
            for s in out
            for bigger in ([s] if s & assumptions else [s | {a} for a in assumptions])
        )
        cut = cut or more
    return out, cut


def _walk(
    requirement: Mapping[str, Any], supports: Sequence[Support], cuts: bool
) -> tuple[_Family, bool]:
    if "kind" in requirement:
        own = [assumptions for kind, assumptions in supports if kind == requirement["kind"]]
        return _hitting(own) if cuts else _minimal(own)
    every = "all_of" in requirement
    children = [_walk(r, supports, cuts) for r in requirement["all_of" if every else "any_of"]]
    families = [family for family, _ in children]
    # to meet all_of every child must be met; to break any_of every child must be broken
    combined, cut = _joined(families) if every != cuts else _pooled(families)
    return combined, cut or any(more for _, more in children)


def _listed(family: _Family) -> list[list[str]]:
    return [sorted(s) for s in family]


def environments(
    requirement: Mapping[str, Any], supports: Sequence[Support]
) -> tuple[list[list[str]], bool]:
    """The minimal sets of assumptions under which the requirement is met, and whether cut.

    ``[[]]``: met by records that rest on nothing. ``[]``: not met at all.
    """
    validate_requirement(requirement, depth=0)
    family, cut = _walk(requirement, supports, cuts=False)
    if cut:
        every = frozenset(a for _, assumptions in supports for a in assumptions)
        family = [
            s
            for s in family
            if holds(requirement, supports, every - s)
            and not any(holds(requirement, supports, every - (s - {a})) for a in s)
        ]
    return _listed(family), cut


def cut_sets(
    requirement: Mapping[str, Any], supports: Sequence[Support]
) -> tuple[list[list[str]], bool]:
    """The minimal sets of assumptions that, all wrong, leave the requirement unmet.

    ``[[]]``: it is not met to begin with. ``[]``: no assumption can take the support away.
    """
    validate_requirement(requirement, depth=0)
    family, cut = _walk(requirement, supports, cuts=True)
    if cut:
        family = [
            s
            for s in family
            if not holds(requirement, supports, s)
            and all(holds(requirement, supports, s - {a}) for a in s)
        ]
    return _listed(family), cut


def single_points(requirement: Mapping[str, Any], supports: Sequence[Support]) -> list[str]:
    """The assumptions that take the support away alone; empty when it is not met at all."""
    if not holds(requirement, supports):
        return []
    names = sorted({a for _, assumptions in supports for a in assumptions})
    return [name for name in names if not holds(requirement, supports, (name,))]


def rests_on(
    requirement: Mapping[str, Any],
    supports: Sequence[Support],
    *,
    conditions: Sequence[str] | None = (),
    accepted: Collection[str] = (),
    parts: Sequence[Collection[int]] = (),
) -> dict[str, Any]:
    """The ``rests_on`` block of one audit claim row.

    ``supports`` are the counted, applicable passing records with their shared dependencies.
    When the support is joined from records that hold parts of the target, ``parts`` lists
    the indices of the ones that cover each part (ADR-0032).
    ``conditions`` the ids of the method's conditions (``None``: not stated). ``unaccepted``
    are the dependencies that alone would hide an error from every record of a kind that
    claims independence (:data:`INDEPENDENT_KINDS`) and that the project has not accepted.
    A shared dependency declared by another kind is listed but never held against the claim:
    that kind is accepted without a declaration, and stating more must not cost more.
    """
    names = sorted({a for _, assumptions in supports for a in assumptions})
    judged = [
        (kind, assumptions - frozenset(accepted) if kind in INDEPENDENT_KINDS else frozenset())
        for kind, assumptions in supports
    ]
    asked, held = _over_parts(requirement, supports, parts)
    asked_judged, held_judged = _over_parts(requirement, judged, parts)
    met = holds(asked, held)
    environment_sets, cut_a = environments(asked, held)
    cuts, cut_b = cut_sets(asked, held) if met else ([], False)
    return {
        "met": met,
        "conditions": None if conditions is None else sorted(conditions),
        "shared_dependencies": names,
        "accepted": [n for n in names if n in accepted],
        "environments": environment_sets,
        "cut_sets": cuts,
        "single_points": single_points(asked, held),
        "unaccepted": single_points(asked_judged, held_judged),
        "truncated": cut_a or cut_b,
    }


def without(claim: Mapping[str, Any], names: Collection[str]) -> dict[str, Any]:
    """What is left of one audit claim row when the assumptions ``names`` no longer hold.

    A record goes when its oracle shares one of ``names`` with the tested code. A condition
    of the method takes every record with it: the claim is made under that condition. The
    answer is about the requirement: ``holds`` is false for a claim that was not supported
    to begin with. Spelling is compared by :func:`ykn._core.config.assumption_key`.
    """
    asked = {assumption_key(name) for name in names}
    basis = claim.get("rests_on") or {}
    hit = [c for c in basis.get("conditions") or () if assumption_key(c) in asked]
    kept: list[Mapping[str, Any]] = []
    lost: list[str] = []
    for row in claim.get("evidence", ()):
        if not (
            row.get("counted")
            and row.get("outcome") == "pass"
            and row.get("applicability") in ("applicable", PARTIAL)
        ):
            continue
        shared = [*(row.get("shared_dependencies") or ()), *(row.get("found_dependencies") or ())]
        if hit or any(assumption_key(name) in asked for name in shared):
            lost.append(str(row.get("evidence_id")))
        else:
            kept.append(row)
    met, unmet = met_over(claim["requirement"], claim.get("scope") or {}, kept)
    return {
        "claim_id": claim.get("claim_id"),
        "support": claim.get("support"),
        "met": bool(basis.get("met")),
        "holds": met,
        "lost": sorted(lost),
        "conditions": hit,
        "unmet": sorted({line.partition(":")[0] for line in unmet}),
    }
