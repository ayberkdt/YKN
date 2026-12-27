"""What a result needs: which assumptions, in which combinations, and what happens without them.

A proof says what it uses. That is less than what the result needs: another proof may do without
one of the assumptions. :func:`frontier` finds the smallest sets of assumptions that give the
result (its *ways*) and from them the part each assumption plays:

``needed``      it is in every way. Without it the result fails, and a model shows how;
``one way``     some ways use it and others do not;
``not needed``  no way uses it: the result holds more widely than it was stated.

The smallest sets are found as in the diagnosis of faults (R. Reiter, "A theory of diagnosis from
first principles", Artificial Intelligence 32, 1987): take something out of every way found so
far and ask whether the result still follows. When every question got an answer the list of ways
is complete.

:func:`corrections` reads something else out of a proof. The identity behind it is true whatever
the values are, so when the assumptions are off, the result is off by a known amount: the sum of
what each assumption is off by, times a factor that the proof contains. Then the result holds
*exactly when* that sum is 0 (:func:`distance`). That is one equation in the place of several, and
a weaker one: energy is kept not only without other forces, but with every force that stands at a
right angle to the velocity.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Final

from ykn._core.errors import SchemaError
from ykn.theory.document import Assumption, Result, Theory
from ykn.theory.factors import factored
from ykn.theory.formulas import Formula, FormulaError, Ratio, factors_of, ratio
from ykn.theory.polynomials import Polynomial
from ykn.theory.polynomials import name as as_quantity
from ykn.theory.proofs import MAX_RATE, Ground, Key, Proof
from ykn.theory.search import LIMIT, Answer, derive, derive_result

__all__ = [
    "MAX_WAYS",
    "Correction",
    "Decider",
    "Frontier",
    "corrections",
    "distance",
    "frontier",
    "implied",
    "replaced",
    "shortened",
    "written",
]

#: Most smallest sets that are listed.
MAX_WAYS: Final = 24
_MAX_QUESTIONS: Final = 400


@dataclass
class Decider:
    """Answers whether a result follows from sets of assumptions, and remembers the answers.

    Without a result it answers whether the assumptions contradict each other, so the smallest
    sets that "give" it are the smallest contradictions.
    """

    theory: Theory
    result: Result | None
    #: Earlier results that may be used, each with the smallest sets of assumptions that give it,
    #: and with the theorems of the author that each of these ways takes for true.
    lemmas: Mapping[str, Mapping[frozenset[str], frozenset[str]]] = field(default_factory=dict)
    limit: int = LIMIT
    #: Says quickly and for certain that a result does not follow from some assumptions, or
    #: nothing. Whoever gives it wants to know the ways and not why there are no others.
    refuted: Callable[[Theory, frozenset[str], Result], bool] | None = None
    answers: dict[frozenset[str], Answer] = field(default_factory=dict)

    def __call__(self, names: Collection[str]) -> Answer:
        """The answer for these assumptions, with every definition and every lemma they give."""
        asked = frozenset(names)
        if asked not in self.answers:
            always = {a.name for a in self.theory.assumptions.values() if a.fixed}
            given = {n: ways for n in self.lemmas if (ways := self._at_hand(n, asked))}
            exact = {n for n, ways in given.items() if not self.theory.dropping(ways[0])}
            theory, every = self.theory.knowing(exact), asked | always | given.keys()
            if self.result is None:
                answer = derive(theory, every, None, self.limit)
            elif self.refuted is not None and self.refuted(theory, asked | always, self.result):
                answer = Answer("not derivable")
            else:
                look = self.refuted is None
                answer = derive_result(theory, every, self.result, self.limit, examples=look)
            self.answers[asked] = answer
        return self.answers[asked]

    def _at_hand(self, lemma: str, asked: frozenset[str]) -> list[frozenset[str]]:
        """The ways to a lemma among these assumptions; only the exact ones when there are any."""
        ways = [way for way in self.lemmas[lemma] if way <= asked]
        return [way for way in ways if not self.theory.dropping(way)] or ways

    def uses(self, names: Collection[str]) -> tuple[frozenset[str], frozenset[str]]:
        """The assumptions behind the derivation from these, those of its lemmas included, and
        the theorems of the author that it takes for true."""
        asked, theory = frozenset(names), self.theory
        used = self(asked).used
        assert used is not None
        own = {n for n in used.assumptions if not theory.assumptions[n].fixed}
        taken = {n for n in used.assumptions if theory.assumptions[n].basis == "mathematics"}
        for lemma in used.results:
            ways = self._at_hand(lemma, asked)
            way = min(ways, key=lambda way: (len(way - own), sorted(way)))
            own |= way
            taken |= self.lemmas[lemma][way]
        return frozenset(own), frozenset(taken)


@dataclass(frozen=True, slots=True)
class Frontier:
    """The part that every assumption plays for a goal."""

    #: The assumptions that were on the table, without definitions and mathematics.
    among: tuple[str, ...]
    #: The answer with all of them.
    whole: Answer
    #: The smallest sets of assumptions that give the goal, the smallest first.
    ways: tuple[tuple[str, ...], ...]
    #: Whether there is certainly no other way.
    complete: bool
    #: The answer without one assumption, for each that every way needs.
    without: Mapping[str, Answer]
    #: For each way: the assumptions of the kind ``mathematics`` that its derivation uses. They
    #: always hold, so they are no part of a way, but nobody checked them.
    mathematics: tuple[tuple[str, ...], ...] = ()

    def role(self, name: str) -> str:
        count = sum(name in way for way in self.ways)
        if not self.ways:
            return "unknown"
        if count == len(self.ways):
            return "needed"
        return "one way" if count else "not needed"


def frontier(decide: Decider, among: Iterable[str]) -> Frontier:
    """Find the ways to a goal among some assumptions.

    A result that holds at all times does not need what holds at one moment. So such an assumption
    is looked at only when there is no way without it, or when the question is whether all of them
    can hold together.
    """
    names = [n for n in among if not decide.theory.assumptions[n].fixed]
    always = [n for n in names if n not in decide.theory.momentary]
    if decide.result is None or always == names:
        return _ways(decide, names)
    found = _ways(decide, always)
    if found.ways:
        return replace(found, among=tuple(names))
    once = _ways(decide, names)
    return replace(once, complete=once.complete and found.complete)


def _ways(decide: Decider, names: Sequence[str]) -> Frontier:
    every = frozenset(names)
    whole = decide(every)
    ways: dict[frozenset[str], frozenset[str]] = {}
    complete = whole.verdict != "unknown"
    waiting, seen = [frozenset[str]()], set[frozenset[str]]()
    broken: list[frozenset[str]] = []
    while waiting and complete:
        removed = waiting.pop(0)
        if removed in seen or any(b <= removed for b in broken):
            continue
        seen.add(removed)
        way = next((w for w in ways if not w & removed), None)
        if way is None:
            if len(ways) == MAX_WAYS or len(decide.answers) > _MAX_QUESTIONS:
                complete = False
                break
            answer = decide(every - removed)
            if not answer:
                complete = complete and answer.verdict != "unknown"
                broken.append(removed)
                continue
            way, taken, sure = _shrunk(decide, every - removed)
            complete = complete and sure
            ways.setdefault(way, taken)
        waiting += [removed | {n} for n in names if n in way]
    if not ways and whole:
        way, taken, _ = _shrunk(decide, every)
        ways[way] = taken
    order = sorted(
        ways, key=lambda w: (len(w), [names.index(n) for n in sorted(w, key=names.index)])
    )
    always = frozenset.intersection(*order) if order else frozenset()
    return Frontier(
        tuple(names),
        whole,
        tuple(tuple(n for n in names if n in way) for way in order),
        complete,
        {n: decide(every - {n}) for n in names if n in always},
        tuple(tuple(n for n in decide.theory.assumptions if n in ways[way]) for way in order),
    )


def _shrunk(decide: Decider, names: frozenset[str]) -> tuple[frozenset[str], frozenset[str], bool]:
    """A smallest set inside the assumptions of the derivation from ``names``, the theorems of the
    author that go with it, and whether it is certain that there is no smaller one."""
    (way, taken), sure = decide.uses(names), True
    for name in sorted(way):
        if name not in way:
            continue
        less = decide(way - {name})
        if less:
            way, taken = decide.uses(way - {name})
        else:
            sure = sure and less.verdict != "unknown"
    return way, taken, sure


def implied(theory: Theory, among: Iterable[str]) -> dict[str, tuple[str, ...]]:
    """The assumptions that follow from the others, each with a set of them that gives it, the
    theorems of the author among them.

    Such an assumption is a result: nobody has to believe it who believes the others. Nothing is
    dropped here, so an assumption that is implied is implied exactly. What it says without
    saying it has to follow too: ``x = y/c`` is more than ``x*c = y``, because ``c`` is not 0. And
    what holds at all times does not follow from what holds at one moment. This is a remark about
    a theory and not a question that somebody asked, so the search for it is short.
    """
    names = [n for n in among if not theory.assumptions[n].fixed]
    names = [n for n in names if n not in theory.dropping(names)]
    out = {}
    for name in names:
        own, way = theory.assumptions[name].formula, set[str]()
        for part in (own, *_unsaid(theory, own)):
            decide = Decider(theory, Result(name, part), limit=LIMIT // 8)
            others = frozenset(names) - {name}
            others -= frozenset() if name in theory.momentary else theory.momentary
            if not decide(others):
                break
            way |= frozenset().union(*_shrunk(decide, others)[:2])
        else:
            out[name] = tuple(n for n in theory.assumptions if n in way)
    return out


def _unsaid(theory: Theory, formula: Formula) -> list[Formula]:
    """What has to hold for a formula to have a meaning, as formulas."""
    signs = {"nonnegative": ">=", "positive": ">"}
    texts = [f"{by} != 0" for by in formula.divides_by]
    texts += [f"{inner} {signs[sign]} 0" for inner, sign in formula.inside]
    return [theory.read(text) for text in texts]


# --- what a wrong assumption does to the result --------------------------------------------


@dataclass(frozen=True, slots=True)
class Correction:
    """``left - right`` of the result changes by ``factor`` times what the premise is off by."""

    #: The assumption or earlier result; with ``'`` when its rate of change is off, and with the
    #: other marks of a :class:`~ykn.theory.proofs.Key`.
    key: str
    factor: Ratio
    #: The assumption or result alone.
    origin: str


def corrections(ground: Ground, proof: Proof) -> tuple[Correction, ...]:
    """How far the two sides of the goal are apart when the premises of its proof are off.

    With ``d(p)`` for the left side of a premise minus its right side, the left side of the result
    minus its right side is exactly the sum of ``factor * d(p)``. Nothing is neglected: the
    formula also holds when several premises are off at once, with the factors at the values that
    the quantities then have. Definitions cannot be off, so they are left out and used to write
    the factors shorter. It is empty for a proof that has no such reading (an inequality, or a
    proof about a power of the goal).
    """
    goal = ground.goal
    if goal is None or goal.relation != "=" or proof.power != 1:
        return ()
    names = _short_names(ground)
    below: dict[Polynomial, int] = {}
    scale = Fraction(1)
    for factor, power in (*proof.factor, *goal.difference.below):
        size, parts = factors_of(factor.with_(names))
        scale *= size**power
        for part, times in parts.items():
            below[part] = below.get(part, 0) + times * power
    out = []
    for key, multiplier in proof.multipliers:
        formula = ground.formulas.get(entry := Key.of(key).entry)
        if formula is None:
            continue  # it is mathematics
        origin = str(ground.premises[entry].origin)
        own = ground.theory.assumptions.get(origin)
        if own is not None and own.fixed:
            continue
        top = multiplier * (1 / scale)
        if key == entry:
            top = top * formula.difference.bottom()
        out.append(Correction(key, ratio(top.with_(names), below), origin))
    return tuple(out)


def shortened(ground: Ground, off: Iterable[Correction]) -> tuple[Correction, ...]:
    """The same corrections with what a definition says in the place of its name, where that is
    shorter to read.

    With ``P = n - k``, ``P^3 - 3*P^2*n + 4*P*n^2 - 2*n^3`` is ``-k*(k^2 + n^2)``.
    """
    theory = ground.theory
    meant = [
        (own.formula.left.text, own.formula.text.partition("=")[2])
        for own in theory.assumptions.values()
        if own.basis == "definition" and own.name in ground.names and not own.formula.parts
    ]
    out = []
    for own in off:
        value, text = own.factor, written(own.factor)
        for quantity, meaning in meant * 2:  # one definition can make room for another
            other = re.sub(rf"\b{quantity}\b(?!['(])", f"({meaning})", text)
            if other == text:
                continue
            try:
                new = theory.expression(other)
            except SchemaError:  # it is too long to be read, so it is not shorter
                continue
            if len(written(new)) < len(text):
                value, text = new, written(new)
        out.append(replace(own, factor=value))
    return tuple(out)


def distance(theory: Theory, off: Iterable[Correction]) -> str:
    """``left - right`` of the goal, with ``delta_NAME`` for what each premise is off by.

    A premise that drops a power is off by what it drops.
    """
    out = ""
    for own in off:
        amount = off_by(own.key)
        if own.origin in theory.dropping([own.origin]):
            amount = str(theory.assumptions[own.origin].formula.zero)
        term = written(own.factor, amount)
        minus = term.startswith("-")
        out += (" - " if minus else " + ") + term[minus:] if out else term
    return out


def off_by(key: str) -> str:
    """What a premise is off by: ``delta_gravity'``, or ``d(delta_ampere.x, y)``."""
    own = Key.of(key)
    amount = f"delta_{own.entry}"
    if own.along:
        amount = f"d({amount}, {', '.join(own.along)})"
    return amount + "'" * own.times


