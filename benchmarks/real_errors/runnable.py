"""Which of the mistakes make a function return other numbers for plain numbers.

    python runnable.py WORK PYTHON [--from 0 --to 200]

The function is taken out of its package with ``single.py`` and nothing else of the package is run.
Both versions get the same random arguments. A case is kept when the newest version returns the same
finite numbers twice for at least ten of the arguments, and the version with the mistake returns
other finite numbers for at least five. Thirty arguments are written down for the scoring; at most
half of them tell the two apart.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import subprocess
import tempfile
import warnings
from collections import Counter
from pathlib import Path
from typing import Any, Final

from outcome import KEPT, NEEDED, agree, numbers
from single import NotAlone, Package, alone

TRIES: Final = 1200
SEED: Final = 20261227
SECONDS: Final = 240
VALID: Final = 10


def run(python: Path, file: Path, function: str, *more: str) -> dict[str, Any]:
    """One process of ``probe.py`` for a function in a file of its own."""
    command = [
        str(python), "-W", "ignore", str(Path(__file__).with_name("probe.py")),
        "--root", str(file.parent), "--module", file.stem, "--function", function, *more,
    ]  # fmt: skip
    try:
        done = subprocess.run(command, capture_output=True, timeout=SECONDS, check=False)
        answer: dict[str, Any] = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        return {"failed": "too slow"}
    except ValueError:
        return {"failed": "no answer"}
    return answer


def again(python: Path, file: Path, function: str, inputs: list[Any], *more: str) -> dict[str, Any]:
    """The function with inputs that were written down."""
    with tempfile.NamedTemporaryFile("w", suffix=".json") as kept:
        json.dump(inputs, kept)
        kept.flush()
        return run(python, file, function, "--inputs", kept.name, *more)


def steady(python: Path, file: Path, function: str) -> dict[str, Any]:
    """What the newest version returns: inputs, outputs and which of them count.

    A function that returns something else in a second run, with other dice, is left out.
    """
    first = run(python, file, function, "--invent", str(TRIES), "--seed", str(SEED))
    if "failed" in first or sum(map(numbers, first["outputs"])) < VALID:
        return {"valid": [], **first}
    second = again(python, file, function, first["inputs"], "--dice", "1")
    if "failed" in second:
        return second
    pairs = list(zip(first["outputs"], second["outputs"], strict=True))
    if any(numbers(a) and not agree(a, b) for a, b in pairs):
        return {"failed": "does not return the same twice"}
    first["valid"] = [i for i, (a, _) in enumerate(pairs) if numbers(a)]
    return first


def compare(python: Path, now: Path, wrong: Path, function: str) -> dict[str, Any]:
    """Whether a mistake changes the numbers, with the inputs to keep."""
    right = steady(python, now, function)
    if "failed" in right:
        return {"why": right["failed"]}
    if len(right["valid"]) < VALID:
        return {"why": "no numbers for plain numbers"}
    other = again(python, wrong, function, right["inputs"])
    if "failed" in other:
        return {"why": "with the mistake: " + other["failed"]}
    apart = [
        i
        for i in right["valid"]
        if numbers(other["outputs"][i]) and not agree(right["outputs"][i], other["outputs"][i])
    ]
    if len(apart) < NEEDED:
        return {"why": "the numbers do not change"}
    told = set(apart)
    rest = [i for i in right["valid"] if i not in told]
    kept = apart[:KEPT] + rest[:KEPT]
    return {
        "inputs": [right["inputs"][i] for i in kept],
        "outputs": [right["outputs"][i] for i in kept],
        "wrong": [other["outputs"][i] for i in kept],
        "apart": min(len(apart), KEPT),
    }


def one(task: tuple[Path, Path, dict[str, Any]]) -> dict[str, Any]:
    """One case, or what was found for it before."""
    warnings.simplefilter("ignore")
    here, python, case = task
    number, function = case["number"], case["function"]
    file = here / "alone" / f"{number}.json"
    if file.exists():
        answer: dict[str, Any] = json.loads(file.read_text())
        return answer
    file.parent.mkdir(exist_ok=True)
    package = Package(here / "tree")
    now, wrong = file.with_name(f"now_{number}.py"), file.with_name(f"wrong_{number}.py")
    try:
        text = (here / f"{number}.wrong.py").read_bytes().decode("utf-8")
        now.write_text(alone(package, case["today"], function), encoding="utf-8")
        wrong.write_text(alone(package, case["today"], function, text), encoding="utf-8")
        found = compare(python, now, wrong, function)
    except NotAlone as error:
        found = {"why": f"not alone: {error}"}
    answer = {"number": number, "function": function, **found}
    file.write_text(json.dumps(answer) + "\n")
    return answer


def main() -> None:
    """Go through the cases, or through some of them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("python", type=Path)
    parser.add_argument("--from", type=int, default=0, dest="first")
    parser.add_argument("--to", type=int)
    given = parser.parse_args()
    tasks = [
        (file.parent, given.python, case)
        for file in sorted(given.work.glob("*/cases.json"))
        for case in json.loads(file.read_text())["cases"]
    ][given.first : given.to]
    why: Counter[str] = Counter()
    with multiprocessing.Pool(2) as pool:
        for answer in pool.imap_unordered(one, tasks):
            why["kept" if "inputs" in answer else answer["why"].split(":")[0]] += 1
    print(len(tasks), dict(why.most_common()))


if __name__ == "__main__":
    main()
