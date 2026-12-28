"""What a docstring says that a function computes, against what its code computes (ADR-0055).

A scientific library has its specification in its docstrings: the formula of the paper stands
above the code that is to compute it. Nobody compares the two when either of them changes. Here
the formulas are read as people write them (:mod:`ykn.reading.books`), the code is read as steps,
and both are worked out in forty digits at random inputs. One input at which they differ is shown.

What is said is no more than that: the two agree, or they do not. Which of them is right the
source does not say, and a formula in a docstring is no independent witness, since the author of
the code wrote it. A name of the formula has to be a name of the code. Where it is not, the
question stays open, unless one argument that nobody mentioned makes the two agree at every input;
then the answer names it. That a formula differs is said only where it is surely about what the
function returns.
"""

from __future__ import annotations

import ast
import inspect
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations, islice, product
from typing import Any, Final

from ykn._core.text import in_words
from ykn.catalog.calls import CallIndex
from ykn.reading.books import Applied, Formula, NotRead, applied_in, readings
from ykn.reading.compare import Comparison, compare
from ykn.reading.enough import in_which_calls, smallest_sets
from ykn.reading.equations import MOST_WORK, WHERE_POSITIVE, Shared
from ykn.reading.function import LENGTHS, Reading, read
from ykn.reading.interpreter import Interpreter
from ykn.reading.meanings import Scope, asked_for
from ykn.reading.names import Names, Thing
from ykn.reading.points import constant
from ykn.reading.prose import (
    Written,
    described_in,
    examples_in,
    percent_in,
    quoted_in,
    returned_by,
    written_in,
)
from ykn.reading.question import Question
from ykn.reading.tried import HOLDS, joined
from ykn.reading.values import Unreadable
from ykn.reading.vectors import Mismatch
from ykn.reading.verdicts import RANK, Documented, Equation, Said, judged, says_nothing

__all__ = [
    "Documented",
    "Equation",
    "arguments_of",
    "check",
    "derived",
    "docstring_of",
    "has_formula",
    "of_function",
]

_FUNCTION: Final = (ast.FunctionDef, ast.AsyncFunctionDef)
#: What Python makes of ``\\text``, ``\\times``, ``\\nu`` and ``\\nabla`` in a text that is not raw.
_A_TAB: Final = re.compile(
    r"\t(?=(?:ext(?:bf|it|rm|sf|tt|style|normal)?|imes|heta|au|anh?|ilde|o|op|frac|riangle|herefore)"
    r"(?![A-Za-z]))"
)
_NEW_LINE: Final = re.compile(r"\n(?=(?:abla|u|eq|eg|onumber)(?![A-Za-z]))")
#: Why a text is not read that has an equals sign in it and is no equation.
_NO_EQUATION: Final = ("there is no equation in it", "it is an approximation", "it is a range")
#: The lengths that are tried for a list whose length nobody says.
_LENGTHS: Final = LENGTHS[:3]
#: Those with which an agreement is tried again.
_FURTHER: Final = (4, 5, 2)

#: How many pairs of equations are put together, and how many ways to read the two of one.
_MOST_PAIRS: Final = 12
#: How many other values of arguments are tried before a formula is called wrong.
_MOST_CHOICES: Final = 6
_MOST: Final = 48


# --- a function ----------------------------------------------------------------------------------


def docstring_of(node: ast.stmt) -> tuple[str, int] | None:
    """The docstring of a function without its indentation, and the line where it begins."""
    first = node.body[0] if isinstance(node, _FUNCTION) and node.body else None
    if not isinstance(first, ast.Expr) or not isinstance(first.value, ast.Constant):
        return None
    text = first.value.value
    if not isinstance(text, str):
        return None
    blank = text[: len(text) - len(text.lstrip())]
    return inspect.cleandoc(_restored(text)), first.value.lineno + blank.count("\n")


