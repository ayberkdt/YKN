"""These tests run against the installed wheel, never a Python replacement."""

from __future__ import annotations

import itertools
import json
import sqlite3
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from ykn_workspace import Workspace, WorkspaceError, evaluate


def record(key: str, kind: str = "source", rev: int = 1, **kwargs: Any) -> dict[str, Any]:
    return dict(id=key, rev=rev, kind=kind, text=f"record {key}", locator="fixture.md:10", **kwargs)


@pytest.fixture
def db(tmp_path: Path) -> Workspace:
    return Workspace.open(tmp_path / "test", create=True)


def commit(db: Workspace, rows: list[dict[str, Any]], key: str = "batch") -> dict[str, Any]:
    ids = list(db.stage(rows, dry_run=False)["proposals"])
    return db.commit_proposals(ids, actor="tester", idempotency_key=key)


def test_dry_run_review_reject_and_race(db: Workspace, tmp_path: Path) -> None:
    path = tmp_path / "research.md"
    path.write_text("A decision about cubature", encoding="utf8")
    preview = db.ingest([path])
    assert not db.proposals()
    assert not list((db.path / "objects").iterdir())
    staged = db.ingest([path], dry_run=False)
    ids = list(staged["proposals"])
    assert preview["proposals"] == staged["proposals"]
    assert db.search("cubature")["items"] == []
    assert len(db.proposals()) == 1

    def accept(_: int) -> dict[str, Any]:
        return db.commit_proposals(ids, actor="user", idempotency_key="once")

    with ThreadPoolExecutor(4) as pool:
        assert all(r["seq"] == 1 for r in pool.map(accept, range(4)))
    assert db.search("cubature")["items"][0]["rev"] == 1
    assert db.ingest([path], dry_run=False)["proposals"][ids[0]] == "accept"
    with pytest.raises(WorkspaceError, match="idempotency"):
        db.commit_proposals(ids, actor="other", idempotency_key="once")
    path.write_text("Updated input", encoding="utf8")
    db.ingest([path], dry_run=False)
    p = db.proposals()[0]
    assert p["record"]["rev"] == 2
    db.commit_proposals([p["pid"]], actor="user", action="reject", idempotency_key="two")
    assert not db.search("Updated")["items"]
    assert db.reindex()["ok"]
    assert db.search("decision")["items"]


@pytest.mark.parametrize(
    "bad", [record("x", rev=2), record("b", links=[{"relation": "uses", "target": "absent@1"}])]
)
def test_failed_batch_rolls_back(db: Workspace, bad: dict[str, Any]) -> None:
    with pytest.raises(WorkspaceError):
        commit(db, [record("a"), bad])
    restarted = Workspace.open(db.path)
    assert restarted.lookup(["a"]) == {"items": [None], "snapshot": 0}
    assert len(restarted.proposals()) == 2


def test_cycle_impact_exact_pins_context(db: Workspace) -> None:
    def uses(s: str) -> list[dict[str, str]]:
        return [{"relation": "uses", "target": s + "@1"}]

    commit(
        db,
        [record("a", links=uses("b")), record("b", links=uses("a")), record("c", links=uses("a"))],
    )
    assert db.impact("a")["affected"] == ["b@1", "c@1"]
    assert db.explain("c")["gaps"]
    assert db.ask("c", exact=True)["coverage"] == "partial"
    commit(db, [record("a", rev=2)], "second")
    assert db.explain("c")["stale"] == ["a@1"]
    assert db.impact("a")["affected"] == []
    assert db.impact("a@1")["affected"] == ["b@1", "c@1"]
    assert not db.explain("c", as_of_seq=1)["stale"]
    assert db.lookup(["a", "a@1"])["items"][0]["record"]["rev"] == 2
    tiny = db.ask("c", exact=True, max_tokens=1)
    assert tiny["coverage"] == "partial"
    assert tiny["omitted"]
    assert tiny["token_estimate"] <= 1
    with pytest.raises(WorkspaceError):
        db.lookup(["a"], as_of_seq=20)


