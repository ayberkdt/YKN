"""A formula for every input of a range: the ``formula`` study (ADR-0052).

A test at points shows its claim at those points. This study is about the source of the function
instead of its values. It says: for all inputs in the box, ``function`` returns ``formula`` up to
a stated error. Three things are looked at, none of them by running the function:

- on every way that an input of the box can take, the source computes the formula, by a
  derivation in exact algebra (:mod:`ykn.reading.compare`, ADR-0050);
- no input of the box leads to an exception;
- the rounding of the floats stays below the stated error on the whole box
  (:mod:`ykn.rounding`, ADR-0049).

The record holds only this statement. The audit reads the source again and proves it again, so
nothing in the record has to be believed. What it does rest on is listed: the accuracy of the C
library for functions like ``sin`` is an assumption with measured numbers behind it. A study
accepts it by name (``accept = ["c_library"]``); otherwise the verdict is ``conditional``. The
same holds for what the reader took for granted (``"reading"``), such as that a check it could
not read passes.

Fields: ``function`` (its import name), ``formula``, ``box`` (name to a number or ``[low,
high]``; an input that is left out has the value of its default), one of ``relative_error`` and
``absolute_error``, and if needed ``where`` (facts about the inputs), ``part`` (which of several
results), ``given`` (arguments with a value), ``boxes`` (the work for the bound) and ``accept``.
"""

from __future__ import annotations

import ast
import math
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.scope import number as exact
from ykn.evidence.scope import written
from ykn.evidence.studybase import ASSUMPTIONS, Invalid, number
from ykn.reading.accuracy import (
    Accuracy,
    accuracy,
    box_of,
    default_points,
    library_functions,
)
from ykn.reading.compare import Comparison, Mismatch, compare, limited, not_shown, replaced
from ykn.reading.formula import written as formula_text
from ykn.reading.function import Reading, Way, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.reading.vectors import in_short, names_of
from ykn.rounding import BOXES, unreachable
from ykn.rounding.intervals import Interval
from ykn.theory.formulas import FormulaError, Node, parse_expression

__all__ = ["ACCEPTABLE", "judge_formula", "shown_scope"]

#: What a study can accept by name.
ACCEPTABLE: Final[Mapping[str, str]] = {
    "c_library": "the C library is as accurate as it was measured to be",
    "reading": "what was taken for granted when the source was read",
    "where": "the claim itself says for which inputs of the box it holds",
}
_MOST_NAMES: Final = 24
_MOST_BOXES: Final = 200_000
_MOST_TEXT: Final = 2000
_DIGITS: Final = 100
_RELATION: Final = re.compile(r"(<=|>=|!=|<|>|=)")
#: What the reader takes an input for, which the box says of its inputs anyway.
_SAID_BY_THE_BOX: Final = ("is a float", "is a number", "is not None")
_FINITE: Final = "every number is finite"
#: Said of a called function that was not read; a result that needs one has no bound, so what is
#: said here belongs to a result that was not asked for.
_OF_ANOTHER_RESULT: Final = " returns the same for the same arguments"

Ranges = dict[str, tuple[Fraction, Fraction]]


def _text(value: object, key: str) -> str:
    if not isinstance(value, str) or not 0 < len(value.strip()) <= _MOST_TEXT:
        raise Invalid(f"{key} is a text of at most {_MOST_TEXT} characters")
    return value.strip()


def _texts(study: Mapping[str, Any], key: str) -> list[str]:
    value = study.get(key, [])
    if not isinstance(value, list | tuple) or len(value) > _MOST_NAMES:
        raise Invalid(f"{key} is a list of at most {_MOST_NAMES} texts")
    return [_text(own, key) for own in value]


