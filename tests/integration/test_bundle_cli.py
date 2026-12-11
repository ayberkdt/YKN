"""``ykn bundle`` end to end on ``examples/notes`` (ROADMAP M3).

Acceptance: when the mandatory basis does not fit the budget the bundle is
``partial``; the same input gives the same bundle, byte for byte, also after
the index is deleted and built again.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import ENVELOPE_FIELDS, ExitCode, main
from ykn.memory import check_bundle

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."
TARGET = P + "normal_interval"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, dict[str, Any]]:
    code, out, _ = run(capsys, *argv, "--json")
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    assert (document["truncated"], document["next_cursor"]) == (False, None)
    return code, out, document


@pytest.fixture
def store(tmp_path: Path) -> Path:
    target = tmp_path / "notes"
    shutil.copytree(EXAMPLE, target)
    return target


def test_bundle_on_the_example_store(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "bundle", TARGET, "--budget", "1000", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    lines = out.splitlines()
    assert lines[0] == f"bundle for {TARGET}@1 (incomplete): complete"
    assert "not a model tokenizer" in lines[1]
    assert f"  - [target] {TARGET}@1 (result, incomplete)  ~101" in lines
    assert f"  - [basis] {P}iid_sample@1 (axiom, grounded)  ~71" in lines
    assert err == ""
    code, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "1000", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    bundle = doc["bundle"]
    assert (doc["command"], doc["warnings"], bundle["scope"]) == ("bundle", [], "complete")
    assert check_bundle(bundle) == []
    assert [r["id"] for r in bundle["items"]] == [
        TARGET,
        P + "mean_unbiased",
        P + "mean_variance",
        P + "iid_sample",
        P + "sample_mean",
    ]
    # examples/notes lies inside this Git clone: HEAD is recorded, not checked.
    assert bundle["source"]["commit_check"] == "pending"


def test_partial_bundle_is_marked_and_lists_what_was_left_out(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = run(capsys, "bundle", TARGET, "--budget", "150", "--store", str(EXAMPLE))
    assert code == ExitCode.OK  # a partial bundle is a successful query
    assert out.splitlines()[0].endswith(": partial")
    assert "omitted:" in out
    assert f"  - [basis] {P}mean_unbiased@1  ~62  (budget)" in out
    assert "partial: the dependency closure did not fit the budget; see omitted" in out
    code, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "150", "--store", str(EXAMPLE))
    bundle = doc["bundle"]
    assert bundle["scope"] == "partial"
    assert [r["role"] for r in bundle["items"]] == ["target"]
    assert [r["id"] for r in bundle["omitted"]][:4] == [
        P + "mean_unbiased",
        P + "mean_variance",
        P + "iid_sample",
        P + "sample_mean",
    ]
    assert bundle["budget"] == {
        "unit": "estimated_tokens",
        "estimator": "ceil(utf8_bytes/4)",
        "limit": 150,
        "used": 101,
        "basis_required": 353,
    }


def test_same_input_same_bytes_across_a_rebuilt_index(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["bundle", TARGET, "--budget", "400", "--question", "interval mean", "--body"]
    argv += ["--store", str(store)]
    _, without_index, _ = run_json(capsys, *argv)
    _, again, _ = run_json(capsys, *argv)
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    _, with_index, _ = run_json(capsys, *argv)
    shutil.rmtree(store / ".ykn")
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    _, rebuilt, _ = run_json(capsys, *argv)
    assert without_index == again == with_index == rebuilt


def test_a_copy_elsewhere_gives_the_same_bundle_except_the_store_path(
    store: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "elsewhere" / "notes"
    shutil.copytree(store, other)
    _, _, a = run_json(capsys, "bundle", TARGET, "--budget", "300", "--store", str(store))
    _, _, b = run_json(capsys, "bundle", TARGET, "--budget", "300", "--store", str(other))
    assert a["bundle"] == b["bundle"]


def test_question_and_candidates(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["bundle", TARGET, "--budget", "1000", "--question", "interval", "--store", str(store)]
    _, _, doc = run_json(capsys, *argv)
    candidates = [r["id"] for r in doc["bundle"]["items"] if r["role"] == "candidate"]
    assert candidates == [P + "interval_small_n"]
    assert doc["bundle"]["question"] == "interval"
    _, _, none = run_json(capsys, *argv, "--candidates", "0")
    assert [r for r in none["bundle"]["items"] if r["role"] == "candidate"] == []


def test_an_older_revision_can_be_bundled(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = store / f"{P}iid_sample@1.md"
    text = path.read_text(encoding="utf-8").replace('"rev": 1', '"rev": 2')
    (store / f"{P}iid_sample@2.md").write_text(text, encoding="utf-8")
    _, _, doc = run_json(capsys, "bundle", f"{P}iid_sample@1", "--budget", "500", "--store",
                         str(store))  # fmt: skip
    target = doc["bundle"]["target"]
    assert (target["rev"], target["current_rev"]) == (1, 2)
    _, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "500", "--store", str(store))
    assert doc["bundle"]["target"]["standing"] == "stale"


@pytest.mark.parametrize(
    ("extra", "kind"),
    [
        (["nothing.here", "--budget", "10"], "unknown_note"),
        ([TARGET + "@7", "--budget", "10"], "unknown_note"),
        ([TARGET + "@x", "--budget", "10"], "bad_target"),
        ([TARGET, "--budget", "10", "--question", "?!"], "bad_query"),
    ],
)
def test_bundle_usage_errors(
    extra: list[str], kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, doc = run_json(capsys, "bundle", *extra, "--store", str(EXAMPLE))
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == kind


@pytest.mark.parametrize(
    "extra",
    [
        [TARGET],  # --budget is required
        [TARGET, "--budget", "-1"],
        [TARGET, "--budget", "1.5"],
        [TARGET, "--budget", "1000000001"],
        [TARGET, "--budget", "10", "--candidates", "26"],
    ],
)
def test_bad_options_are_usage_errors(extra: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "bundle", *extra, "--store", str(EXAMPLE))[0] == ExitCode.USAGE_ERROR


def test_budget_zero_is_accepted(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "0", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert (doc["bundle"]["items"], doc["bundle"]["scope"]) == ([], "partial")


def test_bundle_refuses_a_missing_store_or_one_with_defects(
    store: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "9", "--store",
                            str(tmp_path / "none"))  # fmt: skip
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "store_not_found")
    (store / f"{P}sample_mean@1.md").write_text("no header\n", encoding="utf-8")
    code, _, doc = run_json(capsys, "bundle", TARGET, "--budget", "9", "--store", str(store))
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "store_has_defects")
    assert doc["defects"][0]["code"] == "SE1001"


# --- no network, no process, no writes, no code from note content -----------------------------

GUARD = r"""
import io, os, sys
from contextlib import redirect_stdout
sys.path.insert(0, sys.argv[1])
from ykn.cli import main

argv = ["bundle", "example.stats.normal_interval", "--budget", "500", "--question", "interval",
        "--body", "--store", sys.argv[2], "--json"]
with redirect_stdout(io.StringIO()):  # warm up: every lazy import happens before the guard
    main(argv)

BLOCKED = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
           "os.system", "urllib.", "http.", "ftplib.", "smtplib.", "import", "exec", "compile",
           "os.remove", "os.rename", "os.replace", "os.mkdir", "shutil.", "sqlite3.connect")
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
out = io.StringIO()
with redirect_stdout(out):
    code = main(argv)
import json
print(code, json.loads(out.getvalue())["bundle"]["scope"], seen)
"""


def test_bundle_runs_without_network_processes_writes_exec_or_the_index(store: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", GUARD, str(ROOT / "src"), str(store)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "0 complete []"
