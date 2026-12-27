"""What is read from a function is what it computes: the samples are run next to their steps."""

from __future__ import annotations

import contextlib
import importlib
import io
import math
import random
import sys
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading.function import Reading, Way, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.rounding import run

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "reading"

PLAIN = [
    "falling",
    "literals",
    "powers",
    "chained",
    "swapped",
    "branches",
    "nested",
    "guarded",
    "extremes",
    "newton",
    "stopping",
    "halving",
    "horner",
    "legendre",
    "lists",
    "zipped",
    "closures",
    "keywords",
    "many",
    "helped",
    "tabled",
    "switched",
    "angles",
    "sums",
    "warned",
    "same_test_twice",
    "objects",
    "shared",
]
SHAPES: Mapping[str, Mapping[str, Sequence[int]]] = {
    "kepler_force": {"r": (3,)},
    "energy": {"state": (6,)},
    "momentum": {"r": (3,), "v": (3,)},
    "turned": {"r": (3,)},
}
ARRAYS = [*SHAPES, "elementwise", "filled", "angles"]


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture
def importable() -> Iterator[None]:
    sys.path.insert(0, str(ROOT / "src"))
    yield
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def flat(value: Any) -> list[Any]:
    value = value.tolist() if hasattr(value, "tolist") else value
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list | tuple):
        return [leaf for item in value for leaf in flat(item)]
    return [value]


def goes(reading: Reading, way: Way, point: Mapping[str, float]) -> bool:
    """Whether floats go this way at a point."""
    program = reading.program(way, 0)
    for test in program.tests:
        a, b = run(program.at(test.left), point), run(program.at(test.right), point)
        if (a < b if test.relation == "<" else a == b) != test.holds:
            return False
    return True


def side_by_side(
    reading: Reading,
    function: Callable[..., Any],
    shapes: Mapping[str, Sequence[int]],
    same: Callable[[float, float], bool],
) -> set[int]:
    """Run the function at random points and compare; the ways that were met."""
    pick = random.Random(reading.symbol)
    fixed = dict(reading.defaults)
    names = [name for name, _ in reading.arguments if name not in fixed]
    met = set()
    for _ in range(250):
        values: dict[str, Any] = {}
        point: dict[str, float] = {}
        for name in names:
            if name in shapes:
                numpy = importlib.import_module("numpy")
                row = [pick.uniform(-3, 3) for _ in range(shapes[name][0])]
                values[name] = numpy.array(row)
                point |= {f"{name}[{i}]": x for i, x in enumerate(row)}
                continue
            chosen = pick.uniform(-3, 3), pick.uniform(0, 1.2), pick.uniform(0, 50), 0.5
            values[name] = point[name] = pick.choice([*chosen, float(pick.randint(-2, 3))])
        expected: Any
        try:
            with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                expected = flat(function(**values))
        except Exception as exc:
            expected = type(exc).__name__
        try:
            taken = [k for k, way in enumerate(reading.ways) if goes(reading, way, point)]
            assert len(taken) == 1, (values, taken)
            way = reading.ways[taken[0]]
            met.add(taken[0])
            if way.raises:
                assert way.raises == expected, values
                continue
            found: Any = [run(reading.program(way, 0).at(r.step), point) for r in way.results]
        except (ArithmeticError, ValueError, TypeError) as exc:
            found = type(exc).__name__
        if isinstance(expected, str) or isinstance(found, str):
            complex_root = not isinstance(expected, str) and any(
                isinstance(x, complex) or math.isnan(x) for x in expected
            )
            assert complex_root or found == expected, values
            continue
        assert len(found) == len(expected)
        for one, two in zip(found, expected, strict=True):
            assert same(one, two) or one == two, (values, found, expected)
    return met


@pytest.mark.parametrize("name", PLAIN)
def test_the_steps_give_the_same_floats(sources: Sources, importable: None, name: str) -> None:
    """Bit for bit, on every way, and the same exception where one is raised."""
    reading = read(sources.index, f"samples.plain.{name}", inline=True)
    module = importlib.import_module("samples.plain")
    met = side_by_side(reading, getattr(module, name), {}, lambda a, b: False)
    assert met
    if len(reading.ways) <= 4 and name != "lists":  # y = 0 and x*y != 0 is a way for nobody
        assert len(met) == len(reading.ways)