def _box(study: Mapping[str, Any]) -> Ranges:
    box = study.get("box")
    if not isinstance(box, Mapping) or not 1 <= len(box) <= _MOST_NAMES:
        raise Invalid(f"box names 1 to {_MOST_NAMES} inputs, each a number or [low, high]")
    out: Ranges = {}
    for name, value in box.items():
        ends = list(value) if isinstance(value, list | tuple) else [value, value]
        if len(ends) != 2:
            raise Invalid(f"box.{name} is a number or [low, high]")
        for end in ends:
            number(end, f"box.{name}")
        low, high = (Fraction(str(end)) for end in ends)
        if low > high:
            raise Invalid(f"box.{name}: {low} is above {high}")
        out[str(name)] = (low, high)
    return out


def _tolerance(study: Mapping[str, Any]) -> tuple[str, float]:
    given = [key for key in ("relative_error", "absolute_error") if study.get(key) is not None]
    if len(given) != 1:
        raise Invalid("state either relative_error or absolute_error")
    return given[0], number(study[given[0]], given[0], positive=True)


def _lengths(study: Mapping[str, Any]) -> dict[str, tuple[int, ...]]:
    """How long the arrays among the inputs are: ``3``, or ``[3, 3]`` for a matrix."""
    shapes = study.get("shapes", {})
    if not isinstance(shapes, Mapping) or len(shapes) > _MOST_NAMES:
        raise Invalid("shapes says how long arrays are: {r: 3}")
    out = {}
    for name, value in shapes.items():
        shape = tuple(value) if isinstance(value, list | tuple) else (value,)
        whole = all(isinstance(n, int) and not isinstance(n, bool) and n > 0 for n in shape)
        if not whole or not 1 <= len(shape) <= 2 or math.prod(shape) > _MOST_NAMES:
            raise Invalid(f"shapes.{name} is a length such as 3, or two of them such as [3, 3]")
        out[str(name)] = shape
    return out


def _given(study: Mapping[str, Any]) -> dict[str, object]:
    given = study.get("given", {})
    if not isinstance(given, Mapping) or len(given) > _MOST_NAMES:
        raise Invalid("given sets arguments to a value: {degree: 3}")
    return {str(name): value for name, value in given.items()}


def judge_formula(
    study: Mapping[str, Any], sources: Sources | None
) -> tuple[list[str], dict[str, Any]]:
    """The reasons why the statement is not shown, and what was found."""
    asked, formula = (_text(study.get(key), key) for key in ("function", "formula"))
    ranges, (kind, most) = _box(study), _tolerance(study)
    accept = _texts(study, "accept")
    for name in accept:
        if name not in ACCEPTABLE:
            raise Invalid(f"accept names some of {', '.join(ACCEPTABLE)}")
    boxes = study.get("boxes", BOXES)
    if not isinstance(boxes, int) or isinstance(boxes, bool) or not 1 <= boxes <= _MOST_BOXES:
        raise Invalid(f"boxes is a whole number from 1 to {_MOST_BOXES}")
    values: dict[str, Any] = {"function": asked, "formula": formula, kind: most}
    values["box"] = _shown_box(ranges)
    if sources is None:
        return ["the source of the function is needed to check this, and it is not here"], values
    part = study.get("part")
    try:
        return _looked_at(
            _Asked(
                sources,
                sources.find(asked),
                formula,
                ranges,
                _texts(study, "where"),
                _given(study),
                None if part is None else _text(part, "part"),
                _lengths(study),
            ),
            (kind, most),
            accept,
            boxes,
            values,
        )
    except Unreadable as error:
        line = f" (line {error.line})" if error.line else ""
        return [f"{asked} is not read: {error.reason}{line}"], values
    except (Mismatch, LookupError) as error:
        return [str(error.args[0])], values


