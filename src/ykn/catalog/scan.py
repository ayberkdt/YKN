"""Static discovery without importing project code (ROADMAP P2.2, SSS-PRV-004).

Ported from ``prototypes/scan.py``. Source text is parsed with :func:`ast.parse`
and never executed or imported: a module whose first statement raises is still
indexed. Only literal decorator arguments are extracted; anything else is
reported, never guessed. Diagnostic codes follow architecture/03_data_model.md.

Which decorators are recognised
-------------------------------
``source``, ``scientific_method`` and ``infrastructure`` are recognised when
they are imported

* from ``ykn`` or ``ykn.citations.scimeta`` (``from ykn import source``,
  ``import ykn`` with ``@ykn.source``), or
* from a configured decorator module (``[tool.ykn] decorator-modules``), matched
  by the last part of the module name without leading underscores, so
  ``from ._scimeta import source as src`` and ``import scimeta as sm`` both
  count for the module ``_scimeta``. ``from . import _scimeta as sm`` binds the
  module alias ``sm``.

Classification (provenance/03_registry.md, table of what the scanner sees)
--------------------------------------------------------------------------
* literal arguments: ``extracted``. Literals are JSON values written as Python
  displays: strings, integers, booleans, ``None``, lists, tuples and dicts with
  string keys. Floats are refused, as the decorators refuse them at run time
  (decimals are strings, ADR-0004), and so is a string with a lone surrogate.
* a name, call, starred argument or any other expression as an argument
  (``@source(KEY, ...)``, ``@source(JCGM_EQ_13)``): ``unsupported``, ``SE3002``.
  A reference to a constant is not resolved, because the name may be rebound
  where a static reader cannot see it.
* a decorator name or module alias that is rebound anywhere in the module or in
  the class body (assignment, ``def``, second import, ``global``, star import,
  ``del``), or imported under a conditional statement: untrusted, ``SE3002``.
* a module alias used as anything but a plain attribute read (``sm.x = ...``,
  ``setattr(sm, ...)``, ``vars(sm)``, ``sm.__dict__``, ``other = sm``): untrusted.
* a decorated function defined under a conditional statement (``if``, ``try``,
  ``with``, loops, ``match``), or whose name is bound more than once in its
  scope: ``unsupported``, ``SE3002``; which definition runs is not static.
* a declaration on a ``typing.overload`` stub: ``unsupported``, ``SE3002``
  (decorate the implementation); an undecorated stub is not recorded.
* a public function without a recognised decorator: ``unclassified``, ``SE3003``.
  When the module binds ``__all__`` once to a literal list or tuple of strings,
  a module-level name is public only if listed there; otherwise every name that
  does not start with ``_`` is public (a dynamic ``__all__`` is reported).
* syntax error: ``error``, ``SE3001``; more than :data:`MAX_SOURCE_BYTES` bytes:
  ``error``, ``SE3004``.

Not covered, and not coverable statically: ``exec``/``eval``, writes through
``globals()`` or ``sys.modules`` and patching from another module. The scanner
reports what the source declares; it never claims what runs.
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, Final

__all__ = [
    "DECORATORS",
    "MAX_LITERAL_DEPTH",
    "MAX_SOURCE_BYTES",
    "YKN_MODULES",
    "ModuleScan",
    "ScanSettings",
    "ast_digest",
    "normalized_text_digest",
    "scan_module",
    "scan_source",
]

DECORATORS: Final = frozenset({"source", "scientific_method", "infrastructure"})
#: Largest source file scanned, in bytes (``SE3004`` above it).
MAX_SOURCE_BYTES: Final = 2_000_000
#: Deepest literal display extracted from a decorator argument.
MAX_LITERAL_DEPTH: Final = 32
#: Absolute module names that always provide the decorators.
YKN_MODULES: Final = frozenset({"ykn", "ykn.citations.scimeta"})

_SCOPES: Final = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_COMPREHENSIONS: Final = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_CONTROL: Final = (
    ast.If,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Match,
    *((ast.TryStar,) if hasattr(ast, "TryStar") else ()),
)


@dataclass(frozen=True)
class ScanSettings:
    """Which module names provide the decorators, besides ``ykn`` itself.

    Names are compared by their last part without leading underscores, as the
    prototype did: ``_scimeta``, ``scimeta`` and ``pkg._scimeta`` are one name.
    With ``hidden`` a scan also records the functions that are not public.
    """

    decorator_modules: frozenset[str] = frozenset({"scimeta"})
    hidden: bool = False

    @classmethod
    def from_modules(cls, modules: Iterable[str]) -> ScanSettings:
        names = set()
        for module in modules:
            short = module.split(".")[-1].lstrip("_")
            if not short:
                raise ValueError(f"not a module name: {module!r}")
            names.add(short)
        return cls(frozenset(names))

    def is_shim(self, module: str, level: int) -> bool:
        if level == 0 and module in YKN_MODULES:
            return True
        return module.split(".")[-1].lstrip("_") in self.decorator_modules


def normalized_text_digest(data: bytes) -> str:
    """``sha256:`` of ``data`` with CRLF and lone CR line ends written as LF.

    A checkout with Windows line ends then hashes like one with Unix line ends.
    """
    text = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return "sha256:" + hashlib.sha256(text).hexdigest()


#: Per node type, the sorted fields :func:`_ast_tokens` writes (computed once per type).
_TOKEN_FIELDS: dict[type, tuple[str, ...]] = {}


def _ast_tokens(node: object, out: list[str]) -> None:
    """A serialization of ``node`` meant to stay the same across Python 3.11-3.13.

    So far it has run on Python 3.13 only; CI covers the other versions.
    Fields that are empty or ``None`` are left out (a field added by a newer
    Python, such as ``type_params``, is empty for old syntax), positions and
    expression contexts are ignored, and constants carry their type name.
    """
    if isinstance(node, ast.AST):
        kind = type(node)
        fields = _TOKEN_FIELDS.get(kind)
        if fields is None:
            fields = tuple(n for n in sorted(kind._fields) if n not in {"ctx", "type_comment"})
            _TOKEN_FIELDS[kind] = fields
        out.append(kind.__name__ + "(")
        for name in fields:
            value = getattr(node, name, None)
            if value is None or value == []:
                continue
            out.append(name + "=")
            _ast_tokens(value, out)
            out.append(",")
        out.append(")")
    elif isinstance(node, list):
        out.append("[")
        for item in node:
            _ast_tokens(item, out)
            out.append(",")
        out.append("]")
    else:
        out.append(f"{type(node).__name__}:{node!r}")


def ast_digest(node: ast.AST) -> str:
    """``sha256:`` of the normalized AST of ``node`` (insensitive to layout and comments)."""
    tokens: list[str] = []
    _ast_tokens(node, tokens)
    return "sha256:" + hashlib.sha256("".join(tokens).encode("utf-8")).hexdigest()


# --- names and their bindings --------------------------------------------------------


def _module_statements(
    body: list[ast.stmt], nested: bool = False
) -> Iterator[tuple[ast.stmt, bool]]:
    """Module-scope statements with whether each sits under control flow."""
    for node in body:
        yield node, nested
        if isinstance(node, _CONTROL):
            for name in ("body", "orelse", "finalbody"):
                yield from _module_statements(getattr(node, name, []) or [], True)
            for handler in getattr(node, "handlers", []) or []:
                yield from _module_statements(handler.body, True)
            for case in getattr(node, "cases", []) or []:
                yield from _module_statements(case.body, True)


@dataclass
class _Names:
    decorators: dict[str, str] = field(default_factory=dict)  # local name -> decorator
    modules: set[str] = field(default_factory=set)  # local module aliases
    conditional: set[str] = field(default_factory=set)  # imported under control flow


def _aliases(tree: ast.Module, settings: ScanSettings) -> _Names:
    """Map local names to decorator names, and collect module aliases."""
    names = _Names()
    for node, nested in _module_statements(tree.body):
        found: list[str] = []
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                local = alias.asname or alias.name
                if module and settings.is_shim(module, node.level) and alias.name in DECORATORS:
                    names.decorators[local] = alias.name
                    found.append(local)
                elif alias.name != "*" and (
                    (node.level == 0 and f"{module}.{alias.name}" in YKN_MODULES)
                    or alias.name.lstrip("_") in settings.decorator_modules
                ):
                    names.modules.add(local)
                    found.append(local)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if not settings.is_shim(alias.name, 0):
                    continue
                if alias.asname is None and alias.name.split(".")[0] == "ykn":
                    local = "ykn"  # import ykn.citations.scimeta binds ykn, which exports them
                else:
                    local = alias.asname or alias.name
                names.modules.add(local)
                found.append(local)
        if nested:
            names.conditional.update(found)
    return names


def _bindings(body: list[ast.stmt]) -> list[str]:
    """Names bound in one scope, one entry per binding; nested scopes are not entered."""
    found: list[str] = []
    stack: list[ast.AST] = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, _SCOPES):
            found.append(node.name)
            # Decorators and defaults are evaluated in this scope.
            stack.extend(node.decorator_list)
            if not isinstance(node, ast.ClassDef):
                stack.extend(node.args.defaults)
                stack.extend(d for d in node.args.kw_defaults if d is not None)
            else:
                stack.extend(node.bases)
                stack.extend(k.value for k in node.keywords)
            continue
        if isinstance(node, (ast.Lambda, *_COMPREHENSIONS)):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                found.append("*" if alias.name == "*" else alias.asname or alias.name.split(".")[0])
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            found.append(node.id)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            found.append(node.target.id)
            stack.append(node.value)
            continue
        elif (isinstance(node, ast.ExceptHandler) and node.name) or (
            isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name
        ):
            found.append(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            found.append(node.rest)
        stack.extend(ast.iter_child_nodes(node))
    return found


def _rebound(
    tree: ast.Module, known: set[str], bound: list[str] | None = None, *, text: str | None = None
) -> set[str]:
    """Known decorator or module names that no longer provably refer to the shim.

    The shim import is the one expected module-level binding of each name; any
    other binding (assignment, def, class, second import, loop target, ``del``,
    ``global``) makes the name untrusted for the whole module, regardless of
    statement order.
    """
    if not known:
        return set()  # every result below is a subset of ``known``
    if bound is None:
        bound = _bindings(tree.body)
    suspect = {name for name in known if bound.count(name) != 1}
    if "*" in bound:
        suspect |= known  # a star import may rebind anything
    if text is not None and "global" not in text and "nonlocal" not in text:
        # Only the ASCII keywords parse to these statements (another spelling is a syntax
        # error), so without them in the text there is none; the walk is most of a scan.
        return suspect
    for node in ast.walk(tree):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            suspect |= known & set(node.names)
    return suspect


def _escaped(tree: ast.Module, modules: set[str]) -> set[str]:
    """Module aliases used in any way other than reading a plain attribute."""
    if not modules:
        return set()  # only names in ``modules`` can be reported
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


def _decorator_name(node: ast.expr, names: _Names, untrusted: set[str]) -> tuple[str | None, bool]:
    """Return (decorator name, trusted). An untrusted name is reported, never extracted."""
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name) and target.id in names.decorators:
        return names.decorators[target.id], target.id not in untrusted
    if (
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id in names.modules
        and target.attr in DECORATORS
    ):
        return target.attr, target.value.id not in untrusted
    return None, True


def _is_overload(node: ast.expr) -> bool:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id == "overload"
    return isinstance(target, ast.Attribute) and target.attr == "overload"


# --- literals --------------------------------------------------------------------------


class _NotLiteral(Exception):
    pass


def _text(value: str) -> str:
    """``value``, unless no JSON file in UTF-8 can hold it."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise _NotLiteral("lone surrogate code point in a string") from None
    return value


