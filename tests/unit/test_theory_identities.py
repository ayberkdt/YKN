"""Sums of angles and of exponents, and what is short for exponentials: ``sinh``, ``atanh`` ...

What the package takes for mathematics about them is compared with their values, and what it says
does not follow with what follows by way of an earlier result.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from pathlib import Path

import pytest

from ykn.reporting.theory import check_theory, what_it_needs
from ykn.theory.document import Theory, load, loads
from ykn.theory.formulas import Reader
from ykn.theory.notation import SHORT, FormulaError, Node, parse_expression, spelled_out
from ykn.theory.polynomials import Polynomial
from ykn.theory.search import derive
from ykn.theory.study import Study

EXAMPLES = Path(__file__).parents[2] / "examples" / "theories"


def theory_of(results: dict[str, str], assumptions: dict[str, str] | None = None) -> Theory:
    text = 'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n'
    text += "x = { varies = true }\ny = {}\nw = { varies = true }\n"
    text += 'p = { sign = "positive", varies = true }\nz = { between = [0, 0.9], varies = true }\n'
    for name, says in ({"some": "p > 0"} | (assumptions or {})).items():
        text += f'[assumptions.{name}]\nsays = "{says}"\nbasis = "law"\n'
    for name, says in results.items():
        text += f'[results.{name}]\nsays = "{says}"\n'
    return loads(text)


# --- what they are short for --------------------------------------------------------------------


def value(node: Node, x: float) -> float:
    """The value of a tree by Python's own functions."""
    parts = [value(part, x) for part in node.parts]
    match node.kind:
        case "name":
            return x
        case "number":
            return float(node.text)
        case "call":
            return float(getattr(math, node.text)(*parts))
        case "power":
            return parts[0] ** node.power
        case "negate":
            return -parts[0]
    one, two = parts
    return {
        "add": one + two,
        "subtract": one - two,
        "times": one * two,
        "over": one / two if two else math.nan,
    }[node.kind]


@pytest.mark.parametrize("name", SHORT)
def test_what_a_function_is_short_for_has_its_values(name: str) -> None:
    pick = random.Random(name)
    own: Callable[[float], float] = getattr(math, "fabs" if name == "abs" else name)
    tree = spelled_out(name, Node("name", text="x"))
    assert parse_expression(f"{name}(x)") == tree
    for _ in range(200):
        x = pick.uniform(-3, 3)
        x = {"atanh": x / 3.1, "acosh": 1 + abs(x), "log2": abs(x), "log10": abs(x)}.get(name, x)
        assert value(tree, x) == pytest.approx(own(x), rel=1e-9, abs=1e-12)


def test_a_function_that_nobody_knows_is_named_with_those_that_are_known() -> None:
    with pytest.raises(FormulaError, match=r"'sech' is no function here \(sqrt, .*, sinh, .*abs"):
        parse_expression("sech(x)")


# --- what is known of sums and multiples ----------------------------------------------------------


def number(polynomial: Polynomial, values: dict[str, float]) -> float:
    return math.fsum(
        float(size) * math.prod(values[n] ** k for n, k in monomial)
        for monomial, size in polynomial.terms.items()
    )


ARGUMENTS = ["2*x", "-x", "x/3", "x - y", "y - x", "x*y", "x/p", "-2*x/p", "2*x + 2*y"]
ARGUMENTS += ["log(p)", "-log(p)", "log(p)/2", "3*log(p)/2", "log(p) + x", "2*log((1 + z)/(1 - z))"]


def with_functions(reader: Reader, values: dict[str, float]) -> dict[str, float]:
    """The values together with those of every function that was read."""
    out = dict(values)

    def known(name: str) -> float:
        if name not in out:
            function, argument = reader.calls[name]
            parts = [argument.top, argument.bottom()]
            for inner in {n for part in parts for n in part.names()}:
                known(inner)
            top, bottom = (number(part, out) for part in parts)
            out[name] = getattr(math, function)(top / bottom)
        return out[name]

    for name in list(reader.calls):
        known(name)
    return out


@pytest.mark.parametrize("function", ["exp", "sin", "cos"])
@pytest.mark.parametrize("seed", range(12))
def test_every_fact_is_true_of_the_values(seed: int, function: str) -> None:
    """The facts are taken for true in every derivation, so a wrong one would prove anything."""
    pick = random.Random(seed)
    chosen = ["x", "y", "x + y", *pick.sample(ARGUMENTS, 4)]
    theory = theory_of({f"r{k}": f"{function}({text}) < 9" for k, text in enumerate(chosen)})
    for text in chosen[-2:] if function == "exp" else ():
        theory.reader.expression(f"log(exp({text}))")
    facts = theory.reader.facts(theory.reader.calls)
    assert len(facts) >= 2
    for _ in range(20):
        plain = {"x": pick.uniform(-2, 2), "y": pick.uniform(-2, 2), "p": pick.uniform(0.3, 3)}
        values = with_functions(theory.reader, plain | {"z": pick.uniform(0, 0.9)})
        for fact in facts:
            size = sum(abs(number(Polynomial({m: c}), values)) for m, c in fact.zero.terms.items())
            assert abs(number(fact.zero, values)) <= 1e-9 * size, fact.says


