"""Where a module changes what it has made at its top (:mod:`ykn.catalog.changes`)."""

from __future__ import annotations

import ast
import textwrap

import pytest

from ykn.catalog.changes import changes


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("A = []\nfor k in range(3):\n    A.append(k * 2)", {"A": 3}),
        ("A = {}\nA['x'] = 1", {"A": 2}),
        ("A = {}\ndef f(x):\n    A[x] = 1", {"A": 3}),
        ("A = {}\ndef f(A):\n    A[0] = 1", {}),
        ("A = {}\ndef f():\n    A = {}\n    A[0] = 1", {}),
        ("A = {}\ndef f():\n    global A\n    A = {}\n    A[0] = 1", {"A": 5}),
        ("A = {}\ndef f():\n    A['x'].deep.update(y=1)", {"A": 3, ".deep": 3}),
        ("A = []\nfill(A)", {"A": 2}),
        ("A = []\nprint(A)", {}),
        ("A = []\ndef f():\n    print(A)\n    return len(A)", {}),
        ("A = []\nB = sorted(A)", {}),
        ("A = [1]\ndel A[0]", {"A": 2}),
        ("A = [1]\nA[0] += 2", {"A": 2}),
        ("A = [1]\n(A[0], b) = 2, 3", {"A": 2}),
        ("A = lambda B: B.append(1)", {}),
        ("class K:\n    table = {}\n    def m(self, k):\n        self.table[k] = 1", {".table": 4}),
        ("class K:\n    table = {}\n    def m(self, k):\n        self.last = k", {}),
    ],
)
def test_the_first_line_that_changes_a_value(source: str, found: dict[str, int]) -> None:
    """A name of a function's own is not the one of the module, and ``self`` is none of both."""
    assert changes(ast.parse(textwrap.dedent(source))) == found
