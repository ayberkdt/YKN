"""The per-file scan cache of incremental catalog builds (``ykn.catalog.cache``)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from ykn.catalog.build import SourceFile, build_catalog
from ykn.catalog.cache import (
    PRUNE_AFTER_SECONDS,
    FileScanCache,
    default_directory,
    scan_key,
    scanner_digest,
)
from ykn.cli import ExitCode, main

MODULE = b"""from ykn import scientific_method


@scientific_method(
    "pkg.arith.double",
    operation="arith.double",
    summary="twice x",
    inputs=[{"name": "x", "semantic": "number", "shape": [], "unit": None}],
    outputs=[{"name": "y", "semantic": "number", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[],
)
def double(x):
    return 2 * x


def helper(y):
    return y
"""
SETTINGS = {"roots": ["src"], "decorator_modules": ["scimeta"], "sidecars": [], "references": []}


def _sources(data: bytes = MODULE) -> list[SourceFile]:
    return [SourceFile("src/pkg/arith.py", "src", data, len(data))]


def test_a_cached_build_is_the_same_catalog(tmp_path: Path) -> None:
    plain = build_catalog(_sources(), settings=SETTINGS).catalog
    cache = FileScanCache(tmp_path)
    cold = build_catalog(_sources(), settings=SETTINGS, cache=cache).catalog
    assert (cache.hits, cache.misses) == (0, 1)
    warm = build_catalog(_sources(), settings=SETTINGS, cache=cache).catalog
    assert (cache.hits, cache.misses) == (1, 1)
    assert plain is not None
    assert cold == plain
    assert warm == plain


def test_a_changed_file_or_scanner_is_scanned_again(tmp_path: Path) -> None:
    cache = FileScanCache(tmp_path)
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    changed = MODULE.replace(b"return 2 * x", b"return x + x")
    catalog = build_catalog(_sources(changed), settings=SETTINGS, cache=cache).catalog
    assert cache.misses == 2
    assert catalog == build_catalog(_sources(changed), settings=SETTINGS).catalog
    scanner = scanner_digest()
    assert scan_key(scanner, ["scimeta"], "a.py", "sha256:x") != scan_key(
        "0" * 64, ["scimeta"], "a.py", "sha256:x"
    )
    assert scan_key(scanner, ["scimeta"], "a.py", "sha256:x") != scan_key(
        scanner, ["other"], "a.py", "sha256:x"
    )


def test_another_python_does_not_reuse_a_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ast.parse accepts different syntax on different Pythons (found in review: a 3.14 scan
    # was reused on 3.12, where the file does not parse)
    cache = FileScanCache(tmp_path)
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    monkeypatch.setattr("ykn.catalog.cache.interpreter", lambda: "cpython-9.99")
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    assert (cache.hits, cache.misses) == (0, 2)


def test_old_entries_are_pruned_at_most_once_a_day(tmp_path: Path) -> None:
    cache = FileScanCache(tmp_path)
    old = time.time() - PRUNE_AFTER_SECONDS - 60
    first, second = "ab" + "0" * 62, "cd" + "1" * 62
    ours = [tmp_path / "ab" / f"{first}.json", tmp_path / "cd" / f"{second}.json"]
    stray = tmp_path / "ab" / "tmpx1y2.tmp"
    # found in review: a directory chosen with YKN_SCAN_CACHE may hold other files
    others = [
        tmp_path / "ab" / "settings.json",  # not a key
        tmp_path / "ab" / f"{second}.json",  # a key in the wrong shard
        tmp_path / "db" / "package.json",  # not a hex shard
        tmp_path / "ab" / "notes.txt",
    ]
    for file in [*ours, stray, *others]:
        file.parent.mkdir(exist_ok=True)
        file.write_text("{}", encoding="utf-8")
    for file in (ours[0], stray, *others):
        os.utime(file, (old, old))
    assert cache.prune() == 2  # the old entry and the stray temporary file
    assert all(f.exists() for f in [ours[1], *others])
    assert not ours[0].exists()
    assert not stray.exists()
    os.utime(ours[1], (old, old))
    assert cache.prune() == 0  # pruned less than a day ago
    assert cache.prune(now=time.time() + 2 * 24 * 3600) == 1
    assert all(f.exists() for f in others)
    assert FileScanCache(tmp_path / "absent").prune() == 0


def test_an_entry_that_builds_keep_reading_is_not_pruned(tmp_path: Path) -> None:
    # an entry written once and read by every build since would expire 30 days after its
    # write, costing a scan of an unchanged file; a hit marks it as used
    cache = FileScanCache(tmp_path)
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    (entry,) = tmp_path.rglob("*.json")
    old = time.time() - PRUNE_AFTER_SECONDS - 60
    os.utime(entry, (old, old))
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    assert cache.hits == 1
    assert cache.prune() == 0
    assert entry.exists()
    cache.put_doc("ef" + "2" * 62, {"x": 1})
    (doc,) = (tmp_path / "ef").glob("*.json")
    os.utime(doc, (old, old))
    assert cache.get_doc("ef" + "2" * 62) == {"x": 1}
    assert cache.prune(now=time.time() + 2 * 24 * 3600, max_age=PRUNE_AFTER_SECONDS) == 0
    assert doc.exists()


def test_a_damaged_entry_is_ignored_not_trusted(tmp_path: Path) -> None:
    cache = FileScanCache(tmp_path)
    plain = build_catalog(_sources(), settings=SETTINGS).catalog
    build_catalog(_sources(), settings=SETTINGS, cache=cache)
    (entry,) = tmp_path.rglob("*.json")
    entry.write_text("{not json", "utf-8")
    assert build_catalog(_sources(), settings=SETTINGS, cache=cache).catalog == plain
    document = {"format": "ykn-scan-cache/1", "path": "src/pkg/arith.py", "records": "x"}
    entry.write_text(json.dumps(document), "utf-8")
    assert build_catalog(_sources(), settings=SETTINGS, cache=cache).catalog == plain
    assert cache.hits == 0


def test_the_cache_lives_outside_the_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("YKN_SCAN_CACHE", "off")
    assert default_directory() is None
    monkeypatch.delenv("YKN_SCAN_CACHE")
    monkeypatch.setenv("LOCALAPPDATA", "C:/Users/u/AppData/Local")
    monkeypatch.setenv("XDG_CACHE_HOME", "/home/u/.cache")
    found = default_directory()
    assert found is not None
    assert found.parts[-2:] == ("ykn", "scan-cache")


def test_catalog_build_reports_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "proj" / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "proj" / "src" / "pkg" / "arith.py").write_bytes(MODULE)
    (tmp_path / "proj" / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', "utf-8")
    monkeypatch.chdir(tmp_path / "proj")
    monkeypatch.setenv("YKN_SCAN_CACHE", str(tmp_path / "cache"))
    assert main(["catalog", "build", "--json"]) == ExitCode.OK
    first = json.loads(capsys.readouterr().out)
    assert main(["catalog", "build", "--json"]) == ExitCode.OK
    second = json.loads(capsys.readouterr().out)
    assert (first["scan_cache"]["reused"], first["scan_cache"]["scanned"]) == (0, 1)
    assert (second["scan_cache"]["reused"], second["scan_cache"]["scanned"]) == (1, 0)
    assert second["scan_cache"]["directory"] == (tmp_path / "cache").as_posix()
    assert not list((tmp_path / "proj").rglob("*scan-cache*"))


def test_a_large_tree_says_that_the_rebuild_check_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    package = tmp_path / "proj" / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "arith.py").write_bytes(MODULE)
    (tmp_path / "proj" / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', "utf-8")
    monkeypatch.chdir(tmp_path / "proj")
    assert main(["catalog", "build"]) == ExitCode.OK
    capsys.readouterr()
    assert main(["method", "search", "double"]) == ExitCode.OK
    assert "checking the catalog" not in capsys.readouterr().err  # small: nothing to announce
    for number in range(200):
        (package / f"m{number}.py").write_text("def f(x):\n    return x\n", "utf-8")
    assert main(["catalog", "build"]) == ExitCode.OK
    capsys.readouterr()
    assert main(["method", "search", "double"]) == ExitCode.OK
    assert "checking the catalog against 201 source file(s)" in capsys.readouterr().err
