"""What the names of an equation can stand for, where the code has no such name (ADR-0055).

A paper writes ``\\epsilon`` for what the code calls ``voidage``, takes the pressure in bar, or has
one constant with fewer digits. Such an equation is tried with every quantity of the code that no
equation mentions. It is believed only if both sides are then the same number at every input, if
the formula has more in it than such names, and if each of them matters; and the answer says it.
"""

from __future__ import annotations

import contextlib
import decimal
import heapq
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from functools import partial
from itertools import islice, permutations, product
from typing import Final

from ykn._core.text import in_words
from ykn.reading.compare import short_value
from ykn.reading.equations import Against
from ykn.reading.formula import number_text, shown
from ykn.reading.meanings import CONTEXT, TURNING, Open, Point, Unfit, Value, number
from ykn.reading.names import Thing, has_word, is_applied, related
from ykn.reading.tried import HOLDS, ORDER, SAME, Tried, apart, joined
from ykn.reading.units import ANGLES, changed, same_unit, undone
from ykn.theory.notation import Node, written

__all__ = ["Checker"]

#: How many ways to understand a formula are tried, and how many to match its strange names.
_MOST: Final = 48
_MOST_GUESSED: Final = 720
#: How many changes of units are tried at all inputs for a formula that holds at some of them.
_MOST_IN_PART: Final = 12
_MOST_STRANGE: Final = 5
#: How many quantities with one name in the source are looked at for a name that nobody knows.
_MOST_ALIKE: Final = 8
#: How many inputs may be worked out to find what is wrong with an equation.
_FOR_A_HINT: Final = 2000
#: What Greek letters stand for in most books, as far as there is one such thing.
_STANDS_FOR: Final = {
    "rho": ("density",),
    "mu": ("viscosity",),
    "nu": ("viscosity",),
    "sigma": ("stress", "std"),
    "lambda": ("wavelength",),
    "eta": ("efficiency",),
    "omega": ("angular",),
}
#: What an argument is given in that the docstring counts in hundredths.
PERCENT: Final = "percent"
#: What a strange name can stand for besides the quantities of the code.
_RESULT: Final = "what is returned"


