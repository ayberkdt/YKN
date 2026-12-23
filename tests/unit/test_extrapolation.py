"""The limit of a convergence study (ADR-0040)."""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Callable, Sequence
from fractions import Fraction
from statistics import NormalDist
from typing import Any

import pytest

from ykn.evidence.expanded import student_cdf, student_factor
from ykn.evidence.extrapolation import (
    _end,
    _Part,
    _trimmed,
    _without_limit,
    condition,
    matern,
    orders_between,
)
from ykn.evidence.order import check_study, encode


def _check(**study: Any) -> dict[str, Any]:
    return check_study(encode({"kind": "gauss_richardson", **study}))


def _levels(
    value: Callable[[float], float], count: int, ratio: float = 2.0, coarsest: float = 1.0
) -> list[dict[str, float]]:
    sizes = [coarsest / ratio**k for k in range(count)]
    return [{"h": h, "value": value(h)} for h in sizes]


# --- Student's distribution -------------------------------------------------------------------


@pytest.mark.parametrize("value", [-30.0, -1.5, -1e-9, 0.0, 0.3, 2.0, 1e6])
def test_student_cdf_has_its_closed_forms(value: float) -> None:
    root = math.sqrt(2.0 + value * value)
    assert student_cdf(value, 1) == pytest.approx(0.5 + math.atan(value) / math.pi, abs=1e-15)
    assert student_cdf(value, 2) == pytest.approx(0.5 + value / (2.0 * root), abs=1e-15)
    third = math.atan(value / math.sqrt(3.0)) + value * math.sqrt(3.0) / (3.0 + value * value)
    assert student_cdf(value, 3) == pytest.approx(0.5 + third / math.pi, abs=1e-15)


@pytest.mark.parametrize("degrees", [1, 2, 3, 7, 15])
@pytest.mark.parametrize("beyond", [0.5, 0.05, 1e-6])
def test_student_cdf_inverts_the_factor(degrees: int, beyond: float) -> None:
    reach = student_factor(beyond, degrees)
    assert 2.0 * student_cdf(-reach, degrees) == pytest.approx(beyond, rel=1e-8)
    assert student_cdf(reach, degrees) == pytest.approx(1.0 - beyond / 2.0, abs=1e-14)


# --- one model --------------------------------------------------------------------------------


@pytest.mark.parametrize(("h", "read"), [(1.0, (5.15, 2.94, 1.44)), (0.25, (0.87, -0.23, -1.08))])
def test_the_published_errors_of_the_central_difference(h: float, read: Sequence[float]) -> None:
    """Oates et al., example 5 and figure 2, right panel: (f(0) - m) / sqrt(k(0, 0)).

    The error of the central difference of ``sin(10 t) + max(t, 0)^6`` at zero for ``h`` times
    0.2, 0.4, 0.6, 0.8 and 1, order 2 and ``l = 1``. The markers were read off the figure to
    about 0.05; the paper's variance divides by ``n`` where Student's scale divides by ``n - 1``.
    """

    def slope(x: float) -> float:
        return (math.sin(10.0 * x) + x**6 - math.sin(-10.0 * x)) / (2.0 * x)

    sizes = [h * part for part in (1.0, 0.8, 0.6, 0.4, 0.2)]
    for smoothness, expected in enumerate(read):
        model = condition(
            sizes, [slope(x) for x in sizes], order=2.0, smoothness=smoothness, length=1.0
        )
        assert model is not None
        error = (10.0 - model.centre) / (model.spread * math.sqrt(4.0 / 5.0))
        assert error == pytest.approx(expected, abs=0.06), smoothness


def _covariance(
    sizes: Sequence[float], order: float, smoothness: int, length: float, noise: float
) -> list[list[Fraction]]:
    """``K`` written out as in the paper's eq. 3, plus the noise; the entries are floats."""

    def phi(z: float) -> float:
        a = math.sqrt(2 * smoothness + 1) * z
        terms = (
            math.factorial(smoothness + i)
            / (math.factorial(i) * math.factorial(smoothness - i))
            * (2.0 * a) ** (smoothness - i)
            for i in range(smoothness + 1)
        )
        front = math.factorial(smoothness) / math.factorial(2 * smoothness)
        return math.exp(-a) * front * math.fsum(terms)

    return [
        [
            Fraction((a / sizes[0]) ** order)
            * Fraction((b / sizes[0]) ** order)
            * Fraction(phi(abs(a - b) / length))
            + (Fraction(noise) ** 2 if i == j else 0)
            for j, b in enumerate(sizes)
        ]
        for i, a in enumerate(sizes)
    ]


