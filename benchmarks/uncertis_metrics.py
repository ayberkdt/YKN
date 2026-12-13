"""Aggregate numeric outcomes from one complete paired run. Never open agent answers."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import mean, median, quantiles
from typing import Any

Doc = dict[str, Any]
ARMS = ("old", "new")
BOOT = 10000


def measure(events: list[Doc]) -> Doc:
    stages = [event for event in events if "ok" in event]
    if [event["ok"] for event in stages] != ["answer", "grade"]:
        raise ValueError("missing or repeated stage")
    answer, grade = stages
    if type(grade["correct"]) is not int or grade["correct"] not in (0, 1):
        raise ValueError("nonbinary grade")
    if sum("failed" in e for e in events) + 3 != len(events):
        raise ValueError("unexpected events")
    row = {"correct": grade["correct"], "retrieval_s": answer["retrieval_s"]}
    for stage in ("answer", "grade"):
        attempts = [e for e in events if e.get("ok", e.get("failed")) == stage]
        seconds = [e["seconds"] for e in attempts]
        if not all(0 < t < math.inf for t in seconds):
            raise ValueError("elapsed times must be finite and positive")
        row[stage + "_s"] = sum(seconds)
        row[stage + "_failed_attempts"] = len(attempts) - 1
        usage = attempts[-1]["usage"]
        for k in ("input_tokens", "cached_input_tokens", "output_tokens"):
            v = usage[k]
            if type(v) is not int or v < 0:
                raise ValueError("invalid counter")
            row[stage + "_" + k] = v
        if usage["cached_input_tokens"] > usage["input_tokens"] or usage["output_tokens"] == 0:
            raise ValueError("invalid token accounting")
        row[stage + "_tokens"] = usage["input_tokens"] + usage["output_tokens"]
    if not 0 < row["retrieval_s"] <= answer["seconds"]:
        raise ValueError("invalid retrieval time")
    row["e2e_s"] = row["answer_s"] + row["grade_s"]
    row["all_tokens"] = row["answer_tokens"] + row["grade_tokens"]
    return row


def summary(rows: list[Doc]) -> Doc:
    totals = {}
    times = {}
    for k in rows[0]:
        xs = [row[k] for row in rows]
        if k.endswith("_s"):
            q1, _, q3 = quantiles(xs, n=4, method="inclusive")
            times[k] = {
                key: round(value, 6)
                for key, value in dict(
                    total=sum(xs), mean=mean(xs), median=median(xs), q1=q1, q3=q3
                ).items()
            }
        else:
            totals[k] = sum(xs)
    correct = [row for row in rows if row["correct"]]
    return dict(
        totals=totals,
        timing=times,
        correct_pct=round(100 * len(correct) / len(rows), 4),
        mean_answer_tokens_when_correct=round(mean(r["answer_tokens"] for r in correct), 4)
        if correct
        else None,
    )


def paired(old: list[Doc], new: list[Doc]) -> Doc:
    pairs = list(zip(old, new, strict=True))
    if len(pairs) < 2:
        raise ValueError("too few pairs")
    both = sum(a["correct"] * b["correct"] for a, b in pairs)
    left = sum(a["correct"] for a in old) - both
    right = sum(b["correct"] for b in new) - both
    m = left + right
    p = min(1.0, 2 * sum(math.comb(m, i) for i in range(min(left, right) + 1)) / 2**m)
    result: Doc = dict(
        both_correct=both,
        old_only_correct=left,
        new_only_correct=right,
        neither_correct=len(pairs) - both - left - right,
        exact_mcnemar_p=p,
    )
    rng = random.Random(20261213)
    metrics = (
        "answer_tokens",
        "grade_tokens",
        "all_tokens",
        "answer_s",
        "grade_s",
        "e2e_s",
        "correct",
    )
    samples = [rng.choices(range(len(pairs)), k=len(pairs)) for _ in range(BOOT)]
    for metric in metrics:
        delta = [b[metric] - a[metric] for a, b in pairs]
        baseline = sum(row[metric] for row in old)
        means = sorted(sum(delta[i] for i in draw) / len(delta) for draw in samples)
        result[metric] = dict(
            delta_total=round(sum(delta), 6),
            mean_delta=round(mean(delta), 6),
            mean_delta_ci95=[round(means[BOOT // 40], 6), round(means[-1 - BOOT // 40], 6)],
            median_delta=round(median(delta), 6),
            change_pct=round(100 * sum(delta) / baseline, 4) if baseline else None,
        )
    return result


def report(path: Path) -> Doc:
    registration = path / "ab-registration.json"
    config = json.loads(registration.read_text(encoding="utf-8"))
    design = config["design"]
    if sorted(x[0] for x in design["design"]) != [f"{i:02d}" for i in range(1, 25)]:
        raise ValueError("unexpected study population")
    records: dict[str, list[Doc]] = {a: [] for a in ARMS}
    ids = set()
    setup = {}
    catalogs = set()
    for arm in ARMS:
        setup[arm] = float((path / f"ab-import-{arm}.sec").read_text().strip())
        if not 0 < setup[arm] < math.inf:
            raise ValueError("invalid preparation time")
        catalogs.add(
            json.loads((path / f"ab-import-{arm}.json").read_text(encoding="utf-8-sig"))[
                "catalog_digest"
            ]
        )
        for i in range(1, 25):
            qid = f"{i:02d}"
            data = json.loads((path / "ab-run" / f"{qid}-{arm}.json").read_text(encoding="utf8"))
            opaque = data["events"][0]["id"]
            if data["arm"] != arm or data["question_id"] != qid or opaque in ids:
                raise ValueError("assignment mismatch")
            ids.add(opaque)
            records[arm].append(measure(data["events"]))
    if len(catalogs) != 1:
        raise ValueError("catalogs differ")
    arms = {a: summary(records[a]) for a in ARMS}
    return dict(
        schema="ykn-uncertis-replay/1",
        questions=24,
        arms=arms,
        import_seconds=setup,
        catalog_digest=catalogs.pop(),
        judge="gpt-6.2-sol",
        codex_cli="0.177.4",
        registration_sha256=hashlib.sha256(registration.read_bytes()).hexdigest(),
        registered_at=config["registered_at"],
        protocol={
            k: design[k]
            for k in (
                "candidate",
                "commits",
                "seed",
                "workers",
                "questions_sha256",
                "context_sha256",
                "runner_sha256",
                "prompt_sha256",
            )
        },
        bootstrap_resamples=BOOT,
        token_counters_complete=not any(
            v
            for arm in arms.values()
            for k, v in arm["totals"].items()
            if k.endswith("_failed_attempts")
        ),
        new_minus_old=paired(records["old"], records["new"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    doc = report(args.local)
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
