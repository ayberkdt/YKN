"""Whether functions compute the formulas in their docstrings (ADR-0055).

The samples say what they should compute. Where the answer is that a function computes something
else, the function is run at the input that the answer names, and the formula is worked out by
hand here.
"""

from __future__ import annotations

import importlib
import math
import re
import sys
from collections.abc import Callable, Iterator
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.customs import Customs
from ykn.reading.docs import Documented, derived, of_function
from ykn.reading.names import Names, related
from ykn.reading.project import Sources
from ykn.reading.prose import examples_in
from ykn.reading.tried import HOLDS
from ykn.reading.units import UNITS, same_unit

SAID = ROOT / "src" / "samples" / "said.py"


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.fixture
def samples() -> Iterator[Any]:
    sys.path.insert(0, str(ROOT / "src"))
    yield importlib.import_module("samples.said")
    sys.path.remove(str(ROOT / "src"))
    for name in [n for n in sys.modules if n.partition(".")[0] == "samples"]:
        del sys.modules[name]


def checked(sources: Sources, name: str) -> Documented:
    found = of_function(sources.index, f"samples.said.{name}")
    assert found is not None
    return found


#: The verdict, and what the answer has to say with it.
SAYS: dict[str, tuple[str, str]] = {
    "period": ("same", ""),
    "mean_motion": ("differs", ""),
    "twice": ("differs", ""),
    "packed": ("same", "epsilon is voidage"),
    "drag": ("same", ""),
    "drag_in_a_brace": ("differs", ""),
    "level": ("same", "read as 20*log10(x)"),
    "energy": ("same", ""),
    "at_rest": ("same", "with v = 0, as by default"),
    "crossing": ("same", "b is threshold, m is mean"),
    "sag": ("units", "with P/1000 for P"),
    "gamma": ("differs", ""),
    "rounded": ("near", ""),
    "friction": ("same", "epsilon/D is eD"),
    "nusselt": ("differs", "taking Re_D for Re"),
    "reduced": ("same", "T_r is T/Tc"),
    "film": ("units", "rho is density, theta is angle*(pi/180)"),
    "vis_viva": ("same", ""),
    "mean": ("same", ""),
    "variance": ("same", ""),
    "mean_of_three": ("differs", "for x of length 3 it computes it"),
    "fitted": ("open", "nothing says that it is about what is returned"),
    "unknown": ("open", "alpha is no name of the code"),
    "by_choice": ("partly", "on 1 of the 2 ways through the function"),
    "swapped": ("same", "with p and x given"),
    "turned": ("same", ""),
    "one_of_these": ("same", ""),
    "place": ("differs", ""),
    "parabolic": ("differs", "taking B for D"),
    "beside_a_plate": ("open", "Nu_0 is no name of the code"),
    "two_passes": ("open", "what A is stands there in a way that is not read"),
    "bevel": ("units", "with angle*(pi/180) for alpha inside of sin, cos and tan"),
    "laminar": ("open", "f_f is not said to be fd"),
    "fitting": ("same", ""),
    "pump": ("units", "with Q*15850.323 for Q (gallon per minute)"),
    "two_volumes": ("open", "v is a function inside of it"),
    "first_of": ("open", "X is no name of the code"),  # it can be 1.5 times thetas_0
    "lifted": ("open", "it says what another quantity is"),
    "boiling": ("open", "T_r is no name of the code"),
    "of_a_ratio": ("open", "nothing says that it is about what is returned"),
    "stagnation": ("same", "T_0 is what is returned, P_0 is Pst"),
    "of_a_dipole": ("differs", ""),
    "drop": ("same", ""),
    "filled": ("same", ""),
    "fraction_of_gas": ("same", ""),
    "passes": ("same", ""),
    "wall": ("same", ""),
    "vapour": ("same", "P_r is what is returned divided by Pc"),
    "twice_the_same_term": ("differs", ""),
    "heat_or_temperature": ("same", "with q given; and so it does with Te given"),
    "boiling_under_pressure": ("units", "with Pc/1000 for P_c and P in the same unit"),
    "two_in_a_block": ("same", ""),
    "nucleate": ("open", "what X_1 is in the code is not what is said about it, or not compared"),
    "cavitation": ("same", "the code computes another one of the equations for sigma"),
    "drag_everywhere": ("differs", ""),
    "two_ratios": ("differs", ""),
    "for_all_three": ("partly", "what m is in the code is not what is said about it, or not"),
    "gauge": ("differs", "with P_0 given"),
    "corrected": ("same", "with Pr_w given, and without"),
    "critical": ("units", "where Tc is left out; and so it does where Pc or Vc is left out"),
    "heat_given_up": ("partly", "it holds at "),
    "limit": ("same", "on 1 of its 2 ways the formula has no value"),
    "expansion": ("partly", "with beta given; with slope given it is not compared"),
    "buoyant": ("open", "T_s is no name of the code"),
    "flow": ("same", "where Q is left out; and so it does where A or V is left out"),
    "flow_and_a_slip": ("differs", "where V is left out"),
    "exchanged": ("same", "where T1 is left out; and so it does where T2 or T3 is left out"),
    "one_of_the_passes": ("partly", "the code computes another one of the equations for P"),
    "enthalpy": ("differs", ""),
    "power_of_a_test": ("open", "n is no name of the code"),
    "gain": ("open", "it says what another quantity is"),
    "of_all": ("open", "alpha_0 can be the first number of alpha, and something else"),
    "costs": ("open", "t is no name of the code"),
    "spread": ("same", "the code computes another one of the equations for s^2"),
    "pitch_and_roll": ("same", ""),
    "nothing_fails": ("same", "lambda is rate, t is time"),
    "between_two": ("same", "mu_1 is first_mu, mu_2 is second_mu, sigma_1 is first_sigma"),
    "slope": ("open", "nothing says that it is about what is returned"),
    "share": ("same", ""),
    "loss": ("same", "z is ratio"),
    "roughness_of_a_pipe": ("same", "taking epsilon for roughness"),
    "doubled": ("open", "x is no name of the code"),
    "net": ("differs", "d is received, p is returned_goods"),
    "posterior_mean": ("same", "mu is prior_mean, r is noise_variance, v0 is prior_variance"),
    "without_a_count": ("same", "X_i is sample"),
    "allocated": ("same", "with basis='allocation'"),
    "allocated_and_a_slip": ("differs", "nor does it hold with basis='allocation'"),
    "total": ("same", "with twice=False"),
    "criterion": ("open", "L is no name of the code"),
    "bed": ("differs", ""),
    "bed_by_its_factor": ("partly", "what fp is in the code is not what is said about it, or not"),
    "peclet": ("differs", "where alpha is left out"),
    "seldom_filled": ("partly", "on 1 of the 2 ways through the function"),
    "per_kelvin": ("same", ""),
    "two_transfers": ("partly", "a part of what it returns is not read"),
    "loaded": ("partly", "what w is in the code is not what is said about it, or not compared"),
    "plate": ("same", ""),
    "plate_with_a_slip": ("differs", ""),
    "speed_of": ("same", "E is energy, m is mass"),
    "speed_with_a_slip": ("differs", ""),
    "halo": ("same", ""),
    "expected": ("same", ""),
    "push": ("same", ""),
    "push_with_a_slip": ("differs", ""),
    "push_that_moves": ("differs", ""),
    "push_in_newtons": ("differs", ""),
    "push_by_a_law": ("differs", ""),
    "push_of_some": ("open", "for which inputs it is meant is not understood"),
    "speed_on_an_orbit": ("same", "GM is mu"),
    "speed_on_an_orbit_with_a_slip": ("differs", "taking GM for mu"),
    "drift_of_the_node": ("same", ""),
    "drift_of_the_node_with_a_slip": ("differs", ""),
    "transfer": ("same", "it says what something inside of the function is"),
    "true_anomaly": ("same", ""),
    "reynolds_number": ("same", "rho is density, mu is viscosity, V is velocity, L is length"),
    "energy_of_an_orbit": ("same", ""),
    "energy_of_an_orbit_with_a_slip": ("differs", ""),
    "third_law": ("differs", ""),
    "temperature_of_a_gas": ("same", ""),
    "kinetic_with_a_slip": ("differs", ""),
    "lost_in_a_resistor": ("same", ""),
    "lost_in_a_resistor_with_a_slip": ("differs", ""),
    "stagnation_ratio": ("same", ""),
    "emptied": ("same", ""),
    "emptied_with_a_slip": ("differs", ""),
    "stiffness": ("same", ""),
    "stiffness_with_a_slip": ("differs", ""),
    "grown": ("open", "y' can be the derivative of y"),
    "next_variance": ("open", ""),
    "area_of_a_superellipse": ("same", ""),
    "valve": ("same", ""),
    "friction_for_two_cases": ("same", ""),
    "schmidt": ("same", "with nu given; and so it does where nu is left out"),
    "decayed": ("same", ""),
    "decayed_with_a_slip": ("differs", ""),
    "thin_film": ("same", ""),
    "thin_film_with_a_slip": ("differs", ""),
    "twice_the_mass": ("differs", ""),
    "stress_at_a_wall": ("same", ""),
    "depth_and_moment": ("open", "in the code that is c_first, and c is something else"),
    "windows": ("open", "[1] of what it returns is not read"),
}