@pytest.mark.parametrize(
    "says",
    [
        "cosh(x)^2 - sinh(x)^2 = 1",
        "sinh(2*x) = 2*sinh(x)*cosh(x)",
        "cosh(x + y) = cosh(x)*cosh(y) + sinh(x)*sinh(y)",
        "tanh(x) = sinh(x)/cosh(x)",
        "sinh(asinh(x)) = x",
        "tanh(atanh(z)) = z",
        "cosh(asinh(x)) = sqrt(1 + x^2)",
        "exp(x)*exp(-x) = 1",
        "exp(3*x) = exp(x)^3",
        "exp(x/2)^2 = exp(x)",
        "exp(log(p)) = p",
        "exp(-log(p)/2)^2 = 1/p",
        "log(exp(x)) = x",
        "log2(p) = log10(p)*log(10)/log(2)",
        "sinh(x)' = cosh(x)*x'",
        "tanh(x)' = x'*(1 - tanh(x)^2)",
        "atanh(z)' = z'/(1 - z^2)",
        "abs(x)^2 = x^2",
        "sin(2*x) = 2*sin(x)*cos(x)",
        "cos(3*x) = 4*cos(x)^3 - 3*cos(x)",
        "sin(x + y) = sin(x)*cos(y) + cos(x)*sin(y)",
        "cos(x - y) - cos(x + y) = 2*sin(x)*sin(y)",
        "tan(x/2) = sin(x)/(1 + cos(x))",
        "sin(2*x/3)^2 = 4*sin(x/3)^2*(1 - sin(x/3)^2)",
        "(sin(x)*cos(x))' = cos(2*x)*x'",
        "tan(2*x) = 2*tan(x)/(1 - tan(x)^2)",
    ],
)
def test_identities_that_are_derived(says: str) -> None:
    theory = theory_of({"r": says})
    assert derive(theory, theory.in_force(), theory.results["r"].formula).verdict == "derived"


@pytest.mark.parametrize(
    "says",
    [
        "cosh(x)^2 + sinh(x)^2 = 1",
        "sinh(2*x) = 2*sinh(x)",
        "exp(x)*exp(-x) = 2",
        "exp(2*x) = 2*exp(x)",
        "exp(x + y) = exp(x) + exp(y)",
        "exp(log(p)) = p + 1",
        "tanh(x)' = x'*(1 + tanh(x)^2)",
        "sin(2*x) = 2*sin(x)",
        "cos(x + y) = cos(x)*cos(y) + sin(x)*sin(y)",
        "cos(3*x) = 3*cos(x)^3 - 4*cos(x)",
        "sin(x/2)^2 = (1 + cos(x))/2",
    ],
)
def test_what_is_wrong_is_not(says: str) -> None:
    theory = theory_of({"r": says})
    answer = derive(theory, theory.in_force(), theory.results["r"].formula)
    assert answer.verdict in ("not derivable", "fails")


# --- a result that rests on one before it ---------------------------------------------------------


def test_a_flyby_builds_on_the_distance() -> None:
    """The search does not find the energy at once, and does by way of the first result."""
    study = Study(load(EXAMPLES / "flyby.theory.toml"))
    report = check_theory(study)[0]
    rows = {row["result"]: row for row in report["results"]}
    assert {name: row["verdict"] for name, row in rows.items()} == dict.fromkeys(rows, "derived")
    assert {name: row["by_way_of"] for name, row in rows.items()} == {
        "radius": [],
        "energy": ["radius"],
        "areas": [],
    }
    assert rows["energy"]["ways"] == [["third_law", "kepler", "along", "across"]]
    payload, lines, *_ = what_it_needs(study, "energy")
    assert payload["by_way_of"] == ["radius"]
    assert "by way of radius" in " ".join(line.strip() for line in lines)


def test_what_the_author_says_that_a_result_uses_stays() -> None:
    theory = load(EXAMPLES / "flyby.theory.toml")
    text = (EXAMPLES / "flyby.theory.toml").read_text(encoding="utf-8")
    every = ", ".join(f'"{name}"' for name in (*theory.in_force(), "areas"))
    said = 'says = "v^2 = mu*(2/r + 1/a)"'
    # an order in which the energy could only rest on the areas
    head, _, areas = text.partition("[results.areas]")
    head, _, energy = head.partition("[results.energy]")
    moved = f"{head}[results.areas]{areas}\n[results.energy]{energy}"
    study = Study(loads(moved.replace(said, f"{said}\nusing = [{every}]")))
    assert not study.frontier("energy").ways
    assert study.through == {}


def test_what_follows_by_way_of_a_result_was_not_said_to_have_no_derivation() -> None:
    """``r`` could be the other root at a random point where the known signs are not kept."""
    theory = load(EXAMPLES / "flyby.theory.toml")
    answer = derive(theory, theory.in_force(), theory.results["energy"].formula)
    assert answer.verdict == "unknown"
    without = [n for n in theory.in_force() if n != "third_law"]
    assert derive(theory, without, theory.results["energy"].formula).verdict == "not derivable"
