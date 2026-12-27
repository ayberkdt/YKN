"""What YKN says of the docstrings of packages that it has never seen, and whether that is true.

    python today.py run WORK --ykn ENV/bin/ykn --output today.json [--from 0 --to 50]
    python today.py packet WORK today.json --output packet.md --keys keys.json
    python today.py join today.json labels.json keys.json

``run`` asks ``ykn docs`` about every whole package as it is today. Nothing of a package is run.
``packet`` draws answers for a reader: up to sixty for which YKN says ``differs`` and as many for
which it says ``same``, in random order. The reader sees the function, its documentation and the
equation, and is asked whether the code computes it. That there is a program behind the question,
and what it said, the reader is not told. ``join`` puts the two side by side.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Final

from shares import said

SEED: Final = 20261231
SECONDS: Final = 900
EACH: Final = 60
LINES: Final = 160
RUBRIC: Final = """# Does the code compute the equation?

Each item shows a function of a scientific Python package and one equation from its documentation.
Decide whether the function computes this equation, as what it returns or as one of the results on
the way, for the inputs that it is meant for. Give every item one letter:

- `Y`: yes. Other names, an equivalent way of writing it, units that the documentation explains and
  constants that differ in their last digits do not matter.
- `N`: no. The code computes something else than the equation says: another factor, sign, exponent,
  term, constant, function or variable, and nothing in the documentation explains it. It does not
  matter which of the two is wrong.
- `U`: it cannot be decided from what is shown, or the equation is not about what this function
  computes: general theory, a definition of something else, a condition, an example.

Work it out for every item; do not go by how likely a mistake is.
"""


def run(work: Path, ykn: Path, output: Path, first: int, last: int | None) -> None:
    """Ask about whole packages."""
    done: dict[str, Any] = json.loads(output.read_text()) if output.exists() else {}
    places = [f.parent for f in sorted(work.glob("*/cases.json")) if (f.parent / "tree").exists()]
    for here in places[first:last]:
        if here.name in done:
            continue
        try:
            answer = subprocess.run(
                [str(ykn), "docs", "--project", str(here / "tree"), "--json"],
                capture_output=True, timeout=SECONDS, check=False,
            )  # fmt: skip
            found = json.loads(answer.stdout)
            done[here.name] = {"functions": found["functions"], "exit": answer.returncode}
        except subprocess.TimeoutExpired:
            done[here.name] = {"failed": "too slow"}
        except (ValueError, KeyError):
            done[here.name] = {"failed": answer.stderr.decode("utf-8", "replace")[-300:]}
        output.write_text(json.dumps(done) + "\n")
    every = [f for one in done.values() for f in one.get("functions", [])]
    print(len(done), "packages,", len(every), "functions with a formula")
    print(dict(Counter(f["verdict"] for f in every).most_common()))
    print("failed:", {name: one["failed"] for name, one in done.items() if "failed" in one})


def _shown(tree: Path, function: dict[str, Any]) -> str:
    """The function and the functions of its file that it calls."""
    source = (tree / function["path"]).read_bytes().decode("utf-8")
    lines = source.splitlines()
    module = ast.parse(source)
    named = {n.name: n for n in module.body if isinstance(n, ast.FunctionDef)}
    own = next(
        n
        for n in ast.walk(module)
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.lineno == function["line"]
    )
    called = {n.id for n in ast.walk(own) if isinstance(n, ast.Name)} & named.keys() - {own.name}
    parts = [named[name] for name in sorted(called)] + [own]
    text = "\n\n".join("\n".join(lines[p.lineno - 1 : p.end_lineno]) for p in parts)
    return "\n".join(text.splitlines()[-LINES:])


def packet(work: Path, today: Path, output: Path, keys: Path) -> None:
    """Draw the answers and write what the reader sees."""
    rng = random.Random(SEED)
    drawn = []
    for verdict in ("differs", "same"):
        found = [
            (package, function)
            for package, one in sorted(json.loads(today.read_text()).items())
            for function in one.get("functions", [])
            if function["verdict"] == verdict
        ]
        drawn += [(verdict, *one) for one in rng.sample(found, min(EACH, len(found)))]
    rng.shuffle(drawn)
    text, key = [RUBRIC], {}
    for number, (verdict, package, function) in enumerate(drawn, 1):
        equations = [e for e in function["equations"] if e["verdict"] == verdict]
        equation = rng.choice(equations)
        shown = _shown(work / package / "tree", function).replace("```", "'''")
        text.append(
            f"## {number}\n\nEquation: `{equation['text']}` (line {equation['line']} of the file)"
            f"\n\n```python\n{shown}\n```\n"
        )
        key[number] = [package, function["symbol"], verdict, equation["text"]]
    output.write_text("\n".join(text), encoding="utf-8")
    keys.write_text(json.dumps(key, indent=1) + "\n")
    print(Counter(v for v, _, _ in drawn), len("\n".join(text)), "characters")


def join(today: Path, labels: Path, keys: Path) -> None:
    """What the reader says of the answers of YKN."""
    letters, key = json.loads(labels.read_text()), json.loads(keys.read_text())
    if letters.keys() != key.keys() or not set(letters.values()) <= {"Y", "N", "U"}:
        raise SystemExit("every item needs one letter")
    for verdict, right in (("differs", "N"), ("same", "Y")):
        given = [letters[n] for n, one in key.items() if one[2] == verdict]
        print(
            verdict,
            dict(Counter(given)),
            "the reader agrees:",
            said(given.count(right), len(given)),
        )
    for number, (package, symbol, verdict, equation) in key.items():
        if letters[number] != {"differs": "N", "same": "Y"}[verdict]:
            print(
                f"  {number} {letters[number]} for {verdict}: {package} {symbol}: {equation[:90]}"
            )


def main() -> None:
    """One of the three steps."""
    sys.setrecursionlimit(10_000)
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("run")
    one.add_argument("work", type=Path)
    one.add_argument("--ykn", type=Path, required=True)
    one.add_argument("--output", type=Path, required=True)
    one.add_argument("--from", type=int, default=0, dest="first")
    one.add_argument("--to", type=int)
    two = steps.add_parser("packet")
    two.add_argument("work", type=Path)
    two.add_argument("today", type=Path)
    two.add_argument("--output", type=Path, required=True)
    two.add_argument("--keys", type=Path, required=True)
    three = steps.add_parser("join")
    for name in ("today", "labels", "keys"):
        three.add_argument(name, type=Path)
    given = parser.parse_args()
    if given.step == "run":
        run(given.work, given.ykn, given.output, given.first, given.to)
    elif given.step == "packet":
        packet(given.work, given.today, given.output, given.keys)
    else:
        join(given.today, given.labels, given.keys)


if __name__ == "__main__":
    main()
