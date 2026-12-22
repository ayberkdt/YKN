"""Structural check of the repository's CITATION.cff (provenance/08_interop.md).

The interop document asks for the CFF file to be checked with the existing
validator. ``cffconvert --validate`` 2.0.0 accepted it on 23 December 2026
(VERIFICATION V-144); it is no dependency, so this test checks only the CFF
1.2.0 required keys and simple value forms by line scan (no YAML library).
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ("cff-version", "message", "title", "authors")


def _top_level() -> dict[str, str]:
    keys: dict[str, str] = {}
    for line in (ROOT / "CITATION.cff").read_text("utf-8").splitlines():
        match = re.match(r"^([a-z][a-z-]*):\s*(.*)$", line)
        if match:
            assert match.group(1) not in keys, f"duplicate key {match.group(1)}"
            keys[match.group(1)] = match.group(2).strip().strip('"')
    return keys


def test_required_keys_and_forms() -> None:
    keys = _top_level()
    for name in REQUIRED:
        assert name in keys, name
    assert keys["cff-version"] == "1.2.0"
    assert keys["message"]
    # a release date belongs to a release, and there is none yet
    assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|", keys.get("date-released", ""))
    assert ("date-released" in keys) == (".dev" not in keys["version"])
    text = (ROOT / "CITATION.cff").read_text("utf-8")
    assert re.search(r"^authors:\n  - (name|family-names): \S", text, re.MULTILINE)


def test_it_cites_the_package_that_is_there() -> None:
    keys = _top_level()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    assert keys["license"] == project["license"]
    assert keys["version"] == project["version"]
