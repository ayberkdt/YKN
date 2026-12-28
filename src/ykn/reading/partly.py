"""A function of which not everything can be read, read as far as it goes (ADR-0056).

Most code of other people calls something that nobody here knows. The strict reader stops there,
and then nothing is said of the function. This one gives what it cannot read a name, that of its
source, and goes on: ``w = np.linalg.eigvalsh(H)[0]`` and ``E = w + k*T/2`` say that ``E`` is some
number plus ``k*T/2``. What holds for every value of that number holds for the right one.

* An expression that is not read stands for any number, the same one wherever the same expression
  stands and its parts have the same values.
* Of a condition that is not read both answers are followed, each as a way of its own.
* After a statement that is not read every name that it may have changed stands for any number.
* A call whose result nobody uses, a decorator and a ``with`` are taken for harmless, and the
  answer says so.

That is for the function that is asked about. What it calls is read as strictly as ever, or stays
a name. So an agreement that is found here is one for the code as it stands, under the assumptions
that are named. A difference means little as soon as something unread has a part in it.
"""

from __future__ import annotations

import ast
import functools
import itertools
import re
from collections import Counter
from collections.abc import Hashable, Sequence
from typing import Any, Final

from ykn.catalog.calls import CallIndex
from ykn.reading import library
from ykn.reading.interpreter import (
    Called,
    Interpreter,
    _Again,
    _Break,
    _Continue,
    _Frame,
    _own_nodes,
    _Raise,
)
from ykn.reading.values import (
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
    as_unread,
    leaves,
    unread_text,
)
from ykn.rounding.program import Step

__all__ = ["Partly"]

#: How many conditions that are not read can be open on one way. Behind that a whole ``if`` is
#: passed over as one statement, or there would be as many ways as nobody wants to look at.
_MOST_OPEN: Final = 5
#: A text that is longer is cut.
_LONGEST: Final = 90
#: A value with more numbers in it is not compared with another one, but is always a new one.
_MOST_PARTS: Final = 400
#: How deep a list inside of lists is taken apart, of which nobody says how long they are.
_MOST_DEEP: Final = 2
#: Of how many numbers it is said that something unread depends on them.
_MOST_NUMBERS: Final = 24
#: What gives something else every time it is asked.
_NEVER_THE_SAME: Final = re.compile(
    r"\b(?:rand\w*|random|normal|uniform|shuffle|sample|choice|next|pop\w*|read\w*|recv|time|now)\b"
)
#: Names of functions that look at something, or tell somebody, and change nothing.
_LOOKS: Final = re.compile(
    r"(?:^|[._])(?:assert|check|debug|ensure|error|exception|info|log|plot|print|raise|show|sleep"
    r"|tell|test|trace|validate|verify|warn|warning|warnings|write|xlabel|ylabel)(?:$|_)"
    r"|^(?:ax|axes|fig|figure|gc|logger|logging|pbar|plt|pylab|sys|traceback|warnings)\."
)
#: Methods that change nothing in what they are called on.
_KEEPS: Final = frozenset(
    {"all", "any", "astype", "conj", "copy", "count", "cumsum", "dot", "endswith", "flatten"}
    | {"format", "get", "index", "item", "items", "join", "keys", "max", "mean", "min", "prod"}
    | {"ravel", "repeat", "reshape", "split", "squeeze", "startswith", "std", "strip", "sum"}
    | {"to", "tolist", "transpose", "values", "var"}
)


@functools.lru_cache(maxsize=4096)
def _in_a_line(node: ast.AST) -> str:
    text = " ".join(ast.unparse(node).split())
    return text if len(text) <= _LONGEST else f"{text[: _LONGEST - 3]}..."


