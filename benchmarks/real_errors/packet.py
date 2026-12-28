"""What the reader sees who decides which corrections were corrections of a wrong computation.

    python packet.py WORK --output packet.md --keys keys.json
    python packet.py WORK --sample 200 --also history.json --output packet.md --keys keys.json

Without ``--sample`` these are the corrections that change the numbers. With it they are drawn from
all corrections that could be put back, and those that YKN would have caught are put among them.
The reader gets the message of the commit, the change inside the function, in the direction of the
correction, and the documentation that the function has today. Names of repositories, authors and
anything about YKN are left out. The order is random. ``keys.json`` tells which number is which, and
which ones were not drawn but added.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import random
from pathlib import Path
from typing import Any, Final

from edits import functions

SEED: Final = 20261227
MESSAGE: Final = 700
DOCUMENTATION: Final = 1500
RUBRIC: Final = """# Which of these corrections corrected a wrong computation?

Each item is a change that was made to one function of a scientific Python package, with the message
of its author. Lines with `-` were there before, lines with `+` came in their place. Give every item
one letter:

- `A`: the old code computed a wrong result and the new code corrects it: a wrong formula,
  coefficient, sign, exponent, factor, unit conversion, index, variable or condition. Somebody who
  knows the subject and reads the function, its documentation and the sources that it names would
  call the old result a mistake.
- `B`: anything else: another convention, definition, default, unit or interface; a better
  approximation, accuracy, stability or speed; a tuned parameter; the treatment of missing, invalid
  or special input; following a change elsewhere; a change nobody explains and that does not show
  itself to be the correction of a mistake.
- `C`: it cannot be told.

Judge the change that you see and not the message alone: a message can speak of something else.
"""


def _function_text(source: str, name: str) -> list[str]:
    node = functions(ast.parse(source))[name]
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return source.splitlines()[first - 1 : node.end_lineno]


def item(number: int, case: dict[str, Any], here: Path) -> str:
    """One correction as the reader sees it."""
    now = (here / f"{case['number']}.now.py").read_text(encoding="utf-8")
    wrong = (here / f"{case['number']}.wrong.py").read_text(encoding="utf-8")
    change = difflib.unified_diff(
        _function_text(wrong, case["function"]), _function_text(now, case["function"]),
        n=4, lineterm="",
    )  # fmt: skip
    lines = [line for line in change if not line.startswith(("---", "+++"))]
    told = ast.get_docstring(functions(ast.parse(now))[case["function"]]) or "(none)"
    return "\n".join(
        [
            f"## {number}",
            "",
            f"Function `{case['function']}`. Message of the author:",
            "",
            *("> " + line for line in case["message"][:MESSAGE].splitlines()),
            "",
            "```diff",
            *lines[:120],
            "```",
            "",
            "Documentation of the function today:",
            "",
            "```text",
            told[:DOCUMENTATION].replace("```", "'''"),
            "```",
            "",
        ]
    )


def kept(work: Path) -> list[tuple[Path, dict[str, Any], dict[str, Any]]]:
    """The cases that change numbers: directory, what is known of the commit, inputs and outputs."""
    out = []
    for file in sorted(work.glob("*/cases.json")):
        for case in json.loads(file.read_text())["cases"]:
            found = file.parent / "alone" / f"{case['number']}.json"
            if found.exists():
                answer = json.loads(found.read_text())
                if "inputs" in answer:
                    out.append((file.parent, case, answer))
    return out


def sampled(
    work: Path, count: int, history: Path, seed: int
) -> tuple[list[tuple[Path, dict[str, Any]]], list[tuple[Path, dict[str, Any]]]]:
    """A random sample of all corrections, and the others that YKN would have caught."""
    everything = [
        (file.parent, case)
        for file in sorted(work.glob("*/cases.json"))
        for case in json.loads(file.read_text())["cases"]
    ]
    chosen = random.Random(seed).sample(everything, min(count, len(everything)))
    there = {(here.name, case["number"]) for here, case in chosen}
    caught = {
        (row["package"], row["number"])
        for row in json.loads(history.read_text())
        if (row.get("wrong") == "differs" and row.get("now") != "differs") or row.get("slips")
    }
    more = [(h, c) for h, c in everything if (h.name, c["number"]) in caught - there]
    return chosen, more


def main() -> None:
    """Write the packet and the keys."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keys", type=Path, required=True)
    parser.add_argument("--sample", type=int, default=0)
    parser.add_argument("--also", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    given = parser.parse_args()
    added: list[tuple[Path, dict[str, Any]]] = []
    if given.sample:
        drawn, added = sampled(given.work, given.sample, given.also, given.seed)
        cases = drawn + added
    else:
        cases = [(here, case) for here, case, _ in kept(given.work)]
    random.Random(given.seed).shuffle(cases)
    text = [RUBRIC]
    keys = {}
    for number, (here, case) in enumerate(cases, 1):
        text.append(item(number, case, here))
        how = "added" if (here, case) in added else "drawn"
        keys[number] = [here.name, case["number"], case["function"], how]
    given.output.write_text("\n".join(text), encoding="utf-8")
    given.keys.write_text(json.dumps(keys, indent=1) + "\n")
    print(len(cases), "items,", len("\n".join(text)), "characters")


if __name__ == "__main__":
    main()
