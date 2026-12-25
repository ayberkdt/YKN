"""What else follows and what is missing (ADR-0047), against laws that are known."""

from __future__ import annotations

import random
from collections.abc import Collection
from pathlib import Path

import pytest

from ykn._core.errors import SchemaError
from ykn.reporting.theory import Study, constant_quantities, find_laws, find_missing
from ykn.theory import conserved as conserved_module
from ykn.theory.conserved import blocks, conserved
from ykn.theory.document import Theory, load, loads
from ykn.theory.factors import factored, root, split
from ykn.theory.laws import equation, laws, missing
from ykn.theory.polynomials import ONE, Polynomial, name
from ykn.theory.samples import Samples
from ykn.theory.search import derive

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"


def example(name_: str) -> Theory:
    return load(EXAMPLES / f"{name_}.theory.toml")


def same(theory: Theory, one: str, two: str) -> bool:
    """Whether two equations are one, up to a number."""
    left, right = (theory.read(text).zero.primitive()[1] for text in (one, two))
    return left in (right, -right)


# --- laws -------------------------------------------------------------------------------------


def test_the_laws_of_two_bodies_are_found_without_being_told() -> None:
    """Kepler's third law, and the mass function of a binary, which the file does not state."""
    theory = example("two_bodies")
    found = list(laws(theory, theory.in_force(), ["G", "m1", "m2", "d1", "a", "w"]))
    assert all(law.answer for law in found)
    for wanted in (
        "w^2*a^3 = G*(m1 + m2)",
        "d1^3*w^2*(m1 + m2)^2 = G*m2^3",
        "d1*(m1 + m2) = a*m2",
        "a^2*d1*w^2 = G*m2",
    ):
        assert any(same(theory, wanted, law.text) for law in found), wanted
    for law in found:
        assert derive(theory, theory.in_force(), theory.read(law.text)), law.text
    groups = [set(law.quantities) for law in found]
    assert not any(a < b for a in groups for b in groups)


def test_a_law_names_only_the_assumptions_that_it_needs() -> None:
    """``a^2*d2*w^2 = G*m1`` follows from what moves the second body; the first can do anything."""
    theory = example("two_bodies")
    fixed = {a.name for a in theory.assumptions.values() if a.fixed}
    uses = {}
    for law in laws(theory, theory.in_force(), ["G", "m1", "m2", "d1", "a", "w"]):
        assert law.answer is not None
        assert law.answer.used is not None
        goal, used = theory.read(law.text), set(law.answer.used.assumptions)
        uses[law.quantities] = used - fixed
        assert derive(theory, used, goal)
        for own in used - fixed:
            assert not derive(theory, (used | fixed) - {own}, goal), (law.text, own)
    assert uses["G", "a", "d1", "m1", "w"] == {"gravity", "reaction", "circle_2"}
    assert uses["G", "a", "d1", "m2", "w"] == {"gravity", "circle_1"}


def test_between_quantities_that_are_free_there_is_no_law() -> None:
    theory = example("two_bodies")
    assert list(laws(theory, theory.in_force(), ["G", "m1", "m2"])) == []
    assert list(laws(theory, ["gravity"], ["w", "a", "G", "m1", "m2"])) == []


def test_the_laws_are_those_of_linear_algebra() -> None:
    """Four sums of three free quantities: every group of four is tied, or a smaller one is."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
p = {}
q = {}
r = {}
a = {}
b = {}
c = {}
d = {}
[assumptions.one]
says = "a = p + q"
basis = "law"
[assumptions.two]
says = "b = q + r"
basis = "law"
[assumptions.three]
says = "c = p - r"
basis = "law"
[assumptions.four]
says = "d = 2*p"
basis = "law"
"""
    )
    found = {law.quantities: law.text for law in laws(theory, theory.in_force(), "abcd")}
    assert set(found) == {("a", "b", "c")}  # a - b = c; d is free of the others
    assert same(theory, found[("a", "b", "c")], "a = b + c")


