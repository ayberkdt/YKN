"""Whether functions compute the formulas in their docstrings: ``ykn docs`` (ADR-0055)."""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ykn._core.config import ConfigError, load_config
from ykn._core.patience import TooLong, patience
from ykn._core.text import in_words
from ykn.commands.shell import CommandError, ExitCode, Reply, not_read, plain, some_count
from ykn.reading.customs import Customs
from ykn.reading.docs import (
    Documented,
    Equation,
    arguments_of,
    derived,
    docstring_of,
    has_formula,
    of_function,
)
from ykn.reading.equations import WHERE_POSITIVE
from ykn.reading.project import Sources
from ykn.reading.tried import HOLDS, joined

if TYPE_CHECKING:
    from ykn.commands.shell import Commands

#: How many seconds one function gets. Nearly all of them need less than one.
_SECONDS: Final = 120
#: How many functions are worth the start of another process.
_WORTH: Final = 40
#: How many functions are asked at most for what others mean by a name.
_MOST_ASKED: Final = 60
#: What is said of the formula of a function, in the order in which it is reported.
_SAID: Final = {
    "differs": "not what the code computes",
    "same": "what the code computes",
    "near": "the same, but for the digits of a constant",
    "units": "the same in other units",
    "partly": "the same in part: on some ways through the code, or for something inside of it",
    "open": "not compared",
    "unread": "not compared, because the code is not read",
}
_FOR_ONE: Final = {"speak": "speaks", "have": "has", "were": "was", "take": "takes", "are": "is"}
#: The same for one equation.
_ONE: Final = {
    "same": "the code computes it",
    "near": "the code computes it, but for the digits of a constant",
    "units": "the code computes it in other units",
    "partly": "the code computes it for some inputs only",
    "differs": "the code computes something else",
    "open": "not compared",
    "aside": "not compared",
}


def _cmd_docs(args: argparse.Namespace) -> Reply:
    """The formulas of all docstrings, or of the functions that were named, against the code."""
    try:
        config = load_config(cwd=Path(args.project))
        sources = Sources.of(config)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    asked, one = _asked(sources, args.names)
    seconds = args.seconds or _SECONDS
    found = _checked(args.project, sources, asked, args.jobs, seconds)
    if one and found:
        found = [_derived(sources, found[0], seconds)]
    counts = Counter(own.verdict for own in found)
    code = ExitCode.POLICY_VIOLATION if counts["differs"] else ExitCode.OK
    if one and (not found or found[0].verdict in ("open", "unread")):
        code = ExitCode.INCOMPLETE
    payload = {
        "command": "docs",
        "counts": {verdict: counts[verdict] for verdict in _SAID},
        "functions": [own.to_dict() for own in found],
    }
    if one:
        nothing = [f"{asked[0]} has no formula in its docstring"]
        lines = _in_full(found[0]) if found else nothing
    else:
        lines = _summary(found, args)
    return Reply(code, payload, lines)


def _asked(sources: Sources, names: Sequence[str]) -> tuple[list[str], bool]:
    """The functions that are meant, and whether it is a single one that was named."""
    every = [function.symbol for function in sources.functions]
    if not names:
        return every, False
    out: dict[str, None] = {}
    single = len(names) == 1
    for name in names:
        # a module or a class, or a file: all functions in it
        inside = [f.symbol for f in sources.functions if f.symbol.startswith(f"{name}.")]
        inside = inside or [f.symbol for f in sources.functions if f.path == Path(name).as_posix()]
        if inside:
            single = False
            out |= dict.fromkeys(inside)
            continue
        try:
            out[sources.find(name)] = None
        except LookupError as exc:
            raise CommandError(str(exc.args[0]), kind="unknown_name") from None
    return list(out), single


# --- many functions ------------------------------------------------------------------------------

#: What a function is asked with: its name, and what others mean by names that it does not have.
Question = tuple[str, Mapping[str, tuple[str, int]]]
_HERE: dict[str, Sources] = {}


def _begin(project: str) -> None:
    _HERE[project] = Sources.of(load_config(cwd=Path(project)))


