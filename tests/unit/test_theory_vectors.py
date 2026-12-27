"""Formulas about vectors and fields (ADR-0054), against an arithmetic of their own.

Here a field is a polynomial in x, y, z and t with whole numbers in it. How it changes is worked
out on that polynomial, and an operator by its definition in a book. The theory layer reads the
same text, writes it out in components and works with names such as ``u.x_xy'``. Put in what these
are at a point, and both have to give the same number.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from fractions import Fraction

import pytest

from ykn._core.errors import SchemaError
from ykn.theory.document import Theory, loads
from ykn.theory.formulas import Formula, FormulaError, Ratio
from ykn.theory.notation import parse_expression, written
from ykn.theory.search import derive
from ykn.theory.study import Study

HEAD = 'schema = "ykn-theory/1"\ntitle = "t"\n'

# --- polynomials in x, y, z and t ---------------------------------------------------------------

Powers = tuple[int, int, int, int]
Field = dict[Powers, int]
Vector = tuple[Field, ...]


def plus(one: Field, two: Field, times: int = 1) -> Field:
    out = dict(one)
    for powers, number in two.items():
        out[powers] = out.get(powers, 0) + times * number
    return {powers: number for powers, number in out.items() if number}


def product(one: Field, two: Field) -> Field:
    out: Field = {}
    for a, m in one.items():
        for b, n in two.items():
            powers = (a[0] + b[0], a[1] + b[1], a[2] + b[2], a[3] + b[3])
            out[powers] = out.get(powers, 0) + m * n
    return {powers: number for powers, number in out.items() if number}


def change(own: Field, along: int) -> Field:
    out: Field = {}
    for powers, number in own.items():
        if powers[along]:
            less = list(powers)
            less[along] -= 1
            out[(less[0], less[1], less[2], less[3])] = number * powers[along]
    return out


def value(own: Field, at: Sequence[Fraction]) -> Fraction:
    total = Fraction(0)
    for powers, number in own.items():
        term = Fraction(number)
        for place, power in zip(at, powers, strict=True):
            term *= place**power
        total += term
    return total


def number(own: int) -> Field:
    return {(0, 0, 0, 0): own} if own else {}


def drawn(rng: random.Random, places: int, clock: bool = True) -> Field:
    """A field with a few terms up to the third power."""
    out: Field = {}
    for _ in range(rng.randint(2, 5)):
        powers = [0, 0, 0, 0]
        for _ in range(rng.randint(0, 3)):
            powers[rng.choice([*range(places), *([3] if clock else [])])] += 1
        out[(powers[0], powers[1], powers[2], powers[3])] = rng.choice((-3, -2, -1, 1, 2, 3, 5))
    return out


def summed(own: Sequence[Field]) -> Field:
    out: Field = {}
    for one in own:
        out = plus(out, one)
    return out


# --- random formulas with what they stand for ---------------------------------------------------


class Drawing:
    """Random formulas, each as text and as the polynomial that it is."""

    def __init__(self, seed: int, size: int) -> None:
        self.rng = random.Random(seed)
        self.size = size
        self.numbers = {n: drawn(self.rng, size) for n in ("f", "g")}
        self.numbers["c"] = number(self.rng.choice((-2, 3, 5)))
        self.numbers["q"] = {
            (0, 0, 0, k): self.rng.choice((-2, 1, 3)) for k in range(3)
        }  # it varies with time alone
        self.vectors = {n: tuple(drawn(self.rng, size) for _ in range(size)) for n in ("u", "v")}
        self.vectors["k"] = tuple(number(self.rng.randint(-3, 3)) for _ in range(size))
        for axis in range(size):
            powers = [0, 0, 0, 0]
            powers[axis] = 1
            self.numbers["xyz"[axis]] = {(powers[0], powers[1], powers[2], powers[3]): 1}
        self.numbers["t"] = {(0, 0, 0, 1): 1}
        self.theory = loads(self.declared())

    def declared(self) -> str:
        said = ["t = { time = true }", "c = {}", "q = { varies = true }"]
        said += [f"{n} = {{ field = true }}" for n in ("f", "g", "answer")]
        said += [f"{n} = {{ vector = {self.size}, field = true }}" for n in ("u", "v", "answers")]
        said += [f"k = {{ vector = {self.size} }}"]
        said += [f"{axis} = {{ place = true }}" for axis in "xyz"[: self.size]]
        return HEAD + "[quantities]\n" + "\n".join(said)

    def scalar(self, depth: int) -> tuple[str, Field]:
        kinds = ["name"] * 2 + ["component"]
        if depth:
            kinds += ["sum", "product", "square", "rate", "place", "dot", "div", "lap", "along"]
            kinds += ["cross", "curl"] if self.size == 2 else []
        match self.rng.choice(kinds):
            case "name":
                own = self.rng.choice(sorted(self.numbers))
                return own, self.numbers[own]
            case "component":
                own, axis = self.rng.choice("uvk"), self.rng.randrange(self.size)
                return f"{own}.{'xyz'[axis]}", self.vectors[own][axis]
            case "sum":
                (a, one), (b, two) = self.scalar(depth - 1), self.scalar(depth - 1)
                sign = self.rng.choice((1, -1))
                return f"({a} {'+' if sign > 0 else '-'} ({b}))", plus(one, two, sign)
            case "product":
                (a, one), (b, two) = self.scalar(depth - 1), self.scalar(depth - 1)
                return f"({a})*({b})", product(one, two)
            case "square":
                a, one = self.scalar(depth - 1)
                return f"({a})^2", product(one, one)
            case "rate":
                a, one = self.scalar(depth - 1)
                return f"({a})'", change(one, 3)
            case "place":
                a, one = self.scalar(depth - 1)
                axis = self.rng.randrange(self.size)
                return f"d({a}, {'xyz'[axis]})", change(one, axis)
            case "dot":
                (a, first), (b, second) = self.vector(depth - 1), self.vector(depth - 1)
                return f"dot({a}, {b})", summed(list(map(product, first, second)))
            case "div":
                a, first = self.vector(depth - 1)
                return f"div({a})", summed([change(own, i) for i, own in enumerate(first)])
            case "lap":
                a, one = self.scalar(depth - 1)
                return f"lap({a})", self._lap(one)
            case "along":
                (a, first), (b, two) = self.vector(depth - 1), self.scalar(depth - 1)
                return f"along({a}, {b})", self._along(first, two)
            case "cross":
                (a, first), (b, second) = self.vector(depth - 1), self.vector(depth - 1)
                return f"cross({a}, {b})", _minor(first, second, 0, 1)
            case _:
                a, first = self.vector(depth - 1)
                return f"curl({a})", plus(change(first[1], 0), change(first[0], 1), -1)

    def vector(self, depth: int) -> tuple[str, Vector]:
        kinds = ["name"] * 2
        if depth:
            kinds += ["sum", "scaled", "rate", "place", "grad", "lap", "along", "vec", "over"]
            kinds += ["cross", "curl"] * 2 if self.size == 3 else []
        match self.rng.choice(kinds):
            case "name":
                own = self.rng.choice("uvk")
                return own, self.vectors[own]
            case "sum":
                (a, first), (b, second) = self.vector(depth - 1), self.vector(depth - 1)
                sign = self.rng.choice((1, -1))
                each = tuple(plus(one, two, sign) for one, two in zip(first, second, strict=True))
                return f"({a} {'+' if sign > 0 else '-'} ({b}))", each
            case "scaled":
                (a, one), (b, second) = self.scalar(depth - 1), self.vector(depth - 1)
                text = f"({a})*{b}" if self.rng.random() < 0.5 else f"({b})*({a})"
                return text, tuple(product(one, own) for own in second)
            case "over":  # by a number: a quotient of polynomials is none
                b, second = self.vector(depth - 1)
                return f"-({b})/(1/4)", tuple(product(number(-4), own) for own in second)
            case "rate":
                b, second = self.vector(depth - 1)
                return f"({b})'", tuple(change(own, 3) for own in second)
            case "place":
                b, second = self.vector(depth - 1)
                axis = self.rng.randrange(self.size)
                return f"d({b}, {'xyz'[axis]})", tuple(change(own, axis) for own in second)
            case "grad":
                a, one = self.scalar(depth - 1)
                return f"grad({a})", tuple(change(one, i) for i in range(self.size))
            case "lap":
                b, second = self.vector(depth - 1)
                return f"lap({b})", tuple(map(self._lap, second))
            case "along":
                (a, first), (b, second) = self.vector(depth - 1), self.vector(depth - 1)
                return f"along({a}, {b})", tuple(self._along(first, own) for own in second)
            case "vec":
                each = [self.scalar(depth - 1) for _ in range(self.size)]
                return f"vec({', '.join(a for a, _ in each)})", tuple(own for _, own in each)
            case "cross":
                (a, first), (b, second) = self.vector(depth - 1), self.vector(depth - 1)
                around = ((1, 2), (2, 0), (0, 1))
                return f"cross({a}, {b})", tuple(_minor(first, second, i, k) for i, k in around)
            case _:
                b, second = self.vector(depth - 1)
                around = ((1, 2), (2, 0), (0, 1))
                each = tuple(
                    plus(change(second[k], i), change(second[i], k), -1) for i, k in around
                )
                return f"curl({b})", each

    def _lap(self, own: Field) -> Field:
        return summed([change(change(own, i), i) for i in range(self.size)])

    def _along(self, way: Vector, own: Field) -> Field:
        return summed([product(part, change(own, i)) for i, part in enumerate(way)])

    def met(self, name: str) -> Field:
        """The polynomial behind a name of the theory layer: ``u.x_xy'``."""
        stem = name.rstrip("'")
        base, _, along = stem.partition("_")
        vector, _, axis = base.partition(".")
        own = self.vectors[vector]["xyz".index(axis)] if axis else self.numbers[base]
        for direction in along:
            own = change(own, "xyz".index(direction))
        for _ in range(len(name) - len(stem)):
            own = change(own, 3)
        return own


