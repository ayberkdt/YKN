"""Static layering check of src/ykn (architecture/01_repository.md, SSS-PKG-005).

Every module under ``src/ykn`` is parsed with :mod:`ast`; nothing is imported.
Each import of a ``ykn`` module, including relative imports, imports nested in
functions and ``TYPE_CHECKING`` blocks, is mapped to its layer and checked
against :data:`ALLOWED`. Layers named in :data:`STDLIB_ONLY` may import nothing
outside the standard library. Dynamic imports (``importlib.import_module``,
``__import__``) are allowed only with a literal module name, or with a literal
layer and a module of it that is chosen; both are checked like a static import.

A subpackage that is not in the table fails the test, so every phase that adds
one must place it here first.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PACKAGE = "ykn"

# Direct edges of the layer diagram: layer -> layers directly below it.
# ``memory`` (the note layer, M1-M3) sits on ``_core`` and, from M2, ``catalog``.
# ``resources`` holds package data and may be imported by any layer.
# ``__init__`` is the root package and re-exports the three decorators of
# ``citations`` (architecture/02_sdk_design.md); ``__main__`` only starts the CLI.
DIRECT: dict[str, set[str]] = {
    "_core": set(),
    "resources": set(),
    "citations": {"_core"},
    "contracts": {"_core"},
    "catalog": {"contracts", "citations"},
    # The source of a function as a formula (theory) and as operations (rounding).
    "reading": {"catalog", "theory", "rounding"},
    # Places where code contradicts itself; what a docstring says of an argument it asks (ADR-0057).
    "slips": {"reading"},
    "memory": {"_core", "catalog"},
    # A formula study is about the source of a function (ADR-0052).
    "evidence": {"catalog", "reading"},
    "tracing": {"catalog"},
    "assurance": {"evidence", "tracing"},
    "adapters": {"tracing"},
    # Arithmetic alone: a list of operations goes in, a bound comes out.
    "rounding": {"_core"},
    # A theory is a file of its own: the layer reads it and knows no other record.
    "theory": {"_core"},
    # What the other records say about each other: a theory, the code, the claims, the notes.
    "chain": {"reading", "memory"},
    "reporting": {"adapters", "assurance", "catalog", "chain", "memory", "theory"},
    # Other programs ask over pipes; what answers them is handed in by the commands (ADR-0053).
    "servers": {"reporting"},
    # The commands call services and say what they found; ``cli`` only picks the command.
    "commands": {
        "servers",
        "reporting",
        "adapters",
        "assurance",
        "catalog",
        "chain",
        "memory",
        "reading",
        "slips",
        "theory",
        "__init__",
    },
    "cli": {"commands"},
    "__init__": {"_core", "citations"},
    # P6 and P7 live in an experimental namespace with no stability promise
    # (ROADMAP.md); no other layer imports it. P6.2 (``bounds``, ``certificate``)
    # rests on ``_core`` alone (checked below); P7 reuses the public functions of
    # ``evidence``, ``tracing`` and ``memory`` instead of copying their logic.
    "experimental": {"_core", "evidence", "tracing", "memory"},
    "__main__": {"cli"},
}

STDLIB_ONLY = {
    "_core",
    "citations",
    "contracts",
    "catalog",
    "chain",
    "evidence",
    "experimental",
    "memory",
    "reading",
    "resources",
    "rounding",
    "slips",
    "theory",
    "tracing",
}


def _closure(direct: dict[str, set[str]]) -> dict[str, set[str]]:
    allowed: dict[str, set[str]] = {}

    def below(layer: str, seen: frozenset[str]) -> set[str]:
        if layer in seen:
            raise ValueError(f"layer cycle through {layer}")
        out: set[str] = set()
        for lower in direct[layer]:
            out |= {lower} | below(lower, seen | {layer})
        return out

    for layer in direct:
        allowed[layer] = below(layer, frozenset()) | {layer}
        if layer not in {"_core", "resources"}:
            allowed[layer].add("resources")
    return allowed


ALLOWED = _closure(DIRECT)


def module_name(path: Path, src: Path) -> str:
    parts = list(path.relative_to(src).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def layer_of(module: str) -> str:
    parts = module.split(".")
    if parts[0] != PACKAGE:
        raise ValueError(f"{module} is not in {PACKAGE}")
    if len(parts) == 1:
        return "__init__"
    return parts[1]


def _resolve_relative(module: str, is_package: bool, level: int, target: str | None) -> str:
    base = module.split(".") if is_package else module.split(".")[:-1]
    if level - 1 > len(base) - 1:
        raise ValueError(f"relative import beyond top-level package in {module}")
    base = base[: len(base) - (level - 1)]
    return ".".join([*base, target] if target else base)


def imported_modules(source: str, module: str, is_package: bool) -> Iterator[tuple[int, str]]:
    """Yield ``(line, absolute module name)`` for every import in ``source``."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                assert node.module is not None
                yield node.lineno, node.module
            elif node.module is not None:
                yield node.lineno, _resolve_relative(module, is_package, node.level, node.module)
            else:
                base = _resolve_relative(module, is_package, node.level, None)
                for alias in node.names:
                    yield node.lineno, f"{base}.{alias.name}"
        elif isinstance(node, ast.Call):
            func = node.func
            name = (
                func.attr
                if isinstance(func, ast.Attribute)
                else func.id
                if isinstance(func, ast.Name)
                else None
            )
            if name in {"import_module", "__import__"}:
                arg = node.args[0] if node.args else None
                # ``f"ykn.commands.{name}"``: the layer is written, only the module is chosen.
                if isinstance(arg, ast.JoinedStr) and isinstance(arg.values[0], ast.Constant):
                    arg = arg.values[0] if arg.values[0].value.count(".") == 2 else None
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    yield node.lineno, arg.value.rstrip(".")
                else:
                    yield node.lineno, "<dynamic>"


