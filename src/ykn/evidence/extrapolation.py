"""The limit a convergence study is heading for, and how sure that is (ADR-0040).

A ``gauss_richardson`` study gives a quantity on three or more meshes (``levels``: ``h`` and
``value``), the ``orders`` at which its error may fall, a ``confidence`` and an
``error_bound``. ``reported`` says which value the project uses: that of the finest mesh
(``finest``, also when left out) or the extrapolated one (``limit``). The study is verified
when, with at least that posterior probability, the values converge and the reported value is
within ``error_bound``, relative, of their limit.

**One model.** Probabilistic Richardson extrapolation (C. J. Oates, T. Karvonen, A. L.
Teckentrup, M. Strocchi and S. A. Niederer, JRSS-B 87:457, 2025; pages read in
arXiv:2401.07562v1) takes the values for

    f(h) = f(0) + (h / h_1)^r e(h),    Cov(e(h), e(h')) = sigma^2 phi_s(|h - h'| / l),

``h_1`` the coarsest mesh and ``phi_s`` the Matern function of smoothness ``s`` (eq. 3 and
Appendix A). YKN adds noise of standard deviation ``t sigma`` to every value, because a solver
stops early and a sum rounds; the paper computed with 100 digits to be free of it. Let ``K`` be
the covariance over ``sigma^2``, ``A = 1' K^-1 1``, ``m = 1' K^-1 f / A`` (eq. 6) and
``Q = (f - m)' K^-1 (f - m)``. With flat priors on ``f(0)`` and ``ln sigma`` the limit is
``m + sqrt(Q / ((n - 1) A)) T``, ``T`` Student-distributed with ``n - 1`` degrees of freedom.
The paper puts the estimate ``sigma^2 = Q / n`` (eq. 8) into a normal distribution (eq. 7): on
three meshes such a 95 % interval holds 75 % of the time even when the model is right.

**No model is picked.** The paper estimates ``r``, ``s`` and ``l`` by their likelihood. A
handful of values cannot settle them, so every combination of these keeps the weight that the
data give it, ``|K|^-1/2 A^-1/2 Q^-(n-1)/2``, the density of the ``n - 1`` differences:

* ``r`` from half the smallest declared order to the largest, in steps of at most 1/4: a
  boundary or a singularity can slow the convergence down;
* ``s`` 0, 1 or 2, as in the paper's case study. The Gaussian kernel is left out. It is smoother
  than the error was in both of the paper's examples, and there the true limit lay about seven
  standard deviations from the estimate (figures 2 and 3); Proposition 9, which keeps the
  interval from shrinking faster than the error, needs a kernel that fits;
* ``l`` from ``h_1 / 8`` to ``8 h_1`` by factors of two;
* ``t`` zero or a power of ten from 1e-1 to 1e-12.

**The values may not converge.** Half of the prior probability goes, a third of it each, to
values that scatter about one number whatever the mesh; to changes that are as large between
fine meshes as between coarse ones (a random walk in ``ln h``); and to such a walk with a steady
trend, ``ln h``, ``h^-1/4``, ``h^-1/2`` or ``h^-1``, which grow without bound, or a power half
the lowest order above, slower than all that are considered. The trend is 10^0 to 10^11 times
the walk. If these keep the probability ``p0``, the interval gets ``confidence / (1 - p0)`` of
the rest; with ``p0 >= 1 - confidence`` there is none.

**Between the grid values.** An order between two grid values can fit far better than either.
For each end of the interval a model therefore stands where it is worst: at its own limit, or
halfway to the limit of the same model at the next order on either side.

The grids, the priors and the last two rules are YKN's; ADR-0040 has what they cost and how
often the interval held on 18 kinds of data with a known limit. Pure and standard-library only.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from typing import Any, Final, NamedTuple

from ykn.evidence.expanded import student_cdf, student_factor
from ykn.evidence.studybase import BISECTIONS, Invalid, level, number, numbers, rows

__all__ = ["Model", "condition", "judge_gauss_richardson", "matern", "orders_between"]

#: The audit's time hangs on these three: about a second at their limits.
_MAX_LEVELS: Final = 16
_MAX_ORDERS: Final = 8
_MAX_ORDER: Final = 8.0
#: Coarsest over finest mesh, at most.
_SPAN: Final = 1e12
_ORDER_STEP: Final = 0.25
_REPORTED: Final = ("finest", "limit")
_SMOOTHNESS: Final = (0, 1, 2)
_LENGTHS: Final = tuple(2.0**k for k in range(-3, 4))
_NOISE: Final = (0.0, *(10.0**-k for k in range(1, 13)))
#: Prior probability that the values converge.
_CONVERGES: Final = 0.5
#: Trends without a limit, as powers of ``h`` (zero is ``ln h``), and their size over the walk's.
_GROWTH: Final = (-1.0, -0.5, -0.25, 0.0)
_STEADY: Final = tuple(10.0**k for k in range(12))
#: A smaller squared pivot of a correlation matrix is mostly rounding: that model is left out.
_PIVOT: Final = 1e-14
#: Relative precision of the ends of the interval.
_END: Final = 1e-9
#: Too little is left outside the interval for a quantile in double precision.
_LEAST_TAIL: Final = 1e-9


class Model(NamedTuple):
    """The limit under one model: ``centre + spread T``, and the logarithm of its weight."""

    centre: float
    spread: float
    evidence: float


def matern(smoothness: int, distance: float) -> float:
    """``phi_s`` of the paper's Appendix A for ``s`` 0, 1 or 2."""
    z = math.sqrt(2 * smoothness + 1) * distance
    return math.exp(-z) * (1.0, 1.0 + z, 1.0 + z + z * z / 3.0)[smoothness]


