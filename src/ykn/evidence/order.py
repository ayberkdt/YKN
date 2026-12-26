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
             sizes, each refined by at least 1.1. With ``f1`` the finest and a constant
             ratio ``r``, ``p = ln((f3 - f2) / (f2 - f1)) / ln r``; with two ratios
             ``r21 = h2 / h1`` and ``r32 = h3 / h2``, ``p`` solves equation 3 of the ASME
             procedure (:func:`ykn.evidence.studybase.order_of_three`, ADR-0034). The
             Richardson estimate is ``f1 + (f1 - f2) / (r21^p - 1)`` and the grid convergence
             index of the fine grid ``GCI12 = 1.25 |(f1 - f2) / f1| / (r21^p - 1)``.
             Differences of opposite sign (oscillatory convergence) or differences that do
             not shrink with the mesh (no ``p > 0``, divergence) give no verdict. Verified
             when ``p`` is within ``tolerance`` of ``formal_order`` and
             ``GCI12 <= error_bound``. The tutorial's asymptotic-range ratio
             ``GCI23 / (r21^p GCI12)`` is reported, not judged: with ``p`` from the same
             three grids it equals ``|f1 / f2|`` identically, so it shows nothing about the
             asymptotic range (found in review).

``lsq_grid`` solution verification on four or more grids by the least-squares version of
             the GCI (Eça and Hoekstra, 2nd Workshop on CFD Uncertainty Analysis, Lisbon
             2006, section 2): ``phi_i = phi_o + alpha h_i^p`` fitted by least squares,
             standard deviation of the fit ``U_s = sqrt(S^2 / (n_g - 3))``, ``delta_RE =
             phi_1 - phi_o`` on the finest grid and ``Delta_M`` the largest difference
             between any two solutions. For monotonic convergence (``p > 0``) the
             uncertainty is ``1.25 delta_RE + U_s`` for ``0.95 <= p < 2.05``,
             ``min(1.25 delta_RE + U_s, 1.25 Delta_M)`` for ``p < 0.95`` and
             ``max(1.25 delta*_RE + U_s, 1.25 Delta_M)`` for ``p >= 2.05``, where
             ``delta*_RE`` comes from the fit with ``p`` fixed at 2; otherwise ``3 Delta_M``.
             The paper states the procedure for nominally second-order methods, so
             ``formal_order`` must be 2. Verified on monotonic convergence with
             ``U / |phi_1| <= error_bound``. Unlike the three-grid study it needs no
             declared order tolerance: the order decides the safety factor.