def _minor(one: Vector, two: Vector, i: int, k: int) -> Field:
    return plus(product(one[i], two[k]), product(one[k], two[i]), -1)


def at(ratio: Ratio, values: Mapping[str, Fraction]) -> Fraction:
    top, bottom = (p.at(values).constant() for p in (ratio.top, ratio.bottom()))
    assert top is not None
    assert bottom
    return Fraction(top) / Fraction(bottom)


@pytest.mark.parametrize("size", [2, 3])
def test_every_operator_is_what_a_book_says(size: int) -> None:
    read, terms = 0, 0
    for seed in range(260):
        drawing = Drawing(seed, size)
        rng = drawing.rng
        text, own = drawing.scalar(3) if seed % 2 else drawing.vector(3)
        formula = drawing.theory.read(f"{'answer' if seed % 2 else 'answers'} = {text}")
        each = (own,) if isinstance(own, dict) else own
        point = [Fraction(rng.randint(-4, 4), rng.randint(1, 3)) for _ in range(4)]
        assert len(formula.each) == len(each)
        for (_, part), wanted in zip(formula.each, each, strict=True):
            names = {n for n in part.zero.names() if not n.startswith("answer")}
            values = {n: value(drawing.met(n), point) for n in names}
            values |= {n: Fraction(0) for n in part.zero.names() - names}
            assert at(part.difference, values) == -value(wanted, point), (seed, text)
            read, terms = read + 1, terms + len(names)
    assert read > 300, read
    assert terms > 2 * read, terms


