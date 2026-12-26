"""The way to a first claim: ``ykn start`` and ``ykn test`` (ADR-0043)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from ykn._core.config import CONFIG_FILE, ProjectConfig
from ykn._core.files import write_whole
from ykn.adapters.pytest_run import FAILED, NONE_FOUND, PASSED, has_pytest, run_marked
from ykn.catalog.build import collect_inputs, import_root
from ykn.catalog.signatures import Function
from ykn.commands.catalog import cmd_catalog_build
from ykn.commands.evidence import audited, some_of_each
from ykn.commands.project import ignore, not_ignored
from ykn.commands.shell import (
    CommandError,
    ExitCode,
    Reply,
    clip,
    config_option,
    plain,
    project_config,
    say,
)
from ykn.evidence.first_claim import (
    WITHIN,
    Opening,
    Value,
    answered,
    converse,
    draft,
    read_values,
    split_input,
)
from ykn.evidence.marks import MARKER
from ykn.reporting.progress import Row, progress, rows
from ykn.reporting.summary import badge, badge_picture, markdown, plain_text, remarks

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


def _here(args: argparse.Namespace) -> ProjectConfig:
    """The configuration of the project; refused inside one, where a second would be made."""
    config = project_config(args)
    here = config.root.resolve()
    if config.source is None and not (here / ".git").exists():
        for above in here.parents:
            if (above / CONFIG_FILE).is_file() or (above / ".git").exists():
                raise CommandError(
                    f"the project starts in {above.as_posix()}: run this there",
                    kind="not_the_project",
                )
    return config


def _values_given(function: Function, given: Sequence[str]) -> dict[str, list[Value]]:
    values = {}
    for text in given:
        name, listed = split_input(function, text)
        values[name] = read_values(listed)
    return values


def _suggestions(opening: Opening) -> tuple[list[Function], list[str]]:
    found = opening.suggested()
    if not found:
        where = ", ".join(opening.config.roots)
        return [], [
            f"No function in {where} was seen to compute something from a few inputs.",
            "Name one: ykn start FUNCTION",
        ]
    lines = ["These functions compute something and take few inputs. Each is a good first claim:"]
    for number, (function, seen) in enumerate(found, start=1):
        others = seen.dependents
        rests = f", {others} other{'s rest' if others > 1 else ' rests'} on it" if others else ""
        lines.append(f"  {number}. {function.module}.{function.signature}")
        lines.append(f"     {function.path}:{function.line}{rests}")
        if function.summary:
            lines.append(f"     {clip(function.summary)}")
    return [function for function, _ in found], lines


def _chosen(opening: Opening, names: Sequence[str]) -> Function:
    """Ask for one of the listed functions, by its number, or for any other by its name."""
    numbered = {str(number): name for number, name in enumerate(names, start=1)}
    while True:
        asked = input("\nWhich one? A number or a name> ").strip()
        try:
            return opening.find(numbered.get(asked, asked))
        except ValueError as exc:
            say(f"  {exc}")


def _free_claim(opening: Opening, function: Function, name: str | None) -> str:
    """The id of the new claim; asks for a name when the first one is taken."""
    while True:
        try:
            return opening.claim_id(function, name or "main")
        except ValueError as exc:
            say(f"\n{exc}")
            name = input("Its name, such as limit or large_a> ").strip()


def _cmd_start(args: argparse.Namespace) -> Reply:
    """Write a first claim about one function, and the test that shows it."""
    config = _here(args)
    talk = not args.json and sys.stdin.isatty() and sys.stdout.isatty()
    try:
        opening = Opening.of(config)
        if args.function is None:
            listed, lines = _suggestions(opening)
            names = [function.symbol for function in listed]
            if not talk:
                lines += ["", f"next: ykn start {names[0]}"] if names else []
                return Reply(ExitCode.OK, {"command": "start", "functions": names}, lines)
            say("\n".join(lines))
            function = _chosen(opening, names)
        else:
            function = opening.find(args.function)
        values = _values_given(function, args.values or ())
        if talk:
            say(f"\n{function.module}.{function.signature}   {function.path}:{function.line}")
            if function.summary:
                say(f"  {clip(function.summary)}")
            claim_id = _free_claim(opening, function, args.name_)
            answers = converse(
                function, input, say, says=args.says, values=values, within=args.within
            )
            say("")
        elif args.says is None:
            needed = "".join(
                f" --for {p.name}=..." for p in function.parameters if p.default is None
            )
            raise ValueError(
                "nobody is there to answer questions; give the answers as options: "
                f'ykn start {function.symbol} --says "..."{needed}'
            )
        else:
            claim_id = opening.claim_id(function, args.name_ or "main")
            answers = answered(function, args.says, values, args.within or WITHIN)
        made = draft(opening, function, answers, claim_id)
    except EOFError:
        raise CommandError("stopped; nothing was written", kind="stopped") from None
    except ValueError as exc:
        raise CommandError(str(exc), kind="cannot_start") from None
    ignored = not_ignored(config.root)
    if not args.dry_run:
        try:
            for path, body in (
                (made.claim_path, made.claim_text),
                (made.test_path, made.test_text),
            ):
                target = config.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(body)
            if made.settings is not None:
                settings = config.source or config.root / CONFIG_FILE
                write_whole(settings.resolve(), made.settings.encode("utf-8"))
            ignore(config.root, ignored)
        except OSError as exc:
            raise CommandError(
                f"not everything could be written: {exc}",
                kind="unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
    after = ["ykn test"]
    if made.cases:
        after.insert(0, f"write the expected values in {made.test_path}, where it says ...")
        about = f"{made.cases} case{'s'[: made.cases != 1]}"
    else:
        after.insert(0, f"say in {made.test_path} which paper or book the formula is from")
        about = "which reads the source for the whole range"
    would = "would write" if args.dry_run else "wrote"
    lines = [
        f"{would} {made.claim_path}   the claim",
        f"{would} {made.test_path}   its test, {about}",
    ]
    if made.added:
        lines.append(f"{would} {', '.join(made.added)} in [tool.ykn] of {CONFIG_FILE}")
    if ignored:
        lines.append(f"{would} {', '.join(ignored)} in .gitignore")
    if args.dry_run:
        for path, body in ((made.claim_path, made.claim_text), (made.test_path, made.test_text)):
            lines += ["", f"--- {path}", *body.rstrip("\n").split("\n")]
    lines += ["", "next:", *(f"  {n}. {step}" for n, step in enumerate(after, start=1))]
    payload = {
        "command": "start",
        "dry_run": args.dry_run,
        "function": function.symbol,
        "claim_id": made.claim_id,
        "cases": made.cases,
        "files": {"claim": made.claim_path, "test": made.test_path},
        "settings": list(made.added),
        "ignored": ignored,
        "next": after,
    }
    return Reply(ExitCode.OK, payload, lines, list(config.warnings))


def _cmd_test(args: argparse.Namespace) -> Reply:
    """Run the marked tests of the project, record them and say what is shown."""
    config = _here(args)
    if config.source is None or not config.declared:
        raise CommandError(
            f"{CONFIG_FILE} has no [tool.ykn]; 'ykn start' writes a first claim and its test",
            kind="not_configured",
        )
    if args.badge is not None and Path(args.badge).suffix not in (".svg", ".json"):
        raise CommandError(
            f"--badge writes a picture (.svg) or the endpoint of shields.io (.json), not "
            f"{args.badge}",
            kind="bad_usage",
        )
    ran = PASSED if args.no_run else _run_tests(config, args)
    report, _ = audited(argparse.Namespace(config=args.config, policy=None))
    listed = rows(report.claims)
    against = [c for c in report.claims if c["support"] in ("contradicted", "review_required")]
    errors = [d for d in report.diagnostics if d.severity == "error" and d.code != "SE4004"]
    lines = [*([] if args.no_run else [""]), *progress(report.claims)]
    if errors:
        lines += ["", "Mistakes in the files:", *some_of_each(errors)]
    lines += ["", "ykn graph    draws what rests on what"]
    support = Counter(claim["support"] for claim in report.claims)
    waiting = args.strict and support["unsupported"] > 0
    failed = ran == FAILED or bool(against) or bool(errors) or waiting
    payload = {
        "command": "test",
        "tests_failed": ran == FAILED,
        "support": dict(sorted(support.items())),
        "claims": [
            {
                **{k: row.claim[k] for k in ("claim_id", "proposition", "support")},
                "sentence": plain_text(row.sentence),
                "next": None if row.then is None else plain_text(row.then),
            }
            for row in listed
        ],
        "errors": [str(d) for d in errors],
    }
    lines[:0] = _written(config, args, listed)
    code = ExitCode.POLICY_VIOLATION if failed else ExitCode.OK
    return Reply(code, payload, lines, list(config.warnings))


def _run_tests(config: ProjectConfig, args: argparse.Namespace) -> int:
    """Run the marked tests with pytest, which records them; the exit code of pytest."""
    if not has_pytest():
        raise CommandError(
            "pytest runs the tests and is not installed here: python -m pip install pytest",
            kind="no_pytest",
            code=ExitCode.INCOMPLETE,
        )
    assert config.source is not None
    sys.stdout.flush()
    ran = run_marked(
        config.root,
        config.source,
        [import_root(config.root, root) for root in config.roots],
        MARKER,
        args.pytest,
        stdout=sys.stderr if args.json else None,
    )
    if ran == NONE_FOUND:
        raise CommandError(
            "no test is marked with a claim; 'ykn start' writes a first claim and its test",
            kind="no_marked_test",
        )
    if ran not in (PASSED, FAILED):
        raise CommandError(
            f"pytest did not finish (exit code {ran}): mend what it reports above",
            kind="pytest_failed",
            code=ExitCode.INCOMPLETE,
        )
    if config.roots:
        cmd_catalog_build(argparse.Namespace(config=args.config, root=None, output=None))
    return ran


def _written(config: ProjectConfig, args: argparse.Namespace, listed: Sequence[Row]) -> list[str]:
    """Write the summary and the badge that were asked for; the remarks for GitHub as lines."""
    try:
        if args.summary is not None:
            with Path(args.summary).open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(markdown(listed))
        if args.badge is not None:
            picture = args.badge.endswith(".svg")
            text = badge_picture(listed) if picture else json.dumps(badge(listed), indent=2) + "\n"
            write_whole(Path(args.badge).resolve(), text.encode("utf-8"))
    except OSError as exc:
        raise CommandError(
            f"it could not be written: {exc}", kind="unwritable", code=ExitCode.INCOMPLETE
        ) from None
    if not args.annotate:
        return []
    built = collect_inputs(config).build().catalog
    methods = () if built is None else built["methods"]
    places = {m["method_id"]: str(m.get("location") or "") for m in methods}
    return remarks(listed, places, _inside_of_the_repository(config.root))


def _inside_of_the_repository(root: Path) -> str:
    """Where the project lies in the checkout, which GitHub's paths start from: ``pkg/``."""
    checkout = os.environ.get("GITHUB_WORKSPACE")
    here = root.resolve()
    if not checkout or not here.is_relative_to(Path(checkout).resolve()):
        return ""
    inside = here.relative_to(Path(checkout).resolve()).as_posix()
    return "" if inside == "." else f"{inside}/"


