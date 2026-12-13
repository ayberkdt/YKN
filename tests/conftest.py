"""Shared platform checks for filesystem tests."""

import os
import sys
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


def _escape(text: str, *, prop: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """On GitHub Actions, write each failure as an ``::error`` annotation.

    Annotations are readable from the public checks API without signing in,
    so a failing cell can be diagnosed from its run alone.
    """
    if os.environ.get("GITHUB_ACTIONS") != "true" or not report.failed:
        return
    path, line, _ = report.location
    message = report.longreprtext.strip().splitlines()[-12:]
    sys.__stdout__.write(
        f"::error file={_escape(path, prop=True)},line={(line or 0) + 1},"
        f"title={_escape(report.nodeid, prop=True)[:200]}::"
        f"{_escape(chr(10).join(message))[:3000]}\n"
    )
