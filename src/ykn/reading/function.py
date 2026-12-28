"""A function of a project, read: its ways, its formulas, what was taken for granted."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import partial
from typing import Any, Final

from ykn._core.text import in_words
from ykn.catalog.calls import CallIndex
from ykn.reading.formula import Notation, short_name, shown, written
from ykn.reading.interpreter import Called, Guesses, Interpreter, Limits, Outcome
from ykn.reading.partly import Partly
from ykn.reading.values import Unreadable, unread_text
from ykn.reading.when import Bound, in_few_words
from ykn.rounding.program import Program, Step, Test

__all__ = ["LENGTHS", "Called", "Condition", "Reading", "Result", "Way", "read"]

#: How long an array is taken to be when nobody says it, in the order in which that is tried.
LENGTHS: Final = (3, 2, 4, 5, 6, 8)
#: How often another guess about the inputs is tried.
_MOST_GUESSES: Final = 12
_SIGNS: Final = {("<", True): "<", ("<", False): ">=", ("=", True): "=", ("=", False): "!="}


@dataclass(frozen=True, slots=True)
class Condition:
    """A comparison on the way, in words of the source."""

    text: str
    test: Test
    line: int
    #: When it is a comparison with a number: what is compared, how, and with which.
    bound: Bound | None = None


@dataclass(frozen=True, slots=True)
class Result:
    """One number that the function returns."""

    #: Where it is in what is returned: empty for a single number, else ``[0]`` or ``.mu``.
    label: str
    #: What it is called in a formula.
    name: str
    step: int
    formula: str


@dataclass(frozen=True, slots=True)
class Way:
    """One way through the function: when it is taken and what it gives."""

    conditions: tuple[Condition, ...]
    results: tuple[Result, ...]
    #: Names that the formulas use: what each is defined as.
    definitions: tuple[tuple[str, str], ...]
    #: The exception that is raised instead, and its line.
    raises: str = ""
    line: int = 0
    path: str = ""
    #: What was taken for granted, with its line and file.
    assumed: tuple[tuple[str, int, str], ...] = ()
    notation: Notation | None = None
    #: Parts of what is returned that are no number, and what they are: ``(".bound", "True")``.
    others: tuple[tuple[str, str], ...] = ()
    #: Names of the function for numbers that do not depend on the inputs.
    numbers: tuple[tuple[str, Fraction], ...] = ()
    #: The steps that have their name in a function that is called.
    lent: frozenset[int] = frozenset()
    #: Inputs that the function gives a name of its own: ``mu`` for ``prior_mean``.
    renamed: Mapping[str, str] = field(default_factory=dict)
    # Only where the function is read in part:
    #: Conditions that are not read, with whether they hold here and their line.
    open: tuple[tuple[str, bool, int], ...] = ()
    #: What is not read, with its line and the reason. It stands for any number.
    unread: tuple[tuple[str, int, str], ...] = ()
    #: Lines from which the function can return something on a way that is not followed.
    elsewhere: tuple[int, ...] = ()

    @property
    def missing(self) -> list[str]:
        """The parts of what is returned here that are not read."""
        return [part for part, text in self.others if text.startswith("not read: ")]

    @property
    def answers(self) -> list[str]:
        """The conditions that are not read, as they are answered here."""
        return [text if holds else f"not {text}" for text, holds, _ in self.open]

    @property
    def when(self) -> str:
        known = in_few_words((c.text, c.bound) for c in self.conditions)
        return " and ".join([*([known] if known else []), *self.answers])


@dataclass(frozen=True, slots=True)
class Reading:
    """What was found in the source of one function; nothing of it was run."""

    symbol: str
    path: str
    line: int
    #: The arguments, with the text of their defaults.
    arguments: tuple[tuple[str, str | None], ...]
    ways: tuple[Way, ...]
    steps: tuple[Step, ...]
    #: The names of inputs and named constants in the formulas, with what the source calls them.
    inputs: tuple[tuple[str, str], ...]
    constants: tuple[tuple[str, Fraction], ...]
    #: Arguments that were read with the value of their default.
    defaults: tuple[tuple[str, str], ...]
    #: Arguments that were read with a value that somebody gave them.
    given: tuple[tuple[str, str], ...]
    #: Called functions that stay names, with the reason.
    apart: tuple[tuple[str, str], ...]
    #: Everything whose source was read, with its line.
    read: tuple[tuple[str, str, int], ...]
    lines: Mapping[int, int]
    #: The steps that are results of functions that stay names.
    called: Mapping[int, Called]
    #: How long the arrays among the inputs are: said by whoever asked, or by the source.
    shapes: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    #: Those of them that nobody said: the function was read for this length.
    lengthened: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    #: The steps of what modules work out at their top, by its name there.
    made: Mapping[str, int] = field(default_factory=dict)
    #: Whether only a part of it is read (:mod:`ykn.reading.partly`).
    partly: bool = False

    @property
    def name(self) -> str:
        return self.symbol.rpartition(".")[2]

    @property
    def for_lengths(self) -> str:
        """The arrays whose length nobody said, with the one they were read for."""
        return _lengths_in_words(self.lengthened)

    @property
    def granted(self) -> list[str]:
        """What was taken for granted, with where that is: ``line 3: nothing is raised``."""
        found: dict[tuple[str, str], dict[str, None]] = {}
        for text, line, path in (each for way in self.ways for each in way.assumed):
            if not text.endswith("returns the same for the same arguments"):
                found.setdefault((text, path), {})[str(line)] = None
        out = []
        for (text, path), places in found.items():
            where = in_words(list(places))
            if path not in ("", self.path):
                where = f"{path}:{where}"
            else:
                where = f"line{'s' if len(places) > 1 else ''} {where}"
            out.append(f"{where}: {text}")
        return out

    @property
    def missing(self) -> str:
        """The first part of what is returned that is not read, such as ``[1]``; or nothing."""
        return next((part for way in self.returning() for part in way.missing), "")

    @property
    def unread(self) -> list[tuple[str, int, str]]:
        """What is not read on any of the ways that return something, each thing once.

        Of ``f(x)[0]`` and the ``f(x)`` in it only the whole is named.
        """
        found = {own[:2]: own for way in self.returning() for own in way.unread}
        return sorted(
            (
                own
                for own in found.values()
                if not any(own[0] != t and own[0] in t and own[1] == n for t, n in found)
            ),
            key=lambda own: own[1],
        )

    def program(self, way: Way, step: int) -> Program:
        """The steps of one result on one way, as :mod:`ykn.rounding` takes them."""
        return Program(self.steps, step, tuple(c.test for c in way.conditions))

    def returning(self) -> Iterator[Way]:
        return (way for way in self.ways if not way.raises)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "path": self.path,
            "line": self.line,
            "arguments": [{"name": n, "default": d} for n, d in self.arguments],
            "inputs": dict(self.inputs),
            "constants": {n: str(v) for n, v in self.constants},
            "read_with_defaults": dict(self.defaults),
            "read_with": dict(self.given),
            "read_with_lengths": {n: list(shape) for n, shape in self.lengthened.items()},
            "ways": [
                {
                    "when": [{"text": c.text, "line": c.line} for c in way.conditions],
                    "raises": way.raises or None,
                    "line": way.line or None,
                    "path": way.path or None,
                    "definitions": [{"name": n, "formula": f} for n, f in way.definitions],
                    "results": [
                        {"part": r.label or None, "name": r.name, "formula": r.formula}
                        for r in way.results
                    ],
                    "no_number": [{"part": p, "is": t} for p, t in way.others],
                    "taken_for_granted": [
                        {"text": t, "line": n, "path": p} for t, n, p in way.assumed
                    ],
                    "answers": [
                        {"text": unread_text(t), "holds": holds, "line": n}
                        for t, holds, n in way.open
                    ],
                    "not_followed": list(way.elsewhere),
                }
                for way in self.ways
            ],
            "read_in_part": self.partly,
            "not_read": [{"text": t, "line": n, "why": why} for t, n, why in self.unread],
            "not_looked_into": dict(self.apart),
            "read": [{"symbol": s, "path": p, "line": n} for s, p, n in self.read],
        }


def read(
    index: CallIndex,
    symbol: str,
    *,
    inline: bool = False,
    known: Mapping[str, object] | None = None,
    free: Collection[str] = (),
    shapes: Mapping[str, Sequence[int]] | None = None,
    apart: Collection[str] = (),
    lengths: Sequence[int] = (),
    limits: Limits | None = None,
    partly: bool = False,
) -> Reading:
    """Read a function of a project; :class:`Unreadable` says where and why that is not possible.

    ``inline`` also follows called functions with long loops, which else stay names. ``known``
    gives arguments a value, ``free`` names arguments that are inputs although their default is no
    number, ``shapes`` says how long an argument is that is an array, ``apart`` names functions
    that are not to be looked into. ``lengths`` are tried in their order for the arrays of which
    nobody says how long they are, until the function returns something
    (:attr:`Reading.lengthened`). ``partly`` gives what is not read a name and goes on
    (:mod:`ykn.reading.partly`).
    """
    options: dict[str, Any] = {
        "inline": inline,
        "known": known,
        "free": free,
        "shapes": shapes,
        "apart": apart,
        "limits": limits,
        "partly": partly,
    }
    found: Reading | None = None
    refused: Unreadable | None = None
    guessed = False
    for plain in ("array", "list"):
        differs, before = False, ("", 0)
        for length in lengths or (None,):
            tried = _Try(length, plain)
            try:
                reading = _read(index, symbol, tried, options)
            except Unreadable as exc:
                refused = refused or _with_lengths(exc, tried.lengthened)
                guessed |= bool(tried.lengthened)
                said = exc.reason, exc.line or 0
                if said == before and not _OF_A_LENGTH.search(exc.reason):
                    differs |= tried.differs
                    break  # a third length would not be read either
                before = said
            else:
                if any(reading.returning()):
                    return reading
                found = found or reading
            differs |= tried.differs
            guessed |= bool(tried.lengthened)
            if not tried.lengthened:  # no other length would change anything
                break
        if not differs:  # a list would do the same as an array
            break
    if guessed:  # that can lead to where nothing is read, and without it there is an answer
        with contextlib.suppress(Unreadable):
            reading = _read(index, symbol, _Try(None, "array"), options)
            if any(reading.returning()):
                return reading
    if refused is not None:  # that it raises for one length says less than why others are not read
        raise refused
    assert found is not None
    return found


#: Reasons that can be gone with another length.
_OF_A_LENGTH: Final = re.compile(r"index|fit|limits|length|shape|empty")


def _lengths_in_words(lengths: Mapping[str, tuple[int, ...]]) -> str:
    sizes = {name: "x".join(map(str, shape)) for name, shape in lengths.items()}
    return in_words([f"{name} of {'' if 'x' in n else 'length '}{n}" for name, n in sizes.items()])


def _with_lengths(refused: Unreadable, tried: Mapping[str, tuple[int, ...]]) -> Unreadable:
    """Say for which lengths it is that a function is not read: for others it may be."""
    if not tried:
        return refused
    other = f"--shape {next(iter(tried))}=... says another length"
    reason = f"{refused.reason}, for {_lengths_in_words(tried)} ({other})"
    return Unreadable(reason, refused.line, refused.path, refused.array)


@dataclass(slots=True)
class _Try:
    """How long arrays are taken to be, whether they can be lists, and what came of it."""

    length: int | None
    plain: str
    lengthened: dict[str, tuple[int, ...]] = field(default_factory=dict)
    #: Whether something was done that a list does in another way than an array.
    differs: bool = False


def _read(index: CallIndex, symbol: str, tried: _Try, options: Mapping[str, Any]) -> Reading:
    given = {name: value for name, value in options.items() if name != "partly"}
    readers: list[Callable[..., Interpreter]] = [Interpreter]
    if options["partly"]:  # first every way by itself, and if there are too many, all in one
        readers = [Partly, partial(Partly, merging=True)]

    def explored(guesses: Guesses) -> _Tried:
        for k, made in enumerate(readers, start=1):
            reader = made(
                index,
                guesses=guesses,
                length=tried.length,
                lengthened=tried.lengthened,
                plain=tried.plain,
                **given,
            )
            try:
                return _Tried(reader, reader.explore(symbol))
            except RecursionError:
                raise Unreadable("an expression is nested too deeply") from None
            except Unreadable:
                if k == len(readers):
                    raise
            finally:
                tried.differs |= reader.differs
        raise AssertionError  # pragma: no cover

    best = _best(explored)
    while not best.returned:
        # what is refused as a number can be a list
        missing = best.reader.guesses.missing()
        numbers = [name for _, name, kind in best.refused if kind != Guesses.THERE]
        arrays = numbers if missing is None else [missing.array]
        if not any([best.reader.lengthen(name) for name in arrays]):
            best.refuse()
            break
        best = _best(explored)
    reader, outcomes = best.reader, best.outcomes
    for name in (*(options["known"] or ()), *(options["shapes"] or ())):
        if name not in reader.asked:
            asked = "is not looked at" if "." in name or "[" in name else "is no argument of it"
            raise Unreadable(f"{name} {asked}")
    definition = reader.read[symbol]
    node = definition.nodes[0]
    steps = tuple(reader.builder.steps)
    ways = tuple(_way(symbol, outcome, steps) for outcome in outcomes)
    symbols: dict[str, int] = {}
    for way in ways:
        assert way.notation is not None
        symbols.update({name: i for i, name in way.notation.symbols.items()})
    return Reading(
        symbol,
        definition.path,
        node.lineno,
        tuple(_arguments(node)),
        ways,
        steps,
        tuple((n, steps[i].name) for n, i in symbols.items() if steps[i].op == "input"),
        tuple((n, _value(steps[i])) for n, i in symbols.items() if steps[i].op == "number"),
        tuple(reader.defaults.items()),
        tuple(reader.given.items()),
        tuple(reader.apart.items()),
        tuple((d.symbol, d.path, d.nodes[0].lineno) for d in reader.read.values()),
        reader.lines,
        reader.called,
        reader.lengths,
        reader.lengthened,
        reader.made,
        bool(options["partly"]),
    )


def _best(explored: Callable[[Guesses], _Tried]) -> _Tried:
    """What comes out with the guesses about the inputs that the source refuses least."""
    best = tried = explored(Guesses())
    for _ in range(_MOST_GUESSES):
        guesses = tried.another()
        if guesses is None:
            break
        try:
            tried = explored(guesses)
        except Unreadable:
            if not best.returned:
                raise
            break
        if not best.returned or tried.better_than(best):
            best = tried
    return best


class _Tried:
    """What came out with some guesses about the inputs."""

    def __init__(self, reader: Interpreter, outcomes: Sequence[Outcome]) -> None:
        self.reader, self.outcomes = reader, outcomes
        self.returned = sum(o.kind == "returns" for o in outcomes)
        #: The ways on which the source refuses what was guessed of an input.
        self.refused = [(o, *o.refused) for o in outcomes if o.refused is not None]

    def another(self) -> Guesses | None:
        """What to try next: something else for what was refused."""
        guesses = self.reader.guesses
        refused = [(name, kind) for _, name, kind in self.refused]
        if refused or self.returned:
            return guesses.better(refused, all_kinds=not self.returned)
        return guesses.better(guesses.every(), all_kinds=True)

    def better_than(self, other: _Tried) -> bool:
        """Whether fewer ways are refused, and none is lost that returns something."""
        return self.returned >= other.returned and len(self.refused) < len(other.refused)

    def refuse(self) -> None:
        """Say what nobody knows of an input when that is why nothing is returned."""
        if (missing := self.reader.guesses.missing()) is not None:
            raise missing
        for outcome, name, kind in self.refused:
            said = f"it raises {outcome.text} if {name} is {kind}, and what else it can be is not"
            raise Unreadable(f"{said} known", outcome.line, outcome.path)


def _value(step: Step) -> Fraction:
    assert step.value is not None
    return step.value


def _arguments(node: Any) -> Iterator[tuple[str, str | None]]:
    import ast

    spec = node.args
    places = [*spec.posonlyargs, *spec.args]
    without = len(places) - len(spec.defaults)
    for k, argument in enumerate(places):
        default = spec.defaults[k - without] if k >= without else None
        yield argument.arg, None if default is None else ast.unparse(default)
    for argument, default in zip(spec.kwonlyargs, spec.kw_defaults, strict=True):
        yield argument.arg, None if default is None else ast.unparse(default)


def _way(symbol: str, outcome: Outcome, steps: tuple[Step, ...]) -> Way:
    notation = Notation(steps, outcome.names)
    notation.keep([step for _, step in outcome.results], outcome.tests)
    last = symbol.rpartition(".")[2]
    results = []
    taken: set[str] = set(notation.symbols.values()) | set(notation.kept.values())
    for label, step in outcome.results:
        formula = _text(notation, step)
        # what is worked with further on has its name already
        name = notation.kept.get(step) or _result_name(last, label, outcome.names.get(step), taken)
        taken.add(name)
        results.append(Result(label, name, step, formula))
    conditions = tuple(
        _condition(notation, test, line)
        for test, line in zip(outcome.tests, outcome.lines, strict=True)
    )
    definitions = tuple((name, _text(notation, i)) for i, name in notation.kept.items())
    return Way(
        conditions,
        tuple(results),
        definitions,
        outcome.text if outcome.kind == "raises" else "",
        outcome.line,
        outcome.path,
        outcome.assumed,
        notation,
        outcome.others,
        outcome.numbers,
        outcome.lent,
        outcome.renamed,
        outcome.open,
        outcome.unread,
        outcome.elsewhere,
    )


def _text(notation: Notation, step: int) -> str:
    """The definition of a step. A sum of thousands of terms is not worth reading anyway."""
    try:
        return written(shown(notation, step, top=True))
    except RecursionError:
        return f"... (nested too deeply to be written: {notation.weight([step])} parts)"


def _result_name(function: str, label: str, own: str | None, taken: Collection[str]) -> str:
    """What a result is called: as in the source, else after the function and its place."""
    inside = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_")
    wanted = short_name(own) if label and own else f"{function}_{inside}".rstrip("_")
    if inside and not inside[0].isdigit() and not own:
        wanted = inside  # the name of a field
    wanted = wanted.strip("_") or "result"
    name, k = wanted, 1
    while name in taken:
        k += 1
        name = f"{wanted}_{k}"
    return name


def _condition(notation: Notation, test: Test, line: int) -> Condition:
    sign = _SIGNS[test.relation, test.holds]
    ends = test.left, test.right
    try:
        left, right = (shown(notation, i) for i in ends)
        if left.kind == "number" and right.kind != "number":  # 0 < x is read as x > 0
            left, right, ends = right, left, (test.right, test.left)
            sign = {"<": ">", ">=": "<="}.get(sign, sign)
        inside, other = written(left), written(right)
    except RecursionError:
        inside, other = (_text(notation, i) for i in ends)
        return Condition(f"{inside} {sign} {other}", test, line)
    number = notation.steps[ends[1]].value if right.kind == "number" else None
    bound = None if number is None else Bound(inside, sign, number, other)
    return Condition(f"{inside} {sign} {other}", test, line, bound)