def orders_between(orders: Sequence[float]) -> list[float]:
    """From half the smallest of ``orders`` to the largest, in steps of at most 1/4."""
    found = [min(orders) / 2.0]
    for order in sorted(set(orders)):
        start = found[-1]
        steps = math.ceil((order - start) / _ORDER_STEP)
        found += [start + (order - start) * k / steps for k in range(1, steps)]
        found.append(order)
    return found


def _shares(sizes: Sequence[float], order: float, noise: float) -> tuple[list[float], list[float]]:
    """Of each value: the share of the error in its deviation, and its weight.

    ``f(h) - f(0)`` has the standard deviation ``hypot(b, t)`` in units of ``sigma``. The weight
    is the smallest of these over its own, so that nothing overflows on fine meshes.
    """
    error = [(h / sizes[0]) ** order for h in sizes]
    deviation = [math.hypot(b, noise) for b in error]
    least = min(deviation)
    return (
        [b / d for b, d in zip(error, deviation, strict=True)],
        [least / d for d in deviation],
    )


def _limit(
    correlation: Sequence[Sequence[float]],
    share: Sequence[float],
    weight: Sequence[float],
    values: Sequence[float],
) -> Model | None:
    """The model whose values have the correlations ``share_i share_j correlation_ij``.

    One pass: the Cholesky factor of that matrix, whose diagonal is one, and its inverse applied
    to the weights and to the weighted values.
    """
    lower: list[list[float]] = []
    ones: list[float] = []
    seen: list[float] = []
    evidence = 0.0
    for i, row in enumerate(correlation):
        rest, one, value = 1.0, weight[i], weight[i] * values[i]
        line: list[float] = []
        for j, other in enumerate(lower):
            entry = share[i] * share[j] * row[j]
            for a, b in zip(line, other, strict=False):  # ``other`` also holds its pivot
                entry -= a * b
            entry /= other[j]
            line.append(entry)
            rest -= entry * entry
            one -= entry * ones[j]
            value -= entry * seen[j]
        if rest < _PIVOT:
            return None
        pivot = math.sqrt(rest)
        line.append(pivot)
        lower.append(line)
        ones.append(one / pivot)
        seen.append(value / pivot)
        evidence += math.log(weight[i]) - math.log(pivot)
    degrees = len(values) - 1
    precision = math.fsum(a * a for a in ones)
    centre = math.fsum(a * b for a, b in zip(ones, seen, strict=True)) / precision
    residual = math.fsum((b - centre * a) ** 2 for a, b in zip(ones, seen, strict=True))
    return Model(
        centre,
        math.sqrt(residual / (degrees * precision)),
        evidence - math.log(precision) / 2.0 - degrees / 2.0 * math.log(residual),
    )


def _correlation(sizes: Sequence[float], smoothness: int, length: float) -> list[list[float]]:
    return [[matern(smoothness, abs(a - b) / length) for b in sizes] for a in sizes]


def condition(
    sizes: Sequence[float],
    values: Sequence[float],
    *,
    order: float,
    smoothness: int,
    length: float,
    noise: float = 0.0,
) -> Model | None:
    """The limit of ``values`` on the meshes ``sizes``, coarsest first, under one model.

    ``length`` is in the units of ``sizes``. ``None`` when the correlation matrix is singular to
    working precision.
    """
    share, weight = _shares(sizes, order, noise)
    return _limit(_correlation(sizes, smoothness, length), share, weight, values)