def _restored(text: str) -> str:
    """LaTeX in which Python read ``\\t`` as a tab and ``\\n`` as the end of a line.

    The others that it reads so are found where a formula is; these two would be blank space there.
    """
    text = _A_TAB.sub(r"\\t", text)
    others = _NEW_LINE.sub("", text).split("\n")[1:]
    if any(line.strip() and not line[0].isspace() for line in others):
        return text  # its lines begin where they like
    return _NEW_LINE.sub(r"\\n", text)


def has_formula(node: ast.stmt) -> bool:
    """Whether the docstring of a function has an equation that says more than ``n = 3``."""
    said = docstring_of(node)
    if said is None or "=" not in said[0]:
        return False
    # behind a number only what the code knows is a quantity: 1/2 rho v^2, and 1/2 of it
    named = (own for own in ast.walk(node) if isinstance(own, ast.Name))
    own = {name.id for name in named if isinstance(name.ctx, ast.Store)}
    find = Names(dict.fromkeys([*arguments_of(node), *own], 0), None, described_in(said[0])).find

    known = _Known(lambda name: bool(find(name)), lambda name: False)
    texts = written_in(said[0])
    found = (own[0] for text in texts for own in _read(text, known))
    return any(not says_nothing(formula) for formula in found) or any(
        _not_read(text, known) for text in texts
    )


def arguments_of(node: ast.stmt) -> list[str]:
    """The names of the arguments of a function."""
    if not isinstance(node, _FUNCTION):
        return []
    given = node.args
    return [own.arg for own in (*given.posonlyargs, *given.args, *given.kwonlyargs)]


def of_function(
    index: CallIndex,
    symbol: str,
    *,
    work: int = MOST_WORK,
    customs: Mapping[str, tuple[str, int]] | None = None,
) -> Documented | None:
    """The formulas in the docstring of a function against its code; ``None`` if it has none.

    The verdict is ``unread`` for a function that is not read, with the reason. ``work`` is the
    number of inputs at which the two are worked out at most, over all ways to understand them.
    ``customs`` says what other functions mean by a name that this one does not have
    (:class:`ykn.reading.customs.Customs`).
    """
    definition = index.definition(symbol)
    node = definition.nodes[0] if definition is not None else None
    said = docstring_of(node) if node is not None else None
    if definition is None or node is None or said is None or not has_formula(node):
        return None

    symbol, path, text = definition.symbol, definition.path, said
    partly = gap = False

    def checked(lengths: Sequence[int]) -> Documented | None:
        nonlocal gap

        def again(free: Sequence[str], known: Mapping[str, object]) -> Reading | None:
            try:
                return read(index, symbol, lengths=lengths, free=free, known=known, partly=partly)
            except Unreadable:
                return None

        found = read(index, symbol, lengths=lengths, partly=partly)
        gap = bool(found.missing)
        defaults = Interpreter(index).default_numbers(symbol)
        options: Any = {"defaults": defaults, "again": again, "work": work}
        options["examples"] = examples_in(text[0], symbol.rpartition(".")[2], arguments_of(node))
        inside = (n for n in ast.walk(node) if isinstance(n, _FUNCTION) and n is not node)
        options["functions"] = [own.name for own in inside]
        options["choices"] = _choices(node, text[0], found.defaults)
        return check(found, *text, **options, customs=customs or {})

    first = refused = None
    try:
        first = checked(_LENGTHS)
    except Unreadable as exc:
        refused = exc
    if refused is not None or (gap and first is not None and first.verdict in ("open", "differs")):
        partly = True  # what cannot be read stands for any number then
        try:
            second = checked(_LENGTHS)
        except Unreadable:
            second = None
        partly = first is None or (second is not None and second.verdict not in ("open", "unread"))
        first = second if partly else first
        if first is None and refused is not None:
            where = f" ({refused.path}:{refused.line})" if refused.path not in ("", path) else ""
            return Documented(
                *(symbol, path, node.lineno, "unread"), reason=f"{refused.reason}{where}"
            )
    if first is None or not first.lengths or first.verdict not in (*HOLDS, "partly"):
        return first
    for length in _FURTHER:  # sum(x)/3 is the mean of three numbers, and of no others
        try:
            second = checked((length,))
        except Unreadable:
            continue
        if second is None or second.verdict == "open" or second.lengths == first.lengths:
            continue
        if second.verdict == "differs":
            return replace(second, reason=f"for {first.lengths} it computes it")
        return replace(first, lengths=f"{first.lengths}, and again for {second.lengths}")
    return first


