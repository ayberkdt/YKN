"""Commands on research notes: show, why, impact, search, bundle and the index."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ykn._core.identifiers import IdKind, is_valid
from ykn.commands.catalog import code_link, note_catalog
from ykn.commands.shell import CommandError, ExitCode, Reply, bullets, catalog_option, common
from ykn.memory import (
    DEFAULT_CANDIDATES,
    DEFAULT_LIMIT,
    MAX_BUDGET,
    MAX_LIMIT,
    NOTE_KINDS,
    BundleError,
    Corpus,
    IndexBuildError,
    LoadedStore,
    NoteStore,
    SearchError,
    build_index,
    bundle_store,
    load_store,
    open_source,
    parse_pin,
    search,
)
from ykn.memory.search import PostingSource

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _load(store: str) -> LoadedStore:
    try:
        return load_store(store)
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise CommandError(str(exc), kind="store_not_found") from None


def valid_store(store: str) -> tuple[LoadedStore, NoteStore]:
    loaded = _load(store)
    if loaded.defects:
        raise CommandError(
            f"note store {store} has {len(loaded.defects)} defect(s); run 'ykn check'",
            kind="store_has_defects",
            code=ExitCode.INCOMPLETE if loaded.io_failed else ExitCode.USAGE_ERROR,
            defects=loaded.defects,
            warnings=loaded.warnings,
        )
    return loaded, loaded.store()


def _target(text: str, notes: NoteStore, *, allow_rev: bool) -> tuple[str, int | None]:
    name, rev = text, None
    if "@" in text:
        pin = parse_pin(text)
        if pin is None or not allow_rev:
            what = "an id@rev pin" if pin is None else "an id without @rev"
            raise CommandError(f"expected {what}: {text!r}", kind="bad_target")
        name, rev = pin
    if name not in notes:
        raise CommandError(f"no note {name!r} in the store", kind="unknown_note")
    try:
        notes.key(name, rev)
    except KeyError:
        raise CommandError(f"no revision {text!r} in the store", kind="unknown_note") from None
    return name, rev


def notes_check(store: str) -> tuple[ExitCode, dict[str, Any], list[str], list[str]]:
    loaded = _load(store)
    code = ExitCode.OK
    if loaded.defects:
        code = ExitCode.INCOMPLETE if loaded.io_failed else ExitCode.USAGE_ERROR
    payload = {
        "store": store,
        "notes": len(loaded.files),
        "ok": loaded.ok,
        "defects": [d.as_dict() for d in loaded.defects],
    }
    lines = [str(d) for d in loaded.defects]
    lines.append(f"{store}: {len(loaded.files)} note(s), {len(loaded.defects)} defect(s)")
    return code, payload, lines, list(loaded.warnings)


def _cmd_show(args: argparse.Namespace) -> Reply:
    loaded, notes = valid_store(args.store)
    name, rev = _target(args.id, notes, allow_rev=True)
    key = notes.key(name, rev)
    header = notes.get(*key)
    note_file = loaded.file_of(*key)
    state, reasons = notes.standing(*key)
    current = notes.current_rev(name)
    payload = {
        "command": "show",
        "id": name,
        "rev": key[1],
        "current_rev": current,
        "path": note_file.path,
        "note": header,
        "standing": state,
        "reasons": reasons,
        "body": note_file.body,
    }
    warnings: list[str] = []
    link_line = ""
    if "method_id" in header:
        link, link_line, warnings = code_link(header["method_id"], args.catalog)
        payload["code_link"] = link
    lines = [f"{name}@{key[1]} ({header['kind']})  file: {note_file.path}"]
    if key[1] != current:
        lines.append(f"older revision; current is @{current}")
    lines += [f"standing: {state}", *bullets(reasons), f"statement: {header['statement']}"]
    for name in ("basis", "goal", "outcome"):
        if name in header:
            lines.append(f"{name}: {header[name]}")
    if "method_id" in header:
        lines.append(f"method_id: {header['method_id']} {link_line}")
    for name in ("uses", "gaps", "sources"):
        if header.get(name):
            lines += [f"{name}:", *bullets(header[name])]
    if note_file.body.strip():
        lines += ["", note_file.body.strip("\n")]
    return Reply(ExitCode.OK, payload, lines, warnings)


def _cmd_why(args: argparse.Namespace) -> Reply:
    _, notes = valid_store(args.store)
    name, rev = _target(args.id, notes, allow_rev=True)
    key = notes.key(name, rev)
    state, reasons = notes.standing(*key)
    found = notes.footprint(*key)
    payload = {
        "command": "why",
        "id": name,
        "rev": key[1],
        "standing": state,
        "reasons": reasons,
        "footprint": found,
    }
    lines = [f"{name}@{key[1]}: {state}", "reasons:", *bullets(reasons), "footprint:"]
    for part, items in found.items():
        lines += [f" {part}:", *(f" {line}" for line in bullets(items))]
    return Reply(ExitCode.OK, payload, lines)


def _cmd_impact(args: argparse.Namespace) -> Reply:
    _, notes = valid_store(args.store)
    name, _ = _target(args.id, notes, allow_rev=False)
    rows = []
    for user in notes.dependents(name):
        rev = notes.current_rev(user)
        rows.append({"id": user, "rev": rev, "standing": notes.standing(user)[0]})
    attempts = [{"id": i, "outcome": o} for i, o in notes.attempts_for(name)]
    payload = {
        "command": "impact",
        "id": name,
        "current_rev": notes.current_rev(name),
        "dependents": rows,
        "attempts": attempts,
    }
    lines = [f"{name}: {len(rows)} dependent note(s) to recheck"]
    lines += bullets(f"{r['id']}@{r['rev']}  {r['standing']}" for r in rows)
    lines += [f"attempts at {name}:", *bullets(f"{a['id']}: {a['outcome']}" for a in attempts)]
    return Reply(ExitCode.OK, payload, lines)


def _store_dir(store: str) -> None:
    path = Path(store)
    if not path.exists():
        raise CommandError(f"note store not found: {path}", kind="store_not_found")
    if not path.is_dir():
        raise CommandError(f"note store is not a directory: {path}", kind="store_not_found")


def _cmd_index_build(args: argparse.Namespace) -> Reply:
    valid_store(args.store)  # defects are reported exactly as by every query
    try:
        built = build_index(args.store, args.index)
    except IndexBuildError as exc:
        code = ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR
        raise CommandError(exc.message, kind=exc.kind, code=code) from None
    payload = {
        "command": "index build",
        "store": args.store,
        "index": built.path.as_posix(),
        "store_digest": built.store_digest,
        "files": built.files,
        "notes": built.notes,
        "postings": built.postings,
    }
    lines = [f"indexed {built.notes} note revision(s) from {built.files} file(s) into {built.path}"]
    return Reply(ExitCode.OK, payload, lines)


def _cmd_search(args: argparse.Namespace) -> Reply:
    _store_dir(args.store)
    if not args.query and args.method_id is None:
        raise CommandError("give a query, --method-id, or both", kind="bad_query")
    warnings: list[str] = []
    with open_source(args.store, args.index) as (state, fresh):
        source: PostingSource
        if fresh is None:
            loaded, _ = valid_store(args.store)
            source = Corpus.from_store(loaded)
            # Only the index warning: the answer must not depend on where it came from.
            warnings += [state.warning] if state.warning else []
        else:
            source = fresh
        try:
            page = search(
                source,
                args.query or "",
                store_digest=state.current_digest,
                kind=args.kind,
                namespace=args.namespace,
                method_id=args.method_id,
                limit=args.limit,
                cursor=args.cursor,
            )
        except SearchError as exc:
            raise CommandError(exc.message, kind=exc.kind, warnings=warnings) from None
    if args.method_id is not None:
        catalog, problem = note_catalog(args.catalog)
        if catalog is None:
            warnings.append(
                f"catalog_pending: {problem}; method_id is matched in the notes only, "
                "not checked against code"
            )
        elif catalog.method(args.method_id) is None:
            warnings.append(
                f"catalog_missing_method: {args.method_id} is not declared in the code catalog "
                f"{catalog.path} ({catalog.digest})"
            )
    rows = []
    for meta, score in page.matches:
        row: dict[str, Any] = {
            "id": meta.id,
            "rev": meta.rev,
            "kind": meta.kind,
            "path": meta.path,
            "score": score,
            "statement": meta.statement,
        }
        if meta.method_id is not None:
            row["method_id"] = meta.method_id
        rows.append(row)
    payload = {
        "command": "search",
        "store": args.store,
        "query": args.query or "",
        "terms": list(page.terms),
        "filters": {"kind": args.kind, "namespace": args.namespace, "method_id": args.method_id},
        "store_digest": state.current_digest,
        "index": state.as_dict(),
        "answered_from": "files" if fresh is None else "index",
        "total": page.total,
        "matches": rows,
    }
    shown = f"{len(rows)} of {page.total}" if page.next_cursor or args.cursor else f"{page.total}"
    lines = [f"{shown} match(es); a rank is not support, and only current revisions are searched"]
    for row in rows:
        statement = row["statement"].replace("\n", " ")
        if len(statement) > 100:
            statement = statement[:97] + "..."
        lines.append(f"  {row['id']}@{row['rev']} ({row['kind']})  score {row['score']}")
        lines.append(f"      {statement}")
    if page.next_cursor:
        lines.append(f"more: --cursor {page.next_cursor}")
    return Reply(ExitCode.OK, payload, lines, warnings, page.next_cursor)


def _cmd_bundle(args: argparse.Namespace) -> Reply:
    _store_dir(args.store)
    name, rev = args.id, None
    if "@" in args.id:
        pin = parse_pin(args.id)
        if pin is None:
            raise CommandError(f"expected an id@rev pin: {args.id!r}", kind="bad_target")
        name, rev = pin
    try:
        loaded, bundle = bundle_store(
            args.store,
            name,
            args.budget,
            rev=rev,
            question=args.question,
            candidates=args.candidates,
            body=args.body,
        )
    except BundleError as exc:
        code = ExitCode.INCOMPLETE if exc.incomplete else ExitCode.USAGE_ERROR
        raise CommandError(exc.message, kind=exc.kind, code=code) from None
    if bundle is None:
        valid_store(args.store)  # reports the defects exactly as every query does
        raise AssertionError("unreachable: the store has defects")  # pragma: no cover
    payload = {"command": "bundle", "store": args.store, "bundle": bundle}
    target, budget = bundle["target"], bundle["budget"]
    lines = [
        f"bundle for {target['id']}@{target['rev']} ({target['standing']}): {bundle['scope']}",
        f"budget: {budget['used']} of {budget['limit']} estimated tokens used; the basis "
        f"needs {budget['basis_required']} (estimate {budget['estimator']}, not a model "
        "tokenizer)",
        "items:",
    ]
    lines += bullets(
        f"[{item['role']}] {item['id']}@{item['rev']} ({item['kind']}, {item['standing']})"
        f"  ~{item['est_tokens']}"
        for item in bundle["items"]
    )
    if bundle["omitted"]:
        lines.append("omitted:")
        lines += bullets(
            f"[{item['role']}] {item['id']}@{item['rev']}  ~{item['est_tokens']}"
            f"  ({item['reason']})"
            for item in bundle["omitted"]
        )
    if bundle["scope"] == "partial":
        lines.append("partial: the dependency closure did not fit the budget; see omitted")
    source = bundle["source"]
    lines.append(f"store: {source['store_digest']}  commit: {source['commit'] or '(none)'}")
    lines.append(f"digest: {bundle['digest']}  (use --json for the bundle itself)")
    return Reply(ExitCode.OK, payload, lines, list(loaded.warnings))


def _limit(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 1 to {MAX_LIMIT}")
    return value


def _budget(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,10}", text) is None or int(text) > MAX_BUDGET:
        raise argparse.ArgumentTypeError(f"an integer from 0 to {MAX_BUDGET} (estimated tokens)")
    return int(text)


def _candidates(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,2}", text) is None or int(text) > MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"an integer from 0 to {MAX_LIMIT}")
    return int(text)


def _namespace(text: str) -> str:
    if re.fullmatch(r"[a-z][a-z0-9_]*", text) is None:
        raise argparse.ArgumentTypeError("the first part of an id, such as 'example'")
    return text


def _method_id(text: str) -> str:
    if len(text) > 128 or not is_valid(IdKind.METHOD_ID, text):
        raise argparse.ArgumentTypeError("a method id such as 'example.uq.linear_covariance'")
    return text


def _index_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--index",
        default=None,
        metavar="FILE",
        help="index file (default: <store>/.ykn/index.sqlite)",
    )


def add_show(commands: Commands) -> None:
    text = "show a note, its standing and the reasons"
    sub = commands.add_parser("show", help=text, description=text)
    sub.add_argument("id", metavar="ID[@REV]")
    catalog_option(sub, "code catalog for the method_id link")
    common(sub, "show", _cmd_show)


def add_why(commands: Commands) -> None:
    text = "standing with reasons and the footprint of a note"
    sub = commands.add_parser("why", help=text, description=text)
    sub.add_argument("id", metavar="ID[@REV]")
    common(sub, "why", _cmd_why)


def add_impact(commands: Commands) -> None:
    text = "current notes resting on a note, and attempts at it"
    sub = commands.add_parser("impact", help=text, description=text)
    sub.add_argument("id", metavar="ID")
    common(sub, "impact", _cmd_impact)


def add_search(commands: Commands) -> None:
    text = "full-text search over current notes (approximate: a rank is not support)"
    sub = commands.add_parser("search", help=text, description=text)
    sub.add_argument("query", nargs="?", default="", metavar="TEXT")
    sub.add_argument("--kind", choices=sorted(NOTE_KINDS), help="only notes of this kind")
    sub.add_argument("--namespace", type=_namespace, help="only ids in this namespace (first part)")
    sub.add_argument(
        "--method-id", type=_method_id, help="only the method note linked to this method id"
    )
    sub.add_argument(
        "--limit",
        type=_limit,
        default=DEFAULT_LIMIT,
        help=f"matches per page, 1 to {MAX_LIMIT} (default: {DEFAULT_LIMIT})",
    )
    sub.add_argument("--cursor", default=None, help="next_cursor of the previous page")
    _index_option(sub)
    catalog_option(sub, "code catalog checked for --method-id")
    common(sub, "search", _cmd_search)


def add_bundle(commands: Commands) -> None:
    text = "context bundle for a language model: the basis of a note within a budget"
    sub = commands.add_parser("bundle", help=text, description=text)
    sub.add_argument("id", metavar="ID[@REV]")
    sub.add_argument(
        "--budget",
        type=_budget,
        required=True,
        metavar="N",
        help="budget in estimated tokens, ceil(utf8_bytes/4) per item (not a model tokenizer)",
    )
    sub.add_argument(
        "--question",
        default=None,
        metavar="TEXT",
        help="the question; also searched for candidates",
    )
    sub.add_argument(
        "--candidates",
        type=_candidates,
        default=DEFAULT_CANDIDATES,
        metavar="K",
        help=f"search candidates for --question, 0 to {MAX_LIMIT} (default: {DEFAULT_CANDIDATES})",
    )
    sub.add_argument("--body", action="store_true", help="include the Markdown body of each note")
    common(sub, "bundle", _cmd_bundle)


def add_index(commands: Commands) -> None:
    text = "the rebuildable note index"
    index = commands.add_parser("index", help=text, description=text)
    actions = index.add_subparsers(dest="action", metavar="<action>")
    text = "build the index from the note files (it can be deleted and built again)"
    sub = actions.add_parser("build", help=text, description=text)
    _index_option(sub)
    common(sub, "index build", _cmd_index_build)
