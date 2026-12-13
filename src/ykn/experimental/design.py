"""Experiment planning by expected information gain per cost (external review P4).

Experimental: no stability promise. The model is deliberately small and every
number in it is the user's:

* a **hypothesis** is binary (true or false) with a prior probability of being
  true; hypotheses are independent a priori;
* an **experiment** has a positive cost (one unit for the whole document, such
  as CPU hours) and observes one binary outcome (``pass`` or ``fail``) per
  hypothesis it tests, given by ``P(pass | true)`` and ``P(pass | false)``;
  outcomes are independent given the hypotheses, and an experiment tests a
  hypothesis at most once.

The value of a set of experiments is the mutual information, in bits, between
the hypotheses and all their outcomes. Under the assumptions above it is the
sum over hypotheses of ``I(H; outcomes of the tests of H)``, computed exactly by
enumerating outcome vectors (at most :data:`MAX_TESTS_PER_HYPOTHESIS` tests per
hypothesis). Repeating a test of the same hypothesis adds less than its first
run, so gains are computed jointly and never summed per experiment.

The plan is greedy: it repeatedly adds the experiment with the largest
marginal gain per cost that still fits the budget, and stops when no
remaining experiment adds more than :data:`MIN_GAIN_BITS`. Greedy selection is
not claimed to be optimal. An experiment whose gain is below
:data:`MIN_GAIN_BITS` on its own (a settled prior, or a test that cannot tell
true from false) or that is marked ``done`` is listed as redundant.

What the model does not do: it does not estimate the priors or the error
rates, it does not model correlated hypotheses or a sensitivity analysis, and
an information gain is not evidence for any claim. ``claims`` on a hypothesis
are carried through to the output so that a plan can be read against
``ykn evidence audit``.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

__all__ = [
    "DESIGN_SCHEMA_VERSION",
    "MAX_TESTS_PER_HYPOTHESIS",
    "MIN_GAIN_BITS",
    "Design",
    "design_problems",
    "mutual_information",
    "parse_design",
    "plan_experiments",
    "sensitivity",
]

DESIGN_SCHEMA_VERSION: Final = "1"
MAX_HYPOTHESES: Final = 64
MAX_EXPERIMENTS: Final = 256
MAX_TESTS_PER_HYPOTHESIS: Final = 12
#: Gains at or below this many bits count as no information.
MIN_GAIN_BITS: Final = 1e-9

_ID: Final = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,79}$")


@dataclass(frozen=True, slots=True)
class Test:
    hypothesis: str
    p_pass_if_true: float
    p_pass_if_false: float


@dataclass(frozen=True, slots=True)
class Experiment:
    experiment_id: str
    cost: float
    tests: tuple[Test, ...]
    done: bool


@dataclass(frozen=True, slots=True)
class Design:
    unit: str
    budget: float | None
    priors: Mapping[str, float]
    claims: Mapping[str, tuple[str, ...]]
    experiments: tuple[Experiment, ...]


def _probability(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and 0.0 <= value <= 1.0
    )


def _positive(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def design_problems(document: object) -> list[str]:
    """Every way a design document fails its format; empty when it is valid."""
    if not isinstance(document, Mapping):
        return ["$: must be an object"]
    out: list[str] = []
    allowed = {"schema_version", "unit", "budget", "hypotheses", "experiments"}
    if not set(document) <= allowed or not {"schema_version", "hypotheses", "experiments"} <= set(
        document
    ):
        out.append(f"$: fields are {sorted(allowed)}; unit and budget are optional")
    if document.get("schema_version") != DESIGN_SCHEMA_VERSION:
        out.append(f"$.schema_version: must be {DESIGN_SCHEMA_VERSION!r}")
    unit = document.get("unit", "cost")
    if not isinstance(unit, str) or not 0 < len(unit) <= 40:
        out.append("$.unit: a string of 1 to 40 characters")
    if (
        "budget" in document
        and document["budget"] is not None
        and not _positive(document["budget"])
    ):
        out.append("$.budget: a positive number or null")
    hypotheses = document.get("hypotheses")
    known: set[str] = set()
    if not isinstance(hypotheses, list) or not 0 < len(hypotheses) <= MAX_HYPOTHESES:
        out.append(f"$.hypotheses: a list of 1 to {MAX_HYPOTHESES} hypotheses")
        hypotheses = []
    for i, item in enumerate(hypotheses):
        path = f"$.hypotheses[{i}]"
        if not isinstance(item, Mapping) or not {"id", "prior"} <= set(item) <= {
            "id",
            "prior",
            "claims",
            "statement",
        }:
            out.append(f"{path}: id and prior, optional statement and claims")
            continue
        hid = item["id"]
        if not isinstance(hid, str) or not _ID.fullmatch(hid):
            out.append(f"{path}.id: letters, digits and _.:- (at most 80)")
        elif hid in known:
            out.append(f"{path}.id: duplicate {hid!r}")
        else:
            known.add(hid)
        if not _probability(item["prior"]):
            out.append(f"{path}.prior: a number in [0, 1]")
        claims = item.get("claims", [])
        if (
            not isinstance(claims, list)
            or len(claims) > 32
            or not all(isinstance(c, str) and 0 < len(c) <= 200 for c in claims)
        ):
            out.append(f"{path}.claims: at most 32 claim ids")
        statement = item.get("statement", "")
        if not isinstance(statement, str) or len(statement) > 500:
            out.append(f"{path}.statement: a string of at most 500 characters")
    experiments = document.get("experiments")
    if not isinstance(experiments, list) or not 0 < len(experiments) <= MAX_EXPERIMENTS:
        out.append(f"$.experiments: a list of 1 to {MAX_EXPERIMENTS} experiments")
        experiments = []
    seen: set[str] = set()
    per_hypothesis: dict[str, int] = {}
    for i, item in enumerate(experiments):
        path = f"$.experiments[{i}]"
        if not isinstance(item, Mapping) or not {"id", "cost", "tests"} <= set(item) <= {
            "id",
            "cost",
            "tests",
            "done",
            "description",
        }:
            out.append(f"{path}: id, cost and tests, optional done and description")
            continue
        eid = item["id"]
        if not isinstance(eid, str) or not _ID.fullmatch(eid):
            out.append(f"{path}.id: letters, digits and _.:- (at most 80)")
        elif eid in seen:
            out.append(f"{path}.id: duplicate {eid!r}")
        else:
            seen.add(eid)
        if not _positive(item["cost"]):
            out.append(f"{path}.cost: a positive number")
        if not isinstance(item.get("done", False), bool):
            out.append(f"{path}.done: a boolean")
        tests = item["tests"]
        if not isinstance(tests, list) or not 0 < len(tests) <= MAX_HYPOTHESES:
            out.append(f"{path}.tests: a list of 1 to {MAX_HYPOTHESES} tests")
            continue
        mine: set[str] = set()
        for j, test in enumerate(tests):
            where = f"{path}.tests[{j}]"
            fields = {"hypothesis", "p_pass_if_true", "p_pass_if_false"}
            if not isinstance(test, Mapping) or set(test) != fields:
                out.append(f"{where}: exactly {sorted(fields)}")
                continue
            hid = test["hypothesis"]
            if hid not in known:
                out.append(f"{where}.hypothesis: no hypothesis {hid!r}")
            elif hid in mine:
                out.append(f"{where}.hypothesis: {hid!r} is tested twice by one experiment")
            else:
                mine.add(hid)
                per_hypothesis[hid] = per_hypothesis.get(hid, 0) + 1
            for name in ("p_pass_if_true", "p_pass_if_false"):
                if not _probability(test[name]):
                    out.append(f"{where}.{name}: a number in [0, 1]")
    for hid, count in sorted(per_hypothesis.items()):
        if count > MAX_TESTS_PER_HYPOTHESIS:
            out.append(
                f"$: hypothesis {hid!r} has {count} tests; at most {MAX_TESTS_PER_HYPOTHESIS}"
            )
    return out


def parse_design(document: object) -> Design:
    """A checked :class:`Design`; raises ``ValueError`` with every problem."""
    problems = design_problems(document)
    if problems:
        raise ValueError("; ".join(problems)[:4000])
    if not isinstance(document, Mapping):  # pragma: no cover - design_problems refuses it
        raise TypeError("a design is a JSON object")
    budget = document.get("budget")
    return Design(
        unit=document.get("unit", "cost"),
        budget=None if budget is None else float(budget),
        priors={h["id"]: float(h["prior"]) for h in document["hypotheses"]},
        claims={h["id"]: tuple(h.get("claims", [])) for h in document["hypotheses"]},
        experiments=tuple(
            Experiment(
                experiment_id=e["id"],
                cost=float(e["cost"]),
                tests=tuple(
                    Test(t["hypothesis"], float(t["p_pass_if_true"]), float(t["p_pass_if_false"]))
                    for t in e["tests"]
                ),
                done=bool(e.get("done", False)),
            )
            for e in document["experiments"]
        ),
    )


def _xlogy(x: float, y: float) -> float:
    return 0.0 if x == 0.0 else x * math.log2(y)


def mutual_information(prior: float, tests: Sequence[tuple[float, float]]) -> float:
    """``I(H; O_1, ..., O_k)`` in bits for a binary ``H`` and conditionally independent tests.

    Each test is ``(P(pass | true), P(pass | false))``. Exact: the sum runs over
    all ``2**k`` outcome vectors.
    """
    if len(tests) > MAX_TESTS_PER_HYPOTHESIS:
        raise ValueError(f"at most {MAX_TESTS_PER_HYPOTHESIS} tests")
    total = 0.0
    for outcome in itertools.product((True, False), repeat=len(tests)):
        p_true = p_false = 1.0
        for passed, (a, b) in zip(outcome, tests, strict=True):
            p_true *= a if passed else 1.0 - a
            p_false *= b if passed else 1.0 - b
        marginal = prior * p_true + (1.0 - prior) * p_false
        if marginal == 0.0:
            continue
        if p_true:
            total += prior * _xlogy(p_true, p_true / marginal)
        if p_false:
            total += (1.0 - prior) * _xlogy(p_false, p_false / marginal)
    return max(total, 0.0)


def _value(design: Design, chosen: Sequence[Experiment]) -> float:
    grouped: dict[str, list[tuple[float, float]]] = {}
    for experiment in chosen:
        for test in experiment.tests:
            grouped.setdefault(test.hypothesis, []).append(
                (test.p_pass_if_true, test.p_pass_if_false)
            )
    return sum(mutual_information(design.priors[h], t) for h, t in grouped.items())


def _bits(value: float) -> float:
    return round(value, 9)


def plan_experiments(design: Design, budget: float | None = None) -> dict[str, Any]:
    """Rank the experiments and choose a greedy plan within the budget."""
    limit = design.budget if budget is None else budget
    open_ = [e for e in design.experiments if not e.done]
    alone = {e.experiment_id: _value(design, [e]) for e in design.experiments}
    redundant = [
        {
            "experiment_id": e.experiment_id,
            "reason": "done" if e.done else "no information on its own",
        }
        for e in design.experiments
        if e.done or alone[e.experiment_id] <= MIN_GAIN_BITS
    ]
    useful = [e for e in open_ if alone[e.experiment_id] > MIN_GAIN_BITS]
    ordered = sorted(
        useful, key=lambda e: (-alone[e.experiment_id] / e.cost, e.cost, e.experiment_id)
    )
    ranking: list[dict[str, Any]] = [
        {
            "experiment_id": e.experiment_id,
            "gain_bits": _bits(alone[e.experiment_id]),
            "cost": e.cost,
            "gain_per_cost": _bits(alone[e.experiment_id] / e.cost),
            "hypotheses": [t.hypothesis for t in e.tests],
            "claims": sorted({c for t in e.tests for c in design.claims[t.hypothesis]}),
        }
        for e in ordered
    ]
    chosen: list[Experiment] = []
    steps: list[dict[str, Any]] = []
    spent = 0.0
    value = 0.0
    remaining = list(useful)
    while remaining:
        best: tuple[float, float, str] | None = None
        pick: Experiment | None = None
        for e in remaining:
            if limit is not None and spent + e.cost > limit:
                continue
            gain = _value(design, [*chosen, e]) - value
            if gain <= MIN_GAIN_BITS:
                continue
            key = (-gain / e.cost, e.cost, e.experiment_id)
            if best is None or key < best:
                best, pick = key, e
        if pick is None:
            break
        gain = _value(design, [*chosen, pick]) - value
        chosen.append(pick)
        remaining.remove(pick)
        spent += pick.cost
        value += gain
        steps.append(
            {
                "experiment_id": pick.experiment_id,
                "marginal_gain_bits": _bits(gain),
                "cost": pick.cost,
                "cumulative_cost": spent,
                "cumulative_gain_bits": _bits(value),
            }
        )
    prior_entropy = sum(-_xlogy(p, p) - _xlogy(1.0 - p, 1.0 - p) for p in design.priors.values())
    return {
        "unit": design.unit,
        "budget": limit,
        "prior_entropy_bits": _bits(prior_entropy),
        "ranking": ranking,
        "plan": steps,
        "plan_cost": spent,
        "plan_gain_bits": _bits(value),
        "left_out": sorted(e.experiment_id for e in remaining),
        "redundant": redundant,
        "method": "exact mutual information per hypothesis; greedy gain per cost; "
        "not claimed optimal",
        "note": "priors and error rates are the user's numbers; an information gain is not "
        "evidence",
    }


#: Most single-parameter changes :func:`sensitivity` tries (priors first, then
#: the error rates of the experiments the plan or the top of the ranking uses).
MAX_SENSITIVITY_PARAMETERS: Final = 64

#: Most two-parameter changes :func:`sensitivity` tries.
MAX_SENSITIVITY_PAIRS: Final = 512

_Edit = tuple[str, str, Callable[[Design], Design]]


def _clipped(base: float, delta: float) -> list[tuple[str, float]]:
    out = []
    for sign, value in (("-", base - delta), ("+", base + delta)):
        clipped = min(1.0, max(0.0, value))
        if clipped != base:
            out.append((sign, clipped))
    return out


def _set_prior(hid: str, value: float) -> Callable[[Design], Design]:
    def apply(design: Design) -> Design:
        return replace(design, priors={**design.priors, hid: value})

    return apply


def _set_rate(index: int, j: int, field: str, value: float) -> Callable[[Design], Design]:
    def apply(design: Design) -> Design:
        experiment = design.experiments[index]
        tests = list(experiment.tests)
        old = tests[j]
        tests[j] = (
            replace(old, p_pass_if_true=value)
            if field == "p_pass_if_true"
            else replace(old, p_pass_if_false=value)
        )
        experiments = list(design.experiments)
        experiments[index] = replace(experiment, tests=tuple(tests))
        return replace(design, experiments=tuple(experiments))

    return apply


def _edits(design: Design, watched: Sequence[str], delta: float) -> list[_Edit]:
    out: list[_Edit] = []
    for hid, prior in design.priors.items():
        out += [(f"prior {hid}", s, _set_prior(hid, v)) for s, v in _clipped(prior, delta)]
    for index, experiment in enumerate(design.experiments):
        if experiment.experiment_id not in watched:
            continue
        for j, test in enumerate(experiment.tests):
            for field in ("p_pass_if_true", "p_pass_if_false"):
                name = f"{field} {experiment.experiment_id}/{test.hypothesis}"
                out += [
                    (name, s, _set_rate(index, j, field, v))
                    for s, v in _clipped(getattr(test, field), delta)
                ]
    return out


def sensitivity(design: Design, budget: float | None = None, delta: float = 0.1) -> dict[str, Any]:
    """Does the plan change when priors or error rates move by ``delta``?

    Every parameter is moved alone, both directions, clipped to ``[0, 1]``;
    then every pair of two different parameters is moved together (all four
    sign combinations). A change is reported when the chosen set of
    experiments or its first step differs from the unperturbed plan. A pair is
    listed under ``joint_changes`` only when neither of its two moves changes
    the plan alone, so the list shows interactions, not repeats. Priors come
    first, then the error rates of the experiments in the plan and in the top
    five of the ranking; at most :data:`MAX_SENSITIVITY_PARAMETERS` single and
    :data:`MAX_SENSITIVITY_PAIRS` paired changes are tried, and ``truncated``
    says when the limit cut the search. Three or more parameters moved at once
    are not explored. The plan's total gain over every change tried is given
    as a range.
    """
    if not 0.0 < delta <= 0.5:
        raise ValueError("delta must be in (0, 0.5]")
    base = plan_experiments(design, budget)
    chosen = [s["experiment_id"] for s in base["plan"]]
    watched = list(dict.fromkeys([*chosen, *(r["experiment_id"] for r in base["ranking"][:5])]))
    edits = _edits(design, watched, delta)
    singles = edits[:MAX_SENSITIVITY_PARAMETERS]
    gains = [float(base["plan_gain_bits"])]

    def run(variant: Design) -> list[str] | None:
        plan = plan_experiments(variant, budget)
        gains.append(float(plan["plan_gain_bits"]))
        steps = [s["experiment_id"] for s in plan["plan"]]
        return steps if set(steps) != set(chosen) or steps[:1] != chosen[:1] else None

    changes: list[dict[str, Any]] = []
    moved: set[tuple[str, str]] = set()
    for name, sign, apply in singles:
        steps = run(apply(design))
        if steps is not None:
            moved.add((name, sign))
            changes.append(
                {"parameter": name, "direction": sign, "first": steps[:1], "plan": steps}
            )
    pairs = [(a, b) for i, a in enumerate(singles) for b in singles[i + 1 :] if a[0] != b[0]]
    joint: list[dict[str, Any]] = []
    for a, b in pairs[:MAX_SENSITIVITY_PAIRS]:
        if (a[0], a[1]) in moved or (b[0], b[1]) in moved:
            continue
        steps = run(b[2](a[2](design)))
        if steps is not None:
            joint.append(
                {
                    "parameters": [[a[0], a[1]], [b[0], b[1]]],
                    "first": steps[:1],
                    "plan": steps,
                }
            )
    return {
        "delta": delta,
        "parameters_checked": len(singles),
        "pairs_checked": min(len(pairs), MAX_SENSITIVITY_PAIRS),
        "truncated": len(edits) > MAX_SENSITIVITY_PARAMETERS or len(pairs) > MAX_SENSITIVITY_PAIRS,
        "stable": not changes and not joint,
        "changes": changes,
        "joint_changes": joint,
        "plan_gain_bits_range": [_bits(min(gains)), _bits(max(gains))],
        "note": "one and two parameters at a time; three or more together are not explored",
    }
