"""Read-only discovery queries over a catalog: find, show, compare (ROADMAP P2.5).

Specification: agents/01_discovery.md and provenance/03_registry.md (Sorgular).
Every query is deterministic and answers from the catalog file only; it runs
no project code and no checker over data (``assess`` runs in mode ``off``).

``find`` classifies every candidate with the conjunction of its conditions and
the caller's ``require`` entries (provenance/02_contracts.md):

* a condition is ``unknown`` unless the caller asserts it (``known``); an
  executable condition is not run here because no data is given;
* a ``require`` entry is matched against the declared ``capabilities`` only:
  undeclared is ``unknown`` and never inferred from a name;
* every required contract field the catalog lists as missing, and an invalid
  contract, count as ``unknown`` (an undeclared ``conditions`` list is not an
  empty one).

``pass``/``not_applicable`` give ``compatible``, ``unknown`` gives
``conditional``, ``fail`` gives ``incompatible``; an ``unknown`` input never
gives ``compatible`` (gate G2). Under the strict default only ``compatible``
candidates are listed; ``include_conditional`` and ``include_incompatible``
add the others, which sort after them. Claims are reported ``unsupported``:
discovery reads the catalog only and does not consult the evidence store, so no
requirement is met here (``ykn evidence audit`` judges claims).

Order (lexicographic, no single score): unmet ``require`` entries (failed,
then unknown), match class, number of supported claims, relevance (exact
operation before a descendant in the dotted hierarchy), ``method_id``.

Pages hold at most :data:`MAX_LIMIT` matches and at most
:data:`MAX_PAGE_BYTES` bytes of match JSON; a cursor is bound to the catalog
digest and the query, so it continues the same ordered list or is refused.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.enums import Check, Match, Support
from ykn._core.errors import SchemaError
from ykn.catalog.build import Catalog
from ykn.contracts.checkers import assess, parse_assertion, require_capability
from ykn.contracts.logic import match_status
from ykn.contracts.spec import METHOD_FIELDS, MethodSpec

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "MAX_PAGE_BYTES",
    "SECTIONS",
    "FindPage",
    "QueryError",
    "classify",
    "compare_methods",
    "find_methods",
    "show_method",
]

DEFAULT_LIMIT: Final = 5
MAX_LIMIT: Final = 25
#: Largest size of the matches of one page, in bytes of compact JSON.
MAX_PAGE_BYTES: Final = 64 * 1024
#: Sections of ``show --detail``.
SECTIONS: Final = (
    "summary",
    "implementations",
    "citations",
    "inputs",
    "outputs",
    "conditions",
    "capabilities",
    "limitations",
    "claims",
    "spec",
)

_CURSOR: Final = re.compile(r"m1\.([1-9][0-9]{0,8})\.([0-9a-f]{16})")
_RANK: Final = {Match.COMPATIBLE: 0, Match.CONDITIONAL: 1, Match.INCOMPATIBLE: 2}
_LISTED: Final = 16


class QueryError(ValueError):
    """A query cannot be answered as asked; ``kind`` names the reason for ``--json``."""

    def __init__(self, message: str, *, kind: str) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind


@dataclass(frozen=True)
class FindPage:
    """One page of ``find``: matches in order, the total, what was left out, the cursor."""

    matches: tuple[dict[str, Any], ...]
    total: int
    excluded: Mapping[str, int]
    next_cursor: str | None
    warnings: tuple[str, ...]


def _spec(entry: Mapping[str, Any]) -> MethodSpec | None:
    if not entry.get("complete"):
        return None
    try:
        return MethodSpec.from_dict(entry["spec"])
    except SchemaError:
        return None


def _short(label: str) -> str:
    return label if len(label) <= 80 else label[:77] + "..."


def _claims(entry: Mapping[str, Any]) -> dict[str, str]:
    claims = entry["spec"].get("required_claims")
    out: dict[str, str] = {}
    if isinstance(claims, list):
        for claim in claims[:32]:
            if isinstance(claim, dict) and isinstance(claim.get("claim_id"), str):
                out[claim["claim_id"]] = Support.UNSUPPORTED.value
    return out


def _classify(
    entry: Mapping[str, Any],
    require: Mapping[str, bool | int | str],
    known: Mapping[str, Any],
) -> tuple[Match, list[tuple[str, Check]], list[tuple[str, Check]]]:
    """Return the class, the condition checks and the require checks of one entry."""
    checks: list[tuple[str, Check]] = []
    spec = _spec(entry)
    if spec is not None:
        declared = {c.id for c in spec.conditions}
        mine = {k: v for k, v in known.items() if k in declared}
        for result in assess(spec, assertions=mine, mode="off"):
            checks.append((result.condition_id, result.check))
        wanted = [(f"capability:{k}", require_capability(spec, k, v)) for k, v in require.items()]
    else:
        for name in entry.get("missing", []):
            checks.append((f"contract:{name}", Check.UNKNOWN))
        if entry.get("problems"):
            checks.append(("contract:invalid", Check.UNKNOWN))
        raw = entry["spec"].get("conditions")
        for condition in raw if isinstance(raw, list) else []:
            cid = condition.get("id") if isinstance(condition, dict) else None
            if not isinstance(cid, str):
                continue
            check = Check.UNKNOWN
            if cid in known:
                check = parse_assertion(cid, known[cid]).check
            checks.append((cid, check))
        caps = entry["spec"].get("capabilities")
        caps = caps if isinstance(caps, dict) else {}
        wanted = []
        for key, expected in require.items():
            value = caps.get(key)
            if value is None:
                wanted.append((f"capability:{key}", Check.UNKNOWN))
            else:
                same = type(value) is type(expected) and value == expected
                wanted.append((f"capability:{key}", Check.PASS if same else Check.FAIL))
    status = match_status([c for _, c in checks] + [c for _, c in wanted])
    return status, checks, wanted


def classify(
    entry: Mapping[str, Any],
    require: Mapping[str, bool | int | str],
    known: Mapping[str, Any],
) -> tuple[Match, list[tuple[str, Check]], list[tuple[str, Check]]]:
    """Public form of the classification ``find`` uses: class, condition and require checks.

    Condition checks are named by condition id (or ``contract:<field>`` for a
    missing contract field); require checks by ``capability:<name>``.
    """
    return _classify(entry, require, known)


def _binding(digest: str, query: Mapping[str, Any]) -> str:
    text = json.dumps([digest, query], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def find_methods(
    catalog: Catalog,
    *,
    operation: str,
    require: Mapping[str, bool | int | str] | None = None,
    known: Mapping[str, str] | None = None,
    include_conditional: bool = False,
    include_incompatible: bool = False,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> FindPage:
    """Candidates for ``operation`` (the exact operation or a descendant of it)."""
    if not 1 <= limit <= MAX_LIMIT:
        raise QueryError(f"limit is between 1 and {MAX_LIMIT}", kind="bad_query")
    require = dict(require or {})
    known = dict(known or {})
    for cid, value in known.items():
        try:
            parse_assertion(cid, value)
        except (TypeError, ValueError) as exc:
            raise QueryError(str(exc), kind="bad_query") from None
    query = {
        "operation": operation,
        "require": sorted([k, v] for k, v in require.items()),
        "known": sorted([k, v] for k, v in known.items()),
        "include_conditional": include_conditional,
        "include_incompatible": include_incompatible,
    }
    binding = _binding(catalog.digest, query)
    offset = 0
    if cursor is not None:
        match = _CURSOR.fullmatch(cursor)
        if match is None:
            raise QueryError(f"not a find cursor: {cursor!r}", kind="bad_cursor")
        if match.group(2) != binding:
            raise QueryError(
                "the cursor belongs to another query or catalog; query again without --cursor",
                kind="bad_cursor",
            )
        offset = int(match.group(1))
    allowed = {Match.COMPATIBLE}
    if include_conditional:
        allowed.add(Match.CONDITIONAL)
    if include_incompatible:
        allowed.add(Match.INCOMPATIBLE)
    rows: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    long_lists: list[str] = []
    excluded = {m.value: 0 for m in Match if m not in allowed}
    for entry in catalog.methods():
        op = entry.get("operation")
        if not isinstance(op, str):
            continue
        if op == operation:
            relevance = 0
        elif op.startswith(operation + "."):
            relevance = 1
        else:
            continue
        status, checks, wanted = _classify(entry, require, known)
        if status not in allowed:
            excluded[status.value] += 1
            continue
        claims = _claims(entry)
        supported = sum(1 for s in claims.values() if s == Support.SUPPORTED.value)
        everything = checks + wanted
        missing = [_short(i) for i, c in everything if c is Check.UNKNOWN]
        conflicts = [_short(i) for i, c in everything if c is Check.FAIL]
        row: dict[str, Any] = {
            "method_id": entry["method_id"],
            "operation": op,
            "status": status.value,
            "missing": missing[:_LISTED],
            "conflicts": conflicts[:_LISTED],
            "symbol": entry.get("symbol") or "",
            "location": entry["location"],
            "claims": claims,
        }
        summary = entry["spec"].get("summary")
        if isinstance(summary, str) and summary:
            row["summary"] = summary[:200]
        if len(missing) > _LISTED or len(conflicts) > _LISTED:
            long_lists.append(entry["method_id"])
        key = (
            sum(1 for _, c in wanted if c is Check.FAIL),
            sum(1 for _, c in wanted if c is Check.UNKNOWN),
            _RANK[status],
            -supported,
            relevance,
            entry["method_id"],
        )
        rows.append((key, row))
    rows.sort(key=lambda item: item[0])
    ordered = [row for _, row in rows]
    page: list[dict[str, Any]] = []
    size = 0
    for row in ordered[offset : offset + limit]:
        cost = len(json.dumps(row, ensure_ascii=False).encode("utf-8"))
        if page and size + cost > MAX_PAGE_BYTES:
            break
        page.append(row)
        size += cost
    end = offset + len(page)
    following = f"m1.{end}.{binding}" if end < len(ordered) else None
    warnings = []
    left_out = {k: v for k, v in excluded.items() if v}
    if left_out:
        parts = ", ".join(f"{v} {k}" for k, v in sorted(left_out.items()))
        flags = []
        if "conditional" in left_out:
            flags.append("--include-conditional")
        if "incompatible" in left_out:
            flags.append("--include-incompatible")
        warnings.append(f"not listed: {parts} candidate(s); pass {' and '.join(flags)} to see them")
    if long_lists:
        warnings.append(
            f"missing or conflicts cut to {_LISTED} entries for {len(long_lists)} method(s); "
            "use show --detail conditions"
        )
    if ordered:
        warnings.append(
            "claims are unsupported here: discovery does not consult the evidence store "
            "(run 'ykn evidence audit'); a match class rests on declared metadata, not on evidence"
        )
    return FindPage(tuple(page), len(ordered), excluded, following, tuple(warnings))


def show_method(catalog: Catalog, method_id: str, sections: Sequence[str]) -> dict[str, Any]:
    """The requested sections of one method's catalog entry."""
    entry = catalog.method(method_id)
    if entry is None:
        raise QueryError(f"no method {method_id!r} in the catalog", kind="unknown_method")
    unknown = [s for s in sections if s not in SECTIONS]
    if unknown:
        raise QueryError(
            f"unknown section(s) {unknown}; choose from {list(SECTIONS)}", kind="bad_query"
        )
    spec = entry["spec"]
    out: dict[str, Any] = {}
    for section in dict.fromkeys(sections):
        if section == "summary":
            out[section] = {
                "operation": entry.get("operation"),
                "revision": spec.get("revision"),
                "lifecycle": spec.get("lifecycle"),
                "summary": spec.get("summary"),
                "symbol": entry.get("symbol"),
                "location": entry.get("location"),
                "exports": entry.get("exports", []),
                "origin": entry.get("origin", []),
                "complete": entry.get("complete"),
                "missing": entry.get("missing", []),
                "defaulted": entry.get("defaulted", []),
                "problems": entry.get("problems", []),
            }
        elif section == "conditions":
            parsed = _spec(entry)
            assessment = []
            if parsed is not None:
                assessment = [r.as_dict() for r in assess(parsed, mode="off")]
            out[section] = {"declared": spec.get("conditions"), "assessment": assessment}
        elif section == "claims":
            out[section] = {"declared": spec.get("required_claims"), "support": _claims(entry)}
        elif section == "spec":
            out[section] = spec
        else:
            out[section] = spec.get(section)
    return {"method_id": method_id, "sections": out}


