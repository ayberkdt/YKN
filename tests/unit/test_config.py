"""``[tool.ykn]`` configuration (architecture/02_sdk_design.md, SSS-SEC-004)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from ykn._core.config import (
    ConfigError,
    ProjectConfig,
    load_config,
    project_path,
    with_settings,
)


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "pyproject.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_full_table_is_read(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        """
[tool.ykn]
roots = ["src/pkg"]
decorator-modules = ["_scimeta"]
sidecars = ["science/*.method.json"]
references = ["bibliography/references.json"]
policy = "release"
public-manifest = "api_snapshot.json"
notes = "notes"
catalog = ".science/catalog.json"
""",
    )
    config = load_config(path)
    assert config == ProjectConfig(
        root=tmp_path,
        source=path,
        declared=True,
        roots=("src/pkg",),
        decorator_modules=("_scimeta",),
        sidecars=("science/*.method.json",),
        references=("bibliography/references.json",),
        policy="release",
        public_manifest="api_snapshot.json",
        notes="notes",
        catalog=".science/catalog.json",
    )


def test_missing_file_or_table_gives_the_defaults(tmp_path: Path) -> None:
    assert load_config(cwd=tmp_path) == ProjectConfig(root=tmp_path)
    write(tmp_path, "[project]\nname = 'x'\n")
    config = load_config(cwd=tmp_path)
    assert config.references == ()
    assert config.policy == "development"
    assert config.source == tmp_path / "pyproject.toml"


def test_the_old_table_name_is_not_read_but_warned(tmp_path: Path) -> None:
    path = write(tmp_path, '[tool.scievidence]\nreferences = ["refs.json"]\n')
    config = load_config(path)
    assert config.references == ()
    assert any("[tool.ykn]" in w for w in config.warnings)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ('[tool.ykn]\nreference = ["x.json"]\n', "unknown key"),
        ('[tool.ykn]\nreferences = "x.json"\n', "list of nonempty strings"),
        ("[tool.ykn]\nreferences = [1]\n", "list of nonempty strings"),
        ('[tool.ykn]\npolicy = "strict"\n', "policy"),
        ("[tool.ykn]\npolicy = 1\n", "nonempty string"),
        ('[tool.ykn]\nreferences = ["/etc/passwd"]\n', "relative"),
        ('[tool.ykn]\nreferences = ["../outside.json"]\n', "may not leave"),
        ('[tool.ykn]\nsidecars = ["science/../../x/*.json"]\n', "may not leave"),
        ('[tool.ykn]\nreferences = ["C:\\\\refs.json"]\n', "relative"),
        ('[tool.ykn]\nnotes = "~/notes"\n', "relative"),
        ('[tool.ykn]\ncatalog = "../catalog.json"\n', "may not leave"),
        ('[tool.ykn]\nreferences = [" x.json"]\n', "surrounding spaces"),
        ("[tool.ykn\n", "not valid TOML"),
        ('tool = "x"\n', "not a table"),
        ('[tool]\nykn = "x"\n', "not a table"),
    ],
)
def test_malformed_configuration_is_refused(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config(write(tmp_path, body))


def test_an_explicit_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.toml")


def test_oversized_configuration_is_refused(tmp_path: Path) -> None:
    path = write(tmp_path, "# " + "x" * (1024 * 1024) + "\n")
    with pytest.raises(ConfigError, match="larger than"):
        load_config(path)


@pytest.mark.usefixtures("symlink_support")
def test_project_path_refuses_links_out_of_the_project(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "secret.json").write_text("[]", encoding="utf-8")
    (root / "link.json").symlink_to(tmp_path / "secret.json")
    with pytest.raises(ConfigError, match="leaves the project"):
        project_path(root, "link.json")


def test_project_path_accepts_a_local_file(tmp_path: Path) -> None:
    assert project_path(tmp_path, "inside.json") == tmp_path / "inside.json"


def test_runs_key_is_a_relative_path(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, '[tool.ykn]\nruns = "out/runs"\n'))
    assert config.runs == "out/runs"
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, '[tool.ykn]\nruns = "/abs/runs"\n'))
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, "[tool.ykn]\nruns = 3\n"))


@pytest.mark.parametrize(
    ("text", "declared"),
    [
        ("[tool.ykn]\n", True),
        ("[tool]\nykn = {}\n", True),
        ("tool.ykn.policy = 'release'\n", True),
        ("  [ tool . ykn ]\n", True),
        ("[tool.other]\ntext = '''\n[tool.ykn]\n'''\n", False),
        ("", False),
    ],
)
def test_whether_the_file_has_the_table(tmp_path: Path, text: str, declared: bool) -> None:
    assert not load_config(cwd=tmp_path).declared
    (tmp_path / "pyproject.toml").write_text(text, encoding="utf-8")
    assert load_config(cwd=tmp_path).declared is declared


# --- writing the settings ----------------------------------------------------------------------

WANTED = {"roots": ["src"], "claims": ["claims/*.claim.json"]}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[project]\nname = 'x'",
        "[project]\nname = 'x'\n",
        "[project]\r\nname = 'x'\r\n",
        "[tool.ykn]\n",
        "[tool.ykn]",
        "  [ tool . ykn ]  # ours\npolicy = 'development'\n\n[tool.black]\nline-length = 9\n",
        "[tool.ykn]\r\nroots = ['lib']\r\n[tool.other]\r\nx = 1\r\n",
        "[tool.ruff]\nx = 1\n# [tool.ykn]\n",
        "[tool.other]\ntext = '''\n[tool.yknx]\n'''\n",
    ],
)
def test_settings_are_added_and_nothing_else_changes(text: str) -> None:
    after, added = with_settings(text, WANTED)
    before, now = tomllib.loads(text), tomllib.loads(after)
    table = now["tool"].pop("ykn")
    assert table == {**WANTED, **before.get("tool", {}).pop("ykn", {})}
    assert (now["tool"] or None) == (before.pop("tool", None) or None)
    del now["tool"]
    assert now == before
    # the lines that were there are there, in their order and with their ends
    lines = iter(after.splitlines(keepends=True))
    assert all(any(kept.startswith(line) for kept in lines) for line in text.splitlines(True))
    if "\r\n" in text:
        assert after.count("\n") == after.count("\r\n")
    assert with_settings(after, WANTED) == (after, [])
    assert set(added) <= set(WANTED)


@pytest.mark.parametrize(
    "text",
    [
        "tool.ykn.policy = 'development'\n",
        "[tool]\nykn = { policy = 'development' }\n",
        "[tool.other]\ntext = '''\n[tool.ykn]\n'''\n[tool]\nykn.policy = 'development'\n",
    ],
)
def test_settings_that_cannot_be_added_are_told(text: str) -> None:
    with pytest.raises(ValueError, match=r"add this to \[tool.ykn\] of pyproject.toml.*roots = "):
        with_settings(text, WANTED)


def test_a_file_that_is_no_toml_is_not_touched() -> None:
    with pytest.raises(ValueError, match=r"pyproject\.toml cannot be read"):
        with_settings("[tool.ykn\n", WANTED)
