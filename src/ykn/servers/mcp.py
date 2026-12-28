"""YKN for an agent: a server for the Model Context Protocol (``ykn mcp``, ADR-0053).

The server speaks over standard input and output. It answers both ways of the protocol: the
revision 2026-07-28, in which every request says in its ``_meta`` which revision it uses and
nothing is agreed on before, and the older ones, which begin with ``initialize``. No request
depends on an earlier one, so both can arrive at the same server.

It offers tools only, and every tool reads: none runs code of the project and none writes a file.
A tool is a command of ``ykn`` (:mod:`ykn.servers.tools`); its answer holds the command line, the
text of the command and its exit code, so that an agent can report what was asked and a person can
ask it again.

One thread reads. What needs no work, such as ``ping``, is answered at once, also while a tool is
still working; the tools work one after the other.
"""

from __future__ import annotations

import queue
import shlex
import sys
import threading
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn.servers.rpc import (
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    Pipe,
    RpcError,
    failure,
    identified,
    success,
)

__all__ = ["CURRENT", "EARLIER", "Answer", "Server", "Tool", "serve"]

#: The revision without a handshake, and those with one, the newest first.
CURRENT: Final = "2026-07-28"
EARLIER: Final = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

_VERSION: Final = "io.modelcontextprotocol/protocolVersion"
_SERVER: Final = "io.modelcontextprotocol/serverInfo"
_UNSUPPORTED_VERSION: Final = -32022
#: How long a client may keep the list of tools, in milliseconds: it changes with the version only.
_KEEP: Final = 3_600_000
#: Most characters of an answer; an agent has to read all of them.
MOST_TEXT: Final = 60_000


@dataclass(frozen=True, slots=True)
class Answer:
    """What a command says: its lines, its exit code, and whether it could not answer."""

    lines: Sequence[str]
    code: int
    failed: bool = False


@dataclass(frozen=True, slots=True)
class Tool:
    """A command that an agent can ask."""

    name: str
    title: str
    description: str
    #: The arguments as properties of a JSON schema, and those that have to be there.
    takes: Mapping[str, Mapping[str, Any]]
    needs: tuple[str, ...]
    #: The command line for some arguments.
    argv: Callable[[Mapping[str, Any]], list[str]]

    def described(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {name: dict(schema) for name, schema in self.takes.items()},
                "required": list(self.needs),
                "additionalProperties": False,
            },
            "annotations": {
                "title": self.title,
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        }

    def mistake(self, given: Mapping[str, Any]) -> str | None:
        """What is wrong with the arguments of a call, in words that help to mend them."""
        for name in given:
            if name not in self.takes:
                return f"{self.name} takes {', '.join(self.takes) or 'nothing'}, not {name!r}"
        for name in self.needs:
            if name not in given:
                return f"{self.name} needs {name}: {self.takes[name]['description']}"
        for name, value in given.items():
            if not _fits(value, self.takes[name]):
                return f"{name} has to be {_KINDS[self.takes[name]['type']]}"
        return None


#: The types of the arguments that a tool can have, in words.
_KINDS: Final = {
    "string": "a text",
    "array": "a list of texts",
    "object": "a table of texts",
    "boolean": "true or false",
}


def _fits(value: object, schema: Mapping[str, Any]) -> bool:
    if schema["type"] == "string":
        return isinstance(value, str) and "\0" not in value
    if schema["type"] == "array":
        return isinstance(value, list) and all(isinstance(part, str) for part in value)
    if schema["type"] == "object":
        return isinstance(value, dict) and all(isinstance(part, str) for part in value.values())
    if schema["type"] == "boolean":
        return isinstance(value, bool)
    return True


