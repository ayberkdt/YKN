"""``tools/sources.py``: the archive of cited sources never claims a match it did not check."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
PDF = b"%PDF-1.7 a paper"


@pytest.fixture
def tool(tmp_path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("ykn_sources_tool", REPO / "tools/sources.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = tmp_path  # type: ignore[attr-defined]
    return module


def _entry(key: str, **fields: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "key": key,
        "file": f"pdf/{key}.pdf",
        "title": key,
        "authors": "A. Author",
        "url": f"https://example.org/{key}.pdf",
        "id": key,
        "used_in": "ADR-0000",
        "read": "section 1",
        "bytes": len(PDF),
        "sha256": hashlib.sha256(PDF).hexdigest(),
    }
    entry.update(fields)
    return entry


def _manifest(root: Path, *entries: dict[str, Any]) -> None:
    body = {"schema": "ykn-sources/1", "note": "n", "sources": list(entries)}
    (root / "manifest.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")


def _keep(root: Path, name: str, data: bytes = PDF) -> None:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(data)


def test_verify_counts_only_archived_sources(
    tool: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _manifest(tmp_path, _entry("kept"), _entry("seen", sha256=None, bytes=None))
    _keep(tmp_path, "pdf/kept.pdf")
    assert tool.main(["verify"]) == 0
    out = capsys.readouterr().out
    assert "ONLINE   seen: read online, no archived copy" in out
    assert "1/1 archived sources present and matching; 1 read online, not archived" in out


def test_verify_reports_a_missing_and_a_changed_file(
    tool: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _manifest(tmp_path, _entry("gone"), _entry("edited"), _entry("orphan", url=None))
    _keep(tmp_path, "pdf/edited.pdf", b"%PDF-1.7 another paper")
    assert tool.main(["verify"]) == 1
    out = capsys.readouterr().out
    assert "MISSING  gone" in out
    assert "DIFFERS  edited" in out
    assert "MISSING  orphan (no URL recorded)" in out
    assert "0/3 archived sources" in out


@pytest.mark.parametrize(
    "name",
    ["../x.pdf", "pdf/../x.pdf", "pdf/.hidden.pdf", "pdf/a/b.pdf", "text/x.exe", "x.pdf", 7, None],
)
def test_a_file_outside_the_archive_is_refused(
    tool: ModuleType, tmp_path: Path, name: object, capsys: pytest.CaptureFixture[str]
) -> None:
    _manifest(tmp_path, _entry("bad", file=name))
    assert tool.main(["verify"]) == 1
    assert "REFUSED  bad" in capsys.readouterr().out


def test_fetch_keeps_only_what_matches_the_digest(
    tool: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manifest(tmp_path, _entry("same"), _entry("other"), _entry("seen", sha256=None, bytes=None))
    served = {"same": PDF, "other": b"%PDF-1.7 a later edition"}
    asked: list[str] = []

    def download(url: str) -> bytes:
        key = url.rsplit("/", 1)[1].removesuffix(".pdf")
        asked.append(key)
        return served[key]

    monkeypatch.setattr(tool, "_download", download)
    assert tool.main(["fetch"]) == 1
    assert asked == ["same", "other"]  # a source without a digest is not fetched
    assert (tmp_path / "pdf/same.pdf").read_bytes() == PDF
    assert not (tmp_path / "pdf/other.pdf").exists()


def test_pin_records_what_the_url_serves_and_never_changes_a_digest(
    tool: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manifest(
        tmp_path,
        _entry("fixed"),
        _entry("yeni-kaynak", title="Çözüm", sha256=None, bytes=None),
        _entry("login", sha256=None, bytes=None),
        _entry("plain", url="http://example.org/plain.pdf", sha256=None, bytes=None),
    )
    page = b"<html>please sign in</html>"
    monkeypatch.setattr(tool, "_download", lambda url: page if "login" in url else PDF + b" v2")
    assert tool.main(["pin"]) == 1  # the page and the http address were refused
    rows = {
        e["key"]: e
        for e in json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["sources"]
    }
    assert rows["yeni-kaynak"]["sha256"] == hashlib.sha256(PDF + b" v2").hexdigest()
    assert rows["yeni-kaynak"]["bytes"] == len(PDF) + 3
    assert rows["yeni-kaynak"]["title"] == "Çözüm"
    assert rows["login"]["sha256"] is None
    assert rows["plain"]["sha256"] is None
    assert rows["fixed"]["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert tool.main(["pin", "fixed"]) == 0  # asked by name, still kept
    assert tool.main(["pin", "nobody"]) == 2


@pytest.mark.parametrize("argv", [[], ["verify", "x"], ["fetch", "x"], ["prune"]])
def test_usage_errors(tool: ModuleType, argv: list[str]) -> None:
    assert tool.main(argv) == 2


def test_the_repository_manifest_is_well_formed(tool: ModuleType) -> None:
    text = (REPO / "sources/manifest.json").read_text(encoding="utf-8")
    manifest = json.loads(text)
    assert text == json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"  # what pin writes
    keys = [entry["key"] for entry in manifest["sources"]]
    files = [entry["file"] for entry in manifest["sources"]]
    assert len(set(keys)) == len(keys)
    assert len(set(files)) == len(files)
    for entry in manifest["sources"]:
        assert set(entry) == set(_entry("x"))
        assert tool._place(entry["file"]) is not None
        assert entry["url"] is None or entry["url"].startswith("https://")
        assert entry["read"]
        assert entry["used_in"]
        assert (entry["sha256"] is None) == (entry["bytes"] is None)
