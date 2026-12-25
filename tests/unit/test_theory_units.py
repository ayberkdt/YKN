"""Units and bounds of theories (ADR-0045), against values that are worked out another way."""

from __future__ import annotations

import random
from fractions import Fraction
from pathlib import Path

import pytest

from ykn.reporting.theory import Study, what_it_needs
from ykn.theory.bounds import bound, largest, ranges
from ykn.theory.document import load, loads
from ykn.theory.formulas import FormulaError, Reader
from ykn.theory.needs import corrections
from ykn.theory.polynomials import Polynomial
from ykn.theory.units import groups, mixed, problems, unit

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"


@pytest.mark.parametrize(
    ("one", "two"),
    [
        ("N", "kg*m/s^2"),
        ("J", "N*m"),
        ("W", "J/s"),
        ("Pa", "N/m^2"),
        ("V", "J/C"),
        ("ohm", "V/A"),
        ("F", "C/V"),
        ("T", "Wb/m^2"),
        ("H", "Wb/A"),
        ("Hz", "1/s"),
        ("km", "1000*m"),
        ("h", "60*min"),
        ("day", "24*h"),
        ("kg.m^2", "kg*m^2"),
        ("m^3/(kg*s^2)", "m^3/kg/s^2"),
        ("rad", "1"),
        ("mN", "g*m/s^2"),
        ("nm", "um/1000"),
        ("um", "mm/1000"),
        ("cm", "10*mm"),
        ("km", "100000*cm"),
        ("Mm", "1000*km"),
        ("Gm", "1000*Mm"),
        ("Tm", "1000*Gm"),
    ],
)
def test_units_are_products_of_the_base_units(one: str, two: str) -> None:
    assert unit(one) == unit(two)


@pytest.mark.parametrize(
    "text", ["m + s", "parsec", "m^x", "", "m^0.5", "m s", "1/0", "kkg", "mmin", "kday"]
)
def test_what_is_no_unit(text: str) -> None:
    with pytest.raises(FormulaError):
        unit(text)


UNITS = """
schema = "ykn-theory/1"
title = "t"
[quantities]
F = { unit = "N" }
m = { unit = "kg" }
a = { unit = "m/s^2" }
v = { unit = "km/s", varies = true }
x = { unit = "m", varies = true }
q = {}
w = { unit = "rad/s" }
t = { unit = "s", time = true }
[assumptions.own]
says = "SAYS"
basis = "law"
"""


@pytest.mark.parametrize(
    ("says", "wrong"),
    [
        ("F = m*a", None),
        ("F = m*v", "compares m kg s^-2 and m kg s^-1"),
        ("F = m*a + a", "adds"),
        ("v = x'", None),
        ("v' = x''", None),
        ("v = x''", "compares"),
        ("F = 0", None),
        ("F = 1", "compares"),
        ("F = q*a", None),  # nothing is said about the unit of q
        ("a = sqrt(F^2/m^2)", None),
        ("a = sqrt(F/m)", "compares"),
        ("x = v*t*cos(w*t)", None),
        ("x = v*t*cos(t)", "takes a number without a unit"),
        ("x = v*t*log(m)", "divide by a constant with that unit, as in log(m/m0)"),
        ("x = v*t + (x/t)^2/a", None),
        ("-x^2 > x", "compares"),
    ],
)
def test_the_units_of_a_formula(says: str, wrong: str | None) -> None:
    found = problems(loads(UNITS.replace("SAYS", says)))
    if wrong is None:
        assert found == []
    else:
        assert len(found) == 1
        assert found[0].startswith("assumptions.own: ")
        assert wrong in found[0]


def test_an_unknown_unit_is_a_problem() -> None:
    text = UNITS.replace("SAYS", "F = m*a").replace('unit = "kg"', 'unit = "stone"')
    found = problems(loads(text))
    assert found == ["quantities.m: unit stone: 'stone' is no unit that is known here"]


def test_a_formula_that_lost_a_factor_of_c_squared() -> None:
    """The algebra cannot see it: ``E^2 - (m*c)^2 - (p*c)^2`` is as good a polynomial as any."""
    text = """
schema = "ykn-theory/1"
title = "t"
[quantities]
E = { unit = "J" }
m = { unit = "kg" }
p = { unit = "kg*m/s" }
c = { unit = "m/s" }
[assumptions.own]
says = "E^2 = (m*c)^2 + (p*c)^2"
basis = "law"
"""
    assert "adds" in problems(loads(text))[0]
    assert problems(loads(text.replace("(m*c)^2", "(m*c^2)^2"))) == []


