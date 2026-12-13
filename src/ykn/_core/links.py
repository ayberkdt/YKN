"""Link detection that also sees Windows directory junctions.

``Path.is_symlink`` is false for an NTFS junction (a directory reparse point
made with ``mklink /J``, which needs no privilege), so a walker that only asks
``is_symlink`` follows a junction out of the project. :func:`is_link` is true
for symbolic links and junctions; :func:`escapes` additionally compares the
resolved path with the resolved root (SSS-SEC-004).
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

__all__ = ["escapes", "is_link"]


def is_link(path: Path) -> bool:
    """True for a symbolic link or a Windows junction (the path itself, not its target)."""
    try:
        if path.is_symlink():
            return True
        isjunction = getattr(os.path, "isjunction", None)
        if isjunction is not None:
            return bool(isjunction(path))
        if os.name == "nt":  # Python 3.11: no os.path.isjunction
            attributes = getattr(path.lstat(), "st_file_attributes", 0)
            return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT) and path.is_dir()
    except OSError:
        return False
    return False


def escapes(root: Path, path: Path, *, resolved_root: Path | None = None) -> bool:
    """True if ``path`` resolves to somewhere outside ``root`` (or cannot be resolved).

    ``resolved_root`` is ``root.resolve()`` computed once by a caller that checks many paths.
    """
    try:
        base = root.resolve() if resolved_root is None else resolved_root
        resolved = path.resolve()
    except (OSError, RuntimeError):
        return True
    return resolved != base and base not in resolved.parents
