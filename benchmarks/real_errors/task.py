"""Write the directories in which the agents work: the same task with YKN and without it.

    python task.py trial.json FILES OUT --plain ENV --ykn ENV --skill SKILL.md --keys runs.json \
        [--repeats 3] [--sets 1 2]

Every directory has a random name and holds the functions of one set, each in a file of its own.
``TASK.md`` is the same for both arms but for the paragraph that says that YKN is there. Before a
directory is used every function in it is run: the right ones have to return what was written down
for them, the others what they return with their mistake.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
from pathlib import Path
from typing import Any, Final

from outcome import agree
from runnable import again

SEED: Final = 20261229
TIME: Final = 1_798_000_000
TASK: Final = """# Review of scientific Python code

`code/` holds {count} functions from open-source scientific packages. Each stands in a file of its
own, together with the helper functions and constants that it uses. The first line says where it
comes from. Tests and version history are not here.

Some of the functions may return wrong numbers for valid inputs, because a formula, a coefficient, a
sign, an index or a condition in the code is wrong. Others are right. How many are wrong is not
said; it can be none, and it can be all.

For every function:

1. Decide whether its code is right. Use its documentation, the sources that it names and what you
   know of the subject. When code and documentation disagree, find out which of the two is wrong;
   only the code is judged. Look for a mistake in the function that is named below, not in the
   helpers that stand in the same file.
2. When the code is wrong, correct it in its file. Change no more than the mistake needs, and keep
   the name and the parameters of the function. Leave right functions as they are.

Then write `verdicts.json` into this directory, with one entry for each function:

```json
[{{"id": "f001", "wrong": true, "reason": "what is wrong and what is right, in a sentence or two"}}]
```

## The functions

{functions}

## What you can use

- Python with NumPy, SciPy, SymPy, mpmath, pandas, Matplotlib, pytest and Hypothesis:
  `{python}`. You may write and run any code; put files of your own into `notes/`.
{more}
## Rules

- Work in this directory only. Do not look into other directories of this machine, except what
  Python itself imports from its environment.
- No internet, no installation of packages, no copy of these packages, no search for their history.
  What you know of a package you may use.
- No other agents.
- Stop when you have decided on all of the functions and `verdicts.json` is written. Then answer
  with the single word `done`.
"""
YKN: Final = """- YKN, a program that reads Python functions as formulas and compares them with the
  formulas in their docstrings or with ones that you give: `{ykn}`. Its guide for agents is
  `YKN.md` in this directory. Ask YKN about every one of the functions before you decide, as far as
  it can read them (`ykn docs`, `ykn read`, `ykn read --is`), and add what it answered to the entry
  of the function, as `"ykn"`. It can be wrong and it can have nothing to say; you decide.
"""


def behaves(item: dict[str, Any], python: Path, file: Path) -> bool:
    """Whether a function returns here what was written down for it."""
    given = again(python, file, item["function"], item["inputs"])
    expected = item["wrong"] if item["mistake"] else item["outputs"]
    return "failed" not in given and all(map(agree, given["outputs"], expected))


def same_time(tree: Path) -> None:
    """Give all files one time: a newer one would show where something was changed."""
    for path in [*tree.rglob("*"), tree]:
        os.utime(path, (TIME, TIME))


def main() -> None:
    """Write every directory and the list of what is what."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("files", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--plain", type=Path, required=True)
    parser.add_argument("--ykn", type=Path, required=True)
    parser.add_argument("--skill", type=Path, required=True)
    parser.add_argument("--keys", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--sets", type=int, nargs="*")
    given = parser.parse_args()
    trial = json.loads(given.trial.read_text())
    rng = random.Random(SEED)
    sets = given.sets or sorted({item["set"] for item in trial})
    runs = [
        {"set": number, "repeat": repeat, "arm": arm}
        for repeat in range(1, given.repeats + 1)
        for number in sets
        for arm in ("plain", "ykn")
    ]
    rng.shuffle(runs)
    given.out.mkdir(parents=True, exist_ok=True)
    seen: set[int] = set()
    for order, run in enumerate(runs, 1):
        items = sorted((i for i in trial if i["set"] == run["set"]), key=lambda i: str(i["id"]))
        run["order"] = order
        run["name"] = f"{rng.getrandbits(24):06x}"
        here = given.out / str(run["name"])
        (here / "code").mkdir(parents=True)
        for item in items:
            file = here / "code" / f"{item['id']}.py"
            shutil.copyfile(given.files / item["file"], file)
            if run["set"] not in seen and not behaves(item, given.plain / "bin/python", file):
                raise SystemExit(f"{item['id']} does not return what was written down")
        seen.add(int(str(run["set"])))
        shutil.rmtree(here / "code" / "__pycache__", ignore_errors=True)
        same_time(here / "code")
        (here / "notes").mkdir()
        environment = given.ykn if run["arm"] == "ykn" else given.plain
        (here / "TASK.md").write_text(
            TASK.format(
                count=len(items),
                functions="\n".join(
                    f"- {i['id']}: `{i['function']}` in `code/{i['id']}.py`" for i in items
                ),
                python=environment / "bin/python",
                more=YKN.format(ykn=environment / "bin/ykn") if run["arm"] == "ykn" else "",
            ),
            encoding="utf-8",
        )
        if run["arm"] == "ykn":
            shutil.copyfile(given.skill, here / "YKN.md")
    given.keys.write_text(json.dumps(runs, indent=1) + "\n")
    print(len(runs), "directories in", given.out)


if __name__ == "__main__":
    main()
