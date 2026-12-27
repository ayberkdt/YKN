"""Draw the functions of the trial: mistakes, right functions beside them, and the sets.

    python draw.py WORK ENVIRONMENT labels.json keys.json --output trial.json [--mistakes 40]

``labels.json`` is what the reader decided: ``{"1": "A", ...}``. Only ``A`` is used, one mistake for
a function and at most three for a package; the same mistake in a copy of a package counts once.
For every mistake a function of the same package is drawn that no correction in its history has
touched, from the same file when there is one. All of them are shuffled and cut into sets. Nothing
here looks at what YKN says about a function.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import warnings
from pathlib import Path
from typing import Any, Final

from edits import Function, functions, own_code
from outcome import KEPT
from packet import kept
from runnable import VALID, module_of, steady

SEED: Final = 20261228
PER_PACKAGE: Final = 3
SET: Final = 16
#: Operations that a function has to hold to stand beside a mistake.
OPERATIONS: Final = 2


def operations(function: Function) -> int:
    """How many additions, products, quotients and powers a function holds."""
    kinds = ast.Add | ast.Sub | ast.Mult | ast.Div | ast.Pow
    return sum(isinstance(n, ast.BinOp) and isinstance(n.op, kinds) for n in ast.walk(function))


def right_ones(here: Path, first: str, rng: random.Random) -> list[tuple[str, str]]:
    """File and name of functions that no correction has touched, those of one file first."""
    data = json.loads((here / "cases.json").read_text())
    touched = set(data["touched"])
    near, far = [], []
    for file in sorted((here / "tree").rglob("*.py")):
        path = file.relative_to(here / "tree").as_posix()
        if not own_code(path):
            continue
        try:
            found = functions(ast.parse(file.read_text(encoding="utf-8")))
        except (SyntaxError, ValueError, OSError):
            continue
        for name, function in found.items():
            if name not in touched and operations(function) >= OPERATIONS:
                (near if path == first else far).append((path, name))
    rng.shuffle(near)
    rng.shuffle(far)
    return near + far


def beside(
    here: Path, environment: Path, first: str, taken: set[tuple[str, str, str]], rng: random.Random
) -> dict[str, Any] | None:
    """The first of the right functions that returns numbers for plain numbers."""
    for path, name in right_ones(here, first, rng)[:60]:
        if (here.name, path, name) in taken:
            continue
        root, module = module_of(here / "tree", path)
        now = steady(environment, root, module, name)
        if "failed" in now or len(now["valid"]) < VALID:
            continue
        some = now["valid"][: 2 * KEPT]
        return {
            "package": here.name,
            "path": path,
            "function": name,
            "module": module,
            "mistake": False,
            "inputs": [now["inputs"][i] for i in some],
            "outputs": [now["outputs"][i] for i in some],
        }
    return None


def main() -> None:
    """Draw and write the trial."""
    warnings.simplefilter("ignore")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("environment", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("keys", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mistakes", type=int, default=40)
    given = parser.parse_args()
    labels = json.loads(given.labels.read_text())
    keys = json.loads(given.keys.read_text())
    if labels.keys() != keys.keys() or not set(labels.values()) <= {"A", "B", "C"}:
        raise SystemExit("every item needs one letter")
    mistakes = {tuple(keys[n]) for n, letter in labels.items() if letter == "A"}
    rng = random.Random(SEED)
    pool = [
        c for c in kept(given.work) if (c[0].name, c[1]["number"], c[1]["function"]) in mistakes
    ]
    rng.shuffle(pool)
    chosen: list[dict[str, Any]] = []
    count: dict[str, int] = {}
    taken: set[tuple[str, str, str]] = set()
    copies: set[tuple[str, str, str]] = set()
    for here, case, found in pool:
        name = (here.name, case["today"], case["function"])
        copy = (case["function"], str(case["before"]), str(case["after"]))
        full = count.get(here.name, 0) == PER_PACKAGE or len(chosen) == given.mistakes
        if name in taken or copy in copies or full:
            continue
        taken.add(name)
        copies.add(copy)
        count[here.name] = count.get(here.name, 0) + 1
        chosen.append(
            {
                "package": here.name,
                "path": case["today"],
                "function": case["function"],
                "module": found["module"],
                "mistake": True,
                "commit": case["commit"],
                "number": case["number"],
                "apart": found["apart"],
                "inputs": found["inputs"],
                "outputs": found["outputs"],
                "wrong": found["wrong"],
            }
        )
    beside_them: list[dict[str, Any]] = []
    places = [given.work / item["package"] for item in chosen]
    for item, home in zip(list(chosen), places, strict=True):
        for here in [home, *rng.sample(places, len(places))]:
            other = beside(
                here, given.environment, item["path"] if here == home else "", taken, rng
            )
            if other is not None:
                taken.add((here.name, other["path"], other["function"]))
                beside_them.append(other)
                print(item["function"], "beside", other["package"], other["function"], flush=True)
                break
    everything = chosen + beside_them
    rng.shuffle(everything)
    for number, item in enumerate(everything):
        item["id"] = f"f{number + 1:02d}"
        item["set"] = number // SET + 1
    given.output.write_text(json.dumps(everything, indent=1) + "\n")
    sets = max((item["set"] for item in everything), default=0)
    print(len(chosen), "mistakes,", len(beside_them), "right functions,", sets, "sets")


if __name__ == "__main__":
    main()
