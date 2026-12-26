"""What rests on what, across everything a project records: ``ykn why`` and ``ykn impact``.

A note keeps the answers it always had. Any other name is looked for among the assumptions and
results of the theories, the functions, the claims, the conditions and the sources (ADR-0051).
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, ProjectConfig
from ykn.catalog.dependence import dependence
from ykn.catalog.survey import read_project
from ykn.chain.code import Links
from ykn.chain.graph import KINDS, Chain, Key, Records
from ykn.commands.notes import impact_note, valid_store, why_note
from ykn.commands.shell import (
    DEFAULT_STORE,
    SLOW_SECONDS,
    CommandError,
    ExitCode,
    Reply,
    config_option,
    elapsed_printer,
    plain,
    project_config,
)
from ykn.commands.theories import asked_well, found_theories, project_notes
from ykn.evidence.audit import AuditIncomplete, run_audit
from ykn.evidence.first_claim import Opening
from ykn.memory import NoteStore, load_store
from ykn.reading.project import Sources
from ykn.reporting.chain import impact, why
from ykn.theory.document import load

if TYPE_CHECKING:
    from ykn.commands.shell import Commands

_MOST_LISTED: Final = 12


def _notes(config: ProjectConfig) -> NoteStore | None:
    """The notes of the project, if it has any that can be read."""
    store = project_notes(config) or (config.root / DEFAULT_STORE).as_posix()
    return valid_store(store)[1] if Path(store).is_dir() else None


def project_chain(config: ProjectConfig, *, quiet: bool = False) -> Chain:
    """Everything that a project records, ready to be asked."""
    say = None if quiet else elapsed_printer(SLOW_SECONDS)
    try:
        sources = Sources.of(config)
        config = replace(config, roots=sources.config.roots)
        opening = Opening.of(config)
        report = run_audit(config) if opening.claims else None
    except (ConfigError, ValueError) as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    except (AuditIncomplete, OSError) as exc:
        raise CommandError(str(exc), kind="inputs_unreadable", code=ExitCode.INCOMPLETE) from None
    with asked_well():
        links = [Links(sources, load(path, path.as_posix())) for path in found_theories(config)]
    claims: Sequence[Mapping[str, Any]] = () if report is None else report.claims
    entries = {} if report is None else report.entries
    symbols = {str(name): str(entry.get("symbol")) for name, entry in entries.items()}
    keep = {symbols[str(c["method_id"])] for c in claims if str(c["method_id"]) in symbols}
    for own in links:
        keep |= {s for link in own.theory.code.values() if (s := own.symbol(link))}
    project = read_project(config.root, roots=config.roots, progress=say)
    return Chain(
        Records(
            links,
            dependence(project, keep),
            claims,
            symbols,
            {name: _cited(entry) for name, entry in entries.items()},
            _notes(config),
        )
    )


def _cited(entry: Mapping[str, Any]) -> list[str]:
    links = entry.get("spec", {}).get("citations") or ()
    return sorted({str(link["reference_id"]) for link in links if link.get("reference_id")})


def _found(chain: Chain, text: str) -> Key:
    """The one thing that a name means."""
    found = chain.find(text)
    if not found:
        near = chain.near(text)
        hint = f"; did you mean {' or '.join(near)}?" if near else ""
        raise CommandError(f"nothing in the project is called {text!r}{hint}", kind="unknown_name")
    first = found[0]
    if all(other in chain.as_one([first]) for other in found):
        return first
    said = ", ".join(f"{name} ({KINDS[kind]})" for kind, name in found[:_MOST_LISTED])
    more = f" and {len(found) - _MOST_LISTED} more" if len(found) > _MOST_LISTED else ""
    raise CommandError(
        f"{text!r} can mean {len(found)} things: {said}{more}; name one in full",
        kind="unknown_name",
    )


def _is_note(args: argparse.Namespace, config: ProjectConfig) -> str | None:
    """The store of the note that was asked for; ``None`` when no note is meant."""
    if args.store is not None:
        return str(args.store)
    store = project_notes(config) or DEFAULT_STORE
    if not Path(store).is_dir():
        return None
    loaded = load_store(store)
    name = args.asked.partition("@")[0]
    known = any(own.header.get("id") == name for own in loaded.files)
    return store if known else None


def _cmd_why(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    store = _is_note(args, config)
    if store is not None:
        return why_note(store, args.asked)
    chain = project_chain(config, quiet=args.json)
    payload, lines = why(chain, _found(chain, args.asked))
    return Reply(ExitCode.OK, {"command": "why", **payload}, lines, list(config.warnings))


def _cmd_impact(args: argparse.Namespace) -> Reply:
    config = project_config(args)
    store = _is_note(args, config)
    chain = None
    if store is not None:
        reply = impact_note(store, args.asked)
        if args.store is not None or not found_theories(config):
            return reply
        # a note can also be an assumption of a theory, and then more than notes rests on it
        chain = project_chain(config, quiet=args.json)
        key = _found(chain, args.asked)
        if key not in chain.same:
            return reply
        payload, lines = impact(chain, [key])
        reply.payload["chain"] = payload
        return replace(reply, lines=[*reply.lines, "", *lines])
    chain = project_chain(config, quiet=args.json)
    keys = [_found(chain, name) for name in (args.asked, *args.also)]
    payload, lines = impact(chain, keys)
    return Reply(ExitCode.OK, {"command": "impact", **payload}, lines, list(config.warnings))


def _options(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "asked",
        metavar="NAME",
        help="an assumption or result (kepler:gravity or gravity), a function, a claim, "
        "a condition, a source or a note",
    )
    sub.add_argument(
        "--store", default=None, metavar="DIR", help="look for a note in this directory alone"
    )
    config_option(sub)


def add_why(commands: Commands) -> None:
    text = "what something rests on: an assumption, a result, a function, a claim or a note"
    sub = commands.add_parser("why", help=text, description=text)
    _options(sub)
    plain(sub, "why", _cmd_why)


def add_impact(commands: Commands) -> None:
    text = "what rests on something, and what falls when it does not hold"
    sub = commands.add_parser("impact", help=text, description=text)
    _options(sub)
    sub.add_argument(
        "--also",
        action="append",
        default=[],
        metavar="NAME",
        help="withdraw this one at the same time (repeatable)",
    )
    plain(sub, "impact", _cmd_impact)
