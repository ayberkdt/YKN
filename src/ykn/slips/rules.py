"""Places where code contradicts itself, found without knowing what it is for (ADR-0057).

Nobody writes ``a.is_set() != a.is_set()`` or ``min(x - y, x - y)`` on purpose, and in
``{"mean": s["std"], "std": s["mean"]}`` one of the two is wrong whatever the numbers are. Such
slips come from copying a line and changing it, and they stay, because the code runs. Each rule
here asks a question about one of them; which answer is right only the author knows.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations, pairwise
from typing import Final

from ykn.slips.calls import Calls, as_named, crossed_at
from ykn.slips.units import angle_turned, angles_in, is_converted, terms_of, units_beside
from ykn.slips.words import Pair, are_opposites, leaves, name_of, parts, same_shape

__all__ = ["RULES", "Slip", "slips_in", "symbols_in"]

#: What each rule says about its finding.
RULES: Final[Mapping[str, str]] = {
    "same-twice": "the same thing stands on both sides",
    "same-branch": "both ways do the same",
    "asked-twice": "the second of two equal conditions is never reached",
    "crossed": "two names have got the value of each other",
    "swapped": "two arguments have the names of each other's parameter",
    "left-over": "a name was not changed where the ones beside it were",
    "old-loop": "the variable of another loop, which is over",
    "half-plane": "arctan of a quotient cannot tell opposite directions apart",
    "two-units": "two names say different units of the same thing",
    "no-radians": "sin, cos and tan take radians, and one conversion is enough",
}

_Function = ast.FunctionDef | ast.AsyncFunctionDef
#: Functions of two things for which it makes no sense that these are the same.
_OF_TWO: Final = frozenset(
    {"min", "max", "minimum", "maximum", "fmin", "fmax", "arctan2", "atan2", "cross", "subtract"}
    | {"divide", "true_divide", "isclose", "allclose", "array_equal", "logical_and", "logical_or"}
    | {"logical_xor", "copysign", "less", "greater", "equal", "not_equal", "less_equal"}
    | {"greater_equal"}
)
#: What gives something else each time that it is asked, or may do so.
_CHANGES: Final = frozenset(
    {"rand", "randn", "randint", "random", "normal", "uniform", "choice", "sample", "shuffle"}
    | {"next", "pop", "popleft", "read", "readline", "recv", "get", "time", "now", "perf_counter"}
    | {"input", "send", "integers", "standard_normal", "generate", "step", "exponential", "poisson"}
    | {"laplace", "binomial", "permutation", "uuid", "uuid4", "token"}
)


@dataclass(frozen=True, slots=True)
class Slip:
    """A question about a place in the code."""

    rule: str
    path: str
    line: int
    symbol: str
    #: What stands there, and what is asked about it.
    text: str
    why: str


def slips_in(tree: ast.Module, path: str, module: str, calls: Calls | None = None) -> list[Slip]:
    """The slips of one file, in the order of its lines.

    With ``calls`` it is known what the functions of the project take.
    """
    found: dict[tuple[str, int, str], Slip] = {}
    modules = frozenset(
        alias.asname or alias.name.partition(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    )
    for symbol, owner, node in _functions(tree, module):
        look = _Look(node, modules, Place(module, symbol, owner), calls)
        for rule, line, text, why in look.all():
            found.setdefault((rule, line, text), Slip(rule, path, line, symbol, text, why))
    return sorted(found.values(), key=lambda slip: (slip.line, slip.rule))


def symbols_in(tree: ast.Module, module: str) -> frozenset[str]:
    """The names of all functions and classes of a file, also of those inside of others."""
    return frozenset(symbol for symbol, _, _ in _functions(tree, module))


@dataclass(frozen=True, slots=True)
class Place:
    """Where a function stands: its module, its own name and the class that it is a method of."""

    module: str = ""
    symbol: str = ""
    owner: str = ""


def _functions(tree: ast.Module, module: str) -> Iterator[tuple[str, str, ast.AST]]:
    """Each function with its name and class, and the module for what stands outside of them."""
    waiting: list[tuple[str, str, ast.AST]] = [(module, "", tree)]
    while waiting:
        name, owner, node = waiting.pop()
        yield name, owner, node
        owner = name if isinstance(node, ast.ClassDef) else owner
        for child in _own(node, into=False):
            if isinstance(child, _Function | ast.ClassDef):
                waiting.append((f"{name}.{child.name}", owner, child))


def _own(node: ast.AST, *, into: bool = True) -> Iterator[ast.AST]:
    """What stands in a function, without what is in the functions and classes inside it."""
    waiting = list(ast.iter_child_nodes(node))[::-1]
    while waiting:
        own = waiting.pop()
        yield own
        if not isinstance(own, _Function | ast.ClassDef | ast.Lambda) or (
            into and isinstance(own, ast.Lambda)
        ):
            waiting.extend(list(ast.iter_child_nodes(own))[::-1])


#: What a rule finds: its name, the line, the text and the question.
_Found = tuple[str, int, str, str]


def _said(node: ast.AST, most: int = 120) -> str:
    text = " ".join(ast.unparse(node).split())
    return text if len(text) <= most else f"{text[: most - 3]}..."


def _alike(one: ast.AST, two: ast.AST) -> bool:
    return ast.dump(one) == ast.dump(two)


def _steady(node: ast.AST) -> bool:
    """Whether a piece of code gives the same if it is asked again, as far as its names say."""
    for own in ast.walk(node):
        if isinstance(own, ast.Await | ast.Yield | ast.YieldFrom | ast.NamedExpr):
            return False
        if isinstance(own, ast.Call):
            name = own.func.attr if isinstance(own.func, ast.Attribute) else _said(own.func)
            if _CHANGES.intersection(part.lower() for part in (name, *parts(name))):
                return False
    return True


def _is_number(node: ast.AST) -> bool:
    return not any(isinstance(own, ast.Name | ast.Attribute | ast.Call) for own in ast.walk(node))


def _next_question(node: ast.If | ast.IfExp) -> ast.If | ast.IfExp | None:
    """What is asked where the answer is no: ``elif``, or an ``if`` in the ``else`` of a value."""
    match node.orelse:
        case ast.IfExp() as own:
            return own
        case [ast.If(col_offset=column) as own] if column == node.col_offset:
            return own
    return None


def _ways(node: ast.If | ast.IfExp) -> list[list[str]]:
    """What is done or given on each way of a chain, the ``else`` included."""
    ways: list[ast.expr | list[ast.stmt]] = [node.body]
    while own := _next_question(node):
        node = own
        ways.append(node.body)
    parts = (way if isinstance(way, list) else [way] for way in (*ways, node.orelse))
    return [[ast.dump(own) for own in part] for part in parts]


class _Look:
    """All rules for one function."""

    def __init__(
        self,
        node: ast.AST,
        modules: frozenset[str],
        place: Place | None = None,
        calls: Calls | None = None,
    ) -> None:
        self.node, self.modules = node, modules
        self.place, self.calls = place or Place(), calls
        self.nodes = list(_own(node))

    @cached_property
    def names(self) -> Counter[str]:
        """Every name in the function, with that of its owner, and how often it stands there.

        An argument is one also where nothing uses it: then something was forgotten indeed.
        """
        own = (leaf for child in ast.iter_child_nodes(self.node) for leaf in leaves(child))
        names = Counter(leaf.whole for leaf in own if leaf.kind != "number")
        names.update(self._arguments)
        return names

    def all(self) -> Iterator[_Found]:
        yield from self.same_twice()
        yield from self.same_branch()
        yield from self.crossed()
        yield from self.swapped()
        yield from self.left_over()
        yield from self.old_loop()
        yield from self.half_plane()
        yield from self.units()

    # --- the same thing twice --------------------------------------------------------------------

    def same_twice(self) -> Iterator[_Found]:
        for node in self.nodes:
            pairs: list[tuple[ast.expr, ast.expr]] = []
            match node:
                case ast.Compare(left=left, ops=[op], comparators=[right]):
                    # x != x and float(x) == float(x) ask whether x is a number
                    if not (isinstance(op, ast.Eq | ast.NotEq) and _is_plain(left)):
                        pairs = [(left, right)]
                case ast.BinOp(left=left, op=op, right=right):
                    if isinstance(op, _TWICE_IN_VAIN) and not self._fills(node, left, op):
                        pairs = [(left, right)]
                case ast.BoolOp(values=values):
                    pairs = list(combinations(values, 2))
                case ast.Call(func=func, args=[one, two], keywords=[]):
                    if name_of(func) in _OF_TWO:
                        pairs = [(one, two)]
            for one, two in pairs:
                if _alike(one, two) and not _is_number(one) and _steady(one) and _is_open(one):
                    line = getattr(node, "lineno", 0)
                    yield "same-twice", line, _said(node), f"{_said(one, 60)} stands twice"
                    break

    def _fills(self, node: ast.BinOp, one: ast.expr, op: ast.operator) -> bool:
        """Whether an array of ones or zeros is made: ``x/x`` and ``x - x``, but not ``2*(x - x)``.

        A unit that is divided by itself says that a number has none, and the first element of an
        array less itself is a zero of its type.
        """
        around = self._parent.get(id(node))
        if isinstance(op, ast.Div) and _is_unit(one):
            return True
        if isinstance(one, ast.Subscript) and isinstance(around, ast.Assign):
            index = one.slice.elts if isinstance(one.slice, ast.Tuple) else [one.slice]
            return all(isinstance(own, ast.Constant) and own.value == 0 for own in index)
        if not isinstance(one, ast.Name) or isinstance(around, ast.Call):
            return False
        weighed = isinstance(around, ast.BinOp) and isinstance(around.op, ast.Mult | ast.Div)
        return isinstance(op, ast.Div) or not weighed

    @cached_property
    def _parent(self) -> dict[int, ast.AST]:
        return {id(own): node for node in self.nodes for own in ast.iter_child_nodes(node)}

    def same_branch(self) -> Iterator[_Found]:
        """A condition on which nothing depends, and one that was asked before.

        A last ``elif`` that does what the ``else`` does is no such thing: a known case is named
        there, and the default beside it.
        """
        questions = [node for node in self.nodes if isinstance(node, ast.If | ast.IfExp)]
        later = {id(own) for node in questions if (own := _next_question(node))}
        for node in questions:
            ways = [] if id(node) in later else _ways(node)
            alike = bool(ways) and all(way == ways[0] for way in ways)
            many = "both" if len(ways) == 2 else "all"
            if isinstance(node, ast.IfExp):
                if alike:
                    yield "same-branch", node.lineno, _said(node), f"{many} ways give the same"
                continue
            if alike and not isinstance(node.body[0], ast.Pass):
                text = f"if {_said(node.test)}"
                yield "same-branch", node.lineno, text, f"{many} ways do the same"
            asked, own = [ast.dump(node.test)], node
            while len(own.orelse) == 1 and isinstance(own.orelse[0], ast.If):
                own = own.orelse[0]
                test = ast.dump(own.test)
                if test in asked and _steady(own.test) and not _is_number(own.test):
                    why = "this was asked before, and here the answer is always no"
                    yield "asked-twice", own.lineno, f"elif {_said(own.test)}", why
                asked.append(test)

    # --- two names with the value of each other --------------------------------------------------

    def crossed(self) -> Iterator[_Found]:
        if any(map(_TURNED.match, parts(self.place.symbol.rpartition(".")[2].lower()))):
            return  # the inverse has the amplitude where the other one has the scale
        for node in self.nodes:
            pairs: list[tuple[str, ast.expr]] = []
            if isinstance(node, ast.Dict):
                pairs = [
                    (key.value, value)
                    for key, value in zip(node.keys, node.values, strict=True)
                    if isinstance(key, ast.Constant) and isinstance(key.value, str)
                ]
            elif isinstance(node, ast.Call):
                pairs = [(own.arg, own.value) for own in node.keywords if own.arg is not None]
            for (one, a), (two, b) in combinations(pairs, 2):
                if (said := _cross(one, a, two, b)) is not None:
                    yield "crossed", a.lineno, f"{one}: {_said(a, 50)}, {two}: {_said(b, 50)}", said
        for first, second, _ in self._beside():
            match first, second:
                case (
                    ast.Assign(targets=[ast.Name(id=one)], value=a),
                    ast.Assign(targets=[ast.Name(id=two)], value=b),
                ) if not _named_in(b, one) and not _named_in(a, two):
                    if (said := _cross(one, a, two, b)) is not None:
                        text = f"{_said(first, 60)}; {_said(second, 60)}"
                        yield "crossed", first.lineno, text, said

    def swapped(self) -> Iterator[_Found]:
        """``f(width, height)`` for ``def f(height, width)``."""
        if self.calls is None:
            return
        called = [node for node in self.nodes if isinstance(node, ast.Call) and len(node.args) > 1]
        local = self._arguments | self._first.keys()
        found: list[tuple[ast.Call, str, tuple[str, str]]] = []
        usual: list[tuple[str, frozenset[str]]] = []
        for node in called:
            if isinstance(node.func, ast.Name) and node.func.id in local:
                continue
            known = self.calls.takes(node.func, self.place.module, self.place.owner)
            if known is None:
                continue
            symbol, takes = known
            if (crossed := crossed_at(node.args, takes)) is not None:
                found.append((node, symbol, crossed))
            else:
                usual.append((symbol, as_named(node.args, takes)))
        turned = self._turned_around()
        for node, symbol, (one, two) in found:
            # both orders in one function, or a function that asks itself: the other way is meant
            own = symbol in (self.place.symbol, self.place.symbol.rpartition(".")[2])
            both = any(symbol == other and {one, two} <= right for other, right in usual)
            if own or both or id(node) in turned:
                continue
            why = f"{one} gets what is called {two}, and {two} what is called {one}"
            yield "swapped", node.lineno, _said(node), why

    def _turned_around(self) -> set[int]:
        """What is turned round again by what stands around it: ``-f(b, a)``, ``inv(f(b, a))``."""
        out: set[int] = set()
        for node in self.nodes:
            match node:
                case ast.UnaryOp(op=ast.USub(), operand=own):
                    out.add(id(own))
                case ast.Call(func=func, args=args):
                    if any(_TURNED.match(part) for part in (name_of(func), *parts(name_of(func)))):
                        out |= {id(own) for own in args}
                case ast.Attribute(value=own, attr=attr) if _TURNED.match(attr):
                    out.add(id(own))
        return out

    def _beside(self) -> Iterator[tuple[ast.stmt, ast.stmt, list[ast.stmt]]]:
        """Statements that stand one behind the other, with two before them and two behind."""
        inside = (own for own in self.nodes if not isinstance(own, _Function | ast.ClassDef))
        for node in (self.node, *inside):
            for name in ("body", "orelse", "finalbody"):
                block = getattr(node, name, None)
                if isinstance(block, list) and all(isinstance(own, ast.stmt) for own in block):
                    for k, (one, two) in enumerate(pairwise(block)):
                        yield one, two, block[max(k - 2, 0) : k] + block[k + 2 : k + 4]

    # --- a name that was forgotten ---------------------------------------------------------------

    def left_over(self) -> Iterator[_Found]:
        for one, two, near in self._beside():
            if isinstance(one, ast.Assign | ast.AugAssign) and type(one) is type(two):
                yield from self._left_over_in(one, two, least=0, near=near)
        inner = {
            id(part)
            for node in self.nodes
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub)
            for part in (node.left, node.right)
        }
        for node in self.nodes:
            if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Add):
                continue
            if id(node) in inner or {id(node.left), id(node.right)} & {
                id(own)
                for own in (node.left, node.right)
                if isinstance(own, ast.BinOp) and isinstance(own.op, ast.Add | ast.Sub)
            }:
                continue  # it is a part of a longer sum
            if all(isinstance(own, ast.BinOp) for own in (node.left, node.right)):
                yield from self._left_over_in(node.left, node.right, least=1)

    def _left_over_in(
        self, one: ast.AST, two: ast.AST, *, least: int, near: Sequence[ast.stmt] = ()
    ) -> Iterator[_Found]:
        """A name in a copy that is as it was; ``least`` others were changed, or 0 for statements.

        The four corners of a rectangle have each name twice: what is missing here stands in one
        of the statements that are ``near``.
        """
        if type(getattr(one, "value", one)) is not type(getattr(two, "value", two)):
            return
        pairs = same_shape(one, two, self.modules)
        if pairs is None or _the_change(pairs) is None:
            return
        others = self.names - Counter(
            leaf.whole for pair in pairs for leaf in pair if leaf.stored and leaf.kind != "number"
        )
        value = getattr(one, "value", None)
        while isinstance(value, ast.Attribute) and _root(value) in self.modules:
            value = value.value
        if isinstance(value, ast.Name | ast.Constant):
            return  # self.data = data; self.copy = data
        if isinstance(value, ast.Call) and _COPIES.intersection(parts(name_of(value.func))):
            return  # both begin as the same thing
        if not least and self._made_by(one, two):
            # the second one goes on with what the first one made, unless that was there before
            line = getattr(one, "lineno", 0)
            others = Counter(
                {n: k for n, k in others.items() if "." in n or self._is_there(n, line)}
            )
        if isinstance(value, ast.Attribute):  # m_proxy = opt.m0, and there is opt.m_proxy
            others = Counter({n: k for n, k in others.items() if "." in n})
        turned = [(b, a) for a, b in pairs]
        found = _forgotten(pairs, others, least) or _forgotten(turned, others, least, before=True)
        if found is not None:
            here, there = found
            corners = (same_shape(two, own, self.modules) for own in near)
            if any(there == b.whole for pairs in corners if pairs for _, b in pairs):
                return
            line = max(getattr(one, "lineno", 0), getattr(two, "lineno", 0))
            text = f"{_said(one, 70)}; {_said(two, 70)}"
            yield "left-over", line, text, f"{here} stands in both, and there is {there}"

    @staticmethod
    def _made_by(one: ast.AST, two: ast.AST) -> bool:
        """Whether the second of two statements works with what the first one gives a value."""
        own = {
            n.id for n in ast.walk(one) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        }
        value = getattr(two, "value", two)
        return any(isinstance(n, ast.Name) and n.id in own for n in ast.walk(value))

    def _is_there(self, name: str, line: int) -> bool:
        """Whether a name has a value before a line: as an argument, or because it got one."""
        return name in self._arguments or self._first.get(name, line) < line

    @cached_property
    def _stored(self) -> list[tuple[str, int]]:
        """Every place at which a name gets a value or loses it, with its line."""
        out: list[tuple[str, int]] = []
        for own in self.nodes:
            match own:
                case ast.Name(id=name, ctx=ast.Store() | ast.Del()):
                    out.append((name, own.lineno))
                case (
                    ast.MatchAs(name=str(name))
                    | ast.MatchStar(name=str(name))
                    | ast.MatchMapping(rest=str(name))
                    | ast.ExceptHandler(name=str(name))
                    | ast.FunctionDef(name=name)
                    | ast.AsyncFunctionDef(name=name)
                    | ast.ClassDef(name=name)
                ):
                    out.append((name, own.lineno))
                case ast.Import(names=names) | ast.ImportFrom(names=names):
                    named = (one.asname or one.name.partition(".")[0] for one in names)
                    out += [(name, own.lineno) for name in named]
        return out

    @cached_property
    def _first(self) -> dict[str, int]:
        """The first line in which each name gets a value."""
        first: dict[str, int] = {}
        for name, line in self._stored:
            first[name] = min(first.get(name, line), line)
        return first

    @cached_property
    def _arguments(self) -> frozenset[str]:
        return frozenset(own.arg for own in self.nodes if isinstance(own, ast.arg))

    # --- the variable of another loop ------------------------------------------------------------

    def old_loop(self) -> Iterator[_Found]:
        loops = [node for node in self.nodes if isinstance(node, ast.For | ast.AsyncFor)]
        stored = Counter(name for name, _ in self._stored)
        found: dict[tuple[str, int], tuple[ast.For | ast.AsyncFor, int]] = {}
        for one, two in combinations(loops, 2):
            if two.lineno <= (one.end_lineno or one.lineno) or _is_left(one):
                continue  # it is inside of the first, or the first looks for something
            own = {n.id for n in ast.walk(one.target) if isinstance(n, ast.Name)}
            read = {
                n.id: n.lineno
                for part in two.body[::-1]
                if not isinstance(part, _Function | ast.ClassDef)
                for n in (part, *_own(part))
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
            }
            for name in sorted(own - self._arguments):
                if stored[name] == 1 and name in read:
                    found[name, read[name]] = two, one.lineno  # the innermost loop comes last
        for (name, line), (loop, over) in found.items():
            why = f"{name} belongs to the loop at line {over}, which is over"
            yield "old-loop", line, f"{name} in for {_said(loop.target)}", why

    # --- angles ----------------------------------------------------------------------------------

    def half_plane(self) -> Iterator[_Found]:
        found: list[tuple[ast.Call, str]] = []
        for node in self.nodes:
            match node:
                case ast.Call(func=func, args=[ast.BinOp(op=ast.Div()) as quotient]):
                    name = name_of(func)
                    if name in ("arctan", "atan") and _is_direction(quotient.left, quotient.right):
                        found.append((node, name))
        often = Counter(ast.dump(node) for node, _ in found)
        for node, name in found:
            if often[ast.dump(node)] == 1:  # else every quarter has a line of its own
                why = f"{name}2 has the half plane that the quotient loses"
                yield "half-plane", node.lineno, _said(node), why

    # --- units -----------------------------------------------------------------------------------

    def units(self) -> Iterator[_Found]:
        inner: set[int] = set()
        said = self._angles()
        for node in self.nodes:
            if (
                isinstance(node, ast.BinOp | ast.Compare)
                and id(node) not in inner
                and (two := units_beside(node)) is not None
            ):
                why = f"{two[0]} and {two[1]} are counted differently"
                yield "two-units", node.lineno, _said(node), why
                inner |= {id(own) for own in ast.walk(node)}
            turned = angle_turned(node, said)
            if turned is not None and turned[0] not in self._converted:
                name, unit, itself = turned
                where = "as its name says" if itself else "says the docstring"
                line = getattr(node, "lineno", 0)
                yield "no-radians", line, _said(node), f"{name} is in {unit}, {where}"

    @cached_property
    def _converted(self) -> frozenset[str]:
        """Names that get a value which was turned into radians, whatever they are called."""
        given = [
            own for own in self.nodes if isinstance(own, ast.Assign) and is_converted(own.value)
        ]
        names = (name for own in given for target in own.targets for name in ast.walk(target))
        return frozenset(name.id for name in names if isinstance(name, ast.Name))

    def _angles(self) -> dict[str, tuple[str, str]]:
        """What the docstring says of arguments that keep their value."""
        if not isinstance(self.node, _Function):
            return {}
        text = ast.get_docstring(self.node, clean=False) or ""
        kept = self._arguments - self._first.keys()
        return {name: unit for name, unit in angles_in(text).items() if name in kept}


_TWICE_IN_VAIN: Final = (ast.Sub, ast.Div, ast.FloorDiv, ast.Mod, ast.BitXor)
#: What makes one number of many, which is no number if one of them is none.
_ONE_NUMBER: Final = frozenset({"sum", "mean", "max", "min", "prod", "item", "std", "var", "norm"})
#: What gives a new thing like another one.
_COPIES: Final = frozenset({"copy", "deepcopy", "clone", "like"})
_A_UNIT: Final = re.compile(r"^(?:.*unit.*|u|ureg|Q_)$", re.IGNORECASE)


def _root(node: ast.expr) -> str:
    """The first name of ``a.b.c``."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def _named_in(node: ast.AST, name: str) -> bool:
    return any(isinstance(own, ast.Name) and own.id == name for own in ast.walk(node))


