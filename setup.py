"""Build hook for ADR-0003: the wheel carries the catalog of the code it ships.

The catalog is built from the copied sources in ``build_lib`` with the
package's own ``ykn catalog build`` (a subprocess, so the build environment's
interpreter state is untouched) and written to ``ykn/resources/catalog.json``.
An editable install copies nothing and gets no catalog. Everything else about
the package is in ``pyproject.toml``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildWithCatalog(build_py):  # type: ignore[misc]
    def run(self) -> None:
        super().run()
        if getattr(self, "editable_mode", False):
            return
        lib = Path(self.build_lib).resolve()
        target = lib / "ykn" / "resources" / "catalog.json"
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        env["PYTHONPATH"] = str(lib)
        # bytecode written beside the copied sources would go into the wheel, with the paths
        # of this machine and for this interpreter alone
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        # the shipped catalog comes from a fresh scan, never from this machine's scan cache
        env["YKN_SCAN_CACHE"] = "off"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ykn",
                "catalog",
                "build",
                "--root",
                "ykn",
                "--output",
                str(target),
            ],
            cwd=lib,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )


setup(cmdclass={"build_py": BuildWithCatalog})
