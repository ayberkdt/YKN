"""Package data: hand-written workflow templates (ROADMAP P5.2).

Standard library only. Files are located next to this module, so the data is
read from the installed package directory (``resources/**/*`` is package data
in ``pyproject.toml``); nothing here parses or interprets the files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

__all__ = ["WORKFLOW_DIR", "workflow_template_paths"]

#: Directory of the hand-written workflow templates, one ``<template_id>.json`` each.
WORKFLOW_DIR: Final = Path(__file__).resolve().parent / "workflows"


def workflow_template_paths() -> list[Path]:
    """The template files, sorted by name; symbolic links are not followed."""
    if not WORKFLOW_DIR.is_dir():
        return []
    found = [p for p in WORKFLOW_DIR.iterdir() if p.suffix == ".json" and not p.is_symlink()]
    return sorted(p for p in found if p.is_file())
