"""Whether a result follows (ADR-0045), against answers that are known in another way.

Three oracles that know nothing of the search: systems that are built so that the truth is known,
Python's own arithmetic on every example that is given, and brute force over all sets of
assumptions of small theories.
"""

from __future__ import annotations

import contextlib
import random
import re
from collections.abc import Mapping, Sequence
from fractions import Fraction
from itertools import combinations

import pytest

from ykn.reporting.theory import Study
from ykn.theory.basis import Basis, OutOfWork, Ring, Work
from ykn.theory.document import Theory, loads
from ykn.theory.models import Model, Root, find, sign_at
from ykn.theory.needs import Decider, frontier, implied
from ykn.theory.polynomials import ONE, ZERO, Polynomial, name
from ykn.theory.proofs import Ground
from ykn.theory.samples import PRIME, Samples, fraction, kernel, value_at
from ykn.theory.search import Answer, derive, derive_result, needed, prove


def theory_of(
    quantities: str, assumptions: Mapping[str, str], results: Mapping[str, str] | None = None
) -> Theory:
    text = f'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n{quantities}\n'
    for own, says in assumptions.items():
        basis = "truncation" if own.startswith("small") else "law"
        basis = "definition" if own.startswith("def") else basis
        text += f'[assumptions.{own}]\nsays = "{says}"\nbasis = "{basis}"\n'
    for own, says in (results or {}).items():
        text += f'[results.{own}]\nsays = "{says}"\n'
    return loads(text)


def plain(names: str, sign: str = "any") -> str:
    return "\n".join(f'{n} = {{ sign = "{sign}" }}' for n in names.split())


def holds(text: str, model: Model) -> bool:
    """Whether a formula holds for the values of a model, by Python's arithmetic."""
    left, sign, right = re.split(r"(!=|>=|<=|=|>|<)", text)
    values = dict.fromkeys(re.findall(r"[A-Za-z_]\w*", text.replace("'", "_r")), Fraction(1))
    values |= {n.replace("'", "_r"): v for n, v in model.values.items() if "(" not in n}
    sides = []
    for side in (left, right):
        source = re.sub(r"(?<![\w.])(\d+\.?\d*)", r"_n('\1')", side.replace("'", "_r"))
        source = re.sub(r"\^_n\('(\d+)'\)", r"**\1", source)
        sides.append(eval(source, {"_n": Fraction}, values))
    one, two = sides
    return {
        "=": one == two,
        "!=": one != two,
        ">": one > two,
        ">=": one >= two,
        "<": one < two,
        "<=": one <= two,
    }[sign]


def judged(theory: Theory, text: str, names: tuple[str, ...] | None = None) -> Answer:
    names = theory.in_force() if names is None else names
    answer = derive(theory, names, theory.read(text))
    if answer.verdict == "fails":
        assert answer.model is not None
        if not any(isinstance(v, Root) for v in answer.model.values.values()):
            assert not holds(text, answer.model), (text, answer.model)
            for n in names:
                known = theory.assumptions[n].formula.text
                if set(theory.assumptions[n].formula.zero.names()) <= answer.model.values.keys():
                    assert holds(known, answer.model), (known, answer.model)
            for quantity in theory.quantities.values():
                value = answer.model.values.get(quantity.name)
                if value is not None and quantity.sign == "positive":
                    assert value > 0  # type: ignore[operator]
    return answer


# --- systems whose truth is known by how they were built ----------------------------------------


@pytest.mark.parametrize("seed", range(40))
def test_a_chain_of_definitions_gives_what_putting_in_gives(seed: int) -> None:
    """``x1 = p(a, b)``, ``x2 = p(a, b, x1)`` and so on: putting in decides every equation."""
    rng = random.Random(seed)
    names, says, values = ["a", "b"], dict[str, str](), dict[str, Polynomial]()
    values |= {n: name(n) for n in names}

    def random_sum(over: list[str]) -> tuple[str, Polynomial]:
        parts, total = [], ZERO
        for _ in range(rng.randint(1, 3)):
            number, chosen = rng.choice([-3, -2, -1, 1, 2, 5]), rng.choices(over, k=2)
            parts.append(f"{number}*{chosen[0]}*{chosen[1]}")
            total = total + values[chosen[0]] * values[chosen[1]] * number
        return " + ".join(f"({p})" for p in parts), total

    for i in range(1, 4):
        text, value = random_sum(names)
        says[f"law_{i}"] = f"x{i} = {text}"
        names.append(f"x{i}")
        values[f"x{i}"] = value
    theory = theory_of(plain("a b x1 x2 x3"), says)
    (left, one), (right, two) = random_sum(names), random_sum(names)
    truth = values["a"] * one - values["a"] * two
    assert judged(theory, f"a*({left}) = a*({right})").verdict == (
        "derived" if not truth else "fails"
    )
    # a true one, written so that it is not seen: the values of x3 and of its square
    third = str(values["x3"])
    assert judged(theory, f"x3^2 = ({third})*x3")
    wrong = judged(theory, f"x3^2 = ({third})*x3 + a")
    assert wrong.verdict == "fails"


