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
