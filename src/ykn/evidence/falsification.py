"""Searching a box for a counterexample: the ``falsification`` study (ADR-0024).

A test at chosen points shows the claim at those points. A search asks for one input at
which it fails (Corso et al., arXiv:2005.02979, section 2.3) and measures each input by a
*margin*: negative where the property is broken, as the robustness of a specification is
(ibid., section 3.2).

The search has two phases with a budget fixed beforehand:

1. ``trials`` independent inputs drawn from the box. Without a failure among ``N`` of them
   the failure rate under this distribution is at most ``1 - (1 - confidence)^(1/N)``, the
   one-sided Clopper-Pearson bound. (Corso et al., section 3.4.1, give Hoeffding's bound,
   ``2 exp(-2 N p^2)`` for a rate ``p``; the binomial bound is exact and tighter.)
2. ``directed`` further inputs around the lowest margins found so far (a compass search in
   the unit cube, restarted from the next lowest random input when its step has shrunk).
   They look for a failure harder and say nothing about its rate.

The record holds margins, not inputs. :func:`candidates` is a deterministic function of the
box, the seed and the margins returned so far, so the audit asks it for every input again
and feeds it the recorded margins: an input can be neither dropped nor replaced by a kinder
one. A margin that is not a finite number is recorded as ``null`` and counts as a failure.

The bound holds only for a seed that was not picked after seeing results. Without ``seed``
the study derives it from its own definition (:func:`derived_seed`), which leaves nothing to
pick; a seed chosen by the test makes the verdict ``conditional``.

A search is not coverage: it says how rarely the property may fail, not that it holds in
the box. The rate is over the box as sampled, not over the inputs the method meets in use.

Fields: ``statement``, ``box`` (name to ``[low, high]``, ``{"log": [low, high]}`` or
``{"integer": [low, high]}``), ``trials``, ``directed``, ``max_failure_rate``,
``confidence``, ``margins``, and ``seed`` when the test chose one.

Pure and standard-library only.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Generator, Mapping
from dataclasses import dataclass
from typing import Any, Final

from ykn.evidence.studybase import (
    ASSUMPTIONS,
    MAX_TRIALS,
    Invalid,
    binomial_upper,
    count,
    fraction,
    number,
    text,
)

__all__ = ["Axis", "Search", "candidates", "judge_falsification", "read_search"]

Point = dict[str, float | int]

_MAX_AXES: Final = 32
#: Counterexamples listed in the values, worst first.
_LISTED: Final = 5
#: The first step of the compass search and the step at which it gives up, in the unit cube.
_FIRST_STEP: Final = 0.25
_LAST_STEP: Final = 2.0**-40
_LARGEST_SEED: Final = 2**63 - 1
_LARGEST_INTEGER: Final = 2**53


@dataclass(frozen=True)
class Axis:
    """One dimension of the box and how it is sampled."""

    name: str
    form: str  # "uniform", "log" or "integer"
    low: float
    high: float

    def at(self, u: float) -> float | int:
        """The value at ``u`` in ``[0, 1]`` of the axis."""
        if self.form == "integer":
            low, high = int(self.low), int(self.high)
            return min(low + int(u * (high - low + 1)), high)
        if self.form == "log":
            low_log = math.log(self.low)
            value = math.exp(low_log + (math.log(self.high) - low_log) * u)
        else:
            value = self.low + (self.high - self.low) * u
        return min(max(value, self.low), self.high)


@dataclass(frozen=True)
class Search:
    """What a study says it will do, read and checked."""

    statement: str
    box: tuple[Axis, ...]
    trials: int
    directed: int
    max_failure_rate: float
    confidence: float
    seed: int
    seed_chosen: bool


def _axes(box: object) -> tuple[Axis, ...]:
    """The axes of a ``box``, in name order. Raises :class:`Invalid` for a malformed one."""
    if not isinstance(box, Mapping) or not 1 <= len(box) <= _MAX_AXES:
        raise Invalid(f"box must name 1 to {_MAX_AXES} dimensions and their ranges")
    out = []
    for name in sorted(box, key=str):
        given = box[name]
        form = "uniform"
        if not isinstance(name, str) or not name.isidentifier():
            raise Invalid(f"box dimension {name!r} must be a plain name")
        if isinstance(given, Mapping):
            if len(given) != 1 or next(iter(given)) not in ("log", "integer"):
                raise Invalid(f"box[{name!r}] is [low, high], {{'log': ..}} or {{'integer': ..}}")
            form, given = next(iter(given.items()))
        if not isinstance(given, list | tuple) or len(given) != 2:
            raise Invalid(f"box[{name!r}] must give a low and a high value")
        low, high = (number(v, f"box[{name!r}]") for v in given)
        if low >= high:
            raise Invalid(f"box[{name!r}] must have low < high")
        if form == "log" and low <= 0.0:
            raise Invalid(f"box[{name!r}]: a logarithmic range is positive")
        if form == "integer" and (
            low != int(low) or high != int(high) or max(abs(low), abs(high)) > _LARGEST_INTEGER
        ):
            raise Invalid(f"box[{name!r}]: an integer range has integer ends below 2^53")
        out.append(Axis(name, form, low, high))
    return tuple(out)


def candidates(
    box: tuple[Axis, ...], seed: int, trials: int, directed: int
) -> Generator[Point, float | None, None]:
    """The inputs of one search; send the margin of each to get the next.

    The sequence depends only on the arguments and the margins sent. It ends after ``trials
    + directed`` inputs, or sooner when a box of integers has no further input to try.
    """

    def value(u: tuple[float, ...]) -> tuple[float | int, ...]:
        return tuple(axis.at(c) for axis, c in zip(box, u, strict=True))

    def point(values: tuple[float | int, ...]) -> Point:
        return {axis.name: v for axis, v in zip(box, values, strict=True)}

    def rank(margin: float | None) -> float:
        return float("-inf") if margin is None else margin

    rng = random.Random(seed)
    starts = []
    tried = set()
    for index in range(trials):
        u = tuple(rng.random() for _ in box)
        values = value(u)
        margin = yield point(values)
        starts.append((rank(margin), index, u))
        tried.add(values)
    starts.sort()
    left = directed
    for lowest, _, center in starts:
        step = _FIRST_STEP
        while step >= _LAST_STEP and left:
            moved = False
            for i in range(len(box)):
                for sign in (1.0, -1.0):
                    shifted = min(max(center[i] + sign * step, 0.0), 1.0)
                    u = (*center[:i], shifted, *center[i + 1 :])
                    values = value(u)
                    if values in tried:
                        continue
                    if not left:
                        return
                    left -= 1
                    tried.add(values)
                    margin = rank((yield point(values)))
                    if margin < lowest:
                        lowest, center, moved = margin, u, True
                        break
            if not moved:
                step /= 2.0
        if not left:
            return


def _derived_seed(statement: str, box: tuple[Axis, ...], trials: int, directed: int) -> int:
    """The seed of a study that names none: a digest of what it says it will do.

    It covers the statement, the box and the budget, so that none of them can be kept while
    another seed is tried.
    """
    ranges = [[a.name, a.form, repr(a.low), repr(a.high)] for a in box]
    plan = json.dumps([statement, ranges, trials, directed], separators=(",", ":"))
    digest = hashlib.sha256(b"ykn-falsification/1\n" + plan.encode("ascii")).digest()
    return int.from_bytes(digest[:8], "big") >> 1


def read_search(study: Mapping[str, Any]) -> Search:
    """The search a study defines, without its margins. Raises :class:`Invalid`."""
    statement = text(study, "statement")
    box = _axes(study.get("box"))
    trials = count(study.get("trials"), "trials", least=1)
    directed = count(study.get("directed", 0), "directed", least=0)
    if max(trials, directed) > MAX_TRIALS:
        raise Invalid(f"trials and directed are at most {MAX_TRIALS} each")
    chosen = study.get("seed")
    if chosen is not None and count(chosen, "seed", least=0) > _LARGEST_SEED:
        raise Invalid("seed must be below 2^63")
    return Search(
        statement=statement,
        box=box,
        trials=trials,
        directed=directed,
        max_failure_rate=fraction(study.get("max_failure_rate"), "max_failure_rate"),
        confidence=fraction(study.get("confidence"), "confidence"),
        seed=_derived_seed(statement, box, trials, directed) if chosen is None else chosen,
        seed_chosen=chosen is not None,
    )


def _shown(margin: float) -> float | None:
    """A margin for the report; the rank of a missing one is minus infinity."""
    return None if margin == float("-inf") else margin


def _place(point: Mapping[str, float | int]) -> str:
    return ", ".join(f"{name}={value!r}" for name, value in point.items())


def judge_falsification(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    search = read_search(study)
    trials, bound, confidence = search.trials, search.max_failure_rate, search.confidence
    most = trials + search.directed
    given = study.get("margins")
    if not isinstance(given, list) or not 1 <= len(given) <= most:
        raise Invalid(f"margins must be a list of 1 to {most} numbers or null")
    margins = [None if m is None else number(m, f"margins[{i}]") for i, m in enumerate(given)]

    replay = candidates(search.box, search.seed, trials, search.directed)
    points = [next(replay)]
    for margin in margins:
        try:
            points.append(replay.send(margin))
        except StopIteration:
            break
    if len(points) != len(margins):  # the search ends at the last margin, not before or after
        raise Invalid(
            f"the search defined by this study does not end after {len(margins)} evaluations: "
            "a margin is missing or added"
        )
    rows = [
        (float("-inf") if m is None else m, i, p)
        for i, (m, p) in enumerate(zip(margins, points, strict=True))
    ]
    broken = sorted((row for row in rows if row[0] < 0.0), key=lambda row: row[:2])
    at_random = sum(i < trials for _, i, _ in broken)
    upper = binomial_upper(at_random, trials, confidence)
    lowest, where, nearest = min(rows, key=lambda row: row[:2])
    reasons = []
    if broken:
        worst, _, place = broken[0]
        shown = "no finite margin" if worst == float("-inf") else f"margin {worst:.4g}"
        reasons.append(
            f"counterexample to {search.statement!r}: {_place(place)} ({shown}); {at_random} of "
            f"{trials} random and {len(broken) - at_random} of {len(margins) - trials} "
            "directed inputs fail"
        )
    elif upper > bound:
        reasons.append(
            f"{trials} random inputs without a failure bound the failure rate by {upper:.4g} at "
            f"confidence {confidence:g}, not by max_failure_rate {bound:g}"
        )
    assumed = []
    if search.seed_chosen:
        assumed.append(
            f"the test chose the seed ({search.seed}): the bound on the failure rate holds only "
            "if it was fixed before any result was seen; leave seed out to have it derived from "
            "the study"
        )
    values: dict[str, Any] = {
        "statement": search.statement,
        "box": {a.name: {a.form: [a.low, a.high]} for a in search.box},
        "seed": search.seed,
        "trials": trials,
        "directed": len(margins) - trials,
        "failures": at_random,
        "failure_rate_upper": upper,
        "max_failure_rate": bound,
        "confidence": confidence,
        "min_margin": _shown(lowest),
        "at": nearest,
        "found_by": "random" if where < trials else "directed",
        "counterexamples": [{"point": p, "margin": _shown(m)} for m, _, p in broken[:_LISTED]],
    }
    if assumed:
        values[ASSUMPTIONS] = assumed
    return reasons, values
