"""Whether functions compute what a theory says: right ones, wrong ones, and those left open."""

from __future__ import annotations

import importlib.util
import math
import sys
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ykn._core.config import load_config
from ykn._core.errors import SchemaError
from ykn.chain.code import Computed, Links
from ykn.chain.points import Points, refuted
from ykn.reading.project import Sources
from ykn.theory.document import Theory, load, loads
from ykn.theory.proofs import Ground
from ykn.theory.study import Study

ROOT = Path(__file__).parents[1] / "fixtures" / "linked"
EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"


def linked(path: Path) -> Links:
    root = path.parent if path.parent.name != "theories" else path.parent.parent
    return Links(Sources.of(load_config(cwd=root)), load(path))


@pytest.fixture(scope="module")
def circle() -> Links:
    return linked(ROOT / "circle.theory.toml")


@pytest.fixture(scope="module")
def plane() -> Links:
    return linked(ROOT / "plane.theory.toml")


@pytest.fixture(scope="module")
def space() -> Links:
    return linked(ROOT / "space.theory.toml")


@pytest.fixture(scope="module")
def flat() -> Links:
    return linked(ROOT / "flat.theory.toml")


@pytest.fixture(scope="module")
def kepler() -> Links:
    return linked(EXAMPLE / "theories" / "kepler.theory.toml")


