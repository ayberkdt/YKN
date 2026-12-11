"""The rebuildable index: build, freshness, staleness, read-only queries (ROADMAP M2, ADR-0008)."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from ykn.memory import (
    IndexBuildError,
    build_index,
    default_index_path,
    file_digests,
    load_store,
    open_source,
    store_digest,
)
from ykn.memory import index as index_module

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."


@pytest.fixture
def store(tmp_path: Path) -> Path:
    target = tmp_path / "notes"
    shutil.copytree(EXAMPLE, target)
    return target


def state_of(store: Path, index: Path | None = None) -> tuple[str, str | None, dict[str, int]]:
    with open_source(store, index) as (state, source):
        assert (source is None) == (state.state != "fresh")
        return state.state, state.warning, dict(state.changes)


def test_build_writes_the_default_index_inside_a_dot_directory(store: Path) -> None:
    built = build_index(store)
    assert built.path == store / ".ykn" / "index.sqlite" == default_index_path(store)
    assert (built.files, built.notes) == (7, 7)
    assert built.store_digest == store_digest(file_digests(store))
    assert sorted(p.name for p in built.path.parent.iterdir()) == ["index.sqlite"], "no temp left"
    assert load_store(store).ok, "the index is not part of the store"
    assert len(load_store(store).files) == 7
    assert state_of(store) == ("fresh", None, {})


def test_gitignore_keeps_the_index_out_of_git() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".ykn/" in lines


def test_an_explicit_index_path(store: Path, tmp_path: Path) -> None:
    target = tmp_path / "elsewhere" / "notes.sqlite"
    assert build_index(store, target).path == target
    assert state_of(store, target)[0] == "fresh"
    assert state_of(store)[0] == "missing"


def test_rebuild_after_delete_gives_the_same_tables(store: Path) -> None:
    def dump(path: Path) -> list[object]:
        connection = sqlite3.connect(path)
        try:
            tables = ["meta", "files", "notes", "postings"]
            return [
                connection.execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall() for t in tables
            ]
        finally:
            connection.close()

    first = build_index(store)
    before = dump(first.path)
    shutil.rmtree(first.path.parent)
    assert state_of(store)[0] == "missing"
    second = build_index(store)
    assert dump(second.path) == before
    assert second.store_digest == first.store_digest


@pytest.mark.parametrize(
    ("change", "counts"),
    [
        ("edit", {"added": 0, "removed": 0, "changed": 1}),
        ("add", {"added": 1, "removed": 0, "changed": 0}),
        ("remove", {"added": 0, "removed": 1, "changed": 0}),
        ("subdir", {"added": 1, "removed": 0, "changed": 0}),
    ],
)
def test_a_change_to_the_note_files_makes_the_index_stale(
    store: Path, change: str, counts: dict[str, int]
) -> None:
    build_index(store)
    target = store / f"{P}try_simulation@1.md"
    if change == "edit":
        target.write_text(target.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8")
    elif change == "add":
        (store / f"{P}extra@1.md").write_text("---\n{}\n---\n", encoding="utf-8")
    elif change == "remove":
        target.unlink()
    else:
        (store / "deeper").mkdir()
        (store / "deeper" / "x.md").write_text("anything", encoding="utf-8")
    state, warning, changes = state_of(store)
    assert state == "stale"
    assert changes == counts
    assert warning is not None
    assert warning.startswith("index_stale: ")
    assert "answered from the note files" in warning
    if change in {"edit", "remove"}:  # the added files are not valid notes
        build_index(store)
        assert state_of(store)[0] == "fresh", "building again makes it fresh"


def test_files_outside_the_store_walk_do_not_make_it_stale(store: Path) -> None:
    build_index(store)
    (store / "README.txt").write_text("not a note", encoding="utf-8")
    (store / ".hidden.md").write_text("not a note", encoding="utf-8")
    (store / "proposed").mkdir()
    (store / "proposed" / "x@1.md").write_text("awaiting review", encoding="utf-8")
    assert state_of(store)[0] == "fresh"


def test_an_unreadable_or_foreign_index_is_reported(store: Path) -> None:
    path = default_index_path(store)
    path.parent.mkdir()
    path.write_bytes(b"this is not a database")
    state, warning, _ = state_of(store)
    assert state == "unreadable"
    assert warning is not None
    assert warning.startswith("index_unreadable: ")
    path.unlink()
    build_index(store)
    connection = sqlite3.connect(path)
    connection.execute("UPDATE meta SET value = '0' WHERE key = 'tokenizer_version'")
    connection.commit()
    connection.close()
    assert state_of(store)[0] == "unreadable", "an index of another version is not used"
    build_index(store)
    assert state_of(store)[0] == "fresh", "building again replaces it"


def test_a_query_does_not_write(store: Path) -> None:
    built = build_index(store)
    before = built.path.read_bytes()
    listing = sorted(p.name for p in built.path.parent.iterdir())
    for _ in range(3):
        with open_source(store) as (state, source):
            assert state.state == "fresh"
            assert source is not None
            list(source.prefix_postings("mean"))
    assert built.path.read_bytes() == before
    assert sorted(p.name for p in built.path.parent.iterdir()) == listing


def test_build_refuses_a_store_with_defects(store: Path) -> None:
    (store / f"{P}sample_mean@1.md").write_text("no header\n", encoding="utf-8")
    with pytest.raises(IndexBuildError) as caught:
        build_index(store)
    assert (caught.value.kind, caught.value.incomplete) == ("store_has_defects", False)
    assert not default_index_path(store).exists()


def test_build_refuses_a_missing_store(tmp_path: Path) -> None:
    with pytest.raises(IndexBuildError) as caught:
        build_index(tmp_path / "nowhere")
    assert caught.value.kind == "store_not_found"


def test_build_is_abandoned_when_files_change_during_it(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = iter([{"a": "sha256:1"}, {"a": "sha256:2"}])
    monkeypatch.setattr(index_module, "file_digests", lambda root: next(calls))
    with pytest.raises(IndexBuildError) as caught:
        build_index(store)
    assert (caught.value.kind, caught.value.incomplete) == ("store_changed", True)
    assert not default_index_path(store).exists()


def test_a_failed_write_leaves_the_old_index_and_no_temp(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = build_index(store)
    before = built.path.read_bytes()

    def fail(src: object, dst: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(index_module.os, "replace", fail)
    with pytest.raises(OSError, match="No space"):
        build_index(store)
    assert built.path.read_bytes() == before
    assert sorted(p.name for p in built.path.parent.iterdir()) == ["index.sqlite"]