class Checker(Against):
    """The equations against one way through the code, with what their names can stand for."""

    def check(self, k: int) -> Tried:
        """The best that can be said of an equation on this way through the code."""
        found = self._check(k, {})
        if found.verdict == "same":
            self.remember(k, found)
            return found
        mentioned = {own for name in self._mentioned(k) for own in self.scope.inputs.find(name)}
        inputs = {step.name for step in self.scope.reading.steps if step.op == "input"}
        free = inputs - mentioned  # a switch that is off is no number that could be another one
        fixed = {name: value for name, value in self.defaults.items() if name in free}
        found = self._or_in_other_units(k, {}, found)
        if fixed and found.verdict not in HOLDS:
            usual = self._or_in_other_units(k, fixed, self._check(k, fixed))
            if usual.verdict in HOLDS:
                said = ", ".join(f"{name} = {number_text(value)}" for name, value in fixed.items())
                usual.note = joined(usual.note, f"with {said}, as by default")
            if ORDER.index(usual.verdict) >= ORDER.index(found.verdict):
                found = usual
        self.remember(k, found)
        if found.verdict == "units" and self.of_another(k):
            # the other equations mean the same quantity, whatever units it was worked out in
            left = self.equations[k][0].left
            assert left is not None
            self.settled[left.text] = self.scope.find(left.text)[0], Fraction(1)
        return found

    def _check(
        self,
        k: int,
        fixed: Mapping[str, Fraction],
        bound: Mapping[str, tuple[Thing, Fraction]] | None = None,
    ) -> Tried:
        """The same with some inputs at one value, over all ways to understand the equation."""
        best = Tried()
        plans: list[dict[str, int]] = [{}]
        seen: list[dict[str, int]] = []
        while plans and len(seen) < _MOST:
            pick = plans.pop(0)
            seen.append(pick)
            tried, options = self._tried(k, pick, bound or {}, fixed)
            if tried.verdict == "same":
                return tried
            usual = not any(pick.get(key) for key in pick if key.startswith("reading"))
            if usual or tried.verdict == "near":  # nobody has to have meant another reading
                best = _better(best, tried)
            for key, count in options.items():
                if key not in pick:
                    plans += [{**pick, key: other} for other in range(1, count)]
            plans = [plan for plan in plans if plan not in seen]
        if best.verdict == "open" and best.open and bound is None:
            found = self._as_in_the_code(k, fixed)
            return found if found.verdict in HOLDS else self._guessed(k, best, fixed)
        return best

    def _as_in_the_code(self, k: int, fixed: Mapping[str, Fraction]) -> Tried:
        """The same with what the code has under the names that another equation explains.

        ``A = N_A x`` cannot be compared where nobody says what ``N_A`` is. An equation with ``A``
        can, and what it then rests on is said.
        """
        own = {}
        for name in self._own[k] & self.defined.keys():
            here = self.scope.steps.find(name)
            if self.defined[name] != [k] and len(here) == 1 and not self.scope.inputs.find(name):
                own[name] = self.scope.steps.things[here[0]], Fraction(1)
        found = self._tried(k, {}, own, fixed)[0] if own else Tried()
        found.unsaid = tuple(sorted(own))
        return found

    # --- units -----------------------------------------------------------------------------------

    def _or_in_other_units(self, k: int, fixed: Mapping[str, Fraction], found: Tried) -> Tried:
        """What was found, or what comes out in other units if that is better."""
        other = self._in_other_units(k, fixed)
        if found.verdict == "differs" and other.verdict == "aside":
            return other  # it holds for what the code has under a name that is used twice
        if found.verdict == "differs" and other.verdict not in HOLDS:
            other = self._in_other_units(k, fixed, partly=True)
        return _better(found, other)

    def _in_other_units(
        self,
        k: int,
        fixed: Mapping[str, Fraction],
        taken_as: Mapping[str, tuple[Thing, Fraction]] | None = None,
        *,
        partly: bool = False,
    ) -> Tried:
        """The same for what the code makes of an argument that it takes in other units.

        With ``partly`` it is enough if that holds at some of the inputs: ``max(0, ...)`` stands
        around a formula for degrees.
        """
        choices: list[list[tuple[str, Thing, str] | None]] = []
        inputs: dict[str, int] = {}
        for name in sorted(self._all_names(k)):
            things = [self.scope.inputs.things[own] for own in self.scope.inputs.find(name)]
            if taken_as and name in taken_as:
                things = [taken_as[name][0]]
            if things and isinstance(things[0], int):
                inputs[name] = things[0]
            made = [new for thing in things for new in self._changed(thing)]
            turned = [(name + TURNING, step, unit) for step, unit in made if unit in ANGLES]
            if things and self.shared.percent and self._in_percent(name):
                made.append((things[0], PERCENT))
            made += [(step, "") for step in self._renewed(name) if step not in dict(made)]
            if made:
                choices.append([None, *((name, step, unit) for step, unit in made), *turned])
        before: list[tuple[int, str] | None] = [None]
        if len(self.scope.results) == 1:
            before += undone(self.scope.reading.steps, self.scope.results[0][1])
        other = Tried()
        ways = ((new, end) for end in before for new in product(*choices))
        steps = {step for _, step in self.scope.results}
        for new, end in islice(ways, 1, _MOST_IN_PART if partly else _MOST):
            taken = [one for one in new if one is not None]
            if end is not None:  # one change of units cannot be that of an input and of the result
                last = {*self.scope.needed(steps)} - {*self.scope.needed([end[0]])}
                if any(step in last for _, thing, _ in taken for step in _steps_in(thing)):
                    continue
            times = {PERCENT: Fraction(1, 100)}
            own = {**(taken_as or {})}
            own |= {n: (s, times.get(unit, Fraction(1))) for n, s, unit in taken}
            self.instead = None if end is None else end[0]
            for alike in ({}, self._alike(taken, inputs)) if len(taken) == 1 else ({},):
                bound = {**own, **alike}
                found = self._tried(k, {}, bound, fixed, few=not partly)[0]
                if found.verdict in HOLDS and not partly:
                    found = self._tried(k, {}, bound, fixed)[0]
                if found.verdict in HOLDS and found.points > 2:
                    break
                if partly and found.verdict == "partly" and all(unit for _, _, unit in taken):
                    found.note = joined(self._in_units(taken, alike) if taken else "", found.note)
                    self.instead = None
                    return found
            self.instead = None
            if found.verdict in HOLDS and found.points > 2:
                notes = [self._in_units(taken, alike)] if taken else []
                if end is not None:
                    notes.append(f"what is returned is that in another unit ({end[1]})")
                if all(unit for _, _, unit in taken):
                    found.verdict, found.note = "units", joined(found.note, *notes)
                    return found
                if other.verdict != "aside":  # x = log(x), and the formula has the second x
                    said = joined(f"it holds {notes[0]}, which is the same name in the code")
                    other = Tried(found.formula, "aside", said)
        return other

    def _in_percent(self, name: str) -> bool:
        """Whether it is an argument that the docstring gives in percent."""
        return any(own in self.shared.percent for own in self.scope.inputs.find(name))

    def _alike(
        self, taken: Sequence[tuple[str, Thing, str]], inputs: Mapping[str, int]
    ) -> dict[str, tuple[Thing, Fraction]]:
        """Other arguments of the same kind in the same unit: ``P`` beside a ``P_c`` in kPa.

        The code need not change it where only ``P/P_c`` counts.
        """
        ((name, step, _),) = taken
        others = [n for n in inputs if n[0] == name[0] and n != name and not n.endswith(TURNING)]
        if name not in inputs or not others or not isinstance(step, int):
            return {}
        for point in self._drawn((), {}):
            before, after = (number(point.of(i)) for i in (inputs[name], step))
            if before and after:
                times = Fraction(after) / Fraction(before)
                return {other: (inputs[other], times) for other in others}
        return {}

    def _in_units(
        self,
        taken: Sequence[tuple[str, Thing, str]],
        alike: Mapping[str, tuple[Thing, Fraction]],
    ) -> str:
        """``with P1*0.001 for P1``, and which unit that is if it has a name."""
        notation = self.scope.notation
        said = []
        for name, thing, unit in taken:
            inside = " inside of sin, cos and tan" if name.endswith(TURNING) else ""
            first = next(_steps_in(thing))
            text = written(shown(notation, first, top=True)) + ("/100" if unit == PERCENT else "")
            whole = name.removesuffix(TURNING) + ("_0" if isinstance(thing, tuple) else "")
            said.append(f"{text} for {whole}{inside}")
        if alike:
            said.append(f"{in_words([*alike])} in the same unit")
        units = [unit for _, _, unit in taken if unit and not unit.startswith("10^")]
        return f"with {in_words(said)}" + (f" ({', '.join(units)})" if units else "")

    def _changed(self, thing: Thing) -> list[tuple[Thing, str]]:
        """What an input becomes on this way when its units are changed; of a list every number."""
        if self._units is None:
            again = {i for name in self.scope.inputs.things for i in self._renewed(name)}
            self._units = changed(self.scope.reading.steps, again)
        if isinstance(thing, int):
            return [(step, unit) for step, unit in self._units.get(thing, [])]
        if not isinstance(thing, tuple) or not thing:
            return []
        first, *rest = (self._changed(part) for part in thing)
        out: list[tuple[Thing, str]] = []
        for step, unit in first:
            each = [next((s for s, own in more if own == unit), None) for more in rest]
            if None not in each:
                out.append(((step, *(s for s in each if s is not None)), unit))
        return out

    def _renewed(self, name: str) -> list[int]:
        """What the code calls by the name of an argument after it has worked with it."""
        scope, out = self.scope, []
        given = {thing for own in scope.inputs.find(name) for thing in [scope.inputs.things[own]]}
        for own in scope.steps.find(name):
            step = scope.steps.things[own]
            if isinstance(step, int) and given & {*scope.needed([step])} - {step}:
                out.append(step)
        return out

    def in_other_units(self) -> set[int]:
        """The steps that are nothing but an argument in other units."""
        return {step for own in (self._units or {}).values() for step, _ in own}

    def by_tens(self, k: int) -> str:
        """With which argument in other units an equation would hold that does not."""
        self.shared.left = max(self.shared.left, _FOR_A_HINT)
        names = sorted(n for n in self._all_names(k) if len(self.scope.inputs.find(n)) == 1)
        with_factor = ""
        for name, power in product(names, (-3, 3, -6, 6, -5, 5)):
            thing = self.scope.inputs.things[self.scope.inputs.find(name)[0]]
            found = self._tried(k, {}, {name: (thing, Fraction(10) ** power)}, {})[0]
            if not found.in_step:
                continue
            times = same_unit(found.ratios[0])
            if apart(found.ratios[0], Decimal(1)) > SAME and not times.startswith("10^"):
                continue
            by = number_text(Fraction(10) ** abs(power))
            said = f"it would hold with {name}{'/' if power < 0 else '*'}{by} for {name}"
            if not times:
                return said
            with_factor = with_factor or f"{said}, up to a factor {short_value(found.ratios[0])}"
        return with_factor

    # --- names that the code does not have -------------------------------------------------------

    def _guessed(self, k: int, best: Tried, fixed: Mapping[str, Fraction]) -> Tried:
        """Names that the code does not have, tried as the quantities that nobody mentioned.

        A formula with hardly more in it than such names agrees with too much to say anything.
        """
        for which in range(min(len(self.equations[k]), 6)):
            reading = {f"reading {k}": which}
            names = self._strange_names(k, reading, fixed)
            if not names:
                continue
            enough = _operations(self.equations[k][which].right) > len(names)
            learnt = [self._learnt(name) for name in names]
            if all(learnt):  # another equation, or another way through the code, said it
                bound = {
                    n: (self._thing(o), Fraction(1)) for n, o in zip(names, learnt, strict=True)
                }
                found = self._tried(k, reading, bound, fixed)[0]
                if found.verdict in ("same", "near"):
                    pairs = [f"{n} is {o}" for n, o in zip(names, learnt, strict=True)]
                    found.note = joined(found.note, ", ".join(pairs))
                    return found
            for bound, said in self._suggested(k, names) if enough else self._initials(k, names):
                chosen = [said.get(name, "") for name in names]
                if any(a and b and a != b for a, b in zip(learnt, chosen, strict=True)):
                    continue
                found = self._tried(k, reading, bound, fixed, few=True)[0]
                if found.verdict not in ("same", "near"):
                    continue
                found = self._tried(k, reading, bound, fixed)[0]
                good = found.verdict == "same" or (found.verdict == "near" and found.in_step)
                good = good and found.points > 2 and not found.nothing and not found.unseen
                if good and enough:
                    good = self._at_work(k, reading, bound, found) > len(names)
                if good and self._move(k, said, fixed):
                    before = found.verdict
                    asked = [n for n in said if self._matters(k, reading, bound, n, fixed, before)]
                    self.shared.learnt |= {name: said[name] for name in asked if name in names}
                    pairs = [f"{name} is {said[name]}" for name in asked]
                    pairs += [f"whatever {name} is" for name in said if name not in asked]
                    found.note = joined(found.note, ", ".join(pairs))
                    if any(
                        bound[name][0] in self.in_other_units() for name in asked if name in bound
                    ):
                        found.verdict = "units"
                    return found
        return _better(best, self._taken_as(k, fixed))

    def _learnt(self, name: str) -> str:
        """What a strange name turned out to be, if this way through the code has that."""
        own = self.shared.learnt.get(name, "")
        things = self.shared.unnamed, self.scope.inputs.things, self.scope.steps.things
        return own if any(own in some for some in things) else ""

    def _at_work(
        self,
        k: int,
        reading: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        found: Tried,
    ) -> int:
        """How many operations of a formula do something at the inputs that were tried.

        ``(t/eta)^beta`` is no more than ``t/eta`` on the way for ``beta = 1``. What is 0 or 1 at
        all of them does nothing, and what is always 2/3 does: another number would not do.
        """
        meanings = [self._meaning(k, reading, bound, point) for point in found.used[:6]]

        def values(node: Node) -> list[Value] | None:
            try:
                return [meaning.value(node) for meaning in meanings]
            except (Open, Unfit, ArithmeticError, ValueError, LookupError):
                return None  # a part of a sum has a value only for one of its terms

        def count(node: Node) -> int:
            if not node.parts:
                return 0
            own = values(node)
            if own is not None:
                if own[0] in (0, 1) and all(value == own[0] for value in own):
                    return 0
                for part in node.parts:
                    if values(part) == own:
                        return count(part)
            return 1 + sum(map(count, node.parts))

        assert found.formula is not None
        return count(found.formula.right)

    def _taken_as(self, k: int, fixed: Mapping[str, Fraction]) -> Tried:
        """What comes out if ``Re_D`` is taken for ``Re``, which is all that is left for it.

        Only where the equation then speaks of everything that the result depends on.
        """
        names = self._strange_names(k, {}, fixed)
        own = {name: self._related(k, name) for name in names}
        needed = self.scope.needed([step for _, step in self.scope.results])
        steps = self.scope.reading.steps
        inputs = {i for i in needed if steps[i].op == "input" and steps[i].name not in fixed}
        spoken = [thing for name in self._mentioned(k) for thing in self.scope.find(name)]
        spoken += [self.scope.thing(found[0]) for found in own.values() if len(found) == 1]
        things = self.scope.inputs.things
        left = {name for name, thing in things.items() if thing in inputs and thing not in spoken}
        if inputs - {*spoken} - {things[name] for name in left}:
            return Tried()  # one of the numbers of a list, of which nothing is said
        strange = [name for name, found in own.items() if len(found) != 1]
        if len(strange) == len(left) == 1:  # one name and one argument, and nothing else is left
            (only,) = left
            if "_" in strange[0] and not (len(only) > 3 and only.isalpha()):
                return Tried()  # Phi_s can be sphericity, but T_r is not Tc
            if is_applied(only):
                return Tried()
            own[strange[0]], left = [only], set()
        taken = [found[0] for found in own.values() if len(found) == 1]
        if not names or len(taken) < len(names) or len({*taken}) < len(names) or left:
            return Tried()
        bound = {n: (self.scope.thing(found[0]), Fraction(1)) for n, found in own.items()}
        found = self._check(k, fixed, bound)
        if found.verdict == "open":
            return found
        if found.verdict not in HOLDS:
            found = _better(found, self._in_other_units(k, fixed, bound))
        few = _operations(self.equations[k][0].right)
        if found.verdict in HOLDS:
            if strange and self._at_work(k, {}, bound, found) < min(few, 2):
                return Tried()  # it agrees where hardly anything is left of the formula
        elif not found.comparable or (strange and few < 2):
            return Tried()  # this is not what the name means, or it can mean anything
        elif len(inputs) > 1 and any(self._could_follow(k, n, bound) for n in names):
            return Tried()  # H in d - 1.25 H is the height of a thread, and follows from its pitch
        pairs = [f"{name} for {found_[0]}" for name, found_ in own.items()]
        found.note = joined(found.note, f"taking {in_words(pairs)}")
        return found

    def _could_follow(self, k: int, name: str, bound: Mapping[str, tuple[Thing, Fraction]]) -> bool:
        """Whether an equation can hold with a name that is not the argument it was taken for.

        If the name is something that follows from this argument alone, it has one value as long as
        the argument has one, whatever the others are. So it is looked for where they are one
        thing, and tried where they are another.
        """
        thing, steps = bound[name][0], self.scope.reading.steps
        if not isinstance(thing, int) or steps[thing].op != "input":
            return False
        formula = self.equations[k][0]
        for value in (Fraction(3, 2), Fraction(17)):
            inputs = self._drawn(formula.case, {steps[thing].name: value})[:4]
            if len(inputs) < 3:
                return False

            def gap(point: Point, x: Decimal) -> Decimal:
                own = {**bound, name: (Fraction(x), Fraction(1))}
                self.shared.left -= 1
                code, said = self._both(self._meaning(k, {}, own, point), formula)
                return code - said

            if not any(
                all(_nothing_left(gap, point, x) for point in inputs[1:])
                for x in _zeros(partial(gap, inputs[0]))
            ):
                return False
        return True

    def _related(self, k: int, name: str) -> list[str]:
        """The quantities that no equation mentions whose name begins as this one does."""
        mentioned = {own for n in self._mentioned(k) for own in self.scope.inputs.find(n)}
        inputs = [own for own in self.scope.inputs.things if own not in mentioned]
        found = [own for own in inputs if related(name, own)]
        return found or [own for own in self.scope.reading.made if related(name, own)]

    def _matters(
        self,
        k: int,
        reading: Mapping[str, int],
        bound: Mapping[str, tuple[Thing, Fraction]],
        name: str,
        fixed: Mapping[str, Fraction],
        before: str,
    ) -> bool:
        """Whether an equation ceases to hold when a name stands for any other number."""
        first = name.partition("/")[0]
        other = {**bound, first: (Fraction(37, 10), Fraction(1))}
        return self._tried(k, reading, other, fixed)[0].verdict != before

    def _initials(
        self, k: int, names: Sequence[str]
    ) -> Iterator[tuple[dict[str, tuple[Thing, Fraction]], dict[str, str]]]:
        """``R`` and ``h`` as ``radius`` and ``height``, if no other argument begins like them.

        ``rho`` is a density in the same way, and ``mu`` a viscosity.
        """
        mentioned = {own for n in self._mentioned(k) for own in self.scope.inputs.find(n)}
        inputs = [own for own in self.scope.inputs.things if own not in mentioned]
        pairs: dict[str, str] = {}
        for name in sorted(names, key=lambda name: name not in _STANDS_FOR):
            left = [own for own in inputs if own not in pairs.values()]
            words = _STANDS_FOR.get(name, ())
            own = [own for own in left if any(word in own.lower() for word in words)]
            if len(name) == 1:
                own = [own for own in left if own[0].lower() == name.lower()]
            if len(own) != 1:
                return
            pairs[name] = own[0]
        if len({*pairs.values()}) == len(names):
            yield {n: (self._thing(own), Fraction(1)) for n, own in pairs.items()}, pairs

    def _suggested(
        self, k: int, names: Sequence[str]
    ) -> Iterator[tuple[dict[str, tuple[Thing, Fraction]], dict[str, str]]]:
        """What the strange names of an equation can stand for, with how to say it."""
        for chosen in self._others(k, names):
            pairs = dict(zip(names, chosen, strict=True))
            yield {n: (self._thing(own), Fraction(1)) for n, own in pairs.items()}, pairs
        for one, two in permutations(names, 2) if len(names) < 4 else ():  # epsilon/D is eD
            left = [name for name in names if name not in (one, two)]
            for chosen in self._others(k, ["", *left]):
                pairs = {f"{one}/{two}": chosen[0], **dict(zip(left, chosen[1:], strict=True))}
                bound = {n: (self._thing(own), Fraction(1)) for n, own in pairs.items()}
                scale = Fraction(7, 3)  # any number will do if there is nothing but the quotient
                bound |= {one: (self._thing(chosen[0]), scale), two: (scale, Fraction(1))}
                yield bound, pairs

    def _move(self, k: int, said: Mapping[str, str], fixed: Mapping[str, Fraction]) -> bool:
        """Whether what was found for the names is not the same number at every input.

        A constant is believed only where it has the name: ``c_o`` is ``c``.
        """
        inputs = self._drawn(self.equations[k][0].case, fixed)
        for own in {own for name, own in said.items() if not related(name, own)}:
            thing, seen = self._thing(own), set()
            for point in inputs:
                with contextlib.suppress(ArithmeticError, ValueError):
                    seen.add(str(point.of(thing)))
            if len(seen) < 2:
                return False
        return True

    def _strange_names(
        self, k: int, reading: Mapping[str, int], fixed: Mapping[str, Fraction]
    ) -> list[str]:
        """The names that keep an equation open; none if there are too many."""
        names: list[str] = []
        for _ in range(_MOST_STRANGE + 1):
            bound = {name: (Fraction(1), Fraction(1)) for name in names}
            found = self._tried(k, reading, bound, fixed, few=True)[0]
            if found.verdict != "open" or not found.open:
                return names
            if self.scope.left_out.find(found.open):
                return []  # it means the argument that is not given here, and nothing else
            names.append(found.open)
        return []

    def _others(self, k: int, names: Sequence[str]) -> Iterator[tuple[str, ...]]:
        """Quantities of the code for strange names, first those that have a name like theirs.

        They are what no equation mentions, also in other units, and what is worked out inside.
        """
        mentioned = {own for name in self._mentioned(k) for own in self.scope.inputs.find(name)}
        results = {step for _, step in self.scope.results}
        things = self.scope.inputs.things
        left = [name for name in things if name not in mentioned]
        for name in left.copy():
            step = things[name]
            for other, _ in self._changed(step) if isinstance(step, int) else ():
                assert isinstance(other, int)
                text = written(shown(self.scope.notation, other, top=True))
                self.shared.unnamed[text] = other
                left.append(text)
        left += [name for name, step in self._once_or_twice() if step not in results]
        if len(results) == 1:  # T = T_0*(P/P_0)^k, and the function gives T_0
            self.shared.unnamed[_RESULT] = self.scope.results[0][1]
            left.append(_RESULT)
        left += self._of_two_inputs()

        def rank(name: str, own: str) -> int:
            if related(name, own):
                return 0
            if has_word(name, own) or (name.startswith("Delta_") and " - " in own):
                return 1
            return 2 if own[:1].lower() == name[:1].lower() else 3

        choices = []
        for name in names:
            every = dict.fromkeys([*(own for own in mentioned if related(name, own)), *left])
            ranked = [(own, rank(name, own)) for own in every]
            choices.append(sorted(ranked, key=lambda pair: pair[1]))
        return islice(_best_first(choices), _MOST_GUESSED)

    def _once_or_twice(self) -> Iterator[tuple[str, int]]:
        """What is worked out inside, and of the many ``t`` of a loop only the first ones."""
        met: Counter[str] = Counter()
        for name, step in self.scope.inside.items():
            source = self.scope.steps.sources.get(name, name)
            met[source] += 1
            if met[source] <= _MOST_ALIKE:
                yield name, step

    def _of_two_inputs(self) -> list[str]:
        """``P1 - P2`` and ``Do/D``: what a formula calls ``\\Delta P`` and ``\\beta``."""
        steps, out = self.scope.reading.steps, []
        named = {*self.scope.inside.values()}
        for i in self.scope.needed([step for _, step in self.scope.results]):
            step = steps[i]
            if step.op not in ("subtract", "divide") or i in named:
                continue
            if len({*step.args}) == 2 and all(steps[a].op == "input" for a in step.args):
                text = written(shown(self.scope.notation, i, top=True))
                self.shared.unnamed[text] = i
                out.append(text)
        return out


