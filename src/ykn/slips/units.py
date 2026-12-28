"""Units that names and docstrings say, where the code does something else with them.

``microsecond + second * 60`` adds two times that are counted differently, and nobody says so but
the names. ``np.sin(lat)`` for a ``lat`` that is documented in degrees is a slip of the code or of
the docstring. Only names that say their unit themselves count, and a factor beside one of them
settles the matter: what it is worth nobody asks here.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator, Mapping
from typing import Final

from ykn.reading.prose import arguments_in
from ykn.slips.words import name_of, parts

__all__ = [
    "DEGREES",
    "RADIANS",
    "angle_turned",
    "angles_in",
    "is_converted",
    "terms_of",
    "unit_of",
    "units_beside",
]

#: A quantity and the unit in which it is counted.
Unit = tuple[str, str]
#: Words for units, by what they measure and which one they are.
_UNITS: Final[Mapping[str, Unit]] = {
    word: (kind, unit)
    for kind, units in {
        "time": {
            "ns": "ns nanosecond nanoseconds nsec",
            "us": "us usec microsecond microseconds musec",
            "ms": "ms msec millisecond milliseconds",
            "s": "sec secs second seconds",
            "min": "minute minutes",
            "h": "hour hours hr hrs",
            "d": "day days",
        },
        "angle": {"deg": "deg degree degrees", "rad": "rad radian radians"},
        "length": {"nm": "nm", "um": "um micron microns", "mm": "mm", "cm": "cm", "km": "km"},
        "pressure": {"Pa": "pa", "hPa": "hpa mbar", "kPa": "kpa", "MPa": "mpa", "bar": "bar"},
        "temperature": {"K": "kelvin", "C": "celsius degc", "F": "fahrenheit degf"},
        "frequency": {"Hz": "hz", "kHz": "khz", "MHz": "mhz", "GHz": "ghz"},
        "energy": {"eV": "ev", "keV": "kev", "MeV": "mev", "J": "joule joules"},
    }.items()
    for unit, words in units.items()
    for word in words.split()
}
DEGREES: Final[Unit] = ("angle", "deg")
RADIANS: Final[Unit] = ("angle", "rad")
#: Whole names that are a unit: ``dt.microsecond``.
_ALONE: Final = frozenset(
    {"microsecond", "microseconds", "millisecond", "milliseconds", "second", "seconds"}
    | {"minute", "minutes", "hour", "hours"}
)
#: ``one_hour`` is a time and no number of hours, and ``km_per_hour`` is a speed.
_NO_COUNT: Final = frozenset(
    {"a", "an", "one", "two", "three", "four", "five", "six", "seven", "ten", "half", "quarter"}
    | {"per", "to", "from", "is", "has", "use", "next", "last", "previous", "delta"}
)


def unit_of(name: str) -> Unit | None:
    """What a name says at its end: degrees for ``lat_deg``, and nothing for ``lat``."""
    words = [word.lower() for word in parts(name)]
    if "of" in words[1:]:  # the minute_of_day is counted in minutes
        words = words[: words.index("of", 1)]
    if not words or _NO_COUNT.intersection(words[:-1]) or any(map(str.isdigit, words)):
        return None
    if len(words) == 1 and (words[0] not in _ALONE or name.isupper()):
        return None  # MINUTE is 60 of whatever is counted
    return _UNITS.get(words[-1])


#: A module of units: ``u.hour`` is an hour in whatever is counted.
_A_UNIT: Final = re.compile(r"^(?:.*\bunits?|u|ureg)$", re.IGNORECASE)


def _plain(node: ast.expr) -> str:
    """The name of a quantity that stands there by itself."""
    if isinstance(node, ast.Subscript):
        return _plain(node.value)
    if isinstance(node, ast.Attribute):
        return "" if _A_UNIT.match(ast.unparse(node.value)) else node.attr
    return node.id if isinstance(node, ast.Name) else ""


def terms_of(node: ast.expr) -> Iterator[ast.expr]:
    """What is added up in a sum, and the thing itself where it is none."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub):
        yield from terms_of(node.left)
        yield from terms_of(node.right)
    else:
        yield node