def _solve(
    matrix: list[list[Fraction]], *sides: Sequence[Fraction]
) -> tuple[Fraction, list[list[Fraction]]]:
    """The determinant and the exact solutions, by elimination."""
    size = len(matrix)
    work = [[*row, *(side[i] for side in sides)] for i, row in enumerate(matrix)]
    determinant = Fraction(1)
    for i in range(size):
        determinant *= work[i][i]
        for k in range(size):
            if k != i:
                factor = work[k][i] / work[i][i]
                work[k] = [a - factor * b for a, b in zip(work[k], work[i], strict=True)]
    return determinant, [
        [work[i][size + s] / work[i][i] for i in range(size)] for s in range(len(sides))
    ]


@pytest.mark.parametrize(
    ("order", "smoothness", "length", "noise"),
    [
        (2.0, 0, 0.5, 0.0),
        (1.0, 1, 0.25, 0.0),
        (0.5, 2, 2.0, 0.0),
        (1.5, 2, 1.0, 1e-2),
        (4.0, 0, 4.0, 1e-3),
        (2.0, 1, 8.0, 0.1),
    ],
)
def test_one_model_agrees_with_exact_elimination(
    order: float, smoothness: int, length: float, noise: float
) -> None:
    sizes = [2.0, 1.1, 0.7, 0.3, 0.2]
    values = [1.3, 0.4, -0.2, 0.05, 0.0]
    model = condition(sizes, values, order=order, smoothness=smoothness, length=length, noise=noise)
    assert model is not None
    exact = [Fraction(v) for v in values]
    determinant, (ones, solved) = _solve(
        _covariance(sizes, order, smoothness, length, noise), [Fraction(1)] * 5, exact
    )
    precision = sum(ones)
    centre = sum(solved) / precision
    residual = sum(v * s for v, s in zip(exact, solved, strict=True)) - centre**2 * precision
    assert model.centre == pytest.approx(float(centre), rel=1e-9, abs=1e-12)
    assert model.spread == pytest.approx(math.sqrt(residual / (4 * precision)), rel=1e-9)
    evidence = -(math.log(determinant) + math.log(precision)) / 2.0 - 2.0 * math.log(residual)
    assert model.evidence == pytest.approx(evidence, abs=1e-8)


def _normal(x: float, deviation: float) -> float:
    return math.exp(-0.5 * (x / deviation) ** 2) / (deviation * math.sqrt(2.0 * math.pi))


