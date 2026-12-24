"""The catalog builder: scanner output, sidecars and the reference store (ROADMAP P2.3).

The catalog is a product, not a source: it is never tracked in Git (ADR-0003)
and is written by ``ykn catalog build`` (default ``.science/catalog.json``).

Determinism (SSS-PRV-004)
-------------------------
The same inputs give the same bytes: records are sorted, paths are relative to
the project root in POSIX form and NFC, text is UTF-8, and the file is the
restricted canonical JSON profile of ADR-0004 written with sorted keys. The
order in which the operating system lists files, and whether it writes paths
with ``\\`` (:func:`build_catalog` takes ``PurePath`` objects of any flavour),
change nothing; input digests are taken after CRLF line ends are written as LF.
No build time is written, so two builds of one tree are byte-identical (the CI
check of ADR-0003 compares the bytes of two builds).

``digest`` covers everything else in the file: the catalog and method schema
versions, the rules version of this builder (:data:`GENERATOR`), the
vocabulary version (``null``: there is no controlled operation vocabulary
yet), the settings read from ``[tool.ykn]``, the digest of every input file
and every record.

Merging
-------
A method is declared by ``@scientific_method`` on a function, by an M0 sidecar
(``*.method.json``), or by both. Fields declared in both must agree; a
citation that both declare for the same reference and locator must be the same
link. A conflict, or one ``method_id`` declared by two functions or two
sidecars (``SE3005``), stops the build: nothing is written
(:class:`BuildResult.conflicts`). Fields nobody declared stay absent and are
listed as ``missing``; only ``schema_version``, ``revision`` (1) and
``lifecycle`` (``experimental``) are filled in, and listed as ``defaulted``.
An absent ``conditions`` list is not an empty one: discovery reports such a
method as ``conditional``, never ``compatible``.
"""

from __future__ import annotations

import json
import os
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePath, PurePosixPath
from typing import Any, Final

from ykn._core.canonical import canonical_bytes, digest, loads_strict, normalize
from ykn._core.config import ConfigError, ProjectConfig, check_relative, project_path
from ykn._core.diagnostics import Diagnostic, sort_diagnostics
from ykn._core.errors import SchemaError, StaleCatalog
from ykn._core.files import write_whole
from ykn._core.identifiers import IdKind, is_valid
from ykn._core.links import escapes, is_link
from ykn._core.scope import plain
from ykn._core.text import visible
from ykn.catalog.cache import ScanCache, scan_key, scanner_digest
from ykn.catalog.scan import (
    MAX_SOURCE_BYTES,
    ModuleScan,
    ScanSettings,
    normalized_text_digest,
    scan_module,
)
from ykn.citations.check import MAX_SIDECAR_BYTES, expand_sidecars
from ykn.citations.store import MAX_REFERENCE_FILE_BYTES, load_references, read_json_file
from ykn.contracts.spec import (
    METHOD_FIELDS,
    REQUIRED_FIELDS,
    SCHEMA_VERSION,
    SCHEMA_VERSIONS,
    schema_version_for,
    validate_method,
)

__all__ = [
    "CATALOG_SCHEMA_VERSION",
    "DEFAULT_CATALOG",
    "GENERATOR",
    "MAX_CATALOG_BYTES",
    "MAX_SOURCE_FILES",
    "BuildResult",
    "Catalog",
    "Inputs",
    "SourceFile",
    "build_catalog",
    "catalog_bytes",
    "collect_inputs",
    "freshness",
    "guess_roots",
    "import_root",
    "is_test_file",
    "load_catalog",
    "module_name",
    "module_of",
    "posix_path",
    "write_catalog",
]

#: Version of the catalog file layout.
CATALOG_SCHEMA_VERSION: Final = "1.0"
#: Version of the scanning and merging rules; a change here changes every digest.
GENERATOR: Final = "ykn-catalog/1"
#: Where ``catalog build`` writes and the queries look, relative to the project.
DEFAULT_CATALOG: Final = ".science/catalog.json"
#: Most Python files scanned in one build.
MAX_SOURCE_FILES: Final = 100_000
#: Largest catalog file read.
MAX_CATALOG_BYTES: Final = 1024 * 1024 * 1024

#: Directories that hold no source of a project, whatever is in them.
SKIP_DIRS: Final = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "site-packages",
        ".eggs",
        ".science",
        ".ykn",
    }
)
TEST_DIRS: Final = ("tests", "test", "testing")

#: Fields a ``@scientific_method`` call may set besides the id and the operation.
_DECORATOR_FIELDS: Final = frozenset(
    {
        "revision",
        "summary",
        "inputs",
        "outputs",
        "conditions",
        "capabilities",
        "limitations",
        "required_claims",
        "lifecycle",
        "backend",
    }
)
_SOURCE_KWARGS: Final = frozenset({"where", "review", "relation", "note"})
_DEFAULTS: Final = (("revision", 1), ("lifecycle", "experimental"))


def posix_path(path: str | PurePath) -> str:
    """``path`` as a POSIX string in NFC, whatever flavour it was written in."""
    pure = path if isinstance(path, PurePath) else PurePosixPath(path)
    parts = [unicodedata.normalize("NFC", p) for p in pure.parts]
    return PurePosixPath(*parts).as_posix() if parts else "."


