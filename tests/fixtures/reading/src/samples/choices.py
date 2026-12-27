"""Functions with an argument that is no number: it chooses what is worked out."""

import enum
import math
from abc import abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum, IntEnum, auto
from typing import Protocol, runtime_checkable


class Mode(Enum):
    FAST = "fast"
    EXACT = 2
    THIRD = "third"
    QUICK = "fast"  # another name for FAST

    @property
    def factor(self):
        return 5 if self is Mode.EXACT else 7

    @staticmethod
    def usual():
        return Mode.EXACT


class Phase(Enum):
    FIRST = auto()
    SECOND = auto()


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Unit(enum.StrEnum):
    METRE = "m"
    KILOMETRE = "km"


class Body(Enum):
    EARTH = (398600.5, 6378.25)
    MOON = (4902.75, 1737.5)


STANDARD = Mode.EXACT


def gaussian(x):
    return math.exp(-x * x)


def cauchy(x):
    return 1 / (1 + x * x)


def by_member(x, mode):
    if mode == Mode.FAST:
        return 2 * x
    return 3 * x


def by_the_same_member(x, mode=Mode.EXACT):
    if mode is Mode.FAST:
        return 2 * x
    elif mode is Mode.EXACT:
        return 3 * x
    return 4 * x


def by_one_of_the_members(x, mode):
    return 2 * x if mode in (Mode.FAST, Mode.EXACT) else 3 * x


def by_a_member_of_the_module(x, mode=STANDARD):
    return 2 * x if mode == Mode.EXACT else 3 * x


def by_its_value(x, mode=Mode.EXACT):
    """A member is not equal to its value."""
    return 2 * x if mode == 2 else 3 * x


def by_what_it_has(x, mode=Mode.EXACT):
    return x * mode.value + mode.factor + len(mode.name)


def by_another_name(x, mode=Mode.QUICK):
    return 2 * x if mode is Mode.FAST else 3 * x


def from_a_text(x, mode="fast"):
    return 2 * x if Mode(mode) is Mode.FAST else 3 * x


def by_name(x, mode):
    return 2 * x if Mode[mode] is Mode.FAST else 3 * x


def by_table(x, mode=Mode.FAST):
    return {Mode.FAST: 2 * x, Mode.EXACT: 3 * x, Mode.THIRD: 4 * x}[mode]


def by_order(x, order=4):
    weights = {2: (1.0, -1.0), 4: (0.5, 1.5, -2.0)}
    return sum(w * x**k for k, w in enumerate(weights[order]))


def by_two(x, row=1, column=2):
    table = {(1, 1): 0.5, (1, 2): 1.5, (2, 2): 2.5}
    if (row, column) not in table:
        raise ValueError("not in the table")
    return table[(row, column)] * x


def through_a_table(x, order=4):
    total = 0.0
    for power, weight in {1: 0.5, order: 2.0}.items():
        total += weight * x**power
    return total


def or_nothing(x, order=3):
    return x * {1: 2.0, 2: 3.0}.get(order, 0.5)


def by_phase(x, phase=Phase.SECOND):
    return 2 * x if phase is Phase.FIRST else 3 * x


def by_level(x, level=Level.HIGH):
    return 2 * x if level > Level.LOW else 3 * x


def by_the_same_level(x, level=Level.HIGH):
    return 2 * x if level is Level.LOW else level * x


def of_what_it_is(x, unit):
    """A member is of the class of its enumeration, and can be a text or a number as well."""
    answers = (
        isinstance(unit, Unit),
        isinstance(unit, str),
        isinstance(unit, Level),
        isinstance(unit, int),
        isinstance(unit, Enum),
        isinstance(unit, (list, float)),
        type(unit) is Unit,
        unit == "m",
        unit == 2,
        unit is Unit.METRE,
        unit.name == "METRE",
        unit.value == "m",
    )
    total = 0
    for answer in answers:
        total = 2 * total + (1 if answer else 0)
    return total + x


def by_unit(x, unit=Unit.KILOMETRE):
    return 1000 * x if unit == "km" else x


def of_body(r, body=Body.EARTH):
    mu, radius = body.value
    return mu / (radius + r) ** 2


def all_members(x):
    return sum(k * x for k, _ in enumerate(Mode))


def by_function(x, kernel):
    if kernel is gaussian:
        return 2 * x
    return 3 * x