def violations(src: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted((src / PACKAGE).rglob("*.py")):
        module = module_name(path, src)
        layer = layer_of(module)
        rel = path.relative_to(src).as_posix()
        if layer not in ALLOWED:
            problems.append(f"{rel}: layer {layer!r} is not in the layer table")
            continue
        source = path.read_text(encoding="utf-8")
        for line, target in imported_modules(source, module, path.name == "__init__.py"):
            top = target.split(".")[0]
            if target == "<dynamic>":
                problems.append(f"{rel}:{line}: dynamic import with a non-literal name")
            elif top == PACKAGE:
                target_layer = layer_of(target)
                if target_layer not in ALLOWED[layer]:
                    problems.append(f"{rel}:{line}: {layer} must not import {target}")
            elif layer in STDLIB_ONLY and top not in sys.stdlib_module_names:
                problems.append(f"{rel}:{line}: {layer} is stdlib-only but imports {target}")
    return problems


def test_package_respects_the_layer_table() -> None:
    assert (SRC / PACKAGE / "__init__.py").is_file()
    assert violations(SRC) == []


def test_layer_table_is_acyclic_and_core_is_the_floor() -> None:
    assert ALLOWED["_core"] == {"_core"}
    for layer, allowed in ALLOWED.items():
        assert "_core" in allowed or layer == "resources", layer
    assert "contracts" not in ALLOWED["citations"]
    assert "citations" not in ALLOWED["contracts"]
    assert "cli" not in ALLOWED["reporting"]


def test_the_document_has_the_same_layers() -> None:
    """The table and the drawing in the architecture are these, and not those of last year."""
    text = (ROOT / "architecture" / "01_repository.md").read_text(encoding="utf-8")
    section = text.partition("\n## Katmanlar\n")[2].partition("\n## ")[0]
    rows = [row.split("|")[1:3] for row in section.splitlines() if row.startswith("| `")]
    told = {name.strip(" `"): set(re.findall(r"`(\w+)`", below)) for name, below in rows}
    aside = {"resources", "__init__", "__main__"}  # told in the text below the table
    assert told == {name: below for name, below in DIRECT.items() if name not in aside}
    drawing = (
        section.partition("```mermaid\n")[2].partition("```")[0].replace("core[_core]", "core")
    )
    edges = re.findall(r"^    (\w+) --> (\w+)$", drawing, re.M)
    named = {end for edge in edges for end in edge}
    assert named == {"core" if name == "_core" else name for name in told} - {"experimental"}
    for above, below in edges:
        assert below.replace("core", "_core") in DIRECT[above], f"{above} --> {below}"
    alone = section.partition("Taban kurulumun")[2].partition(" standart ")[0]
    assert set(re.findall(r"`(\w+)`", alone)) == STDLIB_ONLY - {"resources"}


# --- the checker itself must catch violations ---------------------------------


def _tree(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, body in {"ykn/__init__.py": "", **files}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"ykn/_core/x.py": "import ykn.catalog\n"}, "_core must not import ykn.catalog"),
        ({"ykn/_core/x.py": "from ..cli import main\n"}, "_core must not import ykn.cli"),
        ({"ykn/_core/__init__.py": "from .. import evidence\n"}, "must not import ykn.evidence"),
        ({"ykn/citations/x.py": "from ykn.contracts import y\n"}, "must not import"),
        ({"ykn/memory/x.py": "from ykn.evidence import y\n"}, "memory must not import"),
        ({"ykn/catalog/x.py": "def f():\n    import ykn.tracing\n"}, "must not import"),
        ({"ykn/_core/x.py": "import numpy\n"}, "stdlib-only but imports numpy"),
        ({"ykn/_core/x.py": "import importlib\nimportlib.import_module(n)\n"}, "dynamic"),
        ({"ykn/_core/x.py": "__import__(f'ykn.{n}')\n"}, "dynamic"),
        ({"ykn/_core/x.py": "__import__(f'{n}.cli')\n"}, "dynamic"),
        ({"ykn/_core/x.py": "__import__(f'ykn.commands.{n}')\n"}, "not import ykn.commands"),
        ({"ykn/_core/x.py": "__import__('ykn.cli')\n"}, "_core must not import ykn.cli"),
        ({"ykn/newlayer/x.py": ""}, "not in the layer table"),
        ({"ykn/evidence/x.py": "from ykn.experimental import bounds\n"}, "must not import"),
        ({"ykn/cli.py": "import ykn.experimental.certificate\n"}, "must not import"),
        ({"ykn/experimental/x.py": "from ykn.reporting import package\n"}, "must not import"),
        ({"ykn/experimental/x.py": "from ykn.cli import main\n"}, "must not import"),
        ({"ykn/experimental/x.py": "import ykn.adapters.http\n"}, "must not import"),
    ],
)
def test_checker_reports_violations(tmp_path: Path, files: dict[str, str], expected: str) -> None:
    found = violations(_tree(tmp_path, files))
    assert any(expected in problem for problem in found), found