def derived(index: CallIndex, found: Documented) -> Documented:
    """The same answer, where what holds at random inputs is looked for in exact algebra as well.

    That can take seconds. Where nothing is found, nothing is lost: the two still agree. But an
    input at which they do not can come out as well, and then the note of the equation has it.
    """
    out = []
    for own in found.equations:
        if own.verdict in ("same", "units") and own.asks is not None:
            own = _in_algebra(index, found, own, own.asks)
        out.append(own)
    return replace(found, equations=tuple(out))


def _in_algebra(index: CallIndex, found: Documented, own: Equation, asks: Question) -> Equation:
    answers = _answers(index, found, own, asks)
    wrong = next((a for a in answers if a.values is not None), None)
    if wrong is not None and not wrong.note:
        # a formula about lengths and pressures says nothing about negative ones
        more = tuple(f"{name} > 0" for name, _ in wrong.at)
        among = replace(asks, where=(*asks.where, *more))
        again = _answers(index, found, own, among)
        if again and all(a.verdict == "same" for a in again):
            note = joined(own.note, WHERE_POSITIVE)
            return replace(own, note=note, asks=among, derived=True)
        wrong = next((a for a in again if a.values is not None), wrong)
    if wrong is not None:
        note = wrong.note
        if not note:
            at = ", ".join(f"{name} = {value}" for name, value in wrong.at)
            code, formula = wrong.values or ("", "")
            note = f"not at every input: at {at} the code gives {code}, the formula {formula}"
        return replace(own, note=joined(own.note, note), derived=False)
    return replace(own, derived=bool(answers) and all(a.verdict == "same" for a in answers))


def _answers(
    index: CallIndex, found: Documented, own: Equation, asks: Question
) -> list[Comparison]:
    """What exact algebra says to a question about an equation; nothing if it cannot be asked."""
    options: Any = {"known": {name: ast.literal_eval(text) for name, text in asks.given}}
    options |= {"lengths": _LENGTHS, "free": found.free, "partly": found.partly}
    try:
        reading = read(index, found.symbol, **options)
        answers = compare(reading, asks.formula, where=asks.where, from_a_book=True)
    except (Mismatch, Unreadable, ValueError):
        return []
    return [answer for answer in answers if own.when in ("", answer.when)]


#: The function read again: with these arguments as inputs although their default is None, and
#: with these values for others.
Again = Callable[[Sequence[str], Mapping[str, object]], Reading | None]


