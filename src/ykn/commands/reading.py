"""What a function computes, read from its source: ``ykn read`` (ADR-0050)."""

from __future__ import annotations

import argparse
import ast
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, load_config
from ykn._core.patience import TooLong, patience
from ykn._core.text import in_words
from ykn.commands.shell import CommandError, ExitCode, Reply, not_read, plain, some_count
from ykn.reading.accuracy import (
    Accuracy,
    accuracy,
    box_of,
    default_points,
    library_functions,
)
from ykn.reading.compare import Comparison, Mismatch, compare
from ykn.reading.formula import number_text, short_name
from ykn.reading.function import LENGTHS, Reading, Way, read
from ykn.reading.project import Sources
from ykn.reading.together import Together
from ykn.reading.values import Unreadable
from ykn.rounding.search import BOXES

if TYPE_CHECKING:
    from ykn.commands.shell import Commands

_MOST_LINES: Final = 14
#: How many seconds a question gets. Exact algebra can need some; whoever wants more says so.
_SECONDS: Final = 600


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
        with patience(args.seconds or _SECONDS):
            return _read(args)
    except TooLong as late:
        raise CommandError(
            f"{args.function} is left aside: {late} (--seconds gives it more)",
            kind="too_long",
            code=ExitCode.INCOMPLETE,
        ) from None


def _read(args: argparse.Namespace) -> Reply:
    try:
        sources = Sources.of(load_config(cwd=Path(args.project)))
        symbol = sources.find(args.function)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    except LookupError as exc:
        raise CommandError(str(exc.args[0]), kind="unknown_name") from None
    if args.in_part and (args.formulas or args.ranges):
        what = "--is" if args.formulas else "--from"
        raise CommandError(f"{what} needs all of a function, not a part of it", kind="bad_usage")
    options: dict[str, Any] = {
        "known": _known(args.given),
        "free": args.free,
        "shapes": _shapes(args.shape),
        "apart": [_found(sources, name) for name in args.apart],
        "lengths": LENGTHS,
    }
    ranges = _ranges(args.ranges)
    try:
        reading = _as_far_as_asked(sources, symbol, options, in_part=args.in_part)
    except Unreadable as exc:
        where = f" ({exc.path}:{exc.line})" if exc.path and exc.line else ""
        more = "" if args.in_part else "; --in-part reads the rest"
        raise CommandError(
            f"{symbol} is not read: {exc.reason}{where}{more}",
            kind="unreadable",
            code=ExitCode.INCOMPLETE,
        ) from None
    arguments = {name for name, _ in reading.arguments}
    if strange := [name for name in args.free if name not in arguments]:
        raise CommandError(f"--free: {symbol} has no argument {strange[0]}", kind="bad_usage")
    payload: dict[str, Any] = {"command": "read", **reading.to_dict()}
    for way, row in zip(reading.ways, payload["ways"], strict=True):
        if not way.raises and (whole := Together(reading, way)).shorter:
            row["vectors"] = [
                {"name": line.name, "formula": line.formula, "numbers": list(line.numbers)}
                for line in whole.lines()
            ]
    lines = _heading(reading)
    for way in reading.ways:
        lines += _way(reading, way)
    lines += _granted(reading)
    code = ExitCode.OK
    if reading.partly:
        if reading.unread:
            lines += ["", *(f"  {text}" for text in not_read(reading.unread))]
        return Reply(code, payload, lines)
    if args.formulas:
        found = _compared(reading, args)
        payload["comparisons"] = [_comparison_dict(c) for _, c in found]
        lines += ["", *(line for way, c in found for line in _said(c, Together(reading, way)))]
        if any(c.verdict == "differs" for _, c in found):
            code = ExitCode.POLICY_VIOLATION
        elif any(c.verdict != "same" for _, c in found):
            code = ExitCode.INCOMPLETE
    if ranges:
        rows = _rounded(sources, symbol, options, ranges, args.boxes)
        payload["rounding"] = [_accuracy_dict(*row) for row in rows]
        lines += ["", *(line for row in rows for line in _bounded(*row))]
        if any(math.isinf(row[1].bound.error) for row in rows) and code == ExitCode.OK:
            code = ExitCode.INCOMPLETE
    elif not args.formulas:
        lines += ["", *_next(reading, args)]
    return Reply(code, payload, lines)


def _as_far_as_asked(
    sources: Sources, symbol: str, options: Mapping[str, Any], *, in_part: bool
) -> Reading:
    try:
        return read(sources.index, symbol, **options)
    except Unreadable:
        if not in_part:
            raise
    return read(sources.index, symbol, **options, partly=True)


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


