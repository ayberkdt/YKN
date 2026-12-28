"""Where a docstring has formulas (ADR-0055).

Five places are looked at, and each says how what stands there is written: a ``.. math::`` block
and ``:math:`...``` or ``$...$`` hold LaTeX, two backquotes hold a plain text, an indented block
behind ``::`` has one formula on a line, and in the text itself a formula begins with a name and
an equals sign and ends where words begin again. Examples of an interactive session are passed
over: what they show is a value and no formula.
"""

from __future__ import annotations

import ast
import math
import re
import textwrap
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

__all__ = [
    "Written",
    "arguments_in",
    "described_in",
    "examples_in",
    "percent_in",
    "quoted_in",
    "returned_by",
    "written_in",
]

_BLOCK: Final = re.compile(r"^(\s*)\.\. math::(.*)$")
#: What begins a block of text that stays as it is: a directive, or a paragraph with ``::``.
_LITERAL: Final = re.compile(
    r"^(\s*)(?:\.\. (?:code-block|code|sourcecode|parsed-literal)::.*|(?!\s*\.\. ).*::)\s*$"
)
_FENCE: Final = re.compile(r"^(\s*)(?:```|~~~)\s*\w*\s*$")
#: Lines of code under which others stand that hold only sometimes.
_UNDER: Final = re.compile(r"^\s*(?:if|elif|else|for|while|def|with|try|except|match|case)\b.*:")
#: A comparison and the one that holds where it does not.
_OTHER: Final[Mapping[type[ast.cmpop], type[ast.cmpop]]] = {
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.LtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}
_OPTION: Final = re.compile(r"^\s*:(?:label|nowrap|name|class|number|no-wrap):.*$")
#: A line that begins with ``s(T) =``, and an end behind which a formula goes on.
_BEGINS: Final = re.compile(r"\s*\\?[A-Za-z]+(?:_(?:\w|\{[^{}]*\}))?(?:\([^()=]*\))?\s*=(?!=)")
_GOES_ON: Final = re.compile(r"(?:[-+*/=(<>,&]|\\\\|\\cdot|\\times)\s*$")
_INLINE: Final = re.compile(
    r":math:`(?P<role>[^`]+)`"
    r"|\$\$(?P<shown>.+?)\$\$"
    r"|(?<![\\$])\$(?P<dollar>[^$\n]+)\$(?!\d)"
    r"|\\\[(?P<square>.+?)\\\]"
    r"|\\\((?P<round>.+?)\\\)"
    r"|``(?P<code>[^`]+)``"
    r"|(?<!`)`(?P<tick>[^`\n]+)`(?!`)",
    re.DOTALL,
)
#: A name, with what stands below it, before an equals sign in a running text; also ``s + e``.
_EQUATION: Final = re.compile(
    r"(?<![\w.\"'=<>\[{,/*+^-])(?<![^\s]\()"  # f(x = 3) is a call, and (P = V^2/R) is none
    r"((?:(?:[^\W\d]\w*|\d+(?:\.\d+)?)[ \t]*[+*][ \t]*|[^\W\d]\w? - |d[^\W\d]\w*/(?=d[^\W\d])"
    r"|(?<!\d )[^\W\d]\w*/(?=[^\W\d]\w*\s*=))*"  # T0/T, and no 1 m/s = 3.6 km/h
    r"[^\W\d]\w*'*(?:\([\w, ]*(?:[-+*/][\w, ]+)*\)|\[\w+\])?(?:\s?\^\s?2|²)?)"
    r"\s*(?:=|:=)(?![=>])\s*(?=[^\s=])"
)
#: A line that begins with a name or a quotient of two and an equals sign.
_NEXT_LINE: Final = re.compile(
    r"[ \t]*[^\W\d]\w*'*(?:\([\w, ]*\)|\[\w+\])?(?:[ \t]*/[ \t]*[^\W\d]\w*)?[ \t]*:?=(?![=>])"
)
#: What stands before an equation that begins a paragraph, or comes behind a colon: that of a line
#: above, or one in the first sentence as in "The density of air: rho = P/(R T)".
_BY_ITSELF: Final = re.compile(
    r"(?:\A|(?:\n[ \t]*|:[ \t]*)\n)[ \t]*\Z|\A(?:[^\n.;]|\.(?=\S))*:[ \t]*\Z"
    r"|\b(?:formula|equation|law|relation|definition|expression):[ \t]*\Z",
    re.IGNORECASE,
)
#: The end of a line that goes on with an equation, of which the name is a part only.
_BEFORE: Final = re.compile(r"\S[ \t]*[+*/^=<>][ \t]*$|[)\]\d][ \t]*-[ \t]*$")
#: What says in a sentence for which inputs the formula behind it is meant. "For ``kind="a"``" is
#: an argument, and can be tried.
_CASE_BEFORE: Final = re.compile(
    r"(?:\A|[.;:,(]\s+|\n[ \t]*\n\s*)(?:for|at)\s(?:(?!``)[^.;=\"]|\.(?=\S))*\Z"
    r"|\b(?:if|when|then|otherwise|else|unless|while|until)\b(?:[^.;]|\.(?=\S))*\Z"
    r"|\b(?:for|at|(?:case|limit) (?:of|where|when))\s+\Z",
    re.IGNORECASE,
)
_MENTIONED: Final = re.compile(
    r"\b(?:for|at|when|if|of|(?:down|up|close) to|near|until|(?:case|limit) (?:where|when))\s+\Z",
    re.IGNORECASE,
)
#: Words with which a sentence says what a function gives.
_RETURNED: Final = re.compile(r"\b(?:return|comput|calculat|evaluat|result|output)", re.IGNORECASE)
#: What a later sentence begins with that is about something else: a note, or a quantity of its own.
_ITS_OWN: Final = re.compile(
    r"^\s*(?:note|default|example|e\.g|where|remark|hint|see|compare|cf|otherwise)\b"
    r"|^(?!\s*(?:(?:and|so|then|here|thus|hence),?\s+)?(?:it|this|that|(?:the|its|their)\s+"
    r"(?:\w+\s+)?(?:result|value|formula|equation|solution|answer|output|definition|relation|law"
    r"|expression))\b).*\b(?:is|are|was|were|be|equals|becomes|between|of)\s*$",
    re.IGNORECASE | re.DOTALL,
)
#: Words right before an equation that says what one of the letters is.
_WITH: Final = re.compile(r"\b(?:for|if|let|since|using|when|where|with)\s+$", re.IGNORECASE)
#: "The mean of ``x = a/b``" is another number than ``x``, and "the value of" it is not.
_OF: Final = re.compile(r"\b(\w+)\s+of\s+$")
_VALUE: Final = re.compile(
    r"(?:value|solution|result)s?|output|evaluation|calculation|computation", re.IGNORECASE
)
_AND: Final = re.compile(r"[\s,;]*(?:\band\b)?[\s,;]*")
#: A section or a field that says when an error is raised.
_ERRORS: Final = re.compile(
    r"^(?P<deep>\s*)(?:(?:Raises|Warns):\s*|:raises?\b.*|(?P<numpy>Raises|Warns)\s*)$"
)
_LINE: Final = re.compile(r"^\s*-{3,}\s*$")
_SESSION: Final = re.compile(r"^\s*(?:>>>|\.\.\. )")
#: A statement of a session, with the lines that go on with it.
_CALLED: Final = re.compile(r"^\s*>>> (.*(?:\n\s*\.\.\. .*)*)", re.MULTILINE)
#: What Python makes of ``\frac`` and its like in a text that is not raw.
_SPOILT: Final = {"\x0c": r"\f", "\x08": r"\b", "\x07": r"\a", "\x0b": r"\v", "\r": r"\r"}


