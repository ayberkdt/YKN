"""What came of the equations of a docstring on every way through a function (ADR-0055).

An equation can hold on one way and not on another, one that explains a letter is no statement
about the result, and one of several formulas is meant for a case that only words describe. Here
all of that is weighed. The rule behind it is that a formula is called wrong only where it is
surely about what the code returns there, and that an agreement counts only on the ways on which
it was found.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any, Final

from ykn._core.text import in_words
from ykn.reading.books import Formula, in_plain
from ykn.reading.compare import familiar
from ykn.reading.equations import Shared, names_in
from ykn.reading.function import Reading, Way
from ykn.reading.guesses import Checker
from ykn.reading.points import constant
from ykn.reading.prose import Written
from ykn.reading.question import Question
from ykn.reading.tried import BOTH_ZERO, HOLDS, NO_VALUE, ORDER, Tried, joined
from ykn.reading.values import unread_text

__all__ = ["RANK", "Documented", "Equation", "Said", "judged", "says_nothing"]

#: What is said of one of several formulas for a quantity, where another one holds.
_ANOTHER: Final = "the code computes another one of the equations for"
#: The same for a formula that has another name on its left.
_ANOTHER_ONE: Final = "the code computes another one of the equations"
#: What can be said of a function; of two answers the later one counts.
RANK: Final = ("open", "differs", "partly", "units", "near", "same")


@dataclass(frozen=True, slots=True)
class Equation:
    """An equation of a docstring, and what came of comparing it with the code.

    ``verdict`` is ``same``, ``near`` (they agree but for the digits of a constant), ``units``
    (the code changes units first, and the formula holds behind that), ``partly`` (at some
    inputs), ``differs``, ``open`` (it cannot be compared, and ``note`` says why) or ``aside``:
    it does not hold for what is returned, and nothing says that it should.
    """

    text: str
    line: int
    verdict: str
    note: str = ""
    #: On which way through the function this was found, if there are several.
    when: str = ""
    #: Where they differ: the inputs, the value of the code and that of the formula.
    at: tuple[tuple[str, str], ...] = ()
    values: tuple[str, str] | None = None
    #: What the code gives divided by what the formula gives, where that is the same everywhere.
    factor: str | None = None
    points: int = 0
    #: What the code computes on that way.
    code: tuple[str, ...] = ()
    #: Parts of the formula or the code that were too small to count at any of the inputs.
    unseen: tuple[str, ...] = ()
    #: What the code works out itself, the formula speaks of and no other equation explains.
    rests: tuple[str, ...] = ()
    #: For one that explains a letter, the line of an equation that holds with it.
    used_in: int | None = None
    #: The argument on its left. What the code works out is then on its right.
    given: str = ""
    #: The quantity inside of the function that it is about, where that is not what is returned.
    inner: str = ""
    #: The question to ``ykn read`` about it, unless one of its names has no name in the code.
    asks: Question | None = None
    #: Whether it was derived by exact algebra as well; None where that was not tried.
    derived: bool | None = None


@dataclass(frozen=True, slots=True)
class Documented:
    """A function whose docstring has equations.

    ``verdict`` is ``same``, ``near``, ``units`` or ``partly`` (only on some ways through the
    function) for one that computes what its docstring says, ``differs``, or ``open`` with a
    ``reason``. For a function whose code is not read it is ``unread``.
    """

    symbol: str
    path: str
    line: int
    verdict: str
    equations: tuple[Equation, ...] = ()
    reason: str = ""
    #: The lists whose length nobody says, with the lengths for which the code was read.
    lengths: str = ""
    #: Arguments that were taken as inputs although their default is None.
    free: tuple[str, ...] = ()
    #: Those that were left at a default which is no number: ``edition='10E'``, ``mu_w=None``.
    chosen: tuple[tuple[str, str], ...] = ()
    #: What was taken for granted when the code was read, with its line.
    granted: tuple[str, ...] = ()
    #: The names of all quantities that the equations speak of.
    names: tuple[str, ...] = ()
    #: What some of them turned out to be: ``epsilon`` is ``voidage``.
    learnt: tuple[tuple[str, str], ...] = ()
    #: How many ways there are through the function, and on how many of them no input was found.
    ways: int = 0
    unseen: int = 0
    #: Whether only a part of the code is read, and what is not: its text, line and the reason.
    partly: bool = False
    unread: tuple[tuple[str, int, str], ...] = ()

    @property
    def too_small(self) -> tuple[str, ...]:
        """Terms that could be anything, and what holds would still hold at these inputs."""
        said = (term for own in self.equations if own.verdict in HOLDS for term in own.unseen)
        return tuple(dict.fromkeys(said))

    @property
    def rests(self) -> tuple[str, ...]:
        """Quantities of the code on which its agreement rests, and that nobody explains."""
        said = (name for own in self.equations if own.verdict in HOLDS for name in own.rests)
        return tuple(dict.fromkeys(said)) if self.verdict in (*HOLDS, "partly") else ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "path": self.path,
            "line": self.line,
            "verdict": self.verdict,
            "reason": self.reason or None,
            "read_for": self.lengths or None,
            "ways": {"all": self.ways, "without_an_input": self.unseen},
            "read_in_part": self.partly,
            "not_read": [{"text": t, "line": n, "why": why} for t, n, why in self.unread],
            "free": list(self.free),
            "read_with": dict(self.chosen),
            "taken_for_granted": list(self.granted),
            "equations": [
                {
                    "text": e.text,
                    "line": e.line,
                    "verdict": e.verdict,
                    "note": e.note or None,
                    "when": e.when or None,
                    "at": dict(e.at) or None,
                    "code_gives": e.values[0] if e.values else None,
                    "formula_gives": e.values[1] if e.values else None,
                    "factor": e.factor,
                    "points": e.points,
                    "code": list(e.code),
                    "not_seen": list(e.unseen),
                    "rests_on": list(e.rests),
                    "used_in": e.used_in,
                    "left_is_given": bool(e.given),
                    "about": e.inner or None,
                    # ykn read --is needs all of a function
                    "asks": e.asks.to_dict() if e.asks is not None and not self.partly else None,
                    "derived": e.derived,
                }
                for e in self.equations
            ],
        }


@dataclass(frozen=True, slots=True)
class Said:
    """An equation of a docstring in all ways to read it, and where it stands."""

    text: Written
    own: tuple[Formula, ...]
    #: Whether two equations were made into this one.
    joined: bool = False

    @property
    def left(self) -> str:
        """What stands on its left: ``s^2 = a`` and ``s^2 = b`` are two equations for ``s^2``."""
        left = self.own[0].left
        return in_plain(left) if left is not None else ""

    @property
    def case(self) -> bool:
        """Whether it says for which inputs it is meant."""
        return bool(self.own[0].case)


def says_nothing(formula: Formula) -> bool:
    """``n = 0`` and ``p = q``: a value or another name, and no formula."""
    return constant(formula.right) is not None or formula.right.kind == "name"


def judged(
    reading: Reading,
    found: Sequence[Said],
    first_line: int,
    returned: Sequence[str],
    defaults: Mapping[str, Fraction],
    shared: Shared,
) -> Documented:
    """The equations of a docstring against every way through the function."""
    ways = list(reading.returning())
    shared.beside = [one.text.beside for one in found]

    def once() -> Documented:
        judge = _Judge(reading, found, first_line, len(ways))
        for way in ways:
            checker = Checker(reading, way, [one.own for one in found], returned, defaults, shared)
            if len(ways) == 1 or checker.reached():
                judge.look_at(checker)
            else:  # no input was found that goes this way
                judge.others.append((checker, {}))
        return judge.answer(shared)

    first, known = once(), dict(shared.learnt)
    if len(ways) == 1 or not known or first.verdict not in ("open", "partly"):
        return first
    again = once()  # what a name means can have come out on the last of the ways only
    return max(first, again, key=lambda own: RANK.index(own.verdict))


class _Judge:
    """What is known of each equation, after some of the ways through the function."""

    def __init__(self, reading: Reading, found: Sequence[Said], first_line: int, ways: int) -> None:
        self.reading, self.found, self.first_line = reading, found, first_line
        self.ways = ways
        #: The best answer about each equation, how good it is, and what came out there.
        self.out: dict[int, Equation] = {}
        self._ranks: dict[int, tuple[int, bool, int]] = {}
        self._rests: dict[int, tuple[str, ...]] = {}
        #: The way on which it was found, and what was tried there.
        self._ways: dict[int, tuple[Checker, Tried]] = {}
        #: All ways, with what came of each equation on them.
        self.others: list[tuple[Checker, Mapping[int, Tried]]] = []
        #: The equations that say what the function returns, and of these the ones with the name
        #: of one of several results.
        self.asked: set[int] = set()
        self.named: set[int] = set()
        #: Those that are wrong on a way that they are meant for.
        self.broken: dict[int, tuple[Equation, Checker, Tried]] = {}
        #: For an equation that explains a letter the one that holds with it.
        self.explains: dict[int, int] = {}
        #: The ways that were looked at, and those on which an equation holds.
        self.met = self.covered = 0
        #: Those on which one of several results is what the docstring says, and another is not.
        self.in_part = 0
        #: For each way on which none holds the equations that have no value there, and those that
        #: give 0 as the code does: sign(x)*x^2 for x = 0.
        self.void: list[tuple[set[int], set[int]]] = []
        #: The ways on which it gives something that is no number: None, or infinity.
        self.blank = 0
        #: Whether one of them gives more than a number, and the least that was found on any.
        self.firm, self.least = False, "same"
        #: Whether a part of what is returned is not read.
        self.unread = False
        #: The equations that say how another quantity follows from what is returned.
        self.through: set[int] = set()
        #: Quantities of the code on which all that holds rests, and what is said of them does not.
        self.shaky: dict[str, None] = {}

    def look_at(self, checker: Checker) -> None:
        """One more way through the function."""
        self.met += 1
        best, each = "open", dict[str, str]()
        fitting: list[Formula] = []
        wrong: dict[int, tuple[Equation, Checker, Tried]] = {}
        taken: dict[int, Tried] = {}
        fits: dict[int, Tried] = {}
        every: dict[int, Tried] = {}
        void: set[int] = set()
        way = checker.scope.way
        steps = checker.scope.reading.steps
        nameless = any(unread_text(steps[step].name) for _, step in checker.scope.results)
        self.unread |= bool(way.missing or way.elsewhere or nameless)
        when = way.when if self.ways > 1 else ""
        for k in checker.in_order():
            tried, one = checker.check(k), self.found[k]
            every[k] = tried
            if one.joined and (not tried.about or tried.verdict in ("open", "aside")):
                continue  # the code has no part in it
            code = _code(way, tried.against)
            equation = _equation(one, tried, self.first_line + one.text.line, when, code)
            if checker.of_another(k) and not tried.given and len(tried.against) == 1:
                inside = {step: name for name, step in checker.scope.inside.items()}
                equation = replace(equation, inner=inside.get(tried.against[0], ""))
            if checker.asks_for_result(k):
                self.asked.add(k)
                self.named |= {k} if checker.names_one_of_several(k) else set()
                if not one.joined and tried.note != BOTH_ZERO:  # which is neither right nor wrong
                    left = one.left or equation.text
                    each[left] = max(each.get(left, "open"), equation.verdict, key=ORDER.index)
            if tried.about:
                best = max(best, tried.verdict, key=ORDER.index)
                if checker.of_another(k):  # dP stands in it, and f_p is on its left
                    self.asked.add(k)
            if checker.by_the_result(k, tried):
                self.through.add(k)
            if tried.about and tried.verdict in HOLDS and tried.formula is not None:
                fitting.append(tried.formula)
                fits[k] = tried
            if self._better(checker, k, equation, tried):
                taken[k] = tried
            if tried.note == NO_VALUE:
                void.add(k)
            if equation.verdict == "differs" and one.case:
                wrong[k] = equation, checker, tried
        self.others.append((checker, every))
        doubtful = _doubtful(checker, every)
        self._rests |= _unexplained(checker, taken, doubtful)
        self._explained_in(taken)
        if best == "differs":  # it is said for just these inputs, and nothing else is
            self.broken = {**wrong, **self.broken}
        if len(way.results) > 1 and best in HOLDS:  # one right number says nothing of the others
            best = min([best, *each.values()], key=ORDER.index)
            self.in_part += best not in HOLDS
        if best in HOLDS:
            names = {step: name for name, step in checker.scope.inside.items()}
            # what one of them is said to be can have been understood after it was needed
            clear = {self.found[k].left for k, own in every.items() if own.verdict in HOLDS}
            unsaid = {k: {*own.unsaid} - clear for k, own in fits.items()}
            if fits and all(
                unsaid[k] or _rests_on(checker, k, own) & doubtful for k, own in fits.items()
            ):
                unsure = {name for own in unsaid.values() for name in own}
                unsure = unsure or {names[i] for i in checker.doubtful & {*names}}
                self.shaky |= dict.fromkeys(sorted(unsure))
            self.covered += 1
            self.firm |= not self._guards(checker, fitting)
            self.least = min(self.least, best, key=RANK.index)
        elif not way.results and not way.elsewhere and not self.unread:
            self.blank += 1
        else:
            self.void.append((void, {k for k, own in every.items() if own.note == BOTH_ZERO}))

    def _better(self, checker: Checker, k: int, equation: Equation, tried: Tried) -> bool:
        """Keep what was found on this way, if it says more than what is known already.

        Of the ways on which an equation does not hold that one counts that is most like it.
        """
        rank = ORDER.index(equation.verdict), bool(tried.open), checker.in_common(k)
        held = [tried.formula] if tried.formula is not None else []
        if tried.about and tried.verdict in HOLDS and self._guards(checker, held):
            rank = 0, False, 0  # what it says on the other ways counts
        if k in self.out and rank <= self._ranks[k]:
            return False
        self.out[k], self._ranks[k], self._ways[k] = equation, rank, (checker, tried)
        return True

    def _guards(self, checker: Checker, held: Sequence[Formula]) -> bool:
        """Whether a way gives a number whatever the input is, and no formula says so."""
        scope = checker.scope
        if any(scope.moves(step) for _, step in scope.results):
            return False
        return all(formula.right.names() - {"pi"} for formula in held)

    def _explained_in(self, taken: Mapping[int, Tried]) -> None:
        """Remember which equations were needed to see that another one holds."""
        place = {own: k for k, one in enumerate(self.found) for own in one.own}
        written = {one.own[0].text: k for k, one in enumerate(self.found)}
        for k, tried in taken.items():
            if tried.verdict not in HOLDS:
                continue
            needed = {own for each in tried.explains.values() for own in each}
            functions = {text for own in (self.found[k].own[0], *needed) for text in own.uses}
            for other in (*map(place.__getitem__, needed), *map(written.get, functions)):
                if other is not None:
                    self.explains.setdefault(other, k)

    # --- all ways together -----------------------------------------------------------------------

    def answer(self, shared: Shared) -> Documented:
        """What can be said of the function."""
        # a case that holds on another way is right, and this way is one that nobody mentioned
        holding = {k for k, own in self.out.items() if own.verdict in (*HOLDS, "partly")}
        for k, (wrong, checker, tried) in self.broken.items():
            if k not in holding:
                self.out[k], self._ways[k] = wrong, (checker, tried)
        # f = 64/Re and f = 2*D*dP/(L*rho*v^2) are put together for the function that gives dP
        for k in [k for k in self.out if self.found[k].joined and holding - {k}]:
            if k not in holding:
                del self.out[k]
        self._put_aside(holding - self.through)
        self._leave_open(shared)
        for k, own in self.out.items():
            if own.verdict != "differs":
                continue
            checker, tried = self._ways[k]
            if why := self._not_followed(k):
                self.out[k] = replace(own, verdict="open", note=why, at=(), values=None)
            elif name := checker.kept_as(k, tried):
                note = f"in the code that is {name}, and {self.found[k].left} is something else"
                self.out[k] = Equation(own.text, own.line, "aside", note, own.when)
            else:
                asked = [unread_text(text) for text, *_ in checker.scope.way.open]
                other = f"with another answer to {in_words(asked)} it does not hold either"
                note = joined(own.note, checker.by_tens(k), other if self._fails_too(k) else "")
                self.out[k] = replace(own, note=note)
        shown = tuple(replace(self.out[k], rests=self._rests.get(k, ())) for k in sorted(self.out))
        verdict, reason = self._verdict(shown, whole=not shared.unread)
        if self.in_part and verdict not in HOLDS and any(own.verdict in HOLDS for own in shown):
            verdict, reason = "partly", self._how_many_hold(shown)
        if any(own.verdict == "differs" for own in shown):  # whatever holds besides it
            verdict, reason = "differs", ""
        reading, arguments = self.reading, {name for name, _ in self.reading.arguments}
        names = {name for one in self.found for name in names_in(one.own[0])}
        cases = [case for one in self.found for case in one.own[0].case]
        names |= {name for a, _, b in cases for name in a.names() | b.names()}
        learnt = {(name, own) for name, own in shared.learnt.items() if own in arguments}
        return Documented(
            reading.symbol,
            reading.path,
            reading.line,
            verdict,
            shown,
            reason,
            reading.for_lengths if reading.lengthened else "",
            chosen=reading.defaults,
            granted=tuple(reading.granted),
            names=tuple(sorted(names)),
            learnt=tuple(sorted(learnt)),
            ways=self.ways,
            unseen=self.ways - self.met,
            partly=reading.partly,
            unread=tuple(reading.unread) if reading.partly else (),
        )

    def _put_aside(self, holding: Collection[int]) -> None:
        """Equations that do not hold, and are not said to.

        Another formula for the same name as one of those that hold is meant for something else,
        unless it says itself for which inputs it is, or that it is equal: ``Pe = V*L/a = Re*Pr``.
        """
        right = {self.found[k].left for k in holding}
        chains = {(self.found[k].left, id(self.found[k].text)) for k in holding}
        # A = a*b is what the code gives on every way, and P = 2*(a + b) stands beside it
        settled = self.firm and self.covered + self.blank == self.met
        for k, own in self.out.items():
            one = self.found[k]
            sure = one.case and k in self.asked - self.named
            sure = sure or (not one.case and (one.left, id(one.text)) in chains)
            if own.verdict == "differs" and one.left and one.left in right and not sure:
                note = f"{_ANOTHER} {one.left}"
                self.out[k] = Equation(own.text, own.line, "aside", note, own.when)
            elif own.verdict == "differs" and settled and (name := self._of_its_own(k, holding)):
                note = f"{_ANOTHER_ONE}, and nothing says that {name} is the same"
                self.out[k] = Equation(own.text, own.line, "aside", note, own.when)
            elif own.verdict in ("open", "aside", "differs") and k in self.explains:
                # where it differs the code has the name for something else, and gets the same
                line = self.out[self.explains[k]].line
                self.out[k] = replace(own, verdict="aside", note="", used_in=line)

    def _of_its_own(self, k: int, holding: Collection[int]) -> str:
        """The name on its left, if neither the code nor what holds gives it to what is returned."""
        checker = self._ways[k][0]
        names = checker.calls_it(k)
        others = {name for j in holding for name in self._ways[j][0].calls_it(j)}
        if k not in self.asked - self.named or names & others or checker.names_the_result(k):
            return ""
        return min(names, default="")

    def _leave_open(self, shared: Shared) -> None:
        """Equations that explain a letter of another one which is not compared.

        A variable of the code can have the name of the letter and mean something else, as long as
        what is returned is right. That only the other equation could show.
        """
        for k, own in self.out.items():
            name = self.found[k].left
            if own.verdict != "differs" or not own.inner or not name:
                continue
            uses = [j for j in self.out if j != k and name in self.found[j].own[0].right.names()]
            if any(self.out[j].verdict in (*HOLDS, "partly") for j in uses):
                continue  # there it has the same meaning
            used = re.compile(rf"=.*(?<![A-Za-z\\]){re.escape(name)}(?![A-Za-z0-9_])")
            unread = any(used.search(text) for text in shared.unread)
            if unread or any(self.out[j].verdict == "open" for j in uses):
                note = f"what has {name} in it is not compared, and in the code {name} differs"
                self.out[k] = Equation(own.text, own.line, "aside", note, own.when)

    def _fails_too(self, k: int) -> bool:
        """Whether an equation fails on a way as well that only another answer leads to."""
        checker, tried = self._ways[k]
        point = tried.impossible or (tried.shown[0] if tried.shown is not None else None)
        return point is not None and any(
            other.fails_at(k, every.get(k, Tried()), point)
            for other, every in self.others
            if other.scope.way.open != checker.scope.way.open
        )

    def _not_followed(self, k: int) -> str:
        """Why the code may do something else at the input where an equation fails; or nothing.

        Of a condition that is not read both answers are followed, and nobody knows which one is
        right for an input. What fails there on every way that the input can go is wrong.
        """
        (checker, tried), own = self._ways[k], self._ways[k][0].scope.way
        if own.missing and not checker.knows(k):
            return f"{own.missing[0]} of what it returns is not read"
        if own.elsewhere:
            return f"line {own.elsewhere[0]} can return something else, and that is not followed"
        if around := [text for text, *_ in own.unread if text.startswith("@")]:
            return f"{in_words(around)} may change what it returns, and is not read"
        point = tried.impossible or (tried.shown[0] if tried.shown is not None else None)
        for other, every in self.others:
            way = other.scope.way
            if other is checker or way.open == own.open or point is None:
                continue
            if checker.of_another(k) and not other.of_another(k):
                continue  # it is about a quantity that only this way works out
            if other.fails_at(k, every.get(k, Tried()), point) is False:
                answers = {text: holds for text, holds, _ in way.open}
                asked = [text for text, holds, _ in own.open if answers.get(text) is not holds]
                return f"{in_words(list(map(unread_text, asked[:2])))} decides, and is not read"
        return ""

    def _verdict(self, equations: Sequence[Equation], *, whole: bool) -> tuple[str, str]:
        """What can be said of a function; ``whole`` is whether its docstring is read to the end."""
        if not self.met:
            return "open", "no input was found for which it returns something"
        # T >= Tc gives 0, and any formula that begins with a factor does the same
        covered = self.covered if self.firm else 0
        holding = {k for k, own in self.out.items() if own.verdict in HOLDS and k in self.asked}
        void = zero = 0
        for no_value, both_zero in self.void if covered else ():
            if no_value & holding:
                void += 1
            elif both_zero & holding:
                zero += 1
        if covered and covered + void + zero + self.blank == self.met:
            if any(self.out[k].note == BOTH_ZERO for k in self.asked & self.out.keys()):
                return "partly", self._how_many_hold(equations)
            if self.unread:
                return "partly", "a part of what it returns is not read"
            if self.shaky:
                named = f"{in_words([*self.shaky])} {'is' if len(self.shaky) == 1 else 'are'}"
                said = f"what {named} in the code is not what is said about it, or not compared"
                return "partly", said
            notes = [f"on {void} of its {self.ways} ways the formula has no value"] if void else []
            if zero:
                notes.append(f"on {zero} of its {self.ways} ways both sides are 0")
            if self.blank:
                notes.append(f"on {self.blank} of its {self.ways} ways it gives no number")
            if left := self.ways - self.met:
                notes.append(f"no input was found for {left} of its {self.ways} ways")
            return self.least, joined(*notes)
        if covered:
            return "partly", f"on {covered} of the {self.met} ways through the function"
        if held := [e.note for e in equations if e.verdict == "partly"]:
            return "partly", held[0]
        main = [own for k, own in sorted(self.out.items()) if k in self.asked]
        opened = [e for e in main if e.verdict == "open"]
        if not opened and any(e.verdict == "differs" for e in main):
            return "differs", ""
        found = [e.verdict for e in equations if e.verdict in HOLDS]
        if found and not main:
            what = "it says what something inside of the function is, and not what is returned"
            if any(
                e.verdict in ("open", "aside")
                and e.used_in is None
                and not e.note.startswith(_ANOTHER)
                for e in equations
            ):
                return "partly", self._how_many_hold(equations)
            if not whole:
                return "partly", f"{what}, and not everything in it is read"
            return min(found, key=RANK.index), what
        notes = [e.note for e in (*opened, *main, *equations) if e.note]
        return "open", notes[0] if notes else "nothing in it is about what is returned"

    def _how_many_hold(self, equations: Sequence[Equation]) -> str:
        held = sum(own.verdict in HOLDS for own in equations)
        if held < len(equations):
            return f"{held} of its {len(equations)} equations hold"
        return f"all of its equations hold on {self.covered} of the {self.met} ways"


def _rests_on(checker: Checker, k: int, tried: Tried) -> set[int]:
    """The quantities that the code works out and with which an equation holds."""
    inner = checker.inner(tried)
    if checker.by_the_result(k, tried):  # and then the one on its left is one of them
        inner |= {*tried.against} & {*checker.scope.inside.values()}
    return inner


def _doubtful(checker: Checker, every: Mapping[int, Tried]) -> set[int]:
    """The quantities of the code of which nothing that is said is seen to hold.

    With them go those that are said to follow from one of them, and from nothing else.
    """
    out = set(checker.doubtful)
    explained: dict[int, list[set[int]]] = {}
    for k, tried in every.items():
        if tried.verdict in HOLDS and checker.of_another(k) and not checker.by_the_result(k, tried):
            for step in tried.against:
                explained.setdefault(step, []).append(checker.inner(tried))
    while more := {
        i for i, each in explained.items() if i not in out and all(e & out for e in each)
    }:
        out |= more
    return out


def _unexplained(
    checker: Checker, taken: Mapping[int, Tried], doubtful: set[int]
) -> dict[int, tuple[str, ...]]:
    """For each equation that holds the quantities of the code in it that no other one explains."""
    names = {step: name for name, step in checker.scope.inside.items()}
    holding = {k: tried for k, tried in taken.items() if tried.verdict in HOLDS}
    said = checker.in_other_units() | doubtful
    for k, tried in holding.items():
        inner = checker.inner(tried)
        if checker.of_another(k) and not checker.by_the_result(k, tried):
            said |= inner if tried.given and len(inner) == 1 else {*tried.against}
    return {
        k: tuple(sorted(names[i] for i in _rests_on(checker, k, tried) - said - tried.answered))
        for k, tried in holding.items()
    }


def _code(way: Way, against: Sequence[int]) -> tuple[str, ...]:
    """What the code computes; of several results the one that was looked at stands last."""
    lines = {name: f"{name} = {formula}" for name, formula in way.definitions}
    lines |= {r.name: f"{r.name} = {r.formula}" for r in way.results if r.name not in lines}
    asked = [r.name for r in way.results if [r.step] == [*against]][:1]
    rest = [text for name, text in lines.items() if name not in asked]
    return (*rest, *(lines[name] for name in asked))


def _equation(one: Said, tried: Tried, line: int, when: str, code: tuple[str, ...]) -> Equation:
    note = tried.note
    if tried.verdict == "open" and tried.open:
        why = "is not given in this call" if tried.left_out else "is no name of the code"
        note = f"{tried.open} {why}"
    factor = None
    if tried.verdict == "differs" and tried.in_step and tried.ratios[0]:
        factor = familiar(tried.ratios[0])
    shown = tried.verdict in ("differs", "near", "partly")
    whole = one.own[0].part or one.own[0].text or one.text.text
    return Equation(
        whole if len(whole) <= 300 else whole[:300] + "...",
        line,
        tried.verdict,
        note,
        when,
        tried.at if shown else (),
        tried.values if shown else None,
        factor,
        tried.points,
        code,
        unseen=tried.unseen,
        asks=tried.asks,
        given=tried.given,
    )
