"""Project only approved aggregate numbers from existing blind pilot reports.

No candidate answers, question text, per-item judgments, keys or model prompts
are consumed. The two experiments are never pooled.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

Doc = dict[str, Any]


def _number(value: Any, *, integer: bool = False) -> int | float:
    if type(value) not in ((int,) if integer else (int, float)) or not math.isfinite(value):
        raise ValueError("expected finite aggregate")
    if value < 0:
        raise ValueError("negative aggregate")
    return value


def _arm(raw: Doc, n: int) -> Doc:
    result = {
        k: _number(raw[k], integer=True)
        for k in (
            "fully_correct",
            "quality_points",
            "tokens_total",
            "input_tokens",
            "cached_input_tokens",
            "output_tokens",
        )
    }
    if (
        result["fully_correct"] > n
        or not result["tokens_total"]
        or result["input_tokens"] + result["output_tokens"] != result["tokens_total"]
        or result["cached_input_tokens"] > result["input_tokens"]
    ):
        raise ValueError("inconsistent token or correctness counts")
    result["median_turn_seconds"] = _number(raw["median_turn_seconds"])
    result["fully_correct_pct"] = round(100 * result["fully_correct"] / n, 4)
    return result


def compare(report: Doc, *, three_way: bool) -> Doc:
    n = int(_number(report["questions" if three_way else "pairs"], integer=True))
    if not n:
        raise ValueError("empty comparison")
    names = ("repository", "previous", "current") if three_way else ("repository", "ykn")
    arms = {k: _arm(report["arms"][k], n) for k in names}
    pairs = (
        [("ykn", "repository")]
        if not three_way
        else [("previous", "repository"), ("current", "repository"), ("current", "previous")]
    )
    out: Doc = {}
    for treatment, baseline in pairs:
        label = f"{treatment}_vs_{baseline}"
        p = report["comparisons"][label] if three_way else report["paired"]
        a, b = arms[treatment], arms[baseline]
        both = _number(p["both_correct"], integer=True)
        left = _number(p[treatment + "_only_correct"], integer=True)
        right = _number(p[baseline + "_only_correct"], integer=True)
        if (
            both + left != a["fully_correct"]
            or both + right != b["fully_correct"]
            or both + left + right > n
        ):
            raise ValueError("paired counts disagree with arms")
        delta = a["tokens_total"] - b["tokens_total"]
        prefix = f"{treatment}_minus_{baseline}_"
        if not math.isclose(delta / n, p[prefix + "mean_token_delta"], abs_tol=1e-6):
            raise ValueError("token delta disagrees with arms")
        prob = _number(p["mcnemar_exact_p"])
        if prob > 1:
            raise ValueError("invalid probability")
        result = dict(
            tokens_saved=-delta,
            savings_pct=round(-100 * delta / b["tokens_total"], 4),
            token_delta_per_question=round(delta / n, 4),
            fully_correct_delta=a["fully_correct"] - b["fully_correct"],
            median_turn_delta_seconds=round(a["median_turn_seconds"] - b["median_turn_seconds"], 6),
            both_correct=both,
            treatment_only_correct=left,
            baseline_only_correct=right,
            reported_mcnemar_exact_p=prob,
        )
        for metric in ("mean_token_ci95", "fully_correct_rate_ci95", "mean_quality_ci95"):
            pair = p[prefix + metric]
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or any(type(x) not in (float, int) or not math.isfinite(x) for x in pair)
                or pair[0] > pair[1]
            ):
                raise ValueError("invalid interval")
            result["reported_" + metric] = pair
        out[label] = result
    return {"questions": n, "arms": arms, "paired": out}


def summarize(root: Path) -> Doc:
    output: Doc = {"schema": "ykn-agent-aggregates/1", "experiments": {}}
    for name in ("expanded-blind", "three-way-blind"):
        data = (root / name / "results.json").read_bytes()
        result = compare(json.loads(data.decode("utf-8-sig")), three_way=name == "three-way-blind")
        result["report_sha256"] = hashlib.sha256(data).hexdigest()
        output["experiments"][name] = result
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(summarize(args.pilot), indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        with args.output.open("x", encoding="utf8", newline="\n") as stream:
            stream.write(text + "\n")
    else:
        print(text)
