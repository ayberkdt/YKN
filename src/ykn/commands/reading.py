"""What a function computes, read from its source: ``ykn read`` (ADR-0050)."""

from __future__ import annotations

import argparse
import ast
import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, load_config
from ykn.commands.shell import CommandError, ExitCode, Reply, plain, some_count
from ykn.reading.accuracy import Accuracy, accuracy, box_of, library_functions
from ykn.reading.compare import Comparison, Mismatch, compare
from ykn.reading.formula import number_text
from ykn.reading.function import Reading, Way, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding.search import BOXES

if TYPE_CHECKING:
    from ykn.commands.shell import Commands

_MOST_LINES: Final = 14


def _pairs(texts: Sequence[str], what: str) -> dict[str, str]:
    """``a=1`` and ``a=1,b=2`` as a table."""
    out: dict[str, str] = {}
    for text in texts:
        name = ""
        for part in text.split(","):
            head, equals, tail = part.partition("=")
            if equals:
                name = head.strip()
                out[name] = tail.strip()
            elif name:
                out[name] += "," + part
            else:
                raise CommandError(f"{what} reads NAME=...: {text!r}", kind="bad_usage")
    return out


def _known(texts: Sequence[str]) -> dict[str, object]:
    out: dict[str, object] = {}
    for name, text in _pairs(texts, "--with").items():
        try:
            out[name] = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            out[name] = text
    return out


def _shapes(texts: Sequence[str]) -> dict[str, tuple[int, ...]]:
    try:
        return {
            name: tuple(int(n) for n in text.lower().split("x"))
            for name, text in _pairs(texts, "--shape").items()
        }
    except ValueError:
        raise CommandError("--shape reads NAME=3 or NAME=3x3", kind="bad_usage") from None


def _ranges(texts: Sequence[str]) -> dict[str, tuple[Fraction, Fraction]]:
    out = {}
    for name, text in _pairs(texts, "--from").items():
        low, dots, high = text.partition("..")
        try:
            out[name] = (Fraction(low), Fraction(high if dots else low))
        except (ValueError, ZeroDivisionError):
            raise CommandError(
                f"--from reads NAME=LOW..HIGH, such as a=6500..42000, not {name}={text}",
                kind="bad_usage",
            ) from None
        if out[name][0] > out[name][1]:
            raise CommandError(f"--from {name}: {low} is above {high}", kind="bad_usage")
    return out


