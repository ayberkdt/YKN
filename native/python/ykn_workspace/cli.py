"""Offline owner CLI. Output is JSON even without --json."""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .api import Workspace, WorkspaceError, local_counter
from .execution import registry, replay
from .git_source import ingest_git


def _execute(a: argparse.Namespace) -> Any:
    op = a.command
    if op == "tools":
        return registry()
    if op in ("restore", "import"):
        return Workspace.restore(a.archive, a.store, a.project).doctor()
    db = Workspace.open(a.store, a.project, create=op == "init")
    if op == "run":
        return replay(
            db,
            a.tool,
            a.claim,
            policy=a.policy,
            timeout_ms=a.timeout_ms,
            approval=a.approve,
            as_of_seq=a.at,
        )
    if op in ("init", "doctor"):
        return db.doctor()
    if op == "reindex":
        return db.reindex()
    if op == "drift":
        return db.drift(a.files)
    if op == "sync":
        return db.sync(a.files, dry_run=not a.stage)
    if op == "ingest":
        return db.ingest(a.files, dry_run=not a.stage)
    if op == "ingest-git":
        return ingest_git(db, a.repo, a.commit, a.files, dry_run=not a.stage)
    if op == "review":
        if not a.ids:
            if a.action or a.actor or a.key:
                raise WorkspaceError(2, "provide proposal IDs")
            return db.proposals()
        if not a.actor or not a.key or not a.action:
            raise WorkspaceError(2, "review needs --actor, --key and --action")
        return db.commit_proposals(a.ids, actor=a.actor, idempotency_key=a.key, action=a.action)
    if op in ("export", "backup"):
        return db.export(a.archive)
    if op == "lookup":
        return db.lookup(a.keys, as_of_seq=a.at)
    if op == "impact":
        return db.impact(a.value, as_of_seq=a.at, file=a.file, include_projects=a.include_project)
    if op == "explain":
        return db.explain(
            a.value, policy=a.policy, as_of_seq=a.at, include_projects=a.include_project
        )
    if op == "search":
        return db.search(a.value, limit=a.limit, as_of_seq=a.at)
    if op == "research":
        return db.research(
            a.keys,
            facets=a.facet or ["conditions", "capabilities"],
            facts=json.loads(a.facts),
            registry=json.loads(Path(a.registry).read_text(encoding="utf-8-sig"))
            if a.registry
            else {},
            max_tokens=a.budget,
            policy=a.policy,
            as_of_seq=a.at,
            token_counter=local_counter(a.tokenizer_json) if a.tokenizer_json else None,
        )
    if op == "discover":
        return db.discover(
            a.key, include_projects=a.include_project, as_of_seq=a.at, limit=a.limit, stage=a.stage
        )
    if op in {"ask", "resume"}:
        options: dict[str, Any] = dict(
            max_tokens=a.budget,
            as_of_seq=a.at,
            limit=a.limit,
            include_projects=a.include_project,
            token_counter=local_counter(a.tokenizer_json) if a.tokenizer_json else None,
        )
        if op == "resume":
            return db.resume(**options)
        return db.ask(a.value, policy=a.policy, exact=a.exact, **options)
    raise WorkspaceError(2, "unsupported command")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ykn-memory")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tools")
    for name in [
        "run",
        "init",
        "ingest",
        "ingest-git",
        "review",
        "lookup",
        "search",
        "discover",
        "research",
        "ask",
        "explain",
        "resume",
        "impact",
        "doctor",
        "export",
        "backup",
        "restore",
        "import",
        "reindex",
        "drift",
        "sync",
    ]:
        p = commands.add_parser(name)
        p.add_argument("store")
        p.add_argument("--project", default="default")
        p.add_argument("--json", action="store_true", help="JSON is the default")
        if name == "run":
            p.add_argument("tool")
            p.add_argument("claim")
            p.add_argument("--timeout-ms", type=int, default=5000)
            p.add_argument("--approve", help="exact fingerprint of the preview")
            p.add_argument("--at", type=int)
        if name == "ingest-git":
            p.add_argument("repo")
            p.add_argument("commit")
        if name == "drift":
            p.add_argument("files", nargs="+")
        if name in {"ingest", "ingest-git", "sync"}:
            p.add_argument("files", nargs="+")
            group = p.add_mutually_exclusive_group()
            group.add_argument("--dry-run", action="store_true", help="default")
            group.add_argument("--stage", action="store_true")
        if name == "review":
            p.add_argument("ids", nargs="*")
            p.add_argument("--actor")
            p.add_argument("--key")
            p.add_argument("--action", choices=["accept", "reject"])
        if name in {"export", "backup", "restore", "import"}:
            p.add_argument("archive")
        if name in {"lookup", "search", "ask", "resume", "explain", "impact"}:
            p.add_argument("--at", type=int)
            if name == "lookup":
                p.add_argument("keys", nargs="+")
            elif name != "resume":
                p.add_argument("value")
        if name == "research":
            p.add_argument("keys", nargs="+")
            p.add_argument("--facet", action="append")
            p.add_argument("--facts", default="{}")
            p.add_argument("--registry")
            p.add_argument("--at", type=int)
            p.add_argument("--budget", type=int, default=1800)
            p.add_argument("--tokenizer-json")
        if name in {"explain", "ask", "run", "research"}:
            p.add_argument("--policy", choices=["development", "release"], default="development")
        if name in {"resume", "ask"}:
            p.add_argument("--budget", type=int, default=1800)
            p.add_argument("--tokenizer-json", help="count the exact prompt with a local tokenizer")
            p.add_argument("--limit", type=int, default=20)
        if name in {"ask", "resume", "explain", "impact"}:
            p.add_argument("--include-project", action="append", default=[])
        if name == "ask":
            p.add_argument("--exact", action="store_true")
        if name == "impact":
            p.add_argument("--file", action="store_true", help="match declared project path")
        if name == "discover":
            p.add_argument("key", nargs="?")
            p.add_argument("--at", type=int)
            p.add_argument("--limit", type=int, default=20)
            p.add_argument("--include-project", action="append", default=[])
            p.add_argument("--stage", action="store_true", help="queue conjectures only")
        if name == "search":
            p.add_argument("--limit", type=int, default=20)
    try:
        result = _execute(parser.parse_args(argv))
        print(json.dumps(result, sort_keys=True, ensure_ascii=True))
        if isinstance(result, dict) and (
            result.get("coverage") == "partial" or result.get("ok") is False
        ):
            return 4
        return 0
    except SystemExit as e:
        return int(e.code or 0)
    except (ValueError, TypeError, KeyError, RecursionError, OSError, zipfile.BadZipFile) as e:
        code = e.code if isinstance(e, WorkspaceError) else 5 if isinstance(e, OSError) else 2
        print(json.dumps({"code": code, "error": str(e)}), file=sys.stderr)
        return code
