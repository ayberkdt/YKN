"""Facet-driven, snapshot-pinned research context. No execution of imported code."""

from __future__ import annotations

import ast
import json
import re
from typing import TYPE_CHECKING, Any

from .api import MAX_FILE, WorkspaceError, _digest, _fit_prompt, _json, _regular

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .api import Counter, Document, Workspace

FACETS = {
    "conditions",
    "capabilities",
    "limitations",
    "evidence",
    "notes",
    "equations",
    "relations",
    "documentation",
    "ports",
}


def _match(control: Any, facts: Document) -> str:
    """Check a declared summary constraint only. Never certify an analytical premise."""
    if not isinstance(control, dict) or not isinstance(control.get("field"), str):
        return "unknown"
    value = facts.get(control["field"])
    if value is None:
        return "unknown"
    keys = set(control)
    if keys == {"field", "one_of"}:
        allowed = control["one_of"]
        if not isinstance(allowed, list) or not allowed:
            return "unknown"
        return (
            "matches" if any(type(x) is type(value) and value == x for x in allowed) else "conflict"
        )
    if keys == {"field", "integer_range"}:
        limits = control["integer_range"]
    elif keys == {"field", "by", "integer_ranges"} and isinstance(control["by"], str):
        selector = facts.get(control["by"])
        ranges = control["integer_ranges"]
        if type(selector) not in (str, int) or not isinstance(ranges, dict):
            return "unknown"
        limits = ranges.get(str(selector))
    else:
        return "unknown"
    if not (
        isinstance(limits, list)
        and len(limits) == 2
        and all(type(x) is int for x in limits)
        and limits[0] <= limits[1]
    ):
        return "unknown"
    return "matches" if type(value) is int and limits[0] <= value <= limits[1] else "conflict"


def _source(db: Workspace, record: Document) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    digest = record.get("artifact")
    if not isinstance(digest, str) or not re.fullmatch("sha256:[a-f0-9]{64}", digest):
        return None
    path = db.path / "objects" / digest[7:]
    _regular(path.parent)
    _regular(path)
    if path.stat().st_size > MAX_FILE:
        raise WorkspaceError(4, "source too large")
    data = path.read_bytes()
    if _digest(data) != digest:
        raise WorkspaceError(4, "source integrity")
    implementations = record["meta"]["contract"].get("implementations", [])
    names = {x["symbol"].split(".")[-1] for x in implementations if x.get("backend") == "python"}
    if not names:
        return None
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError, RecursionError):
        return None
    found = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
    ]
    return found[0] if len(found) == 1 else None


def _notes(db: Workspace, seq: int, pins: set[str], gaps: list[str]) -> Document:
    store = db.note_store(as_of_seq=seq)
    result: Document = {}
    pending = sorted(pins)
    while pending:
        pin = pending.pop()
        if pin in result:
            continue
        name, _, rev = pin.rpartition("@")
        try:
            note = store.get(name, int(rev))
        except (KeyError, ValueError):
            gaps.append("missing note " + pin)
            continue
        entry = {k: v for k, v in note.items() if k not in ("id", "rev")}
        state, _ = store.standing(name, int(rev))
        if state != "grounded":
            entry["standing"] = state
        result[pin] = entry
        pending.extend(note.get("uses", []))
        if "goal" in note:
            pending.append(note["goal"])
        if note["kind"] in ("question", "conjecture"):
            for attempt, _ in store.attempts_for(name):
                if store.get(attempt)["goal"] == pin:
                    pending.append(f"{attempt}@{store.current_rev(attempt)}")
    return result


