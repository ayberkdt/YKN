"""The Lean text of derivations (ADR-0046). Lean itself runs in CI, on ``formal/Theories.lean``."""

from __future__ import annotations

import random
import re
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path

import pytest

from ykn._core.errors import SchemaError
from ykn.reporting.theory import Study, lean_file
from ykn.theory.document import load, loads
from ykn.theory.lean import theorem
from ykn.theory.needs import Decider
from ykn.theory.proofs import Ground
from ykn.theory.search import derive

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples" / "theories"


def _studies() -> list[Study]:
    paths = sorted(EXAMPLES.glob("*.theory.toml"))
    return [Study(load(p, p.relative_to(ROOT).as_posix())) for p in paths]


def test_the_theorems_in_the_repository_are_those_of_the_examples() -> None:
    """What CI gives to Lean is what the examples say today, letter by letter."""
    text, payload = lean_file(_studies())
    kept = (ROOT / "formal" / "Theories.lean").read_text(encoding="utf-8")
    assert text == kept, "run: ykn theory lean examples/theories --output formal/Theories.lean"
    unwritten = ("spinning_body.small", "two_bodies.faster")
    assert payload["left_out"] == dict.fromkeys(unwritten, "only equations are written as theorems")
    assert text.count("\ntheorem ") == len(payload["theorems"]) + 5  # and five lemmas
    assert "sorry" not in text
    assert "axiom" not in text


def test_a_theorem_has_a_hypothesis_for_everything_that_is_used() -> None:
    theory = load(EXAMPLES / "two_bodies.theory.toml")
    names = theory.in_force()
    goal = theory.results["kepler"].formula
    answer = derive(theory, names, goal)
    assert answer.proof is not None
    assert answer.used is not None
    text = theorem(Ground(theory, names, goal), answer.proof, "kepler", "Kepler's third law")
    assert text is not None
    statement = text.partition(":= by")[0]
    for name in answer.used.assumptions:
        assert f"({name} : " in statement
    assert "oblate" not in text
    assert "    : w^2 * a^3 = G * (m1 + m2) := by" in text
    assert set(re.findall(r"\(nonzero_\d+ : (.*?) ≠ 0\)", statement))
    assert "/-- Kepler's third law -/" in text


def test_a_result_about_vectors_has_a_theorem_for_each_component() -> None:
    text, payload = lean_file([Study(load(EXAMPLES / "satellite.theory.toml"))])
    assert {f"satellite.plane.{axis}" for axis in "xyz"} <= set(payload["theorems"])
    first = text[text.index("theorem plane.x") :].partition(":= by")[0]
    # its own component of the definition and what it needs of the law
    assert "(momentum_x_rate : " in first
    assert "(gravity_y : r_y'' = -mu * r_y * " in first
    assert "(gravity_z : r_z'' = -mu * r_z * " in first
    assert "gravity_x" not in first
    assert first.rstrip().endswith("h_x' = 0")
    assert "(x component) -/\ntheorem plane.x" in text


def test_a_change_with_the_place_is_a_hypothesis_of_its_own() -> None:
    text, payload = lean_file([Study(load(EXAMPLES / "maxwell.theory.toml"))])
    charge = text[text.index("theorem charge") :].partition(":= by")[0]
    for axis, along in (("x", "x"), ("y", "y"), ("z", "z")):
        assert f"(ampere_{axis}_along_{along} : " in charge  # the turning of the turning is 0
    assert "(gauss_rate : " in charge
    assert "maxwell.charge" in payload["theorems"]