def test_archive_replay_and_tamper(tmp_path: Path, db: Workspace) -> None:
    h = db.put(b"raw")
    commit(db, [record("task", "task", artifact=h)])
    commit(db, [record("task", "task", rev=2)], "next")
    db.stage([record("proposal")], dry_run=False)
    path = tmp_path / "memory.zip"
    db.export(path)
    copy = Workspace.restore(path, tmp_path / "restored")
    assert copy.resume() == db.resume()
    assert copy.proposals() == db.proposals()
    assert copy._call("dump") == db._call("dump")
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("../wrong", b"oops")
    out = tmp_path / "corrupt"
    with pytest.raises(WorkspaceError):
        Workspace.restore(path, out)
    assert not out.exists()
    assert not (tmp_path / "wrong").exists()
    (db.path / "objects" / h[7:]).write_bytes(b"changed")
    assert not db.doctor()["ok"]
    assert db.explain("task@1")["gaps"]


def test_development_never_grants_release_trust(db: Workspace) -> None:
    scope = {"n": {"set": [2]}}
    sha = "sha256:" + "1" * 64
    claim = record(
        "c",
        "claim",
        meta={"scope": scope, "subject_revision": sha, "requirement": {"kind": "code_test"}},
    )

    def evidence(outcome: str, key: str) -> dict[str, Any]:
        meta = {
            "scope": scope,
            "subject_revision": sha,
            "outcome": outcome,
            "kind": "code_test",
            "applicability": "applicable",
            "oracle": {"kind": "none"},
            "executed_at": "2026-12-12T00:00:00Z",
        }
        artifact = {
            "schema": "ykn-pytest-artifact/1",
            "claim_id": "c",
            **meta,
            "phases": {
                p: {"outcome": "failed" if p == "call" and outcome == "fail" else "passed"}
                for p in ["setup", "call", "teardown"]
            },
        }
        h = db.put(json.dumps(artifact).encode())
        return record(
            key,
            "evidence",
            artifact=h,
            meta=meta,
            links=[
                {"relation": "supports" if outcome == "pass" else "challenges", "target": "c@1"}
            ],
        )

    positive = evidence("pass", "p")
    commit(db, [claim, positive])
    assert db.explain("c")["decision"]["status"] == "supported"
    assert db.explain("c", policy="release")["decision"]["status"] == "unsupported"
    commit(db, [evidence("fail", "f")], "negative")
    assert db.explain("c")["decision"]["status"] == "review_required"
    (db.path / "objects" / positive["artifact"][7:]).unlink()
    assert db.explain("c")["decision"]["status"] == "contradicted"


REVISION = "sha256:" + "1" * 64


def _bounded(scope: dict[str, Any]) -> dict[str, Any]:
    meta = {
        "scope": scope,
        "subject_revision": REVISION,
        "requirement": {"kind": "certified_numeric_bound"},
    }
    return record("c", "claim", meta=meta)


def _ran(db: Workspace, key: str, outcome: str, scope: dict[str, Any]) -> dict[str, Any]:
    """A bound that passed, or a test that failed, over ``scope``."""
    meta = {
        "scope": scope,
        "subject_revision": REVISION,
        "outcome": outcome,
        "kind": "certified_numeric_bound" if outcome == "pass" else "code_test",
        "applicability": "applicable",
        "oracle": {"kind": "none"},
        "executed_at": "2026-12-22T00:00:00Z",
    }
    artifact = {
        "schema": "ykn-pytest-artifact/1",
        "claim_id": "c",
        **meta,
        "phases": {
            p: {"outcome": "failed" if p == "call" and outcome == "fail" else "passed"}
            for p in ["setup", "call", "teardown"]
        },
    }
    relation = "supports" if outcome == "pass" else "challenges"
    return record(
        key,
        "evidence",
        artifact=db.put(json.dumps(artifact).encode()),
        meta=meta,
        links=[{"relation": relation, "target": "c@1"}],
    )


