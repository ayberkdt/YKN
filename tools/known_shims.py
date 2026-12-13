"""Regenerate src/ykn/resources/known_shims.json from the Git history of the M1 shim.

    python tools/known_shims.py [--check]

Every committed version of ``prototypes/scimeta_shim.py`` and
``src/ykn/citations/scimeta.py`` is listed with its normalised digest
(``ykn.citations.shim.shim_digest``) and its ``PROTOCOL_VERSION``, so that
``ykn doctor`` can tell a current copy, an outdated one and a locally modified
one apart (decisions/ADR-0002). ``--check`` exits 1 when the file is not what
this script would write; the working-tree shim must then be committed first.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ykn.citations.shim import protocol_version, shim_digest  # noqa: E402

OUT = ROOT / "src" / "ykn" / "resources" / "known_shims.json"
FILES = ("prototypes/scimeta_shim.py", "src/ykn/citations/scimeta.py")


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def versions() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for name in FILES:
        log = git("log", "--reverse", "--format=%h %ad", "--date=short", "--", name)
        for line in log.decode().split("\n"):
            if not line.strip():
                continue
            commit, day = line.split()
            try:
                data = git("show", f"{commit}:{name}")
            except subprocess.CalledProcessError:
                continue  # the commit deleted the file
            digest = shim_digest(data)
            if digest in seen:
                continue
            seen.add(digest)
            text = data.decode("utf-8")
            rows.append(
                {
                    "digest": digest,
                    "protocol_version": protocol_version(text),
                    "source": f"{name}@{commit}",
                    "date": day,
                }
            )
    return rows


def render() -> str:
    document = {
        "schema": "ykn-known-shims/1",
        "note": "Normalised digests of every committed M1 shim; regenerate with tools/known_shims.py.",
        "versions": versions(),
    }
    return json.dumps(document, indent=2) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if argv[1:] == ["--check"]:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != text:
            print(f"{OUT.relative_to(ROOT)} is out of date; run tools/known_shims.py")
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
