"""What the reader knows of Python's built-in functions, ``math`` and ``numpy``.

A function that is not listed here is not guessed at: its result is not read, and the reason names
it. For the listed ones the steps are those that the library carries out, as far as they are
documented; where the order of a sum is up to the library, the step says so (``total``, ``dot``).
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING, Final

from ykn.reading import enums, objects
from ykn.reading.arrays import (
    along,
    array_of,
    elementwise,
    flat,
    is_whole,
    joined,
    reshaped,
    shape_of,
    squeezed,
    transposed,
)
from ykn.reading.same import entry
from ykn.reading.values import (
    TEXT_METHODS,
    Closure,
    Infinite,
    Known,
    Method,
    Named,
    NumberMember,
    Opaque,
    Param,
    Real,
    Record,
    Seq,
    Unreadable,
    Value,
    Word,
    matrix_name,
    matrix_unknown,
    member_behind,
)
from ykn.rounding.program import Step

if TYPE_CHECKING:
    from ykn.reading.interpreter import Interpreter

__all__ = ["call", "constant", "method", "product"]

#: Modules that offer the functions of another under the same names.
_ALIASES: Final = {
    **dict.fromkeys(("jax.numpy", "autograd.numpy", "numpy.core", "cupy", "dask.array"), "numpy"),
    "jax.scipy": "scipy",
}
#: Functions of ``torch`` that do with each number what the function of ``numpy`` does.
_TORCH: Final = frozenset(
    {"sqrt", "exp", "log", "log2", "log10", "log1p", "expm1", "sin", "cos", "tan", "sinh", "cosh"}
    | {"tanh", "asin", "acos", "atan", "asinh", "acosh", "atanh", "abs", "absolute", "square"}
    | {"arcsin", "arccos", "arctan", "atan2", "arctan2", "hypot", "maximum", "minimum", "add"}
    | {"subtract", "multiply", "divide", "true_divide", "negative", "pi", "inf", "e", "sign"}
)

#: Functions that ask an object of a class for what they give.
_OF_OBJECTS: Final = {"abs": "__abs__", "float": "__float__", "int": "__int__", "iter": "__iter__"}

#: Functions of one number that are one step.
_ONE: Final[dict[str, str]] = {
    **{f"math.{n}": n for n in ("sqrt", "exp", "log2", "log10", "log1p", "expm1")},
    **{f"math.{n}": n for n in ("sin", "cos", "tan", "asin", "acos", "atan")},
    **{f"math.{n}": n for n in ("sinh", "cosh", "tanh", "asinh", "acosh", "atanh")},
    **{f"numpy.{n}": n for n in ("sqrt", "exp", "log", "log2", "log10", "log1p", "expm1")},
    **{f"numpy.{n}": n for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh")},
    **{f"numpy.arc{n}": f"a{n}" for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh")},
    **{f"numpy.a{n}": f"a{n}" for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh")},
    **{f"math.{n}": n for n in ("erf", "erfc", "gamma", "lgamma", "cbrt")},
    **{f"scipy.special.{n}": n for n in ("erf", "erfc", "gamma", "cbrt")},
    "scipy.special.gammaln": "lgamma",
    "numpy.cbrt": "cbrt",
    "math.fabs": "absolute",
    "numpy.fabs": "absolute",
    "numpy.absolute": "absolute",
    "numpy.abs": "absolute",
    "abs": "absolute",
    "numpy.negative": "negate",
}
#: Functions of two numbers that are one step.
_TWO: Final[dict[str, str]] = {
    "math.atan2": "atan2",
    "numpy.arctan2": "atan2",
    "numpy.atan2": "atan2",
    "numpy.hypot": "hypot",
    "numpy.maximum": "maximum",
    "numpy.minimum": "minimum",
    "numpy.fmax": "maximum",
    "numpy.fmin": "minimum",
}
_ARITHMETIC: Final = {
    "numpy.add": "add",
    "numpy.subtract": "subtract",
    "numpy.multiply": "multiply",
    "numpy.divide": "divide",
    "numpy.true_divide": "divide",
    "operator.add": "add",
    "operator.sub": "subtract",
    "operator.mul": "multiply",
    "operator.truediv": "divide",
}
#: Functions that hand on what they are given.
_SAME: Final = frozenset(
    {
        "float",
        "numpy.float64",
        "numpy.double",
    }
)
#: Kinds of numbers that a function of NumPy can be asked for with ``dtype``: the usual floats.
_FLOATS: Final = frozenset({"float", "numpy.float64", "numpy.double", "numpy.float_"})
_FLOAT_NAMES: Final = frozenset({"float", "float64", "double", "d", "f8", "<f8", "=f8"})
_INTEGERS: Final = frozenset({"int", "numpy.int64", "numpy.int32", "numpy.int_", "numpy.intp"})
_JUMPS: Final = frozenset(
    {
        "round",
        "int",
        "math.floor",
        "math.ceil",
        "math.trunc",
        "math.fmod",
        "math.remainder",
        "numpy.floor",
        "numpy.ceil",
        "numpy.trunc",
        "numpy.rint",
        "numpy.round",
        "numpy.mod",
        "numpy.fmod",
        "numpy.remainder",
        "divmod",
    }
)


#: Functions of ``math`` that go through a sequence.
_OF_SEQUENCES: Final = frozenset({"math.prod", "math.fsum", "math.dist", "math.sumprod"})
#: What the names of these modules stand for is a function, a type or a module, but for those
#: with a value that :func:`constant` knows.
_OF_THINGS: Final = tuple(
    f"{module}."
    for module in (
        *("abc", "cmath", "collections", "copy", "dataclasses", "decimal", "enum", "fractions"),
        *("functools", "itertools", "math", "numbers", "numpy", "operator", "scipy"),
        *("statistics", "typing", "typing_extensions", "warnings"),
    )
)
_ANSWERS: Final = {
    "numpy.True_": True,
    "numpy.False_": False,
    "typing.TYPE_CHECKING": False,
    "typing_extensions.TYPE_CHECKING": False,
}


def _refuses_arrays(name: str) -> bool:
    """Whether Python raises an error when it gets several numbers at once for one."""
    return name.startswith("math.") and name not in _OF_SEQUENCES


def _plain(name: str) -> str:
    """The name that the tables use: a method of an alias module is that of the module."""
    module, _, last = name.rpartition(".")
    if module == "torch" and last in _TORCH:
        return f"numpy.{last}"
    for alias, module in _ALIASES.items():
        if name.startswith(alias + "."):
            return module + name[len(alias) :]
    return name


def is_a_thing(name: str) -> bool:
    """Whether a name of another package is surely a function, a type or a module.

    ``other.DEBUG`` can be False, None or a text, and only who reads ``other`` knows which. A name
    that is written like ``DataFrame`` is that of a class.
    """
    last = name.rpartition(".")[2]
    if last.startswith("__") or _plain(name).startswith("scipy.constants."):
        return False
    return _plain(name).startswith(_OF_THINGS) or (last[:1].isupper() and not last.isupper())


def constant(reader: Interpreter, name: str) -> Value | None:
    """The value of ``numpy.pi`` and its like; ``None`` for what is no constant."""
    name = _plain(name)
    if name in _ANSWERS:
        return Known(_ANSWERS[name])
    module, _, last = name.rpartition(".")
    if module in ("math", "numpy", "scipy", "scipy.constants", "cmath") and last in ("pi", "e"):
        if (module, last) == ("scipy.constants", "e"):
            return Param(name)  # the charge of an electron
        return reader.constant(last)
    if name == "math.tau":
        return reader.step("multiply", reader.number(2).step, reader.constant("pi").step)
    if name == "numpy.newaxis":
        return Known(None)
    if last in ("inf", "infty") and module in ("math", "numpy"):
        return Infinite(1)
    if last == "nan" and module in ("math", "numpy"):
        return Opaque("nan is used", reader._line)
    if (
        module == "scipy.constants"
        and last.isidentifier()
        and last not in ("value", "physical_constants")
    ):
        return Param(name)
    return None


def call(
    reader: Interpreter, function: Named, args: list[Value], keywords: Mapping[str, Value]
) -> Value:
    """What a function of a library returns."""
    name = _plain(function.name)
    for value in (*args, *keywords.values()):
        if isinstance(value, Opaque) and name not in ("isinstance", "len", "type", "hasattr"):
            return value
    if name.startswith("numpy.") and any(map(_is_iterator, args)):
        raise Unreadable(f"{name} takes an iterator for one thing", reader._line)
    of_an_object = _of_object(reader, name, args)
    if of_an_object is not None:
        return of_an_object
    left = set(keywords) - _UNDERSTOOD.get(name, frozenset())
    if left and name not in ("dict", "dataclasses.replace"):
        # what an argument with a name changes is not guessed at
        return Opaque(f"{name} is called with {min(left)}=, which is not read", reader._line)
    if _refuses_arrays(name) and any(isinstance(value, Seq) for value in args):
        arrays = all(value.kind == "array" for value in args if isinstance(value, Seq))
        raise Unreadable(
            f"{name} takes numbers, and this is {'an array' if arrays else 'a sequence'}: "
            "Python raises an error here",
            reader._line,
        )
    if name in _SPECIAL:
        return _SPECIAL[name](reader, args, keywords)
    if name in _JUMPS:
        exact = [reader.exact(value) for value in args]
        if name == "int" and exact and exact[0] is not None:
            return Known(int(exact[0]))
        if (
            name == "int"
            and args
            and isinstance(args[0], Param)
            and args[0].name in reader.guesses.counts
        ):
            return args[0]
        raise Unreadable(f"{name} jumps from one value to another", reader._line)
    if name in _SAME and len(args) == 1:
        return _same(reader, name, args[0])
    if name in _ONE and len(args) == 1:
        whole = reader.whole(args[0])
        if name == "abs" and whole is not None:
            return Known(abs(whole))
        if name == "abs" and isinstance(args[0], Seq) and args[0].kind != "array":
            raise Unreadable("abs of a sequence: Python raises an error here", reader._line)
        return reader.each(_ONE[name], args[0])
    if name in _TWO and len(args) == 2:
        return reader.each(_TWO[name], *args)
    if name in _ARITHMETIC and len(args) == 2:
        return reader.arithmetic(_ARITHMETIC[name], args[0], args[1])
    return Opaque(f"{function.name} is called, which is not read", reader._line)


def _is_iterator(value: Value) -> bool:
    return isinstance(value, Seq) and value.kind in ("iterator", "used")


def _of_object(reader: Interpreter, name: str, args: list[Value]) -> Value | None:
    """What a function gives for an object of a class of the project that has a method for it."""
    given = [value for value in args if objects.class_of(reader, value) is not None]
    if not given:
        return None
    if name in _OF_OBJECTS and len(args) == 1:
        return objects.turned(reader, _OF_OBJECTS[name], args[0])
    if name == "len" and isinstance(args[0], Param | Record):
        return objects.counted(reader, args[0])
    if name.startswith("numpy.") or (name in ("max", "min") and len(args) > 1):
        raise objects.refuse(reader, given[0])
    return None  # it goes through the object, or asks for its float


def method(value: Seq, name: str) -> Value | None:
    """A method of an array or a list: the function of the module that does the same."""
    if name in _METHODS and value.kind == "array":
        return Method(f"numpy.{name}", value)
    if name in ("flatten", "tolist", "item") and value.kind == "array":
        return Method(f"numpy.ndarray.{name}", value)
    if name == "copy" and value.kind == "list":
        return Method("copy.copy", value)
    return None


# --- one by one -------------------------------------------------------------------------------


def _same(reader: Interpreter, name: str, value: Value) -> Value:
    if isinstance(value, Seq):
        if name == "float":
            raise Unreadable("a sequence is used as a number", reader._line)
        return array_of(value, reader._line, whole=False)
    if isinstance(value, Infinite):
        return value
    if isinstance(value, Known) and isinstance(value.value, str):
        if value.value.strip().lower().lstrip("+-") in ("inf", "infinity"):
            return Infinite(-1 if value.value.strip().startswith("-") else 1)
        raise Unreadable("a number is made from a text", reader._line)
    if name in ("float", "numpy.float64", "numpy.double"):
        return Real(reader.real(value))
    return value


def _wanted(reader: Interpreter, asked: Value | None) -> bool | None:
    """What ``dtype`` asks for: ``False`` for floats, ``True`` for whole numbers, else ``None``."""
    if asked is None or asked == Known(None):
        return None
    if isinstance(asked, Known) and asked.value in _FLOAT_NAMES:
        return False
    if isinstance(asked, Named) and asked.name in _FLOATS | _INTEGERS:
        return asked.name in _INTEGERS
    raise Unreadable("numbers of another kind are asked for with dtype", reader._line)


def _made(copies: bool) -> Callable[..., Value]:
    """``numpy.array`` makes a copy, ``numpy.asarray`` only of what is no array yet."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if not args or len(args) > 2:
            return Opaque("an array is made in a way that is not read", reader._line)
        value = args[0]
        whole = _wanted(reader, args[1] if len(args) > 1 else keywords.get("dtype"))
        if keywords.get("copy", Known(True)) not in (Known(True), Known(None)):
            return Opaque("an array is made with copy=, which is not read", reader._line)
        if isinstance(value, Known) and isinstance(value.value, range):
            value = Seq(reader.items(value), "list")
        if whole and not is_whole(value):
            raise Unreadable("numbers are cut to whole ones with dtype", reader._line)
        if isinstance(value, Param) and value.kind is None:
            return replace(value, converted=True)
        if not isinstance(value, Seq):
            return value if whole is None or whole else _same(reader, "numpy.float64", value)
        if value.kind == "array" and not copies and whole in (None, value.whole):
            return value
        return array_of(value, reader._line, whole=whole)

    return run


