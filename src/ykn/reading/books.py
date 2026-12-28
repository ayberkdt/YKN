"""Formulas as people write them, in LaTeX and in plain text, read into trees (ADR-0055).

The language of :mod:`ykn.theory.notation` is strict, because a proof rests on it. What stands in a
docstring or a paper is not: ``2 pi sqrt(r^3 / mu)`` leaves out the signs of multiplication,
``Re`` is one name and ``mgh`` are three, and ``a/2b`` means one thing to one reader and another
thing to the next. This module reads all of that. Where a text can be read in more than one way,
:func:`readings` gives each of them, the usual one first, and whoever compares a formula with code
says which of them it was.

Two things decide how letters are taken apart, and neither is a guess: the names that the code has
(``known``), and what LaTeX does with a subscript. A text is never evaluated.
"""

from __future__ import annotations

import keyword
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Final

from ykn.theory.notation import Node, written

__all__ = [
    "ASKED",
    "FUNCTIONS",
    "INDICES",
    "Applied",
    "Formula",
    "NotRead",
    "applied_in",
    "in_plain",
    "readings",
]

#: Behind the name of a function that nobody here knows, and that the code calls.
ASKED: Final = "()"
MAX_LENGTH: Final = 4000
#: How many readings of one text are tried.
MAX_READINGS: Final = 32
MAX_DEPTH: Final = 60

