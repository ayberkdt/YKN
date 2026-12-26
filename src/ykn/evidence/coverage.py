"""Scientific verification coverage of a claim's target scope (ADR-0015).

Code coverage says which lines ran. This module says which *scenarios* of a
claim's target scope some evidence record covers on its own, and with what
form of evidence. It reads what ``evidence audit`` already decided (the
counted records of each claim and their scopes) and never widens a scope.

The target scope of a claim (its ``scope``, see :mod:`ykn.evidence.scope`) is
split into scenarios: every combination of the listed values of its ``set``
and ``points`` dimensions, with each ``interval``, ``any``, ``version_range``
or ``quantity`` dimension kept whole. A scenario is

- ``failed`` when a counted record failed in it: a failing case lies in the scenario
  (:func:`ykn.evidence.regions.refutes`, ADR-0022), so a counterexample at one point
  fails the interval that holds it;
- ``unknown`` when a counted record may have failed in it, or when no record is known to
  contain it but some record may (containment ``"unknown"``, for example a dimension the
  record does not state);
- ``covered`` when a counted passing record's scope contains it
  (:func:`ykn.evidence.scope.contains` is ``"true"``), or when the scenario holds a range
  and passing records together leave no case of it out (ADR-0032);
- ``uncovered`` otherwise; ``open_regions`` then says what is left when some of a range is
  covered.

A passing record must contain every case it is asked to show; a failing one need only lie in
the scenario.

No case is ever shown by joining records: a test at 3 dimensions and 1 sigma and a test at 6
dimensions and 3 sigma cover those two scenarios and not 6 dimensions at
1 sigma. Tested points never cover an interval. Each covering record is given
its *form*:

=========================  ====================================================
form                       evidence kinds
=========================  ====================================================
``proof``                  ``formal_proof``, ``analytic_derivation``
``certified_region``       ``certified_numeric_bound``
``physical_validation``    ``experimental_validation``
``convergence``            ``convergence_study``
``tested_points``          ``code_test``, ``independent_numerical_test``,
                           ``benchmark``
=========================  ====================================================

Each claim also gets its verification level (ADR-0018, :func:`vv_level`): the highest rung
of ``tested``, ``code_verified`` (an order of accuracy verified against an exact or
manufactured solution), ``solution_verified`` (a three-grid or least-squares grid study
within its error bound) and ``validated`` (a verified comparison with measurements, ASME
V&V 20 or the area metric, ADR-0019) reached with every rung below it, from counted
passing records. A level says what was done, not how right the code is.

Beside the ladder, the assurance profile (ADR-0020, :func:`assurance_profile`) judges eight
dimensions on their own: code verification, solution verification, numerical reliability,
formal assurance, uncertainty calibration, physical validation, applicability and
current validation. Each is ``met``, ``failing``, ``stale`` (current validation only),
``claimed`` (formal assurance only) or ``open``; the profile shows where a model is strong
and where it is not, and is never summed into a score. Current validation says that a
physical validation of the code as it is now exists; it watches no sensor, detects no
drift and lets no confidence decay with time.

A claim is supported when every part of its target has what its requirement asks for, each
part from records that hold it whole (ADR-0032), so a claim whose scenarios are all covered
by the kinds it names is supported unless something speaks against it.

Review kinds (reference, source text, equation to code, data licence) are
about the method, not a region of inputs; they are listed per claim under
``region_free`` and cover no scenario. A covered scenario is not a validated
one: the form says what the record shows there, and a passing test at a point
says nothing about its neighbours. No single coverage percentage is
reported.

The profile above says *whether* a dimension has a verified record, not *where*: a record
over part of the claim's scope meets it. The scoped profile (ADR-0021,
:func:`scoped_assurance`) judges each dimension over the claim's target scope instead:
``full`` when the union of its counted, current, undisputed passing records covers the
target exactly (:func:`ykn.evidence.regions.union_coverage`), ``partial``, ``unknown``,
``open``, ``failing`` (a failing record whose scope meets the target) or ``disputed``, with
freshness and, for formal assurance, rigor on separate axes, and the rule, policy revision
and evidence behind every decision. It is reported beside the first profile, which keeps
its meaning; ``verification assertable --require DIMENSION`` refuses a statement unless
the named dimensions are ``full`` and current.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn.evidence.composition import all_hold, stated_level
from ykn.evidence.records import CASE_KINDS, TESTED_KINDS, names_no_case
from ykn.evidence.regions import meets, parts, refutes, union_coverage
from ykn.evidence.scope import contains, number, range_of, written
from ykn.evidence.support import met_over, obligations

__all__ = [
    "ASSERTION_VERDICTS",
    "ASSURANCE_DIMENSIONS",
    "FORM_OF_KIND",
    "MAX_SCENARIOS",
    "SCOPED_POLICY",
    "SCOPED_RULES",
    "SCOPED_STATUSES",
    "STATUSES",
    "VV_RUNGS",
    "assertion",
    "assurance_profile",
    "claim_coverage",
    "coverage",
    "explain",
    "gaps",
    "graph",
    "lacking",
    "matrix_rows",
    "plan",
    "read_at",
    "scenarios",
    "scoped_assurance",
    "statistical_level",
    "unexamined",
    "vv_level",
]

#: The form of evidence each kind gives for the scenarios its scope contains.
FORM_OF_KIND: Final = {
    "formal_proof": "proof",
    "analytic_derivation": "proof",
    "certified_numeric_bound": "certified_region",
    "experimental_validation": "physical_validation",
    "convergence_study": "convergence",
    "code_test": "tested_points",
    "independent_numerical_test": "tested_points",
    "benchmark": "tested_points",
}
#: Scenario statuses, in the order they are counted.
STATUSES: Final = ("failed", "uncovered", "unknown", "covered")
#: Most scenarios one claim is split into.
MAX_SCENARIOS: Final = 4096

_SPLIT: Final = ("set", "points")


def scenarios(target: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The scenarios of a target scope (module docstring); ``[{}]`` for an empty scope.

    Raises :class:`ValueError` past :data:`MAX_SCENARIOS`.
    """
    axes: list[list[tuple[str, Any]]] = []
    count = 1
    for name in sorted(target):
        constraint = target[name]
        kind = next(iter(constraint)) if isinstance(constraint, Mapping) and constraint else None
        if kind in _SPLIT:
            values = list(constraint[kind])
            axes.append([(name, {kind: [v]}) for v in values])
            count *= max(len(values), 1)
        else:
            axes.append([(name, constraint)])
        if count > MAX_SCENARIOS:
            raise ValueError(f"the target scope has more than {MAX_SCENARIOS} scenarios")
    return [dict(combo) for combo in itertools.product(*axes)]


def _box(record: Mapping[str, Any]) -> Mapping[str, Any]:
    """The box a ``falsification`` study of the record drew its inputs from (ADR-0024)."""
    found = record.get("study")
    if not isinstance(found, Mapping) or found.get("kind") != "falsification":
        return {}
    box = (found.get("values") or {}).get("box")
    return box if isinstance(box, Mapping) else {}


def _contained(record: Mapping[str, Any], scenario: Mapping[str, Any]) -> str:
    if names_no_case(record.get("kind"), record.get("scope"), scenario):
        return "unknown"  # nobody said for which cases (ADR-0041)
    try:
        verdict = contains(record.get("scope") or {}, scenario)
    except ValueError:
        return "unknown"
    # inputs drawn at random are not the values a scenario lists, and cover no range of them
    return "false" if verdict == "unknown" and _box(record).keys() & scenario.keys() else verdict


