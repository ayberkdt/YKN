"""What else follows, and what is missing: the way to new results (ADR-0047).

:func:`laws` lists what the assumptions say about chosen quantities, down to the smallest groups
of them. Take the quantities that can be measured. A group of them either can have any values
together, or the assumptions tie it by an equation. The smallest tied groups are the circuits of
an algebraic matroid, and every circuit carries one irreducible equation (Z. Rosen, J. Sidman and
L. Theran, "Algebraic matroids in action", arXiv:1809.00865). So the list is finite, and each
entry is a law that uses no quantity too many.

:func:`missing` turns the question round. A result that does not follow would follow if something
more were assumed. What that can be is found among the assumptions that were left out, among
things that would have to be nonzero, and among the laws that hold once the result is added.

Groups and equations are read off random points (:mod:`ykn.theory.samples`), which is quick. A
law is listed only with a derivation that was checked, and a tied group for which that did not
work is listed as such. The laws are exact: an assumption that only drops a power is left out. A
law found here follows from the assumptions; whether somebody has written it down before is not
looked up.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.factors import factored, split
from ykn.theory.formulas import Formula
from ykn.theory.jets import find
from ykn.theory.polynomials import Polynomial, name
from ykn.theory.proofs import Ground
from ykn.theory.samples import Samples
from ykn.theory.search import Answer, follows, needed, other_roots, prove, spared
from ykn.theory.signs import STRICT

__all__ = ["Gap", "Law", "equation", "laws", "missing", "stated"]

MAX_GROUP: Final = 8
#: A law with more terms is not written: nobody reads it.
MAX_TERMS: Final = 10
#: The largest group of quantities in an equation that is offered as missing, and in the first
#: one, when no smaller group gave any.
MAX_LINK: Final = 5
MAX_FIRST_LINK: Final = 7
MAX_LINK_DEGREE: Final = 6
#: The most cases of an equation with several factors that are followed.
MAX_CASES: Final = 4
#: The name of an assumption that is only tried. No theory can use a name with a capital.
_NEW: Final = "TRIED"


@dataclass(frozen=True, slots=True)
class Law:
    """An equation between a smallest tied group of quantities, with its derivation."""

    quantities: tuple[str, ...]
    text: str
    #: The derivation; ``None`` for a group that is tied by a law that could not be given.
    answer: Answer | None = None
    #: Why there is no law then.
    problem: str = ""


def equation(polynomial: Polynomial) -> str:
    """``polynomial = 0`` with the terms on the side where they are positive."""
    _, plain = polynomial.primitive()
    left = Polynomial({m: c for m, c in plain.terms.items() if c > 0})
    right = Polynomial({m: -c for m, c in plain.terms.items() if c < 0})
    return f"{factored(left)} = {factored(right)}"


def laws(
    theory: Theory, names: Collection[str], among: Collection[str], most: int = MAX_GROUP
) -> Iterator[Law]:
    """The laws between the quantities ``among`` that follow from the assumptions ``names``."""
    names = frozenset(names) - theory.dropping(names)
    ground = Ground(theory, names)
    premises = needed(ground, 1 if any("'" in n for n in among) else 0, among)
    zeros = [p.zero for p in premises]
    signs = {n: ground.sign(name(n))[0] for zero in zeros for n in zero.names()}
    samples = Samples(zeros, among, signs)
    if not samples.found:
        return
    for group in samples.tied(among, most):
        polynomial = samples.relation(group)
        if polynomial is None:
            yield Law(group, "", problem="no equation of a small degree was found")
        elif len(polynomial.terms) > MAX_TERMS:
            yield Law(group, "", problem=f"the law has {len(polynomial.terms)} terms")
        else:
            text = equation(polynomial)
            goal = theory.read(text)
            answer = prove(theory, names, goal)
            yield (
                Law(group, text, spared(theory, names, goal, answer))
                if answer
                else Law(group, text, problem="it holds at random points; no derivation was found")
            )


# --- what is missing -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Gap:
    """Something that would make a result follow, together with the assumptions that are there.

    ``kind`` is ``known`` for an assumption of the theory that was not used (one that is another
    choice takes the place of the first one), ``nonzero`` for things that must not be 0, and
    ``equation`` for an equation nobody stated.
    """

    kind: str
    says: str
    #: The quantities it is about.
    quantities: tuple[str, ...] = ()


def missing(
    theory: Theory, names: Collection[str], goal: Formula, most: int = 12
) -> tuple[Gap, ...]:
    """What could be added to the assumptions so that the result follows; the simplest first.

    An equation is offered when it holds once the assumptions and the result do (or is one of
    the cases they leave), does not follow from the assumptions alone, gives the result together
    with them, and holds together with them for some numbers. It is one way to close the gap;
    that it is the reason is not shown.
    """
    given = frozenset(names)
    known = stated(theory, given, goal)
    if goal.relation != "=" or goal.parts:
        return known
    ground = Ground(theory, given, goal)
    zeros = [p.zero for p in needed(ground, 0) if p.key not in ground.dropping]
    about = {n for zero in zeros for n in zero.names()} | goal.zero.names()
    signs = {n: ground.sign(name(n))[0] for n in about}
    about -= theory.reader.calls.keys()
    alone = Samples(zeros, about, signs)
    before = [set(group) for group in alone.tied(about, MAX_LINK)] if alone.found else []
    equations: list[Gap] = []
    asked = {equation(goal.zero)}
    cases = [goal.zero]
    together = {0: Samples([*zeros, goal.zero], about, signs)}
    done = [0]  # by case: the size of the groups that were looked at
    for size in range(1, MAX_FIRST_LINK + 1):
        if size > MAX_LINK:
            if equations:
                break
            before = [set(group) for group in alone.tied(about, size)] if alone.found else []
        offered: dict[str, Polynomial] = {}
        for i in range(MAX_CASES):
            if i == len(cases) or len(equations) >= most:
                break
            if i not in together:
                together[i] = Samples([*zeros, cases[i]], about, signs)
            samples = together[i]
            groups = samples.tied(about, size, somewhere=True) if samples.found else []
            groups = [group for group in groups if len(group) > done[i]]
            done[i] = size
            for group in groups:
                if any(b <= set(group) for b in before):
                    continue
                polynomial = samples.relation(group, MAX_LINK_DEGREE)
                polynomial = ground.kept.cut(polynomial) if polynomial is not None else None
                parts = split(polynomial) if polynomial else []
                for part in parts:
                    text = equation(part)
                    if text not in asked:
                        asked.add(text)
                        offered[text] = part
                        if len(parts) > 1:  # a case of its own, with laws of its own
                            cases.append(part)
                            done.append(0)
        for text in sorted(offered, key=lambda t: (len(t), t)):
            if len(equations) >= most:
                break
            part = offered[text]
            if not ground.small and not Samples([*zeros, part], about, signs).zero(goal.zero):
                continue
            wider = theory.plus(_NEW, text)
            if follows(wider, given | {_NEW}, goal) and _possible(wider, given | {_NEW}):
                equations.append(Gap("equation", text, tuple(sorted(part.names()))))
    return (*known, *_nonzero(theory, given, goal, about), *equations)


def stated(theory: Theory, names: Collection[str], goal: Formula) -> tuple[Gap, ...]:
    """The assumptions of the theory that would close the gap."""
    out, given = [], frozenset(names)
    for own in theory.assumptions.values():
        chosen = (given - {own.instead_of}) | {own.name}
        if own.name not in given and prove(theory, chosen, goal) and _possible(theory, chosen):
            out.append(Gap("known", own.name, tuple(sorted(own.formula.about()))))
    return tuple(out)


def _possible(theory: Theory, names: Collection[str]) -> bool:
    """Whether numbers were found that satisfy the assumptions."""
    ground = Ground(theory, names)
    return find(ground, needed(ground, 0)) is not None


def _unclear(ground: Ground, polynomial: Polynomial) -> bool:
    return ground.sign(polynomial)[0] not in STRICT


def _nonzero(
    theory: Theory, given: frozenset[str], goal: Formula, about: Collection[str]
) -> tuple[Gap, ...]:
    """What must not be 0, when that is all that is missing: quantities, or the other root."""
    ground = Ground(theory, given, goal)
    parts = [name(n) for n in sorted(about)] + other_roots(ground)
    asked = {f"{_NEW}_{i}": str(part) for i, part in enumerate(parts) if _unclear(ground, part)}
    wider = theory
    for key, quantity in asked.items():
        wider = wider.plus(key, f"{quantity} != 0", "condition")
    answer = prove(wider, given | asked.keys(), goal)
    if answer.used is None:
        return ()
    used = [key for key in answer.used.assumptions if key in asked]
    needs = tuple(asked[key] for key in used)
    if not needs or not _possible(wider, given | set(used)):
        return ()
    return (Gap("nonzero", ", ".join(f"{n} != 0" for n in needs), needs),)
