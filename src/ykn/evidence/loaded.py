"""Is the code that a test ran the source that its record names?

A record names a revision of the project's source (:mod:`ykn.evidence.subject`). A test imports
whatever Python finds first, and that can be an installed copy of the project from before the last
edit: its result says nothing about the source. :class:`Loaded` compares the two after the test
ran, and the pytest plugin records nothing when they differ.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ykn.catalog.build import SourceFile, module_of

__all__ = ["Loaded"]


class Loaded:
    """The modules of a project as the running interpreter has them."""

    def __init__(self, root: Path, sources: Iterable[SourceFile]) -> None:
        self._root = root
        self._sources = {name: s for s in sources if (name := module_of(s)[0]) is not None}
        self._seen: dict[tuple[str, str], bool] = {}

    def other_copy(
        self, symbols: Iterable[str], modules: Mapping[str, Any] | None = None
    ) -> str | None:
        """Why the loaded code of ``symbols`` is not the project's, or ``None``.

        A module that is not loaded, or that has no file, says nothing: the test may have run its
        code in another process.
        """
        running = sys.modules if modules is None else modules
        for name in dict.fromkeys(self._module(symbol) for symbol in symbols):
            file = getattr(running.get(name), "__file__", None) if name is not None else None
            if name is None or not isinstance(file, str):
                continue
            if (name, file) not in self._seen:
                self._seen[name, file] = self._same(self._sources[name], Path(file))
            if not self._seen[name, file]:
                return f"{file} is not the code of {self._sources[name].path}"
        return None

    def _module(self, symbol: str) -> str | None:
        """The module of the project that holds ``symbol``."""
        while symbol and symbol not in self._sources:
            symbol = symbol.rpartition(".")[0]
        return symbol or None

    def _same(self, source: SourceFile, file: Path) -> bool:
        try:
            if file.resolve() == (self._root / source.path).resolve():
                return True
            loaded = file.read_bytes()
        except (OSError, RuntimeError):
            return False
        if source.data is None or loaded == source.data:
            return source.data is not None
        try:  # comments and the ends of lines are no part of a revision either
            return ast.dump(ast.parse(loaded)) == ast.dump(ast.parse(source.data))
        except (SyntaxError, ValueError, RecursionError):
            return False
