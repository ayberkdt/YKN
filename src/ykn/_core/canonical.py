"""Restricted canonical JSON profile SE-CJ1 (decisions/ADR-0004).

Hashed records obey a restricted profile so that a plain serializer is
deterministic:

1. keys are strings; values are ``null``, booleans, integers, strings, arrays
   or objects;
2. there are no binary floating-point numbers (decimal values are strings,
   e.g. ``"1e-12"``);
3. all text is normalized to Unicode NFC;
4. a duplicate key after normalization is an error;
5. keys are ordered by Unicode code point, separators are ``,`` and ``:``,
   there is no whitespace, non-ASCII characters are not escaped, the encoding
   is UTF-8;
6. a digest is written ``sha256:`` followed by lowercase hexadecimal.

Parsing rejects duplicate keys and ``NaN``/``Infinity``. This is NOT RFC 8785
(JCS), which orders keys by UTF-16 code units and defines a float format; no
JCS compliance is claimed.

Ported from ``prototypes/canon.py`` (P1.1 of ROADMAP.md).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from typing import Any, Final

from ykn._core.errors import SchemaError

__all__ = [
    "PROFILE",
    "canonical_bytes",
    "digest",
    "evidence_id",
    "loads_strict",
    "normalize",
]

#: Name of the profile, for records that state which canonical form they use.
PROFILE: Final = "SE-CJ1"


def normalize(value: Any, path: str = "$") -> Any:
    """Return ``value`` in the SE-CJ1 data model, or raise.

    Tuples become lists, text becomes NFC. ``TypeError`` is raised for floats,
    non-string keys and unsupported types; :class:`SchemaError` (``SE1002``,
    also a ``ValueError``) for keys that collide after normalization.
    """
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        raise TypeError(f"{path}: floats are not allowed in hashed records")
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, list | tuple):
        return [normalize(item, f"{path}[{i}]") for i, item in enumerate(value)]
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path}: keys must be strings, not {type(key).__name__}")
            norm = unicodedata.normalize("NFC", key)
            if norm in out:
                raise SchemaError(
                    f"{path}: duplicate key after normalization: {norm!r}", code="SE1002"
                )
            out[norm] = normalize(item, f"{path}.{norm}")
        return out
    raise TypeError(f"{path}: unsupported type {type(value).__name__}")


def canonical_bytes(record: Any) -> bytes:
    """Serialize ``record`` to its SE-CJ1 bytes; text that UTF-8 cannot hold raises ``SE1002``."""
    text = json.dumps(
        normalize(record),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        raise SchemaError("lone surrogate code point in a text", code="SE1002") from None


def digest(record: Any) -> str:
    """Return ``sha256:<hex>`` of the canonical bytes of ``record``."""
    return "sha256:" + hashlib.sha256(canonical_bytes(record)).hexdigest()


def evidence_id(record: Mapping[str, Any]) -> str:
    """Content-derived identity: the same evidence always gets the same ID.

    The ID is ``EV-`` followed by the first 16 hexadecimal digits of the
    SHA-256 of the canonical bytes of every field except ``evidence_id``.
    """
    body = {key: value for key, value in record.items() if key != "evidence_id"}
    return "EV-" + hashlib.sha256(canonical_bytes(body)).hexdigest()[:16]


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise SchemaError(f"duplicate JSON key: {key!r}", code="SE1002")
        out[key] = value
    return out


def _reject_constant(name: str) -> Any:
    raise SchemaError(f"nonfinite JSON number: {name}", code="SE1002")


_SURROGATE: Final = re.compile("[\ud800-\udfff]")


def _lone_surrogate(value: Any) -> bool:
    """True if any string or key of a parsed document holds a lone surrogate."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            if _SURROGATE.search(item):
                return True
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return False


MAX_JSON_DEPTH: Final = 512
"""Deepest JSON nesting read. Checked before parsing, because whether ``json``
itself overflows depends on the interpreter's stack (Python 3.14 sizes it from
the C stack), which made the same document readable on one machine only."""

_TOKENS_STR = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]', re.DOTALL)
_TOKENS_BYTES = re.compile(rb'"(?:[^"\\]|\\.)*"|[\[\]{}]', re.DOTALL)


def _too_deep(text: str | bytes) -> bool:
    """Whether brackets outside strings nest deeper than :data:`MAX_JSON_DEPTH`."""
    if isinstance(text, str):
        if text.count("[") + text.count("{") <= MAX_JSON_DEPTH:
            return False
        tokens = [m.group()[0] for m in _TOKENS_STR.finditer(text)]
    else:
        if text.count(b"[") + text.count(b"{") <= MAX_JSON_DEPTH:
            return False
        tokens = [chr(m.group()[0]) for m in _TOKENS_BYTES.finditer(text)]
    depth = 0
    for first in tokens:
        if first in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                return True
        elif first != '"':
            depth -= 1
    return False


def loads_strict(text: str | bytes) -> Any:
    """Parse JSON, rejecting duplicate keys, ``NaN``/``Infinity`` and lone surrogates.

    The three refusals, an integer beyond Python's digit limit and a lone
    surrogate code point (``"\\ud800"``, which cannot be encoded as UTF-8) raise
    :class:`SchemaError` (``SE1002``). Malformed JSON raises
    :class:`json.JSONDecodeError` (a ``ValueError``). Keys are compared as
    written; NFC collisions are caught by :func:`normalize`.
    Nesting deeper than :data:`MAX_JSON_DEPTH` raises :class:`RecursionError`
    on every interpreter, before ``json`` runs.
    """
    if _too_deep(text):
        raise RecursionError(f"JSON nests deeper than {MAX_JSON_DEPTH} levels")
    try:
        document = json.loads(
            text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant
        )
    except json.JSONDecodeError:
        raise
    except ValueError as exc:  # int() digit limit; SchemaError is handled by callers
        if isinstance(exc, SchemaError):
            raise
        raise SchemaError(f"number is too large to read: {exc}", code="SE1002") from exc
    if _lone_surrogate(document):
        raise SchemaError("lone surrogate code point in a JSON string", code="SE1002")
    return document
