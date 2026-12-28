"""Static, conservative call closure of an implementation symbol.

The subject revision of a method (``ykn.evidence.subject``) covers the AST
digest of its implementation; a private helper the implementation calls is
not part of it. :class:`CallIndex` closes that gap without running project
code: it reads the same source files as the catalog build
(:func:`ykn.catalog.build.collect_inputs`, junction-safe, size-limited),
parses a module only when a lookup reaches it, and returns, for one symbol,
the project functions, methods, classes and module-level values it may reach
(:class:`Closure`). Each member carries the scanner's normalized AST digest
(:func:`ykn.catalog.scan.ast_digest`), so layout and comment edits do not
change it; a docstring edit does, as for the implementation itself.

What is followed (every load of a name or attribute, called or not, because
a function passed as a value is called somewhere else):

* names defined at module level in the same module;
* names bound by ``import`` and ``from ... import``, absolute and relative,
  with aliases, through re-exports and ``*`` imports of project modules;
* ``module.attr`` when ``module`` is a project module;
* ``self.name`` and ``cls.name`` inside a method, through the class and its
  project base classes, and ``super().name``;
* ``Class.name`` and a class used as a value (its class body and its
  ``__new__``, ``__init__`` and ``__post_init__``);
* module-level values (a dispatch table, an alias, a cached object): the
  statements that bind them, and what they refer to;
* decorators of every member, and default argument values.

A method called on an object of unknown type (``rule.points()``) can be any
project method of that name. With at most :data:`MAX_CANDIDATES` such
methods they all become members marked ``certain: false``; with more, the
call is unresolved. A plain attribute load of an unknown object counts only
when a project class defines a ``property`` of that name. A local name bound
only by plain assignments of a display, a constant or a builtin container
constructor (``{}``, ``set()``), and a module-level name bound once that way,
hold builtin objects: their methods (``dict.get``) are not candidates. This
assumes the module-level name is not rebound from another module or through
``global``.

What cannot be resolved is recorded as an unresolved reason, never taken to
mean "no dependency": a call through a parameter or a local variable (a
callback), through an instance attribute, of a subscript or of a returned
callable, ``getattr`` with a computed name, ``eval``/``exec``/``globals``,
``importlib.import_module``, a name the module does not define, a project
module that is missing or cannot be parsed, a ``*`` import that may bind a
name, a module ``__getattr__``. Not seen at all (stated limits): operator
overloading and other implicit dunder calls, descriptors other than
``property``, attributes set from outside a class, and code outside the
source roots. The configured decorator modules (``_scimeta`` by default) are
YKN's declaration shims and count as external.

The work is bounded: at most :data:`MAX_MEMBERS` members and a call depth of
:data:`MAX_DEPTH`; a closure cut by either is ``truncated``. Everything is
deterministic for the same source bytes, including the truncation.
"""

from __future__ import annotations

import ast
import builtins
import copy
import re
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, Final

from ykn.catalog.build import SourceFile, module_of, posix_path
from ykn.catalog.changes import changes
from ykn.catalog.scan import DECORATORS, YKN_MODULES, ScanSettings, ast_digest

__all__ = [
    "MAX_CANDIDATES",
    "MAX_DEPTH",
    "MAX_MEMBERS",
    "CallIndex",
    "Closure",
    "Definition",
    "Meaning",
    "Member",
    "Unresolved",
]

#: Most members of one closure (the start symbol excluded).
MAX_MEMBERS: Final = 4096
#: Longest call chain followed from the start symbol.
MAX_DEPTH: Final = 64
#: Most project methods a call on an object of unknown type may stand for.
MAX_CANDIDATES: Final = 8
#: Longest chain of imports and re-exports followed for one name.
MAX_CHAIN: Final = 32

_BUILTINS: Final = frozenset(dir(builtins))
_DYNAMIC: Final = frozenset({"eval", "exec", "globals", "locals", "vars", "__import__"})
_CONSTRUCTORS: Final = ("__new__", "__init__", "__post_init__")
_SKIPPED_FIELDS: Final = frozenset({"annotation", "returns", "type_comment"})
_INDENTED_DEF: Final = re.compile(r"^[ \t]+(?:async[ \t]+)?def[ \t]+(\w+)", re.MULTILINE)
_FUNCTIONS: Final = (ast.FunctionDef, ast.AsyncFunctionDef)
_DISPLAYS: Final = (
    ast.Dict,
    ast.List,
    ast.Set,
    ast.Tuple,
    ast.DictComp,
    ast.ListComp,
    ast.SetComp,
    ast.Constant,
    ast.JoinedStr,
)
_CONTAINERS: Final = frozenset({"dict", "list", "set", "tuple", "frozenset", "sorted"})
_BLOCKS: Final = (ast.If, ast.Try, ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)

_Key = tuple[str, str]  # (module, qualified name inside it: "f" or "Class.method")


@dataclass(frozen=True)
class Member:
    """One project function, method, class or module-level value of a closure."""

    symbol: str
    kind: str  # "function", "method", "class" or "global"
    path: str
    digest: str
    certain: bool  # False when reached only through a name-matched method candidate


@dataclass(frozen=True)
class Unresolved:
    """A call or name in ``symbol`` that may reach project code the index cannot name."""

    symbol: str
    reason: str


