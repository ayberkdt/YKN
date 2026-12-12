"""Reproducible local timings. No private record texts or identifiers are exported."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from time import perf_counter_ns
from typing import Any

KEY = "uncertis.orbital_cubature_transform"


def measure(f: Callable[[], Any], n: int) -> list[int]:
    times = []
    for _ in range(n):
        start = perf_counter_ns()
        f()
        times.append(perf_counter_ns() - start)
    return times


def pilot(store: str, n: int) -> dict[str, Any]:
    from ykn_workspace import Workspace

    db = Workspace.open(store, "uncertis")
    if not db.doctor()["ok"]:
        raise ValueError("unhealthy workspace")
    result: dict[str, Any] = {}
    for name, fn in (
        ("W1_lookup", lambda: db.lookup([KEY])),
        ("W3_impact", lambda: db.impact(KEY)),
        ("W6_fts", lambda: db.search("cubature")),
        ("resume", lambda: db.resume()),
    ):
        fn()
        result[name] = measure(fn, n if name != "resume" else 5)
    for budget in (500, 2000, 8000):

        def ask(b: int = budget) -> dict[str, Any]:
            return db.ask(KEY, exact=True, max_tokens=b)

        pack = ask()
        if pack["token_estimate"] > budget:
            raise ValueError("budget")
        result[f"W5_{budget}"] = measure(ask, 5)
    return result


def synthetic(count: int) -> dict[str, Any]:
    from ykn_workspace import Workspace

    with tempfile.TemporaryDirectory() as tmp:
        db = Workspace.open(tmp, create=True)
        rows = [
            dict(
                id=f"id{i}",
                kind="source",
                rev=1,
                text="test",
                locator="synthetic",
                links=[] if i == 0 else [{"relation": "uses", "target": f"id{(i - 1) // 2}@1"}],
            )
            for i in range(count)
        ]
        batches = []
        for i in range(0, count, 1000):
            start = perf_counter_ns()
            ids = db.stage(rows[i : i + 1000], dry_run=False)["proposals"]
            db.commit_proposals(list(ids), actor="benchmark", idempotency_key=f"batch{i}")
            batches.append(perf_counter_ns() - start)
        stats: dict[str, Any] = {
            "W4_batches": batches,
            "W1_lookup": measure(lambda: db.lookup(["id0"]), 200),
        }
        leaf = f"id{count - 1}"
        path = db.explain(leaf)
        if path["loaded_records"] != count.bit_length() or path["gaps"]:
            raise ValueError("explain loaded more than the ancestor path")
        stats["W2_loaded_records"] = path["loaded_records"]
        stats["W2_leaf_explain"] = measure(lambda: db.explain(leaf), 50)
        for root in [0, 7, 63, 511]:

            def impact(k: int = root) -> list[str]:
                return list(db.impact(f"id{k}")["affected"])

            # Scan every edge, without using the reverse index.
            expected = {f"id{root}@1"}
            for row in rows:
                if any(e["target"] in expected for e in row["links"]):
                    expected.add(str(row["id"]) + "@1")
            expected.remove(f"id{root}@1")
            if sorted(expected) != impact():
                raise ValueError("different impact sets")
            stats[f"W3_affected_{len(expected)}"] = measure(impact, 5)
        return stats


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("store")
    p.add_argument("--child", choices=("warm", "cold"))
    p.add_argument("--samples", type=int, default=200)
    a = p.parse_args()
    if a.child == "cold":
        from ykn_workspace import Workspace

        if not Workspace.open(a.store, "uncertis").lookup([KEY])["items"][0]:
            raise ValueError("pilot missing")
    elif a.child == "warm":
        print(json.dumps(pilot(a.store, a.samples)))
    else:
        cmd = [sys.executable, __file__, a.store, "--samples", str(a.samples), "--child"]
        cold = measure(lambda: subprocess.run([*cmd, "cold"], check=True), 5)
        warm = [json.loads(subprocess.check_output([*cmd, "warm"])) for _ in range(5)]
        medians = {k: statistics.median(x for r in warm for x in r[k]) / 1e6 for k in warm[0]}
        lock = Path(__file__).resolve().parents[1] / "native" / "Cargo.lock"
        print(
            json.dumps(
                dict(
                    schema="ykn-workspace-bench/1",
                    unit="ns",
                    os=platform.platform(),
                    cpu=platform.processor(),
                    logical_cores=os.cpu_count(),
                    python=platform.python_version(),
                    cargo_lock=hashlib.sha256(lock.read_bytes()).hexdigest(),
                    cold_process=cold,
                    warm=warm,
                    pilot_median_ms=medians,
                    synthetic={size: synthetic(size) for size in [1000, 10000]},
                ),
                separators=(",", ":"),
            )
        )


if __name__ == "__main__":
    main()
