"""Theories about fields (ADR-0054): what follows, from what, and what is wrong without it.

The table of the examples was written from textbooks. The random equations are of the kind
``u' = F(u, u_x, ...)``. At one moment ``u`` and its changes along ``x`` can have any values there,
so a polynomial in them is 0 only when it is 0 everywhere, and what follows from the equation is
what is left of it after ``u'`` has been put in. That is reckoned here without the theory layer.
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import lcm
from pathlib import Path

import pytest

from ykn.reporting.theory import what_it_needs
from ykn.reporting.theory_page import theory_page
from ykn.theory.currents import currents
from ykn.theory.document import Theory, load, loads
from ykn.theory.formulas import FormulaError
from ykn.theory.jets import find, jets
from ykn.theory.proofs import Ground
from ykn.theory.search import derive, needed
from ykn.theory.study import Study
from ykn.theory.units import mixed, problems, unit

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"
HEAD = 'schema = "ykn-theory/1"\ntitle = "t"\n'

#: What each result of the examples rests on: every smallest set of assumptions that gives it.
RESTS_ON = {
    "satellite": {
        "plane": [{"gravity"}],
        "energy": [{"gravity"}],
        "shape": [{"gravity"}],
        "conic": [set()],
        "about_the_axis": [{"gravity"}],
    },
    "maxwell": {
        "charge": [{"gauss", "ampere"}],
        "energy": [{"faraday", "ampere"}],
        "momentum": [{"gauss", "no_poles", "faraday", "ampere"}],
        "waves": [{"gauss", "faraday", "ampere"}],
    },
    "solitary_wave": {
        "water": [{"motion"}],
        "momentum": [{"motion"}],
        "energy": [{"motion"}],
        "solitary": [set()],
    },
    "ideal_fluid": {
        "energy": [{"mass", "newton", "incompressible"}],
        "helmholtz": [{"newton", "incompressible", "even_density"}],
        "bernoulli": [{"newton", "even_density", "steady"}],
    },
    "quantum_wave": {"somewhere": [{"real_part", "imaginary_part"}]},
}


@pytest.fixture(scope="module")
def studies() -> dict[str, Study]:
    return {name: Study(load(EXAMPLES / f"{name}.theory.toml")) for name in RESTS_ON}


@pytest.mark.parametrize(
    ("theory", "result"), [(t, r) for t, results in RESTS_ON.items() for r in results]
)
def test_what_the_examples_rest_on(studies: dict[str, Study], theory: str, result: str) -> None:
    study = studies[theory]
    assert set(study.theory.results) == set(RESTS_ON[theory])
    found = study.frontier(result)
    assert found.whole.verdict == "derived"
    assert found.complete
    assert [set(way) for way in found.ways] == RESTS_ON[theory][result]


@pytest.mark.parametrize("theory", RESTS_ON)
def test_the_assumptions_of_an_example_can_hold_together(
    studies: dict[str, Study], theory: str
) -> None:
    """No contradiction follows from them; ``fails`` comes with numbers for which all hold."""
    with_numbers = theory != "solitary_wave"  # exp() of a number is no fraction
    verdict = studies[theory].together().whole.verdict
    assert verdict == ("fails" if with_numbers else "not derivable")


@pytest.mark.parametrize("theory", RESTS_ON)
def test_the_units_of_the_examples_agree(studies: dict[str, Study], theory: str) -> None:
    assert problems(studies[theory].theory) == []


@pytest.mark.parametrize(
    ("theory", "choice", "holds"),
    [
        ("satellite", "oblate", {"conic", "about_the_axis"}),
        ("maxwell", "before_maxwell", set()),
        ("maxwell", "no_currents", set()),
        ("solitary_wave", "linear", {"solitary"}),
    ],
)
def test_what_is_left_with_another_choice(
    studies: dict[str, Study], theory: str, choice: str, holds: set[str]
) -> None:
    own = studies[theory].theory
    names = {n for n in own.in_force() if n != own.assumptions[choice].instead_of}
    names |= {choice, *(a.name for a in own.assumptions.values() if a.fixed)}
    verdicts = {n: derive(own, names, r.formula).verdict for n, r in own.results.items()}
    assert {n for n, verdict in verdicts.items() if verdict == "derived"} == holds
    assert set(verdicts.values()) <= {"derived", "fails", "not derivable"}


def test_what_charge_becomes_without_the_term_that_maxwell_added(
    studies: dict[str, Study],
) -> None:
    _, lines = what_it_needs(studies["maxwell"], "charge")
    said = " ".join(" ".join(lines).split())
    assert "before_maxwell" in said
    # the changing field would have to be nothing
    assert "eps*(E.x_x' + E.y_y' + E.z_z')" in said


def test_what_a_flattened_planet_does_to_an_orbit(studies: dict[str, Study]) -> None:
    """The torque that textbooks give for J2: across the axis and the way to the satellite."""
    said, lines = what_it_needs(studies["satellite"], "plane")
    (row,) = said["assumptions"]
    (choice,) = row["instead"]
    assert choice == {
        "assumption": "oblate",
        "verdict": "fails",
        "becomes": None,
        "components": [
            "h.x' = -3*J2*R^2*mu*r.y*r.z/norm(r)^5",
            "h.y' = 3*J2*R^2*mu*r.x*r.z/norm(r)^5",
            "h.z' = 0",
        ],
    }
    assert "        and h.z' = 0" in lines
    page = theory_page(studies["satellite"])
    assert page.count("When the planet is flattened along its axis, it becomes") == 3


def test_an_example_against_a_wrong_result_solves_the_equations(
    studies: dict[str, Study],
) -> None:
    """What is shown is checked against the equations and their changes, and breaks the result."""
    theory = studies["maxwell"].theory.extended(
        results=[
            ("lost", "u' + div(S) = 0", ()),
            ("still", "lap(E) = mu*eps*E''", ()),
            ("turned", "curl(B) = mu*J - mu*eps*E'", ()),
        ]
    )
    names = {*theory.in_force(), "flow", "density"}
    for name in ("lost", "still", "turned"):
        answer = derive(theory, names, theory.results[name].formula)
        assert answer.verdict == "fails", name
        assert answer.model is not None
        ground = Ground(theory, names, theory.results[name].formula.each[0][1])
        assert not answer.model.problems(ground, needed(ground, 2)), name


# --- random equations of motion -----------------------------------------------------------------

#: ``{(2, 0, 1): 3}`` is ``3*u^2*u_xx``: a power for u and for each of its changes along x.
Powers = tuple[int, ...]
Terms = dict[Powers, int]


def text(terms: Terms) -> str:
    names = ["u", *("u_" + "x" * k for k in range(1, 12))]
    said = []
    for powers, number in terms.items():
        factors = [f"{names[k]}^{p}" for k, p in enumerate(powers) if p]
        said.append("*".join([f"({number})", *factors]))
    return " + ".join(said) or "0"


def trimmed(powers: list[int]) -> Powers:
    while powers and not powers[-1]:
        powers.pop()
    return tuple(powers)


def add(one: Terms, two: Terms, times: int = 1) -> Terms:
    out = dict(one)
    for powers, number in two.items():
        out[powers] = out.get(powers, 0) + times * number
    return {powers: number for powers, number in out.items() if number}


def multiply(one: Terms, two: Terms) -> Terms:
    out: Terms = {}
    for a, m in one.items():
        for b, n in two.items():
            longer, shorter = (a, b) if len(a) > len(b) else (b, a)
            powers = [p + (shorter[k] if k < len(shorter) else 0) for k, p in enumerate(longer)]
            out[tuple(powers)] = out.get(tuple(powers), 0) + m * n
    return {powers: number for powers, number in out.items() if number}


def moved(terms: Terms, rates: list[Terms]) -> Terms:
    """How a polynomial changes when ``u`` and its changes have these rates."""
    out: Terms = {}
    for powers, number in terms.items():
        for k, power in enumerate(powers):
            if power:
                less = trimmed([p - (i == k) for i, p in enumerate(powers)])
                out = add(out, multiply({less: number * power}, rates[k]))
    return out


def along(terms: Terms) -> Terms:
    """How it changes along x: ``u`` becomes ``u_x``, and ``u_x`` becomes ``u_xx``."""
    most = max(map(len, terms), default=0)
    return moved(terms, [{(0,) * (k + 1) + (1,): 1} for k in range(most)])


def with_time(terms: Terms, motion: Terms) -> Terms:
    """How it changes with time when ``u' = motion``."""
    rates = [motion]
    for _ in range(max(map(len, terms), default=0)):
        rates.append(along(rates[-1]))
    return moved(terms, rates)