@dataclass(frozen=True)
class Closure:
    """The static call closure of ``start`` (see the module documentation)."""

    start: str
    found: bool
    members: tuple[Member, ...]
    calls: tuple[tuple[str, str, bool], ...]  # (caller, callee, certain), sorted
    unresolved: tuple[Unresolved, ...]
    truncated: bool

    @property
    def complete(self) -> bool:
        """True when the start was found, nothing is unresolved and nothing was cut."""
        return self.found and not self.unresolved and not self.truncated

    def digests(self) -> dict[str, str]:
        """``{member symbol: AST digest}``."""
        return {m.symbol: m.digest for m in self.members}

    def revision_body(self) -> dict[str, Any]:
        """The part of a subject revision this closure contributes (reasons excluded)."""
        return {"found": self.found, "truncated": self.truncated, "members": self.digests()}

    def reasons(self) -> list[str]:
        """``"symbol: reason"`` for every unresolved entry, plus truncation."""
        out = [f"{u.symbol}: {u.reason}" for u in self.unresolved]
        if self.truncated:
            out.append(f"{self.start}: closure truncated at {MAX_MEMBERS} members or depth")
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "found": self.found,
            "complete": self.complete,
            "truncated": self.truncated,
            "members": [
                {
                    "symbol": m.symbol,
                    "kind": m.kind,
                    "path": m.path,
                    "digest": m.digest,
                    "certain": m.certain,
                }
                for m in self.members
            ],
            "calls": [list(c) for c in self.calls],
            "unresolved": [{"symbol": u.symbol, "reason": u.reason} for u in self.unresolved],
        }


# --- parsed modules -----------------------------------------------------------------------


@dataclass(frozen=True)
class Definition:
    """The source of a function, method, class or module-level value."""

    symbol: str
    kind: str  # "function", "method", "class" or "global"
    module: str
    owner: str | None  # the class of a method
    path: str
    nodes: tuple[ast.stmt, ...]  # one, or every statement that binds a module-level name


@dataclass(frozen=True)
class Meaning:
    """What a name at the top of a module stands for.

    ``kind`` is ``project`` (``name`` is the symbol of a member), ``module`` (a module of the
    project), ``external`` (a dotted name such as ``numpy.linalg.norm``), ``builtin`` or
    ``unknown`` (``name`` says why).
    """

    kind: str
    name: str


@dataclass
class _Class:
    node: ast.ClassDef
    methods: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = field(default_factory=dict)
    properties: set[str] = field(default_factory=set)
    fields: set[str] = field(default_factory=set)  # class-level names and self.<name> stores


@dataclass
class _Module:
    name: str
    path: str
    package: bool
    problem: str | None = None
    bindings: dict[str, list[ast.stmt]] = field(default_factory=dict)
    imports: dict[str, tuple[str, str | None] | None] = field(default_factory=dict)
    stars: list[str | None] = field(default_factory=list)
    classes: dict[str, _Class] = field(default_factory=dict)
    dynamic: bool = False  # defines a module-level __getattr__
    #: Module-level names that a function declares ``global``, with the names of such functions.
    rebound: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class _Ref:
    """What a name or attribute expression denotes.

    ``kind`` is ``unit`` (a project member, ``key``), ``module`` (``detail`` is
    its name), ``external``, ``unresolved`` (``detail`` says why), ``self``,
    ``super``, ``local`` (a function or class defined inside the member),
    ``param``, ``localvar``, ``field`` (an instance attribute), ``missing`` (an
    attribute not found on the own class) or ``object`` (a value of unknown type).
    """

    kind: str
    key: _Key | None = None
    detail: str = ""


_BEYOND: Final = Meaning("unknown", "relative import beyond the top-level package")
_EXTERNAL: Final = _Ref("external")
_OBJECT: Final = _Ref("object")


@dataclass
class _Scope:
    module: _Module
    cls: str | None = None
    self_name: str | None = None
    params: set[str] = field(default_factory=set)
    defs: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    imports: dict[str, tuple[str, str | None] | None] = field(default_factory=dict)
    builtin: set[str] = field(default_factory=set)  # local names only bound to builtin values


@dataclass
class _Unit:
    symbol: str
    kind: str
    path: str
    digest: str
    calls: dict[_Key, bool] = field(default_factory=dict)  # callee -> certain
    reasons: set[str] = field(default_factory=set)

    def call(self, key: _Key, certain: bool = True) -> None:
        self.calls[key] = self.calls.get(key, False) or certain


def _relative(module: str, package: bool, target: str | None, level: int) -> str | None:
    if level == 0:
        return target or None
    base = module.split(".") if package else module.split(".")[:-1]
    if level - 1 > len(base):
        return None
    base = base[: len(base) - (level - 1)]
    return ".".join([*base, target] if target else base) or None


def _stored_names(target: ast.expr) -> Iterator[str]:
    for node in ast.walk(target):
        if isinstance(node, ast.Name):
            yield node.id


