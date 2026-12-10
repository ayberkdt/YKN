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


def _decorator_name(node: ast.expr, names: dict[str, str], modules: set[str]) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return names.get(target.id)
    if (
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id in modules
        and target.attr in DECORATORS
    ):
        return target.attr
    return None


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
    records: list[dict[str, Any]] = []

    def visit(body: list[ast.stmt], prefix: str, public_scope: bool) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.", public_scope and not node.name.startswith("_"))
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
                name = _decorator_name(decorator, names, modules)
                if name is None:
                    continue
                literal = _literal_call(decorator)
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

    visit(tree.body, "", True)
    return sorted(records, key=lambda r: (r["line"], r["symbol"] or ""))
