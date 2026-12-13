"""Optional interop check: run ``ykn export`` and read the result with external tools.

Builds a tiny project in a temporary directory (one method citing one reference),
runs ``python -m ykn export`` on it, then

* validates ``ro-crate-metadata.json`` with ``rocrate-validator`` (command line), and
* parses ``prov.jsonld`` with the ``prov`` package. ykn writes PROV-O as JSON-LD,
  not PROV-JSON, so the document goes through the package's RDF reader
  (``rdf_format="json-ld"``, needs the ``prov[rdf]`` extra).

Exit code 0 only if both succeed; every failure prints the reason and exits 1.
No network is used by this script itself. It is not part of the unit tests:
it needs packages that are not dependencies of ykn (see the ``interop`` job in
``.github/workflows/ci.yml``).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PYPROJECT = (
    '[project]\nname = "demo"\nversion = "1.2"\nlicense = "BSD-3-Clause"\n'
    '[tool.ykn]\nroots = ["src"]\nreferences = ["refs.json"]\n'
)
METHOD = """from ykn import scientific_method, source


@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="doubles a number",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[{"id": "A.finite", "kind": "analytic", "description": "x is finite",
                 "checker": None}],
    capabilities={"deterministic": True, "pure": True},
    limitations=[],
    required_claims=[],
)
@source("REF-A", where="eq. 1")
def double(x):
    return 2 * x
"""
REFERENCE = {
    "schema_version": "1.0",
    "reference_id": "REF-A",
    "kind": "article",
    "title": "A reference",
    "authors": ["Ada Lovelace"],
    "year": 2016,
    "edition": None,
    "identifiers": {"doi": "10.1234/abc_def"},
    "license": None,
    "bibliographic_check": {"status": "unchecked", "checked_at": None, "source": None},
}


def make_project(root: Path) -> None:
    (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    package = root / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "arith.py").write_text(METHOD, encoding="utf-8")
    (root / "refs.json").write_text(json.dumps([REFERENCE]), encoding="utf-8")


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    print(f"$ {' '.join(command)}  -> exit {result.returncode}")
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    return result


def check_rocrate(crate_dir: Path) -> str | None:
    executable = shutil.which("rocrate-validator")
    if executable is None:
        return "rocrate-validator is not installed"
    result = run([executable, "validate", str(crate_dir)], crate_dir)
    if result.returncode != 0:
        return f"rocrate-validator exited {result.returncode}"
    return None


def check_prov(path: Path) -> str | None:
    try:
        from prov.model import ProvDocument
    except ImportError as error:
        return f"prov package is not installed: {error}"
    try:
        document = ProvDocument.deserialize(
            content=path.read_text(encoding="utf-8"), format="rdf", rdf_format="json-ld"
        )
    except Exception as error:
        return f"prov could not parse {path.name}: {type(error).__name__}: {error}"
    records = len(document.get_records())
    print(f"prov parsed {path.name}: {records} records")
    return None if records > 0 else f"prov parsed {path.name} but found no records"


def main() -> int:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        make_project(root)
        out = root / "package"
        exported = run(
            [
                sys.executable,
                "-m",
                "ykn",
                "export",
                "--output",
                str(out),
                "--generated-at",
                "2026-12-11T00:00:00Z",
                "--all-references",
            ],
            root,
        )
        if exported.returncode != 0:
            print("FAIL: ykn export failed", file=sys.stderr)
            return 1
        failures = [
            message
            for message in (check_rocrate(out), check_prov(out / "prov.jsonld"))
            if message is not None
        ]
    for message in failures:
        print(f"FAIL: {message}", file=sys.stderr)
    if failures:
        return 1
    print("interop check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
