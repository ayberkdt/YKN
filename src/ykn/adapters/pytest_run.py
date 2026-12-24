"""Run the tests of a project that are marked with a claim, and record them (ADR-0043).

``ykn test`` is this and an audit. The tests run in their own process, with the interpreter that
runs ykn, from the root of the project. Its source roots are first on ``PYTHONPATH``: a record is
about the source of the project, so an installed copy of it must not be what the tests import.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from importlib.util import find_spec
from pathlib import Path
from typing import Final, TextIO

__all__ = ["FAILED", "NONE_FOUND", "PASSED", "has_pytest", "run_marked"]

#: The exit codes of pytest that say something about the tests; the others are mistakes.
PASSED: Final = 0
FAILED: Final = 1
NONE_FOUND: Final = 5
_PLUGIN: Final = "ykn.evidence.pytest_plugin"
_PATHS: Final = "PYTHONPATH"


def has_pytest() -> bool:
    return find_spec("pytest") is not None


def run_marked(
    root: Path,
    config: Path,
    roots: Sequence[str],
    marker: str,
    arguments: Sequence[str] = (),
    *,
    stdout: TextIO | None = None,
) -> int:
    """Run the tests under ``root`` that carry ``marker``; the exit code of pytest.

    ``config`` is the file with ``[tool.ykn]`` and ``roots`` are the directories that the modules
    of the project are imported from. ``arguments`` go to pytest as they are.
    """
    paths = [str((root / name).resolve()) for name in roots]
    paths += [str(Path(p).resolve()) for p in os.environ.get(_PATHS, "").split(os.pathsep) if p]
    command = [sys.executable, "-m", "pytest", "-q", "-m", marker, "-p", _PLUGIN]
    command += ["--ykn-evidence", "--ykn-quiet", f"--ykn-config={config.resolve()}", *arguments]
    return subprocess.run(
        command,
        cwd=root,
        env={**os.environ, _PATHS: os.pathsep.join(paths)},
        stdout=stdout,
        check=False,
    ).returncode