@dataclass(frozen=True, slots=True)
class Written:
    """A text in a docstring in which an equation can stand."""

    text: str
    latex: bool
    #: Whether words can follow behind the formula.
    prose: bool
    #: The line of the docstring, counted from 0.
    line: int
    #: Whether it stands under a condition, in code or in words, which is not understood.
    under: bool = False
    #: Whether the sentence around it leaves open that it is about what the function returns;
    #: None for a formula that stands by itself.
    beside: bool | None = None
    #: Whether it stands right behind "for", "at" or "down to": ``s = 1`` is an example there.
    mentioned: bool = False


def written_in(docstring: str) -> list[Written]:
    """The texts of a docstring in which equations can stand, in their order."""
    lines = _without_errors(docstring.split("\n"))
    out = list(_blocks(lines))
    rest = _without_sessions(lines)
    out += _literal(rest)
    whole = "\n".join(rest)
    taken = list(whole)
    before: tuple[int, bool] | None = None
    for found in _INLINE.finditer(whole):
        for k in range(found.start(), found.end()):
            if taken[k] != "\n":
                taken[k] = " "
        name = found.lastgroup or ""
        text = found[name]
        if "=" not in text:
            continue
        latex = name not in ("code", "tick") or bool(re.search(r"\\[a-zA-Z]{2,}", text))
        said = _mended(text) if latex else text
        line = whole.count("\n", 0, found.start())
        beside = _beside(whole, found.start())
        if before is not None and _AND.fullmatch(whole, before[0], found.start()):
            beside |= before[1]  # with ``x = a/b`` and ``y = c/d``
        before = found.end(), beside
        under = _in_a_case(whole, found.start())
        out.append(Written(" ".join(said.split()), latex, False, line, under, beside))
    out += _in_text("".join(taken))
    return sorted(out, key=lambda own: own.line)


