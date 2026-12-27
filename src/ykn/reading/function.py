"""A function of a project, read: its ways, its formulas, what was taken for granted."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Final

from ykn.catalog.calls import CallIndex
from ykn.reading.formula import Notation, short_name, shown, written
from ykn.reading.interpreter import Called, Guesses, Interpreter, Limits, Outcome
from ykn.reading.values import Unreadable
from ykn.reading.when import Bound, in_few_words
from ykn.rounding.program import Program, Step, Test

__all__ = ["Called", "Condition", "Reading", "Result", "Way", "read"]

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

    @property
    def when(self) -> str:
        return in_few_words((c.text, c.bound) for c in self.conditions)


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

    @property
    def name(self) -> str:
        return self.symbol.rpartition(".")[2]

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
                }
                for way in self.ways
            ],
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
    limits: Limits | None = None,
) -> Reading:
    """Read a function of a project; :class:`Unreadable` says where and why that is not possible.

    ``inline`` also follows called functions with long loops, which else stay names. ``known``
    gives arguments a value, ``free`` names arguments that are inputs although their default is no
    number, ``shapes`` says how long an argument is that is an array, ``apart`` names functions
    that are not to be looked into.
    """

    def explored(guesses: Guesses) -> _Tried:
        reader = Interpreter(
            index,
            inline=inline,
            known=known,
            free=free,
            shapes=shapes,
            apart=apart,
            guesses=guesses,
            limits=limits,
        )
        try:
            return _Tried(reader, reader.explore(symbol))
        except RecursionError:
            raise Unreadable("an expression is nested too deeply") from None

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
    reader, outcomes = best.reader, best.outcomes
    if not best.returned:
        best.refuse()
    for name in (*(known or ()), *(shapes or ())):
        if name not in reader.asked:
            asked = "is not looked at" if "." in name or "[" in name else "is no argument of it"
            raise Unreadable(f"{name} {asked}")
    definition = reader.read[symbol]
    node = definition.nodes[0]
    steps = tuple(reader.builder.steps)
    ways = tuple(_way(symbol, outcome, steps, reader) for outcome in outcomes)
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
    )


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


def _way(symbol: str, outcome: Outcome, steps: tuple[Step, ...], reader: Interpreter) -> Way:
    notation = Notation(steps, reader.names)
    notation.keep([step for _, step in outcome.results], outcome.tests)
    last = symbol.rpartition(".")[2]
    results = []
    taken: set[str] = set(notation.symbols.values()) | set(notation.kept.values())
    for label, step in outcome.results:
        formula = _text(notation, step)
        # what is worked with further on has its name already
        name = notation.kept.get(step) or _result_name(last, label, reader.names.get(step), taken)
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
