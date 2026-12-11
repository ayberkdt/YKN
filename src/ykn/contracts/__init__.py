"""Method contracts: the ``MethodSpec`` record, three-valued logic and trusted checkers.

Standard library only; imports ``_core`` and nothing else (architecture/01_repository.md).
Metadata is data: no expression found in a contract is ever executed, and a
checker is chosen from an allow-list in trusted code (SSS-PRV-003).
"""

from __future__ import annotations

from ykn.contracts.checkers import (
    DEFAULT_REGISTRY,
    MODES,
    Checker,
    CheckerNotAllowed,
    CheckerRegistry,
    assess,
    parse_assertion,
    require_capability,
)
from ykn.contracts.logic import Check, ConditionResult, Match, all_of, any_of, match_status
from ykn.contracts.spec import (
    METHOD_FIELDS,
    REQUIRED_FIELDS,
    MethodSpec,
    Problem,
    cross_field_problems,
    schema_problems,
    validate_method,
)

__all__ = [
    "DEFAULT_REGISTRY",
    "METHOD_FIELDS",
    "MODES",
    "REQUIRED_FIELDS",
    "Check",
    "Checker",
    "CheckerNotAllowed",
    "CheckerRegistry",
    "ConditionResult",
    "Match",
    "MethodSpec",
    "Problem",
    "all_of",
    "any_of",
    "assess",
    "cross_field_problems",
    "match_status",
    "parse_assertion",
    "require_capability",
    "schema_problems",
    "validate_method",
]
