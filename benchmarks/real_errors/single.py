"""Take one function out of its package, with everything that it needs, as one small file.

Nothing of a package is installed, imported or run. From its source the function is copied, and with
it the functions and constants of the package that it uses, and the ones that these use. A function
is dropped when it needs a class, a file, another package than the ones below or a name that cannot
be followed. What is left can compute and nothing else.
"""

from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

#: The only modules that a function may use.
ALLOWED: Final = frozenset(
    [
        "math",
        "cmath",
        "numpy",
        "scipy",
        "itertools",
        "functools",
        "operator",
        "numbers",
        "fractions",
        "decimal",
        "statistics",
        "collections",
        "typing",
        "typing_extensions",
        "warnings",
        "__future__",
    ]
)
#: Built-in names and attributes that reach beyond numbers.
FORBIDDEN: Final = frozenset(
    [
        "open",
        "exec",
        "eval",
        "compile",
        "__import__",
        "input",
        "globals",
        "locals",
        "vars",
        "setattr",
        "delattr",
        "breakpoint",
        "exit",
        "quit",
        "help",
        "memoryview",
        "load",
        "save",
        "savez",
        "savez_compressed",
        "loadtxt",
        "savetxt",
        "fromfile",
        "tofile",
        "genfromtxt",
        "memmap",
        "ctypeslib",
        "f2py",
        "distutils",
        "testing",
        "system",
        "popen",
        "fromregex",
        "DataSource",
        "__class__",
        "__subclasses__",
        "__globals__",
        "__builtins__",
        "__bases__",
        "__mro__",
        "__dict__",
        "__code__",
        "io",
        "weave",
        "LowLevelCallable",
        "urlretrieve",
        "datasets",
    ]
)
#: Decorators that make a function faster and change nothing that it returns.
FASTER: Final = frozenset({"jit", "njit", "vectorize", "guvectorize", "generated_jit"})
BUILTIN: Final = frozenset(dir(builtins))
LARGEST: Final = 60
Function = ast.FunctionDef


class NotAlone(Exception):
    """Why a function cannot be taken out of its package."""


@dataclass
class Module:
    """One source file: its text and where each of its names comes from."""

    path: Path
    text: str
    names: dict[str, ast.stmt] = field(default_factory=dict)
    twice: set[str] = field(default_factory=set)

    @classmethod
    def read(cls, path: Path, text: str) -> Module:
        """Find what a file defines at its top level; its lines end in one way."""
        text = text.replace("\r\n", "\n")
        out = cls(path, text)
        try:
            body = ast.parse(text).body
        except (SyntaxError, ValueError, RecursionError) as error:
            raise NotAlone("a file cannot be parsed") from error
        for node in body:
            for name in _defined(node):
                if name in out.names and not isinstance(node, ast.Import | ast.ImportFrom):
                    out.twice.add(name)
                out.names[name] = node
        return out


def _defined(node: ast.stmt) -> list[str]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return [node.name]
    if isinstance(node, ast.Import | ast.ImportFrom):
        return [alias.asname or alias.name.partition(".")[0] for alias in node.names]
    if isinstance(node, ast.Assign):
        return [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
        return [node.target.id]
    return []


def _free(node: ast.AST) -> set[str]:
    """The names that a piece of code takes from outside, built-in ones too, without annotations."""
    used: set[str] = set()
    bound: set[str] = set()
    todo = [node]
    while todo:
        part = todo.pop()
        for name, value in ast.iter_fields(part):
            if name in {"annotation", "returns"} or (
                name == "decorator_list" and isinstance(part, ast.FunctionDef)
            ):
                continue
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, ast.AST):
                    todo.append(item)
        if isinstance(part, ast.Name):
            (used if isinstance(part.ctx, ast.Load) else bound).add(part.id)
        elif isinstance(part, ast.arg):
            bound.add(part.arg)
        elif isinstance(part, ast.FunctionDef | ast.ClassDef) or (
            isinstance(part, ast.ExceptHandler) and part.name
        ):
            bound.add(part.name)
        elif isinstance(part, ast.Import | ast.ImportFrom):
            bound.update(alias.asname or alias.name.partition(".")[0] for alias in part.names)
        elif isinstance(part, ast.Global | ast.Nonlocal | ast.AsyncFunctionDef | ast.Await):
            raise NotAlone("the function keeps a state")
    return used - bound


def _harmless(node: ast.AST) -> None:
    """Nothing in a piece of code may reach beyond numbers."""
    attributes = {part.attr for part in ast.walk(node) if isinstance(part, ast.Attribute)}
    for name in sorted((attributes | _free(node)) & FORBIDDEN):
        raise NotAlone(f"it uses {name}")
    for part in ast.walk(node):
        if isinstance(part, ast.Import):
            modules = [alias.name for alias in part.names]
        elif isinstance(part, ast.ImportFrom):
            modules = [part.module or ""] if not part.level else [""]
        else:
            continue
        if any(module.partition(".")[0] not in ALLOWED for module in modules):
            raise NotAlone("it needs another package")
        if any(set(module.split(".")) & FORBIDDEN for module in modules):
            raise NotAlone("it needs another package")


