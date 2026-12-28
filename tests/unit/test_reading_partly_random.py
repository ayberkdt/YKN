"""Random programs, read in part and run: what is read has to give what comes out (V-187).

A program calls functions that are not in the project. The reader gives each of these expressions
a name, and whatever a statement that it passes over may have changed. Here the program runs as
well, and every name gets the value that its expression had where it stood. On the way that the run
took, the formulas then have to give what the program returned.
"""

from __future__ import annotations

import ast
import math
import random
import sys
import textwrap
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading import function as reading_function
from ykn.reading.function import Reading, Way, read
from ykn.reading.partly import Partly
from ykn.reading.project import Sources
from ykn.reading.values import Real, Unreadable
from ykn.rounding.program import in_floats

#: What the programs find elsewhere. None of it is in the project that is read.
NAMES = "f1, f2, count, holds, pair, seq, bump, grow, settings, kind, other"
HEAD = f"""\
import math

from elsewhere import {NAMES}


class Thing:
    def __init__(self, m, c):
        self.m = m
        self.c = c


"""


class Thing:
    def __init__(self, m: float, c: float) -> None:
        self.m, self.c, self.e = m, c, 0.77

    def copied(self) -> Thing:
        out = Thing(self.m, self.c)
        out.e = self.e
        return out


class Settings:
    def __enter__(self) -> int:
        return 5

    def __exit__(self, *reason: object) -> bool:
        return False


def bump(thing: Thing) -> None:
    thing.m = thing.m * 1.5 + 0.1


def grow(items: list[float]) -> None:
    items.append(3.25)
    items[0] *= 2


ELSEWHERE: dict[str, Any] = {
    "math": math,
    "f1": lambda x: math.cos(3.1 * x) + 1.7,
    "f2": lambda x, y: 0.3 * x - 0.9 * math.sin(y) + 0.11,
    "count": lambda x: int(abs(x) * 7) % 4,
    "holds": lambda x, k: (int(abs(x) * 1000) + k) % (2 if k < 9 else 5) == 0,
    "pair": lambda x, y: (x - 2 * y, x * 0.5 + 1),
    "seq": lambda x: [x * 0.5, x + 1, x - 0.25],
    "bump": bump,
    "grow": grow,
    "settings": Settings,
    "kind": lambda x: "even" if int(abs(x) * 100) % 2 == 0 else "odd",
    "other": lambda thing: thing.m - 2 * thing.c,
}


# --- programs ------------------------------------------------------------------------------------