@pytest.mark.parametrize("seed", range(25))
def test_linear_equations_are_decided_as_by_elimination(seed: int) -> None:
    rng = random.Random(100 + seed)
    names = ["p", "q", "r", "s"]
    rows = [[rng.randint(-3, 3) for _ in names] for _ in range(rng.randint(1, 4))]
    goal = [rng.randint(-3, 3) for _ in names]
    if rng.random() < 0.5:  # one that follows
        weights = [rng.randint(-2, 2) for _ in rows]
        goal = [sum(w * r[i] for w, r in zip(weights, rows, strict=True)) for i in range(4)]
    rows = [r for r in rows if any(r)]
    says = {
        f"row_{k}": " + ".join(f"{c}*{n}" for c, n in zip(r, names, strict=True)) + " = 0"
        for k, r in enumerate(rows)
    }
    if not says or not any(goal):
        return
    theory = theory_of(plain(" ".join(names)), says)
    text = " + ".join(f"{c}*{n}" for c, n in zip(goal, names, strict=True)) + " = 0"
    follows = _rank(rows) == _rank([*rows, goal])
    assert judged(theory, text).verdict == ("derived" if follows else "fails")


def _rank(rows: Sequence[Sequence[int | Fraction]]) -> int:
    left = [[Fraction(v) for v in row] for row in rows]
    rank = 0
    for column in range(len(rows[0])):
        pivot = next((r for r in left[rank:] if r[column]), None)
        if pivot is None:
            continue
        left.remove(pivot)
        left.insert(rank, pivot)
        for i, row in enumerate(left):
            if i != rank and row[column]:
                times = row[column] / pivot[column]
                left[i] = [a - times * b for a, b in zip(row, pivot, strict=True)]
        rank += 1
    return rank


# --- signs ------------------------------------------------------------------------------------


def test_a_square_gives_the_root_only_for_known_signs() -> None:
    says = {"one": "x^2 = y^2"}
    assert judged(theory_of(plain("x y"), says), "x = y").verdict == "fails"
    assert judged(theory_of(plain("x y", "positive"), says), "x = y")
    mixed = theory_of('x = { sign = "positive" }\ny = {}', says)
    answer = judged(mixed, "x = y")
    assert answer.verdict == "fails"
    assert judged(theory_of(plain("x y", "positive"), {"one": "4*x^3 = 9*y^3"}), "x > 0")
    odd = theory_of(plain("x y", "positive"), {"one": "x^3 = 8*y^3"})
    assert judged(odd, "x = 2*y")


def test_the_sign_of_a_quantity_that_the_result_does_not_mention_counts() -> None:
    """``b = a + c`` with a positive ``b`` says that ``a + c`` is positive.

    An example with ``a = -3, c = -6`` was once given against that; it does not satisfy the
    assumptions, because ``b`` is then -9.
    """
    theory = theory_of(
        'a = {}\nb = { sign = "positive" }\nc = {}\nd = { sign = "positive" }',
        {"one": "b = a + c", "two": "d*a = c"},
    )
    assert judged(theory, "a + c > 0")
    assert judged(theory, "a + c != 0")
    for true in ("a > 0", "c > 0", "a^2 + a*c > 0"):
        assert judged(theory, true).verdict in ("derived", "unknown"), true
    stated = theory_of(plain("a c E"), {"one": "E = a + c", "low": "E < 0"})
    assert judged(stated, "a + c < 0")
    assert judged(stated, "a + c <= 0")
    assert judged(stated, "a < 0").verdict == "fails"


