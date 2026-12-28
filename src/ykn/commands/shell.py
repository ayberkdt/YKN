"""What every command shares: how it answers, how it fails and what its options look like."""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, TextIO

from ykn._core.config import DEFAULT_CATALOG, POLICIES, ConfigError, ProjectConfig, load_config
from ykn._core.diagnostics import Diagnostic
from ykn._core.text import visible, visible_json


class ExitCode(IntEnum):
    """Process exit codes of every ``ykn`` command."""

    OK = 0
    POLICY_VIOLATION = 1
    USAGE_ERROR = 2
    INCOMPLETE = 3


#: Version of the response envelope, matching the ``schema_version`` const of
#: the response schemas under ``schemas/``.
RESPONSE_SCHEMA_VERSION: Final = "1.0"


#: So many things that are not read of a function are named; how many more there are is said.
_MOST_UNREAD: Final = 8
#: Fields every JSON response carries, set by :func:`envelope`.
ENVELOPE_FIELDS: Final = ("schema_version", "truncated", "next_cursor", "warnings")


def envelope(
    payload: Mapping[str, Any],
    *,
    truncated: bool = False,
    next_cursor: str | None = None,
    warnings: Iterable[str] = (),
    catalog_digest: str | None = None,
) -> dict[str, Any]:
    """Return ``payload`` wrapped in the response envelope.

    The payload may not set an envelope field itself; ``catalog_digest`` is
    added only when given. A truncated response must name the cursor that
    continues it, and a cursor implies truncation.
    """
    reserved = {*ENVELOPE_FIELDS, "catalog_digest"} & payload.keys()
    if reserved:
        raise ValueError(f"payload sets envelope fields: {sorted(reserved)}")
    if not isinstance(truncated, bool):
        raise TypeError("truncated must be a bool")
    if next_cursor is not None and not isinstance(next_cursor, str):
        raise TypeError("next_cursor must be a string or None")
    if truncated != (next_cursor is not None):
        raise ValueError("truncated is true exactly when next_cursor is given")
    warning_list = list(warnings)
    if not all(isinstance(w, str) for w in warning_list):
        raise TypeError("warnings must be strings")
    out: dict[str, Any] = {
        "schema_version": RESPONSE_SCHEMA_VERSION,
        "truncated": truncated,
        "next_cursor": next_cursor,
        "warnings": warning_list,
    }
    if catalog_digest is not None:
        out["catalog_digest"] = catalog_digest
    out.update(payload)
    return out


def emit_json(
    payload: Mapping[str, Any],
    *,
    stream: TextIO | None = None,
    truncated: bool = False,
    next_cursor: str | None = None,
    warnings: Iterable[str] = (),
    catalog_digest: str | None = None,
) -> None:
    """Write one enveloped JSON response and a newline to ``stream`` (default stdout).

    Keys are sorted so that the same response always has the same text;
    ``NaN`` and infinities are refused.
    """
    document = envelope(
        payload,
        truncated=truncated,
        next_cursor=next_cursor,
        warnings=warnings,
        catalog_digest=catalog_digest,
    )
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False)
    out = sys.stdout if stream is None else stream
    out.write(visible_json(text) + "\n")


DEFAULT_STORE: Final = "notes"


class CommandError(Exception):
    """A command cannot answer; carries the exit code and, for --json, a kind."""

    def __init__(
        self,
        message: str,
        *,
        kind: str,
        code: ExitCode = ExitCode.USAGE_ERROR,
        defects: Sequence[FileDefect] = (),
        warnings: Sequence[str] = (),
        diagnostics: Sequence[Diagnostic] = (),
    ) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code
        self.defects = tuple(defects)
        self.warnings = tuple(warnings)
        self.diagnostics = tuple(diagnostics)


@dataclass
class Reply:
    """What a command answers: exit code, JSON payload, human lines, warnings, cursor."""

    code: ExitCode
    payload: dict[str, Any]
    lines: list[str]
    warnings: list[str] = field(default_factory=list)
    next_cursor: str | None = None
    catalog_digest: str | None = None


def bullets(items: Iterable[str]) -> list[str]:
    lines = [f"  - {item}" for item in items]
    return lines or ["  (none)"]


def worst_code(codes: Iterable[ExitCode]) -> ExitCode:
    """Combine exit codes: could not complete > usage or schema > policy > success."""
    rank = {ExitCode.OK: 0, ExitCode.POLICY_VIOLATION: 1, ExitCode.USAGE_ERROR: 2}
    return max(codes, key=lambda c: rank.get(c, 3), default=ExitCode.OK)


def project_config(args: argparse.Namespace) -> ProjectConfig:
    try:
        return load_config(None if args.config is None else Path(args.config))
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    except OSError as exc:
        raise CommandError(
            f"configuration could not be read: {exc}",
            kind="config_unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None


_MAX_WARNING: Final = 300


def clip(text: str) -> str:
    return text if len(text) <= _MAX_WARNING else text[: _MAX_WARNING - 3] + "..."


#: Most per-output lines ``trace diff`` prints (``--json`` lists every output).
DIFF_LINES: Final = 20


#: The most lines that are printed about a whole project: about fifty test skeletons.
LONG_TEXT: Final = 2000


def readable(lines: list[str], asked: object, what: str, instead: str) -> list[str]:
    """``lines``, or what there is and how to ask for less, when nobody can read so many."""
    if asked or len(lines) <= LONG_TEXT:
        return lines
    return [f"{what}: {len(lines)} lines are too many to read here", instead]


_RFC3339: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def generated_at(given: str | None) -> str:
    """``--generated-at``, else ``SOURCE_DATE_EPOCH``, else the current UTC second."""
    if given is not None:
        return given
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "")
    moment = (
        datetime.fromtimestamp(int(epoch), tz=UTC)
        if re.fullmatch(r"[0-9]{1,12}", epoch)
        else datetime.now(tz=UTC)
    )
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp(text: str) -> str:
    if _RFC3339.fullmatch(text) is None:
        raise argparse.ArgumentTypeError("a UTC time such as 2026-12-11T00:00:00Z")
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise argparse.ArgumentTypeError("not a valid date and time") from None
    return text