@pytest.mark.parametrize("name", SAYS)
def test_verdict(sources: Sources, name: str) -> None:
    found = checked(sources, name)
    verdict, note = SAYS[name]
    assert found.verdict == verdict
    assert note in " ".join([found.reason, *(equation.note for equation in found.equations)])
    if verdict != "differs":
        assert all(equation.verdict != "differs" for equation in found.equations)


def test_no_formula(sources: Sources) -> None:
    assert of_function(sources.index, "samples.said.nothing_said") is None
    assert of_function(sources.index, "samples.said.nobody") is None


#: What the docstrings say, by hand.
FORMULAS: dict[str, Callable[..., float]] = {
    "mean_motion": lambda a, mu: math.sqrt(mu / a**2),
    "twice": lambda a, mu: math.sqrt(mu * a),
    "drag_in_a_brace": lambda Re: 24 / Re if Re < 1 else 0.4,
    "mean_of_three": lambda **x: sum(x.values()) / len(x),
    "gamma": lambda v: 1 / math.sqrt(1 + v**2 / 299792.458**2),
    "nusselt": lambda Re, Pr: 0.023 * Re**0.8 * Pr**0.4,
    "place": lambda E, a, e: a * math.sqrt(1 - e**2) * math.cos(E),
    "parabolic": lambda D: D + D**3 / 2,
}