def test_dividing_needs_a_reason() -> None:
    says = {"one": "c*a = c*b"}
    assert judged(theory_of(plain("a b c"), says), "a = b").verdict == "fails"
    assert judged(theory_of(plain("a b") + '\nc = { sign = "nonzero" }', says), "a = b")
    stated = theory_of(plain("a b c"), {**says, "two": "c != 0"})
    answer = judged(stated, "a = b")
    assert answer.used is not None
    assert answer.used.assumptions == ("one", "two")
    meant = theory_of(plain("a b c d"), {**says, "two": "d = 1/c"})
    assert judged(meant, "a = b")  # to write 1/c says that c is not 0


def test_assumptions_that_cannot_hold_together() -> None:
    theory = theory_of(
        plain("a b", "positive"), {"one": "a = b", "two": "a = 2*b", "three": "a = 1"}
    )
    answer = derive(theory, theory.in_force(), None)
    assert answer
    assert answer.used is not None
    assert set(answer.used.assumptions) == {"one", "two"}
    assert derive(theory, ["one", "three"], None).verdict == "fails"
    found = frontier(Decider(theory, None), theory.in_force())
    assert found.ways == (("one", "two"),)


def test_the_root_of_a_second_degree_is_the_one_that_the_signs_leave() -> None:
    quantities = 'a = { sign = "positive" }\nb = {}\nc = {}\nx = {}'
    says = {"square": "a*x^2 + b*x + c = 0"}
    larger, smaller = (f"x = (-b {sign} sqrt(b^2 - 4*a*c))/(2*a)" for sign in "+-")
    for side, root, other in (
        ("x > -b/(2*a)", larger, smaller),
        ("x < -b/(2*a)", smaller, larger),
    ):
        theory = theory_of(quantities, {**says, "side": side})
        answer = derive(theory, ("square", "side"), theory.read(root))
        assert answer.used is not None
        assert answer.used.assumptions == ("square", "side")
        assert derive(theory, ("square", "side"), theory.read(other)).verdict == "fails"
        assert derive(theory, ("square",), theory.read(root)).verdict == "fails"


def test_an_earlier_result_can_say_which_root_it_is() -> None:
    theory = loads("""
schema = "ykn-theory/1"
title = "The variance of a filter that no longer changes"
[quantities]
l = { sign = "positive" }
q = { sign = "nonnegative" }
J = { sign = "positive" }
P = { sign = "positive" }
[assumptions.steady]
says = "2*l*P + q = J*P^2"
basis = "condition"
[results.larger]
says = "J*P > l"
because = "(l*P + q)/P"
[results.root]
says = "P = (l + sqrt(l^2 + q*J))/J"
using = ["larger", "steady"]
""")
    root = theory.results["root"]
    assert derive_result(theory, ("steady",), theory.results["larger"])
    assert derive_result(theory, ("steady",), root).verdict == "not derivable"
    answer = derive_result(theory, ("steady", "larger"), root)
    assert answer.used is not None
    assert (answer.used.assumptions, answer.used.results) == (("steady",), ("larger",))


def test_a_rate_of_change_that_cannot_be_written_is_no_error() -> None:
    """The assumption is about a third rate of change, so its second one is about the fifth."""
    theory = theory_of("x = { varies = true }\na = {}\nb = {}", {"one": "x''' = a*b"})
    assert judged(theory, "x'''' = 0")
    assert judged(theory, "x''' = a").verdict == "fails"


def test_an_example_may_need_a_root() -> None:
    theory = theory_of(plain("x y", "positive"), {"one": "x^2 = 2*y^2"})
    answer = derive(theory, ["one"], theory.read("x = y"))
    assert answer.verdict == "fails"
    assert answer.model is not None
    assert any(isinstance(v, Root) for v in answer.model.values.values())
    ground = Ground(theory, ["one"], theory.read("x = y"))
    assert answer.model.problems(ground, needed(ground, 0)) == []
    wrong = Model({"x": Fraction(3, 2), "y": Fraction(1)})
    assert wrong.problems(ground, needed(ground, 0)) == ["one"]
    negative = Model({n: v for n, v in answer.model.values.items()} | {"y": Fraction(-1)})
    assert "y > 0" in negative.problems(ground, needed(ground, 0))


