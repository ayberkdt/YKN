"""``ykn scan``: a zero-configuration survey of a scientific Python repository.

The survey reads files and parses them; it never imports or runs project code
and writes nothing into the project. It needs no ``[tool.ykn]`` table and no
decorator: it is the first look at a repository before any adoption work.

What it extracts, all from source text:

* public functions and methods, their docstrings and line numbers;
* references in docstrings: DOIs, arXiv identifiers, author-year citations
  and numbered reference lists, and equations (LaTeX, ``.. math::``,
  ``Eq. (n)``);
* bibliography files (``*.bib``, ``CITATION.cff``): entry count and DOIs;
* the static call graph of :class:`ykn.catalog.calls.CallIndex`, over the
  source roots and the test directories together: which functions some test
  reaches, and which helpers many functions reach (their change has a wide
  effect);
* groups of functions whose bodies are identical after renaming every
  argument and local name (possible duplicated algorithms);
* a ``numeric`` flag for functions whose body does arithmetic or calls math
  libraries.

Everything it reports is **unreviewed** and **heuristic**. A DOI in a
docstring is not a checked citation, a function name says nothing about its
mathematics, the ``numeric`` flag is a count of operators, "reached by a
test" is a static call path that may never execute, and two equal bodies may
serve different purposes. The report says so in its ``review`` and
``limitations`` fields, and it never marks anything verified.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Final

from ykn.catalog.build import (
    SKIP_DIRS,
    TEST_DIRS,
    SourceFile,
    guess_roots,
    import_root,
    is_test_file,
    module_of,
)
from ykn.catalog.calls import CallIndex

__all__ = ["SCHEMA", "Project", "SurveyedFunction", "read_project", "render_text", "survey"]

SCHEMA: Final = "ykn.scan/1"
#: Files larger than this are counted but not parsed.
MAX_FILE_BYTES: Final = 2 * 1024 * 1024
#: Bodies smaller than this many AST nodes are not compared for duplication.
MIN_DUPLICATE_NODES: Final = 40
#: Arithmetic operations or math-library calls that make a function ``numeric``.
NUMERIC_THRESHOLD: Final = 3
#: A progress line every this many functions while the call graph is built.
PROGRESS_EVERY: Final = 1000
#: Functions reached by at least this many public functions are listed as hotspots.
HOTSPOT_MIN: Final = 5

_MATH_MODULES: Final = frozenset(
    {"math", "cmath", "numpy", "np", "scipy", "sp", "jax", "jnp", "torch", "sympy", "statistics"}
)
_YKN_DECORATORS: Final = frozenset({"scientific_method", "source", "infrastructure"})
_ARITHMETIC: Final = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.MatMult, ast.FloorDiv)

_DOI: Final = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.IGNORECASE)
_ARXIV: Final = re.compile(r"\barXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
_AUTHOR_YEAR: Final = re.compile(
    r"\b[A-Z][A-Za-z\u00c0-\u024f'\-]+(?:\s+et\s+al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z'\-]+)?"
    r"\s*,?\s*\((?:19|20)\d{2}[a-z]?\)"
    r"|\b[A-Z][A-Za-z\u00c0-\u024f'\-]+\s+et\s+al\.?\s*,?\s*(?:19|20)\d{2}[a-z]?\b"
)
_NUMBERED_REF: Final = re.compile(r"^\s*\.\.\s+\[\w+\]\s+\S", re.MULTILINE)
_REFERENCES_SECTION: Final = re.compile(
    r"^[ \t]*(?:References|Bibliography|Sources)[ \t]*(?::[ \t]*$|\n[ \t]*-{3,})",
    re.MULTILINE,
)
#: ``[KEY-2019]``, ``[REF-ROSS-2019, Chapter 4]``, ``[Smith2010]``: a key that ends in a year.
_KEY_CITATION: Final = re.compile(r"\[@?([A-Za-z][\w.:-]*?(?:19|20)\d{2}[a-z]?)[\],;]")
_SPHINX_CITATION: Final = re.compile(r":cite(?::\w+)?:`([^`]+)`|\[@([\w:.-]+)\]")
_EQUATION: Final = re.compile(
    r"\.\.\s+math::|:math:`|\$[^$\n]*[\\^_][^$\n]*\$|\\\[|\\\(|\\begin\{(?:equation|align)"
    r"|\b[Ee]q(?:uation|n)?\.?\s*\(?\d+(?:\.\d+)*\)?"
)
_BIB_ENTRY: Final = re.compile(r"^\s*@(\w+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
_BIB_DOI: Final = re.compile(r"\bdoi\s*=\s*[{\"]\s*([^}\"]+?)\s*[}\"]", re.IGNORECASE)
#: A heading that is one citation-key-like token (letters plus a hyphen, underscore or digit).
_MD_KEY: Final = re.compile(
    r"^#{1,6}[ \t]+\[?([A-Za-z][\w.:-]*[-_\d][\w.:-]*)\]?[ \t]*$", re.MULTILINE
)
_CFF_DOI: Final = re.compile(r"^\s*doi:\s*['\"]?([^'\"\s]+)", re.MULTILINE)


@dataclass
class SurveyedFunction:
    """A public function or method, and what its source text shows of it."""

    symbol: str
    path: str
    line: int
    kind: str  # "function" or "method"
    numeric: bool
    references: list[str] = field(default_factory=list)
    equations: int = 0
    decorated: bool = False
    shape: str | None = None
    tested: bool = False
    dependents: int = 0

    def has_basis(self) -> bool:
        return bool(self.references or self.equations or self.decorated)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "path": self.path,
            "line": self.line,
            "kind": self.kind,
            "numeric": self.numeric,
            "references": self.references,
            "equations": self.equations,
            "ykn_decorated": self.decorated,
            "reached_by_tests": self.tested,
            "dependents": self.dependents,
        }


# --- discovery ----------------------------------------------------------------------------


def _walk(base: Path, directory: Path) -> Iterator[Path]:
    """Regular files under ``directory``; links and skipped directories are not entered."""
    try:
        entries = sorted(os.scandir(directory), key=lambda e: e.name)
    except OSError:
        return
    for entry in entries:
        if entry.is_symlink():
            continue
        if entry.is_dir(follow_symlinks=False):
            if entry.name in SKIP_DIRS or entry.name.endswith(".egg-info"):
                continue
            yield from _walk(base, Path(entry.path))
        elif entry.is_file(follow_symlinks=False):
            yield Path(entry.path)


def _read(path: Path) -> bytes | None:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_bytes()
    except OSError:
        return None


# --- per-function facts -------------------------------------------------------------------


def _references(doc: str) -> list[str]:
    found: list[str] = []
    for match in _DOI.finditer(doc):
        found.append("doi:" + match.group(1).rstrip(".,;:)]}").lower())
    found.extend("arXiv:" + m.group(1) for m in _ARXIV.finditer(doc))
    found.extend(" ".join(m.group(0).split()) for m in _AUTHOR_YEAR.finditer(doc))
    found.extend("key:" + m.group(1) for m in _KEY_CITATION.finditer(doc))
    for match in _SPHINX_CITATION.finditer(doc):
        found.extend("key:" + k.strip() for k in (match.group(1) or match.group(2)).split(","))
    if not found and (_REFERENCES_SECTION.search(doc) or _NUMBERED_REF.search(doc)):
        found.append("references section")
    return sorted(set(found))


def _texty(node: ast.expr) -> bool:
    """A string literal or f-string: ``+`` on it is concatenation, not arithmetic."""
    return isinstance(node, ast.JoinedStr) or (
        isinstance(node, ast.Constant) and isinstance(node.value, str | bytes)
    )


def _is_numeric(node: ast.AST) -> bool:
    """Arithmetic on non-text operands and math-library attributes, counted to a threshold."""
    score = 0
    for child in ast.walk(node):
        if isinstance(child, ast.BinOp) and isinstance(child.op, _ARITHMETIC):
            if not (_texty(child.left) or _texty(child.right)):
                score += 1
        elif isinstance(child, ast.AugAssign) and isinstance(child.op, _ARITHMETIC):
            score += 0 if _texty(child.value) else 1
        elif (
            isinstance(child, ast.Attribute)
            and isinstance(child.value, ast.Name)
            and child.value.id in _MATH_MODULES
        ):
            score += 1
        if score >= NUMERIC_THRESHOLD:
            return True
    return False


def _shape(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """Digest of the body with argument and local names renamed; ``None`` for small bodies.

    The body (docstring dropped) is walked in a fixed order; every node gives its
    type, a ``Name`` or ``arg`` its rename (``v0``, ``v1``, ... in order of first
    appearance, arguments first), an ``Attribute`` its attribute name and a
    constant its ``repr``. Equal digests mean equal bodies up to renaming.
    """
    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    if not body:
        return None
    names: dict[str, str] = {}
    for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
        names.setdefault(arg.arg, f"v{len(names)}")
    tokens: list[str] = []
    nodes = 0
    stack: list[ast.AST] = list(reversed(body))
    while stack:
        child = stack.pop()
        nodes += 1
        tokens.append(type(child).__name__)
        if isinstance(child, ast.Name):
            tokens.append(names.setdefault(child.id, f"v{len(names)}"))
        elif isinstance(child, ast.arg):
            tokens.append(names.setdefault(child.arg, f"v{len(names)}"))
        elif isinstance(child, ast.Attribute):
            tokens.append("." + child.attr)
        elif isinstance(child, ast.Constant):
            tokens.append(repr(child.value))
        elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            tokens.append(child.name)
        elif isinstance(child, ast.keyword):
            tokens.append(str(child.arg))
        elif isinstance(child, ast.operator | ast.cmpop | ast.unaryop | ast.boolop):
            pass
        stack.extend(reversed(list(ast.iter_child_nodes(child))))
    if nodes < MIN_DUPLICATE_NODES:
        return None
    return "sha256:" + hashlib.sha256("\x1f".join(tokens).encode("utf-8")).hexdigest()


def _decorators(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[bool, list[str]]:
    """Whether a YKN-style decorator is present, and the source keys it names.

    Names are matched after leading underscores (``_source`` is a common local
    alias of ``source``); the first string argument of ``source(...)`` is a key.
    """
    decorated = False
    keys: list[str] = []
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        name = name.lstrip("_")
        if name not in _YKN_DECORATORS:
            continue
        decorated = True
        if (
            name == "source"
            and isinstance(decorator, ast.Call)
            and decorator.args
            and isinstance(decorator.args[0], ast.Constant)
            and isinstance(decorator.args[0].value, str)
        ):
            keys.append("key:" + decorator.args[0].value)
    return decorated, keys


def _public_module(module: str) -> bool:
    return not any(part.startswith("_") for part in module.split("."))


def _functions(module: str, rel: str, tree: ast.Module) -> Iterator[SurveyedFunction]:
    def make(
        node: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str, kind: str
    ) -> SurveyedFunction:
        doc = ast.get_docstring(node) or ""
        decorated, keys = _decorators(node)
        return SurveyedFunction(
            symbol=f"{module}.{qualname}",
            path=rel,
            line=node.lineno,
            kind=kind,
            numeric=_is_numeric(node),
            references=sorted({*_references(doc), *keys}),
            equations=len(_EQUATION.findall(doc)),
            decorated=decorated,
            shape=_shape(node),
        )

    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if not node.name.startswith("_"):
                yield make(node, node.name, "function")
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and not (
                    item.name.startswith("_")
                ):
                    yield make(item, f"{node.name}.{item.name}", "method")


def _test_functions(module: str, tree: ast.Module) -> Iterator[str]:
    """pytest and unittest style: ``test*`` functions and ``test*`` methods of any class."""
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.name.startswith("test"):
                yield f"{module}.{node.name}"
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and (
                    item.name.startswith("test")
                ):
                    yield f"{module}.{node.name}.{item.name}"


# --- bibliography -------------------------------------------------------------------------


def _bibliography(base: Path, files: Iterable[Path]) -> dict[str, Any]:
    entries: list[dict[str, str]] = []
    dois: set[str] = set()
    sources: list[str] = []
    for path in files:
        name = path.name.lower()
        markdown = name.endswith((".md", ".rst")) and name.startswith(
            ("references", "bibliography", "refs")
        )
        if not (name.endswith(".bib") or name == "citation.cff" or markdown):
            continue
        data = _read(path)
        if data is None:
            continue
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        rel = path.relative_to(base).as_posix()
        sources.append(rel)
        if name.endswith(".bib"):
            for match in _BIB_ENTRY.finditer(text):
                if match.group(1).lower() not in {"comment", "string", "preamble"}:
                    entries.append({"key": match.group(2), "type": match.group(1).lower()})
            dois.update("doi:" + d.strip().lower() for d in _BIB_DOI.findall(text))
        elif markdown:
            for match in _MD_KEY.finditer(text):
                entries.append({"key": match.group(1), "type": "heading"})
            dois.update("doi:" + d.rstrip(".,;:)]}").lower() for d in _DOI.findall(text))
        else:
            dois.update("doi:" + d.strip().lower() for d in _CFF_DOI.findall(text))
    keys = sorted({e["key"] for e in entries})
    return {"files": sources, "entries": len(entries), "keys": keys, "dois": sorted(dois)}


# --- graph ----------------------------------------------------------------------------------


def _reach(index: CallIndex, starts: Iterable[str]) -> set[str]:
    """Every symbol reachable from ``starts`` over certain and candidate calls."""
    seen: set[str] = set()
    queue: deque[str] = deque(starts)
    while queue:
        symbol = queue.popleft()
        for callee, _certain in index.callees(symbol):
            if callee not in seen:
                seen.add(callee)
                queue.append(callee)
    return seen


def _dependents(
    index: CallIndex, functions: Sequence[SurveyedFunction], say: Callable[[str], None]
) -> dict[str, int]:
    """For each function: how many public functions reach it (certain calls only)."""
    reverse: dict[str, set[str]] = defaultdict(set)
    for done, fn in enumerate(functions, 1):
        if done % PROGRESS_EVERY == 0:
            say(f"  call graph: {done}/{len(functions)} functions")
        for callee, certain in index.callees(fn.symbol):
            if certain:
                reverse[callee].add(fn.symbol)
    counts: dict[str, int] = {}
    for fn in functions:
        seen: set[str] = set()
        queue = deque(reverse.get(fn.symbol, ()))
        while queue:
            caller = queue.popleft()
            if caller in seen:
                continue
            seen.add(caller)
            queue.extend(reverse.get(caller, ()))
        seen.discard(fn.symbol)
        counts[fn.symbol] = len(seen)
    return counts


# --- the survey -----------------------------------------------------------------------------


def _configured(base: Path) -> bool:
    data = _read(base / "pyproject.toml")
    return data is not None and re.search(rb"^\[tool\.ykn\]", data, re.MULTILINE) is not None


@dataclass(frozen=True)
class Project:
    """The source of a repository as :func:`read_project` finds it."""

    base: Path
    roots: tuple[str, ...]  # the source roots
    tested_in: tuple[str, ...]  # the directories of tests at the top
    files: tuple[Path, ...]  # every file, Python or not
    modules: int
    functions: tuple[SurveyedFunction, ...]  # the public ones, of modules that are public
    inner: tuple[SurveyedFunction, ...]  # those of modules whose name begins with _
    tests: tuple[str, ...]  # the import names of the test functions
    unparsed: tuple[str, ...]
    index: CallIndex


def read_project(
    root: str | Path,
    *,
    roots: Sequence[str] = (),
    progress: Callable[[str], None] | None = None,
) -> Project:
    """Read the repository at ``root`` and follow its calls; no project code is run.

    ``roots`` are its source roots, guessed from the layout when none are given. ``progress``
    receives one line at the start of each phase (for long runs).
    """
    say = progress or (lambda _line: None)
    base = Path(root).resolve()
    if not base.is_dir():
        raise NotADirectoryError(str(root))
    source_roots = [*roots] or guess_roots(base)
    test_roots = [d for d in TEST_DIRS if (base / d).is_dir()]
    say(f"reading {base.as_posix()}")
    files = list(_walk(base, base))
    say(f"parsing {sum(1 for f in files if f.suffix == '.py')} Python files")
    sources: list[SourceFile] = []
    functions: list[SurveyedFunction] = []
    inner: list[SurveyedFunction] = []
    tests: list[str] = []
    unparsed: list[str] = []
    modules = 0
    imported = {source_root: import_root(base, source_root) for source_root in source_roots}
    for path in files:
        if path.suffix != ".py":
            continue
        rel = path.relative_to(base).as_posix()
        top, *below = PurePosixPath(rel).parts
        in_tests = top in test_roots or is_test_file(rel) or bool({"tests", "test"} & {*below[:-1]})
        root_of = next(
            (r for r in source_roots if r == "." or rel == r or rel.startswith(r + "/")), None
        )
        if root_of is None and not in_tests:
            continue
        data = _read(path)
        if data is None:
            unparsed.append(rel)
            continue
        start = "." if in_tests or root_of is None else imported[root_of]
        source = SourceFile(rel, start, data, len(data))
        module, _package = module_of(source)
        if module is None:
            continue
        try:
            tree = ast.parse(data, filename=rel)
        except (SyntaxError, ValueError, RecursionError):
            unparsed.append(rel)
            continue
        sources.append(source)
        if in_tests:
            tests.extend(_test_functions(module, tree))
            continue
        modules += 1
        (functions if _public_module(module) else inner).extend(_functions(module, rel, tree))

    say(f"following calls of {len(functions)} public functions and {len(tests)} tests")
    index = CallIndex(sources)
    reached = _reach(index, tests)
    for fn in (*functions, *inner):
        fn.tested = fn.symbol in reached
    dependents = _dependents(index, functions, say)
    for fn in functions:
        fn.dependents = dependents.get(fn.symbol, 0)
    return Project(
        base=base,
        roots=tuple(source_roots),
        tested_in=tuple(test_roots),
        files=tuple(files),
        modules=modules,
        functions=tuple(functions),
        inner=tuple(inner),
        tests=tuple(tests),
        unparsed=tuple(sorted(unparsed)),
        index=index,
    )


def survey(root: str | Path, *, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Survey the repository at ``root``; reads files only (see the module documentation)."""
    project = read_project(root, progress=progress)
    base, functions, tests = project.base, project.functions, project.tests
    shapes: dict[str, list[SurveyedFunction]] = defaultdict(list)
    for fn in functions:
        if fn.shape is not None:
            shapes[fn.shape].append(fn)
    duplicates = [sorted(f.symbol for f in group) for group in shapes.values() if len(group) > 1]
    duplicates.sort()

    numeric = sorted((f for f in functions if f.numeric), key=lambda f: (-f.dependents, f.symbol))
    findings: list[dict[str, Any]] = []
    for fn in numeric:
        if not fn.has_basis():
            findings.append(
                _finding("no_stated_basis", fn, "numeric code without a reference or equation")
            )
        if not fn.tested:
            findings.append(_finding("no_test_reaches", fn, "no test reaches it statically"))
    for group in duplicates:
        findings.append(
            {
                "kind": "possible_duplicate",
                "symbols": group,
                "detail": "bodies identical after renaming arguments and local names",
            }
        )
    hotspots = sorted(
        (f for f in functions if f.dependents >= HOTSPOT_MIN),
        key=lambda f: (-f.dependents, f.symbol),
    )
    for fn in hotspots:
        findings.append(
            _finding(
                "wide_change_effect",
                fn,
                f"{fn.dependents} public functions reach it; a change here may affect them",
            )
        )
    cited = {r for f in functions for r in f.references if r.startswith("doi:")}
    cited_keys = {r[4:] for f in functions for r in f.references if r.startswith("key:")}
    bibliography = _bibliography(base, project.files)
    unknown_keys = sorted(cited_keys - set(bibliography["keys"]))
    if bibliography["files"]:
        for key in unknown_keys:
            findings.append(
                {
                    "kind": "cited_key_not_in_bibliography",
                    "symbols": sorted(f.symbol for f in functions if "key:" + key in f.references),
                    "key": key,
                    "detail": "cited in code, no entry in " + ", ".join(bibliography["files"]),
                }
            )
        for doi in sorted(cited - set(bibliography["dois"])):
            findings.append(
                {
                    "kind": "doi_not_in_bibliography",
                    "symbols": sorted(f.symbol for f in functions if doi in f.references),
                    "key": doi,
                    "detail": "cited in a docstring, not in the bibliography files",
                }
            )
    for item in findings:
        item["gap"] = _GAP[item["kind"]]
    summary = {
        "modules": project.modules,
        "public_functions": len(functions),
        "numeric_candidates": len(numeric),
        "with_reference": sum(1 for f in functions if f.references),
        "with_equation": sum(1 for f in functions if f.equations),
        "ykn_decorated": sum(1 for f in functions if f.decorated),
        "test_functions": len(tests),
        "reached_by_tests": sum(1 for f in functions if f.tested),
        "numeric_without_basis": sum(1 for f in numeric if not f.has_basis()),
        "numeric_without_tests": sum(1 for f in numeric if not f.tested),
        "possible_duplicate_groups": len(duplicates),
        "wide_change_effect": len(hotspots),
        "docstring_dois": len(cited),
        "docstring_dois_in_bibliography": len(cited & set(bibliography["dois"])),
        "cited_keys": len(cited_keys),
        "cited_keys_not_in_bibliography": len(unknown_keys) if bibliography["files"] else None,
        "bibliography_entries": bibliography["entries"],
        "unparsed_files": len(project.unparsed),
    }
    return {
        "schema": SCHEMA,
        "review": "unreviewed",
        "basis": "static heuristics over source text; no project code was imported or run",
        "roots": {"source": list(project.roots), "tests": list(project.tested_in)},
        "ykn_configured": _configured(base),
        "summary": summary,
        "gaps": {
            "repository": sum(1 for f in findings if f["gap"] == "repository"),
            "literature": sum(1 for f in findings if f["gap"] == "literature"),
            "evidence": {
                "status": "not_examined",
                "reason": "the survey reads no evidence records; whether a claim is supported "
                "needs the evidence log and a policy",
                "next": "ykn evidence audit --policy development",
            },
        },
        "findings": findings,
        "bibliography": bibliography,
        "functions": [f.to_dict() for f in sorted(functions, key=lambda f: f.symbol)],
        "unparsed": list(project.unparsed),
        "unknown_keys": unknown_keys if bibliography["files"] else [],
        "limitations": [
            "a reference found in a docstring is not a checked citation",
            "'numeric' counts arithmetic operations and math-library calls; it does not judge "
            "the mathematics",
            "'reached by tests' is a static call path from a test function; the call may never "
            "run and the test may assert nothing about it",
            "calls through parameters, callbacks and dynamic dispatch are not followed",
            "duplicate bodies may serve different purposes",
        ],
    }


