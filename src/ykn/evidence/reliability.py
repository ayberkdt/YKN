"""Verification studies beyond order and grids (ADR-0020): the audit recomputes each verdict.

A test reports the raw numbers (``ykn.evidence.pytest_plugin.observe_study``); the audit
judges them here, as it judges the studies of :mod:`ykn.evidence.order`. Every threshold is
declared by the study and reported with the verdict; the sources say how to compute a
quantity, not how small it must be, unless noted. Sources and how far each was read:
``sources/manifest.json`` and research/04_literature_2026-12.md.

``metamorphic``   a metamorphic relation (Hiremath et al., arXiv:2103.09782, section IV:
                  ``f(g(x)) = h(f(x))``): for each case the output the relation predicts from
                  the source run (``expected``) and the follow-up run's output
                  (``observed``). Verified when every ``|observed - expected| <= tolerance``.
``invariant``     a quantity the dynamics conserve, sampled along one run. Verified when
                  ``max |q_i - q_0| <= tolerance``. A single-run property, not a relation.
``precision``     results at several precisions (``bits``) against a high-precision
                  ``reference`` given as a decimal string. A result of at most 53 bits is a
                  given as a decimal string and is compared at the nearest number of that
                  many bits (ties to even, exponent range left out), so "0.1" at 24 bits is
                  the float32 0.1. ``production_bits`` names the precision the method is used
                  at; the study states it, YKN cannot see the dtype the method really uses.
                  Verified when the result at ``production_bits`` and the one with the most
                  bits are both within the relative ``tolerance``: a method right only at
                  high precision is not verified for production. A sweep has results at two
                  or more precisions; a single result is invalid (ADR-0021).
``mca``           independent runs of one computation with random rounding. Parker's
                  ``-log10(sigma / |mu|)`` significant decimal digits (Denis et al.,
                  Verificarlo, arXiv:1509.01347, eq. 3) are estimated from the ``samples``,
                  and few samples often come close together by chance. The study therefore
                  states with what ``probability`` a further run is to agree to the
                  ``required_digits`` and with what ``confidence`` that is to be shown
                  (Sohier et al., arXiv:1807.09655; ADR-0039). For ``distribution``
                  ``"normal"`` the estimate is lowered by :func:`digits_lost`; ``"any"`` takes
                  the digits to which every sample agrees with a ``reference`` that they did
                  not determine, such as the result of the ordinary run, and needs
                  :func:`runs_needed` samples. Verified when these digits are at least
                  ``required_digits``. Without the three statements: ``conditional``.
``crps``          ensemble forecasts against observations: the CRPS of each ensemble
                  (Jordan, Krüger and Lerch, arXiv:1709.04743, eq. 3, equal to eq. 2), mean
                  over cases. Verified when the mean is at most ``max_score``.
``energy_score``  the multivariate version (ibid., section 5, after Gneiting et al. 2008):
                  ``mean ||X_i - y|| - mean ||X_i - X_j|| / 2``. Same rule.
``nees``          normalised estimation (or innovation) error squared (Chen et al.,
                  arXiv:1807.08855, eq. 18-19, after Bar-Shalom et al. 2001): each sample
                  gives ``e^T P^-1 e``, chi-square with ``n`` degrees of freedom for a
                  consistent filter. With ``K`` independent samples the sum is chi-square
                  with ``K n``; verified when it lies in the two-sided ``confidence``
                  interval. Independence must be stated (ADR-0021): ``independence:
                  "independent_runs"`` with a distinct ``run`` on every sample; otherwise, or
                  for ``time_series`` or exactly repeated samples, the verdict is
                  ``conditional``.
``sbc``           simulation-based calibration (Talts et al., arXiv:1804.06788, theorem 1):
                  ranks in ``0..L`` are uniform. The ranks are binned into ``bins`` equal
                  bins and each count is compared with the source's binomial band
                  (``Binomial(N, 1/bins)``, quantiles ``(1 -+ band) / 2``). The source
                  inspects the histogram by eye; the count of bins outside the band allowed
                  (``max_outside``) is YKN's rule. A coarse histogram hides ranks piled on a
                  few values, so two further tests run, each at half of ``1 - band`` (YKN's
                  rules; under uniform ranks the two together reject with probability at
                  most ``1 - band``): every cell at every resolution finer than ``bins``
                  that divides ``L + 1``, and at ``L + 1`` itself, against
                  ``Binomial(N, 1/B)`` with a Bonferroni level over all cells; and Pearson's
                  chi-square over the ``L + 1`` ranks, its p-value from seeded Monte Carlo
                  replicates (the same ``N`` and ``L + 1`` give the same p-value).
``online_coverage`` intervals issued in sequence and the values then observed. The miss
                  rate is compared with the target ``alpha``. For adaptive conformal
                  inference (Gibbs and Candès, arXiv:2106.00170, proposition 4.1) the gap is
                  at most ``(max(alpha_1, 1 - alpha_1) + gamma) / (T gamma)`` whatever the
                  data, so a larger gap shows a faulty implementation. Verified when that
                  bound holds and the gap is at most ``max_gap``.
``effectivity``   an a posteriori error estimate (adjoint, dual-weighted residual) against
                  the true error of problems with an exact or manufactured solution: the
                  effectivity ``estimate / error`` of each case (Chaudhry and Collins,
                  arXiv:2003.03399, call a ratio near one accurate). Verified when every
                  ``|ratio - 1| <= tolerance``.
``enclosure``     intervals from a validated-numerics or reachability tool (``tool``: name
                  and version) with the SHA-256 ``certificate`` of the tool's output and the
                  project-relative ``certificate_path`` of that file, which the audit hashes
                  and compares. The study checks their order, width (``max_width``) and
                  that any reported ``value`` lies inside; it cannot recheck that the
                  tool's arithmetic is rigorous. A verified enclosure is therefore a claim:
                  the assurance profile counts it as met only when the record is
                  independently reviewed.
``validation_set`` the ASME V&V 20 comparison (as in ``validation``) at several conditions:
                  the model error interval at each shows where the model form falls short.
                  Verified when every point has ``|E| + U <= required``. Independence or
                  correlations, ``confidence`` and ``error_distribution`` as in
                  ``validation``; the confidence is that all the intervals hold at once
                  (:mod:`ykn.evidence.expanded`).
``gauss_richardson`` probabilistic Richardson extrapolation (Oates et al., JRSS-B 87:457,
                  2025, eq. 3-8 and 10): a Gaussian process with covariance
                  ``b(h) b(h') exp(-(h - h')^2 / l^2)``, ``b(h) = h^r``, gives the limit
                  ``1^T K^-1 f / 1^T K^-1 1`` and its variance ``sigma_n^2 / 1^T K^-1 1``.
                  ``r`` (from the declared ``orders``) and ``l`` (a fixed grid of 13
                  length-scales around the coarsest ``h``, YKN's choice) maximise the
                  likelihood. YKN profiles the scale out of eq. 10 as eq. 8 does
                  (``-n log sigma_n^2 - log det K``): eq. 10 as read holds no scale, so its
                  maximiser changes with the units of ``f``. A length-scale whose Gaussian
                  correlation matrix has a Cholesky diagonal below ``1e-7`` is skipped
                  (YKN's rule; the ``h^r`` factor is left out of that test because it
                  measures scale, not conditioning). Verified when the credible half-width
                  at ``confidence`` over ``|limit|`` is at most ``error_bound``.
``diversity``     how often implementations fail on the same input
                  (:mod:`ykn.evidence.diversity`, ADR-0023).
``falsification`` a search of a box for a counterexample, its inputs drawn again by the audit
                  (:mod:`ykn.evidence.falsification`, ADR-0024).
``certificate``   a witness for one numerical result, checked by the audit in exact arithmetic
                  (:mod:`ykn.evidence.certificates`, ADR-0025).
``cover``         a property at points and a declared bound on how fast it changes, which
                  together show it in a whole box (:mod:`ykn.evidence.cover`, ADR-0035).
``adjoint``, ``taylor``, ``goal``  derivatives and error estimates of a quantity of interest
                  (:mod:`ykn.evidence.goals`, ADR-0026).
``monitor``       residuals of a model in use, with a change detector and an interval that hold
                  at every step (:mod:`ykn.evidence.monitoring`, ADR-0027).

Pure and standard-library only.
"""

