"""The assurance case as a page for people (ADR-0030).

:mod:`ykn.reporting.case` writes the argument in the elements of a notation. This module writes
the same argument as a sentence that branches. A claim is the main clause, in the words of the
project, and what it depends on hangs from it by a conjunction:

* *because* there is evidence, or another claim;
* *it fits*: the claims before it keep a quantity inside what this one covers;
* *but* something is missing, fails or is doubted;
* *as long as* something it takes for granted is right;
* *mind that* the method states a limit, or a test written for the claim has no verdict;
* *although* a doubt was answered, or left standing by a person;
* *not looked at*: the kinds of assurance (ADR-0021) that no record speaks of.

What is missing is drawn as a hole. Ids, digests and the rest that a program needs open behind
the sentence they belong to. One claim is drawn as a tree; several are listed, what needs
somebody first, and each opens to its tree.

The page judges nothing: it says what the audit found, as the case does. It is one file with no
script and nothing loaded from elsewhere. All text of the project is escaped (threat T13), and
characters that a reader would not see are shown (T17). Formulas are set as people write them;
where that changes a text, the text as it was written is behind the sentence.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn.evidence.composition import stated_level
from ykn.evidence.coverage import (
    MENDS,
    claim_coverage,
    lacking,
    scoped_assurance,
    unexamined,
)
from ykn.evidence.doubts import UNSETTLED
from ykn.evidence.regions import parts
from ykn.evidence.support import PARTIAL
from ykn.reporting.case import UnknownSubject, unknown_name
from ykn.reporting.markup import Html, code, join, tag
from ykn.reporting.page_style import MARKS, STYLE
from ykn.reporting.wording import (
    LISTED,
    NO_BREAK,
    as_written,
    asked,
    begun,
    either,
    grouped,
    kind,
    nth,
    places,
    region,
    shows,
    some,
    typeset,
    value,
    where,
)

__all__ = ["case_page"]

#: The assurance dimensions of ADR-0021. How far the records reach is said by the claim itself.
_DIMENSIONS: Final = {
    "code_verification": "order of convergence",
    "solution_verification": "discretisation error",
    "numerical_reliability": "rounding error",
    "formal_assurance": "formal proof",
    "uncertainty_calibration": "calibration of uncertainties",
    "physical_validation": "agreement with measurements",
    "current_validation": "behaviour in use",
}
_TRUST: Final = {
    "self_declared": "recorded by its author, not attested by CI",
    "ci_attested": "attested by CI",
    "independently_reviewed": "reviewed by someone else",
}
#: The states of the subjects of a list, those that need somebody first.
_GROUPS: Final = {
    "fails": "Fails",
    "asks": "Waits for a decision",
    "hole": "Not shown yet",
    "shown": "Shown",
}
#: The largest table of cases that is drawn.
_ROWS: Final = 12
_COLUMNS: Final = 8
#: Most subjects of a list that open to a tree; a browser has to hold them all.
_TREES: Final = 400

_Row = Mapping[str, Any]


# --- the tree ----------------------------------------------------------------------------------


def _mark(state: str) -> Html:
    return Html(f'<svg class="mark" viewBox="0 0 20 20" aria-hidden="true">{MARKS[state]}</svg>')


def _p(class_: str | None, *said: str | None) -> Html:
    return tag("p", *said, class_=class_)


def _fold(sentence: str, rows: Sequence[tuple[str, str]], class_: str = "clause") -> Html:
    """A sentence, and behind it what it rests on."""
    if not rows:
        return _p(class_, sentence)
    listed = [join([tag("dt", name), tag("dd", text)]) for name, text in rows]
    opens = tag("summary", tag("span", sentence, class_="opens"))
    return tag("details", opens, tag("dl", *listed), class_=class_)


class _Clauses(list[Html]):
    """The clauses under a claim; of several in a row with one conjunction, the first says it."""

    said: str = ""

    def add(self, why: str, mark: str, *what: str | None, below: Sequence[str] = ()) -> None:
        """One clause: its conjunction, the mark of its state, what it says, what hangs from it."""
        self.append(
            tag(
                "li",
                tag("span", "and" if why == self.said else why, class_="why"),
                _mark(mark),
                tag("div", *what, class_="what"),
                tag("ul", *below) if below else None,
                class_=mark,
            )
        )
        self.said = why

    def join(self, others: _Clauses) -> None:
        self.extend(others)
        self.said = others.said or self.said


@dataclass(frozen=True)
class _Tree:
    """A claim or a composition, before it is known where on the page it goes."""

    mark: str
    claim: Html
    state: str
    rest: tuple[Html | None, ...]  # the table of its cases and what is behind it
    clauses: _Clauses
    lacks: str = ""  # what a list adds to the state, since the tree is closed there

    def under(self, why: str, anchor: str) -> Html:
        """As a part of another one."""
        said = (_p("claim", self.claim), _p("state", typeset(self.state)), *self.rest)
        return tag(
            "li",
            tag("span", why, class_="why"),
            _mark(self.mark),
            tag("div", *said, class_="what"),
            tag("ul", *self.clauses),
            class_=f"{self.mark} main",
            id=anchor,
        )

    def alone(self) -> Html:
        """As the subject of the page."""
        said = (tag("h1", self.claim, class_="claim"), _p("state", typeset(self.state)))
        return tag(
            "li",
            _mark(self.mark),
            tag("div", *said, *self.rest, class_="what"),
            tag("ul", *self.clauses),
            class_=f"{self.mark} main",
        )

    def listed(self) -> Html:
        """As one of several subjects: its sentence, which opens to its tree."""
        state = tag("span", typeset(f"{self.state} {self.lacks}".strip()), class_="opens")
        head = tag(
            "summary",
            tag("span", self.claim, class_="claim"),
            tag("span", state, class_="state"),
        )
        tree = tag("ul", *self.clauses)
        opened = tag("details", head, *self.rest, tree, class_="what")
        return tag("li", _mark(self.mark), opened, class_=f"{self.mark} main")


class _Page:
    def __init__(self, report: _Row, entries: _Row) -> None:
        self.claims = {str(c["claim_id"]): c for c in report["claims"]}
        self.compositions = {str(c["composition_id"]): c for c in report["compositions"]}
        self.specs = {name: entry["spec"] for name, entry in entries.items()}
        self.anchors: dict[str, str] = {}

    def tree(self, subject: str) -> _Tree:
        if subject in self.compositions:
            return self.composition(subject)
        return self.claim(subject)

    # --- a claim -------------------------------------------------------------------------------

    def claim(self, name: str, fits: _Clauses | None = None) -> _Tree:
        """A claim and what stands behind it; ``fits`` says how a part of a composition is used."""
        row = self.claims[name]
        spec = self.specs.get(str(row["method_id"]), {})
        cases = _cases(row)
        clauses = _Clauses()
        _because(clauses, row)
        if fits is not None:
            clauses.join(fits)
        _but(clauses, row)
        _given(clauses, row, spec)
        if fits is None:
            _unseen(clauses, [row])
        found = scoped_assurance(row)["dimensions"]
        short = [
            words
            for dimension, words in _DIMENSIONS.items()
            if (found[dimension]["status"], found[dimension]["freshness"]) != ("full", "current")
        ]
        rows = [
            ("What it does", str(spec.get("summary") or "")),
            *as_written(row["proposition"]),
            ("Claim", code(name)),
            ("Asked for", asked(row["requirement"])),
            ("Not shown for every case", ", ".join(short)),
            ("Code version", code(str(row["subject_revision"] or "unknown"))),
        ]
        about = _fold(code(str(row["method_id"])), [r for r in rows if r[1]], "about")
        state, mark = _state(row, cases)
        rest = (_table(row, cases), about)
        return _Tree(mark, typeset(row["proposition"]), state, rest, clauses, _lacks(row))

    # --- a composition ------------------------------------------------------------------------

    def composition(self, name: str) -> _Tree:
        row = self.compositions[name]
        components, clauses = row["components"], _Clauses()
        order = {part["claim_id"]: nth(index) for index, part in enumerate(components)}
        told = {str(doubt["why"]) for doubt in row["doubts"]}  # reasons that a clause gives
        for part in components:
            claim_id = part["claim_id"]
            told |= {f"{claim_id} is {part['support']}", f"no claim {claim_id} in the audit"}
            if claim_id not in self.claims:
                clauses.add("but", "hole", _p("clause", "no claim ", code(claim_id), " is known."))
                continue
            fits, why = _Clauses(), "and" if clauses else "because"
            told |= _fits(fits, part, order, row["reasons"])
            if claim_id in self.anchors:  # a part of another composition of this page
                clauses.append(self.again(claim_id, why, fits))
                continue
            anchor = self.anchors[claim_id] = f"claim-{len(self.anchors) + 1}"
            clauses.append(self.claim(claim_id, fits).under(why, anchor))
        for reason in row["reasons"]:
            if reason not in told:
                clauses.add("but", "asks", _p("clause", typeset(f"{reason}.")))
        _open_doubts(clauses, row)
        same = "the inequalities it adds up mean the same as the claims."
        read = [(order[p["claim_id"]], typeset("; ".join(p["guarantee"]))) for p in components]
        clauses.add("as long as", "given", _fold(same, read))
        for part in components:
            if part["silent_on"]:
                silent = either(part["silent_on"], "and")
                rest = f"{silent} makes no difference to {order[part['claim_id']]}."
                clauses.add("as long as", "given", _p("clause", rest))
        _settled_doubts(clauses, row)
        _unseen(clauses, [self.claims[c] for c in order if c in self.claims])
        scope = [where(row["scope"])] if row["scope"] else []
        rows = [
            *as_written(row["proposition"]),
            ("It is about", typeset("; ".join([*scope, *row["assume"]]))),
            *(bound for shown in row["guarantee"] for bound in _bounds(shown)),
        ]
        about = _fold(code(name), [r for r in rows if r[1]], "about")
        state, mark = _verdict(row)
        return _Tree(mark, typeset(row["proposition"]), state, (about,), clauses)

    def again(self, name: str, why: str, fits: _Clauses) -> Html:
        """A part that is drawn already."""
        row = self.claims[name]
        state, mark = _state(row, _cases(row))
        link = tag("a", "Its branch is drawn above.", href=f"#{self.anchors[name]}")
        said = _p("state", typeset(state), " ", link)
        return tag(
            "li",
            tag("span", why, class_="why"),
            _mark(mark),
            tag("div", _p("claim", typeset(row["proposition"])), said, class_="what"),
            tag("ul", *fits) if fits else None,
            class_=f"{mark} main",
        )

    # --- a list -------------------------------------------------------------------------------

    def roots(self) -> list[str]:
        """What nothing else here rests on: the compositions and the claims that are in none."""
        inside = {p["claim_id"] for row in self.compositions.values() for p in row["components"]}
        return [*self.compositions, *(name for name in self.claims if name not in inside)]

    def listed(self, subjects: Sequence[str]) -> list[Html]:
        """The subjects by their state; past :data:`_TREES` only their sentences."""
        states = {subject: self.state(subject) for subject in subjects}
        out: list[Html] = []
        left = _TREES
        for mark, title in _GROUPS.items():
            group = [subject for subject in subjects if states[subject][1] == mark]
            if group:
                trees = [self.tree(subject).listed() for subject in group[:left]]
                lines = [self.line(subject, *states[subject]) for subject in group[left:]]
                left -= len(trees)
                out += [tag("h2", f"{title} ({len(group)})"), tag("ul", *trees, *lines)]
        return out

    def state(self, subject: str) -> tuple[str, str]:
        if subject in self.compositions:
            return _verdict(self.compositions[subject])
        return _state(self.claims[subject], _cases(self.claims[subject]))

    def line(self, subject: str, state: str, mark: str) -> Html:
        """A subject whose tree is not drawn, with the id to ask for it."""
        row = self.compositions.get(subject) or self.claims[subject]
        lacks = "" if subject in self.compositions else _lacks(row)
        said = [
            _p("claim", typeset(row["proposition"])),
            _p("state", typeset(f"{state} {lacks}".strip())),
            _p("about", code(subject)),
        ]
        return tag("li", _mark(mark), tag("div", *said, class_="what"), class_=f"{mark} main")


# --- how it stands -----------------------------------------------------------------------------


def _cases(row: _Row) -> list[_Row]:
    try:
        return list(claim_coverage(row)["scenarios"])
    except ValueError:  # too many to go through
        return []


def _state(row: _Row, cases: Sequence[_Row]) -> tuple[str, str]:
    """The state of a claim in a sentence, and its mark."""
    scope, support = row["scope"], row["support"]
    if support == "supported":
        if not scope:
            return "Shown. It does not say for which cases.", "shown"
        many = "both" if len(cases) == 2 else f"all {len(cases)}"
        at = f"in {many} cases, " if len(cases) > 1 else "for "
        return f"Shown {at}{where(scope)}.", "shown"
    if support == "contradicted":
        return "Contradicted: it fails in a case it speaks of.", "fails"
    if support == "review_required":
        return "Someone has to decide: something speaks against it.", "asks"
    if not scope:
        return "Not shown yet. It does not say for which cases.", "hole"
    met = sum(bool(case["requirement_met"]) for case in cases)
    if met:
        return f"Not shown yet: {met} of {len(cases)} cases are.", "hole"
    return "Not shown yet.", "hole"


def _verdict(row: _Row) -> tuple[str, str]:
    """The same of a composition."""
    many = len(row["components"])
    if row["verdict"] == "holds":
        return f"Holds: it follows from {f'{many} claims' if many > 1 else 'one claim'}.", "shown"
    if row["verdict"] == "vacuous":
        return "Says nothing: what it assumes cannot all be true.", "fails"
    if row["verdict"] == "not_shown":
        return "Does not follow from its parts.", "fails"
    loose = sum(part["support"] != "supported" for part in row["components"])
    if not loose:
        return "Not settled yet: its parts are shown, but something speaks against it.", "hole"
    if many == 1:
        return "Not shown yet: the claim it follows from is not settled.", "hole"
    if loose == many:
        return f"Not shown yet: none of the {many} claims it follows from is settled.", "hole"
    are = "is" if loose == 1 else "are"
    said = f"Not shown yet: {loose} of the {many} claims it follows from {are} not settled."
    return said, "hole"


def _lacks(row: _Row) -> str:
    return f"It still takes {_ways(row)}." if row["required_evidence"] else ""


#: The words of the table of cases, and how each is drawn.
_CELLS: Final = {
    "shown": "yes",
    "fails": "no",
    "missing": "gap",
    "in part": "gap",
    "not known": "gap",
}


def _cell(case: _Row) -> str:
    if case["status"] == "failed":
        return "fails"
    if case["requirement_met"]:
        return "shown"
    if case["status"] == "covered":
        return "in part"
    return "not known" if case["status"] == "unknown" else "missing"


def _table(row: _Row, cases: Sequence[_Row]) -> Html | None:
    """The cases of a claim side by side, when some are shown and some are not."""
    scope = row["scope"]
    listed = all(next(iter(constraint)) in ("set", "points") for constraint in scope.values())
    if not listed or not 1 <= len(scope) <= 2 or len({_cell(case) for case in cases}) < 2:
        return None
    values = {name: list(next(iter(scope[name].values()))) for name in sorted(scope)}
    if len(values) == 1:  # beside nothing
        values = {"": [None], **values}
    down, across = sorted(values, key=lambda name: len(values[name]) <= _COLUMNS)
    if len(values[down]) > _ROWS or len(values[across]) > _COLUMNS:
        return None
    cells = {}
    for case in cases:
        at = {name: next(iter(c.values()))[0] for name, c in case["scenario"].items()}
        cells[at.get(down), at.get(across)] = _cell(case)
    head = [tag("th", f"{across} = {value(v)}", scope="col") for v in values[across] if across]
    body = [
        tag(
            "tr",
            tag("th", f"{down} = {value(d)}", scope="row") if down else None,
            *(tag("td", cells[d, a], class_=_CELLS[cells[d, a]]) for a in values[across]),
        )
        for d in values[down]
    ]
    top = tag("thead", tag("tr", tag("td") if down else None, *head)) if head else None
    return tag("div", tag("table", top, tag("tbody", *body)), class_="cases")


def _unseen(out: _Clauses, rows: Sequence[_Row]) -> None:
    """What no record of these claims speaks of."""
    never = set(_DIMENSIONS) if rows else set()
    for row in rows:
        never &= set(unexamined(row))
    if never:
        said = ", ".join(words for name, words in _DIMENSIONS.items() if name in never)
        out.add("not looked at", "quiet", _p("clause", f"{said}."))


# --- because -----------------------------------------------------------------------------------


def _reach(target: _Row, records: Sequence[_Row]) -> str:
    """In which cases of the target passing records of one kind show the claim."""
    if not target:
        return ""
    listed = all(next(iter(c)) in ("set", "points") for c in target.values())
    if any(record["applicability"] != PARTIAL for record in records):
        many = listed and any(len(next(iter(c.values()))) > 1 for c in target.values())
        return " in every case" if many else "" if listed else " over the whole range"
    cut = parts(target, [record["scope"] for record in records])["parts"]
    held = [part for part in cut if part["by"]]
    if listed:
        return f" in {sum(p['cells'] for p in held)} of {sum(p['cells'] for p in cut)} cases"
    if cut and len(held) == len(cut):
        return " over the whole range, part by part"
    return f" for {places([record['scope'] for record in records])}"


def _test(record: _Row) -> str:
    """The function of the test that made a record, without its file and its parameters."""
    return str(record["test"] or "").partition("[")[0].rpartition("::")[2]


def _record(record: _Row) -> tuple[str, str]:
    trust = str(record["effective_trust"])
    said = [_TRUST.get(trust, trust)]
    if record["status"] == "unrecorded":
        said.append("the log does not name it")
    if record["outdated"]:
        said.append(str(record["outdated"]))
    if record["test"]:
        said.append(str(record["test"]))
    if record["scope"]:
        said.append(where(record["scope"]))
    study = record["study"]
    if study is not None:
        level = stated_level(record)
        at = "" if level is None else f" at confidence {level}"
        said.append(f"{study['kind']} study: {study['verdict']}{at}")
    return code(record["evidence_id"]), typeset("; ".join(said))


def _because(out: _Clauses, row: _Row) -> None:
    found: dict[str, list[_Row]] = {}
    for record in row["evidence"]:
        partly = record["counted"] and record["applicability"] == PARTIAL
        if record["outcome"] == "pass" and (record["supports"] or partly):
            found.setdefault(record["kind"], []).append(record)
    for name, records in sorted(found.items()):
        whole = [record for record in records if record["applicability"] != PARTIAL]
        told = whole or records
        against = _Clauses()
        for record in told:
            study = record["study"]
            if study is not None and study["verdict"] == "conditional":
                against.add("but", "asks", _p("clause", typeset(f"{'; '.join(study['reasons'])}.")))
            for reason in record["disputed"]:
                against.add("but", "asks", _p("clause", "someone disputes it: ", tag("q", reason)))
        tests = [code(test) for test in dict.fromkeys(map(_test, told)) if test]
        more = f" and {len(tests) - LISTED} more" if len(tests) > LISTED else ""
        count = len({_test(record) or record["evidence_id"] for record in told})
        said = typeset(f"{shows(name, count)}{_reach(row['scope'], told)}.")
        out.add(
            "because",
            "shown",
            _fold(said, [_record(record) for record in records]),
            _p("note", join(tests[:LISTED], ", "), more) if tests else None,
            below=against,
        )


# --- it fits -----------------------------------------------------------------------------------


def _bounds(shown: _Row) -> list[tuple[str, str]]:
    """The bounds that show a constraint, each with the inequalities it is the sum of."""
    out: list[tuple[str, str]] = []
    for bound in shown["bounds"]:
        added = " + ".join(f"{s['times']} * ({s['of']})" for s in bound["from"])
        out.append((typeset(bound["bound"]), typeset(added)))
    return out


def _fits(out: _Clauses, part: _Row, order: Mapping[str, str], reasons: Sequence[str]) -> set[str]:
    """What a part of a composition needs and who gives it; the reasons that this tells."""
    told: set[str] = set()
    name = f"{part['claim_id']} "
    for need in part["needs"]:
        wanted = need["constraint"]
        if not need["shown"]:
            starts = (f"{name}was shown only for {wanted}", f"{name}needs {wanted}, ")
            why = [reason for reason in reasons if reason.startswith(starts)]
            told.update(why)
            for reason in why or [f"{name}needs {wanted}"]:
                said = typeset(f"{reason.removeprefix(name)}.")
                out.add("but", "hole", _p("clause", "it ", said))
            continue
        sources = {s["of"].partition(": ")[0] for b in need["bounds"] for s in b["from"]}
        givers = [number for claim_id, number in order.items() if claim_id in sources]
        if givers:  # else the scope of the whole gives it
            keeps = _keeps([b["bound"] for b in need["bounds"]], wanted, len(givers) == 1)
            said = typeset(f"{either(givers, 'and')} {keeps}.")
            out.add("it fits", "shown", _fold(said, _bounds(need)))
    return told


def _keeps(bounds: Sequence[str], wanted: str, one: bool) -> str:
    """``keeps altitude between 0 and 85143.4 m, and this one covers 0 to 86000 m``."""
    s = "s" if one else ""
    ends = [re.fullmatch(r"(\S+) ([<>])= (\S+)", bound) for bound in bounds]
    got = {end[2]: grouped(end[3]) for end in ends if end}
    if len(ends) == len(got) == 2:  # one from below and one from above
        name, low, high = wanted.partition(" ")[0], got[">"], got["<"]
        if low == high:
            return f"keep{s} {name} at {low}, as this one needs"
        covered = re.fullmatch(r"\S+ within \[(\S+), (\S+)\] ?(.*)", wanted)
        if covered:
            unit = f"{NO_BREAK}{covered[3]}" if covered[3] else ""
            there = f"{grouped(covered[1])} to {grouped(covered[2])}{unit}"
            here = f"keep{s} {name} between {low} and {high}{unit}"
            return f"{here}, and this one covers {there}"
    return f"give{s} {' and '.join(bounds)}, and this one needs {wanted}"


# --- but ---------------------------------------------------------------------------------------


def _but(out: _Clauses, row: _Row) -> None:
    for record in row["evidence"]:
        place = record["applicability"]
        if record["counted"] and record["outcome"] == "fail" and place in ("applicable", "unknown"):
            at = some([where(p) for p in record["failed_at"] or [record["scope"]] if p])
            said = f"{kind(record['kind'])} fails" + (f" for {at}" if at else "")
            if place == "unknown":
                said += ", and it is not known whether the claim speaks of that case"
            named = _p("note", code(_test(record))) if record["test"] else None
            out.add("but", "fails", _fold(typeset(f"{said}."), [_record(record)]), named)
    if row["required_evidence"]:
        said = typeset(f"it still takes {_ways(row)}.")
        out.add("but", "hole", _p("clause", said), *_already(row))
    for name in row["rests_on"]["unaccepted"]:
        why = " would show nowhere: the code and every independent check of it use it."
        said = join(["a mistake in ", tag("q", typeset(name)), why])
        out.add("but", "asks", _fold(said, as_written(name)))
    for why in row["held"]:
        if not any(doubt["why"] == why for doubt in row["doubts"]):
            out.add("but", "asks", _p("clause", f"{why}."))
    _open_doubts(out, row)


def _ways(row: _Row) -> str:
    """The evidence that is missing: what every way takes, then what each takes besides."""
    routes = [set(route) for route in row["obligations"]["alternatives"]]
    every = set.intersection(*routes)
    always = either([_still(row, name) for name in sorted(every)], "and")
    besides = [[_still(row, name) for name in sorted(route - every)] for route in routes]
    ways = [f"({either(way, 'and')})" if len(way) > 1 else way[0] for way in besides if way]
    if row["obligations"]["truncated"]:
        ways.append("something else that its requirement names")
    return always + (", and " if always and ways else "") + either(ways)


def _still(row: _Row, name: str) -> str:
    """A kind of evidence that is missing, and where when some of it is there."""
    if not any(
        r["counted"] and (r["kind"], r["outcome"], r["applicability"]) == (name, "pass", PARTIAL)
        for r in row["evidence"]
    ):
        return kind(name)
    scopes, regions = lacking(row, name)
    left = [places(scopes)] if scopes else []
    left += [some([region(r) for r in regions])] if regions else []
    return f"{kind(name)} for {'; '.join(left)}" if left else kind(name)


def _already(row: _Row) -> list[Html]:
    """What is recorded of the missing kinds, why it does not help and how it could."""
    wanted = {name for route in row["obligations"]["alternatives"] for name in route}
    out = []
    for record in row["evidence"]:
        if record["kind"] in wanted and (said := _unused(record)):
            named = code(_test(record) or record["evidence_id"])
            out.append(_p("note", f"{begun(kind(record['kind']))}, ", named, f", {said}."))
    more = len(out) - LISTED
    return [*out[:LISTED], *([_p("note", f"And {more} more like these.")] if more > 0 else [])]


#: What the outcomes without a verdict mean.
_SILENT: Final = {
    "not_run": "did not run",
    "inconclusive": "gave no verdict",
    "unavailable": "could not run",
}


def _unused(record: _Row) -> str:
    """Why a record that did not fail is no evidence yet; empty when it is some."""
    outcome, place = record["outcome"], record["applicability"]
    if outcome in _SILENT:
        return _SILENT[outcome] + (f": {record['skip_reason']}" if record["skip_reason"] else "")
    if outcome != "pass":
        return ""
    if not record["counted"]:
        reasons = [record["excluded_by"], *record["excluded_also"]]
        if MENDS.keys() >= set(reasons):
            return f"passed but does not count yet: {'; and '.join(MENDS[r] for r in reasons)}"
        return f"passed but does not count: {record['excluded']}"
    if place == "stale":
        why = f" ({record['outdated']})" if record["outdated"] else ""
        return f"passed on an earlier version{why}: run it again"
    at = f"for {where(record['scope'])}" if record["scope"] else "and does not say where"
    if place == "out_of_scope":
        return f"passed, but {at}"
    if place == "unknown":
        return f"passed {at}: it is not known whether the claim speaks of that"
    return ""


def _open_doubts(out: _Clauses, row: _Row) -> None:
    for doubt in row["doubts"]:
        if doubt["state"] in UNSETTLED:
            at = f" for {where(doubt['scope'])}" if doubt.get("scope") else ""
            again = begun(str(doubt["why"]).removesuffix(f": {doubt['doubt']}"))
            note = _p("note", f"{again}.") if doubt["state"] == "reopened" else None
            said = _p("clause", f"{doubt['raised_by']} doubts it{at}: ", tag("q", doubt["doubt"]))
            out.add("but", "asks", said, note)


# --- as long as, mind that, although -----------------------------------------------------------


def _given(out: _Clauses, row: _Row, spec: _Row) -> None:
    rests = row["rests_on"]
    for name in rests["shared_dependencies"]:
        if name in rests["unaccepted"]:
            continue  # said above
        note = "The code and a check of it share it"
        if name in rests["single_points"]:
            note += ": nothing here shows the claim without it."
        else:
            note += "; other evidence shows the claim without it." if rests["met"] else "."
        if name in rests["accepted"]:
            note += " The project has accepted that."
        right = join([tag("q", typeset(name)), " is right."])
        out.add("as long as", "given", _fold(right, as_written(name)), _p("note", note))
    names = rests["conditions"]
    if names is None:
        said = "it is used as it was meant: the method does not state its conditions."
        out.add("as long as", "given", _p("clause", said))
    elif names:
        listed = [c for c in spec.get("conditions") or () if isinstance(c, Mapping)]
        described = {str(c.get("id")): str(c.get("description") or "") for c in listed}
        holds = "its condition holds." if len(names) == 1 else f"its {len(names)} conditions hold."
        told: list[tuple[str, str]] = [
            (code(n), typeset(described.get(n) or "not described")) for n in names
        ]
        out.add("as long as", "given", _fold(holds, told))
    for text in map(str, spec.get("limitations") or ()):
        said = typeset(f"{text.rstrip('.')}.")
        out.add("mind that", "given", _fold(said, as_written(text)))
    known = {record["test"] for record in row["evidence"]}
    left = [test for test in row["left_out"] if test["test"] not in known]
    if left:
        many = "a test written for it has" if len(left) == 1 else f"{len(left)} tests for it have"
        ran = [(code(str(t["test"])), str(t["reason"] or t["outcome"])) for t in left]
        out.add("mind that", "asks", _fold(f"{many} no verdict on this version of the code.", ran))
    _settled_doubts(out, row)


def _settled_doubts(out: _Clauses, row: _Row) -> None:
    for doubt in row["doubts"]:
        if doubt["state"] in ("answered", "accepted"):
            at = f" for {where(doubt['scope'])}" if doubt.get("scope") else ""
            how = "answered" if doubt["state"] == "answered" else "left it standing"
            said = [
                f"{doubt['raised_by']} doubted it{at}: ",
                tag("q", doubt["doubt"]),
                f"; {doubt['answered_by']} {how}: ",
                tag("q", doubt["answer"]),
            ]
            out.add("although", "given", _p("clause", *said))


# --- the page ----------------------------------------------------------------------------------


def case_page(report: _Row, about: Sequence[str] = (), entries: _Row | None = None) -> str:
    """The case of ``report`` as one HTML file; ``about`` as for ``build_case``.

    ``entries`` are the catalog entries of the methods, from which the page takes what a method
    says about itself (``AuditReport.entries``).
    """
    page = _Page(report, entries or {})
    subjects = list(dict.fromkeys(about)) or page.roots()
    unknown = [s for s in subjects if s not in page.claims and s not in page.compositions]
    if unknown:
        said = unknown_name(unknown[0], page.claims.values(), "claim or composition")
        raise UnknownSubject(said)
    if len(subjects) == 1:
        (title,) = subjects
        shape = "one three" if title in page.compositions else "one two"
        body = [tag("ul", page.tree(title).alone())]
    else:
        title, shape = "What is claimed, and what stands behind it", "list"
        body = [tag("h1", title, class_="claim")]
        if not subjects:
            body.append(_p(None, "Nothing is claimed yet."))
        if len(subjects) > _TREES:
            said = f"The first {_TREES} of {len(subjects)} open to what stands behind them. "
            how = code("ykn verification case --about ID --output FILE.html")
            body.append(_p("note", said, "For another: ", how))
        body += page.listed(subjects)
    policy = "default-src 'none'; style-src 'unsafe-inline'"
    head = [
        Html('<meta charset="utf-8"/>'),
        Html('<meta name="viewport" content="width=device-width, initial-scale=1"/>'),
        Html(f'<meta http-equiv="Content-Security-Policy" content="{policy}"/>'),
        tag("title", title),
        Html(f"<style>{STYLE}</style>"),
    ]
    main = tag("main", *body, _footer(report), class_=shape)
    return f"<!DOCTYPE html>\n{tag('html', tag('head', *head), tag('body', main), lang='en')}\n"


def _footer(report: _Row) -> Html:
    tree = report["work_tree"]
    made = (
        f"Made by ykn verification case from the evidence audit: policy {report['policy']}, commit "
        f"{(tree['head'] or 'unknown')[:10]}, work tree {tree['status']}"
        + (f", as of {report['as_of']}" if report["as_of"] else "")
        + ". The page adds no evidence and gives no score."
    )
    heads = (report["log"] or {}).get("heads", [])
    unchecked = tag("ul", *(tag("li", note) for note in report["notes"]))
    behind = [
        ("What the audit did not check", unchecked if report["notes"] else ""),
        ("Catalog", code(str(report["catalog_digest"]))),
        ("Newest events of the log", join(map(code, heads), ", ")),
    ]
    return tag("footer", _fold(made, [row for row in behind if row[1]], "made"))