def _finding(kind: str, fn: SurveyedFunction, detail: str) -> dict[str, Any]:
    return {"kind": kind, "symbol": fn.symbol, "path": fn.path, "line": fn.line, "detail": detail}


_TITLES: Final = {
    "no_test_reaches": "Numeric code that no test reaches (static)",
    "possible_duplicate": "Possible duplicated algorithms",
    "wide_change_effect": "Helpers with a wide change effect",
    "no_stated_basis": "Numeric code with no reference or equation",
    "cited_key_not_in_bibliography": "Cited keys with no bibliography entry",
    "doi_not_in_bibliography": "Cited DOIs missing from the bibliography",
}
#: Which kind of gap a finding is: in the code and its tests, or in what it cites.
_GAP: Final = {
    "no_test_reaches": "repository",
    "possible_duplicate": "repository",
    "wide_change_effect": "repository",
    "no_stated_basis": "literature",
    "cited_key_not_in_bibliography": "literature",
    "doi_not_in_bibliography": "literature",
}


def render_text(report: dict[str, Any], *, limit: int = 5) -> list[str]:
    """Human-readable lines of a survey report; at most ``limit`` items per finding kind."""
    s = report["summary"]
    lines = [
        "Scientific repository survey (unreviewed; static heuristics, nothing was run)",
        f"  source roots: {', '.join(report['roots']['source'])}; "
        f"tests: {', '.join(report['roots']['tests']) or 'none found'}",
        f"  {s['public_functions']} public functions in {s['modules']} modules; "
        f"{s['numeric_candidates']} look numeric",
        f"  {s['with_reference']} cite a source (docstring or decorator), "
        f"{s['with_equation']} state an equation, {s['ykn_decorated']} carry YKN decorators",
        f"  {s['reached_by_tests']} are reached by {s['test_functions']} test functions",
        f"  bibliography: {s['bibliography_entries']} entries in "
        f"{len(report['bibliography']['files'])} files; "
        f"{s['docstring_dois_in_bibliography']} of {s['docstring_dois']} cited DOIs are in it",
    ]
    if s["cited_keys_not_in_bibliography"] is not None:
        lines.append(
            f"  {s['cited_keys_not_in_bibliography']} of {s['cited_keys']} cited keys "
            "have no bibliography entry"
        )
    by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in report["findings"]:
        by_kind[item["kind"]].append(item)
    for gap, heading in (
        ("repository", "Repository gaps (code and tests)"),
        ("literature", "Literature gaps (what the code cites)"),
    ):
        lines += ["", f"{heading}: {report['gaps'][gap]}"]
        for kind, title in _TITLES.items():
            items = by_kind.get(kind, [])
            if _GAP[kind] != gap or not items:
                continue
            lines.append(f"  {title}: {len(items)}")
            for item in items[:limit]:
                if "key" in item:
                    lines.append(f"    - {item['key']} ({', '.join(item['symbols'][:2])})")
                elif "symbols" in item:
                    lines.append("    - " + " = ".join(item["symbols"]))
                else:
                    lines.append(f"    - {item['symbol']} ({item['path']}:{item['line']})")
            if len(items) > limit:
                lines.append(f"    ... {len(items) - limit} more (--json for all)")
    evidence = report["gaps"]["evidence"]
    lines += ["", f"Evidence gaps: not examined; run `{evidence['next']}`"]
    lines.append("")
    if report.get("ykn_configured"):
        lines.append("Next: `ykn doctor` runs the configured checks on what you have reviewed.")
    else:
        lines.append("Next: `ykn init` adds the [tool.ykn] table that records reviewed methods.")
    return lines
