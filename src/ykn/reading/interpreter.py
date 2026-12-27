"""Reads the source of a function as the steps that it computes; runs nothing.

The syntax tree is followed as Python would follow it, with steps in place of numbers. What does
not depend on the inputs is known and decided on the spot: a loop over ``range(20)`` is followed
twenty times, ``if order == 2`` goes one way. A comparison that depends on an input goes both ways:
the function is read again from its start for the other one (:meth:`Interpreter.explore`), and each
way through it is an :class:`Outcome` with the comparisons that lead there.

Nothing is guessed. What is not read becomes :class:`~ykn.reading.values.Opaque` and carries its
reason to whatever is computed from it; where the reader takes something for granted, it says so
(:attr:`Outcome.assumed`).
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import partial
from types import EllipsisType
from typing import Any, Final, NoReturn

from ykn.catalog.calls import CallIndex, Definition, Meaning
from ykn.reading.arrays import (
    array_of,
    elementwise,
    flat,
    is_whole,
    put,
    shape_of,
    transposed,
    write,
)
from ykn.reading.values import (
    Cell,
    Closure,
    Infinite,
    Known,
    Method,
    Named,
    Opaque,
    Param,
    Real,
    Record,
    Seq,
    Unreadable,
    Value,
    leaves,
    length_unknown,
)
from ykn.rounding.program import Builder, Step, Test

__all__ = ["Interpreter", "Limits", "Outcome"]


@dataclass(frozen=True, slots=True)
class Limits:
    ways: int = 64
    steps: int = 20_000
    turns: int = 10_000
    depth: int = 24
    #: A called function with a loop that adds more steps than this stays a name in the formula.
    loop: int = 40


@dataclass(frozen=True, slots=True)
class Outcome:
    """One way through the function."""

    kind: str  # "returns" or "raises"
    tests: tuple[Test, ...]
    #: Where each of the numbers that are returned is in the value, and its step.
    results: tuple[tuple[str, int], ...] = ()
    #: The exception that is raised.
    text: str = ""
    line: int = 0
    #: Lines of the comparisons, in the order of ``tests``.
    lines: tuple[int, ...] = ()
    #: What was taken for granted on the way, with the line: a condition, a pure function.
    assumed: tuple[tuple[str, int], ...] = ()
    #: Parts of what is returned that are no number, and what they are.
    others: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class Called:
    """A call that stays a name: which function, which part of what it returns, and its arguments.

    An argument that is a number has its step under the name that the function gives it.
    """

    symbol: str
    label: str
    arguments: tuple[tuple[str, int], ...]


class _Return(Exception):
    def __init__(self, value: Value) -> None:
        self.value = value


class _Raise(Exception):
    def __init__(self, text: str, line: int) -> None:
        self.text, self.line = text, line


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Again(Exception):
    """Something was learnt that changes the reading from its start."""


@dataclass(slots=True)
class _Frame:
    """The names of one call."""

    module: str
    path: str
    names: dict[str, Value]
    owner: str | None = None
    receiver: Value | None = None
    symbol: str = ""
    top: bool = False
    #: The class in whose body an expression stands, as the default of an argument of a method.
    body_of: str | None = None


#: What gives whole numbers for whole numbers.
_STAY_WHOLE: Final[Mapping[str, Callable[[list[int]], int]]] = {
    "absolute": lambda numbers: abs(numbers[0]),
    "negate": lambda numbers: -numbers[0],
    "maximum": max,
    "minimum": min,
}
#: What stands between the brackets behind an array.
_Key = slice | int | list[int] | EllipsisType | None


class _Mask(list[int]):
    """The places at which a list of truth values says so, and how long that list is."""

    def __init__(self, truths: Sequence[bool]) -> None:
        super().__init__(i for i, holds in enumerate(truths) if holds)
        self.length = len(truths)


_FUNCTION = ast.FunctionDef | ast.AsyncFunctionDef
_LOOPS: Final = (ast.For, ast.While, ast.ListComp, ast.GeneratorExp)
#: The numbers of an array up to this length get names of their own.
_NAMED: Final = 12
_BINARY: Final[Mapping[type[ast.operator], str]] = {
    ast.Add: "add",
    ast.Sub: "subtract",
    ast.Mult: "multiply",
    ast.Div: "divide",
}
#: Decorators that leave what a function returns as it is.
_PLAIN: Final = frozenset(
    {
        "staticmethod",
        "classmethod",
        "property",
        "functools.cached_property",
        "functools.lru_cache",
        "functools.cache",
        "functools.wraps",
        "typing.override",
        "typing.final",
        "abc.abstractmethod",
        "numba.njit",
        "numba.jit",
        "numpy.vectorize",
        "jax.jit",
    }
)
_DATA_CLASSES: Final = frozenset({"dataclasses.dataclass"})
_PLAIN_BASES: Final = frozenset(
    {"object", "abc.ABC", "typing.Generic", "typing.Protocol", "typing_extensions.Protocol"}
)
_MAKERS: Final = frozenset({"__init__", "__new__"})
#: Statements whose only effect is a message.
_MESSAGES: Final = frozenset({"print", "warnings.warn"})
_IGNORED_CONTEXTS: Final = frozenset({"numpy.errstate", "warnings.catch_warnings"})


class Interpreter:
    """Follows one function; :attr:`builder` collects the steps of all its ways."""

    def __init__(
        self,
        index: CallIndex,
        *,
        inline: bool = False,
        known: Mapping[str, object] | None = None,
        free: Collection[str] = (),
        shapes: Mapping[str, Sequence[int]] | None = None,
        apart: Collection[str] = (),
        limits: Limits | None = None,
    ) -> None:
        self.index = index
        self.inline = inline
        self.known = dict(known or {})
        self.free = frozenset(free)
        self.shapes = dict(shapes or {})
        #: How long each array is that comes from outside: as it was said, or as the source takes
        #: it apart. Without a length where two places of the source do not agree.
        self.lengths = {name: tuple(shape) for name, shape in self.shapes.items()}
        self.limits = limits or Limits()
        self.builder = Builder()
        #: Called functions that stay names in the formula, with the reason.
        self.apart: dict[str, str] = dict.fromkeys(apart, "asked for")
        self._shape_of: dict[str, tuple[str, ...]] = {}
        #: The steps that are results of such functions.
        self.called: dict[int, Called] = {}
        #: Arguments that were given the value of their default, and that value.
        self.defaults: dict[str, str] = {}
        #: Where a step first appears, and the name that the source gives to its result.
        self.lines: dict[int, int] = {}
        self.names: dict[int, str] = {}
        self.read: dict[str, Definition] = {}
        self._whole_defaults: dict[str, int] = {}
        self._globals: dict[str, Value] = {}
        # Of the way that is being followed:
        self._plan: tuple[bool, ...] = ()
        self._taken: list[bool] = []
        self._tests: list[Test] = []
        self._test_lines: list[int] = []
        self._assumed: dict[tuple[str, int], None] = {}
        self._stack: list[str] = []
        self._line = 0
        self._turns = 0
        self._fields: dict[str, Value] = {}

    # --- every way through the function ----------------------------------------------------------

    def explore(self, symbol: str) -> list[Outcome]:
        """The ways through ``symbol``, in the order in which the source has them."""
        for _ in range(50):
            try:
                return self._explore(symbol)
            except _Again:
                continue
        raise Unreadable("the function could not be read in fifty attempts")  # pragma: no cover

    def _explore(self, symbol: str) -> list[Outcome]:
        out: list[Outcome] = []
        pending: list[tuple[bool, ...]] = [()]
        while pending:
            self._plan = pending.pop()
            self._taken, self._tests, self._test_lines = [], [], []
            self._assumed, self._stack, self._line, self._turns = {}, [], 0, 0
            self._fields = {}
            out.append(self._follow(symbol))
            # The other way of every comparison that this run was the first to meet.
            for k in range(len(self._plan), len(self._taken)):
                pending.append((*self._taken[:k], not self._taken[k]))
            if len(out) + len(pending) > self.limits.ways:
                raise Unreadable(
                    f"more than {self.limits.ways} ways through the function", self._line
                )
        return out

    def _follow(self, symbol: str) -> Outcome:
        definition = self._defined(symbol)
        node = definition.nodes[0]
        assert isinstance(node, _FUNCTION)
        frame = _Frame(definition.module, definition.path, {}, definition.owner, symbol=symbol)
        frame.top = True
        self._decorators(node, frame)
        self._stack.append(symbol)
        values = self._arguments(node, frame)
        kind, text, line, results = "returns", "", 0, []
        others: list[tuple[str, str]] = []
        try:
            value = self._body(node, frame, values)
            parts = list(leaves(value))
            for label, leaf in parts:
                word = _word(leaf)
                if word and len(parts) > 1:
                    others.append((label, word))
                    continue
                try:
                    results.append((label, self._result(leaf, node)))
                except Unreadable as exc:
                    if len(parts) == 1:
                        raise
                    others.append((label, f"not read: {exc.reason} (line {exc.line})"))
            if parts and not results:
                raise Unreadable("it returns no number", node.lineno)
        except _Raise as exc:
            kind, text, line, results = "raises", exc.text, exc.line, []
        return Outcome(
            kind,
            tuple(self._tests),
            tuple(results),
            text,
            line,
            tuple(self._test_lines),
            tuple(self._assumed),
            tuple(others),
        )

    def _result(self, value: Value, node: _FUNCTION) -> int:
        if isinstance(value, Known) and value.value is None:
            raise Unreadable("it returns nothing", node.lineno)
        return self.real(value)

    def _defined(self, symbol: str) -> Definition:
        found = self.index.definition(symbol)
        if found is None:
            raise Unreadable(f"{symbol} is not found in the source roots")
        if found.kind not in ("function", "method"):
            raise Unreadable(f"{symbol} is not a function")
        node = found.nodes[0]
        if isinstance(node, ast.AsyncFunctionDef):
            raise Unreadable("an async function is not read", node.lineno, found.path)
        if any(isinstance(n, ast.Yield | ast.YieldFrom) for n in _own_nodes(node)):
            raise Unreadable("a generator is not read", node.lineno, found.path)
        self.read[symbol] = found
        return found

    def _arguments(self, node: _FUNCTION, frame: _Frame) -> dict[str, Value]:
        """The arguments of the function that is asked about: inputs, unless a value is set."""
        spec = node.args
        if spec.vararg or spec.kwarg:
            starred = spec.vararg or spec.kwarg
            assert starred is not None
            if any(isinstance(n, ast.Name) and n.id == starred.arg for n in _own_nodes(node)):
                raise Unreadable(f"it takes any number of arguments ({starred.arg})", node.lineno)
        names = [a.arg for a in (*spec.posonlyargs, *spec.args, *spec.kwonlyargs)]
        defaults = _defaults(spec)
        self._whole_defaults = {
            name: node.value
            for name, node in defaults.items()
            if isinstance(node, ast.Constant)
            and type(node.value) is int
            and name not in self.free
            and name not in self.known
        }
        out: dict[str, Value] = {}
        for k, name in enumerate(names):
            if k == 0 and frame.owner is not None and not _has(node, "staticmethod"):
                owner = f"{frame.module}.{frame.owner}"
                on_class = _has(node, "classmethod")
                out[name] = Named("project", owner) if on_class else Param(name, owner)
                frame.receiver = out[name]
            elif name in self.known:
                out[name] = _constant(self.known[name])
            elif name in self.shapes:
                out[name] = self._array_input(name, self.shapes[name])
            elif name in defaults and name not in self.free and _is_switch(defaults[name]):
                default = defaults[name]
                assert isinstance(default, ast.Constant)
                self.defaults[name] = repr(default.value)
                out[name] = Known(default.value)
            else:
                out[name] = Param(name)
        return out

    def default_numbers(self, symbol: str) -> dict[str, Fraction]:
        """The arguments of a function whose default is a number, with that number."""
        definition = self._defined(symbol)
        node = definition.nodes[0]
        assert isinstance(node, _FUNCTION)
        frame = _Frame(definition.module, definition.path, {})
        if definition.owner is not None:
            frame.body_of = f"{definition.module}.{definition.owner}"
        out = {}
        for name, default in _defaults(node.args).items():
            exact = self.exact(self._quietly(default, frame))
            if exact is not None:
                out[name] = exact
        return out

    def _field(self, name: str) -> Value:
        """An attribute of something from outside, ``self.r``: the same array every time."""
        if name not in self.shapes:
            return Param(name)
        if name not in self._fields:
            self._fields[name] = self._array_input(name, self.shapes[name])
        return self._fields[name]

    def _array_input(self, name: str, shape: Sequence[int]) -> Value:
        if not shape:
            return Param(name)
        items = [self._array_input(f"{name}[{i}]", shape[1:]) for i in range(shape[0])]
        return Seq(items, "array")

    def _decorators(self, node: _FUNCTION, frame: _Frame) -> None:
        for decorator in node.decorator_list:
            name = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(name, ast.Attribute) and name.attr in ("setter", "getter", "deleter"):
                continue
            value = self._quietly(name, frame)
            if isinstance(value, Named) and (
                value.name in _PLAIN
                or self.index.is_declaration(value.name)
                or self._hands_back(value, called=isinstance(decorator, ast.Call))
            ):
                continue
            raise Unreadable(
                f"the decorator {ast.unparse(name)} may change what the function returns",
                node.lineno,
                frame.path,
            )

    def _hands_back(self, decorator: Named, *, called: bool) -> bool:
        """A decorator of the project whose source shows that it returns what it is given."""
        # The project's own copy of the declaring decorators counts as external for the closure.
        found = self.index.definition(decorator.name)
        node = found.nodes[0] if found is not None and found.kind == "function" else None
        if found is None or not isinstance(node, ast.FunctionDef):
            return False
        if called:  # ``@mark("x")``: the call returns the decorator
            inner = {s.name: s for s in node.body if isinstance(s, ast.FunctionDef)}
            returned = [n.value for n in _own_nodes(node) if isinstance(n, ast.Return)]
            names = {r.id for r in returned if isinstance(r, ast.Name)}
            if len(names) != 1 or len(names) != len({ast.dump(r) for r in returned if r}):
                return False
            chosen = inner.get(names.pop())
            return chosen is not None and self._returns_its_argument(chosen, found.module)
        return self._returns_its_argument(node, found.module)

    def _returns_its_argument(self, node: ast.FunctionDef, module: str, depth: int = 0) -> bool:
        """Every ``return`` gives the first argument, or a function that does the same with it."""
        places = [*node.args.posonlyargs, *node.args.args]
        if not places or depth > 4:
            return False
        name = places[0].arg
        if any(
            isinstance(n, ast.Name) and n.id == name and not isinstance(n.ctx, ast.Load)
            for n in ast.walk(node)
        ):
            return False

        def same(value: ast.expr | None) -> bool:
            if isinstance(value, ast.Name):
                return value.id == name
            if not isinstance(value, ast.Call) or not value.args or not same(value.args[0]):
                return False
            if not isinstance(value.func, ast.Name):
                return False
            found = self.index.definition(f"{module}.{value.func.id}")
            other = found.nodes[0] if found is not None else None
            return isinstance(other, ast.FunctionDef) and self._returns_its_argument(
                other, module, depth + 1
            )

        returned = [n.value for n in _own_nodes(node) if isinstance(n, ast.Return)]
        return bool(returned) and all(map(same, returned))

    # --- numbers --------------------------------------------------------------------------------

    def step(self, op: str, *args: int) -> Real:
        """The step of an operation; operations on short whole numbers are carried out."""
        steps = self.builder.steps
        if op in _FOLDS and all(steps[a].op == "number" and not steps[a].name for a in args):
            exact = _FOLDS[op](*(steps[a].value for a in args))
            if exact is not None and _is_float(exact):
                return self._new(self.builder.number(exact))
        if len(steps) > self.limits.steps:
            raise Unreadable(f"more than {self.limits.steps} operations", self._line)
        return self._new(self.builder.apply(op, *args))

    def _new(self, step: int) -> Real:
        self.lines.setdefault(step, self._line)
        return Real(step)

    def number(self, value: Fraction | int, name: str = "") -> Real:
        return self._new(self.builder.number(value, name))

    def power(self, base: int, exponent: Fraction | int) -> Real:
        return self._new(self.builder.power(base, exponent))

    def constant(self, name: str) -> Real:
        return self._new(self.builder.constant(name))

    def real(self, value: Value) -> int:
        """The step of a value that is used as a number."""
        if isinstance(value, Real):
            return value.step
        if isinstance(value, Param):
            return self._new(self.builder.input(value.name)).step
        if isinstance(value, Known):
            if isinstance(value.value, bool | int):
                return self.number(int(value.value)).step
            if isinstance(value.value, float | Fraction):
                return self.number(Fraction(value.value)).step
            raise Unreadable(f"{value.value!r} is used as a number", self._line)
        if isinstance(value, Opaque):
            raise Unreadable(value.reason, value.line, value.path, value.array)
        if isinstance(value, Seq):
            raise Unreadable("a sequence is used as a number", self._line)
        if isinstance(value, Infinite):
            raise Unreadable("infinity is used as a number", self._line)
        raise Unreadable("something that is no number is used as one", self._line)

    def exact(self, value: Value) -> Fraction | None:
        """The value of a number that does not depend on the inputs."""
        if isinstance(value, Known) and isinstance(value.value, int | float | Fraction):
            return Fraction(value.value)
        if isinstance(value, Real):
            step = self.builder.steps[value.step]
            return step.value if step.op == "number" else None
        return None

    def whole(self, value: Value) -> int | None:
        """A whole number that is known, as an index or a number of turns needs it."""
        if isinstance(value, Known) and isinstance(value.value, int):
            return int(value.value)
        return None

    def settle(self, value: Value) -> int | None:
        """The same where only a whole number will do: an argument is given its default then.

        The function is read again from its start, so that the argument has the value everywhere.
        """
        inputs = {value.name} if isinstance(value, Param) else set()
        if isinstance(value, Real):
            steps = self.builder.steps
            reached = [value.step]
            for i in reached:
                reached.extend(a for a in steps[i].args if a not in reached)
            inputs = {steps[i].name for i in reached if steps[i].op == "input"}
        if inputs and inputs <= set(self._whole_defaults):
            for name in inputs:
                self.known[name] = self._whole_defaults[name]
                self.defaults[name] = repr(self.known[name])
            raise _Again
        return self.whole(value)

    def arithmetic(self, op: str, a: Value, b: Value) -> Value:
        """``a op b`` for numbers and arrays, element by element."""
        for side in (a, b):
            if isinstance(side, Opaque):
                return side
        x, y = self.whole(a), self.whole(b)
        if x is not None and y is not None and op != "divide":
            return Known(x + y if op == "add" else x - y if op == "subtract" else x * y)
        if isinstance(a, Seq) or isinstance(b, Seq):
            return self._on_sequences(op, a, b)
        return self.step(op, self.real(a), self.real(b))

    def _on_sequences(self, op: str, a: Value, b: Value) -> Value:
        lists = [s for s in (a, b) if isinstance(s, Seq)]
        if all(s.kind != "array" for s in lists):
            if op == "add" and isinstance(a, Seq) and isinstance(b, Seq) and a.kind == b.kind:
                return Seq([*a.items, *b.items], a.kind)
            count = self.whole(b if isinstance(a, Seq) else a)
            if op == "multiply" and count is not None and len(lists) == 1:
                return Seq(lists[0].items * max(count, 0), lists[0].kind)
            raise Unreadable("lists are combined in a way that is not read", self._line)
        whole = op != "divide" and is_whole(a) and is_whole(b)

        def run(x: Value, y: Value) -> Value:
            return self.arithmetic(op, x, y)

        return elementwise(run, (a, b), self._line, whole=whole)

    def each(self, op: str, *values: Value) -> Value:
        """A function of numbers, applied element by element to arrays."""
        for value in values:
            if isinstance(value, Opaque):
                return value
        if any(isinstance(v, Seq) for v in values):
            whole = op in _STAY_WHOLE and all(map(is_whole, values))
            return elementwise(lambda *own: self.each(op, *own), values, self._line, whole=whole)
        known = [self.whole(v) for v in values]
        numbers = [n for n in known if n is not None]
        if op in _STAY_WHOLE and len(numbers) == len(known):
            return Known(_STAY_WHOLE[op](numbers))
        return self.step(op, *(self.real(v) for v in values))

    def raise_to(self, base: Value, exponent: Value) -> Value:
        if isinstance(base, Opaque):
            return base
        if isinstance(exponent, Opaque):
            return exponent
        if isinstance(base, Seq) or isinstance(exponent, Seq):
            whole = is_whole(base) and is_whole(exponent)
            if whole and any((self.whole(n) or 0) < 0 for n in flat(exponent)):
                raise Unreadable(
                    "an array of whole numbers is raised to a negative one", self._line
                )
            return elementwise(self.raise_to, (base, exponent), self._line, whole=whole)
        x, n = self.whole(base), self.whole(exponent)
        if x is not None and n is not None and 0 <= n <= 4096 and abs(x).bit_length() * n < 20_000:
            return Known(x**n)
        known = self.exact(exponent)
        if known is not None and _is_float(known) and abs(known) <= 64:
            return self.power(self.real(base), known)
        return self.step("raise", self.real(base), self.real(exponent))

    # --- comparisons ----------------------------------------------------------------------------

    def decide(self, relation: str, left: int, right: int) -> bool:
        """Whether ``left < right`` or ``left = right`` holds on this way."""
        steps = self.builder.steps
        a, b = steps[left], steps[right]
        if a.op == b.op == "number" and a.value is not None and b.value is not None:
            x, y = float(a.value), float(b.value)
            return x < y if relation == "<" else x == y
        if left == right:
            return relation == "="
        for test in self._tests:
            found = _implied(test, relation, left, right)
            if found is not None:
                return found
        k = len(self._taken)
        if k >= self.limits.ways:
            raise Unreadable(
                f"more than {self.limits.ways} comparisons of what depends on the inputs one "
                "after the other, as in a loop that turns until something is small enough",
                self._line,
            )
        holds = self._plan[k] if k < len(self._plan) else True
        self._taken.append(holds)
        self._tests.append(Test(relation, left, right, holds))
        self._test_lines.append(self._line)
        return holds

    def truth(self, value: Value) -> bool:
        if isinstance(value, Known):
            return bool(value.value)
        if isinstance(value, Seq) and value.kind != "array":
            return bool(value.items)
        if isinstance(value, Real | Param):
            return not self.decide("=", self.real(value), self.number(0).step)
        if isinstance(value, Opaque):
            raise Unreadable(value.reason, value.line, value.path, value.array)
        if isinstance(value, Named | Method | Closure | Record | Infinite):
            return True
        raise Unreadable("a condition on an array is not read", self._line)

    def compare(self, op: ast.cmpop, a: Value, b: Value) -> bool:
        if isinstance(op, ast.Is | ast.IsNot):
            same = isinstance(a, Known) and isinstance(b, Known) and a.value is b.value
            unsure = isinstance(a, Opaque) or isinstance(b, Opaque)
            if unsure:
                raise Unreadable("a comparison with something that is not read", self._line)
            return (same or self._same_name(a, b)) == isinstance(op, ast.Is)
        if isinstance(op, ast.In | ast.NotIn):
            return self._contains(b, a) == isinstance(op, ast.In)
        if isinstance(a, Known) and isinstance(b, Known) and not _numbers(a, b):
            if isinstance(op, ast.Eq | ast.NotEq):
                return (a.value == b.value) == isinstance(op, ast.Eq)
            raise Unreadable("texts are compared by order", self._line)
        if isinstance(a, Infinite) or isinstance(b, Infinite):
            return self._by_rank(op, a, b)
        if isinstance(op, ast.Eq | ast.NotEq):
            if isinstance(a, Named) or isinstance(b, Named):
                return self._same_name(a, b) == isinstance(op, ast.Eq)
            equal = self._same(a, b)
            if equal is not None:
                return equal == isinstance(op, ast.Eq)
        x, y = self.real(a), self.real(b)
        match op:
            case ast.Lt():
                return self.decide("<", x, y)
            case ast.Gt():
                return self.decide("<", y, x)
            case ast.LtE():
                return not self.decide("<", y, x)
            case ast.GtE():
                return not self.decide("<", x, y)
            case ast.Eq():
                return self.decide("=", x, y)
            case _:
                return not self.decide("=", x, y)

    def _same_name(self, a: Value, b: Value) -> bool:
        """Whether two values are the same function or class."""
        return isinstance(a, Named) and isinstance(b, Named) and a == b

    def _by_rank(self, op: ast.cmpop, a: Value, b: Value) -> bool:
        """A comparison with infinity, which is settled as soon as the other side is a number."""
        ranks = []
        for side in (a, b):
            if isinstance(side, Infinite):
                ranks.append(side.sign)
                continue
            self.real(side)
            self.assume("every number is finite")
            ranks.append(0)
        x, y = ranks
        return {
            ast.Lt: x < y,
            ast.LtE: x <= y,
            ast.Gt: x > y,
            ast.GtE: x >= y,
            ast.Eq: x == y,
            ast.NotEq: x != y,
        }[type(op)]

    def _same(self, a: Value, b: Value) -> bool | None:
        """Whether two values that are not both numbers are equal; ``None`` for numbers."""
        for one, other in ((a, b), (b, a)):
            text = isinstance(one, Known) and not isinstance(one.value, bool | int | float)
            if text and isinstance(other, Real | Param):
                return False  # a number is no text and no None
        if not isinstance(a, Seq) or not isinstance(b, Seq) or "array" in (a.kind, b.kind):
            return None
        pairs = zip(a.items, b.items, strict=False)
        return len(a.items) == len(b.items) and all(self.compare(ast.Eq(), x, y) for x, y in pairs)

    def _contains(self, box: Value, item: Value) -> bool:
        if isinstance(box, Record):
            return isinstance(item, Known) and item.value in box.fields
        if isinstance(box, Known) and isinstance(item, Known) and isinstance(box.value, str):
            return isinstance(item.value, str) and item.value in box.value
        if isinstance(box, Seq) and box.kind != "array":
            return any(self.compare(ast.Eq(), item, other) for other in box.items)
        raise Unreadable("a membership that is not read", self._line)

    # --- calls ----------------------------------------------------------------------------------

    def call(self, function: Value, args: list[Value], keywords: dict[str, Value]) -> Value:
        """What a call returns."""
        from ykn.reading import library

        if isinstance(function, Opaque):
            return function
        if isinstance(function, Named) and function.kind in ("external", "builtin"):
            return library.call(self, function, args, keywords)
        if isinstance(function, Named) and function.kind == "project":
            return self._call_project(function.name, args, keywords)
        if isinstance(function, Method):
            args = [function.receiver, *args]
            if self.index.definition(function.symbol) is None:  # a method of an array
                return library.call(self, Named("external", function.symbol), args, keywords)
            return self._call_project(function.symbol, args, keywords)
        if isinstance(function, Closure):
            return self._call_closure(function, args, keywords)
        if isinstance(function, Param):
            return self._apart_call(function.name, args, keywords, "")
        raise Unreadable("a call of something that is no function", self._line)

    def _call_project(self, symbol: str, args: list[Value], keywords: dict[str, Value]) -> Value:
        found = self.index.definition(symbol)
        if found is None:
            return Opaque(f"{symbol} is not found", self._line)
        if found.kind == "class":
            return self._construct(found, args, keywords)
        if found.kind == "global":
            return self.call(self._global(symbol), args, keywords)
        if symbol in self.apart:
            return self._apart_call(symbol, args, keywords, self.apart[symbol])
        if symbol in self._stack:
            return self._keep_apart(symbol, "it calls itself")
        if len(self._stack) >= self.limits.depth:
            raise Unreadable(f"calls go deeper than {self.limits.depth}", self._line)
        line, before = self._line, len(self.builder.steps)
        try:
            definition = self._defined(symbol)
            node = definition.nodes[0]
            assert isinstance(node, _FUNCTION)
            frame = _Frame(definition.module, definition.path, {}, definition.owner, symbol=symbol)
            self._decorators(node, frame)
            if definition.owner is not None and args:
                frame.receiver = args[0]
            bound = self._bind(node.args, args, keywords, frame, node.name)
        except Unreadable as exc:
            return self._keep_apart(symbol, exc.reason)
        self._stack.append(symbol)
        try:
            value = self._body(node, frame, bound)
            if isinstance(value, Opaque):  # a part that is not read matters where it is used
                raise Unreadable(value.reason, value.line, value.path, value.array)
        except Unreadable as exc:
            where = f" ({exc.path or definition.path}:{exc.line})" if exc.line else ""
            return self._keep_apart(symbol, exc.reason + where)
        finally:
            self._stack.pop()
            self._line = line
        long = len(self.builder.steps) - before > self.limits.loop
        if long and not self.inline and any(isinstance(n, _LOOPS) for n in _own_nodes(node)):
            self._shape_of[symbol] = tuple(label for label, _ in leaves(value))
            return self._keep_apart(symbol, f"its loop at line {_loop_line(node)}")
        return value

    def _keep_apart(self, symbol: str, reason: str) -> NoReturn:
        """The function stays a name; what was read so far may have followed it, so start again."""
        self.apart[symbol] = reason
        raise _Again

    def _apart_call(
        self, name: str, args: list[Value], keywords: dict[str, Value], reason: str
    ) -> Value:
        """A function of its arguments that is not looked into."""
        steps: list[int] = []
        words: list[str] = []
        places = self._parameters(name)
        given: list[tuple[str, int]] = []
        for k, (key, value) in enumerate([*(("", a) for a in args), *keywords.items()]):
            own = key or (places[k] if k < len(places) else f"argument {k + 1}")
            for label, leaf in leaves(value):
                if isinstance(leaf, Real | Param) or self.exact(leaf) is not None:
                    if isinstance(leaf, Param) and leaf.kind is not None:
                        words.append(leaf.name)
                        continue
                    steps.append(self.real(leaf))
                    given.append((own + label, steps[-1]))
                    words.append(f"{key}=·" if key else "·")
                elif isinstance(leaf, Known):
                    words.append(f"{key}={leaf.value!r}" if key else repr(leaf.value))
                elif isinstance(leaf, Named | Method | Closure):
                    words.append(getattr(leaf, "name", None) or getattr(leaf, "symbol", "function"))
                else:
                    return leaf if isinstance(leaf, Opaque) else Opaque("a call", self._line)
        plain = all(word == "·" for word in words)
        title = name if plain else f"{name}({', '.join(words)})"
        self.assume(f"{name} returns the same for the same arguments")
        if any(isinstance(value, Seq) for value in (*args, *keywords.values())):
            self.assume(f"{name} does not change what it is given")
        shape = self._shape_of.get(name, ("",))
        out: list[Value] = []
        for label in shape:
            step = self.builder.add(Step("call", tuple(steps), name=title + label))
            self.called[step] = Called(name, label, tuple(given))
            out.append(self._new(step))
        return out[0] if shape == ("",) else Seq(out, "tuple")

    def _parameters(self, symbol: str) -> list[str]:
        """The names of the arguments of a function of the project, in their order."""
        found = self.index.definition(symbol)
        if found is None or found.kind not in ("function", "method"):
            return []
        node = found.nodes[0]
        assert isinstance(node, _FUNCTION)
        return [a.arg for a in (*node.args.posonlyargs, *node.args.args)]

    def assume(self, text: str) -> None:
        """Something that is taken for granted and that the reader of the answer should know."""
        self._assumed.setdefault((text, self._line))

    def _call_closure(
        self, function: Closure, args: list[Value], keywords: dict[str, Value]
    ) -> Value:
        if len(self._stack) >= self.limits.depth:
            raise Unreadable(f"calls go deeper than {self.limits.depth}", self._line)
        frame = _Frame(function.module, function.path, {})
        line = self._line
        outer = dict(function.names)
        node = function.node
        name = "lambda" if isinstance(node, ast.Lambda) else node.name
        frame.names = outer
        bound = self._bind(node.args, args, keywords, frame, name)
        self._stack.append(f"<{name}>")
        try:
            if isinstance(node, ast.Lambda):
                frame.names = {**outer, **bound}
                return self.value(node.body, frame)
            return self._body(node, frame, {**outer, **bound})
        finally:
            self._stack.pop()
            self._line = line

    def _bind(
        self,
        spec: ast.arguments,
        args: list[Value],
        keywords: dict[str, Value],
        frame: _Frame,
        name: str,
    ) -> dict[str, Value]:
        """The arguments of a call, by name, with the defaults of those that are not given."""
        places = [a.arg for a in (*spec.posonlyargs, *spec.args)]
        out: dict[str, Value] = dict(zip(places, args, strict=False))
        if len(args) > len(places):
            if spec.vararg is None:
                raise Unreadable(f"{name} is called with too many arguments", self._line)
            out[spec.vararg.arg] = Seq(args[len(places) :], "tuple")
        elif spec.vararg is not None:
            out[spec.vararg.arg] = Seq([], "tuple")
        every = {*places, *(a.arg for a in spec.kwonlyargs)}
        extra = {key: value for key, value in keywords.items() if key not in every}
        if extra and spec.kwarg is None:
            raise Unreadable(f"{name} has no argument {next(iter(extra))}", self._line)
        out.update({key: value for key, value in keywords.items() if key in every})
        if spec.kwarg is not None:
            out[spec.kwarg.arg] = Record(extra)
        around = replace(frame, body_of=f"{frame.module}.{frame.owner}" if frame.owner else None)
        for key, default in _defaults(spec).items():
            if key not in out:
                out[key] = self.value(default, around)
        missing = [key for key in every if key not in out]
        if missing:
            raise Unreadable(f"{name} is called without {sorted(missing)[0]}", self._line)
        return out

    def _construct(self, found: Definition, args: list[Value], keywords: dict[str, Value]) -> Value:
        """An object of a class of the project: a data class, a named tuple, or its ``__init__``."""
        plan = self._plan_of(found)
        if isinstance(plan, str):
            return Opaque(f"{found.symbol} is a class that is not read: {plan}", self._line)
        self.read[found.symbol] = found
        made = Record({}, found.symbol)
        if plan is None:  # it has an __init__ of its own
            start = self.index.member(found.symbol, "__init__")
            self._method_of(start.name, made, args, keywords)
            return made
        given = dict(zip((name for name, _, own in plan if own), args, strict=False))
        if len(args) > len(given) or set(given) & set(keywords):
            raise Unreadable(f"{found.symbol} is made with too many values", self._line)
        given |= keywords
        frame = _Frame(found.module, found.path, {}, body_of=found.symbol)
        for name, default, own in plan:
            if name in given and own:
                made.fields[name] = given.pop(name)
            elif default is None:
                return Opaque(f"{found.symbol} is made without {name}", self._line)
            else:
                value = self._default_of_field(default, frame)
                if value is not None:
                    made.fields[name] = value
        if given:
            raise Unreadable(f"{found.symbol} has no field {next(iter(given))}", self._line)
        after = self.index.member(found.symbol, "__post_init__")
        if after.kind == "project":
            self._method_of(after.name, made, [], {})
        return made

    def _method_of(
        self, symbol: str, receiver: Record, args: list[Value], keywords: dict[str, Value]
    ) -> None:
        """Run what sets an object up. If that is not read, nothing is known about the object."""
        definition = self._defined(symbol)
        node = definition.nodes[0]
        assert isinstance(node, _FUNCTION)
        if len(self._stack) >= self.limits.depth or symbol in self._stack:
            raise Unreadable(f"calls go deeper than {self.limits.depth}", self._line)
        frame = _Frame(definition.module, definition.path, {}, definition.owner, symbol=symbol)
        frame.receiver = receiver
        bound = self._bind(node.args, [receiver, *args], keywords, frame, node.name)
        line = self._line
        self._stack.append(symbol)
        try:
            self._body(node, frame, bound)
        except Unreadable as exc:
            path = exc.path or definition.path
            raise Unreadable(exc.reason, exc.line, path, exc.array) from None
        finally:
            self._stack.pop()
            self._line = line

    def _plan_of(
        self, found: Definition, depth: int = 0
    ) -> list[tuple[str, ast.expr | None, bool]] | str | None:
        """The fields of a data class in order, each with its default and whether it is an argument.

        ``None`` for a class with an ``__init__``, and a text for one that is not read.
        """
        node = found.nodes[0]
        assert isinstance(node, ast.ClassDef)
        frame = _Frame(found.module, found.path, {})
        marks = [d.func if isinstance(d, ast.Call) else d for d in node.decorator_list]
        named = [self._quietly(mark, frame) for mark in marks]
        marked = any(isinstance(v, Named) and v.name in _DATA_CLASSES for v in named)
        out: dict[str, tuple[str, ast.expr | None, bool]] = {}
        inherited = False
        for base in node.bases:
            inner = base.value if isinstance(base, ast.Subscript) else base
            value = self._quietly(inner, frame)
            if not isinstance(value, Named):
                return f"its base {ast.unparse(base)} is not known"
            if value.name == "typing.NamedTuple":
                marked = True
            elif value.kind == "project" and depth < 8:
                definition = self.index.definition(value.name)
                if definition is None or definition.kind != "class":
                    return f"its base {value.name} is not a class"
                plan = self._plan_of(definition, depth + 1)
                if isinstance(plan, str):
                    return plan
                inherited |= plan is not None
                out |= {name: (name, default, own) for name, default, own in plan or ()}
            elif value.name not in _PLAIN_BASES:
                return f"its base is {value.name}"
        if any(isinstance(s, ast.FunctionDef) and s.name in _MAKERS for s in node.body):
            return None if not marked else "it is a data class with an __init__ of its own"
        if not marked:
            return [*out.values()] if inherited else self._bare(found)
        for statement in node.body:
            if not isinstance(statement, ast.AnnAssign):
                continue
            kind = ast.unparse(statement.annotation)
            if isinstance(statement.target, ast.Name) and "ClassVar" not in kind:
                name = statement.target.id
                default = statement.value
                own = "InitVar" not in kind and not _is_no_argument(default)
                if "InitVar" in kind or kind.endswith("KW_ONLY"):
                    return f"its field {name} is of a kind that is not read"
                out[name] = (name, default, own)
        return [*out.values()]

    def _bare(self, found: Definition) -> list[tuple[str, ast.expr | None, bool]] | None:
        """A class without fields of its own: with an inherited ``__init__``, or without any."""
        return None if self.index.member(found.symbol, "__init__").kind == "project" else []

    def _default_of_field(self, node: ast.expr, frame: _Frame) -> Value | None:
        """The value of a field that is not given; ``None`` for one that is set later."""
        if isinstance(node, ast.Call) and ast.unparse(node.func).rpartition(".")[2] == "field":
            parts = {k.arg: k.value for k in node.keywords}
            if "default" in parts:
                return self.value(parts["default"], frame)
            if "default_factory" in parts:
                return self.call(self.value(parts["default_factory"], frame), [], {})
            return None
        return self.value(node, frame)

    # --- names ----------------------------------------------------------------------------------

    def _name(self, name: str, frame: _Frame) -> Value:
        if name in frame.names:
            return frame.names[name]
        if frame.body_of is not None:
            value = self._class_value(frame.body_of, name)
            if value is not None:
                return value
        return self._meant(self.index.meaning(frame.module, name), frame)

    def _meant(self, meaning: Meaning, frame: _Frame) -> Value:
        if meaning.kind == "unknown":
            return Opaque(meaning.name, self._line, frame.path)
        if meaning.kind == "project":
            found = self.index.definition(meaning.name)
            if found is not None and found.kind == "global":
                return self._global(meaning.name)
        if meaning.kind == "external":
            from ykn.reading import library

            value = library.constant(self, meaning.name)
            if value is not None:
                return value
        return Named(meaning.kind, meaning.name)

    def _global(self, symbol: str) -> Value:
        """A value at the top of a module: a number keeps its name."""
        if symbol in self._globals:
            return self._globals[symbol]
        found = self.index.definition(symbol)
        assert found is not None
        last = symbol.rpartition(".")[2]
        self._globals[symbol] = Opaque(f"{last} is defined by itself", self._line)
        value = self._assigned(found.nodes, last, _Frame(found.module, found.path, {}))
        exact = self.exact(value)
        if exact is not None and not isinstance(value, Known):
            value = self.number(exact, last)
        elif isinstance(value, Known) and isinstance(value.value, int) and value.value > 9:
            pass  # a whole number may be a size or an index; it stays as it is
        self.read[symbol] = found
        self._globals[symbol] = value
        return value

    def _assigned(self, nodes: Sequence[ast.stmt], name: str, frame: _Frame) -> Value:
        line = self._line
        if len(nodes) != 1:
            return Opaque(f"{name} is assigned more than once", nodes[0].lineno, frame.path)
        node = nodes[0]
        value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
        if value is None:
            return Opaque(f"{name} is not read", node.lineno, frame.path)
        self._line = node.lineno
        try:
            found = self.value(value, frame)
            if isinstance(node, ast.Assign) and not isinstance(node.targets[0], ast.Name):
                self._store(node.targets[0], found, frame)
                found = frame.names[name]
            return found
        except Unreadable as exc:
            return Opaque(exc.reason, exc.line or node.lineno, exc.path or frame.path, exc.array)
        finally:
            self._line = line

    def attribute(self, value: Value, name: str, frame: _Frame) -> Value:
        if isinstance(value, Opaque):
            return value
        if isinstance(value, Named):
            if value.kind == "external":
                return self._meant(Meaning("external", f"{value.name}.{name}"), frame)
            if value.kind == "module":
                return self._meant(self.index.imported((value.name, name)), frame)
            found = self.index.member(value.name, name)
            if found.kind == "project":
                return (
                    Method(found.name, value)
                    if self._is_classmethod(found.name)
                    else Named("project", found.name)
                )
            return self._class_value(value.name, name) or Opaque(found.name, self._line, frame.path)
        if isinstance(value, Record):
            if value.kind is not None and name in value.fields:
                return value.fields[name]
            if value.kind is not None:
                return self._member(value, value.kind, name, frame)
        if isinstance(value, Param):
            if value.kind is not None:
                return self._member(value, value.kind, name, frame)
            if name in ("shape", "size", "ndim", "T", "dtype"):
                return Opaque(f"the shape of {value.name} is not known", self._line, frame.path)
            return self._field(f"{value.name}.{name}")
        if isinstance(value, Seq):
            return self._of_sequence(value, name)
        if isinstance(value, Real) and name in ("real", "T"):
            return value
        return Opaque(f".{name} is not read", self._line, frame.path)

    def _member(self, value: Param | Record, owner: str, name: str, frame: _Frame) -> Value:
        """An attribute of an object of a project class."""
        found = self.index.member(owner, name)
        if found.kind == "project":
            definition = self.index.definition(found.name)
            node = definition.nodes[0] if definition else None
            if isinstance(node, _FUNCTION) and (
                _has(node, "property") or _has(node, "cached_property")
            ):
                return self._call_project(found.name, [value], {})
            if isinstance(node, _FUNCTION) and _has(node, "staticmethod"):
                return Named("project", found.name)
            return Method(found.name, value)
        known = self._class_value(owner, name)
        if known is not None and isinstance(value, Param) and not self._is_field(owner, name):
            return known
        if isinstance(value, Param):
            return self._field(f"{value.name}.{name}")
        return known or Opaque(f".{name} is not found in {owner}", self._line, frame.path)

    def _is_classmethod(self, symbol: str) -> bool:
        found = self.index.definition(symbol)
        node = found.nodes[0] if found else None
        return isinstance(node, _FUNCTION) and _has(node, "classmethod")

    def _class_body(self, owner: str) -> tuple[ast.ClassDef, _Frame] | None:
        found = self.index.definition(owner)
        node = found.nodes[0] if found else None
        if found is None or not isinstance(node, ast.ClassDef):
            return None
        return node, _Frame(found.module, found.path, {})

    def _class_value(self, owner: str, name: str, depth: int = 0) -> Value | None:
        """A value that is assigned in the body of a class or of its base classes."""
        body = self._class_body(owner)
        if body is None or depth > 8:
            return None
        node, frame = body
        for statement in node.body:
            targets = []
            if isinstance(statement, ast.Assign):
                targets = [t.id for t in statement.targets if isinstance(t, ast.Name)]
            elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
                targets = [statement.target.id] if isinstance(statement.target, ast.Name) else []
            if name in targets:
                value = self._assigned([statement], name, frame)
                exact = self.exact(value)
                if exact is not None and not isinstance(value, Known):
                    return self.number(exact, name)
                return value
        for base in node.bases:
            value = self._quietly(base, frame)
            if isinstance(value, Named) and value.kind == "project":
                found = self._class_value(value.name, name, depth + 1)
                if found is not None:
                    return found
        return None

    def _is_field(self, owner: str, name: str) -> bool:
        """An attribute that every object has for itself: annotated, or stored through ``self``."""
        body = self._class_body(owner)
        if body is None:
            return False
        node, _ = body
        for statement in node.body:
            if (
                isinstance(statement, ast.AnnAssign)
                and isinstance(statement.target, ast.Name)
                and statement.target.id == name
                and "ClassVar" not in ast.unparse(statement.annotation)
            ):
                return True
        return any(
            isinstance(inner, ast.Attribute)
            and isinstance(inner.ctx, ast.Store)
            and inner.attr == name
            for inner in ast.walk(node)
        )

    def _of_sequence(self, value: Seq, name: str) -> Value:
        if name == "T" and value.kind == "array":
            return transposed(value, self._line)
        if name in ("size", "ndim", "shape") and value.kind == "array":
            shape = shape_of(value, self._line)
            if name == "shape":
                return Seq([Known(n) for n in shape], "tuple")
            total = 1
            for n in shape:
                total *= n
            return Known(total if name == "size" else len(shape))
        from ykn.reading import library

        return library.method(value, name) or Opaque(f".{name} is not read", self._line)

    # --- expressions ------------------------------------------------------------------------------

    def _quietly(self, node: ast.expr, frame: _Frame) -> Value:
        """The value of a name that is only asked for what it is."""
        try:
            return self.value(node, frame)
        except Unreadable as exc:
            return Opaque(exc.reason, exc.line, array=exc.array)

    def value(self, node: ast.expr, frame: _Frame) -> Value:
        """What an expression stands for. Where it is not read, the reason is its value."""
        line = self._line = getattr(node, "lineno", self._line)
        try:
            return self._value(node, frame)
        except Unreadable as exc:
            return Opaque(exc.reason, exc.line or line, exc.path or frame.path, exc.array)

    def _value(self, node: ast.expr, frame: _Frame) -> Value:
        match node:
            case ast.Constant():
                return self._literal(node, frame)
            case ast.Name():
                return self._name(node.id, frame)
            case ast.Attribute():
                return self.attribute(self.value(node.value, frame), node.attr, frame)
            case ast.BinOp():
                return self._binary(node, frame)
            case ast.UnaryOp():
                return self._unary(node, frame)
            case ast.BoolOp():
                return self._boolean(node, frame)
            case ast.Compare():
                return self._comparison(node, frame)
            case ast.IfExp():
                holds = self.condition(node.test, frame)
                return self.value(node.body if holds else node.orelse, frame)
            case ast.Call():
                return self._call(node, frame)
            case ast.Subscript():
                return self._item(self.value(node.value, frame), node.slice, frame)
            case ast.Tuple() | ast.List():
                kind = "tuple" if isinstance(node, ast.Tuple) else "list"
                return Seq(self._elements(node.elts, frame), kind)
            case ast.Dict():
                return self._dictionary(node, frame)
            case ast.ListComp() | ast.GeneratorExp():
                return Seq(list(self._comprehension(node, frame)), "list")
            case ast.Lambda():
                return Closure(node, frame.module, frame.path, dict(frame.names))
            case ast.NamedExpr():
                value = self.value(node.value, frame)
                self._store(node.target, value, frame)
                return value
            case ast.JoinedStr():
                return Opaque("a text is made", node.lineno, frame.path)
        what = type(node).__name__.lower()
        return Opaque(f"{what} is not read", node.lineno, frame.path)

    def _literal(self, node: ast.Constant, frame: _Frame) -> Value:
        if isinstance(node.value, float):
            # The number as it is written: 0.1 is one tenth, however a float holds it.
            raw = self.index.source_line(frame.module, node.lineno)
            text = raw[node.col_offset : node.end_col_offset].decode("ascii", "replace")
            try:
                exact = Fraction(text.replace("_", ""))
            except (ValueError, ZeroDivisionError):
                if node.value == float("inf"):  # 1e999
                    return Infinite(1)
                exact = Fraction(repr(node.value))
            return self.number(exact)
        if isinstance(node.value, complex):
            return Opaque("a complex number is used", node.lineno, frame.path)
        return Known(node.value)

    def _binary(self, node: ast.BinOp, frame: _Frame) -> Value:
        a, b = self.value(node.left, frame), self.value(node.right, frame)
        self._line = node.lineno
        for side in (a, b):
            if isinstance(side, Opaque):
                return side
        return self._operated(node.op, a, b)

    def _operated(self, op: ast.operator, a: Value, b: Value) -> Value:
        """What an operator gives."""
        if type(op) in _BINARY:
            return self.arithmetic(_BINARY[type(op)], a, b)
        own = [side for side in (a, b) if isinstance(side, Seq)]
        if own and all(side.kind != "array" for side in own):
            raise Unreadable("lists are combined in a way that is not read", self._line)
        if isinstance(op, ast.Pow):
            return self.raise_to(a, b)
        if isinstance(op, ast.MatMult):
            from ykn.reading import library

            return library.product(self, a, b, numbers=False)
        x, y = self.whole(a), self.whole(b)
        if x is not None and y and isinstance(op, ast.FloorDiv | ast.Mod):
            return Known(x // y if isinstance(op, ast.FloorDiv) else x % y)
        if isinstance(op, ast.FloorDiv | ast.Mod):
            sign = "//" if isinstance(op, ast.FloorDiv) else "%"
            raise Unreadable(f"{sign} jumps from one value to another", self._line)
        raise Unreadable("an operation on bits is not read", self._line)

    def _unary(self, node: ast.UnaryOp, frame: _Frame) -> Value:
        if isinstance(node.op, ast.Not):
            return Known(not self.condition(node.operand, frame))
        value = self.value(node.operand, frame)
        if isinstance(value, Opaque):
            return value
        if isinstance(value, Seq) and value.kind != "array":
            raise Unreadable("a sign stands before a list", node.lineno, frame.path)
        if isinstance(node.op, ast.UAdd):
            return array_of(value, node.lineno)
        if isinstance(node.op, ast.Invert):
            raise Unreadable("an operation on bits is not read", node.lineno, frame.path)
        return self.negative(value)

    def negative(self, value: Value) -> Value:
        whole = self.whole(value)
        if whole is not None:
            return Known(-whole)
        if isinstance(value, Infinite):
            return Infinite(-value.sign)
        if isinstance(value, Seq):
            return elementwise(self.negative, (value,), self._line, whole=is_whole(value))
        return self.step("negate", self.real(value))

    def condition(self, node: ast.expr, frame: _Frame) -> bool:
        """Whether a condition holds on this way."""
        if isinstance(node, ast.BoolOp):
            wanted = isinstance(node.op, ast.Or)
            return wanted == any(self.condition(part, frame) == wanted for part in node.values)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not self.condition(node.operand, frame)
        return self.truth(self.value(node, frame))

    def _boolean(self, node: ast.BoolOp, frame: _Frame) -> Value:
        value: Value = Known(None)
        for k, part in enumerate(node.values):
            value = self.value(part, frame)
            if isinstance(value, Opaque):
                return value
            last = k == len(node.values) - 1
            if not last and self.truth(value) == isinstance(node.op, ast.Or):
                return value
        return value

    def _comparison(self, node: ast.Compare, frame: _Frame) -> Value:
        left = self.value(node.left, frame)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = self.value(comparator, frame)
            for side in (left, right):
                if isinstance(side, Opaque):
                    return side
            self._line = node.lineno
            arrays = [s for s in (left, right) if isinstance(s, Seq) and s.kind == "array"]
            if arrays and not isinstance(op, ast.Is | ast.IsNot | ast.In | ast.NotIn):
                if len(node.ops) > 1:
                    raise Unreadable("arrays are compared with two others at once", node.lineno)
                return elementwise(partial(self._held, op), (left, right), node.lineno, whole=True)
            if not self.compare(op, left, right):
                return Known(False)
            left = right
        return Known(True)

    def _held(self, op: ast.cmpop, a: Value, b: Value) -> Value:
        return Known(self.compare(op, a, b))

    def _elements(self, nodes: Sequence[ast.expr], frame: _Frame) -> list[Value]:
        out: list[Value] = []
        for node in nodes:
            if isinstance(node, ast.Starred):
                out.extend(self.items(self.value(node.value, frame)))
            else:
                out.append(self.value(node, frame))
        return out

    def _dictionary(self, node: ast.Dict, frame: _Frame) -> Value:
        fields: dict[str, Value] = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                inner = self.value(value, frame)
                if not isinstance(inner, Record):
                    raise Unreadable("a dictionary is made from another", node.lineno)
                fields.update(inner.fields)
                continue
            name = self.value(key, frame)
            if not isinstance(name, Known) or not isinstance(name.value, str):
                raise Unreadable("a dictionary has keys that are no texts", node.lineno)
            fields[name.value] = self.value(value, frame)
        return Record(fields)

    def _comprehension(
        self, node: ast.ListComp | ast.GeneratorExp, frame: _Frame
    ) -> Iterator[Value]:
        inner = _Frame(
            frame.module, frame.path, dict(frame.names), frame.owner, frame.receiver, frame.symbol
        )

        def turns(k: int) -> Iterator[Value]:
            if k == len(node.generators):
                yield self.value(node.elt, inner)
                return
            generator = node.generators[k]
            for item in self.items(self.value(generator.iter, inner)):
                self._turn()
                self._store(generator.target, item, inner)
                if all(self.condition(test, inner) for test in generator.ifs):
                    yield from turns(k + 1)

        yield from turns(0)

    def items(self, value: Value) -> list[Value]:
        """The elements of something that is gone through, unpacked or counted."""
        if isinstance(value, Seq):
            return list(value.items)
        if isinstance(value, Known) and isinstance(value.value, range):
            if len(value.value) > self.limits.turns:
                raise Unreadable(f"more than {self.limits.turns} turns of a loop", self._line)
            return [Known(i) for i in value.value]
        if isinstance(value, Record) and value.kind is not None:
            return list(value.fields.values())
        if isinstance(value, Opaque):
            raise Unreadable(value.reason, value.line, value.path, value.array)
        if isinstance(value, Param):
            raise length_unknown(value.name, self._line)
        if isinstance(value, Real) and self.builder.steps[value.step].op == "call":
            name = self.builder.steps[value.step].name.partition("(")[0]
            why = self.apart.get(name, "an argument that is a function")
            raise Unreadable(f"the parts of what {name} returns are not known: {why}", self._line)
        raise Unreadable("something that is no sequence is gone through", self._line)

    def _item(self, value: Value, index: ast.expr, frame: _Frame) -> Value:
        line = self._line
        if isinstance(value, Opaque):
            return value
        if isinstance(value, Seq) and value.kind == "array":
            found = self._view(value, self._keys(index, frame))
            return found.value if isinstance(found, Cell) else found
        if isinstance(index, ast.Slice):
            limits = self._limits(index, frame)
            if isinstance(value, Seq):
                return Seq(value.parts[limits], value.kind)
            if isinstance(value, Param) and limits.step is None and limits.stop is not None:
                first, last = limits.start or 0, limits.stop
                if 0 <= first <= last:
                    return Seq([Param(f"{value.name}[{i}]") for i in range(first, last)], "array")
            how = f" (say it with --shape {value.name}=6)" if isinstance(value, Param) else ""
            raise Unreadable(f"a part of {_called(value)} whose length is not known{how}", line)
        key = self.value(index, frame)
        if isinstance(key, Opaque):
            return key
        if isinstance(value, Record):
            if isinstance(key, Known) and key.value in value.fields:
                return value.fields[str(key.value)]
            names = list(value.fields.values())
            if value.kind is not None and isinstance(key, Known) and isinstance(key.value, int):
                return names[key.value]
            raise Unreadable("a key that is not known", line)
        place = self.settle(key)
        if isinstance(value, Seq):
            part: Value = self._there(value, place)
            return part
        if isinstance(value, Param):
            if place is not None and place >= 0:
                return Param(f"{value.name}[{place}]")
            if isinstance(key, Known) and isinstance(key.value, str):
                return Param(f'{value.name}["{key.value}"]')
            if place is not None:
                raise Unreadable(
                    f"{value.name} is counted from its end (say its length with "
                    f"--shape {value.name}=3)",
                    line,
                )
        raise Unreadable("an index that is not known", line)

    def _there(self, value: Seq, place: int | None) -> Any:
        """The part at a place."""
        if place is None or not -len(value.parts) <= place < len(value.parts):
            raise Unreadable("an index that is not known or not there", self._line)
        return value.parts[place]

    def _limits(self, index: ast.Slice, frame: _Frame) -> slice:
        asked = (index.lower, index.upper, index.step)
        bounds = [None if part is None else self.settle(self.value(part, frame)) for part in asked]
        if any(part is not None and b is None for part, b in zip(asked, bounds, strict=True)):
            raise Unreadable("a part of a sequence with limits that are not known", self._line)
        if bounds[2] == 0:
            raise Unreadable("a part of a sequence in steps of 0", self._line)
        return slice(*bounds)

    def _keys(self, index: ast.expr, frame: _Frame) -> list[_Key]:
        """What stands between the brackets behind an array."""
        if isinstance(index, ast.Tuple):
            return [key for own in index.elts for key in self._keys(own, frame)]
        if isinstance(index, ast.Slice):
            return [self._limits(index, frame)]
        if isinstance(index, ast.Constant) and index.value is Ellipsis:
            return [Ellipsis]
        key = self.value(index, frame)
        if isinstance(key, Seq) and key.kind == "tuple":
            return [self._key(own) for own in key.items]
        return [self._key(key)]

    def _key(self, key: Value) -> _Key:
        if isinstance(key, Opaque):
            raise Unreadable(key.reason, key.line, key.path)
        if key == Known(None):
            return None
        asked = key.items if isinstance(key, Seq) else [key]
        truths = [k.value for k in asked if isinstance(k, Known) and isinstance(k.value, bool)]
        if truths and isinstance(key, Seq) and len(truths) == len(asked):
            return _Mask(truths)
        places = [self.settle(own) for own in asked]
        found = [place for place in places if place is not None]
        if truths or len(found) < len(places):
            raise Unreadable("an index that is not known", self._line)
        return found if isinstance(key, Seq) else found[0]

    def _picked(self, value: Seq, key: list[int]) -> Seq:
        """``a[[2, 0]]`` and ``a[a > 0]``: the parts at some places."""
        if isinstance(key, _Mask) and len(value.parts) != key.length:
            raise Unreadable("an index with True and False for another length", self._line)
        parts = [self._there(value, place) for place in key]
        return Seq(parts, "array", whole=value.whole)

    def _view(self, value: Seq | Cell, keys: list[_Key]) -> Seq | Cell:
        """``a[i, j]``, ``a[:, j]`` and ``a[..., None]``: the same cells, in a new array."""
        if Ellipsis in keys:
            place = keys.index(Ellipsis)
            taken = sum(key is not None and key is not Ellipsis for key in keys)
            left = len(shape_of(value, self._line)) - taken
            keys = [*keys[:place], *[slice(None)] * left, *keys[place + 1 :]]
        if not keys:
            return value
        key, *rest = keys
        whole = isinstance(value, Seq) and value.whole
        if key is None:
            return Seq([self._view(value, rest)], "array", whole=whole)
        if not isinstance(value, Seq):
            raise Unreadable("an index with more places than the array has", self._line)
        if isinstance(key, slice):
            parts = [self._view(part, rest) for part in value.parts[key]]
            return Seq(parts, "array", whole=whole)
        if isinstance(key, list):  # what is picked out by a list of places is a copy
            if rest:
                raise Unreadable("several places are picked out at once", self._line)
            copy = array_of(self._picked(value, key), self._line, whole=whole)
            assert isinstance(copy, Seq)
            return copy
        assert isinstance(key, int)
        return self._view(self._there(value, key), rest)

    def _call(self, node: ast.Call, frame: _Frame) -> Value:
        function = self.value(node.func, frame)
        args = self._elements(node.args, frame)
        keywords: dict[str, Value] = {}
        for keyword in node.keywords:
            value = self.value(keyword.value, frame)
            if keyword.arg is not None:
                keywords[keyword.arg] = value
            elif isinstance(value, Record):
                keywords.update(value.fields)
            else:
                raise Unreadable("arguments are handed on that are not known", node.lineno)
        self._line = node.lineno
        if isinstance(node.func, ast.Name) and node.func.id == "super":
            return Opaque("a base class is asked", node.lineno, frame.path)
        value = self.call(function, args, keywords)
        self._line = node.lineno
        return value

    # --- statements -------------------------------------------------------------------------------

    def _body(self, node: _FUNCTION, frame: _Frame, names: dict[str, Value]) -> Value:
        frame.names = names
        try:
            self._run(node.body, frame)
        except _Return as done:
            return done.value
        return Known(None)

    def _run(self, statements: Sequence[ast.stmt], frame: _Frame) -> None:
        for statement in statements:
            self._line = statement.lineno
            self._statement(statement, frame)

    def _turn(self) -> None:
        self._turns += 1
        if self._turns > self.limits.turns:
            raise Unreadable(f"more than {self.limits.turns} turns of its loops", self._line)

    def _statement(self, node: ast.stmt, frame: _Frame) -> None:
        match node:
            case ast.Return():
                raise _Return(Known(None) if node.value is None else self.value(node.value, frame))
            case ast.Assign():
                value = self.value(node.value, frame)
                for target in node.targets:
                    self._store(target, value, frame)
            case ast.AnnAssign():
                if node.value is not None:
                    self._store(node.target, self.value(node.value, frame), frame)
            case ast.AugAssign():
                self._augment(node, frame)
            case ast.If():
                self._if(node, frame)
            case ast.For():
                self._for(node, frame)
            case ast.While():
                self._while(node, frame)
            case ast.Expr():
                self._expression(node, frame)
            case ast.Raise():
                raise _Raise(_exception(node), node.lineno)
            case ast.Assert():
                if not self._assumable(node.test, frame):
                    raise _Raise("AssertionError", node.lineno)
            case ast.FunctionDef():
                self._decorators(node, frame)
                closure = Closure(node, frame.module, frame.path, frame.names)
                frame.names[node.name] = closure
            case ast.Import():
                for alias in node.names:
                    base = alias.name if alias.asname else alias.name.split(".")[0]
                    bound = alias.asname or base
                    frame.names[bound] = self._meant(self.index.imported((base, None)), frame)
            case ast.ImportFrom():
                if node.level or node.module is None:
                    raise Unreadable("a relative import inside a function is not read", node.lineno)
                for alias in node.names:
                    found = self.index.imported((node.module, alias.name))
                    frame.names[alias.asname or alias.name] = self._meant(found, frame)
            case ast.With():
                self._with(node, frame)
            case ast.Try():
                self._try(node, frame)
            case ast.Break():
                raise _Break
            case ast.Continue():
                raise _Continue
            case ast.Pass():
                pass
            case ast.Delete():
                for target in node.targets:
                    if not isinstance(target, ast.Name):
                        raise Unreadable("a part of something is deleted", node.lineno)
                    frame.names.pop(target.id, None)
            case _:
                what = type(node).__name__.lower()
                raise Unreadable(f"a statement that is not read: {what}", node.lineno, frame.path)

    def _if(self, node: ast.If, frame: _Frame) -> None:
        test = self._quietly_condition(node.test, frame)
        if test is None:
            # The condition is not read. Where it only guards an error or a message, the way on is
            # the one without it, and the answer says that this was taken for granted.
            if node.orelse or not all(_only_guards(s) for s in node.body):
                found = self.value(node.test, frame)
                reason = found.reason if isinstance(found, Opaque) else "a condition"
                raise Unreadable(f"{reason}, and the way on depends on it", node.lineno, frame.path)
            self._line = node.lineno
            self.assume(f"not ({ast.unparse(node.test)})")
            return
        self._run(node.body if test else node.orelse, frame)

    def _quietly_condition(self, node: ast.expr, frame: _Frame) -> bool | None:
        taken, tests = len(self._taken), len(self._tests)
        try:
            return self.condition(node, frame)
        except Unreadable:
            if len(self._taken) != taken or len(self._tests) != tests:
                raise  # a part of the condition was already decided
            return None

    def _assumable(self, node: ast.expr, frame: _Frame) -> bool:
        found = self._quietly_condition(node, frame)
        if found is None:
            self.assume(ast.unparse(node))
        return found is not False

    def _for(self, node: ast.For, frame: _Frame) -> None:
        for item in self.items(self.value(node.iter, frame)):
            self._turn()
            self._store(node.target, item, frame)
            try:
                self._run(node.body, frame)
            except _Continue:
                continue
            except _Break:
                return
        self._run(node.orelse, frame)

    def _while(self, node: ast.While, frame: _Frame) -> None:
        while self.condition(node.test, frame):
            self._turn()
            try:
                self._run(node.body, frame)
            except _Continue:
                continue
            except _Break:
                return
        self._run(node.orelse, frame)

    def _with(self, node: ast.With, frame: _Frame) -> None:
        for item in node.items:
            call = item.context_expr
            name = call.func if isinstance(call, ast.Call) else call
            value = self._quietly(name, frame)
            if not isinstance(value, Named) or value.name not in _IGNORED_CONTEXTS:
                raise Unreadable(f"with {ast.unparse(name)} is not read", node.lineno, frame.path)
        self._run(node.body, frame)

    def _try(self, node: ast.Try, frame: _Frame) -> None:
        """The way without an exception; that there is none is taken for granted."""
        before = len(self._tests)
        try:
            self._run(node.body, frame)
        except _Raise as exc:
            if node.handlers:
                raise Unreadable(
                    "an exception is raised and caught again", exc.line, frame.path
                ) from None
            raise
        finally:
            if len(self._tests) == before and node.handlers:
                self.assume(f"nothing is raised in the try at line {node.lineno}")
        self._run([*node.orelse, *node.finalbody], frame)

    def _expression(self, node: ast.Expr, frame: _Frame) -> None:
        """A statement that is an expression: a text, a message, or a list that grows."""
        call = node.value
        if not isinstance(call, ast.Call | ast.Await):
            self.value(call, frame)
            return
        if isinstance(call, ast.Call):
            if isinstance(call.func, ast.Attribute) and call.func.attr in ("append", "extend"):
                target = self.value(call.func.value, frame)
                if isinstance(target, Seq) and target.kind == "list":
                    added = self._elements(call.args, frame)
                    target.parts.extend(
                        added if call.func.attr == "append" else self.items(added[0])
                    )
                    return
            if ast.unparse(call.func) in ("object.__setattr__", "super().__setattr__"):
                args = self._elements(call.args, frame)
                made = args[0] if len(args) == 3 else frame.receiver
                label = args[-2]
                if isinstance(made, Record) and isinstance(label, Known):
                    made.fields[str(label.value)] = args[-1]
                    return
            function = self._quietly(call.func, frame)
            name = function.name if isinstance(function, Named) else ""
            if name in _MESSAGES or _is_message(call.func):
                return
            if isinstance(function, Named) and function.kind == "project":
                self._checks(call, frame)
                return
        raise Unreadable(f"{ast.unparse(node)[:60]} may change something", node.lineno, frame.path)

    def _checks(self, call: ast.Call, frame: _Frame) -> None:
        """A call whose result is not used: it can only raise, or change what it is given."""
        value = self._call(call, frame)
        if not isinstance(value, Known | Opaque):
            return
        if isinstance(value, Opaque):
            raise Unreadable(value.reason, value.line, value.path, value.array)

    def _store(self, target: ast.expr, value: Value, frame: _Frame) -> None:
        if isinstance(target, ast.Name):
            frame.names[target.id] = value
            self._call_it(value, target.id)
        elif isinstance(target, ast.Tuple | ast.List):
            self._unpack(target, value, frame)
        elif isinstance(target, ast.Subscript):
            self._change(target, value, frame)
        elif isinstance(target, ast.Attribute):
            made = self.value(target.value, frame)
            if not isinstance(made, Record) or made.kind is None:
                raise Unreadable("an attribute is changed", target.lineno, frame.path)
            made.fields[target.attr] = value
        else:
            what = type(target).__name__.lower()
            raise Unreadable(f"{what} is assigned to", target.lineno, frame.path)

    def _call_it(self, value: Value, name: str) -> None:
        """Remember what the source calls a result; the function that is asked about comes first.

        The numbers of an array that has a name have it too: ``h[0]``.
        """
        if isinstance(value, Seq) and value.kind == "array" and len(value.parts) <= _NAMED:
            for place, part in enumerate(value.items):
                self._call_it(part, f"{name}[{place}]")
        elif (
            isinstance(value, Real)
            and self.builder.steps[value.step].op not in ("number", "constant", "input")
            and name != "_"
        ):
            self.names.setdefault(value.step, name)

    def _unpack(self, target: ast.Tuple | ast.List, value: Value, frame: _Frame) -> None:
        if isinstance(value, Opaque):
            for part in target.elts:
                inner = part.value if isinstance(part, ast.Starred) else part
                self._store(inner, value, frame)
            return
        if isinstance(value, Param):
            if any(isinstance(part, ast.Starred) for part in target.elts):
                raise Unreadable(f"{value.name} is unpacked with *", target.lineno, frame.path)
            items: list[Value] = [Param(f"{value.name}[{i}]") for i in range(len(target.elts))]
            length = (len(items),)
            if self.lengths.setdefault(value.name, length) != length:
                self.lengths[value.name] = ()
        else:
            items = self.items(value)
        star = next((i for i, p in enumerate(target.elts) if isinstance(p, ast.Starred)), None)
        if star is None:
            if len(items) != len(target.elts):
                raise Unreadable("the number of values does not fit", target.lineno, frame.path)
            pairs = list(zip(target.elts, items, strict=True))
        else:
            tail = len(target.elts) - star - 1
            if len(items) < len(target.elts) - 1:
                raise Unreadable("the number of values does not fit", target.lineno, frame.path)
            starred = target.elts[star]
            assert isinstance(starred, ast.Starred)
            middle: Value = Seq(items[star : len(items) - tail], "list")
            pairs = [
                *zip(target.elts[:star], items[:star], strict=True),
                (starred.value, middle),
                *zip(target.elts[star + 1 :], items[len(items) - tail :], strict=True),
            ]
        for part, item in pairs:
            self._store(part, item, frame)

    def _change(self, target: ast.Subscript, value: Value, frame: _Frame) -> None:
        box = self.value(target.value, frame)
        self._line = line = target.lineno
        if isinstance(box, Record) and box.kind is None:
            key = self.value(target.slice, frame)
            if isinstance(key, Known) and isinstance(key.value, str):
                box.fields[key.value] = value
                return
        if isinstance(box, Opaque):
            raise Unreadable(box.reason, box.line or line, box.path or frame.path)
        if isinstance(box, Seq) and box.kind == "array":
            keys = self._keys(target.slice, frame)
            if len(keys) == 1 and isinstance(keys[0], list):
                write(self._picked(box, keys[0]), value, line)
                return
            if not any(isinstance(key, list) for key in keys):
                found = self._view(box, keys)
                if isinstance(found, Cell):
                    put(found, value, line, whole=box.whole)
                else:
                    write(found, value, line)
                return
        elif isinstance(box, Seq) and box.kind == "list" and isinstance(target.slice, ast.Slice):
            limits = self._limits(target.slice, frame)
            news = self.items(value)
            if limits.step in (None, 1) or len(box.parts[limits]) == len(news):
                box.parts[limits] = news
                return
        elif isinstance(box, Seq) and box.kind == "list":
            place = self.settle(self.value(target.slice, frame))
            if place is not None and -len(box.parts) <= place < len(box.parts):
                box.parts[place] = value
                return
        raise Unreadable("a part of something is changed", line, frame.path)

    def _augment(self, node: ast.AugAssign, frame: _Frame) -> None:
        """``x += y``. An array and a list are changed where they are, a number is replaced."""
        held = self.value(_as_load(node.target), frame)
        right = self.value(node.value, frame)
        self._line = node.lineno
        if isinstance(held, Opaque) or isinstance(right, Opaque):
            unread = held if isinstance(held, Opaque) else right
            if isinstance(held, Seq) and isinstance(unread, Opaque):
                raise Unreadable(unread.reason, unread.line, unread.path)
            self._store(node.target, unread, frame)
            return
        if isinstance(held, Seq) and held.kind == "array":
            if isinstance(node.op, ast.MatMult):
                raise Unreadable("@= is not read", node.lineno, frame.path)
            news = self._operated(node.op, held, right)
            if held.whole and not is_whole(news):  # NumPy refuses this, also where nothing changes
                raise Unreadable("an array of whole numbers is changed by others", node.lineno)
            write(held, news, node.lineno)
        elif isinstance(held, Seq) and held.kind == "list" and isinstance(node.op, ast.Add):
            held.parts.extend(self.items(right))
        elif isinstance(held, Seq) and held.kind == "list" and isinstance(node.op, ast.Mult):
            count = self.whole(right)
            if count is None:
                raise Unreadable(
                    "a list is repeated a number of times that is not known", self._line
                )
            held.parts[:] = held.parts * max(count, 0)
        else:
            held = self._operated(node.op, held, right)
        self._store(node.target, held, frame)


# --- small questions about a syntax tree ----------------------------------------------------------


def _own_nodes(node: ast.AST) -> Iterator[ast.AST]:
    """The nodes of a function without those of the functions inside it."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCTION | ast.Lambda | ast.ClassDef):
            continue
        yield child
        yield from _own_nodes(child)