@pytest.mark.parametrize("name", FORMULAS)
def test_the_input_that_shows_it(sources: Sources, samples: Any, name: str) -> None:
    """The function gives what the answer says that it gives, and so does the formula."""
    found = checked(sources, name)
    (equation,) = [e for e in found.equations if e.verdict == "differs"]
    assert equation.values is not None
    point = {argument: float(value) for argument, value in equation.at}
    code, formula = map(float, equation.values)
    given: Any = {"x": list(point.values())} if name == "mean_of_three" else point
    returned = getattr(samples, name)(**given)
    returned = returned[1] if name == "place" else returned
    assert math.isclose(returned, code, rel_tol=1e-10)
    assert math.isclose(FORMULAS[name](**point), formula, rel_tol=1e-10)
    assert not math.isclose(code, formula, rel_tol=1e-6)


def test_a_factor_is_named_where_it_is_the_same_everywhere(sources: Sources) -> None:
    (twice,) = checked(sources, "twice").equations
    assert twice.factor == "0.5"
    (motion,) = checked(sources, "mean_motion").equations
    assert motion.factor is None


def test_line_and_way(sources: Sources) -> None:
    """The line is that of the formula in the file, and the way says for which inputs it holds."""
    lines = SAID.read_text("utf-8").splitlines()
    for name in SAYS:
        for equation in checked(sources, name).equations:
            assert "=" in lines[equation.line - 1], (name, equation)
    found = checked(sources, "one_of_these")
    assert [(e.verdict, e.when) for e in found.equations] == [
        ("same", "angle < 60"),
        ("same", "angle < 60"),
        ("same", "angle >= 60"),
    ]