def _best_first(choices: Sequence[Sequence[tuple[str, int]]]) -> Iterator[tuple[str, ...]]:
    """One of each list, no two of them the same, the ones of the lowest rank first.

    The ranks count all together, and among equal ones the place in the list: of ``lambda t`` with
    a ``rate`` and a ``time`` the ``t`` is the time.
    """
    if not all(choices):
        return

    def cost(places: tuple[int, ...]) -> tuple[int, int]:
        ranks = (own[k][1] for own, k in zip(choices, places, strict=True))
        return sum(ranks), sum(places)

    start = (0,) * len(choices)
    waiting, seen = [(cost(start), start)], {start}
    while waiting:
        _, places = heapq.heappop(waiting)
        chosen = tuple(own[k][0] for own, k in zip(choices, places, strict=True))
        if len({*chosen}) == len(chosen):
            yield chosen
        for j, k in enumerate(places):
            if k + 1 < len(choices[j]):
                further = (*places[:j], k + 1, *places[j + 1 :])
                if further not in seen:
                    seen.add(further)
                    heapq.heappush(waiting, (cost(further), further))


def _zeros(function: Callable[[Decimal], Decimal]) -> Iterator[Decimal]:
    """Where a function goes through zero, as far as numbers of any size show it."""
    sizes = [Decimal(own).scaleb(k) for k in range(-6, 7) for own in ("1", "2.2", "4.7")]
    with decimal.localcontext(CONTEXT):
        for row in (sizes, [-x for x in sizes]):
            before: tuple[Decimal, Decimal] | None = None
            for x in row:
                try:
                    here = x, function(x)
                except (Unfit, ArithmeticError, ValueError):
                    before = None
                    continue
                if before is not None and (before[1] < 0) != (here[1] < 0):
                    yield _between(function, before, here)
                before = here


