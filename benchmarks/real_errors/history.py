"""What YKN would have said, had it been asked at the time: no agent, and no code is run.

    python history.py WORK --output history.json [--from 0 --to 100]

For every corrected mistake that was put back, YKN reads the whole package twice, once with the
mistake and once with the correction, as ``ykn docs FUNCTION`` and ``ykn read FUNCTION`` do. The
mistake would have been caught when ``ykn docs`` says ``differs`` with the mistake and does not say
it with the correction. ``differs`` with the correction is a false alarm, or a docstring that is
still wrong today. ``ykn slips`` is asked in the same way about the file, and would have asked about
the mistake when it asks something with it that it does not ask with the correction. Beside them
stands what everybody has already: a linter (``ruff``, the families of rules that look for errors),
asked about the same lines.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import warnings
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from edits import functions

from ykn._core.config import load_config
from ykn.catalog.build import Inputs, collect_inputs, module_of, posix_path
from ykn.reading.docs import has_formula, of_function
from ykn.reading.function import LENGTHS, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.slips.calls import Calls
from ykn.slips.rules import slips_in

SECONDS: Final = 60
#: Undefined and unused names, broken syntax, likely bugs; not the rules about style.
RULES: Final = "F,E9,PLE,PLW,B"


class Slow(BaseException):
    """An answer took longer than :data:`SECONDS`."""


def _ring(*_: object) -> None:
    raise Slow


@contextlib.contextmanager
def limited() -> Iterator[None]:
    """At most :data:`SECONDS` for an answer; Windows has no such alarm, and no limit."""
    ring = getattr(signal, "alarm", lambda seconds: None)
    ring(SECONDS)
    try:
        yield
    finally:
        ring(0)


def docs(sources: Sources, symbol: str) -> str:
    """The word of ``ykn docs`` for a function."""
    try:
        with limited():
            found = of_function(sources.index, symbol)
        return "no formula" if found is None else found.verdict
    except Slow:
        return "slow"
    except Exception as error:  # one failure does not end the others; it is counted
        return f"failed: {type(error).__name__}"


def readable(sources: Sources, symbol: str, *, partly: bool = False) -> bool:
    """Whether ``ykn read`` gives a formula for a function, or with ``--in-part`` some of it."""
    try:
        with limited():
            read(sources.index, symbol, lengths=LENGTHS, partly=partly)
        return True
    except (Unreadable, Slow, Exception):
        return False


def linted(file: Path, name: str) -> set[tuple[str, str]]:
    """What the linter says about the lines of one function: rule and message."""
    done = subprocess.run(
        [str(Path(sys.executable).with_name("ruff")), "check", "--isolated", "--select", RULES,
         "--output-format", "json", "--no-cache", str(file)],
        capture_output=True, check=False,
    )  # fmt: skip
    node = functions(ast.parse(file.read_bytes()))[name]
    out = set()
    for one in json.loads(done.stdout or "[]"):
        if node.lineno <= one["location"]["row"] <= (node.end_lineno or node.lineno):
            out.add((str(one["code"]), str(one["message"])))
    return out


def asked(file: Path, module: str, calls: Calls) -> set[tuple[str, str]]:
    """What ``ykn slips`` asks about a file: the rule and what stands there."""
    found = slips_in(ast.parse(file.read_bytes()), "", module, calls)
    return {(own.rule, own.text) for own in found}


def symbol_of(sources: Sources, inputs: Inputs, path: str, name: str) -> str | None:
    """The import name of a function in a file, public or not."""
    for source in inputs.sources:
        if posix_path(source.path) == path:
            definition = sources.index.definition(f"{module_of(source)[0]}.{name}")
            return None if definition is None else definition.symbol
    return None


def package(here: Path) -> list[dict[str, Any]]:
    """Every mistake of one package."""
    data = json.loads((here / "cases.json").read_text())
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "package"
        for file in (here / "tree").rglob("*.py"):
            if file.is_file() and not file.is_symlink():
                place = root / file.relative_to(here / "tree")
                place.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, place)
        config = load_config(cwd=root)
        now: Sources | None = None
        inputs: Inputs | None = None
        for case in data["cases"]:
            path, name = case["today"], case["function"]
            files = {v: here / f"{case['number']}.{v}.py" for v in ("now", "wrong")}
            nodes = {v: functions(ast.parse(f.read_bytes()))[name] for v, f in files.items()}
            row: dict[str, Any] = {
                "package": here.name, "number": case["number"], "function": name, "path": path,
            }  # fmt: skip
            said = {v: linted(f, name) for v, f in files.items()}
            row["linter"] = sorted({code for code, _ in said["wrong"] - said["now"]})
            if now is None:
                config = Sources.of(config).config
                inputs = collect_inputs(config)
                now = Sources.of(config, inputs)
            assert inputs is not None
            own = next((s for s in inputs.sources if posix_path(s.path) == path), None)
            module = (module_of(own)[0] if own is not None else None) or Path(path).stem
            calls = Calls(now.index, now.functions)
            questions = {v: asked(f, module, calls) for v, f in files.items()}
            row["slips"] = sorted(rule for rule, _ in questions["wrong"] - questions["now"])
            row["slips_since"] = sorted(rule for rule, _ in questions["now"] - questions["wrong"])
            symbol = symbol_of(now, inputs, path, name)
            row["found"] = symbol is not None
            if symbol is not None:
                row["readable"] = readable(now, symbol)
                row["in_part"] = row["readable"] or readable(now, symbol, partly=True)
                row["now"] = docs(now, symbol) if has_formula(nodes["now"]) else "no formula"
                row["wrong"] = "no formula"
                if has_formula(nodes["wrong"]):
                    data = files["wrong"].read_bytes()
                    changed = tuple(
                        replace(s, data=data, size=len(data)) if posix_path(s.path) == path else s
                        for s in inputs.sources
                    )
                    before = Sources.of(config, replace(inputs, sources=changed))
                    row["wrong"] = docs(before, symbol)
            rows.append(row)
    return rows


def main() -> None:
    """Ask about the packages, or some of them."""
    warnings.simplefilter("ignore")
    sys.setrecursionlimit(10_000)
    signal.signal(signal.SIGALRM, _ring)
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("work", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--from", type=int, default=0, dest="first")
    parser.add_argument("--to", type=int)
    given = parser.parse_args()
    rows = json.loads(given.output.read_text()) if given.output.exists() else []
    done = {row["package"] for row in rows}
    places = [f.parent for f in sorted(given.work.glob("*/cases.json"))]
    for here in places[given.first : given.to]:
        if here.name in done or not (here / "tree").exists():
            continue
        rows += package(here)
        given.output.write_text(json.dumps(rows, indent=0) + "\n")
    caught = [r for r in rows if r.get("wrong") == "differs" and r.get("now") != "differs"]
    print(len(rows), "mistakes,", len(caught), "caught by ykn docs,", end=" ")
    print(sum(bool(r["slips"]) for r in rows), "asked about by ykn slips,", end=" ")
    print(sum(bool(r["linter"]) for r in rows), "with another word of the linter")
    print("asked only since the correction:", sum(bool(r["slips_since"]) for r in rows))
    print("with the correction:", dict(Counter(str(r.get("now")) for r in rows).most_common()))
    print("with the mistake:", dict(Counter(str(r.get("wrong")) for r in rows).most_common()))
    print("read:", sum(bool(r.get("readable")) for r in rows), end=", ")
    print("at least in part:", sum(bool(r.get("in_part")) for r in rows))


if __name__ == "__main__":
    main()