@dataclass(frozen=True, slots=True)
class _Asked:
    """What a study says, with the function that it means."""

    sources: Sources
    symbol: str
    formula: str
    ranges: Ranges
    where: Sequence[str]
    given: Mapping[str, object]
    part: str | None
    shapes: Mapping[str, tuple[int, ...]]

    def compared(
        self, fixed: Mapping[str, Fraction]
    ) -> tuple[Reading, list[Comparison], list[str], list[str]]:
        """The function and the comparison, with some inputs as the numbers that they are.

        Then what the box says of the inputs, and what else was said of them, which is a
        condition of every way.
        """
        reading = read(
            self.sources.index,
            self.symbol,
            inline=True,
            known={**self.given, **fixed},
            free=[name for name in self.ranges if name not in fixed],
            shapes=self.shapes,
        )
        named = {_head(name) for name in self.ranges}
        if stray := sorted(named - {name for name, _ in reading.arguments}):
            said = ", ".join(name for name, _ in reading.arguments) or "none"
            raise Mismatch(
                f"box: {stray[0]} is no argument of {reading.name}; its arguments: {said}"
            )
        ranges = {**default_points(reading, self.sources.index), **self.ranges}
        where = [_filled(reading, fact, fixed) for fact in self.where]
        reading, facts = limited(reading, where), _facts(reading, ranges)
        formula = _filled(reading, self.formula, fixed)
        return reading, compare(reading, formula, where=facts, part=self.part), facts, where

    def without(
        self,
        reading: Reading,
        way: Way,
        found: Comparison,
        turns: Collection[int],
        facts: Sequence[str],
    ) -> bool:
        """Whether the formula holds on a way also where the comparisons at ``turns`` do not."""
        kept = tuple(c for c in way.conditions if c.line not in turns)
        alone = replace(reading, ways=(replace(way, conditions=kept),))
        return _shown(compare(alone, found.formula, where=facts, part=self.part))


def _looked_at(
    asked: _Asked,
    tolerance: tuple[str, float],
    accept: Sequence[str],
    boxes: int,
    values: dict[str, Any],
) -> tuple[list[str], dict[str, Any]]:
    whole, found, facts, where = asked.compared({})
    single = {n: a for n, (a, b) in asked.ranges.items() if a == b and n.isidentifier()}
    if single and not _shown(found):
        # at t = 0 a formula can hold that holds at no other time
        other = asked.compared(single)
        if _shown(other[1]):
            whole, found, facts, where = other
    names = {name for pair in whole.inputs for name in pair}
    ranges = {**default_points(whole, asked.sources.index), **asked.ranges}
    box = box_of(whole, {n: side for n, side in ranges.items() if n in names})
    reasons = [
        f"it raises {way.raises} when {way.when}, which inputs of the box can reach"
        for way in whole.ways
        if way.raises and _reached(whole, way, box)
    ]
    met = [
        (way, own)
        for way, own in zip(whole.returning(), found, strict=True)
        if _reached(whole, way, box)
    ]
    kept = accuracy(whole, box, boxes=boxes, only={name for own in found for name in own.about})
    limits: list[str] = []
    for way, own in met:
        reasons += _against(own, not_shown(whole, way, own.conditions, box))
        limits += not_shown(whole, _alone(way), where, box)
        turns = {n: text for a in kept if a.way is way for text, n, _ in a.turns if n}
        if own.verdict == "same" and turns and not asked.without(whole, way, own, turns, facts):
            reasons.append(
                f"it is {own.formula} only when {own.when}, and next to the turn floats can go "
                f"the other way: {'; '.join(f'{t} (line {n})' for n, t in turns.items())}"
            )
    if not met and not reasons:
        reasons.append("no input of the box gets to a result")
    reasons += [r for a in kept if (r := _too_far(a, *tolerance)) is not None]
    library = sorted({f for a in kept for f in library_functions(whole, a.way, a.result)})
    order = [name for name, _ in whole.arguments]
    ranges = dict(sorted(ranges.items(), key=lambda item: order.index(_head(item[0]))))
    used = {name for own in found for name in _used(whole, own.formula)}
    digits = [a.digits for a in kept if a.digits is not None]
    values.update(
        symbol=asked.symbol,
        path=whole.path,
        line=whole.line,
        box=_shown_box(ranges),
        constants={n: _plain(v) for n, v in whole.constants if n in used},
        ways=len(met),
        read_for=_read_for(whole, asked.given),
        counterexamples=_counterexamples(whole, met),
        limits=sorted(set(limits)),
        bound_absolute=max((a.bound.error for a in kept), default=None),
        bound_relative=_finite(max((a.bound.relative for a in kept), default=math.inf)),
        correct_digits=min(digits, default=None) if len(digits) == len(kept) else None,
        c_library=library,
        accept=list(accept),
    )
    read_so = _taken_for_granted([way for way, _ in met], ranges)
    values["granted"], values[ASSUMPTIONS] = _rests_on(library, read_so, values["limits"], accept)
    return reasons, values