def test_the_products_without_a_unit() -> None:
    """The period of a pendulum: ``g*T^2/L`` is the only one, and the mass is not in it."""
    text = """
schema = "ykn-theory/1"
title = "t"
[quantities]
T = { unit = "s" }
L = { unit = "m" }
g = { unit = "m/s^2" }
m = { unit = "kg" }
s = {}
"""
    theory = loads(text)
    found, without = groups(theory, ["T", "L", "g", "m"])
    assert without == ()
    assert found in (("g*T^2/L",), ("L/(T^2*g)",), ("T^2*g/L",))
    assert groups(theory, ["T", "L", "s"])[1] == ("s",)
    assert groups(theory, ["T", "L"])[0] == ()
    bodies = load(EXAMPLES / "two_bodies.theory.toml")
    found, _ = groups(bodies, ["w", "a", "G", "m1", "m2"])
    assert len(found) == 2
    assert problems(bodies) == []


# --- bounds ---------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(10))
def test_a_bound_is_kept_everywhere_in_the_box(seed: int) -> None:
    rng = random.Random(seed)
    reader = Reader({"a": "any", "b": "any", "c": "any"})
    text = rng.choice(
        [
            "a*b - c^2",
            "(a - b)/(c^2 + 1)",
            "a^3 - 2*a*b*c + 1",
            "1/(a^2 + b^2 + 1/2)",
            "(a + b)^2/(4 + c)",
        ]
    )
    value = reader.expression(text)
    ends = {n: sorted(Fraction(rng.randint(-30, 30), 10) for _ in range(2)) for n in "abc"}
    box = {n: (low, high) for n, (low, high) in ends.items()}
    most = largest(value, box, 100)
    assert most is not None
    top = Fraction(0)
    for _ in range(300):
        at = {
            n: low + (high - low) * Fraction(rng.randint(0, 20), 20)
            for n, (low, high) in box.items()
        }
        above, below = value.top.at(at).constant(), value.bottom().at(at).constant()
        assert above is not None
        assert below
        size = abs(Fraction(above) / below)
        assert size <= most
        top = max(top, size)
    assert most <= 3 * top + Fraction(1, 2)  # and it is of the right size
    finer = largest(value, box, 800)
    assert finer is not None
    assert finer <= most


def test_a_bound_is_open_where_something_can_be_0() -> None:
    value = Reader({"a": "any"}).expression("1/a")
    assert largest(value, {"a": (Fraction(-1), Fraction(1))}) is None
    assert largest(value, {"a": (Fraction(2), Fraction(4))}) == Fraction(1, 2)


def test_the_error_of_the_pendulum() -> None:
    study = Study(load(EXAMPLES / "pendulum.theory.toml"))
    payload, lines = what_it_needs(study, "frequency")
    found = payload["bound"]
    most = float(Fraction(found["most"]))
    # g/theta times what the sine is off by, at the ends of the ranges
    assert most == pytest.approx(9.84 / 0.05 * 0.000167)
    assert any("differ by at most 0.03287" in line for line in lines)
    assert found["not_stated"] == []


def test_what_is_not_stated_leaves_the_bound_open() -> None:
    study = Study(load(EXAMPLES / "near_circle.theory.toml"))
    payload, lines = what_it_needs(study, "frequency")
    assert payload["bound"]["most"] is None
    assert "off_by of radial" in payload["bound"]["not_stated"]
    assert any("how wrong it can be is open; not stated:" in line for line in lines)


def test_a_dropped_power_is_as_large_as_it_is() -> None:
    text = """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = { sign = "positive", between = [1, 2] }
e = { between = [-0.1, 0.2] }
b = {}
[assumptions.one]
says = "b = a*(1 + e)^2"
basis = "law"
off_by = 0
[assumptions.small]
says = "e^2 = 0"
basis = "truncation"
[results.first]
says = "b = a*(1 + 2*e)"
"""
    theory = loads(text)
    study = Study(theory)
    ground, answer = study.shortest("first", study.frontier("first").ways[0])
    assert answer.proof is not None
    goal = theory.results["first"].formula
    found = bound(theory, goal, corrections(ground, answer.proof))
    assert found.lacking == ()
    assert found.most == Fraction(2) * Fraction(4, 100)  # a*e^2 at the ends
    assert [s.key for s in found.shares] == ["small", "one"]
    assert isinstance(ground.goal.zero, Polynomial)  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("units", "says", "wrong"),
    [
        ({"v": "km/s", "mu": "km^3/s^2", "r": "km"}, "v^2 = mu/r", None),
        ({"v": "m/s", "mu": "m^3/s^2", "r": "m"}, "v = sqrt(mu/r)", None),
        ({"v": "km/s", "mu": "km^3/s^2", "r": "km"}, "v = sqrt(mu/r)", None),
        ({"v": "km/s", "mu": "m^3/s^2", "r": "km"}, "v^2 = mu/r", "1e+09"),
        ({"v": "m/s", "mu": "m^3/s^2", "r": "km"}, "v = sqrt(mu/r)", "1000"),
        ({"v": "cm/s", "mu": "m^3/s^2", "r": "m"}, "v = sqrt(mu/r)", "100"),
        ({"v": "m", "mu": "mm", "r": "m"}, "v = r + mu", "1000"),
        ({"v": "1", "mu": "kg", "r": "g"}, "v = log(mu/r)", "1000"),
        ({"v": "1", "mu": "g", "r": "g"}, "v = log(mu/r)", None),
        ({"mu": "mm", "r": "m"}, "v = r + mu", "1000"),  # v has none, the sum is wrong anyway
        ({"mu": "mm", "r": "m"}, "v = r*mu", None),
        ({"v": "m", "mu": "km"}, "v - mu = 0", "1000"),
        ({"v": "m", "mu": "km"}, "v = r + mu", None),  # r has none, so the sum has none
        ({"v": "m", "mu": "s"}, "v = mu", None),  # this is wrong in another way
    ],
)
def test_numbers_can_be_put_into_a_formula(
    units: dict[str, str], says: str, wrong: str | None
) -> None:
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
    for name in ("v", "mu", "r"):
        own = f'unit = "{units[name]}", ' if name in units else ""
        text += f'{name} = {{ {own}sign = "positive" }}\n'
    theory = loads(text)
    found = mixed(theory, {"law": theory.read(says)})
    if wrong is None:
        assert found == []
    else:
        [line] = found
        assert line.startswith("law ")
        assert line.endswith(f" numbers in units that differ by a factor of {wrong}")