def _cmd_read(args: argparse.Namespace) -> Reply:
    """The formula of a function, whether it is one from a paper, and how far floats stray."""
    try:
        sources = Sources.of(load_config(cwd=Path(args.project)))
        symbol = sources.find(args.function)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    except LookupError as exc:
        raise CommandError(str(exc.args[0]), kind="unknown_name") from None
    options: dict[str, Any] = {
        "known": _known(args.given),
        "free": args.free,
        "shapes": _shapes(args.shape),
        "apart": [_found(sources, name) for name in args.apart],
    }
    ranges = _ranges(args.ranges)
    try:
        reading = read(sources.index, symbol, **options)
    except Unreadable as exc:
        where = f" ({exc.path}:{exc.line})" if exc.path and exc.line else ""
        raise CommandError(
            f"{symbol} is not read: {exc.reason}{where}",
            kind="unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None
    payload: dict[str, Any] = {"command": "read", **reading.to_dict()}
    lines = _heading(reading)
    for way in reading.ways:
        lines += _way(way, alone=len(reading.ways) == 1)
    lines += _granted(reading)
    code = ExitCode.OK
    if args.formulas:
        found = _compared(reading, args)
        payload["comparisons"] = [_comparison_dict(c) for c in found]
        lines += ["", *(line for c in found for line in _said(c))]
        if any(c.verdict == "differs" for c in found):
            code = ExitCode.POLICY_VIOLATION
        elif any(c.verdict != "same" for c in found):
            code = ExitCode.INCOMPLETE
    if ranges:
        rows = _rounded(sources, symbol, options, ranges, args.boxes)
        payload["rounding"] = [_accuracy_dict(*row) for row in rows]
        lines += ["", *(line for row in rows for line in _bounded(*row))]
        if any(math.isinf(row[1].bound.error) for row in rows) and code == ExitCode.OK:
            code = ExitCode.INCOMPLETE
    elif not args.formulas:
        lines += ["", *_next(reading)]
    return Reply(code, payload, lines)


def _found(sources: Sources, name: str) -> str:
    try:
        return sources.find(name)
    except LookupError as exc:
        raise CommandError(str(exc.args[0]), kind="unknown_name") from None


# --- the formula --------------------------------------------------------------------------------


def _heading(reading: Reading) -> list[str]:
    said = [name if default is None else f"{name}={default}" for name, default in reading.arguments]
    return [
        f"{reading.symbol}({', '.join(said)})",
        f"  {reading.path}:{reading.line}, read without running it",
        "",
    ]


def _way(way: Way, *, alone: bool) -> list[str]:
    lines = []
    indent = "  "
    if not alone:
        lines.append(f"  when {way.when}:" if way.conditions else "  always:")
        indent = "    "
    if way.raises:
        return [*lines, f"{indent}raises {way.raises} (line {way.line})"]
    shown = way.definitions
    if len(shown) > _MOST_LINES:
        shown = (*shown[: _MOST_LINES - 4], ("", ""), *shown[-3:])
        left = len(way.definitions) - _MOST_LINES + 1
    for name, formula in shown:
        lines.append(f"{indent}{name} = {formula}" if name else f"{indent}... {left} more")
    lines += [f"{indent}{r.name} = {r.formula}" for r in way.results]
    lines += [f"{indent}{label.strip('.')} is {word}" for label, word in way.others]
    return lines


def _granted(reading: Reading) -> list[str]:
    """What the formula stands on besides the source."""
    lines = []
    own = [(short, name) for short, name in reading.inputs if short != name]
    if own:
        lines.append("  where " + ", ".join(f"{short} is {name}" for short, name in own))
    if reading.constants:
        said = (f"{name} = {number_text(value)}" for name, value in reading.constants)
        lines.append("  with " + ", ".join(said))
    if reading.defaults:
        said = (f"{name}={value}" for name, value in reading.defaults)
        lines.append(f"  read for {', '.join(said)}, the default (--with and --free change that)")
    for name, reason in reading.apart:
        lines.append(f"  {name} stays a name: {reason}")
    granted = dict.fromkeys(
        (text, line)
        for way in reading.ways
        for text, line in way.assumed
        if not text.endswith("returns the same for the same arguments")
    )
    lines += [f"  taken for granted at line {line}: {text}" for text, line in granted]
    return ["", *lines] if lines else []


def _next(reading: Reading) -> list[str]:
    way = next(reading.returning(), None)
    if way is None or not way.results:
        return []
    names = [name for name, _ in reading.inputs] or ["x"]
    last = reading.name
    return [
        f'compare it: ykn read {last} --is "<the formula of your paper>"',
        f"how far floats stray: ykn read {last} --from "
        + ",".join(f"{name}=1..2" for name in names[:3]),
    ]


# --- a formula from elsewhere --------------------------------------------------------------------


def _compared(reading: Reading, args: argparse.Namespace) -> list[Comparison]:
    try:
        return [
            found
            for formula in args.formulas
            for found in compare(reading, formula, where=args.where, part=args.part)
        ]
    except Mismatch as exc:
        raise CommandError(str(exc), kind="bad_formula") from None


def _said(c: Comparison) -> list[str]:
    when = f" when {c.when}" if c.when else ""
    if c.verdict == "same":
        lines = [f"  the same as {c.formula}{when}, by exact algebra"]
        if c.provided:
            lines.append(f"    provided that {' and '.join(c.provided)}, which --where can say")
        if c.conditions:
            lines.append(f"    both mean something only while {' and '.join(c.conditions)}")
        return lines
    if c.verdict == "differs":
        assert c.values is not None
        lines = [f"  not the same as {c.formula}{when}"]
        point = ", ".join(f"{name} = {value}" for name, value in c.at)
        lines.append(f"    at {point}: the code gives {c.values[0]}, the formula {c.values[1]}")
        if c.factor is not None:
            lines.append(f"    the code gives {c.factor} times the formula, wherever it was tried")
        return lines
    lines = []
    if c.verdict == "agrees":
        lines.append(f"  not decided: {c.formula}{when}")
        lines.append(
            f"    the same at {c.points} points in forty digits, but no derivation was found"
        )
    else:
        lines.append(f"  not decided: {c.formula}{when}; no point could be tried")
    if c.note:
        lines.append(f"    {c.note}")
    return lines


def _comparison_dict(c: Comparison) -> dict[str, Any]:
    return {
        "verdict": c.verdict,
        "result": c.result,
        "formula": c.formula,
        "when": c.when or None,
        "at": dict(c.at) or None,
        "code_gives": c.values[0] if c.values else None,
        "formula_gives": c.values[1] if c.values else None,
        "factor": c.factor,
        "points": c.points,
        "conditions": list(c.conditions),
        "provided": list(c.provided),
        "note": c.note or None,
    }


# --- rounding ------------------------------------------------------------------------------------


def _rounded(
    sources: Sources,
    symbol: str,
    options: Mapping[str, Any],
    ranges: Mapping[str, tuple[Fraction, Fraction]],
    boxes: int,
) -> list[tuple[Reading, Accuracy, Mapping[str, tuple[Fraction, Fraction]]]]:
    try:
        whole = read(sources.index, symbol, inline=True, **options)
        given = {**_default_points(whole, sources), **ranges}
        found = accuracy(whole, box_of(whole, given), boxes=boxes)
    except Unreadable as exc:
        raise CommandError(
            f"no bound: {exc.reason}", kind="unreadable", code=ExitCode.INCOMPLETE
        ) from None
    except LookupError as exc:
        raise CommandError(str(exc.args[0]), kind="bad_usage") from None
    return [(whole, one, given) for one in found]


def _default_points(reading: Reading, sources: Sources) -> dict[str, tuple[Fraction, Fraction]]:
    """An input that is left out has the value of its default, where that is a number."""
    from ykn.reading.interpreter import Interpreter

    names = {name for name, _ in reading.inputs}
    out = {}
    for name, value in Interpreter(sources.index).default_numbers(reading.symbol).items():
        if name in names:
            out[name] = (value, value)
    return out


def _bounded(
    reading: Reading, a: Accuracy, ranges: Mapping[str, tuple[Fraction, Fraction]]
) -> list[str]:
    where = ", ".join(
        f"{name} = {number_text(low)}"
        if low == high
        else f"{name} from {number_text(low)} to {number_text(high)}"
        for name, (low, high) in ranges.items()
        if name in dict(reading.inputs)
    )
    when = f", when {a.way.when}" if a.way.conditions else ""
    lines = [f"  {a.result.name} in floats, for {where}{when}:"]
    bound = a.bound
    if bound.open:
        lines.append(f"    no bound: {bound.open[0].reason}, in {_box(bound.open[0].box)}")
        if len(bound.open) > 1:
            lines.append(f"    and in {len(bound.open) - 1} more parts of the range")
        return lines
    if bound.error == 0.0:
        lines.append("    exact: no operation has to round")
        return lines
    lines.append(f"    never farther from the formula than {_up(bound.error)}")
    if not math.isinf(bound.relative):
        lines[-1] += f", or {_up(bound.relative)} of its value"
        if a.digits is not None:
            lines.append(f"    so every result has at least {a.digits} correct digits")
    lines.append(f"    the largest error at {a.tried} random points: {a.seen:.1e}")
    low, high = bound.value
    lines.append(f"    the result lies between {low:.6g} and {high:.6g}")
    for text, line, near in a.turns:
        lines.append(
            f"    near the turn of {text} (line {line}) floats can go the other way: "
            f"where its sides are less than {_up(near)} apart"
        )
    used = library_functions(reading, a.way, a.result)
    if used:
        lines.append(f"    assumes the known accuracy of the C library in {', '.join(used)}")
    return lines


def _up(value: float) -> str:
    """Two digits, never less than the value."""
    text = f"{value:.1e}"
    if float(text) < value:
        head, _, power = text.partition("e")
        text = f"{float(head) + 0.1:.1f}e{power}"
    return text


def _box(box: Mapping[str, tuple[float, float]]) -> str:
    return ", ".join(f"{name} from {low:.6g} to {high:.6g}" for name, (low, high) in box.items())


def _accuracy_dict(
    reading: Reading, a: Accuracy, ranges: Mapping[str, tuple[Fraction, Fraction]]
) -> dict[str, Any]:
    bound = a.bound

    def finite(value: float) -> float | None:
        return value if math.isfinite(value) else None

    return {
        "result": a.result.name,
        "when": a.way.when or None,
        "from": {n: [str(low), str(high)] for n, (low, high) in ranges.items()},
        "largest_error": finite(bound.error),
        "largest_relative_error": finite(bound.relative),
        "correct_digits": a.digits,
        "between": [finite(end) for end in bound.value],
        "seen_at_random_points": a.seen,
        "points": a.tried,
        "boxes": bound.boxes,
        "without_a_bound": [
            {"reason": part.reason, "in": {n: list(side) for n, side in part.box.items()}}
            for part in bound.open[:20]
        ],
        "turns": [{"test": t, "line": n, "nearer_than": e} for t, n, e in a.turns],
        "c_library": library_functions(reading, a.way, a.result),
    }


def add_read(commands: Commands) -> None:
    text = (
        "read a function as a formula, compare it with one from a paper, bound its rounding error"
    )
    sub = commands.add_parser("read", help=text, description=text)
    sub.add_argument("function", metavar="FUNCTION", help="its name, or the end of its import name")
    sub.add_argument("--project", default=".", metavar="DIR", help="project directory")
    sub.add_argument(
        "--is",
        dest="formulas",
        action="append",
        default=[],
        metavar="FORMULA",
        help='a formula to compare with, such as "T = 2*pi*sqrt(a^3/mu)"; T is what it returns',
    )
    sub.add_argument(
        "--where",
        action="append",
        default=[],
        metavar="FACT",
        help='what is known of the inputs, such as "a > 0, 0 <= e < 1"',
    )
    sub.add_argument("--part", metavar="NAME", help="which of several results --is means")
    sub.add_argument(
        "--from",
        dest="ranges",
        action="append",
        default=[],
        metavar="RANGES",
        help="bound the rounding error for a=6500..42000,e=0..0.9",
    )
    sub.add_argument(
        "--with",
        dest="given",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="read it for this value of an argument, such as degree=3",
    )
    sub.add_argument(
        "--free",
        action="append",
        default=[],
        metavar="NAME",
        help="an argument that is an input although its default is None",
    )
    sub.add_argument(
        "--shape",
        action="append",
        default=[],
        metavar="NAME=N",
        help="an argument that is a vector of N numbers, or a matrix of NxM",
    )
    sub.add_argument(
        "--keep",
        dest="apart",
        action="append",
        default=[],
        metavar="FUNCTION",
        help="a called function that stays a name in the formula",
    )
    sub.add_argument(
        "--boxes",
        type=some_count,
        default=BOXES,
        metavar="N",
        help=f"the work for a bound, in parts of the range (default {BOXES})",
    )
    plain(sub, "read", _cmd_read)