_GREEK: Final = (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma "
    "tau upsilon phi chi psi omega"
).split()
_LETTERS: Final = "αβγδεζηθικλμνξοπρστυφχψω"
_CAPITALS: Final = "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
#: Greek letters by themselves, with the names that LaTeX and most programs have for them.
GREEK_LETTERS: Final = {
    **dict(zip(_LETTERS, _GREEK, strict=True)),
    **{letter: name.capitalize() for letter, name in zip(_CAPITALS, _GREEK, strict=True)},
    "ς": "sigma",
    "ϵ": "epsilon",
    "ϕ": "phi",
    "ϑ": "theta",
    "ϱ": "rho",
    "µ": "mu",
    "∆": "Delta",
}
#: What a function is called in a book, and what it is called here.
FUNCTIONS: Final = {
    **{n: n for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh", "exp", "sqrt", "abs")},
    **{n: n for n in ("asin", "acos", "atan", "asinh", "acosh", "atanh", "log2", "log10")},
    **{n: n for n in ("log1p", "expm1", "erf", "erfc", "max", "min", "atan2", "hypot")},
    **{n: n for n in ("cot", "sec", "csc", "coth", "cbrt", "lgamma", "sign")},
    "arcsin": "asin",
    "arccos": "acos",
    "arctan": "atan",
    "arctan2": "atan2",
    "arcsinh": "asinh",
    "arccosh": "acosh",
    "arctanh": "atanh",
    "arsinh": "asinh",
    "arcosh": "acosh",
    "artanh": "atanh",
    "ln": "log",
    "lg": "log10",
    "log": "log",
    "tg": "tan",
    "gammaln": "lgamma",
    "gamma": "gamma",
    "Gamma": "gamma",
    "Phi": "Phi",
    "phi": "phi",
    "sgn": "sign",
}
#: Functions of the list above that are a quantity as often as not: only with a bracket behind.
_ONLY_WITH_BRACKETS: Final = frozenset(
    {"gamma", "Gamma", "Phi", "phi", "sign", "max", "min", "sgn"}
)
#: Those of them that LaTeX has a letter for, or that are written there as words.
_BY_LETTERS: Final = frozenset({"Gamma", "Phi", "max", "min", "sign", "sgn"})
_INVERSE: Final = {
    **{n: f"a{n}" for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh")},
}
_SMALL: Final = frozenset(
    "displaystyle textstyle scriptstyle limits nolimits nonumber notag big Big bigg Bigg bigl bigr "
    "Bigl Bigr biggl biggr Biggl Biggr quad qquad mathstrut hfill hfil thinspace medspace enspace "
    "negthinspace strut rm it bf allowbreak middle".split()
)
_WITH_ARGUMENT: Final = frozenset({"hspace", "vspace", "label", "tag", "mspace", "phantom"})
_AS_TEXT: Final = frozenset(
    {"text", "textrm", "textit", "textbf", "mbox", "mathrm", "operatorname"}
)
_FONTS: Final = frozenset({"mathbf", "boldsymbol", "mathit", "mathcal", "mathsf", "bm", "mathbb"})
_ACCENTS: Final = {
    "bar": "bar",
    "overline": "bar",
    "hat": "hat",
    "widehat": "hat",
    "tilde": "tilde",
    "widetilde": "tilde",
    "dot": "dot",
    "ddot": "ddot",
    "vec": "vec",
    "underline": "",
}
_SIGNS: Final = {
    **dict.fromkeys(("ast", "star"), "*"),
    **dict.fromkeys(("cdot", "cdotp"), "·"),
    "times": "×",
    "div": "/",
    **dict.fromkeys(("le", "leq", "leqslant"), "<="),
    **dict.fromkeys(("ge", "geq", "geqslant"), ">="),
    **dict.fromkeys(("ne", "neq"), "!="),
    "lt": "<",
    "gt": ">",
    "equiv": "=",
    **dict.fromkeys(("approx", "sim", "simeq", "cong", "propto"), "~"),
    "pm": "±",
    "mp": "∓",
    **dict.fromkeys(("lvert", "rvert", "vert", "mid"), "|"),
    **dict.fromkeys(("lVert", "rVert", "Vert"), "‖"),
    "lbrace": "(",
    "rbrace": ")",
    "lbrack": "[",
    "rbrack": "]",
}
#: What is not read as a part of a formula. On the left side it is a name of what is on the right.
_NOT_READ: Final = {
    **dict.fromkeys(("int", "iint", "iiint", "oint"), "an integral"),
    **dict.fromkeys(("partial", "nabla"), "a derivative"),
    **dict.fromkeys(("lim", "limsup", "liminf"), "a limit"),
    **dict.fromkeys(("ldots", "dots", "cdots", "vdots"), "three dots"),
    "infty": "infinity",
    "det": "a determinant",
    **dict.fromkeys(("argmin", "argmax", "arg"), "the place of an extreme value"),
    **dict.fromkeys(("in", "forall", "exists", "cup", "cap", "subset"), "a set"),
    **dict.fromkeys(("to", "rightarrow", "leftarrow", "Rightarrow", "mapsto"), "an arrow"),
    **dict.fromkeys(("langle", "rangle"), "angle brackets"),
    **dict.fromkeys(("lfloor", "rfloor", "lceil", "rceil"), "a number that is rounded"),
}
#: Operations on matrices, sets and random quantities.
_WORDS_NOT_READ: Final = frozenset(
    "det tr trace diag rank kron vec argmin argmax sup inf lim floor ceil round mod Cov Var E P "
    "cov var".split()
)
#: Of these the ones that are an energy or a pressure where no bracket stands behind them.
_ONLY_OF_SOMETHING: Final = frozenset({"E", "P"})
#: Signs that Unicode puts above the letter before them.
_ABOVE: Final = {
    "\u0304": "bar",
    "\u0305": "bar",
    "\u0302": "hat",
    "\u0303": "tilde",
    "\u0307": "dot",
}
#: Words between a formula and the case it is for.
_CASE: Final = frozenset(
    "for if when while where with as is and in valid only provided otherwise else at from".split()
)
#: Words behind a formula in a sentence that say for which inputs it is meant.
_WHEN: Final = frozenset(
    "for if when while unless until once only valid provided otherwise else assuming during at or "
    "except below above less greater larger smaller exceeds under beyond small large low high "
    "laminar turbulent limit steady transient regime case cases becomes tends approaches goes "
    "approximately about "
    # and those that go on with the formula: "x = 3 y times 2"
    "times plus minus over divided multiplied squared cubed per".split()
)
#: Words that no name of a program can be. ``lambda`` is a letter in a formula.
_PYTHON: Final = frozenset(keyword.kwlist) - {"lambda"}
#: A unit behind a number, with the letter for a power of ten before it.
_UNIT: Final = re.compile(
    r"(?:da|[fpnuµμmcdhkMGT])?"
    r"(?:m|g|s|A|K|mol|cd|N|Pa|J|W|V|C|F|H|S|T|Hz|Wb|rad|sr|eV|bar|cal|l|L|Ω|Ohm|ohm)"
    r"|min|h|hr|day|yr|deg|arcsec|atm|psi|ft|lb|lbf|gal|mi|au|AU|pc|kpc|Mpc|ly|kmol"
)
#: A Greek letter and what is written right behind it. A delta before a letter is its change.
_GREEK_FIRST: Final = re.compile(
    "((?!delta)(?:" + "|".join(_GREEK) + "))([A-Za-z]{1,3})", re.IGNORECASE
)
#: Small letters and digits below a name: ``N₀``.
_LOWERED: Final = str.maketrans("₀₁₂₃₄₅₆₇₈₉ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ", "0123456789aehijklmnoprstuvx")
_BELOW: Final = re.compile("[" + "".join(map(chr, _LOWERED)) + "]+")
#: The same in a plain text: ``dT/dt``, unless the code has a ``dT`` and a ``dt``.
_RATE: Final = re.compile(r"(d[A-Za-z]\w*)\s*/\s*(d[A-Za-z]\w*)")
#: A short name with something below it or a number behind it, as no word has: ``C_d``, ``T1``.
_LIKE_A_NAME: Final = re.compile(r"[A-Za-z]{1,3}(?:_\w+|\d+)")
#: Commands before which some put two backslashes, although the text is raw.
_TWICE: Final = re.compile(
    r"\\\\(?=(?:frac|sqrt|hat|bar|dot|ddot|vec|tilde|cdot|left|right|sum|sigma|Delta)(?![A-Za-z]))"
)
#: ``\frac{\partial^2 P}{\partial T^2}``, which programs call ``d2P_dT2``.
_DERIVATIVE: Final = re.compile(
    r"\\d?frac\s*\{\s*(?:\\partial|d)\s*(?:\^\{?(?P<order>\d)\}?)?\s*(?P<above>[^{}]*?)\s*\}"
    r"\s*\{\s*(?:\\partial\s*|d\s*)(?P<below>\\?[A-Za-z]+)\s*(?:\^\{?\d\}?)?\s*\}"
)
_WORD: Final = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:\\_[A-Za-z0-9]+)+")
_BLANK: Final = re.compile(r"(?:\s|~|\\[,;:!\s>]|\\quad(?![A-Za-z])|\\qquad(?![A-Za-z]))+")
#: What stands between two equations in one line, or between one and its case: a wide blank, or
#: the slashes of a new line that lean to the wrong side.
_WIDE: Final = re.compile(
    r"(?:(?:\\q?quad(?![A-Za-z])|\\hspace\*?\s*\{[^{}]*\}|\\hfill(?![A-Za-z]))\s*)+|//\s*"
)
#: A name and what it is, and ``x = 0``, which says when something else holds.
_ANOTHER: Final = re.compile(r"\\?[A-Za-z]+(?:_(?:\w|\{[^{}]*\}))?(?:\([^()=]*\))?\s*=(?!=)")
_A_VALUE: Final = re.compile(r"[^=]*=\s*[-+]?[\d.]+\s*(?:$|[,;&)\\])")
_OPEN_ENDS: Final = ("+", "-", "*", "/", "=", "<", ">", ",", ";", ".", ":", r"\\", r"\cdot", "&")
#: Signs behind a wide blank for which it is no more than a blank.
_JOINS: Final = re.compile(r"$|[-+*/=<>^_,;.(\[]|\\(?:cdot|times|[lg]eq?|approx)(?![A-Za-z])")
#: In brackets, the number of an equation or what it holds for: ``(1)``, ``(x > 0)``.
_SAID: Final = re.compile(
    r"\(\s*(?:[\d.]+|[^()]*(?:[<>=]|\\[lg]eq?(?![A-Za-z])|\\text)[^()]*)\s*\)"
)
_TEX: Final = re.compile(
    r"(?P<line>\\\\(?:\s*\[[^\]\\]*\])?)"
    r"|(?P<command>\\[A-Za-z]+)\*?"
    r"|(?P<escaped>\\[{}|_%$#&])"
    r"|(?P<number>\d+(?:\.\d*)?|\.\d+)"
    r"|(?P<letters>[A-Za-z]+)"
    r"|(?P<greek>[" + "".join(GREEK_LETTERS) + r"])"
    r"|(?P<sign>\*\*|<=|>=|!=|[-+*/=<>()\[\]{}^_,;:|!'.]|[−–·×÷≤≥≠≈±∓√‖])"
)
_PLAIN: Final = re.compile(
    r"(?P<number>\d{1,3}(?:_\d{3})+(?![\d_])"  # 10_000
    r"|(?:\d+(?:\.(?!\.)\d*)?|\.\d+)(?:[eE][+-]?\d+(?![A-Za-z]))?)"
    r"|(?P<dots>\.\.\.|…)"
    r"|(?P<letters>(?:[A-Za-z]|[" + "".join(GREEK_LETTERS) + r"])"
    r"(?:[^\W⁰¹²³⁴⁵⁶⁷⁸⁹]|[" + "".join(GREEK_LETTERS) + r"])*(?:\.[A-Za-z_]\w*)*)"
    r"|(?P<sign>\*\*|<=|>=|!=|==|:=|~=|\|\||\.\.|\+-|\+/-"
    r"|[-+*/=<>()\[\]{}^_,;:|!'.~°]|[−–·×÷≤≥≠≈±∓√‖²³¹⁰⁴⁵⁶⁷⁸⁹⁻½¼¾∑∏])"
)
_SAME_SIGN: Final = {
    "−": "-",
    "–": "-",
    "÷": "/",
    "≤": "<=",
    "≥": ">=",
    "≠": "!=",
    "==": "=",
    ":=": "=",
    "≈": "~",
    "~=": "~",
    "||": "‖",
    "+-": "±",
    "+/-": "±",
}
_RAISED: Final = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-", strict=True))
_PARTS: Final = {"½": (1, 2), "¼": (1, 4), "¾": (3, 4)}
_RELATIONS: Final = ("=", "!=", "<", "<=", ">", ">=")
_NOT: Final = {"=": "!=", "!=": "=", "<": ">=", ">=": "<", ">": "<=", "<=": ">"}
#: Letters that count the numbers of a list.
INDICES: Final = frozenset("ijklmnpqrstv")
_ONE: Final = Node("number", text="1")


class NotRead(ValueError):
    """The text is no formula, or has something in it that is not read here."""


@dataclass(frozen=True, slots=True)
class Formula:
    """An equation as it was written, in one of the ways to read it.

    ``left`` is ``None`` where nobody can say what stands there: ``E[X]`` or ``Var(X)`` name what
    the right side is, and so does ``name`` in every case.
    """

    left: Node | None
    right: Node
    #: What stands on the left, as a text, and the whole equation.
    name: str
    text: str = ""
    #: The two sides, where the whole one has more of them: ``a = b`` or ``b = c`` of ``a = b = c``.
    part: str = ""
    #: For which inputs it is said: comparisons, each with a relation in the middle.
    case: tuple[tuple[Node, str, Node], ...] = ()
    #: Whether words about the case were there that are no comparison.
    unclear: bool = False
    #: Whether the usual reading was taken everywhere.
    usual: bool = True
    #: The equations that define the functions in it, as they were written.
    uses: frozenset[str] = frozenset()
    #: Whether its left side is one in the middle: ``b = c`` of ``a = b = c``.
    middle: bool = False


@dataclass(frozen=True, slots=True)
class _Token:
    kind: str
    text: str
    #: Whether something blank stands before it.
    apart: bool = False
    #: Where it begins in the text.
    start: int = 0


@dataclass(frozen=True, slots=True)
class Applied:
    """A function that a text defines itself, ``F(x, y) = x + 2 y``, in every way to read it."""

    arguments: tuple[str, ...]
    values: tuple[Node, ...]
    #: The whole equation, as it was written.
    text: str = ""


def applied_in(
    own: Sequence[Formula], *, latex: bool, known: Callable[[str], bool]
) -> tuple[str, Applied] | None:
    """The function that an equation defines, by its name; ``None`` for any other equation."""
    text = own[0].name
    if "(" not in text or any(formula.case or formula.unclear for formula in own):
        return None
    try:
        tokens = _of_latex(text) if latex else _of_text(text)
        reader = _Reader(text, tokens, known, latex, False, (), on_left=True)
        name = reader.one_name()
        reader.wants("(")
        arguments = [reader.one_name()]
        while reader.sign(","):
            arguments.append(reader.one_name())
        reader.wants(")")
    except NotRead:
        return None
    if reader.next().kind != "end" or len({*arguments}) < len(arguments) or name in FUNCTIONS:
        return None
    return name, Applied(tuple(arguments), tuple(formula.right for formula in own), own[0].text)


def _put_in(node: Node, by: Mapping[str, Node]) -> Node:
    """A formula with others in the place of some of its names."""
    if node.kind == "name":
        return by.get(node.text, node)
    return Node(node.kind, tuple(_put_in(p, by) for p in node.parts), node.text, node.power)


def readings(
    text: str,
    *,
    latex: bool,
    known: Callable[[str], bool] = lambda name: False,
    prose: bool = False,
    applied: Mapping[str, Applied] | None = None,
    calls: Callable[[str], bool] = lambda name: False,
) -> list[tuple[Formula, ...]]:
    """The equations in a text, each in every way in which it can be read, the usual one first.

    ``known`` says whether a name means something in the code; ``Re`` is taken apart into ``R``
    and ``e`` only if both do and ``Re`` does not. In ``prose`` a formula ends where words begin.
    ``applied`` has the functions that other equations define: their values are put in where they
    are used. ``calls`` says whether a name is a function that the code calls: ``J_1(a*r)`` is one
    then, and not ``J_1`` times what is in the bracket. :class:`NotRead` says why there is none.
    """
    if len(text) > MAX_LENGTH:
        raise NotRead(f"a formula has at most {MAX_LENGTH} characters")
    text = _marks(text)
    if latex:
        text = _TWICE.sub(r"\\", text)
    tokens = _of_latex(_on_lines(text)) if latex else _of_text(text)
    plans: list[tuple[int, ...]] = [()]
    out: list[list[Formula]] = []
    refused: NotRead | None = None
    for _ in range(MAX_READINGS):
        if not plans:
            break
        plan = plans.pop(0)
        reader = _Reader(
            text, tokens, known, latex, prose, plan, applied=applied or {}, calls=calls
        )
        try:
            found = reader.formulas()
        except NotRead as error:
            refused, found = refused or error, []
        except RecursionError:
            raise NotRead("it is nested too deeply") from None
        for k in range(len(plan), len(reader.taken)):
            plans += [(*reader.taken[:k], other) for other in range(1, reader.options[k])]
        out = out or [[] for _ in found]
        if len(found) == len(out):
            for own, formula in zip(out, found, strict=True):
                if formula not in own:
                    own.append(formula)
    if not out:
        raise refused or NotRead("there is no equation in it")
    return [tuple(replace(f, usual=k == 0) for k, f in enumerate(own)) for own in out]


# --- the text as tokens --------------------------------------------------------------------------


def _in_letters(text: str) -> str:
    """A name with the Greek letters in it as words, and what stands below it: ``dOmega_0``."""
    for letter, name in GREEK_LETTERS.items():
        text = text.replace(letter, name)
    return _BELOW.sub(lambda own: "_" + own[0].translate(_LOWERED), text)


def _a_name(text: str) -> bool:
    """Whether a name is no word of a sentence: ``v``, ``rho``, ``C_d``. ``a`` can be one."""
    short = len(text) == 1 and text not in "aAI"
    return short or text.lower() in _GREEK or _LIKE_A_NAME.fullmatch(text) is not None


def _bare(text: str) -> str:
    """A part of a text without the commas and the blanks around it."""
    return re.sub(r"^(?:\\[,;:!]|[\s,;.&])+|(?:\\[,;:!]|[\s,;.&])+$", "", text)


def _group(text: str, place: int) -> tuple[str, int]:
    """What stands in the braces that open at ``place``, or the one thing that is there."""
    while place < len(text) and text[place].isspace():
        place += 1
    if place >= len(text):
        raise NotRead("something is missing at its end")
    if text[place] != "{":
        found = re.compile(r"\\[A-Za-z]+|.", re.DOTALL).match(text, place)
        assert found is not None
        return found[0], found.end()
    depth = 0
    for k in range(place, len(text)):
        if text[k] == "\\":
            continue
        depth += {"{": 1, "}": -1}.get(text[k], 0) * (text[k - 1] != "\\" or k == 0)
        if depth == 0:
            return text[place + 1 : k], k + 1
    raise NotRead("a brace is not closed")


def _marks(text: str) -> str:
    """``x̄`` as ``x_bar``: the signs that Unicode puts above a letter, as words behind it."""
    apart = unicodedata.normalize("NFD", text)
    if apart == text and not any(mark in text for mark in _ABOVE):
        return text
    said = re.sub(r"(\w)([" + "".join(_ABOVE) + "])", lambda m: f"{m[1]}_{_ABOVE[m[2]]}", apart)
    return unicodedata.normalize("NFC", said)


def _on_lines(text: str) -> str:
    """Two equations beside each other as two lines: ``R = V^2/P \\quad X = V^2/Q``.

    And with a comma what says for which inputs one is: ``y = x \\quad x > 0``.
    """

    def apart(found: re.Match[str]) -> str:
        before, size = text[: found.start()].rstrip(), len(found[0])  # all places stay
        inside = before.count("{") > before.count("}") or before.count("(") > before.count(")")
        if inside or "=" not in before or before.count(r"\begin") > before.count(r"\end"):
            return found[0]
        if _ANOTHER.match(text, found.end()) and not _A_VALUE.match(text, found.end()):
            return r"\\ ".ljust(size)
        beside = _JOINS.match(text, found.end()) and not _SAID.match(text, found.end())
        if found[0].startswith("/") or beside or before.endswith(_OPEN_ENDS):
            return found[0]
        return ",".ljust(size)

    return _WIDE.sub(apart, text)


def _of_latex(text: str) -> list[_Token]:
    out: list[_Token] = []
    place, apart = 0, False
    while place < len(text):
        if text[place] == "&":  # behind it stands the case, and elsewhere it only lines things up
            if [token.text for token in out if token.kind == "cases"][-1:] == ["begin"]:
                out.append(_Token("words", "for", apart, place))
            place, apart = place + 1, True
            continue
        if blank := _BLANK.match(text, place):
            place, apart = blank.end(), True
            continue
        if word := _WORD.match(text, place):  # max\_val is one name
            out.append(_Token("name", word[0].replace("\\", ""), apart, place))
            place, apart = word.end(), False
            continue
        found = _TEX.match(text, place)
        if found is None:
            raise NotRead(f"{text[place]!r} is not read")
        start, place, kind, own = place, found.end(), str(found.lastgroup), found[0]
        if kind == "command":
            name = own.lstrip("\\").rstrip("*")
            before = len(out)
            place = _command(name, text, place, out, apart)
            out[before:] = [replace(token, start=start) for token in out[before:]]
        elif kind == "escaped":
            own = own[1:]
            if own not in "{}|_":
                raise NotRead(f"{own!r} is not read")
            sign = {"{": "(", "}": ")", "|": "‖"}.get(own, own)
            out.append(_Token("sign", sign, apart, start))
        elif kind == "line":
            out.append(_Token("break", own, apart, start))
        elif kind == "greek":
            out.append(_Token("name", GREEK_LETTERS[own], apart, start))
        else:
            out.append(_Token(kind, _SAME_SIGN.get(own, own), apart, start))
        apart = False
    return out


def _command(name: str, text: str, place: int, out: list[_Token], apart: bool) -> int:
    """Add what a command stands for; the place behind it."""

    def add(kind: str, what: str) -> int:
        out.append(_Token(kind, what, apart))
        return place

    if name in _SMALL:
        return place
    if name in ("left", "right"):
        rest = re.compile(r"\s*\.").match(text, place)
        return rest.end() if rest else place
    if name in _WITH_ARGUMENT:
        return _group(text, place)[1]
    if name in ("begin", "end"):
        inside, place = _group(text, place)
        if inside in ("cases", "dcases", "rcases"):
            return add("cases", name)
        if inside.rstrip("*") not in (
            "aligned",
            "align",
            "split",
            "gather",
            "equation",
            "gathered",
        ):
            raise NotRead(f"{inside} is not read" if "matrix" not in inside else "a matrix")
        return place
    if name in _AS_TEXT:
        inside, place = _group(text, place)
        inside = re.sub(r"\\[,;:! ]|~|\\_", lambda m: "_" if m[0] == "\\_" else " ", inside)
        words = inside.split()
        if len(words) == 1 and words[0] in FUNCTIONS and words[0] not in _ONLY_WITH_BRACKETS:
            return add("function", words[0])
        if len(words) == 1 and re.fullmatch(r"\w+", words[0]) and words[0] not in _CASE:
            return add("name", words[0])
        return add("words", " ".join(words)) if words else place
    if name in _FONTS:
        inside, place = _group(text, place)
        plain = inside.strip().lstrip("\\")
        if not re.fullmatch(r"[A-Za-z]+\d*", plain):
            raise NotRead(f"\\{name} of more than a name")
        bold = name in ("mathbf", "boldsymbol", "bm")
        return add("name", (_greek(plain) or plain) + ("_vec" if bold else ""))
    if name in _ACCENTS:
        run = re.compile(r"\s*([A-Z][a-z]+)").match(text, place)  # \bar Pr is meant for all of Pr
        inside, place = (run[1], run.end()) if run else _group(text, place)
        plain = re.sub(r"\\(?:mathrm|text|mathbf)\s*\{([^{}]*)\}", r"\1", inside.strip())
        named = re.fullmatch(r"\\?([A-Za-z]+)(?:_(?:\{(\w+)\}|(\w)))?", plain)
        if named is None:
            raise NotRead(f"\\{name} of more than a name")
        base, below = _greek(named[1]) or named[1], named[2] or named[3]
        mark = _ACCENTS[name]
        parts = (base, below, mark) if mark == "vec" else (base, mark, below)
        return add("name", "_".join(part for part in parts if part))
    if name in ("frac", "dfrac", "tfrac", "cfrac"):
        return add("frac", name)
    if name == "sqrt":
        return add("root", name)
    if name in ("sum", "prod"):
        return add("sum", {"sum": "sum", "prod": "product"}[name])
    if name in _SIGNS:
        return add("sign", _SIGNS[name])
    if (greek := _greek(name)) is not None:
        return add("name", greek)
    if name in FUNCTIONS:
        return add("function", name)
    if name in ("ell", "hbar"):
        return add("name", {"ell": "l", "hbar": "hbar"}[name])
    if name == "circ":
        return add("sign", "°")
    if name == "infty" and _stands_below(out):
        return add("name", "inf")
    if name in _NOT_READ:
        return add("strange", _NOT_READ[name])
    raise NotRead(f"\\{name} is not read")


def _stands_below(tokens: Sequence[_Token]) -> bool:
    """Whether what comes next is a part of a subscript."""
    depth = 0
    for k in range(len(tokens) - 1, -1, -1):
        text = tokens[k].text
        if text == "_" and depth == 0:
            return True
        if text == "}":
            depth += 1
        elif text == "{":
            if depth == 0:
                return k > 0 and tokens[k - 1].text == "_"
            depth -= 1
        elif depth == 0 and not any(own.text == "{" for own in tokens[:k]):
            return False
    return False


def _greek(name: str) -> str | None:
    plain = name.removeprefix("var")
    return (
        plain if plain.lower() in _GREEK and plain in (plain.lower(), plain.capitalize()) else None
    )


def _of_text(text: str) -> list[_Token]:
    out: list[_Token] = []
    place, apart = 0, False
    while place < len(text):
        if text[place].isspace():
            place, apart = place + 1, True
            continue
        before, start = len(out), place
        place = _sign_of_text(text, place, out, apart)
        out[before:] = [replace(token, start=token.start or start) for token in out[before:]]
        apart = False
    return out


def _sign_of_text(text: str, place: int, out: list[_Token], apart: bool) -> int:
    """Add what stands at ``place``; the place behind it."""
    found = _PLAIN.match(text, place)
    if found is None:
        out.append(_Token("strange", repr(text[place]), apart))
        return place + 1
    place, kind, own = found.end(), str(found.lastgroup), found[0]
    if own in _RAISED:
        digits = own
        while place < len(text) and text[place] in _RAISED:
            digits, place = digits + text[place], place + 1
        out += [_Token("sign", "^"), _Token("sign", "(")]
        for part in re.findall(r"-|\d+", "".join(_RAISED[d] for d in digits)):
            out.append(_Token("sign" if part == "-" else "number", part))
        out.append(_Token("sign", ")"))
    elif own in _PARTS:
        above, below = _PARTS[own]
        out += [_Token("sign", "(", apart), _Token("number", str(above)), _Token("sign", "/")]
        out += [_Token("number", str(below)), _Token("sign", ")")]
    elif own == "√":
        out.append(_Token("function", "sqrt", apart))
    elif own in ("∑", "∏"):
        out.append(_Token("sum", "sum" if own == "∑" else "product", apart))
    elif kind == "letters":
        _word(own, out, apart)
    elif kind == "number" and own.endswith(".") and (place == len(text) or text[place].isspace()):
        # it ends a sentence
        out += [_Token("number", own[:-1], apart), _Token("sign", ".", start=place - 1)]
    elif kind == "number":
        out.append(_Token("number", own.replace("_", ""), apart))
    else:
        out.append(_Token(kind, _SAME_SIGN.get(own, own), apart))
    return place


def _word(own: str, out: list[_Token], apart: bool) -> None:
    """A name of a plain text; ``sum_i`` is a sum and its index."""
    greek = own.startswith("Σ")  # it is a sum more often than a quantity
    own = _in_letters(own)
    head, _, tail = own.partition("_")
    if (head in ("sum", "prod", "product", "Sum") or (greek and head == "Sigma")) and len(tail) < 3:
        word = "product" if head.startswith("prod") else "Sigma" if greek else "sum"
        out.append(_Token("sum", word, apart))
        if own != head:
            out.append(_Token("sign", "_"))
        if tail:
            out.append(_Token("letters", tail))
    elif head == "log" and tail in ("2", "10"):
        out.append(_Token("function", f"log{tail}", apart))
    elif own in FUNCTIONS and own not in _ONLY_WITH_BRACKETS:
        out.append(_Token("function", own, apart))
    elif own.endswith("_"):  # x_(i + 1)
        out += [_Token("letters", own.rstrip("_"), apart), _Token("sign", "_")]
    else:
        out.append(_Token("letters", own, apart))


# --- the tokens as trees -------------------------------------------------------------------------


@dataclass(slots=True)
class _Reader:
    text: str
    tokens: Sequence[_Token]
    known: Callable[[str], bool]
    latex: bool
    prose: bool
    plan: tuple[int, ...]
    at: int = 0
    depth: int = 0
    #: What was chosen at each place that can be read in several ways, and out of how many.
    taken: list[int] = field(default_factory=list)
    options: list[int] = field(default_factory=list)
    #: The indices over which something is summed here.
    bound: list[str] = field(default_factory=list)
    #: How many ``|`` are open.
    bars: int = 0
    on_left: bool = False
    #: Whether 15° is the number 15 (0) or what it is in radians (1), once it was chosen.
    degrees: int | None = None
    #: The functions that other equations define.
    applied: Mapping[str, Applied] = field(default_factory=dict)
    #: Those of them that the equation has which is being read.
    used: set[str] = field(default_factory=set)
    #: Whether a name is a function that the code calls.
    calls: Callable[[str], bool] = lambda name: False

    # --- tokens ---------------------------------------------------------------------------------

    def next(self, ahead: int = 0) -> _Token:
        place = self.at + ahead
        if place < len(self.tokens):
            return self.tokens[place]
        return _Token("end", "", True, len(self.text))

    def sign(self, *signs: str) -> str | None:
        """Take one of ``signs``, if it is there."""
        token = self.next()
        if token.kind == "sign" and token.text in signs:
            self.at += 1
            return token.text
        return None

    def wants(self, sign: str) -> None:
        if not self.sign(sign):
            found = self.next()
            there = repr(found.text) if found.kind != "end" else "its end"
            raise NotRead(f"{sign!r} is missing before {there}")

    def choose(self, options: int) -> int:
        """Which of the ways to read this place is taken; 0 is the usual one."""
        k = len(self.taken)
        choice = self.plan[k] if k < len(self.plan) else 0
        self.taken.append(choice)
        self.options.append(options)
        return choice

    # --- equations ------------------------------------------------------------------------------

    def formulas(self) -> list[Formula]:
        """All equations of the text; what stands between them has to be a comma or a new line."""
        out: list[Formula] = []
        while self.next().kind != "end":
            if self.next().kind == "break" or self.sign(",", ";", "."):
                self.at += self.next().kind == "break"
                continue
            self.used.clear()
            own = self._equation()
            out += [replace(formula, uses=frozenset(self.used)) for formula in own]
            if self.prose:  # the next one between the words is a text of its own
                break
        return out

    def _equation(self) -> list[Formula]:
        begin = self.next().start
        name, left = self._left()
        sides, places = [left], [(begin, self.next().start)]
        refused: NotRead | None = None
        while self.sign("="):
            start = self.next().start
            if self.next().kind == "cases" and len(sides) == 1:
                return self._in_cases(left, name, begin)
            place = self.at, len(self.taken)
            try:
                sides.append(self.sum())
            except NotRead as error:  # W = \int p dV = R T \ln(V_2/V_1) says enough
                refused = refused or error
                if self.prose or not self._to_next_side(*place):
                    raise refused from None
                continue
            places.append((start, self.next().start))
        if len(sides) == 1:
            raise refused or NotRead("there is no equation in it")
        if self.next().kind == "sign" and self.next().text == "~":
            raise NotRead("it is an approximation")
        if self.next().kind == "sign" and self.next().text == "..":
            raise NotRead("it is a range")
        stop = self.next().start if self.prose else None
        value, *others = sides[1:]
        other = self._instead() if not others and value is not None else None
        case, unclear = ((other[0],), False) if other else self._case()
        if (stop is None or other) and self.next().kind != "end":
            stop = self.next().start
        elif other:
            stop = None
        text = self.text[begin:stop].strip().rstrip(",;. ")
        parts = [_bare(self.text[a:b]) for a, b in places]
        rest = _bare(self.text[places[-1][1] : stop])  # for which inputs it is said
        rest = f", {rest}" if rest else ""
        out = []
        for k, side in enumerate(sides[1:], start=1):
            assert side is not None
            part = f"{parts[0]} = {parts[k]}{rest}" if len(sides) > 2 else ""
            out.append(Formula(left, side, name, text, part, case, unclear))
            before = sides[k - 1]
            if k > 1 and before is not None and before.kind not in ("name", "number"):
                # Nu = h*D/k = 0.3*Re says something of h as well
                part = f"{parts[k - 1]} = {parts[k]}{rest}"
                out.append(Formula(before, side, name, text, part, case, unclear, middle=True))
        if other:
            a, relation, b = other[0]
            out.append(Formula(left, other[1], name, text, "", ((a, _NOT[relation], b),)))
        return out

    def _to_next_side(self, start: int, taken: int) -> bool:
        """Pass over a side that is not read, up to the equals sign behind it, if there is one."""
        del self.taken[taken:], self.options[taken:]
        depth, self.at = 0, start
        while (token := self.next()).kind not in ("end", "break", "cases"):
            if token.kind == "sign":
                depth += (token.text in "([{") - (token.text in ")]}")
                if depth == 0 and token.text in ("=", ",", ";"):
                    self.depth = 0
                    return token.text == "="
            self.at += 1
        return False

    def _instead(self) -> tuple[tuple[Node, str, Node], Node] | None:
        """The comparison and the other value of ``a if x > 0 else b``."""
        start, before = self.at, len(self.taken)
        try:
            if not self._word("if"):
                raise NotRead("no condition")
            left, relation = self.sum(), self.sign(*_RELATIONS)
            if relation is None:
                raise NotRead("no comparison")
            right = self.sum()
            if not self._word("else", "otherwise"):
                raise NotRead("no other value")
            return (left, relation, right), self.sum()
        except NotRead:
            self.at = start
            del self.taken[before:], self.options[before:]
            return None

    def _word(self, *words: str) -> bool:
        token = self.next()
        found = token.kind in ("words", "letters", "name") and token.text.lower() in words
        self.at += found
        return found

    def _in_cases(self, left: Node | None, name: str, begin: int) -> list[Formula]:
        """The rows of a brace, each of them for its case and the last one for what is left."""
        self.at += 1
        rows: list[tuple[Node, tuple[tuple[Node, str, Node], ...], bool]] = []
        while self.next().kind not in ("cases", "end"):
            if self.next().kind == "break" or self.sign(",", ";", "."):
                self.at += self.next().kind == "break"
                continue
            value = self.sum()
            said, unclear = self._case()
            if not said and not unclear and rows:  # otherwise
                before = [case for _, case, _ in rows]
                unclear = any(len(case) != 1 for case in before) or any(own[2] for own in rows)
                if not unclear:
                    said = tuple((a, _NOT[relation], b) for ((a, relation, b),) in before)
            rows.append((value, said, unclear))
        self.at += 1
        text = self.text[begin : self.next().start].strip().rstrip(",;. ")
        return [
            Formula(left, value, name, text, "", case, unclear) for value, case, unclear in rows
        ]

    def _left(self) -> tuple[str, Node | None]:
        """The left side: as a formula, or only as a text up to the equals sign."""
        start, depth, stop = self.at, 0, self.at
        while (token := self.next(stop - self.at)).kind != "end":
            if token.kind == "sign":
                depth += (token.text in "([{") - (token.text in ")]}")
                if token.text == "=" and depth <= 0:
                    break
                if token.text == "~" and depth <= 0:
                    raise NotRead("it is an approximation")
            if token.kind in ("break", "words") or (token.text in (",", ";") and depth <= 0):
                raise NotRead("there is no equation in it")
            stop += 1
        else:
            raise NotRead("there is no equation in it")
        if stop == start:
            raise NotRead("nothing stands on its left")
        last, before_it = self.tokens[stop - 1], self.tokens[max(stop - 2, 0)].text
        if last.kind == "sign" and last.text in ("+", "-", "*", "/") and before_it != "^":
            raise NotRead("it changes a value")  # C += 0.11, and T^* = 3 is not
        text = self.text[self.tokens[start].start : self.tokens[stop].start].strip()
        if found := _DERIVATIVE.fullmatch(text):
            self.at = stop
            order = found["order"] or ""
            above, below = (re.sub(r"\W", "", found[k]) for k in ("above", "below"))
            return f"d{order}{above}_d{below}{order}", None
        rate = None if self.latex else _RATE.fullmatch(_in_letters(text))
        if rate is not None and not (self.known(rate[1]) and self.known(rate[2])):
            self.at = stop
            return f"{rate[1]}_{rate[2]}", None
        if any(self._of_something(k, stop) for k in range(start, stop)):
            # q(d) names what is on the right, and so does H(T) - H_0
            own = self._known_before(start)
            self.at = stop
            return text, own
        before, self.on_left = len(self.taken), True
        try:
            left = self.sum()
            if self.at == stop:
                return text, left
        except NotRead:
            pass
        finally:
            self.on_left = False
        del self.taken[before:], self.options[before:]
        self.at = stop
        return text, None

    def _of_something(self, start: int, stop: int) -> bool:
        """Whether a name stands there, and then in brackets nothing but names: ``H(T, P)``."""
        first = self.tokens[start]
        if first.kind not in ("letters", "name"):
            return False
        k = start + 1
        while k < stop and self.tokens[k].text not in ("(", "["):
            if self.tokens[k].kind == "sign" and self.tokens[k].text not in ("_", "{", "}", "^"):
                return False
            k += 1
        if self.tokens[k - 1].text in ("^", "**"):  # v^(2), which is what v² is
            return False
        inside = []
        while k + 1 < stop and self.tokens[k + 1].text not in (")", "]"):
            k += 1
            inside.append(self.tokens[k])
        if not inside or k + 1 >= stop:
            return False
        whole = k + 1 == stop - 1  # q(d + 1) alone on the left can be nothing else
        names = all(t.kind in ("letters", "name") or t.text in ("_", ",", "{", "}") for t in inside)
        return names or (whole and start == 0 and not self.known(first.text))

    def _known_before(self, start: int) -> Node | None:
        """The ``s`` of ``s(T)``, if the code has one."""
        taken, self.at = len(self.taken), start
        before, self.on_left = self.on_left, True
        try:
            _, own = self._name()
        except NotRead:
            own = None
        finally:
            self.on_left = before
        del self.taken[taken:], self.options[taken:]
        if own is None or self.next().text != "(" or own.kind != "name":
            return None
        return own if self.known(own.text) else None

    def _case(self) -> tuple[tuple[tuple[Node, str, Node], ...], bool]:
        """What is said about the inputs behind a formula: ``, h < a`` or ``for Re < 2000``."""
        said: list[tuple[Node, str, Node]] = []
        unclear = False
        if self.prose and not self._says_when():
            return (), False
        while (token := self.next()).kind not in ("end", "break", "cases"):
            if token.kind == "sign" and token.text in (",", ";", ":", "("):
                if self._equation_follows():
                    self.at += 1
                    break
                self.at += 1
                continue
            if token.kind == "sign" and token.text in (")", "."):
                self.at += 1
                if self.prose and token.text == ".":  # the sentence ends here
                    break
                continue
            word = token.text.lower()
            if token.kind == "words" or (token.kind == "letters" and word in _CASE):
                unclear |= word not in _CASE
                self.at += 1
                continue
            start = self.at
            try:
                sides, relations = [self.sum()], []
                while relation := self.sign(*_RELATIONS):
                    relations.append(relation)
                    sides.append(self.sum())
            except NotRead:
                relations = []
            if not relations or self.at == start:
                if self.prose or self.at == start:
                    self._skip()
                unclear = True
                continue
            said += [
                (a, relation, b)
                for a, relation, b in zip(sides, relations, sides[1:], strict=False)
            ]
        return tuple(said), unclear

    def _says_when(self) -> bool:
        """Whether the rest of a sentence says for which inputs the formula is.

        "where a is the acceleration" and "in newtons" do not, "for laminar flow" does.
        """
        k = 0
        while (token := self.next(k)).kind not in ("end", "break"):
            if token.kind == "sign" and token.text == "." and self.next(k + 1).apart:
                return False
            if token.text in _RELATIONS and token.text != "=":
                return True
            if token.kind in ("letters", "words") and token.text.lower() in _WHEN:
                return True
            k += 1
        return False

    def _skip(self) -> None:
        """Pass over words up to the next line or comma."""
        self.at += 1
        while (token := self.next()).kind not in ("end", "break", "cases"):
            if token.kind == "sign" and token.text in (",", ";"):
                return
            self.at += 1

    def _equation_follows(self) -> bool:
        """Whether a comma separates two equations and not a formula from its case."""
        k, depth = 1, 0
        while (token := self.next(k)).kind not in ("end", "break", "words"):
            if token.kind == "sign":
                depth += (token.text in "([{") - (token.text in ")]}")
                if depth < 0 or (token.text in (",", ";") and depth == 0):
                    return False
                if token.text in ("<", ">", "<=", ">=", "!="):
                    return False
                if token.text == "=" and depth == 0:
                    behind = self.next(k + 1), self.next(k + 2)
                    if behind[1].text not in (",", ";", "", ")"):
                        return True
                    named = behind[0].kind in ("letters", "name")
                    # h = R, |a| < R says which h is meant
                    return behind[0].kind != "number" and not (named and self._compares(k + 3))
            k += 1
        return False

    def _compares(self, k: int) -> bool:
        """Whether what stands from there up to the end of the line is a comparison."""
        while (token := self.next(k)).kind not in ("end", "break", "words"):
            if token.kind == "sign" and token.text in ("<", ">", "<=", ">=", "!=", "="):
                return token.text != "="
            k += 1
        return False

    # --- sums and products ----------------------------------------------------------------------

    def sum(self) -> Node:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise NotRead(f"it nests more than {MAX_DEPTH} levels deep")
        if self.sign("±", "∓"):
            raise NotRead("it begins with a plus or minus")
        minus = False
        while found := self.sign("+", "-"):
            minus ^= found == "-"
        out = self.product()
        if minus:
            out = Node("negate", (out,))
        while not self._dash() and (found := self.sign("+", "-", "±", "∓")):
            if found in "±∓":
                found = "-" if self.choose(2) else "+"
            out = Node("add" if found == "+" else "subtract", (out, self.product()))
        self.depth -= 1
        return out

    def _dash(self) -> bool:
        """Whether a sentence goes on behind a dash: ``m*a - no friction``."""
        if not self.prose or self.next().text != "-" or not self.next(1).apart:
            return False
        first, second = self.next(1), self.next(2)
        if first.text == "-" or first.kind != "letters":
            return first.text == "-"
        word = not (self.known(first.text) or _a_name(first.text))
        return word and (second.kind == "letters" and not _a_name(second.text))

    def product(self) -> Node:
        out = self.factor()
        while True:
            if not out.names() and (unit := self._unit()) and self.choose(2):
                self.at += unit  # 288.15 K is a number, also where K is an argument
                return out
            if self._cross_as_letter():  # S x O x D
                self.at += 1
                out = Node("times", (out, self._signed()))
            elif sign := self.sign("*", "·", "×"):
                word = {"·": "dot", "×": "cross"}.get(sign, "")  # they differ for vectors
                out = Node("times", (out, self._signed()), word)
            elif self.sign("/"):
                below = self._signed()
                if self._factor_follows() and self.choose(2):  # a/2b as a/(2b)
                    while self._factor_follows():
                        below = Node("times", (below, self.factor()))
                out = Node("over", (out, below))
            elif self._factor_follows():
                out = Node("times", (out, self.factor()))
            else:
                return out

    def _unit(self) -> int:
        """How many tokens from here to the end of the side are a unit: ``kg/m^3``; 0 for none.

        ``2 g h`` is none: several letters are one only with a power or a quotient among them.
        """
        k = words = opened = 0
        put_together = False
        while True:
            token = self.next(k)
            if token.kind in ("letters", "name") and _UNIT.fullmatch(token.text):
                words, k = words + 1, k + 1
                if self.next(k).text in ("^", "**"):
                    k, put_together = self._behind_power(k + 1), True
            elif words and token.text in ("/", "*", "·"):
                k, put_together = k + 1, put_together or token.text == "/"
                if self.next(k).text == "(":  # J/(kg K)
                    k, opened = k + 1, opened + 1
            elif opened and token.text == ")":
                k, opened = k + 1, opened - 1
            else:
                ends = token.kind in ("end", "break", "words") or token.text in (",", ";", ".", "=")
                ends |= self.prose and self._words_go_on(k)
                return k if ends and not opened and (words == 1 or put_together) else 0

    def _words_go_on(self, k: int) -> bool:
        """Whether a sentence goes on ``k`` tokens from here, and no formula."""
        token = self.next(k)
        if token.kind == "letters":
            return not _a_name(token.text)
        dash = token.text == "-" == self.next(k + 1).text
        return dash or token.text == ")" or (token.text in ("(", "[") and self._remark(k))

    def _behind_power(self, k: int) -> int:
        """The place behind the power of a unit that begins ``k`` tokens from here."""
        closing = {"(": ")", "{": "}"}.get(self.next(k).text, "")
        k += bool(closing)
        k += self.next(k).text == "-"
        k += self.next(k).kind == "number"
        return k + (bool(closing) and self.next(k).text == closing)

    def _cross_as_letter(self) -> bool:
        token, behind = self.next(), self.next(1)
        alone = token.kind == "letters" and token.text == "x" and token.apart and behind.apart
        factor = behind.kind in ("letters", "name", "number", "function") or behind.text == "("
        return alone and factor and not self.latex and not self.known("x")

    def _signed(self) -> Node:
        if self.sign("-"):
            return Node("negate", (self.factor(),))
        self.sign("+")
        return self.factor()

    def _factor_follows(self) -> bool:
        """Whether a factor stands right behind another one, without a sign between them."""
        token = self.next()
        if token.kind in ("frac", "root", "sum", "function", "name"):
            return True
        if token.kind == "strange":  # R T \int ... is not R T
            return self.latex
        if token.kind == "number":
            return self.latex or token.apart
        if token.kind == "letters":
            if (token.text.lower() in _CASE and not self.known(token.text)) or (
                not self.latex and token.text in _PYTHON
            ):
                return False
            known = not self.prose or self._pieces(token.text) is not None
            return known or self._no_word() or self._pieces_but_one(token.text) is not None
        if token.kind == "sign":
            if token.text in ("(", "[", "{"):
                return not (self.prose and token.apart and self._remark(0))
            return token.text in ("|", "‖") and not self.bars
        return False

    def _remark(self, at: int) -> bool:
        """Whether words stand in a bracket ``at`` tokens from here: ``(see below)``, ``(in K)``."""

        if self._only_a_unit(at):
            return True

        def word(k: int) -> bool:
            token = self.next(at + k)
            return (
                token.kind == "letters" and not self.known(token.text) and not _a_name(token.text)
            )

        if not word(1):
            return False
        k = 1
        while self.next(at + k).kind != "end" and self.next(at + k).text not in (")", "]"):
            if word(k) and word(k + 1):
                return True
            k += 1
        first, second = self.next(at + 1).text.lower(), self.next(at + 2).text
        return k == 2 or first in _CASE or second in (",", "'", ":")

    def _only_a_unit(self, at: int) -> bool:
        """Whether a bracket ``at`` tokens from here has a unit in it: ``[N]`` or ``(km/s)``."""
        k, size = at + 1, 0
        while (token := self.next(k)).kind != "end" and token.text not in (")", "]"):
            unit = token.kind in ("letters", "name") and _UNIT.fullmatch(token.text)
            if not (unit or token.kind == "number" or token.text in ("/", "*", "·", "^", "-")):
                return False
            if unit and self.known(token.text) and self.next(at).text == "(":
                return False
            size += bool(unit)
            k += 1
        behind = self.next(k + 1)
        ends = behind.kind in ("end", "break") or behind.text in (".", ",", ";", ":", ")")
        return size > 0 and (ends or (behind.kind == "letters" and not _a_name(behind.text)))

    def _no_word(self) -> bool:
        """Whether what the code does not know is a quantity all the same, and no word around it."""
        behind = self.next(1)
        if self.depth == 1 and self.tokens[self.at - 1].kind == "number" and self._unit():
            return False  # 288.15 K at the ground
        if _a_name(self.next().text) or behind.text in ("+", "/", "*", "·", "×", "^", "**", "_"):
            return True
        if behind.text == "-" and behind.apart:  # what stands behind a dash is a word
            after = self.next(2)
            return after.kind != "letters" or self.known(after.text) or _a_name(after.text)
        word = behind.kind == "letters" and behind.text.lower() not in _CASE
        return self.next().text in ("a", "A", "I") and not (word and not _a_name(behind.text))

    # --- factors --------------------------------------------------------------------------------

    def factor(self) -> Node:
        first, base = self._atom()
        while True:
            if self.sign("!"):
                base = Node("call", (Node("add", (base, _ONE)),), "gamma")
            elif self.next().kind == "sign" and self.next().text in ("^", "**"):
                self.at += 1
                if (label := self._star()) is not None:
                    base = Node("name", text=f"{self._text_of(base)}_{label}")
                    continue
                if self._degree():
                    named = base.kind == "name"  # H^\\circ is H at the reference state
                    base = Node("name", text=f"{base.text}_0") if named else self._in_degrees(base)
                    continue
                power = self._power()
                if self.latex and base.kind == "name" and self.next().text == "_":  # Pr^{1/3}_L
                    self.at += 1
                    base = Node("name", text=f"{base.text}_{self._label()}")
                behind = self.next()
                if (
                    base.kind == "name"
                    and power == Node("negate", (_ONE,))
                    and behind.text == "("
                    and not behind.apart
                    and not self.known(base.text)
                ):
                    raise NotRead(f"the inverse of {base.text}")
                base = _raised(base, power)
            elif self.sign("°"):
                base = self._in_degrees(base)
            else:
                break
        for name in reversed(first):
            base = Node("times", (Node("name", text=name), base))
        return base

    def _degree(self) -> bool:
        """Take the mark of a degree where a power would stand: ``15^\\circ``."""
        inside = self.next().text == "{" and self.next(2).text == "}"
        if self.next(1 if inside else 0).text != "°":
            return False
        self.at += 3 if inside else 1
        return True

    def _in_degrees(self, angle: Node) -> Node:
        """15° is 15 for code that has its angles in degrees, and else what it is in radians."""
        if self.degrees is None:
            self.degrees = self.choose(2)
        half = Node("over", (Node("name", text="pi"), Node("number", text="180")))
        return Node("times", (angle, half)) if self.degrees else angle

    def _star(self) -> str | None:
        """A mark that stands where a power would, and belongs to the name: ``x^*``."""
        inside = self.next().text == "{" and self.next(2).text == "}"
        token = self.next(1 if inside else 0)
        if token.kind != "sign" or token.text not in ("*", "'", "+"):
            return None
        self.at += 3 if inside else 1
        return {"*": "star", "'": "prime", "+": "plus"}[token.text]

    def _power(self) -> Node:
        if self.sign("{"):
            power = self.sum()
            self.wants("}")
        elif self.sign("("):
            power = self.sum()
            self.wants(")")
        elif self.sign("-"):
            power = Node("negate", (self.base(),))
        elif self.latex and self.next().kind in ("frac", "root"):  # x^\frac{1}{3}
            power = self.base()
        elif self.latex:
            token = self.next()
            self.at += 1
            if token.kind == "number":  # x^23 is x squared, and then a 3
                rest = token.text[1:]
                power = Node("number", text=token.text[0])
                if rest:
                    left = [_Token("number", rest), *self.tokens[self.at :]]
                    self.tokens = [*self.tokens[: self.at], *left]
            elif token.kind == "letters":
                power = Node("name", text=token.text[0])
                if token.text[1:]:
                    left = [_Token("letters", token.text[1:]), *self.tokens[self.at :]]
                    self.tokens = [*self.tokens[: self.at], *left]
            elif token.kind == "name":
                power = Node("name", text=token.text)
            else:
                raise NotRead("a power is missing")
        else:
            power = self.base()
        return power

    def base(self) -> Node:
        """A factor without a power: a number, a name or several, a function, a bracket."""
        first, out = self._atom()
        for name in reversed(first):
            out = Node("times", (Node("name", text=name), out))
        return out

    def _atom(self) -> tuple[tuple[str, ...], Node]:
        """The same, with the names apart that stand before the last one: a power is not theirs."""
        if self.next().kind in ("letters", "name"):
            return self._name()
        only = self.next(1)
        if only.kind in ("letters", "name") and (self.next().text, self.next(2).text) == ("{", "}"):
            self.tokens = [*self.tokens[: self.at], only, *self.tokens[self.at + 3 :]]
            return self._name()  # {KH}_{vap}
        return (), self._bracket_or_number()

    def _bracket_or_number(self) -> Node:
        token = self.next()
        match token.kind:
            case "number":
                self.at += 1
                return Node("number", text=token.text.rstrip(".") or "0")
            case "frac":
                self.at += 1
                return Node("over", (self._braces(), self._braces()))
            case "root":
                return self._root()
            case "sum":
                return self._all()
            case "function":
                return self._function()
            case "dots":
                raise NotRead("three dots")
            case "strange":
                what = token.text
                raise NotRead(what if what in _NOT_READ.values() else f"{what} is not read")
        if self.sign("{"):
            inside = self.sum()
            self.wants("}")
            return inside
        for opening, closing in (("(", ")"), ("[", "]")):
            if self.sign(opening):
                bars, self.bars = self.bars, 0
                inside = self.sum()
                self.bars = bars
                if not self.sign(closing):  # some write [ ... )
                    self.wants(")" if closing == "]" else "]")
                return inside
        if bar := self.sign("|", "‖"):
            self.bars += 1
            inside = self.sum()
            self.bars -= 1
            self.wants(bar)
            return Node("call", (inside,), "abs" if bar == "|" else "norm")
        found = repr(token.text) if token.kind != "end" else "its end"
        raise NotRead(f"a quantity is missing before {found}")

    def _braces(self) -> Node:
        """What a command takes: a group in braces, or one sign."""
        if self.sign("{"):
            inside = self.sum()
            self.wants("}")
            return inside
        token = self.next()
        if token.kind == "number" and len(token.text) > 1:  # \frac12
            self.tokens = [
                *self.tokens[: self.at],
                _Token("number", token.text[0]),
                _Token("number", token.text[1:]),
                *self.tokens[self.at + 1 :],
            ]
        self.at += 1
        if self.next(-1).kind == "number":
            return Node("number", text=self.next(-1).text)
        self.at -= 1
        return self.base()

    def _root(self) -> Node:
        self.at += 1
        degree: Node | None = None
        if self.sign("["):
            degree = self.sum()
            self.wants("]")
        inside = self._braces()
        if degree is None:
            return Node("call", (inside,), "sqrt")
        return _raised(inside, Node("over", (_ONE, degree)))

    # --- functions ------------------------------------------------------------------------------

    def _function(self) -> Node:
        token = self.next()
        self.at += 1
        function, power = FUNCTIONS[token.text], None
        ten = False
        for _ in range(2):
            if self.next().text == "_" and self.next().kind == "sign" and function == "log":
                self.at += 1
                base = self._braces()
                if base.kind != "number" or base.text not in ("2", "10", "e"):
                    raise NotRead("a logarithm to another base than 2, 10 and e")
                function = f"log{base.text}" if base.text != "e" else "log"
                ten = True
            elif self.next().kind == "sign" and self.next().text in ("^", "**"):
                self.at += 1
                power = self._power()
        if function == "log" and token.text == "log" and not ten and self.choose(2):
            function = "log10"
        inside = self._arguments()
        if power is None:
            return Node("call", inside, function)
        if power == Node("negate", (_ONE,)) and function in _INVERSE:
            return Node("call", inside, _INVERSE[function])
        return _raised(Node("call", inside, function), power)

    def _arguments(self) -> tuple[Node, ...]:
        """What a function is given: in brackets, or the factors that stand behind it."""
        opening = self.next().text if self.next().kind == "sign" else ""
        if opening in ("(", "[", "{"):
            if opening == "{" and self.next(1).text in ("(", "["):  # \ln{\left( ... \right)}
                self.at += 1
                given = self._arguments()
                self.wants("}")
                return given
            self.at += 1
            bars, self.bars = self.bars, 0
            parts = [self.sum()]
            while self.sign(","):
                parts.append(self.sum())
            self.bars = bars
            closing = {"(": ")", "[": "]", "{": "}"}[opening]
            self.wants(closing)
            return tuple(parts)
        inside = self.factor()
        follows = self._factor_follows() and self.next().kind not in ("function", "sum")
        if (
            follows
            and self.next().text not in ("(", "[", "|")
            and self.latex != bool(self.choose(2))
        ):
            while self._factor_follows() and self.next().kind not in ("function", "sum"):
                inside = Node("times", (inside, self.factor()))
        return (inside,)

    # --- sums over an index ---------------------------------------------------------------------

    def _all(self) -> Node:
        """``sum_{i=1}^{n}`` and what is summed: everything up to the next plus or minus."""
        word = self.next().text
        self.at += 1
        index, low, high = "", None, None
        for _ in range(2):
            if self.sign("_"):
                index, low, high = self._limits(high)
            elif self.sign("^"):
                high = self._limit()
        if word == "Sigma":  # the letter, unless something is summed
            if not index and not self._factor_follows():
                return Node("name", text=word)
            word = "sum"
        if index:
            self.bound.append(index)
        bracket = self.next().text == "(" and not self.next().apart and not self.latex
        # sum(x)^2 is the square of a sum, sum (x - m)^2 a sum of squares
        body = self._bracket_or_number() if bracket and not self.choose(2) else self.product()
        if index:
            self.bound.pop()
        nothing = Node("name", text="")
        return Node(word, (body, low or nothing, high or nothing), index)

    def _limits(self, high: Node | None) -> tuple[str, Node | None, Node | None]:
        closing = {"{": "}", "(": ")"}.get(self.next().text, "")
        if closing:
            self.at += 1
        token = self.next()
        self.at += 1
        if token.kind not in ("letters", "name") or len(token.text) > 2:
            raise NotRead("a sum over something that is no index")
        low = None
        if closing:
            if self.sign("="):
                low = self.sum()
                if self.sign("..") or self.next().kind == "dots":
                    self.at += self.next().kind == "dots"
                    high = self.sum()
            if not self.sign(closing):
                raise NotRead("a sum with a condition on its index")
        return token.text, low, high

    def _limit(self) -> Node:
        for opening, closing in (("{", "}"), ("(", ")")):
            if self.sign(opening):
                inside = self.sum()
                self.wants(closing)
                return inside
        token = self.next()
        if token.kind == "letters" and self.latex and len(token.text) > 1:
            self.tokens = [
                *self.tokens[: self.at],
                _Token("letters", token.text[0]),
                _Token("letters", token.text[1:]),
                *self.tokens[self.at + 1 :],
            ]
        return self.base()

    # --- names ----------------------------------------------------------------------------------

    def _name(self) -> tuple[tuple[str, ...], Node]:
        """A name with what stands below it and behind it, and the names that it is glued to."""
        token = self.next()
        self.at += 1
        text = token.text
        if not self.latex and text in _PYTHON:
            raise NotRead(f"{text} is a word")
        if token.kind == "letters" and self.latex:
            number = self.next()
            if number.kind == "number" and not number.apart and self.known(text + number.text):
                self.at += 1
                text += number.text
        if text == "Delta" and self._name_follows():  # Delta P is one quantity
            first, inner = self._name()
            if first:
                return (f"Delta_{first[0]}", *first[1:]), inner
            return (), Node("name", text=f"Delta_{self._text_of(inner)}")
        of_something = text not in _ONLY_OF_SOMETHING or self.next().text in ("(", "[")
        if text in _WORDS_NOT_READ and of_something and not self.latex and not self.known(text):
            raise NotRead(f"{text} is not read")
        first, last = self._taken_apart(text) if token.kind == "letters" else ((), text)
        out: Node = Node("name", text=last)
        while True:
            if self.sign("_"):
                out = self._below(out)
            elif self._label_follows() and out != Node("name", text="e"):
                out = self._above(out)
            elif self.sign("'"):
                out = Node("name", text=f"{self._text_of(out)}_prime")
            elif self.next().text == "[" and not self.latex and not self.next().apart:
                out = self._places(out)
            else:
                break
        if self.next().text in ("(", "[") and out.text in self.applied and not self.on_left:
            return first, self._value_of(out.text)
        asked = self.next().text == "(" and out.kind == "name" and self.calls(out.text)
        if asked and not self.on_left:
            return first, Node("call", self._arguments(), out.text + ASKED)
        if self.next().text == "(" and out.kind == "name" and (size := self._only_names()):
            if self._is_a_quantity(out.text):  # rho(T) is rho, at the T that there is
                if self.next().apart == bool(self.choose(2)):
                    self.at += size
                    return first, out
            elif self.latex and not self.on_left and out.text not in {*FUNCTIONS, *_BY_LETTERS}:
                raise NotRead(f"{out.text}(...) is not known")
        if "." in text and (dotted := self._dotted(text)):
            return first, dotted
        if self.next().text == "(" and out.kind == "name" and not self.known(out.text):
            if self.latex and out.text in _BY_LETTERS:
                return first, self._called(out.text)
            product = len(out.text) <= 2 and not self._only_names()  # GM(2/r - 1/a), and no f(x)
            if not self.latex and not self.next().apart and not product:
                return first, self._called(out.text)
        if out == Node("name", text="e"):
            # the base of the logarithm where a power stands behind it, a quantity elsewhere
            raised = self.next().text in ("^", "**")
            if self.known("e"):  # e^2 is that of the code, and e^{-x} need not be
                square = "number" in (self.next(1).kind, self.next(2).kind)
                other = raised and not square and self.choose(2)
            elif self._in_a_logarithm():
                other = True
            else:
                other = raised != bool(self.choose(2))
            if other:
                out = Node("call", (_ONE,), "exp")
        return first, out

    def _in_a_logarithm(self) -> bool:
        """Whether the last ``e`` is all that a logarithm is taken of, as in ``log10(e)``."""
        around = [token.text for token in self.tokens[max(self.at - 3, 0) : self.at + 1]]
        return around[1:] == ["(", "e", ")"] and around[0] in ("log", "log10", "lg", "log2")

    def _is_a_quantity(self, name: str) -> bool:
        """Whether a name before a bracket is something at a place, and not a function: ``f(x)``.

        ``f`` can be what the code calls something else, and ``relu`` is the function relu.
        """
        if self.on_left or self.known(name):
            return not self.on_left
        base = name.partition("_")[0]
        return (
            self.latex
            and name not in FUNCTIONS
            and name not in _BY_LETTERS
            and (len(base) < 3 or base.lower() in _GREEK)
        )

    def _only_names(self) -> int:
        """How many signs a bracket has with nothing but names in it, as in ``B(r, t)``."""
        k, blank = 1, True
        while (token := self.next(k)).text != ")":
            if token.kind in ("letters", "name"):
                if not blank or token.text in self.bound:
                    return 0
                blank = False
            elif token.text == ",":
                blank = True
            elif token.text == "_" and not blank:  # T_0, and T_{in}
                k += 1
                if self.next(k).text == "{":
                    while self.next(k).text != "}":
                        if self.next(k).kind == "end":
                            return 0
                        k += 1
            else:
                return 0
            k += 1
        return 0 if blank else k + 1

    def one_name(self) -> str:
        """A name that stands by itself."""
        first, out = self._name()
        if first or out.kind != "name":
            raise NotRead("more than a name")
        return out.text

    def _value_of(self, name: str) -> Node:
        """``F(x)`` as what the text says that ``F`` is."""
        said = self.applied[name]
        given = self._arguments()
        if len(given) != len(said.arguments):
            raise NotRead(f"{name} of {len(given)} things")
        self.used.add(said.text)
        value = said.values[self.choose(len(said.values)) if len(said.values) > 1 else 0]
        return _put_in(value, dict(zip(said.arguments, given, strict=True)))

    def _text_of(self, node: Node) -> str:
        if node.kind != "name":
            raise NotRead("a mark behind something that is no name")
        return node.text

    def _name_follows(self) -> bool:
        token = self.next()
        return token.kind in ("letters", "name") and (self.latex or not self.known("Delta"))

    def _called(self, name: str) -> Node:
        """``f(x)`` for a name that is no number of the code."""
        if name not in FUNCTIONS:
            raise NotRead(f"{name}(...) is not known")
        return Node("call", self._arguments(), FUNCTIONS[name])

    def _taken_apart(self, text: str) -> tuple[tuple[str, ...], str]:
        """``mgh`` as ``m``, ``g`` and ``h``, if the code has these and no ``mgh``."""
        found = self._pieces(text) or self._pieces_but_one(text) or self._behind_greek(text)
        several = self.latex and 1 < len(text) < 5 and not self.on_left
        if found is None and several and self.choose(2):  # zRT, and the code has none of them
            return tuple(text[:-1]), text[-1]
        if found is None or len(found) == 1:
            return (), text
        return found[:-1], found[-1]

    def _pieces_but_one(self, text: str) -> tuple[str, ...] | None:
        """``nRT`` as ``n``, ``R`` and ``T``, where the code has all of these letters but one."""
        letters = not self.latex and 2 < len(text) < 5 and text.isalpha() and len({*text}) > 2
        if not letters or sum(map(self.known, text)) != len(text) - 1:
            return None
        return tuple(text)

    def _behind_greek(self, text: str) -> tuple[str, ...] | None:
        """A Greek letter with others right behind it, one by one, as no name of the code is so."""
        found = None if self.latex else _GREEK_FIRST.fullmatch(text)
        return None if found is None else (found[1], *found[2])

    def _dotted(self, text: str) -> Node | None:
        """``u.v`` as a product, where the code has a ``u`` and a ``v``, and no ``u.v``."""
        parts = text.split(".")
        if self.latex or self.known(text) or not all(map(self.known, parts)):
            return None
        out = Node("name", text=parts[0])
        for part in parts[1:]:
            out = Node("times", (out, Node("name", text=part)), "dot")
        return out

    def _pieces(self, text: str) -> tuple[str, ...] | None:
        """The names of which a word is made, or ``None`` if it is no name and made of none.

        The last one can be known with what stands below it: ``KH_vap``.
        """
        below = self._below_as_text()
        if self.known(text) or (below and self.known(f"{text}_{below}")) or text == "pi":
            return (text,)
        if not text.isalpha() or len(text) > 6 or not (self.latex or len(text) <= 4):
            return (text,) if len(text) == 1 and text == "e" else None
        best: tuple[str, ...] | None = None
        for size in range(1, len(text)):
            head, rest = text[:size], text[size:]
            if not self.known(head) and head != "e":
                continue
            tail = self._pieces(rest)
            if tail is not None and (best is None or len(tail) + 1 < len(best)):
                best = (head, *tail)
        return best

    def _below_as_text(self) -> str:
        """What stands below the name that is read now, without taking it."""
        if self.next().kind != "sign" or self.next().text != "_":
            return ""
        at, self.at = self.at, self.at + 1
        try:
            return self._label()
        except NotRead:
            return ""
        finally:
            self.at = at

    def _below(self, out: Node) -> Node:
        """A subscript: a part of the name, or which number of a list is meant."""
        start = self.at
        try:
            label = self._label()
        except NotRead:
            label = ""
        if label:
            if out.kind == "name" and out.text.endswith("_vec"):  # \vec{r}_1
                return Node("name", text=f"{out.text.removesuffix('_vec')}_{label}_vec")
            parts = label.split("_")
            if parts[-1] in self.bound and not (
                out.kind == "name" and self.known(f"{out.text}_{label}")
            ):
                own = [part for part in parts if part in self.bound]
                rest = [part for part in parts if part not in self.bound]
                base = "_".join([self._text_of(out), *rest])
                return Node("item", (Node("name", text=base), *(Node("name", text=i) for i in own)))
            return Node("name", text=f"{self._text_of(out)}_{label}")
        self.at = start
        opening = self.sign("{", "(")
        if opening is None:
            raise NotRead("a subscript is missing")
        places = [self.sum()]
        while self.sign(","):
            places.append(self.sum())
        self.wants({"{": "}", "(": ")"}[opening])
        return Node("item", (Node("name", text=self._text_of(out)), *places))

    def _label(self) -> str:
        """A subscript as a text: ``h,1`` gives ``h_1``."""
        opening = self.sign("{", "(")
        if opening is None:
            token = self.next()
            self.at += 1
            if token.kind in ("name", "words"):
                return re.sub(r"\W+", "_", token.text).strip("_")
            if token.kind not in ("letters", "number"):
                raise NotRead("a subscript is missing")
            text = token.text
            if self.latex and len(text) > 1:  # only the first letter stands below
                rest = _Token(token.kind, text[1:])
                self.tokens = [
                    *self.tokens[: self.at - 1],
                    _Token(token.kind, text[0]),
                    rest,
                    *self.tokens[self.at :],
                ]
                text = text[0]
            return text
        closing = {"{": "}", "(": ")"}[opening]
        parts: list[str] = []
        while not self.sign(closing):
            token = self.next()
            self.at += 1
            if token.kind in ("letters", "name", "words", "number", "function"):
                parts.append(re.sub(r"\W+", "_", token.text).strip("_"))
            elif token.kind == "sign" and token.text in (",", ".", "_", "{", "}", "'", "(", ")"):
                continue
            elif token.kind == "sign" and token.text == "*" and self.next().text == closing:
                parts.append("star")
            else:
                raise NotRead("a subscript that is no name")
        return "_".join(parts)

    def _label_follows(self) -> bool:
        """Whether ``^`` begins a label and no power: ``P^{sat}``, ``C_p^{ig}``, ``Pr^{1/3}_L``."""
        if self.next().kind != "sign" or self.next().text != "^" or not self.latex:
            return False
        inside = self.next(1)
        if inside.kind == "words" or (inside.kind == "name" and not self.known(inside.text)):
            return inside.kind == "words"
        if inside.text == "0":  # H^0 at the reference state, and nobody writes 1 like that
            return True
        if inside.text != "{":
            return False
        only, end = self.next(2), self.next(3)
        if only.text == "0" and end.text == "}":
            return True
        if only.text == "(" and self.next(4).text == ")" and self.next(5).text == "}":
            return end.kind in ("letters", "number")  # B^{(1)} is the second of several B
        return (
            end.text == "}"
            and only.kind in ("letters", "words", "name")
            and len(only.text) > 1
            and not self.known(only.text)
            and self._pieces(only.text) is None
        )

    def _above(self, out: Node) -> Node:
        self.at += 1
        label = self._label()
        return Node("name", text=f"{self._text_of(out)}_{label}")

    def _places(self, out: Node) -> Node:
        """``x[i]`` and ``x[i, j]`` in a plain text."""
        places: list[Node] = []
        while self.next().text == "[" and self.sign("["):
            places.append(self.sum())
            while self.sign(","):
                places.append(self.sum())
            self.wants("]")
        if out.kind == "item":
            return Node("item", (*out.parts, *places))
        return Node("item", (out, *places))


# --- small things --------------------------------------------------------------------------------


def in_plain(node: Node) -> str:
    """How a formula was understood, in the notation that ``ykn read`` writes."""
    return written(_without_lists(node))


def _without_lists(node: Node) -> Node:
    parts = tuple(_without_lists(part) for part in node.parts)
    if node.kind == "item":
        places = ", ".join(map(written, parts[1:]))
        return Node("name", text=f"{written(parts[0])}[{places}]")
    if node.kind in ("sum", "product"):
        return Node("call", parts[:1], f"{node.kind}_{node.text}".rstrip("_"))
    word = "" if node.kind == "times" else node.text.removesuffix(ASKED)
    return Node(node.kind, parts, word, node.power)


def _raised(base: Node, power: Node) -> Node:
    if base == Node("call", (_ONE,), "exp"):
        return Node("call", (power,), "exp")
    minus, whole = power.kind == "negate", power
    if minus:
        (whole,) = power.parts
    if whole.kind == "number" and whole.text.isdigit() and 0 < int(whole.text) <= 24:
        n = int(whole.text)
        raised = base if n == 1 else Node("power", (base,), power=n)
        return Node("over", (_ONE, raised)) if minus else raised
    return Node("call", (base, power), "^")
