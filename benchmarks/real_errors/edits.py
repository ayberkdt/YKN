"""Which functions a commit changed only in what they compute.

A commit is of interest when its message speaks of a mistake and a function in it differs from its
older version in expressions alone: the same parameters, the same statements in the same order, but
another sign, factor, exponent, constant, name or condition. Renamed variables do not count.
"""

from __future__ import annotations

import ast
import copy
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Final

#: Words in a commit message that speak of a mistake.
MISTAKE: Final = re.compile(
    r"\b(fix|fixe[sd]|fixing|bug\w*|wrong\w*|incorrect\w*|correct(s|ed|ing|ion|ions)?|error\w*"
    r"|typo\w*|mistake\w*)\b",
    re.IGNORECASE,
)
FILES: Final = 3
LINES: Final = 30
#: Directories whose files are not the package itself.
OUTSIDE: Final = frozenset(
    [
        "test",
        "tests",
        "testing",
        "doc",
        "docs",
        "example",
        "examples",
        "benchmark",
        "benchmarks",
        "tools",
        "scripts",
        "script",
        "tutorial",
        "tutorials",
        "notebooks",
        "ci",
        "build",
        "dist",
        "vendor",
        "extern",
        "externals",
        "_vendor",
    ]
)
Function = ast.FunctionDef | ast.AsyncFunctionDef


class MoreThanExpressions(Exception):
    """The two versions differ in their statements, not only in expressions."""


@dataclass(frozen=True)
class Edit:
    """One function that a commit changed in what it computes."""

    commit: str
    parent: str
    date: str
    message: str
    path: str
    function: str
    before: tuple[str, ...]
    after: tuple[str, ...]


def own_code(path: str) -> bool:
    """Whether a file belongs to the package and not to its tests, documents or tools."""
    parts = PurePosixPath(path).parts
    name = parts[-1] if parts else ""
    return (
        name.endswith(".py")
        and not name.startswith("test_")
        and not name.endswith("_test.py")
        and name not in {"setup.py", "conftest.py", "conf.py", "versioneer.py", "_version.py"}
        and not any(part.lower() in OUTSIDE for part in parts[:-1])
    )


def functions(tree: ast.Module) -> dict[str, Function]:
    """The functions of a module, not those of classes or of other functions."""
    out: dict[str, Function] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            out[node.name] = node
    return out


def _bare(function: Function) -> Function:
    """Without docstring, annotations and decorators."""
    new = copy.deepcopy(function)
    if (
        new.body
        and isinstance(new.body[0], ast.Expr)
        and isinstance(new.body[0].value, ast.Constant)
        and isinstance(new.body[0].value.value, str)
    ):
        new.body = new.body[1:]
    new.decorator_list = []
    new.returns = None
    new.type_comment = None
    for node in ast.walk(new):
        if isinstance(node, ast.arg):
            node.annotation = None
            node.type_comment = None
    return new


def _statements(old: ast.AST, new: ast.AST) -> Iterator[tuple[ast.AST, ast.AST]]:
    """The expressions that differ between two statements of the same kind."""
    if type(old) is not type(new):
        raise MoreThanExpressions
    for name in old._fields:
        a, b = getattr(old, name, None), getattr(new, name, None)
        if isinstance(a, list) and isinstance(b, list):
            if any(isinstance(item, ast.stmt | ast.excepthandler) for item in [*a, *b]):
                if len(a) != len(b):
                    raise MoreThanExpressions
                for x, y in zip(a, b, strict=True):
                    yield from _statements(x, y)
            elif len(a) != len(b):
                raise MoreThanExpressions
            else:
                for x, y in zip(a, b, strict=True):
                    if isinstance(x, ast.AST) and isinstance(y, ast.AST):
                        if ast.dump(x) != ast.dump(y):
                            yield x, y
                    elif x != y:
                        raise MoreThanExpressions
        elif isinstance(a, ast.AST) and isinstance(b, ast.AST):
            if ast.dump(a) != ast.dump(b):
                yield (old, new) if isinstance(a, ast.operator) else (a, b)
        elif name not in {"type_comment", "kind"} and (
            (a is None) != (b is None) or (not isinstance(a, ast.AST) and a != b)
        ):
            raise MoreThanExpressions


def _renamed(old: Function, new: Function) -> bool:
    """Whether the two are equal after giving the names of one to the other."""
    there: dict[str, str] = {}
    back: dict[str, str] = {}
    first, second = list(ast.walk(old)), list(ast.walk(new))
    if len(first) != len(second):
        return False
    for a, b in zip(first, second, strict=True):
        if type(a) is not type(b):
            return False
        if isinstance(a, ast.Name) and isinstance(b, ast.Name):
            if there.setdefault(a.id, b.id) != b.id or back.setdefault(b.id, a.id) != a.id:
                return False
        else:
            for name in a._fields:
                x, y = getattr(a, name, None), getattr(b, name, None)
                if not isinstance(x, ast.AST | list) and x != y:
                    return False
    return True


