"""SE-CJ1 canonical JSON (decisions/ADR-0004).

The first two tests are ported unchanged in substance from
prototypes/test_prototypes.py, where they ran against prototypes/canon.py.
"""

from __future__ import annotations

import hashlib
import json
from types import MappingProxyType

import pytest

from ykn._core.canonical import (
    PROFILE,
    canonical_bytes,
    digest,
    evidence_id,
    loads_strict,
    normalize,
)
from ykn._core.errors import SchemaError
from ykn._core.identifiers import IdKind, is_valid

# --- ported from prototypes/test_prototypes.py ------------------------------


def test_canonical_form_ignores_insertion_order_and_unicode_form() -> None:
    one = {"b": 1, "a": ["é", {"y": None, "x": True}]}
    two = {"a": ["é", {"x": True, "y": None}], "b": 1}
    assert canonical_bytes(one) == canonical_bytes(two)
    assert digest(one) == digest(two)
    assert evidence_id({"evidence_id": "EV-x", **one}) == evidence_id(one)


def test_floats_duplicates_and_nonfinite_numbers_are_rejected() -> None:
    with pytest.raises(TypeError):
        canonical_bytes({"tolerance": 1e-12})
    with pytest.raises(ValueError, match="duplicate"):
        loads_strict('{"a": 1, "a": 2}')
    with pytest.raises(ValueError, match="nonfinite"):
        loads_strict('{"a": NaN}')


# --- profile rules ----------------------------------------------------------


def test_profile_name() -> None:
    assert PROFILE == "SE-CJ1"


def test_exact_bytes_sorted_compact_utf8_unescaped() -> None:
    record = {"z": [1, "ü", None, False], "a": {"y": "x", "b": True}, "é": -3}
    expected = '{"a":{"b":true,"y":"x"},"z":[1,"ü",null,false],"é":-3}'.encode()
    assert canonical_bytes(record) == expected


def test_keys_are_ordered_by_code_point() -> None:
    # U+00E9 sorts after every ASCII letter; uppercase sorts before lowercase.
    assert canonical_bytes({"é": 1, "b": 1, "B": 1}) == '{"B":1,"b":1,"é":1}'.encode()


def test_digest_format_and_value() -> None:
    record = {"k": "v"}
    value = digest(record)
    assert value == "sha256:" + hashlib.sha256(b'{"k":"v"}').hexdigest()
    assert is_valid(IdKind.DIGEST, value)


def test_evidence_id_is_content_derived_and_ignores_its_own_field() -> None:
    record = {"claim_id": "example.uq.linear_covariance#linear_identity", "outcome": "pass"}
    ident = evidence_id(record)
    assert is_valid(IdKind.EVIDENCE_ID, ident)
    assert ident == "EV-" + hashlib.sha256(canonical_bytes(record)).hexdigest()[:16]
    assert evidence_id({**record, "evidence_id": ident}) == ident
    assert evidence_id({**record, "outcome": "fail"}) != ident


def test_tuples_become_lists_and_mappings_are_accepted() -> None:
    assert canonical_bytes((1, (2,))) == b"[1,[2]]"
    assert canonical_bytes(MappingProxyType({"a": 1})) == b'{"a":1}'


def test_booleans_are_not_integers() -> None:
    assert canonical_bytes([True, 1, False, 0]) == b"[true,1,false,0]"


def test_keys_are_nfc_normalized() -> None:
    assert normalize({"é": "é"}) == {"é": "é"}


def test_keys_colliding_after_normalization_are_rejected_with_se1002() -> None:
    with pytest.raises(SchemaError) as info:
        canonical_bytes({"é": 1, "é": 2})
    assert info.value.code == "SE1002"
    assert "$" in str(info.value)


@pytest.mark.parametrize(
    "bad",
    [1.0, float("nan"), float("inf"), {1: "x"}, {"a": {1, 2}}, b"bytes", object()],
)
def test_unsupported_values_raise_type_error(bad: object) -> None:
    with pytest.raises(TypeError):
        canonical_bytes(bad)


@pytest.mark.parametrize("bad", [{"a": "x \ud800"}, {"\udfff": 1}, ["\udce9"]])
def test_text_that_utf8_cannot_hold_is_rejected_with_se1002(bad: object) -> None:
    with pytest.raises(SchemaError, match="lone surrogate") as info:
        canonical_bytes(bad)
    assert info.value.code == "SE1002"


def test_error_path_names_the_offending_field() -> None:
    with pytest.raises(TypeError, match=r"\$\.scope\.interval\[1\]"):
        canonical_bytes({"scope": {"interval": [0, 0.5]}})


def test_loads_strict_codes_and_accepted_input() -> None:
    for text in ('{"a": 1, "a": 2}', '{"a": NaN}', "[Infinity]", '{"x": -Infinity}'):
        with pytest.raises(SchemaError) as info:
            loads_strict(text)
        assert info.value.code == "SE1002"
    assert loads_strict(b'{"a": [1, "\\u00e9"]}') == {"a": [1, "é"]}
    with pytest.raises(json.JSONDecodeError):
        loads_strict("{")


def test_round_trip_is_stable() -> None:
    record = {"b": [1, {"c": None}], "a": "x"}
    once = canonical_bytes(record)
    assert canonical_bytes(loads_strict(once.decode("utf-8"))) == once


def test_json_depth_is_limited_the_same_on_every_interpreter() -> None:
    from ykn._core.canonical import MAX_JSON_DEPTH, loads_strict

    deepest = "[" * MAX_JSON_DEPTH + "]" * MAX_JSON_DEPTH
    assert loads_strict(deepest) is not None
    assert loads_strict(deepest.encode()) is not None
    for text in ("[" * (MAX_JSON_DEPTH + 1), "[" * 100_000, b'{"a":' * (MAX_JSON_DEPTH + 1)):
        with pytest.raises(RecursionError, match="deeper than"):
            loads_strict(text)
    # Brackets inside strings, escaped quotes included, are not nesting.
    assert loads_strict('["' + "[" * 2000 + '\\"' + "{" * 2000 + '"]') is not None
