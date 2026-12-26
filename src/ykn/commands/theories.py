"""Assumptions and what follows from them: ``ykn theory`` (ADR-0045 to 0047)."""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, ProjectConfig, project_path
from ykn._core.errors import SchemaError
from ykn._core.files import write_whole
from ykn.chain.code import Links
from ykn.chain.notes import against_notes, has_notes, without_condition
from ykn.commands.notes import valid_store
from ykn.commands.shell import (
    CommandError,
    ExitCode,
    Reply,
    config_option,
    name_list,
    plain,
    project_config,
    some_count,
)
from ykn.memory import NoteStore
from ykn.reading.project import Sources
from ykn.reporting.chain import code_report
from ykn.reporting.theory import (
    check_theory,
    constant_quantities,
    find_laws,
    find_missing,
    lean_file,
    what_it_needs,
)
from ykn.reporting.theory_page import theory_page
from ykn.theory.document import STARTER, SUFFIX, load
from ykn.theory.polynomials import TooLarge
from ykn.theory.study import Study

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


_MOST_THEORIES: Final = 200


def read_study(path: str) -> Study:
    return Study(load(Path(path), Path(path).as_posix()))


def project_theories(config: ProjectConfig) -> list[Path]:
    """The theory files that the settings name, as seen from here."""
    try:
        paths = [project_path(config.root, p) for p in config.theories]
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    here = Path.cwd()
    return _theory_files(
        [(p.relative_to(here) if p.is_relative_to(here) else p).as_posix() for p in paths]
    )


def found_theories(config: ProjectConfig) -> list[Path]:
    """The theory files of a project: those of the settings, else all that are there."""
    if config.theories:
        return project_theories(config)
    here = Path.cwd()
    root = config.root.relative_to(here) if config.root.is_relative_to(here) else config.root
    return sorted(_below(root))[:_MOST_THEORIES]


def _below(directory: Path) -> Iterator[Path]:
    """The theory files below a directory, without those of hidden directories."""
    for path in directory.rglob(f"*{SUFFIX}"):
        if not any(part.startswith(".") for part in path.relative_to(directory).parts):
            yield path


def project_notes(config: ProjectConfig) -> str | None:
    """The directory of notes that the settings name."""
    if config.notes is None:
        return None
    try:
        return project_path(config.root, config.notes).as_posix()
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None


def theories_check(config: ProjectConfig, paths: Sequence[Path], store: str | None) -> Reply:
    """Whether theories stand, and whether notes, settings and functions say the same."""
    rows, lines, defects = list[dict[str, Any]](), list[str](), list[str]()
    notes: NoteStore | None = None
    sources: Sources | None = None
    for path in paths:
        try:
            study = read_study(str(path))
            payload, said = check_theory(study)
        except (SchemaError, TooLarge) as exc:
            defects.append(exc.message if isinstance(exc, SchemaError) else f"{path}: {exc}")
            continue
        lines += said
        lost = without_condition([study], config.withdrawn_assumptions)
        lost = [row for row in lost if not row["holds"]]
        payload["withdrawn"] = lost
        payload["holds"] &= not lost
        lines += [
            f"  withdrawn: {row['result']} needs {', '.join(row['needs'])}, which the settings "
            "no longer hold"
            for row in lost
        ]
        if has_notes(study):
            if store is None:
                lines.append("  it names notes that were not looked at: give --store DIR")
            else:
                notes = valid_store(store)[1] if notes is None else notes
                findings = against_notes(study, notes)
                payload["notes"] = [asdict(finding) for finding in findings]
                payload["holds"] &= not any(finding.wrong for finding in findings)
                lines += [
                    f"  {'notes differ' if f.wrong else 'notes'}: {f.name}: {f.text}"
                    for f in findings
                ]
        if study.theory.code:
            sources = sources or project_sources(config)
            found = Links(sources, study.theory).every()
            told, said = code_report(found, short=True)
            payload.update(told)
            payload["holds"] &= not any(c.verdict in ("differs", "missing") for c in found)
            lines += said
        rows.append(payload)
    lines += [f"error: {text}" for text in defects]
    code = ExitCode.OK if all(row["holds"] for row in rows) else ExitCode.POLICY_VIOLATION
    code = ExitCode.USAGE_ERROR if defects else code
    return Reply(code, {"theories": rows, "defects": defects}, lines)


@contextmanager
def asked_well() -> Iterator[None]:
    """A theory that cannot be read, or a name that is not in it, is an answer, not a crash."""
    try:
        yield
    except SchemaError as exc:
        raise CommandError(exc.message, kind="bad_theory") from None
    except TooLarge as exc:
        raise CommandError(
            f"the question is too large: {exc}", kind="too_large", code=ExitCode.INCOMPLETE
        ) from None