class Server:
    """Answers single messages; it keeps nothing between two of them."""

    def __init__(
        self,
        tools: Sequence[Tool],
        ask: Callable[[list[str]], Answer],
        *,
        version: str,
        instructions: str,
    ) -> None:
        self.tools = {tool.name: tool for tool in tools}
        self.ask = ask
        self.info = {"name": "ykn", "title": "YKN", "version": version}
        self.instructions = instructions

    def answer(self, message: Any) -> Any:
        """The answer to a message, or ``None`` when it wants none."""
        if isinstance(message, list):  # several at once: the revision 2025-03-26 has that
            answers = [a for a in map(self.answer, message) if a is not None]
            if message:
                return answers or None
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            if isinstance(message, dict) and ("result" in message or "error" in message):
                return None  # an answer to a request that this server never makes
            return failure(None, RpcError(INVALID_REQUEST, "this is no request"))
        if "id" not in message:
            return None  # a notification
        try:
            if not identified(message):
                raise RpcError(INVALID_REQUEST, "the id of a request is a text or a whole number")
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise RpcError(INVALID_PARAMS, "params is an object")
            return success(message, self._result(message["method"], params))
        except RpcError as error:
            return failure(message, error)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return failure(message, RpcError(INTERNAL_ERROR, "ykn mcp failed; see its log"))

    def _result(self, method: str, params: Mapping[str, Any]) -> dict[str, Any]:
        meta = params.get("_meta")
        version = meta.get(_VERSION) if isinstance(meta, dict) else None
        if version is not None and version != CURRENT:
            data = {"supported": [CURRENT], "requested": str(version)}
            raise RpcError(_UNSUPPORTED_VERSION, f"this server speaks {CURRENT}", data)
        if method == "initialize":
            return self._initialized(params)
        result = self._found(method, params)
        if version is None and method != "server/discover":
            return result
        keeps = {} if method == "tools/call" else {"ttlMs": _KEEP, "cacheScope": "private"}
        return {**result, **keeps, "resultType": "complete", "_meta": {_SERVER: self.info}}

    def _found(self, method: str, params: Mapping[str, Any]) -> dict[str, Any]:
        match method:
            case "server/discover":
                return {
                    "supportedVersions": [CURRENT, *EARLIER],
                    "capabilities": {"tools": {}},
                    "instructions": self.instructions,
                }
            case "ping":
                return {}
            case "tools/list":
                return {"tools": [tool.described() for tool in self.tools.values()]}
            case "tools/call":
                return self._called(params)
        raise RpcError(METHOD_NOT_FOUND, f"this server has no {method}")

    def _initialized(self, params: Mapping[str, Any]) -> dict[str, Any]:
        asked = params.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in EARLIER else EARLIER[0],
            "capabilities": {"tools": {}},
            "serverInfo": self.info,
            "instructions": self.instructions,
        }

    def _called(self, params: Mapping[str, Any]) -> dict[str, Any]:
        tool = self.tools.get(str(params.get("name")))
        if tool is None:
            known = ", ".join(self.tools)
            raise RpcError(INVALID_PARAMS, f"there is no tool {params.get('name')!r}: {known}")
        given = params.get("arguments")
        given = {} if given is None else given
        if not isinstance(given, dict):
            raise RpcError(INVALID_PARAMS, "arguments is an object")
        # An agent can mend a mistake that it reads in the answer, not one that its client keeps.
        if (mistake := tool.mistake(given)) is not None:
            return _said(mistake, failed=True)
        try:
            argv = tool.argv(given)
        except ValueError as error:
            return _said(str(error), failed=True)
        found = self.ask(argv)
        lines = [f"$ ykn {shlex.join(argv)}", *found.lines, f"exit code {found.code}"]
        return _said(_cut(lines), failed=found.failed)


def _said(text: str, *, failed: bool) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def _cut(lines: Sequence[str]) -> str:
    """The lines, without those in the middle when nobody would read all of them."""
    text = "\n".join(lines)
    if len(text) <= MOST_TEXT:
        return text
    lines = text.split("\n")
    end = [line[:500] for line in lines[-4:]]
    room = MOST_TEXT - len("\n".join(end)) - 100
    start: list[str] = []
    for line in lines[:-4]:
        room -= len(line) + 1
        if room < 0:
            break
        start.append(line)
    left = len(lines) - len(start) - len(end)
    said = f"... {left} lines are left out; ask about less to see them ..."
    return "\n".join([*start, said, *end])


#: What is answered while a tool is still working.
_AT_ONCE: Final = ("ping", "initialize", "server/discover", "tools/list")


def serve(pipe: Pipe, server: Server) -> None:
    """Answer until nobody writes any more."""
    waiting: queue.Queue[Any] = queue.Queue()
    queued: dict[Any, bool] = {}  # the requests that nobody works on yet: whether they stand

    def work() -> None:
        while (message := waiting.get()) is not None:
            if queued.pop(_id_of(message), True):
                _send(pipe, server.answer(message))

    worker = threading.Thread(target=work, name="ykn mcp tools", daemon=True)
    worker.start()
    while True:
        try:
            message = pipe.read()
        except RpcError as error:
            _send(pipe, failure(None, error))
            continue
        if message is None:
            break
        method = message.get("method") if isinstance(message, dict) else None
        if method == "notifications/cancelled":
            params = message.get("params")
            asked = params.get("requestId") if isinstance(params, dict) else None
            if identified({"id": asked}) and asked in queued:
                queued[asked] = False
        elif method in _AT_ONCE:
            _send(pipe, server.answer(message))
        else:
            if (asked := _id_of(message)) is not None:
                queued[asked] = True
            waiting.put(message)
    waiting.put(None)
    worker.join()


def _id_of(message: Any) -> str | int | None:
    found = message.get("id") if isinstance(message, dict) else None
    return found if identified({"id": found}) else None


def _send(pipe: Pipe, message: Any) -> None:
    if message is None:
        return
    try:
        pipe.write(message)
    except (OSError, ValueError):
        return  # the other side is gone; reading ends soon