def _loop_line(node: _FUNCTION) -> int:
    return min(getattr(n, "lineno", 0) for n in _own_nodes(node) if isinstance(n, _LOOPS))


def _defaults(spec: ast.arguments) -> dict[str, ast.expr]:
    places = [*spec.posonlyargs, *spec.args]
    out = {
        a.arg: d
        for a, d in zip(places[len(places) - len(spec.defaults) :], spec.defaults, strict=True)
    }
    pairs = zip(spec.kwonlyargs, spec.kw_defaults, strict=True)
    return out | {a.arg: d for a, d in pairs if d is not None}


def _is_switch(node: ast.expr) -> bool:
    """A default that chooses between ways and is no number: None, True, "exact"."""
    return isinstance(node, ast.Constant) and (
        node.value is None or isinstance(node.value, bool | str)
    )


def _is_no_argument(default: ast.expr | None) -> bool:
    """``field(init=False)``: a field that the object sets itself."""
    if not isinstance(default, ast.Call):
        return False
    return any(
        k.arg == "init" and isinstance(k.value, ast.Constant) and k.value.value is False
        for k in default.keywords
    )


def _word(value: Value) -> str:
    """What a part of a result is that is no number, in words."""
    if isinstance(value, Infinite):
        return "infinite" if value.sign > 0 else "minus infinity"
    if isinstance(value, Known) and not isinstance(value.value, int | float | Fraction):
        return repr(value.value)
    return str(value.value) if isinstance(value, Known) and isinstance(value.value, bool) else ""


