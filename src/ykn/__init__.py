"""YKN: an axiomatic research memory and evidence provenance toolkit.

Importing this package has no side effects: it opens no socket, writes no
file, scans no repository and configures no logging (SSS-PKG-004). The
version has a single source, the static ``version`` field of
``pyproject.toml``, and is read from the installed distribution metadata
(SSS-PKG-003).
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

__all__: list[str] = ["__version__"]

#: Reported when the package is imported from a source tree that was never
#: installed, so no distribution metadata exists. It is a valid PEP 440 local
#: version that sorts below every real release.
UNKNOWN_VERSION = "0+unknown"

try:
    __version__: str = version("ykn")
except PackageNotFoundError:
    __version__ = UNKNOWN_VERSION
