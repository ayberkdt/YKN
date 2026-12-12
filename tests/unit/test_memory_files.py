"""Note files and note stores on disk (memory/03_store_and_retrieval.md, ADR-0008)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ykn._core.errors import DIAGNOSTIC_CODES
from ykn.memory import MAX_NOTE_BYTES, expected_file_name, load_store, parse_note

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."


def write(root: Path, rel: str, header: object, body: str = "") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = header if isinstance(header, str) else json.dumps(header, indent=1)
    path.write_text(f"---\n{text}\n---\n{body}", encoding="utf-8")
    return path


def axiom(name: str, rev: int = 1) -> dict[str, object]:
    return {"id": P + name, "kind": "axiom", "rev": rev, "basis": "assumption", "statement": "s"}


def result(name: str, *uses: str) -> dict[str, object]:
    return {"id": P + name, "kind": "result", "rev": 1, "statement": "s", "uses": list(uses)}


# --- the example store -----------------------------------------------------------


def test_example_store_is_clean_and_matches_the_json_example() -> None:
    loaded = load_store(EXAMPLE)
    assert loaded.defects == ()
    assert loaded.warnings == ()
    assert not loaded.io_failed
    example = json.loads((ROOT / "schemas/examples/notes.example.json").read_text("utf-8"))
    by_key = sorted(example, key=lambda n: (n["id"], n["rev"]))
    assert [f.header for f in loaded.files] == by_key
    assert all(f.path == expected_file_name(f.header) for f in loaded.files)
    assert all(f.body.strip() for f in loaded.files)
    assert loaded.store().standing(P + "normal_interval")[0] == "incomplete"


# --- one file ---------------------------------------------------------------------


def test_header_body_and_key_lines() -> None:
    text = '---\n{"id": "example.stats.a",\n "kind": "axiom",\n "rev": 1}\n---\n\n# Body\n'
    note_file, defects = parse_note(text, "a.md")
    assert defects == []
    assert note_file is not None
    assert note_file.header == {"id": P + "a", "kind": "axiom", "rev": 1}
    assert note_file.body == "\n# Body\n"
    assert dict(note_file.key_lines) == {"id": 2, "kind": 3, "rev": 4}


def test_key_lines_ignore_nested_keys_and_strings() -> None:
    text = '---\n{"statement": "a \\"uses\\": x",\n "x_meta": {"uses": 1},\n "uses": []}\n---\n'
    note_file, _ = parse_note(text, "a.md")
    assert note_file is not None
    assert dict(note_file.key_lines) == {"statement": 2, "x_meta": 3, "uses": 4}


def test_crlf_line_ends_are_accepted() -> None:
    data = b'---\r\n{"id": "example.stats.a"}\r\n---\r\nbody\r\n'
    note_file, defects = parse_note(data, "a.md")
    assert defects == []
    assert note_file is not None
    assert note_file.header == {"id": P + "a"}


@pytest.mark.parametrize(
    ("data", "line", "code", "fragment"),
    [
        (b'{"id": "x"}\n', 1, "SE1001", "starts with a line '---'"),
        (b'\xef\xbb\xbf---\n{"id": "x"}\n---\n', 1, "SE1001", "starts with a line '---'"),
        (b'---\n{"id": "x"}\n', 1, "SE1001", "not closed"),
        (b"---\n\n---\n", 2, "SE1001", "empty"),
        (b'---\n{"id": "x",\n "kind": axiom}\n---\n', 3, "SE1001", "not valid JSON"),
        (b'---\n{"id": "x",\n "rev": 1,\n "id": "y"}\n---\n', 4, "SE1002", "duplicate"),
        (b'---\n{"rev": NaN}\n---\n', 2, "SE1002", "nonfinite"),
        (b'---\n["not", "an", "object"]\n---\n', 2, "SE1001", "JSON object"),
        (b'---\n{"id": "x"}\n---\nok\n\xff\n', 5, "SE1001", "UTF-8"),
        # PYTEST_CURRENT_TEST must fit in a Windows environment variable.
        pytest.param(
            b"---\n" + b"[" * 100_000 + b"\n---\n", 2, "SE1003", "nests too deeply", id="deep"
        ),
    ],
)
def test_malformed_files_name_the_line(data: bytes, line: int, code: str, fragment: str) -> None:
    note_file, defects = parse_note(data, "dir/bad.md")
    assert note_file is None
    assert len(defects) == 1
    defect = defects[0]
    assert (defect.path, defect.line, defect.code) == ("dir/bad.md", line, code)
    assert fragment in defect.message
    assert str(defect).startswith(f"dir/bad.md:{line}: {code}: ")
    assert code in DIAGNOSTIC_CODES


def test_note_content_is_data_and_never_executed(tmp_path: Path) -> None:
    marker = tmp_path / "executed"
    payload = f"__import__('pathlib').Path({str(marker)!r}).touch()"
    note = {**axiom("a"), "statement": payload}
    write(tmp_path / "store", f"{P}a@1.md", note, body=f"```python\n{payload}\n```\n{{{{ x }}}}\n")
    loaded = load_store(tmp_path / "store")
    assert loaded.defects == ()
    assert loaded.files[0].header["statement"] == payload
    assert not marker.exists()


# --- a store ----------------------------------------------------------------------


def test_nested_directories_are_read_in_path_order(tmp_path: Path) -> None:
    write(tmp_path, f"z/{P}a@1.md", axiom("a"))
    write(tmp_path, f"b/{P}r@1.md", result("r", P + "a@1"))
    loaded = load_store(tmp_path)
    assert loaded.defects == ()
    assert [f.path for f in loaded.files] == [f"b/{P}r@1.md", f"z/{P}a@1.md"]


def test_proposed_dot_and_other_files_are_not_part_of_the_store(tmp_path: Path) -> None:
    write(tmp_path, f"{P}a@1.md", axiom("a"))
    write(tmp_path, "proposed/anything.md", "not even json")
    write(tmp_path, ".git/x.md", "not json")
    write(tmp_path, ".hidden.md", "not json")
    (tmp_path / "figure.png").write_bytes(b"\x89PNG")
    write(tmp_path, f"sub/proposed/{P}b@1.md", axiom("b"))  # only the top level is special
    loaded = load_store(tmp_path)
    assert loaded.defects == ()
    assert len(loaded.files) == 2
    assert loaded.warnings == ("proposed/: 1 proposed note file(s) not checked",)


def test_every_markdown_file_must_be_a_note(tmp_path: Path) -> None:
    write(tmp_path, f"{P}a@1.md", axiom("a"))
    (tmp_path / "README.md").write_text("# Notes\n", encoding="utf-8")
    loaded = load_store(tmp_path)
    assert [(d.path, d.line) for d in loaded.defects] == [("README.md", 1)]


@pytest.mark.parametrize(
    ("file_name", "header"),
    [
        (f"{P}a@2.md", axiom("a")),
        (f"{P}b@1.md", axiom("a")),
        ("a.md", axiom("a")),
    ],
)
def test_file_name_must_agree_with_the_header(
    tmp_path: Path, file_name: str, header: dict[str, object]
) -> None:
    write(tmp_path, file_name, header)
    (defect,) = load_store(tmp_path).defects
    assert defect.path == file_name
    assert defect.line == 3  # the line of "id"; line 2 holds the opening brace
    assert f"expected '{P}a@1.md'" in defect.message


def test_note_defects_name_the_file_and_the_field_line(tmp_path: Path) -> None:
    write(tmp_path, f"{P}a@1.md", axiom("a"))
    write(tmp_path, f"{P}r@1.md", result("r", P + "a@2"))
    (defect,) = load_store(tmp_path).defects
    assert (defect.path, defect.code) == (f"{P}r@1.md", "SE1004")
    assert defect.line == 7  # "{" on line 2, then id, kind, rev, statement, uses
    assert "not on record" in defect.message


def test_shape_defects_use_se1001(tmp_path: Path) -> None:
    write(tmp_path, f"{P}a@1.md", {**axiom("a"), "verified": True})
    (defect,) = load_store(tmp_path).defects
    assert (defect.path, defect.code, defect.line) == (f"{P}a@1.md", "SE1001", 8)
    assert "unknown fields" in defect.message


def test_a_broken_file_suspends_rules_between_notes(tmp_path: Path) -> None:
    write(tmp_path, f"{P}a@1.md", "{broken")
    write(tmp_path, f"{P}r@1.md", result("r", P + "a@1"))
    loaded = load_store(tmp_path)
    assert [d.path for d in loaded.defects] == [f"{P}a@1.md"], "r is not called undeclared"
    assert any("rules between notes not checked" in w for w in loaded.warnings)
    with pytest.raises(ValueError, match="SE1001"):
        loaded.store()


def test_duplicate_revisions_in_two_directories(tmp_path: Path) -> None:
    write(tmp_path, f"x/{P}a@1.md", axiom("a"))
    write(tmp_path, f"y/{P}a@1.md", axiom("a"))
    (defect,) = load_store(tmp_path).defects
    assert (defect.path, defect.code) == (f"y/{P}a@1.md", "SE1004")


def test_oversized_file_is_not_read(tmp_path: Path) -> None:
    path = write(tmp_path, f"{P}a@1.md", axiom("a"))
    with path.open("ab") as handle:
        handle.write(b"x" * MAX_NOTE_BYTES)
    (defect,) = load_store(tmp_path).defects
    assert (defect.path, defect.line, defect.code) == (f"{P}a@1.md", None, "SE1003")


@pytest.mark.usefixtures("symlink_support")
def test_symbolic_links_are_not_followed(tmp_path: Path) -> None:
    store, outside = tmp_path / "store", tmp_path / "outside"
    write(outside, f"{P}a@1.md", axiom("a"))
    store.mkdir()
    (store / f"{P}a@1.md").symlink_to(outside / f"{P}a@1.md")
    (store / "linked").symlink_to(outside, target_is_directory=True)
    loaded = load_store(store)
    assert loaded.files == ()
    assert sorted((d.path, d.code) for d in loaded.defects) == [
        (f"{P}a@1.md", "SE1003"),
        ("linked", "SE1003"),
    ]


def test_unreadable_file_marks_the_check_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path, f"{P}a@1.md", axiom("a"))
    original = Path.read_bytes

    def refuse(self: Path) -> bytes:
        if self.name.endswith(".md"):
            raise PermissionError(13, "Permission denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    loaded = load_store(tmp_path)
    assert loaded.io_failed
    (defect,) = loaded.defects
    assert defect.path == f"{P}a@1.md"
    assert "could not be read" in defect.message


def test_missing_store_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_store(tmp_path / "nowhere")
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        load_store(tmp_path / "file")


def test_copy_of_example_with_new_revision_turns_dependents_stale(tmp_path: Path) -> None:
    store = tmp_path / "notes"
    shutil.copytree(EXAMPLE, store)
    write(store, f"{P}iid_sample@2.md", {**axiom("iid_sample", 2), "statement": "exchangeable"})
    notes = load_store(store).store()
    for name in ("mean_unbiased", "mean_variance", "normal_interval"):
        assert notes.standing(P + name)[0] == "stale"
    assert notes.standing(P + "sample_mean") == ("grounded", [])


def test_expected_file_name() -> None:
    assert expected_file_name(axiom("a", 3)) == f"{P}a@3.md"
    assert expected_file_name({"id": "../x", "rev": 1}) is None
    assert expected_file_name({"id": P + "a", "rev": True}) is None
    assert expected_file_name({"id": P + "a\n", "rev": 1}) is None