def drawn(rng: random.Random, order: int, count: int) -> Terms:
    out: Terms = {}
    while not out:
        for _ in range(rng.randint(1, count)):
            powers = [0] * (order + 1)
            for _ in range(rng.randint(1, 2)):
                powers[rng.randint(0, order)] += 1
            out = add(out, {trimmed(powers): rng.choice((-3, -2, -1, 1, 2, 3))})
    return out


def test_the_reckoning_of_this_module() -> None:
    """The first law of the equation of Korteweg and de Vries, by hand."""
    motion = {(1, 1): -6, (0, 0, 0, 1): -1}
    assert with_time({(1,): 1}, motion) == motion
    assert along({(2,): 3, (0, 0, 1): 1}) == add({}, motion, -1)
    momentum = with_time({(2,): 1}, motion)
    flow = {(3,): 4, (1, 0, 1): 2, (0, 2): -1}
    assert add(momentum, along(flow)) == {}


@pytest.mark.parametrize("seed", range(40))
def test_random_equations_give_what_they_give(seed: int) -> None:
    rng = random.Random(seed)
    motion, start = drawn(rng, 2, 3), drawn(rng, 1, 2)
    theory = loads(
        HEAD
        + "[quantities]\nu = { field = true }\n[assumptions.motion]\n"
        + f'says = "u\' = {text(motion)}"\nbasis = "law"\n'
    )
    once = with_time(start, motion)
    says = [
        (f"({text(start)})'", once),
        (f"d(({text(start)})', x)", along(once)),
        (f"d({text(start)}, x)' + {text(motion)}", add(along(once), motion)),
    ]
    if len(motion) < 3 and max(map(sum, motion)) == 1:
        says.append((f"({text(start)})''", with_time(once, motion)))
    for left, right in says:
        assert derive(theory, ["motion"], theory.read(f"{left} = {text(right)}")), (left, right)
        wrong = add(right, drawn(rng, 2, 1))
        if wrong != right:
            answer = derive(theory, ["motion"], theory.read(f"{left} = {text(wrong)}"))
            assert answer.verdict == "fails", (left, wrong)