def replaced(
    theory: Theory, goal: Formula, off: Iterable[Correction], choice: Assumption
) -> str | None:
    """The law that takes the place of a goal when another choice is made for an assumption.

    When both choices give the same left side a value, the first one is off by the difference of
    the two values, and its corrections say what that adds to the goal: for the changes of an
    assumption the change of the difference. ``None`` when the left sides differ. Of a goal about
    vectors one component is asked for.
    """
    assert choice.instead_of is not None
    before = theory.assumptions[choice.instead_of]
    old, new = dict(before.formula.each), dict(choice.formula.each)
    if old.keys() != new.keys():
        return None
    if any(old[end].left != new[end].left for end in old):
        return None
    terms = []
    for own in (c for c in off if c.origin == before.name):
        key = Key.of(own.key)
        end = key.entry[len(before.name) :]
        text = " - ".join(f"({theory.reader.value(a[end].right)})" for a in (new, old))
        for axis in key.along:
            text = f"d({text}, {axis})"
        terms.append(f"({own.factor})*({text})" + "'" * key.times)
    if not terms:
        return None
    try:
        change = theory.reader.expression(" + ".join(terms))
    except FormulaError:  # it asks for more changes than can be written
        return None
    left, right = goal.written()
    if not change.top:
        return f"{left} = {right}"
    more = written(change)
    if goal.right.kind == "number" and not Fraction(goal.right.text):
        return f"{left} = {more}"
    return f"{left} = {right} - {more[1:]}" if more[0] == "-" else f"{left} = {right} + {more}"


