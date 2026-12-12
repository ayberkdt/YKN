from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Self

from . import _native

Document = dict[str, Any]
MAX_FILE = 16 << 20
MAX_MANIFEST = 48 << 20
MAX_EXPORT = 256 << 20


class WorkspaceError(ValueError):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _decode(reply: str) -> Any:
    value = json.loads(reply)
    if not value["ok"]:
        raise WorkspaceError(value["code"], value["error"])
    return value["value"]


def _json(obj: Any) -> str:
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def _unique(pairs: list[tuple[str, Any]]) -> Document:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise WorkspaceError(2, "duplicate key")
        obj[key] = value
    return obj


def _parse(data: bytes) -> Any:
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique)


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def evaluate(cases: Sequence[Document]) -> list[Document]:
    """Evaluate already scoped evidence. This pure function does not grant trust."""
    return list(_decode(_native.request("", _json({"op": "evaluate", "cases": cases}))))


def _regular(path: Path) -> None:
    if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
        raise WorkspaceError(2, "links and reparse points are not followed")


def _files(path: Path) -> Iterable[Path]:
    _regular(path)
    if path.is_file():
        if path.suffix.lower() not in {".md", ".json"}:
            raise WorkspaceError(2, "expected Markdown or a record manifest")
        yield path
    elif path.is_dir():
        for part in sorted(path.iterdir()):
            if part.name.startswith("."):
                continue
            _regular(part)
            if part.is_dir() or part.suffix.lower() in {".md", ".json"}:
                yield from _files(part)
    else:
        raise WorkspaceError(2, "not a regular file")