def test_checker_accepts_allowed_imports(tmp_path: Path) -> None:
    files = {
        "ykn/_core/a.py": "from __future__ import annotations\nimport json\nfrom . import b\n",
        "ykn/_core/b.py": "",
        "ykn/catalog/x.py": "from ykn._core import a\nfrom ..citations import y\n",
        "ykn/citations/y.py": "from .._core.a import z\n",
        "ykn/memory/m.py": "from ykn.catalog import x\n",
        "ykn/cli.py": "import argparse\nfrom ykn import __version__\nfrom ykn.memory import m\n",
        "ykn/commands/c.py": "from ykn.memory import m\n__import__(f'ykn.commands.{m}')\n",
        "ykn/__main__.py": "from ykn.cli import main\n",
    }
    assert violations(_tree(tmp_path, files)) == []


# --- the note layer (M1) --------------------------------------------------------------

# Modules and builtins that would let note content run code or reach the network.
FORBIDDEN_MODULES = {
    "ctypes",
    "ftplib",
    "http",
    "importlib",
    "marshal",
    "multiprocessing",
    "pickle",
    "runpy",
    "shelve",
    "smtplib",
    "socket",
    "ssl",
    "subprocess",
    "urllib",
}
FORBIDDEN_BUILTINS = {"eval", "exec", "compile", "__import__", "breakpoint"}
FORBIDDEN_ATTRIBUTES = {"system", "popen", "startfile"} | FORBIDDEN_BUILTINS - {"compile"}


def test_memory_imports_only_core_until_the_catalog_link() -> None:
    """M1 to M3 rest on ``_core`` alone. The layer table allows ``memory -> catalog``,
    but P2 resolves a note's ``method_id`` against the catalog in the CLI, so the
    edge stays unused and this test keeps it that way until a change needs it."""
    package = SRC / PACKAGE / "memory"
    paths = sorted(package.rglob("*.py"))
    assert paths, "src/ykn/memory is missing"
    for path in paths:
        module = module_name(path, SRC)
        for line, target in imported_modules(
            path.read_text(encoding="utf-8"), module, path.name == "__init__.py"
        ):
            if target.split(".")[0] == PACKAGE:
                assert layer_of(target) in {"_core", "memory"}, f"{path.name}:{line}: {target}"