def add_start(commands: Commands) -> None:
    text = "write a first claim about one function and the test that shows it; asks what it needs"
    sub = commands.add_parser("start", help=text, description=text)
    sub.add_argument(
        "function",
        nargs="?",
        default=None,
        metavar="FUNCTION",
        help="its name: period, orbit.period or src/mylib/orbit.py:period (without it: ideas)",
    )
    sub.add_argument("--says", default=None, metavar="TEXT", help="what is true of its result")
    sub.add_argument(
        "--for",
        action="append",
        dest="values",
        metavar="INPUT=VALUES",
        help="the values to show it for, such as a=7000,42164, or for a formula a range, "
        "a=6500..42000 (once for each input)",
    )
    sub.add_argument(
        "--within", default=None, metavar="TOLERANCE", help=f"relative (default: {WITHIN})"
    )
    sub.add_argument(
        "--name", default=None, dest="name_", metavar="NAME", help="of the claim (default: main)"
    )
    sub.add_argument("--dry-run", action="store_true", help="show the files; write nothing")
    config_option(sub)
    plain(sub, "start", _cmd_start)


def add_test(commands: Commands) -> None:
    text = "run the tests that are marked with a claim, record them and say what is shown"
    sub = commands.add_parser("test", help=text, description=text)
    sub.add_argument("pytest", nargs="*", metavar="PYTEST_ARG", help="for pytest, after --")
    sub.add_argument(
        "--no-run",
        action="store_true",
        help="run nothing: say what the records of earlier runs show for the code as it is",
    )
    sub.add_argument(
        "--summary", default=None, metavar="FILE", help="add the report to this Markdown file"
    )
    sub.add_argument(
        "--badge",
        default=None,
        metavar="FILE",
        help="write a badge: a picture (.svg) or the endpoint of shields.io (.json)",
    )
    sub.add_argument(
        "--annotate",
        action="store_true",
        help="print remarks that GitHub Actions puts beside the functions",
    )
    sub.add_argument(
        "--strict", action="store_true", help="exit with 1 also when a claim is not shown yet"
    )
    config_option(sub)
    plain(sub, "test", _cmd_test)
