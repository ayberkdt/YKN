"""What `ykn docs` finds in published packages: do functions compute what their docstrings say?

    python benchmarks/docs_packages.py fluids ht chemicals hapsira skyfield filterpy

The packages have to be installed. Their source is copied and read; no function of theirs is run.
Whether an answer is right the script cannot say. It prints every function whose docstring has
another formula than its code, with an input at which the two differ, so that a person can look.

With ``--algebra`` every equation that holds at random inputs is asked in exact algebra as well, as
``ykn docs NAME`` does for one function. The two go different ways, so a contradiction between them
would be a defect in one of them, or an input that nobody thought of; all of them are printed.

With ``--slips N`` every function that computes its formula gets a slip in its code, N times: a
sign, an operation or a constant is changed at a random place. What is said of it then tells how
many slips would be noticed. A docstring that has ``Nu = 0.023 Re^0.8`` and does not say what
``Re`` is cannot show a slip in ``Re``; such an answer names what is not explained, and is counted
by itself. So is one that names a term which was too small to be seen, one for a function that was
read with the default of an argument, where the slip can stand in the part for another choice, and
one that says on how many ways through the function the formula has no value.
What is still called the same without any of that is listed. Some of these slips change nothing
that is returned. The other functions of the package are right when one of them is looked at, as
they would be with a single slip in it.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import random
import shutil
import signal
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final

from ykn._core.config import ProjectConfig
from ykn.reading.customs import Customs
from ykn.reading.docs import Documented, arguments_of, derived, of_function
from ykn.reading.project import Sources

SECONDS: Final = 60
AGREE: Final = ("same", "near", "units")
ORDER: Final = ("same", "near", "units", "partly", "differs", "open", "unread")


class Slow(BaseException):
    """A function took longer than :data:`SECONDS`."""


def _ring(*_: object) -> None:
    raise Slow


def place_of(package: str) -> Path:
    found = importlib.util.find_spec(package)
    if found is None or found.origin is None:
        raise SystemExit(f"{package} is not installed")
    return Path(found.origin).parent


def _asked(source: Sources, symbol: str, others: Iterable[Documented]) -> Documented | str | None:
    """What is said of a function, or ``slow``; ``others`` say what is meant by strange names."""
    signal.setitimer(signal.ITIMER_REAL, SECONDS)
    try:
        found = of_function(source.index, symbol)
        definition = source.index.definition(symbol)
        if found is None or found.verdict != "open" or definition is None:
            return found
        customs = Customs()
        for other in others:
            if other.symbol != symbol:
                customs.learn(other)
        fitting = customs.for_names(found.names, arguments_of(definition.nodes[0]))
        again = of_function(source.index, symbol, customs=fitting) if fitting else None
        return found if again is None or again.verdict == "open" else again
    except Slow:
        return "slow"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def look_at(source: Sources, package: str) -> tuple[dict[str, Any], list[Documented]]:
    """Every function of a package that has a formula in its docstring."""
    found: dict[str, Documented] = {}
    slow: list[str] = []
    begin = time.perf_counter()
    for symbol in (f.symbol for f in source.functions if f.symbol.startswith(package + ".")):
        own = _asked(source, symbol, ())
        if isinstance(own, str):
            slow.append(symbol)
        elif own is not None:
            found[symbol] = own
    for symbol in [own.symbol for own in found.values() if own.verdict == "open"]:
        own = _asked(source, symbol, found.values())
        found[symbol] = own if isinstance(own, Documented) else found[symbol]
    counts = Counter(own.verdict for own in found.values())
    said = ", ".join(f"{verdict} {counts[verdict]}" for verdict in ORDER if counts[verdict])
    seconds = time.perf_counter() - begin
    print(f"{package}: {len(found)} functions with a formula: {said} ({seconds:.0f} s)", flush=True)
    for symbol, own in found.items():
        for equation in own.equations if own.verdict == "differs" else ():
            if equation.verdict == "differs":
                at = ", ".join(f"{name}={value}" for name, value in equation.at)
                code, formula = equation.values or ("a value", "none")
                print(f"  {symbol}: {equation.text}")
                print(f"    at {at}: code {code}, formula {formula} ({equation.note})", flush=True)
    report = {
        "counts": {verdict: counts[verdict] for verdict in ORDER},
        "slow": slow,
        "functions": [own.to_dict() for own in found.values()],
    }
    return report, list(found.values())


def in_algebra(source: Sources, found: list[Documented]) -> dict[str, Any]:
    """How many of the equations that hold at random inputs exact algebra derives."""
    counts: Counter[str] = Counter()
    against: list[str] = []
    for own in found:
        signal.setitimer(signal.ITIMER_REAL, SECONDS)
        try:
            own = derived(source.index, own)
        except Slow:
            counts["slow"] += sum(e.verdict == "same" for e in own.equations)
            continue
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        for equation in own.equations:
            if equation.verdict != "same":
                continue
            _, _, wrong = equation.note.partition("not at every input: ")
            if wrong:
                against.append(f"{own.symbol}: {equation.text}: {wrong}")
            counts[
                "not asked"
                if equation.derived is None
                else "derived"
                if equation.derived
                else "not at every input"
                if wrong
                else "not derived"
            ] += 1
    print(f"  in exact algebra: {dict(counts.most_common())}", flush=True)
    for line in against:
        print(f"    not at every input: {line}", flush=True)
    return {"counts": dict(counts), "not_at_every_input": against}


# --- slips ---------------------------------------------------------------------------------------

_SIGNS: Final = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
_OTHER: Final = {"+": "-", "-": "+", "*": "/", "/": "*"}


def _slips(function: ast.stmt, data: bytes) -> list[tuple[str, int, int, bytes]]:
    """Where a slip can be made in a function: what it is, the place, and what stands there then."""
    begins = [0]
    for line in data.splitlines(keepends=True):
        begins.append(begins[-1] + len(line))
    out: list[tuple[str, int, int, bytes]] = []
    todo: list[ast.AST] = [*function.body[1:]] if isinstance(function, ast.FunctionDef) else []
    for node in todo:
        if isinstance(node, ast.Raise | ast.Assert | ast.JoinedStr | ast.FunctionDef):
            continue
        todo.extend(ast.iter_child_nodes(node))
        if isinstance(node, ast.BinOp) and (sign := _SIGNS.get(type(node.op))):
            start = begins[(node.left.end_lineno or 0) - 1] + (node.left.end_col_offset or 0)
            stop = begins[node.right.lineno - 1] + node.right.col_offset
            place = start + data[start:stop].index(sign.encode())
            text = f"{_OTHER[sign]} for {sign} in {ast.unparse(node)[:90]}"
            out.append((text, place, place + 1, _OTHER[sign].encode()))
        elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
            start, stop = (
                begins[line - 1] + column
                for line, column in (
                    (node.lineno, node.col_offset),
                    (node.end_lineno or 0, node.end_col_offset or 0),
                )
            )
            new = repr(node.value + 1 if isinstance(node.value, int) else node.value * 1.1 or 0.1)
            text = f"{new} for {node.value} in line {node.lineno}"
            out.append((text, start, stop, new.encode()))
    return out


def with_slips(source: Sources, found: list[Documented], count: int) -> dict[str, Any]:
    """What is said of functions that agree once each of them has a slip."""
    agreeing = [own.symbol for own in found if own.verdict in AGREE]
    said: Counter[str] = Counter()
    missed: list[str] = []
    root = source.config.root
    for k in range(count):
        made: dict[str, str] = {}
        changed: dict[str, list[tuple[int, int, bytes]]] = {}
        for symbol in agreeing:
            definition = source.index.definition(symbol)
            assert definition is not None
            places = _slips(definition.nodes[0], (root / definition.path).read_bytes())
            if places:
                pick = random.Random(f"{symbol} {k}").choice(places)
                made[symbol] = pick[0]
                changed.setdefault(definition.path, []).append(pick[1:])
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(root, folder, dirs_exist_ok=True)
            for path, slips in changed.items():
                data = (root / path).read_bytes()
                for start, stop, new in sorted(slips, reverse=True):
                    data = data[:start] + new + data[stop:]
                Path(folder, path).write_bytes(data)
            wrong = Sources.of(ProjectConfig(root=Path(folder), roots=("src",)))
            for symbol, text in made.items():
                now = _asked(wrong, symbol, found)
                verdict = now if isinstance(now, str) else "none" if now is None else now.verdict
                if isinstance(now, Documented) and verdict == "units":
                    verdict = "units, which the answer names"
                elif isinstance(now, Documented) and verdict == "same":
                    if now.rests:
                        verdict = f"{verdict}, and something is not explained"
                    elif now.too_small:
                        verdict = f"{verdict}, and a term is too small to be seen"
                    elif now.chosen:
                        verdict = f"{verdict}, read for a default"
                    elif now.granted:
                        verdict = f"{verdict}, and something is taken for granted"
                    elif now.reason:
                        verdict = f"{verdict}, and not on every way through the function"
                    else:
                        missed.append(f"{symbol}: {text}: {verdict}")
                said[verdict] += 1
    print(f"  with a slip: {dict(said.most_common())}", flush=True)
    for line in missed:
        print(f"    not noticed: {line}", flush=True)
    return {"said": dict(said), "not_noticed": missed}


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("packages", nargs="+", metavar="PACKAGE")
    parser.add_argument(
        "--beside", nargs="*", default=[], metavar="PACKAGE", help="followed, and not looked at"
    )
    parser.add_argument("--algebra", action="store_true", help="derive what holds as well")
    parser.add_argument("--slips", type=int, default=0, metavar="N", help="slips per function")
    parser.add_argument("--output", type=Path, help="write the report as JSON")
    options = parser.parse_args()
    signal.signal(signal.SIGALRM, _ring)
    report: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as folder:
        for package in (*options.packages, *options.beside):
            shutil.copytree(place_of(package), Path(folder, "src", package))
        source = Sources.of(ProjectConfig(root=Path(folder), roots=("src",)))
        for package in options.packages:
            report[package], found = look_at(source, package)
            if options.algebra:
                report[package]["algebra"] = in_algebra(source, found)
            if options.slips:
                report[package]["slips"] = with_slips(source, found, options.slips)
    if options.output is not None:
        options.output.write_text(json.dumps(report, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
