"""A theory and what was worked out about it so far: what each result rests on.

The answers are kept, so that whoever asks about the same theory again (a command, the page, the
chain from assumptions to code) does not search twice.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from itertools import takewhile
from typing import Final

from ykn._core.errors import SchemaError
from ykn._core.text import alike
from ykn.theory.circular import OfPi
from ykn.theory.document import Result, Theory
from ykn.theory.formulas import Formula
from ykn.theory.models import Model, Root, Value, plain_value
from ykn.theory.needs import Decider, Frontier, frontier
from ykn.theory.polynomials import Polynomial, digits
from ykn.theory.proofs import Ground, Used
from ykn.theory.search import LIMIT, Answer, joined, prove

__all__ = ["ASKED", "Study", "number", "rough", "sides", "values"]


#: The name of a formula that was asked about and is no result of the file. A name in a file has
#: no capitals.
ASKED: Final = "ASKED"
#: The work of a search that may use the results before the one that is asked about.
_WITH_OTHERS: Final = LIMIT // 16
#: A quantity or a rate of change in the text of a function such as ``sqrt(L/g)``.
_WORD: Final = re.compile(r"[A-Za-z_][\w.]*'*")


@dataclass
class Study:
    """A theory and what was worked out about it so far."""

    theory: Theory
    #: A quick way to see that something does not follow (:attr:`Decider.refuted`). Whoever wants
    #: to show the numbers for which it fails does without.
    refuted: Callable[[Theory, frozenset[str], Result], bool] | None = None
    #: The earlier results on which a result was found to rest, where its file does not say so.
    through: dict[str, tuple[str, ...]] = field(default_factory=dict)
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

    def decider(self, name: str, limit: int = LIMIT) -> Decider:
        """What answers questions about a result, with the earlier results it may use."""
        result = self.result(name)
        lemmas = {}
        for n in (n for n in result.using if n in self.theory.results):
            found = self.frontier(n)
            each = zip(found.ways, found.mathematics, strict=True)
            lemmas[n] = {frozenset(way): frozenset(taken) for way, taken in each}
        return Decider(self.theory, result, lemmas, limit, self.refuted)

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

    def also(self, theory: Theory) -> Study:
        """What is known here, for a theory that has more in it than this one."""
        own = {name: self.theory.results[name] for name in self.through if name in theory.results}
        theory = replace(theory, results={**theory.results, **own}) if own else theory
        return Study(theory, self.refuted, dict(self.through), dict(self._frontiers))

    def frontier(self, name: str) -> Frontier:
        if name not in self._frontiers:
            found = frontier(self.decider(name), self.among(name))
            if not found.ways and found.whole.verdict == "unknown":
                found = self._through_others(name) or found
            self._frontiers[name] = found
        return self._frontiers[name]

    def _through_others(self, name: str) -> Frontier | None:
        """The ways to a result by way of the results before it, as a paper builds on what it has.

        Only where the search came to no end without them: what certainly has no derivation from
        the assumptions has none from what follows from them either.
        """
        theory, result = self.theory, self.result(name)
        if any(n in theory.results for n in result.using) or "." in name:
            return None  # its author said what it uses; the chain to code asks in its own order
        before = takewhile(lambda n: n != name, theory.results)
        lemmas = tuple(n for n in before if self.frontier(n).ways)
        base, theory = result.using or self.theory.in_force(), self.theory
        while lemmas:
            asked = replace(result, using=(*base, *lemmas))
            self.theory = replace(theory, results={**theory.results, name: asked})
            found = frontier(self.decider(name, _WITH_OTHERS), self.among(name))
            used = found.whole.used
            if not found.ways or used is None:
                break
            needed = tuple(n for n in lemmas if n in used.results)
            if needed in (lemmas, ()):
                self.through[name] = lemmas
                return found
            lemmas = needed
        self.theory = theory
        return None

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

    def ground(self, name: str, way: Collection[str], goal: Formula | None = None) -> Ground:
        """What a derivation from one way may use; ``goal`` is one component of the result."""
        result = self.result(name)
        given, exact = set[str](), set[str]()
        for n in (n for n in result.using if n in self.theory.results):
            ways = [own for own in self.frontier(n).ways if set(own) <= set(way)]
            given |= {n} if ways else set()
            exact |= {n} if any(not self.theory.dropping(own) for own in ways) else set()
        fixed = {a.name for a in self.theory.assumptions.values() if a.fixed}
        return Ground(self.theory.knowing(exact), {*way, *fixed, *given}, goal or result.formula)

    def example(self, formula: Formula, model: Model) -> str:
        """The numbers of a model, and what the two sides of a formula are for them.

        For vectors that is the first component in which the two sides differ.
        """
        end, formula = self.broken(formula, model)
        which = f" of the {end[1:]} component" if end else ""
        left, right = sides(self, formula, model)
        where, shown = values(self.theory, formula, model)
        said = ", ".join(f"{name} = {text}" for name, text in shown)
        return f"{where} {said} the left side{which} is {left} and the right side {right}"

    def broken(self, formula: Formula, model: Model) -> tuple[str, Formula]:
        """The formula that a model breaks: of one about vectors the first such component."""
        known = [(e, own) for e, own in formula.each if own.about() <= model.values.keys()]
        found = [(e, own) for e, own in known if len(set(sides(self, own, model))) > 1]
        return (found or known or list(formula.each))[0]

    def shortest(self, name: str, way: Collection[str]) -> tuple[Ground, Answer]:
        """The shortest derivation that is found from one way, of a result that is one equation."""
        ((_, ground, answer),) = self.derivations(name, way)
        return ground, answer

    def together_used(self, name: str, way: Collection[str]) -> Used | None:
        """What the derivations of all components of a result use."""
        found = self.derivations(name, way)
        if not all(answer for _, _, answer in found):
            return None
        return joined(self.theory, [(end, answer) for end, _, answer in found]).used

    def derivations(self, name: str, way: Collection[str]) -> list[tuple[str, Ground, Answer]]:
        """The shortest derivation that is found from one way, for each component of a result."""
        out = []
        for end, own in self.result(name).formula.each:
            ground = self.ground(name, way, own)
            answer = prove(ground.theory, ground.names, own, smallest=True)
            out.append((end, ground, answer))
        return out


# --- numbers ---------------------------------------------------------------------------------


def number(value: Value) -> str:
    """A value as it is, with its size when it is no plain number."""
    if isinstance(value, Root | OfPi):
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


def values(theory: Theory, formula: Formula, model: Model) -> tuple[str, list[tuple[str, str]]]:
    """How the values of a model are introduced, and those that the formula is about."""
    own = [n for n in model.values if "(" not in n and n != "pi"]
    about = {word for n in formula.zero.names() for word in _WORD.findall(n)}  # those in a root too
    asked = [n for n in own if n in about] or own
    where = "at an instant with" if any("'" in n for n in model.values) else "with"
    if any(theory.reader.parted(n)[0] in theory.reader.fields for n in own):
        where = "at a point with"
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
        top, bottom = (plain_value(p, model.values) for p in (value.top, value.bottom()))
        if top is not None and bottom is not None:
            size = top / bottom if bottom else Fraction(0)
            out.append(digits(size) if isinstance(size, Fraction) else number(size))
            continue
        near, under = _real(value.top, model), _real(value.bottom(), model)
        out.append(f"{near / under if under else 0.0:.6g}")
    return out[0], out[1]


def _real(polynomial: Polynomial, model: Model) -> float:
    """About the value of a polynomial, where roots are left."""
    total = 0.0
    for monomial, coefficient in polynomial.terms.items():
        term = float(coefficient)
        for quantity, power in monomial:
            value = model.values[quantity]
            assert not isinstance(value, Polynomial)
            low, high = (value, value) if isinstance(value, Fraction) else value.between(96)
            term *= float((low + high) / 2) ** power
        total += term
    return total