def test_what_explains_a_letter_belongs_to_the_equation_that_has_it(sources: Sources) -> None:
    """Every P has its own A below it, and the function G is that of the first equation."""
    found = checked(sources, "passes")
    lines = {own.line: own for own in found.equations}
    (basic, one, two, first, second, other, third) = (lines[k] for k in sorted(lines))
    assert [own.verdict for own in (basic, one, two, other)] == ["same"] * 4
    assert [own.used_in for own in (first, second, third)] == [two.line, two.line, other.line]
    assert other.when == "count != 1 and count != 2"
    asks = two.asks
    assert asks is not None
    assert asks.formula.count("exp(") == 4


def test_each_formula_is_shown_for_the_call_that_it_is_meant_for(sources: Sources) -> None:
    found = checked(sources, "heat_or_temperature")
    assert (found.verdict, found.reason) == ("same", "with q given; and so it does with Te given")
    assert [own.verdict for own in found.equations] == ["same", "same"]
    assert [own.note for own in found.equations] == ["", "with Te given"]


def test_the_ways_for_which_no_input_is_found_are_named(tmp_path: Path) -> None:
    source = '''import math


def seldom(x):
    """The square, ``y = x^2``."""
    if math.sin(x) == 0.123456789 * x:
        return x + 1
    return x * x
'''
    package = tmp_path / "src" / "alone"
    package.mkdir(parents=True)
    (package / "one.py").write_text(source, "utf-8")
    sources = Sources.of(ProjectConfig(root=tmp_path, roots=("src",)))
    found = of_function(sources.index, "alone.one.seldom")
    assert found is not None
    assert (found.verdict, found.reason) == ("same", "no input was found for 1 of its 2 ways")


def test_what_is_only_stored_is_computed_somewhere_else(tmp_path: Path) -> None:
    source = '''class Prior:
    def __init__(self, value):
        self._value = value

    @property
    def mean(self):
        """Its mean, ``u = 2 log(theta) + 1``."""
        return self._value
'''
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "prior.py").write_text(source, "utf-8")
    sources = Sources.of(ProjectConfig(root=tmp_path, roots=("src",)))
    found = of_function(sources.index, "prior.Prior.mean")
    assert found is not None
    assert found.verdict == "open"
    assert found.reason.startswith("the code gives back what is stored, and works out nothing")


def test_what_was_taken_for_granted_is_said(sources: Sources) -> None:
    (said,) = checked(sources, "per_kelvin").granted
    assert re.fullmatch(r"line \d+: nothing is raised in the try at line \d+", said)
    assert checked(sources, "period").granted == ()


def test_two_values_whose_quotient_is_too_large(tmp_path: Path) -> None:
    source = '''import math


def tower(x):
    """A tower, ``tower(x) = exp(-exp(x))``.

    >>> tower(14.2)
    """
    return math.exp(math.exp(x))
'''
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "high.py").write_text(source, "utf-8")
    found = of_function(
        Sources.of(ProjectConfig(root=tmp_path, roots=("src",))).index, "high.tower"
    )
    assert found is not None
    assert found.verdict == "differs"


def test_what_raises_an_error_is_no_formula(sources: Sources) -> None:
    assert [own.text for own in checked(sources, "share").equations] == ["q = n / (n + m)"]


def test_lists_are_read_for_two_lengths(sources: Sources) -> None:
    """One is not enough: ``sum(x)/3`` is the mean of three numbers."""
    assert checked(sources, "mean").lengths == "x of length 3, and again for x of length 4"
    assert checked(sources, "mean_of_three").lengths == "x of length 4"
    assert checked(sources, "period").lengths == ""


def test_one_right_number_says_nothing_of_the_others(sources: Sources) -> None:
    found = checked(sources, "place")
    assert [e.verdict for e in found.equations] == ["same", "differs"]