def returned_by(docstring: str) -> list[str]:
    """The names that a ``Returns`` section gives to what is returned."""
    found = re.search(r"^[ \t]*Returns[ \t]*\n[ \t]*-{3,}[ \t]*\n", docstring, re.M)
    if found is None:
        return _returned_in_google_style(docstring)
    out: list[str] = []
    for line in docstring[found.end() :].split("\n"):
        if _LINE.match(line):  # the next section has begun
            return out[:-1]
        named = re.match(r"^\s*([^\W\d]\w*(?:\s*,\s*[^\W\d]\w*)*)(\s*:|\s*$)", line)
        if named is not None:
            out += [name.strip() for name in named[1].split(",")]
    return out


#: What stands before a colon in a section "Returns:" and is no name: ``float: The area.``
_TYPES: Final = frozenset(
    {"array", "array_like", "bool", "bytes", "callable", "complex", "dict", "float", "generator"}
    | {"int", "integer", "iterator", "list", "ndarray", "none", "number", "object", "scalar"}
    | {"sequence", "set", "str", "string", "tensor", "tuple", "type"}
)


def _returned_in_google_style(docstring: str) -> list[str]:
    """The ``beta`` of "Returns:" and then "beta: The most likely one."; types are no names."""
    found = re.search(r"^([ \t]*)Returns:[ \t]*\n", docstring, re.M)
    if found is None:
        return []
    out, deep = [], None
    for line in docstring[found.end() :].split("\n"):
        if not line.strip():
            continue
        if _indented(line) <= len(found[1]):
            break
        deep = _indented(line) if deep is None else deep
        named = re.match(r"\s*([^\W\d]\w*)\s*(?:\([^)]*\))?\s*:(?!:)", line)
        if named is not None and _indented(line) == deep and named[1].lower() not in _TYPES:
            out.append(named[1])
    return [name for name in out if len(name) < 3 or not name[0].isupper()]