def test_numbers_are_put_in_one_order_after_the_other() -> None:
    """Every number that is drawn solves the equations, whatever order they speak of."""
    theory = load(EXAMPLES / "ideal_fluid.theory.toml")
    names = {*theory.in_force(), "vorticity"}
    assert derive(theory, names, theory.read("w' = 0"))  # the flow is steady
    goal = theory.read("w = 0").each[0][1]
    ground = Ground(theory, names, goal)
    premises = needed(ground, 2)
    assert jets(ground, premises) is not None
    model = find(ground, premises)
    assert model is not None
    assert not model.problems(ground, premises)


# --- what a field does not lose -----------------------------------------------------------------


def moving(motion: Terms) -> Theory:
    return loads(
        HEAD
        + "[quantities]\nu = { field = true }\n[assumptions.motion]\n"
        + f'says = "u\' = {text(motion)}"\nbasis = "law"\n'
    )


def terms_of(theory: Theory, said: str) -> tuple[Terms, int]:
    """A polynomial in ``u``, ``u_x`` ... that the theory layer wrote, times a whole number."""
    value = theory.expression(said)
    numbers = [Fraction(own) for own in value.top.terms.values()]
    times = lcm(*(own.denominator for own in numbers), 1)
    out: Terms = {}
    for (monomial, _), own in zip(value.top.terms.items(), numbers, strict=True):
        powers = [0] * 12
        for name, power in monomial:
            powers[len(theory.reader.parted(name)[1])] += power
        out[trimmed(powers)] = int(own * times)
    return out, times


