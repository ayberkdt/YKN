"""YKN for other programs: ``ykn mcp`` for agents and ``ykn lsp`` for editors (ADR-0053)."""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

from ykn._core.config import ConfigError, load_config
from ykn._core.text import visible
from ykn.commands import HOLDS
from ykn.commands.shell import CommandError, ExitCode, Reply, plain
from ykn.servers.mcp import Answer

if TYPE_CHECKING:
    from ykn.commands.shell import Commands


class _Unusable(Exception):
    """A command line that is none."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise _Unusable(message)


def ask(argv: list[str]) -> Answer:
    """What ``ykn`` answers to a command line, without a process and without printing."""
    parser = _Parser(prog="ykn")
    held = import_module(f"ykn.commands.{HOLDS[argv[0]]}")
    getattr(held, f"add_{argv[0]}")(parser.add_subparsers(dest="command"))
    try:
        reply: Reply = (args := parser.parse_args(argv)).handler(args)
    except _Unusable as error:
        return Answer([f"error: {error}"], int(ExitCode.USAGE_ERROR), failed=True)
    except CommandError as error:
        said = [*map(str, error.defects), *map(str, error.diagnostics), f"error: {error.message}"]
        return Answer([visible(line) for line in said], int(error.code), failed=True)
    except Exception as error:
        traceback.print_exc(file=sys.stderr)
        said = [f"error: ykn failed ({type(error).__name__}); the log of the server has more"]
        return Answer(said, int(ExitCode.INCOMPLETE), failed=True)
    warnings = [f"warning: {warning}" for warning in reply.warnings]
    lines = "\n".join([*warnings, *reply.lines]).strip("\n").split("\n")
    return Answer([visible(line) for line in lines], int(reply.code))


def _entered(directory: str) -> Path:
    """Make the project the current directory: every command starts from there."""
    try:
        root = load_config(cwd=Path(directory)).root
        os.chdir(root)
    except (ConfigError, OSError) as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    return Path.cwd()


def _cmd_mcp(args: argparse.Namespace) -> Reply:
    """Serve an agent until it goes away."""
    from ykn import __version__
    from ykn.servers.mcp import Server, serve
    from ykn.servers.rpc import Lines
    from ykn.servers.tools import INSTRUCTIONS, tools

    root = _entered(args.project)
    server = Server(tools(root), ask, version=__version__, instructions=INSTRUCTIONS)
    pipe = Lines(sys.stdin.buffer, sys.stdout.buffer)
    if sys.stdin.isatty():
        print(
            "ykn mcp waits for an agent on standard input; adoption/04_connections.md says how "
            "to connect one. Ctrl-D ends it.",
            file=sys.stderr,
        )
    out, sys.stdout = sys.stdout, sys.stderr  # nothing but messages may go to the agent
    try:
        serve(pipe, server)
    finally:
        sys.stdout = out
    return Reply(ExitCode.OK, {"command": "mcp"}, [])


def _cmd_lsp(args: argparse.Namespace) -> Reply:
    """Serve an editor until it goes away."""
    from ykn import __version__
    from ykn.servers.lsp import Editor
    from ykn.servers.rpc import Framed

    root = Path(args.project).resolve()
    if not root.is_dir():
        raise CommandError(f"{args.project} is no directory", kind="bad_usage")
    pipe = Framed(sys.stdin.buffer, sys.stdout.buffer)
    out, sys.stdout = sys.stdout, sys.stderr  # nothing but messages may go to the editor
    try:
        code = Editor(pipe, root, __version__).serve()
    finally:
        sys.stdout = out
    return Reply(ExitCode.OK if code == 0 else ExitCode.POLICY_VIOLATION, {"command": "lsp"}, [])


def add_mcp(commands: Commands) -> None:
    text = "answer an agent's questions about the project (Model Context Protocol, over stdio)"
    sub = commands.add_parser("mcp", help=text, description=text)
    sub.add_argument("--project", default=".", metavar="DIR", help="project directory")
    plain(sub, "mcp", _cmd_mcp)


def add_lsp(commands: Commands) -> None:
    text = "show in an editor what is shown of each function (Language Server Protocol, over stdio)"
    sub = commands.add_parser("lsp", help=text, description=text)
    sub.add_argument(
        "--project",
        default=".",
        metavar="DIR",
        help="project directory, when the editor does not say which folder is open",
    )
    sub.add_argument("--stdio", action="store_true", help="some editors add this; nothing changes")
    plain(sub, "lsp", _cmd_lsp)
