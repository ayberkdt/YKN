"""Is the Git work tree clean? Read from ``.git`` directly; no process is spawned.

The ``release`` policy refuses a dirty work tree (architecture/02_sdk_design.md),
because evidence recorded against files that are not committed cannot be tied
to a revision anyone else can check out. This module answers the question by
reading the repository files with the standard library (``zlib``, ``hashlib``,
``struct``) instead of running ``git status``: a library layer that never
starts a process is easier to reason about, and it does not depend on a
``git`` executable being on the ``PATH``.

What makes a tree **dirty** here, as in ``git status``:

1. a merge, rebase, cherry-pick or revert in progress;
2. an unmerged index entry, or an entry added with ``--intent-to-add``;
3. a staged change: the index differs from the tree of ``HEAD`` (paths, modes
   or blob ids), or ``HEAD`` has no commit yet while the index is not empty;
4. an unstaged change: a tracked file is missing, changed its content or its
   executable bit (when ``core.fileMode`` is on), or a symbolic link changed
   its target. A file whose size and modification time equal those recorded
   in the index, and which is older than the index file, is taken as
   unchanged, as Git does; any other file is converted as ``git add`` would
   convert it (line ends, below), hashed (``blob <size>\\0`` + bytes, SHA-1)
   and compared with the index;
5. an untracked file that no ignore rule covers: rules from every
   ``.gitignore`` in the tree, ``.git/info/exclude``, and
   ``$XDG_CONFIG_HOME/git/ignore`` (default ``~/.config/git/ignore``).

The answer is **unknown** (and the ``release`` policy treats unknown as not
clean) when the directory is not inside a Git work tree, or the repository
uses a feature this reader does not implement: SHA-256 object names, a split
or sparse index, an index version other than 2 to 4, an object it cannot find
or parse, or more than :data:`MAX_FILES` files.

Line ends. Before hashing, the clean conversion of Git's ``convert.c`` is
applied: with ``core.autocrlf`` ``true`` or ``input``, or the attribute
``text=auto``, a file Git guesses to be text (no lone CR, no NUL, few control
bytes) has CRLF turned into LF, unless the blob in the index already holds a
CRLF (Git's "safer autocrlf"); with ``text``, ``eol=lf``, ``eol=crlf`` or the
deprecated ``crlf`` attribute every CRLF becomes LF; ``-text`` and ``binary``
turn conversion off. Attributes are read from the system file (``etc``
beside the ``git`` found on ``PATH``), the global file (``core.attributesFile``
or ``$XDG_CONFIG_HOME/git/attributes``), every ``.gitattributes`` on the
path and ``info/attributes``, in Git's order of precedence, with
``core.ignoreCase``. ``core.autocrlf`` is read from the system, global,
repository and worktree configuration files and ``GIT_CONFIG_COUNT``
(``GIT_CONFIG_SYSTEM``, ``GIT_CONFIG_NOSYSTEM`` and ``GIT_CONFIG_GLOBAL`` are
honoured).

Known differences from ``git status``, all in the conservative direction (a
clean tree may be reported dirty, never the reverse, except where noted):
``filter``, ``ident``, ``working-tree-encoding`` and user-defined attribute
macros are not applied, so a file that uses one and whose raw bytes differ
from the index reads as modified (identical raw bytes read as unchanged,
which Git may judge otherwise: not conservative); a configuration file with an ``include``, or a
``GIT_CONFIG_PARAMETERS`` variable, makes ``core.autocrlf`` count as
``false`` (raw bytes are compared, which is never less strict than the
automatic conversion); quoted attribute patterns are skipped (not
conservative when such a pattern sets ``text``); the
configuration is read with this process's environment, so a ``git`` run with
another environment (another ``HOME`` or system file) may convert
differently, in either direction; ``core.excludesFile`` set in a user's configuration file is not
read, so files ignored only there read as untracked; submodule contents are
not inspected (a submodule's recorded commit is compared between index and
``HEAD`` only).
"""

from __future__ import annotations

import bisect
import hashlib
import mmap
import os
import re
import shutil
import stat
import struct
import zlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

__all__ = ["MAX_FILES", "GitReadError", "WorkTreeState", "work_tree_state"]

#: Most files looked at (tracked plus untracked) before the answer becomes unknown.
MAX_FILES: Final = 200_000

_SHA: Final = re.compile(r"^[0-9a-f]{40}$")
_GITLINK: Final = 0o160000
_SYMLINK: Final = 0o120000
_TREE: Final = 0o040000


class GitReadError(Exception):
    """The repository uses something this reader does not implement, or is corrupt."""


@dataclass(frozen=True)
class WorkTreeState:
    """``status`` is ``clean``, ``dirty`` or ``unknown``; ``reasons`` say why (at most 20)."""

    status: str
    reasons: tuple[str, ...]
    head: str | None
    top: str | None

    def to_dict(self) -> dict[str, object]:
        return {"status": self.status, "reasons": list(self.reasons), "head": self.head}


