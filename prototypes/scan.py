"""Static discovery without importing project code. See provenance/03_registry.md.

Feasibility sketch of the scanner: source text is parsed with ``ast`` and
never executed. Only literal decorator arguments are extracted; anything
else is reported, not guessed. Diagnostic codes follow architecture/03_data_model.md.
"""

from __future__ import annotations

import ast
from typing import Any

DECORATORS = frozenset({"source", "scientific_method", "infrastructure"})
MAX_SOURCE_BYTES = 2_000_000


def _aliases(tree: ast.Module, shim_modules: frozenset[str]) -> tuple[dict[str, str], set[str]]:
    """Map local names to decorator names, and collect module aliases."""
    names: dict[str, str] = {}
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module.split(".")[-1].lstrip("_") in shim_modules:
                for alias in node.names:
                    if alias.name in DECORATORS:
                        names[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[-1].lstrip("_") in shim_modules:
                    modules.add(alias.asname or alias.name)
    return names, modules


_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _bindings(body: list[ast.stmt]) -> list[str]:
    """Names bound in one scope, one entry per binding; nested scopes are not entered."""
    found: list[str] = []
    stack: list[ast.AST] = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(node.name)
            continue
        if isinstance(node, (ast.Lambda, *_COMPREHENSIONS)):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                found.append("*" if alias.name == "*" else alias.asname or alias.name.split(".")[0])
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.append(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name or isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            found.append(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            found.append(node.rest)
        stack.extend(ast.iter_child_nodes(node))
    return found


def _rebound(tree: ast.Module, known: set[str]) -> set[str]:
    """Known decorator or module names that no longer provably refer to the shim.

    The shim import is the one expected module-level binding of each name; any
    other binding (assignment, def, class, second import, loop target, ``del``,
    ``global``) makes the name untrusted for the whole module, regardless of
    statement order. Not covered, and not coverable statically: ``exec``/``eval``,
    ``globals()`` or ``sys.modules`` writes, and patching from another module.
    The scanner reports what the source declares; it never claims what runs.
    """
    bound = _bindings(tree.body)
    suspect = {name for name in known if bound.count(name) != 1}
    if "*" in bound:
        suspect |= known  # a star import may rebind anything
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            suspect |= known & set(node.names)
    return suspect


def _escaped(tree: ast.Module, modules: set[str]) -> set[str]:
    """Module aliases used in any way other than reading a plain attribute.

    ``sm.source`` (load) is the only trusted use. Writing or deleting an
    attribute, reading a dunder such as ``sm.__dict__``, and every bare use of
    the alias (``setattr(sm, ...)``, ``vars(sm)``, ``other = sm``, passing it to
    a call) may change what ``sm.source`` means, so the alias stops being trusted.
    """
    plain: set[int] = set()
    suspect: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id not in modules:
                continue
            if isinstance(node.ctx, ast.Load) and not node.attr.startswith("__"):
                plain.add(id(node.value))
            else:
                suspect.add(node.value.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in modules and isinstance(node.ctx, ast.Load):
            suspect |= set() if id(node) in plain else {node.id}
    return suspect


def _decorator_name(
    node: ast.expr, names: dict[str, str], modules: set[str], rebound: set[str]
) -> tuple[str | None, bool]:
    """Return (decorator name, trusted). An untrusted name is reported, never extracted."""
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name) and target.id in names:
        return names[target.id], target.id not in rebound
    if (
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id in modules
        and target.attr in DECORATORS
    ):
        return target.attr, target.value.id not in rebound
    return None, True


def _literal_call(node: ast.expr) -> dict[str, Any] | None:
    """Return positional/keyword literals, or None if any argument is dynamic."""
    if not isinstance(node, ast.Call):
        return None
    values = [*node.args, *(k.value for k in node.keywords)]
    if any(k.arg is None for k in node.keywords):
        return None
    if not all(isinstance(v, ast.Constant) for v in values):
        return None
    return {
        "args": [a.value for a in node.args if isinstance(a, ast.Constant)],
        "kwargs": {
            k.arg: k.value.value
            for k in node.keywords
            if k.arg is not None and isinstance(k.value, ast.Constant)
        },
    }


def scan_source(
    text: str, path: str, *, shim_modules: frozenset[str] = frozenset({"scimeta", "scievidence"})
) -> list[dict[str, Any]]:
    """Scan one module. Returns records sorted by line; never raises on user code."""
    if len(text.encode("utf-8")) > MAX_SOURCE_BYTES:
        return [{"path": path, "symbol": None, "line": 0, "status": "error", "code": "SE3004"}]
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as exc:
        return [
            {"path": path, "symbol": None, "line": exc.lineno or 0, "status": "error", "code": "SE3001"}
        ]
    names, modules = _aliases(tree, shim_modules)
    known = set(names) | modules
    records: list[dict[str, Any]] = []

    def visit(body: list[ast.stmt], prefix: str, public_scope: bool, rebound: set[str]) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                inner = rebound | (known & set(_bindings(node.body)))
                public = public_scope and not node.name.startswith("_")
                visit(node.body, f"{prefix}{node.name}.", public, inner)
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            record: dict[str, Any] = {
                "path": path,
                "symbol": prefix + node.name,
                "line": node.lineno,
                "end_line": node.end_lineno,
                "declarations": [],
                "status": "extracted",
                "code": None,
            }
            for decorator in node.decorator_list:
                name, trusted = _decorator_name(decorator, names, modules, rebound)
                if name is None:
                    continue
                literal = _literal_call(decorator) if trusted else None
                if literal is None:
                    record["status"], record["code"] = "unsupported", "SE3002"
                else:
                    record["declarations"].append({"decorator": name, **literal})
            dunder = node.name.startswith("__") and node.name.endswith("__")
            is_public = public_scope and (not node.name.startswith("_") or dunder)
            if not record["declarations"] and record["status"] == "extracted":
                if not is_public or dunder:
                    continue
                record["status"], record["code"] = "unclassified", "SE3003"
            records.append(record)

    visit(tree.body, "", True, _rebound(tree, known) | _escaped(tree, modules))
    return sorted(records, key=lambda r: (r["line"], r["symbol"] or ""))
