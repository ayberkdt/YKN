"""Draw the functions of the second trial and put a slip into half of them.

    python pool.py frame.json WORK PYTHON --output trial.json --files FILES

The packages are those of the frame with at least a thousand stars and at least sixty functions
that stand alone: they can be taken out with ``single.py``, hold three operations or more and have a
docstring. From each package eight functions are drawn that return numbers for plain numbers. The
first four get a slip that changes these numbers. Nothing here looks at what YKN says.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import warnings
from pathlib import Path
from typing import Any, Final

from edits import functions, own_code
from outcome import KEPT, NEEDED, agree, numbers
from runnable import VALID, again, steady
from single import NotAlone, Package, alone
from slips import draw

SEED: Final = 20261230
STARS: Final = 1000
ENOUGH: Final = 60
PER_PACKAGE: Final = 8
SET: Final = 24
OPERATIONS: Final = 3
TOLD: Final = 40
SLIPS: Final = 30


def candidates(tree: Path) -> list[tuple[str, str, str]]:
    """File, name and small file of every function of a package that stands alone."""
    package = Package(tree)
    kinds = ast.Add | ast.Sub | ast.Mult | ast.Div | ast.Pow
    out = []
    for file in sorted(tree.rglob("*.py")):
        path = file.relative_to(tree).as_posix()
        if not own_code(path):
            continue
        try:
            found = functions(ast.parse(file.read_bytes()))
        except (SyntaxError, ValueError):
            continue
        for name, node in found.items():
            many = sum(isinstance(n, ast.BinOp) and isinstance(n.op, kinds) for n in ast.walk(node))
            if many < OPERATIONS or len(ast.get_docstring(node) or "") < TOLD:
                continue
            try:
                out.append((path, name, alone(package, path, name)))
            except (NotAlone, RecursionError):
                continue
    return out


def works(python: Path, file: Path, name: str) -> dict[str, Any] | None:
    """What a function returns, when it returns numbers for plain numbers."""
    now = steady(python, file, name)
    return None if "failed" in now or len(now["valid"]) < VALID else now


def slipped(
    python: Path, file: Path, name: str, now: dict[str, Any], rng: random.Random
) -> dict[str, Any] | None:
    """The first slip that changes the numbers, written into the file."""
    source = file.read_text(encoding="utf-8")
    function = functions(ast.parse(source))[name]
    assert isinstance(function, ast.FunctionDef)
    for count, (slip, text) in enumerate(draw(function, source, rng)):
        if count == SLIPS:
            break
        file.write_text(text, encoding="utf-8")
        other = again(python, file, name, now["inputs"])
        if "failed" in other:
            continue
        apart = [
            i
            for i in now["valid"]
            if numbers(other["outputs"][i]) and not agree(now["outputs"][i], other["outputs"][i])
        ]
        if len(apart) < NEEDED:
            continue
        told = set(apart)
        kept = apart[:KEPT] + [i for i in now["valid"] if i not in told][:KEPT]
        return {
            "mistake": True,
            "slip": {"kind": slip.kind, "old": slip.old, "new": slip.new},
            "inputs": [now["inputs"][i] for i in kept],
            "outputs": [now["outputs"][i] for i in kept],
            "wrong": [other["outputs"][i] for i in kept],
            "apart": min(len(apart), KEPT),
        }
    file.write_text(source, encoding="utf-8")
    return None


def main() -> None:
    """Draw, slip and write."""
    warnings.simplefilter("ignore")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("python", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--files", type=Path, required=True)
    given = parser.parse_args()
    given.files.mkdir(parents=True)
    rng = random.Random(SEED)
    everything: list[dict[str, Any]] = []
    for item in sorted(
        json.loads(given.frame.read_text())["repositories"], key=lambda r: str(r["repository"])
    ):
        package = item["repository"].replace("/", "__")
        tree = given.work / package / "tree"
        if item["stars"] < STARS or not tree.exists():
            continue
        found = candidates(tree)
        if len(found) < ENOUGH:
            continue
        rng.shuffle(found)
        chosen: list[dict[str, Any]] = []
        for path, name, text in found:
            if len(chosen) == PER_PACKAGE:
                break
            file = given.files / f"{package}_{len(chosen)}.py"
            file.write_text(f"# From {item['repository']}, {path}\n\n{text}", encoding="utf-8")
            now = works(given.python, file, name)
            if now is None:
                continue
            about = {
                "package": package, "path": path, "function": name, "file": file.name,
                "head": json.loads((given.work / package / "cases.json").read_text())["head"],
            }  # fmt: skip
            wanted = sum(one["mistake"] for one in chosen) < PER_PACKAGE // 2
            right = file.read_text(encoding="utf-8")
            slip = slipped(given.python, file, name, now, rng) if wanted else None
            if slip is not None:
                file.with_name(f"right_{file.name}").write_text(right, encoding="utf-8")
            elif wanted:
                continue
            else:
                some = now["valid"][: 2 * KEPT]
                slip = {
                    "mistake": False,
                    "inputs": [now["inputs"][i] for i in some],
                    "outputs": [now["outputs"][i] for i in some],
                }
            chosen.append({**about, **slip})
        everything += chosen
        print(package, len(found), "stand alone,", len(chosen), "drawn", flush=True)
    rng.shuffle(everything)
    for number, one in enumerate(everything):
        one["id"] = f"f{number + 1:03d}"
        one["set"] = number // SET + 1
    given.output.write_text(json.dumps(everything, indent=1) + "\n")
    print(len(everything), "functions,", sum(one["mistake"] for one in everything), "with a slip")


if __name__ == "__main__":
    main()