def _constant(value: object) -> Value:
    if isinstance(value, list | tuple):
        return Seq([_constant(item) for item in value], "tuple")
    return Known(value)


def _has(node: _FUNCTION, name: str) -> bool:
    for decorator in node.decorator_list:
        inner = decorator.func if isinstance(decorator, ast.Call) else decorator
        last = inner.attr if isinstance(inner, ast.Attribute) else getattr(inner, "id", "")
        if last == name:
            return True
    return False


def _as_load(node: ast.expr) -> ast.expr:
    if isinstance(node, ast.Name):
        return ast.copy_location(ast.Name(node.id, ast.Load()), node)
    if isinstance(node, ast.Subscript):
        return ast.copy_location(ast.Subscript(node.value, node.slice, ast.Load()), node)
    assert isinstance(node, ast.Attribute)
    return ast.copy_location(ast.Attribute(node.value, node.attr, ast.Load()), node)


def _exception(node: ast.Raise) -> str:
    if node.exc is None:
        return "the exception again"
    call = node.exc
    return ast.unparse(call.func if isinstance(call, ast.Call) else call)


def _is_message(node: ast.expr) -> bool:
    """``log.info``, ``logger.warning`` and the like."""
    return (
        isinstance(node, ast.Attribute)
        and node.attr in ("debug", "info", "warning", "error", "critical", "exception", "log")
        and isinstance(node.value, ast.Name)
        and "log" in node.value.id.lower()
    )


