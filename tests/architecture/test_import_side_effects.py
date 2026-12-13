"""Importing ykn has no side effects (SSS-PKG-004, ROADMAP P0.3).

The package and every submodule (except ``__main__``) are imported in a fresh
interpreter in isolated mode (``-I -B``: no user site, no bytecode writes). An
audit hook (PEP 578) installed before the import records and refuses every
socket operation, every file opened for writing, file-system mutations and
process creation. The run also checks that no heavy dependency is loaded, no
logging handler is configured and no thread is started.

The same harness runs once against a deliberately misbehaving package to show
that the guard really catches each kind of side effect.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

HARNESS = r"""
import json, os, sys

src, package = sys.argv[1], sys.argv[2]
sys.path.insert(0, src)
HEAVY = {"numpy", "scipy", "requests", "urllib3", "pandas", "jsonschema", "pytest"}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
BLOCKED_PREFIXES = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn",
                    "os.fork", "os.system", "urllib.", "http.", "ftplib.", "smtplib.",
                    "shutil.", "tempfile.", "sqlite3.connect", "ctypes.dlopen",
                    "ctypes.call_function")
MUTATIONS = {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.symlink", "os.link",
             "os.truncate", "os.chmod", "os.chown", "os.utime", "os.chdir", "os.putenv",
             "os.unsetenv", "os.kill", "os.startfile", "sys.setprofile", "sys.settrace"}
found = []
active = [True]

def hook(event, args):
    if not active[0]:
        return
    problem = None
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        if isinstance(mode, str) and any(c in mode for c in "wax+"):
            problem = f"open for writing: {path!r} mode {mode!r}"
        elif isinstance(flags, int) and flags & WRITE_FLAGS:
            problem = f"open for writing: {path!r} flags {flags:#x}"
    elif event.startswith(BLOCKED_PREFIXES) or event in MUTATIONS:
        problem = f"{event} {args!r}"[:200]
    if problem is not None:
        found.append(problem)
        raise PermissionError("side effect during import: " + problem)

before = set(sys.modules)
sys.addaudithook(hook)
errors = []
try:
    __import__(package)
except BaseException as exc:
    errors.append(f"import {package}: {type(exc).__name__}: {exc}")
if not errors:
    import pkgutil
    pkg = sys.modules[package]
    for info in pkgutil.walk_packages(pkg.__path__, package + "."):
        if info.name.rsplit(".", 1)[-1] == "__main__":
            continue
        try:
            __import__(info.name)
        except BaseException as exc:
            errors.append(f"import {info.name}: {type(exc).__name__}: {exc}")
active[0] = False
loaded = sorted({m.split(".")[0] for m in set(sys.modules) - before})
heavy = sorted(set(loaded) & HEAVY)
handlers = []
if "logging" in sys.modules:
    import logging
    handlers = [repr(h) for h in logging.getLogger().handlers]
threads = 1
if "threading" in sys.modules:
    import threading
    threads = threading.active_count()
print(json.dumps({"side_effects": found, "errors": errors, "heavy": heavy,
                  "handlers": handlers, "threads": threads,
                  "modules": sorted(m for m in sys.modules if m.split(".")[0] == package)}))
"""


def run_harness(src: Path, package: str) -> dict[str, object]:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", HARNESS, str(src), package],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    report: dict[str, object] = json.loads(result.stdout.strip().splitlines()[-1])
    return report


def test_importing_ykn_has_no_side_effects() -> None:
    report = run_harness(ROOT / "src", "ykn")
    assert report["errors"] == []
    assert report["side_effects"] == []
    assert report["heavy"] == []
    assert report["handlers"] == []
    assert report["threads"] == 1
    modules = report["modules"]
    assert isinstance(modules, list)
    # Every submodule was really imported, not just the root package.
    assert {"ykn", "ykn.cli", "ykn._core.canonical", "ykn._core.errors"} <= set(modules)
    assert "ykn.__main__" not in modules


BAD_MODULES = {
    "writes": "open(__file__ + '.out', 'w')\n",
    "appends_via_os": "import os\nos.open(__file__ + '.out', os.O_WRONLY | os.O_CREAT)\n",
    "connects": "import socket\nsocket.socket()\n",
    "resolves": "import socket\nsocket.getaddrinfo('localhost', 80)\n",
    "makes_dir": "import os\nos.mkdir(__file__ + '.d')\n",
    "spawns": "import subprocess\nsubprocess.run(['true'])\n",
    "sqlite": "import sqlite3\nsqlite3.connect(__file__ + '.out')\n",
    "ctypes_mkdir": (
        "import ctypes, os\n"
        "if os.name == 'nt':\n"
        "    ctypes.windll.kernel32.CreateDirectoryW(__file__ + '.d', None)\n"
        "else:\n"
        "    ctypes.CDLL(None).mkdir((__file__ + '.d').encode(), 0o755)\n"
    ),
    "swallows": "try:\n    open(__file__ + '.out', 'a')\nexcept OSError:\n    pass\n",
}


@pytest.mark.parametrize("name", sorted(BAD_MODULES))
def test_harness_catches_each_side_effect(tmp_path: Path, name: str) -> None:
    pkg = tmp_path / "badpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / f"{name}.py").write_text(BAD_MODULES[name], encoding="utf-8")
    report = run_harness(tmp_path, "badpkg")
    assert report["side_effects"], report
    assert not list(pkg.glob("*.out"))
    assert not list(pkg.glob("*.d"))
    assert not list(pkg.glob("*.out.*"))