def test_the_weights_and_the_limit_come_from_the_flat_priors() -> None:
    """The formulas against sums over ``ln sigma`` and ``f(0)`` for three values."""
    sizes, values = [1.0, 0.5, 0.2], [0.9, 0.35, 0.0]
    width = 0.05
    logs = [width * k for k in range(-160, 280)]  # ln sigma

    def model_density(order: float, smoothness: int, length: float) -> tuple[float, float]:
        """``(the evidence, P(f(0) <= 0.1))`` by brute force."""
        matrix = _covariance(sizes, order, smoothness, length, 0.0)
        determinant, inverse = _solve(
            matrix, *([Fraction(int(i == j)) for i in range(3)] for j in range(3))
        )
        root = math.sqrt(determinant)
        weights = [[float(x) for x in column] for column in inverse]
        precision = math.fsum(map(math.fsum, weights))
        total = below = 0.0
        for log in logs:
            sigma = math.exp(log)
            step = 0.2 * sigma / math.sqrt(precision)
            centre = (
                math.fsum(w * v for column in weights for w, v in zip(column, values, strict=True))
                / precision
            )
            for k in range(-45, 46):
                limit = centre + k * step
                rest = [v - limit for v in values]
                square = math.fsum(
                    rest[i] * weights[i][j] * rest[j]
                    for i, j in itertools.product(range(3), repeat=2)
                )
                density = math.exp(-0.5 * square / sigma**2) / (
                    (2.0 * math.pi) ** 1.5 * root * sigma**3
                )
                total += density * step
            inside = NormalDist().cdf((0.1 - centre) * math.sqrt(precision) / sigma)
            at_centre = math.exp(
                -0.5
                * math.fsum(
                    (values[i] - centre) * weights[i][j] * (values[j] - centre)
                    for i, j in itertools.product(range(3), repeat=2)
                )
                / sigma**2
            ) / ((2.0 * math.pi) ** 1.5 * root * sigma**3)
            below += inside * at_centre * sigma * math.sqrt(2.0 * math.pi / precision)
        return total * width, below / total

    def walk_density() -> float:
        return width * math.fsum(
            _normal(0.55, math.exp(log) * math.sqrt(math.log(2.0)))
            * _normal(0.35, math.exp(log) * math.sqrt(math.log(2.5)))
            for log in logs
        )

    def trend_density(shape: Callable[[float], float]) -> float:
        """The slope of the trend is normal with the deviation of the walk."""
        spans = [math.log(2.0), math.log(2.5)]
        moves = [shape(1.0) - shape(0.5), shape(0.5) - shape(0.2)]
        size = math.sqrt(
            math.fsum(spans) / math.fsum(v * v / s for v, s in zip(moves, spans, strict=True))
        )  # the trend moves as far as the walk does over all the meshes
        total = 0.0
        for log in logs:
            sigma = math.exp(log)
            step = 0.1 * sigma
            slopes = (k * step for k in range(-90, 91))
            total += step * math.fsum(
                _normal(slope, sigma)
                * _normal(0.55 - slope * size * moves[0], sigma * math.sqrt(spans[0]))
                * _normal(0.35 - slope * size * moves[1], sigma * math.sqrt(spans[1]))
                for slope in slopes
            )
        return total * width

    def scatter_density() -> float:
        total = 0.0
        for log in logs:
            sigma = math.exp(log)
            step = 0.2 * sigma / math.sqrt(3.0)
            middle = math.fsum(values) / 3.0
            total += step * math.fsum(
                math.prod(_normal(v - middle - k * step, sigma) for v in values)
                for k in range(-45, 46)
            )
        return total * width

    rivals = _without_limit(sizes, values, 0.5)
    assert len(rivals) == 2 + 5 * 12
    assert math.fsum(share for share, _ in rivals) == pytest.approx(1.0, rel=1e-12)
    assert [share for share, _ in rivals[:3]] == pytest.approx([1 / 3, 1 / 3, 1 / 180])
    (_, scatter), (_, walk), *trends = rivals
    reference = math.log(walk_density())
    shapes: list[Callable[[float], float]] = [
        lambda h: 1.0 / h,
        lambda h: h**-0.5,
        lambda h: h**-0.25,
        math.log,
        lambda h: h**0.25,
    ]
    for at, shape in enumerate(shapes):
        assert trends[12 * at][1] - walk == pytest.approx(
            math.log(trend_density(shape)) - reference, abs=1e-6
        )
    assert scatter - walk == pytest.approx(math.log(scatter_density()) - reference, abs=1e-6)
    for order, smoothness, length in ((1.0, 0, 0.5), (2.0, 1, 1.0), (1.5, 2, 2.0)):
        model = condition(sizes, values, order=order, smoothness=smoothness, length=length)
        assert model is not None
        evidence, below = model_density(order, smoothness, length)
        assert model.evidence - walk == pytest.approx(math.log(evidence) - reference, abs=1e-6)
        assert student_cdf((0.1 - model.centre) / model.spread, 2) == pytest.approx(below, abs=1e-6)


def test_a_singular_correlation_matrix_is_left_out() -> None:
    sizes = [1.0, 1.0 - 1e-9, 0.5]
    values = [1.0, 0.9, 0.0]
    assert condition(sizes, values, order=1.0, smoothness=2, length=8.0) is None
    assert condition(sizes, values, order=1.0, smoothness=2, length=8.0, noise=1e-3) is not None