def _literal(node: ast.expr, depth: int = 0) -> Any:
    """The JSON value written by ``node``, or :class:`_NotLiteral` with the reason."""
    if depth > MAX_LITERAL_DEPTH:
        raise _NotLiteral(f"literal nests deeper than {MAX_LITERAL_DEPTH} levels")
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, str):
            return _text(value)
        if value is None or isinstance(value, bool | int):
            return value
        kind = "float (write decimals as strings)" if isinstance(value, float) else "value"
        raise _NotLiteral(f"not a JSON {kind}: {ast.unparse(node)}")
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub | ast.UAdd)
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) is int
    ):
        value = node.operand.value
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.List | ast.Tuple):
        return [_literal(item, depth + 1) for item in node.elts]
    if isinstance(node, ast.Dict):
        out: dict[str, Any] = {}
        for key, item in zip(node.keys, node.values, strict=True):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                raise _NotLiteral("dict keys must be string literals")
            if key.value in out:
                raise _NotLiteral(f"duplicate key {key.value!r}")
            out[_text(key.value)] = _literal(item, depth + 1)
        return out
    if isinstance(node, ast.Name):
        raise _NotLiteral(
            f"refers to the name {node.id}; references to constants are not resolved "
            "(write the literal, or declare the method in a sidecar)"
        )
    if isinstance(node, ast.Starred):
        raise _NotLiteral("starred argument")
    raise _NotLiteral(f"not a literal: {ast.unparse(node)[:80]}")