def of_function(x, kernel=cauchy):
    return 2 * kernel(x) if callable(kernel) else kernel


def of_a_function_that_is_given(x, kernel):
    """The guard refuses a number, so the argument is a function."""
    if not callable(kernel):
        raise TypeError("a function is needed")
    return 2 * kernel(x)


def of_a_function_or_a_number(x, kernel):
    return 2 * kernel(x) if isinstance(kernel, Callable) else 2 * kernel


class Shape:
    """What the classes below have to give is not said here."""

    @property
    def sides(self) -> int: ...

    @property
    def area(self) -> float:
        raise NotImplementedError

    def around(self, x):
        """The length of the way around it."""

    @abstractmethod
    def height(self):
        return 0.0


@runtime_checkable
class HasSides(Protocol):
    """Whatever has sides counts as one of these."""

    sides: int


def of_what_has_sides(x):
    square = Square(x)
    if not isinstance(square, HasSides):
        raise TypeError("something with sides is needed")
    return square.sides * square.edge


@dataclass(frozen=True)
class Square:
    """It is not said anywhere that this has sides, in the sense above."""

    edge: float
    sides: int = 4


def of_a_shape(x, shape: Shape):
    return whole(shape.sides) * shape.area + shape.around(x) + shape.height()


class Steps:
    """The class says that both are whole numbers."""

    first: int
    last: int

    def __init__(self, first, last):
        self.first = first
        self.last = last

    def count(self):
        return whole(self.last - self.first) + whole(max(self.first, 1))


def whole(n):
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("a whole number is needed")
    return n


def only_after_a_choice(x, n):
    """One of the ways refuses that the number is a float."""
    if x > 0:
        return x
    return x * whole(n)


def for_both(x, n):
    """Nothing is refused, so an argument stays a float."""
    if isinstance(n, int):
        return 2 * x if n > 1 else 3 * x
    return x * n


def without(x, mask):
    """Nothing but None will do for ``mask``."""
    if mask is not None:
        raise NotImplementedError("a mask is not supported")
    return 2 * x


def with_or_without(x, weight):
    if weight is None:
        return x
    if weight < 0:
        raise ValueError("a weight is positive")
    return x * weight


def of_a_dictionary(x, table):
    if not isinstance(table, Mapping):
        raise ValueError("a dictionary is needed")
    return 2 * x


def of_something_that_is_made(x):
    """What ``made`` returns has to be an int, and that is all that is known of it."""
    seed = whole(made(x))
    return seed * x


def of_a_list_that_is_made(x):
    rows = made(x)
    if not isinstance(rows, list):
        raise TypeError("a list is needed")
    return 2 * x


def of_both(x):
    """The check is read for the input although it says little about the other number."""
    return finite(x) + finite(made(x))


def finite(x):
    if type(x) is float and math.isfinite(x):
        return x
    if not isinstance(x, (int, float)):
        raise TypeError("a number is needed")
    return float(x)


def made(x):
    return int(x) << 2


def by_type(x, kind):
    return 2 * x if kind is float else 3 * x


def by_flag(x, flag):
    if flag is True:
        return 2 * x
    return 3 * x


def by_no_flag(x, flag):
    return 2 * x if flag is not False else 3 * x


def by_bytes(x, way):
    return 2 * x if way == b"fast" else 3 * x


def by_its_start(x, way):
    return 2 * x if way.startswith("f") else 3 * x


def by_case(x, way):
    match way:
        case "fast" | "quick":
            return 2 * x
        case Mode.EXACT:
            return 3 * x
        case None:
            return 4 * x
        case other if other == "half":
            return x / 2
        case _:
            return 5 * x


def by_number(x, n):
    match n:
        case 1:
            return x
        case 2:
            return x**2
    return x**3


def by_an_empty_table(x, table={}):
    return 2 * x if table else 3 * x


def of_a_law(x, law: "Law"):
    """An object is there, and that is all that is asked."""
    return law.width * x if law else 0.0


def the_same(x, y):
    return 2 * x if x is y else 3 * x


class Law:
    """An object with an attribute that is a text."""

    def __init__(self, kind, width):
        self.kind = kind
        self.width = width

    def spread(self):
        if self.kind == "uniform":
            return self.width / math.sqrt(3)
        return self.width
