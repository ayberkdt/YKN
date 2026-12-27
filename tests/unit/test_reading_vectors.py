"""One line about vectors, and the numbers that a function takes and returns (ADR-0050)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading import together
from ykn.reading.compare import Comparison, Mismatch, compare
from ykn.reading.function import read
from ykn.reading.project import Sources
from ykn.reading.together import Together
from ykn.reading.vectors import in_short
from ykn.theory.notation import parse_expression

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "reading"
R3 = {"r": (3,)}
RV = {"r": (3,), "v": (3,)}
STATE = {"state": (6,)}

Ask = Callable[..., Comparison]


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=FIXTURE))


@pytest.fixture(scope="module")
def ask(sources: Sources) -> Ask:
    def ask(
        function: str, formula: str, shapes: Any = None, *where: str, part: str | None = None
    ) -> Comparison:
        reading = read(sources.index, f"samples.space.{function}", shapes=shapes)
        (found,) = compare(reading, formula, where=where, part=part)
        return found

    return ask


@pytest.mark.parametrize(
    ("function", "formula", "shapes", "part"),
    [
        ("gravity", "a = -mu*r/norm(r)^3", R3, None),
        ("gravity", "-mu*r/norm(r)^3", R3, None),
        ("gravity", "gravity = -mu*r/norm(r)^3", R3, None),
        ("gravity", "a*norm(r)^3 + mu*r = 0", R3, None),
        ("gravity", "0 = a*norm(r)^3 + mu*r", R3, None),
        # one number of it, by its place, as NumPy or as a book writes it
        ("gravity", "a[2] = -mu*r[2]/norm(r)^3", R3, None),
        ("gravity", "a.z = -mu*r.z/norm(r)^3", R3, None),
        ("gravity", "gravity[2] = -mu*r.z/norm(r)^3", R3, None),
        ("gravity", "gravity[0:2] = -mu*r[0:2]/norm(r)^3", R3, None),
        ("gravity", "a = -mu*r.z/norm(r)^3", R3, "2"),
        ("gravity", "gravity_2 = -mu*r_2/norm(r)^3", R3, None),
        # one number that needs all of them
        ("gravity", "dot(r, a) = -mu/norm(r)", R3, None),
        ("gravity", "norm(a)^2 = mu^2/dot(r, r)^2", R3, None),
        ("gravity", "cross(r, a) = 0", R3, None),
        ("gravity", "gravity_0*r_1 = gravity_1*r_0", R3, None),
        # part of a longer array
        ("motion", "a = -mu*state[0:3]/norm(state[0:3])^3", STATE, "3:6"),
        ("motion", "a = -mu*state[:3]/norm(state[ : 3 ])^3", STATE, "[3:]"),
        ("motion", "v = state[3:]", STATE, ":3"),
        ("motion", "motion[3:6] = -mu*state[0:3]/norm(state[0:3])^3", STATE, None),
        ("motion", "dy[0:3] = state[3:6]", STATE, None),
        ("momentum", "h = cross(r, v)", RV, None),
        ("momentum", "dot(h, r) = 0", RV, None),
        ("momentum", "norm(h)^2 = dot(r, r)*dot(v, v) - dot(r, v)^2", RV, None),
        # a function that returns two vectors, and an array that it works out itself
        ("frame", "h = cross(r, v)", RV, "0"),
        ("frame", "k = r*dot(v, v) - v*dot(r, v)", RV, "1"),
        ("frame", "k = cross(v, h)", RV, "1"),
        ("eccentricity", "e = (r*dot(v, v) - v*dot(r, v))/mu - r/norm(r)", RV, None),
        ("eccentricity", "e = ((dot(v, v) - mu/norm(r))*r - dot(r, v)*v)/mu", RV, None),
        ("spin", "dot(b, a) = 0", {"a": (2,)}, None),
        ("spin", "cross(a, b) = w*dot(a, a)", {"a": (2,)}, None),
        ("spin", "b = w*vec(-a.y, a.x)", {"a": (2,)}, None),
        ("matrix", "y.x = m[0][0]*x[0] + m[0, 1]*x[1]", {"m": (2, 2), "x": (2,)}, None),
        # the source says how long it is, or what it is called
        ("unpacked", "U = -mu/norm(r[0:2])", None, None),
        # numbers that are called like those of an array are none
        ("two_numbers", "x = 4*x_0*x_1 + 2*x_0", None, None),
        ("two_numbers", "y = y_0*y_1 + y_0", None, None),
        ("Body.potential", "U = -mu/norm(r)", None, None),
        # an array that is an attribute
        ("Probe.momentum", "h = cross(self.r, self.v)", {"self.r": (3,), "self.v": (3,)}, None),
        ("Probe.momentum", "h = cross(r, v)", {"self.r": (3,), "self.v": (3,)}, None),
        # and is the same array whenever it is asked for: its first number was set to 0
        ("Probe.turned", "s = self.r[1]", {"self.r": (3,)}, None),
        ("Body.potential", "U = -self.mu/norm(self.r)", None, None),
        ("Body.potential", "U = -mu/sqrt(self.r[0]^2 + r.y^2 + self.r.z^2)", None, None),
    ],
)
def test_the_same_vector(
    ask: Ask, function: str, formula: str, shapes: Any, part: str | None
) -> None:
    found = ask(function, formula, shapes, part=part)
    assert found.verdict == "same", found
    assert found.formula == formula
    assert found.points == 24


@pytest.mark.parametrize(
    ("function", "formula", "shapes", "part", "wrong", "factor"),
    [
        ("gravity", "a = mu*r/norm(r)^3", R3, None, "gravity_0 gravity_1 gravity_2", "-1"),
        ("gravity", "a = -mu*r/norm(r)^2", R3, None, "gravity_0 gravity_1 gravity_2", None),
        ("gravity", "a = -mu*r/norm(r[0:2])^3", R3, None, "gravity_0 gravity_1 gravity_2", None),
        ("momentum_slip", "h = cross(r, v)", RV, None, "momentum_slip_1", None),
        ("momentum", "h = cross(v, r)", RV, None, "momentum_0 momentum_1 momentum_2", "-1"),
        ("momentum", "cross(h, r) = 0", RV, None, "component x|component y|component z", None),
        ("frame", "k = cross(r, v)", RV, "1", "frame_1_0 frame_1_1 frame_1_2", None),
        ("motion", "a = -mu*state[:3]/norm(state[:3])^3", STATE, "0:3", "0 1 2", None),
        ("spin", "b = w*a", {"a": (2,)}, None, "spin_0 spin_1", None),
    ],
)
def test_a_vector_that_is_another_one(
    ask: Ask,
    function: str,
    formula: str,
    shapes: Any,
    part: str | None,
    wrong: str,
    factor: str | None,
) -> None:
    found = ask(function, formula, shapes, part=part)
    assert found.verdict == "differs"
    named = [own.result for own in found.components if own.verdict == "differs"]
    split = wrong.split("|") if "|" in wrong else wrong.split()
    assert [name.removeprefix("motion_") for name in named] == split
    assert found.result == named[0]
    assert found.factor == factor
    assert found.values is not None


def test_a_slip_in_one_number_says_which(ask: Ask) -> None:
    found = ask("momentum_slip", "h = cross(r, v)", RV)
    verdicts = [(own.result, own.verdict, own.factor) for own in found.components]
    assert verdicts == [
        ("momentum_slip_0", "same", None),
        ("momentum_slip_1", "differs", "-1"),
        ("momentum_slip_2", "same", None),
    ]
    at = {name: float(value) for name, value in found.at}
    assert found.values is not None
    slip = at["r_0"] * at["v_2"] - at["r_2"] * at["v_0"]
    assert float(found.values[0]) == pytest.approx(slip, rel=1e-11)
    assert float(found.values[1]) == pytest.approx(-slip, rel=1e-11)


@pytest.mark.parametrize("shapes", [R3, None])
def test_a_number_that_the_function_never_looks_at(ask: Ask, shapes: Any) -> None:
    """The formula needs r[2]. The function does without it, and is wrong."""
    function = "in_plane_only" if shapes else "unpacked"
    found = ask(function, "U = -mu/norm(r)", shapes)
    assert found.verdict == "differs"
    at = {name: float(value) for name, value in found.at}
    assert found.values is not None
    flat = math.hypot(at["r_0"], at["r_1"])
    assert float(found.values[0]) == pytest.approx(-at["mu"] / flat, rel=1e-11)
    assert float(found.values[1]) == pytest.approx(-at["mu"] / math.hypot(flat, at["r_2"]))
    assert ask(function, "U = -mu/sqrt(r.x^2 + r.y^2)", shapes).verdict == "same"


def test_a_way_that_does_without_an_input(sources: Sources) -> None:
    """Where k < 0 the function returns 0 and never looks at r."""
    reading = read(sources.index, "samples.space.either", shapes=R3)
    found = compare(reading, "k*dot(r, r)")
    assert [(own.when, own.verdict) for own in found] == [("k < 0", "differs"), ("k >= 0", "same")]
    assert {name for name, _ in found[0].at} == {"k", "r_0", "r_1", "r_2"}
    assert found[0].values is not None
    assert found[0].values[0] == "0"


def test_facts_about_vectors(ask: Ask) -> None:
    formula = "norm(a) = mu/norm(r)^2"
    assert ask("gravity", formula, R3).verdict == "differs"  # where mu < 0
    for where in ("mu > 0", "mu > 0, norm(r) > 6378", "mu > dot(r, vec(0, 0, 1)), r[2] > 0"):
        found = ask("gravity", formula, R3, where)
        assert (found.verdict, found.provided) == ("same", ()), where


@pytest.mark.parametrize(
    ("function", "formula", "shapes", "where", "part", "message"),
    [
        ("gravity", "a = -mu*R/norm(r)^3", R3, "", None, "R is no name .* did you mean r[?]"),
        ("gravity", "a = q[0:3]", R3, "", None, "q is no name of the function; it has gravity_0"),
        ("gravity", "a[0] = q[0]", R3, "", None, "is no name of the function"),
        ("gravity", "a.x = q", R3, "", None, "is no name of the function"),
        ("gravity", "a.x - 1", R3, "", None, "a is no name of the function"),
        ("in_plane_only", "U = q[0:3]", R3, "", None, "q is no array of in_plane_only"),
        ("gravity", "a = r[3]", R3, "", None, "r has 3 numbers; there is no r.3."),
        ("gravity", "a[3] = 1", R3, "", None, "a.3. is neither an input nor a result of gravity"),
        ("gravity", "a = r[0:1]", R3, "", None, "r.0:1. has one number, and a vector here has"),
        ("gravity", "a = r*r", R3, "", None, "the product of two vectors is dot"),
        ("gravity", "a = r/r", R3, "", None, "nothing can be divided by a vector"),
        ("gravity", "a = r + mu", R3, "", None, "a number cannot be added to a vector"),
        ("gravity", "a = sqrt(r)", R3, "", None, "sqrt.. takes a number, not a vector"),
        ("gravity", "a = dot(r, r)", R3, "", None, "one side is a number and the other a vector"),
        ("gravity", "a = vec(1, 2)", R3, "", None, "a vector of 3 numbers is never one of 2"),
        ("gravity", "a = mu*norm(mu)", R3, "", None, "norm.. takes a vector; --shape NAME=3 says"),
        ("gravity", "a = r + vec(1, 2)", R3, "", None, "of 3 numbers does not go with one of 2"),
        ("gravity", "a = r", R3, "", "0", "--part 0 names gravity_0, and the formula is about 3"),
        ("gravity", "a = r", R3, "", "7", "7 is none of its results: gravity_0, gravity_1"),
        ("gravity", "gravity_0 = r_0", R3, "", "1", "--part 1 is gravity_1, and the formula is"),
        ("gravity", "a = grad(mu/norm(r))", R3, "", None, "how something changes with the place"),
        ("gravity", "a = d(r, x)", R3, "", None, "how something changes with the place"),
        ("gravity", "a = r'", R3, "", None, "a rate of change is no value"),
        ("gravity", "a = r", R3, "r > 0", None, "take its norm"),
        ("frame", "h = cross(r, v)", RV, "", "1", "--part 1 names frame_1_0,.* is about h"),
        ("in_plane_only", "U = r", R3, "", None, "returns one number and the formula is about 3$"),
        ("motion", "a = state", STATE, "", None, "state has 6 numbers.*state.0:3. is a part"),
        ("motion", "a = state[:3]", STATE, "", None, "returns 6 numbers.*--part 0:3 names 3"),
        ("matrix", "y = m[0]", {"m": (2, 2), "x": (2,)}, "", None, "m.0. is not used by matrix"),
        ("in_plane_only", "U = -mu/norm(r)", None, "", None, "how long r is, is not known"),
        ("Probe.momentum", "h = q", {"self.r": (3,), "self.v": (3,)}, "", None, "q is no name of"),
        (
            "Body.potential",
            "U = self.nu",
            None,
            "",
            None,
            "self.nu is not used by potential; it has",
        ),
        ("in_plane_only", "U = r[0:2]", None, "", None, "how long r is, .* --shape r=3 says it"),
        ("by_rounding", "norm(x)", None, "", None, "norm.. takes a vector"),
        ("by_rounding", "y = dot(x, x)", None, "", None, "dot.. takes a vector"),
        ("by_rounding", "y = d(x, x)", None, "", None, "how something changes with the place"),
    ],
)
def test_a_question_about_vectors_that_cannot_be_asked(
    ask: Ask,
    function: str,
    formula: str,
    shapes: Any,
    where: str,
    part: str | None,
    message: str,
) -> None:
    with pytest.raises(Mismatch, match=message):
        ask(function, formula, shapes, *([where] if where else []), part=part)


def test_lengths_that_do_not_agree_say_nothing(sources: Sources) -> None:
    reading = read(sources.index, "samples.space.two_lengths")
    assert reading.shapes == {"r": ()}
    with pytest.raises(Mismatch, match="how long r is, is not known"):
        compare(reading, "dot(r, r)")
    assert read(sources.index, "samples.space.unpacked").shapes == {"r": (3,)}


def test_names_of_the_source_in_a_formula(sources: Sources) -> None:
    motion = read(sources.index, "samples.space.motion", shapes=STATE)
    assert (
        in_short(motion, "state[0] + state[ 5 ]*1.5e3 + sin(t)")
        == "state_0 + state_5*1.5e3 + sin(t)"
    )
    assert in_short(motion, "norm(state[1:4])") == "norm(vec(state_1, state_2, state_3))"
    body = read(sources.index, "samples.space.Body.potential")
    assert in_short(body, "self.mu/norm(self.r) - self.r.y") == "mu/norm(r) - r_1"


# --- numbers -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("function", "formula", "same"),
    [
        ("gravity", "a.x*norm(r)^3 + mu*r.x = 0", True),
        ("gravity", "a.x*norm(r)^3 + mu*r.x = 1e-30*r.x", False),
        ("momentum", "h.x - r.y*v.z + r.z*v.y = 0", True),
    ],
)
def test_what_rounding_leaves_is_no_difference(
    ask: Ask, function: str, formula: str, same: bool
) -> None:
    """One side is 0, and the other a sum that is 0 but for the last of its sixty digits."""
    shapes = R3 if function == "gravity" else RV
    assert ask(function, formula, shapes).verdict == ("same" if same else "differs")


def test_rounding_takes_no_point_another_way(sources: Sources) -> None:
    reading = read(sources.index, "samples.space.by_rounding")
    first, second = compare(reading, "x")
    assert (first.verdict, first.points) == ("undecided", 0)
    assert second.verdict == "same"


# --- random formulas, computed twice -------------------------------------------------------------

Vector = tuple[float, float, float]
Values = dict[str, Any]
Of = tuple[str, str, Callable[[Values], Any]]


def _cross(one: Vector, two: Vector) -> Vector:
    (p, q, r), (x, y, z) = one, two
    return (q * z - r * y, r * x - p * z, p * y - q * x)


def _sum(one: Vector, two: Vector, by: float = 1) -> Vector:
    x, y, z = (a + by * b for a, b in zip(one, two, strict=True))
    return x, y, z


def _times(number: float, one: Vector) -> Vector:
    x, y, z = one
    return number * x, number * y, number * z


def _dot(one: Vector, two: Vector) -> float:
    return sum(x * y for x, y in zip(one, two, strict=True))


def _vector(pick: random.Random, depth: int) -> Of:
    """The same vector as NumPy has it, as a book has it, and as a function of its inputs."""
    kinds = ["name", "sum", "gap", "cross", "times", "over"]
    kind = pick.choice(kinds if depth else kinds[:1])
    if kind == "name":
        name = pick.choice("ab")
        return name, name, lambda v: v[name]
    code, formula, one = _vector(pick, depth - 1)
    if kind in ("times", "over"):
        k_code, k_formula, k = _number(pick, depth - 1)
        if kind == "times":
            return f"{k_code} * {code}", f"{k_formula}*{formula}", lambda v: _times(k(v), one(v))
        return (
            f"({code} / (1 + {k_code} ** 2))",
            f"({formula}/(1 + {k_formula}^2))",
            lambda v: _times(1 / (1 + k(v) ** 2), one(v)),
        )
    other_code, other_formula, two = _vector(pick, depth - 1)
    if kind == "cross":
        return (
            f"np.cross({code}, {other_code})",
            f"cross({formula}, {other_formula})",
            lambda v: _cross(one(v), two(v)),
        )
    sign, by = ("+", 1) if kind == "sum" else ("-", -1)
    return (
        f"({code} {sign} {other_code})",
        f"({formula} {sign} {other_formula})",
        lambda v: _sum(one(v), two(v), by),
    )


def _number(pick: random.Random, depth: int) -> Of:
    kinds = ["name", "dot", "norm"]
    kind = pick.choice(kinds if depth else kinds[:1])
    if kind == "name":
        return "k", "k", lambda v: v["k"]
    code, formula, one = _vector(pick, depth - 1)
    if kind == "norm":
        return f"np.linalg.norm({code})", f"norm({formula})", lambda v: math.hypot(*one(v))
    other_code, other_formula, two = _vector(pick, depth - 1)
    return (
        f"np.dot({code}, {other_code})",
        f"dot({formula}, {other_formula})",
        lambda v: _dot(one(v), two(v)),
    )


SEEDS = range(60)


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> tuple[Sources, list[Of]]:
    root = tmp_path_factory.mktemp("made")
    each = [_vector(random.Random(seed), 2) for seed in SEEDS]
    lines = ["import numpy as np"]
    for seed, (code, _, _) in enumerate(each):
        lines += ["", "", f"def f{seed}(a, b, k):", f"    return {code}"]
    (root / "src" / "made").mkdir(parents=True)
    (root / "src" / "made" / "__init__.py").write_text("\n".join(lines), encoding="utf-8")
    return Sources.of(ProjectConfig(root=root)), each


@pytest.mark.parametrize("seed", SEEDS)
def test_random_formulas_about_vectors(made: tuple[Sources, list[Of]], seed: int) -> None:
    sources, each = made
    _, formula, value = each[seed]
    reading = read(sources.index, f"made.f{seed}", shapes={"a": (3,), "b": (3,)})
    (right,) = compare(reading, f"w = {formula}")
    assert right.verdict in ("same", "agrees"), (formula, right)
    assert right.points == 24
    # A formula that is off by a little is off at a point that is shown, with the two values.
    extra, more = random.Random(-seed).choice(
        [("a", lambda v: v["a"]), ("vec(0, 1, 0)", lambda _: (0.0, 1.0, 0.0))]
    )
    (wrong,) = compare(reading, f"w = {formula} + {extra}/1000")
    assert wrong.verdict == "differs", formula
    assert wrong.values is not None
    at = {name: float(number) for name, number in wrong.at}
    values: Values = {n: tuple(at.get(f"{n}_{i}", 0.0) for i in range(3)) for n in "ab"}
    values["k"] = at.get("k", 0.0)
    k = int(wrong.result[-1])
    computed, wanted = value(values)[k], value(values)[k] + more(values)[k] / 1000
    assert float(wrong.values[0]) == pytest.approx(computed, rel=1e-9, abs=1e-9)
    assert float(wrong.values[1]) == pytest.approx(wanted, rel=1e-9, abs=1e-9)


# --- the formula of the numbers, as the line of a book -------------------------------------------


@pytest.mark.parametrize(
    ("function", "shapes", "lines"),
    [
        ("gravity", R3, ["gravity = -mu*r/norm(r)^3"]),
        ("motion", STATE, ["motion[0:3] = state[3:6]"]),
        ("motion", STATE, ["motion[3:6] = -mu*state[0:3]/norm(state[0:3])^3"]),
        ("momentum", RV, ["momentum = cross(r, v)"]),
        ("frame", RV, ["h = cross(r, v)", "frame_1 = cross(v, h)"]),
        ("eccentricity", RV, ["h = cross(r, v)", "eccentricity = cross(v, h)/mu - r/norm(r)"]),
        ("either", R3, ["either = k*dot(r, r)"]),
        ("Body.potential", None, ["potential = -mu/norm(r)"]),
        # the order of the code stays
        ("radial", RV, ["radial = dot(v, r)/norm(r)"]),
        # in a plane, and four numbers as two times two
        ("spin", {"a": (2,)}, ["spin_0 = -w*a_1", "spin_1 = w*a_0"]),
        ("flat_motion", {"y": (4,)}, ["flat_motion[0:2] = y[2:4]"]),
        ("flat_motion", {"y": (4,)}, ["flat_motion[2:4] = -mu*y[0:2]/norm(y[0:2])^3"]),
        ("reversed_axis", R3, ["reversed_axis_0 = r_1", "reversed_axis_1 = r_0"]),
        # with a slip there is no vector that it could be
        ("momentum_slip", RV, ["momentum_slip_0 = r_1*v_2 - r_2*v_1"]),
        ("in_plane_only", R3, ["in_plane_only = -mu/sqrt(r_0^2 + r_1^2)"]),
    ],
)
def test_numbers_are_said_together(
    sources: Sources, function: str, shapes: Any, lines: list[str]
) -> None:
    reading = read(sources.index, f"samples.space.{function}", shapes=shapes)
    way = list(reading.returning())[-1]
    said = [f"{line.name} = {line.formula}" for line in Together(reading, way).lines()]
    assert [text for text in said if text in lines] == lines, said
    # and what is said can be asked
    for text in lines:
        if text.split(" ")[0] != "h":
            assert compare(reading, text)[-1].verdict == "same", text


def test_a_line_that_says_something_else_is_not_shown(
    sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What was found by laying formulas over each other is a guess until algebra agrees."""
    reading = read(sources.index, "samples.space.gravity", shapes=R3)
    (way,) = reading.ways
    assert [line.name for line in Together(reading, way).lines()] == ["gravity"]
    for guess in ("-mu*r/norm(r)^2", "mu*r/norm(r)^3", "r", "2*r"):
        found = (parse_expression(guess), True)
        monkeypatch.setattr(together._Laid, "_over", lambda self, nodes, found=found: found)
        lines = Together(reading, way).lines()
        assert [line.name for line in lines] == ["gravity_0", "gravity_1", "gravity_2"], guess