def module_name(rel: str) -> tuple[str | None, bool]:
    """Dotted module name of a POSIX path relative to its source root, and whether
    it is a package ``__init__``. ``None`` when a part is not an identifier."""
    parts = list(PurePosixPath(rel).with_suffix("").parts)
    package = parts[-1] == "__init__"
    if package:
        parts.pop()
    if not parts or not all(p.isidentifier() for p in parts):
        return None, package
    return ".".join(parts), package


def module_of(source: SourceFile) -> tuple[str | None, bool]:
    """:func:`module_name` of a source file, below the directory it is imported from."""
    rel, root = posix_path(source.path), posix_path(source.root)
    return module_name(PurePosixPath(rel).relative_to(root).as_posix() if root != "." else rel)


def import_root(base: Path, root: str) -> str:
    """The directory that a source root is imported from (provenance/03_registry.md).

    That is the root itself, or the one above it when the root is a package: the modules of
    ``mylib/`` with an ``__init__.py`` are ``mylib.orbit``, not ``orbit``.
    """
    rel = PurePosixPath(posix_path(root))
    while rel.parts and (project_path(base, rel.as_posix()) / "__init__.py").is_file():
        rel = rel.parent
    return rel.as_posix()


def is_test_file(rel: str) -> bool:
    """Whether a file holds tests, or what they share, by its name."""
    name = PurePosixPath(rel).name
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name in ("conftest.py", "tests.py", "test.py")
    )


def _holds_tests(directory: Path) -> bool:
    """Whether ``directory`` is the ``tests`` of a package: it is so called and has a test."""
    if directory.name not in ("tests", "test"):
        return False
    try:
        with os.scandir(directory) as entries:
            return any(is_test_file(entry.name) for entry in entries)
    except OSError:
        return False


def guess_roots(base: Path) -> list[str]:
    """The source roots of a project that names none, from its layout.

    ``src/`` when it holds Python, else the packages at the top, else the whole project; a
    project that has a ``src/`` and no code yet will have it there.
    """

    def holds(directory: Path) -> bool:
        return any(name.endswith(".py") for _, _, names in os.walk(directory) for name in names)

    if holds(base / "src"):
        return ["src"]
    packages = [
        entry.name
        for entry in sorted(base.iterdir(), key=lambda e: e.name)
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name.isidentifier()
        and entry.name not in SKIP_DIRS
        and entry.name not in TEST_DIRS
        and (entry / "__init__.py").is_file()
    ]
    if packages:
        return packages
    return ["src"] if (base / "src").is_dir() and not any(base.glob("*.py")) else ["."]


@dataclass(frozen=True)
class SourceFile:
    """One Python file: its project-relative path, its source root and its bytes.

    ``data`` is ``None`` for a file larger than :data:`MAX_SOURCE_BYTES`, which
    is recorded (``SE3004``) without being read.
    """

    path: str | PurePath
    root: str | PurePath
    data: bytes | None
    size: int = 0


@dataclass(frozen=True)
class Inputs:
    """Everything a build reads, gathered by :func:`collect_inputs`."""

    sources: tuple[SourceFile, ...]
    sidecars: tuple[tuple[str, object, str], ...]  # (path, document or None, digest)
    references: Mapping[str, str] | None  # reference_id -> file, or None when not configured
    reference_digests: tuple[tuple[str, str], ...]
    settings: Mapping[str, Any]
    diagnostics: tuple[Diagnostic, ...]
    io_failed: bool

    def build(self, *, cache: ScanCache | None = None) -> BuildResult:
        """The catalog of all of it (:func:`build_catalog`)."""
        return build_catalog(
            self.sources,
            settings=self.settings,
            sidecars=self.sidecars,
            references=self.references,
            reference_digests=self.reference_digests,
            diagnostics=self.diagnostics,
            cache=cache,
        )


@dataclass(frozen=True)
class BuildResult:
    """A built catalog, or the conflicts that stopped the build (then ``catalog`` is None)."""

    catalog: dict[str, Any] | None
    diagnostics: tuple[Diagnostic, ...]
    conflicts: tuple[Diagnostic, ...]


# --- reading the tree ------------------------------------------------------------------


def _roots(config: ProjectConfig, roots: Sequence[str] | None) -> list[str]:
    chosen = list(config.roots if roots is None else roots)
    if not chosen:
        raise ConfigError("no source roots: set roots in [tool.ykn] or pass --root")
    normal = sorted({posix_path(check_relative("roots", r)) for r in chosen})
    for a in normal:
        for b in normal:
            if a != b and (a == "." or b.startswith(a + "/")):
                raise ConfigError(f"source roots overlap: {a!r} contains {b!r}")
    return normal


def _path_fault(rel: str) -> str | None:
    """Why no record can hold the path ``rel``."""
    if ":" in rel or "\\" in rel:
        return "path contains ':' or '\\'"
    try:
        rel.encode("utf-8")
    except UnicodeEncodeError:  # how Python reads the bytes of such a name
        return "path is not UTF-8"
    return None