def test_a_counterexample_at_one_point_of_the_target_is_not_hidden(db: Workspace) -> None:
    # ADR-0022: the failing point covers no interval, but it lies in the claim's target
    whole = {"n": {"interval": [0, 9]}}
    commit(db, [_bounded(whole), _ran(db, "bound", "pass", whole)])
    assert db.explain("c")["decision"]["status"] == "supported"
    commit(db, [_ran(db, "far", "fail", {"n": {"points": [12]}})], "outside the target")
    assert db.explain("c")["decision"]["status"] == "supported"
    commit(db, [_ran(db, "bad", "fail", {"n": {"points": [5]}})], "counterexample")
    decision = db.explain("c")["decision"]
    assert decision["status"] == "review_required"
    assert decision["reasons"] == ["code_test: applicable fail"]


def test_records_that_each_hold_a_part_support_a_claim_together(db: Workspace) -> None:
    """The memory store answers as the audit does (ADR-0032)."""

    def bound(key: str, low: int, high: int) -> dict[str, Any]:
        return _ran(db, key, "pass", {"n": {"interval": [low, high]}})

    whole = _bounded({"n": {"interval": [0, 9]}})
    commit(db, [whole, bound("low", 0, 3), bound("high", 5, 9)])
    found = db.explain("c")
    assert found["decision"]["status"] == "unsupported"
    assert {e["applicability"] for e in found["evidence"]} == {"partial"}
    commit(db, [bound("middle", 3, 5)], "the hole")
    assert db.explain("c")["decision"]["status"] == "supported"
    assert db.explain("c", policy="release")["decision"]["status"] == "unsupported"  # no trust


def test_exact_kernel_parity() -> None:
    from ykn.evidence.support import claim_status

    kinds = ["formal_proof", "code_test"]
    leaves = [{"kind": k} for k in kinds]
    rows = []
    for op in ["all_of", "any_of"]:
        for opts in itertools.product(
            ["pass", "fail", "not_run", "inconclusive"],
            ["applicable", "unknown", "stale", "out_of_scope"],
            repeat=2,
        ):
            ev = [
                {"outcome": opts[2 * i], "applicability": opts[2 * i + 1], "kind": k}
                for i, k in enumerate(kinds)
            ]
            rows.append({"requirement": {op: leaves}, "evidence": ev})
    expected = [claim_status(r["requirement"], r["evidence"])[0] for r in rows]
    assert [r["status"] for r in evaluate(rows)] == expected
    with pytest.raises(WorkspaceError):
        evaluate([{"requirement": {"all_of": []}, "evidence": []}])


def test_doctor_rebuild(db: Workspace) -> None:
    commit(db, [record("a")])
    with sqlite3.connect(db.path / "memory.sqlite3") as conn:
        conn.execute("delete from search")
    assert not db.doctor()["ok"]
    assert db.reindex()["ok"]
    assert db.search("record")["items"]


def test_cli(tmp_path: Path) -> None:
    root = str(tmp_path / "workspace")
    for args, code in [
        (["init", root], 0),
        (["doctor", root], 0),
        (["ask", root, "missing"], 4),
        (["lookup", root, "x", "--at", "4"], 2),
    ]:
        result = subprocess.run(
            [sys.executable, "-m", "ykn", "memory", *args, "--json"], text=True, capture_output=True
        )
        assert result.returncode == code, (result.stdout, result.stderr)
        assert json.loads(result.stdout or result.stderr)


def test_search_has_consistent_watermark_and_reports_truncation(db: Workspace) -> None:
    commit(db, [record(f"item{i:02}") for i in range(23)])
    assert db.search("record")["truncated"]
    assert "search truncated" in db.ask("record")["gaps"]
    commit(db, [record("item01", rev=2)], "rev")
    assert db.search("item01", as_of_seq=1)["items"][0]["rev"] == 1
    assert db.search("item01")["items"][0]["rev"] == 2
    assert not db.search("item01")["truncated"]
    assert db.search("item01", as_of_seq=0)["items"] == []
    with pytest.raises(WorkspaceError):
        db.impact("item01@2", as_of_seq=1)
    other = Workspace.open(db.path, "other")
    assert not other.search("record")["items"]
    with pytest.raises(WorkspaceError):
        other.impact("item01")


