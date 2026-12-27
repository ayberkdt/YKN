"""What YKN says by itself, without an agent, about the functions of the trial.

    python alone.py trial.json WORK --ykn ENV/bin/ykn --output alone.json

``ykn docs`` compares the formula in a docstring with the code. For every mistake it is asked twice,
with the mistake and with the correction, and for every right function once. ``ykn read`` is asked
whether it can read the function at all. A mistake is seen when the answer is ``differs`` with the
mistake in the code; ``differs`` for a right function is a false alarm.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Final

from task import _put, strip

SECONDS: Final = 300


def ask(ykn: Path, tree: Path, *words: str) -> dict[str, Any] | None:
    """One question to YKN; None when it gives no answer that can be read."""
    try:
        done = subprocess.run(
            [str(ykn), *words, "--project", str(tree), "--json"],
            capture_output=True, timeout=SECONDS, check=False,
        )  # fmt: skip
        found: dict[str, Any] = json.loads(done.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        return None
    return {**found, "exit": done.returncode}


def verdict(ykn: Path, tree: Path, item: dict[str, Any]) -> str:
    """The word of ``ykn docs`` for one function: ``no formula`` when it names none."""
    for name in (f"{item['module']}.{item['function']}", item["path"]):
        found = ask(ykn, tree, "docs", name)
        for one in (found or {}).get("functions", []):
            if one["symbol"].rpartition(".")[2] == item["function"]:
                return str(one["verdict"])
        if found is not None and found["exit"] == 0:
            return "no formula"
    return "no formula"


def readable(ykn: Path, tree: Path, item: dict[str, Any]) -> bool:
    """Whether ``ykn read`` gives a formula for the function."""
    found = ask(ykn, tree, "read", f"{item['module']}.{item['function']}")
    return found is not None and found["exit"] == 0


def main() -> None:
    """Ask for every function."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--ykn", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    given = parser.parse_args()
    rows = []
    for item in json.loads(given.trial.read_text()):
        here = given.work / item["package"]
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory) / "package"
            shutil.copytree(here / "tree", tree, symlinks=True)
            strip(tree, inside=True)
            row = {
                "id": item["id"], "package": item["package"], "function": item["function"],
                "mistake": item["mistake"], "right": verdict(given.ykn, tree, item),
                "readable": readable(given.ykn, tree, item),
            }  # fmt: skip
            if item["mistake"]:
                _put(item, here, tree)
                row["wrong"] = verdict(given.ykn, tree, item)
        rows.append(row)
        print(row, flush=True)
    given.output.write_text(json.dumps(rows, indent=1) + "\n")
    wrong = Counter(str(row["wrong"]) for row in rows if row["mistake"])
    right = Counter(str(row["right"]) for row in rows)
    print("with the mistake:", dict(wrong))
    print("right code:", dict(right))
    print("read:", sum(bool(row["readable"]) for row in rows), "of", len(rows))


if __name__ == "__main__":
    main()
