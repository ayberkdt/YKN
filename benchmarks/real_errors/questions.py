"""What ``ykn slips`` asks about packages that it has never seen, and whether it is right to ask.

    python questions.py run WORK --ykn ENV/bin/ykn --output questions.json [--from 0 --to 50]
    python questions.py packet WORK questions.json --output packet.md --keys keys.json
    python questions.py join questions.json labels.json keys.json

``run`` asks ``ykn slips`` about every whole package as it is today; nothing of a package is run. A
linter (``ruff``) is asked about the same lines: the families of rules that look for errors, and the
rules that ask one of the same questions. ``packet`` draws up to a hundred questions and half as
many other lines of the same files, marks each line in its function and puts them in random order.
The reader is asked whether the line is what its author must have meant, and is not told that there
is a program behind some of them, nor what it said. ``join`` puts the two side by side.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import subprocess
import sys
import warnings
from collections import Counter
from pathlib import Path
from typing import Any, Final

from shares import said
from today import text_of

from ykn._core.config import load_config
from ykn.catalog.build import collect_inputs, is_test_file, module_of, posix_path
from ykn.reading.project import Sources
from ykn.slips.calls import Calls

SEED: Final = 20270103
SECONDS: Final = 900
QUESTIONS: Final = 100
OTHERS: Final = 50
#: Lines of a function that are shown on each side of the marked one.
AROUND: Final = 45
#: The families that look for errors, and the rules that ask what ``ykn slips`` asks as well: a
#: thing compared with itself, two branches alike, a condition that is the same both ways, a name
#: that is assigned to itself, a key or a condition that stands twice.
RULES: Final = "F,E9,PLE,PLW,B,PLR0124,RUF034,SIM114,PLR1714,SIM101,SIM220,SIM221,SIM222,SIM223"
_FUNCTION: Final = ast.FunctionDef | ast.AsyncFunctionDef
_SIMPLE: Final = ast.Assign | ast.AugAssign | ast.Return | ast.Expr | ast.If | ast.AnnAssign
RUBRIC: Final = """# Is the marked line what its author must have meant?

Each item shows a function of a scientific Python package as it is today. Of a long one you see its
head, what is around the marked line, the lines in which the names of that line get their values,
and lines that say the same. One line is marked with `>>` at its beginning. Judge what stands in
this line together with the statement that it belongs to. How the lines were chosen you are not
told; nothing follows from the fact that a line is marked. Give every item one letter:

- `M`: a mistake that matters. A name, index, sign, argument, unit or condition cannot be what the
  author meant, and because of it some input that the function is meant for gives a wrong number, a
  wrong label or message, an error, or an option without any effect.
- `L`: not what the author meant to write, or a leftover, but nothing is wrong because of it: a
  condition that is asked twice, two branches that do the same, something that is computed in vain.
- `F`: fine. A careful author can have written it so on purpose.
- `U`: it cannot be decided from what is shown.