def _without_limit(
    sizes: Sequence[float], values: Sequence[float], lowest: float
) -> list[tuple[float, float]]:
    """``(prior, ln weight)`` of the models that do not converge; the priors add up to one.

    First scatter, then the random walk, then the walks with a trend. The weights are densities
    of the ``n - 1`` differences, like those of the models that converge. ``lowest`` is the
    lowest order considered there.
    """
    half = (len(values) - 1) / 2.0
    steps = [math.log(a / b) for a, b in itertools.pairwise(sizes)]
    changes = [a - b for a, b in itertools.pairwise(values)]
    mean = math.fsum(values) / len(values)
    scatter = math.fsum((v - mean) ** 2 for v in values)
    walk = math.fsum(d * d / s for d, s in zip(changes, steps, strict=True))
    front = -math.fsum(math.log(s) for s in steps) / 2.0
    found = [
        (1.0 / 3.0, -math.log(len(values)) / 2.0 - half * math.log(scatter)),
        (1.0 / 3.0, front - half * math.log(walk)),
    ]
    powers = (*_GROWTH, lowest / 2.0)
    for power in powers:
        # the changes have the covariance diag(steps) + k^2 v v', v the trend's own changes
        trend = (
            [
                (a / sizes[0]) ** power - (b / sizes[0]) ** power
                for a, b in itertools.pairwise(sizes)
            ]
            if power
            else steps
        )
        size = math.fsum(v * v / s for v, s in zip(trend, steps, strict=True))
        slope = math.fsum(v * d / s for v, d, s in zip(trend, changes, steps, strict=True)) / size
        rest = math.fsum(
            (d - slope * v) ** 2 / s for v, d, s in zip(trend, changes, steps, strict=True)
        )
        for steady in _STEADY:
            more = steady * steady * math.fsum(steps)
            found.append(
                (
                    1.0 / 3.0 / (len(powers) * len(_STEADY)),
                    front
                    - math.log1p(more) / 2.0
                    - half * math.log(rest + slope * slope * size / (1.0 + more)),
                )
            )
    return found


def _end(parts: Sequence[tuple[float, float, float]], degrees: int, tail: float) -> float:
    """The point with no more than ``tail`` of the mixture below it.

    ``parts`` are ``(weight, centre, spread)`` of Student distributions; the quantile of a
    mixture lies between those of its parts.
    """
    reach = student_factor(2.0 * tail, degrees)
    ends = [centre - reach * spread for _, centre, spread in parts]
    low, high = min(ends), max(ends)
    for _ in range(BISECTIONS):
        if high - low <= _END * max(abs(low), abs(high)):
            break
        middle = (low + high) / 2.0
        below = math.fsum(w * student_cdf((middle - c) / s, degrees) for w, c, s in parts)
        low, high = (low, middle) if below > tail else (middle, high)
    return low


def _log_sum(logarithms: Sequence[float]) -> float:
    """``ln`` of the sum of what ``logarithms`` stand for, however large they are."""
    top = max(logarithms)
    return top + math.log(math.fsum(math.exp(x - top) for x in logarithms))


class _Part(NamedTuple):
    """One model that converges: its weight and where it puts the limit, in the scaled values."""

    weight: float
    lowest: float
    centre: float
    highest: float
    spread: float


class _Posterior(NamedTuple):
    no_limit: float
    order: float
    parts: list[_Part]  #: by falling weight


def _posterior(
    sizes: Sequence[float], values: Sequence[float], orders: Sequence[float]
) -> _Posterior:
    """Every model weighed against the values, which are measured from the finest one."""
    settings = [[_shares(sizes, order, noise) for noise in _NOISE] for order in orders]
    prior = math.log(
        _CONVERGES / (len(_SMOOTHNESS) * len(_LENGTHS) * len(orders) * len(_NOISE))
    )  # of a model left out as well: what cannot be computed does not count for convergence
    found: list[tuple[float, float, float, Model]] = []
    for smoothness, length in itertools.product(_SMOOTHNESS, _LENGTHS):
        correlation = _correlation(sizes, smoothness, length * sizes[0])
        table = [
            [_limit(correlation, share, weight, values) for share, weight in row]
            for row in settings
        ]
        for i, j in itertools.product(range(len(orders)), range(len(_NOISE))):
            model = table[i][j]
            if model is None:
                continue
            reach = [model.centre]
            for k in (i - 1, i + 1):
                neighbour = table[k][j] if 0 <= k < len(orders) else None
                if neighbour is not None:
                    reach.append((model.centre + neighbour.centre) / 2.0)
            found.append((orders[i], min(reach), max(reach), model))
    rivals = [
        weight + math.log((1.0 - _CONVERGES) * share)
        for share, weight in _without_limit(sizes, values, orders[0])
    ]
    whole = _log_sum([model.evidence for *_, model in found])
    weights = [math.exp(model.evidence - whole) for *_, model in found]
    against = _log_sum(rivals) - prior - whole  # the logarithm of the odds
    by_order = dict.fromkeys(orders, 0.0)
    for (order, *_), weight in zip(found, weights, strict=True):
        by_order[order] += weight
    return _Posterior(
        math.exp(min(against, 0.0)) / (math.exp(min(against, 0.0)) + math.exp(min(-against, 0.0))),
        max(orders, key=by_order.__getitem__),
        sorted(
            (
                _Part(weight, low, model.centre, high, model.spread)
                for weight, (_, low, high, model) in zip(weights, found, strict=True)
            ),
            reverse=True,
        ),
    )