#: Where arguments are described: Google's style, NumPy's and that of Sphinx.
_ARGUMENTS: Final = re.compile(r"^(\s*)(?:Args|Arguments|Parameters|Attributes):\s*$")
_UNDERLINED: Final = re.compile(r"^(\s*)(?:Other )?(?:Parameters|Attributes)\s*$")
_NAMED: Final = re.compile(
    r"^\s*(\*{0,2}[^\W\d]\w*(?:\s*,\s*\*{0,2}[^\W\d]\w*)*)\s*(?:\(([^)]*)\))?\s*:(?!:)\s*(.*)$"
)
_FIELD: Final = re.compile(r"^\s*:param (?:[^:]* )?(\w+):\s*(.*)$")
#: A symbol by itself between marks, with the word before it.
_SYMBOL: Final = re.compile(
    r"(?:(?P<word>\w+)|(?P<comma>[,:(]))?\s*"
    r"(?::math:`(?P<role>[^`]+)`|\$(?P<dollar>[^$]+)\$|``(?P<code>[^`]+)``|`(?P<tick>[^`]+)`)"
)
#: Words behind which a symbol is not what is described, but something it has to do with: right
#: before it, and anywhere before it.
_ABOUT: Final = re.compile(
    r"a|an|and|be|default|given|in|is|like|no|not|of|or|per|the|then", re.IGNORECASE
)
_APART: Final = re.compile(
    r"\b(?:above|along|as|at|below|between|by|for|from|if|into|on|over|than|through|to|under|until"
    r"|when|where|with|within)\b",
    re.IGNORECASE,
)
#: How an array is described: "of length ``n``", "an ``n`` by ``n`` matrix", "``p`` values".
_SIZED: Final = re.compile(r"(?:\bof(?: \w+)?|\()\s*(?:dimension|length|order|shape|size)\s*$")
_COUNTS: Final = re.compile(r"\s*(?:by|columns|entries|for|numbers|rows|values)\b")
#: What a symbol looks like: a letter or its Greek name, and what stands below it.
_LETTER: Final = re.compile(
    r"(?:[a-z]|alpha|beta|gamma|delta|epsilon|varepsilon|zeta|eta|theta|vartheta|iota|kappa|lambda"
    r"|mu|nu|xi|pi|rho|sigma|tau|upsilon|phi|varphi|chi|psi|omega|ell|[lmqw]dot)"
    r"(?:_?\d+|_\w+)?",
    re.IGNORECASE,
)


#: The same without marks, before its unit or at the end: "Fluid density rho [kg/m^3]", "a in km".
_BARE: Final = re.compile(
    rf"(?:^|\b(?P<word>[A-Za-z]\w+)\s+)(?P<symbol>{_LETTER.pattern})"
    r"(?:\s+in\s+[A-Za-z]|\s*[\[(]|\.?\s*$)",
    re.IGNORECASE,
)
#: Words behind which x, y or z is a direction and no quantity.
_ALONG: Final = frozenset({"axis", "component", "coordinate", "direction", "plane"})


def described_in(docstring: str) -> dict[str, str]:
    """Which symbol the docstring has for which argument: ``b`` for ``threshold``.

    Only where the first sentence about an argument names it right behind what it is, as in
    "Barrier level ``b``" or "The semimajor axis, ``a``", and where only one argument has it. In
    "Loss coefficient with respect to a diameter ``D``" the letter is that of the diameter.
    """
    out: dict[str, list[str]] = {}
    described = arguments_in(docstring)
    arguments = {name for name, *_ in described}
    for name, _, text in described:
        sentence = re.split(r"\.(?:\s|$)", text, maxsplit=1)[0]
        if (symbol := _bare_symbol(sentence)) and symbol not in arguments:
            out.setdefault(symbol, []).append(name)
            continue
        for found in _SYMBOL.finditer(sentence):
            symbol = found["role"] or found["dollar"] or found["code"] or found["tick"]
            plain = symbol.strip().replace("\\", "")
            plain = re.sub(r"[{}]", "", plain).replace("'", "_prime")
            before = _SYMBOL.sub("", sentence[: found.end()]) + (found["word"] or "")
            if _APART.search(before) or plain in arguments:
                break  # from here on it is about something else
            if _SIZED.search(before) or _COUNTS.match(sentence, found.end()):
                break
            if _ABOUT.fullmatch(found["word"] or "") or not (found["word"] or found["comma"]):
                continue
            if _LETTER.fullmatch(plain):
                out.setdefault(plain, []).append(name)
                break
    return {symbol: names[0] for symbol, names in out.items() if len({*names}) == 1}


def _bare_symbol(sentence: str) -> str:
    """The symbol that a description has for an argument without marks around it, or nothing."""
    found = _BARE.search(sentence)
    if found is None:
        return ""
    word, symbol = (found["word"] or "").lower(), found["symbol"]
    if _APART.search(sentence[: found.start("symbol")]) or _ABOUT.fullmatch(word):
        return ""
    return "" if word in _ALONG and symbol in ("x", "y", "z") else symbol


#: How a docstring says that an argument is counted in hundredths.
_PERCENT: Final = re.compile(r"\bpercent(?:s|age)?\b|\bin %|\[\s*%\s*\]|\(\s*%\s*\)", re.IGNORECASE)


def percent_in(docstring: str) -> frozenset[str]:
    """The arguments that a docstring gives in percent: ``relative humidity [%]``."""
    said = ((name, f"{kind} {text}") for name, kind, text in arguments_in(docstring))
    return frozenset(name for name, text in said if _PERCENT.search(text))