class Maker:
    """Makes a program in which every name that is used has a value."""

    def __init__(self, seed: int) -> None:
        self.random = random.Random(seed)
        self.count = 0
        self.names = ["a", "b", "x"]
        self.lists: list[str] = []
        self.attributes = ["obj.m", "obj.c"]
        self.depth = 0

    def program(self) -> str:
        body = self.block(self.random.randint(3, 9))
        one, two = self.expression(1), self.expression(1)
        given = self.random.choice([one, one, f"{one}, {two}", f"{one} + {two}"])
        if self.lists and self.random.random() < 0.3:
            given = f"{self.lists[0]}[0], {given}"
        lines = "\n".join([*body, f"return {given}"])
        return "def program(a, b, x, obj):\n" + textwrap.indent(lines, "    ") + "\n"

    def new(self) -> str:
        self.count += 1
        return f"v{self.count}"

    def name(self) -> str:
        return self.random.choice(self.names)

    def atom(self) -> str:
        k = self.random.random()
        if k < 0.6:
            return self.name()
        if k < 0.75:
            return self.random.choice(["2", "3", "0.5", "1.25", "7"])
        return self.random.choice(self.attributes) if k < 0.9 else f"f1({self.name()})"

    def expression(self, depth: int = 0) -> str:
        if depth > 2 or self.random.random() < 0.3:
            return self.atom()
        k, inner = self.random.random(), self.expression(depth + 1)
        if k < 0.7:
            return f"({inner} {self.random.choice('+-*')} {self.expression(depth + 1)})"
        if k < 0.8:
            return f"f2({inner}, {self.atom()})"
        if k < 0.94:
            return f"{'math.sin' if k < 0.88 else 'abs'}({inner})"
        return f"({self.atom()} if {self.condition()} else {self.atom()})"

    def condition(self) -> str:
        k, open_ = self.random.random(), f"holds({self.name()}, {self.random.randint(0, 5)})"
        if k < 0.4:
            return open_
        if k < 0.7:
            return f"{self.name()} > {self.atom()}"
        return f"{open_} and {self.name()} < 1" if k < 0.85 else f"not {open_}"

    def block(self, size: int, *, looped: bool = False) -> list[str]:
        return [line for _ in range(size) for line in self.statement(looped=looped)]

    def inside(self, size: int, *, looped: bool = False) -> list[str]:
        """An indented block. What is defined in it is not used behind it."""
        before = [*self.names], [*self.lists], [*self.attributes]
        self.depth += 1
        own = self.block(size, looped=looped)
        self.depth -= 1
        self.names, self.lists, self.attributes = before
        return ["    " + line for line in own]

    def statement(self, *, looped: bool) -> list[str]:
        plain = self.depth > 2 or self.random.random() < 0.35
        kinds: Sequence[Callable[[bool], list[str]]] = (
            [self._assigned]
            if plain
            else [
                *(self._if, self._if, self._loop, self._loop, self._list, self._list, self._pair),
                *(self._attribute, self._attribute, self._caught, self._raised, self._returned),
                *(self._until, self._changed, self._dictionary, self._function, self._left),
                *(self._context, self._match, self._added),
            ]
        )
        return self.random.choice(kinds)(looped)

    def _assigned(self, looped: bool) -> list[str]:
        value = self.expression()
        target = self.new() if self.random.random() < 0.5 else self.name()
        if target not in self.names:
            self.names.append(target)
        return [f"{target} = {value}"]

    def _added(self, looped: bool) -> list[str]:
        return [f"{self.name()} {self.random.choice('+-*')}= {self.expression(1)}"]

    def _if(self, looped: bool) -> list[str]:
        test, body = self.condition(), self.inside(self.random.randint(1, 2), looped=looped)
        if self.random.random() < 0.5:
            return [f"if {test}:", *body]
        return [f"if {test}:", *body, "else:", *self.inside(1, looped=looped)]

    def _loop(self, looped: bool) -> list[str]:
        over = self.random.choice(["range(count(a))", "range(3)", "range(count(b))", "seq(x)"])
        return [f"for {self._turning()} in {over}:", *self.inside(2, looped=True)]

    def _turning(self) -> str:
        return self.new()

    def _left(self, looped: bool) -> list[str]:
        out = self.random.choice(["break", "continue"])
        body = [*self.inside(1, looped=True), f"    if {self.condition()}:", f"        {out}"]
        return [f"for {self.new()} in range(3):", *body, *self.inside(1, looped=True)]

    def _list(self, looped: bool) -> list[str]:
        if not self.lists or self.random.random() < 0.3:
            made = [f"[{self.atom()}, {self.atom()}]", *self.lists]  # a new one, or another name
            name, value = self.new(), self.random.choice(made)
            self.lists.append(name)
            return [f"{name} = {value}"]
        name = self.random.choice(self.lists)
        k = self.random.randint(0, 4)
        if k == 0:
            return [f"{name}.append({self.expression(1)})"]
        if k == 1:
            place = self.random.choice(["0", "1", "count(b) % 2"])
            return [f"{name}[{place}] = {self.expression(1)}"]
        if k == 2:
            return [f"{name}[0] += {self.expression(1)}"]
        taken = self.new()
        self.names.append(taken)
        if k == 3:
            return [f"{taken} = {name}[{self.random.choice(['0', '1', 'count(a) % 2'])}]"]
        return [f"{taken} = {name}.pop()", f"{name}.append(a)", f"{name}.append(b)"]

    def _pair(self, looped: bool) -> list[str]:
        value = f"pair({self.name()}, {self.name()})"
        one, two = self.new(), self.new()
        self.names += [one, two]
        return [f"{one}, {two} = {value}"]

    def _attribute(self, looped: bool) -> list[str]:
        name = self.random.choice(["obj.m", "obj.e", "obj.c"])
        line = f"{name} = {self.expression(1)}"
        if name not in self.attributes:
            self.attributes.append(name)
        return [line]

    def _caught(self, looped: bool) -> list[str]:
        line = f"    {self.name()} = {self.expression(1)}"
        return ["try:", line, "except ValueError:", "    a = 0"]

    def _raised(self, looped: bool) -> list[str]:
        first = ["try:", f"    if {self.condition()}:", "        raise ValueError(a)"]
        lines = [f"    {self.name()} = {self.expression(1)}" for _ in range(2)]
        return [*first, lines[0], "except ValueError:", lines[1]]

    def _returned(self, looped: bool) -> list[str]:
        if looped:
            return self._assigned(looped)
        return [f"if {self.condition()}:", f"    return {self.expression(1)}"]

    def _until(self, looped: bool) -> list[str]:
        return ["while holds(a, 9):", "    a = a + 0.0013"]

    def _changed(self, looped: bool) -> list[str]:
        if self.lists and self.random.random() < 0.5:
            return [f"grow({self.random.choice(self.lists)})"]
        name = self.new()
        self.names.append(name)
        return ["bump(obj)", f"{name} = other(obj)"]

    def _dictionary(self, looped: bool) -> list[str]:
        own, one, two = self.new(), self.new(), self.new()
        lines = [
            f'{own} = {{"k": {self.expression(1)}, "u": 2}}',
            f'{own}["q"] = {self.expression(1)}',
            f'{one} = {own}["k"] + {own}["q"]',
            f'{two} = {own}.get("u", 0)',
        ]
        self.names += [one, two]
        return lines

    def _function(self, looped: bool) -> list[str]:
        own, one = self.new(), self.new()
        body = f"    return u * {self.name()} + {self.atom()}"
        lines = [f"def {own}(u):", body, f"{one} = {own}({self.atom()})"]
        self.names.append(one)
        return lines

    def _context(self, looped: bool) -> list[str]:
        return ["with settings():", *self.inside(2, looped=looped)]

    def _match(self, looped: bool) -> list[str]:
        lines = [f"match kind({self.name()}):"]
        for pattern in ('"even"', "_"):
            body = ["    " + line for line in self.inside(1, looped=looped)]
            lines += [f"    case {pattern}:", *body]
        return lines


