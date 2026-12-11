"""YKN: an axiomatic research memory and evidence provenance toolkit.

Importing this package has no side effects: it opens no socket, writes no
file, scans no repository and configures no logging (SSS-PKG-004). The
version has a single source, the static ``version`` field of
``pyproject.toml``, and is read from the installed distribution metadata
(SSS-PKG-003).

The root re-exports exactly the three metadata-only decorators
(architecture/02_sdk_design.md); every other class is imported from its
domain package. The decorators compute nothing and touch neither files nor
the network (provenance/01_citations.md).

``__version__`` is resolved on first access (PEP 562 module ``__getattr__``):
importing ``importlib.metadata`` took about 30 ms in the G1 measurement
(VERIFICATION.md), which a library that only uses the decorators should not
pay at import time.
"""

from __future__ import annotations

from typing import Any

from ykn.citations.scimeta import infrastructure, scientific_method, source

__all__: list[str] = ["__version__", "infrastructure", "scientific_method", "source"]

#: Reported when the package is imported from a source tree that was never
#: installed, so no distribution metadata exists. It is a valid PEP 440 local
#: version that sorts below every real release.
UNKNOWN_VERSION = "0+unknown"

#: Declared for type checkers; the value is supplied by ``__getattr__``.
__version__: str


def _read_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("ykn")
    except PackageNotFoundError:
        return UNKNOWN_VERSION


def __getattr__(name: str) -> Any:
    if name == "__version__":
        value = _read_version()
        globals()["__version__"] = value  # later lookups bypass __getattr__
        return value
    raise AttributeError(f"module 'ykn' has no attribute {name!r}")