def test_the_unit_of_time_counts_in_a_rate_of_change() -> None:
    text = (
        'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\nt = {{ unit = "{}", time = true }}\n'
        'x = {{ unit = "m", varies = true }}\nv = {{ unit = "m/s", varies = true }}\n'
    )
    for unit_of_time, wrong in (("s", []), ("min", ["one compares numbers"])):
        theory = loads(text.format(unit_of_time))
        found = mixed(theory, {"one": theory.read("v = x'")})
        assert [line.partition(" in units")[0] for line in found] == wrong
        assert problems(theory) == []


def test_there_is_no_bound_for_numbers_that_do_not_fit_together() -> None:
    """The bound was once worked out from kilometres and metres as if they were the same."""
    text = """
schema = "ykn-theory/1"
title = "The speed on a circle"
[quantities]
v = {{ unit = "{v}", sign = "positive", between = [7, 8] }}
r = {{ unit = "km", sign = "positive", between = [6800, 7000] }}
mu = {{ unit = "{mu}", sign = "positive", between = [398600, 398601] }}
[assumptions.circle]
says = "v^2/r = mu/r^2"
basis = "idealization"
off_by = 0.0001
[results.speed]
says = "v^2 = mu/r"
"""
    good, bad = (
        what_it_needs(Study(loads(text.format(v="km/s", mu=mu))), "speed")
        for mu in ("km^3/s^2", "m^3/s^2")
    )
    assert good[0]["bound"]["most"] == "7/10"  # r times what the assumption is off by
    assert bad[0]["bound"]["most"] is None
    assert bad[0]["bound"]["not_stated"] == [
        "one system of units: circle compares numbers in units that differ by a factor of 1e+09",
        "one system of units: it compares numbers in units that differ by a factor of 1e+09",
    ]
    assert "how wrong it can be is open; not stated: one system of units" in "\n".join(bad[1])


RANGES = """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = {{ sign = "positive", between = [1, 2] }}
b = {{ between = [-1, 3] }}
z = {{}}
s = {{ {more} }}
q = {{}}
w = {{}}
free = {{}}
u = {{}}
[assumptions.last]
says = "q = s/a"
basis = "definition"
[assumptions.sum]
says = "s = a - 2*b"
basis = "definition"
[assumptions.root]
says = "w = sqrt(a)"
basis = "definition"
[assumptions.open]
says = "z = 1/b"
basis = "definition"
[assumptions.unknown]
says = "u = free + a"
basis = "definition"
[assumptions.law]
says = "free = b"
basis = "law"
"""


def test_a_definition_gives_the_range_of_what_it_defines() -> None:
    both = {"a": (1, 2), "b": (-1, 3)}
    box = ranges(loads(RANGES.format(more="")))
    # not for a root, for something over a range with 0 in it, or for what has no range itself
    assert box == {**both, "s": (-5, 4), "q": (-5, 4)}
    box = ranges(loads(RANGES.format(more="between = [-1, 3]")))
    assert box == {**both, "s": (-1, 3), "q": (-1, 3)}  # what is stated counts
    for a, b in (
        (Fraction(1), Fraction(3)),
        (Fraction(2), Fraction(-1)),
        (Fraction(3, 2), Fraction(0)),
    ):
        assert -5 <= a - 2 * b <= 4
        assert -5 <= (a - 2 * b) / a <= 4


def test_a_range_below_0_is_divided_by_as_well() -> None:
    text = RANGES.format(more="").replace("between = [-1, 3]", "between = [-4, -2]")
    assert ranges(loads(text))["z"] == (Fraction(-1, 2), Fraction(-1, 4))