def _claims(db: Workspace, spec: Document, seq: int, policy: str, gaps: list[str]) -> Document:
    result: Document = {}
    for claim in spec.get("required_claims", []):
        key = claim["claim_id"]
        report = db.explain(key, policy=policy, as_of_seq=seq)
        current = report["record"]
        if not any(
            e["relation"] == "uses" and e["target"] == spec["_pin"] for e in current["links"]
        ):
            gaps.append("claim not pinned to method " + key)
            continue
        gaps.extend(report["gaps"])
        gaps.extend("stale " + pin for pin in report["stale"])
        observations = []
        for ev in report["evidence"]:
            meta = db.lookup([ev["id"]], as_of_seq=seq)["items"][0]["record"]["meta"]
            detail = {
                k: meta[k] for k in ("scope", "oracle", "trust", "limitations") if meta.get(k)
            }
            observations.append({**ev, **detail})
        result[report["key"]] = {
            "proposition": current["text"],
            "status": report["decision"]["status"],
            "target_scope": current["meta"].get("scope"),
            "requires": current["meta"].get("requirement"),
            "observations": observations,
        }
    return result


# Fixed order in which heavy optional fields are dropped when the comparison is over budget:
# (stage name, per-method fields, bundle fields). Method identity (key, source, operation, api)
# and the bundle's conditions and rule are never listed here, so prerequisites survive.
# Scientific content goes last: the text behind equation identifiers before the identifiers,
# and limitations after everything except the identifiers. What is dropped of it is listed by
# name in the pack's "loss", never only as a stage name.
DEGRADE_ORDER: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("docstring", ("docstring",), ()),
    ("unreviewed", (), ("unreviewed",)),
    ("notes", ("notes",), ("notes",)),
    ("summary_capabilities", ("summary", "capabilities"), ()),
    ("sources", ("sources",), ()),
    ("equation_text", ("local_registry", "bibliography"), ()),
    ("ports", ("inputs", "outputs"), ()),
    ("claims", ("claims",), ()),
    ("limitations", ("limitations",), ()),
    ("equation_ids", ("decorator_ids", "docstring_ids"), ()),
)

# The facet that brings each kind of lost content back.
RECOVER = {
    "docstring": "documentation",
    "unreviewed": "relations",
    "notes": "notes",
    "summary_capabilities": "capabilities",
    "sources": "evidence",
    "equation_text": "equations",
    "ports": "ports",
    "claims": "evidence",
    "limitations": "limitations",
    "equation_ids": "equations",
    "conditions": "conditions",
    "equations": "equations",
}


def _inventory(bundle: Document | None) -> dict[str, list[str]]:
    """The scientific content of a bundle, item by item: what a compression must not lose."""
    found: dict[str, set[str]] = {
        k: set() for k in ("conditions", "limitations", "equations", "claims")
    }
    if not bundle:
        return {k: [] for k in found}
    for label, conditions in (bundle.get("conditions") or {}).items():
        for condition in conditions:
            found["conditions"].add(f"{label}: {condition['id']}")
    for method in bundle.get("methods", []):
        key = method["key"]
        for text in method.get("limitations") or []:
            found["limitations"].add(f"{key}: {text}")
        for ref in [*(method.get("decorator_ids") or []), *(method.get("docstring_ids") or [])]:
            found["equations"].add(f"{key}: {ref}")
        for claim in method.get("claims") or {}:
            found["claims"].add(f"{key}: {claim}")
    return {k: sorted(v) for k, v in found.items()}


def _audit_loss(full: Document | None, pack: Document) -> Document:
    """Compare the scientific content before and after fitting, and against the sent prompt.

    An item counts as kept only if its text is in the prompt the model receives, so a
    serialisation that drops or escapes it is caught as well as a dropped field.
    """
    before = _inventory(full)
    after = _inventory(pack["items"][0] if pack["items"] else None)
    prompt = pack.get("prompt", "")
    loss: dict[str, list[str]] = {}
    for kind, items in before.items():
        kept = set(after[kind])
        lost = []
        for item in items:
            text = item.split(": ", 1)[1]
            if item not in kept or _json(text) not in prompt:
                lost.append(item)
        if lost:
            loss[kind] = lost
    return loss