def check(
    reading: Reading,
    docstring: str,
    first_line: int,
    *,
    defaults: Mapping[str, Fraction] | None = None,
    again: Again | None = None,
    work: int = MOST_WORK,
    customs: Mapping[str, tuple[str, int]] | None = None,
    examples: Sequence[Mapping[str, Fraction]] = (),
    functions: Sequence[str] = (),
    choices: Sequence[tuple[str, object]] = (),
) -> Documented | None:
    """The equations of a docstring against the code below it; ``None`` if it has none.

    ``first_line`` is the line of the file on which the docstring begins, ``defaults`` has the
    arguments that have a number without being given. A formula can speak of an argument that
    nobody has to give, and a function can ask for one of two; ``again`` reads it for that. It
    can also be meant for one of the ``choices``, other values of an argument than the default.
    """
    said: Any = {"customs": customs or {}, "examples": examples, "functions": functions}
    left = work

    def answer(reading: Reading, free: Sequence[str] = (), wanted: str = "") -> Documented | None:
        nonlocal left
        shared = Shared(left=left, wanted=wanted, **said)
        found = _checked(reading, docstring, first_line, defaults or {}, shared)
        left = shared.left
        return found

    def answer_for_any_choice(
        reading: Reading, free: Sequence[str] = (), wanted: str = ""
    ) -> Documented | None:
        found = answer(reading, free, wanted)
        if found is None or found.verdict != "differs" or again is None:
            return found
        others = []
        for name, value in choices:
            other = again(free, {name: value})
            if other is not None and any(other.returning()):
                own = answer(other, free, wanted)
                others += [_with_choice(own, name, value)] if own is not None else []
        return _for_a_choice(found, others)

    best = answer_for_any_choice(reading)
    if best is None or again is None:
        return best
    calls = _calls(reading, best.names, again)
    several = {name for free in calls for name in free}
    each: list[Documented] = []
    for free, other in calls.items():
        wanted = min(several.difference(free)) if len(several) == len(free) + 1 else ""
        found = answer_for_any_choice(other, free, wanted)
        if found is not None:
            each.append(replace(found, free=free))
    if not each:
        return best
    if len(each) == 1:
        return _with_and_without(best, each[0])
    return _in_every_call(each)


def _choices(
    node: ast.stmt, docstring: str, defaults: Sequence[tuple[str, str]]
) -> list[tuple[str, object]]:
    """Other values for the arguments that choose what is computed.

    They are the texts that the source compares an argument with, or that its description has in
    quotes, and the other one of True and False.
    """
    out: list[tuple[str, object]] = []
    for name, text in defaults:
        try:
            value = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            continue
        if isinstance(value, bool):
            out.append((name, not value))
        elif isinstance(value, str):
            texts = [*_compared_with(node, name), *quoted_in(docstring, name)]
            out += [(name, other) for other in dict.fromkeys(texts) if other != value]
    return out[:_MOST_CHOICES]


def _compared_with(node: ast.stmt, name: str) -> Iterator[str]:
    """The texts that the source compares an argument with."""
    for own in ast.walk(node):
        parts: list[ast.AST] = []
        if isinstance(own, ast.Compare):
            parts = [own.left, *own.comparators]
        elif isinstance(own, ast.Match):
            parts = [own.subject, *(case.pattern for case in own.cases)]
        if any(isinstance(part, ast.Name) and part.id == name for part in parts):
            for part in parts:
                for one in ast.walk(part):
                    if isinstance(one, ast.Constant) and isinstance(one.value, str):
                        yield one.value


def _with_choice(found: Documented, name: str, value: object) -> Documented:
    """The same, and for which value of an argument that is."""
    note, given = f"with {name}={value!r}", (name, repr(value))
    equations = []
    for own in found.equations:
        asks = replace(own.asks, given=(*own.asks.given, given)) if own.asks is not None else None
        equations.append(replace(own, note=joined(own.note, note), asks=asks))
    return replace(found, equations=tuple(equations))


def _for_a_choice(usual: Documented, others: Sequence[Documented]) -> Documented:
    """What is not wrong for one choice is not wrong: it can be meant for that one."""
    better: dict[tuple[int, str], Equation] = {}
    nor: dict[tuple[int, str], list[str]] = {}
    for own in (own for other in others for own in other.equations):
        place = own.line, own.text
        if own.verdict in HOLDS:
            better.setdefault(place, own)
        elif own.verdict == "differs":
            nor.setdefault(place, []).append(own.note.rpartition("; ")[2])
    equations = []
    for own in usual.equations:
        place = own.line, own.text
        if own.verdict == "differs" and place in better:
            own = better[place]
        elif own.verdict == "differs" and place in nor:
            own = replace(own, note=joined(own.note, f"nor does it hold {in_words(nor[place])}"))
        equations.append(own)
    found = replace(usual, equations=tuple(equations))
    if any(own.verdict == "differs" for own in equations):
        return found
    held = [own.verdict for own in equations if own.verdict in HOLDS]
    if all(own.verdict in HOLDS or own.used_in is not None for own in equations):
        return replace(found, verdict=min(held, key=RANK.index))
    return replace(
        found, verdict="partly", reason=f"{len(held)} of its {len(equations)} equations hold"
    )


