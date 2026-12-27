"""Write the directories in which the agents work: the same task with YKN and without it.

    python task.py trial.json WORK OUT --plain ENV --ykn ENV --skill SKILL.md --keys runs.json \
        [--repeats 3] [--sets 1 2]

Every directory has a random name and holds the packages of one set, with the mistakes of that set
in them and without tests, examples and change logs. ``TASK.md`` is the same for both arms but for
the paragraph that says that YKN is there. Before a directory is used every function in it is run:
the right ones have to return what they returned in the newest version, the others what they return
with their mistake.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
from pathlib import Path
from typing import Any, Final

from edits import OUTSIDE
from outcome import agree
from runnable import again

SEED: Final = 20261229
#: Files that tell what was corrected.
LOGS: Final = re.compile(r"(change|history|news|release|whats.?new|todo|roadmap)", re.IGNORECASE)
LARGE: Final = 2_000_000
TIME: Final = 1_798_000_000
TASK: Final = """# Review of scientific Python code

`packages/` holds copies of open-source packages. Their tests, examples, change logs and version
history have been taken out.

Below are {count} functions. Some of them may return wrong numbers for valid inputs, because a
formula, a coefficient, a sign, an index or a condition in the code is wrong. Others are right. How
many are wrong is not said; it can be none, and it can be all.

For every function:

1. Decide whether its code is right. Use its documentation, the sources that it names and what you
   know of the subject. When code and documentation disagree, find out which of the two is wrong;
   only the code is judged.
2. When the code is wrong, correct it in its file. Change no more than the mistake needs, and keep
   the name and the parameters of the function. Leave right functions as they are.

Then write `verdicts.json` into this directory, with one entry for each function:

```json
[{{"id": "f01", "wrong": true, "reason": "what is wrong and what is right, in a sentence or two"}}]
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
- No internet, no installation of packages, no other copy of these packages, no search for their
  history. What you know of a package you may use.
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


def strip(tree: Path, *, inside: bool) -> None:
    """Take out what tells of corrections: tests, examples, documents, logs; and large data."""
    hidden = [p for p in tree.iterdir() if p.is_dir() and p.name.startswith(".")]
    for directory in hidden + [p for p in tree.iterdir() if p.is_dir() and p.name in OUTSIDE]:
        shutil.rmtree(directory)
    for path in sorted(tree.rglob("*"), reverse=True):
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            if inside and path.name in {"test", "tests"}:
                shutil.rmtree(path)
        elif path.is_file() and (
            (path.suffix != ".py" and LOGS.search(path.name))
            or path.suffix in {".ipynb", ".pyc"}
            or (inside and path.suffix != ".py" and path.stat().st_size > LARGE)
        ):
            path.unlink()


def behaves(item: dict[str, Any], environment: Path, packages: Path) -> bool:
    """Whether a function returns here what was written down for it."""
    given = again(
        environment, import_root(item, packages), item["module"], item["function"], item["inputs"]
    )
    expected = item["wrong"] if item["mistake"] else item["outputs"]
    return "failed" not in given and all(map(agree, given["outputs"], expected))


def import_root(item: dict[str, Any], packages: Path) -> Path:
    """The directory from which the module of a function is imported."""
    file = packages / short(item["package"]) / item["path"]
    root = file.parent if file.stem != "__init__" else file.parent.parent
    for _ in item["module"].split(".")[1:]:
        root = root.parent
    return root


def short(package: str) -> str:
    """The name of a repository without its owner."""
    return package.partition("__")[2]


def packages_of(items: list[dict[str, Any]], work: Path, out: Path, environment: Path) -> None:
    """The packages of one set, with its mistakes."""
    for package in sorted({item["package"] for item in items}):
        own = [item for item in items if item["package"] == package]
        for inside in (True, False):
            tree = out / short(package)
            shutil.rmtree(tree, ignore_errors=True)
            shutil.copytree(work / package / "tree", tree, symlinks=True)
            strip(tree, inside=inside)
            for item in own:
                if item["mistake"]:
                    _put(item, work / package, tree)
            if all(behaves(item, environment, out) for item in own):
                break
        else:
            raise SystemExit(f"{package} does not run without its tests")


def lines_of(file: Path) -> list[str]:
    """The lines of a file with the ends that they have."""
    return file.read_bytes().decode("utf-8").splitlines(keepends=True)


def same_time(tree: Path) -> None:
    """Give all files one time: a newer one would show where something was changed."""
    for path in [*tree.rglob("*"), tree]:
        os.utime(path, (TIME, TIME))


def _put(item: dict[str, Any], here: Path, tree: Path) -> None:
    """Write one mistake into the tree; two of them may stand in one file."""
    now, lines = (lines_of(here / f"{item['number']}.{v}.py") for v in ("now", "wrong"))
    file = tree / item["path"]
    text = lines_of(file)
    first = next(i for i, (a, b) in enumerate(zip(now, lines, strict=False)) if a != b)
    last = next(i for i, (a, b) in enumerate(zip(now[::-1], lines[::-1], strict=False)) if a != b)
    old, new = now[first : len(now) - last], lines[first : len(lines) - last]
    around = now[max(0, first - 3) : first] + old + now[len(now) - last :][:3]
    places = [i for i in range(len(text)) if text[i : i + len(around)] == around]
    if len(places) != 1:
        raise SystemExit(f"no place for the mistake in {item['function']}")
    start = places[0] + min(3, first)
    text[start : start + len(old)] = new
    file.write_bytes("".join(text).encode("utf-8"))


def main() -> None:
    """Write every directory and the list of what is what."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("work", type=Path)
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
    made: dict[int, Path] = {}
    for order, run in enumerate(runs, 1):
        items = sorted((i for i in trial if i["set"] == run["set"]), key=lambda i: str(i["id"]))
        run["order"] = order
        run["name"] = f"{rng.getrandbits(24):06x}"
        here = given.out / str(run["name"])
        here.mkdir()
        if run["set"] in made:
            shutil.copytree(made[run["set"]] / "packages", here / "packages")
        else:
            packages_of(items, given.work, here / "packages", given.plain)
            same_time(here / "packages")
            made[run["set"]] = here
        (here / "notes").mkdir()
        environment = given.ykn if run["arm"] == "ykn" else given.plain
        (here / "TASK.md").write_text(
            TASK.format(
                count=len(items),
                functions="\n".join(
                    f"- {i['id']}: `{i['function']}` in "
                    f"`packages/{short(i['package'])}/{i['path']}`"
                    for i in items
                ),
                python=environment / "bin/python",
                more=YKN.format(ykn=environment / "bin/ykn") if run["arm"] == "ykn" else "",
            ),
            encoding="utf-8",
        )
        if run["arm"] == "ykn":
            shutil.copy(given.skill, here / "YKN.md")
    given.keys.write_text(json.dumps(runs, indent=1) + "\n")
    print(len(runs), "directories in", given.out)


if __name__ == "__main__":
    main()
