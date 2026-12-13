"""Does ``observe_calls`` name the library-internal calls the Uncertis pilot missed?

    python benchmarks/uncertis_observe.py [--uncertis PATH] [--work DIR]
                                          [--catalog full|subset] [--repeats K] [--output FILE]

The Uncertis trace pilot (adoption/uncertis_trace.md) found that every output
report lacked catalogued methods that ran inside an operation (for example
``positive_gaussian_rule`` inside ``orbital_cubature_transform``). This script
reruns the same workflow (:func:`uncertis_trace.traced_workflow`) once with
the default session and once with ``ScientificSession(observe_calls=True)``,
and compares, per output, the catalogued methods the report names with the
ones a separate ``sys.setprofile`` measurement saw running
(:func:`uncertis_trace.hidden_calls`, the pilot's own ground truth). It also
checks that the outputs stay bit-identical and times both sessions (median of
K repeats). Timings depend on the machine; report them with it.
"""

from __future__ import annotations

import argparse
import functools
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uncertis_trace as pilot

from ykn.catalog.build import Catalog
from ykn.tracing import ScientificSession


def traced(u: Any, catalog: Catalog, observe: bool) -> tuple[ScientificSession, dict[str, Any]]:
    """The pilot's traced workflow, with or without call observation."""
    original = pilot.ScientificSession
    if observe:
        pilot.ScientificSession = functools.partial(ScientificSession, observe_calls=True)  # type: ignore[misc]
    try:
        return pilot.traced_workflow(u, catalog)
    finally:
        pilot.ScientificSession = original  # type: ignore[misc]


def timing(u: Any, catalog: Catalog, repeats: int) -> dict[str, Any]:
    traced(u, catalog, False)
    traced(u, catalog, True)
    times: dict[str, list[float]] = {"default": [], "observe_calls": []}
    for _ in range(repeats):
        for mode, observe in (("default", False), ("observe_calls", True)):
            begin = time.perf_counter()
            traced(u, catalog, observe)
            times[mode].append(time.perf_counter() - begin)
    out: dict[str, Any] = {"repeats": repeats, "order": "default, observe_calls per repeat"}
    for mode, values in times.items():
        out[mode] = {
            "median_s": round(statistics.median(values), 6),
            "min_s": round(min(values), 6),
        }
    base = statistics.median(times["default"])
    extra = statistics.median(times["observe_calls"]) - base
    out["median_overhead_pct"] = round(100.0 * extra / base, 3)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--uncertis", help="Uncertis tree (read only)")
    parser.add_argument("--work", help="empty or missing directory for the copy")
    parser.add_argument("--catalog", choices=("full", "subset"), default="full")
    parser.add_argument("--repeats", type=int, default=21)
    parser.add_argument("--output", help="also write the JSON report here")
    args = parser.parse_args(argv)
    source = pilot.find_uncertis(args.uncertis)
    if source is None:
        print("Uncertis tree not found (--uncertis or YKN_UNCERTIS_ROOT)", file=sys.stderr)
        return 2
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="ykn-uncertis-obs-"))
    if work.exists() and any(work.iterdir()):
        parser.error(f"--work must be empty or missing: {work}")
    base = work / "base"
    pilot.stage(source, base)
    document = pilot.full_catalog(base) if args.catalog == "full" else pilot.subset_catalog(base)
    catalog = Catalog(document, "<built from the Uncertis copy>")
    u = pilot.load_uncertis(base)
    plain = {k: pilot.encode(v) for k, v in pilot.plain_workflow(u).items()}
    names = list(plain)
    calls = pilot.hidden_calls(u, document)
    rows: dict[str, Any] = {}
    identical = True
    for mode, observe in (("default", False), ("observe_calls", True)):
        session, values = traced(u, catalog, observe)
        identical &= {k: pilot.encode(v) for k, v in values.items()} == plain
        lineage = pilot.lineage_summary(session, names)
        missed = pilot.missed_methods(lineage, calls)
        rows[mode] = {
            "missed_methods": missed,
            "outputs_missing_a_method": sum(bool(v) for k, v in missed.items() if k in names),
            "methods": {k: lineage[k]["methods"] for k in names},
            "known_sources": {k: lineage[k]["known_sources"] for k in names},
            "trace_complete": {k: lineage[k]["trace_complete"] for k in names},
        }
    report = {
        "schema": "ykn-uncertis-observe/1",
        "command": f"python benchmarks/uncertis_observe.py --catalog {args.catalog} "
        f"--repeats {args.repeats}",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor": platform.processor(),
        "catalog_digest": document["digest"],
        "hidden_calls": calls,
        "bit_identical": identical,
        "sessions": rows,
        "timing": timing(u, catalog, args.repeats),
    }
    text = json.dumps(report, indent=2, sort_keys=True)
    print(text)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0 if identical else 1


if __name__ == "__main__":
    raise SystemExit(main())