def _theory_files(paths: Sequence[str]) -> list[Path]:
    """The theory files among the paths, and those below the directories among them."""
    out: list[Path] = []
    for text in paths:
        path = Path(text)
        if path.is_dir():
            hidden = (p for p in path.rglob(f"*{SUFFIX}") if ".git" not in p.parts)
            found = sorted(islice(hidden, _MOST_THEORIES + 1))
            if not found:
                raise CommandError(f"no *{SUFFIX} file below {text}", kind="bad_usage")
            out += found
        else:
            out.append(path)
    if len(out) > _MOST_THEORIES:
        raise CommandError(f"more than {_MOST_THEORIES} theories", kind="bad_usage")
    return list(dict.fromkeys(out))


def _written(target: str, text: str, what: str) -> str:
    try:
        write_whole(Path(target), text.encode("utf-8"))
    except OSError as exc:
        raise CommandError(
            f"{what} could not be written: {exc}",
            kind="report_unwritable",
            code=ExitCode.INCOMPLETE,
        ) from None
    return f"wrote {Path(target).as_posix()}"


def _cmd_theory_new(args: argparse.Namespace) -> Reply:
    """A first theory to change into one's own."""
    path = Path(args.path)
    if not path.name.endswith(SUFFIX):
        path = path.with_name(path.name + SUFFIX)
    if path.exists():
        raise CommandError(f"{path.as_posix()} exists already", kind="bad_usage")
    line = _written(str(path), STARTER, "the theory")
    lines = [line, f"Next: change it, then run: ykn theory check {path.as_posix()}"]
    return Reply(ExitCode.OK, {"command": "theory new", "path": path.as_posix()}, lines)


def _cmd_theory_check(args: argparse.Namespace) -> Reply:
    """Whether the theories stand (exit code 1 when one of them does not)."""
    config = project_config(args)
    paths = _theory_files(args.paths) if args.paths else project_theories(config)
    store = args.store or project_notes(config)
    reply = theories_check(config, paths or _theory_files(["."]), store)
    reply.payload = {"command": "theory check", **reply.payload}
    return reply


def _cmd_theory_code(args: argparse.Namespace) -> Reply:
    """Whether functions compute what the theories say (exit code 1 when one does not)."""
    config = project_config(args)
    paths = _theory_files(args.paths) if args.paths else found_theories(config)
    rows, lines = list[dict[str, Any]](), list[str]()
    verdicts: list[str] = []
    with asked_well():
        theories = [load(path, path.as_posix()) for path in paths]
        named = [t for t in theories if t.code]
        if not named:
            raise CommandError(
                "no theory names a function: [code.NAME] says what one computes (ykn theory "
                "code --help)",
                kind="bad_usage",
            )
        sources = project_sources(config)
        for theory in named:
            found = Links(sources, theory).every()
            payload, said = code_report(found)
            verdicts += [own.verdict for own in found]
            rows.append({"theory": theory.where, "title": theory.title, **payload})
            lines += [f"{theory.where}: {theory.title}", *said]
    lines.append("  in exact arithmetic; for the rounding of floats: ykn read FUNCTION --from ...")
    return Reply(code_exit(verdicts), {"command": "theory code", "theories": rows}, lines)


def project_sources(config: ProjectConfig) -> Sources:
    try:
        return Sources.of(config)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None


def code_exit(verdicts: Sequence[str]) -> ExitCode:
    if any(verdict in ("differs", "missing") for verdict in verdicts):
        return ExitCode.POLICY_VIOLATION
    settled = all(verdict == "follows" for verdict in verdicts)
    return ExitCode.OK if settled else ExitCode.INCOMPLETE


def _cmd_theory_needs(args: argparse.Namespace) -> Reply:
    with asked_well():
        study = read_study(args.path)
        payload, lines = what_it_needs(study, study.ask(args.result))
    return Reply(ExitCode.OK, {"command": "theory needs", **payload}, lines)


def _cmd_theory_missing(args: argparse.Namespace) -> Reply:
    with asked_well():
        study = read_study(args.path)
        payload, lines = find_missing(study, study.ask(args.result), args.without, args.most)
    return Reply(ExitCode.OK, {"command": "theory missing", **payload}, lines)


def _cmd_theory_laws(args: argparse.Namespace) -> Reply:
    with asked_well():
        study = read_study(args.path)
        payload, lines = find_laws(study, args.among, args.without, args.with_, args.most)
    return Reply(ExitCode.OK, {"command": "theory laws", **payload}, lines)


def _cmd_theory_constant(args: argparse.Namespace) -> Reply:
    with asked_well():
        study = read_study(args.path)
        payload, lines = constant_quantities(study, args.of, args.degree, args.without, args.with_)
    return Reply(ExitCode.OK, {"command": "theory constant", **payload}, lines)


def _cmd_theory_lean(args: argparse.Namespace) -> Reply:
    """The derivations as Lean theorems (Lean itself is not run)."""
    with asked_well():
        text, payload = lean_file([read_study(str(path)) for path in _theory_files(args.paths)])
    lines = [text.rstrip()]
    if args.output is not None:
        lines = [_written(args.output, text, "the theorems")]
        lines.append(f"{len(payload['theorems'])} theorem(s); check them with: lean {args.output}")
        lines += [f"  left out: {name}: {why}" for name, why in payload["left_out"].items()]
    return Reply(ExitCode.OK, {"command": "theory lean", **payload, "text": text}, lines)