def test_laws_of_quantities_that_a_constant_ties() -> None:
    """The energy is said to be constant, and what follows from that is about rates of change."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
g = { sign = "positive" }
E = {}
c = {}
h = { varies = true }
v = { varies = true }
x = { varies = true }
[assumptions.speed]
says = "v = h'"
basis = "definition"
[assumptions.moves]
says = "v != 0"
basis = "condition"
[assumptions.energy]
says = "v^2/2 + g*h = E"
basis = "law"
[assumptions.held]
says = "x = c"
basis = "condition"
"""
    )
    found = {law.quantities: law.text for law in laws(theory, theory.in_force(), ["v'", "g"])}
    assert set(found) == {("g", "v'")}
    assert same(theory, found[("g", "v'")], "v' = -g")
    assert [law.text for law in laws(theory, theory.in_force(), ["x'", "c"])] == ["x' = 0"]


def test_a_group_whose_law_is_not_given_is_said_to_be_tied() -> None:
    text = """
schema = "ykn-theory/1"
title = "t"
[quantities]
x = {}
y = {}
z = {}
w = {}
[assumptions.one]
says = "LAW"
basis = "law"
"""
    study = Study(loads(text.replace("LAW", "w = (x + y + z)^4")))
    payload, lines = find_laws(study, ["x", "y", "z", "w"])
    assert payload["laws"] == []
    assert payload["open"][0]["quantities"] == ["w", "x", "y", "z"]
    assert payload["open"][0]["why"] == "the law has 16 terms"
    assert any("w, x, y, z are tied too, but the law has 16 terms" in line for line in lines)
    study = Study(loads(text.replace("LAW", "y = (x + z + 1)^5 + x*z")))
    payload, _ = find_laws(study, ["x", "y", "z"])
    assert payload["laws"] == []
    assert payload["open"][0]["why"] == "no equation of a small degree was found"


def test_laws_are_exact_where_a_power_is_dropped() -> None:
    study = Study(example("near_circle"))
    payload, lines = find_laws(study, ["n", "k", "mu", "a", "R", "J2"])
    assert any("the laws are exact: flat, near is not used" in line for line in lines)
    assert payload["laws"]
    assert all("flat" not in row["uses"] for row in payload["laws"])


def test_the_report_of_laws_tells_what_is_stated_and_what_has_no_unit() -> None:
    study = Study(example("two_bodies"))
    payload, lines = find_laws(study, [])
    stated = {row["stated_as"] for row in payload["laws"]}
    assert stated == {None, "kepler"}
    assert payload["literature"] == "not searched"
    assert payload["products_without_unit"]
    assert any("whether it is known in the literature is open" in line for line in lines)
    new = next(row["says"] for row in payload["laws"] if row["stated_as"] is None)
    assert lines[-1].startswith("Next: ykn theory needs ")
    assert lines[-1].endswith(f' "{new}"')
    more, _ = find_laws(study, [], most=1)
    assert more["more"]
    assert len(more["laws"]) == 1
    changed, _ = find_laws(study, ["w", "a", "G", "m1", "m2", "J2", "R"], with_=["oblate"])
    assert any("J2" in row["quantities"] for row in changed["laws"])


# --- what is missing ----------------------------------------------------------------------------


def test_an_assumption_that_was_left_out_is_found_again() -> None:
    theory = example("two_bodies")
    names = [n for n in theory.in_force() if n != "reaction"]
    gaps = missing(theory, names, theory.results["kepler"].formula)
    assert gaps[0].kind == "known"
    assert gaps[0].says == "reaction"
    for gap in gaps:
        if gap.kind == "equation":
            wider = theory.plus("new", gap.says)
            assert derive(wider, [*names, "new"], theory.results["kepler"].formula), gap.says
            assert derive(wider, [*names, "new"], None).verdict == "fails"  # it can hold


