"""What the reader knows of Python's built-in functions, ``math`` and ``numpy``.

A function that is not listed here is not guessed at: its result is not read, and the reason names
it. For the listed ones the steps are those that the library carries out, as far as they are
documented; where the order of a sum is up to the library, the step says so (``total``, ``dot``).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from typing import TYPE_CHECKING, Final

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
)

if TYPE_CHECKING:
    from ykn.reading.interpreter import Interpreter

__all__ = ["call", "constant", "method", "product"]

#: Modules that offer the functions of another under the same names.
_ALIASES: Final = {"jax.numpy": "numpy", "autograd.numpy": "numpy", "numpy.core": "numpy"}

#: Functions of one number that are one step.
_ONE: Final[dict[str, str]] = {
    **{f"math.{n}": n for n in ("sqrt", "exp", "log2", "log10", "log1p", "expm1")},
    **{f"math.{n}": n for n in ("sin", "cos", "tan", "asin", "acos", "atan")},
    **{f"math.{n}": n for n in ("sinh", "cosh", "tanh")},
    **{f"numpy.{n}": n for n in ("sqrt", "exp", "log", "log2", "log10", "log1p", "expm1")},
    **{f"numpy.{n}": n for n in ("sin", "cos", "tan", "sinh", "cosh", "tanh")},
    **{f"numpy.arc{n}": f"a{n}" for n in ("sin", "cos", "tan")},
    **{f"numpy.a{n}": f"a{n}" for n in ("sin", "cos", "tan")},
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
        "numpy.asarray",
        "numpy.asfarray",
        "numpy.asanyarray",
        "numpy.array",
        "numpy.copy",
        "numpy.squeeze",
        "numpy.real",
        "numpy.positive",
        "copy.copy",
    }
)
_IGNORED: Final = frozenset({"dtype", "copy", "order", "subok", "ndmin", "like"})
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


def _plain(name: str) -> str:
    """The name that the tables use: a method of an alias module is that of the module."""
    for alias, module in _ALIASES.items():
        if name.startswith(alias + "."):
            return module + name[len(alias) :]
    return name


def constant(reader: Interpreter, name: str) -> Value | None:
    """The value of ``numpy.pi`` and its like; ``None`` for what is no constant."""
    name = _plain(name)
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
    if name in _SPECIAL:
        return _SPECIAL[name](reader, args, keywords)
    if name in _JUMPS:
        exact = [reader.exact(value) for value in args]
        if name == "int" and exact and exact[0] is not None:
            return Known(int(exact[0]))
        raise Unreadable(f"{name} jumps from one value to another", reader._line)
    left = set(keywords) - _IGNORED
    if left:
        return Opaque(f"{name} is called with {sorted(left)[0]}=, which is not read", reader._line)
    if name in _SAME and len(args) == 1:
        return _same(reader, name, args[0])
    if name in _ONE and len(args) == 1:
        whole = reader.whole(args[0])
        if name == "abs" and whole is not None:
            return Known(abs(whole))
        return reader.each(_ONE[name], args[0])
    if name in _TWO and len(args) == 2:
        return reader.each(_TWO[name], *args)
    if name in _ARITHMETIC and len(args) == 2:
        return reader.arithmetic(_ARITHMETIC[name], args[0], args[1])
    return Opaque(f"{function.name} is called, which is not read", reader._line)


def method(value: Seq, name: str) -> Value | None:
    """A method of an array or a list: the function of the module that does the same."""
    if name in ("sum", "dot", "prod", "mean", "max", "min", "copy") and value.kind == "array":
        return Method(f"numpy.{name}", value)
    if name == "copy" and value.kind == "list":
        return Method("numpy.copy", value)
    return None


# --- one by one -------------------------------------------------------------------------------


def _same(reader: Interpreter, name: str, value: Value) -> Value:
    if isinstance(value, Seq):
        if name == "float":
            raise Unreadable("a sequence is used as a number", reader._line)
        return _array(value)
    if isinstance(value, Infinite):
        return value
    if isinstance(value, Known) and isinstance(value.value, str):
        if value.value.strip().lower().lstrip("+-") in ("inf", "infinity"):
            return Infinite(-1 if value.value.strip().startswith("-") else 1)
        raise Unreadable("a number is made from a text", reader._line)
    if name in ("float", "numpy.float64", "numpy.double"):
        return Real(reader.real(value))
    return value


def _array(value: Value) -> Value:
    if isinstance(value, Seq):
        return Seq([_array(item) for item in value.items], "array")
    return value


def _items(reader: Interpreter, args: Sequence[Value]) -> list[Value]:
    """The arguments, or the elements of the only one."""
    return reader.items(args[0]) if len(args) == 1 else list(args)


def _extreme(op: str) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        if keywords:
            return Opaque("the largest of something by a key", reader._line)
        items = _items(reader, args)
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
        out: Value = Real(reader.real(items[0]))
        for item in items[1:]:
            out = reader.step(op, reader.real(out), reader.real(item))
        return out

    return run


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
    steps = [reader.real(item) for item in items if reader.whole(item) != 0]
    return Real(steps[0]) if len(steps) == 1 else reader.step("total", *steps)


def _sum(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords and set(keywords) != {"start"}:
        return Opaque("a sum along an axis", reader._line)
    items = reader.items(args[0])
    start = keywords.get("start", args[1] if len(args) > 1 else Known(0))
    return total(reader, [start, *items])


def _numpy_sum(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords or len(args) != 1:
        return Opaque("a sum along an axis", reader._line)
    return total(reader, _flat(args[0], reader))


def _mean(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords or len(args) != 1:
        return Opaque("a mean along an axis", reader._line)
    items = _flat(args[0], reader)
    return reader.arithmetic("divide", total(reader, items), Known(len(items)))


def _flat(value: Value, reader: Interpreter) -> list[Value]:
    out: list[Value] = []
    for item in reader.items(value):
        out.extend(_flat(item, reader) if isinstance(item, Seq) else [item])
    return out


def _product_of(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords or len(args) != 1:
        return Opaque("a product along an axis", reader._line)
    out: Value = Known(1)
    for item in reader.items(args[0]):
        out = item if out == Known(1) else reader.arithmetic("multiply", out, item)
    return out


def _exact_sum(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    steps = [reader.real(item) for item in reader.items(args[0])]
    return reader.step("fsum", *steps) if steps else reader.number(0)


def _hypot(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return reader.step("hypot", *(reader.real(arg) for arg in args))


def _distance(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    gap = reader.arithmetic("subtract", _array(args[0]), _array(args[1]))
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


def product(reader: Interpreter, a: Value, b: Value) -> Value:
    """``a @ b``, and ``numpy.dot`` of arrays."""
    for side in (a, b):
        if isinstance(side, Opaque):
            return side
        if isinstance(side, Param):
            reader.items(side)  # says that its length is not known
    if not isinstance(a, Seq) or not isinstance(b, Seq):
        return reader.arithmetic("multiply", a, b)
    if a.items and isinstance(a.items[0], Seq):
        return Seq([product(reader, row, b) for row in a.items], "array")
    if b.items and isinstance(b.items[0], Seq):
        columns = zip(*(row.items for row in b.items if isinstance(row, Seq)), strict=True)
        return Seq([product(reader, a, Seq(list(c), "array")) for c in columns], "array")
    if len(a.items) != len(b.items):
        raise Unreadable("vectors of different lengths are multiplied", reader._line)
    steps: list[int] = []
    for x, y in zip(a.items, b.items, strict=True):
        if reader.whole(x) != 0 and reader.whole(y) != 0:
            steps += [reader.real(x), reader.real(y)]
    return reader.step("dot", *steps) if steps else Known(0)


def _dot(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return product(reader, args[0], args[1])


def _cross(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    a, b = reader.items(args[0]), reader.items(args[1])
    if keywords or len(a) != 3 or len(b) != 3:
        return Opaque("a cross product of vectors that do not have three parts", reader._line)

    def part(i: int, j: int) -> Value:
        left = reader.arithmetic("multiply", a[i], b[j])
        return reader.arithmetic("subtract", left, reader.arithmetic("multiply", a[j], b[i]))

    return Seq([part(1, 2), part(2, 0), part(0, 1)], "array")


def _outer(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    b = _array(args[1])
    return Seq([reader.arithmetic("multiply", x, b) for x in reader.items(args[0])], "array")


def _norm(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords or len(args) != 1:
        return Opaque("a norm of another kind or along an axis", reader._line)
    items = _flat(args[0], reader)
    square = product(reader, Seq(items, "array"), Seq(items, "array"))
    return reader.each("sqrt", square)


def _clip(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if keywords or len(args) != 3:
        return Opaque("clip is called in a way that is not read", reader._line)
    return reader.each("minimum", reader.each("maximum", args[0], args[1]), args[2])


def _sign(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    x, zero = reader.real(args[0]), reader.number(0).step
    if reader.decide("<", x, zero):
        return Known(-1)
    return Known(0) if reader.decide("=", x, zero) else Known(1)


def _copysign(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    size = reader.each("absolute", args[0])
    negative = reader.decide("<", reader.real(args[1]), reader.number(0).step)
    return reader.negative(size) if negative else size


def _where(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if len(args) != 3:
        return Opaque("where is called in a way that is not read", reader._line)
    return args[1] if reader.truth(args[0]) else args[2]


def _filled(value: int) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        def fill(shape: list[Value]) -> Value:
            if not shape:
                return Known(value)
            n = reader.settle(shape[0])
            if n is None or not 0 <= n <= 1000:
                raise Unreadable("an array of a size that is not known", reader._line)
            return Seq([fill(shape[1:]) for _ in range(n)], "array")

        first = args[0]
        return fill(reader.items(first) if isinstance(first, Seq) else [first])

    return run


def _like(value: int) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        def fill(shape: Value) -> Value:
            if isinstance(shape, Seq):
                return Seq([fill(item) for item in shape.items], "array")
            return Known(value)

        return fill(args[0])

    return run


def _identity(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    n = reader.settle(args[0])
    if n is None or len(args) != 1 or not 0 <= n <= 1000:
        return Opaque("a matrix of a size that is not known", reader._line)
    return Seq([Seq([Known(int(i == j)) for j in range(n)], "array") for i in range(n)], "array")


def _length(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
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


def _enumerate(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    start = reader.whole(keywords.get("start", args[1] if len(args) > 1 else Known(0))) or 0
    items = reader.items(args[0])
    return Seq([Seq([Known(start + i), v], "tuple") for i, v in enumerate(items)], "list")


def _zip(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    rows = [reader.items(arg) for arg in args]
    strict = keywords.get("strict")
    if strict == Known(True) and len({len(row) for row in rows}) > 1:
        raise Unreadable("sequences of different lengths are zipped", reader._line)
    return Seq([Seq(list(row), "tuple") for row in zip(*rows, strict=False)], "list")


def _reversed(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Seq(reader.items(args[0])[::-1], "list")


def _as_sequence(kind: str) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        return Seq(reader.items(args[0]) if args else [], kind)

    return run


def _map(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    rows = zip(*(reader.items(arg) for arg in args[1:]), strict=False)
    return Seq([reader.call(args[0], list(row), {}) for row in rows], "list")


def _every(wanted: bool) -> Callable[..., Value]:
    def run(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
        value = args[0]
        items = _flat(value, reader) if isinstance(value, Seq) else [value]
        return Known(wanted != any(reader.truth(item) != wanted for item in items))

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
    """An input is taken for a float, as everywhere else."""
    value = args[0]
    if len(args) != 1 or isinstance(value, Opaque | Method | Closure | Named):
        return Opaque("a type that is not read is asked for", reader._line)
    if isinstance(value, Seq):
        array = value.kind == "array"
        return Named("external", "numpy.ndarray") if array else Named("builtin", value.kind)
    if isinstance(value, Record):
        return Named("project", value.kind) if value.kind else Named("builtin", "dict")
    if isinstance(value, Known):
        return Named("builtin", type(value.value).__name__)
    if isinstance(value, Param) and value.kind is not None:
        return Named("project", value.kind)
    if isinstance(value, Param):
        reader.assume(f"{value.name} is a float")
    return Named("builtin", "float")


_NUMBERS: Final = frozenset(
    {
        "int",
        "float",
        "complex",
        "numbers.Number",
        "numbers.Real",
        "numpy.floating",
        "numpy.number",
        "numpy.float64",
    }
)
_KINDS: Final = {"tuple": "tuple", "list": "list", "numpy.ndarray": "array"}


def _is_instance(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    """An input is taken for a number, as everywhere else."""
    value, kinds = args[0], args[1]
    asked = kinds.items if isinstance(kinds, Seq) else [kinds]
    names = {kind.name for kind in asked if isinstance(kind, Named)}
    if len(names) != len(asked) or isinstance(value, Opaque):
        raise Unreadable("a type that is not read is asked for", reader._line)
    if isinstance(value, Seq):
        return Known(any(_KINDS.get(name) == value.kind for name in names))
    if isinstance(value, Known):
        types = {"int": int, "float": float, "str": str, "bool": bool}
        return Known(any(name in types and isinstance(value.value, types[name]) for name in names))
    if isinstance(value, Param) and value.kind is not None:
        return Known(value.kind in names)
    if isinstance(value, Record):
        return Known(value.kind in names)
    return Known(bool(names & (_NUMBERS - {"int", "complex"})))  # infinity is a float too


def _truth(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Known(reader.truth(args[0]))


def _replaced(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if not isinstance(args[0], Record):
        return Opaque("an object that is not read is copied", reader._line)
    return Record({**args[0].fields, **keywords}, args[0].kind)


def _cast(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return args[1]


def _dictionary(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    if args:
        return Opaque("a dictionary is made from another", reader._line)
    return Record(dict(keywords))


def _scalar(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return Known(not isinstance(args[0], Seq | Record))


def _dimensions(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    depth, value = 0, args[0]
    while isinstance(value, Seq) and value.items:
        depth, value = depth + 1, value.items[0]
    return Known(depth)


def _at_least_1d(reader: Interpreter, args: list[Value], keywords: Mapping[str, Value]) -> Value:
    return _array(args[0]) if isinstance(args[0], Seq) else Seq([args[0]], "array")


_SPECIAL: Final[dict[str, Callable[..., Value]]] = {
    "max": _extreme("maximum"),
    "min": _extreme("minimum"),
    "numpy.max": _extreme("maximum"),
    "numpy.min": _extreme("minimum"),
    "numpy.amax": _extreme("maximum"),
    "numpy.amin": _extreme("minimum"),
    "sum": _sum,
    "numpy.sum": _numpy_sum,
    "numpy.mean": _mean,
    "math.prod": _product_of,
    "numpy.prod": _product_of,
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
    "numpy.vdot": _dot,
    "numpy.inner": _dot,
    "numpy.matmul": _dot,
    "math.sumprod": _dot,
    "numpy.cross": _cross,
    "numpy.outer": _outer,
    "numpy.linalg.norm": _norm,
    "numpy.clip": _clip,
    "numpy.sign": _sign,
    "math.copysign": _copysign,
    "numpy.copysign": _copysign,
    "numpy.where": _where,
    "numpy.zeros": _filled(0),
    "numpy.ones": _filled(1),
    "numpy.empty": _filled(0),
    "numpy.zeros_like": _like(0),
    "numpy.ones_like": _like(1),
    "numpy.eye": _identity,
    "numpy.identity": _identity,
    "len": _length,
    "range": _range,
    "numpy.arange": _range,
    "enumerate": _enumerate,
    "zip": _zip,
    "reversed": _reversed,
    "list": _as_sequence("list"),
    "tuple": _as_sequence("tuple"),
    "numpy.stack": _as_sequence("array"),
    "map": _map,
    "any": _every(False),
    "all": _every(True),
    "numpy.any": _every(False),
    "numpy.all": _every(True),
    "math.isnan": _is_nan,
    "math.isinf": _finite(False),
    "math.isfinite": _finite(True),
    "numpy.isnan": _is_nan,
    "numpy.isinf": _finite(False),
    "numpy.isfinite": _finite(True),
    "isinstance": _is_instance,
    "type": _type,
    "bool": _truth,
    "dict": _dictionary,
    "dataclasses.replace": _replaced,
    "typing.cast": _cast,
    "numpy.isscalar": _scalar,
    "numpy.ndim": _dimensions,
    "numpy.atleast_1d": _at_least_1d,
}


def exact_number(value: object) -> Fraction | None:
    """A number as it may be given from outside: an int, a float or a text such as ``0.1``."""
    if isinstance(value, bool) or not isinstance(value, int | float | str | Fraction):
        return None
    try:
        return Fraction(value)
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
