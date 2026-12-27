"""Where a module changes a list, a dictionary or an object that it has made at its top.

``TABLE = []`` says little about ``TABLE`` when a loop below appends to it, or when a function does.
Only what stands in the module itself is found: another module can change the value as well.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import Final

__all__ = ["changes"]

_FUNCTIONS: Final = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
#: Methods of lists, dictionaries, sets and arrays that change them.
_CHANGING: Final = frozenset(
    {"append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse"}
    | {"update", "setdefault", "popitem", "add", "discard", "appendleft", "extendleft", "popleft"}
    | {"fill", "put", "resize", "itemset", "setflags", "__setitem__", "__delitem__"}
)


def changes(tree: ast.Module) -> dict[str, int]:
    """The names at the top of a module whose values are changed in place, each with one line.

    An attribute stands there as ``.table``, whatever it is an attribute of.
    """
    out: dict[str, int] = {}
    stack: list[tuple[ast.AST, frozenset[str], bool]] = [(tree, frozenset(), True)]
    while stack:
        node, hidden, top = stack.pop()
        if isinstance(node, _FUNCTIONS):
            hidden, top = hidden | _own_names(node), False
        line = getattr(node, "lineno", 0)
        for name in _changed_by(node, top):
            if name not in hidden:
                out[name] = min(out.get(name, line), line)
        stack.extend((child, hidden, top) for child in ast.iter_child_nodes(node))
    return out


def _own_names(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> frozenset[str]:
    """The names of a function that are not those of the module."""
    spec, shared, own = node.args, set[str](), set[str]()
    for argument in (*spec.posonlyargs, *spec.args, *spec.kwonlyargs, spec.vararg, spec.kwarg):
        if argument is not None:
            own.add(argument.arg)
    body = [node.body] if isinstance(node, ast.Lambda) else node.body
    for inner in (n for part in body for n in ast.walk(part)):
        if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Store):
            own.add(inner.id)
        elif isinstance(inner, ast.Global):
            shared.update(inner.names)
    return frozenset(own - shared)


def _changed_by(node: ast.AST, top: bool) -> Iterator[str]:
    """The names whose values a statement or a call changes. At the top, so may any bare call."""
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign | ast.Delete):
        targets = node.targets
    elif isinstance(node, ast.AugAssign | ast.AnnAssign | ast.For | ast.AsyncFor):
        targets = [node.target]
    for target in (inner for whole in targets for inner in _parts(whole)):
        if isinstance(target, ast.Subscript | ast.Attribute):
            yield from _held(target.value)
    called = node.func if isinstance(node, ast.Call) else None
    if isinstance(called, ast.Attribute) and called.attr in _CHANGING:
        yield from _held(called.value)
    if top and isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        call = node.value
        if not (isinstance(call.func, ast.Name) and call.func.id == "print"):
            given = (*call.args, *(k.value for k in call.keywords))
            yield from (value.id for value in given if isinstance(value, ast.Name))


def _parts(target: ast.expr) -> Iterator[ast.expr]:
    if isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            yield from _parts(element)
    else:
        yield target.value if isinstance(target, ast.Starred) else target


def _held(node: ast.expr) -> Iterator[str]:
    """``.b`` and ``a`` for ``a.b[0]``: what holds the thing that is changed."""
    while isinstance(node, ast.Attribute | ast.Subscript):
        if isinstance(node, ast.Attribute):
            yield f".{node.attr}"
        node = node.value
    if isinstance(node, ast.Name):
        yield node.id
