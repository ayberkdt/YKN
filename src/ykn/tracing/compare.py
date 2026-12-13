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
  or opaque to fingerprint), the output is missing from a run, a run did not
  complete or was truncated, or the runs cannot be shown to ran under the same
  conditions.

Conditions. A difference between the runs is the change's only when nothing
else differs, so before any output is compared the runs must agree on
``conditions``: the recorded inputs (in order, by digest), the parameters of
the top-level operations (by method and digest; nested operations get theirs
from code the change may touch), the ``environment`` (Python, platform,
machine) and the ``context`` the caller declared (seeds, dataset versions,
protocol). Each is ``same``, ``different`` or ``unknown`` (a digest or the
record is missing); anything but ``same`` makes every output
``undetermined``. An input that is a function (``CODE_TYPES``) is code, the
very thing a change edits, and is listed under ``code_inputs`` instead of
being compared; data a function closes over is not seen. A declared context
is compared only when either run has one.

The comparison is of bit-identical encodings (``basis``); an output equal
within a tolerance, or in distribution, is ``changed`` here. One ``repeat``
run can show nondeterminism, never rule it out. The answer holds for the
recorded inputs only: an unchanged output on this input does not show the
change has no effect on another input. Two runs are compared, never executed
here.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from typing import Any, Final

__all__ = ["CODE_TYPES", "OUTCOMES", "code_inputs", "compare_runs", "conditions", "output_digests"]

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


#: Value types of an input that is code (a function), not data: its change is the
#: change under test, not a difference in the conditions of the run.
CODE_TYPES: Final = frozenset({"function", "builtin_function_or_method", "method"})


def _input_values(document: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [
        e["value"]
        for e in document.get("events", [])
        if isinstance(e, Mapping)
        and e.get("kind") == "input"
        and isinstance(e.get("value"), Mapping)
    ]


def _inputs(document: Mapping[str, Any]) -> list[tuple[Any, Any]]:
    """The data inputs, in order, as ``(semantic, digest)``; function inputs are skipped."""
    return [
        (v.get("semantic"), v.get("digest"))
        for v in _input_values(document)
        if v.get("type") not in CODE_TYPES
    ]


def code_inputs(document: Mapping[str, Any]) -> list[str]:
    """The semantics of the inputs that are functions (compared as code, not as data)."""
    return [str(v.get("semantic")) for v in _input_values(document) if v.get("type") in CODE_TYPES]


def _parameters(document: Mapping[str, Any]) -> list[tuple[str, Any, Any]]:
    out = []
    for event in document.get("events", []):
        if not isinstance(event, Mapping) or event.get("kind") != "operation":
            continue
        if event.get("parent") is not None:
            continue
        raw = event.get("params")
        params: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
        names = params.get("names") or []
        out.append((str(event.get("method_id")), json.dumps(names), params.get("digest")))
    return sorted(out, key=lambda r: (r[0], r[1], str(r[2])))


def _agree(a: Any, b: Any, digests: list[Any]) -> str:
    if a is None or b is None:
        return "unknown"
    if a != b:
        return "different"
    return "unknown" if any(d is None for d in digests) else "same"


def conditions(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, str]:
    """Whether two runs ran under the same conditions; see the module docstring."""
    ins = _inputs(before), _inputs(after)
    params = _parameters(before), _parameters(after)
    found = {
        "inputs": _agree(*ins, [d for _, d in ins[0]]),
        "parameters": _agree(*params, [d for _, n, d in params[0] if n != "[]"]),
        "environment": _agree(before.get("environment"), after.get("environment"), []),
    }
    contexts = before.get("context"), after.get("context")
    if contexts != (None, None):
        found["context"] = _agree(
            *contexts, [c.get("digest") if isinstance(c, Mapping) else None for c in contexts]
        )
    return found


def compare_runs(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    repeat: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Per-output outcome of ``after`` against ``before``; see the module docstring."""
    runs = [before, after] if repeat is None else [before, after, repeat]
    problems = [p for p in (_usable(r) for r in runs) if p is not None]
    agreed = {"after": conditions(before, after)}
    if repeat is not None:
        agreed["repeat"] = conditions(before, repeat)
    for run, found in agreed.items():
        for name, verdict in found.items():
            if verdict != "same":
                problems.append(
                    f"the {run} run's {name} are {verdict} from the first run's; "
                    "a difference or a match would not be the change's"
                    if verdict == "different"
                    else f"the {run} run's {name} cannot be shown to match the first run's"
                )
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
        elif again is not None and name not in again:
            # not measured in the repeat: says nothing about determinism
            outcome, why = "undetermined", "output missing from the repeat run"
        elif again is not None and again[name] is None:
            outcome, why = "undetermined", "no digest recorded in the repeat run"
        elif again is not None and again[name] != a:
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
        "basis": "bit_identical",
        "conditions": agreed,
        "code_inputs": code_inputs(before),
        "outputs": rows,
        "counts": counts,
        "note": "recorded inputs only; an unchanged output here does not show the change "
        "has no effect on other inputs; bit-identical encodings, not tolerance or "
        "statistical equivalence",
    }
