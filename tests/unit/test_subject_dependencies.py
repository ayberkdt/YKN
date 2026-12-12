"""Declared dependencies participate in the same revision at recording and audit."""

from pathlib import Path
from typing import Any

import pytest

from ykn.evidence.subject import subject_revision


def entry(paths: object) -> dict[str, Any]:
    return {
        "method_id": "example.rule",
        "spec": {
            "revision": 1,
            "implementations": [
                {"symbol": "pkg.f", "backend": "python", "source_digest": "sha256:" + "0" * 64}
            ],
            "x_dependency_files": paths,
        },
    }


def test_dependency_is_content_addressed(tmp_path: Path) -> None:
    helper = tmp_path / "helper.py"
    helper.write_bytes(b"pass")
    (tmp_path / "fixture").write_bytes(b"one")
    item = entry(["helper.py", "fixture"])
    baseline = subject_revision(item, root=tmp_path)
    assert baseline is not None
    assert baseline == subject_revision(entry(["fixture", "helper.py"]), root=tmp_path)
    assert subject_revision(item) is None
    helper.write_bytes(b"return")
    assert subject_revision(item, root=tmp_path) != baseline
    helper.unlink()
    assert subject_revision(item, root=tmp_path) is None


@pytest.mark.parametrize(
    "files",
    [
        None,
        False,
        "not-a-list",
        [1],
        ["../secret"],
        ["/tmp"],
        ["x", "x"],
        ["./x"],
        ["x:payload"],
        ["x"] * 257,
    ],
)
def test_malformed_dependency_never_disappears(tmp_path: Path, files: object) -> None:
    (tmp_path / "x").write_bytes(b"x")
    assert subject_revision(entry(files), root=tmp_path) is None


def test_old_revision_is_unchanged_without_attachments() -> None:
    old = entry([])
    expected = subject_revision(old)
    del old["spec"]["x_dependency_files"]
    assert expected
    assert subject_revision(old) == expected


def test_revalidation_uses_audit_revision_and_tracks_files(tmp_path: Path) -> None:
    from ykn.experimental.graph import GraphBuilder

    helper = tmp_path / "helper.py"
    helper.write_bytes(b"pass")
    item = entry(["helper.py"])
    builder = GraphBuilder()
    revisions = builder.add_catalog([item], root=tmp_path)
    assert revisions["example.rule"] == subject_revision(item, root=tmp_path)
    assert revisions["example.rule"] is not None
    nodes = builder.build().nodes
    source = next(k for k, v in nodes.items() if v.get("file") == "helper.py")
    assert source.startswith("dependency:file.")
    assert {
        "from": source,
        "to": "method:example.rule",
        "relation": "uses",
        "certain": True,
    } in builder.document()["edges"]
    helper.write_bytes(b"changed")
    updated = GraphBuilder()
    assert updated.add_catalog([item], root=tmp_path) != revisions
    assert source in updated.build().nodes
    unknown = GraphBuilder()
    assert unknown.add_catalog([item], assume_complete=True) == {"example.rule": None}
    assert not unknown.build().nodes["method:example.rule"]["dependencies_complete"]
