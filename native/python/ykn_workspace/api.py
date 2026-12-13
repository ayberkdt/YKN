from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from . import _native

if TYPE_CHECKING:
    from ykn.memory import NoteStore

Document = dict[str, Any]
MAX_FILE = 16 << 20
MAX_MANIFEST = 48 << 20
MAX_EXPORT = 256 << 20
Counter = Callable[[str], int]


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


def local_counter(path: Path | str) -> Counter:
    """Tokenize locally without silently padding or truncating the prompt."""
    try:
        tokenizer = import_module("tokenizers").Tokenizer.from_file(str(path))
        tokenizer.no_padding()
        tokenizer.no_truncation()
    except ModuleNotFoundError as exc:
        raise WorkspaceError(2, "install the optional tokenizer extra") from exc
    except Exception as exc:
        raise WorkspaceError(2, "cannot open local tokenizer") from exc
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


def _fit_prompt(pack: Document, budget: int, counter: Counter) -> Document:
    """Count the actual serialized payload. BPE counts are not additive."""
    candidates = pack["items"]

    def render(n: int) -> tuple[str, int]:
        prompt = _json(
            {
                "snapshot": pack["snapshot"],
                "policy": pack["policy"],
                "query": pack["query"],
                "projects": pack["projects"],
                "gaps": pack["gaps"],
                "items": candidates[:n],
                "coverage": pack["coverage"] if n == len(candidates) else "partial",
                "omitted_count": len(pack["omitted"]) + len(candidates) - n,
            }
        )
        count = counter(prompt)
        if type(count) is not int or count < 0:
            raise WorkspaceError(2, "invalid token count")
        return prompt, count

    n = len(candidates)
    prompt, count = render(n)
    if count > budget:
        # Search for a fitting prefix, always retaining an actually counted result.
        n = 0
        prompt, count = render(0)
        if count > budget:
            raise WorkspaceError(4, "budget too small for context metadata")
        high = len(candidates)
        while n + 1 < high:
            mid = (n + high) // 2
            text, cost = render(mid)
            if cost <= budget:
                n, prompt, count = mid, text, cost
            else:
                high = mid
    if n < len(candidates):
        pack["coverage"] = "partial"
        pack["omitted"] = [r["key"] for r in candidates[n:]] + pack["omitted"]
        pack["items"] = candidates[:n]
    pack.pop("token_estimate")
    pack.update(max_tokens=budget, token_count=count, estimator="provided_tokenizer", prompt=prompt)
    return pack