def test_a_formula_is_written_as_it_was_read() -> None:
    for seed in range(200):
        drawing = Drawing(seed, 2 + seed % 2)
        text, _ = drawing.vector(3)
        said = written(parse_expression(text))
        assert written(parse_expression(said)) == said, text
        formula = drawing.theory.read(f"answers = {text}")
        again = drawing.theory.read(f"answers = {said}")
        assert [own.zero for _, own in formula.each] == [own.zero for _, own in again.each], text


# --- what follows from the definitions alone ----------------------------------------------------

SPACE = (
    HEAD
    + """
[quantities]
c = {}
t = { time = true }
x = { place = true }
y = { place = true }
z = { place = true }
f = { field = true }
g = { field = true }
h = { field = true, sign = "positive" }
A = { vector = 3, field = true }
B = { vector = 3, field = true }
C = { vector = 3, field = true }
D = { vector = 3, field = true }
r = { vector = 3, varies = true }
n = { vector = 3 }
"""
)

#: The identities on the inside cover of a textbook, and the same with one thing wrong.
IDENTITIES = [
    ("div(curl(A)) = 0", "div(curl(A)) = div(A)"),
    ("curl(grad(f)) = 0", "curl(grad(f)) = grad(f)"),
    ("curl(curl(A)) = grad(div(A)) - lap(A)", "curl(curl(A)) = grad(div(A)) + lap(A)"),
    ("div(f*A) = f*div(A) + dot(A, grad(f))", "div(f*A) = f*div(A)"),
    ("curl(f*A) = f*curl(A) + cross(grad(f), A)", "curl(f*A) = f*curl(A) + cross(A, grad(f))"),
    (
        "div(cross(A, B)) = dot(B, curl(A)) - dot(A, curl(B))",
        "div(cross(A, B)) = dot(A, curl(B)) - dot(B, curl(A))",
    ),
    (
        "grad(dot(A, B)) = along(A, B) + along(B, A) + cross(A, curl(B)) + cross(B, curl(A))",
        "grad(dot(A, B)) = along(A, B) + along(B, A)",
    ),
    (
        "curl(cross(A, B)) = A*div(B) - B*div(A) + along(B, A) - along(A, B)",
        "curl(cross(A, B)) = A*div(B) - B*div(A)",
    ),
    ("lap(f*g) = f*lap(g) + 2*dot(grad(f), grad(g)) + g*lap(f)", "lap(f*g) = f*lap(g) + g*lap(f)"),
    ("lap(f) = div(grad(f))", "lap(f) = d(f, x, x) + d(f, y, y)"),
    ("dot(vec(1, 0, 0), lap(A)) = lap(A.x)", "lap(A.x) = lap(A.y)"),
    ("cross(A, cross(B, C)) = B*dot(A, C) - C*dot(A, B)", "cross(A, cross(B, C)) = B*dot(A, C)"),
    (
        "cross(A, cross(B, C)) + cross(B, cross(C, A)) + cross(C, cross(A, B)) = 0",
        "cross(A, cross(B, C)) = cross(cross(A, B), C)",
    ),
    ("dot(A, cross(B, C)) = dot(B, cross(C, A))", "dot(A, cross(B, C)) = dot(B, cross(A, C))"),
    (
        "dot(cross(A, B), cross(C, D)) = dot(A, C)*dot(B, D) - dot(A, D)*dot(B, C)",
        "dot(cross(A, B), cross(C, D)) = dot(A, C)*dot(B, D)",
    ),
    (
        "norm(cross(A, B))^2 = dot(A, A)*dot(B, B) - dot(A, B)^2",
        "norm(cross(A, B)) = norm(A)*norm(B)",
    ),
    ("norm(A)*norm(A)' = dot(A, A')", "norm(A)' = norm(A')"),
    ("(cross(r, r'))' = cross(r, r'')", "(cross(r, r'))' = cross(r', r'')"),
    ("n' = 0", "r' = 0"),
    ("d(f', x) = d(f, x)'", "d(f', x) = d(f, x)"),
    ("d(f, y, x) = f_xy", "d(f, y, x) = f_xx"),
    ("f_xyz' = d(d(d(f', z), x), y)", "f_xyz' = d(d(f', z), x)"),
    ("d(sqrt(h), x) = h_x/(2*sqrt(h))", "d(sqrt(h), x) = h_x/sqrt(h)"),
    ("grad(exp(f*g)) = exp(f*g)*(f*grad(g) + g*grad(f))", "grad(exp(f*g)) = exp(f*g)*grad(f)"),
    ("grad(x*y + z^2) = vec(y, x, 2*z)", "grad(x*y + z^2) = vec(x, y, 2*z)"),
    ("div(vec(x, y, z)) = 3", "div(vec(x, y, z)) = 1"),
    ("curl(cross(n, vec(x, y, z))) = 2*n", "curl(cross(n, vec(x, y, z))) = n"),
    ("(x*t)' = x", "(x*t)' = t"),
    ("d(x*t^2, x) = t^2", "d(x*t^2, x) = 2*t"),
    ("d(sin(c*x - t), x) = -c*sin(c*x - t)'", "d(sin(c*x - t), x) = sin(c*x - t)'"),
    ("lap(1/norm(vec(x, y, z))) = 0", "lap(norm(vec(x, y, z))) = 0"),
    (
        "div(vec(x, y, z)/norm(vec(x, y, z))^3) = 0",
        "div(vec(x, y, z)/norm(vec(x, y, z))^2) = 0",
    ),
]