def test_a_long_root_in_a_condition(sources: Sources) -> None:
    reading = read(sources.index, "samples.space.outside", shapes=R3)
    whens = [Together(reading, way).when for way in reading.ways]
    assert whens == ["norm(r) < radius", "norm(r) >= radius"]


def _value(node: Any, values: Values) -> Any:
    """The value of a formula about vectors, worked out as its operators are defined."""
    parts = [_value(part, values) for part in node.parts]
    match node.kind, node.text:
        case "number", text:
            return float(text)
        case "name", text:
            return values[text]
        case "operator", "dot":
            return _dot(*parts)
        case "operator", "cross":
            return _cross(*parts)
        case "operator", "norm":
            return math.hypot(*parts[0])
        case "call", "sqrt":
            return math.sqrt(parts[0])
        case "power", _:
            return parts[0] ** node.power
    vectors = [isinstance(part, tuple) for part in parts]
    if node.kind in ("add", "subtract"):
        by = 1 if node.kind == "add" else -1
        return _sum(*parts, by) if all(vectors) else parts[0] + by * parts[1]
    if node.kind == "negate":
        return _times(-1, parts[0]) if vectors[0] else -parts[0]
    if node.kind == "over":
        return _times(1 / parts[1], parts[0]) if vectors[0] else parts[0] / parts[1]
    assert node.kind == "times"
    if any(vectors):
        number, vector = parts if vectors[1] else reversed(parts)
        return _times(number, vector)
    return parts[0] * parts[1]