def _between(
    function: Callable[[Decimal], Decimal],
    one: tuple[Decimal, Decimal],
    two: tuple[Decimal, Decimal],
) -> Decimal:
    """The place between two others at which a function is 0: by halves, and then by its slope."""
    for turn in range(80):
        (a, f), (b, g) = one, two
        x = (a + b) / 2 if turn % 3 == 0 or f == g else b - g * (b - a) / (g - f)
        try:
            y = function(x)
        except (Unfit, ArithmeticError, ValueError):
            return x
        if not y or abs(b - a) <= abs(x) * SAME * SAME:
            return x
        one, two = ((x, y), two) if (y < 0) == (f < 0) else (one, (x, y))
    return x


def _nothing_left(gap: Callable[[Point, Decimal], Decimal], point: Point, x: Decimal) -> bool:
    """Whether a difference is 0 at a place, compared with what it is beside it."""
    with decimal.localcontext(CONTEXT):
        try:
            here, beside = gap(point, x), gap(point, x * Decimal("1.1"))
        except (Unfit, ArithmeticError, ValueError):
            return False
        return abs(here) <= SAME * abs(beside)


def _steps_in(thing: Thing) -> Iterator[int]:
    if isinstance(thing, tuple):
        for part in thing:
            yield from _steps_in(part)
    elif isinstance(thing, int):
        yield thing


def _operations(node: Node) -> int:
    return bool(node.parts) + sum(map(_operations, node.parts))


def _better(one: Tried, two: Tried) -> Tried:
    if one.verdict == two.verdict == "open":
        return one if one.open or (one.note and not two.open) else two
    return two if ORDER.index(two.verdict) > ORDER.index(one.verdict) else one