def test_a_letter_means_what_it_means_in_other_functions(sources: Sources) -> None:
    """Two functions agree if epsilon is voidage, and then a third one has a turned sign."""
    customs = Customs()
    for name in ("flow_through", "hydraulic_diameter"):
        found = of_function(sources.index, f"samples.customs.{name}")
        assert found is not None
        assert (found.verdict, found.learnt) == ("same", (("epsilon", "voidage"),))
        assert customs.for_names(["epsilon"], ["voidage", "D"]) == {}
        customs.learn(found)
    alone = of_function(sources.index, "samples.customs.surface")
    assert alone is not None
    assert (alone.verdict, alone.reason) == ("open", "epsilon is no name of the code")
    meant = customs.for_names(alone.names, ["voidage", "sphericity", "D"])
    assert meant == {"epsilon": ("voidage", 2)}
    found = of_function(sources.index, "samples.customs.surface", customs=meant)
    assert found is not None
    assert found.verdict == "differs"
    assert found.equations[0].note == (
        "epsilon is voidage, as in 2 other functions; taking Phi_s for sphericity"
    )
    # what the function has itself goes before that, and of two meanings none is taken
    assert customs.for_names(["epsilon"], ["epsilon", "voidage"]) == {}
    customs.seen["epsilon"]["porosity"] = 5
    assert customs.for_names(["epsilon"], ["porosity", "voidage"]) == {}
    assert customs.for_names(["epsilon"], ["porosity"]) == {"epsilon": ("porosity", 5)}


def test_the_examples_of_a_docstring_are_tried_first() -> None:
    said = """Drag.

    >>> drag(200, k=1e-3)
    0.4
    >>> drag(Re=2,
    ...      k=-1.5)
    0.1
    >>> [drag(x, 1) for x in y]
    >>> mean([1, 2.5])
    >>> drag(200, "Stokes")
    """
    assert examples_in(said, "drag", ["Re", "k"]) == [
        {"Re": 200, "k": Fraction("0.001")},
        {"Re": 2, "k": Fraction("-1.5")},
    ]
    assert examples_in(said, "mean", ["x"]) == [{"x[0]": 1, "x[1]": Fraction("2.5")}]


def test_a_turned_sign_in_front_of_a_logarithm(tmp_path: Path) -> None:
    """``1/sqrt(f) = 2*log10(x)`` holds wherever it has a value: for a large x, and never there."""
    package = tmp_path / "src" / "turned"
    package.mkdir(parents=True)
    source = """import math


def smooth(Re):
    r\"\"\"Smooth pipe.

    .. math::
        \\frac{1}{\\sqrt{f}} = SIGN 1.8\\log_{10}\\left(\\frac{6.9}{Re}\\right)

    >>> smooth(Re=1e5)
    0.0178
    \"\"\"
    return (1.8 * math.log10(6.9 / Re)) ** -2
"""
    (package / "right.py").write_text(source.replace("SIGN", "-"), "utf-8")
    (package / "wrong.py").write_text(source.replace("SIGN", ""), "utf-8")
    sources = Sources.of(ProjectConfig(root=tmp_path, roots=("src",)))
    right = of_function(sources.index, "turned.right.smooth")
    assert right is not None
    assert (right.verdict, right.equations[0].note) == (
        "same",
        "where the right side is not negative",
    )
    wrong = of_function(sources.index, "turned.wrong.smooth")
    assert wrong is not None
    assert (wrong.verdict, wrong.equations[0].at) == ("differs", (("Re", "100000"),))
    assert "with the example of the docstring its right side is negative" in (
        wrong.equations[0].note
    )


