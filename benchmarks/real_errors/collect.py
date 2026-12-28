"""Clone the packages of the frame, find corrected mistakes and put each one back.

    python collect.py frame.json WORK [--jobs 2] [--trees]

For every repository WORK/<owner__name>/ gets ``cases.json``, the two versions of each file and, if
there is a case or ``--trees`` asks for all of them, the newest tree without its history. The clone
itself is deleted.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import shutil
import subprocess
import time
import warnings
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

from edits import Blobs, git, mine
from port import Gone, port

SECONDS: Final = 1500


def place(work: Path, repository: str) -> Path:
    """The directory of a repository."""
    return work / repository.replace("/", "__")


def one(task: tuple[dict[str, Any], Path, bool]) -> dict[str, Any]:
    """Everything for one repository; what went wrong is written down as well."""
    warnings.simplefilter("ignore")
    item, work, trees = task
    name = item["repository"]
    here = place(work, name)
    if (here / "cases.json").exists():
        done: dict[str, Any] = json.loads((here / "cases.json").read_text())
        return done
    shutil.rmtree(here, ignore_errors=True)
    here.mkdir(parents=True)
    clone = here / "clone"
    began = time.monotonic()
    out: dict[str, Any] = {"repository": name, "edits": 0, "cases": [], "dropped": {}}
    try:
        subprocess.run(
            ["git", "clone", "-q", "--single-branch", f"https://github.com/{name}", str(clone)],
            check=True, capture_output=True, timeout=SECONDS,
        )  # fmt: skip
        out["head"] = git(clone, "rev-parse", "HEAD").strip()
        blobs = Blobs(clone)
        seen: set[tuple[str, tuple[str, ...], tuple[str, ...]]] = set()
        why: Counter[str] = Counter()
        touched: set[str] = set()
        for edit in mine(clone):
            touched.add(edit.function)
            key = (edit.function, edit.before, edit.after)
            if key in seen:
                continue
            seen.add(key)
            out["edits"] += 1
            try:
                ported = port(clone, blobs, edit)
            except Gone as error:
                why[str(error)] += 1
                continue
            number = len(out["cases"])
            (here / f"{number}.now.py").write_bytes(ported.now.encode("utf-8"))
            (here / f"{number}.wrong.py").write_bytes(ported.wrong.encode("utf-8"))
            out["cases"].append({**asdict(edit), "number": number, "today": ported.path})
            if time.monotonic() - began > SECONDS:
                out["stopped"] = "time"
                break
        blobs.close()
        out["dropped"] = dict(why)
        out["touched"] = sorted(touched)
        if out["cases"] or trees:
            tree = here / "tree"
            tree.mkdir()
            archive = subprocess.Popen(
                ["git", "-C", str(clone), "archive", "HEAD"], stdout=subprocess.PIPE
            )
            subprocess.run(["tar", "-x", "-C", str(tree)], stdin=archive.stdout, check=True)
    except Exception as error:  # one repository does not end the others; it is written down
        out["failed"] = f"{type(error).__name__}: {error}"[:300]
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    out["seconds"] = round(time.monotonic() - began, 1)
    (here / "cases.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def main() -> None:
    """Go through the frame."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--trees", action="store_true")
    given = parser.parse_args()
    items = json.loads(given.frame.read_text())["repositories"]
    items.sort(key=lambda item: item["kilobytes"])
    total: Counter[str] = Counter()
    with multiprocessing.Pool(given.jobs) as pool:
        tasks = [(item, given.work, given.trees) for item in items]
        for out in pool.imap_unordered(one, tasks):
            total["repositories"] += 1
            total["edits"] += out["edits"]
            total["cases"] += len(out["cases"])
            total["failed"] += "failed" in out
            print(
                out["repository"], out["edits"], len(out["cases"]), out.get("failed", ""),
                out.get("stopped", ""), out.get("seconds"), dict(total), flush=True,
            )  # fmt: skip


if __name__ == "__main__":
    main()
