"""Declared dependencies participate in the same revision at recording and audit."""

from pathlib import Path
from typing import Any

import pytest

from ykn.evidence import subject
from ykn.evidence.subject import Digests, file_digests, subject_revision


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


def test_a_run_reads_each_file_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("a", "b", "c"):
        (tmp_path / name).write_bytes(name.encode())
    asked = []
    read = subject._file_digest
    monkeypatch.setattr(
        subject,
        "_file_digest",
        lambda root, name, most: (asked.append(name), read(root, name, most))[1],
    )
    known: Digests = {}
    alone = file_digests(tmp_path, ["a", "b"])
    assert alone is not None
    assert file_digests(tmp_path, ["a", "b"], known) == alone
    assert asked == ["a", "b", "a", "b"]
    assert file_digests(tmp_path, ["b", "c", "a"], known) == file_digests(tmp_path, ["b", "c", "a"])
    assert asked[4:] == ["c", "b", "c", "a"]  # the run needed only the new one
    # one run judges one state of a file; the next run sees what changed
    (tmp_path / "a").write_bytes(b"changed")
    assert file_digests(tmp_path, ["a"], known) == {"a": alone["a"]}
    assert file_digests(tmp_path, ["a"], {}) != {"a": alone["a"]}


def test_what_a_run_remembers_never_widens_a_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The files of one list together may hold 32 MiB, wherever their digests come from."""
    size = 32 * 1024 * 1024
    for name, length in (("full", size), ("half", size // 2), ("one", 1), ("over", size + 1)):
        with (tmp_path / name).open("wb") as stream:
            stream.truncate(length)
    known: Digests = {}
    for remembered in (None, known, known):  # not at all, on the way, and from memory
        assert file_digests(tmp_path, ["full"], remembered)
        assert file_digests(tmp_path, ["half"], remembered)
        assert file_digests(tmp_path, ["full", "one"], remembered) is None
        assert file_digests(tmp_path, ["one", "full"], remembered) is None
        assert file_digests(tmp_path, ["half", "one", "full"], remembered) is None
        assert file_digests(tmp_path, ["half", "one"], remembered)
        assert file_digests(tmp_path, ["over"], remembered) is None
    assert sorted(known) == ["full", "half", "one"]
    # a file that could not be read is asked for again
    assert file_digests(tmp_path, ["later"], known) is None
    (tmp_path / "later").write_bytes(b"x")
    assert file_digests(tmp_path, ["later"], known)
