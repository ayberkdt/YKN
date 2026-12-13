"""Note files against the workspace: drift is reported, never repaired (ADR-0010)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ykn_workspace import Workspace

Doc = dict[str, Any]


def save(folder: Path, header: Doc) -> None:
    path = folder / f"{header['id']}@{header['rev']}.md"
    path.write_text("---\n" + json.dumps(header) + "\n---\nbody", encoding="utf8")


def test_drift_names_missing_conflicting_and_workspace_only_revisions(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path / "db", create=True)
    folder = tmp_path / "notes"
    folder.mkdir()
    law = dict(id="example.law", rev=1, kind="axiom", statement="Given", basis="assumption")
    other = dict(id="example.other", rev=1, kind="axiom", statement="Other", basis="assumption")
    save(folder, law)
    save(folder, other)
    ids = db.ingest([folder], dry_run=False)["proposals"]
    db.commit_proposals(list(ids), actor="user", idempotency_key="one")
    assert db.drift([folder])["in_sync"] is True

    save(folder, dict(law, rev=2, statement="Newer"))
    (folder / "example.other@1.md").unlink()
    save(folder, dict(other, statement="Edited in place"))
    report = db.drift([folder])
    assert report["in_sync"] is False
    assert report["missing"] == ["example.law@2"]
    assert report["conflicting"] == ["example.other@1"]
    assert report["workspace_only"] == []

    (folder / "example.other@1.md").unlink()
    assert db.drift([folder])["workspace_only"] == ["example.other@1"]
    assert db.doctor()["ok"]  # drift is read-only


def test_sync_stages_only_missing_revisions_and_leaves_review_to_a_person(
    tmp_path: Path,
) -> None:
    db = Workspace.open(tmp_path / "db", create=True)
    folder = tmp_path / "notes"
    folder.mkdir()
    law = dict(id="example.law", rev=1, kind="axiom", statement="Given", basis="assumption")
    other = dict(id="example.other", rev=1, kind="axiom", statement="Other", basis="assumption")
    save(folder, law)
    save(folder, other)
    db.commit_proposals(
        list(db.ingest([folder], dry_run=False)["proposals"]), actor="user", idempotency_key="a"
    )
    (folder / "source.md").write_text("a plain source document", encoding="utf8")
    save(folder, dict(law, rev=2, statement="Newer"))
    (folder / "example.other@1.md").unlink()
    save(folder, dict(other, statement="Edited in place"))

    preview = db.sync([folder])
    assert preview["dry_run"] is True
    assert preview["next"] == "run sync with --stage"
    assert db.proposals() == []  # a dry run stages nothing

    report = db.sync([folder], dry_run=False)
    assert report["missing"] == ["example.law@2"]
    assert report["not_staged"]["conflicting"] == ["example.other@1"]
    queued = db.proposals()
    assert [(p["record"]["id"], p["record"]["rev"]) for p in queued] == [("example.law", 2)]
    assert report["next"] == "review the staged proposals"
    # Nothing is accepted until a person reviews it.
    assert db.drift([folder])["missing"] == ["example.law@2"]
    db.commit_proposals([queued[0]["pid"]], actor="user", idempotency_key="b")
    after = db.sync([folder])
    assert after["missing"] == []
    assert after["staged"] is None
    assert after["next"] == "nothing to stage"
    assert after["conflicting"] == ["example.other@1"]
