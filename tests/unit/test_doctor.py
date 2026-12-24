"""ykn init, ykn doctor and the vendored-shim classification (ADR-0002)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ykn.citations import shim
from ykn.cli import main

SHIPPED = shim.SHIM.read_bytes()


def test_the_shipped_shim_is_the_newest_known_version() -> None:
    known = shim.known_versions()
    assert known, "src/ykn/resources/known_shims.json is missing; run tools/known_shims.py"
    assert known[-1]["digest"] == shim.shim_digest(SHIPPED), "run tools/known_shims.py"


def test_line_endings_and_trailing_spaces_do_not_change_the_digest() -> None:
    crlf = SHIPPED.replace(b"\r\n", b"\n").replace(b"\n", b"  \r\n")
    assert shim.classify_copy("c.py", crlf).status == "current"


@pytest.mark.parametrize(
    ("change", "status"),
    [
        (lambda t: t, "current"),
        (lambda t: t.replace('"""Metadata-only', '"""Edited. Metadata-only', 1), "modified"),
        (
            lambda t: t.replace('PROTOCOL_VERSION = "1"', 'PROTOCOL_VERSION = "1.1"', 1),
            "unknown_protocol",
        ),
        (lambda t: t.replace('PROTOCOL_VERSION = "1"', "", 1), "unknown_protocol"),
    ],
)
def test_copies_are_classified(change: object, status: str) -> None:
    text = SHIPPED.decode("utf-8")
    assert 'PROTOCOL_VERSION = "1"' in text
    assert shim.classify_copy("c.py", change(text).encode()).status == status  # type: ignore[operator]


def test_an_earlier_published_version_is_outdated(monkeypatch: pytest.MonkeyPatch) -> None:
    older = SHIPPED.replace(b"Metadata-only", b"Metadata only", 1)
    row = {"digest": shim.shim_digest(older), "protocol_version": "1", "source": "x@abc"}
    monkeypatch.setattr(shim, "known_versions", lambda: [row])
    copy = shim.classify_copy("c.py", older)
    assert (copy.status, copy.matches) == ("outdated", "x@abc")
    assert shim.protocol_version('PROTOCOL_VERSION: str = "1"\n') == "1"


def _project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    (tmp_path / "src" / "demo").mkdir(parents=True)
    return tmp_path


def test_init_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _project(tmp_path)
    assert main(["init", str(root), "--dry-run", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert out["changes"]
    assert "[tool.ykn]" not in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert not (root / "notes").exists()
    assert not (root / ".gitignore").exists()


def test_init_configures_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _project(tmp_path)
    assert main(["init", str(root)]) == 0
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert '[tool.ykn]\nroots = ["src"]\nnotes = "notes"' in text
    assert (root / "notes").is_dir()
    assert (root / ".gitignore").read_text(encoding="utf-8").splitlines() == [".science/", ".ykn/"]
    capsys.readouterr()
    assert main(["init", str(root), "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "already_configured"


def test_init_needs_a_pyproject(tmp_path: Path) -> None:
    assert main(["init", str(tmp_path)]) == 2


def test_doctor_reports_each_check_and_the_next_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    assert main(["init", str(root)]) == 0
    text = SHIPPED.decode("utf-8").replace('PROTOCOL_VERSION = "1"', 'PROTOCOL_VERSION = "9"', 1)
    (root / "src" / "demo" / "_scimeta.py").write_text(text, encoding="utf-8")
    (root / "src" / "demo" / "__init__.py").write_text(
        "from ._scimeta import infrastructure\n\n\n@infrastructure('io')\ndef load() -> None:\n"
        "    pass\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(root)
    capsys.readouterr()
    code = main(["doctor", "--json"])
    rows = {r["check"]: r for r in json.loads(capsys.readouterr().out)["checks"]}
    assert rows["configuration"]["status"] == "ok"
    assert rows["catalog"]["status"] == "fail"
    assert rows["catalog"]["next"] == "ykn catalog build"
    copy = rows["shim copy src/demo/_scimeta.py"]
    assert copy["status"] == "fail"
    assert "never published" in copy["next"]
    assert code != 0
    assert main(["catalog", "build"]) == 0
    capsys.readouterr()
    main(["doctor", "--json"])
    rows = {r["check"]: r for r in json.loads(capsys.readouterr().out)["checks"]}
    assert rows["catalog"]["status"] == "ok"
    # The shim's own public functions are not unclassified methods (SE3003).
    assert "SE3003" not in rows["evidence"]["summary"]


def test_doctor_without_configuration_points_to_the_first_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    assert main(["doctor"]) == 2
    assert "next: ykn start" in capsys.readouterr().out


@pytest.mark.parametrize(
    "text",
    [
        "tool.ykn.policy = 'release'\n",
        "[tool]\nykn = {policy = 'release'}\n",
        "[ tool . ykn ]  # ours\npolicy = 'release'\n",
    ],
)
def test_init_knows_the_table_in_every_spelling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    """A second ``[tool.ykn]`` would make the file one that no tool can read."""
    pyproject = _project(tmp_path) / "pyproject.toml"
    pyproject.write_text(text, encoding="utf-8")
    assert main(["init", str(tmp_path), "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "already_configured"
    assert pyproject.read_text(encoding="utf-8") == text


def test_init_adds_to_the_file_as_it_is(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pyproject = _project(tmp_path) / "pyproject.toml"
    pyproject.write_bytes(b'[project]\r\nname = "demo"\r\n')
    assert main(["init", str(tmp_path)]) == 0
    text = pyproject.read_bytes()
    assert text.startswith(b'[project]\r\nname = "demo"\r\n\r\n[tool.ykn]\r\nroots = ["src"]\r\n')
    assert text.count(b"\n") == text.count(b"\r\n")
    said = capsys.readouterr().out
    assert "ykn start " in said
    pyproject.write_text("[project\n", encoding="utf-8")
    assert main(["init", str(tmp_path)]) == 2
    assert "not valid TOML" in capsys.readouterr().err
    assert pyproject.read_text(encoding="utf-8") == "[project\n"


def test_a_project_without_a_claim_is_not_all_well(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every check passes when there is nothing to look at, and a reader has to be told so."""
    root = _project(tmp_path)
    (root / "src" / "demo" / "orbit.py").write_text("def twice(a):\n    return 2 * a\n", "utf-8")
    monkeypatch.chdir(root)
    assert main(["init", "."]) == 0
    assert main(["catalog", "build"]) == 0
    capsys.readouterr()
    assert main(["doctor", "--json"]) == 0
    rows = {row["check"]: row for row in json.loads(capsys.readouterr().out)["checks"]}
    assert (rows["evidence"]["status"], rows["evidence"]["summary"]) == ("warn", "no claim yet")
    assert rows["evidence"]["next"] == "ykn start"
    assert main(["start", "twice", "--says", "2 a", "--for", "a=1"]) == 0
    assert main(["catalog", "build"]) == 0
    capsys.readouterr()
    main(["doctor", "--json"])
    rows = {row["check"]: row for row in json.loads(capsys.readouterr().out)["checks"]}
    assert "1 claim(s), 0 shown" in rows["evidence"]["summary"]


def test_who_types_ykn_alone_learns_where_to_begin(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    said = capsys.readouterr().err
    assert main(["--help"]) == 0
    help_text = capsys.readouterr().out
    for command in ("start", "test", "graph", "scan"):
        assert f"\n  ykn {command} " in said
        assert f"\n  ykn {command} " in help_text
