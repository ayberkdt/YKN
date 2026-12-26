"""Messages between two programs: how they are packed, and what is none (ADR-0053)."""

from __future__ import annotations

import io
import json
import threading
from typing import Any

import pytest

from ykn.servers import rpc
from ykn.servers.rpc import Framed, Lines, Pipe, RpcError, failure, success

KINDS = (Lines, Framed)


def _packed(kind: type[Pipe], *messages: Any) -> bytes:
    out = io.BytesIO()
    pipe = kind(io.BytesIO(), out)
    for message in messages:
        pipe.write(message)
    return out.getvalue()


def _read(kind: type[Pipe], data: bytes) -> list[Any]:
    pipe = kind(io.BytesIO(data), io.BytesIO())
    out: list[Any] = []
    while True:
        try:
            message = pipe.read()
        except RpcError as error:
            out.append(error.code)
            continue
        if message is None:
            return out
        out.append(message)


@pytest.mark.parametrize("kind", KINDS)
def test_what_is_written_is_read(kind: type[Pipe]) -> None:
    said = [{"id": 1, "text": "a\nb"}, {"id": "ç", "text": "Δv \U0001f6f0"}, [1, 2], {}]
    assert _read(kind, _packed(kind, *said)) == said


def test_a_line_is_one_message() -> None:
    assert _packed(Lines, {"a": "x\ny"}) == b'{"a":"x\\ny"}\n'
    assert _read(Lines, b'\n  \n{"a": 1}\r\n{"a": 2}') == [{"a": 1}, {"a": 2}]


def test_a_frame_says_its_length_in_bytes() -> None:
    packed = _packed(Framed, {"a": "ç"})
    assert packed == 'Content-Length: 10\r\n\r\n{"a":"ç"}'.encode()
    # other headers, small letters and a frame that ends too early
    data = b"content-type: x\r\nCONTENT-LENGTH:  2\r\n\r\n{}Content-Length: 9\r\n\r\n{}"
    assert _read(Framed, data) == [{}]


@pytest.mark.parametrize("bad", [b"{", b"nothing", b"\xff\xfe", b"[" * 100_000, b'{"a": NaN'])
def test_what_is_no_json_is_an_error_and_the_next_message_is_read(bad: bytes) -> None:
    good = {"id": 7}
    assert _read(Lines, bad + b"\n" + _packed(Lines, good)) == [rpc.PARSE_ERROR, good]
    framed = b"Content-Length: %d\r\n\r\n%b" % (len(bad), bad)
    assert _read(Framed, framed + _packed(Framed, good)) == [rpc.PARSE_ERROR, good]


@pytest.mark.parametrize("kind", KINDS)
def test_a_message_that_is_too_long_is_passed_over(
    kind: type[Pipe], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rpc, "MOST_BYTES", 50)
    long, good = {"a": "x" * 500}, {"id": 1}
    assert _read(kind, _packed(kind, long, good)) == [rpc.INVALID_REQUEST, good]


def test_half_of_a_character_can_be_written() -> None:
    (read,) = _read(Lines, _packed(Lines, {"name": "a\udc80b"}))
    assert read == {"name": "a?b"}


def test_answers() -> None:
    assert success({"id": 3}, []) == {"jsonrpc": "2.0", "id": 3, "result": []}
    error = RpcError(-1, "no", {"why": 1})
    said = {"code": -1, "message": "no", "data": {"why": 1}}
    assert failure({"id": "x"}, error) == {"jsonrpc": "2.0", "id": "x", "error": said}
    for asked in (None, {}, {"id": None}, {"id": True}, {"id": [1]}, {"id": 1.5}):
        assert failure(asked, error)["id"] is None


def test_threads_do_not_mix_their_messages() -> None:
    out = io.BytesIO()
    pipe = Lines(io.BytesIO(), out)
    said = [{"thread": k, "text": "x" * 2000} for k in range(8)]
    threads = [
        threading.Thread(target=lambda m=m: [pipe.write(m) for _ in range(50)]) for m in said
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    read = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(read) == 400
    assert all(message in said for message in read)