def test_an_example_can_be_one_that_dividing_leaves_out() -> None:
    """Three frequencies near an equilibrium that turns with a body: roots of one cubic.

    Two of the equations give ``(f1 - f2)*(...) = 0``. When two frequencies are the same, the
    third is not tied to them. That case is lost when the equations are solved by dividing.
    """
    says = {"def_spin": "spin = w1^2 + w2^2 + w3^2"}
    says |= {f"def_h{i}": f"h{i} = g{i} + spin - w{i}^2" for i in (1, 2, 3)}
    says |= {
        f"mode_{i}": f"-f{i}^3 + (4*spin - (h1 + h2 + h3))*f{i}^2 - second*f{i} - third = 0"
        for i in (1, 2, 3)
    }
    apart = {f"apart_{i}{j}": f"f{i} != f{j}" for i, j in ((1, 2), (1, 3), (2, 3))}
    signs = 'k = { sign = "positive" }\nrho = { sign = "nonnegative" }'
    theory = theory_of(
        plain("f1 f2 f3 w1 w2 w3 g1 g2 g3 h1 h2 h3 second third")
        + f'\n{signs}\nspin = {{ sign = "nonnegative" }}',
        {**says, **apart, "source": "g1 + g2 + g3 = -k*rho"},
    )
    assert judged(theory, "f1 + f2 + f3 = 2*spin + k*rho")
    assert judged(theory, "f1*f2*f3 = -third")
    for left_out in apart:
        names = tuple(n for n in theory.in_force() if n != left_out)
        assert judged(theory, "f1*f2*f3 = -third", names).verdict == "fails", left_out


def test_an_example_in_space_has_a_distance_that_is_a_fraction() -> None:
    moving = "\n".join(f"{n} = {{ varies = true }}" for n in "xyzuvwr")
    says = {"def_r": "r = sqrt(x^2 + y^2 + z^2)"}
    says |= {f"def_{v}": f"{v} = {n}'" for n, v in zip("xyz", "uvw", strict=True)}
    says |= {n: f"{v}' = -mu*{n}/r^3" for n, v in zip("xyz", "uvw", strict=True)}
    theory = theory_of(f"{moving}\nmu = {{}}", says)
    virial = "x'*u + x*u' + y'*v + y*v' + z'*w + z*w' = u^2 + v^2 + w^2 - mu/r"
    assert derive(theory, theory.in_force(), theory.read(virial))
    for left_out in "xyz":
        names = tuple(n for n in theory.in_force() if n != left_out)
        model = derive(theory, names, theory.read(virial)).model
        assert model is not None, left_out
        values = {n: v for n, v in model.values.items() if isinstance(v, Fraction)}
        assert values["r"] ** 2 == sum(values[n] ** 2 for n in "xyz")
        assert not holds(virial, model)


def test_the_sign_of_a_sum_with_roots_is_exact() -> None:
    a, b = name("a"), name("b")
    values = {"a": Root(Fraction(2), 2), "b": Root(Fraction(3), 2)}
    assert sign_at(a * b * a * b - ONE * 6, values) == "zero"
    assert sign_at(a**2 - ONE * 2, values) == "zero"
    assert sign_at(a - b, values) == "negative"
    assert sign_at(a * 1000000 - ONE * 1414213, values) == "positive"
    assert sign_at(a * 1000000 - ONE * 1414214, values) == "negative"
    down = {"a": Root(Fraction(2), 3, negative=True)}
    assert sign_at(a**3 + ONE * 2, down) == "zero"
    assert sign_at(a, down) == "negative"


def test_what_precision_cannot_decide_is_left_open() -> None:
    """``sqrt(2)*sqrt(3) = sqrt(6)``, and no number of digits shows that nothing is left."""
    values = {n: Root(Fraction(v), 2) for n, v in {"a": 2, "b": 3, "c": 6}.items()}
    a, b, c = (name(n) for n in "abc")
    assert sign_at(a * b - c, values) == sign_at(c - a * b, values) == "any"
    down = {**values, "a": Root(Fraction(2), 2, negative=True)}
    assert sign_at(a * b + c, down) == "any"
    assert sign_at(a * b + c + ONE * Fraction(1, 10**60), down) == "positive"
    assert [str(v) for v in down.values()] == ["-sqrt(2)", "sqrt(3)", "sqrt(6)"]
    assert str(Root(Fraction(5, 2), 3)) == "(5/2)^(1/3)"


