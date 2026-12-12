"""Shared platform checks for filesystem tests."""

import os
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def symlink_support(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Probe the test volume once. Unexpected I/O errors remain failures (V-108)."""
    if not hasattr(os, "symlink"):
        pytest.skip("V-108: os.symlink unavailable")
    root: Path = tmp_path_factory.mktemp("symlink-probe")
    target = root / "target"
    target.touch()
    try:
        (root / "link").symlink_to(target)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("V-108: Windows symlink privilege unavailable (1314)")
        raise