def test_exact_algebra_is_asked_about_what_has_no_sign_too(tmp_path: Path) -> None:
    """``s = x t`` for ``sqrt(x**2)*t``: at the twelve inputs, and not for a negative ``x``."""
    source = '''import math


def moved(x, t):
    """How far something goes: ``s = x t``."""
    return math.sqrt(x**2) * t


def in_radians(degrees):
    """An angle: ``phi = pi degrees/180``."""
    return degrees * 0.0174532925199433
'''
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "names.py").write_text(source, "utf-8")
    index = Sources.of(ProjectConfig(root=tmp_path, roots=("src",))).index
    found = of_function(index, "names.moved")
    assert found is not None
    (equation,) = found.equations
    assert (equation.verdict, equation.derived) == ("same", None)
    (equation,) = derived(index, found).equations
    assert (equation.derived, equation.note) == (True, "while every input is positive")
    assert equation.asks is not None
    assert equation.asks.command("names.moved") == (
        'ykn read names.moved --where "x > 0" --where "t > 0" --is "s = x*t"'
    )
    # a number with fifteen digits is no other formula, and it is not the same number either
    found = of_function(index, "names.in_radians")
    assert found is not None
    (equation,) = derived(index, found).equations
    assert (equation.verdict, equation.derived) == ("same", False)
    assert equation.note.startswith("they agree to 15 digits: a rounded number in one of the two")


def test_json(sources: Sources) -> None:
    row = checked(sources, "twice").to_dict()
    assert row["verdict"] == "differs"
    (equation,) = row["equations"]
    assert set(equation["at"]) == {"mu", "a"}
    assert float(equation["code_gives"]) * 2 == pytest.approx(float(equation["formula_gives"]))


# --- an error is not overlooked ------------------------------------------------------------------


#: A line with an equation that is no code and no example of a session.
_EQUATION = re.compile(r"^(?!.*\b(?:def|return)\b|\s*>>>)[^\n]*?=(?!=)([^\n]+)$", re.MULTILINE)


def _formulas(text: str) -> list[tuple[int, int]]:
    """Where the docstrings have an equation: from the first sign of the line to its end."""
    return [
        found.span(1)
        for found in re.finditer(
            r"^(?!.*\b(?:def|return|the case of)\b|\s*>>>)[^\n]*?=(?!=)([^\n]+)$", text, re.M
        )
    ]


#: One slip of the pen each: what is looked for, and what stands there instead.
SLIPS = {
    "a number": (r"(?<![\w.])([2-9])(?![\d.])", lambda m: str(int(m[1]) + 1)),
    "a sign": (r"(?<=[\w)}] )([+-])(?= )", lambda m: "-" if m[1] == "+" else "+"),
    "a fraction": (r"\\frac\{([^{}]+)\}\{([^{}]+)\}", lambda m: rf"\frac{{{m[2]}}}{{{m[1]}}}"),
    "a sign in front": (r"(?<=^ )-(?=2)", lambda m: ""),
    "a function": (r"\\(?:sin|ln)", lambda m: r"\cos" if m[0] == r"\sin" else r"\exp"),
}


def _slips(sources: Sources) -> list[tuple[str, str, str]]:
    """Every docstring of a sample that agrees, with one slip in one of its equations.

    Not in one that says how others define the same thing: nobody claims that the code has it.
    """
    text = SAID.read_text("utf-8")
    parts = re.split(r"(?m)^(?=def )", text)
    out = []
    for number, part in enumerate(parts[1:], start=1):
        name = part[4 : part.index("(")]
        if SAYS.get(name, ("", ""))[0] not in HOLDS:
            continue
        end = part.index('"""', part.index('"""') + 3)
        above = "".join(parts[:number]).count("\n") + 1
        aside = {
            equation.line - above
            for equation in checked(sources, name).equations
            if equation.verdict == "aside" and equation.used_in is None
        }
        for kind, (pattern, other) in SLIPS.items():
            for start, stop in _formulas(part[:end]):
                if part.count("\n", 0, start) in aside:
                    continue
                for found in re.finditer(pattern, part[start:stop]):
                    a, b = start + found.start(), start + found.end()
                    out.append((name, kind, parts[0] + part[:a] + other(found) + part[b:]))
    return out


