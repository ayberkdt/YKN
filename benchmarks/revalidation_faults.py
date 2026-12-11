"""Injected-fault evaluation of impact analysis and revalidation plans (ROADMAP P7.1, P7.2).

    python3 benchmarks/revalidation_faults.py [--seeds 1,2,3,4,5] [--variants complete,flagged]
                                              [--methods N] [--per-type K]

Generates synthetic worlds (``ykn.experimental.faults``), injects faults of
seven types plus harmless ones, and compares six selection methods (the full
suite, a file-level heuristic, static reverse reachability, a dynamic trace,
and the impact algorithm in the development and the certified profile) on
the number of critical results each misses, precision and recall of the
selection, and the estimated cost of the resulting plans; greedy and exact
plans are compared on the certified profile.

Everything is synthetic and deterministic for the given seeds: the counts
are the same on every machine. Costs are the synthetic estimates of the
generated actions, not measured run times; only the wall and CPU time of
the evaluation itself depend on the machine. None of it is evidence about a
real project (ROADMAP P8).
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ykn.experimental.faults import VARIANTS, evaluate  # noqa: E402


def _ints(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split(",") if part)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seeds", type=_ints, default=(1, 2, 3, 4, 5))
    parser.add_argument("--variants", default=",".join(VARIANTS))
    parser.add_argument("--methods", type=int, default=16, help="methods per synthetic world")
    parser.add_argument("--per-type", type=int, default=6, help="faults per type and world")
    args = parser.parse_args()
    variants = tuple(v for v in args.variants.split(",") if v)
    unknown = sorted(set(variants) - set(VARIANTS))
    if unknown:
        parser.error(f"unknown variants {unknown}; choose from {list(VARIANTS)}")
    wall, cpu = time.perf_counter(), time.process_time()
    results: dict[str, Any] = evaluate(
        args.seeds, variants, methods=args.methods, per_type=args.per_type
    )
    results["python"] = sys.version.split()[0]
    results["platform"] = platform.platform()
    results["evaluation_wall_s"] = round(time.perf_counter() - wall, 3)
    results["evaluation_cpu_s"] = round(time.process_time() - cpu, 3)
    print(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
