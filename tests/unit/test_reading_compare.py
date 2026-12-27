"""Whether a function computes a formula from elsewhere: the right ones, and near misses."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading.compare import Comparison, Mismatch, compare, limited, not_shown
from ykn.reading.formula import number_text, written
from ykn.reading.function import read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.theory.formulas import parse_expression

HERE = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def projects() -> dict[str, Sources]:
    return {
        "orbits": Sources.of(ProjectConfig(root=HERE / "examples" / "orbits")),
        "samples": Sources.of(ProjectConfig(root=HERE / "tests" / "fixtures" / "reading")),
    }


def ask(
    projects: dict[str, Sources], symbol: str, formula: str, *where: str, **options: Any
) -> list[Comparison]:
    part = options.pop("part", None)
    reading = read(projects[symbol.partition(".")[0]].index, symbol, **options)
    return compare(reading, formula, where=where, part=part)


@pytest.mark.parametrize(
    ("symbol", "formula", "where"),
    [
        ("orbits.kepler.period", "T = 2*pi*sqrt(a^3/mu)", ""),
        ("orbits.kepler.period", "T^2 = 4*pi^2*a^3/mu", ""),
        ("orbits.kepler.period", "2*pi*a*sqrt(a/mu)", "a > 0, mu > 0"),
        ("orbits.kepler.mean_motion", "sqrt(mu/a^3)", "a > 0, mu > 0"),
        ("orbits.kepler.position", "x = a*(cos(angle) - e)", "part 0"),
        ("orbits.kepler.position", "position_1 = a*sin(angle)*sqrt(1 - e^2)", ""),
        ("orbits.ground.horizon", "acos(radius/(radius + height))", ""),
        ("orbits.ground.horizon", "cos(theta) = radius/(radius + height)", ""),
        ("orbits.ground.speed", "v = sqrt(mu*(2/distance - 1/a))", ""),
        # r = a (1 - e cos E): a root is settled by its square and the signs of both sides
        ("orbits.ground.altitude", "a*(1 - e*cos(angle)) - EARTH_RADIUS", "a > 0, 0 <= e < 1"),
        ("samples.plain.legendre", "(63*x^5 - 70*x^3 + 15*x)/8", ""),
        ("samples.plain.horner", "3*x^3 - 2.5*x^2 + 1", ""),
        ("samples.plain.guarded", "sqrt((1 - e)*(1 + e))", ""),
        ("samples.plain.Orbit.speed", "sqrt(MU/a*(1 + 2*e*cos(angle) + e^2)/(1 - e^2))", "a > 0"),
        # the constants of the source by their numbers instead of their names
        ("orbits.ground.altitude", "a*(1 - e*cos(angle)) - 6378.137", "a > 0, 0 <= e < 1"),
        (
            "samples.plain.Orbit.speed",
            "sqrt(398600.4418/a*(1 + 2*e*cos(angle) + e^2)/(1 - e^2))",
            "a > 0",
        ),
    ],
)
def test_the_same_formula_written_otherwise(
    projects: dict[str, Sources], symbol: str, formula: str, where: str
) -> None:
    part = where[5:] if where.startswith("part ") else None
    facts = () if part is not None or not where else (where,)
    (found,) = ask(projects, symbol, formula, *facts, part=part)
    assert found.verdict == "same", found
    assert found.points == 24


@pytest.mark.parametrize(
    ("symbol", "formula", "factor"),
    [
        ("orbits.kepler.period", "pi*sqrt(a^3/mu)", "2"),
        ("orbits.kepler.period", "sqrt(a^3/mu)", "2*pi"),
        ("orbits.kepler.period", "2*pi*sqrt(2*a^3/mu)", "sqrt(0.5)"),
        ("orbits.kepler.period", "2*pi*sqrt(a^2/mu)", None),
        ("orbits.kepler.mean_motion", "sqrt(mu/a^2)", None),
        ("samples.plain.horner", "3*x^3 - 2.5*x^2 + x + 1", None),
        ("samples.plain.legendre", "(63*x^5 - 70*x^3 + 15.0001*x)/8", None),
        # some of the points lie where the logarithm does not exist (V-182)
        ("samples.plain.softened", "log(1 + x)", None),
        ("samples.plain.softened", "log(2 + x) + 1", None),
    ],
)
def test_a_near_miss_is_shown_with_numbers(
    projects: dict[str, Sources], symbol: str, formula: str, factor: str | None
) -> None:
    (found,) = ask(projects, symbol, formula)
    assert found.verdict == "differs"
    assert found.values is not None
    assert found.values[0] != found.values[1]
    assert {name for name, _ in found.at} <= {"a", "mu", "x"}
    assert found.factor == factor


def test_the_numbers_can_be_checked_by_hand(projects: dict[str, Sources]) -> None:
    (found,) = ask(projects, "samples.plain.falling", "v0*t - g*t^2")
    at = {name: Fraction(value) for name, value in found.at}
    assert found.values is not None
    t, v0, g = at["t"], at["v0"], at["g"]
    assert float(found.values[0]) == pytest.approx(float(v0 * t - g * t**2 / 2), rel=1e-11)
    assert float(found.values[1]) == pytest.approx(float(v0 * t - g * t**2), rel=1e-11)


def test_signs_that_are_needed_and_not_said(projects: dict[str, Sources]) -> None:
    (found,) = ask(projects, "orbits.kepler.mean_motion", "sqrt(mu/a^3)")
    assert found.verdict == "same"
    assert found.provided == ("a >= 0", "mu >= 0")
    assert "mu != 0" in found.conditions
    (found,) = ask(projects, "orbits.kepler.period", "2*pi*a*sqrt(a/mu)")
    # where a < 0 the two differ, and that comes first
    assert found.verdict == "differs"
    assert float(dict(found.at)["a"]) < 0


def test_a_name_that_the_function_works_out_is_told(projects: dict[str, Sources]) -> None:
    (inside,) = ask(projects, "orbits.ground.speed", "sqrt(mu*(2/distance - 1/a))")
    assert (inside.verdict, inside.inside) == ("same", ("distance",))
    (inputs,) = ask(projects, "orbits.kepler.period", "2*pi*sqrt(a^3/mu)")
    assert inputs.inside == ()


def test_facts_on_a_box(projects: dict[str, Sources]) -> None:
    reading = read(projects["samples"].index, "samples.plain.guarded")
    (way,) = reading.returning()
    box = {"e": (0.0, 0.9)}
    # e = 0.5 is another way: the function raises an error there
    facts = ["e >= 0", "e < 1", "e < 0.9", "1 - e^2 > 0.1", "1 - e^2 > 0.2", "e != 1, e != 0.5"]
    assert not_shown(reading, way, facts, box) == ["e < 0.9", "1 - e^2 > 0.2"]
    with pytest.raises(Mismatch, match="r is no name of the function; it has e"):
        not_shown(reading, way, ["r > 0"], box)


def test_a_function_for_some_of_its_inputs(projects: dict[str, Sources]) -> None:
    whole = read(projects["samples"].index, "samples.plain.guarded")
    assert limited(whole, []) is whole
    some = limited(whole, ["0 <= e < 0.5"])
    (way,) = some.returning()
    assert way.when.endswith("0 <= e and e < 0.5")
    assert [c.line for c in way.conditions][-2:] == [0, 0]
    (found,) = compare(some, "sqrt(1 - e^2)")
    assert found.verdict == "same"


def test_every_way_is_asked(projects: dict[str, Sources]) -> None:
    found = ask(projects, "samples.plain.branches", "x^2")
    assert [(c.when, c.verdict) for c in found] == [
        ("x < 0", "differs"),
        ("0 <= x < 1", "same"),
        ("x >= 1", "differs"),
    ]


def test_agreement_without_a_derivation_is_no_proof(projects: dict[str, Sources]) -> None:
    """The angle itself is no operation of algebra: the numbers agree, and that is all it says."""
    (found,) = ask(projects, "samples.plain.shared", "x^2 - x*0.8 - 0.09")
    assert found.verdict == "same"
    (found,) = ask(projects, "samples.plain.angles", "atan(x)*180/pi + sqrt(x^2 + y^2) + 2*pi*x")
    assert found.verdict == "differs"


@pytest.mark.parametrize(
    ("symbol", "formula", "where", "message"),
    [
        ("orbits.ground.horizon", "radius/(radius + heigth)", (), "did you mean height?"),
        ("orbits.ground.speed", "v = sqrt(mu*(2/r - 1/a))", (), "r is no name of the function"),
        ("orbits.kepler.position", "a*sin(angle)", (), "it returns 2 numbers; say which one"),
        ("orbits.kepler.period", "T > a", (), "is an equation or an expression"),
        ("orbits.kepler.period", "T = 2*pi*(a", (), "cannot read|expected"),
        ("orbits.kepler.period", "T = a'", (), "a rate of change"),
        ("orbits.kepler.period", "2*pi*sqrt(a^3/mu)", ("a",), "is no comparison"),
        ("orbits.kepler.period", "2*pi*sqrt(a^3/mu)", ("b > 0",), "b is no name"),
    ],
)
def test_a_question_that_cannot_be_asked(
    projects: dict[str, Sources], symbol: str, formula: str, where: tuple[str, ...], message: str
) -> None:
    with pytest.raises(Mismatch, match=message):
        ask(projects, symbol, formula, *where)


def test_a_sum_of_thousands_of_terms(projects: dict[str, Sources]) -> None:
    """Too deep to be written and too deep for algebra, and the numbers still speak."""
    symbol = "samples.plain.thousands_of_terms"
    (way,) = read(projects["samples"].index, symbol).ways
    assert way.results[0].formula == "... (nested too deeply to be written: 6001 parts)"
    (found,) = ask(projects, symbol, "3000*sin(x)")
    assert (found.verdict, found.points) == ("agrees", 24)
    assert found.note == "the formula is nested too deeply for algebra"
    (found,) = ask(projects, symbol, "3001*sin(x)")
    assert found.verdict == "differs"


@pytest.mark.parametrize(
    ("symbol", "formula"),
    [
        ("orbits.kepler.period", "T^2*mu - 4*pi^2*a^3 = 0"),
        ("orbits.kepler.mean_motion", "0 = n^2*a^3 - mu"),
        ("samples.plain.horner", "3*x^3 - 2.5*x^2 + 1 - y = 0"),
    ],
)
def test_a_side_that_is_zero(projects: dict[str, Sources], symbol: str, formula: str) -> None:
    """What rounding leaves of a sum that is 0 is no difference from 0."""
    (found,) = ask(projects, symbol, formula)
    assert found.verdict == "same", found
    (found,) = ask(
        projects, symbol, formula.replace("a^3", "1.0000001*a^3").replace("+ 1", "+ 1.0000001")
    )
    assert found.verdict == "differs"


def test_two_results_in_one_formula(projects: dict[str, Sources]) -> None:
    """The distance from the focus, from both numbers that ``position`` returns."""
    symbol = "orbits.kepler.position"
    formula = "position_0^2 + position_1^2 = a^2*(1 - e*cos(angle))^2"
    (found,) = ask(projects, symbol, formula, "0 <= e < 1")
    assert (found.verdict, found.about) == ("same", ("position_0", "position_1"))
    (found,) = ask(projects, symbol, formula, "0 <= e < 1", part="1")
    assert found.verdict == "same"
    (found,) = ask(projects, symbol, formula.replace("(1 -", "(1 +"), "0 <= e < 1")
    assert found.verdict == "differs"


def test_numbers_as_people_write_them() -> None:
    for text in ("0", "7", "-7", "0.1", "-0.068", "398600.4418", "1e8", "6.674e-11", "1/3", "20"):
        assert number_text(Fraction(text)) == text
    assert number_text(Fraction("6.02214076e23")) == "6.02214076e23"
    assert number_text(Fraction("100000")) == "100000"
    assert Fraction(number_text(Fraction(0.1))) == Fraction(0.1)  # every digit of the float


@pytest.mark.parametrize(
    "text",
    [
        "a - (b + c)",
        "a - b + c",
        "a/(b*c)",
        "a/b*c",
        "a/(b/c)",
        "(a + b)^2/c",
        "-a*b",
        "a - (-b)",
        "(-a)^2",
        "sqrt(a^2 + b^2)",
        "a*(b + c)*d",
        "(a/b)^3",
        "2*pi*sqrt(a^3/mu)",
        "sin(a)^2 + cos(a)^2",
        "-(a + b)",
    ],
)
def test_a_formula_is_written_so_that_it_reads_the_same(text: str) -> None:
    node = parse_expression(text)
    again = parse_expression(written(node))
    assert written(again) == written(node)
    values = {"a": 1.7, "b": -2.3, "c": 0.9, "d": 3.1, "mu": 5.0}

    def value(tree: Any) -> float:
        import math

        parts = [value(part) for part in tree.parts]
        match tree.kind:
            case "number":
                return float(tree.text)
            case "name":
                return math.pi if tree.text == "pi" else values[tree.text]
            case "add":
                return parts[0] + parts[1]
            case "subtract":
                return parts[0] - parts[1]
            case "times":
                return parts[0] * parts[1]
            case "over":
                return parts[0] / parts[1]
            case "negate":
                return -parts[0]
            case "power":
                return float(parts[0] ** tree.power)
        return float(getattr(math, tree.text)(parts[0]))

    assert value(again) == pytest.approx(value(node), rel=1e-12)


# --- formulas as they stand in books -------------------------------------------------------------


@pytest.mark.parametrize(
    ("symbol", "formula", "verdict"),
    [
        ("samples.said.nusselt", "Nu = 0.023*Re^0.8*Pr^0.3", "same"),
        ("samples.said.nusselt", "Nu = 0.023*Re^(4/5)*Pr**0.3", "same"),
        ("samples.said.nusselt", "ln_ = log(0.023) + 0.8*log(Re) + 0.3*log(Pr)", "differs"),
        ("samples.said.nusselt", "Nu = 0.023*Re^0.8*Pr^0.4", "differs"),
        ("samples.said.nusselt", "Nu/Pr^0.3 = 0.023*Re^0.8", "same"),
        ("samples.said.film", "h = 0.9*(density^2*sin(angle*pi/180)/L)^0.25", "same"),
        ("samples.said.film", "h = 0.9*(density^2*sin(angle*pi/180)/L)^(1/3)", "differs"),
        ("samples.special.tail", "erfc(z/sqrt(2))/2", "same"),
        ("samples.special.tail", "(1 - erf(z/sqrt(2)))/2", "agrees"),
        ("samples.special.tail", "(1 - erf(z/2))/2", "differs"),
        ("samples.special.weibull_mean", "m = scale*gamma(1 + 1/shape)", "same"),
        ("samples.special.edge", "a^3 = volume", "agrees"),
        ("samples.lengths.largest", "max(max(x[0], x[1]), max(x[2], x[3]))", "agrees"),
    ],
)
def test_any_power_and_the_functions_of_a_library(
    projects: dict[str, Sources], symbol: str, formula: str, verdict: str
) -> None:
    """Until 27 December 2026 ``Re^0.8`` was refused, although ``ykn read`` wrote it itself."""
    options = {"shapes": {"x": (4,)}} if symbol.endswith("largest") else {}
    (found,) = ask(projects, symbol, formula, **options)
    assert found.verdict == verdict, found
    assert found.points == 24 or verdict == "differs"


def test_a_power_wants_a_logarithm(projects: dict[str, Sources]) -> None:
    (found,) = ask(projects, "samples.said.nusselt", "0.023*Re^0.8*Pr^0.3")
    assert found.powers
    assert set(found.conditions) == {"Re > 0", "Pr > 0"}
    (plain,) = ask(projects, "orbits.kepler.period", "2*pi*sqrt(a^3/mu)")
    assert not plain.powers


@pytest.mark.parametrize(
    ("formula", "read_as"),
    [
        ("T = 2 pi sqrt(a^3/mu)", "T = 2*pi*sqrt(a^3/mu)"),
        (r"T = 2\pi\sqrt{\frac{a^3}{\mu}}", "T = 2*pi*sqrt(a^3/mu)"),
        (r"2\pi\sqrt{a^3/\mu}", "2*pi*sqrt(a^3/mu)"),
        (r"\frac{T^2}{4\pi^2} = \frac{a^3}{\mu}", "T^2/(4*pi^2) = a^3/mu"),
    ],
)
def test_latex_and_signs_that_are_left_out(
    projects: dict[str, Sources], formula: str, read_as: str
) -> None:
    """A person may ask so, and is told how it was understood; a proof has to be written out."""
    reading = read(projects["orbits"].index, "orbits.kepler.period")
    (found,) = compare(reading, formula, from_a_book=True)
    assert (found.verdict, found.read_as) == ("same", read_as)
    with pytest.raises(Mismatch):
        compare(reading, formula)


def test_a_root_is_never_negative(projects: dict[str, Sources]) -> None:
    """``1/sqrt(f) = -2*log10(x)`` is meant where the right side is not negative."""
    reading = read(projects["samples"].index, "samples.said.friction")
    formula = "1/sqrt(f) = -2*log10(eD/3.7 + 5.74/Re^0.9)"
    (found,) = compare(reading, formula, from_a_book=True)
    assert (found.verdict, found.provided) == (
        "same",
        ("-2*log10(eD/3.7 + 5.74/Re^0.9) >= 0",),
    )
    (strict,) = compare(reading, formula)
    assert strict.verdict == "differs"
    (wrong,) = compare(reading, formula.replace("5.74", "5.76"), from_a_book=True)
    assert wrong.verdict == "differs"


@pytest.mark.parametrize(
    ("formula", "verdict"),
    [
        ("2/(exp(2*x*y) + 1)", "same"),
        ("1 - (exp(x*y) - exp(-x*y))/(exp(x*y) + exp(-x*y))", "same"),
        ("2/(exp(2*x*y) + 1.001)", "differs"),
    ],
)
def test_what_cancels_is_looked_at_in_more_digits(
    projects: dict[str, Sources], formula: str, verdict: str
) -> None:
    """``1 - tanh(1520)`` is 0 in 120 digits; until 27 December that was a counterexample."""
    (found,) = ask(projects, "samples.plain.rest", formula)
    assert found.verdict == verdict
    where = ("x > 30", "y > 30")  # 1 - tanh(900) is 1e-782
    (found,) = ask(projects, "samples.plain.rest", formula, *where)
    # there the last one is so near that nobody can tell, and nobody says that it is the same
    assert found.verdict == ("same" if verdict == "same" else "undecided")


def test_two_values_whose_quotient_is_too_large(projects: dict[str, Sources]) -> None:
    """1e+524377 and 1e-524378; until 27 December the command broke off there."""
    where = ("x > 14", "x < 14.4")
    (found,) = ask(projects, "samples.plain.beyond_all_numbers", "exp(-exp(x))", *where)
    assert (found.verdict, found.values is None) == ("differs", False)


def test_a_given_number_is_the_decimal_that_is_written(projects: dict[str, Sources]) -> None:
    """Until 27 December 2026 ``--with power=0.9`` read ``x^(8106479329266893/9007199254740992)``.

    That is the float nearest to 0.9. A number in the source is taken as it is written, and one
    that somebody gives has to be the same number.
    """
    reading = read(
        projects["samples"].index, "samples.plain.scaled", known={"power": 0.9, "factor": 0.1}
    )
    (way,) = reading.returning()
    assert way.results[0].formula == "0.1*x^0.9 + 0.1"
    (found,) = compare(reading, "0.1*x^0.9 + 0.1")
    assert found.verdict == "same"
    with pytest.raises(Unreadable, match="infinity is used as a number"):
        read(projects["samples"].index, "samples.plain.scaled", known={"factor": 1e999})


def test_a_rounded_number_is_told_from_another_formula(projects: dict[str, Sources]) -> None:
    (found,) = ask(projects, "samples.plain.in_radians", "degrees*pi/180")
    assert (found.verdict, found.factor) == ("differs", None)
    assert found.note == (
        "they agree to 17 digits: a rounded number in one of the two would explain that"
    )
    assert found.values is not None
    assert found.values[0] != found.values[1]
    (other,) = ask(projects, "samples.plain.in_radians", "degrees*pi/190")
    assert (other.verdict, other.note) == ("differs", "")