def _calls(
    reading: Reading, names: Collection[str], again: Again
) -> dict[tuple[str, ...], Reading]:
    """The function read again with arguments that it has and does not ask for.

    ``names`` are those that the formulas speak of. Where nothing has to be given, these are.
    """
    absent = [name for name, text in reading.defaults if text == "None"]
    find = Names(dict.fromkeys(absent, 0)).find
    spoken = {own for name in names for own in find(name)}
    found: dict[tuple[str, ...], Reading | None] = {}

    def returns(some: Collection[str]) -> bool:
        free = _in_place(absent, some)
        if free not in found:
            found[free] = again(free, {})
        other = found[free]
        return other is not None and any(other.returning())

    if any(reading.returning()):
        # a function that wants three of them for its correction does without it if two are given
        calls: list[Collection[str]] = []
        if spoken and returns(spoken) and spoken <= _used(found[_in_place(absent, spoken)]):
            calls = [spoken]
    else:  # what no formula speaks of is left out first
        smallest = smallest_sets(sorted(absent, key=spoken.__contains__), returns)
        more = spoken - {name for one in smallest for name in one}
        calls = [{*one, *more} if more and returns({*one, *more}) else one for one in smallest]
    out = {}
    for call in calls:
        returns(call)
        free = _in_place(absent, call)
        if (other := found[free]) is not None:
            out[free] = other
    return out


def _in_place(names: Sequence[str], some: Collection[str]) -> tuple[str, ...]:
    return tuple(name for name in names if name in some)


def _used(reading: Reading | None) -> set[str]:
    """The arguments on which it depends what a function returns."""
    if reading is None:
        return set()
    steps, ends = reading.steps, list[int]()
    for way in reading.returning():
        ends += [result.step for result in way.results]
        ends += [i for own in way.conditions for i in (own.test.left, own.test.right)]
    seen = {*ends}
    for i in ends:  # it grows while it is gone through
        new = [a for a in dict.fromkeys(steps[i].args) if a not in seen]
        seen.update(new)
        ends.extend(new)
    return {re.split(r"[.\[]", steps[i].name)[0] for i in seen if steps[i].op == "input"}


def _with_and_without(without: Documented, found: Documented) -> Documented:
    """What is said of a function that can be given more arguments than it has to."""
    given = f"with {in_words(found.free)} given"
    if without.verdict not in HOLDS or found.verdict == "differs":
        return max(
            [replace(found, reason=joined(found.reason, given)), without],
            key=lambda own: (own.verdict == "differs" and own.free != (), *_said(own)),
        )
    if found.verdict in HOLDS:
        least = min(without, found, key=_said)
        return replace(least, reason=joined(least.reason, f"{given}, and without"))
    less = "in part" if found.verdict == "partly" else "not compared"
    reason = f"without {in_words(found.free)} given; with that it is {less}"
    return replace(without, reason=joined(without.reason, reason))


