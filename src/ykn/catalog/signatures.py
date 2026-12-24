"""The public functions of a project as their source writes them (ADR-0043).

:func:`functions` lists them with their parameters; :func:`matching` finds the ones a person
means by ``period``, ``orbit.period`` or ``src/mylib/orbit.py:period``. The source is parsed, and
nothing is imported or run, so defaults and annotations are the text of the source.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from ykn.catalog.build import SourceFile, module_of, posix_path

__all__ = ["Function", "Parameter", "functions", "matching"]

#: Calls that give text, and methods of a text that give another one.
_TEXT_CALLS: Final = frozenset({"ascii", "format", "repr", "str"})
_TEXT_METHODS: Final = frozenset(
    {"center", "format", "join", "ljust", "lower", "lstrip", "replace", "rjust", "rstrip"}
    | {"strip", "title", "upper", "zfill"}
)


@dataclass(frozen=True, slots=True)
class Parameter:
    """One parameter; ``default`` is ``None`` when a value has to be given."""

    name: str
    default: str | None = None
    annotation: str | None = None
    positional_only: bool = False

    def __str__(self) -> str:
        return self.name if self.default is None else f"{self.name}={self.default}"


@dataclass(frozen=True, slots=True)
class Function:
    """A public function or method: how it is imported, where it is and what it takes."""

    module: str
    name: str  # in its module: ``period``, or ``Orbit.period`` for a method
    path: str
    line: int
    parameters: tuple[Parameter, ...]  # without ``self``, ``*args`` and ``**kwargs``
    summary: str | None  # the first line of its docstring
    bound: bool = False  # called on an object that has to be made first
    awaited: bool = False
    attribute: bool = False  # a property: read, not called
    valued: bool = True  # it returns something, and neither text nor one value after the other

    @property
    def symbol(self) -> str:
        return f"{self.module}.{self.name}"

    @property
    def signature(self) -> str:
        return f"{self.name}({', '.join(map(str, self.parameters))})"


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef, skip: int) -> Iterator[Parameter]:
    given = node.args
    listed = [*given.posonlyargs, *given.args]
    defaults: list[ast.expr | None] = [None] * (len(listed) - len(given.defaults))
    pairs = [*zip(listed, [*defaults, *given.defaults], strict=True)][skip:]
    pairs += zip(given.kwonlyargs, given.kw_defaults, strict=True)
    for arg, default in pairs:
        yield Parameter(
            arg.arg,
            None if default is None else ast.unparse(default),
            None if arg.annotation is None else ast.unparse(arg.annotation),
            arg in given.posonlyargs,
        )


def _named(node: ast.expr) -> str:
    target = node.func if isinstance(node, ast.Call) else node
    return target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")


def _is_text(node: ast.expr) -> bool:
    """Whether the form of an expression says that it gives text, in one of its branches."""
    stack = [node]
    while stack:
        match stack.pop():
            case ast.JoinedStr() | ast.Constant(value=str()):
                return True
            case ast.Call(func=ast.Name(id=name)) if name in _TEXT_CALLS:
                return True
            case ast.Call(func=ast.Attribute(value=value, attr=name)) if name in _TEXT_METHODS:
                stack.append(value)
            case ast.BinOp(left=one, op=ast.Add() | ast.Mod(), right=two):
                stack += [one, two]
            case ast.IfExp(body=one, orelse=two):
                stack += [one, two]
            case ast.Subscript(value=value):
                stack.append(value)
    return False


def _is_valued(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether the function gives back something that could be compared with a number."""
    given = []
    stack: list[ast.AST] = [*node.body]
    while stack:
        part = stack.pop()
        if isinstance(part, ast.Yield | ast.YieldFrom):
            return False
        if isinstance(part, ast.Return) and part.value is not None:
            given.append(part.value)
        if not isinstance(part, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            stack += ast.iter_child_nodes(part)
    said = node.returns is not None and ast.unparse(node.returns).strip("'\"")
    return bool(given) and said != "str" and not any(map(_is_text, given))


def _function(
    node: ast.FunctionDef | ast.AsyncFunctionDef, module: str, path: str, owner: str | None
) -> Function:
    marks = {_named(decorator) for decorator in node.decorator_list}
    kind = marks & {"property", "cached_property", "setter", "deleter"}
    bound = owner is not None and not marks & {"staticmethod", "classmethod"}
    skip = int(owner is not None and "staticmethod" not in marks)  # self or cls
    doc = (ast.get_docstring(node) or "").strip()
    return Function(
        module=module,
        name=node.name if owner is None else f"{owner}.{node.name}",
        path=path,
        line=node.lineno,
        parameters=tuple(_parameters(node, skip)),
        summary=doc.splitlines()[0].strip() if doc else None,
        bound=bound,
        awaited=isinstance(node, ast.AsyncFunctionDef),
        attribute=owner is not None and bool(kind),
        valued=_is_valued(node),
    )


def functions(sources: Iterable[SourceFile]) -> Iterator[Function]:
    """The public functions and methods of ``sources``; a file that does not parse has none.

    Of several definitions of one name the last counts, as it does when the module is imported.
    """
    for source in sources:
        module = module_of(source)[0]
        if module is None or source.data is None:
            continue
        path = posix_path(source.path)
        try:
            tree = ast.parse(source.data, filename=path)
        except (SyntaxError, ValueError, RecursionError):
            continue
        bodies: list[tuple[str | None, list[ast.stmt]]] = [(None, tree.body)]
        bodies += [
            (node.name, node.body)
            for node in tree.body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        ]
        found: dict[str, Function] = {}
        for owner, body in bodies:
            for node in body:
                if isinstance(
                    node, ast.FunctionDef | ast.AsyncFunctionDef
                ) and not node.name.startswith("_"):
                    function = _function(node, module, path, owner)
                    found[function.name] = function
        yield from sorted(found.values(), key=lambda f: f.line)


def matching(listed: Sequence[Function], text: str) -> list[Function]:
    """The functions that ``text`` can mean: a name, the end of an import name, or a file.

    ``src/mylib/orbit.py`` means every function of the file, ``src/mylib/orbit.py:period`` one.
    An exact import name means that function, also when it ends another one.
    """
    path, colon, name = text.replace("\\", "/").rpartition(":")
    if not colon and text.endswith(".py"):
        path, name = name, ""
    if path:
        path = path.removeprefix("./")
        return [f for f in listed if f.path == path and name in ("", f.name)]
    exact = [f for f in listed if f.symbol == text]
    return exact or [f for f in listed if f.symbol.endswith(f".{text}")]