class Partly(Interpreter):
    """Reads what can be read of one function, and gives a name to the rest."""

    def __init__(self, index: CallIndex, *, merging: bool = False, **options: Any) -> None:
        #: Whether an ``if`` whose condition is not read is one statement, and not two ways.
        self.merging = merging
        #: Whether what is not read stays without a name: where the reader only wants to know what
        #: something is.
        self._quiet = False
        #: Whether a condition may be answered in both ways; not in one that is only tried, and
        #: not in that of a ``while``, which would never end.
        self._closed = self._frozen = False
        self._names_of: dict[tuple[str, Hashable], str] = {}
        self._times: Counter[str] = Counter()
        self._never = itertools.count()
        super().__init__(index, **options)
        self._begin()

    def _begin(self) -> None:
        #: The conditions that are not read, and how each was answered on this way.
        self._open: list[tuple[str, bool, int]] = []
        self._answered: dict[int, bool] = {}
        self._missing: dict[tuple[str, int], str] = {}
        self._elsewhere: list[int] = []
        #: Attributes and entries that were set on this way, by the object that they belong to.
        self._set: dict[tuple[Hashable, str], Value] = {}
        #: Objects that may have been changed, and after which line.
        self._touched: dict[Hashable, int] = {}
        #: The ``try`` statements with an ``except`` around what is read now, each with whether
        #: something in it may raise an error that nobody followed.
        self._tries: list[bool] = []
        self._quiet = self._closed = self._frozen = False

    def _besides(self) -> dict[str, Any]:
        return {
            "open": tuple(self._open),
            "unread": tuple((text, line, why) for (text, line), why in self._missing.items()),
            "elsewhere": tuple(self._elsewhere),
        }

    def _here(self) -> bool:
        """Whether it is the function that is asked about that is read now, or one inside it."""
        return all(name.startswith("<") for name in self._stack[1:])

    def lengthen(self, array: str) -> bool:
        """A table has rows and columns; what has more is not taken apart."""
        return array.count("[") < _MOST_DEEP and super().lengthen(array)

    # --- something that is not read --------------------------------------------------------------

    def value(self, node: ast.expr, frame: _Frame) -> Value:
        found = super().value(node, frame)
        if not isinstance(found, Opaque) or self._quiet or not self._here():
            return found
        if found.array and self.lengthen(found.array):
            raise _Again
        return self._stands_for(node, frame, found.reason)

    def quietly(self, node: ast.expr, frame: _Frame) -> Value:
        before, self._quiet = self._quiet, True
        try:
            return super().quietly(node, frame)
        finally:
            self._quiet = before

    def _stands_for(self, node: ast.expr, frame: _Frame, why: str) -> Real:
        """An expression that is not read, as any number."""
        text, line = _in_a_line(node), getattr(node, "lineno", self._line)
        names = [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]
        own: list[Hashable] = [
            self._identity(frame.names[name]) if name in frame.names else name for name in names
        ]
        if _NEVER_THE_SAME.search(text):
            own.append((line, node.col_offset, self._turns))
        self._missing.setdefault((text, line), why)
        made = self._any_number(text, tuple(own), self._numbers_behind(node, frame))
        if isinstance(node, ast.Call) and (given := self._given_to(node, frame)):
            self.called[made.step] = Called(text, "", given)
        self._behind_calls(node, frame, line)
        return made

    def _behind_calls(self, node: ast.expr, frame: _Frame, line: int) -> None:
        """What lists and objects are behind a call whose result is used.

        ``last = todo.unknown()`` may change ``todo``. That a function changes what it is given is
        rare where it returns something as well; that it does not is taken for granted, and said.
        """
        for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)):
            owner = call.func.value if isinstance(call.func, ast.Attribute) else None
            if isinstance(owner, ast.Name) and isinstance(frame.names.get(owner.id), Seq | Record):
                if isinstance(call.func, ast.Attribute) and call.func.attr not in _KEEPS:
                    self._spoil(owner.id, frame, line)
                continue
            function = self.quietly(call.func, frame)
            name = function.name if isinstance(function, Named) else ""
            for part in (*call.args, *(k.value for k in call.keywords)):
                held = frame.names.get(part.id) if isinstance(part, ast.Name) else None
                if not isinstance(held, Seq | Record) and not getattr(held, "kind", None):
                    continue
                if name.startswith("heapq."):
                    self._spoil(_in_a_line(part), frame, line)
                elif not library.is_a_thing(name):
                    self.assume(f"{_in_a_line(call.func)} does not change {_in_a_line(part)}")

    def _given_to(self, node: ast.Call, frame: _Frame) -> tuple[tuple[str, int], ...]:
        """What a function that is not read is asked for, if it is nothing but numbers."""
        if node.keywords or not isinstance(node.func, ast.Name | ast.Attribute):
            return ()
        out: list[tuple[str, int]] = []
        for k, part in enumerate(node.args, start=1):
            try:
                value = self.quietly(part, frame)
                if not isinstance(value, Real | Param | Known) or isinstance(part, ast.Starred):
                    return ()
                out.append((f"argument {k}", self.real(value)))
            except Unreadable:
                return ()
        return tuple(out)

    def _any_number(self, text: str, own: Hashable, behind: Sequence[int] = ()) -> Real:
        """A number that can be any, and is the same one for the same text and ``own``."""
        key = text, own
        if key not in self._names_of:
            self._times[text] += 1
            times = self._times[text]
            self._names_of[key] = as_unread(text) + (f"#{times}" if times > 1 else "")
        name = self._names_of[key]
        step = self.builder.add(Step("call", tuple(behind)[:_MOST_NUMBERS], name=name))
        self.called.setdefault(step, Called(name, "", ()))
        return self._new(step)

    def _numbers_behind(self, node: ast.AST, frame: _Frame) -> list[int]:
        """The steps on which something unread depends: the numbers that its text speaks of."""
        out: dict[int, None] = {}
        called = {id(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}
        waiting: list[ast.AST] = [node]
        while waiting:
            own = waiting.pop()
            value: Value | None = None
            if isinstance(own, ast.Name):
                value = frame.names.get(own.id)
            elif isinstance(own, ast.Attribute) and id(own) not in called:
                base = own.value
                held = frame.names.get(base.id) if isinstance(base, ast.Name) else None
                if isinstance(held, Param):
                    whole = Param(f"{held.name}.{own.attr}")
                    value = self._set.get((self._identity(held), own.attr), whole)
            if value is None:
                waiting.extend(ast.iter_child_nodes(own))
                continue
            for _, leaf in itertools.islice(leaves(value), _MOST_NUMBERS):
                if isinstance(leaf, Real):
                    out[leaf.step] = None
                elif isinstance(leaf, Param) and leaf.kind is None:
                    out[self.builder.input(leaf.name)] = None
        return list(out)

    def _identity(self, value: Value) -> Hashable:
        """What two values have in common if they are the same one."""
        match value:
            case Real():
                return "step", value.step
            case Param():
                return "input", value.name
            case Known():
                return "known", repr(value.value)
            case Named():
                return value.kind, value.name
            case Method():
                return "method", value.symbol, self._identity(value.receiver)
            case Closure():
                return "function", value.path, value.node.lineno, value.node.col_offset
            case Infinite():
                return "infinite", value.sign
            case Seq() | Record():
                parts = list(itertools.islice(leaves(value), _MOST_PARTS + 1))
                if len(parts) > _MOST_PARTS:
                    return "new", next(self._never)
                return (
                    value.kind or "dict",
                    tuple((label, self._identity(leaf)) for label, leaf in parts),
                )
        return "new", next(self._never)

    def _number_of(self, value: Named) -> int:
        """A name of another package has one value, and nobody here knows which."""
        if not self._here():
            return super()._number_of(value)
        self._missing.setdefault((value.name, self._line), "it is a name of another package")
        return self._any_number(value.name, "").step

    # --- conditions ------------------------------------------------------------------------------

    def truth(self, value: Value) -> bool:
        if isinstance(value, Real) and self._here():
            step = self.builder.steps[value.step]
            if step.op == "call":
                return self._either_way(value.step)
        return super().truth(value)

    def _either_way(self, step: int) -> bool:
        """The answer to a condition that is not read: one on this way, the other on another."""
        if step in self._answered:
            return self._answered[step]
        text = self.builder.steps[step].name
        if self._closed or self._frozen or self.merging or len(self._open) >= _MOST_OPEN:
            raise Unreadable(f"{text} decides", self._line)
        holds = self._take_a_way()
        self._answered[step] = holds
        self._open.append((text, holds, self._line))
        return holds

    def _take_a_way(self) -> bool:
        if self._frozen:
            raise Unreadable("how often a loop turns depends on the inputs", self._line)
        return super()._take_a_way()

    def condition(self, node: ast.expr, frame: _Frame) -> bool:
        parts = isinstance(node, ast.BoolOp) or (
            isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)
        )
        if parts or not self._here():
            return super().condition(node, frame)
        try:
            return super().condition(node, frame)
        except Unreadable as exc:
            if self._closed or self._frozen or self.merging:
                raise
            return self._either_way(self._stands_for(node, frame, exc.reason).step)

    def _quietly_condition(self, node: ast.expr, frame: _Frame) -> bool | None:
        """The answer, or ``None`` where something in it is not read; it is asked again then."""
        if not self._here():
            return super()._quietly_condition(node, frame)
        before, self._closed = self._closed, True
        try:
            return self.condition(node, frame)
        except Unreadable:
            return None
        finally:
            self._closed = before

    def _undecided(self, node: ast.If, frame: _Frame) -> bool:
        if not self._here():
            return super()._undecided(node, frame)
        return self.condition(node.test, frame)

    def _fits(self, pattern: ast.pattern, subject: Value, frame: _Frame) -> bool:
        try:
            return super()._fits(pattern, subject, frame)
        except Unreadable as exc:
            if not self._here() or isinstance(pattern, ast.MatchOr | ast.MatchAs):
                raise
            text = f"{self._said_of(subject)} is {ast.unparse(pattern)}"
            self._missing.setdefault((text, pattern.lineno), exc.reason)
            return self._either_way(self._any_number(text, self._identity(subject)).step)

    def _said_of(self, value: Value) -> str:
        if isinstance(value, Real):
            name = self.builder.steps[value.step].name
            return unread_text(name) or name or "it"
        return value.name if isinstance(value, Param | Named) else "it"

    def items(self, value: Value) -> list[Value]:
        text = self._said_of(value) if isinstance(value, Real) and self._here() else ""
        try:
            return super().items(value)
        except Unreadable as exc:
            if not text or exc.array:
                raise
            raise Unreadable(f"what is in {text} is not known", self._line) from None

    # --- statements ------------------------------------------------------------------------------

    def _statement(self, node: ast.stmt, frame: _Frame) -> None:
        try:
            super()._statement(node, frame)
        except Unreadable as exc:
            if not self._here():
                raise
            if self.lengthen(exc.array):
                raise _Again from None
            self._pass_over(node, frame, exc)

    def _pass_over(self, node: ast.stmt, frame: _Frame, why: Unreadable) -> None:
        """Go on behind a statement that is not read: what it may have changed can be anything."""
        if _ends_a_turn(node):  # and then nobody knows what of the loop around it is carried out
            raise why
        own = _parts_of(node)
        text = _in_a_line(node).split(":")[0] if hasattr(node, "body") else _in_a_line(node)
        self._missing.setdefault((text, node.lineno), why.reason)
        if any(isinstance(n, ast.Return) for n in own):
            self._elsewhere.append(node.lineno)
        if self._tries and any(isinstance(n, ast.Raise) for n in own):
            self._tries[-1] = True
        for part in own:
            match part:
                case ast.Name(ctx=ast.Store() | ast.Del()):
                    frame.names[part.id] = self._after(part.id, node.lineno)
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    frame.names[part.name] = self._after(part.name, node.lineno)
                case ast.alias():
                    name = part.asname or part.name.partition(".")[0]
                    frame.names[name] = self._after(name, node.lineno)
                case ast.Attribute(ctx=ast.Store()):
                    self._after_a_change(part, frame, node.lineno)
                case ast.Subscript(ctx=ast.Store() | ast.Del()):
                    self._change_in(part.value, frame, node.lineno)
                case ast.Expr(value=ast.Call() as call):
                    self._after_a_call(call, frame, node.lineno)
                case ast.Call(func=ast.Attribute(value=ast.Name(id=name), attr=method)):
                    if isinstance(frame.names.get(name), Seq | Record) and method not in _KEEPS:
                        self._spoil(name, frame, node.lineno)  # last = stack.pop()

    def _after(self, name: str, line: int) -> Real:
        """What a name stands for behind a statement that is not read, or an attribute."""
        made = self._any_number(f"{name} after line {line}", self._turns)
        self._call_it(made, name.rpartition(".")[2], lent=False)
        return made

    def _after_a_change(self, target: ast.Attribute, frame: _Frame, line: int) -> None:
        owner = self.quietly(target.value, frame)
        new = self._after(_in_a_line(target), line)
        if isinstance(owner, Record):
            owner.fields[target.attr] = new
        else:
            self._set[self._identity(owner), target.attr] = new

    def _change_in(self, node: ast.expr, frame: _Frame, line: int) -> None:
        """What a name refers to was changed somewhere inside."""
        while isinstance(node, ast.Subscript):
            node = node.value
        if isinstance(node, ast.Attribute):
            self._after_a_change(node, frame, line)
        elif isinstance(node, ast.Name):
            self._spoil(node.id, frame, line)

    def _spoil(self, name: str, frame: _Frame, line: int) -> None:
        """A name, and every other one for the same list or object, stands for anything now."""
        old = frame.names.get(name)
        if old is None or isinstance(old, Named | Closure | Method):
            return
        if isinstance(old, Param) and old.kind is not None:
            self._touch(old, line)
            return
        for other, value in list(frame.names.items()):
            if other == name or (isinstance(old, Seq | Record) and _holds(value, old)):
                frame.names[other] = self._after(other, line)

    def _touch(self, value: Value, line: int) -> None:
        """An object may have been changed: what was set before, and every attribute of it."""
        own = self._identity(value)
        self._touched[own] = line
        for key in [key for key in self._set if key[0] == own]:
            del self._set[key]

    def _after_a_call(self, call: ast.Call, frame: _Frame, line: int) -> None:
        """What a function that is not read may have changed, if it is not one that only looks."""
        text = _in_a_line(call.func)
        if _LOOKS.search(text):
            return
        if isinstance(call.func, ast.Attribute) and call.func.attr not in _KEEPS:
            owner = call.func.value
            while isinstance(owner, ast.Attribute | ast.Subscript):
                owner = owner.value
            if isinstance(owner, ast.Name) and owner.id in frame.names:
                self._spoil(owner.id, frame, line)
        for given in (*call.args, *(k.value for k in call.keywords)):
            inner = given.value if isinstance(given, ast.Starred) else given
            if isinstance(inner, ast.Name):
                self._spoil(inner.id, frame, line)

    def _expression(self, node: ast.Expr, frame: _Frame) -> None:
        try:
            super()._expression(node, frame)
        except Unreadable:
            if not self._here():
                raise
            call = node.value.value if isinstance(node.value, ast.Await) else node.value
            if isinstance(call, ast.Call):
                text = _in_a_line(call)
                if _LOOKS.search(_in_a_line(call.func)):
                    self.assume(f"{text} changes nothing")
                else:
                    self._missing.setdefault((text, node.lineno), "nobody uses what it returns")
                    self._after_a_call(call, frame, node.lineno)

    def _with(self, node: ast.With, frame: _Frame) -> None:
        if not self._here():
            super()._with(node, frame)
            return
        for item in node.items:
            call = item.context_expr
            name = _in_a_line(call.func if isinstance(call, ast.Call) else call)
            self.assume(f"with {name} changes nothing that is worked out")
            if item.optional_vars is not None:
                made = self._stands_for(call, frame, "a context is entered")
                self._store(item.optional_vars, made, frame)
        self._run(node.body, frame)

    def _is_caught(self) -> bool:
        return bool(self._tries) and self._here()

    def _try(self, node: ast.Try, frame: _Frame) -> None:
        """An exception that the source raises itself goes to the handler that is meant for it."""
        if not self._here() or not node.handlers:
            super()._try(node, frame)
            return
        self._tries.append(False)
        raised: _Raise | None = None
        try:
            self._run(node.body, frame)
        except _Raise as exc:
            raised = exc
        finally:
            lost = self._tries.pop()
        if raised is not None:
            said = raised.text.rpartition(".")[2]
            fitting = [h for h in node.handlers if _catches(h, said)]
            if not fitting:
                raise raised
            if fitting[0].name is not None:
                frame.names[fitting[0].name] = self._after(fitting[0].name, node.lineno)
            self._run([*fitting[0].body, *node.finalbody], frame)
            return
        self._line = node.lineno
        self.assume(f"nothing else is raised in the try at line {node.lineno}")
        self._run([*node.orelse, *node.finalbody], frame)
        if lost:  # and then the names have the values that the handler gives them
            self._pass_over(node, frame, Unreadable("an error may be raised and caught"))

    def _while(self, node: ast.While, frame: _Frame) -> None:
        """A loop whose number of turns is known; any other one is passed over as a whole."""
        if not self._here():
            super()._while(node, frame)
            return
        while self._still(node.test, frame):
            self._turn()
            try:
                self._run(node.body, frame)
            except _Continue:
                continue
            except _Break:
                return
        self._run(node.orelse, frame)

    def _still(self, node: ast.expr, frame: _Frame) -> bool:
        before, self._frozen = self._frozen, True
        try:
            return self.condition(node, frame)
        finally:
            self._frozen = before

    # --- names, attributes, parts ----------------------------------------------------------------

    def attribute(self, value: Value, name: str, frame: _Frame) -> Value:
        if not self._here() or not isinstance(value, Param | Real):
            return super().attribute(value, name, frame)
        own = self._identity(value)
        if (own, name) in self._set:
            return self._set[own, name]
        found = super().attribute(value, name, frame)
        if own in self._touched and isinstance(found, Param):
            made = self._any_number(f"{found.name} after line {self._touched[own]}", "")
            self._call_it(made, name, lent=False)
            return made
        return found

    def _store(self, target: ast.expr, value: Value, frame: _Frame) -> None:
        if self._here() and isinstance(target, ast.Attribute):
            made = self.quietly(target.value, frame)
            if isinstance(made, Record) and made.kind is not None:
                made.fields[target.attr] = value
            else:
                self._set[self._identity(made), target.attr] = value
            self._call_it(value, target.attr, lent=False)
            return
        super()._store(target, value, frame)

    def _unpack(self, target: ast.Tuple | ast.List, value: Value, frame: _Frame) -> None:
        try:
            super()._unpack(target, value, frame)
        except Unreadable:
            if not self._here() or not isinstance(value, Real):
                raise
            text = self._said_of(value)
            for k, part in enumerate(target.elts):
                inner = part.value if isinstance(part, ast.Starred) else part
                name = f"{text}[{k}]"
                self._store(inner, self._any_number(name, (value.step, k), [value.step]), frame)

    def _any_number_of(self, name: str, line: int) -> None:
        """``*args`` and ``**kwargs``: what is taken out of them is not read, and has a name."""

    def _strange_decorator(self, name: str, line: int, path: str) -> None:
        if not self._here():
            super()._strange_decorator(name, line, path)
        self._line = line
        self.assume(f"the decorator {name} leaves what it returns as it is")
        self._missing[f"@{name}", line] = "it may change what the function returns"

    def _changed_for_the_next(self, name: str, line: int, path: str) -> None:
        self._line = line
        self.assume(f"{name} has the values that its module gives it")

    # --- what comes out --------------------------------------------------------------------------

    def _numbers_in(
        self, value: Value, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> tuple[list[tuple[str, int]], list[tuple[str, str]]]:
        """The numbers that are returned, or else those that an object has got."""
        results: list[tuple[str, int]] = []
        others: list[tuple[str, str]] = []
        parts = list(leaves(value))
        if value == Known(None) or not parts:
            parts = [
                (f".{name}{label}", leaf)
                for (_, name), own in self._set.items()
                for label, leaf in leaves(own)
            ]
        for label, leaf in parts:
            word = self._word(leaf)
            if word:
                others.append((label, word))
                continue
            try:
                results.append((label, self.real(leaf)))
            except Unreadable as exc:
                if self.lengthen(exc.array):
                    raise _Again from None
                others.append((label, f"not read: {exc.reason} (line {exc.line})"))
        return results, others


@functools.lru_cache(maxsize=1024)
def _parts_of(node: ast.stmt) -> tuple[ast.AST, ...]:
    """A statement and all that is in it, without what is in a function that it defines."""
    return node, *_own_nodes(node)


def _holds(value: Value, part: Value) -> bool:
    """Whether a value is another one, or has it somewhere inside."""
    if value is part:
        return True
    if isinstance(value, Seq):
        return any(_holds(own, part) for own in value.items)
    return isinstance(value, Record) and any(_holds(own, part) for own in value.fields.values())


def _ends_a_turn(node: ast.AST) -> bool:
    """Whether a statement has a ``break`` or a ``continue`` for a loop around it."""
    if isinstance(node, ast.Break | ast.Continue):
        return True
    if isinstance(node, ast.For | ast.AsyncFor | ast.While):  # its else belongs to the one around
        return any(map(_ends_a_turn, node.orelse))
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.expr):
        return False
    return any(map(_ends_a_turn, ast.iter_child_nodes(node)))


def _catches(handler: ast.ExceptHandler, name: str) -> bool:
    """Whether an ``except`` is for an exception, as far as their names say it."""
    if handler.type is None:
        return True
    own = {n.id for n in ast.walk(handler.type) if isinstance(n, ast.Name)}
    own |= {n.attr for n in ast.walk(handler.type) if isinstance(n, ast.Attribute)}
    return name in own or "Exception" in own or "BaseException" in own
