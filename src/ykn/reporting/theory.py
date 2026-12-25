"""What the theory layer found, in words and as data (ADR-0045 to 0047).

Every function returns ``(payload, lines)``: a JSON object, and the same as lines of text for a
terminal. The words keep apart what was shown and what was not: a result *follows* when a
derivation was checked, it *fails* when there are numbers that break it, and everything else is
said to be open.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from textwrap import wrap
from typing import Any, Final

from ykn._core.errors import SchemaError
from ykn._core.text import alike
from ykn.theory.bounds import Bound, bound
from ykn.theory.conserved import conserved
from ykn.theory.document import SUFFIX, Assumption, Result, Theory
from ykn.theory.formulas import Formula
from ykn.theory.laws import MAX_GROUP, Gap, Law, laws, missing, stated
from ykn.theory.lean import HEAD, theorem
from ykn.theory.models import Model, Root, Value
from ykn.theory.needs import (
    Correction,
    Decider,
    Frontier,
    corrections,
    distance,
    frontier,
    implied,
    replaced,
    shortened,
    written,
)
from ykn.theory.polynomials import Polynomial, digits
from ykn.theory.proofs import Ground, Used
from ykn.theory.search import Answer, prove
from ykn.theory.units import groups, problems

__all__ = [
    "Study",
    "check_theory",
    "constant_quantities",
    "find_laws",
    "find_missing",
    "lean_file",
    "ordered",
    "sides",
    "values",
    "what_it_needs",
]

Report = tuple[dict[str, Any], list[str]]
_WIDTH: Final = 98

#: How an answer is said about a result, in a sentence and in front of it.
VERDICTS: Final = {
    "derived": "follows",
    "fails": "does NOT follow",
    "not derivable": "is not shown, there is no derivation",
    "unknown": "is open, the search ended first",
}
_NO_SIGN: Final = "is open, no signs were found that show it"
_IN_FRONT: Final = {
    "derived": "follows",
    "fails": "does NOT follow",
    "not derivable": "not shown",
    "unknown": "open",
}


#: The name of a formula that was asked about and is no result of the file. A name in a file has
#: no capitals.
ASKED: Final = "ASKED"


@dataclass
class Study:
    """A theory and what was worked out about it so far."""

    theory: Theory
    _frontiers: dict[str, Frontier] = field(default_factory=dict)
    _together: Frontier | None = None

    def ask(self, text: str) -> str:
        """Take a formula as a result of the theory; its name."""
        if text in self.theory.results:
            return text
        if not any(sign in text for sign in "=<>"):
            self.result(text)  # says which results there are
        asked = Result(ASKED, self.theory.read(text))
        self.theory = replace(self.theory, results={**self.theory.results, ASKED: asked})
        self._frontiers.pop(ASKED, None)
        return ASKED

    def result(self, name: str) -> Result:
        if name not in self.theory.results:
            meant = alike(name, list(self.theory.results))
            known = meant or list(self.theory.results)[:5]
            raise SchemaError(
                f"{self.theory.where}: no result is called {name!r}"
                + (f"; there is {', '.join(known)}" if known else "")
            )
        return self.theory.results[name]

    def names(self, names: Iterable[str]) -> tuple[str, ...]:
        """Names of assumptions, with a message for one that does not exist."""
        for name in names:
            if name not in self.theory.assumptions:
                meant = alike(name, list(self.theory.assumptions))
                hint = f"; there is {', '.join(meant)}" if meant else ""
                raise SchemaError(f"{self.theory.where}: no assumption is called {name!r}{hint}")
        return tuple(names)

    def decider(self, name: str) -> Decider:
        """What answers questions about a result, with the earlier results it may use."""
        result = self.result(name)
        lemmas = {}
        for n in (n for n in result.using if n in self.theory.results):
            found = self.frontier(n)
            each = zip(found.ways, found.mathematics, strict=True)
            lemmas[n] = {frozenset(way): frozenset(taken) for way, taken in each}
        return Decider(self.theory, result, lemmas)

    def among(self, name: str) -> tuple[str, ...]:
        """The assumptions that a result may rest on."""
        result = self.result(name)
        if not result.using:
            return self.theory.in_force()
        own = {n for n in result.using if n in self.theory.assumptions}
        for lemma in result.using:
            if lemma in self.theory.results:
                own |= {n for way in self.frontier(lemma).ways for n in way}
        return tuple(n for n in self.theory.assumptions if n in own)

    def frontier(self, name: str) -> Frontier:
        if name not in self._frontiers:
            self._frontiers[name] = frontier(self.decider(name), self.among(name))
        return self._frontiers[name]

    def together(self) -> Frontier:
        """Whether the assumptions in force can all hold; its ways are the contradictions."""
        if self._together is None:
            self._together = frontier(Decider(self.theory, None), self.theory.in_force())
        return self._together

    def moments(self, way: Collection[str]) -> tuple[str, ...]:
        """The assumptions of a contradiction that end it when they hold at one moment only."""
        theory, out = self.theory, []
        for own in (theory.assumptions[n] for n in way):
            if own.basis not in ("condition", "measurement") or own.formula.relation != "=":
                continue
            if own.momentary or not theory.changes(own.formula):
                continue
            once = {**theory.assumptions, own.name: replace(own, momentary=True)}
            if not Decider(replace(theory, assumptions=once), None)(frozenset(way)):
                out.append(own.name)
        return tuple(out)

    def ground(self, name: str, way: Collection[str]) -> Ground:
        """What a derivation from one way may use."""
        result = self.result(name)
        given, exact = set[str](), set[str]()
        for n in (n for n in result.using if n in self.theory.results):
            ways = [own for own in self.frontier(n).ways if set(own) <= set(way)]
            given |= {n} if ways else set()
            exact |= {n} if any(not self.theory.dropping(own) for own in ways) else set()
        fixed = {a.name for a in self.theory.assumptions.values() if a.fixed}
        return Ground(self.theory.knowing(exact), {*way, *fixed, *given}, result.formula)

    def example(self, formula: Formula, model: Model) -> str:
        """The numbers of a model, and what the two sides of a formula are for them."""
        left, right = sides(self, formula, model)
        where, shown = values(formula, model)
        said = ", ".join(f"{name} = {text}" for name, text in shown)
        return f"{where} {said} the left side is {left} and the right side {right}"

    def shortest(self, name: str, way: Collection[str]) -> tuple[Ground, Answer]:
        """The shortest derivation that is found from one way."""
        ground = self.ground(name, way)
        return ground, prove(ground.theory, ground.names, ground.goal, smallest=True)


# --- small pieces ----------------------------------------------------------------------------


def ordered(result: Result) -> bool:
    """Whether a result says which of two things is larger: that is shown by signs."""
    return result.formula.relation not in ("=", "!=")


def _verdict(result: Result, verdict: str) -> str:
    return _NO_SIGN if verdict == "unknown" and ordered(result) else VERDICTS[verdict]


def number(value: Value) -> str:
    """A value as it is, with its size when it is no plain number."""
    if isinstance(value, Root):
        low, _ = value.between(64)
        return f"{value} (about {float(low):.4g})"
    return value.ascending() if isinstance(value, Polynomial) else str(value)


def rough(value: Fraction, places: int = 4) -> str:
    """A size in a few digits, also where it is no floating-point number: 1e600 or 1e-600."""
    try:
        near = float(value)
    except OverflowError:
        near = 0.0
    if value and not near:
        return f"{Decimal(value.numerator) / Decimal(value.denominator):.{places}g}"
    return f"{near:.{places}g}"


def values(formula: Formula, model: Model) -> tuple[str, list[tuple[str, str]]]:
    """How the values of a model are introduced, and those that the formula is about."""
    own = [n for n in model.values if "(" not in n]
    asked = [n for n in own if n in formula.zero.names()] or own
    where = "at an instant with" if any("'" in n for n in model.values) else "with"
    return where, [(n, number(model.values[n])) for n in asked]


def sides(study: Study, formula: Formula, model: Model) -> tuple[str, str]:
    """What the two sides of a formula are for the values of a model."""
    out = []
    for node in (formula.left, formula.right):
        value = study.theory.reader.value(node)
        if model.kept is not None:
            expansions = {n: v for n, v in model.values.items() if isinstance(v, Polynomial)}
            above, below = (model.kept.value(p, expansions) for p in (value.top, value.bottom()))
            quotient = model.kept.over(above, below)
            out.append(str(value) if quotient is None else quotient.ascending())
            continue
        top, bottom = (_real(p, model) for p in (value.top, value.bottom()))
        ratio_ = top / bottom if bottom else Fraction(0)
        out.append(digits(ratio_) if isinstance(ratio_, Fraction) else f"{ratio_:.6g}")
    return out[0], out[1]


def _real(polynomial: Polynomial, model: Model) -> Fraction | float:
    total: Fraction | float = Fraction(0)
    for monomial, coefficient in polynomial.terms.items():
        term: Fraction | float = Fraction(coefficient)
        for quantity, power in monomial:
            value = model.values[quantity]
            if isinstance(value, Root):
                low, high = value.between(96)
                term = float(term) * float((low + high) / 2) ** power
            elif isinstance(value, Fraction):
                term = term * value**power
        total = total + term
    return total


def _model_payload(model: Model | None) -> dict[str, str] | None:
    if model is None:
        return None
    return {n: str(v) if isinstance(v, Root) else number(v) for n, v in model.values.items()}


def _fold(text: str, first: str, rest: str) -> list[str]:
    """A long line in pieces."""
    return wrap(
        text,
        _WIDTH,
        initial_indent=first,
        subsequent_indent=rest,
        break_long_words=False,
        break_on_hyphens=False,
    ) or [first.rstrip()]


def _from(theory: Theory, way: Iterable[str], mathematics: Iterable[str] = ()) -> str:
    """The assumptions of a derivation, the moment at which it holds, and what the author says is
    mathematics: nobody checked that."""
    names, taken = list(way), ", ".join(mathematics)
    always = [n for n in names if n not in theory.momentary]
    once = [n for n in names if n in theory.momentary]
    text = ", ".join(always) or ("the definitions" if taken else "the definitions alone")
    text += f", at the moment of {' and '.join(once)}" if once else ""
    return f"{text}, with {taken} taken as mathematics" if taken else text


def _split(theory: Theory, used: Used) -> tuple[list[str], list[str]]:
    """The assumptions that a derivation uses, and those of them that are mathematics."""
    own = [theory.assumptions[n] for n in used.assumptions]
    return [a.name for a in own if not a.fixed], [a.name for a in own if a.basis == "mathematics"]


def _granted(study: Study, used: Used) -> tuple[list[str], list[str]]:
    """What a derivation takes for granted besides its assumptions: signs and constants.

    What an assumption states is no such thing; what a formula means without stating it is.
    """
    own = {
        a.formula.left.text for a in study.theory.assumptions.values() if a.basis == "definition"
    }
    out = [
        c.says
        for c in used.conditions
        if c.kind in ("declared", "meaning") and not (c.kind == "declared" and c.origin in own)
    ]
    return out, [n for n in used.held if n not in own]


def _title(result: Result) -> str:
    said = result.formula.text
    return said if result.name == ASKED else f"{result.name}: {said}"


def used_payload(used: Used | None) -> dict[str, Any] | None:
    if used is None:
        return None
    return {
        "assumptions": list(used.assumptions),
        "results": list(used.results),
        "conditions": [{"says": c.says, "kind": c.kind, "from": c.origin} for c in used.conditions],
        "held_constant": list(used.held),
        "mathematics": list(used.mathematics),
    }


# --- ykn theory check ------------------------------------------------------------------------


def check_theory(study: Study) -> Report:
    """Whether the theory stands: units, a common example, and every result."""
    theory = study.theory
    wrong_units = problems(theory)
    together = study.together()
    rows, used = [], set[str]()
    lines = [f"{theory.where}: {theory.title}"]
    lines += [f"  units do not fit: {text}" for text in wrong_units]
    lines += _together_lines(study, together)
    for name, result in theory.results.items():
        found = study.frontier(name)
        used |= {n for way in found.ways for n in way}
        rows.append(
            {
                "result": name,
                "says": result.formula.text,
                "verdict": found.whole.verdict,
                "ways": [list(way) for way in found.ways],
                "mathematics": [list(taken) for taken in found.mathematics],
                "ways_complete": found.complete,
                "model": _model_payload(found.whole.model),
            }
        )
        lines.append(f"  {_IN_FRONT[found.whole.verdict]}: {name}: {result.formula.text}")
        if found.ways:
            lines += _fold(_ways_text(theory, found), "      ", "      ")
        elif found.whole.model is not None:
            text = study.example(result.formula, found.whole.model)
            lines += _fold(text, "      ", "      ")
        else:
            lines.append(f"      it {_verdict(result, found.whole.verdict)}")
            if ordered(result) and result.because is None:
                text = 'because = "..." can say what left - right is, such as a sum of squares'
                lines.append(f"      {text}")
    idle = [
        a.name
        for a in theory.assumptions.values()
        if a.name in theory.in_force() and not a.fixed and a.name not in used
    ]
    if idle and theory.results:
        lines += _fold(f"no result needs {', '.join(idle)}", "  ", "    ")
    # where they contradict each other, everything follows and nothing is to be learned from it
    known = {} if together.ways else implied(theory, theory.in_force())
    for name, way in known.items():
        text = f"{name} is no assumption, it follows from {', '.join(way) or 'the definitions'}"
        lines += _fold(text, "  ", "    ")
    fine = (
        not wrong_units and not together.ways and all(row["verdict"] == "derived" for row in rows)
    )
    payload = {
        "theory": theory.where,
        "title": theory.title,
        "holds": fine,
        "units": wrong_units,
        "together": {
            "verdict": {"fails": "possible", "derived": "contradiction"}.get(
                together.whole.verdict, "open"
            ),
            "contradictions": [list(way) for way in together.ways],
            "mathematics": [list(taken) for taken in together.mathematics],
            "gone_at_one_moment": [list(study.moments(way)) for way in together.ways],
            "model": _model_payload(together.whole.model),
        },
        "momentary": [a.name for a in theory.assumptions.values() if a.momentary],
        "results": rows,
        "idle": idle,
        "implied": {name: list(way) for name, way in known.items()},
    }
    return payload, lines


def _together_lines(study: Study, together: Frontier) -> list[str]:
    if together.ways:
        lines = ["  the assumptions CONTRADICT each other, so anything follows from them:"]
        for way, taken in zip(together.ways, together.mathematics, strict=True):
            small = ", ".join(sorted({n for m in study.theory.dropped(way) for n, _ in m}))
            where = f" where {small} goes to 0" if small else ""
            names = ", ".join((*way, *taken)) or "the definitions"
            lines.append(f"      {names} cannot all hold{where}")
            for name in study.moments(way):
                text = (
                    f"{name} is taken to hold at all times; if it holds at one moment only, "
                    "momentary = true says so and ends this contradiction"
                )
                lines += _fold(text, "      ", "        ")
        return lines
    if together.whole.free:
        said = ", ".join(together.whole.free)
        return [f"  no contradiction, as far as algebra knows {said}"]
    model = together.whole.model
    if model is None:
        return ["  open: no numbers were found for which all assumptions hold"]
    if any("'" in name for name in model.values):
        text = (
            "the assumptions can hold together at an instant: there are values of the quantities "
            "and of their rates of change that satisfy all of them"
        )
        return _fold(text, "  ", "    ")
    return ["  the assumptions can hold together: there are numbers that satisfy all of them"]


def _ways_text(theory: Theory, found: Frontier) -> str:
    each = zip(found.ways, found.mathematics, strict=True)
    ways = [_from(theory, way, taken) for way, taken in each]
    text = f"from {ways[0]}" + "".join(f"; or from {way}" for way in ways[1:])
    return text if found.complete else f"{text} (there may be other ways)"


# --- ykn theory needs ------------------------------------------------------------------------


def what_it_needs(study: Study, name: str) -> Report:
    """The part that every assumption plays for a result, and what happens without it."""
    theory, result = study.theory, study.result(name)
    found = study.frontier(name)
    lines = [_title(result)]
    payload: dict[str, Any] = {
        "theory": theory.where,
        "result": name,
        "says": result.formula.text,
        "verdict": found.whole.verdict,
        "ways": [list(way) for way in found.ways],
        "mathematics": list(dict.fromkeys(n for taken in found.mathematics for n in taken)),
        "ways_complete": found.complete,
        "model": _model_payload(found.whole.model),
        "contradictions": [list(way) for way in study.together().ways],
        "assumptions": [],
        "granted": [],
        "constant": [],
        "bound": None,
        "holds_where_zero": None,
    }
    if not found.ways:
        text = f"it {_verdict(result, found.whole.verdict)}, from {', '.join(found.among)}"
        lines += _fold(text, "  ", "    ")
        if found.whole.model is not None:
            text = study.example(result.formula, found.whole.model)
            lines += _fold(text, "  ", "  ")
        said = name if name != ASKED else f'"{result.formula.text}"'
        lines.append(f"Next: ykn theory missing {theory.where} {said}")
        return payload, lines
    if study.together().ways:
        lines.append("  careful: the assumptions contradict each other, so anything follows")
    ground, answer = study.shortest(name, found.ways[0])
    if answer.proof is None:
        answer = found.whole
    off = corrections(ground, answer.proof) if answer.proof else ()
    shown = {c.key: c for c in shortened(ground, off)}
    lines.append(f"  {_ways_text(theory, found)}")
    for own in (theory.assumptions[n] for n in found.among):
        row, more = _role(study, result, found, own, shown)
        payload["assumptions"].append(row)
        lines += more
    for own in (theory.assumptions[n] for n in payload["mathematics"]):
        text = f"taken as mathematics: {own.name}: {own.formula.text}"
        lines += _fold(text, "  ", "      ")
    if answer.used is not None:
        payload["granted"], payload["constant"] = _granted(study, answer.used)
        payload["used"] = used_payload(answer.used)
        granted = list(payload["granted"])
        granted += [f"{', '.join(held)} constant"] if (held := payload["constant"]) else []
        if granted:
            lines += _fold(f"taken for granted: {'; '.join(granted)}", "  ", "    ")
    if len(off) > 1:
        payload["holds_where_zero"] = weaker = distance(theory, shown.values())
        lines.append(
            "  it holds exactly when this is 0 (delta_NAME: left - right of an assumption):"
        )
        lines += _fold(weaker, "      ", "        ")
    lines += _bound_lines(theory, result.formula, off, payload)
    return payload, lines


def _role(
    study: Study, result: Result, found: Frontier, own: Assumption, off: Mapping[str, Correction]
) -> tuple[dict[str, Any], list[str]]:
    role = found.role(own.name)
    without = found.without.get(own.name)
    factors = {key: written(c.factor) for key, c in off.items() if key.rstrip("'") == own.name}
    row: dict[str, Any] = {
        "result": result.name,
        "assumption": own.name,
        "says": own.formula.text,
        "basis": own.basis,
        "momentary": own.momentary,
        "role": role,
        "without": None if without is None else without.verdict,
        "counterexample": None if without is None else _model_payload(without.model),
        "off": factors,
        "amount": None,
        "apart": {},
    }
    once = ", at one moment" if own.momentary else ""
    lines = [f"  {role}: {own.name} ({own.basis}{once}): {own.formula.text}"]
    if without is not None and without.model is not None:
        text = "without it: " + study.example(result.formula, without.model)
        lines += _fold(text, "      ", "      ")
    elif without is not None:
        text = f"without it the result {_verdict(result, without.verdict)}"
        if without.free:
            text += f"; {', '.join(without.free)} is known only by its identities"
        lines += _fold(text, "      ", "      ")
    amount = next(n for n in ("delta", "delta_1", "delta_2") if n not in study.theory.quantities)
    dropped = own.basis == "truncation"
    if dropped:
        amount = str(own.formula.zero)
    for key in factors:
        row["amount"], row["apart"][key] = amount, written(off[key].factor, amount)
        what = "its rate of change is" if key != own.name else "it is"
        why = "because of what it drops" if dropped else f"when {what} off by {amount}"
        text = f"{why}, left - right of the result is {row['apart'][key]}"
        lines += _fold(text, "      ", "      ")
    row["instead"] = []
    for choice in study.theory.assumptions.values():
        if choice.instead_of != own.name or role == "not needed":
            continue
        changed = (set(found.among) - {own.name}) | {choice.name}
        if not any(study.theory.momentary & set(way) for way in found.ways):
            changed -= study.theory.momentary  # the result is about all times
        answer = study.decider(result.name)(changed)
        becomes = None
        if not answer and result.formula.relation == "=":
            becomes = _becomes(study, result, off, choice, changed)
        row["instead"].append(
            {"assumption": choice.name, "verdict": answer.verdict, "becomes": becomes}
        )
        text = f"with {choice.name} instead: {choice.formula.text}: the result "
        lines += _fold(text + _verdict(result, answer.verdict), "      ", "      ")
        lines += _fold(f"it becomes {becomes}", "        ", "        ") if becomes else []
    return row, lines


def _becomes(
    study: Study,
    result: Result,
    off: Mapping[str, Correction],
    choice: Assumption,
    changed: Collection[str],
) -> str | None:
    """The result with the correction that another choice adds, if it can be derived."""
    text = replaced(study.theory, result.formula, off.values(), choice)
    if text is None:
        return None
    return text if prove(study.theory, _fixed(study, changed), study.theory.read(text)) else None


def _fixed(study: Study, among: Collection[str]) -> set[str]:
    return {*among, *(a.name for a in study.theory.assumptions.values() if a.fixed)}


def _bound_lines(
    theory: Theory, goal: Formula, off: Sequence[Correction], payload: dict[str, Any]
) -> list[str]:
    stated = [a for a in theory.assumptions.values() if a.off_by is not None]
    if not off or not (stated or theory.dropping([c.key for c in off])):
        return []
    found = bound(theory, goal, off)
    payload["bound"] = _bound_payload(found)
    if found.most is None:
        text = f"how wrong it can be is open; not stated: {'; '.join(found.lacking)}"
        lines = _fold(text, "  ", "    ")
    else:
        lines = [f"  in the stated ranges the two sides differ by at most {rough(found.most)}"]
    for share in found.shares:
        if not share.most:
            continue
        part = f" ({float(share.most / found.most):.0%})" if found.most else ""
        size = f"{share.key} can be off by {rough(share.off_by)}"
        lines.append(f"      up to {rough(share.most)}{part} because {size}")
    return lines


def _bound_payload(found: Bound) -> dict[str, Any]:
    return {
        "most": None if found.most is None else digits(found.most),
        "not_stated": list(found.lacking),
        "shares": [
            {"assumption": s.key, "off_by": digits(s.off_by), "most": digits(s.most)}
            for s in found.shares
        ],
    }


# --- ykn theory laws, missing, constant --------------------------------------------------------


def _chosen(study: Study, without: Collection[str], with_: Collection[str]) -> set[str]:
    """The assumptions in force after some were taken out and other choices were made."""
    theory = study.theory
    names = set(theory.in_force()) - set(study.names(without))
    for own in (theory.assumptions[n] for n in without):
        if own.fixed:
            raise SchemaError(f"{theory.where}: {own.name} always holds: its basis is {own.basis}")
    for name in study.names(with_):
        names |= {name}
        names -= {theory.assumptions[name].instead_of or ""}
    return names


def short(quantity: str) -> str:
    """The name of a quantity without its rates of change."""
    return quantity.rstrip("'")


def _asked(study: Study, among: Sequence[str]) -> tuple[str, ...]:
    theory = study.theory
    for quantity in among:
        if short(quantity) not in theory.quantities:
            meant = alike(short(quantity), list(theory.quantities))
            hint = f"; there is {', '.join(meant)}" if meant else ""
            raise SchemaError(f"{theory.where}: no quantity is called {quantity!r}{hint}")
    if among:
        return tuple(among)
    chosen = tuple(q.name for q in theory.quantities.values() if q.measured)
    if chosen:
        return chosen
    raise SchemaError(
        f"{theory.where}: say between which quantities to look, such as --among a,b,c, or mark "
        "quantities in the file with measured = true"
    )


def find_laws(
    study: Study,
    among: Sequence[str] = (),
    without: Collection[str] = (),
    with_: Collection[str] = (),
    most: int = 40,
) -> Report:
    """Every law between the smallest tied groups of some quantities."""
    theory = study.theory
    asked, names = _asked(study, among), _chosen(study, without, with_)
    formulas = {a.name: a.formula for a in theory.assumptions.values()}
    formulas |= {r.name: r.formula for r in theory.results.values()}
    stated = {
        formula.zero.primitive()[1]: f"stated as {name}"
        for name, formula in formulas.items()
        if formula.relation == "="
    }
    rows: list[dict[str, Any]] = []
    lines: list[str] = []
    more = False
    open_: list[Law] = []
    for law in laws(theory, names, asked):
        if len(rows) == most:
            more = True
            break
        if law.answer is None or law.answer.used is None:
            open_.append(law)
            continue
        used, taken = _split(theory, law.answer.used)
        known = stated.get(theory.read(law.text).zero.primitive()[1])
        rows.append(
            {
                "says": law.text,
                "quantities": list(law.quantities),
                "uses": used,
                "mathematics": taken,
                "stated_as": known.removeprefix("stated as ") if known else None,
            }
        )
        lines.append(f"  {law.text}")
        lines.append(
            f"      {known or 'not stated in this file'}; from {_from(theory, used, taken)}"
        )
    changed = _changed_text(without, with_)
    count = len([row for row in rows if row["stated_as"] is None])
    lines.insert(
        0,
        f"{theory.where}: {len(rows)} law(s) between {', '.join(asked)}{changed}, "
        f"{count} of them not stated in this file",
    )
    for law in open_:
        said = f"{', '.join(law.quantities)} are tied too, but {law.problem}"
        lines += _fold(f"{said}: {law.text}" if law.text else said, "  open: ", "      ")
    if more:
        lines.append(f"  there are more; --most {most} was reached")
    if len(asked) > MAX_GROUP:
        lines.append(f"  laws between more than {MAX_GROUP} quantities are not looked for")
    if left := sorted(theory.dropping(names)):
        lines.append(f"  the laws are exact: {', '.join(left)} is not used")
    lines.append("  each has a checked derivation; whether it is known in the literature is open")
    new = next((row["says"] for row in rows if row["stated_as"] is None), None)
    keep = f'Next: ykn theory needs {theory.where} "{new}"'
    products, no_unit = groups(theory, [q for q in asked if q in theory.quantities])
    if products and not no_unit:
        lines += _fold(f"products without a unit: {', '.join(products)}", "  ", "      ")
    lines += [keep] if new else []
    payload = {
        "theory": theory.where,
        "among": list(asked),
        "without": sorted(without),
        "with": sorted(with_),
        "laws": rows,
        "open": [
            {"quantities": list(law.quantities), "says": law.text or None, "why": law.problem}
            for law in open_
        ],
        "more": more,
        "products_without_unit": list(products),
        "literature": "not searched",
    }
    return payload, lines


def _changed_text(without: Collection[str], with_: Collection[str]) -> str:
    parts = [f"without {n}" for n in without] + [f"with {n}" for n in with_]
    return f" {' and '.join(parts)}" if parts else ""


def _gap_text(theory: Theory, gap: Gap) -> str:
    if gap.kind != "known":
        return gap.says
    first = theory.assumptions[gap.says].instead_of
    how = f"in the place of {first}" if first else "which was left out"
    return f"the assumption {gap.says} of this file, {how}"


def find_missing(study: Study, name: str, without: Collection[str] = (), most: int = 8) -> Report:
    """What would make a result follow that does not."""
    theory, result = study.theory, study.result(name)
    names = _chosen(study, without, ()) & set(study.among(name))
    given = _fixed(study, names)
    answer = study.decider(name)(names)
    changed = _changed_text(without, ())
    lines = [_title(result)]
    gaps: tuple[Gap, ...] = ()
    if answer:
        lines.append(f"  nothing is missing: it follows{changed}")
    elif prove(
        theory.plus(ASKED, result.formula.text, once=bool(given & theory.momentary)),
        {*given, ASKED},
        None,
    ):
        lines.append(f"  it {_verdict(result, answer.verdict)}{changed}")
        lines.append("  it contradicts the assumptions, so adding one to them does not help")
        gaps = stated(theory, given, result.formula)
        if gaps:
            lines.append("  it would follow with")
    else:
        lines.append(f"  it {_verdict(result, answer.verdict)}{changed}")
        gaps = missing(theory, given, result.formula, most)
        if gaps:
            lines.append("  it would follow with any one of these:")
        else:
            lines.append(
                "  no single equation between a few quantities was found that closes the gap"
            )
    lines += [f"      {_gap_text(theory, gap)}" for gap in gaps]
    if gaps:
        lines.append("  each closes the gap; which one is true of nature is not decided here")
    payload = {
        "theory": theory.where,
        "result": name,
        "verdict": answer.verdict,
        "without": sorted(without),
        "gaps": [{"kind": g.kind, "says": g.says} for g in gaps],
    }
    return payload, lines


def _functions(theory: Theory) -> list[str]:
    """Functions of changing quantities in the formulas, for which no quantity stands."""
    changing = {q.name for q in theory.quantities.values() if q.varies or q.time}
    formulas = [a.formula for a in theory.assumptions.values() if a.basis != "definition"]
    formulas += [r.formula for r in theory.results.values()]
    waiting = [side for f in formulas for side in (f.left, f.right)]
    out: dict[str, None] = {}
    while waiting:
        node = waiting.pop(0)
        waiting[:0] = node.parts  # in the order in which they are read
        if node.kind == "call" and node.names() & changing:
            value = theory.reader.value(node)
            met = value.top.names() | value.bottom().names()
            out |= dict.fromkeys(sorted(met & theory.reader.calls.keys()))
    return list(out)


def constant_quantities(
    study: Study,
    of: Sequence[str] = (),
    degree: int = 2,
    without: Collection[str] = (),
    with_: Collection[str] = (),
) -> Report:
    """What stays constant among sums of products."""
    theory, chosen = study.theory, _chosen(study, without, with_)
    left_out = chosen & theory.momentary
    found = conserved(theory, _fixed(study, chosen), of, degree)
    lines = [
        f"{theory.where}: products of {', '.join(found.blocks)} up to degree {degree}"
        + _changed_text(without, with_)
    ]
    rows = []
    for own in found.quantities:
        assert own.answer.used is not None
        used, taken = _split(theory, own.answer.used)
        held = list(own.answer.used.held)
        rows.append({"says": own.text, "uses": used, "mathematics": taken, "held": held})
        lines += _fold(own.text, "  stays constant: ", "      ")
        lines.append(f"      from {_from(theory, used, taken)}")
    if found.complete:
        lines.append(
            "  nothing else of this form does, except what is made from these"
            if rows
            else "  nothing of this form stays constant"
        )
    for doubt in found.doubts:
        lines += _fold(f"there may be {'more' if rows else 'some'}: {doubt}", "  ", "      ")
    if not_tried := [] if of else _functions(theory):
        text = f"functions are tried only when --of names them: {', '.join(not_tried)}"
        lines += _fold(text, "  ", "      ")
    if once := [n for n in study.theory.assumptions if n in left_out]:
        lines += _fold(f"not used, holds at one moment only: {', '.join(once)}", "  ", "      ")
    payload = {
        "theory": theory.where,
        "blocks": list(found.blocks),
        "degree": degree,
        "constant": rows,
        "complete": found.complete,
        "doubts": list(found.doubts),
        "not_tried": not_tried,
        "without": sorted(without),
        "with": sorted(with_),
    }
    return payload, lines


# --- ykn theory lean ---------------------------------------------------------------------------


def lean_file(studies: Sequence[Study]) -> tuple[str, dict[str, Any]]:
    """One Lean file with a theorem for every result that has a derivation of the right kind."""
    pieces, names = [HEAD], list[str]()
    left_out: dict[str, str] = {}
    for study in studies:
        theory = study.theory
        own = theory.where.rpartition("/")[2].removesuffix(SUFFIX)
        space = re.sub(r"\W", "_", own)
        body = []
        for name, result in theory.results.items():
            title = f"{space}.{name}"
            found = study.frontier(name)
            if not found.ways:
                left_out[title] = "it has no derivation"
                continue
            ground, answer = study.shortest(name, found.ways[0])
            text = answer.proof and theorem(ground, answer.proof, name, result.means)
            if not text:
                left_out[title] = "only equations are written as theorems"
                continue
            names.append(title)
            body.append(text)
        if body:
            pieces.append(f"/-! ## {theory.title} -/\n\nnamespace {space}\n")
            pieces += [*body, f"end {space}\n"]
    pieces.append("end Theories\n")
    return "\n".join(pieces), {"theorems": names, "left_out": left_out}
