"""The commands of ``ykn``, one module for each subject.

A module of this package has a function ``add_<command>`` for every command that it holds; the
function adds the parser of the command and names what answers it. :data:`HOLDS` says which module
holds which command, so that only the modules of the command that was asked for are read
(:func:`ykn.cli.build_parser`).

What answers a command returns a :class:`ykn.commands.shell.Reply` or raises a
:class:`ykn.commands.shell.CommandError`; it never prints and never ends the program.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

__all__ = ["HOLDS"]

#: The module that holds each command, in the order in which ``ykn --help`` lists them.
HOLDS: Final[Mapping[str, str]] = {
    "check": "check",
    "show": "notes",
    "why": "chain",
    "impact": "chain",
    "search": "notes",
    "bundle": "notes",
    "refs": "citations",
    "index": "notes",
    "catalog": "catalog",
    "evidence": "evidence",
    "verification": "verification",
    "method": "methods",
    "workflow": "workflows",
    "export": "export",
    "trace": "tracing",
    "scan": "project",
    "init": "project",
    "start": "claims",
    "test": "claims",
    "graph": "graph",
    "theory": "theories",
    "read": "reading",
    "docs": "docs",
    "slips": "slips",
    "doctor": "project",
    "mcp": "servers",
    "lsp": "servers",
}