def quoted_in(docstring: str, name: str) -> list[str]:
    """The words in quotes with which an argument is described: ``"estimate"``."""
    said = [text for own, _, text in arguments_in(docstring) if own == name]
    return [word for text in said for word in re.findall(r"[\"'](\w[\w-]*)[\"']", text)]


def examples_in(
    docstring: str, function: str, arguments: Sequence[str]
) -> list[dict[str, Fraction]]:
    """The numbers with which a docstring calls its own function: ``>>> drag(Re=200)``.

    Each number has the name of its argument, and ``x[0]`` is the first one of a list.
    """
    out: list[dict[str, Fraction]] = []
    for found in _CALLED.finditer(docstring):
        try:
            tree = ast.parse(re.sub(r"\n\s*\.\.\. ?", "\n", found[1]))
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if getattr(node.func, "id", getattr(node.func, "attr", "")) != function:
                continue
            named = dict(zip(arguments, node.args, strict=False))
            named |= {k.arg: k.value for k in node.keywords if k.arg}
            given: dict[str, Fraction] = {}
            if all(_numbers(name, value, given) for name, value in named.items()) and given:
                out.append(given)
    return out


def _numbers(name: str, node: ast.expr, out: dict[str, Fraction]) -> bool:
    """Add the numbers of an argument; whether it is a number or a list of them."""
    if isinstance(node, ast.List | ast.Tuple):
        return all(_numbers(f"{name}[{k}]", own, out) for k, own in enumerate(node.elts))
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return False
    if isinstance(value, bool) or not isinstance(value, int | float):
        return value is None
    if not math.isfinite(value):
        return False
    out[name] = Fraction(repr(value))
    return True


def arguments_in(docstring: str) -> list[tuple[str, str, str]]:
    """The arguments that a docstring describes, with the type and the text about each of them.

    Two that share one line (``x, y : float``) have the same text.
    """
    found = _descriptions(docstring.split("\n"))
    return [
        (name.strip().lstrip("*"), kind, text)
        for names, kind, text in found
        for name in names.split(",")
    ]


def _descriptions(lines: list[str]) -> Iterator[tuple[str, str, str]]:
    for k, line in enumerate(lines):
        if field := _FIELD.match(line):
            yield field[1], "", " ".join([field[2], *_deeper(lines, k)])
            continue
        google = _ARGUMENTS.match(line)
        numpy = _UNDERLINED.match(line) and _LINE.match("".join(lines[k + 1 : k + 2]))
        if not google and not numpy:
            continue
        j = k + (1 if google else 2)
        inside = [own for own in lines[j:] if own.strip()]
        base = _indented(inside[0]) if inside else 0
        for i in range(j, len(lines)):
            own = lines[i]
            if not own.strip() or _indented(own) > base:
                continue
            if _indented(own) < base or (numpy and _LINE.match(own)):
                break
            if found := _NAMED.match(own):
                kind, first = (found[2] or "", found[3]) if google else (found[3], "")
                yield found[1], kind, " ".join([first, *_deeper(lines, i)])


def _deeper(lines: list[str], k: int) -> Iterator[str]:
    """The lines below one that stand deeper than it."""
    for line in lines[k + 1 :]:
        if line.strip() and _indented(line) <= _indented(lines[k]):
            return
        yield line.strip()


def _mended(text: str) -> str:
    """LaTeX in which Python read ``\\f`` as one sign."""
    for sign, letters in _SPOILT.items():
        text = text.replace(sign, letters)
    return re.sub(r"\t(?=[a-z])", r"\\t", text)


