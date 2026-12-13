"""Experiment E1 as preregistered: arm A (repository search) against arm D (YKN).

research/e1_preregistration.json fixes the arms, populations, replications,
outcomes and decision rule. This runner refuses to register or run until the
owner has approved that file, pins its digest and the question-file digests,
keeps the judge outside the repository, and reports the decision the rule
gives without any choice left to the operator.

    python benchmarks/e1_replay.py PUBLIC_QUESTIONS.py TRANSFER.json SNAPSHOT register
    python benchmarks/e1_replay.py PUBLIC_QUESTIONS.py TRANSFER.json SNAPSHOT run
    python benchmarks/e1_replay.py PUBLIC.py TRANSFER.json SNAPSHOT report --output e1.json

``run`` opens real model sessions through uncertis_replay.candidate and the
judge named by YKN_E1_JUDGE. ``report`` only reads the recorded runs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import runpy
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "research" / "e1_preregistration.json"
LOCAL = ROOT / ".ykn"
RUN = LOCAL / "e1-run"
BLIND = LOCAL / "e1-blind"
ARMS = ("A_repository", "D_ykn")
BOOT = 10000
Doc = dict[str, Any]
Task = tuple[str, str, str, str]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_preregistration(path: Path = PREREG) -> Doc:
    """The approved preregistration, or an error saying what is missing."""
    doc: Doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != "ykn-e1-preregistration/1":
        raise ValueError("unknown preregistration schema")
    if doc.get("status") != "approved" or not str(doc.get("approved_by") or "").strip():
        raise PermissionError(
            "preregistration is not approved: set status to 'approved' and approved_by "
            "to the person who fixed the thresholds before any registration or run"
        )
    seeds = doc.get("seeds")
    if not isinstance(seeds, list) or len(seeds) != doc.get("replications"):
        raise ValueError("seeds must list one seed per replication")
    return doc


def check_questions(doc: Doc, public: Path, transfer: Path) -> None:
    """Question files must be the ones whose digests the preregistration pins."""
    pinned = doc.get("question_files_sha256") or {}
    for name, path in (("public", public), ("transfer", transfer)):
        if not pinned.get(name):
            raise PermissionError(f"preregistration does not pin the {name} question file")
        if sha256(path) != pinned[name]:
            raise ValueError(f"{name} question file differs from the preregistered digest")


def judge_path() -> Path:
    """The separately administered judge; never inside the repository the runner can read."""
    raw = os.environ.get("YKN_E1_JUDGE", "")
    if not raw:
        raise PermissionError("set YKN_E1_JUDGE to the evaluator's judge script")
    path = Path(raw).resolve()
    if path.is_relative_to(ROOT.resolve()):
        raise PermissionError("the judge and its answer key must live outside the repository")
    return path


def populations(doc: Doc) -> dict[str, list[str]]:
    sizes = doc["populations"]
    return {
        "regression": [f"{i:02}" for i in range(1, sizes["regression"]["count"] + 1)],
        "transfer": [f"H{i:02}" for i in range(1, sizes["transfer"]["count"] + 1)],
    }


def retrieval_command(arm: str, snapshot: Path, row: Task, budget: int) -> list[str]:
    """Script and arguments for one arm; both arms receive the same context budget."""
    _qid, operation, facets, question = row
    here = Path(__file__).parent
    if arm == "A_repository":
        command = [str(here / "repository_context.py"), str(snapshot), operation, facets]
        return [*command, question, str(budget)]
    command = [str(here / "focused_context.py"), str(snapshot), str(LOCAL / "ab-db-new")]
    return [*command, operation, facets, str(budget)]


def retrieve(arm: str, snapshot: Path, row: Task, budget: int) -> str:
    qid = row[0]
    command = retrieval_command(arm, snapshot, row, budget)
    env = {**os.environ, "PYTHONUTF8": "1"}
    p = subprocess.run(
        [sys.executable, "-B", *command], capture_output=True, env=env, timeout=120, check=True
    )
    text = p.stdout.decode("utf-8").strip()
    if not text:
        raise ValueError(f"empty context for {qid} in {arm}")
    return text


def trial(arm: str, rep: int, row: Task, snapshot: Path, budget: int, judge: Path) -> None:
    sys.path.insert(0, str(Path(__file__).parent))
    from uncertis_replay import PROMPT, candidate, counters, save

    qid, _, _, question = row
    file = RUN / f"{qid}-{arm}-r{rep}.json"
    if file.exists():
        return
    opaque = secrets.token_hex(16)
    blind = BLIND / f"{opaque}.json"
    events: list[Doc] = [{"id": opaque}]
    for stage in ("answer", "grade"):
        for _attempt in range(2):
            start = time.perf_counter()
            try:
                if stage == "answer":
                    context = retrieve(arm, snapshot, row, budget)
                    text, usage = candidate(PROMPT.format(question, context))
                    data: Doc = dict(usage=counters(usage), context_bytes=len(context.encode()))
                    save(blind, dict(id=opaque, question_id=qid, question=question, answer=text))
                else:
                    p = subprocess.run(
                        [sys.executable, "-I", str(judge), str(blind)],
                        capture_output=True,
                        check=True,
                        timeout=240,
                    )
                    score = json.loads(p.stdout)
                    if score["id"] != opaque or score["correct"] not in (0, 1):
                        raise ValueError("invalid anonymous assessment")
                    data = dict(usage=counters(score), correct=int(score["correct"]))
            except (ValueError, RuntimeError, subprocess.SubprocessError, OSError, KeyError) as exc:
                events.append(dict(failed=stage, kind=type(exc).__name__))
                continue
            events.append(dict(ok=stage, seconds=time.perf_counter() - start, **data))
            break
        else:
            break  # two failures: counted as incorrect, reported, never retried by hand
    save(file, dict(arm=arm, replication=rep, question_id=qid, events=events))


def outcome(events: list[Doc]) -> tuple[int, int | None]:
    """(fully correct, answer tokens or None when unknown) for one recorded trial."""
    graded = [e for e in events if e.get("ok") == "grade"]
    answered = [e for e in events if e.get("ok") == "answer"]
    correct = graded[0]["correct"] if graded else 0
    tokens = None
    if answered:
        usage = answered[0]["usage"]
        tokens = int(usage["input_tokens"]) + int(usage["output_tokens"])
    return correct, tokens


def exact_mcnemar(left: int, right: int) -> float:
    m = left + right
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(left, right) + 1))
    return min(1.0, 2 * tail / 2**m)


def bootstrap(values: list[float], seed: int) -> list[float]:
    rng = random.Random(seed)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(BOOT))
    return [draws[BOOT // 40], draws[-1 - BOOT // 40]]


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    order = sorted(pvalues, key=pvalues.__getitem__)
    adjusted: dict[str, float] = {}
    running = 0.0
    for k, name in enumerate(order):
        running = max(running, min(1.0, (len(order) - k) * pvalues[name]))
        adjusted[name] = running
    return adjusted


def _tight_around_zero(ci: list[float]) -> bool:
    """Interval contains zero and its half-width is below 0.10 (NaN never qualifies)."""
    return ci[0] <= 0 <= ci[1] and (ci[1] - ci[0]) / 2 < 0.10


def decide(
    acc_ci: list[float],
    tok_ci: list[float],
    adjusted_p_acc: float,
    d_only: int,
    a_only: int,
    rule: Doc,
) -> str:
    """The preregistered decision rule (research/e1_preregistration.json decision_rule)."""
    if acc_ci[1] < 0:
        return "no_signal"
    if (
        acc_ci[0] >= rule["non_inferiority_margin_accuracy"]
        and tok_ci[1] <= rule["token_reduction_required"]
    ) or (adjusted_p_acc < 0.05 and d_only > a_only):
        return "signal"
    # Both the accuracy and the relative-token intervals must be tight around zero.
    if _tight_around_zero(acc_ci) and _tight_around_zero(tok_ci):
        return "no_signal"
    return "inconclusive"


def analyse(doc: Doc, trials: dict[tuple[str, str, int], list[Doc]], ids: list[str]) -> Doc:
    """Apply the preregistered analysis and decision rule to one population."""
    reps = range(doc["replications"])
    seed = doc["seeds"][0]
    acc: dict[str, list[float]] = {arm: [] for arm in ARMS}
    majority: dict[str, list[int]] = {arm: [] for arm in ARMS}
    rel_tokens: list[float] = []
    unknown_tokens = 0
    for qid in ids:
        tok: dict[str, list[int]] = {arm: [] for arm in ARMS}
        for arm in ARMS:
            hits = []
            for rep in reps:
                c, t = outcome(trials[(qid, arm, rep)])
                hits.append(c)
                if t is None:
                    unknown_tokens += 1
                else:
                    tok[arm].append(t)
            acc[arm].append(mean(hits))
            majority[arm].append(int(sum(hits) * 2 > len(hits)))
        if tok["A_repository"] and tok["D_ykn"]:
            a, d = mean(tok["A_repository"]), mean(tok["D_ykn"])
            rel_tokens.append((d - a) / a)
    diff = [d - a for a, d in zip(acc["A_repository"], acc["D_ykn"], strict=True)]
    d_only = sum(
        d and not a for a, d in zip(majority["A_repository"], majority["D_ykn"], strict=True)
    )
    a_only = sum(
        a and not d for a, d in zip(majority["A_repository"], majority["D_ykn"], strict=True)
    )
    p_acc = exact_mcnemar(a_only, d_only)
    acc_ci = bootstrap(diff, seed)
    tok_ci = bootstrap(rel_tokens, seed) if len(rel_tokens) > 1 else [math.nan, math.nan]
    # Exact two-sided sign test on per-question token changes (ties dropped).
    p_tok = exact_mcnemar(sum(x > 0 for x in rel_tokens), sum(x < 0 for x in rel_tokens))
    adjusted = holm({"accuracy": p_acc, "answer_tokens": p_tok})
    decision = decide(acc_ci, tok_ci, adjusted["accuracy"], d_only, a_only, doc["decision_rule"])
    return dict(
        questions=len(ids),
        accuracy={arm: round(mean(v), 4) for arm, v in acc.items()},
        accuracy_delta_ci95=[round(x, 4) for x in acc_ci],
        majority_only_correct={"A_repository": a_only, "D_ykn": d_only},
        mcnemar_p=p_acc,
        relative_answer_token_change_ci95=[round(x, 4) for x in tok_ci],
        unknown_token_trials=unknown_tokens,
        holm_adjusted=adjusted,
        decision=decision,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("transfer", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("action", choices=["register", "run", "report"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    doc = load_preregistration()
    check_questions(doc, args.public, args.transfer)
    tasks = [tuple(r) for r in runpy.run_path(str(args.public))["QUESTIONS"]]
    tasks += [tuple(r) for r in json.loads(args.transfer.read_text(encoding="utf-8-sig"))]
    by_id = {str(r[0]): r for r in tasks}
    pops = populations(doc)
    if sorted(by_id) != sorted(q for ids in pops.values() for q in ids):
        raise ValueError("question files do not match the preregistered populations")
    registration = RUN / "registration.json"
    design = dict(prereg_sha256=sha256(PREREG), runner_sha256=sha256(Path(__file__)))
    if args.action == "register":
        RUN.mkdir(parents=True, exist_ok=True)
        BLIND.mkdir(parents=True, exist_ok=True)
        judge_path()
        with registration.open("x", encoding="utf-8") as f:
            json.dump(dict(design=design, registered_at=datetime.now(UTC).isoformat()), f)
        print("registered", sha256(registration))
        return 0
    if json.loads(registration.read_text(encoding="utf-8"))["design"] != design:
        raise ValueError("preregistration or runner changed after registration")
    if args.action == "run":
        judge = judge_path()
        budget = int(doc["context_budget_tokens"])
        for rep, seed in enumerate(doc["seeds"]):
            order = [(q, arm) for q in sorted(by_id) for arm in ARMS]
            random.Random(seed).shuffle(order)
            for qid, arm in order:
                trial(arm, rep, by_id[qid], args.snapshot, budget, judge)  # type: ignore[arg-type]
        return 0
    if not args.output:
        parser.error("report needs --output")
    trials = {}
    for qid in by_id:
        for arm in ARMS:
            for rep in range(doc["replications"]):
                data = json.loads((RUN / f"{qid}-{arm}-r{rep}.json").read_text(encoding="utf-8"))
                trials[(qid, arm, rep)] = data["events"]
    result = dict(
        schema="ykn-e1-report/1",
        design=design,
        primary=analyse(doc, trials, pops["transfer"]),
        secondary_known_questions=analyse(doc, trials, pops["regression"]),
    )
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
