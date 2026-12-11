"""``ykn index build`` and ``ykn search`` end to end (ROADMAP M2).

The two acceptance tests of M2: after the index is deleted and built again
every query gives the same answer, and a stale index reports ``index_stale``.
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
    assert document["truncated"] is (document["next_cursor"] is not None)
    return code, document


@pytest.fixture
def store(tmp_path: Path) -> Path:
    target = tmp_path / "notes"
    shutil.copytree(EXAMPLE, target)
    return target


def add_method_note(store: Path) -> None:
    header = {
        "id": P + "mean_estimator",
        "kind": "method",
        "rev": 1,
        "statement": "Computes the sample mean of a finite array.",
        "uses": [P + "sample_mean@1"],
        "method_id": "example.stats.sample_mean_impl",
    }
    path = store / f"{P}mean_estimator@1.md"
    path.write_text(f"---\n{json.dumps(header, indent=1)}\n---\n", encoding="utf-8")


# --- search on examples/notes ------------------------------------------------------------


def test_search_on_the_example_store_without_an_index(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "search", "mean", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert out.splitlines()[0].startswith("4 match(es); a rank is not support")
    assert f"  {P}sample_mean@1 (definition)  score 24" in out
    assert err.startswith("warning: index_missing: ")
    code, doc = run_json(capsys, "search", "mean", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert (doc["command"], doc["answered_from"], doc["index"]["state"]) == (
        "search",
        "files",
        "missing",
    )
    assert [m["id"] for m in doc["matches"]] == [
        P + "sample_mean",
        P + "mean_unbiased",
        P + "mean_variance",
        P + "iid_sample",
    ]
    assert doc["total"] == 4
    assert doc["terms"] == ["mean"]
    assert set(doc["matches"][0]) == {"id", "rev", "kind", "path", "score", "statement"}
    assert [w.split(":")[0] for w in doc["warnings"]] == ["index_missing"]


def test_search_filters(capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run_json(capsys, "search", "example", "--kind", "attempt", "--store", str(EXAMPLE))
    assert code == ExitCode.OK
    assert [m["id"] for m in doc["matches"]] == [P + "try_simulation"]
    assert doc["filters"] == {"kind": "attempt", "namespace": None, "method_id": None}
    code, doc = run_json(capsys, "search", "mean", "--namespace", "kozmos", "--store", str(EXAMPLE))
    assert (code, doc["total"], doc["matches"]) == (ExitCode.OK, 0, [])


def test_search_pages_through_the_envelope(capsys: pytest.CaptureFixture[str]) -> None:
    base = ["search", "example", "--store", str(EXAMPLE)]
    _, whole = run_json(capsys, *base, "--limit", "25")
    assert (whole["total"], whole["truncated"], whole["next_cursor"]) == (7, False, None)
    collected: list[str] = []
    cursor: list[str] = []
    for _ in range(10):
        _, page = run_json(capsys, *base, "--limit", "3", *cursor)
        _, again = run_json(capsys, *base, "--limit", "3", *cursor)
        assert page == again, "the same cursor gives the same page"
        collected += [m["id"] for m in page["matches"]]
        if not page["truncated"]:
            break
        cursor = ["--cursor", page["next_cursor"]]
    assert collected == [m["id"] for m in whole["matches"]]
    _, out, _ = run(capsys, *base, "--limit", "3")
    assert out.splitlines()[0].startswith("3 of 7 match(es)")
    assert out.splitlines()[-1].startswith("more: --cursor c1.3.")


@pytest.mark.parametrize(
    ("argv", "kind"),
    [
        (["search"], "bad_query"),
        (["search", "--- ++"], "bad_query"),
        (["search", "mean", "--cursor", "c1.3.0123456789abcdef"], "bad_cursor"),
        (["search", "mean", "--cursor", "garbage"], "bad_cursor"),
    ],
)
def test_search_usage_errors(
    argv: list[str], kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = run(capsys, *argv, "--store", str(EXAMPLE))
    assert (code, out) == (ExitCode.USAGE_ERROR, "")
    assert err.splitlines()[-1].startswith("ykn search: error: ")
    code, doc = run_json(capsys, *argv, "--store", str(EXAMPLE))
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == kind


@pytest.mark.parametrize(
    "extra",
    [
        ["--limit", "0"],
        ["--limit", "26"],
        ["--limit", "x"],
        ["--kind", "theorem"],
        ["--namespace", "Bad"],
        ["--method-id", "not-an-id"],
    ],
)
def test_bad_options_are_usage_errors(extra: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "search", "mean", *extra, "--store", str(EXAMPLE))[0] == ExitCode.USAGE_ERROR


def test_search_refuses_a_missing_store_or_one_with_defects(
    store: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "search", "mean", "--store", str(tmp_path / "nowhere"))
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "store_not_found")
    (store / f"{P}sample_mean@1.md").write_text("no header\n", encoding="utf-8")
    code, doc = run_json(capsys, "search", "mean", "--store", str(store))
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "store_has_defects")
    assert doc["defects"][0]["path"] == f"{P}sample_mean@1.md"
    code, doc = run_json(capsys, "index", "build", "--store", str(store))
    assert (code, doc["command"], doc["error"]["kind"]) == (
        ExitCode.USAGE_ERROR,
        "index build",
        "store_has_defects",
    )
    assert not (store / ".ykn").exists()


def test_index_without_an_action_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "index")
    assert code == ExitCode.USAGE_ERROR
    assert "no action given" in err


# --- index build and the two acceptance tests ----------------------------------------------


def test_index_build(store: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "index", "build", "--store", str(store))
    assert code == ExitCode.OK
    assert out.startswith("indexed 7 note revision(s) from 7 file(s) into ")
    code, doc = run_json(capsys, "index", "build", "--store", str(store))
    assert (code, doc["command"], doc["notes"], doc["files"]) == (ExitCode.OK, "index build", 7, 7)
    assert doc["index"] == (store / ".ykn" / "index.sqlite").as_posix()
    code, doc = run_json(capsys, "search", "mean", "--store", str(store))
    assert (doc["answered_from"], doc["index"]["state"], doc["warnings"]) == ("index", "fresh", [])
    assert run(capsys, "check", "--store", str(store))[1].strip().endswith("7 note(s), 0 defect(s)")


def battery(store: Path) -> list[list[str]]:
    """Every query command, with every page of every search."""
    s = ["--store", str(store)]
    commands = [
        ["search", "mean", *s],
        ["search", "example", "--limit", "2", *s],
        ["search", "example", "--kind", "result", *s],
        ["search", "interval", "--namespace", "example", *s],
        ["search", "sig", *s],
        ["search", "", "--method-id", "example.stats.sample_mean_impl", *s],
        ["search", "array", *s],
        ["search", "nothingmatchesthis", *s],
        ["check", *s],
    ]
    for note_id in [P + n for n in ("iid_sample", "mean_variance", "normal_interval")]:
        commands += [["show", note_id, *s], ["why", note_id, *s], ["impact", note_id, *s]]
    return commands


def answer_all(store: Path, capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    out = []
    for argv in battery(store):
        code, doc = run_json(capsys, *argv)
        assert code == ExitCode.OK, (argv, doc)
        out.append(doc)
        while doc["next_cursor"] is not None:
            code, doc = run_json(capsys, *argv, "--cursor", doc["next_cursor"])
            assert code == ExitCode.OK
            out.append(doc)
    return out


def without_index_fields(doc: dict[str, Any]) -> dict[str, Any]:
    reduced = {k: v for k, v in doc.items() if k not in {"index", "answered_from", "warnings"}}
    reduced["warnings"] = [w for w in doc["warnings"] if not w.startswith("index_")]
    return reduced


def test_deleting_and_rebuilding_the_index_gives_the_same_answers(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_method_note(store)
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    first = answer_all(store, capsys)
    assert any(d.get("answered_from") == "index" for d in first)
    assert all(d.get("index", {}).get("state", "fresh") == "fresh" for d in first)

    shutil.rmtree(store / ".ykn")
    from_files = answer_all(store, capsys)
    assert all(d.get("answered_from", "files") == "files" for d in from_files)
    assert [without_index_fields(d) for d in from_files] == [without_index_fields(d) for d in first]

    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    assert answer_all(store, capsys) == first, "the same answers after the rebuild"


def test_a_stale_index_reports_index_stale_and_answers_from_the_files(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    _, before = run_json(capsys, "search", "bootstrap", "--store", str(store))
    assert before["total"] == 0
    path = store / f"{P}try_simulation@1.md"
    path.write_text(
        path.read_text(encoding="utf-8") + "\nA bootstrap was considered.\n", encoding="utf-8"
    )

    code, out, err = run(capsys, "search", "bootstrap", "--store", str(store))
    assert code == ExitCode.OK, "a stale index is reported, not an error"
    assert err.startswith("warning: index_stale: the note files changed since the index was built")
    assert f"{P}try_simulation@1 (attempt)" in out
    code, stale = run_json(capsys, "search", "bootstrap", "--store", str(store))
    assert stale["index"] == {
        "path": (store / ".ykn" / "index.sqlite").as_posix(),
        "state": "stale",
        "changes": {"added": 0, "removed": 0, "changed": 1},
    }
    assert stale["answered_from"] == "files"
    assert [w.split(":")[0] for w in stale["warnings"]] == ["index_stale"]
    assert [m["id"] for m in stale["matches"]] == [P + "try_simulation"]

    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    _, fresh = run_json(capsys, "search", "bootstrap", "--store", str(store))
    assert fresh["warnings"] == []
    assert without_index_fields(fresh) == without_index_fields(stale)


def test_a_cursor_survives_a_rebuild_but_not_a_change(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["search", "example", "--limit", "2", "--store", str(store)]
    _, first = run_json(capsys, *base)
    cursor = first["next_cursor"]
    _, page_files = run_json(capsys, *base, "--cursor", cursor)
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    _, page_index = run_json(capsys, *base, "--cursor", cursor)
    assert page_index["matches"] == page_files["matches"]
    assert page_index["next_cursor"] == page_files["next_cursor"]
    add_method_note(store)
    code, doc = run_json(capsys, *base, "--cursor", cursor)
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_cursor")


# --- the method_id link -----------------------------------------------------------------------


def test_method_id_link_on_the_note_side(
    store: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # No configuration and no catalog in the working directory: the link stays pending.
    monkeypatch.chdir(store.parent)
    add_method_note(store)
    argv = ["search", "--method-id", "example.stats.sample_mean_impl", "--store", str(store)]
    code, doc = run_json(capsys, *argv)
    assert code == ExitCode.OK
    assert [(m["id"], m["method_id"], m["score"]) for m in doc["matches"]] == [
        (P + "mean_estimator", "example.stats.sample_mean_impl", 0)
    ]
    assert any(w.startswith("catalog_pending: ") for w in doc["warnings"])
    code, doc = run_json(capsys, "show", P + "mean_estimator", "--store", str(store))
    assert doc["code_link"] == {"method_id": "example.stats.sample_mean_impl", "catalog": "pending"}
    code, out, _ = run(capsys, "show", P + "mean_estimator", "--store", str(store))
    assert "method_id: example.stats.sample_mean_impl (no code catalog; link unchecked)" in out
    code, doc = run_json(capsys, "show", P + "mean_variance", "--store", str(store))
    assert "code_link" not in doc


def test_method_id_on_another_kind_is_a_defect(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = store / f"{P}mean_variance@1.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"rev": 1,', '"rev": 1,\n  "method_id": "example.x.y",'), "utf-8")
    code, doc = run_json(capsys, "check", "--store", str(store))
    assert code == ExitCode.USAGE_ERROR
    (defect,) = doc["defects"]
    assert (defect["path"], defect["line"], defect["code"]) == (
        f"{P}mean_variance@1.md",
        6,
        "SE1001",
    )
    assert "only a method has a method_id" in defect["message"]


# --- no network, no process, no writes, no code from note content -----------------------------

GUARD = r"""
import io, os, sys
from contextlib import redirect_stdout
sys.path.insert(0, sys.argv[1])
from ykn.cli import main