def test_a_quantity_and_an_assumption_can_have_the_same_name() -> None:
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
push = { sign = "positive" }
free = { sign = "nonnegative" }
x = {}
[assumptions.push]
says = "free = 0"
basis = "law"
[assumptions.law]
says = "x = push + free"
basis = "law"
[results.more]
says = "x > 0"
because = "push + free"
"""
    )
    answer = derive_result(theory, theory.in_force(), theory.results["more"])
    assert answer.used is not None
    assert answer.used.assumptions == ("law",)  # that the quantity is positive is no assumption
    assert {c.origin for c in answer.used.conditions} == {"push", "free"}


# --- change -------------------------------------------------------------------------------------


MOVING = """
x = { varies = true }
v = { varies = true }
E = { varies = true }
k = { sign = "positive" }
m = { sign = "positive" }
"""


def test_an_equation_holds_for_all_time_and_so_do_its_rates() -> None:
    theory = theory_of(
        MOVING, {"def_v": "v = x'", "push": "m*v' = -k*x", "def_e": "E = m*v^2/2 + k*x^2/2"}
    )
    answer = judged(theory, "E' = 0")
    assert answer
    assert answer.used is not None
    assert set(answer.used.held) == {"k", "m"}
    assert judged(theory, "x'' = -k*x/m")
    assert judged(theory, "x''' = -k*v/m")
    assert judged(theory, "x' = 0").verdict == "fails"
    without = judged(theory, "E' = 0", ("def_v", "def_e"))
    assert without.verdict == "fails"
    assert without.model is not None
    assert any("'" in n for n in without.model.values)


def test_a_constant_on_one_side_ties_the_rates_of_the_other() -> None:
    """``n^2*a^3 = mu`` was once read as the value of ``mu``, and its rate of change left out."""
    moving = "\n".join(f'{n} = {{ varies = true, sign = "positive" }}' for n in ("n", "a"))
    says = {"kepler": "n^2*a^3 = mu"}
    theory = theory_of(f'{moving}\nmu = {{ sign = "positive" }}', says)
    assert judged(theory, "n' = -3/2*n/a*a'")
    assert judged(theory, "(n^2*a^3)' = 0")
    lost = theory_of(f'{moving}\nmu = {{ varies = true, sign = "positive" }}', says)
    assert judged(lost, "n' = -3/2*n/a*a'").verdict == "fails"
    bead = theory_of("x = { varies = true }\nc = {}", {"held": "x = c"})
    assert judged(bead, "x' = 0")


def test_equations_that_give_each_other_say_more_than_two_values() -> None:
    moving = 'x = { varies = true, sign = "positive" }\ny = { varies = true }\nc = {}'
    # x is not 0, so c - y is 1 at all times; then y' is 0, and that is x
    never = theory_of(moving, {"one": "x = y'", "two": "y' = x*(c - y)"})
    assert derive(never, never.in_force(), None)
    grows = theory_of(moving, {"one": "x = y''", "two": "y' = x"})
    assert judged(grows, "x' = x")
    # y stands on both sides, so this is no value of y: it says that x - c is 1
    both = theory_of(moving, {"one": "x = x/(y - c)"})
    assert judged(both, "y' = 0")
    # these two do give values: every rate comes from those before it
    swings = theory_of(moving, {"one": "x = y'", "two": "y'' = -c*x"})
    assert derive(swings, swings.in_force(), None).verdict == "fails"


@pytest.mark.parametrize("seed", range(120))
def test_linear_equations_about_change_are_decided_as_by_elimination(seed: int) -> None:
    """The truth from the ranks of the equations and their rates; also written ``x' = ...``."""
    rng = random.Random(900 + seed)
    moving, highest = ("x", "y", "z"), 4
    columns = [n + "'" * k for k in range(highest) for n in moving] + ["c", "1"]
    place = {n: i for i, n in enumerate(columns)}

    def rate(row: list[Fraction]) -> list[Fraction]:
        shifted = [Fraction(0)] * len(row)
        for n in moving:
            for k in range(highest - 1):
                shifted[place[n + "'" * (k + 1)]] = row[place[n + "'" * k]]
        return shifted

    def text(row: list[Fraction], alone: str | None = None) -> str:
        """The row as an equation, solved for one of the names when that is asked for."""
        scale = -row[place[alone]] if alone else Fraction(1)
        parts = [
            f"({v / scale})" + (f"*{n}" if n != "1" else "")
            for n, v in zip(columns, row, strict=True)
            if v and n != alone
        ]
        return f"{alone or 0} = {' + '.join(parts) or '0'}"

    rows, says = [], {}
    for k in range(rng.randint(1, 3)):
        row = [Fraction(0)] * len(columns)
        for n in rng.sample([*moving, *(n + "'" for n in moving), "c", "1"], rng.randint(2, 3)):
            row[place[n]] = Fraction(rng.choice([-2, -1, 1, 1, 2]))
        if not any(row[:-1]):
            continue
        own = [n for n in columns[:-1] if row[place[n]]]
        rows.append(row)
        says[f"law_{k}"] = text(row, rng.choice([None, *own]))
    if not rows:
        return
    first = [rate(r) for r in rows]
    every = [*rows, *first, *(rate(r) for r in first)]
    goal = [Fraction(0)] * len(columns)
    if rng.random() < 0.5:
        for row in every[: 2 * len(rows)]:
            weight = rng.randint(-1, 2)
            goal = [a + weight * b for a, b in zip(goal, row, strict=True)]
    else:
        for n in rng.sample([*moving, *(n + "'" for n in moving), "c"], 2):
            goal[place[n]] = Fraction(rng.choice([-1, 1, 2]))
    if not any(goal[:-1]):
        return
    theory = theory_of("\n".join(f"{n} = {{ varies = true }}" for n in moving) + "\nc = {}", says)
    answer = derive(theory, theory.in_force(), theory.read(text(goal)))
    follows = _rank(every) in (_rank([*every, goal]), _rank([r[:-1] for r in every]) + 1)
    assert answer.verdict == ("derived" if follows else "fails"), (says, text(goal))
    if answer.model is None:
        return
    # the values of the example can be completed: with them the equations still have a solution
    known = {n: v for n, v in answer.model.values.items() if isinstance(v, Fraction)}
    for name_, value in known.items():
        row = [Fraction(0)] * len(columns)
        row[place[name_]], row[-1] = Fraction(1), -value
        every.append(row)
    assert _rank(every) == _rank([r[:-1] for r in every])
    assert _rank([*every, goal]) == _rank(every) + 1