@pytest.mark.parametrize("name", ARRAYS)
def test_arrays(sources: Sources, importable: None, name: str) -> None:
    """NumPy adds in an order of its own, so the last digits can differ."""
    pytest.importorskip("numpy")
    shapes = SHAPES.get(name, {})
    reading = read(sources.index, f"samples.arrays.{name}", inline=True, shapes=shapes)
    module = importlib.import_module("samples.arrays")

    def near(a: float, b: float) -> bool:
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) or (math.isnan(a) and math.isnan(b))

    with contextlib.suppress(AttributeError):
        importlib.import_module("numpy").seterr(all="ignore")
    assert side_by_side(reading, getattr(module, name), shapes, near)


@pytest.mark.parametrize(
    "name", ["root_of_an_array", "powers_of_an_array", "angles_of_arrays", "size_of_a_list"]
)
def test_what_python_raises_an_error_for_is_no_formula(
    sources: Sources, importable: None, name: str
) -> None:
    """``math`` takes one number at a time; that NumPy has the same name for arrays is no excuse."""
    shapes = {} if name == "size_of_a_list" else {"a": (3,)}
    with pytest.raises(Unreadable, match="Python raises an error here"):
        read(sources.index, f"samples.refused.{name}", shapes=shapes)
    if not shapes:
        with pytest.raises(TypeError):
            importlib.import_module("samples.refused").size_of_a_list(1.0, 2.0)
        return
    numpy = pytest.importorskip("numpy")
    with pytest.raises(TypeError):
        getattr(importlib.import_module("samples.refused"), name)(numpy.array([1.0, 2.0, 3.0]))


@pytest.mark.parametrize(
    ("name", "reason", "line"),
    [
        ("jumps", "math.floor jumps from one value to another", 9),
        ("remainder", "% jumps from one value to another", 13),
        ("endless", "comparisons of what depends on the inputs one after the other", 17),
        ("turns", r"the number of turns of a loop is not known (say it with --with n=3)", 23),
        ("unknown_library", "random.random is called, which is not read", 27),
        ("generator", "a generator is not read", 30),
        ("waits", "an async function is not read", 34),
        ("written", "an attribute is changed", 39),
        ("decorated", "the decorator functools.total_ordering may change", 48),
        ("nothing", "it returns nothing", 52),
        ("text", "a text is made", 61),
        ("lengths", "r is a sequence whose length is not known (say it with --shape r=3)", 65),
        ("caught", "an exception is raised and caught again", 71),
        ("anything", "it takes any number of arguments (values)", 77),
    ],
)
def test_what_is_not_read_says_why_and_where(
    sources: Sources, name: str, reason: str, line: int
) -> None:
    with pytest.raises(Unreadable) as caught:
        read(sources.index, f"samples.refused.{name}")
    assert reason in caught.value.reason
    assert caught.value.line == line


def test_what_the_result_does_not_depend_on_is_no_obstacle(sources: Sources) -> None:
    (way,) = read(sources.index, "samples.refused.kept").ways
    assert way.results[0].formula == "x*2"


def formulas(sources: Sources, name: str, **options: Any) -> list[tuple[str, str]]:
    reading = read(sources.index, f"samples.{name}", **options)
    return [
        (way.when, way.raises or "; ".join(f"{r.name} = {r.formula}" for r in way.results))
        for way in reading.ways
    ]


def test_formulas(sources: Sources) -> None:
    assert formulas(sources, "plain.powers") == [
        ("", "powers = x^2 + 1/x + sqrt(x) + sqrt(x)^3 + x^(1/3) + sqrt(2) + 9")
    ]
    assert formulas(sources, "plain.branches") == [
        ("x < 0", "branches = -x"),
        ("0 <= x < 1", "branches = x^2"),
        ("x >= 1", "branches = 2*x - 1"),
    ]
    assert formulas(sources, "plain.guarded") == [
        ("e < 0", "ValueError"),
        ("e = 0.5", "AssertionError"),
        ("0 <= e < 1 and e != 0.5", "guarded = sqrt(1 - e^2)"),
        ("e >= 1", "ValueError"),
    ]
    assert formulas(sources, "plain.literals") == [("", "literals = 1000.5*x + 0.001/x - 16 + 0.5")]
    assert formulas(sources, "refused.callback") == [("", "callback = f(x) - f(2*x)")]