def test_no_slip_goes_unnoticed(sources: Sources, tmp_path: Path) -> None:
    """A formula with one slip in it is never called what the code computes."""
    slips = _slips(sources)
    assert len(slips) > 40
    package = tmp_path / "src" / "slips"
    package.mkdir(parents=True)
    for k, (_, _, text) in enumerate(slips):
        (package / f"s{k}.py").write_text(text, "utf-8")
    sources = Sources.of(ProjectConfig(root=tmp_path, roots=("src",)))
    verdicts = {}
    for k, (name, kind, text) in enumerate(slips):
        found = of_function(sources.index, f"slips.s{k}.{name}")
        verdicts[k, name, kind] = "none" if found is None else found.verdict
        same = found is not None and found.verdict in ("same", "units")
        assert not same, text[text.index("def ") :]
    noticed = sum(verdict == "differs" for verdict in verdicts.values())
    assert noticed > len(slips) / 2, verdicts


# --- units ---------------------------------------------------------------------------------------


#: What SciPy calls a unit, where that is another name.
_IN_SCIPY = {
    "Julian year": "Julian_year",
    "nautical mile": "nautical_mile",
    "astronomical unit": "au",
    "barrel": "bbl",
    "pound": "lb",
    "ounce": "oz",
    "short ton": "short_ton",
    "long ton": "long_ton",
    "pound-force": "lbf",
    "calorie (IT)": "calorie_IT",
    "horsepower": "hp",
    "electronvolt": "eV",
    "mile per hour": "mph",
    "degree Rankine": "degree_Fahrenheit",
    "degree Fahrenheit": "degree_Fahrenheit",
    "Btu": "Btu",
}


def test_units_are_those_of_scipy() -> None:
    """The table is made of definitions, and SciPy has the same numbers."""
    constants = pytest.importorskip("scipy.constants")
    names = sorted(_IN_SCIPY, key=len, reverse=True)
    unit = re.compile("|".join([*map(re.escape, names), r"[a-z]+"]) + r"(?:\^\d)?")

    def value(text: str) -> float:
        out = 1.0
        for found in re.finditer(f"({unit.pattern})", text):
            name, _, power = found[0].partition("^")
            out *= getattr(constants, _IN_SCIPY.get(name, name)) ** int(power or 1)
        return out

    for name, size in UNITS.items():
        above, _, below = name.partition(" per ")
        assert float(size) == pytest.approx(value(above) / value(below), rel=1e-14), name


@pytest.mark.parametrize(
    ("number", "unit"),
    [
        ("1000", "10^3"),
        ("0.001", "10^-3"),
        ("0.0174532925199433", "degree"),
        ("57.2957795130823", "degree"),
        ("6894.76", "psi"),
        ("6.89476", "psi"),
        ("3.6", "hour"),
        ("0.3048", "foot"),
        ("1.8", "degree Rankine"),
        ("15850.323", "gallon per minute"),
        ("16.0185", "pound per foot^3"),
        ("1.35582", "foot pound-force"),
        # these are numbers of a formula, and no units
        ("2", ""),
        ("0.5", ""),
        ("3", ""),
        ("12", ""),
        ("36", ""),
        ("1.156", ""),
        ("9.80665", ""),
        ("8.314", ""),
        ("0", ""),
        ("-1000", ""),
    ],
)
def test_a_number_that_is_a_unit(number: str, unit: str) -> None:
    assert same_unit(Decimal(number)) == unit


# --- names ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "own"),
    [
        ("Re", "Re"),
        ("D_i", "Di"),
        ("d_p", "dp"),
        ("epsilon", "eps"),
        ("lambda", "lmbda"),
        ("Delta_P", "dP"),
        ("Delta_P", "delta_p"),
    ],
)
def test_a_name_that_code_writes_in_another_way(name: str, own: str) -> None:
    assert Names({own: 0, "other": 1}).find(name) == [own]


@pytest.mark.parametrize(
    ("name", "own"),
    [("a", "b"), ("T", "Tc"), ("T", "t"), ("x", "xs"), ("Delta_P", "dp"), ("rho", "density")],
)
def test_a_name_of_something_else(name: str, own: str) -> None:
    assert Names({own: 0}).find(name) == []


def test_a_name_that_only_says_more() -> None:
    """``Re_D`` is no name of the code, and the first that is tried is ``Re``."""
    assert related("Re_D", "Re")
    assert related("T", "Tc")
    assert not related("rho", "density")
    assert not related("D_1", "F")