def _blocks(lines: list[str]) -> Iterator[Written]:
    """The ``.. math::`` blocks, each equation of one by itself; they are taken out of ``lines``."""
    k = 0
    while k < len(lines):
        found = _BLOCK.match(lines[k])
        if found is None:
            k += 1
            continue
        start, deep = k, len(found[1])
        parts: list[tuple[int, list[str]]] = [(k, [found[2]])]
        lines[k] = ""
        k += 1
        while k < len(lines):
            line = lines[k]
            if line.strip() and len(line) - len(line.lstrip()) <= deep:
                break
            if not line.strip():
                parts.append((k + 1, []))
            elif _OPTION.match(line) is None:
                if not any(own.strip() for own in parts[-1][1]):
                    parts[-1] = k, []  # it begins here, and not where the block does
                elif _BEGINS.match(line) and _whole(" ".join(parts[-1][1])):
                    parts.append((k, []))  # two of them, and nothing stands between
                parts[-1][1].append(line)
            lines[k] = ""
            k += 1
        for line_number, own in parts:
            text = _mended(" ".join(part.strip() for part in own).strip())
            if "=" in text:
                yield Written(text, True, False, line_number if own else start)


def _whole(text: str) -> bool:
    """Whether a text has an equation and nothing in it is left open."""
    pairs = ("{", "}"), (r"\left", r"\right"), (r"\begin", r"\end"), ("(", ")")
    even = all(text.count(a) == text.count(b) for a, b in pairs)
    return "=" in text and even and _GOES_ON.search(text) is None


def _literal(lines: list[str]) -> Iterator[Written]:
    """The lines of blocks that stay as they are, each by itself; ``lines`` loses them."""
    k = 0
    while k < len(lines):
        fence = _FENCE.match(lines[k])
        found = fence or _LITERAL.match(lines[k])
        k += 1
        if found is None:
            continue
        first, deep = k, len(found[1])
        while k < len(lines):
            line = lines[k]
            if fence is not None and _FENCE.match(line):
                break
            if fence is None and line.strip() and _indented(line) <= deep:
                break
            k += 1
        yield from _statements(lines, first, k)
        for j in range(first, k):
            lines[j] = ""
        k += fence is not None


def _statements(lines: list[str], first: int, last: int) -> Iterator[Written]:
    """The lines of a block with an equals sign, with those that go on with them."""
    own = [(k, lines[k]) for k in range(first, last) if lines[k].strip()]
    if not own:
        return
    try:
        tree = ast.parse(textwrap.dedent("\n".join(lines[first:last])))
    except (SyntaxError, ValueError):
        tree = None
    if tree is not None and any(isinstance(node, ast.If) for node in tree.body):
        yield from _in_code(tree.body, first - 1, ())
        return
    base = min(_indented(line) for _, line in own)
    conditions = any(_UNDER.match(line) for _, line in own)
    joined: list[tuple[int, int, str]] = []
    for k, line in own:
        deep, text = _indented(line), re.sub(r"\s+#.*$", "", line).strip()
        if joined and "=" not in text and not _UNDER.match(line) and deep > joined[-1][1]:
            joined[-1] = (*joined[-1][:2], f"{joined[-1][2]} {text}")
        elif text and not text.startswith("#"):
            joined.append((k, deep, text))
    for k, deep, text in joined:
        if "=" in text and not _UNDER.match(text):
            yield Written(text, False, True, k, conditions and deep > base)


def _in_code(
    body: Sequence[ast.stmt], above: int, tests: tuple[ast.expr, ...] | None
) -> Iterator[Written]:
    """The assignments of code with the condition of each; ``tests`` is None if nobody knows it."""
    for node in body:
        match node:
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                case = " and ".join(map(ast.unparse, tests or ()))
                text = f"{name} = {ast.unparse(value)}" + (f" for {case}" if case else "")
                yield Written(text, False, True, above + node.lineno, tests is None)
            case ast.If(test=test):
                then, other = _comparisons(test, True), _comparisons(test, False)
                yield from _in_code(node.body, above, _both(tests, then))
                yield from _in_code(node.orelse, above, _both(tests, other))
            case ast.For() | ast.While() | ast.With() | ast.Try():
                yield from _in_code(node.body, above, None)


def _comparisons(test: ast.expr, holds: bool) -> tuple[ast.expr, ...] | None:
    """The comparisons that all hold if a test does, or if it does not."""
    match test:
        case ast.UnaryOp(op=ast.Not(), operand=own):
            return _comparisons(own, not holds)
        case ast.BoolOp(op=op, values=values) if isinstance(op, ast.And) == holds:
            out: tuple[ast.expr, ...] | None = ()
            for value in values:
                out = _both(out, _comparisons(value, holds))
            return out
        case ast.Compare(ops=ops) if all(type(op) in _OTHER for op in ops):
            constants = [own.value for own in ast.walk(test) if isinstance(own, ast.Constant)]
            if not all(isinstance(value, int | float) for value in constants):
                return None  # a choice by name is no case of a formula
            if holds:
                return (test,)
            if len(ops) == 1:
                return (ast.Compare(test.left, [_OTHER[type(ops[0])]()], test.comparators),)
    return None


