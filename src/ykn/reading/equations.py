"""One equation of a docstring against the code, at many inputs (ADR-0055).

Both sides are worked out in forty digits at random inputs that go one way through the function.
What is said of the two is what came out there: they are the same number, or not, or one of them
has no value. An agreement counts for no more than what had a part in it. A term that was too small
to be seen at every input could be anything, so it is named.
"""

from __future__ import annotations

import contextlib
import decimal
import json
import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from typing import Any, Final

from ykn._core.patience import go_on
from ykn._core.text import in_words
from ykn.reading.books import INDICES, Formula, in_plain
from ykn.reading.compare import never_negative
from ykn.reading.formula import number_text, shown
from ykn.reading.function import Reading, Way
from ykn.reading.meanings import (
    CONTEXT,
    DIGITS,
    UNSEEN,
    Case,
    Impossible,
    Meaning,
    Open,
    Point,
    Scope,
    Unfit,
    Value,
    goes,
    number,
    points,
    unseen_steps,
)
from ykn.reading.names import VECTOR, Names, Thing
from ykn.reading.question import question
from ykn.reading.tried import (
    BOTH_ZERO,
    FEW,
    HOLDS,
    NEAR,
    NO_VALUE,
    NOT_HERE,
    SAME,
    Tried,
    apart,
    joined,
)
from ykn.reading.values import unread_text
from ykn.rounding.program import Step, value_of
from ykn.theory.notation import Node, written

__all__ = ["MOST_WORK", "WHERE_POSITIVE", "Against", "Shared", "names_in"]

#: Digits in which a difference is worked out again that may be nothing but rounding: that of a
#: value below the first number, or of the input that is shown. What is below the second one then
#: is lost.
_SHARPER: Final = 160
_TINY: Final = Decimal("1e-15")
_LOST: Final = Decimal("1e-90")
#: So do two values that are as near as this: of (1 - T*(1/Tc))^(2/7) at T = Tc the digits that
#: were lost are left.
_NOISE: Final = Decimal("1e-6")
#: How many inputs are worked out for one function, all ways to understand its formulas together.
MOST_WORK: Final = 20000
#: So many terms of a sum in a formula are as much work as one input for a formula without any, and
#: so many steps of the code.
_TERMS: Final = 10
_STEPS: Final = 50
#: What is explained in words and computed by nobody: ``Pe = \frac{\text{Bulk transport}}{...}``.
_IN_WORDS: Final = re.compile(r"\\(?:text|mathrm|mbox)\{[^{}]*[A-Za-z]{2,} [A-Za-z]{2,}[^{}]*\}")
#: What stands behind the letter of a quantity that was divided by another one: ``P_r = P/P_c``.
_OF_ANOTHER: Final = frozenset({"r", "red", "rel", "star", "hat", "tilde"})
#: What is said of an equation that a negative input would make wrong.
WHERE_POSITIVE: Final = "while every input is positive"


@dataclass(slots=True)
class Shared:
    """What the checks of one docstring have in common, for all ways through the function."""

    #: How many inputs may still be worked out.
    left: int = MOST_WORK
    #: Texts of the docstring with an equals sign that are not read.
    unread: Sequence[str] = ()
    #: What the docstring calls the arguments: ``b`` for ``threshold``.
    symbols: Mapping[str, str] = field(default_factory=dict)
    #: Those of them that the code itself has: ``mu = prior_mean``.
    renamed: Collection[str] = ()
    #: The arguments that the docstring gives in percent.
    percent: Collection[str] = ()
    #: What other functions of the project call so, and how many of them.
    customs: Mapping[str, tuple[str, int]] = field(default_factory=dict)
    #: For each equation between words, whether these leave open what it is about; None for others.
    beside: Sequence[bool | None] = ()
    #: Names that turned out to be another one's in the code: ``e`` is ``ecc``.
    learnt: dict[str, str] = field(default_factory=dict)
    #: Steps without a name of their own, by what they are.
    unnamed: dict[str, int] = field(default_factory=dict)
    #: The inputs with which the docstring calls the function.
    examples: Sequence[Mapping[str, Fraction]] = ()
    #: The names of the functions that are defined inside of it.
    functions: Sequence[str] = ()
    #: The argument that is left out, of several of which all but one are asked for.
    wanted: str = ""


# --- one way through the code --------------------------------------------------------------------


