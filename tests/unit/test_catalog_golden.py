"""Pinned catalog digest for a fixed source tree (ROADMAP P2.3, cross-OS evidence).

CI runs this file on Linux, Windows and macOS. The expected digest below is a
constant, so a pass in all three cells is the evidence that the same tree gives
the same digest on three operating systems; the test does not simulate another
platform. If the catalog format or the builder rules change on purpose
(``GENERATOR``, schema versions), update the constant and say so in the change.

The tree is written with explicit ``\\n`` bytes, and a second copy is written
with ``\\r\\n``: the digest must not depend on the checkout's line-end settings
(``core.autocrlf``) either.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import build_catalog, catalog_bytes, collect_inputs

GOLDEN_DIGEST = "sha256:b5374c02d88fc829b65b2bd8701deb10d83a0d19b5266cf4f1036f1d30ab3494"

PYPROJECT = '[tool.ykn]\nroots = ["src"]\n'
FILES = {
    "src/golden/__init__.py": "from .core import scale\n__all__ = ['scale']\n",
    "src/golden/core.py": (
        "def scale(x, factor):\n"
        '    """Multiply ``x`` by ``factor``."""\n'
        "    return x * factor\n"
        "\n"
        "\n"
        "def _private(x):\n"
        "    return x\n"
    ),
    "src/golden/unicode.py": "def caf\u00e9(x):\n    return x\n",
}


def _write_tree(root: Path, newline: str) -> Path:
    def put(rel: str, text: str) -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.replace("\n", newline).encode("utf-8"))

    put("pyproject.toml", PYPROJECT)
    for rel, text in FILES.items():
        put(rel, text)
    return root / "pyproject.toml"


def _digest(root: Path, newline: str) -> str:
    config = load_config(_write_tree(root, newline))
    inputs = collect_inputs(config)
    assert inputs.io_failed is False
    result = build_catalog(
        inputs.sources,
        settings=inputs.settings,
        sidecars=inputs.sidecars,
        references=inputs.references,
        reference_digests=inputs.reference_digests,
        diagnostics=inputs.diagnostics,
    )
    assert result.catalog is not None, result.conflicts
    assert catalog_bytes(result.catalog)  # serialisable
    digest = result.catalog["digest"]
    assert isinstance(digest, str)
    return digest


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_the_catalog_digest_of_a_fixed_tree_is_pinned(tmp_path: Path, newline: str) -> None:
    assert _digest(tmp_path, newline) == GOLDEN_DIGEST