def _one(project: str, question: Question, seconds: int) -> Documented | None:
    """The answer for one function; an error in ykn itself does not end the work on the others."""
    symbol, customs = question
    index = _HERE[project].index
    try:
        with patience(seconds):
            return of_function(index, symbol, customs=customs)
    except TooLong as late:
        why = f"{late} (--seconds gives it more)"
    except Exception as error:
        why = f"ykn itself failed on it ({type(error).__name__}: {error})"
    definition = index.definition(symbol)
    assert definition is not None
    return Documented(symbol, definition.path, definition.nodes[0].lineno, "unread", (), why)


def _derived(sources: Sources, found: Documented, seconds: int) -> Documented:
    """What exact algebra adds to an answer, unless that takes too long."""
    try:
        with patience(seconds):
            return derived(sources.index, found)
    except TooLong as late:
        return replace(found, reason=joined(found.reason, f"in exact algebra {late}"))


def _checked(
    project: str, sources: Sources, asked: Sequence[str], jobs: int | None, seconds: int
) -> list[Documented]:
    """Every function that has a formula; the ones that stay open are asked again.

    What ``epsilon`` is in two functions that agree with their docstrings it is in a third one.
    """
    found = _answers(project, sources, [(symbol, {}) for symbol in asked], jobs, seconds)
    customs = Customs()
    for own in found:
        customs.learn(own)
    left = [own for own in found if own.verdict == "open"]
    others = _teachers(sources, left, {*asked})
    for own in _answers(project, sources, [(symbol, {}) for symbol in others], jobs, seconds):
        customs.learn(own)
    again = []
    for own in left:
        fitting = customs.for_names(own.names, _arguments(sources, own.symbol))
        again += [(own.symbol, fitting)] if fitting else []
    more = _answers(project, sources, again, jobs, seconds)
    better = {own.symbol: own for own in more if own.verdict not in ("open", "unread")}
    return [better.get(own.symbol, own) for own in found]