@pytest.mark.parametrize("lost", ["gravity", "reaction", "circle_1", "circle_2"])
def test_an_equation_that_nobody_wrote_down_is_found(lost: str) -> None:
    """The file without one of its laws: the law itself is offered, or one as good."""
    text = (EXAMPLES / "two_bodies.theory.toml").read_text(encoding="utf-8")
    parts = text.split("\n[")
    kept = [p for p in parts if not p.startswith((f"assumptions.{lost}]", "assumptions.oblate]"))]
    theory, whole = loads("\n[".join(kept)), loads(text)
    gaps = missing(theory, theory.in_force(), theory.results["kepler"].formula, 40)
    says = whole.assumptions[lost].formula.text
    offers = [g.says for g in gaps if g.kind == "equation"]
    assert any(same(whole, says, own) for own in offers) or any(
        derive(whole.plus("new", own), [*theory.in_force(), "new"], whole.read(says))
        for own in offers
    )


def test_what_must_not_be_0_can_be_all_that_is_missing() -> None:
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = {}
b = {}
c = {}
[assumptions.one]
says = "c*a = c*b"
basis = "law"
"""
    )
    gaps = missing(theory, ["one"], theory.read("a = b"))
    assert any(g.kind == "nonzero" and g.says == "c != 0" for g in gaps)


def test_what_says_which_root_it_is_can_be_missing() -> None:
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = { sign = "positive" }
b = {}
x = {}
[assumptions.one]
says = "x^2 + 2*b*x = a"
basis = "law"
"""
    )
    goal = theory.read("x = -b + sqrt(b^2 + a)")
    [gap] = [g for g in missing(theory, ["one"], goal) if g.kind == "nonzero"]
    assert gap.says == "b + sqrt(b^2 + a) + x != 0"
    wider = theory.plus("root", gap.says, "condition")
    assert derive(wider, ["one", "root"], goal)
    assert derive(theory, ["one"], goal).verdict == "fails"  # x can be the other root


def _theory(quantities: str, says: str, sign: str = "any") -> Theory:
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
    text += "".join(f'{n} = {{ sign = "{sign}" }}\n' for n in quantities.split())
    return loads(text + f'[assumptions.one]\nsays = "{says}"\nbasis = "law"\n')


def test_what_cannot_hold_is_not_offered() -> None:
    """``a^2 = b^2`` also follows from ``a = -b``, which no two positive numbers satisfy."""
    theory = _theory("a b c", "c = 2*a", "positive")
    gaps = missing(theory, ["one"], theory.read("a^2 = b^2"))
    assert [g.says for g in gaps] == ["a = b", "2*b = c"]
    # without the signs there are two cases, and each of them closes the gap
    free = _theory("a b c", "c = 2*a")
    says = {g.says for g in missing(free, ["one"], free.read("a^2 = b^2"))}
    assert {"a = b", "a + b = 0"} <= says


def test_a_longer_equation_is_offered_when_there_is_no_shorter_one() -> None:
    theory = _theory("a b c d e x y", "y = 2*x")
    [gap] = missing(theory, ["one"], theory.read("y = 2*(a*b + c*d + e)"))
    assert gap.says == "a*b + c*d + e = x"
    assert gap.quantities == ("a", "b", "c", "d", "e", "x")


def test_no_more_is_offered_than_was_asked_for() -> None:
    theory = example("two_bodies")
    names = [n for n in theory.in_force() if n != "gravity"]
    goal = theory.results["kepler"].formula
    many = missing(theory, names, goal)
    few = missing(theory, names, goal, most=3)
    count = sum(g.kind == "equation" for g in many)
    assert count > 3
    assert [g for g in few if g.kind == "equation"] == [g for g in many if g.kind == "equation"][:3]