@pytest.fixture(scope="module")
def space() -> Theory:
    return loads(SPACE)


@pytest.mark.parametrize("true", [true for true, _ in IDENTITIES])
def test_identities_of_vectors_follow_from_nothing(space: Theory, true: str) -> None:
    assert derive(space, (), space.read(true)).verdict == "derived"


@pytest.mark.parametrize("wrong", [wrong for _, wrong in IDENTITIES])
def test_a_wrong_identity_is_not_derived(space: Theory, wrong: str) -> None:
    assert derive(space, (), space.read(wrong)).verdict in ("fails", "not derivable")


def test_in_a_plane_cross_and_curl_are_numbers() -> None:
    plane = loads(
        HEAD
        + """
[quantities]
f = { field = true }
A = { vector = 2, field = true }
B = { vector = 2, field = true }
"""
    )
    for text in (
        "cross(A, B) = A.x*B.y - A.y*B.x",
        "curl(A) = A.y_x - A.x_y",
        "curl(grad(f)) = 0",
        "lap(f) = f_xx + f_yy",
        "cross(A, B)^2 + dot(A, B)^2 = dot(A, A)*dot(B, B)",
        "vec(f_x, f_y) = grad(f)",
        "along(A, B) = vec(dot(A, grad(B.x)), dot(A, grad(B.y)))",
    ):
        assert derive(plane, (), plane.read(text)), text
    with pytest.raises(SchemaError, match="added to a vector"):
        plane.read("A + curl(A) = 0")
    with pytest.raises(SchemaError, match="vec\\(\\) takes 2 components here, not 3"):
        plane.read("A = vec(1, 0, 0)")


