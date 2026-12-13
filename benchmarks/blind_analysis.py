"""Analysis of a paired, repeated, blind agent study (research/05_blind_experiment_protocol.md).

``uncertis_metrics.paired`` compares one run per question and arm. A model answers the same
question differently from run to run, so one run cannot separate the arms' difference from
that run-to-run noise. This module takes ``k`` repeats per question and arm and

* averages each question's repeats first, so a question counts once whatever ``k`` is;
* bootstraps over questions (a cluster bootstrap), keeping each question's repeats together;
* reports how often a question's grade flips between repeats of the same arm;
* computes, before any run, how many questions a paired comparison needs (``questions_needed``).

It reads grades and counters only. It never opens answers or keys (SSS-AGT-004).
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import NormalDist, mean
from typing import Any

Doc = dict[str, Any]
BOOT = 10_000
SEED = 20261214


def questions_needed(
    discordant: float, difference: float, *, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Questions for a two-sided paired test of two proportions, normal approximation.

    n = (z_a * sqrt(p_d) + z_b * sqrt(p_d - d^2))^2 / d^2, with p_d the discordant share and
    d the difference.

    ``discordant`` is the expected share of questions on which the arms disagree,
    ``difference`` the share-point difference to detect. The value is planning arithmetic for
    one answer per question; repeats lower the noise inside a question, not this count.
    """
    if not 0 < difference < discordant <= 1:
        raise ValueError("need 0 < difference < discordant <= 1")
    z = NormalDist()
    za, zb = z.inv_cdf(1 - alpha / 2), z.inv_cdf(power)
    root = za * math.sqrt(discordant) + zb * math.sqrt(discordant - difference**2)
    return math.ceil(root**2 / difference**2)


def _grades(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for row in rows:
        if row["arm"] != arm:
            continue
        grade = row["correct"]
        if type(grade) is not int or grade not in (0, 1):
            raise ValueError(f"nonbinary grade for {row['question']}")
        found.setdefault(str(row["question"]), []).append(grade)
    return found


def analyse(rows: Sequence[Mapping[str, Any]], arms: tuple[str, str], *, repeats: int) -> Doc:
    """Paired, repeat-aware comparison of ``arms[1]`` against ``arms[0]``.

    ``rows`` holds one entry per answer: ``question``, ``arm``, ``correct`` (0 or 1). Every
    question must have exactly ``repeats`` grades in each arm; a missing run is an error, not
    a zero.
    """
    base, other = (_grades(rows, a) for a in arms)
    if set(base) != set(other) or not base:
        raise ValueError("the arms must answer the same questions")
    for grades in (base, other):
        bad = sorted(q for q, g in grades.items() if len(g) != repeats)
        if bad:
            raise ValueError(f"{len(bad)} question(s) without {repeats} repeats, e.g. {bad[0]}")
    questions = sorted(base)
    rate = {q: (mean(base[q]), mean(other[q])) for q in questions}
    delta = [rate[q][1] - rate[q][0] for q in questions]
    rng = random.Random(SEED)
    draws = sorted(
        mean(delta[i] for i in rng.choices(range(len(delta)), k=len(delta))) for _ in range(BOOT)
    )

    def flips(grades: Mapping[str, list[int]]) -> float:
        return mean(1.0 if 0 < sum(g) < len(g) else 0.0 for g in grades.values())

    majority = (
        [(round(mean(base[q]) + 1e-9), round(mean(other[q]) + 1e-9)) for q in questions]
        if repeats % 2
        else None
    )
    result: Doc = {
        "questions": len(questions),
        "repeats": repeats,
        "correct_rate": {
            arms[0]: mean(r[0] for r in rate.values()),
            arms[1]: mean(r[1] for r in rate.values()),
        },
        "mean_difference": mean(delta),
        "difference_ci95": [draws[BOOT // 40], draws[-1 - BOOT // 40]],
        "questions_better": sum(d > 0 for d in delta),
        "questions_worse": sum(d < 0 for d in delta),
        "flip_rate": {arms[0]: flips(base), arms[1]: flips(other)},
    }
    if majority is not None:
        left = sum(a > b for a, b in majority)
        right = sum(b > a for a, b in majority)
        m = left + right
        p = min(1.0, 2 * sum(math.comb(m, i) for i in range(min(left, right) + 1)) / 2**m)
        result["majority_vote"] = {
            f"{arms[0]}_only": left,
            f"{arms[1]}_only": right,
            "exact_mcnemar_p": p,
        }
    return {k: _rounded(v) for k, v in result.items()}


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan", help="questions needed before the study")
    plan.add_argument("--discordant", type=float, required=True)
    plan.add_argument("--difference", type=float, required=True)
    run = actions.add_parser("analyse", help="analyse a grades file (JSON list of rows)")
    run.add_argument("grades", type=Path)
    run.add_argument("--arms", nargs=2, required=True)
    run.add_argument("--repeats", type=int, required=True)
    args = parser.parse_args()
    if args.action == "plan":
        print(questions_needed(args.discordant, args.difference))
    else:
        rows = json.loads(args.grades.read_text(encoding="utf-8"))
        print(json.dumps(analyse(rows, tuple(args.arms), repeats=args.repeats), indent=2))


if __name__ == "__main__":
    main()
