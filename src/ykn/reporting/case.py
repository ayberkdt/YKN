"""An assurance case made from an audit report (ADR-0030).

:func:`build_case` writes the claims and compositions of a report as one argument in the
elements of the Goal Structuring Notation: goals, strategies, solutions, contexts, assumptions
and justifications, and, for what speaks against them, counter goals and counter solutions.

The case is a view of the report. It adds no evidence and judges nothing again; it puts what
the audit found into the order in which a reader asks for it:

* what is claimed, where, and for which revision;
* which records support it, by the kind of evidence, which show it for a part of the target
  only, and which required kind is missing where;
* what it assumes: the conditions of the method, what the oracle shares with the tested code,
  that an inequality of a composition says what the claim says;
* what nobody showed: the assurance dimensions (ADR-0021) no record covers over the target;
* what speaks against it: failing records, studies with an unstated assumption, one dependency
  that would hide an error, a log that lost something, recorded doubts and how they were settled.

``open`` lists what a reader still has to deal with and ``standing`` the doubts a person has
left standing. There is no confidence score.

The links are the ones that the text of the GSN Community Standard lists (version 1, section
1.2.5): a goal rests on goals, strategies and solutions, a strategy on goals only. Between the
strategy of a claim and its records there is therefore one goal for each kind of evidence. The
gsn2x tool also takes a strategy that rests on solutions; this case never needs it.

:func:`to_gsn` gives the element map of the gsn2x tool. It is written as JSON, which is YAML
1.2 as well. The tool formats what it draws, so a text that it would change is written another
way there; :func:`gsn_remarks` says so.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

from ykn._core.text import visible
from ykn.evidence.composition import scope_text, stated_level
from ykn.evidence.coverage import lacking, scoped_assurance
from ykn.evidence.doubts import UNSETTLED
from ykn.evidence.regions import parts, region_text
from ykn.evidence.scope import scenario_text
from ykn.evidence.support import PARTIAL, leaf_kinds
from ykn.reporting.markdown import md_escape
from ykn.reporting.wording import either

__all__ = [
    "CASE_SCHEMA",
    "UnknownSubject",
    "build_case",
    "case_markdown",
    "gsn_remarks",
    "to_gsn",
    "unknown_name",
]

CASE_SCHEMA: Final = "ykn-assurance-case/1"
#: Element types and the prefix of their ids (GSN).
_PREFIX: Final = {
    "Goal": "G",
    "Strategy": "S",
    "Solution": "Sn",
    "Context": "C",
    "Assumption": "A",
    "Justification": "J",
    "CounterGoal": "CG",
    "CounterSolution": "CSn",
}
_WRAP: Final = 44
_TEXT: Final = 1000
#: Most places that one text names.
_PLACES: Final = 3
#: Most claims that are offered for a name the audit does not have.
_OFFERED: Final = 8
#: What gsn2x 4.3.2 (read in its source and tried) does not draw as it is written. It takes an
#: element text for loose Markdown and has no escape: ``*`` and ``_`` after a space or a
#: punctuation mark open an emphasis and are dropped, ``[text](address)`` hides the address, an
#: address inside another one is drawn twice, and ``*``, ``_`` or an address right after a
#: character outside ASCII stops the program. An address alone in parentheses is safe.
_SCHEME: Final = r"(?:https?|file)://"
_MARKUP: Final = re.compile(
    rf"(?P<alone>(?<![]*_]|[^\x00-\x7f])\({_SCHEME}[^\s):]*\))"
    rf"|(?P<address>{_SCHEME}(?:(?!{_SCHEME})\S)*)"
    r"|(?P<marks>(?<![0-9A-Za-z*_])[*_]+)"
)
_LOOKALIKE: Final = str.maketrans("*_", "\N{ASTERISK OPERATOR}\N{MODIFIER LETTER LOW MACRON}")
#: The most YAML nodes (mappings, lists, keys and values) that gsn2x 4.3.2 reads in one file.
_GSN2X_NODES: Final = 250_000


class UnknownSubject(ValueError):
    """The case was asked about a claim or composition that the report does not have."""


def unknown_name(name: str, claims: Iterable[Mapping[str, Any]], what: str = "claim") -> str:
    """The refusal of a name that the audit does not have, with the claims of its method.

    A reader mostly sees the method (``quad.rules.trapezoid``), and what the commands take is
    the longer name of a claim (``quad.rules.trapezoid#error_bound``).
    """
    method = name.partition("#")[0]
    near = [str(c["claim_id"]) for c in claims if c["method_id"] == method]
    if len(near) > _OFFERED:
        near = [*near[:_OFFERED], f"one of {len(near) - _OFFERED} more"]
    meant = f"; did you mean {either(near)}?" if near else ""
    return f"no {what} {name!r} in the audit{meant}"


class _Case:
    """The elements made so far, by id."""

    def __init__(self, report: Mapping[str, Any]) -> None:
        self.elements: dict[str, dict[str, Any]] = {}
        self.open: list[dict[str, str]] = []
        self.standing: list[dict[str, str]] = []
        self.claims = {str(c["claim_id"]): c for c in report["claims"]}
        self.compositions = {str(c["composition_id"]): c for c in report["compositions"]}
        self._count = dict.fromkeys(_PREFIX, 0)
        self._goals: dict[str, str] = {}
        self._shared: dict[tuple[str, str], str] = {}

    def add(self, kind: str, text: str, **links: Any) -> str:
        self._count[kind] += 1
        name = f"{_PREFIX[kind]}{self._count[kind]}"
        element = {"id": name, "type": kind, "text": text, "supported_by": [], "in_context_of": []}
        self.elements[name] = {**element, **links}
        return name

    def shared(self, kind: str, text: str) -> str:
        """A context, assumption or justification: one element for one text."""
        if (kind, text) not in self._shared:
            self._shared[kind, text] = self.add(kind, text)
        return self._shared[kind, text]

    def link(self, name: str, relation: str, *others: str) -> None:
        listed = self.elements[name][relation]
        listed.extend(other for other in others if other not in listed)

    def against(self, target: str, text: str, *evidence: str, settled: bool = False) -> str:
        """A counter goal that challenges ``target``; unsettled ones are open points."""
        name = self.add("CounterGoal", text, challenges=target)
        self.link(name, "supported_by", *(self.add("CounterSolution", e) for e in evidence))
        if not settled:
            self.open.append({"element": name, "about": target, "text": text})
        return name

    def missing(self, plan: str, about: str, claimed: str, found: str) -> None:
        """A goal under ``plan`` that nothing supports yet; ``found`` says what is there."""
        name = self.add("Goal", claimed, undeveloped=True)
        self.link(plan, "supported_by", name)
        self.open.append({"element": name, "about": about, "text": found})

    # --- claims -------------------------------------------------------------------------------

    def claim(self, claim_id: str) -> str:
        if claim_id in self._goals:
            return self._goals[claim_id]
        row = self.claims[claim_id]
        goal = self.add(
            "Goal",
            f"{row['proposition']} ({claim_id})",
            about=claim_id,
            status=row["support"],
        )
        self._goals[claim_id] = goal
        self._claim_context(goal, row)
        kinds = _requirement_text(row["requirement"])
        joined = row.get("joined")
        how = f"By the evidence its requirement asks for: {kinds}"
        if joined is not None:
            how += (
                f". No record holds the whole target: each of its {joined['parts']} parts is "
                "shown by the records that hold it"
            )
        plan = self.add("Strategy", how)
        self.link(goal, "supported_by", plan)
        backing: dict[str, list[Mapping[str, Any]]] = {}
        partly: dict[str, list[Mapping[str, Any]]] = {}  # passes the claim does not stand on yet
        for record in row["evidence"]:
            if not record["counted"]:
                continue
            if record["outcome"] == "fail":
                if record["applicability"] in ("applicable", "unknown"):
                    self._failure(goal, record)
            elif record["supports"]:
                backing.setdefault(record["kind"], []).append(record)
            elif (record["outcome"], record["applicability"]) == ("pass", PARTIAL):
                partly.setdefault(record["kind"], []).append(record)
        asked = leaf_kinds(row["requirement"])
        for kind, records in sorted({**partly, **backing}.items()):
            where = _held(row["scope"], records)
            shown = self.add("Goal", _kind_text(claim_id, kind, kind in asked, where))
            self.link(plan, "supported_by", shown)
            for record in records:
                self._solution(shown, record)
        for line in dict.fromkeys(row["required_evidence"]):
            kind = line.partition(":")[0]
            where = _places(*lacking(row, kind)) if kind in partly else ""
            claimed = _kind_text(claim_id, kind, True, f"at {where}" if where else _WHOLE)
            found = f"Evidence is missing: {line}" + (f", at {where}" if where else "")
            self.missing(plan, goal, claimed, found)
        for name in row["rests_on"]["unaccepted"]:
            self.against(goal, f"An error in {name} would show in no record that counts")
        for why in row["held"]:
            if not any(d["why"] == why for d in row["doubts"]):
                self.against(goal, why)
        self._doubts(goal, row["doubts"])
        if row["support"] == "contradicted":
            self.elements[goal]["defeated"] = True
        return goal

    def _claim_context(self, goal: str, row: Mapping[str, Any]) -> None:
        scope = row["scope"]
        where = "; ".join(f"{name} within {scope_text(c)}" for name, c in sorted(scope.items()))
        self.link(
            goal,
            "in_context_of",
            self.shared("Context", f"Where: {where}" if where else "Where: no target scope stated"),
            self.shared("Context", f"Of: {row['method_id']} at {row['subject_revision'] or '?'}"),
        )
        dimensions = scoped_assurance(row)["dimensions"]
        lacking = [
            name.replace("_", " ")
            for name, found in dimensions.items()
            if (found["status"], found["freshness"]) != ("full", "current")
        ]
        if lacking:
            text = f"Not shown for the whole target: {', '.join(lacking)}"
            self.link(goal, "in_context_of", self.shared("Context", text))
        rests = row["rests_on"]
        if rests["conditions"] is None:
            text = f"The conditions of {row['method_id']} are not declared"
            self.link(goal, "in_context_of", self.shared("Assumption", text))
        for name in rests["conditions"] or ():
            text = f"{name} holds: a condition of the method, not checked by the audit"
            self.link(goal, "in_context_of", self.shared("Assumption", text))
        for name in rests["shared_dependencies"]:
            text = f"{name} is right: the tested code and the oracle share it"
            if name in rests["accepted"]:
                text += " (accepted by the project)"
            self.link(goal, "in_context_of", self.shared("Assumption", text))

    def _solution(self, shown: str, record: Mapping[str, Any]) -> None:
        study = record["study"]
        text = f"Record {record['evidence_id']}: passing {record['kind']}"
        if record["applicability"] == PARTIAL:
            text += f" for {_scope(record['scope'])}"
        text += f", {record['effective_trust']}"
        if study is not None:
            level = stated_level(record)
            at = "" if level is None else f" at confidence {level}"
            text += f", with a {study['kind']} study ({study['verdict']}{at})"
        name = self.add("Solution", text, about=record["evidence_id"])
        self.link(shown, "supported_by", name)
        if study is not None and study["verdict"] == "conditional":
            self.against(name, "Its numbers pass, but: " + "; ".join(study["reasons"]))
        for reason in record["disputed"]:
            self.against(name, f"The record is disputed: {reason}")

    def _failure(self, goal: str, record: Mapping[str, Any]) -> None:
        places = record["failed_at"] or [record["scope"]]
        where = " or ".join(_scope(p) or "no stated case" for p in places[:_PLACES])
        maybe = "fails" if record["applicability"] == "applicable" else "may fail"
        shown = f"{record['evidence_id']}: {record['kind']} failed at {where}"
        if record["outdated"]:
            shown += f"; {record['outdated']}"
        self.against(goal, f"It {maybe} in its target", shown)

    def _doubts(self, goal: str, doubts: Sequence[Mapping[str, Any]]) -> None:
        for doubt in doubts:
            if doubt["state"] == "outside":
                continue  # it is about cases that the claim does not speak of
            where = f" at {scenario_text(doubt['scope'])}" if doubt.get("scope") else ""
            text = f"{doubt['doubt']}{where} ({doubt['id']}, raised by {doubt['raised_by']})"
            if doubt["state"] in UNSETTLED:
                reopened = f": reopened, {doubt['why']}" if doubt["state"] == "reopened" else ""
                self.against(goal, text + reopened)
                continue
            answer = f"{doubt['answer']} ({doubt['answered_by']})"
            if doubt["state"] == "accepted":
                text = f"{text}. Left standing: {answer}"
                name = self.against(goal, text, settled=True)
                self.standing.append({"element": name, "about": goal, "text": text})
                continue
            name = self.against(goal, text, settled=True)
            self.elements[name]["defeated"] = True
            by = ", ".join(doubt["evidence"])
            self.add("CounterSolution", f"{answer}: {by}", challenges=name)

    # --- compositions -------------------------------------------------------------------------

    def composition(self, name: str) -> str:
        row = self.compositions[name]
        goal = self.add("Goal", f"{row['proposition']} ({name})", about=name, status=row["verdict"])
        plan = self.add(
            "Strategy", "By adding up what its parts guarantee, each where its claim was shown"
        )
        self.link(goal, "supported_by", plan)
        scope = [f"{n} within {scope_text(c)}" for n, c in sorted(row["scope"].items())]
        where = "; ".join([*scope, *row["assume"]]) or "anywhere"
        self.link(goal, "in_context_of", self.shared("Context", f"Where: {where}"))
        for shown in row["guarantee"]:
            for bound in shown["bounds"]:
                parts = " + ".join(f"{s['times']} x ({s['of']})" for s in bound["from"])
                text = f"{bound['bound']} follows from {parts}" if parts else bound["bound"]
                self.link(plan, "in_context_of", self.shared("Justification", text))
        for part in row["components"]:
            claim_id = part["claim_id"]
            if claim_id in self.claims:
                self.link(plan, "supported_by", self.claim(claim_id))
            else:
                self.missing(plan, goal, f"{claim_id} holds", f"No claim {claim_id} is known")
            reading = f"{claim_id} says: {'; '.join(part['guarantee'])}"
            self.link(plan, "in_context_of", self.shared("Assumption", reading))
            if part["silent_on"]:
                text = f"{', '.join(part['silent_on'])} does not matter to {claim_id}"
                self.link(plan, "in_context_of", self.shared("Assumption", text))
        said = {d["why"] for d in row["doubts"]}  # below, and by the goal of the part
        said |= {f"{p['claim_id']} is {p['support']}" for p in row["components"]}
        for reason in row["reasons"]:
            if reason not in said:
                self.against(goal, reason)
        self._doubts(goal, row["doubts"])
        return goal


def _scope(scope: Mapping[str, Any]) -> str:
    return ", ".join(f"{name} within {scope_text(c)}" for name, c in sorted(scope.items()))


def _places(scopes: Sequence[Mapping[str, Any]], regions: Sequence[Mapping[str, Any]]) -> str:
    """The cases and regions that :func:`~ykn.evidence.coverage.lacking` found, the first few."""
    said = [*map(_scope, scopes), *map(region_text, regions)]
    more = len(said) - _PLACES
    return "; ".join(said[:_PLACES]) + (f"; and {more} more" if more > 0 else "")


_WHOLE: Final = "over its whole target"


def _held(target: Mapping[str, Any], records: Sequence[Mapping[str, Any]]) -> str:
    """How much of the target these passing records of one kind hold."""
    if any(record["applicability"] != PARTIAL for record in records):
        return _WHOLE
    cut = parts(target, [record["scope"] for record in records])["parts"]
    between = cut and all(part["by"] for part in cut)
    return f"{_WHOLE}, part by part" if between else "over parts of its target"


def _kind_text(claim_id: str, kind: str, asked: bool, where: str) -> str:
    what = kind if asked else f"{kind}, which its requirement does not ask for,"
    return f"{claim_id} is shown by {what} {where}"


def _requirement_text(requirement: Mapping[str, Any]) -> str:
    if "kind" in requirement:
        return str(requirement["kind"])
    ((how, parts),) = requirement.items()
    joined = (" and " if how == "all_of" else " or ").join(_requirement_text(p) for p in parts)
    return f"({joined})" if len(parts) > 1 else joined


def build_case(report: Mapping[str, Any], about: Sequence[str] = ()) -> dict[str, Any]:
    """The assurance case of ``report`` (:meth:`~ykn.evidence.audit.AuditReport.to_dict`).

    ``about`` names claims and compositions; by default the case covers all of them. One
    subject is the root goal itself, several stand under a common one.
    """
    case = _Case(report)
    subjects = list(dict.fromkeys(about)) or [*case.compositions, *case.claims]
    unknown = [s for s in subjects if s not in case.claims and s not in case.compositions]
    if unknown:
        said = unknown_name(unknown[0], case.claims.values(), "claim or composition")
        raise UnknownSubject(said)
    if len(subjects) != 1:
        root = case.add("Goal", "Every claim of the project holds where it is stated")
        plan = case.add("Strategy", "One argument for each composition and claim")
        case.link(root, "supported_by", plan)
        if not subjects:
            case.elements[root]["supported_by"] = []
            case.elements[root]["undeveloped"] = True
            del case.elements[plan]
    for subject in subjects:
        known = case.compositions if subject in case.compositions else case.claims
        goal = case.composition(subject) if known is case.compositions else case.claim(subject)
        if len(subjects) != 1:
            case.link(plan, "supported_by", goal)
        else:
            root = goal
    return {
        "schema": CASE_SCHEMA,
        "root": root,
        "policy": report["policy"],
        "commit": report["work_tree"]["head"],
        "work_tree": report["work_tree"]["status"],
        "as_of": report["as_of"],
        "catalog_digest": report["catalog_digest"],
        "log_heads": (report["log"] or {}).get("heads", []),
        "elements": list(case.elements.values()),
        "open": case.open,
        "standing": case.standing,
        "notes": list(report["notes"]),
    }


def _plain(text: str) -> str:
    """``text`` written so that gsn2x draws what it says and formats nothing."""

    def written(found: re.Match[str]) -> str:
        if found.lastgroup == "marks":
            return found[0].translate(_LOOKALIKE)
        at = found.start()
        safe = found.lastgroup == "alone" or at == 0 or text[at - 1] in " \t\n"
        return found[0] if safe else f" {found[0]}"

    text = visible(text)  # neither YAML nor SVG can hold a control character
    return _MARKUP.sub(written, text)


def to_gsn(case: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The case as the element map that gsn2x reads, its texts as :func:`_plain` writes them."""
    out = {}
    for element in case["elements"]:
        node: dict[str, Any] = {"text": _plain(element["text"]), "charWrap": _WRAP}
        for ours, theirs in (("supported_by", "supportedBy"), ("in_context_of", "inContextOf")):
            if element[ours]:
                node[theirs] = list(element[ours])
        for ours in ("undeveloped", "defeated", "challenges"):
            if element.get(ours):
                node[ours] = element[ours]
        out[str(element["id"])] = node
    return out


def _yaml_nodes(value: object) -> int:
    if isinstance(value, Mapping):
        return 1 + sum(1 + _yaml_nodes(item) for item in value.values())
    if isinstance(value, list):
        return 1 + sum(map(_yaml_nodes, value))
    return 1


def gsn_remarks(case: Mapping[str, Any], drawn: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """What whoever gives ``drawn``, the :func:`to_gsn` of ``case``, to gsn2x has to know."""
    out = []
    changed = sum(drawn[str(e["id"])]["text"] != e["text"] for e in case["elements"])
    if changed:
        out.append(
            f"{changed} element text(s) differ from the .md and .json forms, where gsn2x would "
            "read formatting: U+2217 stands for * and U+02CD for _"
        )
    nodes = _yaml_nodes(drawn)
    if nodes > _GSN2X_NODES:
        out.append(
            f"gsn2x 4.3.2 reads at most {_GSN2X_NODES} YAML nodes in one file and this one has "
            f"{nodes}: name a claim or composition with --about ID"
        )
    return out


def case_markdown(case: Mapping[str, Any]) -> str:
    """The case as nested Markdown lists, the open points first."""
    elements = {str(e["id"]): e for e in case["elements"]}
    against: dict[str, list[str]] = {}
    for name, element in elements.items():
        if "challenges" in element:
            against.setdefault(str(element["challenges"]), []).append(name)

    def said(name: str) -> str:
        element = elements[name]
        marks = [str(element[k]) for k in ("status",) if k in element]
        marks += [k for k in ("undeveloped", "defeated") if element.get(k)]
        shown = f" [{', '.join(marks)}]" if marks else ""
        return f"**{name}**{shown} {md_escape(element['text'], _TEXT)}"

    def points(listed: Sequence[Mapping[str, str]]) -> list[str]:
        out = []
        for point in listed:
            subject = elements[point["about"]].get("about")
            place = point["about"] + (f", {md_escape(str(subject), _TEXT)}" if subject else "")
            text = md_escape(point["text"], _TEXT)
            out.append(f"- **{point['element']}** (about {place}): {text}")
        return out

    lines = [
        "# Assurance case",
        "",
        f"Policy {case['policy']}, commit {case['commit'] or 'unknown'} "
        f"(work tree {case['work_tree']})"
        + (f", as of {case['as_of']}" if case["as_of"] else "")
        + ". Made from `ykn evidence audit`: it adds no evidence and gives no confidence score.",
        "",
        f"## Open points ({len(case['open'])})",
        "",
    ]
    lines += points(case["open"]) or ["None of the points the audit looks at is open."]
    if case["standing"]:
        lines += ["", f"## Doubts left standing ({len(case['standing'])})", ""]
        lines += points(case["standing"])
    if case["notes"]:
        lines += ["", "What the audit did not check:", ""]
        lines += [f"- {md_escape(note, _TEXT)}" for note in case["notes"]]
    lines += ["", "## Argument", ""]
    seen: set[str] = set()

    def write(name: str, depth: int, role: str = "") -> None:
        pad = "  " * depth
        if name in seen and elements[name]["supported_by"]:
            lines.append(f"{pad}- **{name}**, as above")
            return
        seen.add(name)
        lines.append(f"{pad}- {role}{said(name)}")
        for other in elements[name]["in_context_of"]:
            lines.append(f"{pad}  - _{elements[other]['type'].lower()}_ {said(other)}")
        for other in against.get(name, ()):
            write(other, depth + 1, "_against it_ ")
        for other in elements[name]["supported_by"]:
            write(other, depth + 1)

    write(str(case["root"]), 0)
    return "\n".join(lines) + "\n"
