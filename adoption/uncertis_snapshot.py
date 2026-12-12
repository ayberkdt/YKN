"""Stage the public Uncertis cubature pilot outside all Git checkouts.

Copies the local source tree, public case files and their explicit dependencies.
No hidden evaluation assets or pre-existing evidence are copied. This script
only stages files. Execute the selected tests separately in a trusted checkout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

SUITE = (
    "tests/test_measurement_directional_cubature.py",
    "tests/test_measurement_positive_cubature.py",
    "tests/test_aerospace_orbit_uncertainty.py",
    "science/ykn/test_orbital_reference.py",
    "science/ykn/test_sma_formal.py",
)
INPUTS = (
    "pyproject.toml",
    "LICENSE",
    "docs/references.md",
    "docs/equation-registry.md",
    "science/ykn/prepare.py",
    "science/ykn/pytest_claims.py",
    "science/ykn/contracts.json",
    "science/ykn/notes.json",
    "science/ykn/cases.json",
    "science/ykn/manifest.json",
    "docs/adr/ADR-0394-positive-gaussian-cubature-from-orthogonal-arrays-and-designs.md",
    "docs/adr/ADR-0395-directional-positive-cubature-for-orbit-uncertainty-propagation.md",
    "docs/research/formal-verification/proof-to-code-matrix.md",
    "docs/research/orbital-directional-cubature/README.md",
    "benchmarks/results/orbital_directional_cubature.json",
    "benchmarks/results/positive_cubature.json",
    "formal/lakefile.toml",
    "formal/lean-toolchain",
    "formal/StatsLabFormal/OrbitMeanMotion.lean",
    "formal/StatsLabFormal/SmaGradient.lean",
)


def stage(root: Path) -> Path:
    root = root.resolve(strict=True)
    dest = Path(tempfile.mkdtemp(prefix="ykn-uncertis-")).resolve()
    if any((p / ".git").exists() for p in [dest, *dest.parents]):
        raise ValueError("select a temporary directory outside a repository")
    files = [root / f for f in (*INPUTS, *SUITE)]
    files.extend((root / "src/uncertis").rglob("*.py"))
    digests = {}
    for file in sorted(files):
        if file.resolve(strict=True) != file or not file.is_file():
            raise ValueError(f"unexpected source path {file}")
        name = file.relative_to(root).as_posix()
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
        digests[name] = "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    manifest = {"base_commit": head, "origin": "local working files", "files": digests}
    (dest / "source-manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(stage(parser.parse_args().root))