def varied(density: Terms) -> Terms:
    """The derivative of Euler and Lagrange. It is 0 for a divergence and for nothing else."""
    out: Terms = {}
    for k in range(max(map(len, density), default=0)):
        part: Terms = {}
        for powers, number in density.items():
            if k < len(powers) and powers[k]:
                less = trimmed([p - (i == k) for i, p in enumerate(powers)])
                part = add(part, {less: number * powers[k]})
        for _ in range(k):
            part = along(part)
        out = add(out, part, (-1) ** k)
    return out


def rank(rows: list[Terms]) -> int:
    left, count = [dict(row) for row in rows], 0
    while left:
        row = left.pop()
        if not row:
            continue
        count += 1
        pivot = next(iter(row))
        left = [add({p: n * row[pivot] for p, n in o.items()}, row, -o.get(pivot, 0)) for o in left]
    return count


KDV: Terms = {(1, 1): -6, (0, 0, 0, 1): -1}

#: Equations with what is known of them: how many densities there are up to a degree, that say
#: something of their own. What is made of ``u`` and its first changes is looked at.
KNOWN: list[tuple[str, Terms, list[str], int, list[str]]] = [
    ("Korteweg and de Vries", KDV, ["u", "u_x"], 3, ["u", "u^2", "2*u^3 - u_x^2"]),
    (
        "one more of them",
        KDV,
        ["u", "u_x", "u_xx"],
        4,
        ["u", "u^2", "2*u^3 - u_x^2", "5*u^4 - 10*u*u_x^2 + u_xx^2"],
    ),
    (
        "the modified one",
        {(2, 1): -6, (0, 0, 0, 1): -1},
        ["u", "u_x"],
        4,
        ["u", "u^2", "u^4 - u_x^2"],
    ),
    ("Burgers", {(0, 0, 1): 1, (1, 1): -2}, ["u", "u_x"], 3, ["u"]),
    ("without friction", {(1, 1): -1}, ["u"], 4, ["u", "u^2", "u^3", "u^4"]),
    ("heat", {(0, 0, 1): 1}, ["u", "u_x"], 3, ["u"]),
    ("waves that spread", {(0, 0, 0, 1): -1}, ["u", "u_x"], 3, ["u", "u^2", "u_x^2"]),
    ("something that decays", {(0, 0, 1): 1, (1,): -1}, ["u", "u_x"], 3, []),
]


@pytest.mark.parametrize(
    ("motion", "of", "degree", "known"), [row[1:] for row in KNOWN], ids=[row[0] for row in KNOWN]
)
def test_the_densities_that_are_known(
    motion: Terms, of: list[str], degree: int, known: list[str]
) -> None:
    theory = moving(motion)
    found = currents(theory, theory.in_force(), of, degree)
    assert found.doubts == ()
    densities = []
    for own in found.densities:
        assert own.answer
        density, times = terms_of(theory, own.text)
        flow, other = terms_of(theory, own.flow["x"])
        lost = with_time(density, motion)
        gained = along(flow)
        assert add({p: n * other for p, n in lost.items()}, gained, times) == {}, own.text
        densities.append(density)
    every = [*densities, *(terms_of(theory, own)[0] for own in known)]
    # each says something of its own, and together they are the known ones
    assert rank([varied(own) for own in densities]) == len(densities) == len(known)
    assert rank([varied(own) for own in every]) == len(known)


def test_the_densities_of_a_wave_in_letters() -> None:
    """Energy, momentum and, for a wave without a restoring force, the rate itself."""
    head = HEAD + 'quantities = { u = { field = true }, c = { sign = "positive" }, k = {} }\n'
    wave = '[assumptions.wave]\nbasis = "law"\nsays = '
    theory = loads(f"{head}{wave}\"u'' = c^2*u_xx\"\n")
    found = currents(theory, theory.in_force(), ["u'", "u_x"], 2)
    assert [own.text for own in found.densities] == ["u'", "u'*u_x", "u'^2 + c^2*u_x^2"]
    theory = loads(f"{head}{wave}\"u'' = c^2*u_xx - k^2*u\"\n")
    found = currents(theory, theory.in_force(), ["u", "u'", "u_x"], 2)
    assert [own.text for own in found.densities] == ["u'*u_x", "k^2*u^2 + u'^2 + c^2*u_x^2"]


