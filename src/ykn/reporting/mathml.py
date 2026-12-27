"""Formulas set the way they stand in a book, for pages (ADR-0045).

The browser does the setting: MathML is part of HTML, so a page needs no script and loads
nothing. ``m1`` becomes an m with a small 1, ``omega`` the letter, ``x''`` an x with two dots, and
a slash a fraction. Vectors are bold and ``curl(E)`` is written with a nabla (:class:`Setter`). A
reader who cannot see the page gets the formula as it was typed.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from fractions import Fraction
from typing import Final

from ykn.reporting.markup import Html, tag
from ykn.theory.formulas import Formula, Node, parse_expression
from ykn.theory.notation import AXES, written

__all__ = [
    "Setter",
    "equal",
    "expression",
    "formula",
    "quantity",
    "quantity_alone",
    "vanishing",
]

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
#: What programs call them: ``eps`` for the electric constant.
_SHORT: Final = {"eps": _LETTERS["epsilon"]}
_LETTERS_LARGE: Final = {name.capitalize(): letter.upper() for name, letter in _LETTERS.items()}
_SIGNS: Final = {"!=": "\u2260", ">=": "\u2265", "<=": "\u2264"}
_TIMES: Final = tag("mo", "\u2062")  # a product is written by standing together
_APPLY: Final = tag("mo", "\u2061")
_NABLA: Final = tag("mi", "\u2207", mathvariant="normal")
_PARTIAL: Final = tag("mi", "\u2202", mathvariant="normal")
#: Where the bold letters start in Unicode: for ``A``, ``a``, a capital Alpha and a small one.
_BOLD: Final = (("A", "Z", 0x1D400), ("a", "z", 0x1D41A), ("\u0391", "\u03a9", 0x1D6A8))
_BOLD_GREEK: Final = ("\u03b1", "\u03c9", 0x1D6C2)


def _bold(text: str) -> str:
    """The letters of a vector. They are characters of their own, so no font has to be bold."""
    out = ""
    for letter in text:
        for first, last, start in (*_BOLD, _BOLD_GREEK):
            if first <= letter <= last:
                letter = chr(start + ord(letter) - ord(first))
                break
        out += letter
    return out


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


def _table(lines: Iterable[Iterable[Html]], spoken: str) -> Html:
    """A formula in several lines."""
    rows = [tag("mtr", tag("mtd", tag("mrow", *line))) for line in lines]
    return _math(tag("mtable", *rows, displaystyle="true"), spoken, True)


class Setter:
    """Sets the formulas of one theory.

    ``vectors`` are the names that are written in bold. ``partial`` says that things depend on
    the place too, so a rate of change is written with a round d.
    """

    def __init__(self, vectors: Collection[str] = (), *, partial: bool = False) -> None:
        self.vectors = frozenset(vectors)
        self.partial = partial

    def _parts(self, name: str) -> tuple[Html, Html | None, str]:
        """The letter of a name with its dots, what stands below it, and along what it changes."""
        base = name.rstrip("'")
        whole, _, rest = base.partition(".")
        component, _, along = rest.partition("_")
        found = re.fullmatch(r"([A-Za-z]+?)_?([0-9]+|(?<=_)[A-Za-z0-9_]+)?", whole)
        word, below = (found[1], found[2]) if found else (whole, None)
        text = next((own[word] for own in (_LETTERS, _LETTERS_LARGE, _SHORT) if word in own), word)
        letter = tag("mi", _bold(text) if base in self.vectors else text)
        times = len(name) - len(base)
        if times in (1, 2):
            dots = tag("mo", "\u02d9" if times == 1 else "\u00a8")
            letter = tag("mover", letter, dots, accent="true")
        elif times:
            letter = tag("msup", letter, tag("mo", "\u2032" * times))
        low = [tag("mn" if below.isdigit() else "mi", below.replace("_", " "))] if below else []
        if below and self.partial and set(below) <= set(AXES):
            low = [tag("mi", axis) for axis in below]  # u_xx: each direction is a letter
        if component:
            low += [tag("mspace", width="0.17em")] if below and not below.isdigit() else []
            low.append(tag("mi", component))
        return letter, _row(*low) if low else None, along

    def quantity(self, name: str) -> Html:
        """A name as a symbol: ``m1``, ``omega``, ``Delta_v``, ``r.x``."""
        letter, below, along = self._parts(name)
        out = letter if below is None else tag("msub", letter, below)
        if not along:
            return out
        return tag("mrow", tag("msub", _PARTIAL, tag("mi", along)), out)

    def _change(self, inner: Node, over: Html, times: int = 1) -> Html:
        """How something changes: a fraction, and what is not a single name behind it."""
        round_ = self.partial or over != tag("mi", "t")
        d = _PARTIAL if round_ else tag("mi", "d")
        power = tag("mn", str(times)) if times > 1 else None
        above = tag("msup", d, power) if power else d
        below = tag("mrow", d, tag("msup", over, power) if power else over)
        if inner.kind == "name" and round_ and times == 1:  # small enough to stand in a fraction
            return tag("mrow", tag("msub", _PARTIAL, over), self.quantity(inner.text))
        return tag("mrow", tag("mfrac", above, below), _fence(self._set(inner)))

    def _operator(self, node: Node, level: int, followed: bool) -> Html:
        """The operators on vectors and fields as they are written in books."""
        text, parts = node.text, node.parts
        if text == "norm":
            return tag("mrow", tag("mo", "|"), self._set(parts[0]), tag("mo", "|"))
        if text == "vec":
            each = [self._set(part) for part in parts]
            inner = [piece for one in each for piece in (tag("mo", ","), one)][1:]
            return _fence(tag("mrow", *inner))
        own = [self._set(part, 3) for part in parts]
        if text in ("dot", "cross"):
            out = tag("mrow", own[0], tag("mo", "\u22c5" if text == "dot" else "\u00d7"), own[1])
        elif text == "along":
            out = tag("mrow", _fence(tag("mrow", own[0], tag("mo", "\u22c5"), _NABLA)), own[1])
        elif text in ("div", "curl"):
            out = tag("mrow", _NABLA, tag("mo", "\u22c5" if text == "div" else "\u00d7"), own[0])
        elif text == "lap":
            out = tag("mrow", tag("msup", _NABLA, tag("mn", "2")), own[0])
        else:
            out = tag("mrow", _NABLA, own[0])
        return _fence(out) if followed or (level == 3 and text != "grad") else out

    def _power(self, node: Node) -> Html:
        inner, power = node.parts[0], tag("mn", str(node.power))
        if inner.kind == "name":
            letter, low, along = self._parts(inner.text)
            if along:
                return tag("msup", _fence(self.quantity(inner.text)), power)
            if low is not None:
                return tag("msubsup", letter, low, power)
        return tag("msup", self._set(inner, 3), power)

    def _set(self, node: Node, level: int = 0, followed: bool = False) -> Html:
        """The markup of a part.

        ``level``: 1 inside a sum, 2 inside a product, 3 under a power. ``followed`` says that
        something else of a product stands behind it, which must not look as if it belonged to it.
        """
        kind, parts = node.kind, node.parts
        if kind == "number":
            return _number(node.text)
        if kind == "name":
            return self.quantity(node.text)
        if kind == "operator":
            return self._operator(node, level, followed)
        if kind == "over":
            out = tag("mfrac", self._set(parts[0]), self._set(parts[1]))
            return _fence(out) if level == 3 else out
        if kind == "power":
            return self._power(node)
        if kind == "change":
            return self._change(parts[0], tag("mi", node.text))
        if kind == "rate":
            if parts[0].kind == "name":
                return self.quantity(parts[0].text + "'" * node.power)
            return self._change(parts[0], tag("mi", "t"), node.power)
        if kind == "call":
            if node.text == "sqrt":
                return tag("msqrt", self._set(parts[0]))
            inner = self._set(parts[0])
            plain = parts[0].kind == "name"
            gap = tag("mspace", width="0.17em") if plain else None
            name = tag("mi", node.text)
            return tag("mrow", name, _APPLY, gap, inner if plain else _fence(inner))
        if kind == "times":
            left = self._set(parts[0], 2, followed=True)
            right = self._set(parts[1], 2, followed=followed)
            out = tag("mrow", left, _TIMES, *_gap(node), right)
            return _fence(out) if level == 3 else out
        if kind == "negate":
            out = tag("mrow", tag("mo", "\u2212"), self._set(parts[0], 2))
        else:
            sign = tag("mo", "+" if kind == "add" else "\u2212")
            last = self._set(parts[1], 1 if kind == "subtract" else 0)
            if kind == "subtract" and parts[1].kind in ("add", "subtract"):
                last = _fence(self._set(parts[1]))
            out = tag("mrow", self._set(parts[0], 0), sign, last)
        return _fence(out) if level >= 2 else out

    def formula(
        self, own: Formula, *, alone: bool = False, near: bool = False, most: int = 0
    ) -> Html:
        """A formula with its relation; ``alone`` on a line it has room for large fractions.

        ``near`` is for an equation that only says what is dropped. One with more characters than
        ``most`` is written in lines.
        """
        left, right = own.sides
        sign = tag("mo", "\u2248" if near else _SIGNS.get(own.relation, own.relation))
        if not most or len(own.text) <= most:
            return _math(tag("mrow", self._set(left), sign, self._set(right)), own.text, alone)
        first, (after, *more) = self._lines(left, most), self._lines(right, most)
        if len(written(left)) <= most // 5:  # a name does not need a line of its own
            return _table([[*first[0], sign, *after], *more], own.text)
        return _table([*first, [sign, *after], *more], own.text)

    def _lines(self, node: Node, most: int) -> list[list[Html]]:
        """A sum in lines of about two thirds of so many characters."""
        terms: list[tuple[str, Node]] = []
        while node.kind in ("add", "subtract"):
            terms.append(("+" if node.kind == "add" else "\u2212", node.parts[1]))
            node = node.parts[0]
        lines, room = [[self._set(node)]], most * 2 // 3 - len(written(node))
        for sign, term in reversed(terms):
            size = len(written(term)) + 3
            if size > room:
                lines.append([])
                room = most * 2 // 3
            room -= size
            inner = self._set(term, 1)
            if sign != "+" and term.kind in ("add", "subtract"):
                inner = _fence(inner)
            lines[-1] += [tag("mo", sign, form="infix"), inner]
        return lines

    def quantity_alone(self, name: str) -> Html:
        """A single symbol in a sentence."""
        return _math(self.quantity(name), name, False)

    def equal(self, name: str, text: str) -> Html:
        """``name = value`` for a value that is written out."""
        words = f"{name} = {text}"
        # a root comes with its size in words
        own = tag("mtext", text) if "about" in text else self._set(parse_expression(text))
        return _math(tag("mrow", self.quantity(name), tag("mo", "="), own), words, False)

    def expression(self, text: str, *, alone: bool = False) -> Html:
        """An expression from its text."""
        return _math(_row(self._set(parse_expression(text))), text, alone)

    def vanishing(self, text: str, most: int) -> Html:
        """``text = 0``; a sum with more than ``most`` characters gets a line for each term."""
        whole, end = parse_expression(text), (tag("mo", "="), tag("mn", "0"))
        lines: list[tuple[Html, ...]] = []
        while len(text) > most and whole.kind in ("add", "subtract"):
            sign = tag("mo", "+" if whole.kind == "add" else "\u2212", form="infix")
            whole, last = whole.parts
            lines.append((sign, self._set(last, 1)))
        lines = [(self._set(whole),), *reversed(lines)]
        lines[-1] += end
        if len(lines) == 1:
            return _math(tag("mrow", *lines[0]), f"{text} = 0", True)
        return _table(lines, f"{text} = 0")


#: For formulas without vectors.
_PLAIN: Final = Setter()
quantity = _PLAIN.quantity
quantity_alone = _PLAIN.quantity_alone
formula = _PLAIN.formula
equal = _PLAIN.equal
expression = _PLAIN.expression
vanishing = _PLAIN.vanishing
