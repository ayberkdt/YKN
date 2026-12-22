"""Derivatives and goal quantities: the ``adjoint``, ``taylor`` and ``goal`` studies (ADR-0026).

A result is often one number computed from a solution: a drag, a position at arrival, a
cost. Its sensitivities come from an adjoint code and its discretisation error from an
adjoint-weighted estimate, so three things are checked here.

``adjoint``   The duality ``v . (L u) = (L^T v) . u`` holds for every u and v, whatever L is.
    Giles and Pierce (report 00/04, 2000, sections 2.2 and 2.8) verify a hand-coded adjoint
    with it. ``cases``: for each pair the vectors ``u``, ``forward`` (the code's L u), ``v``
    and ``adjoint`` (the code's L^T v). Verified when each ``|v . Lu - L^T v . u|`` is at
    most ``tolerance`` times ``max(|v| |Lu|, |L^T v| |u|)``. The audit forms the products
    itself, exactly. An adjoint code with an error E is off by ``v . (E u)``, which vanishes
    for special vectors only, so draw them at random.
``taylor``    A directional derivative against the function itself: ``value`` J(m),
    ``derivative`` dJ.h, and J(m + e h) at three or more falling ``epsilon`` (``steps``).
    The remainder ``J(m + e h) - J(m) - e dJ.h`` falls like e^2, and like e^3 when half of
    ``second_derivative`` times e^2 is taken off too (the test of pyadjoint, function
    ``taylor_test``). A wrong derivative leaves a remainder of order e; but a slightly wrong
    one shows only below some e, and the rate alone hides it. The audit therefore also
    solves the two smallest steps for the derivative's error: with ``r = d e + c e^p`` and
    ``q = e1 / e2``, ``d = (q^p r2 - r1) / (e1 (q^(p-1) - 1))``. Verified when the last two
    rates are within ``tolerance`` of the order and ``|d|`` is at most
    ``max_derivative_error`` times ``|dJ.h|``. The formula for d is YKN's.
``goal``      A quantity of interest on three or more grids with an estimate of its error on
    each (``levels``: ``h``, ``value``, ``estimate``, the estimate added to the value giving
    the corrected one). No exact value is needed: the corrected value of the finest grid is
    the reference, and on every coarser grid ``(reference - value) / estimate`` must be
    within ``tolerance`` of one. An estimate that is off by the same amount on all grids
    passes that test, so the orders are compared as well: the order at which the values
    converge (three finest grids, constant ratio) and the order at which the estimates fall
    (two finest) must agree within ``order_tolerance``. The error of the finest value is
    then taken as ``(1 + tolerance) |estimate|`` and must be at most ``error_bound`` times
    the reference. These rules are YKN's; the effectivity with a known error is the
    ``effectivity`` study.

Pure and standard-library only.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.studybase import Invalid, number, numbers, rows

__all__ = ["judge_adjoint", "judge_goal", "judge_taylor"]

_MAX_CASES: Final = 100
_MAX_LENGTH: Final = 2000
_MAX_STEPS: Final = 32
#: Smallest ratio of two consecutive steps or mesh sizes.
_LEAST_RATIO: Final = 1.1
#: A remainder below this many units of the last place of J is rounding, not a remainder.
_ULPS: Final = 8
_RATIO_SPREAD: Final = 1e-6


# --- the adjoint identity ----------------------------------------------------------------------


def _dot(left: list[float], right: list[float]) -> Fraction:
    return sum((Fraction(a) * Fraction(b) for a, b in zip(left, right, strict=True)), Fraction(0))


def judge_adjoint(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    cases = rows(study, "cases", {"u", "forward", "v", "adjoint"})
    if len(cases) > _MAX_CASES:
        raise Invalid(f"cases must be at most {_MAX_CASES}")
    worst, broken = 0.0, []
    for index, case in enumerate(cases):
        u, forward, v, adjoint = (
            numbers(case[name], f"cases[{index}].{name}", most=_MAX_LENGTH)
            for name in ("u", "forward", "v", "adjoint")
        )
        if len(u) != len(adjoint) or len(v) != len(forward):
            raise Invalid(f"cases[{index}]: u and adjoint, and v and forward, have the same length")
        scale = max(
            math.hypot(*v) * math.hypot(*forward),
            math.hypot(*adjoint) * math.hypot(*u),
        )
        if scale == 0.0:
            raise Invalid(f"cases[{index}]: every product is zero, so the case shows nothing")
        off = float(abs(_dot(v, forward) - _dot(adjoint, u))) / scale
        worst = max(worst, off)
        if off > tolerance:
            broken.append(index)
    reasons = []
    if broken:
        reasons.append(
            f"v.(L u) and (L^T v).u differ in {len(broken)} of {len(cases)} cases (largest "
            f"relative difference {worst:.4g}, tolerance {tolerance:g})"
        )
    return reasons, {"cases": len(cases), "max_mismatch": worst, "tolerance": tolerance}


# --- the Taylor test ----------------------------------------------------------------------------


def judge_taylor(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    value = number(study.get("value"), "value")
    derivative = number(study.get("derivative"), "derivative")
    if derivative == 0.0:
        raise Invalid("choose a direction along which the derivative is not zero")
    given = study.get("second_derivative")
    second = None if given is None else number(given, "second_derivative")
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    allowed = number(study.get("max_derivative_error"), "max_derivative_error", positive=True)
    order = 2 if second is None else 3
    if tolerance >= 1.0:
        raise Invalid("tolerance must be below 1, or a wrong derivative would pass")
    steps = rows(study, "steps", {"epsilon", "value"}, minimum=3)
    if len(steps) > _MAX_STEPS:
        raise Invalid(f"steps must be at most {_MAX_STEPS}")
    pairs = sorted(
        (
            (
                number(s["epsilon"], f"steps[{i}].epsilon", positive=True),
                number(s["value"], f"steps[{i}].value"),
            )
            for i, s in enumerate(steps)
        ),
        reverse=True,
    )
    for (big, _), (small, _) in itertools.pairwise(pairs):
        if big / small < _LEAST_RATIO:
            raise Invalid(f"consecutive epsilons must differ by a factor of {_LEAST_RATIO}")
    base, slope, curve = Fraction(value), Fraction(derivative), Fraction(second or 0.0)
    remainders = []
    for epsilon, moved in pairs:
        e = Fraction(epsilon)
        remainders.append(Fraction(moved) - base - e * slope - e * e * curve / 2)
    noise = [_ULPS * math.ulp(max(abs(value), abs(moved))) for _, moved in pairs]
    values: dict[str, Any] = {
        "order": order,
        "remainders": [float(abs(r)) for r in remainders],
        "rates": None,
        "derivative_error": None,
        "max_derivative_error": allowed,
        "tolerance": tolerance,
    }
    lost = [pairs[i][0] for i, r in enumerate(remainders) if abs(r) <= noise[i]]
    if lost:
        return [
            f"the remainder at epsilon {lost[0]:g} is no larger than the rounding of J: use "
            "larger steps; along a direction in which J has no higher terms use an adjoint study"
        ], values
    rates = [
        math.log(float(abs(a / b))) / math.log(pairs[i][0] / pairs[i + 1][0])
        for i, (a, b) in enumerate(itertools.pairwise(remainders))
    ]
    e1, e2 = Fraction(pairs[-2][0]), Fraction(pairs[-1][0])
    q = e1 / e2
    error = (q**order * remainders[-1] - remainders[-2]) / (e1 * (q ** (order - 1) - 1))
    relative = float(abs(error / slope))
    values.update(rates=rates, derivative_error=relative)
    reasons = []
    off = [r for r in rates[-2:] if abs(r - order) > tolerance]
    if off:
        reasons.append(
            f"the remainder falls at the rates {rates[-2]:.4g}, {rates[-1]:.4g}, not both within "
            f"{tolerance:g} of {order}"
        )
    if relative > allowed:
        reasons.append(
            f"the derivative is off by about {relative:.4g} of itself, more than "
            f"max_derivative_error {allowed:g}"
        )
    return reasons, values


# --- a quantity of interest with an error estimate ---------------------------------------------


def judge_goal(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    tolerance = number(study.get("tolerance"), "tolerance", positive=True)
    order_tolerance = number(study.get("order_tolerance"), "order_tolerance", positive=True)
    bound = number(study.get("error_bound"), "error_bound", positive=True)
    if tolerance >= 1.0:
        raise Invalid("tolerance must be below 1, or an estimate of the wrong sign would pass")
    given = rows(study, "levels", {"h", "value", "estimate"}, minimum=3)
    if len(given) > _MAX_STEPS:
        raise Invalid(f"levels must be at most {_MAX_STEPS}")
    levels = sorted(
        (
            (
                number(row["h"], f"levels[{i}].h", positive=True),
                number(row["value"], f"levels[{i}].value"),
                number(row["estimate"], f"levels[{i}].estimate"),
            )
            for i, row in enumerate(given)
        ),
        reverse=True,
    )
    for (big, *_), (small, *_) in itertools.pairwise(levels):
        if big / small < _LEAST_RATIO:
            raise Invalid(f"consecutive mesh sizes must differ by a factor of {_LEAST_RATIO}")
    if any(estimate == 0.0 for *_, estimate in levels):
        raise Invalid("an estimate of zero says the value is exact: nothing can be compared")
    (h3, coarse, _), (h2, medium, second), (h1, fine, first) = levels[-3:]
    ratio = h2 / h1
    if abs(h3 / h2 - ratio) > _RATIO_SPREAD * ratio:
        raise Invalid("the refinement ratio of the three finest grids is not constant")
    reference = fine + first
    if reference == 0.0:
        raise Invalid("the corrected value is zero: a relative bound is undefined")
    indices = [(reference - value) / estimate for _, value, estimate in levels[:-1]]
    values: dict[str, Any] = {
        "reference": reference,
        "effectivity": indices,
        "value_order": None,
        "estimate_order": None,
        "relative_error": (1.0 + tolerance) * abs(first / reference),
        "tolerance": tolerance,
        "order_tolerance": order_tolerance,
        "error_bound": bound,
    }
    reasons = []
    off = [i for i in indices if abs(i - 1.0) > tolerance]
    if off:
        reasons.append(
            f"on {len(off)} of {len(indices)} coarser grids the estimate is not within "
            f"{tolerance:g} of the change to the corrected finest value (worst ratio "
            f"{max(off, key=lambda i: abs(i - 1.0)):.4g})"
        )
    change = (coarse - medium) * (medium - fine)
    if change <= 0.0 or abs(medium - fine) >= abs(coarse - medium):
        reasons.append("the values of the three finest grids do not converge monotonically")
    elif abs(first) >= abs(second) or first * second < 0.0:
        reasons.append("the estimate does not fall from the second finest to the finest grid")
    else:
        of_values = math.log((coarse - medium) / (medium - fine)) / math.log(ratio)
        of_estimates = math.log(second / first) / math.log(ratio)
        values.update(value_order=of_values, estimate_order=of_estimates)
        if abs(of_values - of_estimates) > order_tolerance:
            reasons.append(
                f"the values converge at order {of_values:.4g} and the estimates fall at order "
                f"{of_estimates:.4g}: more than {order_tolerance:g} apart, so part of the "
                "estimate does not vanish with the mesh"
            )
    if values["relative_error"] > bound:
        reasons.append(
            f"the error of the finest value is taken as {values['relative_error']:.4g} of it, "
            f"more than error_bound {bound:g}"
        )
    return reasons, values