def _answers(
    project: str,
    sources: Sources,
    questions: Sequence[Question],
    jobs: int | None,
    seconds: int,
) -> list[Documented]:
    """The answers for the functions that have a formula, for many from several processes."""
    worth = [question for question in questions if _has_formula(sources, question[0])]
    cores = jobs or min(os.cpu_count() or 1, len(worth) // _WORTH)
    if cores <= 1:
        _HERE[project] = sources
        each = (_one(project, question, seconds) for question in worth)
        found = _with_progress(each, len(worth))
        return [own for own in found if own is not None]
    size = max(1, min(16, len(worth) // (4 * cores)))
    with ProcessPoolExecutor(cores, initializer=_begin, initargs=(project,)) as pool:
        same = [project] * len(worth), worth, [seconds] * len(worth)
        answers = pool.map(_one, *same, chunksize=size)
        return [own for own in _with_progress(answers, len(worth)) if own is not None]


def _teachers(sources: Sources, left: Sequence[Documented], asked: Collection[str]) -> list[str]:
    """Functions beside those that are left open, which speak of the same names and arguments."""
    out: dict[str, None] = {}
    beside: dict[str, list[str]] = {}
    for function in sources.functions:
        beside.setdefault(function.path, []).append(function.symbol)
    for own in left:
        arguments = {*_arguments(sources, own.symbol)}
        strange = {name for name in own.names if len(name) > 1} | {*own.names}
        for symbol in beside.get(own.path, ()):
            definition = sources.index.definition(symbol)
            if symbol in asked or definition is None or len(out) >= _MOST_ASKED:
                continue
            text = (docstring_of(definition.nodes[0]) or ("", 0))[0]
            shares = arguments & {*_arguments(sources, symbol)}
            if shares and any(re.search(rf"(?<![A-Za-z]){n}(?![A-Za-z])", text) for n in strange):
                out[symbol] = None
    return list(out)


def _arguments(sources: Sources, symbol: str) -> list[str]:
    definition = sources.index.definition(symbol)
    return arguments_of(definition.nodes[0]) if definition is not None else []


def _has_formula(sources: Sources, symbol: str) -> bool:
    definition = sources.index.definition(symbol)
    return definition is not None and has_formula(definition.nodes[0])


def _with_progress(found: Iterator[Documented | None], total: int) -> Iterator[Documented | None]:
    """The same, and how far it is for a person who waits in front of a terminal."""
    shown = total > _WORTH and sys.stderr.isatty()
    for k, own in enumerate(found, start=1):
        if shown and (k % 10 == 0 or k == total):
            sys.stderr.write(f"\r{k} of {total} functions")
            sys.stderr.flush()
        yield own
    if shown:
        sys.stderr.write("\r" + " " * 40 + "\r")


# --- what is written -----------------------------------------------------------------------------


def _summary(found: Sequence[Documented], args: argparse.Namespace) -> list[str]:
    if not found:
        return ["no function here has a formula in its docstring"]
    counts = Counter(own.verdict for own in found)
    many = "1 function has" if len(found) == 1 else f"{len(found)} functions have"
    lines = [f"{many} a formula in the docstring. It is"]
    width = len(str(max(counts.values())))
    lines += [f"  {counts[v]:>{width}}  {text}" for v, text in _SAID.items() if counts[v]]
    for own in found:
        wrong = [equation for equation in own.equations if equation.verdict == "differs"]
        if own.verdict == "differs":
            lines += ["", f"{own.symbol}  {own.path}:{own.line}"]
            lines += [line for equation in wrong for line in _difference(equation)]
    if some := [(own, equation) for own in found if (equation := _at_some(own)) is not None]:
        verb = "holds" if len(some) == 1 else "hold"
        lines += ["", f"{len(some)} of the rest {verb} at some inputs and not at others:"]
        for own, equation in some:
            lines += ["", f"{own.symbol}  {own.path}:{own.line}"]
            lines += [f"  line {equation.line}: {equation.text}", *_values(equation)]
    if args.all:
        for verdict, text in _SAID.items():
            rest = [own for own in found if own.verdict == verdict != "differs"]
            if rest:
                lines += ["", f"{text}:"]
                lines += [f"  {own.symbol}{_because(own)}" for own in rest]
    less = _less([own for own in found if own.verdict in HOLDS])
    lines += ["", *less] if less else []
    lines += ["", "that was looked at with random inputs; ykn docs NAME asks exact algebra as well"]
    if not args.all:
        lines.append("every function, with the reason: ykn docs --all")
    return lines


def _less(agreeing: Sequence[Documented]) -> list[str]:
    """What the functions that agree leave open, with how many of them do."""
    counts = {
        "speak of something that only the code explains": [bool(own.rests) for own in agreeing],
        "have a term that was too small to be seen": [bool(own.too_small) for own in agreeing],
        "have ways for which no input was found": [own.unseen > 0 for own in agreeing],
        "were read for the default of a choice only": [
            any(text != "None" for _, text in own.chosen) for own in agreeing
        ],
        "are read in part, which ykn docs NAME says": [own.partly for own in agreeing],
        "take something for granted, which ykn docs NAME says": [
            bool(own.granted) for own in agreeing
        ],
    }
    lines = []
    for text, each in counts.items():
        if count := sum(each):
            verb, rest = text.split(" ", 1)
            verb = _FOR_ONE[verb] if count == 1 else verb
            lines.append(f"{count} of those that agree {verb} {rest}")
    return lines


def _at_some(own: Documented) -> Equation | None:
    """An equation that fails at an input of positive numbers, and holds at others.

    What a formula says of a negative length is nobody's concern.
    """
    if own.verdict != "partly":
        return None
    for equation in own.equations:
        numbers = [text for _, text in equation.at]
        if equation.verdict == "partly" and not any(n[:1] == "-" or n == "0" for n in numbers):
            return equation
    return None


def _is(names: Sequence[str]) -> str:
    return "is" if len(names) == 1 else "are"


def _because(own: Documented) -> str:
    said = [own.reason]
    if own.verdict == "units":
        said = [e.note for e in own.equations if e.verdict == "units"][:1]
    if any(e.verdict in HOLDS and WHERE_POSITIVE in e.note for e in own.equations):
        said.append(WHERE_POSITIVE)
    if own.rests:
        said.append(f"it does not say what {in_words(own.rests)} {_is(own.rests)}")
    if own.verdict in HOLDS and own.too_small:
        said.append(f"too small to be seen: {', '.join(own.too_small[:4])}")
    return f": {joined(*said)}" if any(said) else ""


def _difference(equation: Equation) -> list[str]:
    lines = [f"  line {equation.line}: {equation.text}"]
    about = [text for text in equation.code if text.startswith(f"{equation.inner} = ")]
    lines += [f"    the code: {text}" for text in _last(about if equation.inner else equation.code)]
    lines += _values(equation)
    if equation.factor is not None:
        lines.append(f"    the code gives {equation.factor} times the formula, at every input")
    if equation.note:
        lines.append(f"    {equation.note}")
    return lines


def _values(equation: Equation) -> list[str]:
    """An input at which the two sides differ, and both of them."""
    if equation.values is None:
        return []
    point = ", ".join(f"{name} = {value}" for name, value in equation.at)
    code, formula = equation.values
    if equation.given:
        return [f"    at {point}: {equation.given} is {code}, and the right side {formula}"]
    if equation.inner:
        return [
            f"    at {point}: {equation.inner} is {code} in the code, and {formula} by the formula"
        ]
    return [f"    at {point}: the code gives {code}, the formula {formula}"]


def _last(code: Sequence[str]) -> Sequence[str]:
    """What is returned, without the many lines that lead to it."""
    return [text if len(text) <= 160 else text[:157] + "..." for text in code[-1:]]


def _in_full(own: Documented) -> list[str]:
    lines = [own.symbol, f"  {own.path}:{own.line}, read without running it"]
    if own.verdict == "unread":
        return [*lines, "", f"  not read: {own.reason}"]
    if own.lengths:
        lines.append(f"  read for {own.lengths}, which the source leaves open")
    if own.chosen:
        said = ", ".join(f"{name}={text}" for name, text in own.chosen)
        lines.append(f"  read for {said}, the default{'s' if len(own.chosen) > 1 else ''}")
    lines += [f"  taken for granted at {text}" for text in own.granted]
    if own.partly:
        lines += [f"  {text}" for text in not_read(own.unread)]
    if own.reason and own.verdict == "differs":
        lines.append(f"  {own.reason}")
    elif own.reason and own.verdict == "partly":
        lines.append(f"  the code computes it in part: {own.reason}")
    elif own.reason and own.verdict != "open":
        lines.append(f"  {_ONE.get(own.verdict, own.verdict)}: {own.reason}")
    for equation in own.equations:
        lines.append("")
        if equation.verdict == "differs":
            lines += _difference(equation)
            if equation.when:
                lines.append(f"    that is when {equation.when}")
            continue
        lines.append(f"  line {equation.line}: {equation.text}")
        said = _ONE[equation.verdict]
        if equation.used_in is not None:
            said = f"it is used in line {equation.used_in}, and the code computes that"
        elif equation.derived:
            said += ", by exact algebra"
        elif equation.verdict in ("same", "near", "units"):
            said += f", at {equation.points} random inputs"
            if equation.when:
                said += f" when {equation.when}"
        lines.append(f"    {said}")
        if equation.note:
            lines.append(f"    {equation.note}")
        if equation.verdict == "partly":
            lines += _values(equation)
        if equation.unseen:
            parts = ", ".join(equation.unseen[:4])
            lines.append(f"    too small to be seen at these inputs: {parts}")
    if own.rests:
        said = f"the docstring does not say what {in_words(own.rests)} {_is(own.rests)}"
        lines += ["", f"{said} in the code"]
    # what can be asked in exact algebra: first what was derived, for the conditions that it has
    asked = [(not e.derived, e.asks.command(own.symbol, own.free)) for e in own.equations if e.asks]
    if asked and not own.partly:  # ykn read --is needs all of the function
        open_, command = min(asked, key=lambda pair: pair[0])
        lines += ["", f"{'in exact algebra' if open_ else 'under which conditions'}: {command}"]
    return lines


def add_docs(commands: Commands) -> None:
    text = "check whether functions compute the formulas in their docstrings"
    sub = commands.add_parser("docs", help=text, description=text)
    sub.add_argument(
        "names",
        nargs="*",
        metavar="NAME",
        help="a function, a class, a module or a file; without one, the whole project",
    )
    sub.add_argument("--project", default=".", metavar="DIR", help="project directory")
    sub.add_argument(
        "--all", action="store_true", help="name every function, with the reason where it has one"
    )
    sub.add_argument(
        "--jobs",
        type=some_count,
        metavar="N",
        help="processes (default: as many as the machine has cores, for a project with many)",
    )
    sub.add_argument(
        "--seconds",
        type=some_count,
        metavar="N",
        help=f"how long one function may take before it is left aside (default: {_SECONDS})",
    )
    plain(sub, "docs", _cmd_docs)