# --- repository discovery and refs -----------------------------------------------------


def _find_git(start: Path) -> tuple[Path, Path] | None:
    """``(work tree top, git dir)`` of the repository containing ``start``."""
    current = start.resolve()
    for candidate in (current, *current.parents):
        marker = candidate / ".git"
        if marker.is_dir():
            return candidate, marker
        if marker.is_file():
            text = marker.read_text(encoding="utf-8", errors="replace").strip()
            if not text.startswith("gitdir:"):
                raise GitReadError(".git file without a gitdir line")
            target = Path(text[len("gitdir:") :].strip())
            git_dir = target if target.is_absolute() else (candidate / target)
            return candidate, git_dir.resolve()
    return None


def _common_dir(git_dir: Path) -> Path:
    pointer = git_dir / "commondir"
    if pointer.is_file():
        text = pointer.read_text(encoding="utf-8").strip()
        target = Path(text)
        return (target if target.is_absolute() else git_dir / target).resolve()
    return git_dir


def _config_flags(common: Path) -> tuple[bool, bool]:
    """``(core.fileMode, sha256 object format)`` from the repository configuration."""
    file_mode, sha256 = True, False
    path = common / "config"
    if not path.is_file():
        return file_mode, sha256
    section = ""
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("["):
            section = line.strip("[]").split()[0].lower() if line.strip("[]").split() else ""
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().lower(), value.strip().lower()
        if section == "core" and key == "filemode":
            file_mode = value in ("true", "yes", "on", "1", "")
        if section == "extensions" and key == "objectformat" and value == "sha256":
            sha256 = True
    return file_mode, sha256


def _resolve_ref(common: Path, git_dir: Path, ref: str, depth: int = 0) -> str | None:
    if depth > 8:
        raise GitReadError(f"symbolic reference loop at {ref}")
    for base in (git_dir, common):
        path = base / ref
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if text.startswith("ref:"):
                return _resolve_ref(common, git_dir, text[4:].strip(), depth + 1)
            if _SHA.fullmatch(text):
                return text
            raise GitReadError(f"reference {ref} is not an object name")
    packed = common / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            if line.startswith(("#", "^")) or " " not in line:
                continue
            sha, name = line.split(" ", 1)
            if name.strip() == ref and _SHA.fullmatch(sha):
                return sha
    return None  # an unborn branch


def _head(common: Path, git_dir: Path) -> str | None:
    text = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    if text.startswith("ref:"):
        return _resolve_ref(common, git_dir, text[4:].strip())
    if _SHA.fullmatch(text):
        return text
    raise GitReadError("HEAD is neither a reference nor an object name")


# --- objects -------------------------------------------------------------------------------


class _Pack:
    def __init__(self, idx: Path, pack: Path) -> None:
        data = idx.read_bytes()
        if data[:4] != b"\xfftOc" or struct.unpack(">I", data[4:8])[0] != 2:
            raise GitReadError(f"{idx.name}: only pack index version 2 is read")
        fanout = struct.unpack(">256I", data[8 : 8 + 1024])
        count = fanout[-1]
        base = 8 + 1024
        self.names = [data[base + 20 * i : base + 20 * (i + 1)] for i in range(count)]
        offsets_at = base + 20 * count + 4 * count
        large_at = offsets_at + 4 * count
        self.offsets: list[int] = []
        for i in range(count):
            (value,) = struct.unpack(">I", data[offsets_at + 4 * i : offsets_at + 4 * i + 4])
            if value & 0x80000000:
                index = value & 0x7FFFFFFF
                (value,) = struct.unpack(
                    ">Q", data[large_at + 8 * index : large_at + 8 * index + 8]
                )
            self.offsets.append(value)
        self.path = pack

    def find(self, name: bytes) -> int | None:
        at = bisect.bisect_left(self.names, name)
        if at < len(self.names) and self.names[at] == name:
            return self.offsets[at]
        return None


def _inflate(view: mmap.mmap | bytes, start: int) -> bytes:
    stream = zlib.decompressobj()
    out = bytearray()
    position = start
    while not stream.eof:
        chunk = view[position : position + 65536]
        if not chunk:
            raise GitReadError("truncated compressed object")
        out += stream.decompress(chunk)
        position += len(chunk)
    return bytes(out)


def _apply_delta(base: bytes, delta: bytes) -> bytes:
    def varint(at: int) -> tuple[int, int]:
        value, shift = 0, 0
        while True:
            byte = delta[at]
            at += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                return value, at

    source_size, at = varint(0)
    target_size, at = varint(at)
    if source_size != len(base):
        raise GitReadError("delta base has the wrong size")
    out = bytearray()
    while at < len(delta):
        op = delta[at]
        at += 1
        if op & 0x80:
            offset = size = 0
            for bit in range(4):
                if op & (1 << bit):
                    offset |= delta[at] << (8 * bit)
                    at += 1
            for bit in range(3):
                if op & (1 << (4 + bit)):
                    size |= delta[at] << (8 * bit)
                    at += 1
            out += base[offset : offset + (size or 0x10000)]
        elif op:
            out += delta[at : at + op]
            at += op
        else:
            raise GitReadError("invalid delta opcode")
    if len(out) != target_size:
        raise GitReadError("delta result has the wrong size")
    return bytes(out)