def _expansions(
    full: Document | None, pack: Document, loss: Document, selected: set[str]
) -> list[Document]:
    """Exact follow-up requests, pinned to the same snapshot, that bring the cut content back.

    One request per method and facet group keeps each answer small: what did not fit together
    is asked for one method at a time.
    """
    if not full:
        return []
    stages = list(pack.get("degraded", []))
    omitted = bool(pack.get("omitted"))
    wanted: dict[str, set[str]] = {}
    methods = [m["key"] for m in full.get("methods", [])]
    for key in methods:
        facets = {RECOVER[s] for s in stages} & (selected | {"limitations", "equations"})
        for kind, items in loss.items():
            if any(i.startswith(key + ": ") or i.split(": ", 1)[0] in ("all", key) for i in items):
                facets.add(RECOVER[kind])
        if omitted:
            facets |= selected
        if facets:
            wanted[key] = facets
    return [
        {
            "keys": [key.rpartition("@")[0]],
            "facets": sorted(facets),
            "as_of_seq": pack["snapshot"],
            "reason": "cut to fit the budget",
        }
        for key, facets in wanted.items()
    ]


def _fit_degrading(pack: Document, budget: int, counter: Counter) -> Document:
    """Fit the single comparison bundle, shedding optional fields before giving it up."""
    original = json.loads(_json(pack))
    first = _fit_prompt(dict(pack), budget, counter)
    if not first["omitted"]:
        return first
    bundle = json.loads(_json(original["items"][0]))
    dropped: list[str] = []
    for name, item_keys, bundle_keys in DEGRADE_ORDER:
        present = any(k in m for m in bundle["methods"] for k in item_keys) or any(
            k in bundle for k in bundle_keys
        )
        if not present:
            continue
        for method in bundle["methods"]:
            for k in item_keys:
                method.pop(k, None)
        for k in bundle_keys:
            bundle.pop(k, None)
        dropped.append(name)
        bundle["degraded"] = list(dropped)
        trial = json.loads(_json(original))
        trial["items"] = [bundle]
        trial["gaps"] = sorted({*trial["gaps"], "degraded: " + ", ".join(dropped)})
        trial["coverage"] = "partial"
        try:
            fitted = _fit_prompt(trial, budget, counter)
        except WorkspaceError:
            continue
        if not fitted["omitted"]:
            fitted["degraded"] = list(dropped)
            return fitted
    # Even the minimal bundle does not fit: keep the old behaviour, the comparison is omitted.
    return _fit_prompt(pack, budget, counter)


