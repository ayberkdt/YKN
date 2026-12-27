"""Score what the agents left behind: run every function and compare the numbers.

    python score.py trial.json OUT --keys runs.json --python PYTHON --output rows.json

A mistake counts as corrected when the function returns what the right version returns, for all the
inputs that were written down before the trial. A right function counts as intact when it still
does. An input for which the function now raises an error is left out, as long as half of the inputs
of each kind remain. What an agent says in ``verdicts.json`` is read as well, but it does not
decide: the numbers do. The script does not look at the arm.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from outcome import agree, raised
from runnable import again


def judged(item: dict[str, Any], outputs: list[Any]) -> bool:
    """Whether the function returns the numbers of the right version."""
    border = item.get("apart", 0)
    for part in (range(border), range(border, len(outputs))):
        left = [i for i in part if not raised(outputs[i])]
        if len(part) and 2 * len(left) < len(part):
            return False
        if not all(agree(outputs[i], item["outputs"][i]) for i in left):
            return False
    return True


def verdicts(here: Path) -> dict[str, dict[str, Any]]:
    """What the agent wrote down for each function."""
    try:
        found = json.loads((here / "verdicts.json").read_text(encoding="utf-8"))
        return {str(one["id"]): one for one in found}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def main() -> None:
    """Score every directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--keys", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    given = parser.parse_args()
    trial = json.loads(given.trial.read_text())
    rows = []
    for run in json.loads(given.keys.read_text()):
        here = given.out / run["name"]
        said = verdicts(here)
        for item in (i for i in trial if i["set"] == run["set"]):
            file = here / "code" / f"{item['id']}.py"
            answer = again(given.python, file, item["function"], item["inputs"])
            outputs = answer.get("outputs", [{"raised": "all"}] * len(item["inputs"]))
            before = item["wrong"] if item["mistake"] else item["outputs"]
            wrong = said.get(item["id"], {}).get("wrong")
            rows.append(
                {
                    "run": run["name"],
                    "question": item["id"],
                    "set": run["set"],
                    "repeat": run["repeat"],
                    "arm": run["arm"],
                    "mistake": item["mistake"],
                    "correct": int(judged(item, outputs)),
                    "changed": not all(map(agree, outputs, before)),
                    "said_wrong": wrong if isinstance(wrong, bool) else None,
                }
            )
    given.output.write_text(json.dumps(rows, indent=1) + "\n")
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
