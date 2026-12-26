"""What is shown, what is not yet and what to do next, in a few lines (``ykn test``, ADR-0043).

The lines say what the audit and its plan say (:mod:`ykn.evidence.audit`,
:func:`ykn.evidence.coverage.plan`) in the words of :mod:`ykn.reporting.wording`; nothing is
decided here.
"""

from __future__ import annotations

import textwrap
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Final

from ykn.evidence.coverage import coverage, plan
from ykn.reporting.wording import NO_BREAK, asked, either, places, some, stands, where

__all__ = ["MOST", "progress"]

#: Most claims that one group lists.
MOST: Final = 8
_WIDTH: Final = 92
_GROUPS: Final = (
    ("Shown", ("shown",)),
    ("Not shown yet", ("hole",)),
    ("Something speaks against it", ("fails", "asks")),
)


def _wrapped(text: str, indent: str, first: str | None = None) -> list[str]:
    """Lines for a terminal: numbers that can be copied, spaces that are spaces."""
    lines = textwrap.wrap(
        text.replace("\N{NARROW NO-BREAK SPACE}", ""),
        _WIDTH,
        initial_indent=indent if first is None else first,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [line.replace(NO_BREAK, " ") for line in lines]


def _command(text: str) -> str:
    """A command that stays on one line."""
    return text.replace(" ", NO_BREAK)


def _files(tests: Sequence[str]) -> str:
    return some(sorted({test.partition("::")[0] for test in tests}))


def _next(step: Mapping[str, Any], claim: Mapping[str, Any]) -> str:
    """One step of the plan as an instruction."""
    action = step["action"]
    tests = {str(e["evidence_id"]): str(e["test"]) for e in claim["evidence"] if e.get("test")}
    named = sorted({tests[i] for i in step.get("evidence", ()) if i in tests})
    cases = step.get("scenarios")
    at = places(cases) if isinstance(cases, list) else ""
    if action == "investigate_failure":
        if refuted := _formula_study(claim, "fail", step["evidence"]):
            return f"{refuted[1][0]}: find out whether the code or the formula is wrong"
        old = [
            e for e in claim["evidence"] if e["evidence_id"] in step["evidence"] and e["outdated"]
        ]
        if old:
            withdraw = _command(f"ykn evidence revoke {old[0]['evidence_id']} --reason ...")
            return (
                f"it failed for {at}, and {old[0]['outdated']}: run that test again; if it was "
                f"wrong and is gone: {withdraw}"
            )
        which = f" in {_files(named)}" if named else ""
        return (
            f"it fails{which} for {at}: find out whether the code, the expected value or the "
            "claim is wrong"
        )
    if action == "state_target":
        said = f"; its tests ran for {places(step['ran'])}" if step["ran"] else ""
        return f"say in the claim for which cases it holds (its scope){said}"
    if action == "run_skipped":
        listed = step["tests"]
        if "not filled in yet" in " ".join(step["why"]):
            return f"write what is still ... in {_files(listed)}"
        why = f" ({'; '.join(step['why'][:3])})" if step["why"] else ""
        return f"run its test, which has no verdict yet{why}: {some(listed)}"
    if action == "refresh_stale":
        which = f": {some(named)}" if named else ""
        return f"the code or its test has changed since it was shown; run the test again{which}"
    if action == "mend_record":
        return f"a test passed and does not count: {step['hints'][0]}"
    if action == "state_scope":
        return (
            f"a test may show it for {at} and does not say so: name each input with "
            "observe_scenario(...) in the test"
        )
    if action == "new_evidence":
        if unsettled := _formula_study(claim, "inconclusive"):
            return f"{unsettled[0]} could not show it: {'; '.join(unsettled[1])}"
        kinds = asked({"all_of": [{"kind": kind} for kind in step["kinds"]]})
        return f"it needs {kinds} for {where(step['scope'])}"
    if action == "separate_oracle":
        return f"compare with something that does not use {either(step['dependencies'])}"
    if action == "review":
        return f"it needs {asked({'all_of': [{'kind': kind} for kind in step['kinds']]})}"
    return str(step.get("hint", action))


def _formula_study(
    claim: Mapping[str, Any], outcome: str, ids: Collection[str] | None = None
) -> tuple[str, list[str]] | None:
    """The test and the reasons of a formula study on the current code that ended like this."""
    for record in claim["evidence"]:
        study = record.get("study") or {}
        if (
            record["outcome"] == outcome
            and study.get("kind") == "formula"
            and study["reasons"]
            and record["applicability"] != "stale"
            and not record["outdated"]
            and (ids is None or record["evidence_id"] in ids)
        ):
            return str(record["test"]).partition("::")[0], list(study["reasons"])
    return None


def _instruction(claim: Mapping[str, Any], mark: str, step: Mapping[str, Any] | None) -> str | None:
    """What to do next about a claim, or ``None`` when nothing is left."""
    if mark == "shown":
        return None
    if mark == "asks" and (step is None or step["action"] != "investigate_failure"):
        if claim["held"]:  # it is shown, and has something against it all the same
            return f"settle this: {'; '.join(claim['held'])}"
        explain = _command(f"ykn verification explain --claim '{claim['claim_id']}'")
        return f"see what speaks against it: {explain}"
    return None if step is None else _next(step, claim)


def progress(claims: Sequence[Mapping[str, Any]]) -> list[str]:
    """The claims of an audit as lines for a person: three groups, and one step for each gap."""
    found = coverage(claims)
    rows = {row["claim_id"]: row for row in found["claims"]}
    steps: dict[str, Mapping[str, Any]] = {}
    for step in plan(found):
        if step["action"] != "raise_level":
            steps.setdefault(step["claim_id"], step)
    states = {c["claim_id"]: stands(c, rows[c["claim_id"]].get("scenarios") or []) for c in claims}
    lines: list[str] = []
    for title, marks in _GROUPS:
        listed = [claim for claim in claims if states[claim["claim_id"]][1] in marks]
        if not listed:
            continue
        lines += [*([""] if lines else []), f"{title} ({len(listed)})"]
        for claim in listed[:MOST]:
            claim_id = claim["claim_id"]
            lines += _wrapped(claim["proposition"], "  ")
            lines += _wrapped(f"{states[claim_id][0]}  [{claim_id}]", "    ")
            mark = states[claim_id][1]
            if (then := _instruction(claim, mark, steps.get(claim_id))) is not None:
                lines += _wrapped(then, "          ", "    next: ")
        if len(listed) > MOST:
            lines.append(f"  ... and {len(listed) - MOST} more: ykn verification coverage")
    return lines
