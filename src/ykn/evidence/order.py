"""Order of accuracy, three-grid solution verification and manufactured-universe coverage.

A test reports the raw numbers of a verification study (``ykn.evidence.pytest_plugin``:
``observe_order``, ``observe_grids``, ``observe_coverage``); the audit recomputes the verdict
here before it counts the record (ADR-0018). Three kinds of study:

``order``    code verification by the method of exact or manufactured solutions: the error
             against the exact solution at three or more mesh sizes, each refined by at
             least 1.1. The observed order of each consecutive pair is
             ``ln(e_coarse / e_fine) / ln(h_coarse / h_fine)``. Verified when the error falls
             at every refinement and the two finest orders are both within the declared
             ``tolerance`` of ``formal_order`` (one order could agree by chance).

``grid``     solution verification without an exact solution: one quantity at three mesh
             sizes with a constant refinement ratio ``r >= 1.1``. With ``f1`` the finest,
             ``p = ln((f3 - f2) / (f2 - f1)) / ln r``, the Richardson estimate
             ``f1 + (f1 - f2) / (r^p - 1)`` and the grid convergence index of the fine grid
             ``GCI12 = 1.25 |(f1 - f2) / f1| / (r^p - 1)``. Differences of opposite sign
             (oscillatory convergence) or growing differences (``p <= 0``, divergence) give
             no verdict. Verified when ``p`` is within ``tolerance`` of ``formal_order`` and
             ``GCI12 <= error_bound``. The tutorial's asymptotic-range ratio
             ``GCI23 / (r^p GCI12)`` is reported, not judged: with ``p`` from the same three
             grids it equals ``|f1 / f2|`` identically, so it shows nothing about the
             asymptotic range (found in review).

``coverage`` the method of manufactured universes: for each manufactured experiment the
             interval a UQ method predicted and the manufactured truth. The exact
             (Clopper-Pearson) interval of the coverage rate at ``confidence`` must contain
             ``nominal`` and be no wider than ``max_width``. How few trials can pass depends
             on the declared ``confidence`` and ``max_width``, which the verdict reports.

Which study fits which record: :func:`fits`. A tolerance must be below the formal order, so
that the check cannot accept a solution that does not converge.

Formulas: the NASA Glenn NPARC tutorial "Examining Spatial (Grid) Convergence" (its worked
example is a unit test) and arXiv:2007.14376, eq. 12; sources and how far each was read:
research/04_literature_2026-12.md. No source read gives a numeric tolerance between observed
and formal order, so every threshold is declared by the study and reported with the verdict.
Pure and standard-library only.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

__all__ = [
    "FACTOR_OF_SAFETY",
    "STUDY_KINDS",
    "check_study",
    "clopper_pearson",
    "encode",
    "fits",
    "observed_orders",
    "three_grids",
]

#: The study kinds :func:`check_study` judges.
STUDY_KINDS: Final = ("order", "grid", "coverage")
#: Factor of safety of the grid convergence index over three grids (NPARC tutorial).
FACTOR_OF_SAFETY: Final = 1.25
_MIN_RATIO: Final = 1.1
_MAX_LEVELS: Final = 64
_MAX_TRIALS: Final = 10_000
_RATIO_SPREAD: Final = 1e-6
_BISECTIONS: Final = 64
#: Oracles of a study against an exact or manufactured solution.
SOLUTION_ORACLES: Final = frozenset({"exact_solution", "manufactured_solution"})
#: Evidence kinds a manufactured-universe study may back: a numerical test, never validation.
COVERAGE_KINDS: Final = frozenset({"independent_numerical_test", "benchmark"})
_DECIMAL: Final = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|-?inf|nan")


class _Invalid(ValueError):
    """A study whose numbers cannot be judged."""


def _number(value: Any, name: str, *, positive: bool = False) -> float:
    """A finite number; a decimal string counts (hashed records hold no floats, ADR-0004)."""
    if isinstance(value, str):
        if _DECIMAL.fullmatch(value) is None:
            raise _Invalid(f"{name} must be a number")
        number = float(value)
    elif isinstance(value, bool) or not isinstance(value, int | float):
        raise _Invalid(f"{name} must be a number")
    else:
        number = float(value)
    if not math.isfinite(number):
        raise _Invalid(f"{name} must be finite")
    if positive and number <= 0.0:
        raise _Invalid(f"{name} must be positive")
    return number


def _fraction(value: Any, name: str) -> float:
    number = _number(value, name)
    if not 0.0 < number < 1.0:
        raise _Invalid(f"{name} must lie strictly between 0 and 1")
    return number


def _levels(study: Mapping[str, Any], field: str, *, minimum: int) -> list[tuple[float, float]]:
    """``(h, value)`` pairs, coarsest first; refuses repeated or unordered mesh sizes."""
    levels = study.get("levels")
    if not isinstance(levels, list) or not minimum <= len(levels) <= _MAX_LEVELS:
        raise _Invalid(f"levels must be a list of {minimum} to {_MAX_LEVELS} entries")
    pairs = []
    for index, level in enumerate(levels):
        if not isinstance(level, Mapping) or set(level) != {"h", field}:
            raise _Invalid(f"levels[{index}] must be an object with h and {field}")
        pairs.append(
            (
                _number(level["h"], f"levels[{index}].h", positive=True),
                _number(level[field], f"levels[{index}].{field}"),
            )
        )
    pairs.sort(key=lambda pair: -pair[0])
    if len({h for h, _ in pairs}) != len(pairs):
        raise _Invalid("levels repeat a mesh size h")
    for (coarse, _), (fine, _) in itertools.pairwise(pairs):
        if coarse / fine < _MIN_RATIO:
            raise _Invalid(f"a refinement ratio {coarse / fine:.4g} is below {_MIN_RATIO}")
    return pairs


def observed_orders(levels: Sequence[tuple[float, float]]) -> list[float]:
    """Observed order of each consecutive pair of ``(h, error)``, coarsest first."""
    orders = []
    for (h_coarse, e_coarse), (h_fine, e_fine) in itertools.pairwise(levels):
        orders.append(math.log(e_coarse / e_fine) / math.log(h_coarse / h_fine))
    return orders


def three_grids(fine: float, medium: float, coarse: float, ratio: float) -> dict[str, float]:
    """Observed order, Richardson estimate, GCI of both grid pairs and their ratio.

    ``fine``, ``medium``, ``coarse`` are the quantity on meshes refined by the constant
    ``ratio``; the differences must be nonzero and of one sign (monotone convergence).
    """
    lower, upper = medium - fine, coarse - medium
    if lower == 0.0 or upper == 0.0:
        raise _Invalid("two grids give the same value: the order cannot be estimated")
    if (lower > 0.0) != (upper > 0.0):
        raise _Invalid("the differences change sign (oscillatory convergence): no verdict")
    if fine == 0.0 or medium == 0.0:
        raise _Invalid("a relative error needs a nonzero value on the fine and medium grids")
    order = math.log(upper / lower) / math.log(ratio)
    if order <= 0.0:
        raise _Invalid(
            f"the differences do not shrink (observed order {order:.4g}): the quantity "
            "does not converge on these grids"
        )
    gain = ratio**order - 1.0
    gci_fine = FACTOR_OF_SAFETY * abs((fine - medium) / fine) / gain
    gci_coarse = FACTOR_OF_SAFETY * abs((medium - coarse) / medium) / gain
    return {
        "observed_order": order,
        "extrapolated": fine + (fine - medium) / gain,
        "gci_fine": gci_fine,
        "gci_coarse": gci_coarse,
        "asymptotic_ratio": gci_coarse / (ratio**order * gci_fine),
    }


def _binomial_tail(successes: int, trials: int, rate: float, *, upper: bool) -> float:
    """``P(X >= successes)`` when ``upper`` else ``P(X <= successes)``, X ~ Binomial."""
    if rate <= 0.0:
        return 1.0 if (not upper or successes == 0) else 0.0
    if rate >= 1.0:
        return 1.0 if (upper or successes == trials) else 0.0
    terms = range(successes, trials + 1) if upper else range(successes + 1)
    log_rate, log_rest = math.log(rate), math.log1p(-rate)
    base = math.lgamma(trials + 1)
    # one exponent: the log binomial coefficient alone overflows exp past about 1000 trials
    return math.fsum(
        math.exp(
            base
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * log_rate
            + (trials - k) * log_rest
        )
        for k in terms
    )


def _solve(function: Any, target: float) -> float:
    """The rate in [0, 1] where the increasing ``function`` reaches ``target`` (bisection)."""
    low, high = 0.0, 1.0
    for _ in range(_BISECTIONS):  # 2^-64 is below double precision on [0, 1]
        middle = (low + high) / 2.0
        if function(middle) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def clopper_pearson(successes: int, trials: int, confidence: float) -> tuple[float, float]:
    """The exact two-sided ``confidence`` interval of a binomial rate."""
    if trials < 1 or not 0 <= successes <= trials:
        raise _Invalid("successes must lie between 0 and the number of trials (at least 1)")
    tail = (1.0 - confidence) / 2.0
    lower = (
        0.0
        if successes == 0
        else _solve(lambda r: _binomial_tail(successes, trials, r, upper=True), tail)
    )
    upper = (
        1.0
        if successes == trials
        else _solve(lambda r: 1.0 - _binomial_tail(successes, trials, r, upper=False), 1 - tail)
    )
    return lower, upper


def _order_and_tolerance(study: Mapping[str, Any]) -> tuple[float, float]:
    formal = _number(study.get("formal_order"), "formal_order", positive=True)
    tolerance = _number(study.get("tolerance"), "tolerance", positive=True)
    if tolerance >= formal:
        raise _Invalid(
            f"tolerance {tolerance:g} must be below the formal order {formal:g}, "
            "or a solution that does not converge would pass"
        )
    return formal, tolerance


def _judge_order(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    formal, tolerance = _order_and_tolerance(study)
    levels = _levels(study, "error", minimum=3)
    if any(error <= 0.0 for _, error in levels):
        raise _Invalid("every error must be positive (an exact result shows no order)")
    orders = observed_orders(levels)
    reasons = []
    if any(fine >= coarse for (_, coarse), (_, fine) in itertools.pairwise(levels)):
        reasons.append("the error does not fall at every refinement")
    off = [p for p in orders[-2:] if abs(p - formal) > tolerance]
    if off:
        reasons.append(
            "the two finest observed orders "
            + ", ".join(f"{p:.4g}" for p in orders[-2:])
            + f" are not both within {tolerance:g} of the formal order {formal:g}"
        )
    values = {"observed_orders": orders, "formal_order": formal, "tolerance": tolerance}
    return reasons, values


def _judge_grid(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    formal, tolerance = _order_and_tolerance(study)
    bound = _number(study.get("error_bound"), "error_bound", positive=True)
    levels = _levels(study, "value", minimum=3)
    if len(levels) != 3:
        raise _Invalid("a grid study takes exactly three levels")
    (h3, coarse), (h2, medium), (h1, fine) = levels
    ratio = h2 / h1
    if abs(h3 / h2 - ratio) > _RATIO_SPREAD * ratio:
        raise _Invalid(
            "the refinement ratio is not constant (no formula for a varying ratio is supported)"
        )
    found = three_grids(fine, medium, coarse, ratio)
    reasons = []
    if abs(found["observed_order"] - formal) > tolerance:
        reasons.append(
            f"the observed order {found['observed_order']:.4g} is not within {tolerance:g} "
            f"of the formal order {formal:g}"
        )
    if found["gci_fine"] > bound:
        reasons.append(
            f"the grid convergence index {found['gci_fine']:.4g} exceeds the bound {bound:g}"
        )
    values = {
        **found,
        "ratio": ratio,
        "formal_order": formal,
        "tolerance": tolerance,
        "error_bound": bound,
        "factor_of_safety": FACTOR_OF_SAFETY,
    }
    return reasons, values


def _judge_coverage(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    nominal = _fraction(study.get("nominal"), "nominal")
    confidence = _fraction(study.get("confidence"), "confidence")
    width = _fraction(study.get("max_width"), "max_width")
    trials = study.get("trials")
    if not isinstance(trials, list) or not 1 <= len(trials) <= _MAX_TRIALS:
        raise _Invalid(f"trials must be a list of 1 to {_MAX_TRIALS} entries")
    inside = 0
    for index, trial in enumerate(trials):
        if not isinstance(trial, Mapping) or set(trial) != {"lower", "upper", "truth"}:
            raise _Invalid(f"trials[{index}] must be an object with lower, upper and truth")
        lower = _number(trial["lower"], f"trials[{index}].lower")
        upper = _number(trial["upper"], f"trials[{index}].upper")
        truth = _number(trial["truth"], f"trials[{index}].truth")
        if lower > upper:
            raise _Invalid(f"trials[{index}] has lower above upper")
        inside += lower <= truth <= upper
    low, high = clopper_pearson(inside, len(trials), confidence)
    reasons = []
    if not low <= nominal <= high:
        side = "below" if high < nominal else "above"
        reasons.append(
            f"the coverage {inside}/{len(trials)} is {side} the nominal {nominal:g} "
            f"(interval {low:.4g} to {high:.4g})"
        )
    if high - low > width:
        reasons.append(
            f"the coverage interval is {high - low:.4g} wide, more than {width:g}: "
            "too few trials to judge"
        )
    values = {
        "covered": inside,
        "trials": len(trials),
        "interval": [low, high],
        "nominal": nominal,
        "confidence": confidence,
        "max_width": width,
    }
    return reasons, values


_JUDGES: Final = {"order": _judge_order, "grid": _judge_grid, "coverage": _judge_coverage}


def encode(study: Mapping[str, Any]) -> dict[str, Any]:
    """``study`` with every float written as its shortest round-trip decimal string.

    A run artifact is canonical JSON, which holds no floats (ADR-0004); :func:`check_study`
    reads the strings back to the same floats.
    """

    def plain(value: Any) -> Any:
        if value is None or isinstance(value, bool | str):
            return value
        if isinstance(value, int):
            return int(value)
        if isinstance(value, float):
            return repr(float(value))  # a numpy float64 reprs as "np.float64(...)" otherwise
        if isinstance(value, Mapping):
            return {str(k): plain(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return [plain(v) for v in value]
        try:  # another real number type (numpy, decimal): its float value
            return repr(float(value))
        except (TypeError, ValueError):
            return value

    return {str(k): plain(v) for k, v in study.items()}


def fits(study_kind: object, evidence_kind: object, oracle: object) -> str | None:
    """Why a study of ``study_kind`` cannot back a record of this kind and oracle, or ``None``.

    ``order``: a ``convergence_study`` against an exact or manufactured solution. ``grid``: a
    ``convergence_study`` (no exact solution needed). ``coverage``: a numerical test
    (:data:`COVERAGE_KINDS`) with a ``manufactured_universe`` oracle; synthetic data never
    backs ``experimental_validation``.
    """
    if study_kind == "order" and (
        evidence_kind != "convergence_study" or oracle not in SOLUTION_ORACLES
    ):
        return (
            "an order study backs a convergence_study with an exact_solution or "
            "manufactured_solution oracle"
        )
    if study_kind == "grid" and (
        evidence_kind != "convergence_study" or oracle == "manufactured_universe"
    ):
        return "a grid study backs a convergence_study"
    if study_kind == "coverage" and (
        evidence_kind not in COVERAGE_KINDS or oracle != "manufactured_universe"
    ):
        return (
            "a coverage study backs an independent_numerical_test or benchmark with a "
            "manufactured_universe oracle"
        )
    if study_kind not in STUDY_KINDS:
        return f"a study kind is one of {list(STUDY_KINDS)}"
    return None


def check_study(study: object) -> dict[str, Any]:
    """The verdict on one study block: ``verified``, ``not_verified`` or ``invalid``.

    Returns ``{"kind", "verdict", "reasons", "values"}``; never raises on bad input.
    """
    kind = study.get("kind") if isinstance(study, Mapping) else None
    if not isinstance(study, Mapping) or not isinstance(kind, str) or kind not in _JUDGES:
        return {
            "kind": kind if isinstance(kind, str) else None,
            "verdict": "invalid",
            "reasons": [f"a study is an object whose kind is one of {list(STUDY_KINDS)}"],
            "values": {},
        }
    try:
        reasons, values = _JUDGES[kind](study)
    except (OverflowError, ZeroDivisionError, ValueError, TypeError) as problem:
        return {"kind": kind, "verdict": "invalid", "reasons": [str(problem)], "values": {}}
    return {
        "kind": kind,
        "verdict": "not_verified" if reasons else "verified",
        "reasons": reasons,
        "values": values,
    }
