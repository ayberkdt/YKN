"""Restricted canonical JSON profile ("SE-CJ1"). See decisions/ADR-0004.

Hashed records obey a restricted profile so that a plain serializer is
deterministic: string keys, no binary floats (use integers or decimal
strings), NFC-normalized text, no duplicate keys on input. Keys are ordered
by Unicode code point. This is NOT RFC 8785 (JCS), which orders keys by
UTF-16 code units and defines a float format; no JCS compliance is claimed.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Any


def _normalize(value: Any, path: str) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        raise TypeError(f"{path}: floats are not allowed in hashed records")
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, (list, tuple)):
        return [_normalize(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path}: keys must be strings")
            norm = unicodedata.normalize("NFC", key)
            if norm in out:
                raise ValueError(f"{path}: duplicate key after normalization: {norm!r}")
            out[norm] = _normalize(item, f"{path}.{norm}")
        return out
    raise TypeError(f"{path}: unsupported type {type(value).__name__}")


def canonical_bytes(record: Any) -> bytes:
    text = json.dumps(
        _normalize(record, "$"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return text.encode("utf-8")


def digest(record: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_bytes(record)).hexdigest()


def evidence_id(record: dict[str, Any]) -> str:
    """Content-derived identity: the same evidence always gets the same ID."""
    body = {k: v for k, v in record.items() if k != "evidence_id"}
    return "EV-" + hashlib.sha256(canonical_bytes(body)).hexdigest()[:16]


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key!r}")
        out[key] = value
    return out


def _reject_constant(name: str) -> Any:
    raise ValueError(f"nonfinite JSON number: {name}")


def loads_strict(text: str) -> Any:
    """Parse JSON, rejecting duplicate keys and NaN/Infinity."""
    return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