def _is_plain(node: ast.expr) -> bool:
    """A quantity, also as a float, of which can be asked whether it is equal to itself."""
    if isinstance(node, ast.Call) and name_of(node.func) == "float" and len(node.args) == 1:
        node = node.args[0]
    if isinstance(node, ast.Call) and name_of(node.func) in _ONE_NUMBER:
        return True
    return isinstance(node, ast.Name | ast.Attribute | ast.Subscript)


def _is_open(node: ast.expr) -> bool:
    """Whether anything but fixed values goes in: ``f(0) == f(0)`` asks whether ``f`` is steady."""
    if not isinstance(node, ast.Call) or not (node.args or node.keywords):
        return True
    return not all(_is_number(own) for own in (*node.args, *(k.value for k in node.keywords)))


def _is_unit(node: ast.expr) -> bool:
    """``units.m**3``: one that is divided by itself says that a number has no unit."""
    names = [own.id for own in ast.walk(node) if isinstance(own, ast.Name)]
    return bool(names) and all(map(_A_UNIT.match, names))


def _is_left(loop: ast.For | ast.AsyncFor) -> bool:
    """Whether a loop can end with ``break``, and its variable is what it was looking for."""
    waiting: list[ast.AST] = [*loop.body]
    while waiting:
        own = waiting.pop()
        if isinstance(own, ast.Break):
            return True
        if not isinstance(own, ast.For | ast.AsyncFor | ast.While | _Function | ast.ClassDef):
            waiting.extend(ast.iter_child_nodes(own))
    return False