def test_the_orders_reach_down_to_half_of_the_smallest() -> None:
    assert orders_between([2.0]) == [1.0, 1.25, 1.5, 1.75, 2.0]
    assert orders_between([1.0, 2.0, 1.0]) == [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
    assert orders_between([0.3]) == [0.15, 0.3]
    found = orders_between([1.0, 1.6])
    assert found == pytest.approx([0.5, 0.75, 1.0, 1.2, 1.4, 1.6])
    assert found[-1] == 1.6
    assert matern(0, 1.0) == math.exp(-1.0)


# --- the study against another implementation ---------------------------------------------------


def _reference(
    levels: list[dict[str, float]], orders: Sequence[float], confidence: float
) -> tuple[float, float, tuple[float, float] | None]:
    """``(P(no limit), limit, interval)`` written again with numpy and scipy."""
    numpy = pytest.importorskip("numpy")
    stats = pytest.importorskip("scipy.stats")
    optimize = pytest.importorskip("scipy.optimize")
    x = numpy.array([row["h"] for row in levels])
    f = numpy.array([row["value"] for row in levels])
    n, one = len(x), numpy.ones(len(x))
    distance = numpy.abs(numpy.subtract.outer(x, x)) / x[0]
    kernels = {
        0: lambda z: numpy.exp(-z),
        1: lambda z: (1 + math.sqrt(3) * z) * numpy.exp(-math.sqrt(3) * z),
        2: lambda z: (1 + math.sqrt(5) * z + 5 * z**2 / 3) * numpy.exp(-math.sqrt(5) * z),
    }
    noises = [0.0, *(10.0**-k for k in range(1, 13))]
    models = {}
    for (s, phi), k, (i, r), (j, t) in itertools.product(
        kernels.items(), range(-3, 4), enumerate(orders), enumerate(noises)
    ):
        b = (x / x[0]) ** r
        scale = numpy.sqrt(b**2 + t**2)
        unit = (numpy.outer(b, b) * phi(distance / 2.0**k) + t**2 * numpy.eye(n)) / numpy.outer(
            scale, scale
        )
        try:
            factor = numpy.linalg.cholesky(unit)
        except numpy.linalg.LinAlgError:
            continue
        if numpy.diag(factor).min() ** 2 < 1e-14:
            continue
        whiten = numpy.linalg.inv(factor) / scale
        u, v = whiten @ one, whiten @ (f - f[-1])
        a = u @ u
        m = (u @ v) / a
        q = ((v - m * u) ** 2).sum()
        logdet = 2 * numpy.log(numpy.diag(factor) * scale).sum()
        weight = -(logdet + math.log(a) + (n - 1) * math.log(q)) / 2
        models[s, k, i, j] = (m, math.sqrt(q / (n - 1) / a), weight)
    prior = math.log(0.5 / (3 * 7 * len(orders) * len(noises)))
    increments, spans = numpy.diff(f), numpy.log(x[:-1] / x[1:])
    walk = -numpy.log(spans).sum() / 2 - (n - 1) / 2 * math.log((increments**2 / spans).sum())
    scatter = -math.log(n) / 2 - (n - 1) / 2 * math.log(n * f.var())
    whole = spans.sum()
    trends = []
    for power in (-1.0, -0.5, -0.25, 0.0, min(orders) / 2):
        shape = numpy.log(x) if power == 0.0 else (x / x[0]) ** power
        unit = numpy.diff(shape) / numpy.sqrt(spans)
        unit /= numpy.linalg.norm(unit)
        scaled = increments / numpy.sqrt(spans)
        along = unit @ scaled
        across = scaled - along * unit
        for k in range(12):
            shrink = 1 + 100.0**k * whole
            q = across @ across + along**2 / shrink
            trends.append(-(numpy.log(spans).sum() + math.log(shrink) + (n - 1) * math.log(q)) / 2)
    logs = numpy.array([w + prior for *_, w in models.values()])
    top = max(logs.max(), walk, scatter, *trends)
    weights = numpy.exp(logs - top)
    against = (
        math.exp(walk - top)
        + math.exp(scatter - top)
        + sum(math.exp(t - top) for t in trends) / len(trends)
    ) / 6
    no_limit = against / (against + weights.sum())
    weights /= weights.sum()
    centres = numpy.array([m for m, *_ in models.values()])
    spreads = numpy.array([s for _, s, _ in models.values()])
    low, high = centres.copy(), centres.copy()
    for at, (s, k, i, j) in enumerate(models):
        for near in ((s, k, i - 1, j), (s, k, i + 1, j)):
            if near in models:
                halfway = (centres[at] + models[near][0]) / 2
                low[at], high[at] = min(low[at], halfway), max(high[at], halfway)
    half = float(
        optimize.brentq(
            lambda y: weights @ stats.t.cdf((y - centres) / spreads, n - 1) - 0.5,
            centres.min() - 1e-12,
            centres.max() + 1e-12,
            xtol=1e-15,
        )
    )
    limit = f[-1] + half
    if no_limit >= 1 - confidence:
        return no_limit, limit, None
    tail = (1 - confidence / (1 - no_limit)) / 2

    def quantile(at: Any, share: float) -> float:
        reach = abs(stats.t.ppf(tail, n - 1)) * spreads
        return float(
            optimize.brentq(
                lambda y: weights @ stats.t.cdf((y - at) / spreads, n - 1) - share,
                (at - reach).min() - 1e-12,
                (at + reach).max() + 1e-12,
                xtol=1e-15,
            )
        )

    return no_limit, limit, (f[-1] + quantile(low, tail), f[-1] + quantile(high, 1 - tail))


@pytest.mark.parametrize(
    ("value", "count", "ratio", "orders", "confidence"),
    [
        (lambda h: 1.0 + 0.4 * h * h, 5, 2.0, [1.0, 2.0], 0.95),
        (lambda h: 3.0 - 0.5 * h + 0.2 * h * h, 6, 1.5, [1.0], 0.99),
        (lambda h: 1.0 + 0.4 * h**1.3 + 1e-4 * math.sin(1e3 * h), 7, 2.0, [1.0, 2.0], 0.9),
        (lambda h: 1.0 + 0.1 * math.sin(1e3 * h), 5, 2.0, [2.0], 0.8),
        (lambda h: 1.0 + 0.1 * h * h, 3, 2.0, [2.0], 0.8),
        (lambda h: 1.0 + 0.05 * (-1) ** round(math.log2(h)), 5, 2.0, [1.0, 2.0], 0.95),
        (lambda h: 5.0 + math.exp(h), 4, 3.0, [0.5, 4.0], 0.95),
    ],
)
def test_the_study_agrees_with_numpy_and_scipy(
    value: Callable[[float], float],
    count: int,
    ratio: float,
    orders: list[float],
    confidence: float,
) -> None:
    levels = _levels(value, count, ratio)
    found = _check(levels=levels, orders=orders, confidence=confidence, error_bound=1.0)["values"]
    no_limit, limit, interval = _reference(levels, orders_between(orders), confidence)
    span = max(abs(row["value"] - levels[-1]["value"]) for row in levels)
    assert found["no_convergence"] == pytest.approx(no_limit, rel=1e-5)
    if interval is None:
        assert found["interval"] is None
        assert found["limit"] == pytest.approx(limit, abs=1e-3 * span)
        return
    # the study leaves out what has next to no weight and counts it as outside: a little wider
    width = interval[1] - interval[0]
    assert found["limit"] == pytest.approx(limit, abs=1e-3 * width)
    assert interval[0] - 2e-3 * width <= found["interval"][0] <= interval[0] + 1e-5 * width
    assert interval[1] - 1e-5 * width <= found["interval"][1] <= interval[1] + 2e-3 * width


# --- what the study verifies --------------------------------------------------------------------


_USUAL: dict[str, Any] = {"orders": [1, 2], "confidence": 0.95, "error_bound": 0.05}


@pytest.mark.parametrize("ratio", [1.3, 1.5, 2.0])
@pytest.mark.parametrize("count", [4, 5, 6, 8])
@pytest.mark.parametrize(
    "value",
    [
        lambda h: 1.0 + 0.05 * math.log(1.0 / h),
        lambda h: 1.0 + 0.02 * h**-0.4,
        lambda h: 1.0 + 0.2 * h**0.2,  # converges, but far below half of order 1
    ],
)
def test_values_that_keep_changing_have_no_limit(
    value: Callable[[float], float], count: int, ratio: float
) -> None:
    # found on 23 December: ln(1/h) and h^-0.4 were verified on every number of meshes; without
    # the trends the even steps of ln(1/h) still were, at ratio 1.5
    found = _check(levels=_levels(value, count, ratio), **_USUAL)
    assert found["verdict"] == "not_verified"
    assert "do not converge" in found["reasons"][0]
    assert found["values"]["interval"] is None
    assert found["values"]["relative_error"] is None
    assert found["values"]["no_convergence"] > 0.05


def test_noise_is_not_convergence() -> None:
    # found on 23 December: about half of such sets were verified
    draw = random.Random(20261223)
    for count in (4, 6, 8):
        for _ in range(12):
            levels = _levels(lambda _: 1.0 + draw.gauss(0.0, 0.1), count)
            assert _check(levels=levels, **_USUAL)["verdict"] == "not_verified"


def test_equal_values_show_no_limit() -> None:
    # found on 23 December: verified with an interval of width zero
    found = _check(levels=_levels(lambda _: 0.1, 4), **_USUAL)
    assert found["verdict"] == "invalid"
    assert "same value" in found["reasons"][0]


def test_a_far_away_limit_of_no_weight_does_not_move_the_estimate() -> None:
    # found by random trials: at order 0.005 the limit is far off, and the mean came out at 1.10
    levels = _levels(lambda h: 1.0 + h * h, 5)
    found = _check(levels=levels, orders=[0.01, 1], confidence=0.5, error_bound=0.05)["values"]
    low, high = found["interval"]
    assert low <= found["limit"] <= high
    assert found["limit"] == pytest.approx(1.0, abs=2e-3)


def test_three_meshes_do_not_settle_it() -> None:
    levels = _levels(lambda h: 1.0 + 0.1 * h * h, 4)
    alone = _check(levels=levels[:3], orders=[2], confidence=0.95, error_bound=0.05)
    assert alone["verdict"] == "not_verified"
    assert alone["values"]["no_convergence"] > 0.05
    assert f"{alone['values']['no_convergence']:.3g}" in alone["reasons"][0]
    assert "between 1 and 2" in alone["reasons"][0]
    assert alone["reasons"][0].endswith("less than 0.05")
    wide = _levels(lambda h: 1.0 + 0.1 * h * h, 3, 10.0)  # the changes shrink a hundredfold
    for enough in (levels, wide):
        found = _check(levels=enough, orders=[2], confidence=0.95, error_bound=0.05)
        assert found["verdict"] == "verified"


@pytest.mark.parametrize("order", [0.6, 0.7, 0.8, 1.0, 1.3, 1.6, 2.0, 3.0])
@pytest.mark.parametrize("count", [5, 8])
def test_the_interval_holds_the_limit_between_the_grid_values(order: float, count: int) -> None:
    # at the nearest order alone the limit 1 lay outside for 0.6, 0.7, 0.8 and 1.3
    found = _check(levels=_levels(lambda h: 1.0 + 0.5 * h**order, count), **_USUAL)["values"]
    low, high = found["interval"]
    assert low <= 1.0 <= high
    assert high - low < 4.0 * 0.5 * 0.5 ** (order * (count - 1))  # of the finest error


def test_the_interval_allows_for_the_noise_of_a_solver() -> None:
    draw = random.Random(5)
    held = 0
    for _ in range(20):
        levels = _levels(lambda h: 1.0 + 0.3 * h * h + draw.gauss(0.0, 1e-6), 7)
        found = _check(levels=levels, **_USUAL)
        assert found["verdict"] == "verified"
        low, high = found["values"]["interval"]
        held += low <= 1.0 <= high
    assert held >= 18


@pytest.mark.parametrize("sign", [1.0, -1.0])
@pytest.mark.parametrize("reported", ["finest", "limit"])
def test_the_reported_value_has_to_be_near_the_limit(reported: str, sign: float) -> None:
    levels = _levels(lambda h: sign * (1.0 + 0.5 * h), 5)
    study = {"levels": levels, "orders": [1], "confidence": 0.95, "reported": reported}
    values = _check(**study, error_bound=1.0)["values"]
    low, high = values["interval"]
    value = sign * (1.0 + 0.5 / 16.0) if reported == "finest" else values["limit"]
    assert values["value"] == value
    reach = max(high - value, value - low) / abs(values["limit"])
    assert values["relative_error"] == pytest.approx(reach, rel=1e-12)
    assert _check(**study, error_bound=reach * (1.0 + 1e-9))["verdict"] == "verified"
    short = _check(**study, error_bound=reach * (1.0 - 1e-9))
    assert short["verdict"] == "not_verified"
    assert f"the {reported} value" in short["reasons"][0]
    assert "error_bound" in short["reasons"][0]


def test_the_finest_value_is_the_reported_one_unless_stated() -> None:
    # found on 23 December: verified at 1 % with the finest value 3 % off, as the limit was known
    levels = _levels(lambda h: 1.0 + 0.5 * h, 5)
    study = {"levels": levels, "orders": [1], "confidence": 0.95, "error_bound": 0.01}
    found = _check(**study)
    assert found["verdict"] == "not_verified"
    assert found["values"]["reported"] == "finest"
    assert 0.5 / 16.0 < found["values"]["relative_error"] < 0.05
    extrapolated = _check(**study, reported="limit")
    assert extrapolated["verdict"] == "verified"
    assert extrapolated["values"]["relative_error"] < 0.01


def test_more_confidence_takes_a_wider_interval() -> None:
    levels = _levels(lambda h: 1.0 + 0.5 * h * h, 5)
    widths = []
    for confidence in (0.5, 0.8, 0.95, 0.99, 0.9999):
        found = _check(levels=levels, orders=[2], confidence=confidence, error_bound=1.0)
        low, high = found["values"]["interval"]
        widths.append(high - low)
    assert widths == sorted(widths)
    assert len(set(widths)) == 5


@pytest.mark.parametrize(("f_scale", "h_scale"), [(1e-3, 1.0), (1e6, 1.0), (1.0, 1e3)])
def test_the_units_do_not_matter(f_scale: float, h_scale: float) -> None:
    # found in review: eq. 10 without the scale chose another (r, l) when f changed units
    hs = [0.4 / 2**k for k in range(6)]
    smooth = [1.0 + 0.3 * h * h + 0.1 * h**3 for h in hs]
    kw = {"orders": [1, 2, 3], "confidence": 0.95, "error_bound": 0.01}

    def run(fs: float, hc: float) -> dict[str, Any]:
        levels = [{"h": h * hc, "value": v * fs} for h, v in zip(hs, smooth, strict=True)]
        return _check(levels=levels, **kw)

    base, scaled = run(1.0, 1.0), run(f_scale, h_scale)
    assert scaled["verdict"] == base["verdict"]
    assert scaled["values"]["order"] == base["values"]["order"]
    for name in ("relative_error", "no_convergence"):
        assert scaled["values"][name] == pytest.approx(base["values"][name], rel=1e-6)


@pytest.mark.parametrize("scale", [1e-3, 1.0, 1e3])
def test_data_that_do_not_converge_are_refused_in_any_unit(scale: float) -> None:
    # found in review: f = 1 +- 5 % alternating was verified at scale 1e-3
    levels = [{"h": 0.4 / 2**k, "value": scale * (1.0 + 0.05 * (-1) ** k)} for k in range(5)]
    kw = {"orders": [1, 2], "confidence": 0.95, "error_bound": 0.01}
    assert _check(levels=levels, **kw)["verdict"] == "not_verified"


def test_high_orders_survive_many_levels() -> None:
    # found in review: the conditioning rule measured h^r and dropped r = 4 on 8 levels
    levels = [{"h": 0.4 / 2**k, "value": 1.0 + 2.0 * (0.4 / 2**k) ** 4} for k in range(8)]
    found = _check(levels=levels, orders=[4], confidence=0.95, error_bound=0.01)
    assert found["verdict"] == "verified", found["reasons"]
    assert found["values"]["order"] == 4
    assert found["values"]["orders_tried"] == [2.0, 4.0]


def test_scattered_data_are_not_verified() -> None:
    hs = [0.4, 0.2, 0.1, 0.05, 0.025]
    smooth = [{"h": h, "value": 1.0 + 0.3 * h * h} for h in hs]
    noisy = [
        {"h": h, "value": 1.0 + 0.3 * h * h + e}
        for h, e in zip(hs, (0.01, -0.01, 0.008, -0.006, 0.004), strict=True)
    ]
    kw = {"orders": [1, 2], "confidence": 0.95, "error_bound": 1e-3}
    assert _check(levels=smooth, **kw)["verdict"] == "verified"
    assert _check(levels=noisy, **kw)["verdict"] == "not_verified"


# --- what it takes ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"levels": _levels(lambda h: 1.0 + h, 2)}, "levels must be a list of 3"),
        ({"levels": _levels(lambda h: 1.0 + h, 17)}, "at most 16"),
        ({"levels": [*_levels(lambda h: 1.0 + h, 3), {"h": 0.5, "value": 2.0}]}, "repeat"),
        ({"levels": _levels(lambda h: 1.0 + h, 3, 2e6)}, "more than 1e+12 times"),
        ({"levels": _levels(lambda h: 1e308 * math.cos(3.0 * h), 3, 3.0)}, "too far apart"),
        ({"orders": [0.0, 1.0]}, "above 0"),
        ({"orders": [1.0, 8.5]}, "at most at 8"),
        ({"orders": []}, "orders"),
        ({"orders": [1.0] * 9}, "orders"),
        ({"confidence": 0.4}, "confidence"),
        ({"confidence": 1.0}, "confidence"),
        ({"error_bound": 0.0}, "error_bound"),
        ({"reported": "coarsest"}, "finest, limit"),
    ],
)
def test_studies_that_cannot_be_judged(change: dict[str, Any], reason: str) -> None:
    study = {"levels": _levels(lambda h: 1.0 + h, 5), **_USUAL, **change}
    found = _check(**study)
    assert found["verdict"] == "invalid"
    assert reason in found["reasons"][0]


