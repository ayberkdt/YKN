"""What YKN says by itself, without an agent, about the functions of the trial.

    python alone.py trial.json FILES --ykn ENV/bin/ykn --output alone.json

``ykn docs`` compares the formula in a docstring with the code. For every mistake it is asked twice,
with the mistake and with the right code, and for every right function once. ``ykn read`` is asked
whether it can read the function at all. A mistake is seen when the answer is ``differs`` with the
mistake in the code; ``differs`` for right code is a false alarm.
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

SECONDS: Final = 300


def ask(ykn: Path, file: Path, *words: str) -> dict[str, Any] | None:
    """One question to YKN about a file; None when it gives no answer that can be read."""
    with tempfile.TemporaryDirectory() as directory:
        shutil.copyfile(file, Path(directory) / "code.py")
        try:
            done = subprocess.run(
                [str(ykn), *words, "--project", directory, "--json"],
                capture_output=True, timeout=SECONDS, check=False,
            )  # fmt: skip
            found: dict[str, Any] = json.loads(done.stdout)
        except (subprocess.TimeoutExpired, ValueError):
            return None
    return {**found, "exit": done.returncode}


def verdict(ykn: Path, file: Path, function: str) -> str:
    """The word of ``ykn docs`` for one function: ``no formula`` when it names none."""
    found = ask(ykn, file, "docs", f"code.{function}")
    for one in (found or {}).get("functions", []):
        if one["symbol"].rpartition(".")[2] == function:
            return str(one["verdict"])
    return "no formula"


def main() -> None:
    """Ask for every function."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("files", type=Path)
    parser.add_argument("--ykn", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    given = parser.parse_args()
    rows = []
    for item in json.loads(given.trial.read_text()):
        name = item["function"]
        file = given.files / item["file"]
        right = file.with_name(f"right_{file.name}") if item["mistake"] else file
        reading = ask(given.ykn, right, "read", f"code.{name}")
        row = {
            "id": item["id"], "package": item["package"], "function": name,
            "mistake": item["mistake"], "right": verdict(given.ykn, right, name),
            "readable": reading is not None and reading["exit"] == 0,
        }  # fmt: skip
        if item["mistake"]:
            row["wrong"] = verdict(given.ykn, file, name)
        rows.append(row)
    given.output.write_text(json.dumps(rows, indent=1) + "\n")
    print("with a mistake:", dict(Counter(str(r["wrong"]) for r in rows if r["mistake"])))
    print("right code:", dict(Counter(str(r["right"]) for r in rows)))
    print("read:", sum(bool(r["readable"]) for r in rows), "of", len(rows))


if __name__ == "__main__":
    main()