#: From this many source files the rebuild check says on standard error that it runs.
LARGE_TREE: Final = 200


#: Past this many seconds a command says on standard error what it is still doing.
SLOW_SECONDS: Final = 0.4


def elapsed_printer(after: float = 0.0) -> Callable[[str], None]:
    """A progress line on standard error, prefixed with the seconds since it was made.

    What comes in the first ``after`` seconds is not worth a line.
    """
    start = time.monotonic()

    def progress(line: str) -> None:
        if (elapsed := time.monotonic() - start) >= after:
            print(f"[{elapsed:5.1f}s] {line}", file=sys.stderr, flush=True)

    return progress


def say(text: object, stream: TextIO | None = None) -> None:
    """Print for a reader; the text may hold anything that the project holds."""
    print(visible(str(text)), file=stream)


@contextmanager
def while_read() -> Iterator[None]:
    """Write to standard output for as long as somebody reads it.

    ``ykn ... | head`` closes the pipe before all is written. What was asked for is done by then:
    that is no error of the command, and its exit code stays.
    """
    try:
        yield
        sys.stdout.flush()
    except OSError as exc:
        if exc.errno not in (errno.EPIPE, errno.EINVAL):  # the second one is said on Windows
            raise
        with suppress(OSError, ValueError):  # Python writes what is left when it ends
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def run(args: argparse.Namespace) -> int:
    """Run a command, print human or JSON output and return the exit code."""
    try:
        reply: Reply = args.handler(args)
    except CommandError as exc:
        with while_read():
            _say_error(args, exc)
        return int(exc.code)
    with while_read():
        if args.json:
            emit_json(
                reply.payload,
                warnings=reply.warnings,
                truncated=reply.next_cursor is not None,
                next_cursor=reply.next_cursor,
                catalog_digest=reply.catalog_digest,
            )
        else:
            for warning in reply.warnings:
                say(f"warning: {warning}", sys.stderr)
            if reply.lines:
                say("\n".join(reply.lines))
    return int(reply.code)


def _say_error(args: argparse.Namespace, exc: CommandError) -> None:
    if args.json:
        error = {"kind": exc.kind, "message": exc.message}
        body = {"command": args.name, "error": error}
        if exc.defects:
            body["defects"] = [d.as_dict() for d in exc.defects]
        if exc.diagnostics:
            body["diagnostics"] = [d.as_dict() for d in exc.diagnostics]
        emit_json(body, warnings=exc.warnings)
    else:
        for defect in exc.defects:
            say(defect, sys.stderr)
        for diagnostic in exc.diagnostics:
            say(diagnostic, sys.stderr)
        say(f"ykn {args.name}: error: {exc.message}", sys.stderr)


def name_list(text: str) -> tuple[str, ...]:
    out = tuple(part.strip() for part in text.split(",") if part.strip())
    if not out:
        raise argparse.ArgumentTypeError("names with commas between them")
    return out


def not_read(unread: Sequence[tuple[str, int, str]]) -> list[str]:
    """What of a function is not read, for a person: the first of it, with the reasons."""
    if not unread:  # one of its ways gives no number, and that is all
        return []
    lines = ["read in part; what is not read stands for any value:"]
    for text, line, why in unread[:_MOST_UNREAD]:
        lines.append(f"  line {line}: {text}{f' ({why})' if why else ''}")
    if len(unread) > _MOST_UNREAD:
        lines.append(f"  and {len(unread) - _MOST_UNREAD} more")
    return lines


def some_count(text: str) -> int:
    if re.fullmatch(r"[0-9]{1,3}", text) is None or int(text) < 1:
        raise argparse.ArgumentTypeError("a number from 1 to 999")
    return int(text)


# --- what the parsers of the commands share ------------------------------------------------

if TYPE_CHECKING:
    from ykn.memory import FileDefect

    #: Where a command adds its parser.
    Commands = argparse._SubParsersAction[argparse.ArgumentParser]


def plain(sub: argparse.ArgumentParser, name: str, handler: Any) -> None:
    sub.add_argument("--json", action="store_true", help="print one JSON response")
    sub.set_defaults(handler=handler, name=name)


def common(sub: argparse.ArgumentParser, name: str, handler: Any) -> None:
    """The options of a command that reads the note store."""
    sub.add_argument(
        "--store",
        default=DEFAULT_STORE,
        metavar="DIR",
        help=f"note store directory (default: {DEFAULT_STORE})",
    )
    plain(sub, name, handler)


def catalog_option(sub: argparse.ArgumentParser, what: str) -> None:
    sub.add_argument(
        "--catalog",
        default=None,
        metavar="FILE",
        help=f"{what} (default: [tool.ykn] catalog, else {DEFAULT_CATALOG})",
    )


def config_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--config", default=None, metavar="FILE", help="default: ./pyproject.toml")


def policy_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--policy",
        choices=POLICIES,
        default=None,
        help="development or release (default: [tool.ykn] policy, else development)",
    )


def rebuild_option(sub: argparse.ArgumentParser) -> None:
    sub.add_argument(
        "--no-rebuild-check",
        action="store_true",
        help="skip rebuilding the catalog from the sources to compare digests "
        "(faster on large trees; a hand-edited catalog with a recomputed digest "
        "is then not noticed)",
    )