def _in_every_call(each: Sequence[Documented]) -> Documented:
    """What is said of a function that asks for one of several arguments, for all of them.

    What is true with ``q`` may be wrong with ``Te``, and that is what counts then.
    """
    names = list(dict.fromkeys(name for own in each for name in own.free))

    def calls(some: Sequence[Documented]) -> str:
        return in_which_calls([own.free for own in some], names)

    wrong = [own for own in each if own.verdict == "differs"]
    holding = [own for own in each if own.verdict in HOLDS]
    if wrong or not holding:
        best = max(wrong or each, key=_said)
        return replace(best, reason=joined(best.reason, calls([best])))
    best = min(holding, key=_said)
    too = [own for own in holding if own is not best]
    reason = [best.reason, calls([best])]
    reason += [f"and so it does {calls(too)}"] if too else []
    for verdict, text in (("partly", "it does in part"), ("open", "it is not compared")):
        if some := [own for own in each if own.verdict == verdict]:
            reason.append(f"{calls(some)} {text}")
    whole = len(holding) == len(each)
    # an equation can be meant for one of the calls: h of q, and h of Te
    elsewhere = {
        (e.line, e.text): replace(e, note=joined(e.note, calls([own])), asks=None)
        for own in reversed(too)
        for e in own.equations
        if e.verdict in HOLDS
    }
    rests: dict[tuple[int, str], list[str]] = {}
    for e in (e for own in holding for e in own.equations):
        rests.setdefault((e.line, e.text), []).extend(e.rests)
    equations = tuple(
        replace(e, rests=tuple(sorted({*rests.get((e.line, e.text), ())})))
        for e in best.equations
        for e in (e if e.verdict in HOLDS else elsewhere.get((e.line, e.text), e),)
    )
    verdict = best.verdict if whole else "partly"
    return replace(best, verdict=verdict, reason=joined(*reason), equations=equations)


def _said(found: Documented) -> tuple[int, int]:
    """How much a check found out: what it says, and about how many equations."""
    return RANK.index(found.verdict), len(found.equations)


def _checked(
    reading: Reading,
    docstring: str,
    first_line: int,
    defaults: Mapping[str, Fraction],
    shared: Shared,
) -> Documented | None:
    texts = written_in(docstring)
    shared.symbols, shared.percent = described_in(docstring), percent_in(docstring)
    known, calls = _known_to(reading, shared.symbols), _calls_of(reading)
    lefts = {
        own[0].left.text
        for text in texts
        for own in _read(text, _Known(known, calls))
        if own[0].left is not None and own[0].left.kind == "name"
        if not _an_example(Said(text, own))
    }
    returned = returned_by(docstring)
    # what the docstring says itself goes before what others mean
    usual = {n: own for n, (own, _) in shared.customs.items() if n not in {*lefts, *returned}}
    renamed = {n: own for n, own in _renamed_in(reading).items() if n not in {*lefts, *returned}}
    shared.renamed = renamed.keys() - shared.symbols.keys()
    shared.symbols = {**usual, **renamed, **shared.symbols}
    known = _known_to(reading, shared.symbols)
    # what the docstring itself speaks of is known to it
    said = Names(dict.fromkeys(sorted({*lefts, *returned}), 0))

    meant = _Known(lambda name: known(name) or bool(said.find(name)), calls)
    applied = _functions_in(texts, meant)
    found = [Said(text, own) for text in texts for own in _read(text, meant, applied)]
    unread = [
        Equation(text.text[:300], first_line + text.line, "open", f"it is not read: {why}")
        for text in texts
        if (why := _not_read(text, _Known(known, calls), applied))
    ]
    shared.unread = [text.text for text in texts if not any(one.text is text for one in found)]
    found = list({one.own[0]: one for one in reversed(found)}.values())[::-1]
    found += _put_together(found, known)
    times = Counter(one.own[0].name for one in found if not _an_example(one))
    more = {one.own[0].text for one in found if not says_nothing(one.own[0])}
    found = [
        one
        for one in found
        if not says_nothing(one.own[0])
        # K = K_1 = 3*f says no more than K = 3*f, and x = 0 something if there is also x = 1
        or (one.own[0].case and not _an_example(one))
        or (one.own[0].text not in more and times[one.own[0].name] > 1 and not _an_example(one))
    ]
    if all(says_nothing(one.own[0]) for one in found):
        place = reading.symbol, reading.path, reading.line
        if not unread:
            return None
        return Documented(*place, "open", tuple(unread), unread[0].note, partly=reading.partly)
    checked = judged(reading, found, first_line, returned, defaults, shared)
    every = sorted([*checked.equations, *unread], key=lambda equation: equation.line)
    return replace(checked, equations=tuple(every))