class Against:
    """The equations of one docstring against one way through the code, by the names they have."""

    def __init__(
        self,
        reading: Reading,
        way: Way,
        equations: Sequence[tuple[Formula, ...]],
        returned: Sequence[str],
        defaults: Mapping[str, Fraction],
        shared: Shared,
    ) -> None:
        self.scope = Scope(reading, way, shared.symbols, shared.renamed)
        self.shared = shared
        self.equations = equations
        self.returned = Names(dict.fromkeys(returned, 0))
        self.defaults = defaults
        self.defined: dict[str, list[int]] = {}
        for k, own in enumerate(equations):
            left = own[0].left
            if left is not None and left.kind == "name":
                self.defined.setdefault(left.text, []).append(k)
        #: The names of each equation, and with them those of what says what they are.
        self._own = [names_in(own[0]) for own in equations]
        self._unclear = {
            k: sum(not self._means(n) for n in self._own[k] - {name})
            for name, places in self.defined.items()
            for k in places
            if len(places) > 1
        }
        self._spoken: dict[int, frozenset[str]] = {}
        self._indices: dict[tuple[str, int], str] = {}
        self.arrows = frozenset(n for own in self._own for n in own if n.endswith(VECTOR))
        self._points: dict[tuple[Case, tuple[str, ...], str], list[Point]] = {}
        #: Cases that are not understood, with the name that nobody knows.
        self._strange: dict[Case, str] = {}
        self._turns = any(step.op == "atan2" for step in reading.steps)
        self._units: dict[int, list[tuple[int, str]]] | None = None
        #: What names of equations stand for in the code that hold there in other units.
        self.settled: dict[str, tuple[Thing, Fraction]] = {}
        #: The step that is looked at in place of the result.
        self.instead: int | None = None
        #: What the code works out itself and an equation speaks of: where one does not hold, or
        #: is not compared, and where one does.
        self._failed: set[int] = set()
        self._explained: set[int] = set()

        #: What each meaning of an equation is told about all of them.
        together = self._together()
        self._said = self.equations, self.defined, self._unclear, together, self.arrows

    # --- the equations among each other ----------------------------------------------------------

    def _together(self) -> list[range]:
        """For each equation the ones that belong to the same formula.

        ``P = A + B``, ``A = 2*x``, ``B = 3*x`` and then ``P = A - B``, ``A = 4*x``: what stands
        below a formula for the result and above the next one belongs to it. Some write it the
        other way round, first ``A`` and then ``P``.
        """
        count = len(self.equations)
        heads = [k for k in range(count) if self.asks_for_result(k)]
        if len(heads) < 2:
            return [range(count)] * count
        needed = self._all_names(heads[0]) - {self._left_name(heads[0])}
        more = [self.defined[name] for name in needed if len(self.defined.get(name, ())) > 1]
        above = any(min(places) < heads[0] for places in more)
        ends = [0, *((k + above) for k in heads), count]
        parts = [range(a, b) for a, b in pairwise(ends)]
        return [next(part for part in parts if k in part) for k in range(count)]

    def _left_name(self, k: int) -> str:
        left = self.equations[k][0].left
        return left.text if left is not None and left.kind == "name" else ""

    def _means(self, name: str) -> bool:
        """Whether the code or an equation says what a name is."""
        return name == "pi" or name in self.defined or bool(self.scope.find(name))

    def in_order(self) -> list[int]:
        """The equations, first those that say what something inside of the function is.

        Of these, and of the others, the ones in which the fewest names are left to find.
        """

        def strange(k: int) -> int:
            names = self._all_names(k) - self.defined.keys()
            return sum(not self.scope.find(name) for name in names)

        every = range(len(self.equations))
        return sorted(every, key=lambda k: (not self.of_another(k), strange(k)))

    def _all_names(self, k: int) -> frozenset[str]:
        """The names that an equation speaks of, also in what says what they are.

        What an argument is no equation has to say.
        """
        if k not in self._spoken:
            names, seen, new = set(self._own[k]), {k}, set(self._own[k])
            for _ in range(5):
                new = {name for name in new if not self.scope.inputs.find(name)}
                more = {j for name in new for j in self.defined.get(name, ())} - seen
                seen |= more
                new = {name for j in more for name in self._own[j]} - names
                names |= new
            self._spoken[k] = frozenset(names)
        return self._spoken[k]

    def _mentioned(self, k: int) -> frozenset[str]:
        """The same, with the names in what says for which inputs it is meant."""
        cases = [case for own in self.equations[k][:1] for case in own.case]
        return self._all_names(k).union(*(a.names() | b.names() for a, _, b in cases))

    def of_another(self, k: int) -> bool:
        """Whether an equation says what another quantity of the code is than the result."""
        left = self.equations[k][0].left
        if left is None or left.kind != "name":
            return False
        return bool(self.scope.find(left.text)) and not self.scope.is_result(left.text)

    def knows(self, k: int) -> bool:
        """Whether the code has a quantity by the name that stands on the left of an equation."""
        return bool(self.scope.find(self._left_name(k))) or self.scope.is_result(self._left_name(k))

    def calls_it(self, k: int) -> set[str]:
        """What an equation calls the quantity that it gives, where the code has no such name."""
        formula = self.equations[k][0]
        names = {_of_what(formula.name)} if formula.left is None else formula.left.names()
        return {name for name in names if self._new(name)}

    def names_the_result(self, k: int) -> bool:
        """Whether one of these names is known to be that of what is returned."""
        own_name = Names({self.scope.reading.symbol.rpartition(".")[2]: 0})
        return any(
            self.scope.is_result(name) or self.returned.find(name) or own_name.find(name)
            for name in self.calls_it(k)
        )

    def kept_as(self, k: int, tried: Tried) -> str:
        """The name that the code has for what an equation gives, where its own name is another's.

        ``c = (A_s f_y - ...)/A`` can be worked out as ``c_assumed``, and ``c`` in a later step.
        """
        formula = tried.formula
        if formula is None or not formula.right.parts or not self.of_another(k):
            return ""
        if tried.points < FEW:
            return ""
        taken = {*tried.against, *tried.rests}
        things = self.scope.steps.things.items()
        others = [(n, own) for n, own in things if isinstance(own, int) and own not in taken]
        for point in tried.used:
            try:
                meaning = self._meaning(k, tried.pick, tried.bound, point)
                right = number(meaning.value(formula.right))
                others = [(n, i) for n, i in others if apart(number(point.of(i)), right) <= SAME]
            except (Open, Unfit, ArithmeticError, ValueError, LookupError):
                return ""
            if not others:
                return ""
        return others[0][0]

    def asks_for_result(self, k: int) -> bool:
        """Whether an equation says what is returned, as far as the docstring shows that.

        It does not if a further equation goes on with what it says.
        """
        formula = self.equations[k][0]
        left = formula.left
        if left is not None and left.kind != "name":
            return True
        if self.of_another(k):
            return False
        name = left.text if left is not None else _of_what(formula.name)
        returned = left is not None and bool(self.returned.find(name))
        others = [
            own[0]
            for j, own in enumerate(self.equations)
            # f_p = dP d/(rho v^2 L) goes on with dP, and what is returned is dP
            if j != k and not (returned and self.of_another(j))
        ]
        if any(name in own.right.names() or formula.text in own.uses for own in others):
            return False
        used = re.compile(rf"=.*(?<![A-Za-z\\]){re.escape(_of_what(formula.name))}(?![A-Za-z0-9_])")
        return not any(used.search(text) for text in self.shared.unread)

    def has_result(self, k: int) -> bool:
        """Whether what is returned stands on the right side of an equation, by its name."""
        names = self.equations[k][0].right.names()
        return any(self.scope.is_result(n) or self.returned.find(n) for n in names)

    def by_the_result(self, k: int, tried: Tried) -> bool:
        """Whether it says how another quantity follows from what is returned.

        ``f_p = dP d/(rho v^2 L)`` does not say what ``f_p`` is in a function that works out the
        pressure drop from it: it holds for any ``f_p``. An argument on its left is no such one.
        """
        if not self.of_another(k) or self.scope.inputs.find(self._left_name(k)):
            return False
        # a name that nobody knows was only tried as what is returned
        about = tried.about and (tried.verdict in HOLDS or not tried.supposed)
        results = {step for _, step in self.scope.results}
        return about or self.has_result(k) or bool(results & tried.rests)

    def remember(self, k: int, tried: Tried) -> None:
        """Keep whether what is said about a quantity of the code is seen to hold."""
        left = self.equations[k][0].left
        if left is None or not self.of_another(k) or self.by_the_result(k, tried):
            return
        steps = {thing for thing in self.scope.find(left.text) if isinstance(thing, int)}
        if tried.verdict in HOLDS:
            self._explained |= steps
        else:
            self._failed |= steps

    @property
    def doubtful(self) -> set[int]:
        """Quantities of the code of which nothing that is said is seen to hold."""
        return self._failed - self._explained

    def names_one_of_several(self, k: int) -> bool:
        """Whether a function returns several numbers and an equation has the name of one."""
        left = self.equations[k][0].left
        if len(self.scope.results) < 2 or left is None or left.kind != "name":
            return False
        return self.scope.is_result(left.text)

    def _unread(self, k: int, bound: Mapping[str, tuple[Thing, Fraction]], out: Tried) -> str:
        """What the code has there that is not read; empty if there is nothing.

        A function that is not looked into was tried as any number. What holds for any number holds
        for the right one. But a formula that fails there can still hold for what the function
        returns. It cannot only where both sides have that from the same place.
        """
        steps, said = self.scope.reading.steps, out.rests | self._given(k, bound, out.against)
        needed = {*self.scope.needed(out.against)}
        found = {i for i in self.scope.needed(out.against, said) if i not in said}
        found |= {*self.scope.needed(said)} - needed  # and the left side comes from elsewhere
        names = sorted({steps[i].name for i in found if steps[i].op == "call"})
        texts = [text for name in names if (text := unread_text(name))]
        called = [n.partition("(")[0].rpartition(".")[2] for n in names if not unread_text(n)]
        parts = [in_words(texts[:3])] if texts else []
        if called:
            verb = "returns" if len(called) == 1 else "return"
            parts.append(f"what {in_words(list(dict.fromkeys(called)))} {verb}")
        if not parts:
            return ""
        return f"{in_words(parts)} {'is' if len(names) == 1 or not texts else 'are'} not read"

    def fails_at(self, k: int, tried: Tried, point: Point) -> bool | None:
        """Whether an equation, understood as it was tried, fails here at an input of another way.

        ``None`` for an input that does not go this way. Where a part of what is returned here is
        not read, it may be what is missing.
        """
        here = point.on(self.scope)
        try:
            if not goes(self.scope.way, here):
                return None
            if tried.formula is None:
                return False
            meaning = self._meaning(k, tried.pick, tried.bound, here)
            fails = apart(*self._both(meaning, tried.formula)) > SAME
            return fails and not self._unread(k, tried.bound, tried)
        except (Open, Unfit, ArithmeticError, ValueError, LookupError):
            return False

    def _surely(
        self, k: int, formula: Formula, out: Tried, bound: Mapping[str, tuple[Thing, Fraction]]
    ) -> str:
        """Why it is not certain that a formula is about what is returned; empty if it is."""
        taken = [thing for thing, _ in bound.values()]
        steps = self.scope.reading.steps
        if not out.about and not any(steps[i].args for i in {*out.against, *out.rests}):
            return "the code has no part in it"
        if all(steps[i].op == "input" and "." in steps[i].name for _, i in self.scope.results):
            return "the code gives back what is stored, and works out nothing"
        if self.scope.inputs.find(self._left_name(k)) and not formula.right.parts:
            return "it says for which inputs something is meant"  # h = R, with h an argument
        own = sorted(self._own[k])
        base = self._left_name(k).removesuffix("_prime")
        if base != self._left_name(k) and base in own:  # y' = m*y + f does not say what y' is
            return f"{base}' can be the derivative of {base}"
        away = [n for n in own if self.scope.left_out.find(n) and not self.scope.find(n)]
        if away and formula.middle:  # nu/D, where Sc = mu/(D*rho) = nu/D
            return f"{away[0]} is not given in this call"
        if strange := [n for n in own if self.doubtful.intersection(self.scope.find(n))]:
            what = f"what {in_words(strange)} {'is' if len(strange) == 1 else 'are'} in the code"
            return f"{what} is not what is said about it, or not compared"
        if out.supposed:  # it could be what is returned, and nothing says so
            return f"{out.supposed} is no name of the code"
        if first := self._first_of_a_list(k):
            return f"{first}_0 can be the first number of {first}, and something else"
        if out.described and not (out.comparable or self._speaks_of_all(k, taken)):
            return "it is far from it with what its names are said to be"
        if not self.asks_for_result(k):
            if self.shared.beside[k]:  # words around it say what a letter means for them
                return "it says what another quantity is"
            named = formula.left is not None and not taken and self._all_known(k)
            inner = self.inner(out)  # T_3 = 2*T_2 - T_1, and the code works out T_1 for itself
            if named and (out.about or (out.given and len(inner) == 1 and out.comparable)):
                return ""
            if self._names_it(k, formula, out):
                return ""
            return "it says what another quantity is"
        if not taken and not any(self.scope.inputs.find(name) for name in self._all_names(k)):
            return "none of the arguments is in it"
        if formula.unclear or formula.case in self._strange:
            return "for which inputs it is meant is not understood"
        if missing := self._not_said(k):
            return f"what {missing} is stands there in a way that is not read"
        left = formula.left
        name = left.text if left is not None and left.kind == "name" else ""
        if left is not None and left.kind != "name":
            new = [n for n in sorted(left.names()) if self._new(n)]
            if len(new) > 1:  # Nu/Nu_0 is known only to who knows Nu_0
                return f"{new[-1]} is no name of the code"
            if not new and not out.about:
                return "it says how other quantities belong together"
            name = new[0] if new else ""
        if left is None:
            name = _of_what(formula.name)
        own_name = self.scope.reading.symbol.rpartition(".")[2]
        if name and (self.scope.is_result(name) or Names({own_name: 0}).find(name)):
            return ""
        if name and name in self.returned.things:
            return ""
        if name and Names(dict.fromkeys(self.shared.functions, 0)).find(name):
            return f"{name} is a function inside of it"
        if name and formula.middle and not self.returned.find(name):
            return f"{name} is no name of the code"  # w is what w = 1 - a = z/(1 + z) is about
        beside = self.shared.beside[k]
        likely = out.comparable or (self._alone(k) and self._speaks_of_all(k, taken))
        if beside is not None and (beside or not likely):
            return "nothing says that it is about what is returned"
        if self.returned.things:
            base, *labels = name.removesuffix(VECTOR).split("_")
            other = bool(_OF_ANOTHER.intersection(labels)) and not self.returned.find(name)
            if self.returned.find(name) or (base and self.returned.find(base) and not other):
                return ""
            kin = [own for own in self.returned.things if base != name and own.startswith(base)]
            if base and kin:  # f_f and fd are two friction factors
                return f"{name} is not said to be {in_words(kin)}"
            if out.comparable and self._speaks_of_all(k, taken) and self._alone(k):
                return ""  # it can hardly be about anything else
            return (
                f"{name or formula.name} is not said to be {in_words(list(self.returned.things))}"
            )
        several = len(self.scope.results) > 1
        together = name.endswith(VECTOR) or bool(name and self._free_index(name, formula.right))
        return "several numbers are returned" if several and not together else ""

    def _empty(
        self,
        k: int,
        pick: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        out: Tried,
    ) -> str:
        """Why it says nothing that an equation holds: it would hold for any other code as well.

        So it is held against code that gives another number. ``T = T_0`` with the same argument
        for both of them still holds there.
        """
        formula, results = out.formula, [step for _, step in self.scope.results]
        results = results if self.instead is None else [self.instead]
        assert formula is not None
        if out.nothing and any(map(self.scope.moves, results)):
            return BOTH_ZERO
        if formula.left is not None and formula.left.text in self.scope.numbers:
            return ""  # G = 0.85 says what a number of the code is
        if out.about and self._gives_back(k, formula, results):
            return ""  # f = f0 + (x - x0)*..., and for x = x0 the code gives f0 back
        point = (out.same or out.used)[0]

        def another(ends: Sequence[int]) -> bool:
            other = self._meaning(k, pick, bound, point.altered(ends))
            try:
                return apart(*self._both(other, formula)) > SAME
            except (Open, Unfit, ArithmeticError, ValueError, LookupError):
                return True

        # what is returned can stand in it and count for nothing: g*(a - b)/c^2 = g*(a - b)*d^2
        out.about = (out.about or bool(out.rests.intersection(results))) and another(results)
        if out.about or another(out.against) or another(sorted(out.rests)):
            return ""
        return "it says nothing about the code"

    def _first_of_a_list(self, k: int) -> str:
        """The ``x`` of ``x_0`` where ``x`` is a list; some books call the sum of all ``x_0``."""
        for name in sorted(self._all_names(k)):
            base, _, label = name.rpartition("_")
            if label == "0" and any(isinstance(thing, tuple) for thing in self.scope.find(base)):
                return base
        return ""

    def _new(self, name: str) -> bool:
        """Whether a name on the left is that of what is returned, or one that nobody knows."""
        return name != "pi" and (not self.scope.find(name) or self.scope.is_result(name))

    def _not_said(self, k: int) -> str:
        """A name in an equation that another one explains which is not read."""
        for name in sorted(self._all_names(k)):
            text = re.escape(name).replace("_", r"_\{?")
            begins = re.compile(rf"^[\s&]*{text}\}}?[\s&]*=")
            if any(begins.match(one) and not _IN_WORDS.search(one) for one in self.shared.unread):
                return name
        return ""

    def _speaks_of_all(self, k: int, taken: Sequence[Thing]) -> bool:
        """Whether an equation has every input in it that the result depends on."""
        steps = self.scope.reading.steps
        said: list[int] = []
        things = [thing for name in self._all_names(k) for thing in self.scope.find(name)]
        things += taken
        for thing in things:
            if isinstance(thing, tuple):
                things.extend(thing)
            elif isinstance(thing, int):
                said.append(thing)
        needed = {i for i in self._used() if steps[i].op == "input"}
        return bool(needed) and needed <= {*self.scope.needed(said)}

    def _alone(self, k: int) -> bool:
        """Whether no other equation of the docstring can be the one about the result.

        ``E = s/e = (F/A)/(dL/L)`` says one thing three times.
        """
        asking = {j for j in range(len(self.equations)) if self.asks_for_result(j)}
        return k in asking and len({self.equations[j][0].text for j in asking}) == 1

    def inner(self, out: Tried) -> set[int]:
        """The quantities in an equation that the code works out, without what is returned."""
        steps, own = self.scope.reading.steps, {*self.scope.inside.values()}
        results = {step for _, step in self.scope.results}
        plain = {i for i in own if steps[i].op in ("input", "number", "constant")}
        return out.rests & own - plain - results

    def _gives_back(self, k: int, formula: Formula, results: Sequence[int]) -> bool:
        """Whether the code returns an argument, and a formula in the arguments says so here."""
        steps, left = self.scope.reading.steps, formula.left
        if left is None or left.kind != "name" or not formula.right.parts:
            return False
        given = all(steps[i].op == "input" for i in results)
        known = all(len(self.scope.find(name)) == 1 for name in formula.right.names() - {"pi"})
        return given and known and self.asks_for_result(k)

    def _all_known(self, k: int) -> bool:
        """Whether the function itself has a quantity for each name of an equation, and only one."""
        lent, wanted = self.scope.way.lent, Names({self.shared.wanted: 0})
        for name in self._own[k] - {"pi"}:
            if wanted.find(name):
                continue  # what the function is asked for is what it returns
            found = self.scope.find(name)
            if len(found) != 1 or (isinstance(found[0], int) and found[0] in lent):
                return False
        return True

    def _names_it(self, k: int, formula: Formula, out: Tried) -> bool:
        """Whether an equation says of a quantity what it is, by the name that the code has."""
        left = formula.left
        if left is None or formula.unclear or formula.case in self._strange:
            return False
        if out.several or not out.comparable or self._not_said(k):
            return False
        others = [j for j in self.defined.get(left.text, ()) if not self.has_result(j)]
        if len(others) > 1 and not formula.case:
            return False  # one for each kind, and which one is meant is said in words
        names = [n for n in self.scope.steps.find(left.text) if _plain(n) == _plain(left.text)]
        step = self.scope.inside.get(names[0]) if len(names) == 1 else None
        if step is None or step in self.scope.way.lent:
            return False  # in a function that is called other letters can mean other things
        return [step] == out.against and step in self._used()

    def _used(self) -> frozenset[int]:
        """The steps that what is returned is worked out from."""
        return frozenset(self.scope.needed([step for _, step in self.scope.results]))

    def in_common(self, k: int) -> int:
        """How many inputs an equation and what is returned on this way have in common."""
        said = {thing for name in self._all_names(k) for thing in self.scope.find(name)}
        return len(said & {*self.scope.needed([step for _, step in self.scope.results])})

    def reached(self) -> bool:
        """Whether any input was found that goes this way through the function."""
        return bool(self._drawn((), {}))

    # --- comparing -------------------------------------------------------------------------------

    def _drawn(self, case: Case, fixed: Mapping[str, Fraction], kind: str = "usual") -> list[Point]:
        """Inputs for which a formula is meant, the same for every way to understand it.

        They are the usual ones, ``further`` ones or only ``positive`` ones.
        """
        key = case, tuple(sorted(fixed)), kind
        if key not in self._points:

            def fits(point: Point) -> bool:
                if not case or case in self._strange:
                    return True
                meaning = Meaning(self.scope, *self._said, point)
                try:
                    return meaning.holds(case)
                except Open as error:
                    self._strange[case] = error.name
                    return True

            def settle(point: Point) -> dict[str, Fraction]:
                """Inputs of which the case says what they are: ``h = R``."""
                meaning, out = Meaning(self.scope, *self._said, point), dict[str, Fraction]()
                for name, right in equal:
                    with contextlib.suppress(Open):
                        out[name] = Fraction(number(meaning.value(right)))
                return out

            equal = [
                (name, right)
                for left, relation, right in case
                if relation == "=" and right.names() and (name := self._input_called(left))
            ]
            more = [] if kind == "usual" else ["more" if kind == "further" else kind]
            seed = json.dumps([self.scope.reading.symbol, len(case), *more])
            given: Any = {"kind": kind, "examples": self.shared.examples}
            given |= {"settle": settle} if equal else {}
            self._points[key] = list(points(self.scope, case, fits, fixed, seed, **given))
        return self._points[key]

    def _input_called(self, node: Node) -> str:
        """The name in the source of the one input that a formula calls so; empty for others."""
        found = self.scope.inputs.find(node.text) if node.kind == "name" else []
        thing = self.scope.inputs.things[found[0]] if len(found) == 1 else None
        if not isinstance(thing, int) or self.scope.reading.steps[thing].op != "input":
            return ""
        return self.scope.reading.steps[thing].name

    def _tried(
        self,
        k: int,
        pick: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        fixed: Mapping[str, Fraction],
        *,
        few: bool = False,
    ) -> tuple[Tried, dict[str, int]]:
        """An equation, understood in one way, at all inputs that it is meant for."""
        own = self.equations[k]
        which = min(pick.get(f"reading {k}", 0), len(own) - 1)
        out = Tried(own[which], pick=pick, bound=bound)
        options = {f"reading {k}": len(own)} if len(own) > 1 else {}
        case = own[which].case
        inputs = self._inputs(case, fixed, out, few=few)
        self._try_at(inputs, k, pick, bound, out, options, few=few)
        if not out.points:
            return out, options
        out.verdict = self._as_far_as(out)
        if out.verdict == "near" and out.points < FEW and not few:  # anything is near something
            out.verdict, out.note = "open", "too few inputs were found at which both have a value"
        elif out.verdict in HOLDS and (why := self._empty(k, pick, bound, out)):
            out.verdict, out.note = "open", why
        if few or out.verdict == "open":  # only whether it holds is asked
            return out, options
        if out.shown is not None:
            last = self._meaning(k, pick, bound, out.shown[0].sharper(_SHARPER))
            if not self._still_apart(last, own[which]):
                out.verdict = "open"
                out.note = "what is left of large numbers that cancel each other decides"
                return out, options
            if out.verdict == "differs" and any(x < 0 for x in out.shown[0].given.values()):
                out = self._where_positive(k, pick, bound, fixed, out) or out
            if out.verdict == "differs" and (why := self._unread(k, bound, out)):
                out.verdict, out.note = "open", why
                return out, options
        self._say_more(k, bound, fixed, out)
        out.several = any(key.startswith("name ") for key in options)
        # two numbers can be near each other and have nothing to do with each other
        if (out.verdict == "differs" or out.roughly) and (
            why := self._surely(k, own[which], out, bound)
        ):
            out.verdict, out.note = "aside", why
        if which:
            out.note = joined(out.note, f"read as {in_plain(own[which].right)}")
        return out, options

    def _still_apart(self, sharper: Meaning, formula: Formula) -> bool:
        """Whether both sides differ in more digits as well; 0/0 there was noise before."""
        try:
            return apart(*self._both(sharper, formula)) > SAME
        except (Unfit, ArithmeticError, ValueError, LookupError):
            return False

    @staticmethod
    def _as_far_as(out: Tried) -> str:
        """What the numbers say."""
        if len(out.same) == out.points:
            return "same"
        return "near" if out.near == out.points else "differs"

    def _try_at(
        self,
        inputs: Iterable[Point],
        k: int,
        pick: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        out: Tried,
        options: dict[str, int],
        *,
        few: bool = False,
    ) -> None:
        """Work out both sides of an equation at each of the inputs."""
        formula, refused, meant = out.formula, "", False
        assert formula is not None
        for point in inputs:
            go_on()
            meant = True
            self.shared.left -= 1
            if self.shared.left < 0:
                out.used.clear()
                out.note = "there are too many ways to understand it"
                options.clear()
                return
            meaning, before = self._meaning(k, pick, bound, point), len(point.known)
            try:
                code, said = self._both(meaning, formula, few=few)
                gap = apart(code, said)
                tiny = min(abs(code), abs(said)) < _TINY
                if gap > SAME and (tiny or gap < _NOISE):
                    sharper = self._meaning(k, pick, bound, point.sharper(_SHARPER))
                    code, said = self._both(sharper, formula)
                    gap = apart(code, said)
                    if tiny and gap > SAME and max(abs(code), abs(said)) < _LOST:
                        continue  # 1 - tanh(200) is 0 in any number of digits that is tried
            except Open as error:
                out.used.clear()
                out.open, out.left_out = error.name, bool(self.scope.left_out.find(error.name))
                options |= meaning.options
                return
            except (Unfit, ArithmeticError, ValueError, LookupError) as error:
                self.shared.left -= self._work(meaning, before)
                refused = str(error) if isinstance(error, Unfit) else refused
                options |= meaning.options
                if isinstance(error, Impossible):
                    out.signed = True
                    if point.example:
                        out.impossible = point
                continue
            options |= meaning.options
            self.shared.left -= self._work(meaning, before)
            if gap > SAME and self._turns and _half_turns(code, said):
                gap, out.turned = Decimal(0), True
                out.note = "up to half a turn, which atan leaves open"
            out.add(point, code, said, gap, meaning)
            out.note = out.note or ", ".join(map(self._as_elsewhere, sorted(meaning.said)))
        if not out.points:
            out.note = refused or (NO_VALUE if meant else NOT_HERE)

    @staticmethod
    def _work(meaning: Meaning, before: int) -> int:
        """What an input took besides a few operations: long sums, and many steps of the code."""
        return meaning.terms // _TERMS + (len(meaning.point.known) - before) // _STEPS

    def _where_positive(
        self,
        k: int,
        pick: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        fixed: Mapping[str, Fraction],
        old: Tried,
    ) -> Tried | None:
        """The same with positive inputs only, if it holds there.

        A formula about lengths and pressures says nothing about negative ones.
        """
        if old.impossible is not None or old.formula is None:
            return None
        out, note = Tried(old.formula), old.note

        def positive() -> Iterator[Point]:
            for point in self._drawn(old.formula.case if old.formula else (), fixed, "positive"):
                if out.near < out.points:
                    return
                yield point

        self._try_at(positive(), k, pick, bound, out, {})
        names = {step.name for step in self.scope.reading.steps if step.op == "input"}
        if any(value < 0 for p in out.used for name, value in p.given.items() if name in names):
            return None  # this way through the function is one for negative numbers
        out.verdict = self._as_far_as(out) if out.points >= FEW else "differs"
        if out.verdict not in HOLDS or self._empty(k, pick, bound, out):
            return None
        if self._unseen(k, bound, out):  # what is wrong at the others can be too small here
            return None
        out.note = joined(note, WHERE_POSITIVE)
        return out

    def _say_more(
        self,
        k: int,
        bound: Mapping[str, tuple[Thing, Fraction]],
        fixed: Mapping[str, Fraction],
        out: Tried,
    ) -> None:
        """What belongs to the answer besides the verdict."""
        formula = out.formula
        assert formula is not None
        steps, left = self.scope.reading.steps, formula.left
        if left is not None and left.kind == "name" and out.against:
            given = all(steps[i].op == "input" for i in out.against) and self.of_another(k)
            out.given = left.text if given else ""
        if out.shown is not None:
            out.at = self._where(out.shown[0], k)
        if out.verdict in HOLDS:
            out.unseen = self._unseen(k, bound, out)
            if out.verdict == "same" and out.about and not out.turned and self.instead is None:
                others: dict[str, Formula | None] = dict.fromkeys(self.defined)
                others |= {name: own for name, (own, *more) in out.explains.items() if not more}
                taken = {**self.settled, **bound}
                out.asks = question(formula, self.scope, taken, others, fixed)
            if out.signed:
                out.note = joined(out.note, "where the right side is not negative")
            if out.impossible is not None:  # a turned sign leaves such inputs, but not this one
                out.verdict, out.at = "differs", self._where(out.impossible, k)
                out.values = None
                out.note = "with the example of the docstring its right side is negative"
        elif self._truly(k, bound, out, SAME) > 1:
            out.verdict = "partly"
            out.note = f"it holds at {len(out.same)} of the {out.points} inputs that were tried"
        elif self._truly(k, bound, out, NEAR) >= FEW:
            out.verdict, out.roughly = "partly", True
            at = f"it holds at {out.near} of the {out.points} inputs that were tried"
            out.note = f"{at}, but for the digits of a constant"

    def _meaning(
        self,
        k: int,
        pick: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        point: Point,
    ) -> Meaning:
        return Meaning(
            self.scope,
            *self._said,
            point,
            pick,
            {**self.settled, **bound},
            under=[k],
            within=self.of_another(k),
        )

    def _both(
        self, meaning: Meaning, formula: Formula, *, few: bool = False
    ) -> tuple[Decimal, Decimal]:
        """The values of the code and of the formula, for the number at which they differ most.

        Where only a ``few`` inputs are looked at, one number at which they differ is enough.
        """
        digits, most, worst = meaning.point.digits, Decimal(-1), None
        with decimal.localcontext(CONTEXT if digits == DIGITS else decimal.Context(prec=digits)):
            for pair in self._sides(meaning, formula):
                if (gap := apart(*pair)) > most:
                    most, worst = gap, pair
                if few and most > NEAR:
                    break
        if worst is None:
            raise Unfit("nothing is returned")
        return worst

    def _as_elsewhere(self, said: str) -> str:
        """``epsilon is voidage``, and in how many other functions it is, if that is why."""
        own, count = self.shared.customs.get(said.partition(" is ")[0], ("", 0))
        return f"{said}, as in {count} other functions" if said.endswith(f" is {own}") else said

    def _inputs(
        self, case: Case, fixed: Mapping[str, Fraction], out: Tried, *, few: bool
    ) -> Iterator[Point]:
        """The inputs to try, and further ones if the first do not settle what ``out`` says."""
        for point in self._drawn(case, fixed):
            if few and (out.points > 1 or out.near < out.points):
                return
            yield point
        if out.near < out.points or (few and out.points):
            return
        less = UNSEEN if len(out.same) == out.points else NEAR
        unseen = any(share < less for share, _ in out.shares.values())
        if unseen or out.nothing or len(out.same) < out.points or out.points < FEW:
            for point in self._drawn(case, fixed, "further"):
                if few and out.points > 1:
                    return
                yield point

    def _truly(
        self, k: int, bound: Mapping[str, tuple[Thing, Fraction]], out: Tried, most: Decimal
    ) -> int:
        """At how many inputs the two agree although every part of both counts for something."""
        own = self._given(k, bound, out.against)
        steps = self.scope.reading.steps
        others = {a for s in steps if s.op in ("maximum", "minimum") for a in s.args}
        return sum(
            others.issuperset(unseen_steps(self.scope, out.against, own, [point], most))
            for point in out.seen(most)
        )

    def _given(
        self, k: int, bound: Mapping[str, tuple[Thing, Fraction]], against: Sequence[int]
    ) -> set[int]:
        """What an equation names itself of the steps of the code."""
        given = {thing for name in self._all_names(k) for thing in self.scope.find(name)}
        given |= {thing for thing, _ in bound.values()}
        return {thing for thing in given if isinstance(thing, int)} - {*against}

    def _unseen(
        self, k: int, bound: Mapping[str, tuple[Thing, Fraction]], out: Tried
    ) -> tuple[str, ...]:
        """What could be anything in the formula or the code, and the two would still agree."""
        less = UNSEEN if out.verdict == "same" else NEAR
        parts = [in_plain(part) for share, part in out.shares.values() if share < less]
        given = self._given(k, bound, out.against)
        for step in unseen_steps(self.scope, out.against, given, out.used, less):
            parts.append(written(shown(self.scope.notation, step, top=True)))
        return tuple(dict.fromkeys(text for text in parts if text != "0"))

    def _sides(self, meaning: Meaning, formula: Formula) -> Iterator[tuple[Decimal, Decimal]]:
        """The value of the code and that of the formula, for each number that it speaks of."""
        steps = [step for _, step in self.scope.results] if self.instead is None else [self.instead]
        meaning.against = steps
        results = [meaning.point.of(step) for step in steps]
        whole: Value = results[0] if len(results) == 1 else results
        if not steps and (formula.left is None or not self.scope.find(formula.left.text)):
            raise Unfit("it returns no number")
        left, right = formula.left, formula.right
        if left is None:
            meaning.asked = True
            yield from self._result(whole, meaning.value(right), "")
            return
        if left.kind == "name":
            name = left.text
            found = self.scope.find(name)
            if self.scope.is_result(name) or not found:
                meaning.asked = True
                code = whole if found else self._as_result(meaning, name, whole)
                yield from self._result(code, self._for_each(meaning, name, right), name)
            else:  # it says what another quantity of the code is
                thing, times = found[meaning.choose(f"name {name}", len(found))], Fraction(1)
                if name in meaning.bound:  # an argument in other units stands on the left as well
                    thing, times = meaning.bound[name]
                meaning.against = [thing] if isinstance(thing, int) else []
                value = meaning.point.of(thing)
                if times != 1:
                    value = number(value) * meaning.point.exact(times)
                yield from _together(value, self._with_result(meaning, right, whole))
            return
        new = [name for name in sorted(left.names() - {"pi"}) if not self._has(meaning, name)]
        alone = {*new} == left.names() - {"pi"}  # nothing there has a meaning: dY/dT, s^2
        if alone and new and (len(new) > 1 or meaning.choose("left", 2)):
            meaning.asked = True
            yield from self._result(whole, meaning.value(right), "")
            return
        if len(new) > 1:
            raise Open(new[0])
        if new:
            meaning.asked = True
            meaning.result[new[0]] = self._as_result(meaning, new[0], whole)
            said = meaning.value(right)
            yield from _together(self._possible(left, meaning.value(left), said), said)
            return
        said = self._with_result(meaning, right, whole)
        yield from _together(self._possible(left, meaning.value(left), said), said)

    def _as_result(self, meaning: Meaning, name: str, whole: Value) -> Value:
        """What is returned, as a formula speaks of it: ``P_r`` is that divided by ``P_c``."""
        critical = self.scope.reduced(name)
        if not critical or not isinstance(whole, Decimal):
            return whole
        meaning.said.add(f"{name} is what is returned divided by {critical}")
        return whole / number(meaning.point.of(self.scope.inputs.things[critical]))

    def _has(self, meaning: Meaning, name: str) -> bool:
        """Whether a name on the left stands for something else than what is returned.

        ``1/sigma = x/y`` is about ``sigma``, whatever other equations there are for it.
        """
        if self.returned.find(name) and not self.scope.find(name) and name not in meaning.bound:
            return False
        return meaning.knows(name)

    @staticmethod
    def _possible(left: Node, value: Value, said: Value) -> Value:
        """The left side, unless no number could make it what the right side is.

        ``1/sqrt(f) = -2*log10(x)`` says nothing about ``f`` where the right side is negative.
        """
        if isinstance(said, Decimal) and said < 0 and never_negative(left):
            raise Impossible("the right side is negative and the left one cannot be")
        return value

    def _with_result(self, meaning: Meaning, right: Node, whole: Value) -> Value:
        """The right side, where a name that nobody knows can be what is returned."""
        try:
            return meaning.value(right)
        except Open as error:
            known = self.returned.find(error.name)
            # Q = A*V, and V is what the function is asked for
            known = known or Names({self.shared.wanted: 0}).find(error.name)
            if self.returned.things and not known:
                raise
            if not known:
                meaning.supposed = error.name
            meaning.asked, meaning.result[error.name] = True, whole
            return meaning.value(right)

    def _for_each(self, meaning: Meaning, name: str, right: Node) -> Value:
        """The right side; of ``y_i = a*x_i`` for each number that is returned."""
        free = self._free_index(name, right)
        if not free or len(self.scope.results) == 1:
            return meaning.value(right)
        start = meaning.choose("counted from", 2)
        out: list[Value] = []
        for k in range(len(self.scope.results)):
            meaning.index |= {free: k + 1 - start, f"{free} from": 1 - start}
            out.append(meaning.value(right))
        return out

    def _free_index(self, name: str, right: Node) -> str:
        """The ``i`` of ``y_i = a*x_i``, unless the code has a quantity of that name.

        In ``T_i = T_o + q/h_i`` it stands for what is inside, and the code has ``Ti`` and ``hi``.
        """
        key = name, id(right)  # the equations stay as long as this does
        if key not in self._indices:
            base, _, label = name.rpartition("_")
            free = bool(base) and label in INDICES
            free = free and not self.scope.find(label) and not self.scope.find(name)
            other = [n for n in right.names() if n.endswith(f"_{label}")] if free else []
            used = free and (label in right.names() or any(not self.scope.find(n) for n in other))
            self._indices[key] = label if used else ""
        return self._indices[key]

    def _result(self, code: Value, said: Value, name: str) -> Iterator[tuple[Decimal, Decimal]]:
        """Of several results the one that has the name, or else the one that comes nearest."""
        if isinstance(code, list) and not isinstance(said, list):
            names = [own for own, _ in self.scope.results]
            named = Names(dict.fromkeys(names, 0)).find(name) if name else []
            each = [code[names.index(named[0])]] if len(named) == 1 else code
            yield min(((number(own), said) for own in each), key=lambda pair: apart(*pair))
            return
        yield from _together(code, said)

    def _where(self, point: Point, k: int) -> tuple[tuple[str, str], ...]:
        """The input, in the names of the formula, as far as the code or the formula needs it."""
        steps = self.scope.reading.steps
        said = [thing for name in self._all_names(k) for thing in self.scope.find(name)]
        ends = [thing for thing in said if isinstance(thing, int)]
        ends += [step for _, step in self.scope.results]
        for condition in self.scope.way.conditions:
            ends += [condition.test.left, condition.test.right]
        used = {steps[i].name for i in self.scope.needed(ends)}
        used |= {own for own in said if isinstance(own, str)}
        back = {source: short for short, source in self.scope.reading.inputs}
        return tuple(
            (back.get(name, name), number_text(value))
            for name, value in point.given.items()
            if name in used
        )

    def _thing(self, own: str) -> Thing:
        """What a name stands for that was suggested for another one."""
        return self.shared.unnamed[own] if own in self.shared.unnamed else self.scope.thing(own)