def _memory() -> Any:
    try:
        return import_module("ykn.memory")
    except ModuleNotFoundError as exc:
        raise WorkspaceError(2, "YKN note headers require the Python SDK") from exc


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
        headers = []
        for r in records:
            if not isinstance(r, dict) or r.get("project", self.project) != self.project:
                raise WorkspaceError(2, "invalid record or project")
            note = r.get("meta")
            if isinstance(note, dict) and "statement" in note and "id" in note:
                errors = _memory().check_note(note)
                if errors:
                    raise WorkspaceError(2, errors[0].message)
                prefix = "note:" if r.get("id") == "note:" + note["id"] else ""
                if (
                    r.get("id") != prefix + note["id"]
                    or r.get("rev") != note["rev"]
                    or r.get("kind") != note["kind"]
                    or r.get("text") != note["statement"]
                ):
                    raise WorkspaceError(2, "note projection differs from SDK header")
                required = {("uses", prefix + p) for p in note.get("uses", [])}
                if "goal" in note:
                    required.add(("goal", prefix + note["goal"]))
                actual = {
                    (edge["relation"], edge["target"])
                    for edge in r.get("links", [])
                    if edge["relation"] in {"uses", "goal"}
                    and (not prefix or edge["target"].startswith(prefix))
                }
                if required != actual:
                    raise WorkspaceError(2, "note links differ from SDK header")
                headers.append(note)
        if headers:
            existing = self._call("notes")["items"]
            stored = {(n["id"], n["rev"]): n for n in existing}
            for header in headers:
                key = (header["id"], header["rev"])
                if stored.setdefault(key, header) != header:
                    raise WorkspaceError(3, "conflicting note revision")
            _memory().NoteStore(stored.values())
        return self._call(
            "stage", records=[dict(r, project=self.project) for r in records], dry_run=dry_run
        )

    def ingest(self, paths: Sequence[str | Path], *, dry_run: bool = True) -> Document:
        """Stage note files, source documents and record manifests as proposals."""
        return self._ingest(paths, dry_run=dry_run, only=None)

    def _ingest(
        self,
        paths: Sequence[str | Path],
        *,
        dry_run: bool,
        only: frozenset[tuple[str, int]] | None,
    ) -> Document:
        """``ingest``; with ``only``, just the note revisions it names (manifests and
        source documents are skipped)."""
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
                    if only is not None:
                        continue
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
                if only is not None and not body.startswith("---\n"):
                    continue
                if body.startswith("---\n"):
                    sdk = _memory()
                    parsed, defects = sdk.parse_note(body, locator)
                    if defects:
                        raise WorkspaceError(2, str(defects[0]))
                    note = parsed.header
                    if only is not None and (note.get("id"), note.get("rev")) not in only:
                        continue
                    objects[h] = data
                    errors = sdk.check_note(note)
                    if errors:
                        raise WorkspaceError(2, errors[0].message)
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
                    objects[h] = data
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

    def drift(self, paths: Sequence[str | Path]) -> Document:
        """Compare note files with the accepted notes; read-only (ADR-0010 authority rule).

        Note files are authoritative. ``missing`` lists file revisions the workspace
        has not ingested, ``conflicting`` revisions whose headers differ, and
        ``workspace_only`` revisions with no file, which an export or a new note
        file must account for. Source documents and manifests are not compared.
        """
        files: dict[tuple[str, int], Document] = {}
        sdk = _memory()
        for source in paths:
            root = Path(source)
            for path in _files(root):
                if path.suffix.lower() != ".md":
                    continue
                data = path.read_bytes()
                if len(data) > MAX_FILE:
                    raise WorkspaceError(2, "note file size limit")
                body = unicodedata.normalize("NFC", data.decode("utf8").replace("\r\n", "\n"))
                if not body.startswith("---\n"):
                    continue
                parsed, defects = sdk.parse_note(body, path.relative_to(root.parent).as_posix())
                if defects:
                    raise WorkspaceError(2, str(defects[0]))
                header = parsed.header
                files[(header["id"], header["rev"])] = header
        stored = {(n["id"], n["rev"]): n for n in self._call("notes")["items"]}

        def pin(key: tuple[str, int]) -> str:
            return f"{key[0]}@{key[1]}"

        missing = sorted(pin(k) for k in files.keys() - stored.keys())
        conflicting = sorted(pin(k) for k in files.keys() & stored.keys() if files[k] != stored[k])
        workspace_only = sorted(pin(k) for k in stored.keys() - files.keys())
        return {
            "in_sync": not (missing or conflicting or workspace_only),
            "files": len(files),
            "workspace": len(stored),
            "missing": missing,
            "conflicting": conflicting,
            "workspace_only": workspace_only,
        }

    def sync(self, paths: Sequence[str | Path], *, dry_run: bool = True) -> Document:
        """Stage the note revisions ``drift`` finds missing; never accepts them.

        Note files are authoritative (ADR-0010), so the only safe direction is
        file to workspace, and only for revisions the workspace does not hold.
        Staged revisions wait in the proposal queue for a person's ``review``.
        ``conflicting`` revisions (same id and rev, different header) are not
        staged: a revision is immutable, so the file needs a new ``rev``.
        ``workspace_only`` revisions are reported, never deleted.
        """
        report = self.drift(paths)
        missing = frozenset(
            (pin.rsplit("@", 1)[0], int(pin.rsplit("@", 1)[1])) for pin in report["missing"]
        )
        staged = self._ingest(paths, dry_run=dry_run, only=missing) if missing else None
        return {
            **report,
            "dry_run": dry_run,
            "staged": staged,
            "not_staged": {
                "conflicting": report["conflicting"],
                "workspace_only": report["workspace_only"],
            },
            "next": (
                "review the staged proposals"
                if missing and not dry_run
                else "run sync with --stage"
                if missing
                else "nothing to stage"
            ),
        }

    def note_store(self, *, as_of_seq: int | None = None) -> NoteStore:
        """Use the SDK's validation, standing, footprint and attempts on accepted headers."""
        store: NoteStore = _memory().NoteStore(self._call("notes", as_of_seq=as_of_seq)["items"])
        return store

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

    def research(
        self,
        keys: Sequence[str],
        *,
        facets: Sequence[str] = ("conditions", "capabilities"),
        facts: Document | None = None,
        registry: Document | None = None,
        policy: str = "development",
        as_of_seq: int | None = None,
        max_tokens: int = 1800,
        token_counter: Counter | None = None,
    ) -> Document:
        """Return one comparison. Request more facets at the returned snapshot for details."""
        from .research import research

        if isinstance(keys, str) or isinstance(facets, str) or not keys:
            raise WorkspaceError(2, "provide lists of keys and facets")
        if any(x is not None and not isinstance(x, dict) for x in (facts, registry)):
            raise WorkspaceError(2, "expected JSON objects for facts and registry")
        return research(
            self,
            keys,
            facets,
            facts or {},
            registry or {},
            policy,
            as_of_seq,
            max_tokens,
            token_counter,
        )

    def discover(
        self,
        key: str | None = None,
        *,
        include_projects: Sequence[str] = (),
        as_of_seq: int | None = None,
        limit: int = 20,
        stage: bool = False,
    ) -> Document:
        """Compare active contracts. Only explicit staging creates conjectures."""
        if stage and as_of_seq is not None:
            raise WorkspaceError(2, "historical discovery is read-only")
        result = self._call(
            "discover",
            limit=limit,
            include_projects=include_projects,
            as_of_seq=as_of_seq,
            **({} if key is None else {"key": key}),
        )
        if stage:
            records = []
            for item in result["items"]:
                meta = {"engine": result["engine"], "candidate": item}
                links = []
                for side in ("from", "to"):
                    edge = {"target": item[side], "relation": "candidate_for"}
                    if item[side + "_project"] != self.project:
                        edge["project"] = item[side + "_project"]
                    links.append(edge)
                tag = _digest(_json([self.project, meta]).encode())[7:]
                records.append(
                    dict(
                        id="discovery." + tag,
                        kind="conjecture",
                        rev=1,
                        locator="discovery:" + tag,
                        text=f"{item['from']} {item['relation']} {item['to']}",
                        links=links,
                        meta=meta,
                    )
                )
            result["proposals"] = self.stage(records, dry_run=False)["proposals"] if records else {}
        return result

    def explain(
        self,
        key: str,
        *,
        policy: str = "development",
        as_of_seq: int | None = None,
        include_projects: Sequence[str] = (),
    ) -> Document:
        """Explain one record.

        Under ``release`` a passing evidence counts only when it is attested
        (``attest.verify_evidence``) with the key in ``YKN_ATTESTATION_KEY``;
        every other one stays ``unverified_trust`` and carries a
        ``trust_reason``. Without a key nothing is trusted. ``ask`` under
        ``release`` takes each claim's decision from this method, so the two
        agree on one snapshot; ``resume`` has no policy and answers under
        ``development``.
        """
        options: Document = {
            "key": key,
            "policy": policy,
            "as_of_seq": as_of_seq,
            "include_projects": include_projects,
        }
        report = self._call("explain", **options)
        if policy != "release":
            return report
        pending = [
            e for e in report.get("evidence", ()) if e.get("applicability") == "unverified_trust"
        ]
        if not pending:
            return report
        reasons, trusted = self._verify_evidence(
            [e["id"] for e in pending], report["snapshot"], os.environ
        )
        for entry in pending:
            if entry["id"] not in trusted:
                entry["trust_reason"] = reasons[entry["id"]]
        if not trusted:
            return report
        # The same snapshot, so a commit between the two calls cannot matter.
        options["as_of_seq"] = report["snapshot"]
        report = self._call("explain", trusted=sorted(trusted), **options)
        for entry in report["evidence"]:
            if entry["applicability"] == "unverified_trust":
                entry["trust_reason"] = reasons.get(entry["id"], "not verified")
        return report

    def _verify_evidence(
        self, keys: Sequence[str], seq: int, environ: Mapping[str, str]
    ) -> tuple[dict[str, str], set[str]]:
        """``({key: reason it is not trusted}, {trusted keys})`` for evidence ``keys``."""
        try:
            from ykn.evidence.attestation import key_from_environ

            from .attest import verify_evidence
        except ModuleNotFoundError:
            return {k: "attestation checks need the Python SDK (ykn)" for k in keys}, set()

        attestation_key, why = key_from_environ(environ)
        reasons: dict[str, str] = {}
        trusted: set[str] = set()
        found = self._call("lookup", keys=list(keys)[:512], as_of_seq=seq)["items"]
        for key, item in zip(keys, found, strict=False):
            if attestation_key is None:
                reasons[key] = why or "no attestation key"
                continue
            if item is None:
                # Not in this project (an included project's record): not verified.
                reasons[key] = "the evidence record is not in this project"
                continue
            record = item["record"]
            meta = record.get("meta")
            if not isinstance(meta, dict):
                reasons[key] = "the evidence has no meta"
                continue
            links = record.get("links") or []
            reason = verify_evidence(meta, record.get("artifact"), attestation_key, links)
            if reason is None:
                trusted.add(key)
            else:
                reasons[key] = reason
        for key in keys:
            if key not in trusted:
                reasons.setdefault(key, "not verified")
        return reasons, trusted

    def impact(
        self,
        key: str,
        *,
        as_of_seq: int | None = None,
        file: bool = False,
        include_projects: Sequence[str] = (),
    ) -> Document:
        return self._call(
            "impact_file" if file else "impact",
            key=key,
            as_of_seq=as_of_seq,
            include_projects=include_projects,
        )

    def _context(
        self, op: str, max_tokens: int, token_counter: Counter | None, **options: Any
    ) -> Document:
        if type(max_tokens) is not int or not 1 <= max_tokens <= 1_000_000:
            raise WorkspaceError(2, "max_tokens")
        # Use the maximum candidate window for an exact second pass. Any
        # upstream omissions stay visible and keep coverage partial.
        pack = self._call(
            op, max_tokens=max_tokens if token_counter is None else 1_000_000, **options
        )
        if options.get("policy") == "release":
            self._attested_decisions(pack, options.get("include_projects", ()))
        if token_counter is None:
            return pack
        return _fit_prompt(pack, max_tokens, token_counter)

    def _attested_decisions(self, pack: Document, include_projects: Sequence[str]) -> None:
        """Replace each claim decision of a ``release`` pack with :meth:`explain`'s
        (attestations verified) on the same snapshot, and the gaps with them."""
        gaps = set(pack.get("gaps", ()))
        for entry in pack.get("items", ()):
            if entry.get("kind") != "claim":
                continue
            old = entry.get("decision") or {}
            new = self.explain(
                entry["key"],
                policy="release",
                as_of_seq=pack["snapshot"],
                include_projects=include_projects,
            )["decision"]
            entry["decision"] = new
            gaps.discard(f"{old.get('status', 'unknown')}:{entry['key']}")
            if new.get("status") != "supported":
                gaps.add(f"{new.get('status', 'unknown')}:{entry['key']}")
        pack["gaps"] = sorted(gaps)
        if not pack.get("omitted") and not gaps:
            pack["coverage"] = "complete"
        elif pack.get("coverage") == "complete":
            pack["coverage"] = "partial"

    def ask(
        self,
        query: str,
        *,
        max_tokens: int = 1800,
        as_of_seq: int | None = None,
        policy: str = "development",
        exact: bool = False,
        include_projects: Sequence[str] = (),
        token_counter: Counter | None = None,
        limit: int = 20,
    ) -> Document:
        return self._context(
            "ask",
            max_tokens,
            token_counter,
            policy=policy,
            as_of_seq=as_of_seq,
            include_projects=include_projects,
            limit=limit,
            **{("key" if exact else "query"): query},
        )

    def resume(
        self,
        *,
        max_tokens: int = 1800,
        as_of_seq: int | None = None,
        include_projects: Sequence[str] = (),
        token_counter: Counter | None = None,
        limit: int = 20,
    ) -> Document:
        return self._context(
            "resume",
            max_tokens,
            token_counter,
            as_of_seq=as_of_seq,
            include_projects=include_projects,
            limit=limit,
        )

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
