"""Decorator overhead for gate G1 (ROADMAP; decisions/ADR-0002 acceptance test).

    python3 benchmarks/decorator_overhead.py [--functions N] [--imports K]

Measures, with the standard library only:

* hot path: per-call time of an undecorated and of a decorated function with
  the same body (the decorator returns the same object, so any difference is
  noise between two function objects);
* decoration: one-time cost of applying ``@source`` and
  ``@scientific_method`` to one function;
* import: median time to import a generated module of N functions without
  decorators, with decorators (``import ykn`` included), and ``import ykn``
  alone, each in a fresh interpreter (``-I -B``), K times.

Prints one JSON object. Numbers depend on the machine; report them with the
machine and Python version, never as general claims.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import timeit
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

PROBE = r"""
import sys, time
sys.path[:0] = [sys.argv[1], sys.argv[2]]
start = time.perf_counter()
__import__(sys.argv[3])
print(time.perf_counter() - start)
"""


def module_text(n: int, decorated: bool) -> str:
    lines = ["from ykn import scientific_method, source\n"] if decorated else []
    for i in range(n):
        if decorated:
            lines.append(f'@scientific_method("bench.m.f{i}", operation="bench.op")\n')
            lines.append(f'@source("REF-BENCH-{i}", where="eq. {i}")\n')
        lines.append(f"def f{i}(x):\n    return x + {i}\n\n")
    return "".join(lines)


def import_times(workdir: Path, module: str, k: int) -> list[float]:
    out = []
    for _ in range(k):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", PROBE, str(SRC), str(workdir), module],
            capture_output=True,
            text=True,
            check=True,
        )
        out.append(float(result.stdout.strip()))
    return out


def per_call_ns(stmt: str, setup: str, number: int) -> float:
    best = min(timeit.repeat(stmt, setup, repeat=7, number=number))
    return best / number * 1e9


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--functions", type=int, default=200)
    parser.add_argument("--imports", type=int, default=20)
    args = parser.parse_args()
    sys.path.insert(0, str(SRC))
    setup = (
        "from ykn import scientific_method, source\n"
        "def plain(x):\n    return x + 1\n"
        "@scientific_method('bench.m.f', operation='bench.op')\n"
        "@source('REF-BENCH', where='eq. 1')\n"
        "def decorated(x):\n    return x + 1\n"
    )
    hot = {
        "plain_ns_per_call": per_call_ns("plain(1)", setup, 1_000_000),
        "decorated_ns_per_call": per_call_ns("decorated(1)", setup, 1_000_000),
    }
    decoration = per_call_ns(
        "scientific_method('bench.m.f', operation='bench.op')("
        "source('REF-BENCH', where='eq. 1')(lambda x: x))",
        "from ykn import scientific_method, source",
        20_000,
    )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "bench_plain.py").write_text(module_text(args.functions, False), "utf-8")
        (work / "bench_decorated.py").write_text(module_text(args.functions, True), "utf-8")
        imports = {
            name: statistics.median(import_times(work, name, args.imports)) * 1e3
            for name in ("bench_plain", "bench_decorated", "ykn")
        }
    report = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "functions": args.functions,
        "imports_per_case": args.imports,
        "hot_path": {k: round(v, 1) for k, v in hot.items()},
        "decoration_us_per_function": round(decoration / 1e3, 2),
        "import_ms_median": {
            "module_without_decorators": round(imports["bench_plain"], 2),
            "module_with_decorators_incl_import_ykn": round(imports["bench_decorated"], 2),
            "import_ykn_alone": round(imports["ykn"], 2),
        },
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