def research(
    db: Workspace,
    keys: Sequence[str],
    facets: Sequence[str],
    facts: Document,
    registry: Document,
    policy: str,
    seq: int | None,
    budget: int,
    counter: Counter | None,
) -> Document:
    selected = set(facets)
    if facts:
        selected.add("conditions")
    if not selected or selected - FACETS or policy not in ("development", "release"):
        raise WorkspaceError(2, "invalid facets or policy")
    if type(budget) is not int or not 1 <= budget <= 1_000_000:
        raise WorkspaceError(2, "max_tokens")
    rows = db.lookup(sorted(set(keys)), as_of_seq=seq)
    snapshot = int(rows["snapshot"])
    items = []
    gaps: list[str] = []
    pins: set[str] = set()
    seen = set()
    groups: dict[str, list[str]] = {}
    relations: dict[str, Any] = {}
    for row in rows["items"]:
        if not row or row["record"]["kind"] != "method":
            raise WorkspaceError(2, "expected a method")
        record = row["record"]
        spec = record["meta"].get("contract")
        if not isinstance(spec, dict) or spec.get("method_id", record["id"]) != record["id"]:
            raise WorkspaceError(2, "invalid method contract")
        key = f"{record['id']}@{record['rev']}"
        if key in seen:
            continue
        seen.add(key)
        item: Document = {
            "key": key,
            "source": record["locator"],
            "operation": spec.get("operation"),
        }
        if "conditions" in selected or "limitations" in selected or "capabilities" in selected:
            item.update(
                summary=spec.get("summary"),
                limitations=spec.get("limitations"),
                outputs=[p.get("name") for p in spec.get("outputs", [])],
            )
            if "capabilities" in selected:
                item["capabilities"] = spec.get("capabilities")
        if selected & {"conditions", "capabilities", "equations", "documentation"}:
            fn = _source(db, record)
            if fn is None:
                gaps.append("source unavailable " + key)
            else:
                docs = ast.get_docstring(fn) or ""
                aliases = [
                    name
                    for name in record["meta"].get("exports", [])
                    if isinstance(name, str) and name.endswith("." + fn.name)
                ]
                symbol = min(aliases, key=lambda name: (len(name), name), default=fn.name)
                item["api"] = symbol + "(" + ast.unparse(fn.args) + ")"
                if "documentation" in selected:
                    item["docstring"] = docs
                if "equations" in selected:
                    declarations = " ".join(ast.unparse(dec) for dec in fn.decorator_list)
                    pattern = r"\bEQ-[A-Z0-9-]+"
                    declared = set(re.findall(pattern, declarations))
                    mentioned = set(re.findall(pattern, docs))
                    item["decorator_ids"] = sorted(declared)
                    item["docstring_ids"] = sorted(mentioned)
                    item["local_registry"] = {
                        ref: registry.get(ref) for ref in sorted(declared | mentioned)
                    }
                    gaps.extend(
                        "unresolved " + ref
                        for ref in sorted((declared | mentioned) - registry.keys())
                    )
                    item["bibliography"] = spec.get("citations", [])
        if "ports" in selected:
            item.update(inputs=spec.get("inputs"), outputs=spec.get("outputs"))
        if "conditions" in selected:
            controls = spec.get("x_controls", {})
            if not spec.get("conditions"):
                gaps.append("no conditions declared " + key)
            for condition in spec.get("conditions", []):
                cid = condition["id"]
                control = controls.get(cid)
                required: Document = {
                    "id": cid,
                    "kind": condition["kind"],
                    "requires": condition["description"],
                }
                if control is not None:
                    required["constraint"] = control
                if facts:
                    required["fact_check"] = _match(control, facts)
                groups.setdefault(_json(required), []).append(key)
        if "evidence" in selected:
            item["claims"] = _claims(db, dict(spec, _pin=key), snapshot, policy, gaps)
            if not item["claims"]:
                gaps.append("no matched claims " + key)
            if spec.get("x_research"):
                item["sources"] = spec["x_research"]
        if "notes" in selected:
            item["notes"] = spec.get("x_notes", [])
            pins.update(item["notes"])
        if "relations" in selected:
            report = db.discover(key, as_of_seq=snapshot)
            if report["truncated"]:
                gaps.append("partial relations " + key)
            for link in report["items"]:
                relations[_json(link)] = link
        items.append(item)
    # Keep each comparison atomic so truncation cannot remove a prerequisite.
    bundle: Document = {"key": "methods", "methods": items}
    if groups:
        # Keep method identity even for conditions sharing a name but differing in scope.
        by_method: dict[str, list[Document]] = {}
        for encoded, ids in groups.items():
            label = "all" if len(ids) == len(items) else ",".join(ids)
            by_method.setdefault(label, []).append(json.loads(encoded))
        bundle["conditions"] = by_method
        bundle["rule"] = (
            "Ranges inclusive. Unstated facts unknown. Matches do not prove assumptions."
        )
    if pins:
        bundle["notes"] = _notes(db, snapshot, pins, gaps)
    if relations:
        bundle["unreviewed"] = list(relations.values())
    pack: Document = dict(
        snapshot=snapshot,
        policy=policy,
        projects=[db.project],
        query=sorted(selected),
        gaps=sorted(set(gaps)),
        items=[bundle],
        omitted=[],
        token_estimate=0,
        coverage="partial" if gaps else "declared_only",
    )
    count = counter or (lambda s: (len(s.encode()) + 2) // 3)
    full = json.loads(_json(bundle))
    pack = _fit_degrading(pack, budget, count)
    loss = _audit_loss(full, pack)
    if loss:
        pack["loss"] = loss
        summary = ", ".join(f"{len(v)} {k}" for k, v in sorted(loss.items()))
        pack["gaps"] = sorted({*pack["gaps"], "scientific content lost: " + summary})
        pack["coverage"] = "partial"
    expand = _expansions(full, pack, loss, selected)
    if expand:
        pack["expand"] = expand
    if counter is None:
        pack["token_estimate"] = pack.pop("token_count")
        pack["estimator"] = "utf8_bytes_div_3"
    pack["available_facets"] = sorted(FACETS - selected)
    return pack
