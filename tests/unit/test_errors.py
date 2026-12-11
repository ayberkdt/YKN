"""Error classes and diagnostic codes against the data model and SDK design."""

from __future__ import annotations

import pickle
import re
from pathlib import Path

import pytest

from ykn._core import errors
from ykn._core.errors import (
    DIAGNOSTIC_CODES,
    ConflictingLinks,
    DuplicateMethodId,
    EvidenceMismatch,
    IncompleteTrace,
    InvalidCertificate,
    SchemaError,
    StaleCatalog,
    UnknownReference,
    UnsupportedDeclaration,
    YknError,
)
from ykn._core.identifiers import IdKind, is_valid

ROOT = Path(__file__).resolve().parents[2]

CLASSES = {
    SchemaError: "SE1001",
    UnknownReference: "SE2001",
    ConflictingLinks: "SE2002",
    UnsupportedDeclaration: "SE3002",
    DuplicateMethodId: "SE3005",
    StaleCatalog: "SE3006",
    EvidenceMismatch: "SE4001",
    IncompleteTrace: "SE5001",
    InvalidCertificate: "SE6001",
}


def test_code_table_matches_the_data_model() -> None:
    text = (ROOT / "architecture" / "03_data_model.md").read_text(encoding="utf-8")
    documented = re.findall(r"^\| `(SE[0-9]{4})` \|", text, re.MULTILINE)
    assert list(DIAGNOSTIC_CODES) == documented
    assert all(is_valid(IdKind.DIAGNOSTIC_CODE, code) for code in DIAGNOSTIC_CODES)


def test_class_names_match_the_sdk_design_table() -> None:
    text = (ROOT / "architecture" / "02_sdk_design.md").read_text(encoding="utf-8")
    section = text.split("## Hatalar", 1)[1].split("\n## ", 1)[0]
    documented = set(re.findall(r"`([A-Z][A-Za-z]+)`", section)) - {"ValueError", "TypeError"}
    assert documented == {cls.__name__ for cls in CLASSES}


@pytest.mark.parametrize(("cls", "code"), list(CLASSES.items()))
def test_default_code_and_family(cls: type[YknError], code: str) -> None:
    exc = cls("something is wrong")
    assert exc.code == code
    assert str(exc) == f"{code}: something is wrong"
    assert exc.message == "something is wrong"
    assert isinstance(exc, YknError)
    assert code[2] == cls.family


def test_user_input_errors_are_value_errors() -> None:
    for cls in CLASSES:
        expected = cls not in {StaleCatalog, IncompleteTrace}
        assert issubclass(cls, ValueError) is expected, cls


def test_specific_codes_within_the_family_are_accepted() -> None:
    assert SchemaError("x", code="SE1003").code == "SE1003"
    assert UnsupportedDeclaration("x", code="SE3001").code == "SE3001"
    assert EvidenceMismatch("x", code="SE4005").code == "SE4005"
    assert InvalidCertificate("x", code="SE6002").code == "SE6002"
    assert YknError("x", code="SE5002").code == "SE5002"


@pytest.mark.parametrize("code", ["SE2001", "SE1999", "SE7001", "se1001", "", "SE1001\n"])
def test_wrong_family_unknown_or_malformed_codes_are_refused(code: str) -> None:
    with pytest.raises(TypeError):
        SchemaError("x", code=code)


def test_base_class_needs_a_code() -> None:
    with pytest.raises(TypeError):
        YknError("no code")


def test_pickling_keeps_the_code() -> None:
    exc = EvidenceMismatch("stale", code="SE4002")
    back = pickle.loads(pickle.dumps(exc))
    assert type(back) is EvidenceMismatch
    assert back.code == "SE4002"
    assert str(back) == str(exc)


def test_module_exports_no_unexpected_error_classes() -> None:
    public = {
        name
        for name, obj in vars(errors).items()
        if isinstance(obj, type) and issubclass(obj, YknError)
    }
    assert public == {cls.__name__ for cls in CLASSES} | {"YknError"}
