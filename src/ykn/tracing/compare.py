"""Did an output change between two recorded runs? (re-run confirmation)

An impact analysis predicts which outputs a change may reach; it cannot say
whether the changed code alters the value. Running the same workflow again
after the change and comparing the recorded output digests can. For each
output name, :func:`compare_runs` gives:

- ``unchanged``: both runs recorded the same digest (bit-identical encoding).
- ``changed``: the digests differ.
- ``nondeterministic``: a ``repeat`` run of the unchanged code was given and
  its digest differs from ``before``; a difference after the change then says
  nothing about the change.
- ``undetermined``: a digest is missing (the value was sensitive, too large
  or opaque to fingerprint), the output is missing from a run, or a run did
  not complete or was truncated.

The answer holds for the recorded inputs only: an unchanged output on this
input does not show the change has no effect on another input. Two runs are
compared, never executed here.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any, Final

__all__ = ["OUTCOMES", "compare_runs", "output_digests"]

#: Every per-output outcome, in the order they are listed.
OUTCOMES: Final = ("changed", "nondeterministic", "undetermined", "unchanged")


def _records(node: Any) -> Iterator[Mapping[str, Any]]:
    if isinstance(node, Mapping):
        if "value_id" in node and "digest" in node:
            yield node
        for value in node.values():
            yield from _records(value)
    elif isinstance(node, list):
        for value in node:
            yield from _records(value)


def output_digests(document: Mapping[str, Any]) -> dict[str, str | None]:
    """Output name to the recorded digest of its value (``None`` when not recorded)."""
    digests: dict[str, str | None] = {}
    for record in _records(document.get("events", [])):
        digest = record.get("digest")
        digests.setdefault(str(record["value_id"]), digest if isinstance(digest, str) else None)
    out: dict[str, str | None] = {}
    for event in document.get("events", []):
        if isinstance(event, Mapping) and event.get("kind") == "output":
            out[str(event["name"])] = digests.get(str(event.get("value_id")))
    return out


def _usable(document: Mapping[str, Any]) -> str | None:
    if document.get("status") != "completed":
        return f"run {document.get('run_id')} is {document.get('status')}, not completed"
    if document.get("truncated"):
        return f"run {document.get('run_id')} is truncated"
    return None


def compare_runs(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    repeat: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Per-output outcome of ``after`` against ``before``; see the module docstring."""
    runs = [before, after] if repeat is None else [before, after, repeat]
    problems = [p for p in (_usable(r) for r in runs) if p is not None]
    old, new = output_digests(before), output_digests(after)
    again = output_digests(repeat) if repeat is not None else None
    rows = []
    for name in sorted(set(old) | set(new)):
        a, b = old.get(name), new.get(name)
        if problems:
            outcome, why = "undetermined", problems[0]
        elif name not in old or name not in new:
            outcome, why = "undetermined", "output missing from one run"
        elif a is None or b is None:
            outcome, why = "undetermined", "no digest recorded (sensitive, too large or opaque)"
        elif again is not None and again.get(name) != a:
            outcome, why = "nondeterministic", "a repeat of the unchanged code gave another digest"
        elif a == b:
            outcome, why = "unchanged", "same digest"
        else:
            outcome, why = "changed", "digests differ"
        rows.append({"output": name, "outcome": outcome, "reason": why, "before": a, "after": b})
    counts = {o: sum(r["outcome"] == o for r in rows) for o in OUTCOMES}
    return {
        "before": before.get("run_id"),
        "after": after.get("run_id"),
        "repeat": None if repeat is None else repeat.get("run_id"),
        "outputs": rows,
        "counts": counts,
        "note": "recorded inputs only; an unchanged output here does not show the change "
        "has no effect on other inputs",
    }