def test_unrelated_broken_object_does_not_hide_index_results(db: Workspace) -> None:
    digest = db.put(b"text")
    commit(db, [record("a", artifact=digest), record("b")])
    (db.path / "objects" / digest[7:]).unlink()
    assert db.search("b")["items"][0]["id"] == "b"
    assert db.impact("a")["affected"] == []
    assert db.ask("a", exact=True)["coverage"] == "partial"
    assert not db.doctor()["ok"]


def test_run_requires_matching_approval_and_is_only_a_proposal(db: Workspace) -> None:
    from ykn_workspace.execution import TOOL, replay

    commit(db, [record("c", "claim", meta={"requirement": {"kind": "code_test"}})])
    preview = replay(db, TOOL, "c")
    assert not preview["executed"]
    assert db.proposals() == []
    key = preview["fingerprint"]
    with pytest.raises(WorkspaceError):
        replay(db, "other", "c", approval=key)
    with pytest.raises(WorkspaceError):
        replay(db, TOOL, "c", approval=key, policy="release")
    assert not db.proposals()
    result = replay(db, TOOL, "c", approval=key)
    assert result["ok"], result
    assert result["outcome"] == "matched"
    assert replay(db, TOOL, "c", approval=key)["artifact"] == result["artifact"]
    assert len(db.proposals()) == 1
    proposed = db.proposals()[0]["record"]
    assert proposed["kind"] == "run"
    assert not proposed["meta"]["independent"]
    assert db.explain("c")["decision"]["status"] == "unsupported"
    commit(db, [record("unrelated")], "change")
    with pytest.raises(WorkspaceError):
        replay(db, TOOL, "c", approval=key)


