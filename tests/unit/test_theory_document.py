"""Theory files: what is read, and what is refused with a place and a reason (ADR-0045)."""

from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path

import pytest

from ykn._core.errors import SchemaError
from ykn.theory.document import BASES, STARTER, SUFFIX, load, loads

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples" / "theories"

PLAIN = """
schema = "ykn-theory/1"
title = "Motion"
about = "A small one."

[quantities]
x = { means = "place", unit = "m", varies = true, measured = true }
v = { unit = "m/s", varies = true }
a = { unit = "m/s^2", between = [1, 2.5] }
t = { unit = "s", time = true }
m = { sign = "positive" }

[assumptions.speed]
says = "v = x'"
basis = "definition"

[assumptions.even]
says = "v' = a"
basis = "idealization"
means = "even acceleration"
source = "nobody"
note = "motion.even@2"
condition = "A.even_push"
off_by = 0.01

[assumptions.uneven]
says = "v' = 2*a"
basis = "condition"
instead_of = "even"

[results.second]
says = "x'' = a"
means = "twice"
using = ["speed", "even"]
note = "motion.second@1"

[results.square]
says = "v^2 >= 0"
because = "v^2"
"""


def test_a_theory_is_read_as_it_was_written() -> None:
    theory = loads(PLAIN)
    assert theory.title == "Motion"
    assert theory.quantities["a"].between == (Fraction(1), Fraction(5, 2))
    assert theory.quantities["x"].varies
    assert theory.quantities["x"].measured
    even = theory.assumptions["even"]
    assert (even.basis, even.means, even.off_by) == (
        "idealization",
        "even acceleration",
        Fraction(1, 100),
    )
    assert (even.note, even.condition) == ("motion.even@2", "A.even_push")
    assert theory.assumptions["speed"].fixed
    assert theory.in_force() == ("speed", "even")
    assert theory.results["second"].using == ("speed", "even")
    assert theory.results["square"].because == "v^2"
    wider = theory.plus("more", "a = 2")
    assert wider.in_force() == ("speed", "even", "more")
    assert wider.assumptions["more"].basis == "hypothesis"
    assert "more" not in theory.assumptions


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ('schema = "ykn-theory/1"', 'schema = "ykn-theory/2"', "schema: 'ykn-theory/2' is not"),
        ('title = "Motion"', "", "title: a text"),
        ('title = "Motion"', 'title = " "', "title: a text"),
        ('about = "A small one."', "aboat = 'x'", "unknown key 'aboat'; did you mean 'about'?"),
        ("varies = true, measured = true", "varies = 1", "quantities.x.varies: is true or false"),
        ('sign = "positive"', 'sign = "plus"', "quantities.m.sign: 'plus' is not one of"),
        ("between = [1, 2.5]", "between = [3, 1]", "quantities.a.between"),
        ("between = [1, 2.5]", "between = [1]", "quantities.a.between"),
        ("between = [1, 2.5]", "between = [1, inf]", "is a finite number"),
        ('sign = "positive"', 'sign = "positive", between = [0, 1]', "the quantity is positive"),
        ('t = { unit = "s", time = true }', "t = {time = true}\ns = {time = true}", "both be the"),
        ("m = {", "1m = {", "quantities"),
        ("m = {", "sin = {", "quantities"),
        ("[assumptions.even]", "[assumptions.Even]", "assumptions"),
        ('says = "v\' = a"', 'says = "v\' = "', "assumptions.even.says: expected"),
        ('says = "v\' = a"', 'says = "v\' = b"', "'b' is not among the quantities"),
        ('says = "v\' = a"', 'says = "a = a"', "says nothing"),
        ('basis = "idealization"', "", "assumptions.even.basis: is one of law,"),
        ('basis = "idealization"', 'basis = "wish"', "'wish' is not one of law,"),
        ("off_by = 0.01", "off_by = -1", "off_by: is a distance"),
        ("off_by = 0.01", 'off_by = "1"', "off_by: is a finite number"),
        ('note = "motion.even@2"', 'note = "motion.even"', "names a note with its revision"),
        ('note = "motion.even@2"', 'note = "Even@2"', "names a note with its revision"),
        ('condition = "A.even_push"', 'condition = "even"', "'A.' for an assumption"),
        ('instead_of = "even"', 'instead_of = "odd"', "names an assumption that is in force"),
        ('instead_of = "even"', 'instead_of = "uneven"', "names an assumption that is in force"),
        ('instead_of = "even"', 'instead_of = "speed"', "a definition has no other choice"),
        ('using = ["speed", "even"]', 'using = ["sped"]', "did you mean 'speed'?"),
        ('using = ["speed", "even"]', 'using = ["square"]', "square comes later"),
        ('using = ["speed", "even"]', 'using = "even"', "results.second.using"),
        ('because = "v^2"', 'because = "v^2 = 0"', "results.square.because"),
        ('says = "v^2 >= 0"', 'says = "v^2 = 0"', "because: shows the sign of an inequality"),
        ("[results.second]", "[results.even]", "even is an assumption and a result"),
        ('says = "v = x\'"', 'says = "2*v = x\'"', "a definition reads: new name = expression"),
        ('says = "v = x\'"', 'says = "v = v\'"', "v is defined by itself"),
        ('says = "v = x\'"', 'says = "a = x\'"', "a changes with time, so it needs varies"),
        ('says = "v = x\'"', 'says = "m = a"', "that m is positive does not show"),
    ],
)
def test_a_mistake_is_said_with_its_place(old: str, new: str, said: str) -> None:
    assert old in PLAIN
    with pytest.raises(SchemaError) as raised:
        loads(PLAIN.replace(old, new, 1), "own.theory.toml")
    assert said in str(raised.value)
    assert "own.theory.toml" in str(raised.value)


