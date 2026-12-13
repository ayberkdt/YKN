"""Balanced Uncertis replication and sealed transfer evaluation, kept separate."""

from __future__ import annotations

import argparse
import json
import os
import random
import runpy
import secrets
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from uncertis_metrics import measure, paired, summary
from uncertis_replay import (
    BLIND,
    JUDGE,
    LOCAL,
    MODEL,
    PROMPT,
    ROOT,
    candidate,
    counters,
    digest,
    save,
)

RUN = LOCAL / "focus-run-v2"
FRESH = LOCAL / "fresh-evaluator"
REG = RUN / "registration.json"
DB = LOCAL / "ab-db-new"
SEED = 20261214
WORKERS = 4
ARMS = ("previous", "focused")
CONTEXTS = [Path(__file__).with_name(x) for x in ("uncertis_context.py", "focused_context.py")]
LIBS = [ROOT / ".venv/binding/Lib/site-packages", LOCAL / "focus-lib"]
# focused_context.py takes the budget as an argument since 98a3b7f; this study ran
# with the value it had fixed before (3200 tokens), so the focused arm gets that
FOCUSED_BUDGET = 3200
Doc = dict[str, Any]
Task = tuple[str, str, str, str]


def context_command(index: int, snapshot: Path, row: Task) -> list[str]:
    """Script and arguments of one arm (the previous arm's script has no budget)."""
    command = [str(CONTEXTS[index]), str(snapshot), str(DB), row[1], row[2]]
    return [*command, str(FOCUSED_BUDGET)] if ARMS[index] == "focused" else command


def retrieve(index: int, snapshot: Path, row: Task) -> str:
    lib = LIBS[index]
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONPATH": os.pathsep.join([str(lib), str(ROOT / "src")]),
    }
    p = subprocess.run(
        [sys.executable, "-B", *context_command(index, snapshot, row)],
        capture_output=True,
        env=env,
        timeout=60,
        check=True,
    )
    result = p.stdout.decode("utf8").strip()
    if not json.loads(result):
        raise ValueError("empty context")
    return result


def trial(index: int, row: Task, snapshot: Path) -> None:
    arm = ARMS[index]
    qid, _, _, question = row
    file = RUN / f"{qid}-{arm}.json"
    if file.exists():
        return
    judge = FRESH / "judge.py" if qid.startswith("H") else JUDGE
    log = file.with_suffix(".jsonl")
    events = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def record(data: Doc) -> None:
        with log.open("a", encoding="utf8") as f:
            f.write(json.dumps(data) + "\n")
        events.append(data)

    if not events:
        record({"id": secrets.token_hex(16)})
    opaque = events[0]["id"]
    blind = BLIND / (opaque + ".json")
    for stage in ("answer", "grade"):
        if any(e.get("ok") == stage for e in events):
            continue
        for _ in range(2 - sum(e.get("failed") == stage for e in events)):
            start = time.perf_counter()
            try:
                if stage == "answer":
                    context = retrieve(index, snapshot, row)
                    prepared = time.perf_counter()
                    text, usage = candidate(PROMPT.format(question, context))
                    data: Doc = dict(usage=counters(usage), retrieval_s=prepared - start)
                    save(blind, dict(id=opaque, question_id=qid, question=question, answer=text))
                else:
                    p = subprocess.run(
                        [sys.executable, "-I", str(judge), str(blind)],
                        capture_output=True,
                        check=True,
                        timeout=240,
                        cwd=ROOT,
                    )
                    score = json.loads(p.stdout)
                    if score["id"] != opaque or score["correct"] not in (0, 1):
                        raise ValueError("invalid anonymous assessment")
                    data = dict(usage=counters(score), correct=int(score["correct"]))
            except (ValueError, RuntimeError, subprocess.SubprocessError, OSError, KeyError) as exc:
                record(
                    dict(failed=stage, kind=type(exc).__name__, seconds=time.perf_counter() - start)
                )
                print("failed", stage, type(exc).__name__, flush=True)
                continue
            record(dict(ok=stage, seconds=time.perf_counter() - start, **data))
            break
        else:
            raise RuntimeError("two failed attempts, investigate before proceeding")
    measure(events)
    save(file, dict(arm=arm, question_id=qid, events=events))
    print("complete", len(list(RUN.glob("*-*.json"))), flush=True)


