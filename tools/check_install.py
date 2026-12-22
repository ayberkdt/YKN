"""After python -m build, check the wheel and sdist in separate clean environments."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"

# Run in isolated mode under the installed interpreter, outside the checkout.
PROBE = """
import importlib.metadata as md
import importlib.resources as res
import sys
from pathlib import Path

import ykn

prefix = Path(sys.prefix).resolve()
location = Path(ykn.__file__).resolve()
assert location.is_relative_to(prefix), (location, prefix)
assert ykn.__version__ == md.version("ykn"), ykn.__version__
meta = md.metadata("ykn")
assert meta["License-Expression"] == "BSD-3-Clause", meta["License-Expression"]
assert meta["Requires-Python"] == ">=3.11", meta["Requires-Python"]
assert res.files("ykn").joinpath("py.typed").is_file()
licenses = [f for f in md.files("ykn") if "licenses" in f.parts]
assert any(f.name == "LICENSE" for f in licenses), licenses
print(location.parent.parent)
"""


def check_files(archive: Path) -> None:
    """Refuse compiled files: they hold paths of the build machine and fit one interpreter."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as wheel:
            names = wheel.namelist()
    else:
        with tarfile.open(archive) as sdist:
            names = sdist.getnames()
    compiled = [name for name in names if "__pycache__" in name or name.endswith((".pyc", ".so"))]
    if compiled:
        raise RuntimeError(f"{archive.name} ships {len(compiled)} compiled files: {compiled[0]}")


def check_install(archive: Path, directory: Path) -> bytes:
    print(f"Checking {archive.name}", flush=True)
    check_files(archive)
    directory.mkdir()
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    # the rebuild compared with the shipped catalog is a fresh scan, not a cache read
    env["YKN_SCAN_CACHE"] = "off"

    def run(*args: str | Path, cwd: Path = directory, capture: bool = False) -> str:
        result = subprocess.run(
            args,
            cwd=cwd,
            env=env,
            check=True,
            text=True,
            stdout=subprocess.PIPE if capture else None,
        )
        return result.stdout.strip() if capture else ""

    run(sys.executable, "-I", "-m", "venv", "clean")
    scripts = directory / "clean" / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    cli = scripts / ("ykn.exe" if os.name == "nt" else "ykn")
    run(python, "-I", "-m", "pip", "install", "--disable-pip-version-check", str(archive))
    run(python, "-I", "-m", "pip", "check")
    site = Path(run(python, "-I", "-c", PROBE, capture=True))
    run(cli, "--version")
    run(python, "-I", "-m", "ykn", "--version")
    run(cli, "workflow", "list")
    path = directory / "catalog.json"
    run(cli, "catalog", "build", "--root", "ykn", "--output", path, cwd=site)
    run(cli, "catalog", "check", "--catalog", path, cwd=site)
    data = path.read_bytes()
    catalog = json.loads(data)
    if catalog["diagnostics"] or not catalog["symbols"]:
        raise RuntimeError(f"empty or invalid catalog for {archive.name}")
    shipped = Path(site) / "ykn" / "resources" / "catalog.json"
    if not shipped.is_file():
        raise RuntimeError(f"{archive.name} ships no ykn/resources/catalog.json (ADR-0003)")
    if json.loads(shipped.read_bytes())["digest"] != catalog["digest"]:
        raise RuntimeError(f"{archive.name}: shipped catalog differs from the installed code")
    return data


def main() -> None:
    (wheel,) = DIST.glob("ykn-*.whl")
    (sdist,) = DIST.glob("ykn-*.tar.gz")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if root.is_relative_to(ROOT):
            raise RuntimeError("choose a temporary directory outside the checkout")
        first = check_install(wheel, root / "wheel")
        second = check_install(sdist, root / "sdist")
        if first != second:
            raise RuntimeError("installed catalogs differ")
        print(f"Identical installed catalogs ({len(first)} bytes)")


if __name__ == "__main__":
    main()
