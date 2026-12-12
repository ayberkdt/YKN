"""P2.6. Run one size per process, e.g. python benchmarks/catalog_scale.py 1000.

Build a catalog of decorated synthetic methods (100 per file, 100 operations).
Time AST scanning through atomic write, then load separately. Measure the first
page of 100 distinct find queries on the loaded catalog. No project imports.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ykn.catalog.build import SourceFile, build_catalog, load_catalog, write_catalog
from ykn.catalog.query import find_methods

SIZES = (100, 1_000, 10_000, 100_000)
OPERATIONS = 100


def peak_rss_bytes() -> int:
    """High-water mark for the whole interpreter, including setup and loading."""
    if sys.platform == "win32":
        import ctypes as ct

        class Counters(ct.Structure):
            # PROCESS_MEMORY_COUNTERS, eight SIZE_T fields following two DWORDs.
            _fields_ = [
                ("cb", ct.c_uint32),
                ("faults", ct.c_uint32),
                ("peak_working_set", ct.c_size_t),
                ("remaining", ct.c_size_t * 7),
            ]

        counters = Counters()
        counters.cb = ct.sizeof(counters)
        if not ct.windll.psapi.GetProcessMemoryInfo(
            ct.c_void_p(-1), ct.byref(counters), counters.cb
        ):
            raise ct.WinError()
        return int(counters.peak_working_set)

    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak) if sys.platform == "darwin" else int(peak) * 1024


def sources(size: int) -> list[SourceFile]:
    files = []
    for start in range(0, size, OPERATIONS):
        lines = ["from ykn import scientific_method"]
        for op in range(OPERATIONS):
            name = f"m{start + op:06d}"
            lines.append(
                f'@scientific_method("bench.scale.{name}", operation="bench.op{op:02d}", '
                'inputs=[], outputs=[{"name":"y","semantic":"scalar","shape":[],"unit":None}], '
                "conditions=[], required_claims=[])"
            )
            lines.append(f"def {name}(): ...")
        data = ("\n".join(lines) + "\n").encode()
        files.append(SourceFile(f"mod{start:06d}.py", ".", data, len(data)))
    return files


def measure(size: int, path: Path) -> dict[str, int | float | str]:
    files = sources(size)
    start = perf_counter_ns()
    result = build_catalog(files)
    if result.catalog is None or result.diagnostics:
        raise ValueError((result.conflicts + result.diagnostics)[:1])
    write_catalog(result.catalog, path)
    built = perf_counter_ns()
    del result, files
    start_load = perf_counter_ns()
    catalog = load_catalog(path)
    loaded = perf_counter_ns()
    if len(catalog.methods()) != size:
        raise ValueError("unexpected catalog size")
    latencies = []
    for op in range(OPERATIONS):
        operation = f"bench.op{op:02d}"
        before = perf_counter_ns()
        page = find_methods(catalog, operation=operation)
        latencies.append((perf_counter_ns() - before) / 1e6)
        if page.total != size // OPERATIONS or not page.matches:
            raise ValueError(f"unexpected result count for {operation}: {page.total}")
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "methods": size,
        "catalog_bytes": path.stat().st_size,
        "build_ms": (built - start) / 1e6,
        "load_ms": (loaded - start_load) / 1e6,
        "queries": OPERATIONS,
        "median_ms": statistics.median(latencies),
        "p95_ms": sorted(latencies)[94],  # nearest rank, 100 queries
        "peak_rss_bytes": peak_rss_bytes(),
        "digest": catalog.digest,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", type=int, choices=SIZES)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(measure(args.size, Path(folder) / "catalog.json")))