def _copied(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``copy.copy``: a new list has the same elements in it."""
    value = args[0]
    if isinstance(value, Seq):
        return (
            array_of(value, reader._line) if value.kind == "array" else Seq(value.items, value.kind)
        )
    if isinstance(value, Record):
        return Record(dict(value.fields), value.kind)
    return value


def _items(reader: Interpreter, args: Sequence[Value]) -> list[Value]:
    """The arguments, or the elements of the only one."""
    return reader.items(args[0]) if len(args) == 1 else list(args)


def _largest(op: str) -> Callable[[Interpreter, list[Value]], Value]:
    def run(reader: Interpreter, items: list[Value]) -> Value:
        ends = [item.sign for item in items if isinstance(item, Infinite)]
        most = 1 if op == "maximum" else -1
        if most in ends:
            return Infinite(most)
        items = [item for item in items if not isinstance(item, Infinite)]
        if not items and ends:
            return Infinite(-most)
        if not items:
            raise Unreadable("the largest of nothing", reader._line)
        known = [reader.whole(item) for item in items]
        if all(n is not None for n in known):
            numbers = [n for n in known if n is not None]
            return Known(max(numbers) if op == "maximum" else min(numbers))
        for item in items:
            reader.real(item)  # refuses what is no number
        out = items[0]
        for item in items[1:]:
            out = reader.each(op, out, item)
        return out

    return run


def _extreme(op: str) -> Callable[..., Value]:
    """``max(a, b)`` and ``max(list)`` of Python."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        return _largest(op)(reader, _items(reader, args))

    return run


def _shaped(reader: Interpreter, value: Value) -> Value:
    """An array, or a number that stands in the source: of anything else no shape is known.

    ``numpy.sum(x**2)`` is one thing for a number and another one for an array.
    """
    if isinstance(value, Seq | Known | Infinite | Opaque):
        return value
    if isinstance(value, Real) and reader.exact(value) is not None:
        return value
    steps = reader.builder.steps
    if isinstance(value, Param) or steps[reader.real(value)].op == "call":
        reader.items(value)  # says whose length it is that is not known
    names = reader.inputs_of(value)
    # books write a matrix with a capital letter: in x @ P @ x it is P that has rows
    own = min(names, key=lambda name: (not name[:1].isupper(), name), default="something")
    told = f" (say it with --shape {own}=3)" if names else ""
    said = f"whether {own} is a number or an array is not known{told}"
    raise Unreadable(said, reader._line, array=own if "[" in own else "")


def _over(run: Callable[[Interpreter, list[Value]], Value]) -> Callable[..., Value]:
    """A function of NumPy: of all numbers of an array, or of each row along ``axis``."""

    def of(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if not args or len(args) > 2:
            return Opaque(
                "a function of an array is called in a way that is not read", reader._line
            )
        value = _shaped(reader, args[0])
        axis = args[1] if len(args) > 1 else keywords.get("axis", Known(None))
        if axis == Known(None):
            shape_of(value, reader._line)
            return run(reader, flat(value))
        place = reader.settle(axis)
        if place is None:
            return Opaque("an axis that is not known", reader._line)
        return along(value, place, lambda row: run(reader, row), reader._line)

    return of


def total(reader: Interpreter, items: Sequence[Value]) -> Value:
    """A sum in an order that is not known."""
    known = [reader.whole(item) for item in items]
    if all(n is not None for n in known):
        return Known(sum(n for n in known if n is not None))
    if any(isinstance(item, Seq) for item in items):
        out = items[0]
        for item in items[1:]:
            out = reader.arithmetic("add", out, item)
        return out
    steps = [reader.real(item) for item in items if reader.exact(item) != 0]
    if len(steps) < 2:
        return Real(steps[0]) if steps else reader.number(0)
    return reader.step("total", *steps)


def _sum(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    items = reader.items(args[0])
    start = keywords.get("start", args[1] if len(args) > 1 else Known(0))
    return total(reader, [start, *items])


def _mean(reader: Interpreter, items: list[Value]) -> Value:
    return reader.arithmetic("divide", total(reader, items), Known(len(items)))


def _multiplied(reader: Interpreter, items: list[Value]) -> Value:
    out: Value = Known(1)
    for item in items:
        out = item if out == Known(1) else reader.arithmetic("multiply", out, item)
    return out


def _product_of(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return _multiplied(reader, reader.items(args[0]))


def _exact_sum(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    steps = [reader.real(item) for item in reader.items(args[0])]
    return reader.step("fsum", *steps) if steps else reader.number(0)


def _hypot(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return reader.step("hypot", *(reader.real(arg) for arg in args))


def _distance(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    pair = [Seq(reader.items(arg), "array") for arg in args]
    gap = reader.arithmetic("subtract", *pair)
    return reader.step("hypot", *(reader.real(item) for item in reader.items(gap)))


def _logarithm(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    top = reader.each("log", args[0])
    if len(args) == 1:
        return top
    return reader.arithmetic("divide", top, reader.each("log", args[1]))


def _power(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return reader.raise_to(args[0], args[1])


def _square(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return reader.arithmetic("multiply", args[0], args[0])


def _degrees(up: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        half, turn = reader.number(180), reader.constant("pi")
        pair = (half, turn) if up else (turn, half)
        return reader.arithmetic("multiply", args[0], reader.arithmetic("divide", *pair))

    return run


def product(reader: Interpreter, a: Value, b: Value, *, numbers: bool = True) -> Value:
    """``a @ b``, and ``numpy.dot`` of arrays, which also multiplies with a number."""
    for side in (a, b):
        if isinstance(side, Param) and side.kind is None and matrix_name(side.name):
            raise matrix_unknown(side.name, reader._line)
        if isinstance(_shaped(reader, side), Opaque):
            return side
    shapes = [shape_of(side, reader._line) for side in (a, b)]
    if not isinstance(a, Seq) or not isinstance(b, Seq):
        if not numbers:
            raise Unreadable("a number stands beside @", reader._line)
        return reader.arithmetic("multiply", a, b)
    if max(map(len, shapes)) > 2:
        raise Unreadable("arrays with more than two dimensions are multiplied", reader._line)
    whole = is_whole(a) and is_whole(b)
    if len(shapes[0]) == 2:
        rows = [product(reader, row, b) for row in a.items]
        return Seq(rows, "array", whole=whole)
    if len(shapes[1]) == 2:
        turned = transposed(_as_array(reader, b), reader._line)
        return Seq([product(reader, a, column) for column in turned.items], "array", whole=whole)
    if len(a.parts) != len(b.parts):
        raise Unreadable("vectors of different lengths are multiplied", reader._line)
    pairs = list(zip(a.items, b.items, strict=True))
    if whole:
        return Known(sum((reader.whole(x) or 0) * (reader.whole(y) or 0) for x, y in pairs))
    steps: list[int] = []
    for x, y in pairs:
        if reader.exact(x) != 0 and reader.exact(y) != 0:
            steps += [reader.real(x), reader.real(y)]
    return reader.step("dot", *steps) if steps else reader.number(0)


def _known_lengths(reader: Interpreter, args: Sequence[Value], count: int) -> list[Value]:
    """The arguments as arrays whose lengths are known."""
    if len(args) != count:
        raise Unreadable("a function of arrays is called in a way that is not read", reader._line)
    return [array_of(_shaped(reader, arg), reader._line) for arg in args]


def _dot(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 2:
        return Opaque("a product with out=, which is not read", reader._line)
    return product(reader, args[0], args[1])


def _matmul(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 2:
        return Opaque("a product with out=, which is not read", reader._line)
    return product(reader, args[0], args[1], numbers=False)


def _inner(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """The sum over the last axis of both: for matrices ``a @ b.T``."""
    a, b = _known_lengths(reader, args, 2)
    return product(reader, a, transposed(b, reader._line) if isinstance(b, Seq) else b)


def _vdot(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    a, b = _known_lengths(reader, args, 2)
    pair = [Seq(flat(side), "array", whole=is_whole(side)) for side in (a, b)]
    return product(reader, *pair)


def _cross(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """Of two vectors, or row by row."""
    a, b = _known_lengths(reader, args, 2)
    shapes = [shape_of(side, reader._line) for side in (a, b)]
    three = all(len(shape) in (1, 2) and shape[-1] == 3 for shape in shapes)
    if not three or not isinstance(a, Seq) or not isinstance(b, Seq):
        return Opaque("a cross product of vectors that do not have three parts", reader._line)
    whole = a.whole and b.whole

    def of(x: list[Value], y: list[Value]) -> Value:
        def part(i: int, j: int) -> Value:
            left = reader.arithmetic("multiply", x[i], y[j])
            return reader.arithmetic("subtract", left, reader.arithmetic("multiply", x[j], y[i]))

        return Seq([part(1, 2), part(2, 0), part(0, 1)], "array", whole=whole)

    if max(map(len, shapes)) == 1:
        return of(a.items, b.items)
    rows = [s[0] if len(s) == 2 else 1 for s in shapes]
    if len({*rows} - {1}) > 1:
        raise Unreadable("arrays of different lengths are combined", reader._line)
    each = [
        [reader.items(side.items[i if shape[0] > 1 else 0]) for i in range(max(rows))]
        if len(shape) == 2
        else [side.items] * max(rows)
        for side, shape in zip((a, b), shapes, strict=True)
    ]
    return Seq([of(x, y) for x, y in zip(*each, strict=True)], "array", whole=whole)


def _outer(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    a, b = _known_lengths(reader, args, 2)
    row = Seq(flat(b), "array", whole=is_whole(b))
    rows = [reader.arithmetic("multiply", x, row) for x in flat(a)]
    return Seq(rows, "array", whole=is_whole(a) and is_whole(b))


def _norm(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """The length of a vector and, without ``ord``, of all numbers of a matrix together."""
    if not args or len(args) > 3:
        return Opaque("a norm that is asked for in a way that is not read", reader._line)
    value = _shaped(reader, args[0])
    kind = args[1] if len(args) > 1 else keywords.get("ord", Known(None))
    axis = args[2] if len(args) > 2 else keywords.get("axis", Known(None))
    vectors = axis != Known(None) or len(shape_of(value, reader._line)) == 1

    def sizes(items: list[Value]) -> list[Value]:
        return [reader.each("absolute", item) for item in items]

    if kind == Known(None) or (kind == Known(2) and vectors):

        def run(reader: Interpreter, items: list[Value]) -> Value:
            row = Seq(items, "array")
            return reader.each("sqrt", product(reader, row, row))

    elif kind == Known(1) and vectors:

        def run(reader: Interpreter, items: list[Value]) -> Value:
            return total(reader, sizes(items))

    elif kind == Infinite(1) and vectors:

        def run(reader: Interpreter, items: list[Value]) -> Value:
            return _largest("maximum")(reader, sizes(items))

    else:
        return Opaque("a norm of another kind", reader._line)
    return _over(run)(reader, [value, axis], {})


def _clip(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 3:
        return Opaque("clip is called in a way that is not read", reader._line)
    return reader.each("minimum", reader.each("maximum", args[0], args[1]), args[2])


def _sign(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    def of(value: Value) -> Value:
        x, zero = reader.real(value), reader.number(0).step
        if reader.decide("<", x, zero):
            return Known(-1)
        return Known(0) if reader.decide("=", x, zero) else Known(1)

    return elementwise(of, args, reader._line, whole=all(map(is_whole, args)))


def _copysign(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    size = reader.each("absolute", args[0])
    negative = reader.decide("<", reader.real(args[1]), reader.number(0).step)
    return reader.negative(size) if negative else size


def _where(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 3:
        return Opaque("where is called in a way that is not read", reader._line)

    def pick(holds: Value, one: Value, other: Value) -> Value:
        return one if reader.truth(holds) else other

    return elementwise(pick, args, reader._line, whole=is_whole(args[1]) and is_whole(args[2]))


def _new(reader: Interpreter, shape: Sequence[Value], value: Value, whole: bool) -> Value:
    """A new array with the same number everywhere."""
    if not shape:
        return value
    n = reader.settle(shape[0])
    if n is None or not 0 <= n <= 1000:
        raise Unreadable("an array of a size that is not known", reader._line)
    rows = [_new(reader, shape[1:], value, whole) for _ in range(n)]
    return Seq(rows, "array", whole=whole)


def _unset(reader: Interpreter) -> Value:
    return Opaque("a number of numpy.empty that was never set", reader._line)


def _filled(value: Value | None) -> Callable[..., Value]:
    """``numpy.zeros`` and its like, which hold floats unless ``dtype`` says otherwise."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if not args or len(args) > 2:
            return Opaque("an array is made in a way that is not read", reader._line)
        whole = _wanted(reader, args[1] if len(args) > 1 else keywords.get("dtype"))
        first = args[0]
        shape = reader.items(first) if isinstance(first, Seq) else [first]
        return _new(reader, shape, value or _unset(reader), bool(whole))

    return run


def _full(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) not in (2, 3) or isinstance(args[1], Seq):
        return Opaque("an array is made in a way that is not read", reader._line)
    whole = _wanted(reader, args[2] if len(args) > 2 else keywords.get("dtype"))
    whole = is_whole(args[1]) if whole is None else whole
    if whole and not is_whole(args[1]):
        raise Unreadable("numbers are cut to whole ones with dtype", reader._line)
    first = args[0]
    shape = reader.items(first) if isinstance(first, Seq) else [first]
    return _new(reader, shape, args[1], whole)


def _like(value: Value | None, given: bool = False) -> Callable[..., Value]:
    """An array of the shape of another, which also holds the same kind of numbers."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if len(args) != 1 + given or any(isinstance(a, Seq) for a in args[1:]):
            return Opaque("an array is made in a way that is not read", reader._line)
        other = _shaped(reader, args[0])
        news = args[1] if given else value or _unset(reader)
        whole = _wanted(reader, keywords.get("dtype"))
        whole = is_whole(other) if whole is None else whole
        if whole and not is_whole(news) and not isinstance(news, Opaque):
            raise Unreadable("numbers are cut to whole ones in an array of them", reader._line)
        shape = [Known(n) for n in shape_of(other, reader._line)]
        return _new(reader, shape, news, whole)

    return run


def _identity(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    n = reader.settle(args[0]) if len(args) == 1 else None
    if n is None or not 0 <= n <= 1000:
        return Opaque("a matrix of a size that is not known", reader._line)
    rows = [Seq([Known(int(i == j)) for j in range(n)], "array") for i in range(n)]
    return Seq(rows, "array")


# --- arrays that are put together or turned -----------------------------------------------------


def _arrays(reader: Interpreter, value: Value) -> list[Value]:
    """The arrays that are put together."""
    return [_shaped(reader, own) for own in reader.items(value)]


def _concatenated(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) not in (1, 2):
        return Opaque("arrays are put together in a way that is not read", reader._line)
    axis = args[1] if len(args) > 1 else keywords.get("axis", Known(0))
    values = _arrays(reader, args[0])
    if axis == Known(None):
        return array_of(Seq([n for own in values for n in flat(own)], "list"), reader._line)
    place = reader.settle(axis)
    if place is None:
        return Opaque("an axis that is not known", reader._line)
    return joined(values, place, reader._line)


def _stacked(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    place = reader.settle(args[1] if len(args) > 1 else keywords.get("axis", Known(0)))
    if len(args) not in (1, 2) or place is None:
        return Opaque("arrays are put together in a way that is not read", reader._line)
    return joined(_arrays(reader, args[0]), place, reader._line, new=True)


def _appended(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 2 or keywords.get("axis", Known(None)) != Known(None):
        return Opaque("append along an axis is not read", reader._line)
    numbers = [number for arg in args for number in flat(_shaped(reader, arg))]
    return array_of(Seq(numbers, "list"), reader._line)


def _beside(rows: bool) -> Callable[..., Value]:
    """``numpy.hstack`` puts arrays beside each other, ``numpy.vstack`` below each other."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if len(args) != 1:
            return Opaque("arrays are put together in a way that is not read", reader._line)
        values = _arrays(reader, args[0])
        each = [own if isinstance(own, Seq) else Seq([own], "array") for own in values]
        if rows:
            each = [own if len(shape_of(own)) > 1 else Seq([own], "list") for own in each]
        flat_ones = bool(each) and len(shape_of(each[0])) == 1
        return joined(each, 0 if rows or flat_ones else 1, reader._line)

    return run


def _columns(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``numpy.column_stack``: vectors become the columns of a matrix."""
    if len(args) != 1:
        return Opaque("arrays are put together in a way that is not read", reader._line)
    each: list[Value] = []
    for own in _arrays(reader, args[0]):
        if len(shape_of(own, reader._line)) == 1:
            own = Seq([Seq([n], "list") for n in reader.items(own)], "list")
        each.append(own)
    return joined(each, 1, reader._line)


def _as_array(reader: Interpreter, value: Value) -> Seq:
    out = value if isinstance(value, Seq) else Seq(reader.items(value), "list")
    if out.kind == "array":
        return out
    copy = array_of(out, reader._line)
    assert isinstance(copy, Seq)
    return copy


def _turned(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 1:
        return Opaque("a transpose with other axes is not read", reader._line)
    return transposed(_as_array(reader, args[0]), reader._line)


def _reshaped(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) < 2:
        return Opaque("reshape is called in a way that is not read", reader._line)
    asked = reader.items(args[1]) if isinstance(args[1], Seq) else args[1:]
    shape = [reader.settle(n) for n in asked]
    if None in shape:
        return Opaque("a shape that is not known", reader._line)
    return reshaped(_as_array(reader, args[0]), [n for n in shape if n is not None], reader._line)


def _raveled(copy: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if len(args) != 1:
            return Opaque("the order of the numbers is asked for, which is not read", reader._line)
        return reshaped(_as_array(reader, args[0]), [-1], reader._line, copy=copy)

    return run


def _squeezed(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 1:
        return Opaque("squeeze along an axis is not read", reader._line)
    return squeezed(_as_array(reader, args[0])) if isinstance(args[0], Seq) else args[0]


def _handed_on(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``numpy.real`` of real numbers: the array itself."""
    return _as_array(reader, args[0]) if isinstance(args[0], Seq) else args[0]


def _copy_of(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return array_of(args[0], reader._line)


def _as_type(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 2:
        return Opaque("astype is called in a way that is not read", reader._line)
    whole = _wanted(reader, args[1])
    if whole and not is_whole(args[0]):
        raise Unreadable("numbers are cut to whole ones with astype", reader._line)
    return array_of(args[0], reader._line, whole=whole)


def _as_list(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    def of(value: Value) -> Value:
        return Seq([of(item) for item in value.items], "list") if isinstance(value, Seq) else value

    return of(args[0])


def _only_number(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    numbers = flat(args[0])
    if len(args) != 1 or len(numbers) != 1:
        return Opaque("item() of an array that does not have one number", reader._line)
    return numbers[0]


def _diagonal(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """A matrix with these numbers on its diagonal, or the diagonal of a matrix."""
    if len(args) != 1:
        return Opaque("another diagonal than the first is not read", reader._line)
    value = _as_array(reader, args[0])
    shape = shape_of(value, reader._line)
    if len(shape) == 1:
        items = value.items
        rows = [
            Seq([x if i == j else Known(0) for j in range(len(items))], "array", whole=value.whole)
            for i, x in enumerate(items)
        ]
        return Seq(rows, "array", whole=value.whole)
    if len(shape) != 2:
        return Opaque("the diagonal of an array that is no matrix", reader._line)
    found = Seq(
        [reader.items(value.items[i])[i] for i in range(min(shape))], "array", whole=value.whole
    )
    return reshaped(found, [-1], reader._line)  # it is a view that is only read


def _trace(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    found = _diagonal(reader, args, keywords)
    if len(shape_of(args[0], reader._line)) != 2:
        return Opaque("the trace of an array that is no matrix", reader._line)
    return found if isinstance(found, Opaque) else total(reader, flat(found))


def _evenly(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``numpy.linspace(first, last, number)``, as its source reckons."""
    asked = args[2] if len(args) == 3 else keywords.get("num")
    count = None if asked is None else reader.settle(asked)
    if count is None or not 2 <= count <= 1000 or isinstance(args[0], Seq) or len(args) < 2:
        return Opaque("linspace is called in a way that is not read", reader._line)
    gap = reader.arithmetic("subtract", args[1], args[0])
    step = reader.arithmetic("divide", gap, Known(count - 1))
    items: list[Value] = [Real(reader.real(args[0]))]
    for k in range(1, count - 1):
        items.append(
            reader.arithmetic("add", reader.arithmetic("multiply", Known(k), step), args[0])
        )
    return Seq([*items, Real(reader.real(args[1]))], "array")


def _length(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if _is_iterator(args[0]):
        raise Unreadable("an iterator has no length: Python raises an error here", reader._line)
    if isinstance(args[0], Known) and isinstance(args[0].value, str):
        return Known(len(args[0].value))
    return Known(len(reader.items(args[0])))


def _range(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    bounds = [reader.settle(arg) for arg in args]
    if any(n is None for n in bounds):
        found = next(arg for arg, n in zip(args, bounds, strict=True) if n is None)
        told = f" (say it with --with {found.name}=3)" if isinstance(found, Param) else ""
        raise Unreadable(f"the number of turns of a loop is not known{told}", reader._line)
    return Known(range(*(n for n in bounds if n is not None)))


def _arange(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    whole = _wanted(reader, keywords.get("dtype"))
    numbers = reader.items(_range(reader, args, {}))
    return Seq(numbers, "array", whole=whole is not False)


def _enumerate(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    start = reader.whole(keywords.get("start", args[1] if len(args) > 1 else Known(0))) or 0
    items = reader.items(args[0])
    return Seq([Seq([Known(start + i), v], "tuple") for i, v in enumerate(items)], "iterator")


def _zip(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    rows = [reader.items(arg) for arg in args]
    strict = keywords.get("strict")
    if strict == Known(True) and len({len(row) for row in rows}) > 1:
        raise Unreadable("sequences of different lengths are zipped", reader._line)
    return Seq([Seq(list(row), "tuple") for row in zip(*rows, strict=False)], "iterator")


def _reversed(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Seq(reader.items(args[0])[::-1], "iterator")


def _as_sequence(kind: str) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        return Seq(reader.items(args[0]) if args else [], kind)

    return run


def _map(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    rows = zip(*(reader.items(arg) for arg in args[1:]), strict=False)
    return Seq([reader.call(args[0], list(row), {}) for row in rows], "iterator")


def _next(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``next(it)`` and ``next(it, default)``."""
    held = args[0]
    if not isinstance(held, Seq) or held.kind != "iterator":
        raise Unreadable("the next element of something that is not read", reader._line)
    if held.parts:
        first: Value = held.parts.pop(0)
        return first
    if len(args) > 1:
        return args[1]
    raise Unreadable("there is no next element", reader._line)


def _every(wanted: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, items: list[Value]) -> Value:
        return Known(wanted != any(reader.truth(item) != wanted for item in items))

    return run


def _every_item(wanted: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        return _every(wanted)(reader, reader.items(args[0]))

    return run


def _finite(answer: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if args and isinstance(args[0], Infinite):
            return Known(not answer)
        reader.assume("every number is finite")
        return Known(answer)

    return run


def _is_nan(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Known(False) if isinstance(args[0], Infinite) else _finite(False)(reader, args, keywords)


def _type(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """An input is taken for a float unless it is known to be an int."""
    value = args[0]
    member = member_behind(value)
    if member is not None:
        return Named("project", member.name.rpartition(".")[0])
    if len(args) != 1 or isinstance(value, Opaque | Method | Closure | Named):
        return Opaque("a type that is not read is asked for", reader._line)
    if isinstance(value, Seq):
        array = value.kind == "array"
        return Named("external", "numpy.ndarray") if array else Named("builtin", value.kind)
    if isinstance(value, Record):
        return Named("project", value.kind) if value.kind else Named("builtin", "dict")
    if isinstance(value, Known):
        return Named("builtin", _type_of(value.value))
    if isinstance(value, Param) and value.kind is not None:
        return Named("project", value.kind)
    return Named("builtin", "int" if reader.is_count(value) else "float")


_ANY_NUMBER: Final = frozenset(
    {"numbers.Number", "numbers.Complex", "numbers.Real", "numpy.number"}
)
_OF_FLOAT: Final = _ANY_NUMBER | {"float", "numpy.floating", "numpy.float64"}
_OF_INT: Final = _ANY_NUMBER | {"int", "numbers.Integral", "numbers.Rational", "numpy.integer"}
_REAL: Final = frozenset({"numbers.Number", "numbers.Complex", "numbers.Real"})
_ITERABLE: Final = frozenset(
    f"{module}.{name}"
    for module in ("typing", "collections.abc")
    for name in ("Iterable", "Collection", "Container", "Sized", "Reversible")
)
_SEQUENCE: Final = _ITERABLE | {"typing.Sequence", "collections.abc.Sequence"}
_MAPPING: Final = _ITERABLE | {
    f"{module}.{name}"
    for module in ("typing", "collections.abc")
    for name in ("Mapping", "MutableMapping")
}
#: The types that a value is an instance of, by the type that made it.
_INSTANCE_OF: Final[dict[str, frozenset[str]]] = {
    "int": _REAL | {"int", "numbers.Rational", "numbers.Integral"},
    "bool": _REAL | {"bool", "int", "numbers.Rational", "numbers.Integral"},
    "float": _REAL | {"float"},
    "str": _SEQUENCE | {"str"},
    "range": _SEQUENCE | {"range"},
    "tuple": _SEQUENCE | {"tuple"},
    "list": _SEQUENCE | {"list"},
    "array": _ITERABLE | {"numpy.ndarray"},
    "dict": _MAPPING | {"dict"},
    "iterator": frozenset(
        f"{module}.{name}"
        for module in ("typing", "collections.abc")
        for name in ("Iterable", "Iterator")
    ),
}


#: Classes that ask what something can do. Whether a value does is not known for the others.
_ABSTRACT: Final = ("typing.", "collections.abc.", "numbers.")
_ANSWERED: Final = _OF_FLOAT | _OF_INT | frozenset().union(*_INSTANCE_OF.values())
_CALLABLE: Final = frozenset({"typing.Callable", "collections.abc.Callable"})
#: A class below one of these can count objects of others as its own.
_BY_WHAT_IT_DOES: Final = frozenset({"typing.Protocol", "typing_extensions.Protocol", "abc.ABC"})


def _type_of(value: object) -> str:
    if isinstance(value, str):
        return "str"
    return "int" if isinstance(value, NumberMember) else type(value).__name__


def _holds_numbers(kind: Named) -> bool:
    """Whether a type can be one for numbers with something around them, as ``torch.Tensor`` is."""
    first = kind.name.partition(".")[0]
    return kind.kind == "external" and first != "numpy" and first not in sys.stdlib_module_names


def _is_instance(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """An input is taken for a number, as everywhere else. What kind of number is said."""
    value, kinds = args[0], args[1]
    asked = kinds.items if isinstance(kinds, Seq) else [kinds]
    named = [kind for kind in asked if isinstance(kind, Named)]
    names = {kind.name for kind in named}
    abstract = {name for name in names - _ANSWERED - _CALLABLE if name.startswith(_ABSTRACT)}
    if len(named) != len(asked) or isinstance(value, Opaque) or abstract:
        raise Unreadable("a type that is not read is asked for", reader._line)
    if names & _CALLABLE and isinstance(value, Known) and isinstance(value.value, Word):
        value = value.value.meaning or value
    if isinstance(value, Param | Real | Seq) and names & reader.kinds_of(value):
        return Known(True)
    project = [kind.name for kind in named if kind.kind == "project"]
    by_what_it_does = any(enums.bases_of(reader, name) & _BY_WHAT_IT_DOES for name in project)
    own = value.kind if isinstance(value, Param | Record) else None
    member = member_behind(value)
    if member is not None:
        own = member.name.rpartition(".")[0]
        if isinstance(value, Known) and names & _INSTANCE_OF[_type_of(value.value)]:
            return Known(True)  # it is a text or a number as well
    if own is not None:  # an object of a class of the project, which can have others above it
        if isinstance(value, Param) and value.name in reader.guesses.objects:
            reader.guess(value.name, f"an object of {own.rpartition('.')[2]}")
        classes = {own, *enums.bases_of(reader, own)}
        below = isinstance(value, Param) and bool(project)  # it can be of a class below its own
        if not names & classes and (below or enums.UNKNOWN in classes or by_what_it_does):
            raise Unreadable("which classes an object has is not read", reader._line)
        return Known(bool(names & classes))
    if by_what_it_does:
        raise Unreadable("a type that is not read is asked for", reader._line)
    if isinstance(value, Named | Method | Closure):
        if names & _CALLABLE or names <= _ANSWERED:
            return Known(bool(names & _CALLABLE))
        raise Unreadable("a type that is not read is asked for", reader._line)
    made = ""
    if isinstance(value, Seq):
        made = value.kind
    elif isinstance(value, Known):
        made = _type_of(value.value)
    elif isinstance(value, Record):
        made = "dict"
    if made:
        return Known(bool(names & _INSTANCE_OF.get(made, frozenset())))
    if isinstance(value, Param) and names & _CALLABLE:
        return Known(reader.is_function(value) or bool(names & (_OF_FLOAT | _OF_INT)))
    if isinstance(value, Param) and not names & (_OF_FLOAT | _OF_INT):
        if project:
            reader.guesses.classes.setdefault(value.name, project[0])
        elif names & (_SEQUENCE | {"tuple", "list", "numpy.ndarray"}):
            reader.guesses.scalars.setdefault(value.name, reader._line)
        elif "str" in names:
            reader.guesses.texts.setdefault(value.name, reader._line)
        elif strange := [kind.name for kind in named if _holds_numbers(kind)]:
            reader.guesses.others.setdefault(value.name, strange[0])
        reader.guess(value.name, reader.guesses.NUMBER)
    if not names & (_OF_FLOAT | _OF_INT | {"bool"}):
        reader.has_type(value)
    of_float, of_int = bool(names & _OF_FLOAT), bool(names & _OF_INT)  # infinity is a float too
    if of_float and of_int and isinstance(value, Param):
        reader.guess(value.name, reader.guesses.NUMBER, plain=True)
    return Known(of_int if of_float != of_int and reader.is_count(value) else of_float)


def _of_text(name: str) -> Callable[..., Value]:
    """A method of a text, of which every argument is known."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        known = [value.value for value in args if isinstance(value, Known)]
        if len(known) != len(args) or not all(isinstance(text, str) for text in known):
            return Opaque(f"{name} of a text that is not known", reader._line)
        return Known(getattr(str, name)(*known))

    return run


def _callable(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    value = args[0]
    if isinstance(value, Param):
        return Known(reader.is_function(value))
    if isinstance(value, Named) and (value.kind in ("member", "module") or reader.strange(value)):
        raise Unreadable("whether it can be called is not known", reader._line)
    word = isinstance(value, Known) and isinstance(value.value, Word) and value.value.meaning
    return Known(bool(word) or isinstance(value, Named | Method | Closure))


def _truth(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Known(reader.truth(args[0]))


def _replaced(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if not isinstance(args[0], Record):
        return Opaque("an object that is not read is copied", reader._line)
    return Record({**args[0].fields, **keywords}, args[0].kind)


def _cast(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return args[1]


def _dictionary(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if not args:
        return Record(dict(keywords))
    if len(args) == 1 and isinstance(args[0], Record) and args[0].kind is None:
        return Record({**args[0].fields, **keywords})
    return Opaque("a dictionary is made from another", reader._line)


def _entries(which: str) -> Callable[..., Value]:
    """``items``, ``keys`` and ``values`` of a dictionary, as they are now."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        table = args[0]
        assert isinstance(table, Record)
        keys, values = reader.items(table), list(table.fields.values())
        if which == "items":
            keys = [Seq(pair, "tuple") for pair in zip(keys, values, strict=True)]
        return Seq(values if which == "values" else keys, "list")

    return run


def _entry(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``table.get(key, default)``."""
    table = args[0]
    assert isinstance(table, Record)
    for value in entry(reader, table, args[1]):
        return value
    return args[2] if len(args) > 2 else Known(None)


#: Functions of whole numbers that give whole numbers, and up to which number they are worked out.
_COUNTING: Final[Mapping[str, Callable[..., int]]] = {
    "math.factorial": math.factorial,
    "math.comb": math.comb,
    "math.perm": math.perm,
    "math.gcd": math.gcd,
    "math.lcm": math.lcm,
    "math.isqrt": math.isqrt,
}
_MOST_COUNTED: Final = 2000


def _counted(name: str) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        known = [reader.whole(value) for value in args]
        numbers = [n for n in known if n is not None]
        if len(numbers) != len(known) or any(abs(n) > _MOST_COUNTED for n in numbers):
            return Opaque(f"{name} of a number that is not known", reader._line)
        try:
            return Known(_COUNTING[name](*numbers))
        except ValueError:
            raise Unreadable(f"{name} raises an error here", reader._line) from None

    return run


def _scaled(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """``math.ldexp``: a number times a power of two."""
    power = reader.whole(args[1]) if len(args) == 2 else None
    if power is None or abs(power) > 1000:
        return Opaque("a power of two that is not known", reader._line)
    return reader.arithmetic("multiply", args[0], Real(reader.number(Fraction(2) ** power).step))


# --- the normal distribution of the standard library ----------------------------------------------

_NORMAL: Final = "statistics.NormalDist"


def _normal(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    given = dict(zip(("mu", "sigma"), args, strict=False)) | dict(keywords)
    if len(args) > 2:
        return Opaque(f"{_NORMAL} is made with too many values", reader._line)
    mean, spread = (given.get(k, Known(n)) for k, n in (("mu", 0.0), ("sigma", 1.0)))
    return Record({"mean": mean, "stdev": spread}, _NORMAL)


def of_library(reader: Interpreter, value: Record, name: str) -> Value | None:
    """An attribute of an object that a library made, or ``None`` for one of a project."""
    if value.kind != _NORMAL:
        return None
    if name in value.fields:
        return value.fields[name]
    if name in ("median", "mode"):
        return value.fields["mean"]
    if name == "variance":
        return reader.arithmetic("multiply", value.fields["stdev"], value.fields["stdev"])
    if f"{_NORMAL}.{name}" in _SPECIAL:
        return Method(f"{_NORMAL}.{name}", value)
    return Opaque(f"{_NORMAL}.{name} is not read", reader._line)


def _of_normal(which: str) -> Callable[..., Value]:
    """``cdf``, ``pdf``, ``zscore`` and ``inv_cdf`` with the mean and the spread that it has."""

    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        whole = args[0] if args else None
        if not isinstance(whole, Record) or len(args) != 2:
            return Opaque(f"{_NORMAL}.{which} is called in a way that is not read", reader._line)
        do, x = reader.arithmetic, args[1]
        mean, spread = whole.fields["mean"], whole.fields["stdev"]
        if which == "inv_cdf":
            step = reader.builder.add(Step("call", (reader.real(x),), name=f"{_NORMAL}.inv_cdf"))
            return do("add", mean, do("multiply", spread, Real(step)))
        if which == "zscore":
            return do("divide", do("subtract", x, mean), spread)
        if which == "cdf":
            far = do("multiply", spread, reader.each("sqrt", reader.number(2)))
            tail = reader.each("erfc", do("divide", do("subtract", mean, x), far))
            return do("multiply", reader.number(Fraction(1, 2)), tail)
        away, square = do("subtract", x, mean), do("multiply", spread, spread)
        inside = reader.each("negate", do("multiply", away, away))
        inside = do("divide", inside, do("multiply", Known(2), square))
        turn = do("multiply", Known(2), reader.constant("pi"))
        below = reader.each("sqrt", do("multiply", turn, square))
        return do("divide", reader.each("exp", inside), below)

    return run


def _scalar(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    reader.is_number(args[0])
    return Known(not isinstance(args[0], Seq | Record))


def _dimensions(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    reader.is_number(args[0])
    return Known(len(shape_of(args[0], reader._line)))


def _shape(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    reader.is_number(args[0])
    return Seq([Known(n) for n in shape_of(args[0], reader._line)], "tuple")


def _at_least_1d(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 1:
        return Opaque("atleast_1d of several arrays is not read", reader._line)
    value = args[0]
    return _as_array(reader, value) if isinstance(value, Seq) else Seq([value], "array")


#: Methods of an array that are functions of the module too.
_METHODS: Final = frozenset(
    {"sum", "dot", "prod", "mean", "max", "min", "copy", "any", "all", "reshape", "ravel"}
    | {"squeeze", "transpose", "trace", "astype", "clip"}
)
_TYPE: Final = frozenset({"dtype", "order", "subok"})
_AXIS: Final = frozenset({"axis"})
#: Arguments with a name that are read; what others change is not guessed at.
_UNDERSTOOD: Final[Mapping[str, frozenset[str]]] = {
    "sum": frozenset({"start"}),
    _NORMAL: frozenset({"mu", "sigma"}),
    "enumerate": frozenset({"start"}),
    "zip": frozenset({"strict"}),
    "numpy.array": _TYPE | {"copy"},
    "numpy.arange": frozenset({"dtype"}),
    "numpy.linspace": frozenset({"num"}),
    "numpy.linalg.norm": frozenset({"ord", "axis"}),
    **{f"numpy.{n}": _TYPE for n in ("asarray", "asanyarray", "zeros", "ones", "empty", "full")},
    **{f"numpy.{n}_like": _TYPE for n in ("zeros", "ones", "empty", "full")},
    **{f"numpy.{n}": _TYPE for n in ("eye", "identity", "copy")},
    **{f"numpy.{n}": _AXIS for n in ("sum", "mean", "prod", "max", "min", "amax", "amin")},
    **{f"numpy.{n}": _AXIS for n in ("any", "all", "concatenate", "stack", "append")},
}
_SPECIAL: Final[dict[str, Callable[..., Value]]] = {
    **{f"str.{name}": _of_text(name) for name in TEXT_METHODS},
    **{f"dict.{which}": _entries(which) for which in ("items", "keys", "values")},
    "dict.get": _entry,
    "dict.copy": _copied,
    **{name: _counted(name) for name in _COUNTING},
    "math.ldexp": _scaled,
    _NORMAL: _normal,
    **{f"{_NORMAL}.{which}": _of_normal(which) for which in ("cdf", "pdf", "zscore", "inv_cdf")},
    "max": _extreme("maximum"),
    "min": _extreme("minimum"),
    "numpy.max": _over(_largest("maximum")),
    "numpy.min": _over(_largest("minimum")),
    "numpy.amax": _over(_largest("maximum")),
    "numpy.amin": _over(_largest("minimum")),
    "sum": _sum,
    "numpy.sum": _over(total),
    "numpy.mean": _over(_mean),
    "math.prod": _product_of,
    "numpy.prod": _over(_multiplied),
    "math.fsum": _exact_sum,
    "math.hypot": _hypot,
    "math.dist": _distance,
    "math.log": _logarithm,
    "math.pow": _power,
    "pow": _power,
    "numpy.power": _power,
    "numpy.float_power": _power,
    "numpy.square": _square,
    "math.radians": _degrees(up=False),
    "numpy.radians": _degrees(up=False),
    "numpy.deg2rad": _degrees(up=False),
    "math.degrees": _degrees(up=True),
    "numpy.degrees": _degrees(up=True),
    "numpy.rad2deg": _degrees(up=True),
    "numpy.dot": _dot,
    "numpy.vdot": _vdot,
    "numpy.inner": _inner,
    "numpy.matmul": _matmul,
    "math.sumprod": _vdot,
    "numpy.cross": _cross,
    "numpy.outer": _outer,
    "numpy.linalg.norm": _norm,
    "numpy.clip": _clip,
    "numpy.sign": _sign,
    "math.copysign": _copysign,
    "numpy.copysign": _copysign,
    "numpy.where": _where,
    "numpy.array": _made(copies=True),
    "numpy.asarray": _made(copies=False),
    "numpy.asanyarray": _made(copies=False),
    "numpy.asfarray": lambda reader, args, keywords: _same(reader, "numpy.float64", args[0]),
    "numpy.copy": _copy_of,
    "numpy.positive": _copy_of,
    "numpy.real": _handed_on,
    "copy.copy": _copied,
    "numpy.zeros": _filled(Known(0)),
    "numpy.ones": _filled(Known(1)),
    "numpy.empty": _filled(None),
    "numpy.full": _full,
    "numpy.zeros_like": _like(Known(0)),
    "numpy.ones_like": _like(Known(1)),
    "numpy.empty_like": _like(None),
    "numpy.full_like": _like(None, given=True),
    "numpy.eye": _identity,
    "numpy.identity": _identity,
    "numpy.concatenate": _concatenated,
    "numpy.append": _appended,
    "numpy.hstack": _beside(rows=False),
    "numpy.vstack": _beside(rows=True),
    "numpy.column_stack": _columns,
    "numpy.transpose": _turned,
    "numpy.reshape": _reshaped,
    "numpy.ravel": _raveled(copy=False),
    "numpy.ndarray.flatten": _raveled(copy=True),
    "numpy.ndarray.tolist": _as_list,
    "numpy.ndarray.item": _only_number,
    "numpy.squeeze": _squeezed,
    "numpy.astype": _as_type,
    "numpy.diag": _diagonal,
    "numpy.trace": _trace,
    "numpy.linspace": _evenly,
    "len": _length,
    "range": _range,
    "numpy.arange": _arange,
    "enumerate": _enumerate,
    "zip": _zip,
    "reversed": _reversed,
    "iter": _as_sequence("iterator"),
    "next": _next,
    "list": _as_sequence("list"),
    "tuple": _as_sequence("tuple"),
    "numpy.stack": _stacked,
    "map": _map,
    "any": _every_item(False),
    "all": _every_item(True),
    "numpy.any": _over(_every(False)),
    "numpy.all": _over(_every(True)),
    "math.isnan": _is_nan,
    "math.isinf": _finite(False),
    "math.isfinite": _finite(True),
    "numpy.isnan": _is_nan,
    "numpy.isinf": _finite(False),
    "numpy.isfinite": _finite(True),
    "isinstance": _is_instance,
    "type": _type,
    "bool": _truth,
    "callable": _callable,
    "dict": _dictionary,
    "dataclasses.replace": _replaced,
    "typing.cast": _cast,
    "numpy.isscalar": _scalar,
    "numpy.ndim": _dimensions,
    "numpy.shape": _shape,
    "numpy.atleast_1d": _at_least_1d,
}