Work it out for every item from the code around it: what the names stand for, what the lines beside
it do, what the documentation says. Where a function of the same package is called in the marked
line, its first line is given below the code. For `M` and `L` add what should stand there, in a few
words; for the others a reason in a few words.
"""


# --- asking --------------------------------------------------------------------------------------


def _is_a_test(path: str) -> bool:
    return is_test_file(path) or bool({"tests", "test", "testing"} & {*Path(path).parts[:-1]})


def _linted(files: list[Path]) -> dict[str, list[tuple[int, int, str]]]:
    """The first and last line, and the rule, of everything that the linter says of some files."""
    out: dict[str, list[tuple[int, int, str]]] = {str(file): [] for file in files}
    for file in files:
        done = subprocess.run(
            [str(Path(sys.executable).with_name("ruff")), "check", "--isolated", "--select", RULES,
             "--output-format", "json", "--no-cache", str(file)],
            capture_output=True, check=False,
        )  # fmt: skip
        for one in json.loads(done.stdout or "[]"):
            place = one["location"]["row"], one["end_location"]["row"], str(one["code"])
            out[str(file)].append(place)
    return out


def _lines(tree: Path) -> int:
    """How many lines the files have that are looked at."""
    inputs = collect_inputs(Sources.of(load_config(cwd=tree)).config)
    own = [s.data for s in inputs.sources if s.data and not _is_a_test(posix_path(s.path))]
    return sum(data.count(b"\n") for data in own)


def run(work: Path, ykn: Path, output: Path, first: int, last: int | None) -> None:
    """Ask about whole packages."""
    done: dict[str, Any] = json.loads(output.read_text()) if output.exists() else {}
    places = [f.parent for f in sorted(work.glob("*/cases.json")) if (f.parent / "tree").exists()]
    for here in places[first:last]:
        if here.name in done:
            continue
        tree = here / "tree"
        try:
            answer = subprocess.run(
                [str(ykn), "slips", "--project", str(tree), "--json"],
                capture_output=True, timeout=SECONDS, check=False,
            )  # fmt: skip
            found = json.loads(answer.stdout)
            words = _linted(sorted({tree / one["path"] for one in found["slips"]}))
            for one in found["slips"]:
                there = words[str(tree / one["path"])]
                one["linter"] = sorted({c for a, b, c in there if a <= one["line"] <= b})
            done[here.name] = {
                "files": found["files"], "lines": _lines(tree), "slips": found["slips"],
                "not_read": len(found["not_read"]), "exit": answer.returncode,
            }  # fmt: skip
        except subprocess.TimeoutExpired:
            done[here.name] = {"failed": "too slow"}
        except (ValueError, KeyError):
            done[here.name] = {"failed": answer.stderr.decode("utf-8", "replace")[-300:]}
        output.write_text(json.dumps(done) + "\n")
    every = [slip for one in done.values() for slip in one.get("slips", [])]
    files, lines = (sum(one.get(what, 0) for one in done.values()) for what in ("files", "lines"))
    print(f"{len(done)} packages, {files} files, {lines} lines, {len(every)} questions")
    print(dict(Counter(slip["rule"] for slip in every).most_common()))
    print("packages without a question:", sum(not one.get("slips") for one in done.values()))
    print("failed:", {name: one["failed"] for name, one in done.items() if "failed" in one})


# --- what the reader sees ------------------------------------------------------------------------


def _around(module: ast.Module, line: int) -> ast.AST:
    """The innermost function that a line is in, or the module."""
    inside: ast.AST = module
    for node in ast.walk(module):
        if isinstance(node, _FUNCTION) and node.lineno <= line <= (node.end_lineno or 0):
            smaller = not isinstance(inside, _FUNCTION) or node.lineno > inside.lineno
            inside = node if smaller else inside
    return inside


def _elsewhere(module: ast.Module, node: ast.AST, lines: list[str], line: int) -> set[int]:
    """Where the names of a line get their values, and where the same line stands once more."""
    statement = _statement(module, line)
    names = {
        own.id
        for own in (ast.walk(statement) if statement is not None else ())
        if isinstance(own, ast.Name) and own.lineno <= line <= (own.end_lineno or own.lineno)
    }
    given = {
        own.lineno
        for own in ast.walk(node)
        if isinstance(own, ast.Name) and isinstance(own.ctx, ast.Store) and own.id in names
    }
    text = lines[line - 1].strip().removeprefix("el")
    twins = {n for n, own in enumerate(lines, 1) if own.strip().removeprefix("el") == text}
    return given | (twins if len(text) > 5 else set())


def shown(source: str, line: int) -> str:
    """The function around a line, which is marked; of a long one what is said in the rubric."""
    lines = source.removesuffix("\n").split("\n")
    module = ast.parse(source)
    node = _around(module, line)
    first, last = 1, len(lines)
    if isinstance(node, _FUNCTION):
        first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        last = node.end_lineno or node.lineno
    keep = set(range(max(first, line - AROUND), min(last, line + AROUND) + 1))
    if isinstance(node, _FUNCTION):
        body = node.body[0].lineno
        said_of = ast.get_docstring(node, clean=False)
        told = (node.body[0].end_lineno or body) if said_of is not None else body - 1
        keep |= set(range(first, min(told, first + AROUND) + 1))
    keep |= {n for n in _elsewhere(module, node, lines, line) if first <= n <= last}
    out, before = [], first - 1
    for number in sorted(keep):
        if number != before + 1:
            out.append("   ...")
        out.append(f"{'>>' if number == line else '  '} {lines[number - 1]}")
        before = number
    if before < last:
        out.append("   ...")
    return "\n".join(out)


def _statement(module: ast.Module, line: int) -> ast.stmt | None:
    """The smallest statement that a line belongs to."""
    found = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.stmt) and node.lineno <= line <= (node.end_lineno or node.lineno)
    ]
    return min(found, key=lambda n: (n.end_lineno or n.lineno) - n.lineno, default=None)


def called(sources: Sources, path: str, module: str, source: str, line: int) -> list[str]:
    """The first lines of the functions of the package that are called in a line."""
    tree = ast.parse(source)
    statement = _statement(tree, line)
    calls = Calls(sources.index, sources.functions)
    owner = next(
        (
            f"{module}.{own.name}"
            for own in tree.body
            if isinstance(own, ast.ClassDef) and own.lineno <= line <= (own.end_lineno or 0)
        ),
        "",
    )
    out = []
    for node in ast.walk(statement) if statement is not None else ():
        if not isinstance(node, ast.Call) or not node.lineno <= line <= (node.end_lineno or 0):
            continue
        if (found := calls.takes(node.func, module, owner)) is not None:
            symbol, (names, _) = found
            out.append(f"{symbol.rpartition('.')[2]}({', '.join(names)})")
    return sorted(set(out))


def _others(
    work: Path, drawn: list[tuple[str, dict[str, Any]]], every: set[tuple[str, str, int]],
    rng: random.Random,
) -> list[tuple[str, dict[str, Any]]]:  # fmt: skip
    """Other lines of the files in which something was asked, one for every second question."""
    out: list[tuple[str, dict[str, Any]]] = []
    places = sorted({(package, slip["path"]) for package, slip in drawn})
    while len(out) < min(OTHERS, len(drawn) // 2) and places:
        package, path = rng.choice(places)
        module = ast.parse(text_of(work / package / "tree" / path))
        lines = [
            node.lineno
            for function in ast.walk(module)
            if isinstance(function, _FUNCTION)
            for node in ast.walk(function)
            if isinstance(node, _SIMPLE)
            and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))
            and (package, path, node.lineno) not in every
        ]
        if not lines:
            places.remove((package, path))
            continue
        line = rng.choice(lines)
        every.add((package, path, line))
        out.append((package, {"rule": "", "path": path, "line": line, "symbol": "", "text": ""}))
    return out


def packet(work: Path, questions: Path, output: Path, keys: Path) -> None:
    """Draw the lines and write what the reader sees."""
    rng = random.Random(SEED)
    found = [
        (package, slip)
        for package, one in sorted(json.loads(questions.read_text()).items())
        for slip in one.get("slips", [])
    ]
    drawn = rng.sample(found, min(QUESTIONS, len(found)))
    taken = {(package, slip["path"], slip["line"]) for package, slip in found}
    items = drawn + _others(work, drawn, taken, rng)
    rng.shuffle(items)
    text, key, known = [RUBRIC], {}, {}
    for number, (package, slip) in enumerate(items, 1):
        tree = work / package / "tree"
        source = text_of(tree / slip["path"])
        if package not in known:
            config = Sources.of(load_config(cwd=tree)).config
            inputs = collect_inputs(config)
            modules = {posix_path(s.path): module_of(s)[0] or "" for s in inputs.sources}
            known = {package: (Sources.of(config, inputs), modules)}
        sources, modules = known[package]
        module = modules.get(slip["path"], "")
        heads = called(sources, slip["path"], module, source, slip["line"])
        part = shown(source, slip["line"]).replace("```", "'''")
        text.append(f"## {number}\n\n```python\n{part}\n```\n")
        if heads:
            text.append("Called in the marked line: " + ", ".join(f"`{h}`" for h in heads) + "\n")
        key[number] = [package, slip["path"], slip["line"], slip["rule"], slip["text"]]
    output.write_text("\n".join(text), encoding="utf-8")
    keys.write_text(json.dumps(key, indent=1) + "\n")
    print(Counter(slip["rule"] or "other" for _, slip in items), len("\n".join(text)), "characters")


def join(questions: Path, labels: Path, keys: Path) -> None:
    """What the reader says of the lines that were asked about, and of the others."""
    letters, key = json.loads(labels.read_text()), json.loads(keys.read_text())
    if letters.keys() != key.keys() or not set(letters.values()) <= set("MLFU"):
        raise SystemExit("every item needs one letter")
    asked = json.loads(questions.read_text())
    words = {
        (package, slip["path"], slip["line"], slip["rule"]): slip["linter"]
        for package, one in asked.items()
        for slip in one.get("slips", [])
    }
    own = {n: k for n, k in key.items() if k[3]}
    for name, some in (("asked about", own), ("other lines", key.keys() - own.keys())):
        given = [letters[n] for n in some]
        print(f"{name}: {dict(sorted(Counter(given).items()))}")
        print("  a mistake that matters:", said(given.count("M"), len(given)))
        print("  a mistake or a leftover:", said(given.count("M") + given.count("L"), len(given)))
    for rule in sorted({k[3] for k in own.values()}):
        given = [letters[n] for n, k in own.items() if k[3] == rule]
        print(f"  {rule}: {dict(sorted(Counter(given).items()))}")
    for letter in "ML":
        there = [words[k[0], k[1], k[2], k[3]] for n, k in own.items() if letters[n] == letter]
        rules = dict(Counter(code for one in there for code in one).most_common())
        print(
            f"  {letter}, with a word of the linter: {sum(map(bool, there))} of {len(there)}", rules
        )
    for n, (package, path, line, rule, text) in own.items():
        print(f"  {n} {letters[n]} {rule}: {package} {path}:{line} {text[:90]}")


def main() -> None:
    """One of the three steps."""
    warnings.simplefilter("ignore")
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
    two.add_argument("questions", type=Path)
    two.add_argument("--output", type=Path, required=True)
    two.add_argument("--keys", type=Path, required=True)
    three = steps.add_parser("join")
    for name in ("questions", "labels", "keys"):
        three.add_argument(name, type=Path)
    given = parser.parse_args()
    if given.step == "run":
        run(given.work, given.ykn, given.output, given.first, given.to)
    elif given.step == "packet":
        packet(given.work, given.questions, given.output, given.keys)
    else:
        join(given.questions, given.labels, given.keys)


if __name__ == "__main__":
    main()