def _literal_call(node: ast.expr) -> dict[str, Any]:
    """Return positional and keyword literals, or raise :class:`_NotLiteral`."""
    if not isinstance(node, ast.Call):
        raise _NotLiteral("decorator used without a call")
    if any(k.arg is None for k in node.keywords):
        raise _NotLiteral("** argument")
    args = [_literal(a) for a in node.args]
    kwargs: dict[str, Any] = {}
    for keyword in node.keywords:
        assert keyword.arg is not None
        kwargs[keyword.arg] = _literal(keyword.value)
    return {"args": args, "kwargs": kwargs}


# --- the module ------------------------------------------------------------------------


@dataclass(frozen=True)
class ModuleScan:
    """What one module declares.

    ``records`` are sorted by line. ``all_status`` is ``absent``, ``literal``
    (then ``all_names`` lists the names) or ``dynamic``. ``reexports`` are the
    unconditional module-level ``from X import a as b`` statements as
    ``(local name, module, name, level)``; ``star_imports`` the modules imported
    with ``*``.
    """

    path: str
    records: tuple[dict[str, Any], ...]
    all_status: str = "absent"
    all_names: tuple[str, ...] = ()
    reexports: tuple[tuple[str, str, str, int], ...] = ()
    star_imports: tuple[tuple[str, int], ...] = ()