from __future__ import annotations

import itertools
import math
import random
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from statistics import NormalDist
from typing import Any, Final

from ykn.evidence.certificates import judge_certificate
from ykn.evidence.cover import judge_cover
from ykn.evidence.diversity import judge_diversity
from ykn.evidence.expanded import expand
from ykn.evidence.falsification import judge_falsification
from ykn.evidence.goals import judge_adjoint, judge_goal, judge_taylor
from ykn.evidence.monitoring import judge_monitor
from ykn.evidence.studybase import (
    ASSUMPTIONS,
    BISECTIONS,
    MAX_TRIALS,
    Invalid,
    Judge,
    fraction,
    level,
    number,
    validation_uncertainty,
)
from ykn.evidence.studybase import count as _count
from ykn.evidence.studybase import numbers as _numbers
from ykn.evidence.studybase import rows as _rows
from ykn.evidence.studybase import text as _text

__all__ = [
    "JUDGES",
    "STUDY_KINDS",
    "chi_square_quantile",
    "crps_ensemble",
    "energy_score",
    "gauss_richardson",
    "misfit",
]

#: Evidence kinds of a test that runs the method.
TEST_KINDS: Final = frozenset({"code_test", "independent_numerical_test", "benchmark"})
_SOLUTION: Final = frozenset({"exact_solution", "manufactured_solution"})
_MAX_ENSEMBLE: Final = 1000
_MAX_DIMENSION: Final = 64
#: Posterior draws per simulation an SBC study may state.
_MAX_DRAWS: Final = 10**6
#: Bits and decimal exponents a precision study may state.
_MAX_BITS: Final = 1 << 16
_MAX_EXPONENT: Final = 10_000
#: Ranks drawn in all the Monte Carlo replicates of one chi-square test, at most.
_MAX_REPLICATE_DRAWS: Final = 4 * 10**7
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
#: Pairwise distance terms one energy-score study may cost (a few seconds of audit time).
_MAX_WORK: Final = 10**8
_LENGTH_STEPS: Final = tuple(2.0 ** (k / 2.0) for k in range(-6, 7))
#: Significand bits of a binary64 float: results at or below it are binary floats.
_DOUBLE_BITS: Final = 53


# --- metamorphic relations and invariants ---------------------------------------------------