@pytest.fixture(scope="module")
def functions() -> ModuleType:
    """The module of the fixture, to run what was only read."""
    path = ROOT / "src" / "motion" / "circle.py"
    spec = importlib.util.spec_from_file_location("motion_circle", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a data class looks for its module there
    spec.loader.exec_module(module)
    return module


CIRCLE = {
    "period": "follows",
    "period_without_root": "differs",
    "half_period": "differs",
    "rate": "follows",
    "speed": "follows",
    "speed_of_a_number": "differs",
    "speed_near": "follows",
    "method": "follows",
    "shape": "follows",
    "until_small": "unread",
    "uses_it": "follows",
    "branches": "follows",
    "never_under": "follows",
    "power": "follows",
    "wrong_power": "differs",
    "gone": "missing",
    "unnamed_input": "open",
    "two_numbers": "open",
    "asks_for_more": "open",
}


def test_every_entry_of_the_circle_is_judged_as_it_is(circle: Links) -> None:
    assert {own.link.name: own.verdict for own in circle.every()} == CIRCLE


#: Functions with arrays for the vectors of a theory, and the components that are wrong.
SPACE: dict[str, tuple[str, list[int]]] = {
    "acceleration": ("follows", []),
    "loop": ("follows", []),
    "wrong_power": ("differs", [0, 1, 2]),
    "wrong_in_one_place": ("differs", [1]),
    "momentum": ("follows", []),
    "turned": ("differs", [0, 1, 2]),
    "shape": ("follows", []),
    "energy": ("follows", []),
    "rates": ("follows", []),
    "distance": ("follows", []),
    "axis": ("follows", []),
}


def test_arrays_are_the_vectors_of_the_theory(space: Links) -> None:
    judged = {own.link.name: own for own in space.every()}
    assert {name: own.verdict for name, own in judged.items()} == {
        name: verdict for name, (verdict, _) in SPACE.items()
    }
    for name, (_, wrong) in SPACE.items():
        own = [k for k, s in enumerate(judged[name].statements) if s.verdict == "differs"]
        assert own == wrong, name
    assert judged["rates"].ways == (("gravity",),)
    assert judged["shape"].ways == ((),)
    # what is typed is shown again, and the numbers are those that the function was asked with
    assert judged["loop"].link.typed == ("r''",)
    example = judged["turned"].statements[0].example
    assert example is not None
    assert [name for name, _ in example.values] == ["r.y", "r.y'", "r.z", "r.z'", "h.x"]
    assert judged["wrong_in_one_place"].statements[1].example.factor == "1.001"  # type: ignore[union-attr]


def with_arrays(np: Any, module: ModuleType, p: dict[str, float]) -> dict[str, tuple[Any, Any]]:
    """What each function returns at a point, and what the theory says there."""

    def vector(name: str, ends: str = "") -> Any:
        return np.array([p[f"{name}.{axis}{ends}"] for axis in "xyz"])

    r, v, a, h, e, mu = (
        vector("r"),
        vector("r", "'"),
        vector("r", "''"),
        vector("h"),
        vector("e"),
        p["mu"],
    )
    return {
        "acceleration": (module.acceleration(r, mu), a),
        "loop": (module.acceleration_in_a_loop(r, mu), a),
        "wrong_power": (module.wrong_power(r, mu), a),
        "wrong_in_one_place": (module.wrong_in_one_place(r, mu), a),
        "momentum": (module.angular_momentum(r, v), h),
        "turned": (module.turned(r, v), h),
        "shape": (module.eccentricity(r, v, mu), e),
        "energy": (module.energy(r, v, mu), sum(v**2) / 2 - mu / sum(r**2) ** 0.5),
        "rates": (module.rates(0, np.array([*r, *v]), mu), np.array([*v, *a])),
        "distance": (module.distance_from_shape(r, e), sum(r * e) / sum(e**2) ** 0.5),
        "axis": (module.along_the_axis(h), p["h.z"]),
    }


def test_running_the_functions_with_arrays_says_the_same(space: Links) -> None:
    np = pytest.importorskip("numpy")
    path = ROOT / "src" / "motion" / "space.py"
    spec = importlib.util.spec_from_file_location("motion_space", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    about = {"mu", *(f"{v}.{axis}" for v in "rhe" for axis in "xyz")}
    about |= {f"r.{axis}{ends}" for axis in "xyz" for ends in ("'", "''")}
    points = Points(Ground(space.theory, space.theory.assumptions), about)
    found = [with_arrays(np, module, _of(point)) for point in points.found(12)]
    assert len(found) == 12
    for name, (_, wrong) in SPACE.items():
        pairs = [
            (np.atleast_1d(code), np.atleast_1d(said)) for code, said in (f[name] for f in found)
        ]
        # a small component is the difference of large ones, so it is compared with the vector
        close = [abs(code - said) <= 1e-9 * np.max(abs(said)) for code, said in pairs]
        for k in range(len(close[0])):
            same = [bool(own[k]) for own in close]
            assert sum(same) <= 1 if k in wrong else all(same), (name, k)


def test_what_the_functions_need(circle: Links) -> None:
    assert circle.computed("period").ways == (("gravity", "circle"),)
    assert circle.computed("power").ways == (("gravity",),)
    assert circle.computed("half_period").ways == ()


# --- the same functions, run ----------------------------------------------------------------------


def _of(point: dict[str, Any]) -> dict[str, float]:
    return {name: float(value) for name, value in point.items()}


def test_running_the_functions_says_the_same(circle: Links, functions: ModuleType) -> None:
    """The one test here that runs the code: in floats, at points of the theory."""
    calls: dict[str, tuple[Callable[[dict[str, float]], float], str]] = {
        "period": (lambda p: functions.period(p["r"], p["mu"]), "T"),
        "period_without_root": (lambda p: functions.period_without_root(p["r"], p["mu"]), "T"),
        "half_period": (lambda p: functions.half_period(p["r"], p["mu"]), "T"),
        "rate": (lambda p: functions.rate(p["r"], p["mu"]), "w"),
        "method": (lambda p: functions.Circle(p["r"], p["mu"]).speed(), "v"),
        "branches": (lambda p: functions.branches(p["r"], p["mu"]), "v"),
        "never_under": (lambda p: functions.never_under(p["r"], p["mu"]), "v"),
        "power": (lambda p: functions.power(p["r"], p["mu"], 2), "g"),
        "wrong_power": (lambda p: functions.power(p["r"], p["mu"], 3), "g"),
    }
    theory = circle.theory
    points = Points(Ground(theory, theory.assumptions), {"mu", "r", "w", "v", "T", "g"})
    found = [_of(point) for point in points.found(12)]
    assert len(found) == 12
    for name, (call, quantity) in calls.items():
        same = [math.isclose(call(p), p[quantity], rel_tol=1e-12) for p in found]
        assert all(same) if CIRCLE[name] == "follows" else not any(same), name


def test_the_numbers_against_a_function_are_true(circle: Links, functions: ModuleType) -> None:
    for name in ("period_without_root", "half_period"):
        (own,) = circle.computed(name).statements
        assert own.example is not None
        at = {n: float(v) for n, v in own.example.values}
        assert getattr(functions, name)(at["r"], at["mu"]) == pytest.approx(
            float(own.example.code), rel=1e-4
        )
        right = functions.period(at["r"], at["mu"])
        assert right == pytest.approx(float(own.example.theory), rel=1e-4)
        assert at["T"] == pytest.approx(right, rel=1e-4)


# --- what else is said ----------------------------------------------------------------------------


def one(own: Computed) -> Any:
    (statement,) = own.statements
    return statement


def test_a_constant_of_the_source_can_stand_for_a_quantity(circle: Links) -> None:
    assert circle.computed("speed").constants == (("MU_EARTH", "398600.4418", "mu"),)
    assert one(circle.computed("speed")).when == "r > 0"
    # without the entry it is the number that it is, and that is right for one mu only
    assert one(circle.computed("speed_of_a_number")).says == "v = sqrt(398600.4418/r)"


def test_an_exception_where_the_theory_has_values_is_reported(circle: Links) -> None:
    assert circle.computed("speed_near").refuses == (("bound < r", "ValueError"),)
    assert circle.computed("speed").refuses == ()  # r is positive in the theory


def test_a_way_that_the_theory_rules_out_does_not_count(circle: Links) -> None:
    own = circle.computed("never_under")
    assert [(s.when, s.verdict) for s in own.statements] == [
        ("r > 0", "follows"),
        ("r <= 0", "never"),
    ]


def test_every_way_is_judged(circle: Links) -> None:
    own = circle.computed("branches")
    assert [(s.when, s.verdict) for s in own.statements] == [
        ("mu > 1", "follows"),
        ("mu <= 1", "follows"),
    ]


def test_a_constant_factor_is_named(circle: Links) -> None:
    assert one(circle.computed("half_period")).example.factor == "0.5"
    assert one(circle.computed("period_without_root")).example.factor is None


def test_a_function_that_is_not_read_is_taken_at_its_word(circle: Links) -> None:
    assert circle.computed("uses_it").relies == ("until_small",)
    assert "loop" in circle.computed("until_small").reason


def test_not_when_it_is_asked_for_something_else(circle: Links) -> None:
    own = one(circle.computed("asks_for_more"))
    assert own.relies == ()
    assert own.note == "motion.circle.until_small is not asked for what code.until_small says"


def test_the_other_choice_that_fits_is_named(flat: Links) -> None:
    own = flat.computed("flattened")
    assert own.verdict == "differs"
    assert one(own).example.instead == (("oblate", "point"),)


def test_what_iterates_agrees_and_numbers_say_what_it_needs(flat: Links, kepler: Links) -> None:
    own = flat.computed("root")
    assert (own.verdict, own.ways) == ("agrees", (("root",),))
    assert one(own).by_numbers
    assert one(own).points == 24
    own = kepler.computed("eccentric_anomaly")
    assert (own.verdict, own.ways) == ("agrees", (("kepler", "closed"),))


def test_arrays_go_in_and_out(plane: Links) -> None:
    own = plane.computed("acceleration")
    assert [s.part for s in own.statements] == ["[0]", "[1]", "[2]", "[3]"]
    assert own.verdict == "follows"
    assert own.ways == (("distance", "along", "across"),)
    slip = plane.computed("slip")
    assert [s.verdict for s in slip.statements] == ["follows", "follows", "differs", "follows"]


def test_an_angle_that_cancels_and_one_that_does_not(plane: Links) -> None:
    assert plane.computed("radius").verdict == "follows"
    assert plane.computed("angle").verdict == "differs"  # nothing ties q to x and y


def test_a_speed_follows_from_the_motion(kepler: Links) -> None:
    """``speed`` uses the energy of an orbit; the theory says what speed is: ``|r'|``."""
    own = kepler.computed("speed")
    assert own.verdict == "follows"
    assert own.ways == (("third_law", "kepler", "along", "across"),)
    assert own.relies == ("eccentric_anomaly",)
    assert one(own).short == "v = sqrt(mu*(2/r - 1/a))"
    assert kepler.computed("position").ways == (("third_law", "along", "across"),)


# --- entries that cannot be ----------------------------------------------------------------------


HEAD = """schema = "ykn-theory/1"
title = "t"
[quantities]
x = {}
[code.f]
"""


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ('gives = "x"', "code.f.function: a text of at most"),
        ('function = "f"\ngives = "x"', "is the import name of a function"),
        ('function = "m.f"', "code.f.gives: is an expression"),
        ('function = "m.f"\ngives = "x +"', "code.f.gives"),
        ('function = "m.f"\ngives = ["x", "z"]', "code.f.gives[1]"),
        ('function = "m.f"\ngives = []', "names what the function returns"),
        ('function = "m.f"\ngives = "x"\ntakes = "x"', "names inputs"),
        ('function = "m.f"\ngives = "x"\ntakes = { a = "y" }', "code.f.takes.a"),
        (
            'function = "m.f"\ngives = "x"\ntakes = { a = [["x"], ["x", "x"]] }',
            "a vector is a list",
        ),
        ('function = "m.f"\ngives = "x"\ngiven = { a = [1] }', "sets arguments to a number"),
        ('function = "m.f"\ngives = "x"\nusing = ["nothing"]', "nothing is called 'nothing'"),
        ('function = "m.f"\ngives = "x"\nclaim = "no"', "code.f.claim"),
        ('function = "m.f"\ngives = "x"\ngave = "x"', "did you mean 'gives'"),
    ],
)
def test_an_entry_says_what_is_wrong_with_it(entry: str, message: str) -> None:
    with pytest.raises(SchemaError) as caught:
        loads(HEAD + entry)
    assert message in str(caught.value)