def report(design: Doc) -> Doc:
    results: Doc = {}
    seen = set()
    for name, ids in populations().items():
        groups: dict[str, list[Doc]] = {arm: [] for arm in ARMS}
        for qid in ids:
            for arm in ARMS:
                data = json.loads((RUN / f"{qid}-{arm}.json").read_text())
                events = data["events"]
                token = events[0]["id"]
                if token in seen or data["arm"] != arm or data["question_id"] != qid:
                    raise ValueError("assignment mismatch")
                seen.add(token)
                groups[arm].append(measure(events))
        arms = {arm: summary(rows) for arm, rows in groups.items()}
        diff = paired(groups["previous"], groups["focused"])
        diff["previous_only_correct"] = diff.pop("old_only_correct")
        diff["focused_only_correct"] = diff.pop("new_only_correct")
        results[name] = dict(
            questions=len(ids),
            arms=arms,
            focused_minus_previous=diff,
            token_counts_complete=not any(
                v
                for group in arms.values()
                for k, v in group["totals"].items()
                if k.endswith("_failed_attempts")
            ),
        )
    return dict(
        schema="ykn-focused-replay/1",
        design=design,
        registration_sha256=digest(REG),
        registered_at=json.loads(REG.read_text())["registered_at"],
        results=results,
    )


def populations() -> dict[str, list[str]]:
    return {
        name: [f"{prefix}{i:02}" for i in range(1, n + 1)]
        for name, prefix, n in (("regression", "", 24), ("transfer", "H", 12))
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("action", choices=["register", "run", "report"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    tasks = list(runpy.run_path(str(args.public))["QUESTIONS"])
    tasks += json.loads((FRESH / "questions.json").read_text(encoding="utf-8-sig"))
    by_id = {r[0]: tuple(r) for r in tasks}
    if len(tasks) != 36 or sorted(by_id) != sorted(
        k for ids in populations().values() for k in ids
    ):
        raise ValueError("unexpected population")
    rng = random.Random(SEED)
    schedule: list[tuple[str, int]] = []
    for ids in populations().values():
        rng.shuffle(ids)
        schedule.extend((key, i % 2) for i, key in enumerate(ids))
    rng.shuffle(schedule)
    configuration = dict(
        candidate=MODEL,
        judge="gpt-6.2-sol",
        seed=SEED,
        workers=WORKERS,
        question_counts=[24, 12],
        candidate_calls=72,
        grading_calls=72,
        max_attempts_per_stage=2,
        public_sha256=digest(args.public),
        transfer_sha256=digest(FRESH / "questions.json"),
        context_sha256=[digest(f) for f in CONTEXTS],
        runner_sha256=digest(Path(__file__)),
        base_runner_sha256=digest(Path(__file__).with_name("uncertis_replay.py")),
        research_sha256=digest(LIBS[1] / "ykn_workspace/research.py"),
        store_sha256=digest(DB / "memory.sqlite3"),
        outcomes=["fully correct", "answer input plus output", "seconds retrieval through grading"],
        hypothesis="lower answer tokens and more fully correct answers",
        analysis="Separate paired samples. No exclusions. Paired bootstrap and exact McNemar.",
    )
    if args.action == "register":
        RUN.mkdir(exist_ok=True)
        BLIND.mkdir(exist_ok=True)
        with ThreadPoolExecutor(WORKERS) as pool:
            list(
                pool.map(
                    lambda x: retrieve(x[1], args.snapshot, by_id[x[0]]),
                    [(k, i) for k in by_id for i in (0, 1)],
                )
            )
        save(REG, dict(design=configuration, registered_at=datetime.now(UTC).isoformat()))
        print("72 routes registered", digest(REG))
        return
    if configuration != json.loads(REG.read_text())["design"]:
        raise ValueError("registration mismatch")
    if args.action == "report":
        if not args.output:
            parser.error("specify output")
        save(args.output, report(configuration))
        return

    def run_pair(item: tuple[str, int]) -> None:
        key, first = item
        for i in (first, 1 - first):
            trial(i, by_id[key], args.snapshot)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(run_pair, schedule))


if __name__ == "__main__":
    main()