def test_two_definitions_of_one_quantity_are_an_assumption() -> None:
    more = '\n[assumptions.again]\nsays = "v = a*t"\nbasis = "definition"\n'
    with pytest.raises(SchemaError, match="already has a meaning from speed"):
        loads(PLAIN + more)
    circle = """
schema = "ykn-theory/1"
title = "t"
[quantities]
p = {}
q = {}
[assumptions.one]
says = "p = q + 1"
basis = "definition"
[assumptions.two]
says = "q = p - 1"
basis = "definition"
"""
    with pytest.raises(SchemaError, match="definitions in a circle"):
        loads(circle)


@pytest.mark.parametrize(
    "says", ["a = 0", "a^2 = 1", "a^2 + a^3 = 0", "a^2 > 0", "a^2/m = 0", "sin(a)^2 = 0"]
)
def test_a_truncation_drops_one_product(says: str) -> None:
    more = f'\n[assumptions.small]\nsays = "{says}"\nbasis = "truncation"\n'
    with pytest.raises(SchemaError, match="a truncation drops a product of small things"):
        loads(PLAIN + more)
    fine = more.replace(says, "a^2*x = 0")
    theory = loads(PLAIN + fine)
    assert theory.dropping(theory.in_force()) == {"small"}
    assert theory.dropped(["small", "even"]) == [(("a", 2), ("x", 1))]
    with pytest.raises(SchemaError, match="has the size of the dropped product"):
        loads(PLAIN + fine + "off_by = 1\n")


def test_what_holds_at_one_moment_says_so() -> None:
    theory = loads(PLAIN)
    assert theory.momentary == frozenset()
    once = PLAIN.replace('basis = "idealization"', 'basis = "idealization"\nmomentary = true')
    theory = loads(once)
    # what may rest on it may hold at that moment only
    assert theory.momentary == {"even", "second", "square"}
    without = once.replace('using = ["speed", "even"]', 'using = ["speed"]')
    assert loads(without).momentary == {"even", "square"}
    later = '\n[results.last]\nsays = "x > 1"\nusing = ["second"]\n'
    assert loads(once + later).momentary == {"even", "second", "square", "last"}
    for own, said in {
        'says = "x = 1"\nbasis = "definition"': "a definition holds at all times",
        'says = "x^2 = 0"\nbasis = "truncation"': "a truncation holds at all times",
        'says = "m = 1"\nbasis = "condition"': "nothing in it changes with time",
    }.items():
        with pytest.raises(SchemaError, match=said):
            loads(f"{PLAIN}\n[assumptions.more]\n{own}\nmomentary = true\n")
    loads(f'{PLAIN}\n[assumptions.more]\nsays = "t = 3"\nbasis = "condition"\nmomentary = true\n')


