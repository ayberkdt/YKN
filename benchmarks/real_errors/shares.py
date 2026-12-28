"""How many of the corrections were corrections of a wrong computation, and who saw them.

    python shares.py history.json labels.json keys.json

The letters come from the reader of a random sample (``packet.py --sample``). The share of ``A`` in
the sample estimates how many real mistakes there are among all corrections, with the exact
(Clopper-Pearson) 95% interval of a binomial share. What YKN caught outside of the sample was read
as well and is told apart: it says nothing about the shares.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any


def _tail(count: int, of: int, share: float) -> float:
    """The chance of at least ``count`` successes."""
    if share in (0.0, 1.0):
        return float(share == 1.0 or count == 0)
    yes, no = math.log(share), math.log1p(-share)
    ways = (
        math.lgamma(of + 1) - math.lgamma(k + 1) - math.lgamma(of - k + 1) for k in range(of + 1)
    )
    each = [way + k * yes + (of - k) * no for k, way in enumerate(ways)]
    return math.fsum(math.exp(own) for own in each[count:])


def _root(function: Callable[[float], float], goal: float) -> float:
    """Where a rising function of a share reaches a value."""
    low, high = 0.0, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if function(middle) < goal else (low, middle)
    return (low + high) / 2


def interval(count: int, of: int) -> tuple[float, float]:
    """The exact 95% interval of a share."""
    low = 0.0 if count == 0 else _root(lambda p: _tail(count, of, p), 0.025)
    high = 1.0 if count == of else _root(lambda p: _tail(count + 1, of, p), 0.975)
    return low, high


def said(count: int, of: int) -> str:
    """A share with its interval, as a line of a report."""
    low, high = interval(count, of)
    return f"{count} of {of}, {100 * count / of:.1f}% [{100 * low:.1f}, {100 * high:.1f}]"


def main() -> None:
    """Print the shares."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    for name in ("history", "labels", "keys"):
        parser.add_argument(name, type=Path)
    given = parser.parse_args()
    rows: list[dict[str, Any]] = json.loads(given.history.read_text())
    labels = json.loads(given.labels.read_text())
    keys = json.loads(given.keys.read_text())
    if labels.keys() != keys.keys() or not set(labels.values()) <= {"A", "B", "C"}:
        raise SystemExit("every item needs one letter")
    by = {(row["package"], row["number"]): row for row in rows}
    drawn = {n: letter for n, letter in labels.items() if "added" not in keys[n][3:]}
    real = [by[(keys[n][0], keys[n][1])] for n, letter in drawn.items() if letter == "A"]
    print("letters:", dict(sorted(Counter(drawn.values()).items())))
    print("a wrong computation was corrected:", said(len(real), len(drawn)))
    low, high = interval(len(real), len(drawn))
    share = len(real) / len(drawn)
    print(f"  of all {len(rows)}: about {share * len(rows):.0f}", end=" ")
    print(f"[{low * len(rows):.0f}, {high * len(rows):.0f}]")

    def caught(row: dict[str, Any]) -> bool:
        return row.get("wrong") == "differs" and row.get("now") != "differs"

    def asked(row: dict[str, Any]) -> bool:
        return bool(row.get("slips"))

    def formula(row: dict[str, Any]) -> bool:
        return row.get("wrong") not in (None, "no formula")

    for name, own in (("caught by ykn docs", caught), ("asked about by ykn slips", asked)):
        every = [row for row in rows if own(row)]
        given_to = {tuple(keys[n][:2]): letter for n, letter in labels.items()}
        letters = Counter(given_to.get((row["package"], row["number"]), "?") for row in every)
        print(f"{name}, among all: {len(every)}", dict(sorted(letters.items())))
    print("of the real mistakes in the sample")
    print("  caught by ykn docs:", said(sum(map(caught, real)), len(real)))
    print("  asked about by ykn slips:", said(sum(map(asked, real)), len(real)))
    either = sum(caught(row) or asked(row) for row in real)
    print("  by one of the two:", said(either, len(real)))
    print("  with a formula in the docstring:", said(sum(map(formula, real)), len(real)))
    readable = sum(bool(row.get("readable")) for row in real)
    print("  read by ykn read:", said(readable, len(real)))
    partly = sum(bool(row.get("in_part")) for row in real)
    print("  read at least in part:", said(partly, len(real)))
    print("  another word of the linter:", said(sum(bool(r["linter"]) for r in real), len(real)))
    print("  its rules:", dict(Counter(code for r in real for code in r["linter"]).most_common()))


if __name__ == "__main__":
    main()
