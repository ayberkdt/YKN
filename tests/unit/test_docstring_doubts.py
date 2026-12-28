"""What was called wrong in packages of other people, and was not (ADR-0056, V-187).

The samples have the same shape as what was found there. The answers are worked out by hand: in
each of them either the formula is right, or nobody can say so from the source.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.books import NotRead, readings
from ykn.reading.docs import Documented, of_function
from ykn.reading.names import related
from ykn.reading.project import Sources
from ykn.reading.prose import written_in
from ykn.reading.units import changed
from ykn.rounding.program import Step
from ykn.theory.notation import written


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


def checked(sources: Sources, name: str) -> Documented:
    found = of_function(sources.index, f"samples.doubts.{name}")
    assert found is not None
    return found


#: The verdict, and what the answer has to say with it.
SAYS: dict[str, tuple[str, str]] = {
    # what the code calls is not read, so nobody knows its value
    "norm": ("open", "what _subset returns is not read"),
    "sight": ("open", "what _weight returns is not read"),
    # it is not read, but both sides have it from the same place
    "beside_it": ("same", ""),
    "beside_it_and_a_slip": ("differs", ""),
    "Rope.size": ("same", ""),
    # a letter of the formula that nothing in the code has the name of
    "minor_diameter": ("open", "H is no name of the code"),
    "equation_of_state": ("same", "a is no name of the code"),
    "grains": ("differs", "taking Phi_s for roundness"),
    "relaxation": ("differs", "taking tau_rho for tRho"),
    # where one formula ends and the next one begins
    "split_sum": ("same", ""),
    "charged": ("same", ""),
    "loads": ("same", ""),
    "in_cases": ("partly", "on 1 of the 2 ways through the function"),
    "with_a_number": ("same", ""),
    # what stands beside a formula, or behind its letter
    "reduced": ("open", "B_r is not said to be B"),
    "up_to_half": ("partly", "on 1 of the 2 ways through the function"),
    "understood_late": ("same", "G_tp is G"),
    "of_a_root": ("same", ""),
    "between_two": ("same", ""),
    "one_by_one": ("same", "endog_i is endog, mu_i is mu"),
    "of_a_later_value": ("same", "endog_i is endog_2"),
    "at_the_critical_point": ("same", ""),
    "water": ("units", "with relative_humidity/100 for R_H and temp_air + 273.15 for T"),
    "water_with_a_slip": ("differs", ""),
    "with_its_sign": ("same", "on 1 of its 3 ways both sides are 0"),
    # one name for two things
    "attenuated": ("units", "with alpha/(10*log10(exp(1))) for alpha (decibel)"),
    "of_the_logarithm": ("open", "it holds with log(x) for x, which is the same name in the code"),
    "from_half_of_it": ("open", "it holds with D/2 for D, which is the same name in the code"),
}


@pytest.mark.parametrize("name", SAYS)
def test_verdict(sources: Sources, name: str) -> None:
    found = checked(sources, name)
    verdict, note = SAYS[name]
    assert found.verdict == verdict
    assert note in " ".join([found.reason, *(equation.note for equation in found.equations)])
    if verdict != "differs":
        assert all(equation.verdict != "differs" for equation in found.equations)


def test_every_sample_is_named(sources: Sources) -> None:
    prefix = "samples.doubts."
    own = [f.symbol for f in sources.functions if f.symbol.startswith(prefix)]
    with_formula = {name for name in own if of_function(sources.index, name) is not None}
    assert with_formula == {prefix + name for name in SAYS}


def test_the_input_that_shows_it(sources: Sources) -> None:
    """The code and the formula, worked out by hand at the input that the answer names."""
    (own,) = checked(sources, "relaxation").equations
    at = {name: float(value) for name, value in own.at}
    assert own.values is not None
    code, formula = map(float, own.values)
    power = 1 / at["c"]
    assert math.isclose(code, at["tRho"] * (1 - at["m"]) ** power, rel_tol=1e-10)
    assert math.isclose(formula, at["tRho"] / (1 - at["m"]) ** power, rel_tol=1e-10)


def test_both_formulas_of_a_line_are_compared(sources: Sources) -> None:
    for name in ("charged", "loads"):
        assert [own.verdict for own in checked(sources, name).equations] == ["same", "same"]


def said(text: str, known: str = "", *, latex: bool = True) -> list[str]:
    own = readings(text, latex=latex, known=known.split().__contains__)
    return [written(each[0].right) for each in own]


@pytest.mark.parametrize(
    ("text", "right"),
    [
        (r"a = b c \quad d = e f", ["b*c", "e*f"]),
        (r"a = b c \qquad \hspace{1cm} d_{1} = e f", ["b*c", "e*f"]),
        (r"a = b c // d = e f", ["b*c", "e*f"]),
        (r"a = b c \qquad x = 0", ["b*c"]),  # when it holds
        (r"a = b c \qquad (x > 0)", ["b*c"]),
        (r"a = b c \qquad (3)", ["b*c"]),
        (r"a = b \quad + c", ["b + c"]),  # nothing but a blank
        (r"a = b \, \quad", ["b"]),
        (r"a = \frac{b \quad c}{d}", ["b*c/d"]),
    ],
)
def test_a_wide_blank(text: str, right: list[str]) -> None:
    assert said(text) == right


def test_a_wide_blank_leaves_the_text_as_it_was() -> None:
    (own,) = readings(r"a = b c \qquad x = 0", latex=True)
    assert own[0].text == r"a = b c \qquad x = 0"
    ((left, relation, value),) = own[0].case
    assert (written(left), relation, written(value)) == ("x", "=", "0")


@pytest.mark.parametrize(
    ("text", "known", "first", "second"),
    [
        (r"y = \rho(T) g", "rho g", "rho*g", "rho*T*g"),
        (r"y = \rho (T) g", "rho g", "rho*T*g", "rho*g"),
        (r"y = f(r, t) + 1", "", "f + 1", ""),
        (r"y = f(r_{in}, t_0) + 1", "", "f + 1", ""),
    ],
)
def test_a_quantity_at_a_place(text: str, known: str, first: str, second: str) -> None:
    """``rho(T)`` is rho, unless a blank says that it is a product."""
    (own,) = readings(text, latex=True, known=known.split().__contains__)
    assert written(own[0].right) == first
    assert not second or second in [written(each.right) for each in own[1:]]


@pytest.mark.parametrize("text", [r"y = \mathrm{relu}(x)", "y = relu(x) + 1"])
def test_an_unknown_function_is_no_quantity(text: str) -> None:
    with pytest.raises(NotRead, match=r"^relu\(\.\.\.\) is not known$"):
        readings(text, latex="\\" in text)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("and s + e = a + b exactly", ["s + e = a + b exactly"]),
        ("The law P*V = n*R*T holds", ["P*V = n*R*T holds"]),
        ("- x = a + b", ["x = a + b"]),  # an item of a list
        ("the flow - Q = v*A", ["Q = v*A"]),  # a dash
        ("s - e = a", ["s - e = a"]),
        ("of (a + b) + c = d + e", []),  # what stands on the left is not seen as a whole
        ("1 m/s = 3.6 km/h", []),
    ],
)
def test_the_left_side_in_a_sentence(text: str, found: list[str]) -> None:
    assert [own.text for own in written_in(text)] == found


def test_names_with_the_initial_of_a_greek_letter() -> None:
    assert related("tau_rho", "tRho")
    assert related("mu_max", "mMax")
    assert not related("T_r", "Tc")
    assert not related("tau_w", "tw")  # one letter is not enough to know the other by


def test_a_decibel_is_a_unit_only_for_what_goes_on_under_its_name() -> None:
    """2.303*R*T/F is a formula, and ``alpha = alpha/4.343`` a change of units."""
    from fractions import Fraction

    steps = [Step("input", name="x"), Step("number", value=Fraction("0.2302585092994"))]
    steps.append(Step("multiply", (0, 1)))
    assert changed(steps) == {}
    assert changed(steps, {2}) == {0: [(2, "decibel")]}


def test_a_name_that_can_follow_from_the_argument(tmp_path: Path) -> None:
    """``H`` can be anything that depends on ``p`` alone, but nothing makes a turned sign right."""
    source = '''
def one(d, p, q):
    """y = d - 2 * H + q"""
    return d - (p**2 + p) + q


def two(d, p, q):
    """y = d - 2 * H * q"""
    return d + p * q * d
'''
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "own.py").write_text(source, "utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path, roots=("src",))).index
    one, two = (of_function(index, f"own.{name}") for name in ("one", "two"))
    assert one is not None
    assert (one.verdict, one.reason) == ("open", "H is no name of the code")
    assert two is not None
    assert (two.verdict, two.equations[0].note) == ("differs", "taking H for p")
