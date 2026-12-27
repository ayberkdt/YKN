"""A theory as a page for people: what holds, as long as what, and what happens otherwise.

Each result is one sentence. The result is the main clause; the assumptions that it needs hang
from it with *as long as*, in the words of whoever wrote the theory. Behind each assumption stands
what happens when it does not hold: by how much the result is off, a case with numbers, and the
law that takes its place when another choice was written down. A table at the end shows all
assumptions and all results at a glance.

The page judges nothing about nature. It is one file with no script and nothing loaded from
elsewhere, and all text of the project is escaped (threats T13, T17).
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from typing import Any, Final

from ykn.reporting import mathml
from ykn.reporting.markup import Html, code, join, page, tag
from ykn.reporting.page_style import BASE, MARKS
from ykn.reporting.theory import check_theory, ordered, what_it_needs
from ykn.reporting.wording import begun
from ykn.theory.document import Assumption, Result, Theory
from ykn.theory.models import Model
from ykn.theory.proofs import Key
from ykn.theory.study import Study, rough, sides, values

__all__ = ["theory_page"]

_BASES: Final = {
    "law": "a law of nature",
    "idealization": "an idealization, known not to hold exactly",
    "condition": "the case that is looked at",
    "measurement": "measured",
    "hypothesis": "a hypothesis",
    "truncation": "a small term is dropped",
}
_ROLES: Final = {
    "needed": ("given", "needed"),
    "one way": ("part", "one of several ways uses it"),
    "not needed": ("bare", "not needed"),
}

#: The most characters of an expression that stands in a sentence, and of a sum on one line.
_WORD: Final = 32
_LINE: Final = 90

_SHEET: Final = """
main { max-width: 58rem }
h1 { font: 600 2rem/1.2 var(--claims); margin-bottom: .7rem }
.about { color: var(--soft); max-width: 44rem }
math { font-family: "STIX Two Math", "Cambria Math", "Latin Modern Math", "DejaVu Math TeX Gyre",
  math; font-size: 1.12em }
section { margin-top: 3.6rem }
h2 { font: 1.32rem/1.35 var(--claims) }
.law { margin: 1.1rem 0 1.3rem; overflow-x: auto; padding: .2rem 0 .3rem }
.law math { font-size: 1.75rem; text-align: left; width: fit-content }
.lead { font: italic 1.08rem/1.4 var(--claims); color: var(--soft) }
.state { font-weight: 600 }
.good { color: var(--shown) }
.bad { color: var(--fails) }
.open { color: var(--hole) }
ul.needs { margin: .7rem 0 0 }
.needs > li { position: relative; padding: 0 0 1.25rem 2.1rem }
.needs > li:last-child { padding-bottom: .4rem }
.needs + details { margin-top: .6rem }
.mark { position: absolute; left: 0; top: .08rem; width: 1.32rem; height: 1.32rem;
  overflow: visible; fill: none; stroke: var(--given); stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round }
.mark .body { fill: var(--given); stroke: none }
.fails > .mark { stroke: var(--paper) }
.fails > .mark .body { fill: var(--fails) }
.says { font: 1.08rem/1.45 var(--claims) }
.formula { margin: .3rem 0 .1rem; overflow-x: auto; padding-bottom: .15rem }
.formula mtd, .law mtd { text-align: left; padding: .3rem 0 }
.kind, .note { color: var(--soft); font-size: .93rem }
.note { margin-top: .7rem; max-width: 46rem }
summary { cursor: pointer; width: fit-content; color: var(--given); font-size: .95rem;
  margin-top: .25rem }