class _Objects:
    _TYPES: Final = {1: "commit", 2: "tree", 3: "blob", 4: "tag"}

    def __init__(self, common: Path) -> None:
        self.dirs = [common / "objects"]
        alternates = common / "objects" / "info" / "alternates"
        if alternates.is_file():
            for line in alternates.read_text(encoding="utf-8").splitlines():
                if line.strip() and not line.startswith("#"):
                    target = Path(line.strip())
                    self.dirs.append(
                        target if target.is_absolute() else common / "objects" / target
                    )
        self.packs: list[_Pack] = []
        for directory in self.dirs:
            pack_dir = directory / "pack"
            if pack_dir.is_dir():
                for idx in sorted(pack_dir.glob("*.idx")):
                    pack = idx.with_suffix(".pack")
                    if pack.is_file():
                        self.packs.append(_Pack(idx, pack))

    def read(self, sha: str, depth: int = 0) -> tuple[str, bytes]:
        if depth > 64:
            raise GitReadError("delta chain too deep")
        for directory in self.dirs:
            loose = directory / sha[:2] / sha[2:]
            if loose.is_file():
                raw = zlib.decompress(loose.read_bytes())
                header, _, body = raw.partition(b"\0")
                kind = header.split(b" ", 1)[0].decode("ascii")
                return kind, body
        name = bytes.fromhex(sha)
        for pack in self.packs:
            offset = pack.find(name)
            if offset is not None:
                return self._read_packed(pack, offset, depth)
        raise GitReadError(f"object {sha} not found")

    def _read_packed(self, pack: _Pack, offset: int, depth: int) -> tuple[str, bytes]:
        with (
            pack.path.open("rb") as handle,
            mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as view,
        ):
            return self._at(pack, view, offset, depth)

    def _at(self, pack: _Pack, view: mmap.mmap, offset: int, depth: int) -> tuple[str, bytes]:
        if depth > 64:
            raise GitReadError("delta chain too deep")
        byte = view[offset]
        kind = (byte >> 4) & 7
        position = offset + 1
        while byte & 0x80:
            byte = view[position]
            position += 1
        if kind in self._TYPES:
            return self._TYPES[kind], _inflate(view, position)
        if kind == 6:  # OFS_DELTA
            byte = view[position]
            position += 1
            distance = byte & 0x7F
            while byte & 0x80:
                byte = view[position]
                position += 1
                distance = ((distance + 1) << 7) | (byte & 0x7F)
            base_kind, base = self._at(pack, view, offset - distance, depth + 1)
            return base_kind, _apply_delta(base, _inflate(view, position))
        if kind == 7:  # REF_DELTA
            base_sha = view[position : position + 20].hex()
            base_kind, base = self.read(base_sha, depth + 1)
            return base_kind, _apply_delta(base, _inflate(view, position + 20))
        raise GitReadError(f"unknown packed object type {kind}")

    def tree_entries(self, sha: str, prefix: str = "") -> Iterator[tuple[str, int, str]]:
        kind, body = self.read(sha)
        if kind != "tree":
            raise GitReadError(f"{sha} is a {kind}, not a tree")
        at = 0
        while at < len(body):
            space = body.index(b" ", at)
            nul = body.index(b"\0", space)
            mode = int(body[at:space], 8)
            name = body[space + 1 : nul].decode("utf-8", errors="surrogateescape")
            child = body[nul + 1 : nul + 21].hex()
            at = nul + 21
            path = f"{prefix}{name}"
            if mode == _TREE:
                yield from self.tree_entries(child, path + "/")
            else:
                yield path, mode, child

    def head_tree(self, commit: str) -> dict[str, tuple[int, str]]:
        kind, body = self.read(commit)
        while kind == "tag":
            target = body.split(b"\n", 1)[0].split(b" ", 1)[1].decode("ascii")
            kind, body = self.read(target)
        if kind != "commit" or not body.startswith(b"tree "):
            raise GitReadError("HEAD does not name a commit")
        tree = body[5:45].decode("ascii")
        return {path: (mode, sha) for path, mode, sha in self.tree_entries(tree)}


# --- the index -------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Entry:
    path: str
    mode: int
    sha: str
    size: int
    mtime: tuple[int, int]
    ctime: tuple[int, int]
    ino: int
    stage: int
    skip_worktree: bool
    intent_to_add: bool