commands = [["search", "mean", "--store", sys.argv[2]],     # no index: from the files
            ["search", "example", "--limit", "2", "--store", sys.argv[3]]]  # fresh index
for argv in commands:  # warm up: every lazy import happens before the guard
    with redirect_stdout(io.StringIO()):
        main([*argv, "--json"])

BLOCKED = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
           "os.system", "urllib.", "http.", "ftplib.", "smtplib.", "import", "exec", "compile",
           "os.remove", "os.rename", "os.replace", "os.mkdir", "shutil.")
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
seen = []

def hook(event, args):
    bad = event.startswith(BLOCKED)
    if event == "open":
        mode, flags = (list(args) + [None, None, None])[1:3]
        bad = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and bool(flags & WRITE))
    if event == "sqlite3.connect":
        bad = not str(args[0]).endswith("?mode=ro")
    if bad:
        seen.append(event)
        raise PermissionError(event)

sys.addaudithook(hook)
codes, sources = [], []
for argv in commands:
    out = io.StringIO()
    with redirect_stdout(out):
        codes.append(main([*argv, "--json"]))
    import json
    sources.append(json.loads(out.getvalue())["answered_from"])
print(codes, sources, seen)
"""


def test_search_runs_without_network_processes_writes_or_exec(
    store: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "index", "build", "--store", str(store))[0] == ExitCode.OK
    before = sorted(p.name for p in (store / ".ykn").iterdir())
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", GUARD, str(ROOT / "src"), str(EXAMPLE), str(store)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[0, 0] ['files', 'index'] []"
    assert sorted(p.name for p in (store / ".ykn").iterdir()) == before
