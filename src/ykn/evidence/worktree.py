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
   unchanged, as Git does; any other file is hashed (``blob <size>\\0`` +
   bytes, SHA-1) and compared with the index;
5. an untracked file that no ignore rule covers: rules from every
   ``.gitignore`` in the tree, ``.git/info/exclude``, and
   ``$XDG_CONFIG_HOME/git/ignore`` (default ``~/.config/git/ignore``).

The answer is **unknown** (and the ``release`` policy treats unknown as not
clean) when the directory is not inside a Git work tree, or the repository
uses a feature this reader does not implement: SHA-256 object names, a split
or sparse index, an index version other than 2 to 4, an object it cannot find
or parse, or more than :data:`MAX_FILES` files.

Known differences from ``git status``, all in the conservative direction (a
clean tree may be reported dirty, never the reverse, except for the last
point): content filters and line-end conversion (``.gitattributes``,
``core.autocrlf``) are not applied, so a touched file whose filtered content
is unchanged reads as modified; ``core.excludesFile`` set in a user's
configuration file is not read, so files ignored only there read as
untracked; submodule contents are not inspected (a submodule's recorded
commit is compared between index and ``HEAD`` only).
"""

from __future__ import annotations

import bisect
import hashlib
import mmap
import os
import re
import stat
import struct
import zlib
from collections.abc import Iterator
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


# --- the check -------------------------------------------------------------------------------


def _blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # a Git object id


def _worktree_changes(
    top: Path, entries: list[_Entry], index_mtime: int, file_mode: bool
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
        if _blob_id(path.read_bytes()) != entry.sha:
            yield f"modified: {entry.path}"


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


def work_tree_state(root: Path) -> WorkTreeState:
    """Whether the Git work tree that contains ``root`` is clean (module notes)."""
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
        committed = _Objects(common).head_tree(head) if head is not None else {}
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
        reasons.extend(_worktree_changes(top, entries, index_mtime, file_mode))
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
