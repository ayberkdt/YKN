"""Write a file whole: whoever reads it sees the old one or the new one, never a part."""

from __future__ import annotations

import contextlib
import errno
import os
import secrets
import stat
from pathlib import Path
from typing import Final

__all__ = ["write_whole"]

_NEW: Final = (
    os.O_WRONLY
    | os.O_CREAT
    | os.O_EXCL
    | getattr(os, "O_BINARY", 0)  # Windows: the bytes as they are
)


def write_whole(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` atomically, with the permissions that the file has.

    A new file gets the usual ones. :func:`tempfile.mkstemp` makes files that only their owner
    can read, and moving one of them into place would keep it so.
    """
    if path.is_dir():  # "." has no name that a file could be moved to
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".ykn-{secrets.token_hex(8)}.tmp")
    handle = os.open(temp, _NEW, 0o666)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        with contextlib.suppress(FileNotFoundError):
            os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