class Package:
    """The files of a package, read one by one as they are needed."""

    def __init__(self, tree: Path) -> None:
        self.tree = tree
        self._files: dict[Path, Module] = {}

    def module(self, path: Path) -> Module:
        """A file of the package."""
        if path not in self._files:
            try:
                text = path.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError) as error:
                raise NotAlone("a file cannot be read") from error
            self._files[path] = Module.read(path, text)
        return self._files[path]

    def source(self, here: Module, node: ast.ImportFrom, name: str) -> tuple[Module, str]:
        """The file and the name behind ``from .part import name``."""
        wanted = next(a.name for a in node.names if (a.asname or a.name) == name)
        parts = node.module.split(".") if node.module else []
        if node.level:
            starts = [here.path.parents[node.level - 1]]
        else:
            starts = [p for p in here.path.parents if p == self.tree or self.tree in p.parents]
        for start in starts:
            place = start.joinpath(*parts)
            for file in (place.with_suffix(".py") if parts else None, place / "__init__.py"):
                if file is not None and file.is_file():
                    return self.module(file), wanted
        raise NotAlone("it needs another package")


def _written(module: Module, node: ast.stmt) -> str:
    """The text of a definition, without decorators that only make it faster."""
    lines = module.text.splitlines(keepends=True)
    first = node.lineno
    if isinstance(node, ast.FunctionDef):
        for decorator in node.decorator_list:
            called = decorator.func if isinstance(decorator, ast.Call) else decorator
            if getattr(called, "attr", getattr(called, "id", "")) not in FASTER:
                raise NotAlone("it has a decorator")
    assert node.end_lineno is not None
    return "".join(lines[first - 1 : node.end_lineno]).rstrip() + "\n"


def alone(package: Package, path: str, function: str, text: str | None = None) -> str:
    """The small file for one function; ``text`` stands in for the file that holds it."""
    file = package.tree / path
    home = Module.read(file, text) if text is not None else package.module(file)
    imports: dict[str, str] = {}
    pieces: dict[tuple[Path, int], tuple[ast.stmt, str]] = {}
    owner: dict[str, tuple[Path, int]] = {}
    order: list[tuple[Path, int]] = []

    def follow(module: Module, name: str, seen: tuple[tuple[Path, str], ...]) -> None:
        node = module.names.get(name)
        step = (module.path, name)
        if node is None or len(pieces) > LARGEST or len(seen) > LARGEST:
            raise NotAlone("a name cannot be followed")
        if name in module.twice:
            raise NotAlone("a name is defined twice")
        if isinstance(node, ast.Import):
            _harmless(node)
            alias = next(a for a in node.names if (a.asname or a.name.partition(".")[0]) == name)
            line = f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
            if imports.setdefault(name, line) != line:
                raise NotAlone("two things have one name")
            return
        if isinstance(node, ast.ImportFrom):
            if not node.level and (node.module or "").partition(".")[0] in ALLOWED:
                _harmless(node)
                alias = next(a for a in node.names if (a.asname or a.name) == name)
                line = f"from {node.module} import {alias.name}"
                line += f" as {alias.asname}" if alias.asname else ""
                if imports.setdefault(name, line) != line:
                    raise NotAlone("two things have one name")
                return
            other, real = package.source(module, node, name)
            if real != name:
                raise NotAlone("it is imported under another name")
            if step in seen:
                raise NotAlone("a name cannot be followed")
            follow(other, real, (*seen, step))
            return
        key = (module.path, node.lineno)
        for defined in _defined(node):
            if owner.setdefault(defined, key) != key or defined in imports:
                raise NotAlone("two things have one name")
        if key in pieces:
            return
        if isinstance(node, ast.ClassDef | ast.AsyncFunctionDef):
            raise NotAlone("it needs a class")
        _harmless(node)
        written = _written(module, node)
        pieces[key] = (node, written)
        for wanted in sorted(_free(node) - BUILTIN):
            follow(module, wanted, (*seen, step))
        order.append(key)

    follow(home, function, ())
    constants = [k for k in order if not isinstance(pieces[k][0], ast.FunctionDef)]
    functions = [k for k in order if isinstance(pieces[k][0], ast.FunctionDef)]
    lines = [
        "from __future__ import annotations\n",
        "\n",
        *sorted(f"{i}\n" for i in imports.values()),
    ]
    out = "".join(lines).rstrip() + "\n"
    if constants:
        out += "\n" + "".join(pieces[k][1] for k in constants)
    for key in functions:
        out += "\n\n" + pieces[key][1]
    return out