def _plain(name: str) -> str:
    """A name without what separates its parts: ``B_1`` and ``B1`` are one."""
    return re.sub(r"[^A-Za-z0-9]", "", name)


def _of_what(text: str) -> str:
    """``q`` of ``q(d)``."""
    return re.split(r"[(\[]", text)[0].strip("\\{ ")


def names_in(formula: Formula) -> frozenset[str]:
    left = formula.left.names() if formula.left is not None else frozenset()
    return left | formula.right.names()


def _together(code: Value, said: Value) -> Iterator[tuple[Decimal, Decimal]]:
    if isinstance(code, list) and isinstance(said, list):
        if len(code) != len(said):
            raise Unfit(f"{len(code)} numbers are returned and the formula has {len(said)}")
        for one, two in zip(code, said, strict=True):
            yield from _together(one, two)
        return
    if isinstance(code, list) or isinstance(said, list):
        raise Unfit("one side is a number and the other several")
    yield code, said


def _half_turns(code: Decimal, said: Decimal) -> bool:
    """Whether two angles have the same tangent."""
    pi = value_of(Step("constant", name="pi"), [], DIGITS)
    with decimal.localcontext(CONTEXT):
        turns = (code - said) / pi
        return abs(turns) < 3 and abs(turns - turns.to_integral_value()) < SAME