def test_another_choice_takes_the_place_of_the_first_one() -> None:
    """A theory with both choices contradicts itself, and then every assumption closes the gap."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
F = {}
g = {}
g0 = { sign = "positive" }
m = { sign = "positive" }
a = {}
[assumptions.push]
says = "F = m*a + m*g"
basis = "law"
[assumptions.free]
says = "g = 0"
basis = "idealization"
[assumptions.heavy]
says = "g = g0"
basis = "law"
instead_of = "free"
[results.newton]
says = "F = m*a"
[results.more]
says = "F = m*(a + g0)"
[results.fixed]
says = "g0 > 0"
"""
    )
    payload, _ = find_missing(Study(theory), "newton", ["push"])
    assert [gap["says"] for gap in payload["gaps"] if gap["kind"] == "known"] == ["push"]
    payload, _ = find_missing(Study(theory), "more")
    assert [gap["says"] for gap in payload["gaps"] if gap["kind"] == "known"] == ["heavy"]


def test_what_always_holds_is_not_left_out() -> None:
    study = Study(example("near_circle"))
    with pytest.raises(SchemaError, match="turn always holds: its basis is definition"):
        find_missing(study, "advance", ["turn"])


def test_the_report_of_what_is_missing() -> None:
    study = Study(example("two_bodies"))
    payload, lines = find_missing(study, "kepler", ["reaction"])
    assert payload["verdict"] == "fails"
    assert payload["gaps"][0] == {"kind": "known", "says": "reaction"}
    assert "each closes the gap" in lines[-1]
    payload, lines = find_missing(study, "kepler")
    assert payload["gaps"] == []
    assert "nothing is missing" in lines[1]
    payload, lines = find_missing(study, study.ask("w^2*a^3 = G*m1"))
    assert payload["gaps"] == []
    assert "it contradicts the assumptions" in lines[2]


# --- what stays constant ------------------------------------------------------------------------

ORBIT = """
schema = "ykn-theory/1"
title = "One body around another, in a plane"
[quantities]
x = { varies = true }
y = { varies = true }
u = { varies = true }
v = { varies = true }
r = { varies = true, sign = "nonnegative" }
mu = { sign = "positive" }
[assumptions.radius]
says = "r = sqrt(x^2 + y^2)"
basis = "definition"
[assumptions.speed_x]
says = "x' = u"
basis = "condition"
[assumptions.speed_y]
says = "y' = v"
basis = "condition"
[assumptions.pull_x]
says = "u' = -mu*x/r^3"
basis = "law"
[assumptions.pull_y]
says = "v' = -mu*y/r^3"
basis = "law"
"""


def test_energy_momentum_and_the_vector_of_laplace_are_found() -> None:
    theory = loads(ORBIT)
    found = conserved(theory, theory.in_force(), ["x", "y", "u", "v", "1/r", "mu"], 3)
    assert found.complete
    texts = [own.text for own in found.quantities]
    for wanted in (
        "x*v - y*u",
        "u^2 + v^2 - 2*mu/r",
        "x*v^2 - y*u*v - mu*x/r",
        "y*u^2 - x*u*v - mu*y/r",
    ):
        assert any(same(theory, f"{wanted} = 0", f"{own} = 0") for own in texts), wanted
    assert len(texts) == 4
    for own in found.quantities:
        assert derive(theory, theory.in_force(), theory.read(f"({own.text})' = 0"))
    # another force: only the angular momentum is left
    other = loads(ORBIT.replace("x/r^3", "x/r^5").replace("y/r^3", "y/r^5"))
    left = conserved(other, other.in_force(), ["x", "y", "u", "v"], 3)
    assert [own.text for own in left.quantities] == ["x*v - y*u"]
    assert left.complete


