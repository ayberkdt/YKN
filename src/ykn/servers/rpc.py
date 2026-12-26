"""JSON-RPC 2.0 between two programs that are joined by pipes (ADR-0053).

Agents and editors speak the same protocol and pack it differently: the Model Context Protocol
puts every message on a line of its own, the Language Server Protocol writes the length before it.
:class:`Lines` and :class:`Framed` read and write the one and the other.

A message comes from another program and is data: one that is too long, is no JSON or is no request
gets an error for an answer and does no harm.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from typing import Any, BinaryIO, Final

__all__ = [
    "INTERNAL_ERROR",
    "INVALID_PARAMS",
    "INVALID_REQUEST",
    "METHOD_NOT_FOUND",
    "PARSE_ERROR",
    "Framed",
    "Lines",
    "Pipe",
    "RpcError",
    "failure",
    "identified",
    "success",
]

PARSE_ERROR: Final = -32700
INVALID_REQUEST: Final = -32600
METHOD_NOT_FOUND: Final = -32601
INVALID_PARAMS: Final = -32602
INTERNAL_ERROR: Final = -32603

#: No message is longer than this.
MOST_BYTES: Final = 32 * 1024 * 1024


class RpcError(Exception):
    """An answer that says why there is none."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def success(message: Mapping[str, Any], result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def failure(message: Mapping[str, Any] | None, error: RpcError) -> dict[str, Any]:
    said: dict[str, Any] = {"code": error.code, "message": error.message}
    if error.data is not None:
        said["data"] = error.data
    asked = None if message is None else message.get("id")
    return {"jsonrpc": "2.0", "id": asked if identified({"id": asked}) else None, "error": said}


def identified(message: Mapping[str, Any]) -> bool:
    """Whether a message has an id, so that it wants an answer."""
    asked = message.get("id")
    return isinstance(asked, str | int) and not isinstance(asked, bool)


class Pipe:
    """Messages in and out; several threads may write."""

    def __init__(self, incoming: BinaryIO, outgoing: BinaryIO) -> None:
        self.incoming, self.outgoing = incoming, outgoing
        self._writing = threading.Lock()

    def read(self) -> Any:
        """The next message; ``None`` at the end, :class:`RpcError` for what is none."""
        while (data := self._next()) is not None:
            if data.strip():
                return self._parsed(data)
        return None

    def write(self, message: Any) -> None:
        text = json.dumps(message, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        # half of a surrogate pair cannot be sent; a file name may hold one
        data = self._packed(text.encode("utf-8", errors="replace"))
        with self._writing:
            self.outgoing.write(data)
            self.outgoing.flush()

    @staticmethod
    def _parsed(data: bytes) -> Any:
        try:
            return json.loads(data)
        except (ValueError, RecursionError):  # what is no UTF-8 is a ValueError too
            raise RpcError(PARSE_ERROR, "this is no JSON") from None

    def _next(self) -> bytes | None:
        raise NotImplementedError

    def _packed(self, data: bytes) -> bytes:
        raise NotImplementedError


class Lines(Pipe):
    """One message on each line."""

    def _next(self) -> bytes | None:
        line = self.incoming.readline(MOST_BYTES + 1)
        if len(line) > MOST_BYTES:
            while line and not line.endswith(b"\n"):  # the rest of it is no message either
                line = self.incoming.readline(MOST_BYTES)
            raise RpcError(INVALID_REQUEST, f"a message has at most {MOST_BYTES} bytes")
        return line or None

    def _packed(self, data: bytes) -> bytes:
        return data + b"\n"


class Framed(Pipe):
    """The length of each message in a header before it."""

    def _next(self) -> bytes | None:
        length: int | None = None
        while True:
            line = self.incoming.readline(8192)
            if not line:
                return None
            name, _, value = line.partition(b":")
            if name.strip().lower() == b"content-length" and value.strip().isdigit():
                length = int(value)
            elif not line.strip() and length is not None:
                break
        if length > MOST_BYTES:
            left = length
            while left > 0 and (part := self.incoming.read(min(left, 1 << 20))):
                left -= len(part)
            raise RpcError(INVALID_REQUEST, f"a message has at most {MOST_BYTES} bytes")
        data = self.incoming.read(length)
        return data if len(data) == length else None

    def _packed(self, data: bytes) -> bytes:
        return b"Content-Length: %d\r\n\r\n%b" % (len(data), data)
