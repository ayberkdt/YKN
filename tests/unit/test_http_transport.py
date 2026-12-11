"""The urllib transport, driven by an injected opener: no request leaves the process."""

from __future__ import annotations

import io
import urllib.error
from email.message import Message
from typing import Any

import pytest

from ykn.adapters.http import ALLOWED_HOSTS, UrllibTransport, _default_opener
from ykn.citations.verify import ServiceUnavailable

URL = "https://api.crossref.org/works/10.5555/ykn-test-1"


class FakeResponse(io.BytesIO):
    def __init__(self, status: int, body: bytes) -> None:
        super().__init__(body)
        self.status = status


class FakeOpener:
    def __init__(self, outcome: FakeResponse | BaseException) -> None:
        self.outcome = outcome
        self.calls: list[tuple[Any, float]] = []

    def __call__(self, request: Any, timeout: float) -> FakeResponse:
        self.calls.append((request, timeout))
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def transport(
    outcome: FakeResponse | BaseException, **kw: Any
) -> tuple[UrllibTransport, FakeOpener]:
    opener = FakeOpener(outcome)
    return UrllibTransport(user_agent="ykn-test", opener=opener, **kw), opener


def test_allowed_hosts_are_the_two_services() -> None:
    assert frozenset({"api.crossref.org", "api.datacite.org"}) == ALLOWED_HOSTS


@pytest.mark.parametrize(
    "url",
    [
        "http://api.crossref.org/works/x",
        "https://example.invalid/works/x",
        "https://user@api.crossref.org/works/x",
        "https://api.crossref.org:8443/works/x",
        "file:///etc/passwd",
    ],
)
def test_other_urls_are_refused_before_any_request(url: str) -> None:
    client, opener = transport(FakeResponse(200, b"{}"))
    with pytest.raises(ValueError, match="refusing"):
        client(url)
    assert opener.calls == []


def test_a_200_answer_is_returned_with_headers_and_timeout() -> None:
    client, opener = transport(FakeResponse(200, b'{"ok": 1}'), timeout=7.0)
    response = client(URL)
    assert (response.status, response.body) == (200, b'{"ok": 1}')
    request, timeout = opener.calls[0]
    assert timeout == 7.0
    assert request.get_header("User-agent") == "ykn-test"
    assert request.get_header("Accept") == "application/json"


@pytest.mark.parametrize("code", [404, 410, 429, 403, 503])
def test_http_errors_are_returned_as_statuses(code: int) -> None:
    error = urllib.error.HTTPError(URL, code, "x", Message(), io.BytesIO(b""))
    client, _ = transport(error)
    assert client(URL).status == code


@pytest.mark.parametrize(
    "error",
    [urllib.error.URLError("no route"), TimeoutError("timed out"), ConnectionResetError()],
)
def test_no_answer_is_service_unavailable(error: BaseException) -> None:
    client, _ = transport(error)
    with pytest.raises(ServiceUnavailable):
        client(URL)


def test_an_oversized_body_is_service_unavailable() -> None:
    client, _ = transport(FakeResponse(200, b"x" * 11), max_bytes=10)
    with pytest.raises(ServiceUnavailable, match="larger"):
        client(URL)


def test_redirects_off_the_allow_list_are_refused() -> None:
    import urllib.request

    opener = _default_opener(ALLOWED_HOSTS)
    director = opener.__self__
    handler = next(
        h for h in director.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)
    )
    request = urllib.request.Request(URL)
    with pytest.raises(ValueError, match="refusing"):
        handler.redirect_request(request, None, 302, "Found", Message(), "https://evil.invalid/")
    same = handler.redirect_request(request, None, 302, "Found", Message(), URL + "?x=1")
    assert same is not None