# --- running one ---------------------------------------------------------------------------------

#: The line that is about to run, or the last one of all, and what the names stand for there.
Event = tuple[int, dict[str, Any]]
_END = 10**6


def _copied(names: Mapping[str, Any]) -> dict[str, Any]:
    def copy(value: Any) -> Any:
        return value.copied() if isinstance(value, Thing) else [*value]

    return {n: copy(v) if isinstance(v, Thing | list) else v for n, v in names.items()}


def run(source: str, args: Sequence[Any]) -> tuple[Any, list[Event]]:
    """What a program returns, and its names before every line that it ran."""
    names: dict[str, Any] = dict(ELSEWHERE)
    exec(compile(source, "<program>", "exec"), names)  # it was made here
    program, events = names["program"], []

    def local(frame: FrameType, event: str, arg: object) -> Any:
        if len(events) > 5000:
            raise RuntimeError("it takes too long")
        if event == "return" and frame.f_code is program.__code__:
            events.append((_END, _copied(frame.f_locals)))
        elif event in ("line", "return") and not (events and events[-1][0] == frame.f_lineno):
            events.append((frame.f_lineno, _copied(frame.f_locals)))
        return local

    def tracer(frame: FrameType, event: str, arg: object) -> Any:
        return local if frame.f_code.co_filename == "<program>" else None

    before = sys.gettrace()
    sys.settrace(tracer)
    try:
        return program(*args), events
    finally:
        sys.settrace(before)


# --- what the reader gave names to ---------------------------------------------------------------

#: A name that was given: its step, the text, the line and which turn of the loops it was.
Given = tuple[int, str, int, int]


class Listening(Partly):
    """The same reader, which writes down in what order it gives names on each of the ways."""

    ways: list[list[Given]]

    def _begin(self) -> None:
        super()._begin()
        Listening.ways.append([])

    def _any_number(self, text: str, own: Hashable, behind: Sequence[int] = ()) -> Real:
        made = super()._any_number(text, own, behind)
        Listening.ways[-1].append((made.step, text, self._line, self._turns))
        return made


def worked_out(reading: Reading, given: Sequence[Given], events: Sequence[Event]) -> dict[str, Any]:
    """The value of each name, from where its expression stood when the program ran.

    The expressions are looked for one after the other in the lines that ran.
    """
    ends = {
        node.lineno: node.end_lineno or node.lineno
        for node in ast.walk(ast.parse((reading_path(reading)).read_text(encoding="utf-8")))
        if isinstance(node, ast.stmt)
    }
    out: dict[str, Any] = {}
    at, turn, passed, place = 0, 0, (0, 0), 0
    for step, text, line, turns in given:
        name, behind, number = text.partition(" after line ")
        if turns != turn and not behind and at < len(events) and events[at][0] == line:
            at += 1
        turn, k = turns, at
        if behind and (int(number), turns) == passed:
            k = place
        elif behind:  # the first line that ran behind a statement which was passed over
            first = int(number)
            lines = range(first, ends.get(first, first) + 1)
            while k < len(events) and events[k][0] not in lines:
                k += 1
            while k < len(events) and events[k][0] in lines:
                k += 1
            passed, place = (first, turns), k
        else:
            passed = 0, 0
            while k < len(events) and events[k][0] != line:
                k += 1
        if k >= len(events):
            continue  # it is not on the way that the run took
        at = min(k, len(events) - 1)
        try:
            asked = name if behind else text.replace(" is '", " == '")  # case "even": of a match
            value = eval(asked, dict(ELSEWHERE), _copied(events[k][1]))  # it can change a list
        except (NameError, TypeError, AttributeError, IndexError, ValueError, KeyError):
            continue
        if isinstance(value, int | float):
            out[f"{reading.steps[step].name}#{step}"] = float(value)
    return out