@pytest.mark.parametrize("layer", sorted(STDLIB_ONLY - {"_core", "resources"}))
def test_layer_has_no_path_to_code_execution_or_the_network(layer: str) -> None:
    """Note content, reference files, contracts and scanned code are data: none of
    these layers can run them or go online. ``tracing`` calls only the functions
    its caller hands to ``ScientificSession.apply``; it loads, evaluates and
    fetches nothing (P4).

    The online check of P1.5 reaches the network only through an injected
    transport; the urllib transport lives in ``adapters``, above ``citations``.
    The scanner parses with ``ast.parse`` and never imports what it reads; a
    checker is a dictionary lookup in trusted code (SSS-PRV-003, SSS-PRV-004).
    """
    problems = []
    for path in sorted((SRC / PACKAGE / layer).rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        module = module_name(path, SRC)
        for line, target in imported_modules(source, module, path.name == "__init__.py"):
            if target.split(".")[0] in FORBIDDEN_MODULES:
                problems.append(f"{path.name}:{line}: imports {target}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                # ``re.compile`` is fine; a bare ``compile`` is the builtin.
                bare = isinstance(func, ast.Name) and func.id in FORBIDDEN_BUILTINS
                attr = isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_ATTRIBUTES
                if bare or attr:
                    problems.append(f"{path.name}:{node.lineno}: calls {ast.unparse(func)}")
    assert problems == []


# --- the root package and the decorators (P1.2) ---------------------------------------------


def test_root_reexports_only_the_decorator_module() -> None:
    """``import ykn`` loads the decorators and nothing else of ``citations``."""
    path = SRC / PACKAGE / "__init__.py"
    targets = {
        target
        for _, target in imported_modules(path.read_text(encoding="utf-8"), PACKAGE, True)
        if target.split(".")[0] == PACKAGE
    }
    assert targets == {"ykn.citations.scimeta"}
    init = SRC / PACKAGE / "citations" / "__init__.py"
    assert list(imported_modules(init.read_text(encoding="utf-8"), "ykn.citations", True)) == []


def test_the_decorator_module_imports_no_ykn_module() -> None:
    path = SRC / PACKAGE / "citations" / "scimeta.py"
    for _, target in imported_modules(
        path.read_text(encoding="utf-8"), "ykn.citations.scimeta", False
    ):
        assert target.split(".")[0] != PACKAGE, target


# --- the export package (P5.1) --------------------------------------------------------------

EXPORT_MODULES = [
    SRC / PACKAGE / "adapters" / "prov.py",
    SRC / PACKAGE / "adapters" / "rocrate.py",
    *sorted((SRC / PACKAGE / "reporting").rglob("*.py")),
    *sorted((SRC / PACKAGE / "resources").rglob("*.py")),
]


@pytest.mark.parametrize("path", EXPORT_MODULES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_export_generation_is_stdlib_only_and_offline(path: Path) -> None:
    """PROV, RO-Crate, BibTeX and Markdown are written with the standard library
    alone and never reach the network or run code (no validator is imported;
    the package labels its mappings ``partial``, gate G5). The adapters' PROV
    and RO-Crate modules import no other ``ykn`` module, so they add nothing
    to the core layers."""
    source = path.read_text(encoding="utf-8")
    module = module_name(path, SRC)
    for line, target in imported_modules(source, module, path.name == "__init__.py"):
        top = target.split(".")[0]
        assert top in sys.stdlib_module_names or top == PACKAGE, f"{path.name}:{line}: {target}"
        # ``urllib.parse`` only quotes identifiers; ``urllib.request`` would go online.
        offline = target == "urllib.parse" or top not in FORBIDDEN_MODULES
        assert offline, f"{path.name}:{line}: {target}"
        if path.parent.name == "adapters":
            assert top != PACKAGE, f"{path.name}:{line}: {target}"


# --- the experimental namespace (P6.2) ------------------------------------------------------


def test_no_other_layer_may_import_the_experimental_namespace() -> None:
    """Experimental code carries no stability promise, so nothing stable rests on it."""
    for layer, allowed in ALLOWED.items():
        if layer != "experimental":
            assert "experimental" not in allowed, layer


def test_the_experimental_package_module_imports_neither_submodule() -> None:
    """Importing the checker must not load the producer through the package init."""
    path = SRC / PACKAGE / "experimental" / "__init__.py"
    found = list(imported_modules(path.read_text(encoding="utf-8"), "ykn.experimental", True))
    assert all(target.split(".")[0] != PACKAGE for _, target in found), found


def test_the_bound_modules_rest_on_core_alone() -> None:
    """P6.2: the certificate producer and checker import only ``_core`` of ``ykn``,
    although the experimental layer may reach further for P7."""
    for name in ("bounds", "certificate"):
        path = SRC / PACKAGE / "experimental" / f"{name}.py"
        module = f"ykn.experimental.{name}"
        for line, target in imported_modules(path.read_text(encoding="utf-8"), module, False):
            if target.split(".")[0] == PACKAGE:
                assert layer_of(target) == "_core", f"{name}.py:{line}: {target}"


def test_revalidation_modules_do_not_import_the_bound_modules() -> None:
    """P7 and P6.2 are independent within the namespace."""
    for name in ("events", "graph", "impact", "plan", "faults", "cli", "__main__"):
        path = SRC / PACKAGE / "experimental" / f"{name}.py"
        module = f"ykn.experimental.{name}"
        for _, target in imported_modules(path.read_text(encoding="utf-8"), module, False):
            assert target not in {"ykn.experimental.bounds", "ykn.experimental.certificate"}