def _module_statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Module-scope statements, including those under ``if``/``try``/``with``/loops."""
    stack = list(reversed(body))
    while stack:
        stmt = stack.pop()
        yield stmt
        if isinstance(stmt, _BLOCKS):
            nested: list[ast.stmt] = [*stmt.body]
            if not isinstance(stmt, ast.With | ast.AsyncWith):
                nested.extend(stmt.orelse)
            if isinstance(stmt, ast.Try):
                for handler in stmt.handlers:
                    nested.extend(handler.body)
                nested.extend(stmt.finalbody)
            stack.extend(reversed(nested))


def _is_property(decorator: ast.expr) -> bool:
    name = decorator.attr if isinstance(decorator, ast.Attribute) else None
    if isinstance(decorator, ast.Name):
        name = decorator.id
    return name in {"property", "cached_property"}


def _first_param(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    args = [*node.args.posonlyargs, *node.args.args]
    if not args:
        return None
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Name) and decorator.id == "staticmethod":
            return None
    return args[0].arg


def _parse_class(node: ast.ClassDef) -> _Class:
    info = _Class(node)
    for stmt in node.body:
        if isinstance(stmt, _FUNCTIONS):
            info.methods[stmt.name] = stmt
            if any(_is_property(d) for d in stmt.decorator_list):
                info.properties.add(stmt.name)
            first = _first_param(stmt)
            if first is None:
                continue
            for inner in ast.walk(stmt):
                if (
                    isinstance(inner, ast.Attribute)
                    and isinstance(inner.ctx, ast.Store)
                    and isinstance(inner.value, ast.Name)
                    and inner.value.id == first
                ):
                    info.fields.add(inner.attr)
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                info.fields.update(_stored_names(target))
        elif isinstance(stmt, ast.AnnAssign | ast.AugAssign):
            info.fields.update(_stored_names(stmt.target))
    return info


def _parse_module(name: str, path: str, package: bool, data: bytes | None) -> _Module:
    module = _Module(name, path, package)
    if data is None:
        module.problem = "larger than the source size limit"
        return module
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        tree = ast.parse(text, filename=path)
    except UnicodeDecodeError:
        module.problem = "not UTF-8"
        return module
    except (SyntaxError, ValueError, RecursionError) as exc:
        module.problem = f"cannot parse: {type(exc).__name__}"
        return module
    for stmt in _module_statements(tree.body):
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname:
                    module.imports[alias.asname] = (alias.name, None)
                else:
                    top = alias.name.split(".")[0]
                    module.imports[top] = (top, None)
        elif isinstance(stmt, ast.ImportFrom):
            base = _relative(name, package, stmt.module, stmt.level)
            for alias in stmt.names:
                if alias.name == "*":
                    module.stars.append(base)
                else:
                    bound = alias.asname or alias.name
                    module.imports[bound] = None if base is None else (base, alias.name)
        elif isinstance(stmt, (*_FUNCTIONS, ast.ClassDef)):
            module.bindings.setdefault(stmt.name, []).append(stmt)
            if isinstance(stmt, _FUNCTIONS) and stmt.name == "__getattr__":
                module.dynamic = True
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                for bound in _stored_names(target):
                    module.bindings.setdefault(bound, []).append(stmt)
        elif isinstance(stmt, ast.AnnAssign | ast.AugAssign):
            for bound in _stored_names(stmt.target):
                module.bindings.setdefault(bound, []).append(stmt)
        elif isinstance(stmt, ast.For | ast.AsyncFor | ast.With | ast.AsyncWith):
            targets = (
                [stmt.target]
                if isinstance(stmt, ast.For | ast.AsyncFor)
                else [i.optional_vars for i in stmt.items if i.optional_vars is not None]
            )
            for target in targets:
                for bound in _stored_names(target):
                    module.bindings.setdefault(bound, []).append(stmt)
    for bound, stmts in module.bindings.items():
        if len(stmts) == 1 and isinstance(stmts[0], ast.ClassDef):
            module.classes[bound] = _parse_class(stmts[0])
    if "global " in text:
        for function in (n for n in ast.walk(tree) if isinstance(n, _FUNCTIONS)):
            declared = [n for n in ast.walk(function) if isinstance(n, ast.Global)]
            for bound in dict.fromkeys(name for node in declared for name in node.names):
                module.rebound.setdefault(bound, []).append(function.name)
    return module


def _children(node: ast.AST) -> Iterator[ast.AST]:
    """Child nodes without annotations (they are not evaluated as calls)."""
    for name, value in ast.iter_fields(node):
        if name in _SKIPPED_FIELDS:
            continue
        if isinstance(value, ast.AST):
            yield value
        elif isinstance(value, list):
            yield from (item for item in value if isinstance(item, ast.AST))


def _nodes(roots: Iterable[ast.AST]) -> Iterator[ast.AST]:
    stack = list(roots)
    while stack:
        node = stack.pop()
        yield node
        stack.extend(_children(node))


def _function_scope(
    module: _Module,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    cls: str | None,
) -> _Scope:
    scope = _Scope(module, cls=cls, self_name=_first_param(node) if cls is not None else None)
    declared_global: set[str] = set()
    literal: dict[str, list[ast.expr]] = {}  # name -> values of its plain assignments
    plain: set[int] = set()  # the Name nodes of those assignments
    other: set[str] = set()  # names bound any other way
    roots: list[ast.AST] = [node.args, *node.body]
    for inner in _nodes(roots):
        if isinstance(inner, ast.Assign | ast.AnnAssign) and inner.value is not None:
            targets = inner.targets if isinstance(inner, ast.Assign) else [inner.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                literal.setdefault(targets[0].id, []).append(inner.value)
                plain.add(id(targets[0]))
        if isinstance(inner, ast.arguments):
            every = [*inner.posonlyargs, *inner.args, *inner.kwonlyargs]
            every += [a for a in (inner.vararg, inner.kwarg) if a is not None]
            scope.params.update(a.arg for a in every)
        elif isinstance(inner, (*_FUNCTIONS, ast.ClassDef)):
            scope.defs.add(inner.name)
        elif isinstance(inner, ast.Name) and not isinstance(inner.ctx, ast.Load):
            scope.names.add(inner.id)
            if id(inner) not in plain:
                other.add(inner.id)
        elif isinstance(inner, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and inner.name:
            scope.names.add(inner.name)
            other.add(inner.name)
        elif isinstance(inner, ast.Global):
            declared_global.update(inner.names)
        elif isinstance(inner, ast.Import):
            for alias in inner.names:
                if alias.asname:
                    scope.imports[alias.asname] = (alias.name, None)
                else:
                    top = alias.name.split(".")[0]
                    scope.imports[top] = (top, None)
        elif isinstance(inner, ast.ImportFrom):
            base = _relative(module.name, module.package, inner.module, inner.level)
            for alias in inner.names:
                if alias.name != "*":
                    bound = alias.asname or alias.name
                    scope.imports[bound] = None if base is None else (base, alias.name)
    scope.names -= declared_global | set(scope.imports)
    scope.params -= declared_global
    shadowed = scope.names | scope.params | scope.defs | set(scope.imports)
    scope.builtin = {
        name
        for name, values in literal.items()
        if name in scope.names
        and name not in other | scope.params | scope.defs
        and all(_builtin_value(v, module, shadowed) for v in values)
    }
    return scope


def _builtin_value(value: ast.expr, module: _Module, shadowed: set[str]) -> bool:
    """``value`` is a display, a constant or a call of a builtin container constructor.

    Such a value is a builtin object, so its methods (``dict.get``, ``set.add``)
    are not project code.
    """
    if isinstance(value, _DISPLAYS):
        return True
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        name = value.func.id
        return (
            name in _CONTAINERS
            and name not in shadowed
            and name not in module.bindings
            and name not in module.imports
        )
    return False


# --- the index --------------------------------------------------------------------------


class CallIndex:
    """Module table of the source files of a project; computes :class:`Closure` objects.

    ``sources`` are the files of :func:`ykn.catalog.build.collect_inputs`;
    ``decorator_modules`` the configured YKN decorator modules (external).
    Modules are parsed on first use; results are cached, so one index serves
    every method of a catalog. Nothing is imported or run.
    """

    def __init__(
        self,
        sources: Iterable[SourceFile],
        *,
        decorator_modules: Iterable[str] = ("_scimeta",),
        max_members: int = MAX_MEMBERS,
        max_depth: int = MAX_DEPTH,
    ) -> None:
        self.max_members = max_members
        self.max_depth = max_depth
        self._shims = ScanSettings.from_modules(decorator_modules).decorator_modules
        self._files: dict[str, tuple[str, bool, bytes | None]] = {}
        self._duplicates: set[str] = set()
        for source in sorted(sources, key=lambda s: posix_path(s.path)):
            rel = posix_path(source.path)
            name, package = module_of(source)
            if name is None:
                continue
            if name in self._files:
                self._duplicates.add(name)
                continue
            self._files[name] = (rel, package, source.data)
        self._tops = {name.split(".")[0] for name in self._files}
        self._modules: dict[str, _Module] = {}
        self._names: dict[tuple[str, str], _Ref] = {}
        self._meanings: dict[tuple[str, str], Meaning] = {}
        self._units: dict[_Key, _Unit] = {}
        self._closures: dict[str, Closure] = {}
        self._changes: dict[str, dict[str, int]] = {}
        self._method_names: dict[str, list[str]] | None = None

    # --- modules and names ------------------------------------------------------------

    def _shim(self, name: str) -> bool:
        return name.split(".")[-1].lstrip("_") in self._shims

    def _module(self, name: str) -> _Module | None:
        if name not in self._files:
            return None
        if name not in self._modules:
            path, package, data = self._files[name]
            module = _parse_module(name, path, package, data)
            if name in self._duplicates:
                module.problem = "the module name is defined in two source roots"
            self._modules[name] = module
        return self._modules[name]

    def _module_ref(self, name: str) -> _Ref:
        if self._shim(name):
            return _EXTERNAL
        if name in self._files:
            return _Ref("module", detail=name)
        if name.split(".")[0] in self._tops:
            return _Ref("unresolved", detail=f"project module {name} is not in the source roots")
        return _EXTERNAL

    def _import(self, target: tuple[str, str | None] | None, depth: int) -> _Ref:
        if target is None:
            return _Ref("unresolved", detail="relative import beyond the top-level package")
        base, attr = target
        if attr is None:
            return self._module_ref(base)
        ref = self._module_ref(base)
        if ref.kind != "module":
            return ref
        return self._attribute(ref, attr, depth + 1)

    def _resolve_name(self, module: _Module, name: str, depth: int = 0) -> _Ref:
        cached = self._names.get((module.name, name))
        if cached is not None:
            return cached
        if depth > MAX_CHAIN:
            return _Ref("unresolved", detail=f"import chain for {name} too long or cyclic")
        ref = self._lookup(module, name, depth)
        self._names[(module.name, name)] = ref
        return ref

    def _lookup(self, module: _Module, name: str, depth: int) -> _Ref:
        if module.problem is not None:
            return _Ref("unresolved", detail=f"module {module.name}: {module.problem}")
        if name in module.bindings:
            return _Ref("unit", key=(module.name, name))
        if name in module.imports:
            return self._import(module.imports[name], depth)
        external_star = False
        for star in module.stars:
            if star is None:
                return _Ref("unresolved", detail=f"{name} may come from a relative * import")
            ref = self._module_ref(star)
            if ref.kind == "module":
                inner = self._module(star)
                if inner is None:
                    continue
                found = self._resolve_name(inner, name, depth + 1)
                if found.kind != "unresolved" or not found.detail.startswith("unknown name"):
                    return found
            elif ref.kind == "unresolved":
                return _Ref("unresolved", detail=f"{name} may come from * import of {star}")
            else:
                external_star = True
        if external_star or name in _BUILTINS or (name.startswith("__") and name.endswith("__")):
            return _EXTERNAL
        if module.dynamic:
            return _Ref("unresolved", detail=f"{name} may come from {module.name}.__getattr__")
        return _Ref("unresolved", detail=f"unknown name {name} in {module.name}")

    def _attribute(self, ref: _Ref, attr: str, depth: int = 0) -> _Ref:
        if ref.kind == "module":
            sub = f"{ref.detail}.{attr}"
            if sub in self._files:
                return self._module_ref(sub)
            module = self._module(ref.detail)
            if module is None:
                return _Ref("unresolved", detail=f"module {ref.detail} is not readable")
            return self._resolve_name(module, attr, depth + 1)
        if ref.kind == "unit" and ref.key is not None:
            kind = self._kind(ref.key)
            if kind == "class":
                return self._class_attr(ref.key, attr, frozenset())
            if kind == "function":
                return ref  # an attribute of a function (cache_clear): the function itself
            if kind == "global" and self._builtin_global(ref.key):
                return _EXTERNAL
            return _Ref("object", detail=attr)
        if ref.kind in {"external", "unresolved"}:
            return ref
        return _Ref("object", detail=attr)

    def _builtin_global(self, key: _Key) -> bool:
        """The module-level name is bound once, to a builtin value (see :func:`_builtin_value`)."""
        module = self._module(key[0])
        stmts = module.bindings.get(key[1], []) if module is not None else []
        if module is None or len(stmts) != 1:
            return False
        stmt = stmts[0]
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            value: ast.expr | None = stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            value = stmt.value
        else:
            return False
        target = stmt.targets[0] if isinstance(stmt, ast.Assign) else stmt.target
        return (
            isinstance(target, ast.Name)
            and value is not None
            and _builtin_value(value, module, set())
        )

    def _class_attr(self, key: _Key, attr: str, seen: frozenset[_Key]) -> _Ref:
        """``attr`` on the class ``key``: a method unit, ``field``, ``missing`` or ``external``.

        ``missing`` with detail ``open`` means a base class is not a project
        class the index can read (it may define the attribute).
        """
        module = self._module(key[0])
        info = module.classes.get(key[1]) if module is not None else None
        if module is None or info is None or key in seen:
            return _Ref("missing", detail="open")
        if attr in info.methods:
            return _Ref("unit", key=(key[0], f"{key[1]}.{attr}"))
        if attr in info.fields:
            return _Ref("field", detail=attr)
        open_base = external_base = False
        for base in info.node.bases:
            ref = self._expression(_Scope(module), base)
            if ref.kind == "unit" and ref.key is not None and self._kind(ref.key) == "class":
                found = self._class_attr(ref.key, attr, seen | {key})
                if found.kind != "missing":
                    return found
                open_base |= found.detail == "open"
            elif ref.kind == "external":
                external_base = True
            else:
                open_base = True
        if open_base:
            return _Ref("missing", detail="open")
        if external_base:
            return _EXTERNAL
        return _Ref("missing", detail="closed")

    def _kind(self, key: _Key) -> str:
        if "." in key[1]:
            return "method"
        module = self._module(key[0])
        stmts = module.bindings.get(key[1], []) if module is not None else []
        if len(stmts) == 1 and isinstance(stmts[0], _FUNCTIONS):
            return "function"
        if len(stmts) == 1 and isinstance(stmts[0], ast.ClassDef):
            return "class"
        return "global"

    def _expression(self, scope: _Scope, node: ast.expr) -> _Ref:
        if isinstance(node, ast.Name):
            name = node.id
            if scope.self_name is not None and name == scope.self_name:
                return _Ref("self")
            if name in scope.defs:
                return _Ref("local")
            if name in scope.imports:
                return self._import(scope.imports[name], 0)
            if name in scope.params:
                return _Ref("param", detail=name)
            if name in scope.builtin:
                return _EXTERNAL
            if name in scope.names:
                return _Ref("localvar", detail=name)
            return self._resolve_name(scope.module, name)
        if isinstance(node, ast.Attribute):
            base = self._expression(scope, node.value)
            if base.kind in {"self", "super"} and scope.cls is not None:
                key = (scope.module.name, scope.cls)
                if base.kind == "self":
                    return self._class_attr(key, node.attr, frozenset())
                return self._super_attr(key, node.attr)
            return self._attribute(base, node.attr)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "super"
            and scope.cls is not None
        ):
            return _Ref("super")
        return _OBJECT

    def _super_attr(self, key: _Key, attr: str) -> _Ref:
        module = self._module(key[0])
        info = module.classes.get(key[1]) if module is not None else None
        if module is None or info is None:
            return _Ref("missing", detail="open")
        open_base = False
        for base in info.node.bases:
            ref = self._expression(_Scope(module), base)
            if ref.kind == "unit" and ref.key is not None and self._kind(ref.key) == "class":
                found = self._class_attr(ref.key, attr, frozenset({key}))
                if found.kind != "missing":
                    return found
                open_base |= found.detail == "open"
            elif ref.kind != "external":
                open_base = True
        return _Ref("missing", detail="open") if open_base else _EXTERNAL

    # --- candidates for calls on objects of unknown type -----------------------------

    def _candidates(self, unit: _Unit, attr: str, *, call: bool) -> None:
        if self._method_names is None:
            names: dict[str, set[str]] = {}
            for name, (_, _, data) in self._files.items():
                if data is None:
                    continue
                text = data.decode("utf-8", errors="replace")
                for found in _INDENTED_DEF.findall(text):
                    names.setdefault(found, set()).add(name)
            self._method_names = {k: sorted(v) for k, v in names.items()}
        found_keys: list[_Key] = []
        for name in self._method_names.get(attr, []):
            module = self._module(name)
            if module is None or module.problem is not None:
                if call:
                    unit.reasons.add(f".{attr}() may be a method of unreadable module {name}")
                continue
            for cls, info in sorted(module.classes.items()):
                if attr in info.methods and (call or attr in info.properties):
                    found_keys.append((name, f"{cls}.{attr}"))
        if len(found_keys) > MAX_CANDIDATES:
            what = f".{attr}()" if call else f".{attr}"
            unit.reasons.add(
                f"{what} on an object of unknown type matches {len(found_keys)} project methods"
            )
            return
        for key in found_keys:
            unit.call(key, certain=False)

    # --- members ---------------------------------------------------------------------

    def _unit(self, key: _Key) -> _Unit:
        if key in self._units:
            return self._units[key]
        module = self._module(key[0])
        assert module is not None
        kind = self._kind(key)
        symbol = f"{key[0]}.{key[1]}"
        if kind == "method":
            cls, name = key[1].split(".", 1)
            node: ast.AST = module.classes[cls].methods[name]
            unit = _Unit(symbol, kind, module.path, ast_digest(node))
            assert isinstance(node, _FUNCTIONS)
            self._walk_function(unit, module, node, cls)
        else:
            stmts = module.bindings[key[1]]
            if kind == "function":
                unit = _Unit(symbol, kind, module.path, ast_digest(stmts[0]))
            elif kind == "class":
                assert isinstance(stmts[0], ast.ClassDef)
                unit = _Unit(symbol, kind, module.path, ast_digest(_class_shell(stmts[0])))
            else:
                body = ast.Module(body=list(stmts), type_ignores=[])
                unit = _Unit(symbol, kind, module.path, ast_digest(body))
            for stmt in stmts:
                if isinstance(stmt, _FUNCTIONS):
                    self._walk_function(unit, module, stmt, None)
                elif isinstance(stmt, ast.ClassDef):
                    self._walk_class(unit, module, stmt)
                else:
                    self._walk(unit, _Scope(module), [stmt])
        unit.calls.pop(key, None)
        self._units[key] = unit
        return unit

    def _walk_function(
        self,
        unit: _Unit,
        module: _Module,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        cls: str | None,
    ) -> None:
        outer = _Scope(module)
        defaults: list[ast.AST] = [*node.args.defaults]
        defaults += [d for d in node.args.kw_defaults if d is not None]
        decorators = [d for d in node.decorator_list if not _transparent(d)]
        self._walk(unit, outer, [*decorators, *defaults])
        self._walk(unit, _function_scope(module, node, cls), node.body)

    def _walk_class(self, unit: _Unit, module: _Module, node: ast.ClassDef) -> None:
        scope = _Scope(module)
        body = [s for s in node.body if not isinstance(s, _FUNCTIONS)]
        for stmt in body:
            for inner in _nodes([stmt]):
                if isinstance(inner, ast.Name) and not isinstance(inner.ctx, ast.Load):
                    scope.names.add(inner.id)
        self._walk(unit, scope, [*node.decorator_list, *node.bases, *node.keywords, *body])
        for name in _CONSTRUCTORS:
            ref = self._class_attr((module.name, node.name), name, frozenset())
            if ref.kind == "unit" and ref.key is not None:
                unit.call(ref.key)
            elif ref.kind == "missing" and ref.detail == "open":
                unit.reasons.add(f"{name} may come from a base class the index cannot read")

    def _walk(self, unit: _Unit, scope: _Scope, roots: Iterable[ast.AST]) -> None:
        for node in _nodes(roots):
            if isinstance(node, ast.Call):
                self._call(unit, scope, node)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                self._use(unit, self._expression(scope, node))
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                ref = self._expression(scope, node)
                self._use(unit, ref)
                if ref.kind == "object" and ref.detail:
                    self._candidates(unit, node.attr, call=False)

    def _use(self, unit: _Unit, ref: _Ref) -> None:
        if ref.kind == "unit" and ref.key is not None:
            unit.call(ref.key)
        elif ref.kind == "unresolved":
            unit.reasons.add(ref.detail)

    def _call(self, unit: _Unit, scope: _Scope, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Name):
            ref = self._expression(scope, func)
            if ref.kind == "param":
                unit.reasons.add(f"call through parameter {func.id}")
            elif ref.kind == "localvar":
                unit.reasons.add(f"call through local name {func.id}")
            elif ref.kind == "self" and scope.cls is not None:
                unit.call((scope.module.name, scope.cls))  # cls(...) builds the own class
            elif ref.kind == "external" and func.id in _DYNAMIC:
                unit.reasons.add(f"dynamic lookup with {func.id}()")
            elif ref.kind == "external" and func.id == "getattr":
                name = node.args[1] if len(node.args) > 1 else None
                if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
                    unit.reasons.add("getattr with a computed name")
        elif isinstance(func, ast.Attribute):
            ref = self._expression(scope, func)
            if ref.kind == "object":
                self._candidates(unit, func.attr, call=True)
            elif ref.kind == "field":
                unit.reasons.add(f"call through attribute {func.attr} of the instance")
            elif ref.kind == "missing":
                unit.reasons.add(f"method {func.attr} not found on class {scope.cls}")
            elif ref.kind == "external" and func.attr == "import_module":
                unit.reasons.add("dynamic import with import_module()")
        elif isinstance(func, ast.Subscript):
            ref = self._expression(scope, func.value)
            if not (ref.kind == "unit" and ref.key is not None and self._kind(ref.key) == "global"):
                unit.reasons.add("call of a subscripted value")
        elif isinstance(func, ast.Call):
            if self._expression(scope, func.func).kind != "unit":
                unit.reasons.add("call of a value returned by a call")
        elif not isinstance(func, ast.Lambda):
            unit.reasons.add(f"call of a computed callable ({type(func).__name__})")

    # --- closures --------------------------------------------------------------------

    def locate(self, symbol: str) -> _Key | None:
        """The member key of a dotted ``symbol`` (``module.f`` or ``module.Class.m``)."""
        parts = symbol.split(".")
        for size in range(len(parts) - 1, 0, -1):
            name = ".".join(parts[:size])
            if name not in self._files:
                continue
            module = self._module(name)
            rest = parts[size:]
            if module is None or module.problem is not None:
                return None
            if len(rest) == 1 and rest[0] in module.bindings:
                return (name, rest[0])
            if (
                len(rest) == 2
                and rest[0] in module.classes
                and rest[1] in module.classes[rest[0]].methods
            ):
                return (name, f"{rest[0]}.{rest[1]}")
            return None
        return None

    def definition(self, symbol: str) -> Definition | None:
        """Where a dotted ``symbol`` is defined, with its syntax tree."""
        key = self.locate(symbol)
        module = self._module(key[0]) if key is not None else None
        if key is None or module is None:
            return None
        kind, owner = self._kind(key), None
        if kind == "method":
            owner, name = key[1].split(".", 1)
            nodes: list[ast.stmt] = [module.classes[owner].methods[name]]
        else:
            nodes = module.bindings[key[1]]
        return Definition(f"{key[0]}.{key[1]}", kind, key[0], owner, module.path, tuple(nodes))

    def changed_by(self, symbol: str) -> list[str]:
        """The functions of its module that can give a module-level value another one."""
        key = self.locate(symbol)
        module = self._module(key[0]) if key is not None else None
        return [] if key is None or module is None else module.rebound.get(key[1], [])

    def changed_in_place(self, module: str, name: str) -> int:
        """The first line that changes a list, a table or an object of a module, or 0 for none.

        ``name`` is a name at its top, or ``.name`` for an attribute of a class or an object.
        """
        if module not in self._changes:
            data = self._files.get(module, ("", False, None))[2] or b""
            self._changes[module] = changes(ast.parse(data.removeprefix(b"\xef\xbb\xbf")))
        return self._changes[module].get(name, 0)

    def source_line(self, module: str, line: int) -> bytes:
        """A line of a module, counted from 1; empty when there is none."""
        data = self._files.get(module, ("", False, None))[2] or b""
        lines = data.removeprefix(b"\xef\xbb\xbf").splitlines()
        return lines[line - 1] if 0 < line <= len(lines) else b""

    def is_declaration(self, name: str) -> bool:
        """A dotted external name is one of the decorators that only declare something to YKN."""
        module, _, last = name.rpartition(".")
        return last in DECORATORS and (module in YKN_MODULES or self._shim(module))

    def meaning(self, module: str, name: str) -> Meaning:
        """What ``name`` stands for at the top of a project module.

        Unlike the closure, which only asks whether project code is reached, this says which
        function of another library a name is.
        """
        if (module, name) not in self._meanings:
            self._meanings[module, name] = self._meant(module, name, set())
        return self._meanings[module, name]

    def _meant(self, module: str, name: str, seen: set[tuple[str, str]]) -> Meaning:
        """The same; ``seen`` has what was looked at on the way here.

        Modules of a package import each other with a * in circles, and there each name would be
        looked for in every module once for every way that leads there.
        """
        found = self._module(module)
        if found is None or found.problem is not None:
            return Meaning("unknown", f"module {module} is not readable")
        if (module, name) in seen:
            return Meaning("unknown", f"unknown name {name} in {module}")
        seen.add((module, name))
        if name in found.bindings:
            if name in found.imports:
                return Meaning("unknown", f"{name} is both imported and assigned in {module}")
            return Meaning("project", f"{module}.{name}")
        if name in found.imports:
            target = found.imports[name]
            return self._bound(target, seen) if target else _BEYOND
        stars = [star for star in found.stars if star is not None]
        outside = []
        for star in stars:
            ref = self._module_ref(star)
            if ref.kind == "external":
                outside.append(star)
            elif ref.kind == "module":
                inner = self._meant(star, name, seen)
                if inner.kind not in ("unknown", "builtin"):
                    return inner
        if len(outside) == 1 and name not in _BUILTINS:
            return Meaning("external", f"{outside[0]}.{name}")
        if outside or len(stars) < len(found.stars):
            return Meaning("unknown", f"{name} may come from a * import")
        if name in _BUILTINS:
            return Meaning("builtin", name)
        return Meaning("unknown", f"unknown name {name} in {module}")

    def imported(self, target: tuple[str, str | None]) -> Meaning:
        """What ``import base`` or ``from base import name`` binds."""
        return self._bound(target, set())

    def _bound(self, target: tuple[str, str | None], seen: set[tuple[str, str]]) -> Meaning:
        base, name = target
        ref = self._module_ref(base)
        if ref.kind == "unresolved":
            return Meaning("unknown", ref.detail)
        if ref.kind == "external":
            return Meaning("external", f"{base}.{name}" if name else base)
        if name is None:
            return Meaning("module", base)
        if f"{base}.{name}" in self._files:
            return Meaning("module", f"{base}.{name}")
        return self._meant(base, name, seen)

    def member(self, symbol: str, name: str) -> Meaning:
        """What ``symbol.name`` is for a class of the project: a method, a value of the class or
        of a base class, or ``unknown``."""
        key = self.locate(symbol)
        if key is None or self._kind(key) != "class":
            return Meaning("unknown", f"{symbol} is not a class of the project")
        ref = self._class_attr(key, name, frozenset())
        if ref.kind == "unit" and ref.key is not None:
            return Meaning("project", f"{ref.key[0]}.{ref.key[1]}")
        return Meaning("unknown", f"{name} is not defined in {symbol}")

    def callees(self, symbol: str) -> tuple[tuple[str, bool], ...]:
        """Direct project callees of ``symbol`` as ``(symbol, certain)``; empty when not found."""
        key = self.locate(symbol)
        if key is None:
            return ()
        unit = self._unit(key)
        return tuple(sorted((self._unit(c).symbol, certain) for c, certain in unit.calls.items()))

    def closure(self, symbol: str) -> Closure:
        """The static call closure of ``symbol`` (cached)."""
        if symbol in self._closures:
            return self._closures[symbol]
        start = self.locate(symbol)
        if start is None:
            result = Closure(
                symbol,
                False,
                (),
                (),
                (Unresolved(symbol, "symbol not found in the source roots"),),
                False,
            )
            self._closures[symbol] = result
            return result
        depth: dict[_Key, int] = {start: 0}
        order: deque[_Key] = deque([start])
        truncated = False
        while order:
            key = order.popleft()
            unit = self._unit(key)
            callees = sorted(unit.calls)
            if depth[key] >= self.max_depth:
                truncated |= any(c not in depth for c in callees)
                continue
            for callee in callees:
                if callee in depth:
                    continue
                if len(depth) > self.max_members:
                    truncated = True
                    break
                depth[callee] = depth[key] + 1
                order.append(callee)
        visited = set(depth)
        edges: set[tuple[_Key, _Key, bool]] = set()
        for key in visited:
            for callee, certain in self._unit(key).calls.items():
                if callee in visited:
                    edges.add((key, callee, certain))
        sure = {start}
        stack = [start]
        while stack:
            key = stack.pop()
            for callee, certain in self._unit(key).calls.items():
                if certain and callee in visited and callee not in sure:
                    sure.add(callee)
                    stack.append(callee)
        members = tuple(
            sorted(
                (
                    Member(u.symbol, u.kind, u.path, u.digest, key in sure)
                    for key in visited - {start}
                    for u in (self._unit(key),)
                ),
                key=lambda m: m.symbol,
            )
        )
        found = {Unresolved(u.symbol, r) for u in map(self._unit, visited) for r in u.reasons}
        unresolved = tuple(sorted(found, key=lambda u: (u.symbol, u.reason)))
        calls = tuple(sorted((self._unit(a).symbol, self._unit(b).symbol, c) for a, b, c in edges))
        result = Closure(symbol, True, members, calls, unresolved, truncated)
        self._closures[symbol] = result
        return result


def _transparent(decorator: ast.expr) -> bool:
    """``staticmethod``, ``classmethod`` and ``property`` add no project code."""
    return isinstance(decorator, ast.Name) and decorator.id in {
        "staticmethod",
        "classmethod",
        "property",
    }


def _class_shell(node: ast.ClassDef) -> ast.ClassDef:
    """The class without its methods (bases, decorators, class-level statements)."""
    shell = copy.copy(node)
    shell.body = [s for s in node.body if not isinstance(s, _FUNCTIONS)] or [ast.Pass()]
    return shell
