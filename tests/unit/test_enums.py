"""Shared enumerations against the data model enum block."""

from __future__ import annotations

import json
import re
from enum import StrEnum
from pathlib import Path

from ykn._core import enums

ROOT = Path(__file__).resolve().parents[2]


def _declared() -> dict[str, list[str]]:
    text = (ROOT / "architecture" / "03_data_model.md").read_text(encoding="utf-8")
    blocks = re.findall(r"^```json\n(.*?)^```", text, re.DOTALL | re.MULTILINE)
    assert len(blocks) == 1
    declared: dict[str, list[str]] = json.loads(blocks[0])
    return declared


def test_every_enum_matches_the_data_model_in_value_and_order() -> None:
    declared = _declared()
    assert list(enums.ENUMS) == list(declared)
    for name, cls in enums.ENUMS.items():
        assert [member.value for member in cls] == declared[name], name


def test_members_are_named_after_their_values_and_compare_as_strings() -> None:
    for cls in enums.ENUMS.values():
        assert issubclass(cls, StrEnum)
        for member in cls:
            assert member.name == member.value.upper()
            assert member == member.value
    assert enums.Check("not_applicable") is enums.Check.NOT_APPLICABLE


def test_every_class_is_exported() -> None:
    assert {cls.__name__ for cls in enums.ENUMS.values()} | {"ENUMS"} == set(enums.__all__)


def test_no_verified_value_anywhere() -> None:
    # The data model has no single "verified" field or value (03_data_model.md).
    values = {member.value for cls in enums.ENUMS.values() for member in cls}
    assert "verified" not in values