``validation`` the ASME V&V 20 comparison (as restated in K. Dowding, SAND2016-5342C):
             ``E = S - D`` and, for independent errors, ``u_val = sqrt(u_num^2 +
             u_input^2 + u_D^2)``, one standard deviation of their combined error. The model
             error lies in ``[E - U, E + U]`` with the stated ``confidence``, where ``U`` is
             ``u_val`` times the coverage factor of the stated ``error_distribution``
             (ADR-0038; :mod:`ykn.evidence.expanded`). The standard leaves adequacy to the
             intended use, so the study declares ``required`` (YKN's rule): verified when
             ``|E| + U <= required``. The root-sum-square needs independent errors: the
             study states ``independence: "declared"`` or ``correlations`` (JCGM 100:2008
             eq. 16 with the coefficients 1, 1, -1; ADR-0021;
             :func:`ykn.evidence.studybase.validation_uncertainty`). A study silent on
             either point is ``conditional``.

``area``     the area validation metric of Ferson, Oberkampf and Ginzburg (REC 2008,
             section 2): ``d = integral |F(x) - S_n(x)| dx`` between the empirical
             distribution of the model's realizations and that of the measurements, in
             the units of the quantity; two single values give their difference. Verified
             when ``d <= max_area`` (declared, YKN's rule).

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

import bisect
import itertools
import math
import numbers
from collections.abc import Callable, Collection, Mapping, Sequence
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final

from ykn.evidence import reliability
from ykn.evidence.expanded import expand
from ykn.evidence.records import ranged_dimensions
from ykn.evidence.scope import contains, scenario_text, written
from ykn.evidence.studybase import ASSUMPTIONS as _ASSUMPTIONS
from ykn.evidence.studybase import BISECTIONS as _BISECTIONS
from ykn.evidence.studybase import MAX_TRIALS as _MAX_TRIALS
from ykn.evidence.studybase import Invalid as _Invalid
from ykn.evidence.studybase import binomial_tail as _binomial_tail
from ykn.evidence.studybase import fraction as _fraction
from ykn.evidence.studybase import number as _number
from ykn.evidence.studybase import order_of_three
from ykn.evidence.studybase import solve as _solve
from ykn.evidence.studybase import validation_uncertainty as _validation_uncertainty

if TYPE_CHECKING:
    from ykn.reading.project import Sources

__all__ = [
    "FACTOR_OF_SAFETY",
    "STUDY_KINDS",
    "VALIDATION_KINDS",
    "area_metric",
    "check_study",
    "clopper_pearson",
    "encode",
    "fits",
    "least_squares_order",
    "observed_orders",
    "other_function",
    "scope_misfit",
    "three_grids",
]

#: The study kinds :func:`check_study` judges.
STUDY_KINDS: Final = (
    "order",
    "grid",
    "lsq_grid",
    "coverage",
    "validation",
    "area",
    *reliability.STUDY_KINDS,
)
#: Factor of safety of the grid convergence index over three grids (NPARC tutorial).
FACTOR_OF_SAFETY: Final = 1.25
_MIN_RATIO: Final = 1.1
_MAX_LEVELS: Final = 64
_RATIO_SPREAD: Final = 1e-6
#: Observed-order bounds of the least-squares search and the step of its first scan.
_ORDER_SPAN: Final = 8.0
_ORDER_STEP: Final = 0.005
#: Evidence kinds and oracle of a study against measurements.
VALIDATION_KINDS: Final = frozenset({"experimental_validation"})
#: Oracles of a study against an exact or manufactured solution.
SOLUTION_ORACLES: Final = frozenset({"exact_solution", "manufactured_solution"})
#: Evidence kinds a manufactured-universe study may back: a numerical test, never validation.
COVERAGE_KINDS: Final = frozenset({"independent_numerical_test", "benchmark"})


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


def three_grids(
    fine: float, medium: float, coarse: float, ratio: float, coarse_ratio: float | None = None
) -> dict[str, float]:
    """Observed order, Richardson estimate, GCI of both grid pairs and their ratio.

    ``ratio`` refines the medium mesh to the fine one and ``coarse_ratio`` (the same when
    left out) the coarse mesh to the medium one; the differences must be nonzero and of one
    sign (monotone convergence).
    """
    coarser = ratio if coarse_ratio is None else coarse_ratio
    lower, upper = medium - fine, coarse - medium
    if lower == 0.0 or upper == 0.0:
        raise _Invalid("two grids give the same value: the order cannot be estimated")
    if (lower > 0.0) != (upper > 0.0):
        raise _Invalid("the differences change sign (oscillatory convergence): no verdict")
    if fine == 0.0 or medium == 0.0:
        raise _Invalid("a relative error needs a nonzero value on the fine and medium grids")
    order = order_of_three(upper / lower, ratio, coarser)
    if order is None:
        raise _Invalid(
            f"the differences do not shrink with the mesh ({upper / lower:.4g} times from the "
            "finer pair to the coarser): the quantity does not converge on these grids"
        )
    gain = ratio**order - 1.0
    gci_fine = FACTOR_OF_SAFETY * abs((fine - medium) / fine) / gain
    gci_coarse = FACTOR_OF_SAFETY * abs((medium - coarse) / medium) / (coarser**order - 1.0)
    return {
        "observed_order": order,
        "extrapolated": fine + (fine - medium) / gain,
        "gci_fine": gci_fine,
        "gci_coarse": gci_coarse,
        "asymptotic_ratio": gci_coarse / (ratio**order * gci_fine),
    }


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
    ratio, coarser = h2 / h1, h3 / h2
    if abs(coarser - ratio) <= _RATIO_SPREAD * ratio:
        coarser = ratio  # one ratio written with rounded mesh sizes
    found = three_grids(fine, medium, coarse, ratio, coarser)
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
        "coarse_ratio": coarser,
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


def _fit(levels: Sequence[tuple[float, float]], order: float) -> tuple[float, float, float]:
    """``(phi_o, alpha, S^2)`` of ``phi = phi_o + alpha (h / h_1)^order`` by least squares."""
    finest = levels[-1][0]
    xs = [(h / finest) ** order for h, _ in levels]
    ys = [value for _, value in levels]
    mean_x, mean_y = math.fsum(xs) / len(xs), math.fsum(ys) / len(ys)
    spread = math.fsum((x - mean_x) ** 2 for x in xs)
    if spread == 0.0:
        raise _Invalid("the grids are too close to fit an order")
    alpha = math.fsum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / spread
    origin = mean_y - alpha * mean_x
    squares = math.fsum((y - origin - alpha * x) ** 2 for x, y in zip(xs, ys, strict=True))
    return origin, alpha, squares


def least_squares_order(levels: Sequence[tuple[float, float]]) -> tuple[float, float, float]:
    """``(p, phi_o, S^2)`` minimising ``S`` of Eça and Hoekstra's eq. 3 over ``p``.

    ``levels`` are ``(h, phi)``, coarsest first. A scan over ``|p| <= 8`` in steps of 0.005
    (``p = 0`` cannot be fitted) and a golden-section refinement around the best step.
    """

    def squares(order: float) -> float:
        return _fit(levels, order)[2]

    candidates = [
        k * _ORDER_STEP
        for k in range(-round(_ORDER_SPAN / _ORDER_STEP), round(_ORDER_SPAN / _ORDER_STEP) + 1)
        if k != 0
    ]
    best = min(candidates, key=squares)
    low, high = best - _ORDER_STEP, best + _ORDER_STEP
    if low < 0.0 < high:  # stay on the side of zero the scan chose
        low, high = (1e-9, high) if best > 0 else (low, -1e-9)
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    for _ in range(_BISECTIONS):
        left, right = high - ratio * (high - low), low + ratio * (high - low)
        if squares(left) <= squares(right):
            high = right
        else:
            low = left
    order = (low + high) / 2.0
    if squares(best) < squares(order):
        order = best
    order = max(-_ORDER_SPAN, min(_ORDER_SPAN, order))  # the search does not look past the span
    origin, _, residual = _fit(levels, order)
    return order, origin, residual


def _judge_lsq_grid(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    formal = _number(study.get("formal_order"), "formal_order", positive=True)
    if formal != 2.0:
        raise _Invalid(
            "formal_order must be 2: the least-squares procedure read (Eça and Hoekstra "
            "2006) is stated for nominally second-order methods"
        )
    bound = _number(study.get("error_bound"), "error_bound", positive=True)
    levels = _levels(study, "value", minimum=4)
    values = [value for _, value in levels]
    fine = values[-1]
    if len(set(values)) == 1:
        raise _Invalid("every grid gives the same value: no order can be estimated")
    if fine == 0.0:
        raise _Invalid("a relative uncertainty needs a nonzero value on the finest grid")
    order, origin, residual = least_squares_order(levels)
    deviation = math.sqrt(residual / (len(levels) - 3))
    error = abs(fine - origin)
    spread = max(values) - min(values)
    fixed = abs(fine - _fit(levels, 2.0)[0])
    # YKN's rule on top of the paper's "p > 0": an order within one scan step of zero is a fit
    # of a quantity without a limit (phi ~ ln h has its least-squares minimum at p -> 0, and
    # its side of zero is decided by rounding; found in review)
    if order < _ORDER_STEP:
        condition, uncertainty = "not monotonic convergence", 3.0 * spread
    elif order < 0.95:
        condition = "monotonic convergence"
        uncertainty = min(FACTOR_OF_SAFETY * error + deviation, FACTOR_OF_SAFETY * spread)
    elif order < 2.05:
        condition, uncertainty = "monotonic convergence", FACTOR_OF_SAFETY * error + deviation
    else:
        condition = "monotonic convergence"
        uncertainty = max(FACTOR_OF_SAFETY * fixed + deviation, FACTOR_OF_SAFETY * spread)
    relative = uncertainty / abs(fine)
    reasons = []
    if order < _ORDER_STEP:
        reasons.append(
            f"the least-squares order {order:.4g} shows no monotonic convergence; "
            f"the uncertainty is 3 times the data range"
        )
    if relative > bound:
        reasons.append(
            f"the relative uncertainty {relative:.4g} of the finest grid exceeds the bound "
            f"{bound:g}"
        )
    values_out = {
        "observed_order": order,
        "extrapolated": origin,
        "fit_deviation": deviation,
        "error_estimate": error,
        "fixed_order_error": fixed,
        "data_range": spread,
        "condition": condition,
        "uncertainty": uncertainty,
        "relative_uncertainty": relative,
        "formal_order": formal,
        "error_bound": bound,
    }
    return reasons, values_out


def _judge_validation(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    simulation = _number(study.get("simulation"), "simulation")
    measured = _number(study.get("measured"), "measured")
    parts = {}
    for name in ("u_num", "u_input", "u_measured"):
        parts[name] = _number(study.get(name), name)
        if parts[name] < 0.0:
            raise _Invalid(f"{name} must not be negative")
    required = _number(study.get("required"), "required", positive=True)
    comparison = simulation - measured
    uncertainty, assumptions, design = _validation_uncertainty(parts, study)
    if uncertainty == 0.0:
        raise _Invalid(
            "u_num, u_input and u_measured are all zero: a comparison with no stated "
            "uncertainty cannot be judged"
        )
    expanded, unstated, level = expand(study, parts, uncertainty)
    reach = abs(comparison) + expanded
    reasons = []
    if reach > required:
        factor = float(level["coverage_factor"])
        reasons.append(
            f"the model error may reach {reach:.4g} (|E| {abs(comparison):.4g} + {factor:.4g} x "
            f"u_val {uncertainty:.4g}), more than the required {required:g}"
        )
    values = {
        "comparison_error": comparison,
        "validation_uncertainty": uncertainty,
        "model_error_interval": [comparison - expanded, comparison + expanded],
        "model_error_distinguishable": abs(comparison) > expanded,
        "required": required,
        **parts,
        **design,
        **level,
        _ASSUMPTIONS: [*assumptions, *unstated],
    }
    return reasons, values


def area_metric(predictions: Sequence[float], measurements: Sequence[float]) -> float:
    """``integral |F(x) - S_n(x)| dx`` between two empirical distribution functions."""
    model, data = sorted(predictions), sorted(measurements)
    points = sorted(set(model) | set(data))
    pieces = []
    for left, right in itertools.pairwise(points):
        below_model = bisect.bisect_right(model, left) / len(model)
        below_data = bisect.bisect_right(data, left) / len(data)
        pieces.append(abs(below_model - below_data) * (right - left))
    return math.fsum(pieces)


def _samples(study: Mapping[str, Any], field: str) -> list[float]:
    found = study.get(field)
    if not isinstance(found, list) or not 1 <= len(found) <= _MAX_TRIALS:
        raise _Invalid(f"{field} must be a list of 1 to {_MAX_TRIALS} numbers")
    return [_number(value, f"{field}[{index}]") for index, value in enumerate(found)]


def _judge_area(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    predictions = _samples(study, "predictions")
    measurements = _samples(study, "measurements")
    limit = _number(study.get("max_area"), "max_area", positive=True)
    area = area_metric(predictions, measurements)
    reasons = []
    if area > limit:
        reasons.append(f"the area metric {area:.4g} exceeds max_area {limit:g}")
    values = {
        "area": area,
        "max_area": limit,
        "predictions": len(predictions),
        "measurements": len(measurements),
    }
    return reasons, values


_JUDGES: Final = {
    "order": _judge_order,
    "grid": _judge_grid,
    "lsq_grid": _judge_lsq_grid,
    "coverage": _judge_coverage,
    "validation": _judge_validation,
    "area": _judge_area,
    **reliability.JUDGES,  # ADR-0020
}


def encode(study: Mapping[str, Any]) -> dict[str, Any]:
    """``study`` with every float written as its shortest round-trip decimal string.

    A run artifact is canonical JSON, which holds no floats (ADR-0004); :func:`check_study`
    reads the strings back to the same floats.
    """

    def plain(value: Any) -> Any:
        if value is None or isinstance(value, bool | str):
            return value
        if isinstance(value, numbers.Integral):  # numpy integers too: a count stays a count
            return int(value)
        if isinstance(value, Decimal):  # its exact decimal text, not the nearest double
            return str(value)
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

    ``order``: a ``convergence_study`` against an exact or manufactured solution. ``grid``
    and ``lsq_grid``: a ``convergence_study`` (no exact solution needed). ``validation`` and
    ``area``: an ``experimental_validation`` with an ``experimental`` oracle. ``coverage``: a
    numerical test (:data:`COVERAGE_KINDS`) with a ``manufactured_universe`` oracle;
    synthetic data never backs ``experimental_validation``. The studies of ADR-0020:
    :func:`ykn.evidence.reliability.misfit`.
    """
    if study_kind == "order" and (
        evidence_kind != "convergence_study" or oracle not in SOLUTION_ORACLES
    ):
        return (
            "an order study backs a convergence_study with an exact_solution or "
            "manufactured_solution oracle"
        )
    if study_kind in ("grid", "lsq_grid") and (
        evidence_kind != "convergence_study" or oracle == "manufactured_universe"
    ):
        return "a grid study backs a convergence_study"
    if study_kind in ("validation", "area") and (
        evidence_kind not in VALIDATION_KINDS or oracle != "experimental"
    ):
        return "a validation study backs an experimental_validation with an experimental oracle"
    if study_kind == "coverage" and (
        evidence_kind not in COVERAGE_KINDS or oracle != "manufactured_universe"
    ):
        return (
            "a coverage study backs an independent_numerical_test or benchmark with a "
            "manufactured_universe oracle"
        )
    if study_kind not in STUDY_KINDS:
        return f"a study kind is one of {list(STUDY_KINDS)}"
    if study_kind in reliability.STUDY_KINDS:
        return reliability.misfit(str(study_kind), evidence_kind, oracle)
    return None


def _inside(constraint: Mapping[str, Any], side: Sequence[Any]) -> bool:
    """Whether what a record states of one dimension stays in that side of the box."""
    whole: dict[str, Any] = {"interval": [written(_number(end, "box")) for end in side]}
    if "quantity" in constraint:  # the box is in the unit the record states
        whole = {"quantity": {**whole, "unit": constraint["quantity"]["unit"]}}
    return contains({"side": whole}, {"side": constraint}) == "true"


def scope_misfit(study: Mapping[str, Any], scope: Mapping[str, Any]) -> str | None:
    """Why a record with this ``scope`` cannot rest on ``study``, or ``None``.

    ``study`` is a study as reported, or what :func:`check_study` found for it. A
    ``certificate`` is a theorem about the numbers it holds (ADR-0025): a record that states a
    range would claim it for inputs the certificate never saw. A ``cover`` study shows its
    property in its box and nowhere else (ADR-0035). So does a ``formula`` study, and its record
    has to name every input that was limited, those with a default among them (ADR-0052).
    """
    ranged = ranged_dimensions(scope)
    if study.get("kind") == "certificate" and ranged:
        return (
            f"a certificate shows the claim for its own numbers, not over the range the record "
            f"states for {', '.join(ranged)}"
        )
    kind = study.get("kind")
    values = study.get("values") or study
    box = values.get("box") if kind in ("cover", "formula") else None
    if not box:  # another study, or a cover study whose own verdict says what is wrong with it
        return None
    shown: dict[str, Any] = {}
    if kind == "formula" and values is not study:
        from ykn.evidence.formula import shown_scope  # loaded already: it made the values

        shown = shown_scope(values)

    def inside(name: str) -> bool:
        if name in box:
            return _inside(scope[name], box[name])
        if name in shown:
            return contains({"it": shown[name]}, {"it": scope[name]}) == "true"
        return name not in ranged

    if beyond := [name for name in sorted(scope) if not inside(name)]:
        return (
            f"a {kind} study shows the claim inside its box, and the record states more than that "
            f"for {', '.join(beyond)}"
        )
    if silent := {name: shown[name] for name in sorted(set(shown) - set(scope))}:
        return f"it is shown for {scenario_text(silent)} only, and the record does not say so"
    return None


def other_function(study: Mapping[str, Any], code: Collection[str]) -> str | None:
    """Why a claim about ``code`` cannot rest on ``study``, or ``None``.

    ``code`` has the import names that the claim's method is implemented by. Only a ``formula``
    study names the function that it is about (ADR-0052).
    """
    about = (study.get("values") or study).get("symbol") if study.get("kind") == "formula" else None
    if about is None or any(about == name or about.startswith(f"{name}.") for name in code):
        return None
    return f"the study is about {about}, and the claim is about {', '.join(sorted(code)) or '?'}"


def check_study(study: object, sources: Callable[[], Sources] | None = None) -> dict[str, Any]:
    """The verdict on one study block: ``verified``, ``not_verified``, ``conditional`` or
    ``invalid``.

    A ``formula`` study speaks of the source of a function (ADR-0052), so it is checked with the
    ``sources`` of the project; without them it is not verified.

    ``conditional`` (ADR-0021): the numbers pass, but the verdict rests on an assumption
    they cannot show, listed in ``values["unsupported_assumptions"]`` and in ``reasons``
    (independent samples of a NEES study, independent errors of a V&V 20 comparison).
    Numbers that fail give ``not_verified`` whatever the assumptions. Returns
    ``{"kind", "verdict", "reasons", "values"}``; never raises on bad input.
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
        if kind == "formula" and sources is not None:
            from ykn.evidence.formula import judge_formula  # only this study reads a source

            reasons, values = judge_formula(study, sources())
        else:
            reasons, values = _JUDGES[kind](study)
    except (ArithmeticError, ValueError, TypeError) as problem:  # decimal errors included
        return {"kind": kind, "verdict": "invalid", "reasons": [str(problem)], "values": {}}
    assumed = list(values.get(_ASSUMPTIONS) or ())
    if reasons:
        verdict = "not_verified"
    elif assumed:
        verdict, reasons = "conditional", assumed
    else:
        verdict = "verified"
    return {"kind": kind, "verdict": verdict, "reasons": reasons, "values": values}