def test_run_timeout_is_not_evidence(db: Workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    from ykn_workspace.execution import TOOL, replay

    def timeout(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired("fixture", 1)

    commit(db, [record("c", "claim", meta={"requirement": {"kind": "code_test"}})])
    monkeypatch.setattr(subprocess, "run", timeout)
    key = replay(db, TOOL, "c")["fingerprint"]
    result = replay(db, TOOL, "c", approval=key)
    assert not result["ok"]
    assert result["outcome"] == "timeout"
    assert db.proposals()[0]["record"]["meta"]["outcome"] == "timeout"


def test_doctor_reports_duplicate_text_and_missing_edge(db: Workspace) -> None:
    commit(db, [record("a"), record("b", links=[{"relation": "uses", "target": "a@1"}])])
    with sqlite3.connect(db.path / "memory.sqlite3") as conn:
        conn.execute("INSERT INTO search SELECT pin,text FROM search WHERE pin='a@1'")
        conn.execute("DELETE FROM edges")
    status = db.doctor()
    assert status["index_mismatch"] == status["edge_mismatch"] == 1
    assert not db.reindex()["ok"]


def test_reader_and_recovery_after_interrupted_writer(db: Workspace) -> None:
    commit(db, [record("a")])
    code = """
import os,sqlite3,sys
conn = sqlite3.connect(sys.argv[1])
conn.execute('BEGIN IMMEDIATE')
conn.execute("INSERT INTO batches(actor,request_id,recorded_at,fingerprint,action) "
             "VALUES('t','x',0,'x','reject')")
conn.execute("DELETE FROM search")
print('uncommitted',flush=True)
sys.stdin.readline()
os._exit(17)
"""
    with subprocess.Popen(
        [sys.executable, "-I", "-c", code, str(db.path / "memory.sqlite3")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as writer:
        try:
            assert writer.stdout is not None
            assert writer.stdout.readline().strip() == "uncommitted"
            assert db.search("record")["snapshot"] == 1
        finally:
            writer.communicate(input="exit\n", timeout=20)
    assert writer.returncode == 17
    reopened = Workspace.open(db.path)
    assert reopened.doctor()["ok"]
    assert reopened.lookup(["a"])["snapshot"] == 1
    assert commit(reopened, [record("a", rev=2)], "after")["seq"] == 2


def test_fifty_resume_updates_preserve_pin_and_history(db: Workspace, tmp_path: Path) -> None:
    for rev in range(1, 52):
        row = record("decision", "decision", rev)
        row["text"] = f"decision version {rev}"
        commit(db, [row], f"step{rev}")
        restored = db.resume()
        assert restored["snapshot"] == rev
        assert [item["key"] for item in restored["items"]] == [f"decision@{rev}"]
    path = tmp_path / "history.zip"
    db.export(path)
    copy = Workspace.restore(path, tmp_path / "history")
    for rev in (1, 13, 26, 43, 51):
        assert copy.resume(as_of_seq=rev) == db.resume(as_of_seq=rev)
        assert copy.search(f"version {rev}", as_of_seq=rev)["items"][0]["rev"] == rev
    assert not copy.search("version 13")["items"]


def test_git_adapter_reads_only_selected_pinned_blobs(db: Workspace, tmp_path: Path) -> None:
    from ykn_workspace.git_source import ingest_git

    root = tmp_path / "checkout"
    root.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    git("init", "-q")
    source = root / "old name.md"
    source.write_text("original", encoding="utf8")
    git("add", source.name)
    git(
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "fixture",
    )
    commit_id = git("rev-parse", "HEAD")
    source.write_text("edited", encoding="utf8")
    assert ingest_git(db, root, commit_id, [source.name])["dry_run"]
    assert db.proposals() == []
    for path in ["../x", "*.md", "old name.md/", "/tmp/x", ".git/config"]:
        with pytest.raises(WorkspaceError):
            ingest_git(db, root, commit_id, [path])
    with pytest.raises(WorkspaceError):
        ingest_git(db, root, "HEAD", [source.name])
    for _ in range(2):
        ingest_git(db, root, commit_id, [source.name], dry_run=False)
    assert len(db.proposals()) == 1
    assert db.proposals()[0]["record"]["text"] == "original"
    assert source.read_text(encoding="utf8") == "edited"
    assert not db.search("original")["items"]


def test_python_api_surface() -> None:
    import ykn_workspace

    assert set(ykn_workspace.__all__) == {"Workspace", "WorkspaceError", "evaluate"}
    assert {key for key in vars(Workspace) if not key.startswith("_")} == {
        "open",
        "put",
        "stage",
        "ingest",
        "note_store",
        "discover",
        "research",
        "proposals",
        "commit_proposals",
        "lookup",
        "search",
        "explain",
        "impact",
        "ask",
        "resume",
        "doctor",
        "drift",
        "sync",
        "reindex",
        "export",
        "restore",
    }


def test_file_impact_follows_current_methods_at_snapshot(db: Workspace) -> None:
    first = record("m", "method", meta={"dependencies": {"helper.py": "sha256:" + "0" * 64}})
    claim = record("c", "claim", links=[{"target": "m@1", "relation": "uses"}])
    commit(db, [first, claim])
    result = db.impact("helper.py", file=True)
    assert result["methods"] == ["m@1"]
    assert result["affected"] == ["c@1", "m@1"]
    assert result["coverage"] == "declared_only"
    assert db.impact("fixture.md", file=True) == dict(result, file="fixture.md")
    assert Workspace.open(db.path, "other").impact("helper.py", file=True)["coverage"] == "partial"
    commit(db, [record("m", "method", rev=2)], "changed")
    assert db.impact("helper.py", file=True)["coverage"] == "partial"
    assert db.impact("helper.py", file=True, as_of_seq=1) == result
    with pytest.raises(WorkspaceError):
        db.impact("../helper.py", file=True)