def _error(path: str, line: int, code: str, message: str) -> dict[str, Any]:
    return {
        "path": path,
        "symbol": None,
        "line": line,
        "end_line": None,
        "declarations": [],
        "status": "error",
        "code": code,
        "message": message,
        "digest": None,
    }


def _all_names(tree: ast.Module, bound: list[str] | None = None) -> tuple[str, tuple[str, ...]]:
    if bound is None:
        bound = _bindings(tree.body)
    count = bound.count("__all__")
    if count == 0:
        return "absent", ()
    if count == 1:
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "__all__"
                and isinstance(node.value, ast.List | ast.Tuple)
            ):
                try:
                    value = _literal(node.value)
                except _NotLiteral:
                    break
                if all(isinstance(v, str) for v in value):
                    return "literal", tuple(sorted(set(value)))
    return "dynamic", ()


def scan_module(
    text: str,
    path: str,
    *,
    settings: ScanSettings | None = None,
) -> ModuleScan:
    """Scan one module's source text. Never raises on user code; never runs it."""
    settings = settings or ScanSettings()
    stem = path.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".py")
    if stem.lstrip("_") in settings.decorator_modules:
        # The decorator module itself (a vendored M1 shim): its public functions are the
        # decorators, not scientific methods, and are never classified (ADR-0002).
        return ModuleScan(path, ())
    if len(text.encode("utf-8")) > MAX_SOURCE_BYTES:
        message = f"larger than {MAX_SOURCE_BYTES} bytes"
        return ModuleScan(path, (_error(path, 0, "SE3004", message),))
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError) as exc:
        line = getattr(exc, "lineno", None) or 0
        message = f"cannot parse: {getattr(exc, 'msg', None) or exc}"
        return ModuleScan(path, (_error(path, line, "SE3001", message),))
    except RecursionError:
        return ModuleScan(path, (_error(path, 0, "SE3001", "cannot parse: nests too deeply"),))
    lines = text.splitlines(keepends=True)
    names = _aliases(tree, settings)
    known = set(names.decorators) | names.modules
    # one pass per scope body: the module's is read three times, a class's twice
    scopes: dict[int, list[str]] = {}

    def bindings(body: list[ast.stmt]) -> list[str]:
        found = scopes.get(id(body))
        if found is None:
            found = scopes[id(body)] = _bindings(body)
        return found

    module_bound = bindings(tree.body)
    untrusted = (
        _rebound(tree, known, module_bound, text=text)
        | _escaped(tree, names.modules)
        | names.conditional
    )
    all_status, all_names = _all_names(tree, module_bound)
    records: list[dict[str, Any]] = []

    def visit(
        body: list[ast.stmt],
        prefix: str,
        public_scope: bool,
        bad: set[str],
        top: bool,
        outer_conditional: bool,
    ) -> None:
        bound = bindings(body)
        stubs = [
            n.name
            for n, _ in _module_statements(body)
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
            and any(_is_overload(d) for d in n.decorator_list)
        ]
        for node, nested in _module_statements(body):
            conditional = nested or outer_conditional
            if isinstance(node, ast.ClassDef):
                inner = bad | (known & set(bindings(node.body)))
                public = public_scope and _public(node.name, top)
                visit(node.body, f"{prefix}{node.name}.", public, inner, False, conditional)
                continue
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            overload = any(_is_overload(d) for d in node.decorator_list)
            record = _function(node, prefix, path, lines, names, bad)
            dunder = node.name.startswith("__") and node.name.endswith("__")
            is_public = public_scope and (_public(node.name, top) or (dunder and not top))
            declared = bool(record["declarations"]) or record["status"] != "extracted"
            if declared and overload:
                _unsupported(
                    record, "declaration on an @overload stub; decorate the implementation"
                )
            elif declared and conditional:
                _unsupported(record, "defined under a conditional statement; not extracted")
            elif declared and bound.count(node.name) - stubs.count(node.name) != 1:
                _unsupported(record, "the name is bound more than once in its scope")
            if not declared:
                if overload or dunder or not (is_public or settings.hidden):
                    continue
                record["status"], record["code"] = "unclassified", "SE3003"
                record["message"] = "public function without a recognised decorator"
            records.append(record)

    def _public(name: str, top: bool) -> bool:
        if name.startswith("_"):
            return False
        return not (top and all_status == "literal" and name not in all_names)

    visit(tree.body, "", True, untrusted, True, False)
    reexports: list[tuple[str, str, str, int]] = []
    stars: list[tuple[str, int]] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    stars.append((node.module or "", node.level))
                else:
                    local = alias.asname or alias.name
                    reexports.append((local, node.module or "", alias.name, node.level))
    records.sort(key=lambda r: (r["line"], r["symbol"] or ""))
    return ModuleScan(
        path,
        tuple(records),
        all_status,
        all_names,
        tuple(sorted(reexports)),
        tuple(sorted(set(stars))),
    )


