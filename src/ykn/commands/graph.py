"""What rests on what: ``ykn graph`` (ADR-0044)."""

from __future__ import annotations

import argparse
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ykn._core.config import CONFIG_FILE, ConfigError, ProjectConfig, load_config
from ykn._core.files import write_whole
from ykn._core.text import alike
from ykn.catalog.dependence import dependence
from ykn.catalog.survey import read_project
from ykn.commands.shell import SLOW_SECONDS, CommandError, ExitCode, Reply, elapsed_printer, plain
from ykn.evidence.audit import AuditIncomplete, run_audit
from ykn.evidence.first_claim import Opening
from ykn.reporting.graph import (
    Graph,
    claims_by_function,
    drawn,
    module_of_function,
    outline,
    rows,
    summary,
    why_start,
)
from ykn.reporting.graph_page import graph_page, graph_svg

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


#: Functions that a graph offers for a next claim.
_MOST_STARTS: Final = 5


def _project_name(config: ProjectConfig) -> str:
    try:
        text = (config.root / CONFIG_FILE).read_bytes().decode("utf-8")
        name = tomllib.loads(text).get("project", {}).get("name")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, AttributeError):
        name = None
    return name if isinstance(name, str) and name else config.root.resolve().name


def _about(graph: Graph, asked: str) -> list[str]:
    """The functions that a name means: one, or those of a class, a module or a package."""
    functions = graph.of.functions
    dotted = asked.removesuffix(".py").replace("/", ".")
    found = [n for n, f in functions.items() if asked == f.path or f"{n}.".startswith(f"{dotted}.")]
    if not found:  # the end of a name is enough: period, orbit.period, orbit
        found = [
            name
            for name, function in functions.items()
            if any(f".{end}".endswith(f".{dotted}") for end in (name, module_of_function(function)))
        ]
    if not found:
        modules = dict.fromkeys(map(module_of_function, functions.values()))
        near = alike(dotted, [*functions, *modules])
        hint = f"; did you mean {' or '.join(near)}?" if near else ""
        raise CommandError(
            f"no computing function or module {asked!r} in the project{hint}", kind="unknown_name"
        )
    return found


def _cmd_graph(args: argparse.Namespace) -> Reply:
    """What rests on what in a project, with what is shown of it (ADR-0044)."""
    root = Path(args.path)
    if not root.is_dir():
        raise CommandError(f"not a directory: {root.as_posix()}", kind="bad_usage")
    target = None if args.output is None else Path(args.output)
    if target is not None and target.suffix not in (".html", ".svg"):
        raise CommandError("--output ends in .html or .svg", kind="bad_usage")
    try:
        config = load_config(cwd=root)
        opening = Opening.of(config)
        claims = claims_by_function(run_audit(config)) if opening.claims else {}
    except (ConfigError, ValueError) as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    except (AuditIncomplete, OSError) as exc:
        raise CommandError(str(exc), kind="inputs_unreadable", code=ExitCode.INCOMPLETE) from None
    progress = None if args.quiet or args.json else elapsed_printer(SLOW_SECONDS)
    project = read_project(root, roots=opening.config.roots, progress=progress)
    every = [function.symbol for function, _ in opening.suggested(project, most=None)]
    graph = Graph(_project_name(config), dependence(project, claims), claims, every)
    focus = [] if args.about is None else _about(graph, args.about)
    graph = graph.around(focus) if focus else graph
    graph = replace(graph, starts=graph.starts[:_MOST_STARTS])
    picture = drawn(graph, focus)
    lines = [f"{graph.title}: {summary(graph)}"]
    if target is not None:
        body = graph_page(graph, focus) if target.suffix == ".html" else graph_svg(graph, focus)
        try:
            write_whole(target, body.encode("utf-8"))
        except OSError as exc:
            raise CommandError(
                f"the graph could not be written: {exc}",
                kind="report_unwritable",
                code=ExitCode.INCOMPLETE,
            ) from None
        lines.append(f"wrote {target.as_posix()}")
    elif picture.nodes:
        what = "modules" if picture.grouped else "functions"
        lines += ["", f"What rests on what (below each of the {what}, what it rests on):"]
        lines += outline(picture)
    if target is None:
        if graph.starts:
            lines += ["", "Where to start: no claim yet, and the most rests on the first"]
            lines += [f"  {name}: {why_start(graph.of.functions[name])}" for name in graph.starts]
        lines.append("")
        if graph.starts:
            lines.append(f"next: ykn start {graph.starts[0]}")
        about = f" --about {args.about}" if args.about else ""
        lines.append(f"draw it: ykn graph{about} --output graph.html")
    payload = {
        "command": "graph",
        "title": graph.title,
        "output": args.output,
        "functions": rows(graph),
        "left_out": graph.of.left_out,
        "start": list(graph.starts),
    }
    return Reply(ExitCode.OK, payload, lines, list(config.warnings))


def add_graph(commands: Commands) -> None:
    text = "draw what rests on what in a project, and what is shown of it; needs no settings"
    sub = commands.add_parser("graph", help=text, description=text)
    sub.add_argument("path", nargs="?", default=".", metavar="DIR", help="project directory")
    sub.add_argument(
        "--about",
        default=None,
        metavar="NAME",
        help="only what this function or module rests on, and what rests on it",
    )
    sub.add_argument(
        "--output",
        default=None,
        metavar="FILE",
        help="write a page (.html) or the picture alone (.svg); without it: text",
    )
    sub.add_argument("--quiet", action="store_true", help="no progress lines on stderr")
    plain(sub, "graph", _cmd_graph)