def written(value: Ratio, amount: str = "") -> str:
    """A value as people write it, with products where there are any; times an amount."""
    top = factored(value.top)
    if amount:
        top = f"({top})" if sum_outside(top) else top
        front = {"1": "", "-1": "-"}.get(top, f"{top}*")
        top = f"{front}{amount}"
    if not value.below:
        return top
    under = [
        (f"({f})" if len(f.terms) > 1 else str(f)) + (f"^{p}" if p > 1 else "")
        for f, p in value.below
    ]
    below = under[0] if len(under) == 1 else f"({'*'.join(under)})"
    return f"({top})/{below}" if sum_outside(top) else f"{top}/{below}"


def sum_outside(text: str) -> bool:
    """Whether a sum stands outside all brackets."""
    depth = 0
    for i, letter in enumerate(text):
        depth += (letter == "(") - (letter == ")")
        if depth == 0 and text[i : i + 3] in (" + ", " - "):
            return True
    return False


def _short_names(ground: Ground) -> dict[str, Polynomial]:
    """What a definition calls a function or a rate: ``r`` for ``sqrt(x^2 + y^2)``, ``v`` for
    ``x'``."""
    out: dict[str, Polynomial] = {}
    calls = ground.theory.reader.calls.keys()
    for own in ground.theory.assumptions.values():
        if own.basis != "definition" or own.name not in ground.names:
            continue
        for _, formula in own.formula.each:
            zero = formula.zero
            for call in sorted(zero.names() & calls):
                size = zero.derivative(call).constant()
                if size:
                    rest = Polynomial({m: c for m, c in zero.terms.items() if m != ((call, 1),)})
                    out[call] = rest * (-1 / Fraction(size))
            new, rate = formula.left, formula.right
            if rate.kind == "rate" and rate.parts[0].kind == "name" and new.kind == "name":
                written_as = rate.parts[0].text + "'" * rate.power
                for times in range(MAX_RATE + 1):
                    out[written_as + "'" * times] = as_quantity(new.text + "'" * times)
    return out