# --- what is no formula, and what is no theory --------------------------------------------------

WRONG = [
    ("A + f = 0", "a number cannot be added to a vector"),
    ("f - A = 0", "a number cannot be taken from a vector"),
    ("A*B = 0", "the product of two vectors is dot(a, b) or cross(a, b)"),
    ("f = f/A", "nothing can be divided by a vector"),
    ("A^2 = 1", "the square of a vector is dot(a, a)"),
    ("sin(A) = 0", "sin() takes a number, not a vector"),
    ("dot(A, f) = 0", "dot() takes a vector"),
    ("div(f) = 0", "div() takes a vector"),
    ("grad(A) = 0", "grad() takes a number, not a vector"),
    ("norm(f) = 1", "norm() takes a vector"),
    ("along(f, A) = 0", "along() takes a vector"),
    ("dot(A) = 0", "dot() takes 2, not 1"),
    ("vec(1) = A", "vec() takes 2 or 3, not 1"),
    ("vec(1, 2) = A", "vec() takes 3 components here, not 2"),
    ("vec(A, 1, 2) = A", "vec() takes a number, not a vector"),
    ("A > 0", "of vectors only that they are equal can be said"),
    ("A != B", "of vectors only that they are equal can be said"),
    ("A = f", "a vector is compared with a number"),
    ("d(f) = 0", "d(f, x) is how f changes along x, y or z"),
    ("d(f, t) = 0", "how it changes with time is f'"),
    ("d(f, x + y) = 0", "d(f, x) is how f changes along x, y or z"),
    ("f_xw = 0", "'f_xw' is not among the quantities"),
    ("A.w = 0", "cannot read '.w = 0'"),
    ("q.x = 0", "'q.x' is not among the quantities"),
    ("f(x) = 0", "'f' is no function here"),
    ("d(f_xxxx, y, y, y, y, z) = 0", "more than 8 changes with the place of 'f'"),
    ("f_xxxxxxxxx = 0", "more than 8 changes with the place"),
]