def _trimmed(parts: list[_Part], spare: float) -> tuple[list[_Part], float]:
    """``parts`` without the lightest, which hold at most ``spare``, and what they hold."""
    dropped, count = 0.0, len(parts)
    while dropped + parts[count - 1].weight <= spare:
        count -= 1
        dropped += parts[count].weight
    return parts[:count], dropped


def _median(found: _Posterior, degrees: int) -> float:
    """The limit that lies too high and too low equally often.

    Not the mean: a model of almost no weight can put the limit so far away that it moves it.
    """
    parts, _ = _trimmed(found.parts, 1e-3)  # moves it by a thousandth of a quantile at most
    return _end([(p.weight, p.centre, p.spread) for p in parts], degrees, 0.5)


def _interval(found: _Posterior, degrees: int, confidence: float) -> tuple[float, float] | None:
    """Where the limit lies, with ``confidence`` that there is one and that it lies there."""
    converges = 1.0 - found.no_limit
    beyond = 1.0 - confidence / max(converges, confidence)
    if beyond < _LEAST_TAIL:
        return None
    parts, dropped = _trimmed(found.parts, beyond / 1000.0)  # it counts as outside
    tail = (beyond - dropped) / 2.0
    return (
        _end([(p.weight, p.lowest, p.spread) for p in parts], degrees, tail),
        -_end([(p.weight, -p.highest, p.spread) for p in parts], degrees, tail),
    )


def judge_gauss_richardson(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    given = rows(study, "levels", {"h", "value"}, minimum=3)
    if len(given) > _MAX_LEVELS:
        raise Invalid(f"levels must hold at most {_MAX_LEVELS} entries")
    levels = sorted(
        (
            (
                number(row["h"], f"levels[{i}].h", positive=True),
                number(row["value"], f"levels[{i}].value"),
            )
            for i, row in enumerate(given)
        ),
        reverse=True,
    )
    sizes = [h for h, _ in levels]
    if len(set(sizes)) != len(sizes):
        raise Invalid("levels repeat a mesh size h")
    if sizes[-1] < sizes[0] / _SPAN:
        raise Invalid(f"the coarsest h is more than {_SPAN:g} times the finest")
    declared = numbers(study.get("orders"), "orders", most=_MAX_ORDERS)
    if not all(0.0 < order <= _MAX_ORDER for order in declared):
        raise Invalid(f"every candidate order must lie above 0 and at most at {_MAX_ORDER:g}")
    confidence = level(study.get("confidence"), "confidence")
    bound = number(study.get("error_bound"), "error_bound", positive=True)
    reported = study.get("reported", "finest")
    if reported not in _REPORTED:
        raise Invalid(f"reported is one of {', '.join(_REPORTED)}")
    finest = levels[-1][1]
    differences = [value - finest for _, value in levels]
    span = max(abs(d) for d in differences)
    if span == 0.0:
        raise Invalid("every level gives the same value: nothing shows where they converge")
    if not math.isfinite(span):
        raise Invalid("the values are too far apart for double precision")
    orders = orders_between(declared)
    found = _posterior(sizes, [d / span for d in differences], orders)
    limit = finest + span * _median(found, len(levels) - 1)
    if limit == 0.0:
        raise Invalid("the extrapolated limit is zero: a relative bound is undefined")
    value = finest if reported == "finest" else limit
    values: dict[str, Any] = {
        "reported": reported,
        "value": value,
        "relative_error": None,
        "limit": limit,
        "interval": None,
        "no_convergence": found.no_limit,
        "order": found.order,
        "orders_tried": [orders[0], orders[-1]],
        "confidence": confidence,
        "error_bound": bound,
    }
    interval = _interval(found, len(levels) - 1, confidence)
    if interval is None:
        return [
            f"with probability {found.no_limit:.3g} the values do not converge at an order "
            f"between {orders[0]:g} and {orders[-1]:g}: confidence {confidence:g} leaves room "
            f"for less than {1.0 - confidence:.3g}"
        ], values
    low, high = (finest + span * end for end in interval)
    error = max(high - value, value - low) / abs(limit)
    values.update(interval=[low, high], relative_error=error)
    if error <= bound:
        return [], values
    return [
        f"at confidence {confidence:g} the {reported} value {value:.6g} may be {error:.4g} of the "
        f"limit away from it, more than error_bound {bound:g}"
    ], values