def test_a_result_from_its_reason() -> None:
    theory = loads("""
schema = "ykn-theory/1"
title = "t"
[quantities]
a = {}
b = {}
c = {}
[assumptions.one]
says = "c = a - b"
basis = "law"
[results.least]
says = "a^2 + b^2 >= 2*a*b"
because = "(a - b)^2"
[results.more]
says = "a^2 + b^2 > 2*a*b"
because = "(a - b)^2"
[results.other]
says = "a^2 + b^2 >= 2*a*b"
because = "c^2"
[results.wrong]
says = "a^2 + b^2 >= 2*a*b"
because = "c^2 + 1"
""")

    def of(result: str) -> Answer:
        return derive_result(theory, theory.in_force(), theory.results[result])

    assert of("least")
    assert of("other")
    assert of("least").used.assumptions == ()  # type: ignore[union-attr]
    assert of("other").used.assumptions == ("one",)  # type: ignore[union-attr]
    assert of("more").verdict != "derived"
    assert of("wrong").verdict != "derived"


# --- brute force over the sets of assumptions ---------------------------------------------------


SMALL = [
    (
        plain("a b c d"),
        {"one": "a = b", "two": "b = c", "three": "a = c", "four": "c = d", "five": "a = d"},
        "a = d",
    ),
    (
        plain("F m a p"),
        {"one": "F = m*a", "two": "a = 2", "three": "F = 2*m", "four": "p = F"},
        "p = 2*m",
    ),
    (
        plain("x y z", "positive"),
        {"one": "x^2 = y^2", "two": "y = z", "three": "x*z = z^2", "four": "x > y"},
        "x = z",
    ),
    (plain("x y"), {"one": "x = 1", "two": "y = 1"}, "x = 2"),
    (plain("x y"), {"one": "x = 1", "two": "x = 2", "three": "y = 1"}, "y = 1"),
]


@pytest.mark.parametrize(("quantities", "says", "goal"), SMALL)
def test_the_ways_to_a_result_are_those_of_brute_force(
    quantities: str, says: dict[str, str], goal: str
) -> None:
    theory = theory_of(quantities, says, {"r": goal})
    names = theory.in_force()
    found = frontier(Decider(theory, theory.results["r"]), names)
    giving = [
        set(chosen)
        for size in range(len(names) + 1)
        for chosen in combinations(names, size)
        if judged(theory, goal, chosen)
    ]
    smallest = [s for s in giving if not any(other < s for other in giving)]
    assert found.complete
    assert sorted(map(set, found.ways), key=sorted) == sorted(smallest, key=sorted)
    for n in names:
        count = sum(n in way for way in smallest)
        role = found.role(n)
        if smallest:
            assert role == {0: "not needed", len(smallest): "needed"}.get(count, "one way")
        else:
            assert role == "unknown"
        if role == "needed":
            assert not found.without[n]