@pytest.mark.parametrize(("text", "said"), WRONG)
def test_what_is_no_formula_about_vectors_says_why(space: Theory, text: str, said: str) -> None:
    with pytest.raises(SchemaError) as caught:
        space.read(text)
    assert said in str(caught.value)


def quantities(text: str, more: str = "") -> str:
    return f"{HEAD}[quantities]\n{text}\n{more}"


def assumed(quantity: str, says: str, basis: str = "definition") -> str:
    """A theory with one assumption."""
    return quantities(quantity, f'[assumptions.a]\nsays = "{says}"\nbasis = "{basis}"')


BAD_THEORIES = [
    (quantities("r = { vector = 4 }"), "quantities.r.vector"),
    (quantities("r = { vector = 1 }"), "quantities.r.vector"),
    (quantities('r = { vector = "3" }'), "quantities.r.vector"),
    (quantities("r = { vector = 3 }\ns = { vector = 2 }"), "all vectors of a theory have 2"),
    (quantities('r = { vector = 3, sign = "positive" }'), "is said of a number, not of a vector"),
    (quantities("r = { vector = 3, time = true }"), "is said of a number, not of a vector"),
    (quantities("r = { vector = 3, between = [0, 1] }"), "is said of a number, not of a vector"),
    (quantities("q = { place = true }"), "a place is called x, y or z"),
    (quantities("x = { place = true, varies = true }"), "does not depend on anything"),
    (quantities("x = {}\nu = { field = true }"), "x is a place and needs place = true"),
    (quantities("u = { field = true }\nu_x = {}"), "the name of how u changes along x"),
    (assumed("u = { field = true }\nv = { varies = true }", "v = u^2"), "it needs field = true"),
    (assumed("x = { place = true }\nv = {}", "v = 2*x"), "it needs field = true"),
    (
        assumed("r = { vector = 3, varies = true }\nh = { vector = 3 }", "h = cross(r, r')"),
        "h changes with time, so it needs varies = true",
    ),
    (assumed("r = { vector = 3 }", "r = 2*r"), "r is defined by itself"),
    (assumed("r = { vector = 3 }", "r = r.x*vec(1, 0, 0)"), "r is defined by itself"),
    (assumed("r = { vector = 3 }", "r = r", "law"), "both sides are the same expression"),
    (assumed("e = { vector = 3 }", "e*0 = e", "truncation"), "drops a product of small things"),
]


@pytest.mark.parametrize(("text", "said"), BAD_THEORIES)
def test_what_is_no_theory_about_vectors_says_why(text: str, said: str) -> None:
    with pytest.raises(SchemaError) as caught:
        loads(text)
    assert said in str(caught.value)


@pytest.mark.parametrize("name", ["norm", "div", "lap", "along", "vec", "dot", "d", "grad"])
def test_a_quantity_may_still_be_called_like_an_operator(name: str) -> None:
    """Theories that were written before there were vectors are read as they were."""
    theory = loads(quantities(f"{name} = {{}}\nother = {{}}"))
    formula: Formula = theory.read(f"{name}*{name} = other/{name}")
    assert formula.zero.names() == {name, "other"}


@pytest.mark.parametrize("given", ["3", "true"])
def test_a_vector_has_three_components_unless_it_says_two(given: str) -> None:
    theory = loads(quantities(f"r = {{ vector = {given}, unit = 'm' }}"))
    assert list(theory.quantities) == ["r.x", "r.y", "r.z"]
    assert theory.vectors["r"].unit == theory.quantities["r.y"].unit == "m"


def test_a_vector_that_is_wrong_in_one_component_is_wrong(space: Theory) -> None:
    study = Study(space.extended(results=[("near", "vec(A.x, A.y, A.z) = vec(A.x, B.y, A.z)", ())]))
    answer = study.frontier("near").whole
    assert answer.verdict == "fails"
    assert answer.model is not None
    assert answer.model.values["A.y"] != answer.model.values["B.y"]


def test_an_expression_that_is_a_vector_is_no_number(space: Theory) -> None:
    with pytest.raises((SchemaError, FormulaError), match=r"is a vector; name one component"):
        space.expression("A")