def test_a_limit_of_zero_has_no_relative_bound() -> None:
    values = [1.0, -1.0, 1.0, -1.0]  # the finest is -1 and the estimate comes out near zero
    levels = [{"h": 2.0**-k, "value": v} for k, v in enumerate(values)]
    found = _check(levels=levels, **_USUAL)
    assert found["verdict"] == "not_verified"
    symmetric = [{"h": 2.0**-k, "value": 1e-3 * 4.0**-k} for k in range(8)]
    found = _check(levels=symmetric, **_USUAL)
    assert found["verdict"] == "not_verified"
    assert found["values"]["relative_error"] > 1.0


def test_the_end_of_a_mixture_is_a_quantile() -> None:
    for spread in (1e-6, 1.0, 1e3):
        reach = student_factor(0.02, 4) * spread
        assert _end([(1.0, 0.0, spread)], 4, 0.01) == pytest.approx(-reach, rel=1e-8)
        assert _end([(1.0, 5.0 * reach, spread)], 4, 0.01) == pytest.approx(4.0 * reach, rel=1e-8)
    end = _end([(0.5, 0.0, 1e-6), (0.5, 0.0, 3e-6)], 4, 0.01)
    below = (student_cdf(end / 1e-6, 4) + student_cdf(end / 3e-6, 4)) / 2.0
    assert below == pytest.approx(0.01, rel=1e-7)
    # two parts far apart: a tenth of the weight lies left, so 0.05 is the median of that part
    parts = [(0.9, 100.0, 1e-3), (0.1, -7.0, 1e-3)]
    assert _end(parts, 4, 0.05) == pytest.approx(-7.0, abs=1e-6)