def _way(reading: Reading, way: Way) -> list[str]:
    lines, indent = [], "  "
    whole = Together(reading, way)
    when = " and ".join(text for text in (whole.when, *way.answers) if text)
    if len(reading.ways) > 1:
        lines.append(f"  when {when}:" if when else "  always:")
        indent = "    "
    if way.raises:
        where = f"line {way.line}" if way.path == reading.path else f"{way.path}:{way.line}"
        return [*lines, f"{indent}raises {way.raises} ({where})"]
    said = whole.lines()
    last = next((k for k in range(len(said), 0, -1) if not said[k - 1].returned), 0)
    first = [f"{line.name} = {line.formula}" for line in said[:last]]
    if len(first) > _MOST_LINES:
        left = len(first) - _MOST_LINES + 1
        first = [*first[: _MOST_LINES - 4], f"... {left} more", *first[-3:]]
    lines += [indent + text for text in first]
    lines += [f"{indent}{line.name} = {line.formula}" for line in said[last:]]
    if any(line.returned for line in said[:last]):  # it does not stand last
        names = ", ".join(line.name for line in said if line.returned)
        lines.append(f"{indent}returned: {names}")
    own = reading.symbol.rpartition(".")[2]
    lines += [f"{indent}{label.strip('.') or own} is {word}" for label, word in way.others]
    lines += [
        f"{indent}line {n} can return something else, and that is not followed"
        for n in way.elsewhere
    ]
    if not way.results and not way.others and not way.elsewhere:
        lines.append(f"{indent}returns nothing")
    return lines


def _granted(reading: Reading) -> list[str]:
    """What the formula stands on besides the source."""
    lines = []
    if own := _renamed(reading):
        lines.append("  where " + ", ".join(own))
    if reading.constants:
        said = (f"{name} = {number_text(value)}" for name, value in reading.constants)
        lines.append("  with " + ", ".join(said))
    if reading.defaults:
        said = (f"{name}={value}" for name, value in reading.defaults)
        lines.append(f"  read for {', '.join(said)}, the default (--with and --free change that)")
    if reading.given:
        said = (f"{name}={value}" for name, value in reading.given)
        lines.append(f"  read for {', '.join(said)}, as --with says")
    if reading.lengthened:
        one = next(iter(reading.lengthened))
        longer = "x".join(str(n + 1) for n in reading.lengthened[one])
        lines.append(
            f"  read for {reading.for_lengths}, which the source leaves open "
            f"(--shape {one}={longer} changes that)"
        )
    for name, reason in reading.apart:
        lines.append(f"  {name} stays a name: {reason}")
    lines += [f"  taken for granted at {text}" for text in reading.granted]
    return ["", *lines] if lines else []


def _renamed(reading: Reading) -> list[str]:
    """What the inputs are in the source, for those that have another name there."""
    pairs = _in_order(reading)
    short = {name: own for own, name in pairs}
    arrays = {
        name: [f"{name}[{k}]" for k in range(shape[0])]
        for name, shape in reading.shapes.items()
        if len(shape) == 1 and all(f"{name}[{k}]" in short for k in range(shape[0]))
    }
    out, told = [], set[str]()
    parts = Counter(name.partition("[")[0] for own, name in pairs if own == short_name(name))
    for own, name in pairs:
        array = name.rpartition("[")[0]
        base = name.partition("[")[0]
        if name == own or name in told or base in told:
            continue
        if "[" in array and own == short_name(name) and parts[base] > 2:  # P_0_1 is P[0][1]
            out.append(f"{own} is {name} and so on")
            told.add(base)
            continue
        if len(arrays.get(array, ())) < 3:
            out.append(f"{own} is {name}")
            continue
        told.update(arrays[array])
        first, last = short[arrays[array][0]], short[arrays[array][-1]]
        out.append(f"{first} to {last} are the numbers of {array}")
    return out


def _in_order(reading: Reading) -> list[tuple[str, str]]:
    """The inputs in the order of the arguments, and ``r[2]`` before ``r[10]``."""
    places = {name: k for k, (name, _) in enumerate(reading.arguments)}

    def place(pair: tuple[str, str]) -> tuple[int, list[int | str]]:
        parts = re.split(r"(\d+)", pair[1])
        head = re.split(r"[.\[]", pair[1])[0]
        return places.get(head, len(places)), [int(p) if k % 2 else p for k, p in enumerate(parts)]

    return sorted(reading.inputs, key=place)


def _next(reading: Reading, args: argparse.Namespace) -> list[str]:
    way = next(reading.returning(), None)
    if way is None or not way.results:
        return []
    names = [name for name, _ in _in_order(reading)] or ["x"]
    same = [f"--shape {text}" for text in args.shape] + [f"--with {text}" for text in args.given]
    asked = " ".join([f"ykn read {reading.name}", *same])
    return [
        f'compare it: {asked} --is "<the formula of your paper>"',
        f"how far floats stray: {asked} --from " + ",".join(f"{name}=1..2" for name in names[:3]),
    ]


