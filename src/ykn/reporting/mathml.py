"""Formulas set the way they stand in a book, for pages (ADR-0045).

The browser does the setting: MathML is part of HTML, so a page needs no script and loads
nothing. ``m1`` becomes an m with a small 1, ``omega`` the letter, ``x''`` an x with two dots, and
a slash a fraction. A reader who cannot see the page gets the formula as it was typed.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Final

from ykn.reporting.markup import Html, tag
from ykn.theory.formulas import Formula, Node, parse_expression

__all__ = ["equal", "expression", "formula", "quantity", "quantity_alone", "vanishing"]

_GREEK: Final = (
    "alpha",
    "beta",
    "gamma",
    "delta",
    "epsilon",
    "zeta",
    "eta",
    "theta",
    "iota",
    "kappa",
    "lambda",
    "mu",
    "nu",
    "xi",
    "omicron",
    "pi",
    "rho",
    "varsigma",
    "sigma",
    "tau",
    "upsilon",
    "phi",
    "chi",
    "psi",
    "omega",
)
_LETTERS: Final = {name: chr(0x3B1 + i) for i, name in enumerate(_GREEK)}
_LETTERS_LARGE: Final = {name.capitalize(): letter.upper() for name, letter in _LETTERS.items()}
_SIGNS: Final = {"!=": "\u2260", ">=": "\u2265", "<=": "\u2264"}
_TIMES: Final = tag("mo", "\u2062")  # a product is written by standing together
_APPLY: Final = tag("mo", "\u2061")


def _parts(name: str) -> tuple[Html, Html | None]:
    """The letter of a name with its dots, and what stands below it."""
    base = name.rstrip("'")
    found = re.fullmatch(r"([A-Za-z]+?)_?([0-9]+|(?<=_)[A-Za-z0-9_]+)?", base)
    word, below = (found[1], found[2]) if found else (base, None)
    letter = tag("mi", _LETTERS.get(word) or _LETTERS_LARGE.get(word) or word)
    times = len(name) - len(base)
    if times in (1, 2):
        dots = tag("mo", "\u02d9" if times == 1 else "\u00a8")
        letter = tag("mover", letter, dots, accent="true")
    elif times:
        letter = tag("msup", letter, tag("mo", "\u2032" * times))
    if not below:
        return letter, None
    return letter, tag("mn" if below.isdigit() else "mi", below.replace("_", " "))


def quantity(name: str) -> Html:
    """A name as a symbol: ``m1``, ``omega``, ``Delta_v``."""
    letter, below = _parts(name)
    return letter if below is None else tag("msub", letter, below)


def _row(*parts: Html) -> Html:
    return parts[0] if len(parts) == 1 else tag("mrow", *parts)


def _fence(inner: Html) -> Html:
    ends = [tag("mo", sign, lspace="0", rspace="0") for sign in "()"]
    return tag("mrow", ends[0], inner, ends[1])


def _number(text: str) -> Html:
    value = Fraction(text)
    if value.denominator == 1 or not re.search("[eE]", text):
        return tag("mn", text)
    digits, _, power = text.lower().partition("e")
    ten = tag("msup", tag("mn", "10"), tag("mn", str(int(power))))
    return tag("mrow", tag("mn", digits), tag("mo", "\u00d7"), ten)


def _set(node: Node, level: int = 0) -> Html:
    """The markup of a part. ``level``: 1 inside a sum, 2 inside a product, 3 under a power."""
    kind, parts = node.kind, node.parts
    if kind == "number":
        return _number(node.text)
    if kind == "name":
        return quantity(node.text)
    if kind == "over":
        out = tag("mfrac", _set(parts[0]), _set(parts[1]))
        return _fence(out) if level == 3 else out
    if kind == "power":
        power = tag("mn", str(node.power))
        if parts[0].kind == "name":
            letter, low = _parts(parts[0].text)
            if low is not None:
                return tag("msubsup", letter, low, power)
        return tag("msup", _set(parts[0], 3), power)
    if kind == "rate":
        if parts[0].kind == "name":
            return quantity(parts[0].text + "'" * node.power)
        times = tag("mn", str(node.power)) if node.power > 1 else None
        d, t = tag("mi", "d"), tag("mi", "t")
        above = tag("msup", d, times) if times else d
        below = tag("mrow", d, tag("msup", t, times) if times else t)
        return tag("mrow", tag("mfrac", above, below), _fence(_set(parts[0])))
    if kind == "call":
        if node.text == "sqrt":
            return tag("msqrt", _set(parts[0]))
        inner = _set(parts[0])
        plain = parts[0].kind == "name"
        gap = tag("mspace", width="0.17em") if plain else None
        name = tag("mi", node.text)
        return tag("mrow", name, _APPLY, gap, inner if plain else _fence(inner))
    if kind == "times":
        out = tag("mrow", _set(parts[0], 2), _TIMES, *_gap(node), _set(parts[1], 2))
        return _fence(out) if level == 3 else out
    if kind == "negate":
        out = tag("mrow", tag("mo", "\u2212"), _set(parts[0], 2))
    else:
        sign = tag("mo", "+" if kind == "add" else "\u2212")
        out = tag("mrow", _set(parts[0], 0), sign, _set(parts[1], 1 if kind == "subtract" else 0))
        if kind == "subtract" and parts[1].kind in ("add", "subtract"):
            out = tag("mrow", _set(parts[0], 0), sign, _fence(_set(parts[1])))
    return _fence(out) if level >= 2 else out


def _gap(node: Node) -> tuple[Html, ...]:
    """A little room between the factors of a product, and a dot between two numbers."""
    left, right = node.parts
    while left.kind == "times":
        left = left.parts[1]
    if right.kind in ("add", "subtract"):
        return ()  # the bracket keeps them apart
    if left.kind == "number" and right.kind == "number":
        return (tag("mo", "\u22c5"),)
    return (tag("mspace", width="0.17em"),)


def _math(inner: Html, spoken: str, alone: bool) -> Html:
    return tag("math", inner, displaystyle="true" if alone else None, alttext=spoken)


def formula(own: Formula, *, alone: bool = False, near: bool = False) -> Html:
    """A formula with its relation; ``alone`` on a line it has room for large fractions.

    ``near`` is for an equation that only says what is dropped.
    """
    sign = tag("mo", "\u2248" if near else _SIGNS.get(own.relation, own.relation))
    return _math(tag("mrow", _set(own.left), sign, _set(own.right)), own.text, alone)


def quantity_alone(name: str) -> Html:
    """A single symbol in a sentence."""
    return _math(quantity(name), name, False)


def equal(name: str, text: str) -> Html:
    """``name = value`` for a value that is written out."""
    words = f"{name} = {text}"
    # a root comes with its size in words
    own = tag("mtext", text) if "about" in text else _set(parse_expression(text))
    return _math(tag("mrow", quantity(name), tag("mo", "="), own), words, False)


def expression(text: str, *, alone: bool = False) -> Html:
    """An expression from its text."""
    return _math(_row(_set(parse_expression(text))), text, alone)


def vanishing(text: str, most: int) -> Html:
    """``text = 0``; a sum with more than ``most`` characters gets a line for each term."""
    whole, end = parse_expression(text), (tag("mo", "="), tag("mn", "0"))
    lines: list[tuple[Html, ...]] = []
    while len(text) > most and whole.kind in ("add", "subtract"):
        sign = tag("mo", "+" if whole.kind == "add" else "\u2212", form="infix")
        whole, last = whole.parts
        lines.append((sign, _set(last, 1)))
    lines = [(_set(whole),), *reversed(lines)]
    lines[-1] += end
    if len(lines) == 1:
        return _math(tag("mrow", *lines[0]), f"{text} = 0", True)
    rows = [tag("mtr", tag("mtd", tag("mrow", *line))) for line in lines]
    return _math(tag("mtable", *rows, displaystyle="true"), f"{text} = 0", True)