def _judge_metamorphic(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    relation = _text(study, "relation")
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    cases = _rows(study, "cases", {"expected", "observed"})
    deviations = [
        abs(
            number(c["observed"], f"cases[{i}].observed")
            - number(c["expected"], f"cases[{i}].expected")
        )
        for i, c in enumerate(cases)
    ]
    worst = max(deviations)
    reasons = []
    if worst > tolerance:
        broken = sum(d > tolerance for d in deviations)
        reasons.append(
            f"the relation fails in {broken} of {len(cases)} cases (largest deviation "
            f"{worst:.4g}, tolerance {tolerance:g})"
        )
    values = {
        "relation": relation,
        "cases": len(cases),
        "max_deviation": worst,
        "tolerance": tolerance,
    }
    return reasons, values


def _judge_invariant(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    quantity = _text(study, "quantity")
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    series = _numbers(study.get("values"), "values", minimum=2)
    drift = max(abs(q - series[0]) for q in series)
    reasons = []
    if drift > tolerance:
        reasons.append(f"{quantity} drifts by {drift:.4g}, more than the tolerance {tolerance:g}")
    values = {
        "quantity": quantity,
        "samples": len(series),
        "max_drift": drift,
        "relative_drift": drift / abs(series[0]) if series[0] else None,
        "tolerance": tolerance,
    }
    return reasons, values


# --- floating point ----------------------------------------------------------------------------


def _decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        raise Invalid(f"{name} must be a number")
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Invalid(f"{name} must be a number") from None
    if not found.is_finite():
        raise Invalid(f"{name} must be finite")
    return found


def _exact(value: Any, name: str) -> Fraction:
    found = _decimal(value, name)
    if found != 0 and abs(found.adjusted()) > _MAX_EXPONENT:
        raise Invalid(f"{name} must lie between 1e-{_MAX_EXPONENT} and 1e{_MAX_EXPONENT}")
    return Fraction(found)


def _round_bits(value: Fraction, bits: int) -> Fraction:
    """``value`` to the nearest number of ``bits`` significant bits, ties to even.

    The exponent range of a real format (overflow, subnormals) is left out.
    """
    if value == 0:
        return value
    size = abs(value)
    exponent = size.numerator.bit_length() - size.denominator.bit_length()
    if Fraction(2) ** exponent > size:
        exponent -= 1
    scale = Fraction(2) ** (bits - 1 - exponent)
    return Fraction(round(value * scale)) / scale


def _judge_precision(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    reference = _exact(study.get("reference"), "reference")
    if reference == 0:
        raise Invalid("a relative error needs a nonzero reference")
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    # a sweep compares precisions: one result checks production, it sweeps nothing (ADR-0021)
    rows = _rows(study, "results", {"bits", "value"})
    if len(rows) < 2:
        raise Invalid(
            "a precision sweep needs results at two or more precisions; a single result "
            "checks one precision and sweeps nothing"
        )
    errors: dict[int, float] = {}
    for index, row in enumerate(rows):
        bits = _count(row["bits"], f"results[{index}].bits", least=1)
        if bits > _MAX_BITS:
            raise Invalid(f"results[{index}].bits must be at most {_MAX_BITS}")
        if bits in errors:
            raise Invalid(f"results repeat {bits} bits")
        # a result travels as a decimal string ("0.1" for a float32 0.1): its value is the
        # nearest number of that many bits, not the decimal (found in review)
        value = _round_bits(_exact(row["value"], f"results[{index}].value"), bits)
        errors[bits] = float(abs((value - reference) / reference))
    working = max(errors)
    production = _count(study.get("production_bits"), "production_bits", least=1)
    if production not in errors:
        raise Invalid(f"no result is given at production_bits {production}")
    roles = {working: "highest", production: "production"}  # production wins a tie
    reasons = [
        f"the {bits}-bit ({role}) result is off by {errors[bits]:.4g} (relative), more than "
        f"the tolerance {tolerance:g}"
        for bits, role in sorted(roles.items())
        if errors[bits] > tolerance
    ]
    values = {
        "relative_errors": {str(bits): errors[bits] for bits in sorted(errors)},
        "production_bits": production,
        "working_bits": working,
        "tolerance": tolerance,
    }
    return reasons, values


def digits_lost(probability: float, confidence: float, samples: int) -> float:
    """By how many decimal digits ``-log10(sigma / |mu|)`` of a few normal runs is lowered.

    Equation (10) of Sohier et al. (arXiv:1807.09655), in decimal digits: with at least
    ``confidence`` a further run then agrees with the mean to the digits that are left with
    ``probability``. The first term is for ``sigma``, which the samples only estimate, the
    second for how far a normal error reaches.
    """
    low = chi_square_quantile((1.0 - confidence) / 2.0, samples - 1)
    reach = -NormalDist().inv_cdf((1.0 - probability) / 2.0)
    return 0.5 * math.log10((samples - 1) / low) + math.log10(reach)


def runs_needed(probability: float, confidence: float) -> int:
    """How many runs have to agree to show it for ``probability`` of all, whatever their law.

    If less than ``probability`` of the runs agreed, ``n`` in a row would do so with
    probability below ``probability^n`` (Sohier et al., section 5.1).
    """
    return math.ceil(math.log1p(-confidence) / math.log(probability))


_MCA_STATED: Final = ("probability", "confidence", "distribution")


def _judge_mca(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    samples = _numbers(study.get("samples"), "samples", minimum=2)
    required = number(study.get("required_digits"), "required_digits", positive=True)
    count, mean = len(samples), math.fsum(samples) / len(samples)
    if mean == 0.0:
        raise Invalid("the samples average to zero: significant digits are undefined")
    spread = 0.0  # the mean of equal samples can be one rounding away from them
    if len(set(samples)) > 1:
        spread = math.sqrt(math.fsum((s - mean) ** 2 for s in samples) / (count - 1))
    estimate = None if spread == 0.0 else -math.log10(spread / abs(mean))
    values: dict[str, Any] = {
        "samples": count,
        "mean": mean,
        "standard_deviation": spread,
        "estimated_digits": estimate,
        "required_digits": required,
        **dict.fromkeys(_MCA_STATED),
    }
    stated = [name for name in _MCA_STATED if study.get(name) is not None]
    reasons: list[str] = []
    digits = estimate
    if not stated:
        values[ASSUMPTIONS] = [
            f"the digits are estimated from {count} samples and nothing says how often a further "
            "run agrees to them, or how sure that is (Sohier et al., arXiv:1807.09655); state "
            "probability, confidence and distribution ('normal' or 'any')"
        ]
    elif len(stated) < len(_MCA_STATED):
        raise Invalid("give probability, confidence and distribution together")
    else:
        probability = level(study["probability"], "probability")
        confidence = level(study["confidence"], "confidence")
        distribution, reference = study["distribution"], study.get("reference")
        if distribution not in ("normal", "any"):
            raise Invalid("distribution is 'normal' or 'any'")
        if (reference is None) == (distribution == "any"):
            raise Invalid("a reference goes with distribution: 'any', and only with it")
        values |= {
            "probability": probability,
            "confidence": confidence,
            "distribution": distribution,
        }
        if distribution == "any":
            fixed = number(reference, "reference")
            if fixed == 0.0:
                raise Invalid("the reference is zero: significant digits are undefined")
            worst = max(abs((s - fixed) / fixed) for s in samples)
            digits = None if worst == 0.0 else -math.log10(worst)
            needed = runs_needed(probability, confidence)
            values |= {"reference": fixed, "samples_needed": needed}
            if count < needed:
                reasons.append(
                    f"{count} samples are too few: that a further run agrees with probability "
                    f"{probability:g} takes {needed} at confidence {confidence:g}"
                )
        elif estimate is not None:
            digits = estimate - digits_lost(probability, confidence, count)
    if estimate is None:
        reasons.append(
            f"the {count} samples are identical: either the random rounding was off "
            "or the result is exact, and the samples cannot tell which"
        )
    elif digits is not None and digits < required:
        reasons.append(
            f"{digits:.3g} significant digits from {count} samples, fewer than the "
            f"required {required:g}"
        )
    values["significant_digits"] = digits
    return reasons, values


# --- probabilistic forecasts --------------------------------------------------------------------


def crps_ensemble(members: Sequence[float], observed: float) -> float:
    """The CRPS of an ensemble's empirical distribution (Jordan et al., eq. 3)."""
    ordered, m = sorted(members), len(members)
    return (
        2.0
        / (m * m)
        * math.fsum(
            (x - observed) * (m * (observed < x) - i + 0.5) for i, x in enumerate(ordered, 1)
        )
    )


def energy_score(members: Sequence[Sequence[float]], observed: Sequence[float]) -> float:
    """The sample energy score (Jordan et al., section 5): smaller is better."""
    m = len(members)
    near = math.fsum(math.dist(x, observed) for x in members) / m
    spread = math.fsum(math.dist(x, y) for x, y in itertools.product(members, repeat=2))
    return near - spread / (2.0 * m * m)


def _judge_crps(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    limit = number(study.get("max_score"), "max_score", positive=True)
    cases = _rows(study, "cases", {"members", "observed"})
    scores = [
        crps_ensemble(
            _numbers(c["members"], f"cases[{i}].members"),
            number(c["observed"], f"cases[{i}].observed"),
        )
        for i, c in enumerate(cases)
    ]
    return _mean_score("CRPS", scores, limit)


def _judge_energy(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    limit = number(study.get("max_score"), "max_score", positive=True)
    cases = _rows(study, "cases", {"members", "observed"})
    parsed, dimension, work = [], None, 0
    for i, case in enumerate(cases):
        observed = _numbers(case["observed"], f"cases[{i}].observed", most=_MAX_DIMENSION)
        members = case["members"]
        if not isinstance(members, list) or not 1 <= len(members) <= _MAX_ENSEMBLE:
            raise Invalid(f"cases[{i}].members must be a list of 1 to {_MAX_ENSEMBLE} vectors")
        vectors = [
            _numbers(x, f"cases[{i}].members[{j}]", most=_MAX_DIMENSION)
            for j, x in enumerate(members)
        ]
        dimension = dimension or len(observed)
        if any(len(v) != dimension for v in [observed, *vectors]):
            raise Invalid("every observation and member must have the same dimension")
        work += len(vectors) ** 2 * dimension
        if work > _MAX_WORK:  # checked before any score is computed
            raise Invalid(f"the cases need more than {_MAX_WORK:.0e} distance terms")
        parsed.append((vectors, observed))
    scores = [energy_score(vectors, observed) for vectors, observed in parsed]
    return _mean_score("energy score", scores, limit)


def _mean_score(name: str, scores: list[float], limit: float) -> tuple[list[str], dict[str, Any]]:
    mean = math.fsum(scores) / len(scores)
    reasons = []
    if mean > limit:
        reasons.append(f"the mean {name} {mean:.4g} exceeds max_score {limit:g}")
    return reasons, {
        "mean_score": mean,
        "worst_score": max(scores),
        "cases": len(scores),
        "max_score": limit,
    }


# --- state estimation consistency -------------------------------------------------------------


def _gamma_lower(a: float, x: float) -> float:
    """The regularised lower incomplete gamma function ``P(a, x)``."""
    if x <= 0.0:
        return 0.0
    log_front = a * math.log(x) - x - math.lgamma(a)
    if x < a + 1.0:  # series
        term = total = 1.0 / a
        k = a
        while abs(term) > abs(total) * 1e-17:
            k += 1.0
            term *= x / k
            total += term
        return min(1.0, total * math.exp(log_front))
    tiny = 1e-300  # continued fraction for Q (modified Lentz)
    b = x + 1.0 - a
    c, d = 1.0 / tiny, 1.0 / b
    h = d
    for i in itertools.count(1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        step = d * c
        h *= step
        if abs(step - 1.0) < 1e-16 or i > 10_000:
            break
    return max(0.0, 1.0 - math.exp(log_front) * h)


def chi_square_quantile(probability: float, freedom: float) -> float:
    """The ``probability`` quantile of a chi-square distribution (bisection)."""
    if not 0.0 < probability < 1.0 or freedom <= 0.0:
        raise Invalid("a chi-square quantile needs 0 < probability < 1 and positive freedom")
    low, high = 0.0, freedom + 10.0 * math.sqrt(2.0 * freedom) + 10.0
    while _gamma_lower(freedom / 2.0, high / 2.0) < probability:
        high *= 2.0
    for _ in range(4 * BISECTIONS):
        middle = (low + high) / 2.0
        if _gamma_lower(freedom / 2.0, middle / 2.0) < probability:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def _cholesky(matrix: list[list[float]], name: str) -> list[list[float]]:
    size = len(matrix)
    for i, j in itertools.product(range(size), repeat=2):
        scale = max(abs(matrix[i][j]), abs(matrix[j][i]), 1e-300)
        if abs(matrix[i][j] - matrix[j][i]) > 1e-9 * scale:
            raise Invalid(f"{name} is not symmetric")
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            rest = matrix[i][j] - math.fsum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if rest <= 0.0:
                    raise Invalid(f"{name} is not positive definite")
                lower[i][i] = math.sqrt(rest)
            else:
                lower[i][j] = rest / lower[j][j]
    return lower


def _forward(lower: list[list[float]], vector: Sequence[float]) -> list[float]:
    out: list[float] = []
    for i, row in enumerate(lower):
        out.append((vector[i] - math.fsum(row[k] * out[k] for k in range(i))) / row[i])
    return out


def _judge_nees(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    statistic = study.get("statistic")
    if statistic not in ("nees", "nis"):
        raise Invalid("statistic must be nees or nis")
    confidence = fraction(study.get("confidence"), "confidence")
    rows = _rows(study, "samples", {"error", "covariance"})
    independence = study.get("independence")
    if independence not in (None, "independent_runs", "time_series"):
        raise Invalid("independence, when given, is 'independent_runs' or 'time_series'")
    total, dimension = [], None
    parsed: list[tuple[tuple[float, ...], tuple[tuple[float, ...], ...]]] = []
    for index, row in enumerate(rows):
        error = _numbers(row["error"], f"samples[{index}].error", most=_MAX_DIMENSION)
        dimension = dimension or len(error)
        if len(rows) * dimension**3 > _MAX_WORK // 4:  # checked at the first sample
            raise Invalid(f"the samples need more than {_MAX_WORK // 4:.0e} factorisation terms")
        matrix = row["covariance"]
        if len(error) != dimension or not isinstance(matrix, list) or len(matrix) != dimension:
            raise Invalid("every error has the same dimension as its covariance")
        square = [
            _numbers(r, f"samples[{index}].covariance[{i}]", minimum=dimension, most=dimension)
            for i, r in enumerate(matrix)
        ]
        parsed.append((tuple(error), tuple(tuple(r) for r in square)))  # by value, not text
        solved = _forward(_cholesky(square, f"samples[{index}].covariance"), error)
        total.append(math.fsum(v * v for v in solved))
    assert dimension is not None
    freedom = len(rows) * dimension
    summed = math.fsum(total)
    tail = (1.0 - confidence) / 2.0
    low, high = chi_square_quantile(tail, freedom), chi_square_quantile(1.0 - tail, freedom)
    reasons = []
    if not low <= summed <= high:
        side = "optimistic (covariance too small)" if summed > high else "pessimistic"
        reasons.append(
            f"the summed {statistic.upper()} {summed:.4g} lies outside [{low:.4g}, {high:.4g}] "
            f"for {freedom} degrees of freedom: the filter is {side}"
        )
    runs, assumptions = _nees_design(rows, independence, parsed)
    values = {
        "statistic": statistic,
        "samples": len(rows),
        "dimension": dimension,
        "mean": summed / len(rows),
        "sum": summed,
        "interval": [low, high],
        "confidence": confidence,
        "independence": independence,
        "independent_runs": runs,
        ASSUMPTIONS: assumptions,
    }
    return reasons, values


def _nees_design(
    rows: Sequence[Mapping[str, Any]],
    independence: Any,
    parsed: Sequence[tuple[tuple[float, ...], tuple[tuple[float, ...], ...]]],
) -> tuple[int | None, list[str]]:
    """``(distinct runs, unsupported assumptions)`` of a NEES or NIS study (ADR-0021).

    The summed statistic is chi-square with ``K n`` degrees of freedom only for ``K``
    independent samples; Chen et al. (arXiv:1807.08855, section II-B, eq. 20) average over
    ``N`` independent Monte Carlo runs, not over the steps of one run. A study states
    ``independence``: ``independent_runs`` with a ``run`` on every sample, each run at most
    once, or ``time_series`` (one or few runs, autocorrelated: no effective sample size is
    estimated, so the nominal test stays conditional). Exactly repeated samples are never
    independent draws; ``parsed`` holds each sample's numbers, so ``1``, ``1.0`` and ``"1.00"``
    are the same value. Run names compare as text: ``1`` and ``"1"`` are one run.
    """
    assumptions = []
    seen = Counter(parsed)
    repeated = sum(count - 1 for count in seen.values() if count > 1)
    if repeated:
        assumptions.append(
            f"{repeated} sample(s) repeat another exactly: repeated samples are not "
            "independent draws"
        )
    runs: int | None = None
    if independence is None:
        assumptions.append(
            "the samples are not declared independent: the chi-square test with K n degrees "
            "of freedom needs K independent samples (Chen et al. 2018, eq. 20, averages over "
            "independent Monte Carlo runs); state independence: 'independent_runs' with a "
            "run for each sample"
        )
    elif independence == "time_series":
        assumptions.append(
            "samples along a run are autocorrelated: the nominal chi-square test is "
            "conditional (no effective sample size or cluster method is applied)"
        )
    else:
        names = []
        for index, row in enumerate(rows):
            run = row.get("run")
            if isinstance(run, bool) or not isinstance(run, str | int) or run == "":
                raise Invalid(
                    f"samples[{index}].run must name the run (independence: 'independent_runs')"
                )
            names.append(str(run))
        runs = len(set(names))
        if runs < len(names):
            assumptions.append(
                f"{len(names) - runs} sample(s) share a run with another: samples of one run "
                "are not independent"
            )
    return runs, assumptions


# --- calibration of uncertainty -----------------------------------------------------------------


def _binomial_quantile(trials: int, rate: float, probability: float) -> int:
    """The smallest ``k`` with ``P(X <= k) >= probability``, X ~ Binomial(trials, rate)."""
    log_rate, log_rest = math.log(rate), math.log1p(-rate)
    base = math.lgamma(trials + 1)
    total = 0.0
    for k in range(trials + 1):
        total += math.exp(
            base
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * log_rate
            + (trials - k) * log_rest
        )
        if total >= probability * (1.0 - 1e-12):
            return k
    return trials


def _binomial_tails(trials: int, rate: float) -> tuple[list[float], list[float]]:
    """``P(X <= k)`` and ``P(X >= k)`` for every ``k``, each summed from its small end."""
    log_rate, log_rest = math.log(rate), math.log1p(-rate)
    base = math.lgamma(trials + 1)
    mass = [
        math.exp(
            base
            - math.lgamma(k + 1)
            - math.lgamma(trials - k + 1)
            + k * log_rate
            + (trials - k) * log_rest
        )
        for k in range(trials + 1)
    ]
    below = list(itertools.accumulate(mass))
    above = list(itertools.accumulate(reversed(mass)))[::-1]
    return below, above


def _finer_failures(
    ranks: Sequence[int], draws: int, declared: int, band: float
) -> tuple[list[tuple[int, int]], int]:
    """The finer resolutions where a cell is outside the Bonferroni band, and the cells tested."""
    size = draws + 1
    resolutions = sorted(
        {d for i in range(1, math.isqrt(size) + 1) if size % i == 0 for d in (i, size // i)}
    )
    # the full resolution always, even when it is the declared one (found in review)
    resolutions = [d for d in resolutions if d > declared or d == size]
    cells = sum(resolutions)
    level = (1.0 - band) / (4.0 * cells)  # half of 1 - band, split over both tails
    failures = []
    for resolution in resolutions:
        width = size // resolution
        counts = [0] * resolution
        for rank in ranks:
            counts[rank // width] += 1
        below, above = _binomial_tails(len(ranks), 1.0 / resolution)
        bad = sum(below[c] < level or above[c] < level for c in counts)
        if bad:
            failures.append((resolution, bad))
    return failures, cells


def _chi_square_p(ranks: Sequence[int], size: int, alpha: float) -> tuple[float, int]:
    """Monte Carlo p-value of Pearson's chi-square for uniform ranks on ``0..size-1``.

    The statistic grows with the sum of squared counts, so that integer is compared. The
    replicates come from a generator seeded by ``N`` and ``size``: the p-value is exact for
    a Monte Carlo test, ``(1 + exceed) / (1 + replicates)``, and reproducible.
    """
    trials = len(ranks)
    least = math.ceil(1.0 / alpha)  # fewer replicates could never reach alpha
    replicates = max(least, min(math.ceil(4.0 / alpha), _MAX_REPLICATE_DRAWS // (4 * trials)))
    if replicates * trials > _MAX_REPLICATE_DRAWS:
        raise Invalid("band is too close to 1 for this many ranks: the test would take too long")
    observed = sum(c * c for c in Counter(ranks).values())
    rng = random.Random(f"ykn-sbc-chi-square-{trials}-{size}")
    population = range(size)
    exceed = sum(
        sum(c * c for c in Counter(rng.choices(population, k=trials)).values()) >= observed
        for _ in range(replicates)
    )
    return (1 + exceed) / (1 + replicates), replicates


def _judge_sbc(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    draws = _count(study.get("draws"), "draws", least=1)
    if draws > _MAX_DRAWS:
        raise Invalid(f"draws must be at most {_MAX_DRAWS}")
    bins = _count(study.get("bins"), "bins", least=2)
    if (draws + 1) % bins:
        raise Invalid(f"bins {bins} must divide the {draws + 1} possible ranks")
    band = fraction(study.get("band"), "band")
    allowed = _count(study.get("max_outside"), "max_outside", least=0)
    if allowed >= bins:
        raise Invalid(f"max_outside {allowed} must be below the {bins} bins")
    ranks = study.get("ranks")
    if not isinstance(ranks, list) or not bins <= len(ranks) <= MAX_TRIALS:
        raise Invalid(f"ranks must be a list of {bins} to {MAX_TRIALS} integers")
    counts = [0] * bins
    width = (draws + 1) // bins
    for index, rank in enumerate(ranks):
        if isinstance(rank, bool) or not isinstance(rank, int) or not 0 <= rank <= draws:
            raise Invalid(f"ranks[{index}] must be an integer from 0 to {draws}")
        counts[rank // width] += 1
    trials = len(ranks)
    low = _binomial_quantile(trials, 1.0 / bins, (1.0 - band) / 2.0)
    high = _binomial_quantile(trials, 1.0 / bins, (1.0 + band) / 2.0)
    if low == 0 and high == trials:
        raise Invalid(
            f"the {band:g} band [0, {trials}] holds every possible count: more ranks are needed"
        )
    outside = sum(not low <= c <= high for c in counts)
    reasons = []
    if outside > allowed:
        reasons.append(
            f"{outside} of {bins} rank bins fall outside the {band:g} binomial band "
            f"[{low}, {high}] (at most {allowed} allowed): the posterior is miscalibrated"
        )
    finer, cells = _finer_failures(ranks, draws, bins, band)
    if finer:
        resolution, bad = finer[-1]
        reasons.append(
            f"at {resolution} bins {bad} cells lie outside the band corrected for the "
            f"{cells} cells tested: the ranks are not uniform at finer resolution"
        )
    p_value, replicates = _chi_square_p(ranks, draws + 1, (1.0 - band) / 2.0)
    if p_value <= (1.0 - band) / 2.0:
        reasons.append(
            f"Pearson's chi-square over the {draws + 1} ranks has Monte Carlo p-value "
            f"{p_value:.3g} ({replicates} replicates): the ranks are not uniform"
        )
    values = {
        "finer_failures": {str(d): bad for d, bad in finer},
        "cells_tested": cells,
        "chi_square_p": p_value,
        "replicates": replicates,
        "simulations": trials,
        "bins": bins,
        "counts": counts,
        "band": [low, high],
        "outside": outside,
        "max_outside": allowed,
        "per_bin": trials / bins,
    }
    return reasons, values


def _judge_online_coverage(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    alpha = fraction(study.get("alpha"), "alpha")
    gamma = number(study.get("gamma"), "gamma", positive=True)
    start = number(study.get("alpha_1"), "alpha_1")
    if not 0.0 <= start <= 1.0:
        raise Invalid("alpha_1 must lie in [0, 1] (the proposition's assumption)")
    limit = fraction(study.get("max_gap"), "max_gap")
    if limit >= min(alpha, 1.0 - alpha):
        # always covering misses alpha by alpha, never covering by 1 - alpha
        raise Invalid(
            f"max_gap {limit:g} must be below min(alpha, 1 - alpha): otherwise a method "
            "that always or never covers passes"
        )
    steps = _rows(study, "steps", {"lower", "upper", "observed"})
    misses = 0
    for index, step in enumerate(steps):
        lower = number(step["lower"], f"steps[{index}].lower")
        upper = number(step["upper"], f"steps[{index}].upper")
        observed = number(step["observed"], f"steps[{index}].observed")
        if lower > upper:
            raise Invalid(f"steps[{index}] has lower above upper")
        misses += not lower <= observed <= upper
    length = len(steps)
    gap = abs(misses / length - alpha)
    bound = (max(start, 1.0 - start) + gamma) / (length * gamma)
    reasons = []
    if gap > bound:
        reasons.append(
            f"the miss rate {misses}/{length} is {gap:.4g} from alpha, beyond the adaptive "
            f"conformal bound {bound:.4g}: the update is not implemented as stated"
        )
    if gap > limit:
        reasons.append(f"the miss rate is {gap:.4g} from alpha {alpha:g}, more than {limit:g}")
    values = {
        "steps": length,
        "misses": misses,
        "gap": gap,
        "aci_bound": bound,
        "alpha": alpha,
        "max_gap": limit,
    }
    return reasons, values


# --- error estimates, enclosures and validation across conditions -----------------------------


def _judge_effectivity(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    tolerance = fraction(study.get("tolerance"), "tolerance")
    cases = _rows(study, "cases", {"estimate", "error"})
    ratios = []
    for index, case in enumerate(cases):
        error = number(case["error"], f"cases[{index}].error")
        if error == 0.0:
            raise Invalid(f"cases[{index}].error is zero: the effectivity is undefined")
        ratios.append(number(case["estimate"], f"cases[{index}].estimate") / error)
    worst = max(ratios, key=lambda r: abs(r - 1.0))
    reasons = []
    if abs(worst - 1.0) > tolerance:
        reasons.append(
            f"an effectivity of {worst:.4g} is farther than {tolerance:g} from one: the error "
            "estimate does not track the true error"
        )
    values = {
        "cases": len(cases),
        "effectivity": [min(ratios), max(ratios)],
        "tolerance": tolerance,
    }
    return reasons, values


def _judge_enclosure(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    tool = _text(study, "tool")
    certificate = study.get("certificate")
    if not isinstance(certificate, str) or _SHA256.fullmatch(certificate) is None:
        raise Invalid("certificate must be the SHA-256 (64 lowercase hex) of the tool's output")
    certificate_path = _text(study, "certificate_path")
    limit = number(study.get("max_width"), "max_width", positive=True)
    rows = _rows(study, "intervals", {"lower", "upper"})
    widths, outside = [], 0
    for index, row in enumerate(rows):
        lower = number(row["lower"], f"intervals[{index}].lower")
        upper = number(row["upper"], f"intervals[{index}].upper")
        if lower > upper:
            raise Invalid(f"intervals[{index}] has lower above upper")
        widths.append(upper - lower)
        if (
            "value" in row
            and not lower <= number(row["value"], f"intervals[{index}].value") <= upper
        ):
            outside += 1
    reasons = []
    if outside:
        reasons.append(f"{outside} reported values lie outside their enclosures")
    if max(widths) > limit:
        reasons.append(f"an enclosure is {max(widths):.4g} wide, more than max_width {limit:g}")
    values = {
        "tool": tool,
        "certificate": certificate,
        "certificate_path": certificate_path,
        "rigor": "claimed by the tool, not rechecked",
        "intervals": len(rows),
        "max_width_found": max(widths),
        "max_width": limit,
    }
    return reasons, values


_POINT_KEYS: Final = {"condition", "simulation", "measured", "u_num", "u_input", "u_measured"}
#: What the level of confidence comes to at each point: its uncertainties may differ.
_POINT_LEVEL: Final = ("coverage_factor", "expanded_uncertainty", "effective_degrees_of_freedom")


def _judge_validation_set(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    required = number(study.get("required"), "required", positive=True)
    rows = _rows(study, "points", _POINT_KEYS, minimum=2)
    points: list[dict[str, Any]] = []
    errors: list[tuple[str, float, float]] = []
    for index, row in enumerate(rows):
        condition = row["condition"]
        if not isinstance(condition, str) or not condition:
            raise Invalid(f"points[{index}].condition must be a non-empty text")
        if any(condition == known for known, _, _ in errors):
            raise Invalid(f"points[{index}] repeats the condition {condition!r}")
        names = ("u_num", "u_input", "u_measured")
        parts = {k: number(row[k], f"points[{index}].{k}") for k in names}
        if min(parts.values()) < 0.0:
            raise Invalid(f"points[{index}] has a negative uncertainty")
        u_val, assumptions, design = validation_uncertainty(parts, study)
        if u_val == 0.0:
            raise Invalid(f"points[{index}] states no uncertainty")
        expanded, unstated, level = expand(study, parts, u_val, len(rows))
        error = number(row["simulation"], f"points[{index}].simulation") - number(
            row["measured"], f"points[{index}].measured"
        )
        errors.append((condition, error, expanded))
        points.append(
            {
                "condition": condition,
                "comparison_error": error,
                "validation_uncertainty": u_val,
                "model_error_interval": [error - expanded, error + expanded],
                **{name: level[name] for name in _POINT_LEVEL if name in level},
            }
        )
    reach = [abs(e) + u for _, e, u in errors]
    failing = [c for (c, _, _), r in zip(errors, reach, strict=True) if r > required]
    signs = {e > 0 for _, e, _ in errors}
    systematic = len(signs) == 1 and all(abs(e) > u for _, e, u in errors)
    reasons = []
    if failing:
        reasons.append(
            f"the model error may exceed the required {required:g} at {len(failing)} of "
            f"{len(points)} conditions: {', '.join(failing[:5])}"
        )
    values = {
        "points": points,
        "worst_reach": max(reach),
        "systematic_model_error": systematic,
        "required": required,
        **design,
        **{name: level[name] for name in level if name not in _POINT_LEVEL},
        ASSUMPTIONS: [*assumptions, *unstated],
    }
    return reasons, values


def gauss_richardson(
    levels: Sequence[tuple[float, float]], order: float, length: float
) -> tuple[float, float, float]:
    """``(limit, variance, profile likelihood)`` of Oates et al. eq. 6 and 8 at ``r``, ``l``.

    ``h`` is measured in units of the coarsest level and ``l`` with it. The likelihood is
    ``-n log sigma_n^2 - log det K``, eq. 10 with the scale profiled out as in eq. 8: it
    does not change when ``f`` or ``h`` change units, and neither do the limit and its
    variance. Raises :class:`Invalid` when the Gaussian correlation matrix is singular to
    seven digits in its Cholesky diagonal (YKN's rule).
    """
    coarsest = max(h for h, _ in levels)
    hs = [h / coarsest for h, _ in levels]
    f = [v for _, v in levels]
    n = len(levels)
    correlation = [[math.exp(-((a - b) ** 2) / (length * length)) for b in hs] for a in hs]
    unit = _cholesky(correlation, "the correlation matrix")
    if min(unit[i][i] for i in range(n)) < 1e-7:  # unit[0][0] is 1
        raise Invalid("the correlation matrix is too ill-conditioned")
    # K = B C B with B = diag(h^r): its Cholesky factor is B times that of C
    scale = [h**order for h in hs]
    lower = [[scale[i] * unit[i][k] for k in range(n)] for i in range(n)]

    def solve(vector: Sequence[float]) -> list[float]:
        y = _forward(lower, vector)
        out = [0.0] * n
        for i in reversed(range(n)):
            out[i] = (y[i] - math.fsum(lower[k][i] * out[k] for k in range(i + 1, n))) / lower[i][i]
        return out

    c = solve([1.0] * n)
    ones_c = math.fsum(c)
    limit = math.fsum(x * y for x, y in zip(c, f, strict=True)) / ones_c
    # f^T K^-1 f - (1^T K^-1 f)^2 / 1^T K^-1 1 equals |L^-1 (f - limit 1)|^2: no cancellation
    whitened = _forward(lower, [v - limit for v in f])
    residual = math.fsum(w * w for w in whitened)
    log_det = 2.0 * math.fsum(math.log(lower[i][i]) for i in range(n))
    sigma2 = residual / n
    likelihood = math.inf if sigma2 == 0.0 else -n * math.log(sigma2) - log_det
    return limit, sigma2 / ones_c, likelihood


def _judge_gauss_richardson(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    rows = _rows(study, "levels", {"h", "value"}, minimum=3)
    if len(rows) > _MAX_DIMENSION:
        raise Invalid(f"levels must hold at most {_MAX_DIMENSION} entries")
    levels = sorted(
        (
            (
                number(r["h"], f"levels[{i}].h", positive=True),
                number(r["value"], f"levels[{i}].value"),
            )
            for i, r in enumerate(rows)
        ),
        reverse=True,
    )
    if len({h for h, _ in levels}) != len(levels):
        raise Invalid("levels repeat a mesh size h")
    orders = _numbers(study.get("orders"), "orders", most=8)
    if min(orders) <= 0.0:
        raise Invalid("every candidate order must be positive")
    confidence = fraction(study.get("confidence"), "confidence")
    bound = number(study.get("error_bound"), "error_bound", positive=True)
    coarsest = levels[0][0]
    best: tuple[float, float, float, float, float] | None = None
    for order, step in itertools.product(orders, _LENGTH_STEPS):
        try:
            limit, variance, likelihood = gauss_richardson(levels, order, step)
        except Invalid:
            continue
        if best is None or likelihood > best[0]:
            best = (likelihood, order, coarsest * step, limit, variance)
    if best is None:
        raise Invalid("no candidate order and length-scale gives a usable kernel matrix")
    likelihood, order, length, limit, variance = best
    if limit == 0.0:
        raise Invalid("the extrapolated limit is zero: a relative bound is undefined")
    half = NormalDist().inv_cdf(0.5 + confidence / 2.0) * math.sqrt(variance)
    relative = half / abs(limit)
    reasons = []
    if relative > bound:
        reasons.append(
            f"the {confidence:g} credible half-width {half:.4g} is {relative:.4g} of the limit, "
            f"more than error_bound {bound:g}"
        )
    values = {
        "limit": limit,
        "standard_deviation": math.sqrt(variance),
        "interval": [limit - half, limit + half],
        "relative_half_width": relative,
        "order": order,
        "length_scale": length,
        "profile_likelihood": likelihood if math.isfinite(likelihood) else None,
        "confidence": confidence,
        "error_bound": bound,
    }
    return reasons, values


#: The judges, by study kind.
JUDGES: Final[dict[str, Judge]] = {
    "metamorphic": _judge_metamorphic,
    "invariant": _judge_invariant,
    "precision": _judge_precision,
    "mca": _judge_mca,
    "crps": _judge_crps,
    "energy_score": _judge_energy,
    "nees": _judge_nees,
    "sbc": _judge_sbc,
    "online_coverage": _judge_online_coverage,
    "effectivity": _judge_effectivity,
    "enclosure": _judge_enclosure,
    "validation_set": _judge_validation_set,
    "gauss_richardson": _judge_gauss_richardson,
    "diversity": judge_diversity,
    "falsification": judge_falsification,
    "certificate": judge_certificate,
    "cover": judge_cover,
    "adjoint": judge_adjoint,
    "taylor": judge_taylor,
    "goal": judge_goal,
    "monitor": judge_monitor,
}
#: The study kinds dispatched from here.
STUDY_KINDS: Final = tuple(JUDGES)

_ANY: Final = None
_NUMERIC: Final = TEST_KINDS
_MEASURED: Final = frozenset({"experimental_validation"})
_UNIVERSE_TESTS: Final = frozenset({"independent_numerical_test", "benchmark"})
#: Which records each study may back: (evidence kinds, oracles or None for any), alternatives.
FITS: Final[dict[str, tuple[tuple[frozenset[str], frozenset[str] | None], ...]]] = {
    "metamorphic": ((_NUMERIC, _ANY),),
    "invariant": ((_NUMERIC, _ANY),),
    "mca": ((_NUMERIC, _ANY),),
    "precision": ((_NUMERIC, frozenset({"symbolic_or_high_precision"})),),
    "crps": (
        (_MEASURED, frozenset({"experimental"})),
        (_NUMERIC, frozenset({"manufactured_universe"})),
    ),
    "energy_score": (
        (_MEASURED, frozenset({"experimental"})),
        (_NUMERIC, frozenset({"manufactured_universe"})),
    ),
    "nees": ((_NUMERIC, _ANY), (_MEASURED, frozenset({"experimental"}))),
    "online_coverage": ((_NUMERIC, _ANY), (_MEASURED, frozenset({"experimental"}))),
    "sbc": ((_UNIVERSE_TESTS, frozenset({"manufactured_universe"})),),
    "effectivity": ((TEST_KINDS | {"convergence_study"}, _SOLUTION),),
    "enclosure": (
        (frozenset({"certified_numeric_bound"}), frozenset({"certified_bound", "formal_proof"})),
    ),
    "validation_set": ((_MEASURED, frozenset({"experimental"})),),
    "gauss_richardson": ((frozenset({"convergence_study"}), _ANY),),
    "diversity": ((_NUMERIC, _ANY),),
    "falsification": ((_NUMERIC, _ANY),),
    "certificate": (
        (frozenset({"certified_numeric_bound"}), frozenset({"certified_bound"})),
        (_NUMERIC, _ANY),
    ),
    "cover": ((frozenset({"certified_numeric_bound"}), frozenset({"certified_bound"})),),
    "adjoint": ((_NUMERIC, _ANY),),
    "taylor": ((_NUMERIC, _ANY),),
    "goal": ((frozenset({"convergence_study"}), _ANY),),
    "monitor": ((_MEASURED, frozenset({"experimental"})),),
}


def misfit(kind: str, evidence_kind: object, oracle: object) -> str | None:
    """Why a study of ``kind`` (of this module) cannot back this record, or ``None``."""
    allowed = FITS.get(kind)
    if allowed is None:
        return f"unknown study kind {kind!r}"
    for kinds, oracles in allowed:
        if evidence_kind in kinds and (oracles is None or oracle in oracles):
            if kind in ("gauss_richardson", "goal") and oracle == "manufactured_universe":
                break
            return None
    forms = " or ".join(
        f"{'/'.join(sorted(kinds))}"
        + ("" if oracles is None else f" with {'/'.join(sorted(oracles))}")
        for kinds, oracles in allowed
    )
    return f"a {kind} study backs {forms}"