def _head(name: str) -> str:
    """The argument that an input is a part of: ``state`` for ``state[0]``."""
    return name.partition("[")[0].partition(".")[0]


def _used(reading: Reading, formula: str) -> set[str]:
    """The names in a formula that could be read before."""
    parts = _RELATION.split(in_short(reading, formula))[::2]
    return {name for part in parts for name in parse_expression(part).names()}


def shown_scope(values: Mapping[str, Any]) -> dict[str, Any]:
    """What the study was shown for, as the scope of a record: the box, and set arguments."""
    box: dict[str, Any] = {
        name: {"points": [low]} if low == high else {"interval": [low, high]}
        for name, (low, high) in values.get("box", {}).items()
    }
    for name, value in values.get("read_for", {}).items():
        box[name] = {"set" if isinstance(exact(value), type(None)) else "points": [value]}
    return box


def _read_for(reading: Reading, given: Mapping[str, object]) -> dict[str, Any]:
    """The arguments that the source was read with a value for, as a record writes them."""
    said: dict[str, object] = {name: _default(text) for name, text in reading.defaults}
    said |= given
    return {
        name: str(value).lower()
        if isinstance(value, bool)
        else str(value)
        if not isinstance(value, int | float | str)
        else written(value)
        for name, value in said.items()
    }


def _default(text: str) -> object:
    """The value of a default; a function or a type as the source calls it, ``math.sin``."""
    try:
        return ast.literal_eval(text)
    except ValueError:
        return text


def _shown_box(ranges: Ranges) -> dict[str, list[Any]]:
    return {name: [_plain(low), _plain(high)] for name, (low, high) in ranges.items()}


def _plain(value: Fraction) -> Any:
    """The number as a record writes it, with all of its digits."""
    short = written(float(value))
    if exact(short) == value:
        return short
    with localcontext(prec=_DIGITS):
        digits = written(format(Decimal(value.numerator) / value.denominator, "f"))
    if exact(digits) != value:
        raise Mismatch(f"{float(value)!r} stands for a number with too many digits to record")
    return digits


def _filled(reading: Reading, formula: str, fixed: Mapping[str, Fraction]) -> str:
    """The formula with numbers in the place of some names."""
    if not fixed:
        return formula
    numbers = {name: _number(value) for name, value in fixed.items()}
    parts = _RELATION.split(in_short(reading, formula))
    try:
        return "".join(
            part if k % 2 else f" {formula_text(replaced(parse_expression(part), numbers))} "
            for k, part in enumerate(parts)
        )
    except FormulaError as error:
        raise Mismatch(str(error)) from None


def _number(value: Fraction) -> Node:
    top: Node = Node("number", text=str(abs(value.numerator)))
    node = Node("over", (top, Node("number", text=str(value.denominator))))
    return Node("negate", (node,)) if value < 0 else node


def _facts(reading: Reading, ranges: Ranges) -> list[str]:
    """The box as facts about the inputs, under the names that the formula has for them."""
    out = []
    for short, name in reading.inputs:
        side = ranges.get(short) or ranges.get(name)
        if side is not None:
            low, high = side
            out += [f"{short} = {low}"] if low == high else [f"{low} <= {short} <= {high}"]
            if low >= 0 or high < 0:  # what this says of the sign, for the rules on signs
                out.append(f"{short} {'!=' if high < 0 else '>' if low > 0 else '>='} 0")
    return out


def _reached(reading: Reading, way: Way, box: Mapping[str, Interval]) -> bool:
    """Whether some input of the box may go this way; ``True`` where that is not settled."""
    if not way.conditions:
        return True
    return not unreachable(reading.program(way, way.conditions[0].test.left), box)