def test_a_logarithm_does_not_scale_as_its_rate_does() -> None:
    """``v + ve*log(m)`` of a rocket. It was once said that nothing of this form stays constant.

    Products that scale in different ways were looked at apart. The rate of ``log(m)`` is
    ``m'/m``, which stays the same when all masses are doubled.
    """
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
m = { varies = true, sign = "positive" }
v = { varies = true }
x = { varies = true }
ve = { sign = "positive" }
k = { sign = "positive" }
[assumptions.thrust]
says = "m*v' = -ve*m'"
basis = "law"
[assumptions.slows]
says = "x' = -k*x"
basis = "law"
"""
    )
    found = conserved(theory, theory.in_force(), ["v", "log(m)", "ve"])
    assert [q.text for q in found.quantities] == ["log(m)*ve + v"]
    assert found.complete
    both = conserved(theory, ["slows"], ["exp(k*x)", "x", "k"], 3)
    assert both.quantities == ()
    ratio = conserved(theory, ["thrust"], ["log(m) + v/ve", "v/ve", "log(m)"], 1)
    assert [q.text for q in ratio.quantities] == ["(log(m) + v/ve)"]
    assert not derive(theory, ["slows"], theory.read("(exp(k*x))' = 0"))


def test_the_blocks_that_are_tried_when_nothing_is_said() -> None:
    theory = loads(ORBIT)
    assert blocks(theory, theory.in_force()) == ("x", "y", "u", "v", "1/r", "mu")
    assert blocks(example("jacobi"), example("jacobi").in_force())[:6] == (
        "x",
        "x'",
        "y",
        "y'",
        "z",
        "z'",
    )


def _moving(rng: random.Random) -> tuple[Theory, tuple[str, ...]]:
    """Three quantities whose rates of change are products of the others, as Euler's are."""
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
    text += "".join(f'{n} = {{ sign = "positive", varies = true }}\n' for n in "xyz")
    text += "".join(f'{n} = {{ sign = "positive" }}\n' for n in "ab")
    for n in "xyz":
        factors = [str(rng.choice([-2, -1, 1, 1, 2])), *rng.choices("xyzab", k=rng.randint(0, 2))]
        text += f'[assumptions.rate_{n}]\nsays = "{n}\' = {"*".join(factors)}"\nbasis = "law"\n'
    of = ("x", "y", "z", rng.choice(["a", "1/x", "log(x)", "log(y/a)"]))
    return loads(text), of