#: What says that the crossing is meant: the other way round, or the other side of a matrix.
_TURNED: Final = re.compile(
    r"^(?:T|mT|H|transpose|swapaxes|conj|inv|inver\w*|flip\w*|swap\w*|reverse\w*|mirror\w*"
    r"|adj|adjoint|dagger|dual|complement\w*|opposite)$"
)


def _of_axes(node: ast.expr) -> bool:
    """``y*w - z*v``: a number of a cross product, where the axes change places."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult | ast.Div):
        return _of_axes(node.left) or _of_axes(node.right)
    terms = [own for own in terms_of(node) if isinstance(own, ast.BinOp)]
    return sum(isinstance(own.op, ast.Mult) for own in terms) > 1


#: Words for quantities that cannot stand for each other. What changes places on purpose is of one
#: kind: two sides, two axes, a call and a put.
_KINDS: Final = {
    word: (family, k)
    for family, kinds in {
        "statistics": "mean avg average mu|std stdev stddev sigma|var variance|median|sum|count",
        "earth": "lat lats latitude latitudes|lon lons lng longitude longitudes",
        "sky": "ra|dec|az azimuth|el elevation",
    }.items()
    for k, words in enumerate(kinds.split("|"))
    for word in words.split()
}


def _of_two_kinds(one: str, two: str) -> bool:
    """``mean`` and ``std``, and neither ``left`` and ``right`` nor ``mean`` and ``average``."""
    first, second = _KINDS.get(one), _KINDS.get(two)
    return first is not None and second is not None and first[0] == second[0] and first != second


def _cross(one: str, a: ast.expr, two: str, b: ast.expr) -> str | None:
    """Whether what is called ``one`` is that of ``two`` and the other way round."""
    first, second = {*parts(one.lower())}, {*parts(two.lower())}
    here, there = first - second, second - first
    if len(here) != 1 or len(there) != 1 or not _of_two_kinds(*here, *there):
        return None
    if isinstance(a, ast.Constant | ast.Lambda) or _of_axes(a):
        return None
    pairs = same_shape(a, b)
    if pairs is None or any(_TURNED.match(x.text) for x, _ in pairs):
        return None
    in_a: set[str] = set()
    in_b: set[str] = set()
    for x, y in pairs:
        # stats["mean"] is a name, and "the mean" is a text
        name = x.kind in ("name", "attribute") or (x.kind == "text" and x.role == "place")
        if x.text != y.text and name:
            in_a |= {w.lower() for w in x.words}
            in_b |= {w.lower() for w in y.words}
    in_a, in_b = in_a - in_b, in_b - in_a
    if here <= in_b and there <= in_a and not (here & in_a or there & in_b):
        return f"{one} gets what is called {' '.join(there)}, and {two} the other"
    return None


def _the_change(pairs: Sequence[Pair]) -> tuple[str, str, int] | None:
    """The one word that is another one in a copy, what it became, and how often it was changed."""
    changed: Counter[tuple[str, str]] = Counter()
    for a, b in pairs:
        if a.text == b.text:
            continue
        one, two = a.words, b.words
        if len(one) != len(two) or a.kind != b.kind:
            return None
        if a.kind in ("name", "attribute"):
            changed.update((x, y) for x, y in zip(one, two, strict=True) if x != y)
        elif a.kind == "number":
            changed[a.text, b.text] += 0  # rows[1] beside rows[2] says nothing of the names
        if len(changed) > 1:
            return None
    if len(changed) != 1:
        return None
    (((old, new), often),) = changed.items()
    return old, new, often


def _forgotten(
    pairs: Sequence[Pair], names: Mapping[str, int], least: int, *, before: bool = False
) -> tuple[str, str] | None:
    """A name that stands in a copy as it was, where the others beside it were changed.

    ``pairs`` has the original and its copy, ``names`` the names of the function that stand
    somewhere without being given a value just here. ``least`` others were changed; for two
    statements it is 0, and only the name that gets the value may be another one: two names for
    one value are one too many, and where more was changed the rest is mostly meant to stay. Where
    the copy stands ``before`` its original it works with the values that were there then.
    """
    changed = _the_change(pairs)
    if changed is None:
        return None
    old, new, often = changed
    if any(new in a.words for a, _ in pairs if a.kind != "number"):
        return None  # it was in the first one already
    left = [a for a, b in pairs if a.text == b.text and old in a.words and a.kind != "number"]
    values = [(a, b) for a, b in pairs if not a.stored]
    alike = len(values) > 1 and all(a.text == b.text for a, b in values)
    if not left or not (alike or (least and len(left) == 1 and often >= least)):
        return None
    given = {(a if before else b).whole for a, b in pairs if a.stored}
    changing = {a.whole for a, b in pairs if a.text != b.text and not a.stored}
    for a in left:
        if a.whole in changing:
            return None  # a*a beside a*b
        if a.role in ("function", "place", "form", "owner") or a.kind == "keyword":
            return None
        alone = a.words == (old,) and len(old) > 1
        if (a.role == "reference" or alone) and are_opposites(old, new):
            return None  # (start - start0, end - start0), (l_left**right, l_right**right)
        if a.whole in given:
            return None  # it is only changed behind the copy
        words = tuple(new if word == old else word for word in a.words)
        for name in names:
            owner, _, own = name.rpartition(".")
            # exp.batch, and there is "single"
            fits = owner == a.owner or (alike and not owner and name not in given)
            if parts(own) == words and fits and name != a.whole:
                return a.whole, name
    return None


#: Two names for the sides of a right angle, the one that is divided first.
_SIDES: Final = frozenset(
    {("y", "x"), ("v", "u"), ("im", "re"), ("imag", "real"), ("sin", "cos"), ("s", "c")}
    | {("cos", "sin"), ("x", "y"), ("u", "v"), ("q", "i"), ("z", "x"), ("z", "y")}
)


def _is_direction(above: ast.expr, below: ast.expr) -> bool:
    """``y/x`` and ``coef_sin[k]/coef_cos[k]``: the same but for the two sides of an angle."""
    pairs = same_shape(above, below)
    if pairs is None:
        return False
    changed = set()
    for a, b in pairs:
        if a.text != b.text:
            one, two = a.words, b.words
            if len(one) != len(two):
                return False
            changed |= {(x.lower(), y.lower()) for x, y in zip(one, two, strict=True) if x != y}
    return len(changed) == 1 and changed <= _SIDES