def reading_path(reading: Reading) -> Path:
    return Listening.root / reading.path  # type: ignore[attr-defined,no-any-return]


def given_by(reading: Reading, way: Way, values: Mapping[str, float]) -> list[float] | None:
    """What a way gives with these values, or nothing if the run did not go it."""
    steps = reading.steps
    places = {step.name: i for i, step in enumerate(steps) if step.op == "call"}
    for text, holds, _ in way.open:
        if bool(values[f"{text}#{places[text]}"]) is not holds:
            return None
    needed: set[int] = set()
    waiting = [i for c in way.conditions for i in (c.test.left, c.test.right)]
    waiting += [result.step for result in way.results]
    while waiting:
        if (i := waiting.pop()) not in needed:
            needed.add(i)
            waiting += steps[i].args if steps[i].op != "call" else ()
    found: dict[int, float] = {}
    for i in sorted(needed):
        if steps[i].op == "call":
            found[i] = values[f"{steps[i].name}#{i}"]
        else:
            in_floats(steps, [i], values, found)  # type: ignore[arg-type]
    for test in (condition.test for condition in way.conditions):
        left, right = found[test.left], found[test.right]
        if (left < right if test.relation == "<" else left == right) is not test.holds:
            return None
    return [found[result.step] for result in way.results]


def outcomes(seed: int, root: Path) -> list[str]:
    """What came of one program at four inputs: ``same``, or why nothing could be said."""
    program = Maker(seed).program()
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "own.py").write_text(HEAD + program, encoding="utf-8")
    index = Sources.of(ProjectConfig(root=root)).index
    Listening.ways, Listening.root = [], root  # type: ignore[attr-defined]
    try:
        reading = read(index, "own.program", lengths=(3, 2, 4), partly=True)
    except Unreadable as error:
        return [f"not read: {error.reason}"]
    names = Listening.ways[-len(reading.ways) :]
    draw, out = random.Random(seed), []
    for _ in range(4):
        a, b, x = (draw.uniform(-3, 3) for _ in range(3))
        thing = Thing(draw.uniform(0.5, 2), draw.uniform(-1, 1))
        base = {"a": a, "b": b, "x": x, "obj.m": thing.m, "obj.c": thing.c, "obj.e": thing.e}
        try:
            returned, events = run("\n" * HEAD.count("\n") + program, (a, b, x, thing))
        except (ArithmeticError, ValueError, IndexError, RuntimeError):
            out.append("raises")
            continue
        flat = [*returned] if isinstance(returned, tuple) else [returned]
        out.append(_compared(reading, names, base, events, flat))
    return out


def _compared(
    reading: Reading,
    names: Sequence[Sequence[Given]],
    base: Mapping[str, float],
    events: Sequence[Event],
    returned: Sequence[float],
) -> str:
    said = "no way fits"
    for way, given in zip(reading.ways, names, strict=True):
        if way.raises:
            continue
        try:
            gives = given_by(reading, way, {**base, **worked_out(reading, given, events)})
        except (LookupError, ArithmeticError, ValueError):
            continue  # a name of it has no value, as the run did not come there
        if gives is None:
            continue
        if len(gives) == len(returned) and all(
            math.isclose(p, q, rel_tol=1e-9, abs_tol=1e-9)
            for p, q in zip(gives, returned, strict=True)
        ):
            return "same"
        said = "it can return elsewhere" if way.elsewhere else "WRONG"
    if said == "no way fits" and any(way.elsewhere for way in reading.ways):
        return "it can return elsewhere"
    return said


@pytest.fixture
def _listening(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading_function, "Partly", Listening)


@pytest.mark.usefixtures("_listening")
@pytest.mark.parametrize("first", range(0, 120, 20))
def test_what_is_read_gives_what_comes_out(tmp_path: Path, first: int) -> None:
    counts: Counter[str] = Counter()
    for seed in range(first, first + 20):
        found = outcomes(seed, tmp_path)
        assert "WRONG" not in found, f"seed {seed}:\n{Maker(seed).program()}"
        counts.update(found)
    assert counts["same"] >= 40, counts