def _cmd_theory_page(args: argparse.Namespace) -> Reply:
    target = args.output or Path(args.path).name.removesuffix(SUFFIX) + ".html"
    if args.output is None and os.path.lexists(target):  # nobody said that it may go
        raise CommandError(
            f"{target} exists already; to write over it: --output {target}", kind="bad_usage"
        )
    with asked_well():
        line = _written(target, theory_page(read_study(args.path)), "the page")
    return Reply(ExitCode.OK, {"command": "theory page", "path": target}, [line])


def _degree(text: str) -> int:
    if text not in tuple("123456"):
        raise argparse.ArgumentTypeError("a number from 1 to 6")
    return int(text)


def add_theory(commands: Commands) -> None:
    text = "theories: which assumptions a result needs, what follows and what is missing"
    group = commands.add_parser("theory", help=text, description=text)
    actions = group.add_subparsers(dest="action", metavar="<action>")

    def without_option(sub: argparse.ArgumentParser, others: bool = False) -> None:
        sub.add_argument(
            "--without",
            action="append",
            default=[],
            metavar="NAME",
            help="leave this assumption out (repeatable)",
        )
        if others:
            sub.add_argument(
                "--with",
                dest="with_",
                action="append",
                default=[],
                metavar="NAME",
                help="make this other choice for the assumption it stands in for (repeatable)",
            )

    file_help = f"theory file (*{SUFFIX})"
    text = "write a small theory to start from"
    sub = actions.add_parser("new", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=f"the new file; {SUFFIX} is added")
    plain(sub, "theory new", _cmd_theory_new)
    text = "whether units fit, the assumptions can all hold, and every result follows from them"
    sub = actions.add_parser("check", help=text, description=text)
    sub.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="theory files or directories (default: those of [tool.ykn], or here)",
    )
    sub.add_argument("--store", default=None, metavar="DIR", help="the notes that they name")
    sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")
    plain(sub, "theory check", _cmd_theory_check)
    text = "whether the functions that a theory names compute what it says"
    sub = actions.add_parser(
        "code",
        help=text,
        description=text,
        epilog='an entry of a theory: [code.period] function = "orbits.period", gives = "T", '
        'takes = { mu = "G*(m1 + m2)" }; an input that is left out means the quantity of its name',
    )
    sub.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="theory files or directories (default: those of the project)",
    )
    config_option(sub)
    plain(sub, "theory code", _cmd_theory_code)
    text = "what a result needs: the part of every assumption, and what happens without it"
    sub = actions.add_parser("needs", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("result", metavar="RESULT", help="a result of the file, or any formula")
    plain(sub, "theory needs", _cmd_theory_needs)
    text = "what would make a result follow that does not"
    sub = actions.add_parser("missing", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("result", metavar="RESULT", help="a result of the file, or any formula")
    without_option(sub)
    sub.add_argument(
        "--most", type=some_count, default=8, metavar="N", help="most equations offered"
    )
    plain(sub, "theory missing", _cmd_theory_missing)
    text = "every law that the assumptions give between some quantities"
    sub = actions.add_parser("laws", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument(
        "--among",
        type=name_list,
        default=(),
        metavar="A,B,C",
        help="the quantities (default: those marked measured = true)",
    )
    without_option(sub, others=True)
    sub.add_argument("--most", type=some_count, default=40, metavar="N", help="most laws listed")
    plain(sub, "theory laws", _cmd_theory_laws)
    text = "what stays constant while everything moves, among sums of products"
    sub = actions.add_parser("constant", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument(
        "--of",
        type=name_list,
        default=(),
        metavar="A,B,1/C",
        help="what the products are made of, like x,y',1/r,log(m/m0) (default: the state, what is "
        "divided by, constants, but no functions)",
    )
    sub.add_argument(
        "--degree", type=_degree, default=2, metavar="N", help="most factors in a product (1-6)"
    )
    without_option(sub, others=True)
    plain(sub, "theory constant", _cmd_theory_constant)
    text = "write the derivations as Lean theorems, for Lean to check"
    sub = actions.add_parser("lean", help=text, description=text)
    sub.add_argument("paths", nargs="+", metavar="PATH", help="theory files or directories")
    sub.add_argument("--output", default=None, metavar="FILE", help="write a .lean file")
    plain(sub, "theory lean", _cmd_theory_lean)
    text = "draw a theory as a page: what holds, as long as what, and what happens otherwise"
    sub = actions.add_parser("page", help=text, description=text)
    sub.add_argument("path", metavar="FILE", help=file_help)
    sub.add_argument("--output", default=None, metavar="FILE", help="default: NAME.html, here")
    plain(sub, "theory page", _cmd_theory_page)