def test_an_assumption_that_follows_from_the_others() -> None:
    quantities, says, _ = SMALL[1]
    theory = theory_of(quantities, says)
    assert implied(theory, theory.in_force()) == {"one": ("two", "three"), "three": ("one", "two")}
    quantities, says, _ = SMALL[0]
    theory = theory_of(quantities, says)
    found = implied(theory, theory.in_force())
    assert found["one"] == ("two", "three")
    assert set(found) == set(says)


def test_an_assumption_says_more_than_its_equation() -> None:
    """``x = y/c`` follows from ``x*c = y`` only where ``c`` is not 0, and it says that itself."""
    says = {"one": "x = y/c", "two": "x*c = y", "three": "d = 1/c", "four": "d = sqrt(y)"}
    theory = theory_of(plain("c d x y"), says)
    assert implied(theory, ("one", "two")) == {"two": ("one",)}
    assert implied(theory, ("one", "two", "three")) == {"one": ("two", "three"), "two": ("one",)}
    known = theory_of(plain("c", "nonzero") + "\n" + plain("d x y"), says)
    assert implied(known, ("one", "two")) == {"one": ("two",), "two": ("one",)}
    roots = {"one": "a = sqrt(b)*c", "two": "a^2 = b*c^2", "three": "a = 0", "four": "c = 0"}
    theory = theory_of(plain("a b c"), roots)
    assert implied(theory, ("one", "two")) == {"two": ("one",)}
    # 0 = 0 would follow, but not that b has a root
    assert "one" not in implied(theory, ("one", "three", "four"))


def test_a_short_derivation_among_many_quantities_is_found() -> None:
    """Five steps between sixteen positive quantities. A costly attempt to multiply with all that
    is not 0 once ended the whole search, and the answer was "unknown"."""
    says = {
        "one": "F = e*E",
        "two": "K = F",
        "three": "E*h = U",
        "four": "v*t = L",
        "five": "i*t = Q",
        "six": "Q = N*e",
        "seven": "n*V = N",
        "eight": "V = L*h*d",
        "nine": "B*v = E",
    }
    theory = theory_of(plain("F e E K h U v t L i Q N n V d B", "positive"), says)
    answer = prove(theory, theory.in_force(), theory.read("N*e*U = i*B*h*L"))
    assert answer.used is not None
    assert set(answer.used.assumptions) == {"three", "four", "five", "six", "nine"}


def test_a_sign_that_an_earlier_result_gives_is_named() -> None:
    """The two sides differ by ``b``, and that ``b`` is positive is an earlier result. Without its
    name the assumption behind it would be missing from what the last result needs."""
    theory = loads(
        """
schema = "ykn-theory/1"
title = "t"
[quantities]
a = {}
b = {}
c = {}
d = {}
[assumptions.size]
says = "b = a^2 + 1"
basis = "law"
[assumptions.gap]
says = "c = d + b"
basis = "law"
[results.up]
says = "b > 0"
[results.above]
says = "c > d"
because = "b"
using = ["up", "gap"]
"""
    )
    answer = derive_result(theory, ["up", "gap"], theory.results["above"])
    assert answer.used is not None
    assert (answer.used.assumptions, answer.used.results) == (("gap",), ("up",))
    assert Study(theory).frontier("above").ways == (("size", "gap"),)


# --- the parts --------------------------------------------------------------------------------


def test_a_search_that_ends_early_says_nothing() -> None:
    theory = theory_of(plain("a b c x"), {"one": "a^3*x = b*x + c", "two": "a^2*x^3 = c*x + b"})
    goal = theory.read("a^9*x = b^2 + c")
    assert prove(theory, ["one", "two"], goal, 5).verdict == "unknown"
    assert derive(theory, ["one", "two"], goal, 5).verdict in ("fails", "unknown")
    ring = Ring([["a", "b", "c", "x"]])
    basis = Basis(ring, [f.formula.zero for f in theory.assumptions.values()], Work(10))
    with pytest.raises(OutOfWork):
        basis.complete()