def _walk_root(base: Path, root: str, found: list[Diagnostic]) -> tuple[list[SourceFile], bool]:
    files: list[SourceFile] = []
    io_failed = False
    top = project_path(base, root)
    whole = root == "."  # the project itself is the root: not all that lies in it is source
    if is_link(top):
        found.append(Diagnostic("SE1003", "error", root, None, "symbolic link is not followed"))
        return files, False
    if not top.is_dir():
        raise ConfigError(f"source root is not a directory: {root!r}")
    imported = import_root(base, root)
    try:
        resolved: Path | None = base.resolve()
    except (OSError, RuntimeError):
        resolved = None  # then escapes() resolves again and reports every path as escaping

    def outside(path: Path) -> bool:
        return escapes(base, path, resolved_root=resolved)

    for current, dirs, names in os.walk(top, followlinks=False):
        here = Path(current)
        keep = []
        for name in sorted(dirs):
            child = here / name
            if name.startswith(".") or name == "__pycache__" or (child / "pyvenv.cfg").is_file():
                continue
            if whole and (name in SKIP_DIRS or name in TEST_DIRS or name.endswith(".egg-info")):
                continue
            if _holds_tests(child):
                continue
            if is_link(child) or outside(child):
                rel = posix_path(child.relative_to(base))
                found.append(
                    Diagnostic("SE1003", "error", rel, None, "symbolic link is not followed")
                )
                continue
            keep.append(name)
        dirs[:] = keep
        for name in sorted(names):
            if not name.endswith(".py") or (whole and is_test_file(name)):
                continue
            path = here / name
            rel = posix_path(path.relative_to(base))
            if is_link(path) or outside(path):
                found.append(
                    Diagnostic("SE1003", "error", rel, None, "symbolic link is not followed")
                )
                continue
            if fault := _path_fault(rel):
                found.append(Diagnostic("SE1003", "error", visible(rel), None, fault))
                continue
            try:
                size = path.stat().st_size
                data = None if size > MAX_SOURCE_BYTES else path.read_bytes()
            except OSError as exc:
                found.append(
                    Diagnostic("SE3001", "error", rel, None, f"cannot read: {exc.strerror}")
                )
                io_failed = True
                continue
            files.append(SourceFile(rel, imported, data, size))
    return files, io_failed


def _file_digest(base: Path, rel: str, limit: int) -> str | None:
    path = project_path(base, rel)
    try:
        if (
            is_link(path)
            or escapes(base, path)
            or not path.is_file()
            or path.stat().st_size > limit
        ):
            return None
        return normalized_text_digest(path.read_bytes())
    except OSError:
        return None


def collect_inputs(config: ProjectConfig, *, roots: Sequence[str] | None = None) -> Inputs:
    """Read every input of a build from the project of ``config``; runs no project code.

    A configured path that leaves the project, overlapping roots or a missing
    root raise :class:`ConfigError`.
    """
    base = config.root
    found: list[Diagnostic] = []
    io_failed = False
    chosen = _roots(config, roots)
    sources: list[SourceFile] = []
    for root in chosen:
        files, failed = _walk_root(base, root, found)
        sources.extend(files)
        io_failed |= failed
    if len(sources) > MAX_SOURCE_FILES:
        found.append(
            Diagnostic("SE1003", "error", ".", None, f"more than {MAX_SOURCE_FILES} source files")
        )
        sources = sources[:MAX_SOURCE_FILES]
    sidecars: list[tuple[str, object, str]] = []
    for rel in expand_sidecars(base, config.sidecars, found):
        document, failed = read_json_file(base, rel, MAX_SIDECAR_BYTES, found)
        io_failed |= failed
        text_digest = _file_digest(base, rel, MAX_SIDECAR_BYTES) or ""
        sidecars.append((posix_path(rel), document, text_digest))
    references: dict[str, str] | None = None
    reference_digests: list[tuple[str, str]] = []
    if config.references:
        store = load_references(base, config.references)
        io_failed |= store.io_failed
        references = {rid: ref.path for rid, ref in store.references.items()}
        for rel in config.references:
            reference_digests.append(
                (posix_path(rel), _file_digest(base, rel, MAX_REFERENCE_FILE_BYTES) or "")
            )
    settings = {
        "roots": chosen,
        "decorator_modules": sorted(
            ScanSettings.from_modules(config.decorator_modules).decorator_modules
        ),
        "sidecars": sorted(posix_path(p) for p in config.sidecars),
        "references": sorted(posix_path(p) for p in config.references),
    }
    return Inputs(
        tuple(sources),
        tuple(sidecars),
        references,
        tuple(sorted(reference_digests)),
        settings,
        tuple(found),
        io_failed,
    )


# --- building -----------------------------------------------------------------------------


@dataclass
class _Method:
    method_id: str
    fields: dict[str, Any] = field(default_factory=dict)
    origin: dict[str, str] = field(default_factory=dict)  # field -> where it was declared
    citations: list[tuple[dict[str, Any], str]] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)  # "decorator", "sidecar"
    symbol: str = ""
    location: str = ""
    problems: list[str] = field(default_factory=list)


def _text(data: bytes) -> str | None:
    """The text of a source file with one kind of line end; ``None`` when it is not UTF-8."""
    try:
        return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        return None