_KEYS: Final = {
    "implementations": ("symbol",),
    "citations": ("reference_id", "locator"),
    "inputs": ("name",),
    "outputs": ("name",),
    "conditions": ("id",),
    "required_claims": ("claim_id",),
}


def _keyed(items: object, fields: tuple[str, ...]) -> dict[str, Any] | None:
    if not isinstance(items, list):
        return None
    out: dict[str, Any] = {}
    for item in items:
        if not isinstance(item, dict):
            return None
        key = "@".join(str(item.get(f)) for f in fields)
        if key in out:
            return None
        out[key] = item
    return out


def compare_methods(catalog: Catalog, first: str, second: str) -> dict[str, Any]:
    """Field-by-field difference of two contracts; no ranking, no verdict."""
    entries = []
    for method_id in (first, second):
        entry = catalog.method(method_id)
        if entry is None:
            raise QueryError(f"no method {method_id!r} in the catalog", kind="unknown_method")
        entries.append(entry["spec"])
    a, b = entries
    same: list[str] = []
    differences: dict[str, Any] = {}
    for name in METHOD_FIELDS:
        if name in {"schema_version", "method_id"}:
            continue
        va, vb = a.get(name), b.get(name)
        if va == vb and (name in a) == (name in b):
            same.append(name)
            continue
        keys = _KEYS.get(name)
        ka = _keyed(va, keys) if keys else None
        kb = _keyed(vb, keys) if keys else None
        if name == "capabilities" and isinstance(va, dict | None) and isinstance(vb, dict | None):
            ka, kb = dict(va or {}), dict(vb or {})
        if ka is not None and kb is not None:
            differences[name] = {
                "only_a": sorted(set(ka) - set(kb)),
                "only_b": sorted(set(kb) - set(ka)),
                "changed": sorted(k for k in set(ka) & set(kb) if ka[k] != kb[k]),
                "same": sorted(k for k in set(ka) & set(kb) if ka[k] == kb[k]),
            }
        else:
            differences[name] = {
                "a": va if name in a else "(absent)",
                "b": vb if name in b else "(absent)",
            }
    return {"a": first, "b": second, "same": same, "differences": differences}
