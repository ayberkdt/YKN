"""Shared platform checks for filesystem tests."""

import contextlib
import importlib
import os
import platform
import sys
from pathlib import Path
from typing import Any

import pytest

# A C extension cannot be loaded twice in one process, and pytester forgets the modules that an
# inner run was the first to import. The optional ones are loaded here, before any such run.
for _name in ("numpy", "scipy.stats"):
    with contextlib.suppress(ImportError):
        importlib.import_module(_name)


@pytest.fixture(autouse=True)
def _no_user_scan_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read or write the user's catalog scan cache; a test that needs one sets
    ``YKN_SCAN_CACHE`` to a temporary directory itself."""
    monkeypatch.setenv("YKN_SCAN_CACHE", "off")


@pytest.fixture(autouse=True)
def _no_bytecode(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test module that is rewritten within a second and keeps its size runs as it was: older
    versions of pytest find its bytecode by time and size."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")


@pytest.fixture
def child_finds_ykn(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Python that ``ykn test`` starts finds this source tree, also when ykn is not installed."""
    paths = [str(Path(__file__).parents[1] / "src"), os.environ.get("PYTHONPATH", "")]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, paths)))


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


# Read once: a test may change os.environ while its report is written.
_ON_GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"


def _escape(text: str, *, prop: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """On GitHub Actions, write each failure as an ``::error`` annotation.

    Annotations are readable from the public checks API without signing in,
    so a failing cell can be diagnosed from its run alone.
    """
    if not _ON_GITHUB or not report.failed:
        return
    path, line, _ = report.location
    message = report.longreprtext.strip().splitlines()[-12:]
    sys.__stdout__.write(
        f"::error file={_escape(path, prop=True)},line={(line or 0) + 1},"
        f"title={_escape(report.nodeid, prop=True)[:200]}::"
        f"{_escape(chr(10).join(message))[:3000]}\n"
    )


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int) -> None:
    """On GitHub Actions, say why a run failed when no test report did.

    Collection errors, session hooks and plugins can fail a run without a
    failing test; this writes the exit status, the interpreter and the
    outcome counts, and one annotation per collection or session error.
    """
    if not _ON_GITHUB or exitstatus == 0:
        return
    stats = terminalreporter.stats
    counts = ", ".join(f"{key}={len(value)}" for key, value in sorted(stats.items()) if key)
    sys.__stdout__.write(
        f"::error title=pytest exit {exitstatus}::"
        f"{_escape(sys.version)} {platform.platform()}; {_escape(counts)}\n"
    )
    for report in [*stats.get("failed", []), *stats.get("error", [])]:
        text = getattr(report, "longreprtext", "") or str(getattr(report, "longrepr", ""))
        name = getattr(report, "nodeid", "") or "session"
        lines = text.strip().splitlines()[-15:]
        sys.__stdout__.write(
            f"::error title={_escape(name, prop=True)[:200]}::"
            f"{_escape(chr(10).join(lines))[:3000]}\n"
        )
    for warning in stats.get("warnings", [])[-5:]:
        sys.__stdout__.write(
            f"::warning title=pytest warning::{_escape(str(warning.message))[:1000]}\n"
        )
    sys.__stdout__.flush()
