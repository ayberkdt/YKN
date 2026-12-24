"""Identifier grammar (architecture/03_data_model.md, "Kimlik dilbilgisi").

Patterns are kept verbatim as written in the data model and applied with
:func:`re.fullmatch`, so a trailing newline never matches (``$`` alone would
accept ``"a.b\\n"``). The data model writes ``claim_id`` as
``<method_id>#<name>``; the name part follows the claim pattern of
``schemas/method.schema.json``. The grammar sets no length limits; the schemas
add their own ``maxLength`` values.
"""

from __future__ import annotations

import re
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from ykn._core.errors import DIAGNOSTIC_CODE_PATTERN, SchemaError

__all__ = [
    "FORMS",
    "PATTERNS",
    "IdKind",
    "is_valid",
    "misfit",
    "split_claim_id",
    "validate",
]

_METHOD_ID: Final = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,5}$"


class IdKind(StrEnum):
    """The identifier kinds of the data model."""

    METHOD_ID = "method_id"
    OPERATION = "operation"
    REFERENCE_ID = "reference_id"
    CONDITION_ID = "condition_id"
    CLAIM_ID = "claim_id"
    EVIDENCE_ID = "evidence_id"
    DIGEST = "digest"
    RULE_ID = "rule_id"
    DIAGNOSTIC_CODE = "diagnostic_code"


#: Pattern of each identifier kind, verbatim from the data model.
PATTERNS: Final = MappingProxyType(
    {
        IdKind.METHOD_ID: _METHOD_ID,
        IdKind.OPERATION: _METHOD_ID,
        IdKind.REFERENCE_ID: r"^REF-[A-Z0-9]+(-[A-Z0-9]+)*$",
        IdKind.CONDITION_ID: r"^[AC]\.[a-z][a-z0-9_]*$",
        IdKind.CLAIM_ID: _METHOD_ID[:-1] + r"#[a-z][a-z0-9_]*$",
        IdKind.EVIDENCE_ID: r"^EV-[0-9a-f]{16}$",
        IdKind.DIGEST: r"^sha256:[0-9a-f]{64}$",
        IdKind.RULE_ID: r"^SSS-[A-Z]{3}-[0-9]{3}$",
        IdKind.DIAGNOSTIC_CODE: DIAGNOSTIC_CODE_PATTERN,
    }
)

_WORDS: Final = "lower-case words (letters, digits and _, a letter first)"
#: What each pattern asks for, in words and with an example. A pattern is an answer for a program.
FORMS: Final = MappingProxyType(
    {
        _METHOD_ID: f"two to six {_WORDS} joined by dots, such as orbit.period",
        PATTERNS[IdKind.REFERENCE_ID]: "'REF-' and capital letters or digits, such as "
        "REF-VALLADO-2013",
        PATTERNS[IdKind.CONDITION_ID]: "'A.' for an assumption or 'C.' for a condition that is "
        "checked, and a lower-case word, such as A.spherical_body",
        PATTERNS[IdKind.CLAIM_ID]: "the method, '#' and a lower-case word, such as "
        "orbit.period#kepler",
        PATTERNS[IdKind.EVIDENCE_ID]: "'EV-' and 16 hexadecimal digits",
        PATTERNS[IdKind.DIGEST]: "'sha256:' and 64 hexadecimal digits",
        # the claims and names of schemas/method.schema.json and schemas/claim.schema.json
        r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+#[a-z][a-z0-9_]*$": "the method, '#' and a "
        "lower-case word, such as orbit.period#kepler",
        r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$": f"{_WORDS} joined by dots, such as "
        "covariance.psd",
        r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$": f"{_WORDS}, joined by dots if there are more "
        "than one, such as orbit.semi_major_axis",
        r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$": "the Python name with its "
        "module, such as mylib.orbit.period",
        r"^[a-z_][a-z0-9_]*$": "a lower-case Python name, such as semi_major_axis",
        r"^[a-z][a-z0-9_]*$": "a lower-case word (letters, digits and _, a letter first)",
    }
)


def misfit(value: object, pattern: str) -> str:
    """Why ``value`` is refused by ``pattern``, for a person: what is asked for, not the pattern."""
    said = FORMS.get(pattern)
    return f"{value!r} does not match {pattern}" if said is None else f"{value!r} is not {said}"


_COMPILED: Final = MappingProxyType({kind: re.compile(p) for kind, p in PATTERNS.items()})


def is_valid(kind: IdKind | str, value: object) -> bool:
    """Return whether ``value`` is a string of identifier kind ``kind``.

    An unknown ``kind`` raises ``ValueError``; a non-string value is invalid.
    """
    pattern = _COMPILED[IdKind(kind)]
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def validate(kind: IdKind | str, value: object) -> str:
    """Return ``value`` unchanged if valid, else raise :class:`SchemaError` (SE1001)."""
    if not isinstance(value, str) or not is_valid(kind, value):
        why = misfit(value, PATTERNS[IdKind(kind)])
        raise SchemaError(f"invalid {IdKind(kind).value}: {why}")
    return value


def split_claim_id(claim_id: str) -> tuple[str, str]:
    """Split a valid ``claim_id`` into ``(method_id, name)``."""
    validate(IdKind.CLAIM_ID, claim_id)
    method_id, _, name = claim_id.partition("#")
    return method_id, name