def test_what_is_dropped_stands_in_the_theorem() -> None:
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
at = { sign = "positive" }
e = {}
b = { sign = "positive" }
[assumptions.where]
says = "b^2 = at^2*(1 - e^2)"
basis = "law"
[assumptions.small]
says = "e^2 = 0"
basis = "truncation"
[results.round]
says = "b = at"
"""
    )
    goal = theory.results["round"].formula
    answer = derive(theory, theory.in_force(), goal)
    assert answer.proof is not None
    text = theorem(Ground(theory, theory.in_force(), goal), answer.proof, "round")
    assert text is not None
    statement = text.partition(":= by")[0]
    assert "e^2 = 0" not in statement  # a field knows no small numbers
    assert "b = «at» + -«at»^2 * e^2 * («at» + b)⁻¹" in statement  # a word of Lean is quoted
    assert "«where»" in statement


def _written(quantities: str, says: dict[str, str], goal: str, title: str = "own") -> str:
    text = f'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n{quantities}\n'
    text += "".join(f'[assumptions.{n}]\nsays = "{s}"\nbasis = "law"\n' for n, s in says.items())
    theory = loads(text)
    formula = theory.read(goal)
    answer = derive(theory, theory.in_force(), formula)
    assert answer.proof is not None
    out = theorem(Ground(theory, theory.in_force(), formula), answer.proof, title)
    assert out is not None
    return out


def test_no_name_means_two_things() -> None:
    """A quantity can be called like an assumption, like a step of the proof or like a word.

    All of these once gave a file that Lean could not read: ``K`` was the field, ``r`` stood for
    the other side of a result, and ``«fun»'`` is no name.
    """
    text = _written(
        "\n".join(f"{n} = {{ varies = true }}" for n in ("fun", "drag", "done", "done_", "Number")),
        {"drag": "fun' = drag + done", "done": "drag = done_*Number", "product": "done = 0"},
        "fun' = done_*Number",
    )
    statement = text.partition(":= by")[0]
    assert "    (Number_ done__ done___ drag_ «fun'» : Number)" in statement
    assert "    (drag : «fun'» = drag_ + done__)" in statement
    for name in ("done_", "product_"):  # these two are names of steps
        assert re.search(rf"^    \({name} : ", statement, re.MULTILINE)


def test_the_longest_equation_is_used_first() -> None:
    """``g = 0`` in the wrong place changes ``g*t + v = 0`` before that is used."""
    text = _written("g = {}\nt = {}\nv = {}", {"no": "g = 0", "own": "v = g*t"}, "v = 0")
    assert "rw [identity, zero_2, zero_1]" in text


def test_two_ways_to_write_the_same_need_no_steps() -> None:
    text = _written("a = {}\nb = {}", {}, "(a + b)^2 = a^2 + 2*a*b + b^2")
    end = "    (a b : Number)\n    : (a + b)^2 = a^2 + 2 * a * b + b^2 := by\n  grind\n"
    assert text.endswith(end)
    end = "theorem own\n    : (1 : Number) = 1 := by\n  grind\n"
    assert _written("a = {}", {}, "(1/2)*2 = 1").endswith(end)


def test_an_inverse_is_said_in_the_words_of_the_other_steps() -> None:
    """``z + d`` and ``d + z`` are two things to Lean when something is divided by them."""
    names = "\n".join(f'{n} = {{ sign = "positive" }}' for n in "adyz")
    text = _written(names, {"one": "y = a"}, "y/(z + d) = a/(z + d)")
    assert "  have inverse_1 : ((z + d)⁻¹ : Number) = 1 * (d + z)⁻¹ := by" in text
    text = _written(names, {"one": "a*(d + z) = 2*y"}, "a/2 = y/((d + z)*1)")
    assert "inverse_" not in text
    text = _written(names, {"one": "y = a"}, "y/(2/z - d)^2 = a/(2/z - d)^2")
    line = "  have inverse_1 : ((2 * z⁻¹ - d)⁻¹ : Number) = -z * (d * z - 2)⁻¹ := by"
    assert line in text
    text = _written(names, {"one": "y = a"}, "y/(2*z - 4*d) = a/(2*z - 4*d)")
    line = "  have inverse_1 : ((2 * z - 4 * d)⁻¹ : Number) = -(1 * 2⁻¹) * (2 * d - z)⁻¹ := by"
    assert line in text


def test_a_theorem_has_only_the_conditions_that_its_proof_needs() -> None:
    """Lean warns about a hypothesis that no step uses, and CI takes a warning for an error."""
    signs = 'V = { sign = "positive", varies = true }\nc = { sign = "positive" }\nk = {}'
    # inside of a function nothing is cancelled
    text = _written(signs, {"one": "k = log(V/c)"}, "2*k = 2*log(V/c)")
    assert "≠" not in text
    # and a rate of change is written as one quotient
    text = _written(signs, {"one": "V' = 0"}, "(log(V/c) + k)' = 0")
    assert "≠" not in text
    text = _written(signs, {"one": "k*V = c"}, "k = c/V")
    assert text.count(" ≠ 0)") == 1


# --- what the text says --------------------------------------------------------------------------


def _by_lean(text: str, values: Mapping[str, Fraction]) -> Fraction:
    """The value of a Lean term by Lean's own rules, read without the code that wrote it.

    ``⁻¹`` binds most, then ``^``, which goes to the right (``x^2^3`` is ``x^8``), then ``*``.
    """
    tokens = re.findall(r"⁻¹|\w+|\S", text)[::-1]

    def total() -> Fraction:
        out = product()
        while tokens and tokens[-1] in "+-":
            out += product() if tokens.pop() == "+" else -product()
        return out

    def product() -> Fraction:
        out = signed()
        while tokens and tokens[-1] == "*":
            tokens.pop()
            out *= signed()
        return out

    def signed() -> Fraction:
        if tokens[-1] == "-":
            tokens.pop()
            return -signed()
        return power()

    def power() -> Fraction:
        out = atom()
        if tokens and tokens[-1] == "^":
            tokens.pop()
            return Fraction(out ** int(power()))
        return out

    def atom() -> Fraction:
        token = tokens.pop()
        if token == "(":
            out = total()
            if tokens[-1] == ":":
                assert (tokens.pop(), tokens.pop()) == (":", "Number")
            assert tokens.pop() == ")"
        else:
            out = Fraction(token) if token.isdigit() else values[token]
        while tokens and tokens[-1] == "⁻¹":
            tokens.pop()
            out = 1 / out
        return out

    out = total()
    assert not tokens
    return out


def _expression(rng: random.Random, depth: int) -> str:
    kind = rng.randrange(8) if depth else rng.randrange(2)
    if kind < 2:
        return rng.choice(["a", "b", "c", "2", "3"])
    left = _expression(rng, depth - 1)
    if kind == 2:
        return f"({left})^{rng.randint(2, 3)}"
    if kind == 3:
        return f"-({left})"
    right = _expression(rng, depth - 1)
    return f"({left}){'/' if kind < 6 else rng.choice('+-*')}({right})"


def test_the_words_of_a_theorem_mean_what_the_formula_means() -> None:
    """``1/(a*b)^2`` was once written as ``a⁻¹ * b⁻¹^2``, and Lean had proved something else."""
    rng, compared = random.Random(17), 0
    names = "\n".join(f"{n} = {{}}" for n in "abc")
    for _ in range(400):
        text = _expression(rng, 3)
        values = {n: Fraction(rng.randint(1, 5), rng.randint(1, 3)) for n in "abc"}
        source = re.sub(r"(?<!\^)(\d+)", r"_n(\1)", text).replace("^", "**")
        try:
            meant = Fraction(eval(source, {"_n": Fraction}, values))
            statement = _written(names, {}, f"{text} = {text}").partition("\n    : ")[2]
            left, right = statement.partition(" := by")[0].split(" = ")
            said = [
                _by_lean(re.sub(r"^\((.*) : Number\)$", r"(\1)", s), values) for s in (left, right)
            ]
        except (ZeroDivisionError, SchemaError):
            continue
        assert said == [meant, meant], (text, left)
        compared += 1
    assert compared > 300


def test_a_rate_of_change_inside_of_a_power_has_brackets() -> None:
    """``((sin(x))')^2`` was once written as ``cos_1 * x'^2``."""
    text = _written(
        "x = { varies = true }\nk = {}", {"one": "(sin(x))' = k"}, "((sin(x))')^2 = k^2"
    )
    assert "    (one : cos_1 * x' = k)" in text
    assert "    : (cos_1 * x')^2 = k^2 := by" in text


@pytest.mark.parametrize(
    ("says", "words"),
    [
        ("(x^2)'", "2 * x * x'"),
        ("((x^2)')^2", "(2 * x * x')^2"),
        ("(2*x)'^2", "(2 * x')^2"),
        ("(k*x)'*2", "k * x' * 2"),
        ("x'^2", "x'^2"),
        ("(t^3/3)'^2", "(t^2)^2"),
        ("(x*t)'^2", "(t * x' + x)^2"),
        ("(x/t)'^2", "((t * x' - x) * t⁻¹^2)^2"),
        ("1/(x^2)'", "1 * (2 * x * x')⁻¹"),
        ("1/(x^2)'^3", "1 * (2 * x * x')⁻¹^3"),
        ("((-x)')^2", "(-x')^2"),
        ("k - (-x)'", "k - (-x')"),
        ("k + (-(t^3)/3)'", "k + -(t^2 : Number)"),
        ("k + (-2*t^3/3)'", "k + -2 * t^2"),
        ("k*(-(t^3)/3)'", "k * (-(t^2 : Number))"),
    ],
)
def test_what_was_worked_out_is_put_in_brackets_where_it_has_to_be(says: str, words: str) -> None:
    names = "t = { time = true }\nx = { varies = true }\nk = {}"
    statement = _written(names, {}, f"{says} = {says}").partition("\n    : ")[2]
    assert statement.partition(" := by")[0] == f"{words} = {words}"


def test_a_rate_that_divides_says_by_what() -> None:
    names = 'V = { sign = "positive", varies = true }\nk = { sign = "positive" }\nc = {}'
    text = _written(names, {"one": "(k/V)' = c"}, "V' = -c*V^2/k")
    assert "    (one : -V' * k * V⁻¹^2 = c)" in text
    assert re.search(r"-- a formula divides by it\n    \(nonzero_\d : V ≠ 0\)", text)
    assert re.search(r"-- the result divides by it\n    \(nonzero_\d : k ≠ 0\)", text)


def test_an_inequality_is_not_written() -> None:
    study = _studies()[-1]
    result = study.theory.results["faster"]
    answer = Decider(study.theory, result)(study.theory.in_force())
    assert answer.proof is not None
    ground = Ground(study.theory, study.theory.in_force(), result.formula)
    assert theorem(ground, answer.proof, "faster") is None