def _scan_sources(
    sources: Iterable[SourceFile], settings: ScanSettings, cache: ScanCache | None = None
) -> tuple[
    dict[str, tuple[ModuleScan, str | None, bool, str]], list[Diagnostic], list[dict[str, Any]]
]:
    """Scan every file once; returns path -> (scan, module, is_package, digest)."""
    scans: dict[str, tuple[ModuleScan, str | None, bool, str]] = {}
    found: list[Diagnostic] = []
    inputs: list[dict[str, Any]] = []
    scanner = scanner_digest() if cache is not None else ""
    for source in sources:
        rel = posix_path(source.path)
        if rel in scans:
            continue
        module, package = module_of(source)
        if source.data is None:
            scan = ModuleScan(
                rel,
                (
                    {
                        "path": rel,
                        "symbol": None,
                        "line": 0,
                        "end_line": None,
                        "declarations": [],
                        "status": "error",
                        "code": "SE3004",
                        "message": f"larger than {MAX_SOURCE_BYTES} bytes",
                        "digest": None,
                    },
                ),
            )
            text_digest = f"size:{source.size}"
        else:
            text_digest = normalized_text_digest(source.data)
            text = _text(source.data)
            if text is None:
                scan = ModuleScan(
                    rel,
                    (
                        {
                            "path": rel,
                            "symbol": None,
                            "line": 0,
                            "end_line": None,
                            "declarations": [],
                            "status": "error",
                            "code": "SE3001",
                            "message": "cannot parse: not UTF-8",
                            "digest": None,
                        },
                    ),
                )
            else:
                key = scan_key(scanner, sorted(settings.decorator_modules), rel, text_digest)
                cached = cache.get(key) if cache is not None else None
                if cached is not None and cached.path == rel:
                    scan = cached
                else:
                    scan = scan_module(text, rel, settings=settings)
                    if cache is not None:
                        cache.put(key, scan)
        for record in scan.records:
            if record["status"] == "error":
                found.append(Diagnostic(record["code"], "error", rel, None, record["message"]))
        scans[rel] = (scan, module, package, text_digest)
        inputs.append({"kind": "source", "path": rel, "digest": text_digest})
    return scans, found, inputs