# --- a formula from elsewhere --------------------------------------------------------------------


def _compared(reading: Reading, args: argparse.Namespace) -> list[tuple[Way, Comparison]]:
    try:
        return [
            each
            for formula in args.formulas
            for each in zip(
                reading.returning(),
                compare(reading, formula, where=args.where, part=args.part, from_a_book=True),
                strict=True,
            )
        ]
    except Mismatch as exc:
        raise CommandError(str(exc), kind="bad_formula") from None


def _said(c: Comparison, whole: Together) -> list[str]:
    first, *rest = _said_plainly(c, whole)
    return [first, *([f"    read as {c.read_as}"] if c.read_as else []), *rest]


def _said_plainly(c: Comparison, whole: Together) -> list[str]:
    when = f" when {whole.when}" if c.when else ""
    if c.verdict == "same":
        lines = [f"  the same as {c.formula}{when}, by exact algebra"]
        if c.provided:
            lines.append(f"    provided that {' and '.join(c.provided)}, which --where can say")
        if c.conditions:
            only = " and ".join(map(whole.short, c.conditions))
            shown = "that is shown" if c.powers else "both mean something only"
            lines.append(f"    {shown} while {only}")
            if c.powers:
                lines.append("    a power such as x^0.8 is taken as exp(0.8*log(x))")
        return lines
    if c.verdict == "differs":
        return _differs(c, when)
    lines = [f"  not decided: {c.formula}{when}"]
    left = [own.result for own in c.components if own.verdict != "same"]
    of = f" for {in_words(left)}" if left else ""
    if c.verdict == "agrees":
        lines.append(
            f"    the same at {c.points} points in forty digits, but no derivation was found{of}"
        )
    else:
        lines[0] += f"; no point could be tried{of}"
    if c.note:
        lines.append(f"    {c.note}")
    return lines


def _differs(c: Comparison, when: str) -> list[str]:
    """One point at which the two have different values, of a vector for the first such number."""
    lines = [f"  not the same as {c.formula}{when}"]
    wrong = [own for own in c.components if own.verdict == "differs"]
    of = f" for {c.result}" if wrong else ""
    if wrong:
        verb = "differs" if len(wrong) == 1 else "differ"
        lines.append(f"    {in_words([own.result for own in wrong])} {verb}")
    assert c.values is not None
    point = ", ".join(f"{name} = {value}" for name, value in c.at)
    code, other = c.values
    lines.append(f"    at {point}: the code gives {code}{of}, the formula {other}")
    factor = c.factor or (wrong[0].factor if wrong else None)
    if factor is not None:
        whole = f" the formula{'' if c.factor else of}"
        lines.append(f"    the code gives {factor} times{whole}, wherever it was tried")
    if c.note:
        lines.append(f"    {c.note}")
    return lines


def _comparison_dict(c: Comparison) -> dict[str, Any]:
    each = {"components": [_comparison_dict(own) for own in c.components]} if c.components else {}
    return {
        "verdict": c.verdict,
        "result": c.result,
        "formula": c.formula,
        "read_as": c.read_as or None,
        "when": c.when or None,
        "at": dict(c.at) or None,
        "code_gives": c.values[0] if c.values else None,
        "formula_gives": c.values[1] if c.values else None,
        "factor": c.factor,
        "points": c.points,
        "conditions": list(c.conditions),
        "provided": list(c.provided),
        "note": c.note or None,
        **each,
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
        given = {**default_points(whole, sources.index), **ranges}
        found = accuracy(whole, box_of(whole, given), boxes=boxes)
    except Unreadable as exc:
        raise CommandError(
            f"no bound: {exc.reason}", kind="unreadable", code=ExitCode.INCOMPLETE
        ) from None
    except LookupError as exc:
        raise CommandError(str(exc.args[0]), kind="bad_usage") from None
    return [(whole, one, given) for one in found]


def _bounded(
    reading: Reading, a: Accuracy, ranges: Mapping[str, tuple[Fraction, Fraction]]
) -> list[str]:
    names = {name for pair in reading.inputs for name in pair}
    where = ", ".join(
        f"{name} = {number_text(low)}"
        if low == high
        else f"{name} from {number_text(low)} to {number_text(high)}"
        for name, (low, high) in ranges.items()
        if name in names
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
        "--in-part",
        action="store_true",
        help="give what is not read the name «its source» and go on, instead of saying no",
    )
    sub.add_argument(
        "--boxes",
        type=some_count,
        default=BOXES,
        metavar="N",
        help=f"the work for a bound, in parts of the range (default {BOXES})",
    )
    sub.add_argument(
        "--seconds",
        type=some_count,
        metavar="N",
        help=f"how long it may take before it is left aside (default {_SECONDS})",
    )
    plain(sub, "read", _cmd_read)