@pytest.mark.parametrize("seed", range(40))
def test_products_that_scale_differently_can_be_looked_at_alone(
    seed: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The search sorts the products by how they scale. Without that it takes longer, no more."""
    theory, of = _moving(random.Random(seed))
    sorted_ = conserved(theory, theory.in_force(), of, 3)
    monkeypatch.setattr(conserved_module, "_weights", lambda samples, values, rates: [])
    all_ = conserved(theory, theory.in_force(), of, 3)
    assert sorted_.complete
    assert all_.complete
    assert len(sorted_.quantities) == len(all_.quantities), [q.text for q in all_.quantities]


def test_nothing_is_left_out_without_a_word(monkeypatch: pytest.MonkeyPatch) -> None:
    theory = loads(ORBIT)
    monkeypatch.setattr(conserved_module, "MAX_PRODUCTS", 20)
    found = conserved(theory, theory.in_force(), ["x", "y", "u", "v"], 3)
    assert not found.complete
    assert found.doubts == ("only the first 20 products were looked at",)
    monkeypatch.undo()

    def never(_: object, __: Collection[str], ___: object) -> object:
        from ykn.theory.search import Answer

        return Answer("unknown")

    monkeypatch.setattr(conserved_module, "prove", never)
    found = conserved(theory, theory.in_force(), ["x", "y", "u", "v"], 2)
    assert found.quantities == ()
    assert found.doubts == ("no derivation was found for x*v - y*u",)
    payload, lines = constant_quantities(Study(theory), ["x", "y", "u", "v"], 2)
    assert payload["complete"] is False
    assert "there may be some: no derivation was found" in lines[-1]


def test_functions_that_were_not_tried_are_named() -> None:
    """The rocket keeps ``v + ve*log(m/m0)``. The list that is tried by itself has no functions,
    and once the answer was only that nothing of this form stays constant."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
m = { varies = true, sign = "positive" }
v = { varies = true }
r = { varies = true, sign = "positive" }
m0 = { sign = "positive" }
ve = { sign = "positive" }
t = { time = true }
[assumptions.thrust]
says = "m*v' = -ve*m'"
basis = "law"
[assumptions.root]
says = "r = sqrt(v^2 + 1)"
basis = "definition"
[results.rocket]
says = "(v + ve*log(m/m0))' = 0"
[results.other]
says = "ve*sin(t)/m0 + sqrt(ve)*exp(-2*t) - exp(-2*t)*sqrt(ve) = ve*sin(t)/m0"
"""
    )
    payload, lines = constant_quantities(Study(theory))
    assert payload["constant"] == []
    assert payload["complete"] is True
    # what is defined has a name of its own, and a function of constants is a constant
    assert payload["not_tried"] == ["log(m/m0)", "sin(t)", "exp(-2*t)"]
    assert lines[1:] == [
        "  nothing of this form stays constant",
        "  functions are tried only when --of names them: log(m/m0), sin(t), exp(-2*t)",
    ]
    payload, lines = constant_quantities(Study(theory), ["log(m/m0)", "v", "ve"])
    assert [row["says"] for row in payload["constant"]] == ["log(m/m0)*ve + v"]
    assert payload["not_tried"] == []
    assert not any("--of" in line for line in lines)


def test_a_quantity_that_always_changes() -> None:
    theory = loads(
        ORBIT.replace('says = "x\' = u"', 'says = "x\' = 1 + x^2"').replace(
            '[assumptions.pull_x]\nsays = "u\' = -mu*x/r^3"\nbasis = "law"\n', ""
        )
    )
    found = conserved(theory, ["speed_x"], ["x"], 4)
    assert found.quantities == ()
    assert found.complete


# --- the parts ----------------------------------------------------------------------------------


def test_factors() -> None:
    a, b, c = map(name, "abc")
    for product, factors in (
        ((a - b) * (a + b), {a - b, a + b}),
        ((a + b) ** 2 * c, {a + b, c}),
        ((a * b - c) * (a + c), {a * b - c, a + c}),
        (a**2 + b**2, {a**2 + b**2}),
        ((a - b) ** 3, {a - b}),
        (a * b, {a, b}),
    ):
        found = split(product)
        assert {f if f in factors else -f for f in found} == factors
        for own in found:
            assert product.divided(own) is not None
    assert factored((a**2 - b**2) * 3) in ("3*(a - b)*(a + b)", "3*(a + b)*(a - b)")
    assert factored(a + b) == "a + b"
    assert root((a - b * 2) ** 2) in (a - b * 2, b * 2 - a)
    assert root(a**2 + ONE) is None
    assert root((a + b) ** 3, 3) == a + b


def test_an_equation_is_written_without_minus_signs() -> None:
    a, b, c = map(name, "abc")
    assert equation(a * b - c * 2) == "a*b = 2*c"
    assert equation(-(a**2) + b * c * 4) == "a^2 = 4*b*c"
    assert equation(a * b + a * c - b) == "a*(b + c) = b"
    assert equation(Polynomial({((("a"), 1),): 3})) == "a = 0"


def test_groups_that_are_tied() -> None:
    a, b, c, d = map(name, "abcd")
    samples = Samples([a - b * c, d - a**2], "abcd")
    assert samples.tied("abcd", 4) == [("a", "d"), ("a", "b", "c"), ("b", "c", "d")]
    assert samples.relation(("a", "d")) in (a**2 - d, d - a**2)
    relation = samples.relation(("b", "c", "d"))
    assert relation is not None
    assert relation.primitive()[1] in (b**2 * c**2 - d, d - b**2 * c**2)
    assert samples.relation(("a", "d"), 1) is None
