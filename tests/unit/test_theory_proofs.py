"""The check of a derivation (ADR-0045): it accepts what holds and nothing that was tampered with.

The check is what a result rests on, so it is attacked here. Every derivation that the examples
have is changed in many ways, and none of the changed ones may pass.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from itertools import product as every
from math import prod
from pathlib import Path

import pytest

from ykn._core.errors import SchemaError
from ykn.theory.document import Theory, load, loads
from ykn.theory.polynomials import ONE, ZERO, Polynomial, name
from ykn.theory.proofs import OPPOSITE, Ground, Proof, check, shown_sign
from ykn.theory.search import derive
from ykn.theory.study import Study

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"


def _theory(quantities: str, assumptions: dict[str, str], results: dict[str, str]) -> Theory:
    """A theory in few words: ``small`` in front of an assumption drops a power."""
    text = f'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n{quantities}\n'
    for own, says in assumptions.items():
        basis = "truncation" if own.startswith("small") else "law"
        text += f'[assumptions.{own}]\nsays = "{says}"\nbasis = "{basis}"\n'
    for own, says in results.items():
        text += f'[results.{own}]\nsays = "{says}"\n'
    return loads(text)


def _derivations() -> list[tuple[str, Ground, Proof]]:
    out = []
    for path in sorted(EXAMPLES.glob("*.theory.toml")):
        theory = load(path)
        for result in theory.results.values():
            dropping = theory.dropping(theory.in_force())
            goal = result.formula
            if result.because is not None:  # the two sides differ by that, and this is derived
                left, right = goal.text.split(goal.relation)
                goal = theory.read(f"{left} - ({right}) = {result.because}")
            for end, own in goal.each:  # one about vectors has a derivation for each component
                title = f"{path.stem}:{result.name}{end}"
                answer = derive(theory, theory.in_force(), own)
                if answer.proof is None:  # it is derived by way of a result before it
                    study = Study(theory)
                    ((_, ground, answer),) = study.derivations(
                        result.name, study.frontier(result.name).ways[0]
                    )
                    assert answer.proof is not None, title
                    assert study.through[result.name], title
                    out.append((title, ground, answer.proof))
                    continue
                names = theory.in_force()
                if answer.used is not None and not dropping & set(answer.used.assumptions):
                    names = tuple(n for n in names if n not in dropping)
                out.append((title, Ground(theory, names, own), answer.proof))
    return out


DERIVATIONS = _derivations()


@pytest.mark.parametrize(("title", "ground", "proof"), DERIVATIONS, ids=[d[0] for d in DERIVATIONS])
def test_every_derivation_holds_and_no_changed_one_does(
    title: str, ground: Ground, proof: Proof
) -> None:
    used, problems = check(ground, proof)
    assert problems == []
    assert set(used.assumptions) <= set(ground.names)
    rng = random.Random(title)
    keys = [key for key, _ in proof.multipliers]
    for i, (key, multiplier) in enumerate(proof.multipliers):

        def with_(new: tuple[str, Polynomial] | None, at: int = i) -> Proof:
            kept = list(proof.multipliers)
            kept[at : at + 1] = [new] if new else []
            return replace(proof, multipliers=tuple(kept))

        for changed in (
            None,  # without this assumption
            (key, multiplier + ONE),
            (key, multiplier * 2),
            (key, -multiplier),
            (key, multiplier * name(rng.choice(sorted(ground.theory.quantities)))),
            ("nowhere", multiplier),
            (key + "'", multiplier),
        ):
            assert check(ground, with_(changed))[1], (key, changed)
        others = [k for k in ground.premises if k not in keys and k != OPPOSITE]
        for other in others:
            assert check(ground, with_((other, multiplier)))[1], other
    assert check(ground, replace(proof, multipliers=()))[1]
    assert check(ground, replace(proof, power=proof.power + 1))[1]
    assert check(ground, replace(proof, power=0))[1]
    extra = name(rng.choice(sorted(ground.theory.quantities)))
    assert check(ground, replace(proof, factor=(*proof.factor, (extra, 1))))[1]
    if ground.goal is not None and ground.goal.relation == "=":
        assert check(ground, replace(proof, rest=((((ONE, 1),), ONE),)))[1]


def test_a_factor_has_to_be_known_not_to_be_0() -> None:
    """``c*a = c*b`` gives ``a = b`` only for a ``c`` that is not 0."""
    for sign, fine in (("any", False), ("nonnegative", False), ("nonzero", True)):
        theory = _theory(
            f'a = {{}}\nb = {{}}\nc = {{ sign = "{sign}" }}', {"one": "c*a = c*b"}, {"r": "a = b"}
        )
        ground = Ground(theory, ["one"], theory.results["r"].formula)
        proof = Proof(((name("c"), 1),), 1, (), (("one", ONE),))
        used, problems = check(ground, proof)
        assert (problems == []) == fine, sign
        if fine:
            assert [c.says for c in used.conditions] == ["c != 0"]
        else:
            assert problems == [
                "nothing says that c is not 0",
                "the signs of the identity do not give =",
            ]


def test_nothing_is_shown_about_an_inequality_without_the_signs() -> None:
    theory = _theory(
        'a = {}\nb = { sign = "positive" }\nc = { sign = "nonnegative" }',
        {"one": "a = b + c^2"},
        {"more": "a > 0", "less": "a < 0", "least": "a >= 0", "wrong": "a > b"},
    )
    b, c = name("b"), name("c")
    rest = ((((b, 1),), ONE), (((ONE, 1),), c))
    proof = Proof((), 1, rest, (("one", ONE),))
    verdicts = {
        n: check(Ground(theory, ["one"], r.formula), proof)[1] for n, r in theory.results.items()
    }
    assert verdicts["more"] == verdicts["least"] == []
    assert "the signs of the identity do not give <" in verdicts["less"]
    assert "the two sides of the identity differ" in verdicts["wrong"]
    ground = Ground(theory, ["one"], theory.results["more"].formula)
    assert check(ground, replace(proof, power=2))[1]
    # a negative factor turns the relation round
    turned = Proof((), 1, ((((b, 1),), ONE), (((ONE, 1),), c)), (("one", ONE),))
    assert check(ground, replace(turned, factor=((-ONE, 1),)))[1]


def test_a_power_of_a_result_shows_only_an_equation() -> None:
    theory = _theory(
        'a = {}\nb = { sign = "positive" }\nc = {}',
        {"one": "a^2 = b", "two": "c = b + a^2", "three": "b = 1", "four": "b = 2"},
        {"up": "a > 0", "square": "c > 0", "any": "a = 0"},
    )
    a, b = name("a"), name("b")
    positive = ((((b, 1),), ONE),)
    # a^2 = b is positive, and that says nothing about a itself
    ground = Ground(theory, ["one"], theory.results["up"].formula)
    assert check(ground, Proof((), 2, positive, (("one", ONE),)))[1] == [
        "a power of 2 shows nothing about >"
    ]
    # a square is not negative, whatever its root is
    ground = Ground(theory, ["two"], theory.results["square"].formula)
    rest = (*positive, (((ONE, 1),), a))
    assert check(ground, Proof((), 1, rest, (("two", ONE),)))[1] == []
    # 1 = 0 follows from two assumptions that contradict each other; it is no power of the result
    ground = Ground(theory, ["three", "four"], theory.results["any"].formula)
    contradiction = Proof((), 0, (), (("three", ONE), ("four", -ONE)))
    assert check(ground, contradiction)[1] == ["a power of 0 shows nothing about ="]


def test_an_inequality_between_quotients_says_nothing_about_the_tops() -> None:
    theory = _theory("a = {}\nb = {}", {"one": "a/b > 0"}, {})
    ground = Ground(theory, ["one"])
    a, b = name("a"), name("b")
    assert ground.sign(a * b)[0] == "positive"
    assert ground.sign(a)[0] == "any"


def test_what_a_derivation_uses_is_told_by_name() -> None:
    """An assumption can have the name of a quantity, and of two roots each is its own fact."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