def _an_example(one: Said) -> bool:
    """Whether a sentence only mentions a value: "exact for the case of s = 1 (a diamond)".

    "For style 0, N = 149" says something.
    """
    return one.text.mentioned and constant(one.own[0].right) is not None


def _put_together(found: Sequence[Said], known: Callable[[str], bool]) -> list[Said]:
    """``f = 64/Re`` and ``f = 2*D*dP/(L*rho*V^2)`` as the one equation that has ``dP`` in it."""
    out: list[Said] = []
    for one, two in combinations(found, 2):
        first, second = one.own[0], two.own[0]
        left = first.left
        if left is None or left.kind != "name" or left != second.left or known(left.text):
            continue
        if first.case or second.case or first.text == second.text:
            continue
        said = f"{first.text} and {second.text}"
        formulas = [
            Formula(a.right, b.right, a.name, said)
            for a, b in islice(product(one.own, two.own), _MOST)
            if a.right.kind != "number"
        ]
        if formulas and len(out) < _MOST_PAIRS:
            out.append(Said(one.text, tuple(formulas), joined=True))
    return out


@dataclass(frozen=True, slots=True)
class _Known:
    """What a name can be: a quantity of the code, or a function that it calls."""

    quantity: Callable[[str], bool]
    calls: Callable[[str], bool]


def _functions_in(texts: Sequence[Written], known: _Known) -> dict[str, Applied]:
    """The functions that a docstring defines itself: ``F(x) = 1 + x``."""
    out: dict[str, Applied] = {}
    for text in texts:
        for own in _read(text, known, out):
            if (found := applied_in(own, latex=text.latex, known=known.quantity)) is not None:
                out.setdefault(*found)
    return out


def _all_in(
    text: Written, known: _Known, applied: Mapping[str, Applied] | None
) -> list[tuple[Formula, ...]]:
    more: dict[str, Any] = {"prose": text.prose, "applied": applied, "calls": known.calls}
    return readings(text.text, latex=text.latex, known=known.quantity, **more)


def _read(
    text: Written, known: _Known, applied: Mapping[str, Applied] | None = None
) -> list[tuple[Formula, ...]]:
    try:
        found = _all_in(text, known, applied)
    except NotRead:
        return []
    if text.under:
        return [tuple(replace(formula, unclear=True) for formula in own) for own in found]
    return found


def _not_read(text: Written, known: _Known, applied: Mapping[str, Applied] | None = None) -> str:
    """Why a formula in LaTeX is not read; empty for one that is, and for what is no equation."""
    if not text.latex:
        return ""
    try:
        _all_in(text, known, applied)
    except NotRead as error:
        return "" if str(error) in _NO_EQUATION else str(error)
    return ""


def _renamed_in(reading: Reading) -> dict[str, str]:
    """What the function calls its inputs, if that is the same on all ways: ``mu0``."""
    short = {source: own for own, source in reading.inputs}
    found: dict[str, set[str]] = {}
    for way in reading.returning():
        for name, source in way.renamed.items():
            own = short.get(source, source.rpartition(".")[2])
            found.setdefault(name, set()).add(own)
    return {name: own for name, (own, *more) in found.items() if not more}


def _calls_of(reading: Reading) -> Callable[[str], bool]:
    """Whether a name is a function that the code calls and nobody looks into."""
    names = Names(dict.fromkeys(asked_for(reading), 0))
    return lambda name: bool(names.find(name))


def _known_to(reading: Reading, symbols: Mapping[str, str]) -> Callable[[str], bool]:
    """Whether a name means something in the code, on any way through it."""
    things: dict[str, Thing] = {}
    for way in reading.returning():
        scope = Scope(reading, way)
        things |= {**scope.steps.things, **scope.inputs.things}
    names = Names(things, None, symbols)
    return lambda name: name == "pi" or bool(names.find(name))
