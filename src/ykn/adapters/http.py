"""The HTTPS transport of ``ykn refs verify --online`` (standard library ``urllib``).

:class:`UrllibTransport` implements :data:`ykn.citations.verify.Transport`.
Input limits (SSS-SEC-004) are enforced before and after the request:

* only ``https`` URLs on an allow-listed host are requested, and a redirect
  to any other scheme or host is refused;
* a body longer than ``max_bytes`` is not read past the limit and counts as
  no answer;
* a timeout, a connection or TLS failure and an oversized body raise
  :class:`~ykn.citations.verify.ServiceUnavailable`; an HTTP error status is
  returned as a response, so the caller can tell 404 (not found) from 429 or
  503 (no answer).

``urllib.request`` is imported only when the first request is made, so
importing this module costs nothing and opens nothing. The opener is
injectable for tests; the test suite never reaches the network.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final
from urllib.parse import urlsplit

from ykn.citations.verify import (
    CROSSREF_URL,
    DATACITE_URL,
    MAX_RESPONSE_BYTES,
    HttpResponse,
    ServiceUnavailable,
)

__all__ = ["ALLOWED_HOSTS", "DEFAULT_TIMEOUT", "UrllibTransport", "check_url"]

#: Hosts the transport may contact.
ALLOWED_HOSTS: Final = frozenset(urlsplit(u).hostname or "" for u in (CROSSREF_URL, DATACITE_URL))
#: Seconds to wait for a connection or a read.
DEFAULT_TIMEOUT: Final = 15.0


def check_url(url: str, allowed: frozenset[str] = ALLOWED_HOSTS) -> str:
    """Return ``url`` if it is ``https`` on an allowed host, else raise ``ValueError``."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in allowed or parts.username or parts.port:
        raise ValueError(f"refusing to request {url!r}: only https on {sorted(allowed)}")
    return url


Opener = Callable[..., Any]


def _default_opener(allowed: frozenset[str]) -> Opener:
    import urllib.request

    class _Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(
            self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
        ) -> Any:
            check_url(newurl, allowed)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(_Redirects()).open


class UrllibTransport:
    """``transport(url) -> HttpResponse`` over ``urllib``."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout: float = DEFAULT_TIMEOUT,
        max_bytes: int = MAX_RESPONSE_BYTES,
        allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
        opener: Opener | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.allowed_hosts = allowed_hosts
        self._opener = opener

    def __call__(self, url: str) -> HttpResponse:
        import urllib.error
        import urllib.request

        check_url(url, self.allowed_hosts)
        if self._opener is None:
            self._opener = _default_opener(self.allowed_hosts)
        request = urllib.request.Request(
            url, headers={"User-Agent": self.user_agent, "Accept": "application/json"}
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                status = int(response.status)
                body = response.read(self.max_bytes + 1)
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            exc.close()
            return HttpResponse(status, b"")
        except ValueError as exc:  # a refused redirect
            raise ServiceUnavailable(str(exc)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ServiceUnavailable(f"no answer: {reason}") from None
        if len(body) > self.max_bytes:
            raise ServiceUnavailable(f"response is larger than {self.max_bytes} bytes")
        return HttpResponse(status, body)