class Workspace:
    """Single-owner local store. Each call uses a short-lived native connection."""

    def __init__(self, path: Path | str, project: str = "default"):
        self.path = Path(path).absolute()
        self.project = project

    @classmethod
    def open(cls, path: Path | str, project: str = "default", *, create: bool = False) -> Self:
        db = cls(path, project)
        if create:
            db._call("init")
        elif not (db.path / "memory.sqlite3").is_file():
            raise WorkspaceError(2, "workspace not initialized")
        return db

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def _call(self, op: str, **kwargs: Any) -> Document:
        reply = _decode(
            _native.request(str(self.path), _json({"project": self.project, "op": op, **kwargs}))
        )
        if not isinstance(reply, dict):
            raise WorkspaceError(4, "invalid native response")
        return reply

    def put(self, data: bytes) -> str:
        if len(data) > MAX_FILE:
            raise WorkspaceError(2, "artifact exceeds 16 MiB")
        return str(_decode(_native.put(str(self.path), data)))

    def stage(self, records: Sequence[Document], *, dry_run: bool = True) -> Document:
        for r in records:
            if not isinstance(r, dict) or r.get("project", self.project) != self.project:
                raise WorkspaceError(2, "invalid record or project")
        return self._call(
            "stage", records=[dict(r, project=self.project) for r in records], dry_run=dry_run
        )

    def ingest(self, paths: Sequence[str | Path], *, dry_run: bool = True) -> Document:
        records: list[Document] = []
        objects = {}
        total = 0
        for source in paths:
            root = Path(source)
            for path in _files(root):
                with path.open("rb") as stream:
                    data = stream.read(MAX_FILE + 1)
                total += len(data)
                if len(data) > MAX_FILE or total > MAX_MANIFEST:
                    raise WorkspaceError(2, "ingest size limit")
                if path.suffix.lower() == ".json":
                    doc = _parse(data)
                    if (
                        not isinstance(doc, dict)
                        or type(doc.get("schema_version")) is not int
                        or doc["schema_version"] != 1
                        or not isinstance(doc.get("records"), list)
                    ):
                        raise WorkspaceError(2, "expected schema_version 1 with records")
                    records.extend(doc["records"])
                    continue
                locator = path.relative_to(root.parent).as_posix()
                body = unicodedata.normalize("NFC", data.decode("utf8").replace("\r\n", "\n"))
                h = _digest(data)
                objects[h] = data
                if body.startswith("---\n"):
                    head, sep, _ = body[4:].partition("\n---\n")
                    note = _parse(head.encode())
                    if (
                        not sep
                        or not isinstance(note, dict)
                        or not {"id", "rev", "kind", "statement"} <= note.keys()
                    ):
                        raise WorkspaceError(2, "invalid note header")
                    if not isinstance(note.get("uses", []), list):
                        raise WorkspaceError(2, "invalid uses")
                    links = [{"relation": "uses", "target": t} for t in note.get("uses", [])]
                    if "goal" in note:
                        links.append({"relation": "goal", "target": note["goal"]})
                    records.append(
                        {
                            "id": note["id"],
                            "rev": note["rev"],
                            "kind": note["kind"],
                            "text": note["statement"],
                            "locator": locator,
                            "meta": note,
                            "links": links,
                            "artifact": h,
                        }
                    )
                else:
                    key = (
                        "source."
                        + hashlib.sha256((self.project + "\n" + locator).encode()).hexdigest()
                    )
                    found = self.lookup([key])["items"][0]
                    rev = 1
                    if found:
                        old = found["record"]
                        rev = old["rev"] + int(old["artifact"] != h)
                    records.append(
                        {
                            "id": key,
                            "rev": rev,
                            "kind": "source",
                            "text": body,
                            "locator": locator,
                            "artifact": h,
                        }
                    )
        preview = self.stage(records)
        if dry_run:
            return preview
        for data in objects.values():
            self.put(data)
        return self.stage(records, dry_run=False)

    def proposals(self) -> list[Document]:
        return list(self._call("queue")["items"])

    def commit_proposals(
        self,
        proposal_ids: Sequence[str],
        *,
        actor: str,
        idempotency_key: str,
        action: str = "accept",
    ) -> Document:
        return self._call(
            "review", ids=list(proposal_ids), key=idempotency_key, actor=actor, action=action
        )

    def lookup(self, keys: Sequence[str], *, as_of_seq: int | None = None) -> Document:
        return self._call("lookup", keys=list(keys), as_of_seq=as_of_seq)

    def search(self, query: str, *, limit: int = 20, as_of_seq: int | None = None) -> Document:
        return self._call("search", query=query, limit=limit, as_of_seq=as_of_seq)

    def explain(
        self, key: str, *, policy: str = "development", as_of_seq: int | None = None
    ) -> Document:
        return self._call("explain", key=key, policy=policy, as_of_seq=as_of_seq)

    def impact(self, key: str, *, as_of_seq: int | None = None, file: bool = False) -> Document:
        return self._call("impact_file" if file else "impact", key=key, as_of_seq=as_of_seq)

    def ask(
        self,
        query: str,
        *,
        max_tokens: int = 1800,
        as_of_seq: int | None = None,
        policy: str = "development",
        exact: bool = False,
    ) -> Document:
        return self._call(
            "ask",
            max_tokens=max_tokens,
            policy=policy,
            as_of_seq=as_of_seq,
            **{("key" if exact else "query"): query},
        )

    def resume(self, *, max_tokens: int = 1800, as_of_seq: int | None = None) -> Document:
        return self._call("resume", max_tokens=max_tokens, as_of_seq=as_of_seq)

    def doctor(self) -> Document:
        return self._call("doctor")

    def reindex(self) -> Document:
        return self._call("reindex")

    @staticmethod
    def _objects(manifest: Document) -> set[str]:
        names = set()
        for item in manifest["records"]:
            tag = item["record"]["artifact"]
            if tag is not None:
                if not isinstance(tag, str) or not re.fullmatch("sha256:[a-f0-9]{64}", tag):
                    raise WorkspaceError(4, "invalid artifact digest")
                names.add("objects/" + tag[7:])
        return names

    def export(self, path: str | Path) -> Document:
        """A full-owner backup includes review history, pending and rejected records."""
        dest = Path(path)
        if dest.exists():
            raise WorkspaceError(3, "destination already exists")
        manifest = self._call("dump")
        data = _json(manifest).encode()
        if len(data) > MAX_MANIFEST:
            raise WorkspaceError(4, "manifest size limit")
        total = len(data)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            out = Path(tmp) / "memory.zip"
            with zipfile.ZipFile(out, "x") as z:
                z.writestr("manifest.json", data)
                z.writestr("sha256", _digest(data))
                for name in sorted(self._objects(manifest)):
                    src = self.path / name
                    _regular(src)
                    with src.open("rb") as stream:
                        blob = stream.read(MAX_FILE + 1)
                    total += len(blob)
                    if len(blob) > MAX_FILE or total > MAX_EXPORT or _digest(blob)[7:] != src.name:
                        raise WorkspaceError(4, "missing, large or corrupt object")
                    z.writestr(name, blob)
            os.link(out, dest)
        return {"manifest": _digest(data), "records": len(manifest["records"])}

    @classmethod
    def restore(cls, archive: str | Path, dest: str | Path, project: str = "default") -> Self:
        destination = Path(dest).absolute()
        if destination.exists() or destination.is_symlink():
            raise WorkspaceError(3, "restore into a new directory")
        with (
            zipfile.ZipFile(archive) as z,
            tempfile.TemporaryDirectory(dir=destination.parent) as tmp,
        ):
            names = z.namelist()
            if (
                len(names) != len(set(names))
                or len(names) > 10002
                or sum(i.file_size for i in z.infolist()) > MAX_EXPORT + 128
                or any(
                    i.file_size > (MAX_MANIFEST if i.filename == "manifest.json" else MAX_FILE)
                    or i.compress_type != zipfile.ZIP_STORED
                    for i in z.infolist()
                )
            ):
                raise WorkspaceError(4, "invalid archive limits")
            if not {"manifest.json", "sha256"} <= set(names):
                raise WorkspaceError(4, "incomplete archive")
            data = z.read("manifest.json")
            if _digest(data).encode() != z.read("sha256"):
                raise WorkspaceError(4, "manifest digest mismatch")
            doc = _parse(data)
            expected = cls._objects(doc)
            if set(names) != expected | {"manifest.json", "sha256"}:
                raise WorkspaceError(4, "unexpected or missing archive member")
            db = cls.open(Path(tmp) / "restored", project, create=True)
            for name in sorted(expected):
                if db.put(z.read(name))[7:] != name[8:]:
                    raise WorkspaceError(4, "object mismatch")
            if not db._call("replay", archive=doc)["ok"]:
                raise WorkspaceError(4, "replay failed")
            db.path.rename(destination)
        return cls.open(destination, project)
