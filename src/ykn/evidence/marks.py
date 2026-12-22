"""Tests whose text marks them for a claim (ADR-0037).

The run manifests (:mod:`ykn.evidence.manifests`) say which marked tests there are. They are
silent about a file that no recorded run has collected: a test that was written, failed and was
never recorded leaves no trace in the log. Its text does, as far as the mark is written out::

    CLAIM = "pkg.f#converges"

    @pytest.mark.ykn_claim(CLAIM, kind="convergence_study")
    def test_order(): ...

Read are decorators of test functions and classes, ``pytestmark``, marks inside
``parametrize``, and names that the module assigns once to a string or a mark. The files are
those pytest collects by default (``test_*.py`` and ``*_test.py``), outside hidden
directories, environments and build output. Not read are a mark that a conftest adds and a claim
that is computed; a file with such a computed mark is named as a whole. Nothing is imported.
"""

from __future__ import annotations

import ast
import os
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ykn.catalog.survey import SKIP_DIRS

__all__ = ["MARKER", "WrittenTest", "test_files", "written_tests"]

#: The pytest marker that maps a test to a claim.
MARKER: Final = "ykn_claim"
_MAX_BYTES: Final = 2 * 1024 * 1024


@dataclass(frozen=True)
class WrittenTest:
    """A test and a claim that its text marks it for."""

    #: ``tests/test_a.py::TestX::test_y``, seen from the project and without parameters.
    test: str
    claim_id: str
    kind: str | None  # ``None`` when it is computed

    @property
    def file(self) -> str:
        return self.test.partition("::")[0]


def written_tests(root: Path) -> tuple[list[WrittenTest], list[str]]:
    """The marked tests of a project, and the files with a mark whose claim cannot be read."""
    tests: list[WrittenTest] = []
    unread: list[str] = []
    for path in test_files(root):
        try:
            data = path.read_bytes() if path.stat().st_size <= _MAX_BYTES else b""
        except OSError:
            continue  # pytest cannot collect it either
        if MARKER.encode() not in data:
            continue
        name = path.relative_to(root).as_posix()
        try:
            tree = ast.parse(data)
        except (SyntaxError, ValueError, RecursionError):
            unread.append(name)
            continue
        module = _Module(tree)
        found = list(module.tests(tree.body, name, ()))
        tests += (WrittenTest(t, c, kind) for t, (c, kind) in found if c is not None)
        if any(claim is None for _, (claim, _) in found):
            unread.append(name)
    return sorted(set(tests), key=lambda t: (t.test, t.claim_id, t.kind or "")), unread


def test_files(root: Path) -> Iterator[Path]:
    """The files under a directory that pytest collects by default, in order."""
    for current, directories, names in os.walk(root):
        directories[:] = sorted(
            name
            for name in directories
            if not name.startswith(".")
            and name not in SKIP_DIRS
            and not name.endswith((".egg-info", ".egg"))
            and not (Path(current, name) / "pyvenv.cfg").exists()
        )
        for name in sorted(names):
            if name.endswith("_test.py") or (name.startswith("test_") and name.endswith(".py")):
                yield Path(current, name)


#: The claim a mark names (``None``: computed) and its kind (``None``: computed).
_Mark = tuple[str | None, str | None]


class _Module:
    def __init__(self, tree: ast.Module) -> None:
        self._texts: dict[str, str] = {}
        self._marks: dict[str, tuple[_Mark, ...]] = {}
        assigned: dict[str, list[ast.expr]] = {}
        for node in _flat(tree.body):
            for name, value in _assigned(node):
                assigned.setdefault(name, []).append(value)
        once = {name: values[0] for name, values in assigned.items() if len(values) == 1}
        for name, value in once.items():
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                self._texts[name] = value.value
        for name, value in once.items():  # a mark may use a text that is assigned further down
            if marks := tuple(self._calls(value)):
                self._marks[name] = marks

    def _calls(self, expression: ast.AST) -> Iterator[_Mark]:
        """The marks written out in an expression."""
        for node in ast.walk(expression):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr == MARKER:
                kind = [word.value for word in node.keywords if word.arg == "kind"]
                yield (
                    self._text(node.args[0]) if node.args else None,
                    self._text(kind[0]) if kind else "code_test",
                )

    def _text(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return self._texts.get(node.id) if isinstance(node, ast.Name) else None

    def _named(self, expressions: Iterable[ast.expr]) -> Iterator[_Mark]:
        for expression in expressions:
            yield from self._calls(expression)
            for node in ast.walk(expression):
                if isinstance(node, ast.Name):
                    yield from self._marks.get(node.id, ())

    def tests(
        self, body: Iterable[ast.stmt], prefix: str, outer: tuple[_Mark, ...]
    ) -> Iterator[tuple[str, _Mark]]:
        """``(test, mark)`` of the test functions in ``body`` and in the classes in it."""
        statements = list(_flat(body))
        shared = [value for s in statements for name, value in _assigned(s) if name == "pytestmark"]
        marks = (*outer, *self._named(shared))
        for node in statements:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if node.name.startswith("test"):
                    for mark in (*marks, *self._named(node.decorator_list)):
                        yield f"{prefix}::{node.name}", mark
            elif isinstance(node, ast.ClassDef) and _is_test_class(node):
                inner = (*marks, *self._named(node.decorator_list))
                yield from self.tests(node.body, f"{prefix}::{node.name}", inner)


def _assigned(node: ast.stmt) -> Iterator[tuple[str, ast.expr]]:
    if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            if isinstance(target, ast.Name):
                yield target.id, node.value


def _flat(body: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
    """The statements of a body, those under ``if``, ``try``, ``with`` and loops included."""
    for node in body:
        yield node
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            for part in ("body", "orelse", "finalbody"):
                yield from _flat(getattr(node, part, ()))
            for handler in getattr(node, "handlers", ()):
                yield from _flat(handler.body)


def _is_test_class(node: ast.ClassDef) -> bool:
    names = (b.attr if isinstance(b, ast.Attribute) else getattr(b, "id", "") for b in node.bases)
    return node.name.startswith("Test") or any(name.endswith("TestCase") for name in names)