def _computes(node: ast.AST) -> bool:
    """Whether an expression holds arithmetic, a comparison or a number."""
    return any(
        isinstance(part, ast.BinOp | ast.UnaryOp | ast.Compare | ast.AugAssign)
        or (
            isinstance(part, ast.Constant)
            and isinstance(part.value, int | float | complex)
            and not isinstance(part.value, bool)
        )
        for part in ast.walk(node)
    )


def changed(old: Function, new: Function) -> list[tuple[ast.AST, ast.AST]]:
    """The expressions a commit changed in a function, empty when it changed anything else."""
    a, b = _bare(old), _bare(new)
    if ast.dump(a.args) != ast.dump(b.args) or ast.dump(a) == ast.dump(b) or _renamed(a, b):
        return []
    try:
        pairs = [pair for x, y in _bodies(a, b) for pair in _statements(x, y)]
    except MoreThanExpressions:
        return []
    return pairs if any(_computes(x) or _computes(y) for x, y in pairs) else []


def _bodies(a: Function, b: Function) -> Iterator[tuple[ast.stmt, ast.stmt]]:
    if len(a.body) != len(b.body):
        raise MoreThanExpressions
    yield from zip(a.body, b.body, strict=True)


def git(repository: Path, *arguments: str) -> str:
    """The output of a git command, undecodable bytes replaced; nothing found is no error."""
    done = subprocess.run(
        ["git", "-C", str(repository), *arguments], capture_output=True, check=False, timeout=600
    )
    if done.returncode and not (arguments[0] == "grep" and done.returncode == 1):
        raise RuntimeError(done.stderr.decode("utf-8", "replace"))
    return done.stdout.decode("utf-8", "replace")


class Blobs:
    """Files of a repository at any commit, through one ``git cat-file``."""

    def __init__(self, repository: Path) -> None:
        self._process = subprocess.Popen(
            ["git", "-C", str(repository), "cat-file", "--batch"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

    @lru_cache(maxsize=64)  # noqa: B019 - one object per repository, gone with the process
    def tree(self, name: str) -> tuple[str, dict[str, Function]] | None:
        """Source and functions of ``commit:path``, or None when it cannot be parsed."""
        assert self._process.stdin
        assert self._process.stdout
        self._process.stdin.write(name.encode() + b"\n")
        self._process.stdin.flush()
        header = self._process.stdout.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            return None
        data = self._process.stdout.read(int(header[2]) + 1)[:-1]
        try:
            source = data.decode("utf-8")
            return source, functions(ast.parse(source))
        except (UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError):
            return None

    def close(self) -> None:
        """End the process."""
        self._process.kill()
        self._process.wait()


def commits(repository: Path) -> Iterator[tuple[str, str, str, str, list[str]]]:
    """Commit, parent, date, message and changed files of the package, for likely corrections."""
    log = git(
        repository, "log", "--no-merges", "--numstat", "--no-renames",
        "--format=%x01%H%x02%P%x02%cI%x02%B%x03", "--", "*.py",
    )  # fmt: skip
    for entry in re.split(r"\x01(?=[0-9a-f]{40,}\x02)", log)[1:]:  # a message can hold a \x01
        head, _, numbers = entry.partition("\x03")
        commit, parent, date, message = head.split("\x02", 3)
        if not MISTAKE.search(message) or not parent or " " in parent:
            continue
        files: list[str] = []
        lines = 0
        for row in numbers.strip().splitlines():
            added, deleted, path = [*row.split("\t"), "", ""][:3]
            if not own_code(path):
                continue
            files.append(path)
            lines += sum(int(n) if n.isdigit() else LINES + 1 for n in (added, deleted))
        if 0 < len(files) <= FILES and lines <= LINES:
            yield commit, parent, date, message.strip(), files


def _text(source: str, node: ast.AST) -> str:
    return " ".join((ast.get_source_segment(source, node) or ast.unparse(node)).split())


def mine(repository: Path) -> Iterator[Edit]:
    """Every function that a likely correction changed in expressions alone, newest first."""
    blobs = Blobs(repository)
    try:
        for commit, parent, date, message, files in commits(repository):
            for path in files:
                old, new = blobs.tree(f"{parent}:{path}"), blobs.tree(f"{commit}:{path}")
                if old is None or new is None:
                    continue
                for name in old[1].keys() & new[1].keys():
                    pairs = changed(old[1][name], new[1][name])
                    if pairs:
                        yield Edit(
                            commit, parent, date, message, path, name,
                            tuple(ast.unparse(x) for x, _ in pairs),
                            tuple(ast.unparse(y) for _, y in pairs),
                        )  # fmt: skip
    finally:
        blobs.close()