def _citation_from_source(
    declaration: Mapping[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    args, kwargs = declaration["args"], declaration["kwargs"]
    if len(args) != 1 or "where" not in kwargs or set(kwargs) - _SOURCE_KWARGS:
        return None, "source(reference_id, *, where, review, relation, note) expected"
    link: dict[str, Any] = {
        "reference_id": args[0],
        "locator": kwargs["where"],
        "review": kwargs.get("review", "pending"),
        "relation": kwargs.get("relation", "implements"),
    }
    if kwargs.get("note"):
        link["note"] = kwargs["note"]
    return link, None


def _same(a: object, b: object) -> bool:
    try:
        return canonical_bytes(a) == canonical_bytes(b)
    except (TypeError, ValueError):
        return False


def _add_citation(
    method: _Method, link: dict[str, Any], where: str, conflicts: list[Diagnostic]
) -> None:
    for other, other_where in method.citations:
        if (other.get("reference_id"), other.get("locator")) == (
            link.get("reference_id"),
            link.get("locator"),
        ):
            if not _same(other, link):
                conflicts.append(
                    Diagnostic(
                        "SE2002",
                        "error",
                        where,
                        method.method_id,
                        f"conflicting links for {link.get('reference_id')} at "
                        f"{link.get('locator')!r} (also declared in {other_where})",
                    )
                )
            return
    method.citations.append((link, where))


def _set_field(
    method: _Method, name: str, value: object, where: str, conflicts: list[Diagnostic]
) -> None:
    if name in method.fields:
        if not _same(method.fields[name], value):
            conflicts.append(
                Diagnostic(
                    "SE3005",
                    "error",
                    where,
                    method.method_id,
                    f"conflicting declarations of {name!r} "
                    f"(also declared in {method.origin[name]})",
                )
            )
        return
    method.fields[name] = value
    method.origin[name] = where


def _resolve_relative(module: str | None, package: bool, target: str, level: int) -> str | None:
    if level == 0:
        return target or None
    if module is None:
        return None
    base = module.split(".") if package else module.split(".")[:-1]
    if level - 1 > len(base):
        return None
    base = base[: len(base) - (level - 1)]
    return ".".join([*base, target] if target else base) or None


def _exports(
    scans: Mapping[str, tuple[ModuleScan, str | None, bool, str]],
) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """Public import paths of every function, by following re-export chains.

    Returns ``(defining symbol -> exported names, unresolved)``. An export is
    written ``module.name``; the defining symbol ``module.qualname``.
    """
    modules: dict[str, tuple[ModuleScan, bool]] = {}
    for scan, module, package, _ in scans.values():
        if module is not None:
            modules[module] = (scan, package)
    defined: dict[str, set[str]] = {
        m: {r["symbol"] for r in scan.records if r["symbol"] and "." not in r["symbol"]}
        for m, (scan, _) in modules.items()
    }
    imports: dict[str, dict[str, tuple[str, str]]] = {}
    for m, (scan, package) in modules.items():
        table: dict[str, tuple[str, str]] = {}
        for local, target, name, level in scan.reexports:
            absolute = _resolve_relative(m, package, target, level)
            if absolute is not None and absolute in modules:
                table[local] = (absolute, name)
        imports[m] = table
    unresolved: list[dict[str, str]] = []

    def public(module: str, name: str) -> bool:
        scan = modules[module][0]
        if scan.all_status == "literal":
            return name in scan.all_names
        return not name.startswith("_")

    def resolve(module: str, name: str, seen: frozenset[tuple[str, str]]) -> str | None:
        if (module, name) in seen or len(seen) > 32:
            unresolved.append({"module": module, "name": name, "reason": "re-export cycle"})
            return None
        if name in defined.get(module, set()):
            return f"{module}.{name}"
        hop = imports.get(module, {}).get(name)
        if hop is None:
            return None
        return resolve(hop[0], hop[1], seen | {(module, name)})

    exports: dict[str, set[str]] = {}
    for m, (scan, package) in sorted(modules.items()):
        names = set(imports[m])
        for target, level in scan.star_imports:
            absolute = _resolve_relative(m, package, target, level)
            if absolute is None or absolute not in modules:
                continue
            source_scan = modules[absolute][0]
            if source_scan.all_status == "dynamic":
                unresolved.append(
                    {
                        "module": m,
                        "name": "*",
                        "reason": f"star import of {absolute}, whose __all__ is dynamic",
                    }
                )
                continue
            for name in defined.get(absolute, set()) | set(imports.get(absolute, {})):
                if public(absolute, name):
                    names.add(name)
                    imports[m].setdefault(name, (absolute, name))
        for name in sorted(names):
            if not public(m, name):
                continue
            target_symbol = resolve(m, name, frozenset())
            if target_symbol is not None:
                exports.setdefault(target_symbol, set()).add(f"{m}.{name}")
    for m in modules:
        for name in sorted(defined.get(m, set())):
            if public(m, name):
                exports.setdefault(f"{m}.{name}", set()).add(f"{m}.{name}")
    unique = sorted({tuple(sorted(u.items())) for u in unresolved})
    return {k: sorted(v) for k, v in exports.items()}, [dict(u) for u in unique]


def build_catalog(
    sources: Iterable[SourceFile],
    *,
    settings: Mapping[str, Any] | None = None,
    sidecars: Iterable[tuple[str | PurePath, object, str]] = (),
    references: Mapping[str, str] | None = None,
    reference_digests: Iterable[tuple[str | PurePath, str]] = (),
    diagnostics: Iterable[Diagnostic] = (),
    cache: ScanCache | None = None,
) -> BuildResult:
    """Build the catalog of ``sources`` (a pure function of its arguments).

    ``cache`` reuses the scan of a file whose text, path, decorator modules and scanner are
    unchanged (:mod:`ykn.catalog.cache`); the catalog is the same with or without it.

    ``settings`` is the ``[tool.ykn]`` view that enters the digest (roots,
    decorator modules, sidecar patterns, reference files); its
    ``decorator_modules`` choose the recognised decorator modules.
    ``references`` maps each defined ``reference_id`` to its file; ``None``
    means no reference store is configured and links are not checked.
    """
    view = dict(
        settings
        or {"roots": ["."], "decorator_modules": ["scimeta"], "sidecars": [], "references": []}
    )
    scan_settings = ScanSettings.from_modules(view.get("decorator_modules", ["scimeta"]))
    ordered = sorted(sources, key=lambda s: posix_path(s.path))
    scans, found, inputs = _scan_sources(ordered, scan_settings, cache)
    found.extend(diagnostics)
    conflicts: list[Diagnostic] = []
    methods: dict[str, _Method] = {}
    symbols: list[dict[str, Any]] = []
    owner: dict[str, str] = {}
    for rel in sorted(scans):
        scan, module, _, _ = scans[rel]
        for record in scan.records:
            entry = _symbol(rel, module, record)
            symbols.append(entry)
            _method_from_record(entry, methods, owner, conflicts, found)
    sidecar_list = sorted(((posix_path(p), d, t) for p, d, t in sidecars), key=lambda s: s[0])
    for side_path, document, text_digest in sidecar_list:
        _method_from_sidecar(side_path, document, methods, conflicts, found)
        inputs.append({"kind": "sidecar", "path": side_path, "digest": text_digest})
    for ref_path, text_digest in reference_digests:
        inputs.append({"kind": "reference", "path": posix_path(ref_path), "digest": text_digest})
    exports, unresolved = _exports(scans)
    located = {s["symbol"]: s for s in symbols if s["symbol"]}
    named = {str(item["symbol"]) for _, item in _beside(methods.values())}
    if missing := named - located.keys():
        files = {str(scans[posix_path(s.path)][1]): s for s in ordered}
        hidden = _hidden(missing, files, scan_settings)
        symbols += hidden
        located |= {s["symbol"]: s for s in hidden}
    _declared_beside(methods.values(), located)
    entries = [_finish(m, located, exports, references, found) for _, m in sorted(methods.items())]
    found = sort_diagnostics(found)
    conflicts = sort_diagnostics(conflicts)
    if conflicts:
        return BuildResult(None, tuple(found), tuple(conflicts))
    counts: dict[str, int] = {}
    for s in symbols:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    body: dict[str, Any] = {
        "schema_version": CATALOG_SCHEMA_VERSION,
        "generator": GENERATOR,
        "method_schema": SCHEMA_VERSION,
        "vocabulary": None,
        "settings": view,
        "inputs": sorted(inputs, key=lambda i: (i["kind"], i["path"])),
        "summary": {"methods": len(entries), "symbols": dict(sorted(counts.items()))},
        "methods": entries,
        "symbols": sorted(symbols, key=lambda s: (s["path"], s["line"], s["symbol"] or "")),
        "unresolved_exports": unresolved,
        "diagnostics": [d.as_dict() for d in found],
    }
    body = normalize(body)
    body["digest"] = digest(body)
    return BuildResult(body, tuple(found), ())


def _method_from_record(
    entry: dict[str, Any],
    methods: dict[str, _Method],
    owner: dict[str, str],
    conflicts: list[Diagnostic],
    found: list[Diagnostic],
) -> None:
    declarations = entry["declarations"]
    marks = [d for d in declarations if d["decorator"] == "scientific_method"]
    if not marks:
        return
    rel, where = entry["path"], f"{entry['path']}:{entry['line']}"
    problems: list[str] = []
    if len(marks) > 1:
        problems.append("a callable declares exactly one method_id")
    if any(d["decorator"] == "infrastructure" for d in declarations):
        problems.append("an infrastructure exemption cannot be a scientific method")
    mark = marks[0]
    args, kwargs = mark["args"], dict(mark["kwargs"])
    method_id = args[0] if len(args) == 1 else kwargs.pop("method_id", None)
    if (
        not isinstance(method_id, str)
        or len(args) > 1
        or len(method_id) > 160
        or not is_valid(IdKind.METHOD_ID, method_id)
    ):
        found.append(
            Diagnostic(
                "SE1001",
                "error",
                rel,
                entry["symbol"],
                f"{where}: method_id {method_id!r} is missing or malformed",
            )
        )
        return
    if method_id in owner:
        conflicts.append(
            Diagnostic(
                "SE3005",
                "error",
                rel,
                method_id,
                f"{where}: method_id is also declared at {owner[method_id]}",
            )
        )
        return
    owner[method_id] = where
    method = methods.setdefault(method_id, _Method(method_id))
    method.sources.append("decorator")
    method.symbol = entry["symbol"] or ""
    method.location = where
    method.problems.extend(problems)
    if "operation" not in kwargs:
        method.problems.append("scientific_method(method_id, *, operation, ...) expected")
    backend = kwargs.pop("backend", "python")
    for name in sorted(kwargs):
        if name not in _DECORATOR_FIELDS | {"operation"} and not name.startswith("x_"):
            method.problems.append(f"scientific_method: unknown field {name!r}")
            continue
        _set_field(method, name, kwargs[name], where, conflicts)
    _set_field(
        method,
        "implementations",
        [{"symbol": method.symbol, "backend": backend, "source_digest": entry["digest"]["ast"]}],
        where,
        conflicts,
    )
    for declaration in declarations:
        if declaration["decorator"] != "source":
            continue
        link, problem = _citation_from_source(declaration)
        if link is None:
            method.problems.append(f"source: {problem}")
        else:
            _add_citation(method, link, where, conflicts)


def _exact_scopes(claims: Any) -> Any:
    """The claims of a sidecar with the floats of their scopes as decimal strings (ADR-0042)."""
    if not isinstance(claims, list):
        return claims
    return [
        {**claim, "scope": plain(claim["scope"])}
        if isinstance(claim, dict) and isinstance(claim.get("scope"), dict)
        else claim
        for claim in claims
    ]


def _method_from_sidecar(
    rel: str,
    document: object,
    methods: dict[str, _Method],
    conflicts: list[Diagnostic],
    found: list[Diagnostic],
) -> None:
    if document is None:
        return  # the reader already reported it
    if not isinstance(document, dict):
        found.append(Diagnostic("SE1001", "error", rel, None, "a sidecar is a JSON object"))
        return
    method_id = document.get("method_id")
    if not isinstance(method_id, str) or not is_valid(IdKind.METHOD_ID, method_id):
        found.append(
            Diagnostic(
                "SE1001", "error", rel, None, f"method_id {method_id!r} is missing or malformed"
            )
        )
        return
    method = methods.setdefault(method_id, _Method(method_id))
    if "sidecar" in method.sources:
        conflicts.append(
            Diagnostic(
                "SE3005", "error", rel, method_id, "method_id is declared by another sidecar too"
            )
        )
        return
    method.sources.append("sidecar")
    for name in sorted(document, key=str):
        value: Any = document[name]
        if name == "required_claims":
            value = _exact_scopes(value)
        try:
            normalize(value)
        except (TypeError, ValueError) as exc:
            method.problems.append(f"{rel}: {name}: {exc} (SE-CJ1)")
            continue
        if name in {"method_id", "schema_version"}:
            if name == "schema_version" and value not in SCHEMA_VERSIONS:
                listed = ", ".join(SCHEMA_VERSIONS)
                method.problems.append(f"{rel}: schema_version {value!r} is not one of {listed}")
            continue
        if name == "citations":
            if not isinstance(value, list):
                method.problems.append(f"{rel}: citations is a list")
                continue
            for link in value:
                if isinstance(link, dict):
                    _add_citation(method, link, rel, conflicts)
                else:
                    method.problems.append(f"{rel}: a citation is an object")
            continue
        if name == "implementations" and "implementations" in method.fields:
            known = {
                i.get("symbol"): i for i in method.fields["implementations"] if isinstance(i, dict)
            }
            for item in value if isinstance(value, list) else [value]:
                symbol = item.get("symbol") if isinstance(item, dict) else None
                if symbol in known:
                    other = known[symbol]
                    same_backend = item.get("backend") in (None, other.get("backend"))
                    digest_ok = item.get("source_digest") in (None, other.get("source_digest"))
                    if not (same_backend and digest_ok):
                        conflicts.append(
                            Diagnostic(
                                "SE3005",
                                "error",
                                rel,
                                method_id,
                                f"conflicting declarations of implementation {symbol!r}",
                            )
                        )
                else:
                    method.fields["implementations"].append(item)
            continue
        if name not in METHOD_FIELDS and not (isinstance(name, str) and name.startswith("x_")):
            method.problems.append(f"{rel}: unknown field {name!r}")
            continue
        _set_field(method, name, value, rel, conflicts)
    if not method.location:
        method.location = f"{rel}:1"


def _symbol(path: str, module: str | None, record: Mapping[str, Any]) -> dict[str, Any]:
    """The entry of the catalog for one record of a scan."""
    name = record["symbol"]
    kept = ("line", "end_line", "status", "code", "message", "declarations", "digest")
    return {
        "path": path,
        "module": module,
        "symbol": f"{module}.{name}" if name is not None and module else name,
        **{key: record[key] for key in kept},
    }


def _beside(methods: Iterable[_Method]) -> Iterator[tuple[_Method, dict[str, Any]]]:
    """The implementations that sidecars name, with the method of each."""
    for method in methods:
        listed = method.fields.get("implementations")
        if "sidecar" in method.sources and isinstance(listed, list):
            for item in listed:
                if isinstance(item, dict) and isinstance(item.get("symbol"), str):
                    yield method, item


def _hidden(
    symbols: Collection[str], modules: Mapping[str, SourceFile], settings: ScanSettings
) -> list[dict[str, Any]]:
    """The entries of ``symbols`` that are not public: with an underscore, or not in ``__all__``.

    A scan leaves such functions out, because nobody has to say anything of them. A claim that
    somebody makes about one all the same needs its code.
    """
    wanted: dict[str, list[str]] = {}
    for symbol in sorted(symbols):
        module = symbol.rpartition(".")[0]
        while module and module not in modules:
            module = module.rpartition(".")[0]
        if module:
            wanted.setdefault(module, []).append(symbol)
    found = []
    for module, names in wanted.items():
        path = posix_path(modules[module].path)
        text = _text(modules[module].data or b"")
        if text is not None:
            scan = scan_module(text, path, settings=replace(settings, hidden=True))
            entries = [_symbol(path, module, record) for record in scan.records]
            found += [entry for entry in entries if entry["symbol"] in names]
    return found


def _declared_beside(methods: Iterable[_Method], located: Mapping[str, dict[str, Any]]) -> None:
    """Join the implementations that a sidecar names to the code they name (ADR-0041).

    A sidecar is written once and the code goes on changing, so it may leave out the backend
    and the digest of an implementation: they are those of the scanned function. A function that
    a sidecar declares is classified, without a decorator in the code.
    """
    for method, item in _beside(methods):
        code = located.get(str(item["symbol"]))
        if code is None:
            if "backend" not in item or "source_digest" not in item:
                method.problems.append(f"no function {item['symbol']} in the source roots")
                item.setdefault("backend", "python")
                item.setdefault("source_digest", None)
            continue
        digests = code["digest"] if isinstance(code["digest"], dict) else {}
        item.setdefault("backend", "python")
        item.setdefault("source_digest", digests.get("ast"))
        if code["status"] == "unclassified":
            code.update(status="extracted", code=None, message=None)


def _finish(
    method: _Method,
    located: Mapping[str, dict[str, Any]],
    exports: Mapping[str, list[str]],
    references: Mapping[str, str] | None,
    found: list[Diagnostic],
) -> dict[str, Any]:
    spec: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "method_id": method.method_id}
    spec.update(method.fields)
    spec["schema_version"] = schema_version_for(spec.get("conditions"), spec.get("required_claims"))
    spec["citations"] = sorted(
        (link for link, _ in method.citations),
        key=lambda c: (
            str(c.get("reference_id")),
            str(c.get("locator") or ""),
            c.get("locator") is not None,
        ),
    )
    defaulted = []
    for name, value in _DEFAULTS:
        if name not in spec:
            spec[name] = value
            defaulted.append(name)
    if "implementations" not in spec:
        spec["implementations"] = []
    symbol = method.symbol
    location = method.location
    implementations = spec["implementations"]
    if not symbol and isinstance(implementations, list) and implementations:
        first = implementations[0]
        if isinstance(first, dict) and isinstance(first.get("symbol"), str):
            symbol = first["symbol"]
            target = located.get(symbol)
            if target is not None:
                location = f"{target['path']}:{target['line']}"
    problems = validate_method(spec)
    missing = sorted(p.path.removeprefix("$.") for p in problems if p.missing)
    invalid = [str(p) for p in problems if not p.missing] + method.problems
    rel = location.rsplit(":", 1)[0]
    if invalid:
        found.append(
            Diagnostic(
                "SE1001",
                "error",
                rel,
                method.method_id,
                f"contract is invalid: {'; '.join(invalid[:5])}"
                + (" ..." if len(invalid) > 5 else ""),
            )
        )
    if references is not None:
        for link in spec["citations"]:
            rid = link.get("reference_id")
            if isinstance(rid, str) and rid not in references:
                found.append(
                    Diagnostic(
                        "SE2001", "error", rel, method.method_id, f"undefined reference_id {rid}"
                    )
                )
    operation = spec.get("operation")
    return {
        "method_id": method.method_id,
        "operation": operation if isinstance(operation, str) else None,
        "symbol": symbol,
        "location": location,
        "exports": exports.get(symbol, []),
        "origin": sorted(set(method.sources)),
        "complete": not missing and not invalid,
        "missing": [m for m in REQUIRED_FIELDS if m in missing],
        "defaulted": defaulted,
        "problems": invalid,
        "spec": spec,
    }


# --- files ----------------------------------------------------------------------------------


def catalog_bytes(catalog: Mapping[str, Any]) -> bytes:
    """The bytes written for ``catalog``: sorted keys, one space indent, UTF-8, final newline."""
    text = json.dumps(
        normalize(catalog), sort_keys=True, ensure_ascii=False, indent=1, allow_nan=False
    )
    return (text + "\n").encode("utf-8")


def write_catalog(catalog: Mapping[str, Any], path: Path) -> None:
    """Write ``catalog`` to ``path`` atomically (a half-written file is never read)."""
    write_whole(path, catalog_bytes(catalog))


@dataclass(frozen=True)
class Catalog:
    """A catalog read from disk: the document and its methods by ``method_id``."""

    document: Mapping[str, Any]
    path: str

    @property
    def digest(self) -> str:
        return str(self.document["digest"])

    def methods(self) -> list[Mapping[str, Any]]:
        return list(self.document["methods"])

    def method(self, method_id: str) -> Mapping[str, Any] | None:
        for entry in self.document["methods"]:
            if entry["method_id"] == method_id:
                return entry  # type: ignore[no-any-return]
        return None


def load_catalog(path: Path) -> Catalog:
    """Read and check a catalog file.

    A file that does not parse or lacks the layout raises :class:`SchemaError`;
    one whose content no longer matches its own ``digest`` (edited or
    truncated) raises :class:`StaleCatalog` (``SE3006``); an unreadable file
    raises :class:`OSError`.
    """
    if path.stat().st_size > MAX_CATALOG_BYTES:
        raise SchemaError(f"{path}: larger than {MAX_CATALOG_BYTES} bytes", code="SE1003")
    try:
        document = loads_strict(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaError(f"{path}: not a catalog file: {exc}") from None
    if not isinstance(document, dict) or document.get("schema_version") != CATALOG_SCHEMA_VERSION:
        raise SchemaError(f"{path}: not a catalog of layout {CATALOG_SCHEMA_VERSION}")
    if document.get("generator") != GENERATOR:
        raise StaleCatalog(
            f"{path}: built by {document.get('generator')!r}, not {GENERATOR}; rebuild it"
        )
    if not isinstance(document.get("methods"), list) or not all(
        isinstance(m, dict)
        and isinstance(m.get("method_id"), str)
        and isinstance(m.get("spec"), dict)
        for m in document["methods"]
    ):
        raise SchemaError(f"{path}: the methods list is malformed")
    recorded = document.get("digest")
    body = {k: v for k, v in document.items() if k != "digest"}
    try:
        actual = digest(body)
    except (TypeError, ValueError) as exc:
        raise SchemaError(f"{path}: not a canonical catalog: {exc}") from None
    if recorded != actual:
        raise StaleCatalog(f"{path}: the file does not match its own digest (edited or truncated)")
    return Catalog(document, posix_path(path))


def freshness(catalog: Catalog, current: Inputs) -> list[str]:
    """What changed between the inputs recorded in ``catalog`` and ``current``.

    Compares settings and input digests only (no parsing). An empty list means
    the catalog was built from these inputs; the build being deterministic, a
    rebuild would give the same digest.
    """
    changes: list[str] = []
    if normalize(dict(current.settings)) != catalog.document.get("settings"):
        changes.append("settings in [tool.ykn] changed")
    recorded = {(i["kind"], i["path"]): i["digest"] for i in catalog.document.get("inputs", [])}
    now: dict[tuple[str, str], str] = {}
    for source in current.sources:
        rel = posix_path(source.path)
        now[("source", rel)] = (
            f"size:{source.size}" if source.data is None else normalized_text_digest(source.data)
        )
    for rel, _, text_digest in current.sidecars:
        now[("sidecar", posix_path(rel))] = text_digest
    for rel, text_digest in current.reference_digests:
        now[("reference", posix_path(rel))] = text_digest
    added = sorted(set(now) - set(recorded))
    removed = sorted(set(recorded) - set(now))
    changed = sorted(k for k in set(now) & set(recorded) if now[k] != recorded[k])
    for what, items in (("added", added), ("removed", removed), ("changed", changed)):
        if items:
            shown = ", ".join(p for _, p in items[:3]) + (" ..." if len(items) > 3 else "")
            changes.append(f"{len(items)} input file(s) {what}: {shown}")
    return changes