@pytest.mark.parametrize("seed", range(8))
def test_what_the_basis_says_it_did_is_what_it_did(seed: int) -> None:
    """The recipe of every member, multiplied out, is the member."""
    rng = random.Random(seed)
    names = ["a", "b", "c"]

    def polynomial() -> Polynomial:
        out = ZERO
        for _ in range(3):
            term = ONE * rng.choice([-2, -1, 1, 3])
            for n in names:
                term = term * name(n) ** rng.randint(0, 2)
            out = out + term
        return out

    given = [polynomial() for _ in range(3)]
    ring = Ring([["a"], ["b", "c"]] if seed % 2 else [names])
    basis = Basis(ring, given, Work(300_000), nonzero=["a"], positive=["a"])
    with contextlib.suppress(OutOfWork):
        basis.complete()
    checked = 0
    for index, member in enumerate(basis.members[:40]):
        size, factor, multipliers = basis.explain([(Fraction(1), 0, index)])
        left = ring.polynomial(member.terms) * size
        for f, power in factor.items():
            left = left * f**power
        right = ZERO
        for i, multiplier in multipliers.items():
            right = right + multiplier * given[i]
        assert left == right
        checked += 1
    assert checked > 1


def test_squares_stand_for_positive_numbers_modulo_the_prime() -> None:
    half = (PRIME - 1) // 2
    assert pow(PRIME - 1, half, PRIME) == PRIME - 1
    assert all(pow(n, half, PRIME) == 1 for n in range(1, 61))
    assert pow(2, PRIME - 1, PRIME) == 1
    assert pow(2, half - 1, half) == 1  # half of it is a prime as well, or a very good liar
    signs = {"x": "positive", "y": "positive", "z": "negative", "u": "any"}
    x, y, z, u = map(name, "xyzu")
    samples = Samples([x**2 - y**2 * 4, z**2 - x, u**2 - y], "xyzu", signs)
    assert samples.found
    assert samples.signed
    assert samples.more(40)
    for point in samples.points:
        assert value_at(x - y * 2, point) == 0
        assert pow(point["z"], half, PRIME) == PRIME - 1
    roots = {pow(p["u"], half, PRIME) for p in samples.points}
    assert roots == {1, PRIME - 1}  # both roots of a quantity without a sign
    assert not samples.refutes(x - y * 2)
    assert samples.refutes(x + y * 2)
    impossible = Samples([x + y], "xy", {"x": "positive", "y": "positive"})
    assert impossible.found
    assert not impossible.signed


def test_a_fraction_comes_back_from_its_remainder() -> None:
    for number in (Fraction(0), Fraction(-7, 3), Fraction(355, 113), Fraction(1, 999_983)):
        there = number.numerator * pow(number.denominator, -1, PRIME) % PRIME
        assert fraction(there) == number
    vectors = kernel([[1, 2, 3], [2, 4, 6]], 3)
    assert len(vectors) == 2
    assert all(sum(a * b for a, b in zip([1, 2, 3], v, strict=True)) % PRIME == 0 for v in vectors)


def test_the_same_question_gets_the_same_answer() -> None:
    theory = theory_of(plain("a b c d", "positive"), {"one": "a*b = c*d", "two": "c = 2*a"})
    first, second = (derive(theory, ["one", "two"], theory.read("b = d")) for _ in range(2))
    assert first == second
    assert first.verdict == "fails"
    ground = Ground(theory, ["one", "two"], theory.read("b = 2*d"))
    assert find(ground, needed(ground, 0)) is None


def test_numbers_that_could_be_no_example_are_not_looked_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``sin(t)`` is a number of its own for algebra, so what it is given is no value of it."""
    theory = theory_of(plain("t a x"), {"law": "x = a*sin(t)"}, {"r": "x = a"})
    goal = theory.results["r"].formula
    ground = Ground(theory, ["law"], goal)
    model = find(ground, needed(ground, 0))
    assert model is not None
    assert "sin(t)" in model.values
    monkeypatch.setattr("ykn.theory.search.find", lambda *_, **__: pytest.fail("looked for"))
    assert derive(theory, ["law"], goal) == Answer("not derivable", free=("sin(t)",))
    # a root is known by its square, so there an example says something and is looked for
    rooted = theory_of(plain("a x", "positive"), {"law": "x = sqrt(a)"}, {"r": "x = a"})
    with pytest.raises(pytest.fail.Exception, match="looked for"):
        derive(rooted, ["law"], rooted.results["r"].formula)