def units_beside(node: ast.AST) -> tuple[str, str] | None:
    """Two names in a sum or a comparison that say different units of the same thing."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Sub):
        sides = list(terms_of(node))
    elif isinstance(node, ast.Compare):
        sides = [term for side in (node.left, *node.comparators) for term in terms_of(side)]
    else:
        return None
    if any(isinstance(side, ast.JoinedStr) or _is_text(side) for side in sides):
        return None  # year + "-" + month
    if len(sides) > 3 and all(map(_plain, sides)):
        return None  # year + jday + hours + minutes puts a date together
    found: dict[str, tuple[str, str]] = {}
    for side in sides:
        name = _plain(side)
        own = unit_of(name)
        if own is None:
            continue
        kind, unit = own
        if kind in found and found[kind][0] != unit:
            return found[kind][1], name
        found.setdefault(kind, (unit, name))
    return None


def _is_text(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


# --- angles --------------------------------------------------------------------------------------

_TAKE_RADIANS: Final = frozenset({"sin", "cos", "tan", "sincos"})
_TO_RADIANS: Final = frozenset({"radians", "deg2rad"})
_TO_DEGREES: Final = frozenset({"degrees", "rad2deg"})


def angle_turned(node: ast.AST, said: Mapping[str, Unit]) -> tuple[str, str, bool] | None:
    """A number of degrees whose sine is taken, or an angle that is turned into what it is.

    The answer has the name, its unit and whether the name says it itself. ``said`` has what the
    docstring says of the arguments.
    """
    if not isinstance(node, ast.Call) or len(node.args) != 1:
        return None
    function = name_of(node.func)
    found = _angle(node.args[0], said)
    if found is None:
        return None
    unit, name = found
    wrong = DEGREES if function in _TAKE_RADIANS | _TO_DEGREES else RADIANS
    if function not in _TAKE_RADIANS | _TO_RADIANS | _TO_DEGREES or unit != wrong:
        return None
    return name, "degrees" if unit == DEGREES else "radians", unit_of(name) is not None


def _angle(node: ast.expr, said: Mapping[str, Unit]) -> tuple[Unit, str] | None:
    """The unit of an angle and a name that says it: also of ``2*lat`` and ``90 - lat``."""
    if isinstance(node, ast.UnaryOp):
        return _angle(node.operand, said)
    if isinstance(node, ast.BinOp):
        one, two = _angle(node.left, said), _angle(node.right, said)
        if isinstance(node.op, ast.Add | ast.Sub):
            if one is not None and two is not None:
                return one if one[0] == two[0] else None
            other = node.left if one is None else node.right
            return (one or two) if isinstance(other, ast.Constant) else None
        if isinstance(node.op, ast.Mult | ast.Div) and (one is None) != (two is None):
            other = node.left if one is None else node.right
            divided = isinstance(node.op, ast.Div) and one is None
            return None if divided or not _is_small(other) else one or two
        return None
    if name := _plain(node):
        own = unit_of(name) or said.get(name)
        return (own, name) if own in (DEGREES, RADIANS) else None
    return None


_CONVERTS: Final = re.compile(
    r"(?:radians|deg_?2_?rad|d2r|(?:deg_?)?to_?rad|rad|pi)", re.IGNORECASE
)


def is_converted(node: ast.expr) -> bool:
    """Whether a value was turned into radians: what ``np.deg2rad(az)`` gives has them."""
    names = (name_of(own) for own in ast.walk(node) if isinstance(own, ast.Name | ast.Attribute))
    return any(map(_CONVERTS.fullmatch, names))


def _is_small(node: ast.expr) -> bool:
    """A factor such as 2 or 0.5, and none that could change the unit."""
    return isinstance(node, ast.Constant) and node.value in (2, 3, 4, 0.5, 0.25, 1.5)


_IN_DEGREES: Final = re.compile(r"\bdeg(?:rees?)?\b|°(?!\s*[CFK]\b)", re.IGNORECASE)
_IN_RADIANS: Final = re.compile(r"\brad(?:ians?)?\b", re.IGNORECASE)
#: Degrees that are no angle, and words that say more than the unit of an argument.
_NO_ANGLE: Final = re.compile(
    r"celsius|fahrenheit|kelvin|freedom|polynomial|degree of|degree \d|°\s*[CFK]\b"
    r"|\bdeg(?:rees?)?[ _.]?[CFK]\b|\bper\b|/\s*(?:deg|rad|s\b|sec|m\b|h\b|day|year|yr)"
    r"|\bconver|\bif\b|\bwhen\b|\belse\b|\bor\b"
)


def angles_in(docstring: str) -> dict[str, Unit]:
    """The arguments of which a docstring says that they are an angle, in degrees or in radians."""
    out: dict[str, Unit] = {}
    for name, kind, text in arguments_in(docstring):
        whole = f"{kind} {text}"
        degrees, radians = _IN_DEGREES.search(whole), _IN_RADIANS.search(whole)
        if (degrees is None) == (radians is None) or _NO_ANGLE.search(whole.lower()):
            continue
        out[name] = DEGREES if degrees is not None else RADIANS
    return out
