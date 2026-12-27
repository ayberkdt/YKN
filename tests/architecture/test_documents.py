"""The document on the public surface names every command, every setting and every exit code."""

from __future__ import annotations

import re
from pathlib import Path

import ykn
from ykn._core import config
from ykn.cli import HOLDS
from ykn.commands.shell import ENVELOPE_FIELDS, ExitCode
from ykn.evidence import pytest_plugin

ROOT = Path(__file__).resolve().parents[2]
SURFACE = (ROOT / "architecture" / "02_sdk_design.md").read_text(encoding="utf-8")


def _section(title: str) -> str:
    found = SURFACE.partition(f"\n## {title}\n")[2].partition("\n## ")[0]
    assert found, title
    return found


def _first_cells(section: str) -> list[str]:
    return [row.split("|")[1] for row in section.splitlines() if row.startswith("| `")]


def test_every_command_is_there() -> None:
    told = re.findall(r"`ykn (\w+)`", " ".join(_first_cells(_section("Komutlar"))))
    # ``memory`` belongs to the optional Rust package
    assert sorted(told) == sorted([*HOLDS, "memory"])


def test_every_setting_is_there() -> None:
    told = {re.findall(r"`([\w-]+)`", cell)[0] for cell in _first_cells(_section("Ayarlar"))}
    assert told == {*config._LIST_KEYS, *config._STR_KEYS, *config._BOOL_KEYS}


def test_every_exit_code_and_field_is_there() -> None:
    section = _section("Yanıt")  # noqa: RUF001 (Turkish dotless i)
    assert [int(re.findall(r"\d", cell)[0]) for cell in _first_cells(section)] == list(ExitCode)
    for name in ENVELOPE_FIELDS:
        assert f"`{name}`" in section


def test_what_python_offers_is_there() -> None:
    section = _section("Python'dan")
    rows = {re.findall(r"`([\w.]+)`", row)[0]: row for row in section.splitlines() if "| `" in row}
    root = set(re.findall(r"`(\w+)`", rows["ykn"].split("|")[2]))
    assert root == set(ykn.__all__) - {"__version__"}
    for name in re.findall(r"`(\w+)`", rows["ykn.evidence.pytest_plugin"].split("|")[2]):
        assert name in pytest_plugin.__all__