m = { sign = "positive" }
x = {}
y = {}
p = {}
q = {}
[assumptions.m]
says = "p = q"
basis = "law"
[assumptions.one]
says = "m*x = m*y"
basis = "law"
[results.first]
says = "x = y"
[results.other]
says = "p + 1 = q + 1"
[results.last]
says = "x^2 = y^2"
using = ["first", "other"]
"""
    )
    first = theory.results["first"].formula
    ground = Ground(theory, ["m", "one"], first)
    used, problems = check(ground, Proof(((name("m"), 1),), 1, (), (("one", ONE),)))
    assert problems == []
    assert used.assumptions == ("one",)
    assert [c.says for c in used.conditions] == ["m > 0"]
    goal = theory.results["last"].formula
    ground = Ground(theory, ["first", "other"], goal)
    used, problems = check(ground, Proof((), 1, (), (("first", name("x") + name("y")),)))
    assert problems == []
    assert (used.assumptions, used.results) == ((), ("first",))
    theory.read("sqrt(x) = sqrt(y)")
    keys = [f.key for f in ground.facts(theory.reader.calls)]
    assert keys == ["sqrt(x)^2 = x", "sqrt(y)^2 = y"]
    for key, quantity in zip(keys, "xy", strict=True):
        premise = ground.premise(key)
        assert premise is not None
        assert premise.zero == name(f"sqrt({quantity})") ** 2 - name(quantity)
    assert ground.premise("sqrt(z)^2 = z") is None


def test_only_what_is_unclear_is_named() -> None:
    theory = _theory(
        'a = {}\nb = {}\nc = {}\nd = { sign = "positive" }',
        {"one": "c*d*a = c*d*b"},
        {"r": "a = b"},
    )
    ground = Ground(theory, ["one"], theory.results["r"].formula)
    proof = Proof(((name("c"), 1), (name("d"), 1)), 1, (), (("one", ONE),))
    assert check(ground, proof)[1][0] == "nothing says that c is not 0"


def test_that_something_is_small_is_an_assumption_too() -> None:
    """``a + e`` is not 0 because ``a`` is positive and ``e`` is small, and who says so is named."""
    says = {
        "one": "(a + e)*x = (a + e)*y",
        "small_a": "f^2 = 0",
        "small_e": "e^2 = 0",
        "small_e_f": "e*f = 0",
    }
    quantities = 'a = { sign = "positive" }\nf = {}\nx = {}\ny = {}\ne = '
    theory = _theory(quantities + "{}", says, {"same": "x = y"})
    proof = Proof(((name("a") + name("e"), 1),), 1, (), (("one", ONE),))

    def used(theory: Theory, *names: str) -> tuple[str, ...]:
        ground = Ground(theory, names, theory.results["same"].formula)
        found, problems = check(ground, proof)
        return () if problems else found.assumptions

    assert used(theory, "one", "small_e") == ("one", "small_e")
    assert used(theory, "one", "small_a", "small_e") == ("one", "small_e")
    assert used(theory, "one", "small_e_f") == ("one", "small_e_f")
    assert used(theory, "one", "small_a") == ()
    assert used(theory, "one") == ()
    # with an e that is not negative, a + e is positive whether e is small or not
    theory = _theory(quantities + '{ sign = "nonnegative" }', says, {"same": "x = y"})
    assert used(theory, "one", "small_e") == ("one",)


def test_what_is_dropped_is_no_number() -> None:
    """Where ``e^2`` is dropped, nothing is divided by ``e`` and no power of a result counts."""
    theory = _theory(
        'e = { sign = "positive" }\na = {}\nb = {}\nd = { sign = "positive" }',
        {"small": "e^2 = 0", "one": "e*a = e*b", "two": "d*a = d*b + e^2*b"},
        {"r": "a = b", "zero": "e = 0", "over": "a/e = b/e", "more": "a > b", "apart": "a != b"},
    )
    e, d, b = name("e"), name("d"), name("b")

    def problems(goal: str, proof: Proof, *names: str) -> list[str]:
        ground = Ground(theory, names or ("small", "one", "two"), theory.results[goal].formula)
        return check(ground, proof)[1]

    by_e = Proof(((e, 1),), 1, (), (("one", ONE),))
    assert problems("r", by_e, "one") == []  # exactly: e is positive
    assert "nothing says that e is not 0" in problems("r", by_e)
    square = Proof((), 2, (), (("small", ONE),))
    assert "a power shows nothing where powers are dropped" in problems("zero", square)
    dropped = Proof(((d, 1),), 1, (), (("two", ONE), ("small", b)))
    assert problems("r", dropped) == []
    assert problems("r", replace(dropped, factor=((d + e, 1),))) != []  # not the same identity
    assert "the result divides by e, which may be small" in problems("over", dropped)
    assert any("nothing is shown about >" in p for p in problems("more", dropped))
    # the rate of change of what is dropped is not dropped
    ground = Ground(theory, ["small"], None)
    assert ground.premise("small") is not None
    assert ground.premise("small'") is None
    assert ground.sign(e)[0] == "positive"  # e^2 = 0 does not make e zero
    unsigned = _theory("e = {}", {"small": "e^2 = 0"}, {})
    assert Ground(unsigned, ["small"], None).sign(e)[0] == "any"


def test_the_opposite_of_a_result_holds_for_one_instant() -> None:
    theory = _theory(
        "a = { varies = true }\nb = { varies = true }", {"one": "a = b + 1"}, {"r": "a != b"}
    )
    ground = Ground(theory, ["one"], theory.results["r"].formula)
    proof = Proof((), 1, (), (("one", -ONE), (OPPOSITE, ONE)))
    assert check(ground, proof)[1] == []
    assert ground.premise(OPPOSITE + "'") is None
    assert ground.premise("one'") is not None
    assert ground.premise("one'''") is None


def test_the_sign_of_an_expression_as_it_is_written() -> None:
    theory = _theory(
        'a = {}\np = { sign = "positive" }\nn = { sign = "nonnegative" }', {"one": "a = 1"}, {}
    )
    for text, sign in (
        ("(a - p)^2", "nonnegative"),
        ("(a - p)^2 + p", "positive"),
        ("-(a - p)^2 - p", "negative"),
        ("p*n", "nonnegative"),
        ("1/p", "positive"),
        ("n/p + 1", "positive"),
        ("a^2 - p", "any"),
        ("p - n", "any"),
        ("(a + 1)^3", "any"),
        ("0*a", "zero"),
        ("sqrt(p)", "positive"),
        ("sqrt(a)", "nonnegative"),
        ("sqrt((a - n)^2)", "nonnegative"),
        ("exp(a)", "positive"),
        ("sin(a)", "any"),
        ("a/p", "any"),
        ("p/a", "nonzero"),  # it has a meaning only where a is not 0
        ("p/n", "positive"),
        ("p/(a^2 + p)", "positive"),
    ):
        goal = theory.read(f"{text} = 0")
        assert shown_sign(Ground(theory, [], goal), goal.left)[0] == sign, text


def test_a_root_says_something_only_where_its_formula_is_in_force() -> None:
    """``b = sqrt(a)`` says that ``a`` is not negative. A theory that mentions the root somewhere
    does not: once ``a >= 0`` was derived from nothing here."""
    theory = _theory(
        'a = {}\nb = {}\nc = {}\nd = { sign = "positive" }\ne = {}',
        {
            "root": "b = sqrt(a)",
            "other": "c = a*d",
            "logarithm": "b = log(e)",
            "angle": "c = tan(b)",
        },
        {
            "down": "a >= 0",
            "both": "c >= 0",
            "above": "e > 0",
            "steep": "cos(b) != 0",
            "itself": "sqrt(a)^2 = a",
            "sum": "sqrt(a - b)^2 + b = a",
            "square": "sqrt((a - b)^2)^2 = (a - b)^2",
        },
    )

    def used(result: str, *names: str) -> tuple[list[str], tuple[str, ...]] | None:
        answer = derive(theory, names, theory.results[result].formula)
        if answer.used is None:
            return None
        return [c.says for c in answer.used.conditions], answer.used.assumptions

    assert used("down") is None
    assert used("down", "other", "logarithm") is None
    assert used("down", "root", "other") == (["a >= 0"], ("root",))
    assert used("both", "other") is None
    assert used("both", "root", "other") == (["a >= 0", "d > 0"], ("root", "other"))
    assert used("above", "root") is None
    assert used("above", "root", "logarithm") == (["e > 0"], ("logarithm",))
    assert used("steep", "root") is None
    assert used("steep", "angle") == (["cos(b) != 0"], ("angle",))
    # a result that has the root itself has a meaning only there, and that is said
    assert used("itself") == (["a >= 0"], ())
    assert used("sum") == (["a - b >= 0"], ())
    assert used("square") == ([], ())  # a square has a root wherever it is


def test_the_declared_signs_that_give_a_root_its_meaning_are_told() -> None:
    """``sqrt(a) >= 0`` says nothing where ``a`` is negative. That ``a`` was declared positive is
    then taken for granted as well; the derivation once named the root alone."""
    theory = _theory(
        "\n".join(f'{n} = {{ sign = "positive" }}' for n in "abgl") + "\nw = {}\nx = {}",
        {"speed": "w = sqrt(g/l)", "square": "x = sqrt(w^2)"},
        {
            "sum": "sqrt(a) + 1 > 0",
            "period": "w^2*l = g",
            "itself": "sqrt(a)^2*b = a*b",
            "gone": "sqrt(a) - sqrt(a) + w = sqrt(g/l)",
            "deep": "log(1 + sqrt(a*b)) + x = x + log(sqrt(a*b) + 1)",
            "any": "x >= 0",
            "plain": "a + b > 0",
        },
    )

    def granted(result: str, *names: str) -> list[str]:
        used = derive(theory, names, theory.results[result].formula).used
        assert used is not None
        return [c.says for c in used.conditions if c.kind == "declared"]

    assert granted("sum") == ["a > 0", "sqrt(a) >= 0"]
    assert granted("period", "speed") == ["g > 0", "l > 0"]
    assert granted("itself") == ["a > 0"]
    assert granted("gone", "speed") == ["a > 0", "g > 0", "l > 0"]
    assert granted("deep") == ["a > 0", "b > 0"]
    assert granted("any", "square") == ["sqrt(w^2) >= 0"]  # a square has a root wherever it is
    assert granted("plain") == ["a > 0", "b > 0"]


def test_a_fact_about_a_function_is_used_only_where_that_has_a_meaning() -> None:
    theory = _theory("a = {}\nb = {}", {"root": "b = sqrt(a)", "other": "b = a"}, {"r": "a >= 0"})
    goal = theory.results["r"].formula
    fact = "sqrt(a)^2 = a"
    proof = Proof((), 1, (((), name("sqrt(a)")),), ((fact, -ONE),))
    assert check(Ground(theory, ["root"], goal), proof)[1] == []
    used, problems = check(Ground(theory, ["other"], goal), proof)
    assert problems == [f"nothing says that {fact} has a meaning: a is nonnegative"]
    assert used.mathematics == (fact,)


def test_a_condition_comes_from_a_formula_that_is_used_anyway() -> None:
    """Two formulas divide by ``b``. A derivation that uses one of them does not need the other."""
    theory = _theory(
        "b = {}\nc = {}\nx = {}\ny = {}\nz = {}",
        {"idle": "c = 1/b", "ratio": "x = y/b", "product": "y = z*b"},
        {"same": "x = z", "itself": "x/b = z/b", "apart": "b != 0"},
    )

    def used(result: str, *names: str) -> tuple[tuple[str, ...], list[tuple[str, str]]]:
        answer = derive(theory, names, theory.results[result].formula)
        assert answer.used is not None
        return answer.used.assumptions, [(c.says, c.origin) for c in answer.used.conditions]

    every = theory.in_force()
    assert used("same", *every) == (("ratio", "product"), [("b != 0", "ratio")])
    assert used("itself", *every) == (("ratio", "product"), [("b != 0", "")])
    assert used("apart", *every) == (("idle",), [("b != 0", "idle")])
    assert used("apart", "ratio") == (("ratio",), [("b != 0", "ratio")])


def test_an_inequality_is_turned_by_a_negative_bottom() -> None:
    theory = _theory(
        'a = { sign = "positive" }\nb = {}\nc = {}',
        {"down": "b < 0", "some": "c != 0", "twice": "c*a = c*b"},
        {"up": "a/b > 0", "low": "a/b < 0", "order": "a >= b"},
    )
    goal = {n: r.formula for n, r in theory.results.items()}
    assert derive(theory, ["down"], goal["low"])
    assert derive(theory, ["down"], goal["up"]).verdict == "fails"
    # c*(a - b) = 0 with a c that is not 0 and could be negative says nothing about >=
    proof = Proof(((name("c"), 1),), 1, (), (("twice", ONE),))
    assert check(Ground(theory, ["some", "twice"], goal["order"]), proof)[1] == [
        "the signs of the identity do not give >="
    ]


def test_a_sign_is_known_only_by_dividing_with_something_that_is_not_0() -> None:
    theory = _theory(
        'c = {}\np = { sign = "nonnegative" }\nx = {}\ny = {}\nz = {}\nr = { sign = "positive" }',
        {"any": "c*x = 0", "weak": "p*y = 0", "sum": "p*z = r"},
        {},
    )
    ground = Ground(theory, theory.in_force())
    assert [ground.sign(name(n))[0] for n in "xyz"] == ["any", "any", "any"]


def test_the_reasons_of_a_sign_are_those_that_are_needed() -> None:
    theory = _theory(
        'a = { sign = "nonnegative" }\nb = { sign = "nonnegative" }\nc = {}\nd = {}\n'
        'p = { sign = "positive" }\nq = { sign = "positive" }',
        {
            "idle": "q >= 0",
            "some": "a != 0",
            "whole": "b > 0",
            "low": "c - d >= 0",
            "apart": "c != d",
            "clear": "c + d >= 0",
            "clearer": "c + d > 0",
            "weaker": "p + b != 0",
        },
        {},
    )
    ground = Ground(theory, theory.in_force())

    def why(polynomial: Polynomial) -> tuple[str, list[str]]:
        sign, reasons = ground.sign(polynomial)
        return sign, sorted(c.origin for c in reasons)

    a, b, c, d, p, q = (name(n) for n in "abcdpq")
    assert why(a) == ("positive", ["a", "some"])  # not negative, and not 0
    assert why(q) == ("positive", ["q"])  # what is stated about it says less
    assert why(b) == ("positive", ["whole"])
    assert why(c - d) == ("positive", ["apart", "low"])
    assert why(d - c) == ("negative", ["apart", "low"])
    assert why(c + d) == ("positive", ["clearer"])
    assert why((c + d) * -2) == ("negative", ["clearer"])
    assert why(p + b) == ("positive", ["p", "whole"])  # it shows, whatever is stated about it
    assert why(p + c)[0] == "any"


def test_an_inequality_says_something_about_the_signs_of_its_parts() -> None:
    theory = _theory(
        'p = {}\nb = { sign = "nonnegative" }\nt = { sign = "positive" }\nE = {}\nq = {}',
        {"less": "b < p", "above": "2*t*E >= b*(t + p)", "below": "q <= -b"},
        {},
    )
    ground = Ground(theory, theory.in_force())
    signs = {n: ground.sign(name(n)) for n in ("p", "E", "q")}
    assert {n: sign for n, (sign, _) in signs.items()} == {
        "p": "positive",
        "E": "nonnegative",
        "q": "nonpositive",
    }
    assert {c.origin for c in signs["p"][1]} == {"less", "b"}
    assert {"above", "less"} <= {c.origin for c in signs["E"][1]}
    assert ground.sign(name("t") - name("p"))[0] == "any"


def test_a_sum_has_the_sign_of_a_stated_part_and_of_the_rest() -> None:
    theory = _theory(
        'a = {}\nb = {}\nr = { sign = "nonnegative" }\nx = {}\ny = {}\nz = {}',
        {"down": "a < 0", "right": "x > -b/(2*a)", "low": "y - z >= 0"},
        {},
    )
    ground = Ground(theory, theory.in_force())
    a, b, r, x, y, z = (name(n) for n in "abrxyz")

    def why(polynomial: Polynomial) -> tuple[str, list[str]]:
        sign, reasons = ground.sign(polynomial)
        return sign, sorted({c.origin for c in reasons})

    # x is right of the middle, and a is negative: a*(2*a*x + b) > 0
    assert why(a * x * 2 + b) == ("negative", ["down", "right"])
    assert why(a * x * 2 + b - r) == ("negative", ["down", "r", "right"])
    assert why(r * 3 - a * x * 4 - b * 2) == ("positive", ["down", "r", "right"])
    assert why(a * x * 2 + b + r)[0] == "any"
    assert why(a * x * 2 + b * 2)[0] == "any"  # b has no sign
    assert why(y - z + r) == ("nonnegative", ["low", "r"])
    assert why(z - y - r) == ("nonpositive", ["low", "r"])
    assert why(y - z + ONE) == ("positive", ["low"])
    assert why(y * 2 - z)[0] == why(y - z - r)[0] == why(y - z + x)[0] == "any"


@pytest.mark.parametrize("seed", range(120))
def test_signs_are_those_of_every_point_where_the_assumptions_hold(seed: int) -> None:
    """Whatever is said about a sign is tried on a grid, with Python's own arithmetic."""
    rng = random.Random(4000 + seed)
    names = ("a", "b", "c")
    declared = {n: rng.choice(["any", "any", "nonnegative", "positive", "nonzero"]) for n in names}

    def product() -> str:
        return "*".join([str(rng.randint(1, 3)), *rng.choices(names, k=rng.randint(1, 2))])

    says = {
        f"law_{i}": f"{product()} {rng.choice('+-')} {rng.choice([product(), '1'])} "
        f"{rng.choice(['<', '>', '<=', '>=', '='])} {rng.choice(['0', product()])}"
        for i in range(rng.randint(1, 3))
    }
    quantities = "\n".join(f'{n} = {{ sign = "{s}" }}' for n, s in declared.items())
    try:
        theory = _theory(quantities, says, {})
    except SchemaError:
        return  # both sides are the same expression
    ground = Ground(theory, theory.in_force())
    asked = [name(n) for n in names] + [name("a") - name("b"), name("a") * name("b") + ONE]
    for condition in ground.conditions:
        stated = condition.polynomial
        asked += [stated, stated.over(stated.common()), stated * -2 - ONE]
        asked += [stated * rng.choice([1, 3]) + name(n) * rng.choice([-1, 1, 2]) for n in names]
    known = {p: ground.sign(p)[0] for p in asked}
    fine: dict[str, Callable[[Fraction], bool]] = {
        "any": lambda v: True,
        "zero": lambda v: v == 0,
        "nonzero": lambda v: v != 0,
        "positive": lambda v: v > 0,
        "nonnegative": lambda v: v >= 0,
        "negative": lambda v: v < 0,
        "nonpositive": lambda v: v <= 0,
    }
    grid = [Fraction(n, 2) for n in range(-5, 6)]
    for point in every(grid, repeat=3):
        values = dict(zip(names, point, strict=True))
        if not all(fine[declared[n]](values[n]) for n in names):
            continue
        if not all(eval(text.replace(" = ", " == "), {}, values) for text in says.values()):
            continue
        for polynomial, sign in known.items():
            value = sum(
                Fraction(c) * prod(values[n] ** p for n, p in m)
                for m, c in polynomial.terms.items()
            )
            assert fine[sign](Fraction(value)), (says, declared, polynomial, sign, values)


def test_signs_follow_from_equations_and_are_never_guessed() -> None:
    theory = _theory(
        'F = {}\nG = {}\nm = { sign = "positive" }\nd = { sign = "positive" }\nw = '
        '{ sign = "nonzero" }\nq = {}\nk = {}',
        # each one needs the sign that the next one gives
        {"two": "G = -F", "one": "F = m*d*w^2", "three": "q^2 = m", "four": "k = m - d"},
        {},
    )
    ground = Ground(theory, theory.in_force())
    signs = {n: ground.sign(name(n))[0] for n in ("F", "G", "q", "k")}
    assert signs == {"F": "positive", "G": "negative", "q": "nonzero", "k": "any"}
    why = {c.says for c in ground.sign(name("G"))[1]}
    assert {"m > 0", "d > 0", "w != 0"} <= why
    assert ground.sign(name("m") - name("d"))[0] == "any"
    assert ground.sign(ZERO)[0] == "zero"
    assert ground.sign(Polynomial({(): Fraction(-1, 2)}))[0] == "negative"