# --- points at which a theory holds ---------------------------------------------------------------

THEORIES = [
    *sorted(ROOT.glob("*.theory.toml")),
    *sorted((Path(__file__).parents[2] / "examples").rglob("*.theory.toml")),
]
RELATIONS: dict[str, Callable[[Decimal, Decimal], bool]] = {
    "=": lambda a, b: abs(a - b) <= max(abs(a), abs(b)) * Decimal("1e-35"),
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


@pytest.mark.parametrize("path", THEORIES, ids=lambda path: path.name.partition(".")[0])
def test_the_assumptions_hold_at_the_points(path: Path) -> None:
    """Every assumption in force is worked out again from the two sides that it has."""
    theory = load(path)
    if theory.reader.fields:  # what a field is elsewhere has no value at a point
        assert not refuted(theory, frozenset(), next(iter(theory.results.values())))
        return
    names = {n for n in theory.in_force() if n not in theory.momentary}
    names -= theory.dropping(names)
    names |= {a.name for a in theory.assumptions.values() if a.fixed}
    points = Points(Ground(theory, names), {q for q in theory.quantities if q != "pi"})
    found, met = list(points.found(5)), 0
    for point in found:
        each = [(n, own) for n in names for _, own in theory.assumptions[n].formula.each]
        for name, formula in each:
            sides = [theory.reader.value(side) for side in (formula.left, formula.right)]
            about = {n for side in sides for n in side.top.names() | side.bottom().names()}
            if any(n not in point and "(" not in n and n != "pi" for n in about):
                continue  # a rate of change that nobody asked for
            left, right = (points.ratio(side, point) for side in sides)
            assert RELATIONS[formula.relation](left, right), (name, left, right)
            met += 1
    assert met >= len(found)


def test_numbers_refute_only_what_is_wrong(circle: Links) -> None:
    theory: Theory = circle.theory.extended(
        results=[("right", "v^2 = mu/r", ()), ("wrong", "v^2 = mu/r^2", ())]
    )
    every = frozenset(theory.assumptions)
    assert not refuted(theory, every, theory.results["right"])
    assert refuted(theory, every, theory.results["wrong"])
    assert refuted(theory, every - {"gravity"}, theory.results["right"])


@pytest.mark.parametrize("path", THEORIES, ids=lambda path: path.name.partition(".")[0])
def test_numbers_do_not_refute_what_follows(path: Path) -> None:
    """What does not change has the rate 0, and rounding once left 1e-58 of it: not a difference."""
    theory = load(path)
    study, fixed = Study(theory), {a.name for a in theory.assumptions.values() if a.fixed}
    for name, result in theory.results.items():
        ways = study.frontier(name).ways
        assert ways, name
        for way in (theory.in_force(), *ways):
            assert not refuted(theory, fixed | set(way), result), (name, way)


HARD = """schema = "ykn-theory/1"
title = "t"
quantities = {{ a = {{}}, b = {{}}, z = {{}} }}
assumptions.near = {{ basis = "condition", says = "b = a + a*1e-{digits}" }}
assumptions.left = {{ basis = "definition", says = "z = b - a" }}
"""


@pytest.mark.parametrize("digits", [5, 15, 25, 35, 38, 41, 45, 55, 58, 62, 70])
def test_digits_that_cancel_do_not_refute(digits: int) -> None:
    """Of sixty digits few are left, or none: then numbers have nothing to say."""
    theory = loads(HARD.format(digits=digits)).extended(
        results=[
            ("right", f"z = a*1e-{digits}", ()),
            ("same", f"z*1e{digits} - a = 0", ()),
            ("wrong", f"z = 2*a*1e-{digits}", ()),
        ]
    )
    every = frozenset(theory.assumptions)
    assert not refuted(theory, every, theory.results["right"])
    assert not refuted(theory, every, theory.results["same"])
    assert refuted(theory, every, theory.results["wrong"]) == (digits < 40)


def test_functions_that_are_asked_together_get_the_answers_that_each_gets_alone() -> None:
    """The points at which a theory holds are drawn once for all of its functions."""
    together = linked(EXAMPLE / "theories" / "kepler.theory.toml")
    every = together.every()
    assert len(every) == 5
    assert len(together._drawn) == 1
    for own in every:
        alone = linked(EXAMPLE / "theories" / "kepler.theory.toml")
        assert alone.computed(own.link.name) == own