def test_what_cannot_be_read_is_said(tmp_path: Path) -> None:
    path = tmp_path / f"own{SUFFIX}"
    # what follows the name are the words of the system; Windows has others
    with pytest.raises(SchemaError, match=rf"{re.escape(path.name)}: \w+ \w+"):
        load(path)
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(SchemaError, match="is not UTF-8 text"):
        load(path)
    path.write_text("[quantities\n", encoding="utf-8")
    with pytest.raises(SchemaError, match=re.escape(path.name)):
        load(path)
    path.write_text("a = " + "[" * 5000, encoding="utf-8")
    with pytest.raises(SchemaError):
        load(path)
    path.write_text("#" * 600_000, encoding="utf-8")
    with pytest.raises(SchemaError) as raised:
        load(path)
    assert raised.value.code == "SE1003"
    many = "\n".join(f"q{i} = {{}}" for i in range(300))
    with pytest.raises(SchemaError, match="200"):
        loads(f'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\n{many}\n')


def test_the_examples_and_the_starter_are_read() -> None:
    files = sorted(EXAMPLES.glob(f"*{SUFFIX}"))
    assert len(files) >= 5
    used = set()
    for path in files:
        theory = load(path)
        assert theory.results
        assert all(q.means for q in theory.quantities.values()), path.name
        assert all(r.means for r in theory.results.values()), path.name
        assert all(a.means for a in theory.assumptions.values() if not a.fixed), path.name
        used |= {a.basis for a in theory.assumptions.values()}
    assert used <= BASES.keys()
    assert loads(STARTER).results


def test_a_definition_that_mentions_time_changes_with_it() -> None:
    text = (
        'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\ng = {{}}\nt = {{ time = true }}\n'
        'v = {{ {} }}\n[assumptions.new]\nsays = "v = g*t"\nbasis = "definition"\n'
    )
    assert loads(text.format("varies = true")).in_force() == ("new",)
    with pytest.raises(SchemaError, match="v changes with time, so it needs varies = true"):
        loads(text.format(""))


def test_the_sign_of_a_definition_shows_in_a_root() -> None:
    text = (
        'schema = "ykn-theory/1"\ntitle = "t"\n[quantities]\nx = {{ sign = "{}" }}\n'
        'r = {{ sign = "positive" }}\n[assumptions.new]\nsays = "r = 2*sqrt(x)"\n'
        'basis = "definition"\n'
    )
    assert loads(text.format("positive")).in_force() == ("new",)
    with pytest.raises(SchemaError, match="r is positive does not show"):
        loads(text.format("nonnegative"))


@pytest.mark.parametrize(
    ("path", "head"), [("adoption/03_theories.md", "Anahtar"), ("docs/theories.md", "Key")]
)
def test_the_guide_explains_every_key(path: str, head: str) -> None:
    guide = (ROOT / path).read_text(encoding="utf-8")
    tables = [part.partition("\n## ")[0] for part in guide.split(f"| {head} |")[1:]]
    places = ("quantities.x", "assumptions.one", "results.one", "code.one")
    for table, place in zip(tables, places, strict=True):
        with pytest.raises(SchemaError) as caught:
            loads(f'schema = "ykn-theory/1"\ntitle = "t"\n[{place}]\nzzzzzz = 1\n')
        known = set(str(caught.value).partition("known: ")[2].split(", "))
        cells = [row.split("|")[1] for row in table.splitlines() if row.startswith("| `")]
        assert {key for cell in cells for key in re.findall(r"`(\w+)`", cell)} == known