def _unsupported(record: dict[str, Any], message: str) -> None:
    record["status"], record["code"], record["message"] = "unsupported", "SE3002", message
    record["declarations"] = []


def _function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    prefix: str,
    path: str,
    lines: list[str],
    names: _Names,
    untrusted: set[str],
) -> dict[str, Any]:
    end = node.end_lineno or node.lineno
    raw = "".join(lines[node.lineno - 1 : end]).encode("utf-8")
    bare = ast.FunctionDef(
        name=node.name, args=node.args, body=node.body, decorator_list=[], returns=node.returns
    )
    record: dict[str, Any] = {
        "path": path,
        "symbol": prefix + node.name,
        "line": node.lineno,
        "end_line": end,
        "declarations": [],
        "status": "extracted",
        "code": None,
        "message": None,
        "digest": {"raw": normalized_text_digest(raw), "ast": ast_digest(bare)},
    }
    for decorator in node.decorator_list:
        name, trusted = _decorator_name(decorator, names, untrusted)
        if name is None:
            continue
        if not trusted:
            _unsupported(record, f"decorator name for {name} is rebound or untrusted")
            continue
        try:
            literal = _literal_call(decorator)
        except _NotLiteral as exc:
            _unsupported(record, f"{name}: {exc}")
            continue
        if record["status"] == "extracted":
            record["declarations"].append({"decorator": name, **literal})
    return record


def scan_source(
    text: str, path: str, *, shim_modules: frozenset[str] = frozenset({"scimeta", "scievidence"})
) -> list[dict[str, Any]]:
    """Scan one module and return its records sorted by line (the prototype interface)."""
    settings = ScanSettings.from_modules(shim_modules)
    return list(scan_module(text, path, settings=settings).records)