summary:focus-visible { outline: 2px solid var(--given); outline-offset: 3px }
.else { margin: .5rem 0 .2rem; padding: .1rem 0 .1rem 1.1rem; border-left: 2px solid var(--rule) }
.else p + p { margin-top: .6rem }
.table { overflow-x: auto; margin-top: 1rem }
table { border-collapse: collapse; overflow-wrap: normal }
th { font-weight: 400; text-align: left; vertical-align: bottom; padding: .4rem 1.1rem .4rem 0 }
thead th { color: var(--soft); min-width: 5.5rem; max-width: 11rem }
tbody th { max-width: 24rem }
tbody tr { border-top: 1px solid var(--rule) }
td { padding: .4rem 1.1rem .4rem 0; vertical-align: middle }
td .mark { position: static; display: block; width: 1.15rem; height: 1.15rem }
footer { margin-top: 3.6rem; font-size: .92rem; color: var(--soft); max-width: 46rem }
footer p + p { margin-top: .5rem }
@media (max-width: 44rem) { .law math { font-size: 1.3rem } h1 { font-size: 1.6rem } }
@media print { body { padding: 0 } .needs > li { break-inside: avoid } }
"""


def _mark(state: str) -> Html:
    return tag("svg", Html(MARKS[state]), class_="mark", viewBox="0 0 20 20", aria_hidden="true")


def _called(own: Assumption | Result) -> str:
    """What it says in words, at the start of a line; its name when nobody wrote that."""
    return begun(own.means) if own.means else own.name


def _letters(theory: Theory) -> mathml.Setter:
    """How the formulas of a theory are set: its vectors in bold."""
    return mathml.Setter(theory.vectors, partial=bool(theory.reader.fields))


def _apart(key: str) -> str:
    """What of an assumption differs when a premise is not 0."""
    own, said = Key.of(key), "its two sides"
    if component := own.entry.partition(".")[2]:
        said = f"the {component} components of {said}"
    if own.along:
        said = f"the changes along {' and '.join(own.along)} of {said}"
    return f"the rates of {said}" if own.times else said


def _p(class_: str | None, *said: str | None) -> Html:
    return tag("p", *said, class_=class_)


def theory_page(study: Study) -> str:
    """The whole theory on one page."""
    theory = study.theory
    checked, _ = check_theory(study)
    main = [tag("h1", theory.title)]
    if theory.about:
        main.append(_p("about", theory.about))
    main += _stands(checked)
    for result in theory.results.values():
        main.append(_result(study, result))
    if theory.results:
        main.append(_table(study))
    main.append(_footer())
    return page(theory.title, BASE + _SHEET, tag("main", *main))


def _stands(checked: dict[str, Any]) -> list[Html]:
    """What is wrong with the theory as a whole; nothing when it is fine."""
    out = []
    for text in checked["units"]:
        out.append(_p("note bad", f"The units do not fit in {text}."))
    together = checked["together"]
    keys = ("contradictions", "mathematics", "gone_at_one_moment")
    for way, taken, once in zip(*(together[key] for key in keys), strict=True):
        named = [*way, *taken]
        names = ", ".join(named)
        out.append(
            _p("note bad", f"These assumptions contradict each other: {names}. ")
            if len(named) > 1
            else _p("note bad", f"The assumption {names} cannot hold.")
            if named
            else _p("note bad", "The definitions contradict each other.")
        )
        for name in once:
            out.append(_p("note", f"They do not if {name} holds at one moment only."))
    if free := checked["together"]["taken_as_numbers"]:
        said = join(map(mathml.expression, free), ", ")
        text = "The assumptions do not contradict each other, as far as algebra knows "
        out.append(_p("note", text, said, "."))
    elif checked["together"]["verdict"] == "open":
        out.append(
            _p("note open", "No numbers were found for which all assumptions hold together.")
        )
    return out


def _result(study: Study, result: Result) -> Html:
    needs, _ = what_it_needs(study, result.name)
    letters = _letters(study.theory)
    parts = [
        tag("h2", _called(result)),
        tag("div", letters.formula(result.formula, alone=True, most=_LINE), class_="law"),
    ]
    if not needs["ways"]:
        return tag("section", *parts, *_not_shown(study, result, needs))
    rows = {row["assumption"]: row for row in needs["assumptions"]}
    needed = [n for n, row in rows.items() if row["role"] == "needed"]
    some = [n for n, row in rows.items() if row["role"] == "one way"]
    idle = [n for n, row in rows.items() if row["role"] == "not needed"]
    if needed:
        parts.append(_p("lead", "as long as"))
        parts.append(tag("ul", *(_need(study, rows[n]) for n in needed), class_="needs"))
    elif not some:
        base = "the definitions" + (" and mathematics" if needs["mathematics"] else " alone")
        parts.append(_p("lead", f"whatever else is assumed: it follows from {base}"))
    if some:
        ways = [[n for n in way if n in some] for way in needs["ways"]]
        parts.append(
            _p("lead", "and one of these ways is open" if needed else "in any of these ways")
        )
        parts.append(
            tag(
                "ul",
                *(_way(study, [rows[n] for n in way], i) for i, way in enumerate(ways)),
                class_="needs",
            )
        )
    if needs["holds_where_zero"]:
        weaker = letters.vanishing(needs["holds_where_zero"], _LINE)
        parts.append(
            tag(
                "details",
                tag("summary", "Exactly when it holds"),
                tag(
                    "div",
                    _p(None, "All of these can be off at once. The result still holds when"),
                    tag("div", weaker, class_="formula"),
                    _p(
                        None,
                        "where each ",
                        mathml.expression("delta"),
                        " is what the two sides of an assumption differ by.",
                    ),
                    class_="else",
                ),
            )
        )
    if idle:
        parts.append(_p("note", "It does not need ", _words(study, idle), "."))
    if taken := [study.theory.assumptions[n] for n in needs["mathematics"]]:
        said = [letters.formula(own.formula) for own in taken]
        parts.append(_p("note", "Taken as mathematics: ", join(said, "; "), "."))
    granted = [letters.formula(study.theory.read(text)) for text in needs["granted"]]
    if granted:
        parts.append(_p("note", "Taken for granted: ", join(granted, ", "), "."))
    if needs["constant"]:
        names = join(map(letters.quantity_alone, needs["constant"]), ", ")
        parts.append(_p("note", "Held constant: ", names, "."))
    parts += _error(needs["bound"])
    if not needs["ways_complete"]:
        parts.append(_p("note open", "There may be other ways: the search stopped at its limit."))
    return tag("section", *parts)


def _not_shown(study: Study, result: Result, needs: dict[str, Any]) -> list[Html]:
    if needs["verdict"] == "fails":
        model = study.frontier(result.name).whole.model
        assert model is not None
        return [
            _p("state bad", "This does not follow from the assumptions."),
            _p("note", "For example, ", _example(study, result, model), "."),
        ]
    said = {
        "not derivable": "No derivation exists that only multiplies and adds the assumptions.",
        "unknown": "Whether this follows is open: "
        + ("no signs were found that show it." if ordered(result) else "the search ended first."),
    }[needs["verdict"]]
    return [_p("state open", said)]


def _need(study: Study, row: dict[str, Any]) -> Html:
    own = study.theory.assumptions[row["assumption"]]
    return tag("li", _mark("given"), *_assumption(study, own), _otherwise(study, own, row))


def _way(study: Study, rows: Sequence[dict[str, Any]], index: int) -> Html:
    owns = [study.theory.assumptions[row["assumption"]] for row in rows]
    inner = [piece for own in owns for piece in _assumption(study, own)]
    word = _p("kind", "or") if index else None
    return tag("li", _mark("part"), word, *inner)


def _assumption(study: Study, own: Assumption) -> list[Html]:
    near = own.basis == "truncation"  # it is dropped, not 0
    formula = _letters(study.theory).formula(own.formula, alone=True, near=near)
    return [
        _p("says", _called(own)),
        tag("div", formula, class_="formula"),
        _p("kind", _BASES[own.basis], ", at one moment" if own.momentary else None),
    ]


def _otherwise(study: Study, own: Assumption, row: dict[str, Any]) -> Html | None:
    """What stands behind an assumption: the result without it."""
    inside: list[Html] = []
    for key, text in row["apart"].items():
        if own.basis == "truncation":
            inside += _ending("The two sides of the result differ by exactly", text)
            continue
        amount = mathml.expression(row["amount"])
        before = [f"When {_apart(key)} differ by ", amount]
        before.append(", the two sides of the result differ by")
        inside += _ending(join(before), text)
    for choice in row["instead"]:
        other = study.theory.assumptions[choice["assumption"]]
        said = other.means or other.name
        if choice["verdict"] == "derived":
            inside.append(_p(None, f"It also holds when {said}."))
        elif new := [choice["becomes"]] if choice["becomes"] else choice.get("components"):
            inside.append(_p(None, f"When {said}, it becomes"))
            for text in map(study.theory.read, new):
                line = _letters(study.theory).formula(text, alone=True, most=_LINE)
                inside.append(tag("div", line, class_="formula"))
        else:
            inside.append(_p(None, f"It does not follow when {said}."))
    without = study.frontier(row["result"]).without.get(own.name)
    if without is not None and without.model is not None:
        result = study.result(row["result"])
        inside.append(_p("kind", "Without it, ", _example(study, result, without.model), "."))
    elif without is not None:
        inside.append(_p("kind", "Without it no derivation was found."))
    if not inside:
        return None
    what = "What that leaves out" if own.basis == "truncation" else "Otherwise"
    return tag("details", tag("summary", what), tag("div", *inside, class_="else"))


def _ending(said: str, text: str) -> list[Html]:
    """A sentence that ends in an expression. A long one gets a line that can be scrolled."""
    if len(text) <= _WORD:
        return [_p(None, said, " ", mathml.expression(text), ".")]
    return [_p(None, said), tag("div", mathml.expression(text, alone=True), class_="formula")]


def _example(study: Study, result: Result, model: Model) -> Html:
    end, formula = study.broken(result.formula, model)
    where, shown = values(study.theory, formula, model)
    left, right = map(mathml.expression, sides(study, formula, model))
    said = join([mathml.equal(name, text) for name, text in shown], ", ")
    which = f" the left side of the {end[1:]} component is " if end else " the left side is "
    return join([f"{where} ", said, which, left, " and the right side ", right])


def _error(found: dict[str, Any] | None) -> list[Html]:
    if found is None or found["most"] is None:
        return []
    said = "In the ranges that the theory states, the two sides differ by at most "
    return [_p("note", said, f"{rough(Fraction(found['most']), 3)}.")]


def _words(study: Study, names: Sequence[str]) -> Html:
    said = [study.theory.assumptions[n].means or n for n in names]
    return join([tag("q", text) for text in said], ", ")


def _table(study: Study) -> Html:
    """Every assumption against every result."""
    theory = study.theory
    results = [r for r in theory.results.values() if study.frontier(r.name).ways]
    own = [a for a in theory.assumptions.values() if not a.fixed and a.instead_of is None]
    if len(results) < 2 or not own:
        return Html("")
    heads = [tag("th", _called(r), scope="col") for r in results]
    head = tag("tr", tag("th", ""), *heads)
    rows = []
    for assumption in own:
        cells = []
        for result in results:
            role = study.frontier(result.name).role(assumption.name)
            state, word = _ROLES.get(role, ("bare", role))
            if assumption.name not in study.frontier(result.name).among:
                state, word = "bare", "not used"
            mark = _mark(state) if role != "not needed" else None
            cells.append(tag("td", mark, title=word))
        name = tag("th", _called(assumption), scope="row")
        rows.append(tag("tr", name, *cells))
    return tag(
        "section",
        tag("h2", "Which result needs what"),
        tag("div", tag("table", tag("thead", head), tag("tbody", *rows)), class_="table"),
    )


def _footer() -> Html:
    return tag(
        "footer",
        _p(
            None,
            "Every result that follows has a derivation that ",
            code("ykn theory"),
            " multiplied out in exact numbers. An assumption is needed when numbers were found "
            "for which all the others hold and the result does not.",
        ),
        _p(
            None,
            "Whether an assumption is true of the world is not decided here, nor whether a "
            "result is new.",
        ),
    )