def _searches(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What the counted searches of a claim looked at and found (ADR-0024): never coverage."""
    out = []
    for record in records:
        if not _box(record):
            continue
        values = record["study"]["values"]
        out.append(
            {
                "evidence_id": str(record.get("evidence_id")),
                "outcome": record.get("outcome"),
                "verdict": record["study"].get("verdict"),
                **{
                    name: values.get(name)
                    for name in (
                        "statement",
                        "box",
                        "trials",
                        "directed",
                        "failures",
                        "failure_rate_upper",
                        "confidence",
                        "min_margin",
                        "at",
                    )
                },
            }
        )
    return sorted(out, key=lambda row: row["evidence_id"])


def _failure_lies(record: Mapping[str, Any], scenario: Mapping[str, Any]) -> str:
    """Whether the failing case of a failing ``record`` lies in the scenario (ADR-0022).

    A search knows where it failed (``failed_at``, ADR-0024): one such input is enough.
    """
    answers = set()
    for scope in record.get("failed_at") or [record.get("scope") or {}]:
        try:
            answers.add(refutes(scenario, scope))
        except ValueError:
            answers.add("unknown")
    if "true" in answers:
        return "true"
    return "unknown" if "unknown" in answers else "false"


def _usable(claim: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Counted, not stale: the records that can cover anything."""
    return [
        e
        for e in claim.get("evidence", ())
        if e.get("counted") and e.get("applicability") != "stale"
    ]


#: The verification rungs, in order (ADR-0018); level 0 is ``none``.
VV_RUNGS: Final = ("tested", "code_verified", "solution_verified", "validated")
#: What reaches each rung, said as the next step.
_RUNG_HINT: Final = {
    "tested": "a code_test that runs the method",
    "code_verified": "a convergence_study on an exact or manufactured solution (observe_order)",
    "solution_verified": "a grid study within an error bound (observe_grids, observe_lsq_grids)",
    "validated": "a measured comparison (observe_validation, observe_area)",
}


_SOLUTION_ORACLES: Final = frozenset({"exact_solution", "manufactured_solution"})
_SYNTHETIC_ORACLES: Final = _SOLUTION_ORACLES | {"manufactured_universe"}


#: Studies behind the solution_verified and validated rungs and the UQ flag (ADR-0018 to 0020).
_GRID_STUDIES: Final = ("grid", "lsq_grid", "gauss_richardson", "goal")
_MEASURED_STUDIES: Final = (
    "validation",
    "area",
    "validation_set",
    "crps",
    "energy_score",
    "monitor",
)
_UQ_STUDIES: Final = ("coverage", "sbc", "crps", "energy_score")


def _verified(record: Mapping[str, Any], study: str) -> bool:
    found = record.get("study")
    return (
        isinstance(found, Mapping)
        and found.get("kind") == study
        and (found.get("verdict") == "verified")
    )


def vv_level(claim: Mapping[str, Any]) -> dict[str, Any]:
    """The verification level of one audit claim row (module docstring).

    ``rungs`` says which rung has a counted, current, undisputed passing record and no
    such failing one, ``level`` is the highest rung
    reached with every rung below it, ``next`` the first rung missing (``None`` at the
    top) with ``hint`` saying what reaches it, and ``uq_checked`` whether a manufactured
    universe study verified the claim's uncertainty quantification.
    """
    # counted, current, undisputed records; a record may cover part of the claim's scope,
    # which the coverage gaps show (applicability "applicable" means the whole scope)
    applying = [e for e in _usable(claim) if not e.get("disputed")]
    passing = [e for e in applying if e.get("outcome") == "pass"]
    failing = [e for e in applying if e.get("outcome") == "fail"]

    def rung(passes: Any, fails: Any) -> bool:
        # reached by a passing record, lost to any failing record of the same check
        return any(passes(e) for e in passing) and not any(fails(e) for e in failing)

    def tested(e: Mapping[str, Any]) -> bool:
        return e.get("kind") in ("code_test", "independent_numerical_test", "benchmark")

    def study(e: Mapping[str, Any]) -> Any:
        found = e.get("study")
        return found.get("kind") if isinstance(found, Mapping) else None

    # a record belongs to the rung of its study; one without a study goes by its oracle
    def order(e: Mapping[str, Any]) -> bool:
        return e.get("kind") == "convergence_study" and (
            study(e) == "order" or (study(e) is None and e.get("oracle_kind") in _SOLUTION_ORACLES)
        )

    def grid(e: Mapping[str, Any]) -> bool:
        return e.get("kind") == "convergence_study" and (
            study(e) in _GRID_STUDIES
            or (study(e) is None and e.get("oracle_kind") not in _SYNTHETIC_ORACLES)
        )

    def validation(e: Mapping[str, Any]) -> bool:
        # synthetic oracles never validate: validation compares with measurements
        return e.get("kind") == "experimental_validation" and (
            e.get("oracle_kind") not in _SYNTHETIC_ORACLES
        )

    def universe(e: Mapping[str, Any]) -> bool:
        return e.get("oracle_kind") == "manufactured_universe"

    reached = {
        "tested": rung(tested, tested),
        "code_verified": rung(lambda e: order(e) and _verified(e, "order"), order),
        "solution_verified": rung(
            lambda e: grid(e) and any(_verified(e, k) for k in _GRID_STUDIES), grid
        ),
        # a measured comparison, not the record kind alone (ADR-0019)
        "validated": rung(
            lambda e: validation(e) and any(_verified(e, k) for k in _MEASURED_STUDIES),
            validation,
        ),
    }
    level = 0
    for name in VV_RUNGS:
        if not reached[name]:
            break
        level += 1
    following = VV_RUNGS[level] if level < len(VV_RUNGS) else None
    return {
        "level": level,
        "name": VV_RUNGS[level - 1] if level else "none",
        "rungs": reached,
        "next": following,
        "hint": _RUNG_HINT[following] if following else None,
        # a CRPS against measurements validates; only a synthetic universe calibrates
        "uq_checked": rung(
            lambda e: universe(e) and any(_verified(e, k) for k in _UQ_STUDIES), universe
        ),
    }


#: The assurance profile's dimensions (ADR-0020), in order.
ASSURANCE_DIMENSIONS: Final = (
    "code_verification",
    "solution_verification",
    "numerical_reliability",
    "formal_assurance",
    "uncertainty_calibration",
    "physical_validation",
    "applicability",
    "current_validation",
)
_DIMENSION_STUDIES: Final = {
    "code_verification": frozenset({"order", "metamorphic", "invariant", "adjoint", "taylor"}),
    "solution_verification": frozenset(
        {"grid", "lsq_grid", "gauss_richardson", "effectivity", "goal"}
    ),
    "numerical_reliability": frozenset({"precision", "mca"}),
    "formal_assurance": frozenset({"enclosure", "certificate", "cover", "formula"}),
    "uncertainty_calibration": frozenset(
        {"coverage", "sbc", "nees", "online_coverage", "crps", "energy_score"}
    ),
    "physical_validation": frozenset(
        {"validation", "area", "validation_set", "crps", "energy_score", "monitor"}
    ),
}


def _dimension_of(record: Mapping[str, Any], dimension: str) -> bool:
    """Whether ``record`` speaks to ``dimension``: its study, and for measurements its oracle."""
    found = record.get("study")
    kind = found.get("kind") if isinstance(found, Mapping) else None
    oracle = record.get("oracle_kind")
    if dimension == "formal_assurance" and kind is None:
        return record.get("kind") == "formal_proof"
    if kind not in _DIMENSION_STUDIES[dimension]:
        return False
    if dimension == "physical_validation":  # only measurements validate
        return record.get("kind") == "experimental_validation" and oracle == "experimental"
    if dimension == "uncertainty_calibration" and kind in ("crps", "energy_score"):
        return oracle == "manufactured_universe"
    return True


def unexamined(claim: Mapping[str, Any]) -> list[str]:
    """The assurance dimensions that no record of an audit claim row speaks of, counted or not.

    ``applicability`` is not among them: every record speaks of where it holds.
    """
    records = claim.get("evidence", ())
    out = [d for d in _DIMENSION_STUDIES if not any(_dimension_of(e, d) for e in records)]
    return [*out, "current_validation"] if "physical_validation" in out else out


def _rechecked(record: Mapping[str, Any]) -> bool:
    """Whether the audit itself proved the record's statement (ADR-0025, ADR-0052).

    A formula that was proved from the source counts when the proof took nothing for granted.
    """
    if _verified(record, "formula"):
        return not record["study"]["values"].get("granted")
    return _verified(record, "certificate")


def assurance_profile(claim: Mapping[str, Any]) -> dict[str, str]:
    """Each dimension of one audit claim row: ``met``, ``failing``, ``stale``, ``claimed``
    or ``open``.

    ``met``: a counted, current, undisputed passing record whose study (or, for formal
    assurance, a ``formal_proof`` record) was verified, and no failing record of the
    dimension. Formal assurance is ``met`` only through an independently reviewed record
    (``effective_trust``), a certificate the audit rechecked in exact arithmetic (ADR-0025) or
    a formula that it proved from the source without taking anything for granted (ADR-0052), and
    ``claimed`` through any other: YKN cannot recheck the rigor of a tool.
    ``failing``: a failing record of the dimension; for physical validation any
    failing measured record, as on the ``validated`` rung. Applicability is met when a
    passing record applies to the whole claim scope; current validation is met when
    physical validation is met by current records and ``stale`` when only stale passing
    validations, counted and undisputed, exist.
    """
    applying = [e for e in _usable(claim) if not e.get("disputed")]
    passing = [e for e in applying if e.get("outcome") == "pass"]
    failing = [e for e in applying if e.get("outcome") == "fail"]

    def shown(e: Mapping[str, Any]) -> bool:
        found = e.get("study")
        if isinstance(found, Mapping):
            return found.get("verdict") == "verified"
        return e.get("kind") == "formal_proof"

    def measured(e: Mapping[str, Any]) -> bool:  # the validated rung's own test
        return e.get("kind") == "experimental_validation" and (
            e.get("oracle_kind") not in _SYNTHETIC_ORACLES
        )

    profile: dict[str, str] = {}
    for dimension in _DIMENSION_STUDIES:
        if any(_dimension_of(e, dimension) for e in failing) or (
            dimension == "physical_validation" and any(measured(e) for e in failing)
        ):
            profile[dimension] = "failing"
        elif any(_dimension_of(e, dimension) and shown(e) for e in passing):
            reviewed = any(
                _dimension_of(e, dimension)
                and shown(e)
                and (
                    e.get("effective_trust") == "independently_reviewed"
                    # a certificate proves its own numbers, not a claim about every input
                    or (_rechecked(e) and claim.get("scope"))
                )
                for e in passing
            )
            profile[dimension] = (
                "claimed" if dimension == "formal_assurance" and not reviewed else "met"
            )
        else:
            profile[dimension] = "open"
    profile["applicability"] = (
        "met" if any(e.get("applicability") == "applicable" for e in passing) else "open"
    )
    old = any(
        e.get("applicability") == "stale"
        and e.get("counted")
        and not e.get("disputed")
        and e.get("outcome") == "pass"
        and shown(e)
        and _dimension_of(e, "physical_validation")
        for e in claim.get("evidence", ())
    )
    profile["current_validation"] = (
        "met"
        if profile["physical_validation"] == "met"
        else ("stale" if old else profile["physical_validation"])
    )
    return {name: profile[name] for name in ASSURANCE_DIMENSIONS}


#: Revision of the scoped decision rules (ADR-0021); part of every scoped profile and digest.
SCOPED_POLICY: Final = "scoped-assurance/3"
#: Statuses of a scoped decision, from the most to the least severe.
SCOPED_STATUSES: Final = ("failing", "disputed", "unknown", "partial", "open", "full")
#: The local registry of scoped decision rules (``SA0xx`` decide, ``SA1xx`` annotate).
SCOPED_RULES: Final = {
    "SA001": "failing: a counted, current failing record of the dimension whose scope meets "
    "the target or may meet it",
    "SA002": "disputed: a counted, current, verified passing record of the dimension is "
    "under an open dispute",
    "SA003": "full: the union of the counted, current, undisputed, verified passing records "
    "of the dimension covers the target scope exactly",
    "SA004": "partial: some cells of the target are covered, others uncovered or unknown",
    "SA005": "unknown: no cell is known to be covered, but a record may cover some (a "
    "dimension it does not state, another unit, a target too large to decide)",
    "SA006": "open: no counted, current, verified passing record of the dimension covers "
    "any cell of the target",
    "SA007": "formal assurance: only independently reviewed records and certificates the "
    "audit rechecked decide; any other verified record gives rigor 'claimed'",
    "SA008": "current validation: the physical validation decision on current records; "
    "with none, open, and its freshness says whether stale or unknown-revision ones exist",
    "SA101": "note: a failing record of the dimension under another operating condition "
    "(its scope and the target share no case)",
    "SA102": "note: a passing record whose study verdict is conditional on an assumption "
    "the numbers cannot show (SE4016)",
    "SA103": "note: stale passing records of the dimension would apply after a re-run",
    "SA104": "note: the union could not be decided within the cell limit",
    "SA105": "note: passing records whose revision could not be compared with the subject's "
    "(applicability unknown); they never make a dimension full or current",
    "SA106": "note: a rechecked certificate proves its own numbers only, so it covers a claim "
    "without a target scope at most in part",
}
#: What first reaches each dimension, said as a next step.
_DIMENSION_HINT: Final = {
    "code_verification": "an order, metamorphic, invariant, adjoint or taylor study "
    "(observe_order, observe_study)",
    "solution_verification": "a grid, lsq_grid, gauss_richardson, effectivity or goal study",
    "numerical_reliability": "a precision sweep or mca study",
    "formal_assurance": "a certificate study at each case, or an independently reviewed "
    "formal_proof, enclosure, cover or formula record",
    "uncertainty_calibration": "a coverage, sbc, nees, online_coverage, crps or energy_score study",
    "physical_validation": "a measured comparison (observe_validation, observe_area, "
    "validation_set, or a monitor study in use)",
    "applicability": "a passing record whose scope states every dimension of the target",
}


def _shown(e: Mapping[str, Any]) -> bool:
    found = e.get("study")
    if isinstance(found, Mapping):
        return found.get("verdict") == "verified"
    return e.get("kind") == "formal_proof"


def _conditional(e: Mapping[str, Any]) -> bool:
    found = e.get("study")
    return isinstance(found, Mapping) and found.get("verdict") == "conditional"


def _measured(e: Mapping[str, Any]) -> bool:
    return e.get("kind") == "experimental_validation" and (
        e.get("oracle_kind") not in _SYNTHETIC_ORACLES
    )


def _ids(records: Iterable[Mapping[str, Any]]) -> list[str]:
    return sorted({str(e.get("evidence_id")) for e in records})


def _region_text(region: Mapping[str, Any]) -> str:
    return json.dumps(region, sort_keys=True, separators=(",", ":"))


def _together(
    scenario: Mapping[str, Any], passing: Sequence[Mapping[str, Any]]
) -> tuple[list[Mapping[str, Any]], list[dict[str, Any]]]:
    """The records that cover a scenario with a range between them, or what they leave open.

    Only for a scenario no single one of ``passing`` holds. ``([], [])`` when it has no range
    to divide, when they cover none of it, or when it is too large to cut.
    """
    if not any(range_of(c) is not None or "version_range" in c for c in scenario.values()):
        return [], []
    try:
        found = parts(scenario, [e.get("scope") or {} for e in passing])["parts"]
    except ValueError:
        return [], []
    used = sorted({i for part in found for i in part["by"]})
    bare = [region for part in found if not part["by"] for region in part["regions"]]
    if not used or bare:
        return [], bare if used else []
    return [passing[i] for i in used], []


def _scoped_dimension(
    dimension: str, target: Mapping[str, Any], records: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """One scoped decision (:func:`scoped_assurance`); ``records`` are the claim's rows."""
    live = [e for e in records if e.get("counted") and e.get("applicability") != "stale"]
    # only a record made against the subject's known revision is current; without a revision
    # on either side the audit cannot tell (scope.applicability: "unknown, never applicable")
    current = [e for e in live if e.get("revision_known") is True]

    def belongs(e: Mapping[str, Any]) -> bool:
        if dimension == "applicability":
            return True
        return _dimension_of(e, dimension)

    def good(e: Mapping[str, Any]) -> bool:  # what may raise the dimension
        return belongs(e) and (dimension == "applicability" or _shown(e))

    passing = [e for e in current if e.get("outcome") == "pass" and good(e)]
    clean = [e for e in passing if not e.get("disputed")]
    # a dispute, like a failure, is about correctness: shown even when the revision is unknown
    disputed = [e for e in live if e.get("outcome") == "pass" and good(e) and e.get("disputed")]
    failing = (
        []
        if dimension == "applicability"  # a failure is about correctness, not where it applies
        else [
            e
            for e in live  # a failure counts even when its revision is not known
            if e.get("outcome") == "fail"
            and (belongs(e) or (dimension == "physical_validation" and _measured(e)))
        ]
    )
    stale = [
        e
        for e in records
        if e.get("counted")
        and e.get("applicability") == "stale"
        and e.get("outcome") == "pass"
        and not e.get("disputed")
        and good(e)
    ]
    conditional = [
        e for e in current if e.get("outcome") == "pass" and belongs(e) and _conditional(e)
    ]
    unverifiable = [
        e
        for e in live
        if e.get("revision_known") is not True
        and e.get("outcome") == "pass"
        and not e.get("disputed")
        and good(e)
    ]
    notes: list[dict[str, Any]] = []
    relevant: list[Mapping[str, Any]] = []
    elsewhere: list[Mapping[str, Any]] = []
    for e in failing:
        try:
            met = meets(target, e.get("scope") or {})
        except ValueError:
            met = "unknown"
        (elsewhere if met == "false" else relevant).append(e)
    if elsewhere:
        notes.append(
            {
                "rule": "SA101",
                "evidence": _ids(elsewhere),
                "detail": "failing under another operating condition: "
                + "; ".join(_region_text(e.get("scope") or {}) for e in elsewhere),
            }
        )
    if conditional:
        notes.append({"rule": "SA102", "evidence": _ids(conditional), "detail": "conditional"})
    if stale:
        notes.append({"rule": "SA103", "evidence": _ids(stale), "detail": "re-run to refresh"})
    if unverifiable:
        notes.append(
            {"rule": "SA105", "evidence": _ids(unverifiable), "detail": "revision not comparable"}
        )
    rigor = None
    basis = clean
    if dimension == "formal_assurance":
        checked = [e for e in clean if _rechecked(e)]
        reviewed = [e for e in clean if e.get("effective_trust") == "independently_reviewed"]
        basis = [e for e in clean if e in checked or e in reviewed]
        rigor = "reviewed" if reviewed else ("claimed" if clean else "none")
        rigor = "checked" if checked else rigor
    union: dict[str, Any] | None = None
    if basis:
        try:
            union = union_coverage(target, [e.get("scope") or {} for e in basis])
        except ValueError as exc:
            union = {"decision": "unknown", "covered": 0, "unknown": 1, "limit": str(exc)}
        if union.get("limit"):
            notes.append({"rule": "SA104", "evidence": _ids(basis), "detail": union["limit"]})
    if basis and not target and all(e.get("kind") in CASE_KINDS for e in basis):
        union = {"decision": "unknown", "covered": 1, "unknown": 0}
        notes.append(
            {
                "rule": "SA106",
                "evidence": _ids(basis),
                "detail": "records of single cases; the claim does not say for which it holds",
            }
        )
    if relevant:
        status, rule = "failing", "SA001"
    elif disputed:
        status, rule = "disputed", "SA002"
    elif union is None or (union["covered"] == 0 and union["unknown"] == 0):
        # a record of unknown revision may hold: unknown, not open
        status, rule = ("unknown", "SA005") if unverifiable else ("open", "SA006")
    elif union["decision"] == "true":
        status, rule = "full", "SA003"
    elif union["covered"]:
        status, rule = "partial", "SA004"
    else:
        status, rule = "unknown", "SA005"
    if dimension == "formal_assurance" and rule in ("SA003", "SA004", "SA005", "SA006"):
        rule = "SA007" if rigor == "claimed" else rule
    freshness = (
        "current" if passing else ("stale" if stale else ("unknown" if unverifiable else "none"))
    )
    uncovered = [] if union is None else union.get("uncovered_regions", [])
    unknown = [] if union is None else union.get("unknown_regions", [])
    if status == "failing":
        step = "investigate the failing record(s) " + ", ".join(_ids(relevant))
    elif status == "disputed":
        step = "resolve the dispute on " + ", ".join(_ids(disputed))
    elif status == "full":
        step = None
    elif rigor == "claimed" and status == "open":
        step = "an independent review of " + ", ".join(_ids(clean))
    elif stale and status == "open":
        step = "re-run the stale record(s) " + ", ".join(_ids(stale))
    elif status == "unknown" and union is None:
        step = "re-run the record(s) against the current catalog: " + ", ".join(_ids(unverifiable))
    elif status == "unknown":
        step = "state every dimension of the target, in its unit, in the records' scopes"
    elif status == "partial" and not (uncovered or unknown):  # SA106
        step = "state the claim's target scope: records can then cover its cases"
    elif status == "partial":
        step = "new evidence over the uncovered region(s): " + "; ".join(
            _region_text(r) for r in (uncovered or unknown)[:3]
        )
    else:
        step = _DIMENSION_HINT[dimension] + " over the target scope"
    decision: dict[str, Any] = {
        "status": status,
        "rule": rule,
        "freshness": freshness,
        "evidence": _ids(basis),
        "basis": [
            {"evidence_id": str(e.get("evidence_id")), "scope": e.get("scope") or {}}
            for e in sorted(basis, key=lambda r: str(r.get("evidence_id")))
        ],
        "failing": [
            {"evidence_id": str(e.get("evidence_id")), "scope": e.get("scope") or {}}
            for e in sorted(relevant, key=lambda r: str(r.get("evidence_id")))
        ],
        "cells": None if union is None else union.get("cells"),
        "covered_cells": None if union is None else union.get("covered"),
        "uncovered_regions": uncovered,
        "unknown_regions": unknown,
        "notes": notes,
        "next": step,
    }
    if rigor is not None:
        decision["rigor"] = rigor
    return decision


def scoped_assurance(claim: Mapping[str, Any]) -> dict[str, Any]:
    """Each assurance dimension of one audit claim row, judged over its target scope.

    Statuses (:data:`SCOPED_STATUSES`): ``failing`` (rule ``SA001``) when a counted, current
    failing record of the dimension has a scope that meets the target or may meet it (a
    failure under another operating condition is a note, ``SA101``); ``disputed``
    (``SA002``); otherwise the union of the counted, current, undisputed passing records
    whose study was verified decides: ``full`` (``SA003``) when it covers the target scope
    exactly, ``partial`` (``SA004``) when it covers some cells, ``unknown`` (``SA005``) when
    it may cover some, ``open`` (``SA006``) when it covers none. Applicability uses every
    such passing record and is never ``failing``. Formal assurance is decided by
    independently reviewed records and by certificates the audit rechecked in exact
    arithmetic (ADR-0025), with ``rigor`` ``checked`` (a certificate among them),
    ``reviewed``, ``claimed`` or ``none`` (``SA007``). A certificate proves its own numbers
    only: alone it leaves a claim without a target scope ``partial`` (``SA106``). Current
    validation is physical validation on current records (``SA008``). A record is current
    only when the audit compared its revision with the subject's (``revision_known``); a
    passing record whose revision could not be compared makes an otherwise open dimension
    ``unknown`` (note ``SA105``) and never ``full``. ``freshness`` is ``current``, ``stale``
    (only stale passing records), ``unknown`` (only such records) or ``none``; ``v1`` is the
    label of
    :func:`assurance_profile` for comparison. ``digest`` is the SHA-256 of the canonical
    JSON of the policy, target and decisions: the same rows give the same digest whatever
    their order.
    """
    target = claim.get("scope") or {}
    # the same record given twice is one record: the decision does not change
    unique = {json.dumps(e, sort_keys=True, default=str): e for e in claim.get("evidence", ())}
    records = sorted(
        unique.values(),
        key=lambda e: (str(e.get("evidence_id")), json.dumps(e, sort_keys=True, default=str)),
    )
    old = assurance_profile(claim)
    dimensions: dict[str, dict[str, Any]] = {}
    for dimension in ASSURANCE_DIMENSIONS:
        if dimension == "current_validation":
            physical = dimensions["physical_validation"]
            decision = dict(physical)
            if physical["freshness"] != "current" and physical["status"] not in (
                "failing",
                "disputed",
            ):
                decision.update(status="open", evidence=[], basis=[], cells=None)
                decision.update(covered_cells=None)
                decision.update(uncovered_regions=[], unknown_regions=[])
            decision["rule"] = {"failing": "SA001", "disputed": "SA002"}.get(
                decision["status"], "SA008"
            )
        else:
            decision = _scoped_dimension(dimension, target, records)
        decision["v1"] = old[dimension]
        dimensions[dimension] = decision
    body = {"policy": SCOPED_POLICY, "target": target, "dimensions": dimensions}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {**body, "digest": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()}


def _part(record: Mapping[str, Any], scenario: Mapping[str, Any]) -> bool:
    try:
        found = parts(scenario, [record.get("scope") or {}])["parts"]
    except ValueError:
        return False
    return any(part["by"] for part in found)


def _missing(
    requirement: Any, records: Sequence[Mapping[str, Any]], scenario: Mapping[str, Any]
) -> list[list[str]] | None:
    """The smallest sets of evidence kinds still missing *at this scenario*.

    A record applies to the scenario when its scope contains it, or to the part of a range
    that it holds; a kind whose records hold the range between them is not missing. ``[[]]``
    when the requirement is met there; ``None`` when the claim has no valid requirement.
    """
    items = [
        {
            "kind": e.get("kind"),
            "outcome": e.get("outcome"),
            "applicability": "applicable" if _contained(e, scenario) == "true" else "unknown",
            "scope": e.get("scope"),
        }
        for e in records
    ]
    try:
        if met_over(requirement, scenario, items)[0]:
            return [[]]
        passing: dict[Any, list[Mapping[str, Any]]] = {}
        for record in records:
            if record.get("outcome") == "pass":
                passing.setdefault(record.get("kind"), []).append(record)
        between = {kind for kind, some in passing.items() if _together(scenario, some)[0]}
        alternatives, _ = obligations(requirement, items, between)
    except (ValueError, TypeError, KeyError):
        return None
    return alternatives


def lacking(
    claim: Mapping[str, Any], kind: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Where in the target of an audit claim row evidence of ``kind`` is still missing.

    The cases, joined into few scopes that list them, and the regions that the passing records
    of that kind leave open of a range. Nothing for a target with too many cases to list.
    """
    counted = _usable(claim)
    passing = [e for e in counted if (e.get("kind"), e.get("outcome")) == (kind, "pass")]
    cases, regions = [], []
    try:
        listed = scenarios(claim.get("scope") or {})
    except ValueError:
        return [], []
    for scenario in listed:
        routes = _missing(claim.get("requirement"), counted, scenario) or []
        if any(kind in route for route in routes):
            left = _together(scenario, passing)[1]
            regions += left
            cases += [] if left else [scenario]
    return _merge(cases), regions


#: What makes a record count again, by the reason for which the audit leaves it out
#: (``excluded_by``). A record that was withdrawn, or that rests on a withdrawn assumption, is
#: not in the list: nothing about it can be mended.
MENDS: Final = {
    "independence": "say in the marker what its oracle shares with the tested code ([] when they "
    "share nothing), then run the test again",
    "study": "report the study that its verdict needs and that the audit asks for, then run the "
    "test again",
    "range": "write the values that the test ran, as points or set, then run it again",
    "oracle_revision": "the claim names another revision of the oracle: compare with that one, or "
    "change the claim",
    "artifact": "its raw data is missing or was changed: run the test again",
    "trust": "record it in CI with the attestation key, or have someone else review it",
    "alignment": "have someone else review that the theorem states the claim",
}


def _reasons(record: Mapping[str, Any]) -> list[str]:
    """Why the audit does not count a record, the first reason first."""
    first = record.get("excluded_by")
    return [] if first is None else [first, *record.get("excluded_also", ())]


def _would_hold(record: Mapping[str, Any], scenario: Mapping[str, Any]) -> bool:
    return record.get("kind") not in FORM_OF_KIND or _contained(record, scenario) == "true"


def _uncounted(claim: Mapping[str, Any], scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The passing records that would apply at ``scenario`` if what is wrong were mended."""
    ranged = any(range_of(constraint) is not None for constraint in scenario.values())
    return [
        {
            "evidence_id": str(e.get("evidence_id")),
            "kind": str(e.get("kind")),
            "reasons": why,
        }
        for e in claim.get("evidence", ())
        if (why := _reasons(e))
        and MENDS.keys() >= set(why)  # one reason that cannot be mended is enough
        and e.get("outcome") == "pass"
        and e.get("applicability") != "stale"
        and _would_hold(e, scenario)
        # the values that a test ran would still not cover a range
        and not (ranged and "range" in why)
    ]


def _skipped(claim: Mapping[str, Any], scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The tests that are there for ``scenario`` and did not run."""
    records = claim.get("evidence", ())
    found = [
        {
            "evidence_id": str(e.get("evidence_id")),
            "kind": str(e.get("kind")),
            "test": e.get("test"),
            "reason": e.get("skip_reason"),
        }
        for e in records
        if e.get("outcome") == "not_run"
        and e.get("applicability") != "stale"
        # who recorded a skip is no matter: it has to run either way
        and MENDS.keys() >= set(_reasons(e))
        and _would_hold(e, scenario)
    ]
    # a test that a run left out has no record, so where it would hold is not known (ADR-0037)
    recorded = {e.get("test") for e in records}
    return found + [
        {
            "evidence_id": None,
            "kind": t["kind"],
            "test": t["test"],
            "reason": t["reason"] or t["outcome"],
        }
        for t in claim.get("left_out", ())
        if t["test"] not in recorded
    ]


def _cases_run(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The scopes that passing records name, each once and joined where one can hold them."""
    out: list[dict[str, Any]] = []
    for record in records:
        scope = dict(record.get("scope") or {})
        if record.get("outcome") == "pass" and scope and scope not in out:
            out.append(scope)
    return _merge(out)


def claim_coverage(claim: Mapping[str, Any]) -> dict[str, Any]:
    """The coverage of one audit claim row (``evidence audit``'s ``claims`` entry)."""
    target = claim.get("scope") or {}
    # a record the audit does not count, or one made against another revision, covers nothing
    counted = _usable(claim)
    requirement = claim.get("requirement")
    regional = [e for e in counted if e.get("kind") in FORM_OF_KIND]
    region_free = sorted({str(e.get("kind")) for e in counted if e.get("kind") not in FORM_OF_KIND})
    rows = []
    for scenario in scenarios(target):
        broken = [e for e in regional if e.get("outcome") == "fail"]
        lies = {id(e): _failure_lies(e, scenario) for e in broken}
        failed = [e for e in broken if lies[id(e)] == "true"]
        suspect = [e for e in broken if lies[id(e)] == "unknown"]
        others = [e for e in regional if e.get("outcome") != "fail"]
        holding = [e for e in others if _contained(e, scenario) == "true"]
        maybe = [e for e in others if _contained(e, scenario) == "unknown"]
        passed = [e for e in holding if e.get("outcome") == "pass"]
        left: list[dict[str, Any]] = []
        joined = False
        if not passed:
            passed, left = _together(scenario, [e for e in others if e.get("outcome") == "pass"])
            joined = bool(passed)
        if suspect:
            maybe = suspect if passed else [*suspect, *maybe]
        if failed:
            status = "failed"
        elif suspect:
            status = "unknown"  # a failure that may lie here outweighs a pass
        elif passed:
            status = "covered"
        elif maybe:
            status = "unknown"
        else:
            status = "uncovered"
        missing = _missing(requirement, counted, scenario)
        skipped = _skipped(claim, scenario)
        # stale records that would apply here: re-running them is cheaper than new evidence. An
        # old skip has shown nothing, and does not hide that the test is skipped now as well
        stale = [
            e
            for e in claim.get("evidence", ())
            if e.get("applicability") == "stale"
            and (e.get("kind") not in FORM_OF_KIND or _contained(e, scenario) == "true")
            and not (skipped and e.get("outcome") == "not_run")
        ]
        rows.append(
            {
                "scenario": scenario,
                "status": status,
                # whether the claim's own requirement is met here, and what would meet it
                "requirement_met": None if missing is None else missing == [[]],
                "missing": [] if missing is None or missing == [[]] else missing,
                "forms": sorted({FORM_OF_KIND[str(e["kind"])] for e in passed}),
                "by": sorted(str(e.get("evidence_id")) for e in passed + failed),
                "maybe": sorted(str(e.get("evidence_id")) for e in maybe),
                "failures": [
                    {
                        "evidence_id": str(e.get("evidence_id")),
                        "scope": e.get("scope") or {},
                        "refutes": lies[id(e)],
                    }
                    for e in sorted(failed + suspect, key=lambda r: str(r.get("evidence_id")))
                ],
                "stale": sorted(f"{e.get('kind')}:{e.get('evidence_id')}" for e in stale),
                # passing records that would apply here and do not count, and tests that were
                # skipped: mending or running those comes before new evidence (ADR-0036)
                "uncounted": _uncounted(claim, scenario),
                "skipped": skipped,
                # whether the records in "by" cover it only between them, and what is left of a
                # range that they cover in part (ADR-0032)
                "joined": joined,
                "open_regions": left,
            }
        )
    counts = {s: sum(r["status"] == s for r in rows) for s in STATUSES}
    # covered by some record, but not by the kinds the claim's requirement names
    counts["requirement_unmet"] = sum(r["requirement_met"] is False for r in rows)
    return {
        "claim_id": claim.get("claim_id"),
        "method_id": claim.get("method_id"),
        "support": claim.get("support"),
        # what keeps the whole claim from being relied on, whatever a scenario says (ADR-0030)
        "held": list(claim.get("held", ())),
        "held_over": list(claim.get("held_over", ())),
        "target": target,
        "target_declared": bool(target),
        "dimensions": sorted(target),
        "scenarios": rows,
        "counts": counts,
        # the parts of the target and what covers each, when no record holds it whole
        "joined": claim.get("joined"),
        "region_free": region_free,
        "considered": len(regional),
        # the cases that the passing records name, each once: what a claim that does not say
        # where it holds could say
        "ran": _cases_run(regional),
        # with what probability the records that rest on statistics hold (ADR-0038)
        "levels": {
            str(e.get("evidence_id")): level
            for e in regional
            if e.get("outcome") == "pass" and (level := stated_level(e)) is not None
        },
        "searches": _searches(
            e
            for e in claim.get("evidence", ())
            if e.get("counted") and e.get("applicability") != "stale"
        ),
        "rests_on": claim.get("rests_on"),
        "vv": vv_level(claim),
        "assurance": assurance_profile(claim),
        "assurance_scoped": scoped_assurance(claim),
    }


def coverage(claims: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Coverage of every claim of an audit report; see the module docstring."""
    rows = []
    for claim in claims:
        try:
            rows.append(claim_coverage(claim))
        except ValueError as exc:
            rows.append(
                {
                    "claim_id": claim.get("claim_id"),
                    "method_id": claim.get("method_id"),
                    "support": claim.get("support"),
                    "target": claim.get("scope") or {},
                    "error": str(exc),
                }
            )
    return {
        "claims": rows,
        "note": "a scenario is covered when a counted record holds each of its cases; no case is "
        "shown by joining records, tested points never cover an interval, and a covered "
        "scenario is not a validated one",
    }


_GAP_OF_STATUS: Final = {
    "uncovered": "missing_scenario",
    "unknown": "unknown_applicability",
    "failed": "contradicting_evidence",
}


def _silent(claim: Mapping[str, Any]) -> bool:
    """Whether a coverage row is open because its claim does not say for which cases it holds.

    A proof, a derivation or a review supports such a claim, and then nothing is missing
    (ADR-0041).
    """
    return not claim["target_declared"] and any(
        kind in CASE_KINDS
        for row in claim["scenarios"]
        for kinds in row["missing"]
        for kind in kinds
    )


def gaps(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The evidence gaps of a :func:`coverage` report, one row per scenario or claim.

    Only *evidence* gaps: a scenario no record covers, one whose coverage is
    unknown, one a record contradicts, and a claim without a target scope or
    without a record that covers a region. They are not literature gaps; a
    missing record says nothing about what is known elsewhere.
    """
    out: list[dict[str, Any]] = []
    for claim in report.get("claims", ()):
        cid = claim.get("claim_id")
        if "error" in claim:
            out.append({"claim_id": cid, "gap": "target_too_large", "detail": claim["error"]})
            continue
        if silent := _silent(claim):
            out.append(
                {
                    "claim_id": cid,
                    "gap": "no_target_scope",
                    "detail": "the claim does not say for which cases it holds; no test shows it",
                }
            )
        if not claim["considered"]:
            out.append(
                {
                    "claim_id": cid,
                    "gap": "no_regional_evidence",
                    "detail": "no counted test, bound, proof or validation record",
                }
            )
        for row in claim["scenarios"]:
            kind = _GAP_OF_STATUS.get(row["status"])
            if kind is None or (silent and row["status"] != "failed"):
                continue
            out.append(
                {
                    "claim_id": cid,
                    "gap": kind,
                    "scenario": row["scenario"],
                    "evidence": row["by"] or row["maybe"],
                    "open_regions": row["open_regions"],
                    "uncounted": row["uncounted"],
                    "skipped": row["skipped"],
                }
            )
    return out


def matrix_rows(report: Mapping[str, Any]) -> Sequence[dict[str, Any]]:
    """One row per claim: counts of scenarios by status and the forms that cover them."""
    rows = []
    for claim in report.get("claims", ()):
        if "error" in claim:
            continue
        forms = sorted({f for r in claim["scenarios"] for f in r["forms"]})
        rows.append(
            {
                "claim_id": claim["claim_id"],
                "scenarios": len(claim["scenarios"]),
                **claim["counts"],
                "forms": forms,
            }
        )
    return rows


def explain(claim: Mapping[str, Any], scenario: Mapping[str, Any]) -> dict[str, Any]:
    """Why each record of a claim does or does not cover one scenario.

    Per record: whether the audit counts it (and why not), and per dimension of
    the scenario and the record whether the record's scope contains it
    (``true``, ``false``, ``unknown``; a dimension the record does not state is
    ``unknown``). ``part`` says that a passing record holds some of its cases and not all. For
    a failing record ``refutes`` says whether its failing case lies in
    the scenario (ADR-0022); it is ``None`` for any other record.
    """
    rows = []
    for e in claim.get("evidence", ()):
        scope = e.get("scope") or {}
        dimensions = {}
        for name in sorted(set(scope) | set(scenario)):
            try:
                dimensions[name] = contains(
                    {name: scope[name]} if name in scope else {},
                    {name: scenario[name]} if name in scenario else {},
                )
            except ValueError:
                dimensions[name] = "unknown"
        usable = bool(e.get("counted")) and e.get("applicability") != "stale"
        verdict = _contained(e, scenario)
        rows.append(
            {
                "evidence_id": e.get("evidence_id"),
                "kind": e.get("kind"),
                "form": FORM_OF_KIND.get(str(e.get("kind")), "region_free"),
                "outcome": e.get("outcome"),
                "counted": usable,
                "not_counted_because": None
                if usable
                else (e.get("excluded") or e.get("applicability") or "not counted"),
                "contains": verdict,
                # it holds some cases of the scenario and not all: it shows those (ADR-0032)
                "part": verdict != "true" and e.get("outcome") == "pass" and _part(e, scenario),
                "refutes": _failure_lies(e, scenario) if e.get("outcome") == "fail" else None,
                "dimensions": dimensions,
            }
        )
    missing = _missing(claim.get("requirement"), _usable(claim), scenario)
    return {
        "claim_id": claim.get("claim_id"),
        "scenario": dict(scenario),
        "requirement": claim.get("requirement"),
        "requirement_met": None if missing is None else missing == [[]],
        "missing": [] if missing is None or missing == [[]] else missing,
        "records": rows,
    }


def _merge(scenarios_: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Few scopes that together list exactly these scenarios.

    Scenarios that agree on every dimension but one whose values are listed
    (``set`` or ``points``) are joined into one scope listing those values: a
    record whose scope lists several tested points contains each of them. The
    dimension that gives the fewest scopes is chosen, and the scopes are joined again
    until none can be, so that all the combinations of some values give one scope.
    Nothing is widened to an interval.
    """
    merged = [dict(s) for s in scenarios_]
    names = sorted({n for s in scenarios_ for n in s})
    while len(merged) > 1:
        tried = [g for name in names if (g := _merge_along(name, merged)) is not None]
        best = min(tried, key=len, default=merged)
        if len(best) == len(merged):
            break
        merged = best
    return merged


def _merge_along(name: str, scopes: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """The scopes with those joined that differ in ``name`` alone, or ``None``."""
    groups: dict[str, dict[str, Any]] = {}
    for scope in scopes:
        constraint = scope.get(name)
        kind = next(iter(constraint)) if isinstance(constraint, Mapping) and constraint else None
        if constraint is None or kind not in _SPLIT:
            return None
        rest = json.dumps({k: v for k, v in scope.items() if k != name}, sort_keys=True)
        group = groups.setdefault(rest, {**scope, name: {kind: []}})
        if kind not in group[name]:
            return None
        group[name][kind] += [v for v in constraint[kind] if v not in group[name][kind]]
    return list(groups.values())


#: Plan steps in the order they are listed: cheap and decisive first.
PLAN_ACTIONS: Final = (
    "investigate_failure",
    "state_target",
    "refresh_stale",
    "mend_record",
    "run_skipped",
    "state_scope",
    "new_evidence",
    "review",
    "separate_oracle",
    "raise_level",
)


def plan(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Steps that would close the evidence gaps of a :func:`coverage` report.

    ``investigate_failure``
        a counted record failed at these scenarios: look at it before anything else.
    ``state_target``
        the claim does not say for which cases it holds, so no test can show it (ADR-0041): say
        it first. ``ran`` lists the cases of the records that passed so far.
    ``refresh_stale``
        a record of a missing kind exists and would apply here, but was made
        against another revision of the code or its test changed: re-run it
        (found on Uncertis, F7, where every gap was of this kind).
    ``mend_record``
        a passing record of a missing kind holds these scenarios and does not count, for
        ``reasons`` that can all be mended (:data:`MENDS`, ADR-0036): a new test would not help.
    ``run_skipped``
        the test of a missing kind exists and was skipped, left out of the run or never
        recorded (``tests``, ``why``): run it where what it needs is installed.
    ``state_scope``
        records may cover these scenarios but do not state every dimension:
        re-record them with the dimension written down (no new run if the
        artifact shows the value).
    ``new_evidence``
        no record covers these scenarios: one record of these kinds over this
        scope (scenarios merged into the fewest scopes, never into a range), or one for each
        case. ``points_only`` lists the kinds that can never do so, because the scope holds a
        range and their records hold tested values: the claim or its requirement has to
        change. ``open_regions`` is what is left of a range that records cover in part.
    ``review``
        a region-free kind the requirement still needs (a review, a reference).
    ``separate_oracle``
        the tested code and the oracle share a dependency, and no record would show an error
        in it: compare with an oracle that does not use it (ADR-0023, ``SE4018``).
    ``raise_level``
        no gap is left and the claim has records that cover inputs: the next rung of its
        verification level and what reaches it (ADR-0018). Listed last; a claim whose
        requirement is not met gets the steps above instead.

    The kinds come from the claim's own requirement (its smallest missing
    alternative). A step says what evidence would close a gap, not that the
    evidence would pass.
    """
    steps: list[dict[str, Any]] = []
    for claim in report.get("claims", ()):
        if "error" in claim:
            continue
        cid, before = claim["claim_id"], len(steps)
        rows = claim["scenarios"]
        failed = [r for r in rows if r["status"] == "failed"]
        if failed:
            steps.append(
                {
                    "claim_id": cid,
                    "action": "investigate_failure",
                    "evidence": sorted({e for r in failed for e in r["by"]}),
                    "scenarios": [r["scenario"] for r in failed],
                }
            )
        unknown = [r for r in rows if r["status"] == "unknown"]
        if silent := _silent(claim):
            steps.append({"claim_id": cid, "action": "state_target", "ran": claim["ran"]})
        elif unknown:
            steps.append(
                {
                    "claim_id": cid,
                    "action": "state_scope",
                    "evidence": sorted({e for r in unknown for e in r["maybe"]}),
                    "scenarios": [r["scenario"] for r in unknown],
                }
            )
        needs: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        reviews: set[str] = set()
        refresh: dict[str, list[dict[str, Any]]] = {}
        mend: dict[tuple[str, ...], dict[str, list[dict[str, Any]]]] = {}
        idle_tests: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for r in rows:
            if r["status"] == "failed" or not r["missing"]:
                continue
            if r["status"] == "unknown" and not silent:
                continue
            first = []
            for kind in r["missing"][0]:
                if silent and kind in CASE_KINDS:
                    continue  # which cases to run is not known before the claim says it
                stale = [i.partition(":")[2] for i in r["stale"] if i.startswith(f"{kind}:")]
                broken = [e for e in r["uncounted"] if e["kind"] == kind]
                idle = [e for e in r["skipped"] if e["kind"] == kind]
                for evidence_id in stale:
                    refresh.setdefault(evidence_id, []).append(r["scenario"])
                for e in [] if stale else broken:
                    ids = mend.setdefault(tuple(e["reasons"]), {})
                    ids.setdefault(e["evidence_id"], []).append(r["scenario"])
                for e in [] if stale or broken else idle:
                    named = tuple(str(e[k] or "") for k in ("evidence_id", "test", "reason"))
                    idle_tests.setdefault(named, []).append(r["scenario"])
                if not (stale or broken or idle):
                    first.append(kind)
            regional = tuple(k for k in first if k in FORM_OF_KIND)
            reviews.update(k for k in first if k not in FORM_OF_KIND)
            if regional:
                needs.setdefault(regional, []).append(r["scenario"])
        for kinds, listed in sorted(needs.items()):
            for scope in _merge(listed):
                steps.append(
                    {
                        "claim_id": cid,
                        "action": "new_evidence",
                        "kinds": list(kinds),
                        "scope": scope,
                        "scenarios": len(scenarios(scope)),
                        "points_only": sorted(TESTED_KINDS.intersection(kinds))
                        if any(range_of(c) is not None for c in scope.values())
                        else [],
                        "open_regions": [
                            region
                            for r in rows
                            if r["scenario"] in listed and contains(scope, r["scenario"]) == "true"
                            for region in r["open_regions"]
                        ],
                    }
                )
        again: list[tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]] = [
            ({"action": "refresh_stale"}, refresh),
            *(
                (
                    {
                        "action": "mend_record",
                        "reasons": list(why),
                        "hints": [MENDS[word] for word in why],
                    },
                    mend[why],
                )
                for why in sorted(mend, key=lambda why: [list(MENDS).index(w) for w in why])
            ),
            (
                {
                    "action": "run_skipped",
                    "tests": sorted({test for _, test, _ in idle_tests if test}),
                    "why": sorted({why for _, _, why in idle_tests if why}),
                },
                {name: scenes for (name, _, _), scenes in idle_tests.items()},
            ),
        ]
        for what, found in again:
            if found:
                listed = [s for ids in found.values() for s in ids]
                steps.append(
                    {
                        "claim_id": cid,
                        **what,
                        "evidence": sorted(name for name in found if name),
                        "scenarios": [s for i, s in enumerate(listed) if s not in listed[:i]],
                    }
                )
        if reviews:
            steps.append({"claim_id": cid, "action": "review", "kinds": sorted(reviews)})
        common = (claim.get("rests_on") or {}).get("unaccepted") or []
        if common:
            steps.append(
                {"claim_id": cid, "action": "separate_oracle", "dependencies": list(common)}
            )
        vv = claim.get("vv")
        closed = len(steps) == before
        if closed and claim.get("considered") and isinstance(vv, Mapping) and vv.get("next"):
            steps.append(
                {
                    "claim_id": cid,
                    "action": "raise_level",
                    "level": vv["level"],
                    "name": vv["name"],
                    "next": vv["next"],
                    "hint": vv["hint"],
                }
            )
    steps.sort(key=lambda s: PLAN_ACTIONS.index(s["action"]))
    return steps


def graph(report: Mapping[str, Any], claims: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The verification graph of a :func:`coverage` report: nodes and typed edges.

    Nodes are ``method:``, ``claim:``, ``scenario:<claim>#<n>`` and ``evidence:``.
    Edges: ``asserts`` (method to claim), ``targets`` (claim to scenario),
    ``covers`` / ``covers_part`` / ``contradicts`` / ``may_cover`` (evidence to scenario,
    from one record's own scope), ``supports_method`` (a region-free record to its
    claim). An edge never stands for two records: those that cover a range between them each
    get a ``covers_part`` edge.
    """
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    by_claim = {c.get("claim_id"): c for c in claims}
    for claim in report.get("claims", ()):
        if "error" in claim:
            continue
        cid = str(claim["claim_id"])
        claim_node = f"claim:{cid}"
        nodes[claim_node] = {"kind": "claim", "support": claim["support"]}
        if claim.get("method_id"):
            method_node = f"method:{claim['method_id']}"
            nodes.setdefault(method_node, {"kind": "method"})
            edges.append({"from": method_node, "to": claim_node, "relation": "asserts"})
        for index, row in enumerate(claim["scenarios"]):
            scenario_node = f"scenario:{cid}#{index}"
            nodes[scenario_node] = {
                "kind": "scenario",
                "scope": row["scenario"],
                "status": row["status"],
            }
            edges.append({"from": claim_node, "to": scenario_node, "relation": "targets"})
            outcome = {}
            source = by_claim.get(cid, {})
            for e in source.get("evidence", ()):
                outcome[str(e.get("evidence_id"))] = e.get("outcome")
            for eid in row["by"]:
                shown = "covers_part" if row["joined"] else "covers"
                relation = "contradicts" if outcome.get(eid) == "fail" else shown
                edges.append({"from": f"evidence:{eid}", "to": scenario_node, "relation": relation})
            for eid in row["maybe"]:
                edges.append(
                    {"from": f"evidence:{eid}", "to": scenario_node, "relation": "may_cover"}
                )
        for e in _usable(by_claim.get(cid, {})):
            eid = f"evidence:{e.get('evidence_id')}"
            nodes[eid] = {
                "kind": "evidence",
                "evidence_kind": e.get("kind"),
                "outcome": e.get("outcome"),
                "form": FORM_OF_KIND.get(str(e.get("kind")), "region_free"),
            }
            if e.get("kind") not in FORM_OF_KIND:
                edges.append({"from": eid, "to": claim_node, "relation": "supports_method"})
    return {
        "nodes": [{"id": k, **v} for k, v in sorted(nodes.items())],
        "edges": edges,
    }


#: Verdicts of :func:`assertion`, from "may be stated" to "must not be stated".
ASSERTION_VERDICTS: Final = (
    "established",
    "established_here",
    "not_established",
    "contradicted",
    "outside_target",
)


def read_at(target: Mapping[str, Any], raw: Mapping[str, str]) -> dict[str, Any]:
    """Typed ``NAME=VALUE`` pairs for one claim: text where its target lists text values.

    A value is read as JSON (``8`` is a number) unless the target's dimension is a set of
    strings, where it is text: ``1`` must match a set ``["1"]``. There a JSON string is read
    too, so ``numpy`` and ``"numpy"`` name the same value (``verification explain`` and
    ``assertable`` read ``--at`` alike through this function). ``0.1`` is read as records write
    it, ``"0.1"`` (ADR-0042).
    """
    typed: dict[str, Any] = {}
    for name, text in raw.items():
        constraint = target.get(name)
        values = constraint.get("set") if isinstance(constraint, Mapping) else None
        texts = isinstance(values, list) and values and all(isinstance(v, str) for v in values)
        try:
            value = json.loads(text)
        except ValueError:
            value = text
        if texts:
            typed[name] = value if isinstance(value, str) else text
        else:  # in a set a decimal string is text
            typed[name] = written(value) if isinstance(value, float) or values is None else value
    return typed


def _point(target: Mapping[str, Any], name: str, value: Any) -> dict[str, Any] | None:
    """The one-value request for ``name=value``, in the form of the target's dimension."""
    constraint = target.get(name)
    kind = next(iter(constraint)) if isinstance(constraint, Mapping) and constraint else None
    if kind == "set":
        return {"set": [value]}
    if kind in ("points", "interval") and number(value) is not None:
        return {"points": [value]}
    return None  # any, version_range, quantity or a value of the wrong type: not decided here


def _required_problem(
    row: Mapping[str, Any], dimension: str, request: Mapping[str, Any]
) -> str | None:
    """Why ``dimension`` of a coverage row is not ``full`` and current where asked, or None."""
    profile = row.get("assurance_scoped")
    decision = (
        profile.get("dimensions", {}).get(dimension) if isinstance(profile, Mapping) else None
    )
    if not isinstance(decision, Mapping):
        return f"{dimension}: no scoped decision"
    status, rule = decision.get("status"), decision.get("rule")
    if status in ("failing", "disputed") or decision.get("freshness") != "current":
        return f"{dimension} is {status} ({rule}, freshness {decision.get('freshness')})"
    if status == "full":
        return None
    if not request:
        return f"{dimension} is {status} over the target ({rule})"
    # restricted to the asked point: the same records, a smaller target
    target = dict(row.get("target") or {})
    target.update(request)
    basis = [b.get("scope") or {} for b in decision.get("basis", ())]
    try:
        found = union_coverage(target, basis)["decision"] if basis else "false"
    except ValueError as exc:
        return f"{dimension} cannot be decided there: {exc}"
    if found != "true":
        return f"{dimension} is not full at the asked point ({rule} over the whole target)"
    return None


def _failed_elsewhere(inside: Sequence[Mapping[str, Any]], request: Mapping[str, Any]) -> list[str]:
    """The failures of the failed scenarios, when none of them can lie at the asked point.

    Empty without a request, or when some failure lies or may lie at the point.
    """
    if not request:
        return []
    out = []
    for item in inside:
        if item["status"] != "failed":
            continue
        point = {**item["scenario"], **request}
        for failure in item.get("failures", ()):
            if failure["refutes"] == "true" and _failure_lies(failure, point) != "false":
                return []
            out.append(f"{failure['evidence_id']} at {_region_text(failure['scope'])}")
    return out


def statistical_level(
    row: Mapping[str, Any], over: Iterable[Mapping[str, Any]]
) -> dict[str, Any] | None:
    """How likely it is at least that every statistical record that covers ``over`` holds."""
    levels = row.get("levels") or {}
    behind = sorted({name for scenario in over for name in scenario.get("by", ())})
    return all_hold(levels.get(name) for name in behind)


def assertion(
    row: Mapping[str, Any], at: Mapping[str, Any], require: Sequence[str] = ()
) -> dict[str, Any]:
    """May the claim of a coverage ``row`` be stated as established, here or at all?

    ``at`` fixes some dimensions to one value each (empty: the whole target). The verdict is

    - ``established``: every scenario in question is covered and the audit says
      ``supported``;
    - ``established_here``: every scenario at ``at`` is covered, but the claim as a whole
      is not supported; only the restricted statement may be made;
    - ``contradicted``: a counted record failed in one of the scenarios, at ``at`` when it
      is given (a counterexample elsewhere in the same scenario gives ``not_established``:
      the records over that scenario are refuted inside it, ADR-0022);
    - ``outside_target``: ``at`` lies outside the claim's target scope, which says nothing
      there (an extrapolation, not a gap);
    - ``not_established``: anything else (uncovered, unknown, stale, a requirement not met,
      a dimension the target does not mention, a claim that does not say for which cases it
      holds and that no proof or review supports, ADR-0041).

    ``require`` names assurance dimensions (:data:`ASSURANCE_DIMENSIONS`) whose scoped
    decision (:func:`scoped_assurance`) must be ``full`` and current at ``at``; any other
    status turns ``established`` and ``established_here`` into ``not_established``
    (ADR-0021: unknown, partial, stale or disputed never opens a release assertion).
    Raises :class:`ValueError` for a dimension that does not exist.

    ``say`` is a sentence that states no more than the verdict allows. When the records behind
    it hold with a stated probability only, the sentence says so (``confidence``).
    """
    unknown_names = sorted(set(require) - set(ASSURANCE_DIMENSIONS))
    if unknown_names:
        raise ValueError(
            f"unknown assurance dimension(s) {unknown_names}; one of {list(ASSURANCE_DIMENSIONS)}"
        )
    claim_id = row["claim_id"]
    target = row.get("target") or {}
    support = row.get("support")
    reasons: list[str] = []
    silent = sorted(n for n in at if n not in target)
    request: dict[str, Any] = {}
    for name in sorted(set(at) - set(silent)):
        wanted = _point(target, name, at[name])
        if wanted is None:
            reasons.append(f"{name}={at[name]!r} cannot be placed in the target's {name}")
        else:
            request[name] = wanted
    where = ", ".join(f"{n}={at[n]}" for n in sorted(at)) or "its whole target"
    there = f" at {where}" if at or target else ""
    inside: list[Mapping[str, Any]] = []
    maybe = bool(reasons)
    for item in row.get("scenarios", []):
        if not request:
            inside.append(item)
            continue
        restricted = {n: item["scenario"][n] for n in request if n in item["scenario"]}
        try:
            verdict = (
                contains(restricted, request) if len(restricted) == len(request) else "unknown"
            )
        except ValueError as exc:  # NaN, infinity, a list or a boolean where numbers are listed
            reasons.append(f"the value at {where} cannot be compared: {exc}")
            maybe = True
            break
        if verdict == "true":
            inside.append(item)
        elif verdict == "unknown":
            maybe = True
    if silent:
        reasons.append("the target scope does not mention " + ", ".join(silent))
    statuses = [s["status"] for s in inside]
    stale = sorted({e for s in inside for e in s.get("stale", [])})
    if not inside and not maybe and not silent and request and row.get("scenarios"):
        verdict = "outside_target"
        reasons.append(
            f"no scenario of the target {json.dumps(target, sort_keys=True)} is at {where}"
        )
    elif "failed" in statuses and (elsewhere := _failed_elsewhere(inside, request)):
        # the records over this scenario are refuted inside it, so they no longer show that
        # the claim holds at the asked point; nothing is known to fail there either
        verdict = "not_established"
        reasons.append(
            "a failing record lies elsewhere in the scenario that holds "
            f"{where}: " + "; ".join(elsewhere)
        )
    elif "failed" in statuses:
        verdict = "contradicted"
        reasons.append(f"{statuses.count('failed')} scenario(s) have a failing counted record")
    elif (
        silent
        or maybe
        or not inside
        or any(s["status"] != "covered" or not s.get("requirement_met") for s in inside)
    ):
        verdict = "not_established"
        open_ = [s for s in inside if s["status"] != "covered" or not s.get("requirement_met")]
        if not target:
            reasons.insert(0, "the claim does not say for which cases it holds")
        elif open_:
            counts = {k: sum(1 for s in open_ if s["status"] == k) for k in STATUSES}
            reasons.append(
                "not covered: "
                + ", ".join(f"{v} {k}" for k, v in counts.items() if v)
                + f" of {len(inside)} scenario(s)"
            )
        if stale:
            reasons.append("stale record(s) would apply after a re-run: " + ", ".join(stale))
        if not row.get("scenarios"):
            reasons.append("the claim has no target scenario to cover")
    elif support == "supported":
        verdict = "established"
    elif at:
        verdict = "established_here"
        reasons.append(f"the claim as a whole is {support}")
    else:
        verdict = "not_established"
        reasons.append(f"every scenario is covered, but the audit says {support}")
    held = row.get("held") or ()
    over = row.get("held_over") or [None] * len(held)
    # a doubt about some cases keeps nobody from relying on what was shown at the others
    here = [
        why
        for why, scope in zip(held, over, strict=True)
        if not (scope and request) or meets(scope, request) != "false"
    ]
    if here and verdict in ("established", "established_here", "not_established"):
        verdict = "not_established"
        reasons.extend(here)
    if verdict in ("established", "established_here"):
        lacking = [
            problem
            for name in sorted(set(require))
            if (problem := _required_problem(row, name, request)) is not None
        ]
        if lacking:
            verdict = "not_established"
            reasons.extend(f"required assurance: {p}" for p in lacking)
    forms = sorted({f for s in inside for f in s.get("forms", [])})
    may_assert = verdict in ("established", "established_here")
    level = statistical_level(row, inside) if may_assert else None
    say = {
        "established": f"{claim_id} is supported{there or ' as stated'} ({', '.join(forms)}).",
        "established_here": (
            f"{claim_id} holds at {where} by {', '.join(forms)}; "
            f"it is not established for its whole target ({support})."
        ),
        "not_established": f"{claim_id} is not established{there} ({'; '.join(reasons)}).",
        "contradicted": f"Contradicted: {claim_id} has failing evidence{there}.",
        "outside_target": (
            f"{claim_id} says nothing about {where}: it lies outside the claim's target scope."
        ),
    }[verdict]
    if level is not None:
        say += (
            f" It rests on {level['records']} statistical record(s), which all hold with "
            f"probability at least {level['at_least']}."
        )
    return {
        "claim_id": claim_id,
        "at": dict(at),
        "verdict": verdict,
        "may_assert": may_assert,
        "confidence": level,
        "support": support,
        "scenarios": len(inside),
        "statuses": {k: statuses.count(k) for k in STATUSES if statuses.count(k)},
        "forms": forms,
        "reasons": reasons,
        "required": sorted(set(require)),
        "say": say,
    }
