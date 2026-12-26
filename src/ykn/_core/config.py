"""Project configuration from the ``[tool.ykn]`` table of ``pyproject.toml``.

architecture/02_sdk_design.md (section on configuration) writes the table as
``[tool.scievidence]``; the package is named ``ykn`` (ADR-0007), so the table
read here is ``[tool.ykn]``. A ``[tool.scievidence]`` table is not read; its
presence only produces a warning. There is no separate configuration file.

Keys (all optional):

=========================  ======  ==========================================================
key                        type    meaning
=========================  ======  ==========================================================
``roots``                  [str]   source roots to scan (static catalog, phase P2)
``decorator-modules``      [str]   module names the decorators come from (P2 scanner)
``sidecars``               [str]   glob patterns of M0 method sidecars (``*.method.json``)
``references``             [str]   reference store files (JSON arrays of references)
``policy``                 str     ``development`` (default) or ``release``
``public-manifest``        str     public API snapshot (P2)
``notes``                  str     note store directory (YKN addition, M1-M3)
``catalog``                str     catalog file (P2; default ``.science/catalog.json``)
``evidence``               str     evidence log directory (P3; default ``.science/evidence``)
``claims``                 [str]   glob patterns of claim files (P3; ``*.claims.json``)
``compositions``           [str]   glob patterns of composition documents (ADR-0029)
``doubts``                 [str]   glob patterns of recorded doubts (ADR-0030)
``theories``               [str]   theory files, or directories with them (ADR-0045)
``reviewers``              [str]   names of independent reviewers (P3; not paths)
``runs``                   str     recorded run directory (P4; default ``.science/runs``)
``static-dependencies``    bool    add the static call closure of each implementation to
                                   the subject revision (default ``false``; P3, experimental;
                                   turning it on makes earlier evidence ``stale``)
``accepted-common-causes`` [str]   dependencies shared by a method and its oracle that the
                                   owner accepts (ADR-0023; names, not paths)
``withdrawn-assumptions``  [str]   shared dependencies or condition ids no longer held: a
                                   passing record that rests on one does not count (ADR-0023)
=========================  ======  ==========================================================

An unknown key or a value of the wrong type is a :class:`ConfigError`, so a
typo never silently disables a check. Every path is relative to the directory
of the configuration file and may not leave it (SSS-SEC-004): absolute paths,
``..`` parts and drive letters are refused here, and resolved paths are
checked again by :func:`project_path`.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Final

__all__ = [
    "CONFIG_FILE",
    "DEFAULT_CATALOG",
    "MAX_CONFIG_BYTES",
    "POLICIES",
    "ConfigError",
    "ProjectConfig",
    "assumption_key",
    "check_relative",
    "load_config",
    "project_path",
    "with_settings",
]

#: The configuration file looked up in the working directory.
CONFIG_FILE: Final = "pyproject.toml"
#: Where ``catalog build`` writes and the queries look, relative to the project.
DEFAULT_CATALOG: Final = ".science/catalog.json"
#: Largest configuration file read, in bytes.
MAX_CONFIG_BYTES: Final = 1024 * 1024
#: The two policies of architecture/02_sdk_design.md.
POLICIES: Final = ("development", "release")
#: Most entries in one list-valued key.
MAX_LIST: Final = 256

_LIST_KEYS: Final = (
    "roots",
    "decorator-modules",
    "sidecars",
    "references",
    "claims",
    "compositions",
    "doubts",
    "theories",
    "reviewers",
    "accepted-common-causes",
    "withdrawn-assumptions",
)
_STR_KEYS: Final = ("policy", "public-manifest", "notes", "catalog", "evidence", "runs")
_BOOL_KEYS: Final = ("static-dependencies",)
_PATH_KEYS: Final = (
    "roots",
    "sidecars",
    "references",
    "public-manifest",
    "notes",
    "catalog",
    "evidence",
    "claims",
    "compositions",
    "doubts",
    "theories",
    "runs",
)


class ConfigError(ValueError):
    """The configuration is malformed (a usage error, exit code 2)."""


@dataclass(frozen=True)
class ProjectConfig:
    """The validated ``[tool.ykn]`` table.

    ``root`` is the directory every path is relative to; ``source`` is the
    file read, or ``None`` when no configuration file exists; ``declared``
    says whether that file has the table.
    """

    root: Path
    source: Path | None = None
    declared: bool = False
    roots: tuple[str, ...] = ()
    decorator_modules: tuple[str, ...] = ("_scimeta",)
    sidecars: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    policy: str = "development"
    public_manifest: str | None = None
    notes: str | None = None
    catalog: str | None = None
    evidence: str | None = None
    claims: tuple[str, ...] = ()
    compositions: tuple[str, ...] = ()
    doubts: tuple[str, ...] = ()
    theories: tuple[str, ...] = ()
    reviewers: tuple[str, ...] = ()
    runs: str | None = None
    static_dependencies: bool = False
    accepted_common_causes: tuple[str, ...] = ()
    withdrawn_assumptions: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)


def assumption_key(name: str) -> str:
    """The form in which two spellings of one assumption are equal (ADR-0023).

    Case and spacing are ignored: ``"LAPACK dpotrf"`` and ``"lapack  dpotrf"`` are one cause.
    """
    return " ".join(name.split()).casefold()


def check_relative(key: str, text: str) -> str:
    if not text.strip() or text != text.strip():
        raise ConfigError(f"[tool.ykn] {key}: paths must be nonempty without surrounding spaces")
    if "\x00" in text:
        raise ConfigError(f"[tool.ykn] {key}: NUL in path {text!r}")
    posix, windows = PurePosixPath(text), PureWindowsPath(text)
    if posix.is_absolute() or windows.is_absolute() or windows.drive or text.startswith("~"):
        raise ConfigError(f"[tool.ykn] {key}: path must be relative to the project: {text!r}")
    if ".." in posix.parts or ".." in windows.parts:
        raise ConfigError(f"[tool.ykn] {key}: path may not leave the project: {text!r}")
    return text


def project_path(root: Path, relative: str) -> Path:
    """Return ``root / relative`` after checking that it stays inside ``root``.

    The check is repeated on the resolved path, so a symbolic link that points
    out of the project is refused as well (:class:`ConfigError`).
    """
    check_relative("path", relative)
    path = root / relative
    base = root.resolve()
    resolved = path.resolve()
    if resolved != base and base not in resolved.parents:
        raise ConfigError(f"path leaves the project: {relative!r}")
    return path


def _validate(
    table: dict[str, Any], root: Path, source: Path | None, warns: list[str]
) -> ProjectConfig:
    unknown = sorted(set(table) - {*_LIST_KEYS, *_STR_KEYS, *_BOOL_KEYS})
    if unknown:
        raise ConfigError(f"[tool.ykn]: unknown key(s) {unknown}")
    values: dict[str, Any] = {}
    for key in _LIST_KEYS:
        if key not in table:
            continue
        items = table[key]
        if not isinstance(items, list) or not all(isinstance(i, str) and i for i in items):
            raise ConfigError(f"[tool.ykn] {key}: expected a list of nonempty strings")
        if len(items) > MAX_LIST:
            raise ConfigError(f"[tool.ykn] {key}: more than {MAX_LIST} entries")
        if key in _PATH_KEYS:
            items = [check_relative(key, i) for i in items]
        values[key.replace("-", "_")] = tuple(items)
    for key in _STR_KEYS:
        if key not in table:
            continue
        value = table[key]
        if not isinstance(value, str) or not value:
            raise ConfigError(f"[tool.ykn] {key}: expected a nonempty string")
        if key == "policy" and value not in POLICIES:
            raise ConfigError(f"[tool.ykn] policy: expected one of {list(POLICIES)}, not {value!r}")
        if key in _PATH_KEYS:
            check_relative(key, value)
        values[key.replace("-", "_")] = value
    for key in _BOOL_KEYS:
        if key not in table:
            continue
        if not isinstance(table[key], bool):
            raise ConfigError(f"[tool.ykn] {key}: expected true or false")
        values[key.replace("-", "_")] = table[key]
    held = {assumption_key(n) for n in values.get("accepted_common_causes", ())}
    both = [n for n in values.get("withdrawn_assumptions", ()) if assumption_key(n) in held]
    if both or "" in held or "" in map(assumption_key, values.get("withdrawn_assumptions", ())):
        raise ConfigError(
            "[tool.ykn] accepted-common-causes, withdrawn-assumptions: names are not blank and "
            f"no name is in both lists{f' ({both[0]!r})' if both else ''}"
        )
    return ProjectConfig(root=root, source=source, warnings=tuple(warns), **values)


def load_config(path: Path | None = None, *, cwd: Path | None = None) -> ProjectConfig:
    """Read ``[tool.ykn]`` from ``path``, or from ``pyproject.toml`` in ``cwd``.

    Without ``path`` and without a ``pyproject.toml`` the configuration is
    empty and rooted at ``cwd``. An explicit ``path`` that does not exist is
    a :class:`ConfigError`; a file that exists but cannot be read raises
    :class:`OSError` (the caller reports that the operation did not complete).
    """
    base = Path.cwd() if cwd is None else cwd
    if path is None:
        candidate = base / CONFIG_FILE
        if not candidate.is_file():
            return ProjectConfig(root=base)
        path = candidate
    elif not path.is_file():
        raise ConfigError(f"configuration file not found: {path}")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise ConfigError(f"configuration file is larger than {MAX_CONFIG_BYTES} bytes: {path}")
    data = path.read_bytes()
    try:
        document = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"{path}: not valid TOML: {exc}") from None
    tool = document.get("tool", {})
    if not isinstance(tool, dict):
        raise ConfigError(f"{path}: [tool] is not a table")
    warns: list[str] = []
    if "scievidence" in tool and "ykn" not in tool:
        warns.append(f"{path.name}: [tool.scievidence] is not read; the table is [tool.ykn]")
    table = tool.get("ykn", {})
    if not isinstance(table, dict):
        raise ConfigError(f"{path}: [tool.ykn] is not a table")
    return replace(_validate(table, path.parent, path, warns), declared="ykn" in tool)


_TABLE: Final = re.compile(r"^[ \t]*\[[ \t]*tool[ \t]*\.[ \t]*ykn[ \t]*\][ \t]*(#.*)?\r?$", re.M)


def with_settings(text: str, wanted: Mapping[str, Any]) -> tuple[str, list[str]]:
    """``pyproject.toml`` with the keys of ``wanted`` that ``[tool.ykn]`` lacks, and those keys.

    Everything else stays as it is, to the byte. :class:`ValueError` when the file is no TOML or
    writes the table in a form that a line cannot be added to.
    """
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{CONFIG_FILE} cannot be read: {exc}") from None
    tool = before.get("tool", {})
    table = tool.get("ykn") if isinstance(tool, dict) else None
    missing = {key: value for key, value in wanted.items() if key not in (table or {})}
    if not missing:
        return text, []
    end = "\r\n" if "\r\n" in text else "\n"
    lines = [f"{key} = {json.dumps(value)}" for key, value in missing.items()]
    if table is None:
        gap = "" if not text else end if text.endswith("\n") else end * 2
        after = text + gap + end.join(["[tool.ykn]", *lines, ""])
    elif header := _TABLE.search(text):
        at = header.end() - text[: header.end()].endswith("\r")
        after = text[:at] + "".join(end + line for line in lines) + text[at:]
    else:
        after = text
    try:
        done = tomllib.loads(after) == {
            **before,
            "tool": {**tool, "ykn": {**(table or {}), **missing}},
        }
    except tomllib.TOMLDecodeError:
        done = False
    if not done:
        said = "; ".join(lines)
        raise ValueError(f"add this to [tool.ykn] of {CONFIG_FILE}, then run this again: {said}")
    return after, list(missing)
