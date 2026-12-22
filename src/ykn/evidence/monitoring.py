"""Watching a model against measurements over time: the ``monitor`` study (ADR-0027).

A validation compares a model with measurements once. In use the instrument ages, the plant
changes and the inputs leave the range that was validated. A ``monitor`` study is the
sequence of residuals (prediction minus measurement) since a start date; it may be read
again after every new measurement, so its guarantees hold at every step and not at one
sample size fixed beforehand.

Fields::

    quantity       what is predicted
    steps          [{"time": "2026-12-01T06:00:00Z", "residual": 0.2, "at": {"mach": 0.8}}]
    sigma          scale of the residual's noise (the validation uncertainty, say)
    max_bias       largest systematic error the use tolerates
    false_alarm_run  fewest steps, on average, before a false alarm (at least 10)
    confidence     of the interval of the mean residual
    max_gap_days   longest time between two measurements
    valid_days     how long the last measurement keeps the study current
    domain         optional {"mach": [0.6, 0.9]}: the validated conditions; then every step
                   says ``at`` which condition it was made
    max_outside    optional share of steps that may lie outside it (default 0)
    noise          "sub_gaussian": given the past, the residual minus its mean has tails no
                   heavier than a normal variable of standard deviation ``sigma``

While the mean of every residual stays within ``max_bias`` the factors below have mean at
most one given the past, with ``z = residual / sigma`` and ``b = max_bias / sigma``:

- ``exp(l (+-z - b) - l^2 / 2)`` for ``l`` in :data:`SHIFTS`: a bias in either direction;
- ``sqrt(1 - s) exp(s max(|z| - b, 0)^2 / 2)`` for ``s`` in :data:`SPREADS`: noise wider than
  ``sigma``. (For a sub-Gaussian x and a standard normal g, ``E exp(s x^2 / 2) = E exp(sqrt(s)
  g x) <= E exp(s g^2 / 2) = 1 / sqrt(1 - s)``.)

Each gives a Shiryaev-Roberts e-detector ``M_n = L_n (M_{n-1} + 1)`` (Shin, Ramdas and
Rinaldo, arXiv:2203.03532, equation 13), and so does their average (proposition 2.3). An
alarm is raised when the average reaches ``false_alarm_run``; without a change the mean run
to an alarm is at least that long (theorem 2.4), and the chance of one within n steps is at
most ``n / false_alarm_run``.

The interval of the mean residual is the two-sided normal mixture of Howard, Ramdas,
McAuliffe and Sekhon (arXiv:1810.08240, equation 14): with probability ``confidence`` it
holds the average conditional mean at every step at once. Its free parameter is fixed for
about 100 steps whatever the data: chosen from the data it would void the guarantee.

Verified: no alarm, the interval inside ``[-max_bias, max_bias]``, no gap longer than
``max_gap_days`` and no more than ``max_outside`` of the steps outside ``domain``. Steps
outside do not enter the statistics; whether a step is outside is known before its residual.
Without ``noise`` the verdict is ``conditional``.

Pure and standard-library only.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from ykn.evidence.studybase import ASSUMPTIONS, Invalid, fraction, number, rows, text

__all__ = ["SHIFTS", "SPREADS", "expires", "judge_monitor", "read_time", "watch"]

#: Shifts of the mean the detector is tuned to, in units of ``sigma`` beyond the bias.
SHIFTS: Final = (0.25, 0.5, 1.0, 2.0)
#: Tuning of the two factors that see wider noise (best at variances of 2 and 4 times).
SPREADS: Final = (0.5, 0.75)
#: The number of steps the interval is tuned for.
_TUNED_STEPS: Final = 100
_LEAST_RUN: Final = 10
_LARGEST_EXPONENT: Final = 700.0


def read_time(value: object, name: str) -> datetime:
    """An ISO 8601 date or date and time; without a zone it is UTC."""
    if not isinstance(value, str):
        raise Invalid(f"{name} must be an ISO 8601 date or time")
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        raise Invalid(f"{name} is not an ISO 8601 date or time: {value!r}") from None
    return found.replace(tzinfo=UTC) if found.tzinfo is None else found.astimezone(UTC)


def _logs(z: float, bias: float) -> list[tuple[str, float]]:
    """The logarithm of each factor at one step, and what it would show."""
    out = [
        (name, shift * (sign * z - bias) - shift * shift / 2.0)
        for name, sign in (("a positive bias", 1.0), ("a negative bias", -1.0))
        for shift in SHIFTS
    ]
    beyond = max(abs(z) - bias, 0.0)
    out += [
        ("wider noise", 0.5 * math.log1p(-spread) + spread * beyond * beyond / 2.0)
        for spread in SPREADS
    ]
    return out


def watch(scaled: Sequence[float], bias: float, run: float) -> dict[str, Any] | None:
    """The first alarm over residuals in units of sigma, or ``None``.

    ``step`` is the index of the alarm, ``onset`` the index at which the change is estimated
    to have begun (the last reset of the cumulative sum of the factor that rose most) and
    ``shows`` what that factor looks for.
    """
    count = 2 * len(SHIFTS) + len(SPREADS)
    levels = [0.0] * count
    sums, starts = [0.0] * count, [0] * count
    for step, z in enumerate(scaled):
        logs = _logs(z, bias)
        for i, (_, log) in enumerate(logs):
            if sums[i] <= 0.0:
                sums[i], starts[i] = 0.0, step
            sums[i] += log
            grown = log + math.log1p(levels[i])
            levels[i] = math.inf if grown > _LARGEST_EXPONENT else math.exp(grown)
        if math.fsum(levels) >= run * count:
            top = max(range(count), key=lambda i: (levels[i], sums[i]))
            return {"step": step, "onset": starts[top], "shows": logs[top][0]}
    return None


def _half_width(steps: int, confidence: float) -> float:
    """Half the width of the interval of the mean after ``steps``, in units of sigma."""
    alpha = 1.0 - confidence
    twice = 2.0 * math.log(1.0 / alpha)
    rho = _TUNED_STEPS / (twice + math.log1p(twice))
    return math.sqrt((steps + rho) * (math.log((steps + rho) / rho) + twice)) / steps


def _outside(case: Mapping[str, Any], domain: Mapping[str, tuple[float, float]], at: str) -> bool:
    given = case.get("at")
    if not isinstance(given, Mapping) or not domain.keys() <= given.keys():
        raise Invalid(f"{at}.at must give {', '.join(sorted(domain))}: the study has a domain")
    return any(
        not low <= number(given[name], f"{at}.at.{name}") <= high
        for name, (low, high) in domain.items()
    )


def _domain(study: Mapping[str, Any]) -> dict[str, tuple[float, float]]:
    given = study.get("domain")
    if given is None:
        return {}
    if not isinstance(given, Mapping) or not 1 <= len(given) <= 32:
        raise Invalid("domain must name 1 to 32 conditions and their ranges")
    out = {}
    for name, limits in given.items():
        if not isinstance(name, str) or not isinstance(limits, list) or len(limits) != 2:
            raise Invalid(f"domain[{name!r}] must give a low and a high value")
        low, high = (number(v, f"domain[{name!r}]") for v in limits)
        if low > high:
            raise Invalid(f"domain[{name!r}] must have low <= high")
        out[name] = (low, high)
    return out


def expires(values: Mapping[str, Any]) -> datetime:
    """When the judged ``values`` of a ``monitor`` study stop being current."""
    return read_time(values["until"], "until")


def judge_monitor(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    quantity = text(study, "quantity")
    sigma = number(study.get("sigma"), "sigma", positive=True)
    max_bias = number(study.get("max_bias"), "max_bias", positive=True)
    run = number(study.get("false_alarm_run"), "false_alarm_run", positive=True)
    if run < _LEAST_RUN:
        raise Invalid(f"false_alarm_run must be at least {_LEAST_RUN} steps")
    confidence = fraction(study.get("confidence"), "confidence")
    gap_days = number(study.get("max_gap_days"), "max_gap_days", positive=True)
    valid_days = number(study.get("valid_days"), "valid_days", positive=True)
    domain = _domain(study)
    allowed = number(study.get("max_outside", 0), "max_outside")
    if not 0.0 <= allowed < 1.0:
        raise Invalid("max_outside must lie in [0, 1)")
    noise = study.get("noise")
    if noise is not None and noise != "sub_gaussian":
        raise Invalid("noise, when given, is 'sub_gaussian'")
    steps = rows(study, "steps", {"time", "residual"}, minimum=2)
    times = [read_time(s["time"], f"steps[{i}].time") for i, s in enumerate(steps)]
    if any(later <= earlier for earlier, later in itertools.pairwise(times)):
        raise Invalid("the times of the steps must increase")
    residuals = [number(s["residual"], f"steps[{i}].residual") for i, s in enumerate(steps)]
    out = [i for i, s in enumerate(steps) if domain and _outside(s, domain, f"steps[{i}]")]
    left = set(out)
    inside = [i for i in range(len(steps)) if i not in left]
    if not inside:
        raise Invalid("every step lies outside the domain: nothing was watched inside it")
    try:
        until = times[-1] + timedelta(days=valid_days)
    except OverflowError:
        raise Invalid("valid_days is too large") from None

    alarm = watch([residuals[i] / sigma for i in inside], max_bias / sigma, run)
    mean = math.fsum(residuals[i] for i in inside) / len(inside)
    half = sigma * _half_width(len(inside), confidence)
    gaps = [(later - earlier) / timedelta(days=1) for earlier, later in itertools.pairwise(times)]
    share = len(out) / len(steps)
    reasons = []
    if alarm is not None:
        first, begun = inside[alarm["step"]], inside[alarm["onset"]]
        reasons.append(
            f"{quantity}: alarm at step {first} ({times[first].isoformat()}) for "
            f"{alarm['shows']}, begun about step {begun}"
        )
        alarm = {**alarm, "step": first, "onset": begun, "time": times[first].isoformat()}
    if abs(mean) + half > max_bias:
        reasons.append(
            f"after {len(inside)} steps the mean residual lies in [{mean - half:.4g}, "
            f"{mean + half:.4g}], not shown to be within max_bias {max_bias:g}"
        )
    if max(gaps) > gap_days:
        reasons.append(
            f"no measurement for {max(gaps):.4g} days, longer than max_gap_days {gap_days:g}"
        )
    if share > allowed:
        reasons.append(
            f"{len(out)} of {len(steps)} steps lie outside the validated domain, more than "
            f"max_outside {allowed:g}"
        )
    values: dict[str, Any] = {
        "quantity": quantity,
        "steps": len(steps),
        "outside": len(out),
        "alarm": alarm,
        "false_alarm_probability": min(1.0, len(inside) / run),
        "false_alarm_run": run,
        "mean": mean,
        "interval": [mean - half, mean + half],
        "confidence": confidence,
        "max_bias": max_bias,
        "sigma": sigma,
        "longest_gap_days": max(gaps),
        "max_gap_days": gap_days,
        "from": times[0].isoformat(),
        "last": times[-1].isoformat(),
        "until": until.isoformat(),
    }
    if noise is None:
        values[ASSUMPTIONS] = [
            "the noise of the residuals is not stated to be sub-Gaussian with scale sigma: the "
            "alarm rate and the interval hold only then; state noise: 'sub_gaussian'"
        ]
    return reasons, values