def _both(
    one: tuple[ast.expr, ...] | None, two: tuple[ast.expr, ...] | None
) -> tuple[ast.expr, ...] | None:
    return None if one is None or two is None else (*one, *two)


def _indented(line: str) -> int:
    return len(line) - len(line.lstrip())


def _without_errors(lines: list[str]) -> list[str]:
    """The lines without the section about errors: ``ValueError: If M = N = 1.``"""
    out, k = lines.copy(), 0
    while k < len(out):
        found, first = _ERRORS.match(out[k]), k
        k += 1
        if found is None:
            continue
        if found["numpy"] and not (k < len(out) and _LINE.match(out[k])):
            continue  # nothing but the word
        out[first] = ""
        while k < len(out):
            if found["numpy"]:  # up to the title of the next section
                if k + 1 < len(out) and k > first + 1 and _LINE.match(out[k + 1]):
                    break
            elif out[k].strip() and _indented(out[k]) <= len(found["deep"]):
                break
            out[k] = ""
            k += 1
    return out


def _without_sessions(lines: list[str]) -> list[str]:
    """The lines without examples: from ``>>>`` to the next empty line."""
    out, inside = [], False
    for line in lines:
        if _SESSION.match(line):
            inside = True
        elif not line.strip():
            inside = False
        out.append("" if inside else line)
    return out


def _in_text(text: str) -> Iterator[Written]:
    """Equations between words: ``The period is T = 2*pi*sqrt(a^3/mu).``"""
    end = -1
    for found in _EQUATION.finditer(text):  # b = c of a = b = c belongs to the one before
        if found.start() <= end or _BEFORE.search(text, max(end, 0), found.start()):
            continue
        last = _end_of(text, found.end())
        said = " ".join(text[found.start() : last].split())
        end = found.end()
        line = text.count("\n", 0, found.start())
        alone = _BY_ITSELF.search(text[: found.start()]) is not None
        beside = None if alone else _beside(text, found.start())
        under, mentioned = _in_a_case(text, found.start()), _MENTIONED.search(text[: found.start()])
        yield Written(said, False, True, line, under, beside, mentioned is not None)


def _end_of(text: str, start: int) -> int:
    """Where an equation of a running text can end at the latest.

    At an empty line, at the next item of a list, or where the next line begins with another one.
    A line that begins with a minus and stands deeper than the equation goes on with it.
    """
    line = text[text.rfind("\n", 0, start) + 1 : start]
    deep = len(line) - len(line.lstrip())
    stop = re.compile(rf"\n\s*\n|\n[ \t]{{0,{deep}}}[-*] |$(?!\n)").search(text, start)
    last = stop.start() if stop else len(text)
    for found in re.compile(r"\n").finditer(text, start, last):
        if _NEXT_LINE.match(text, found.end()) and not _GOES_ON.search(text, start, found.start()):
            return found.start()
    return last


def _in_a_case(text: str, start: int) -> bool:
    """Whether the words before a formula say for which inputs it is: "if x < 1 then ``y = x``"."""
    begin = max(text.rfind("\n\n", 0, start), 0)
    return _CASE_BEFORE.search(text, begin, start) is not None


def _beside(text: str, start: int) -> bool:
    """Whether neither the first paragraph nor a word such as "returns" leads to a formula.

    "with ``r = y/x``" says what a letter is, wherever that stands.
    """
    before = text[:start]
    of = _OF.search(before)
    if _WITH.search(before) or (of is not None and _VALUE.fullmatch(of[1]) is None):
        return True
    clauses = re.split(r"\n\s*\n|[.;]\s", before)
    if _RETURNED.search(clauses[-1]):
        return False
    if re.search(r"\S\s*\n\s*\n", before):
        return True
    # "The surface is S = 4 pi r^2" stands behind a first sentence about the volume
    return len(clauses) > 1 and _ITS_OWN.search(clauses[-1]) is not None