def _only_guards(node: ast.stmt) -> bool:
    if isinstance(node, ast.Raise | ast.Pass):
        return True
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and (_is_message(node.value.func) or ast.unparse(node.value.func) in _MESSAGES)
    )


def _called(value: Value) -> str:
    return value.name if isinstance(value, Param) else "something"


def _numbers(*values: Known) -> bool:
    return all(isinstance(v.value, bool | int | float) for v in values)


def _is_float(value: Fraction) -> bool:
    """No float is nearer: the number is one."""
    try:
        return Fraction(float(value)) == value
    except OverflowError:
        return False


def _quotient(a: Fraction, b: Fraction) -> Fraction | None:
    return a / b if b else None


_FOLDS: Final[Mapping[str, Callable[..., Fraction | None]]] = {
    "add": lambda a, b: a + b,
    "subtract": lambda a, b: a - b,
    "multiply": lambda a, b: a * b,
    "divide": _quotient,
    "negate": lambda a: -a,
}


def _implied(test: Test, relation: str, left: int, right: int) -> bool | None:
    """What a comparison that is decided says about another of the same two numbers."""
    same, turned = (
        (test.left, test.right) == (left, right),
        (test.left, test.right) == (right, left),
    )
    if not same and not turned:
        return None
    if test.relation == relation == "=":
        return test.holds
    if test.relation == relation:  # both "<"
        if same:
            return test.holds
        return False if test.holds else None
    if test.holds:  # one says "=", the other "<": they exclude each other
        return False
    return None