@pytest.mark.parametrize("seed", SEEDS)
def test_what_is_said_together_is_what_is_computed(
    made: tuple[Sources, list[Of]], seed: int
) -> None:
    """The line for people has the value of the function, worked out by other means."""
    sources, each = made
    _, _, value = each[seed]
    reading = read(sources.index, f"made.f{seed}", shapes={"a": (3,), "b": (3,)})
    (way,) = reading.ways
    pick = random.Random(seed)
    values: Values = {n: tuple(pick.uniform(-2, 2) for _ in range(3)) for n in "ab"}
    values["k"] = pick.uniform(-2, 2)
    known: Values = dict(values)
    for n in "ab":
        known |= {f"{n}_{i}": x for i, x in enumerate(values[n])}
    for line in Together(reading, way).lines():
        found = known[line.name] = _value(parse_expression(line.formula), known)
        if isinstance(found, tuple):
            known |= dict(zip(line.numbers, found, strict=True))
        else:
            known |= dict.fromkeys(line.numbers, found)
    returned = tuple(known[result.name] for result in way.results)
    assert returned == pytest.approx(value(values), rel=1e-9, abs=1e-9)


def test_most_random_vectors_are_one_line(made: tuple[Sources, list[Of]]) -> None:
    sources, _ = made
    alone = 0
    for seed in SEEDS:
        reading = read(sources.index, f"made.f{seed}", shapes={"a": (3,), "b": (3,)})
        lines = Together(reading, reading.ways[0]).lines()
        alone += lines[-1].name == f"f{seed}"
    assert alone >= 50  # of 60; the others are written number by number, which is right as well
