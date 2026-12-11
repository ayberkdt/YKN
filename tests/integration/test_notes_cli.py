"""The note commands end to end on examples/notes and on broken copies of it (ROADMAP M1)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import ENVELOPE_FIELDS, ExitCode, main

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code, out, _ = run(capsys, *argv, "--json")
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    assert document["schema_version"] == "1.0"
    assert document["truncated"] is False
    return code, document


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    target = tmp_path / "notes"
    shutil.copytree(EXAMPLE, target)
    return target


# --- check -------------------------------------------------------------------------


def test_check_passes_on_the_example_store(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "check", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert out.strip().endswith("7 note(s), 0 defect(s)")
    assert err == ""
    code, doc = run_json(capsys, "check", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert (doc["command"], doc["notes"], doc["ok"], doc["defects"]) == ("check", 7, True, [])


def test_check_names_the_broken_file_and_line(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = copy / f"{P}mean_variance@1.md"
    lines = broken.read_text(encoding="utf-8").split("\n")
    lines[4] = lines[4].replace('"rev": 1,', '"rev": 1')  # drop the comma after "rev"
    # json reports the missing comma at the next key, on file line 6
    broken.write_text("\n".join(lines), encoding="utf-8")
    code, out, err = run(capsys, "check", "--store", str(copy))
    assert code == ExitCode.USAGE_ERROR
    assert f"{P}mean_variance@1.md:6: SE1001: the header is not valid JSON" in out
    assert "rules between notes not checked" in err
    code, doc = run_json(capsys, "check", "--store", str(copy))
    assert code == ExitCode.USAGE_ERROR
    assert doc["ok"] is False
    (defect,) = doc["defects"]
    assert defect == {
        "path": f"{P}mean_variance@1.md",
        "line": 6,
        "code": "SE1001",
        "message": defect["message"],
    }
    assert any("rules between notes" in w for w in doc["warnings"])


def test_check_reports_rules_between_notes(copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = copy / f"{P}sample_mean@1.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace('"rev": 1,', '"rev": 1,\n  "uses": ["example.stats.normal_interval@1"],'),
        encoding="utf-8",
    )
    code, doc = run_json(capsys, "check", "--store", str(copy))
    assert code == ExitCode.USAGE_ERROR
    assert {d["code"] for d in doc["defects"]} == {"SE1004"}
    assert all("circular dependency" in d["message"] for d in doc["defects"])
    assert all(d["line"] is not None for d in doc["defects"])


def test_check_on_a_missing_store_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = run(capsys, "check", "--store", str(tmp_path / "nowhere"))
    assert code == ExitCode.USAGE_ERROR
    assert out == ""
    assert "note store not found" in err
    code, doc = run_json(capsys, "check", "--store", str(tmp_path / "nowhere"))
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "store_not_found"


def test_unreadable_file_exits_3(
    copy: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.read_bytes

    def refuse(self: Path) -> bytes:
        if self.name == f"{P}iid_sample@1.md":
            raise PermissionError(13, "Permission denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    code, out, _ = run(capsys, "check", "--store", str(copy))
    assert code == ExitCode.INCOMPLETE
    assert f"{P}iid_sample@1.md: SE1001: file could not be read" in out
    assert run(capsys, "why", P + "mean_unbiased", "--store", str(copy))[0] == ExitCode.INCOMPLETE


# --- show, why, impact -----------------------------------------------------------------


def test_show(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "show", P + "normal_interval", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert out.startswith(f"{P}normal_interval@1 (result)  file: {P}normal_interval@1.md")
    assert "standing: incomplete" in out
    assert "The gap is recorded in the header" in out
    code, doc = run_json(capsys, "show", P + "normal_interval@1", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert doc["note"]["uses"] == [P + "mean_unbiased@1", P + "mean_variance@1"]
    assert (doc["rev"], doc["current_rev"], doc["standing"]) == (1, 1, "incomplete")
    assert doc["path"] == f"{P}normal_interval@1.md"
    assert "The gap is recorded" in doc["body"]


def test_why(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "why", P + "mean_unbiased", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert out.startswith(f"{P}mean_unbiased@1: grounded")
    assert f"- {P}iid_sample@1" in out
    code, doc = run_json(capsys, "why", P + "normal_interval", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert doc["standing"] == "incomplete"
    assert doc["footprint"]["axioms"] == [P + "iid_sample@1"]
    assert len(doc["footprint"]["gaps"]) == 1
    assert set(doc["footprint"]) == {
        "axioms",
        "observations",
        "unestablished",
        "attempts",
        "sources",
        "gaps",
    }


def test_impact(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "impact", P + "iid_sample", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert out.startswith(f"{P}iid_sample: 3 dependent note(s) to recheck")
    code, doc = run_json(capsys, "impact", P + "interval_small_n", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert doc["dependents"] == []
    assert doc["attempts"] == [{"id": P + "try_simulation", "outcome": "inconclusive"}]


def test_a_new_revision_shows_up_as_stale(copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    old = (copy / f"{P}iid_sample@1.md").read_text(encoding="utf-8")
    new = old.replace('"rev": 1', '"rev": 2').replace("independent and", "exchangeable and")
    (copy / f"{P}iid_sample@2.md").write_text(new, encoding="utf-8")
    assert run(capsys, "check", "--store", str(copy))[0] == ExitCode.OK
    code, doc = run_json(capsys, "why", P + "mean_unbiased", "--store", str(copy))
    assert code == ExitCode.OK, "a stale note is a query result, not an error"
    assert doc["standing"] == "stale"
    assert doc["reasons"] == [f"{P}mean_unbiased@1 pins {P}iid_sample@1; current is @2"]
    code, doc = run_json(capsys, "impact", P + "iid_sample", "--store", str(copy))
    assert [(r["id"], r["standing"]) for r in doc["dependents"]] == [
        (P + "mean_unbiased", "stale"),
        (P + "mean_variance", "stale"),
        (P + "normal_interval", "stale"),
    ]
    code, out, _ = run(capsys, "show", P + "iid_sample@1", "--store", str(copy))
    assert "older revision; current is @2" in out


@pytest.mark.parametrize(
    ("argv", "kind"),
    [
        (["show", P + "nowhere"], "unknown_note"),
        (["why", P + "iid_sample@9"], "unknown_note"),
        (["why", P + "iid_sample@x"], "bad_target"),
        (["impact", P + "iid_sample@1"], "bad_target"),
    ],
)
def test_bad_targets_are_usage_errors(
    argv: list[str], kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = run(capsys, *argv, "--store", str(EXAMPLE))
    assert code == ExitCode.USAGE_ERROR
    assert out == ""
    assert err.startswith(f"ykn {argv[0]}: error: ")
    code, doc = run_json(capsys, *argv, "--store", str(EXAMPLE))
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == kind


def test_queries_refuse_a_store_with_defects(
    copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (copy / f"{P}sample_mean@1.md").write_text("no header\n", encoding="utf-8")
    code, out, err = run(capsys, "show", P + "mean_unbiased", "--store", str(copy))
    assert code == ExitCode.USAGE_ERROR
    assert out == ""
    assert f"{P}sample_mean@1.md:1: SE1001" in err
    code, doc = run_json(capsys, "impact", P + "iid_sample", "--store", str(copy))
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "store_has_defects"
    assert doc["defects"][0]["path"] == f"{P}sample_mean@1.md"


def test_the_store_defaults_to_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(EXAMPLE, tmp_path / "notes")
    monkeypatch.chdir(tmp_path)
    assert run(capsys, "check")[0] == ExitCode.OK


# --- no network, no process, no writes, no code from note content ----------------------

GUARD = r"""
import io, os, sys
from contextlib import redirect_stdout
sys.path.insert(0, sys.argv[1])
from ykn.cli import main

store = sys.argv[2]
commands = [["check"], ["show", "example.stats.normal_interval"],
            ["why", "example.stats.normal_interval"], ["impact", "example.stats.iid_sample"]]
for argv in commands:  # warm up: every lazy import happens before the guard
    with redirect_stdout(io.StringIO()):
        main([*argv, "--store", store, "--json"])

BLOCKED = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
           "os.system", "urllib.", "http.", "ftplib.", "smtplib.", "import", "exec", "compile")
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
seen = []

def hook(event, args):
    bad = event.startswith(BLOCKED)
    if event == "open":
        mode, flags = (list(args) + [None, None, None])[1:3]
        bad = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and bool(flags & WRITE))
    if bad:
        seen.append(event)
        raise PermissionError(event)

sys.addaudithook(hook)
codes = []
for argv in commands:
    with redirect_stdout(io.StringIO()):
        codes.append(main([*argv, "--store", store, "--json"]))
print(codes, seen)
"""


def test_commands_run_without_network_processes_writes_or_exec() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", GUARD, str(ROOT / "src"), str(EXAMPLE)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[0, 0, 0, 0] []"
