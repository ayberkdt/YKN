"""Tracing overhead in the four modes of provenance/05_tracing.md (ROADMAP P4.3).

    python3 benchmarks/tracing_overhead.py [--ops N] [--repeats K] [--payload SIZE]

Times a chain of N small operations ``x = f(x)`` in four modes, with the
standard library only:

* ``off``: plain calls, no ykn involved;
* ``metadata``: the same function decorated with ``@scientific_method``
  (the decorator returns the same object, so this is the plain call path);
* ``tracing``: each call made as ``session.apply`` inside a
  ``ScientificSession`` with a catalog entry (mutation checks on);
* ``lineage``: ``tracing`` plus the output lineage report at the end.

Each mode runs K times; the median and minimum time per operation are
printed as one JSON object, for a scalar payload and for a list payload of
SIZE floats (the list payload shows the cost of fingerprinting inputs and
outputs). Numbers depend on the machine; report them with the machine and
Python version, never as general claims.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ykn import scientific_method  # noqa: E402
from ykn.catalog.build import Catalog  # noqa: E402
from ykn.tracing import ScientificSession  # noqa: E402

METHOD = "bench.trace.step"
CATALOG = Catalog(
    {
        "digest": "sha256:" + "0" * 64,
        "methods": [
            {
                "method_id": METHOD,
                "spec": {
                    "capabilities": {"pure": True},
                    "citations": [{"reference_id": "REF-BENCH", "locator": None}],
                    "implementations": [],
                },
            }
        ],
    },
    "<benchmark>",
)


def step_scalar(x: int) -> int:
    return x + 1


def step_list(x: list[float]) -> list[float]:
    return [x[0] + 1.0, *x[1:]]


@scientific_method(METHOD, operation="bench.step")
def step_scalar_decorated(x: int) -> int:
    return x + 1


@scientific_method(METHOD, operation="bench.step")
def step_list_decorated(x: list[float]) -> list[float]:
    return [x[0] + 1.0, *x[1:]]


def plain(fn: Callable[[Any], Any], start: Any, n: int) -> float:
    begin = time.perf_counter()
    x = start
    for _ in range(n):
        x = fn(x)
    return time.perf_counter() - begin


def traced(fn: Callable[[Any], Any], start: Any, n: int, lineage: bool) -> float:
    begin = time.perf_counter()
    with ScientificSession(CATALOG, clock=lambda: None, max_events=n + 10) as s:
        h = s.input(start)
        for _ in range(n):
            h = s.apply(METHOD, fn, inputs=(h,))
        s.output("result", h)
    if lineage:
        report = s.report("result")
        assert report["trace_complete"], report["reasons"]
    return time.perf_counter() - begin


def measure(mode: str, payload: str, n: int, k: int, size: int) -> dict[str, float]:
    start: Any = 0 if payload == "scalar" else [0.0] * size
    fns = {
        ("off", "scalar"): step_scalar,
        ("off", "list"): step_list,
        ("metadata", "scalar"): step_scalar_decorated,
        ("metadata", "list"): step_list_decorated,
    }
    times = []
    for _ in range(k):
        if mode in ("off", "metadata"):
            times.append(plain(fns[(mode, payload)], start, n))
        else:
            fn = step_scalar if payload == "scalar" else step_list
            times.append(traced(fn, start, n, lineage=mode == "lineage"))
    return {
        "median_us_per_op": round(statistics.median(times) / n * 1e6, 3),
        "min_us_per_op": round(min(times) / n * 1e6, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ops", type=int, default=1000)
    parser.add_argument("--repeats", type=int, default=21)
    parser.add_argument("--payload", type=int, default=1000, help="floats in the list payload")
    args = parser.parse_args()
    results: dict[str, Any] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "ops": args.ops,
        "repeats": args.repeats,
        "list_payload_floats": args.payload,
    }
    for payload in ("scalar", "list"):
        results[payload] = {
            mode: measure(mode, payload, args.ops, args.repeats, args.payload)
            for mode in ("off", "metadata", "tracing", "lineage")
        }
    print(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