def _counterexamples(
    reading: Reading, found: Sequence[tuple[Way, Comparison]]
) -> list[dict[str, Any]]:
    """The points at which the function and the formula have different values."""
    out = []
    for way, own in found:
        if own.verdict == "differs" and own.values is not None:
            names = {short: name for name, short in names_of(reading, way).short.items()}
            point = {names.get(name, name): _plain(Fraction(text)) for name, text in own.at}
            out.append({"point": point, "returned": own.values[0], "expected": own.values[1]})
    return out


def _alone(way: Way) -> Way:
    """The way without what ``where`` said of the inputs."""
    return replace(way, conditions=tuple(c for c in way.conditions if c.line))


def _shown(found: Sequence[Comparison]) -> bool:
    return all(own.verdict == "same" and not own.provided for own in found)


def _against(found: Comparison, open_ones: Sequence[str]) -> list[str]:
    """What speaks against the formula on one way through the function."""
    said = found.formula + (f" when {found.when}" if found.when else "")
    if found.inside:
        return [
            f"{', '.join(found.inside)} in {found.formula} is worked out inside the function: "
            "write the formula in what goes in"
        ]
    if found.verdict == "same":
        if found.provided:
            return [f"it is {said} only if {' and '.join(found.provided)}: say so in where"]
        if open_ones:
            return [
                f"{said} means something only while {' and '.join(open_ones)}, which is not "
                "shown for every input of the box"
            ]
        return []
    if found.verdict == "differs":
        point = ", ".join(f"{name} = {value}" for name, value in found.at)
        assert found.values is not None
        code, other = found.values
        which = f" for {found.result}" if found.components else ""
        why = f" ({found.note})" if found.note else ""
        return [f"it is not {said}: at {point} it gives {code}{which}, the formula {other}{why}"]
    seen = f"; it agrees at {found.points} points" if found.points else ""
    return [f"that it is {said} has no derivation{seen}"]


def _too_far(a: Accuracy, kind: str, most: float) -> str | None:
    bound = a.bound.relative if kind == "relative_error" else a.bound.error
    when = f" when {a.way.when}" if a.way.conditions else ""
    if math.isinf(bound):
        why = "the result can be 0, where a relative error says nothing: state absolute_error"
        why = a.bound.open[0].reason if a.bound.open else why
        return f"no bound for the rounding of {a.result.name}{when}: {why}"
    if bound > most:
        return f"the rounding of {a.result.name}{when} is bounded by {bound:.2e}, not {most:.2e}"
    return None


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _taken_for_granted(ways: Sequence[Way], ranges: Ranges) -> list[str]:
    """What the reader could not check on the ways that inputs of the box take."""
    said = {
        text for way in ways for text, *_ in way.assumed if not text.endswith(_OF_ANOTHER_RESULT)
    }
    return sorted(said - {_FINITE, *(f"{n} {what}" for n in ranges for what in _SAID_BY_THE_BOX)})


def _rests_on(
    library: Sequence[str], read_so: Sequence[str], limits: Sequence[str], accept: Sequence[str]
) -> tuple[list[str], list[str]]:
    """What the study accepted of what the answer rests on, and what it did not."""
    granted, left = [], []
    if library and "c_library" in accept:
        granted += [f"the accuracy of {name} in the C library" for name in library]
    elif library:
        left.append(
            f"the C library is as accurate as it was measured to be ({', '.join(library)}); "
            'accept = ["c_library"] says that this is taken for granted'
        )
    if read_so and "reading" in accept:
        granted += read_so
    elif read_so:
        left.append(
            f'{"; ".join(read_so)}; accept = ["reading"] says that this is taken for granted'
        )
    if limits and "where" not in accept:
        left.append(
            f"it is shown only where {' and '.join(limits)}, and the scope of a record cannot "
            'say so; accept = ["where"] says that the claim does'
        )
    return granted, left