def _read_index(path: Path) -> tuple[list[_Entry], int]:
    if not path.is_file():
        return [], 0
    data = path.read_bytes()
    mtime = path.stat().st_mtime_ns
    if len(data) < 12 + 20 or data[:4] != b"DIRC":
        raise GitReadError("the index file is malformed")
    if hashlib.sha1(data[:-20]).digest() != data[-20:]:  # Git's own checksum
        raise GitReadError("the index checksum does not match")
    version, count = struct.unpack(">II", data[4:12])
    if version not in (2, 3, 4):
        raise GitReadError(f"index version {version} is not read")
    entries: list[_Entry] = []
    at = 12
    previous = b""
    for _ in range(count):
        start = at
        fields = struct.unpack(">10I", data[at : at + 40])
        ctime_s, ctime_ns, mtime_s, mtime_ns, _, ino, mode, _, _, size = fields
        sha = data[at + 40 : at + 60].hex()
        (flags,) = struct.unpack(">H", data[at + 60 : at + 62])
        at += 62
        extended = 0
        if flags & 0x4000:
            if version < 3:
                raise GitReadError("extended index flags in a version 2 index")
            (extended,) = struct.unpack(">H", data[at : at + 2])
            at += 2
        if version == 4:
            byte = data[at]
            at += 1
            strip = byte & 0x7F
            while byte & 0x80:  # the offset encoding of OFS_DELTA
                byte = data[at]
                at += 1
                strip = ((strip + 1) << 7) | (byte & 0x7F)
            nul = data.index(b"\0", at)
            name = previous[: len(previous) - strip] + data[at:nul]
            at = nul + 1
        else:
            nul = data.index(b"\0", at)
            name = data[at:nul]
            at = start + ((nul - start) // 8 + 1) * 8
        previous = name
        if stat.S_IFMT(mode) == stat.S_IFDIR:
            raise GitReadError("a sparse index is not read")
        entries.append(
            _Entry(
                path=name.decode("utf-8", errors="surrogateescape"),
                mode=mode,
                sha=sha,
                size=size,
                mtime=(mtime_s, mtime_ns),
                ctime=(ctime_s, ctime_ns),
                ino=ino,
                stage=(flags >> 12) & 3,
                skip_worktree=bool(extended & 0x4000),
                intent_to_add=bool(extended & 0x2000),
            )
        )
    while at + 8 <= len(data) - 20:
        signature = data[at : at + 4]
        (length,) = struct.unpack(">I", data[at + 4 : at + 8])
        if signature in (b"link", b"sdir"):
            raise GitReadError("a split or sparse index is not read")
        at += 8 + length
    return entries, mtime


# --- ignore rules ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Rule:
    base: str  # directory of the ignore file, relative to the top, "" for the top
    regex: re.Pattern[str]
    negate: bool
    directory_only: bool


def _glob_regex(pattern: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            out.append("/.*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif char == "*":
            out.append("[^/]*")
            i += 1
        elif char == "?":
            out.append("[^/]")
            i += 1
        elif char == "[":
            end = pattern.find("]", i + 2)
            if end == -1:
                out.append(re.escape(char))
                i += 1
            else:
                body = pattern[i + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body.replace("\\", "\\\\") + "]")
                i = end + 1
        elif char == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
        else:
            out.append(re.escape(char))
            i += 1
    return "".join(out)


def _parse_rules(text: str, base: str) -> list[_Rule]:
    rules: list[_Rule] = []
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        while line.endswith(" ") and not line.endswith("\\ "):
            line = line[:-1]
        if not line or line.startswith("#"):
            continue
        negate = line.startswith("!")
        if negate or line.startswith("\\!") or line.startswith("\\#"):
            line = line[1:]
        directory_only = line.endswith("/")
        line = line.rstrip("/")
        if not line:
            continue
        anchored = "/" in line
        line = line.lstrip("/")
        body = _glob_regex(line)
        regex = re.compile(("" if anchored else "(?:.*/)?") + body + "$", re.DOTALL)
        rules.append(_Rule(base, regex, negate, directory_only))
    return rules


def _ignored(rules: list[_Rule], path: str, is_dir: bool) -> bool:
    verdict = False
    for rule in rules:
        if rule.directory_only and not is_dir:
            continue
        if rule.base:
            if not path.startswith(rule.base + "/"):
                continue
            relative = path[len(rule.base) + 1 :]
        else:
            relative = path
        if rule.regex.fullmatch(relative):
            verdict = not rule.negate
    return verdict


def _global_excludes() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    path = Path(base) / "git" / "ignore"
    try:
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    except OSError:
        return ""


# --- configuration --------------------------------------------------------------------------

_YES: Final = frozenset({"true", "yes", "on", "1"})
_NO: Final = frozenset({"false", "no", "off", "0", ""})


def _config_value(raw: str) -> str:
    """The value of a configuration line: quotes removed, escapes read, comment dropped."""
    out: list[str] = []
    quoted = False
    i = 0
    while i < len(raw):
        char = raw[i]
        if char == '"':
            quoted = not quoted
        elif char == "\\" and i + 1 < len(raw):
            i += 1
            out.append({"n": "\n", "t": "\t", "b": "\b"}.get(raw[i], raw[i]))
        elif char in "#;" and not quoted:
            break
        else:
            out.append(char)
        i += 1
    return "".join(out).strip()


def _parse_config(text: str) -> tuple[list[tuple[str, str | None]], bool]:
    """``(section.key, value)`` pairs in file order (``None``: a bare key), and whether the

    file has an ``include`` or ``includeIf`` section, whose target this reader does not follow.
    """
    pairs: list[tuple[str, str | None]] = []
    includes = False
    section = ""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        while line.endswith("\\") and i + 1 < len(lines):  # a continued value
            i += 1
            line = line[:-1] + lines[i].strip()
        i += 1
        if line.startswith("["):
            end = line.find("]")
            if end == -1:
                continue
            header = line[1:end].strip()
            name, _, sub = header.partition(" ")
            name = name.lower()
            if "." in name and not sub:  # the deprecated [section.subsection] form
                name, _, sub = name.partition(".")
            section = name + ("." + sub.strip().strip('"') if sub.strip() else "")
            includes |= name in ("include", "includeif")
            line = line[end + 1 :].strip()
        if not line or line[0] in "#;":
            continue
        key, equals, value = line.partition("=")
        name = f"{section}.{key.strip().lower()}"
        pairs.append((name, _config_value(value) if equals else None))
    return pairs, includes


def _boolean(value: str | None) -> bool | None:
    if value is None:
        return True
    word = value.lower()
    return True if word in _YES else False if word in _NO else None


def _home(environ: Mapping[str, str]) -> Path:
    home = environ.get("HOME")
    return Path(home) if home and Path(home).is_dir() else Path(os.path.expanduser("~"))


def _xdg(environ: Mapping[str, str]) -> Path:
    base = environ.get("XDG_CONFIG_HOME")
    return Path(base) if base else _home(environ) / ".config"


def _system_etc(environ: Mapping[str, str]) -> Path | None:
    """The ``etc`` directory of the ``git`` on ``PATH`` (system configuration and attributes)."""
    found = shutil.which("git", path=environ.get("PATH"))
    if found is None:
        return None if os.name == "nt" else Path("/etc")
    here = Path(found).resolve().parent
    for base in (here, *list(here.parents)[:3]):
        if (base / "etc" / "gitconfig").is_file() or (base / "etc" / "gitattributes").is_file():
            return base / "etc"
    return None if os.name == "nt" else Path("/etc")


@dataclass(frozen=True)
class _Settings:
    """What line-end conversion needs from the configuration (module notes)."""

    autocrlf: str  # "true", "input" or "false"
    ignore_case: bool
    attribute_files: tuple[Path, ...]  # system and global attributes, lowest priority first


def _settings(common: Path, git_dir: Path, environ: Mapping[str, str]) -> _Settings:
    """Merge the configuration files Git reads, in its order of precedence.

    System (``GIT_CONFIG_SYSTEM``, or ``etc/gitconfig`` beside the ``git`` on
    ``PATH``; none with ``GIT_CONFIG_NOSYSTEM``), global (``GIT_CONFIG_GLOBAL``,
    or ``$XDG_CONFIG_HOME/git/config`` then ``~/.gitconfig``), the repository,
    the worktree (``config.worktree`` with ``extensions.worktreeConfig``), and
    ``GIT_CONFIG_COUNT`` entries. When a file has an include, or
    ``GIT_CONFIG_PARAMETERS`` is set, the value of ``core.autocrlf`` is not
    known and ``false`` is used: comparing raw bytes is never less strict than
    Git's automatic conversion (module notes).
    """
    etc = _system_etc(environ)
    files: list[Path] = []
    if (environ.get("GIT_CONFIG_NOSYSTEM") or "").lower() not in _YES:
        system = environ.get("GIT_CONFIG_SYSTEM")
        if system:
            files.append(Path(system))
        elif etc is not None:
            files.append(etc / "gitconfig")
    given = environ.get("GIT_CONFIG_GLOBAL")
    if given:
        files.append(Path(given))
    else:
        files += [_xdg(environ) / "git" / "config", _home(environ) / ".gitconfig"]
    files.append(common / "config")
    pairs: list[tuple[str, str | None]] = []
    uncertain = bool(environ.get("GIT_CONFIG_PARAMETERS"))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        except OSError:
            uncertain = True
            continue
        found, includes = _parse_config(text)
        pairs += found
        uncertain |= includes
    if any(k == "extensions.worktreeconfig" and _boolean(v) for k, v in pairs):
        worktree = git_dir / "config.worktree"
        if worktree.is_file():
            found, includes = _parse_config(worktree.read_text(encoding="utf-8", errors="replace"))
            pairs += found
            uncertain |= includes
    try:
        count = int(environ.get("GIT_CONFIG_COUNT") or "0")
        for n in range(count):
            pairs.append(
                (environ[f"GIT_CONFIG_KEY_{n}"].lower(), environ.get(f"GIT_CONFIG_VALUE_{n}", ""))
            )
    except (KeyError, ValueError):
        uncertain = True
    values = {key: value for key, value in pairs}  # the last one wins, as in Git
    autocrlf = "false"
    raw = values.get("core.autocrlf", "false")
    if raw is not None and raw.lower() == "input":
        autocrlf = "input"
    elif _boolean(raw):
        autocrlf = "true"
    ignore_case = bool(_boolean(values.get("core.ignorecase", "false")))
    attributes: list[Path] = []
    if etc is not None and (environ.get("GIT_ATTR_NOSYSTEM") or "").lower() not in _YES:
        attributes.append(etc / "gitattributes")
    global_attributes = values.get("core.attributesfile")
    if global_attributes:
        if global_attributes.startswith("~/"):
            attributes.append(_home(environ) / global_attributes[2:])
        else:
            attributes.append(Path(global_attributes))
    else:
        attributes.append(_xdg(environ) / "git" / "attributes")
    return _Settings("false" if uncertain else autocrlf, ignore_case, tuple(attributes))


# --- attributes and line-end conversion --------------------------------------------------------

#: Attributes whose conversion this reader does not apply (a changed file is reported modified).
_UNAPPLIED: Final = ("filter", "ident", "working-tree-encoding")
_BINARY_MACRO: Final = (("diff", False), ("merge", False), ("text", False))

_State = bool | str | None  # set, unset, a value, or unspecified (``!name``)


@dataclass(frozen=True)
class _AttrRule:
    base: str  # directory of the attributes file, relative to the top; "" for the top
    regex: re.Pattern[str]
    states: tuple[tuple[str, _State], ...]


def _parse_attributes(
    text: str, base: str, ignore_case: bool, macros: set[str], *, may_define: bool
) -> list[_AttrRule]:
    rules: list[_AttrRule] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if fields[0] == "[attr]" or fields[0].startswith("[attr]"):
            name = fields[0][len("[attr]") :] or (fields[1] if len(fields) > 1 else "")
            if may_define and name:
                macros.add(name)  # a macro this reader does not expand (module notes)
            continue
        pattern, tokens = fields[0], fields[1:]
        if pattern.startswith(("!", '"')) or pattern.endswith("/"):
            # Negative patterns are refused by Git; a directory pattern matches no file.
            # A quoted pattern is not read: no rule, so the raw bytes are compared.
            continue
        states: list[tuple[str, _State]] = []
        for token in tokens:
            if token.startswith("-"):
                states.append((token[1:], False))
            elif token.startswith("!"):
                states.append((token[1:], None))
            elif "=" in token:
                name, _, value = token.partition("=")
                states.append((name, value))
            else:
                states.append((token, True))
        anchored = "/" in pattern
        body = _glob_regex(pattern.lstrip("/"))
        flags = re.DOTALL | (re.IGNORECASE if ignore_case else 0)
        regex = re.compile(("" if anchored else "(?:.*/)?") + body + "$", flags)
        rules.append(_AttrRule(base, regex, tuple(states)))
    return rules


_CONTROL: Final = bytes([*range(32), 127])
_PRINTABLE_CONTROL: Final = bytes([8, 9, 12, 27])  # BS, HT, FF and ESC count as printable


def _text_is_binary(data: bytes) -> bool:
    """Git's guess (``convert_is_binary``): a lone CR, a NUL, or too many control bytes."""
    crlf = data.count(b"\r\n")
    if data.count(b"\r") != crlf or b"\0" in data:
        return True
    controls = len(data) - len(data.translate(None, _CONTROL))
    allowed = len(data) - len(data.translate(None, _PRINTABLE_CONTROL))
    line_ends = data.count(b"\n") + data.count(b"\r")
    nonprintable = controls - allowed - line_ends
    printable = len(data) - controls + allowed
    if data.endswith(b"\x1a"):
        nonprintable -= 1  # a trailing EOF character is not counted
    return (printable >> 7) < nonprintable


class _Filters:
    """The clean (check-in) conversion Git applies before hashing a work tree file.

    Implemented: ``core.autocrlf`` (``true``, ``input``), the ``text``, ``eol``
    and deprecated ``crlf`` attributes and the ``binary`` macro, read from the
    system and global attributes files, every ``.gitattributes`` on the path
    and ``info/attributes``. Not implemented: ``filter``, ``ident``,
    ``working-tree-encoding`` and user-defined macros; a file that uses one is
    compared as raw bytes, and reported modified when they differ.
    """

    def __init__(
        self, top: Path, common: Path, settings: _Settings, objects: _Objects | None
    ) -> None:
        self.top = top
        self.settings = settings
        self.objects = objects
        self.macros: set[str] = set()
        self.low: list[_AttrRule] = []
        for path in settings.attribute_files:
            self.low += self._read(path, "", may_define=True)
        self.high = self._read(common / "info" / "attributes", "", may_define=True)
        self.per_directory: dict[str, list[_AttrRule]] = {}

    def _read(self, path: Path, base: str, *, may_define: bool) -> list[_AttrRule]:
        try:
            if path.is_symlink() or not path.is_file():
                return []
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return _parse_attributes(
            text, base, self.settings.ignore_case, self.macros, may_define=may_define
        )

    def _directory(self, rel: str) -> list[_AttrRule]:
        if rel not in self.per_directory:
            where = self.top / rel / ".gitattributes" if rel else self.top / ".gitattributes"
            self.per_directory[rel] = self._read(where, rel, may_define=not rel)
        return self.per_directory[rel]

    def attributes(self, path: str) -> dict[str, _State]:
        parts = path.split("/")[:-1]
        rules = list(self.low) + self._directory("")
        for depth in range(1, len(parts) + 1):
            rules += self._directory("/".join(parts[:depth]))
        rules += self.high
        found: dict[str, _State] = {}
        for rule in rules:
            if rule.base:
                prefix = rule.base + "/"
                if not (
                    path.lower().startswith(prefix.lower())
                    if self.settings.ignore_case
                    else path.startswith(prefix)
                ):
                    continue
                relative = path[len(prefix) :]
            else:
                relative = path
            if not rule.regex.fullmatch(relative):
                continue
            for name, state in rule.states:
                found[name] = state
                if name == "binary" and state is True:
                    found.update(_BINARY_MACRO)
                elif name in self.macros and state is True:
                    found[f"macro:{name}"] = True
        return found

    def action(self, attributes: Mapping[str, _State]) -> str:
        """``binary`` (no conversion), ``text`` or ``auto``, as Git's ``convert_attrs``."""
        text = attributes.get("text")
        if text is None or (isinstance(text, str) and text not in ("auto", "input")):
            crlf = attributes.get("crlf")
            text = crlf if crlf in (True, False, "auto", "input") else None
        if text is False:
            return "binary"
        if text == "auto":
            return "auto"
        if attributes.get("eol") in ("lf", "crlf") or text is True or text == "input":
            return "text"
        return "auto" if self.settings.autocrlf in ("true", "input") else "binary"

    def unapplied(self, attributes: Mapping[str, _State]) -> str | None:
        for name in _UNAPPLIED:
            state = attributes.get(name)
            if state is not None and state is not False:
                return name
        macros = sorted(k[6:] for k in attributes if k.startswith("macro:"))
        return f"macro {macros[0]}" if macros else None

    def clean(self, path: str, data: bytes, sha: str) -> tuple[bytes, str | None]:
        """The bytes Git would hash for ``data`` at ``path``, and what was not applied."""
        attributes = self.attributes(path)
        missing = self.unapplied(attributes)
        if missing is not None:
            return data, missing
        action = self.action(attributes)
        if action == "binary" or b"\r\n" not in data:
            return data, None
        if action == "text":
            return data.replace(b"\r\n", b"\n"), None
        if _text_is_binary(data) or self._index_has_crlf(sha):
            return data, None  # Git's "safer autocrlf": a CRLF already committed is kept
        return data.replace(b"\r", b""), None

    def _index_has_crlf(self, sha: str) -> bool:
        if self.objects is None:
            raise GitReadError("objects are needed to compare a converted file")
        kind, blob = self.objects.read(sha)
        if kind != "blob":
            raise GitReadError(f"{sha} is a {kind}, not a blob")
        return b"\r\n" in blob and not _text_is_binary(blob)


# --- the check -------------------------------------------------------------------------------


def _blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # a Git object id


def _worktree_changes(
    top: Path, entries: list[_Entry], index_mtime: int, file_mode: bool, filters: _Filters
) -> Iterator[str]:
    for entry in entries:
        if entry.stage or entry.skip_worktree:
            continue
        kind = stat.S_IFMT(entry.mode)
        if entry.mode == _GITLINK:
            continue
        path = top / entry.path
        try:
            info = path.lstat()
        except FileNotFoundError:
            yield f"deleted: {entry.path}"
            continue
        except NotADirectoryError:
            yield f"deleted: {entry.path}"
            continue
        if entry.mode == _SYMLINK or kind == stat.S_IFLNK:
            if not stat.S_ISLNK(info.st_mode):
                yield f"type changed: {entry.path}"
                continue
            target = os.fsencode(os.readlink(path))
            if _blob_id(target) != entry.sha:
                yield f"modified: {entry.path}"
            continue
        if not stat.S_ISREG(info.st_mode):
            yield f"type changed: {entry.path}"
            continue
        if file_mode and bool(info.st_mode & 0o100) != bool(entry.mode & 0o100):
            yield f"mode changed: {entry.path}"
            continue
        if info.st_size & 0xFFFFFFFF != entry.size:
            yield f"modified: {entry.path}"
            continue
        # Git's own shortcut: unchanged stat data and not racily clean. The change time
        # and inode count as well, so a write that restores the mtime is still hashed.
        same_stat = (
            divmod(info.st_mtime_ns, 1_000_000_000) == entry.mtime
            and divmod(info.st_ctime_ns, 1_000_000_000) == entry.ctime
            and info.st_ino & 0xFFFFFFFF == entry.ino
        )
        if same_stat and info.st_mtime_ns < index_mtime:
            continue
        data = path.read_bytes()
        cleaned, unapplied = filters.clean(entry.path, data, entry.sha)
        if _blob_id(cleaned) != entry.sha:
            note = f" ({unapplied} is not applied by this reader)" if unapplied else ""
            yield f"modified: {entry.path}{note}"


def _untracked(top: Path, tracked: set[str], budget: list[int]) -> Iterator[str]:
    rules = _parse_rules(_global_excludes(), "")
    exclude = top / ".git" / "info" / "exclude"
    if exclude.is_file():
        rules += _parse_rules(exclude.read_text(encoding="utf-8", errors="replace"), "")
    tracked_dirs = {p.rsplit("/", 1)[0] for p in tracked if "/" in p}
    for p in list(tracked_dirs):
        while "/" in p:
            p = p.rsplit("/", 1)[0]
            tracked_dirs.add(p)
    stack: list[tuple[Path, str, list[_Rule]]] = [(top, "", rules)]
    while stack:
        directory, rel, active = stack.pop()
        ignore_file = directory / ".gitignore"
        if ignore_file.is_file():
            active = active + _parse_rules(
                ignore_file.read_text(encoding="utf-8", errors="replace"), rel
            )
        try:
            children = sorted(os.scandir(directory), key=lambda e: e.name)
        except OSError as exc:
            raise GitReadError(f"cannot list {rel or '.'}: {exc.strerror}") from None
        for child in children:
            budget[0] -= 1
            if budget[0] < 0:
                raise GitReadError(f"more than {MAX_FILES} files")
            path = f"{rel}/{child.name}" if rel else child.name
            if child.name == ".git":
                continue
            is_dir = child.is_dir(follow_symlinks=False)
            if path in tracked:
                continue
            if _ignored(active, path, is_dir):
                continue
            if is_dir:
                if (Path(child.path) / ".git").exists() and path not in tracked_dirs:
                    yield f"untracked: {path}/"
                    continue
                stack.append((Path(child.path), path, active))
            else:
                yield f"untracked: {path}"


def work_tree_state(root: Path, *, environ: Mapping[str, str] | None = None) -> WorkTreeState:
    """Whether the Git work tree that contains ``root`` is clean (module notes).

    ``environ`` (default :data:`os.environ`) is where the Git configuration
    variables and the ``PATH`` used to find the system configuration are read.
    """
    environment = os.environ if environ is None else environ
    try:
        found = _find_git(root)
    except (OSError, GitReadError) as exc:
        return WorkTreeState("unknown", (f"not readable as a Git repository: {exc}",), None, None)
    if found is None:
        return WorkTreeState("unknown", ("not inside a Git work tree",), None, None)
    top, git_dir = found
    reasons: list[str] = []
    head: str | None = None
    try:
        common = _common_dir(git_dir)
        file_mode, sha256 = _config_flags(common)
        if sha256:
            raise GitReadError("SHA-256 object names are not read")
        head = _head(common, git_dir)
        for marker in (
            "MERGE_HEAD",
            "CHERRY_PICK_HEAD",
            "REVERT_HEAD",
            "rebase-merge",
            "rebase-apply",
        ):
            if (git_dir / marker).exists():
                reasons.append(f"operation in progress: {marker}")
        entries, index_mtime = _read_index(git_dir / "index")
        for entry in entries:
            if entry.stage:
                reasons.append(f"unmerged: {entry.path}")
            elif entry.intent_to_add:
                reasons.append(f"intent to add: {entry.path}")
        staged = {e.path: (e.mode, e.sha) for e in entries if not e.stage and not e.intent_to_add}
        objects = _Objects(common)
        committed = objects.head_tree(head) if head is not None else {}
        for path in sorted(set(staged) | set(committed)):
            if staged.get(path) != committed.get(path):
                what = (
                    "new file"
                    if path not in committed
                    else "deleted"
                    if path not in staged
                    else "modified"
                )
                reasons.append(f"staged, {what}: {path}")
        if len(entries) > MAX_FILES:
            raise GitReadError(f"more than {MAX_FILES} files")
        filters = _Filters(top, common, _settings(common, git_dir, environment), objects)
        reasons.extend(_worktree_changes(top, entries, index_mtime, file_mode, filters))
        budget = [MAX_FILES - len(entries)]
        for line in _untracked(top, {e.path for e in entries}, budget):
            reasons.append(line)
            if len(reasons) > 200:
                break
    except (OSError, GitReadError, ValueError, IndexError, struct.error, zlib.error) as exc:
        return WorkTreeState(
            "unknown", (f"cannot read the repository: {exc}",), head, top.as_posix()
        )
    status = "dirty" if reasons else "clean"
    return WorkTreeState(status, tuple(reasons[:20]), head, top.as_posix())