def test_a_name_belongs_to_the_way_that_has_it(sources: Sources) -> None:
    one, two = read(sources.index, "samples.plain.halves").ways
    assert one.definitions == (("half", "0.5*x"),)
    assert [own.formula for own in (*one.results, *two.results)] == ["half*(1 + half)", "1 + 0.5*x"]
    assert not two.definitions


def test_an_object_gives_its_attributes_as_inputs(sources: Sources) -> None:
    reading = read(sources.index, "samples.plain.Orbit.speed")
    assert dict(reading.inputs) == {"a": "self.a", "e": "self.e", "angle": "angle"}
    assert [(name, float(value)) for name, value in reading.constants] == [("MU", 398600.4418)]
    (way,) = reading.ways
    assert way.results[0].formula == "sqrt(MU*(2/(a*(1 - e^2)/(1 + e*cos(angle))) - 1/a))"
    assert formulas(sources, "plain.Orbit.circular") == [("", "circular = sqrt(mu/r)")]


def test_arguments_can_be_settled(sources: Sources) -> None:
    plain = read(sources.index, "samples.plain.switched")
    assert dict(plain.defaults) == {"degrees": "False", "mode": "None"}
    assert plain.ways[0].results[0].formula == "sin(x)"
    turned = formulas(sources, "plain.switched", known={"degrees": True})
    assert turned == [("", "switched = sin(x*(pi/180))")]
    assert formulas(sources, "plain.switched", known={"mode": "other"}) == [("", "ValueError")]
    both = formulas(sources, "plain.switched", free=["degrees"])
    assert [when for when, _ in both] == ["degrees = 0", "degrees != 0"]
    assert formulas(sources, "plain.legendre", known={"degree": 2}) == [
        ("", "legendre = (3*x*x - 1)/2")
    ]
    assert dict(read(sources.index, "samples.plain.legendre").defaults) == {"degree": "5"}
    assert formulas(sources, "refused.turns", known={"n": 3}) == [("", "turns = 1 + x + x^2")]


def test_a_called_function_stays_a_name_when_its_loop_is_long() -> None:
    orbits = Sources.of(ProjectConfig(root=ROOT.parents[2] / "examples" / "orbits"))
    reading = read(orbits.index, "orbits.kepler.position")
    assert dict(reading.apart) == {"orbits.kepler.eccentric_anomaly": "its loop at line 21"}
    (way,) = reading.ways
    assert way.definitions == (("angle", "eccentric_anomaly(2*pi/(2*pi*sqrt(a^3/mu))*t, e)"),)
    assert [r.formula for r in way.results] == [
        "a*(cos(angle) - e)",
        "a*sqrt(1 - e^2)*sin(angle)",
    ]
    same = "orbits.kepler.eccentric_anomaly returns the same for the same arguments"
    assert way.assumed == ((same, 28, "src/orbits/kepler.py"),)
    whole = read(orbits.index, "orbits.kepler.position", inline=True)
    assert not whole.apart
    assert len(whole.steps) > 200
    kept = read(orbits.index, "orbits.kepler.mean_motion", apart=["orbits.kepler.period"])
    assert kept.ways[0].results[0].formula == "2*pi/period(a, mu)"


def test_finding_a_function(sources: Sources) -> None:
    assert sources.find("falling") == "samples.plain.falling"
    assert sources.find("plain.Orbit.speed") == "samples.plain.Orbit.speed"
    assert sources.find("samples.plain._mixed") == "samples.plain._mixed"  # not public
    with pytest.raises(LookupError, match=r"can mean 2 functions: samples\.arrays\.angles"):
        sources.find("angles")
    with pytest.raises(LookupError, match=r"no function 'fallin'.*samples\.plain\.falling"):
        sources.find("fallin")


def test_the_answer_as_data(sources: Sources) -> None:
    found = read(sources.index, "samples.plain.tabled").to_dict()
    assert found["arguments"] == [
        {"name": "r", "default": None},
        {"name": "body", "default": "'earth'"},
    ]
    assert found["read_with_defaults"] == {"body": "'earth'"}
    assert found["ways"][0]["results"] == [
        {"part": None, "name": "tabled", "formula": "sqrt(398600.4418/r)"}
    ]
    assert {row["symbol"] for row in found["read"]} == {
        "samples.plain.tabled",
        "samples.plain.TABLE",
    }