def test_the_densities_of_maxwell_without_currents(studies: dict[str, Study]) -> None:
    theory = studies["maxwell"].theory
    names = {n for n in theory.in_force() if n != "ampere"} | {"no_currents"}
    found = currents(theory, names, ["E", "B"], 2)
    *fields, energy = found.densities
    # each component of a field is the turning of the other one, which is a divergence
    assert sorted(own.text for own in fields) == ["B.x", "B.y", "B.z", "E.x", "E.y", "E.z"]
    assert energy.text == "B.x^2 + B.y^2 + B.z^2 + eps*mu*E.x^2 + eps*mu*E.y^2 + eps*mu*E.z^2"
    assert energy.flow["z"] == "-2*B.x*E.y + 2*B.y*E.x"  # twice the product of Poynting
    assert energy.answer.used is not None
    assert set(energy.answer.used.assumptions) == {"faraday", "no_currents"}
    # with charges and currents the field gives its energy to them
    left = currents(theory, theory.in_force(), ["E", "B"], 2).densities
    assert sorted(own.text for own in left) == ["B.x", "B.y", "B.z"]


def test_what_is_too_much_is_said() -> None:
    theory = loads(
        HEAD
        + "quantities = { u = { field = true }, v = { field = true } }\n"
        + 'assumptions.one = { basis = "law", says = "u\' = -v_x" }\n'
        + 'assumptions.two = { basis = "law", says = "v\' = u_x + 6*u*u_x - u_xxx" }\n'
    )
    found = currents(theory, theory.in_force(), ["u", "v", "u_x"], 3)
    assert found.densities == ()
    assert found.doubts == ("more than 420 products of one kind were left out",)


# --- units of what changes with the place -------------------------------------------------------

FIELDS = (
    HEAD
    + """
[quantities]
p = { unit = "Pa", field = true }
v = { unit = "m/s", vector = 3, field = true }
rho = { unit = "kg/m^3", field = true, sign = "positive" }
x = { unit = "m", place = true }
c = { unit = "m/s" }
"""
)


@pytest.mark.parametrize(
    ("says", "wrong"),
    [
        ("grad(p) = -rho*(v' + along(v, v))", None),
        ("p_x = -rho*v.x'", None),
        ("p = -rho*v.x'", "compares"),
        ("lap(p) = p''/c^2", None),
        ("lap(p) = p'/c^2", "compares"),
        ("p_xx + x*p_xxx = lap(p)", None),
        ("div(v) = rho'/rho", None),
        ("curl(v) = v", "compares"),
        ("norm(cross(v, curl(v))) = c^2/x", None),
        ("dot(v, v) + p/rho = 0", None),
        ("dot(v, v) + p = 0", "adds"),
        ("v = vec(c, c, x)", "puts together"),
        ("d(v.x, y) = v.x/x", None),
    ],
)
def test_the_units_of_changes_with_the_place(says: str, wrong: str | None) -> None:
    theory: Theory = loads(FIELDS).plus("own", says)
    found = problems(theory)
    if wrong is None:
        assert found == []
    else:
        assert len(found) == 1
        assert wrong in found[0]


def test_the_unit_of_a_place_counts() -> None:
    """With places in kilometres, numbers for the pressure and the speed do not fit together."""
    says = "grad(p) = -rho*v'"
    theory = loads(FIELDS).plus("own", says)
    formulas = {"own": theory.assumptions["own"].formula}
    assert mixed(theory, formulas) == []
    theory = loads(FIELDS.replace('x = { unit = "m",', 'x = { unit = "km",')).plus("own", says)
    (found,) = mixed(theory, formulas)
    assert "differ by a factor of 1000" in found


def test_a_unit_may_be_a_root() -> None:
    assert unit("1/sqrt(m^3)") ** 2 == unit("1/m^3")
    assert unit("sqrt(4*m^2)") == unit("2*m")
    for text, said in (("exp(m)", "a unit is no exp"), ("sqrt(2*m)", "no fraction")):
        with pytest.raises(FormulaError, match=said):
            unit(text)
        (found,) = problems(loads(HEAD + f'quantities = {{ a = {{ unit = "{text}" }} }}'))
        assert found.startswith(f"quantities.a: unit {text}: ")