def test_only_what_weighs_next_to_nothing_is_left_out() -> None:
    parts = [_Part(w, 0.0, 0.0, 0.0, 1.0) for w in (0.5, 0.3, 0.125, 0.0625, 0.0125)]
    assert _trimmed(parts, 0.074) == (parts[:4], 0.0125)
    assert _trimmed(parts, 0.076) == (parts[:3], 0.075)
    assert _trimmed(parts, 0.0) == (parts, 0.0)


@pytest.mark.parametrize(
    "levels",
    [
        _levels(lambda h: 1.0 + h**8, 13, 10.0),
        _levels(lambda h: 1e-300 * (1.0 + h), 5),
        _levels(lambda h: 1e307 * (1.0 + h), 5),
        _levels(lambda h: 1.0 + 1e-15 * h, 5),
        _levels(lambda h: 5e-324 if h == 1.0 else 0.0, 5),
        _levels(lambda h: 1.0 + h, 16, 1.0 + 1e-9),
        [{"h": 1e-300, "value": 2.0}, {"h": 1e-301, "value": 1.1}, {"h": 1e-302, "value": 1.01}],
    ],
)
def test_extreme_numbers_get_a_verdict(levels: list[dict[str, float]]) -> None:
    for orders in ([8], [0.1], [1, 2]):
        found = _check(levels=levels, orders=orders, confidence=0.999999, error_bound=0.05)
        if found["verdict"] == "invalid":  # not an overflow or a division by zero
            assert "limit is zero" in found["reasons"][0]
            assert levels[0]["value"] == 5e-324
