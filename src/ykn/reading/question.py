"""An equation of a docstring as a question to ``ykn read``, in the names of the code (ADR-0055).

The docstring says ``k = epsilon^3 D^2/(150 (1 - epsilon)^2)``, and the code calls ``epsilon``
``voidage``. ``ykn read --is`` is asked for ``k = voidage^3*D^2/(150*(1 - voidage)^2)``: it derives
that by exact algebra, or finds an input at which the docstring is wrong that nobody thought of.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Final

from ykn.reading.books import ASKED, Formula, in_plain
from ykn.reading.compare import algebraic
from ykn.reading.formula import number_text, shown
from ykn.reading.meanings import TURNING, Open, Scope
from ykn.reading.names import Names, Thing
from ykn.theory.notation import FormulaError, Node, parse_expression, written

__all__ = ["Question", "question"]

#: How deep one equation may lead to the next.
_DEEP: Final = 4
#: Of how many ways through a function it is looked up whether they know a name.
_MOST: Final = 12


@dataclass(frozen=True, slots=True)
class Question:
    """What ``ykn read NAME`` is asked: ``--is``, ``--with`` and ``--where``."""

    formula: str
    given: tuple[tuple[str, str], ...] = ()
    where: tuple[str, ...] = ()

    def command(self, symbol: str, free: Sequence[str] = ()) -> str:
        """The question as it is typed; ``free`` are arguments whose default is None."""
        out = [f"ykn read {symbol}", *(f"--free {name}" for name in free)]
        out += [f"--with {name}={_typed(value)}" for name, value in self.given]
        out += [f'--where "{fact}"' for fact in self.where]
        return " ".join([*out, f'--is "{self.formula}"'])

    def to_dict(self) -> dict[str, Any]:
        return {"is": self.formula, "with": dict(self.given), "where": list(self.where)}


def _typed(value: str) -> str:
    """A value as it is typed: a text of one word needs no quotes."""
    word = value[1:-1] if value[:1] in ("'", '"') else value
    return word if re.fullmatch(r"[\w./+-]+", word) else value


def question(
    formula: Formula,
    scope: Scope,
    taken: Mapping[str, tuple[Thing, Fraction]],
    others: Mapping[str, Formula | None],
    fixed: Mapping[str, Fraction],
) -> Question | None:
    """The question about an equation; ``None`` where one of its names has no name in the code.

    ``taken`` says what some names were taken for, ``others`` has the equations that explained a
    name, None for one that several did, ``fixed`` the arguments that are at their defaults.
    """
    if any(name.endswith(TURNING) for name in taken):
        return None  # one letter means two things in it
    if any(map(_asks_a_function, [formula.right, *([formula.left] if formula.left else [])])):
        return None  # exact algebra has no such function
    new: set[str] = set()
    facts: dict[str, None] = {}
    returned = {step for _, step in scope.results}

    def own(node: Node, depth: int = 0) -> Node:
        name = node.text
        if node.kind != "name" or name == "pi":
            return Node(node.kind, tuple(own(p, depth) for p in node.parts), name, node.power)
        text = ""
        if name in taken:
            thing, times = taken[name]
            if thing in returned:
                new.add(name)
                return node
            text = _text_of(scope, thing) if times == 1 else ""
        elif found := scope.inputs.find(name):
            text = _text_of(scope, scope.thing(found[0])) if len(found) == 1 else ""
        elif (by := others.get(name)) is not None and depth < _DEEP:
            meant(by, depth + 1)  # the code can have the name for something else
            return own(by.right, depth + 1)
        elif found := scope.steps.find(name):
            text = _text_of(scope, scope.thing(found[0])) if len(found) == 1 else ""
        elif name not in others:  # it can only be what is returned
            critical = scope.reduced(name)
            new.add(name.removesuffix("_r") if critical else name)
            if not critical:
                return node
            text = f"{name.removesuffix('_r')}/{critical}"
        if not text:
            raise Open(name)
        return parse_expression(text, further=True)

    def meant(by: Formula, depth: int = 0) -> None:
        for a, sign, b in by.case:
            facts[f"{in_plain(own(a, depth))} {sign} {in_plain(own(b, depth))}"] = None

    left, results = formula.left, [name for name, _ in scope.results]
    name = left.text if left is not None and left.kind == "name" else formula.name
    # T = T_0*(P/P_0)^k has an argument on its left, and what is returned on its right
    about = left is None or (
        left.kind == "name"
        and (scope.is_result(name) or not scope.find(name))
        and not scope.reduced(name)
    )
    try:
        whole = in_plain(own(left)) if left is not None and not about else ""
        right = in_plain(own(formula.right))
        meant(formula)
    except (Open, FormulaError):
        return None
    if len(results) > 1:
        named = Names(dict.fromkeys(results, 0)).find(name) if about else []
        if len(named) != 1 or new:
            return None
        whole = named[0]
    elif about:
        whole = name if name.isidentifier() and not scope.find(name) else ""
        if new - {whole}:
            return None
    elif len(new) > 1:
        return None
    given = _with_a_part(scope, fixed)
    return Question(f"{whole} = {right}" if whole else right, given, tuple(facts))


def _asks_a_function(node: Node) -> bool:
    return node.text.endswith(ASKED) or any(map(_asks_a_function, node.parts))


def _text_of(scope: Scope, thing: Thing) -> str:
    """What the code calls something, or how it is worked out from what has a name."""
    if isinstance(thing, Fraction):
        return number_text(thing)
    if name := next((name for name, own in scope.inputs.things.items() if own == thing), ""):
        return name
    if not isinstance(thing, int):
        return ""
    own = next((name for name, step in scope.asked.items() if step == thing), "")
    others = [way for way in scope.reading.returning() if way is not scope.way]
    if own and len(others) < _MOST and all(own in algebraic(way, ())[1] for way in others):
        return own  # one question goes to every way through the function
    return written(shown(scope.notation, thing))


def _with_a_part(scope: Scope, fixed: Mapping[str, Fraction]) -> tuple[tuple[str, str], ...]:
    """Of the arguments at their defaults those on which it depends what is returned."""
    steps, ends = scope.reading.steps, [step for _, step in scope.results]
    for condition in scope.way.conditions:
        ends += [condition.test.left, condition.test.right]
    used = {steps[i].name for i in scope.needed(ends)}
    return tuple((name, number_text(value)) for name, value in fixed.items() if name in used)
