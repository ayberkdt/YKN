"""Questions about missing inputs, derived from catalog contracts (ROADMAP P5.2).

Specification: agents/01_discovery.md ("Bilinmeyen koşuldan soru üretmek").
For every ``conditional`` candidate each unknown condition becomes one
question record; a question asked by several candidates is one record whose
``affects`` lists them all and whose ``priority`` is how many candidates the
answer separates. Nothing is evaluated or run here: the catalog is data and
no checker sees data (``assess`` in mode ``off``).

A condition the caller already knows (present in ``known`` with any value,
``unknown`` included) is never asked again: an explicit ``unknown`` answer is
reported under ``answered_unknown`` and keeps the candidate conditional
(SSS-PRV-003). An ``incompatible`` candidate asks nothing, because no answer
can make it usable. A missing contract field or an undeclared capability is a
gap in the metadata, settled by the method's author, not a question for the
user; it is reported under ``metadata_gaps``.

Assessment follows the condition kind (provenance/02_contracts.md):

==================  ===============  ==============================================
condition kind      ``assessment``   ``answer_type``
==================  ===============  ==============================================
``executable``      ``automatic``    ``input_data``: give the input so the trusted
                                     checker runs, or assert a check
``analytic``        ``expert_review``  ``check``: a derivation or proof decides it
``empirical``       ``user``         ``check``: the user knows how the data arose
``intended_use``    ``user``         ``check``: the user's intent and regime
==================  ===============  ==============================================

When candidates declare the same condition id with different kinds, the
strictest assessment wins (``expert_review`` over ``user`` over
``automatic``). Order (deterministic, no score): priority (descending),
assessment (automatic first), ``condition_id``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.enums import Assessment, Check, ConditionKind, Match
from ykn._core.identifiers import IdKind, is_valid
from ykn.catalog.build import Catalog
from ykn.catalog.query import MAX_LIMIT, QueryError, classify
from ykn.contracts.checkers import parse_assertion

__all__ = [
    "ASSESSMENT_OF_KIND",
    "DEFAULT_QUESTION_LIMIT",
    "MAX_KNOWN",
    "QuestionPage",
    "generate_questions",
    "parse_known",
]

DEFAULT_QUESTION_LIMIT: Final = 5
#: Most entries in a ``known`` mapping.
MAX_KNOWN: Final = 256
#: Most candidates considered for one operation.
MAX_CANDIDATES: Final = 200

ASSESSMENT_OF_KIND: Final[Mapping[str, Assessment]] = {
    ConditionKind.EXECUTABLE.value: Assessment.AUTOMATIC,
    ConditionKind.ANALYTIC.value: Assessment.EXPERT_REVIEW,
    ConditionKind.EMPIRICAL.value: Assessment.USER,
    ConditionKind.INTENDED_USE.value: Assessment.USER,
}
_STRICTNESS: Final = {Assessment.AUTOMATIC: 0, Assessment.USER: 1, Assessment.EXPERT_REVIEW: 2}
_ANSWERS: Final = ["pass", "fail", "not_applicable"]
_CURSOR: Final = re.compile(r"q1\.([1-9][0-9]{0,8})\.([0-9a-f]{16})")
_LISTED: Final = 16


@dataclass(frozen=True)
class QuestionPage:
    """One page of questions with everything the caller needs to read it."""

    questions: tuple[dict[str, Any], ...]
    total: int
    limit: int
    next_cursor: str | None
    candidates: tuple[dict[str, str], ...]
    answered: tuple[str, ...]
    answered_unknown: tuple[str, ...]
    unused_known: tuple[str, ...]
    metadata_gaps: tuple[dict[str, str], ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "limit": self.limit,
            "total": self.total,
            "questions": list(self.questions),
            "candidates": list(self.candidates),
            "answered": list(self.answered),
            "answered_unknown": list(self.answered_unknown),
            "unused_known": list(self.unused_known),
            "metadata_gaps": list(self.metadata_gaps),
        }


def parse_known(document: object) -> dict[str, Any]:
    """Validate a ``known`` mapping: condition id to ``check`` or ``{check, reason}``.

    A task contract (agents/01_discovery.md) is accepted too: its ``known``
    member is used. Raises :class:`QueryError` (``bad_known``).
    """
    if isinstance(document, Mapping) and "known" in document:
        document = document["known"]
    if not isinstance(document, Mapping):
        raise QueryError("known is a JSON object of condition assertions", kind="bad_known")
    if len(document) > MAX_KNOWN:
        raise QueryError(f"known has more than {MAX_KNOWN} entries", kind="bad_known")
    out: dict[str, Any] = {}
    for cid, value in document.items():
        if not isinstance(cid, str) or not is_valid(IdKind.CONDITION_ID, cid):
            raise QueryError(f"not a condition id: {cid!r}", kind="bad_known")
        try:
            parse_assertion(cid, value)
        except (TypeError, ValueError) as exc:
            raise QueryError(str(exc), kind="bad_known") from None
        out[cid] = value
    return out


def _check_of(value: object) -> str:
    if isinstance(value, Mapping):
        return str(value.get("check"))
    return str(value)


def _binding(digest: str, query: Mapping[str, Any]) -> str:
    text = json.dumps([digest, query], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _declared_conditions(entry: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    raw = entry["spec"].get("conditions")
    out: dict[str, dict[str, Any]] = {}
    for condition in raw if isinstance(raw, list) else []:
        if isinstance(condition, dict) and isinstance(condition.get("id"), str):
            out.setdefault(condition["id"], condition)
    return out


def _clip(text: object, size: int = 300) -> str:
    value = text if isinstance(text, str) else ""
    return value if len(value) <= size else value[: size - 3] + "..."


def _candidates(
    catalog: Catalog, method_id: str | None, operation: str | None
) -> list[Mapping[str, Any]]:
    if (method_id is None) == (operation is None):
        raise QueryError("give a method id or an operation, not both", kind="bad_query")
    if method_id is not None:
        entry = catalog.method(method_id)
        if entry is None:
            raise QueryError(f"no method {method_id!r} in the catalog", kind="unknown_method")
        return [entry]
    assert operation is not None
    found = []
    for entry in catalog.methods():
        op = entry.get("operation")
        if isinstance(op, str) and (op == operation or op.startswith(operation + ".")):
            found.append(entry)
    found.sort(key=lambda e: str(e["method_id"]))
    return found


def generate_questions(
    catalog: Catalog,
    *,
    method_id: str | None = None,
    operation: str | None = None,
    require: Mapping[str, bool | int | str] | None = None,
    known: Mapping[str, Any] | None = None,
    limit: int = DEFAULT_QUESTION_LIMIT,
    cursor: str | None = None,
) -> QuestionPage:
    """The questions that would settle the unknown conditions of the candidates.

    Candidates are one method (``method_id``) or every method of ``operation``
    and its descendants. ``known`` must already be valid (:func:`parse_known`).
    """
    if not 1 <= limit <= MAX_LIMIT:
        raise QueryError(f"limit is between 1 and {MAX_LIMIT}", kind="bad_query")
    require = dict(require or {})
    known = parse_known(dict(known or {}))
    entries = _candidates(catalog, method_id, operation)
    warnings: list[str] = []
    if len(entries) > MAX_CANDIDATES:
        warnings.append(
            f"only the first {MAX_CANDIDATES} of {len(entries)} candidates (by method_id) "
            "were considered; narrow the operation"
        )
        entries = entries[:MAX_CANDIDATES]

    grouped: dict[str, dict[str, Any]] = {}
    candidates: list[dict[str, str]] = []
    gaps: list[dict[str, str]] = []
    answered: set[str] = set()
    answered_unknown: set[str] = set()
    declared_anywhere: set[str] = set()
    for entry in entries:
        mid = str(entry["method_id"])
        declared = _declared_conditions(entry)
        declared_anywhere |= set(declared)
        mine = {k: v for k, v in known.items() if k in declared}
        status, checks, wanted = classify(entry, require, mine)
        candidates.append({"method_id": mid, "status": status.value})
        for cid in mine:
            (answered_unknown if _check_of(mine[cid]) == "unknown" else answered).add(cid)
        if status is not Match.CONDITIONAL:
            continue
        for name, check in [*checks, *wanted]:
            if check is not Check.UNKNOWN:
                continue
            if name.startswith(("contract:", "capability:")):
                gaps.append({"method_id": mid, "item": name})
                continue
            if name in known:
                continue  # answered, even if the answer is 'unknown': never asked again
            condition = declared.get(name, {})
            kind = condition.get("kind")
            assessment = ASSESSMENT_OF_KIND.get(str(kind), Assessment.EXPERT_REVIEW)
            group = grouped.setdefault(
                name, {"assessment": assessment, "declared": [], "affects": []}
            )
            if _STRICTNESS[assessment] > _STRICTNESS[group["assessment"]]:
                group["assessment"] = assessment
            group["affects"].append(mid)
            group["declared"].append(
                {
                    "method_id": mid,
                    "kind": kind if isinstance(kind, str) else None,
                    "description": _clip(condition.get("description")),
                    "checker": condition.get("checker")
                    if isinstance(condition.get("checker"), str)
                    else None,
                }
            )

    questions: list[dict[str, Any]] = []
    for cid, group in grouped.items():
        assessment = group["assessment"]
        declared_list = group["declared"]
        descriptions = sorted({d["description"] for d in declared_list if d["description"]})
        checkers = sorted({d["checker"] for d in declared_list if d["checker"]})
        affects = sorted(set(group["affects"]))
        shown = descriptions[0] if len(descriptions) == 1 else f"{len(descriptions)} descriptions"
        if assessment is Assessment.AUTOMATIC:
            answer_type = "input_data"
            text = (
                f"Can you supply the input so that the trusted checker "
                f"{', '.join(checkers) or '(none named)'} evaluates {cid} ({shown}), "
                "or assert pass, fail or not_applicable with a reason?"
            )
        else:
            answer_type = "check"
            text = f"Does {cid} hold for your case ({shown})? Answer pass, fail or not_applicable."
        why = (
            f"{len(affects)} candidate(s) stay conditional while {cid} is unknown; "
            "an unknown condition never counts as satisfied (SSS-PRV-003)"
        )
        questions.append(
            {
                "condition_id": cid,
                "question": _clip(text, 500),
                "why_required": why,
                "assessment": assessment.value,
                "answer_type": answer_type,
                "answers": list(_ANSWERS),
                "affects": affects[:_LISTED],
                "priority": len(affects),
                "declared": sorted(declared_list, key=lambda d: d["method_id"])[:_LISTED],
            }
        )
    questions.sort(
        key=lambda q: (-q["priority"], _STRICTNESS[Assessment(q["assessment"])], q["condition_id"])
    )

    query = {
        "method_id": method_id,
        "operation": operation,
        "require": sorted([k, v] for k, v in require.items()),
        "known": sorted([k, json.dumps(v, sort_keys=True)] for k, v in known.items()),
    }
    binding = _binding(catalog.digest, query)
    offset = 0
    if cursor is not None:
        match = _CURSOR.fullmatch(cursor)
        if match is None:
            raise QueryError(f"not a questions cursor: {cursor!r}", kind="bad_cursor")
        if match.group(2) != binding:
            raise QueryError(
                "the cursor belongs to another query or catalog; ask again without --cursor",
                kind="bad_cursor",
            )
        offset = int(match.group(1))
    page = questions[offset : offset + limit]
    end = offset + len(page)
    following = f"q1.{end}.{binding}" if end < len(questions) else None
    unused = sorted(set(known) - declared_anywhere)
    if unused:
        warnings.append(f"known conditions no candidate declares: {', '.join(unused[:_LISTED])}")
    if any(c["status"] == Match.INCOMPATIBLE.value for c in candidates):
        warnings.append("incompatible candidates ask nothing: no answer can make them usable")
    return QuestionPage(
        questions=tuple(page),
        total=len(questions),
        limit=limit,
        next_cursor=following,
        candidates=tuple(candidates[:MAX_LIMIT]),
        answered=tuple(sorted(answered)),
        answered_unknown=tuple(sorted(answered_unknown)),
        unused_known=tuple(unused),
        metadata_gaps=tuple(gaps[:MAX_LIMIT]),
        warnings=tuple(warnings),
    )


def known_from_items(items: Sequence[tuple[str, object]]) -> dict[str, Any]:
    """``--known`` command-line pairs as a known mapping (later pairs win)."""
    return parse_known(dict(items))
