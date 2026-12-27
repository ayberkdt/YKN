"""A theory as a page for people: what it says, and that it stays a page (ADR-0045)."""

from __future__ import annotations

import re
from functools import cache
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import pytest

from ykn.reporting import mathml
from ykn.reporting.theory import Study
from ykn.reporting.theory_page import theory_page
from ykn.theory.document import STARTER, load, loads
from ykn.theory.formulas import Reader

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"
VOID = {"meta", "br", "hr", "img", "input", "link"}


class Reading(HTMLParser):
    """The words of a page, and whether its tags close in order."""

    def __init__(self) -> None:
        super().__init__()
        self.open: list[str] = []
        self.words: list[str] = []
        self.tags: list[str] = []
        self.attributes: list[tuple[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attributes += attrs
        if tag not in VOID:
            self.open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag not in VOID:
            assert self.open.pop() == tag

    def handle_data(self, data: str) -> None:
        if self.open and self.open[-1] != "style":
            self.words.append(data)


@cache
def page_of(name: str) -> str:
    return theory_page(Study(load(EXAMPLES / f"{name}.theory.toml")))


def read(page: str) -> Reading:
    reading = Reading()
    reading.feed(page)
    assert reading.open == []
    return reading


@pytest.mark.parametrize(
    "name", sorted(p.name.partition(".")[0] for p in EXAMPLES.glob("*.theory.toml"))
)
def test_a_page_says_what_holds_and_as_long_as_what(name: str) -> None:
    theory = load(EXAMPLES / f"{name}.theory.toml")
    page = page_of(name)
    reading = read(page)
    text = " ".join(" ".join(reading.words).split())
    assert theory.title in text
    for result in theory.results.values():
        assert result.means[1:] in text
        assert f'alttext="{escape(result.formula.text)}"' in page.replace("&#39;", "&#x27;")
    assert "as long as" in text
    assert "Otherwise" in text
    assert "script" not in reading.tags
    assert not [v for k, v in reading.attributes if k in ("src", "href")]
    assert not re.search(r"[*^]", text)  # formulas are set, not typed


def test_the_same_theory_gives_the_same_page() -> None:
    assert theory_page(Study(load(EXAMPLES / "two_bodies.theory.toml"))) == page_of("two_bodies")


def test_a_small_power_is_shown_as_dropped() -> None:
    page = page_of("near_circle")
    assert "What that leaves out" in page
    assert "\u2248" in page
    assert "The two sides of the result differ by exactly" in page


def test_a_long_expression_does_not_push_the_page_wider() -> None:
    page = page_of("near_circle")
    for sentence in re.findall(r"<p[ >].*?</p>", page):
        texts = re.findall(r'alttext="([^"]*)"', sentence)
        assert all(len(text) <= 60 for text in texts), texts
    assert page.count('class="formula"') > 8


def test_a_long_sum_has_a_line_for_each_term() -> None:
    text = "a*x - b*(a - x)/m1 + 2*r_max"
    line = str(mathml.vanishing(text, 200))
    assert line.count("<mtr>") == 0
    assert line.endswith("<mo>=</mo><mn>0</mn></mrow></math>")
    lines = re.findall(r"<mtr>.*?</mtr>", str(mathml.vanishing(text, 20)))
    assert len(lines) == 3
    assert ">=<" not in lines[0]
    assert lines[1].startswith('<mtr><mtd><mrow><mo form="infix">\u2212</mo>')
    assert lines[2].startswith('<mtr><mtd><mrow><mo form="infix">+</mo>')
    assert lines[2].endswith("<mo>=</mo><mn>0</mn></mrow></mtd></mtr>")
    for most in (20, 200):
        assert f'alttext="{text} = 0"' in str(mathml.vanishing(text, most))
    assert str(mathml.vanishing("a*x*b*m1*r_max*a*b", 3)).count("<mtr>") == 0


def test_the_words_of_a_project_stay_words() -> None:
    evil = "<script>alert('x')</script><img src=x onerror=y>"
    text = STARTER.replace("A stone that falls", evil).replace(
        "nothing but gravity acts on the stone; no air", evil
    )
    page = theory_page(Study(loads(text)))
    reading = read(page)
    assert "script" not in reading.tags
    assert "img" not in reading.tags
    assert "&lt;script&gt;" in page


def test_a_result_that_does_not_follow() -> None:
    wrong = STARTER.replace("(v^2/2 + g*h)' = 0", "(v^2/2 - g*h)' = 0")
    text = " ".join(read(theory_page(Study(loads(wrong)))).words)
    assert "This does not follow from the assumptions." in text
    assert "For example," in text
    both = STARTER + '\n[assumptions.other]\nsays = "g = -1"\nbasis = "condition"\n'
    text = " ".join(read(theory_page(Study(loads(both)))).words)
    assert "cannot hold" in text or "contradict each other" in text


def test_formulas_as_a_book_sets_them() -> None:
    names = ("x", "m1", "omega", "Delta_v", "r_max", "x'", "a", "b")
    reader = Reader({n: "any" for n in names if "'" not in n}, varying=("x",))

    def setting(text: str) -> str:
        return str(mathml.formula(reader.read(text)))

    assert "<msub><mi>m</mi><mn>1</mn></msub>" in setting("m1 = 1")
    assert "<msubsup><mi>m</mi><mn>1</mn><mn>2</mn></msubsup>" in setting("m1^2 = 1")
    assert "<mi>\u03c9</mi>" in setting("omega = 1")
    assert "<msub><mi>\u0394</mi><mi>v</mi></msub>" in setting("Delta_v = 1")
    assert "<mover" in setting("x' = 1")
    assert "<mfrac><mi>a</mi><mi>b</mi></mfrac>" in setting("a/b = 1")
    assert "<msqrt>" in setting("sqrt(a) = b")
    assert "\u2265" in setting("a >= b")
    assert setting("a - (b - x) = 1").count(">(<") == 1
    assert setting("(a + b)*x = 1").count(">(<") == 1
    assert setting("a + b*x = 1").count(">(<") == 0
    assert setting("(a/b)^2 = 1").count(">(<") == 1
    assert "\u00d7" in setting("a = 6.67e-11")
    assert setting("a = 2*3").count("\u22c5") == 1
    assert "about" in str(mathml.equal("a", "sqrt(2) (about 1.414)"))


def plain(own: object) -> str:
    """What is left of the markup of a formula for the eye: its letters and signs."""

    def seen(part: ElementTree.Element) -> str:
        inner = [seen(child) for child in part]
        return "/".join(inner) if part.tag == "mfrac" else (part.text or "") + "".join(inner)

    return re.sub("[\u2061\u2062]", "", seen(ElementTree.fromstring(f"<r>{own}</r>")))


def test_vectors_and_fields_as_a_book_sets_them() -> None:
    theory = load(EXAMPLES / "maxwell.theory.toml")
    letters = mathml.Setter(theory.vectors, partial=True)

    def setting(text: str) -> str:
        return plain(letters.formula(theory.read(text)))

    bold_e, bold_b, bold_j = "\U0001d404", "\U0001d401", "\U0001d409"
    for text, said in {
        "div(E) = rho/eps": f"\u2207\u22c5{bold_e}=\u03c1/\u03b5",
        "curl(E) = -B'": f"\u2207\u00d7{bold_e}=\u2212{bold_b}\u02d9",
        "S = cross(E, B)/mu": f"\U0001d412={bold_e}\u00d7{bold_b}/\u03bc",
        "lap(E) = mu*J'": f"\u22072{bold_e}=\u03bc{bold_j}\u02d9",
        "along(E, B) = 0": f"({bold_e}\u22c5\u2207){bold_b}=0",
        "norm(E) = 0": f"|{bold_e}|=0",
        "grad(rho) = vec(1, 0, 0)": "\u2207\u03c1=(1,0,0)",
        "E.x = 0": "Ex=0",
        "E.x_y' = 0": "\u2202yE\u02d9x=0",
        "u_xy = 0": "uxy=0",
        "d(rho*u, x) = 0": "\u2202/\u2202x(\u03c1u)=0",
        "d(rho, x) = 0": "\u2202x\u03c1=0",
        "(rho*u)' = 0": "\u2202/\u2202t(\u03c1u)=0",
        "dot(J, E)^2 = 1": f"({bold_j}\u22c5{bold_e})2=1",
    }.items():
        assert setting(text) == said, text
    assert "<mi>x</mi><mi>y</mi>" in str(letters.formula(theory.read("u_xy = 0")))
    # without fields a rate has a straight d, and what is no vector is not bold
    reader = Reader({"a": "any", "E": "any"}, varying=("a", "E"))
    assert plain(mathml.formula(reader.read("(a*E)' = 0"))) == "d/dt(aE)=0"


def test_a_long_result_is_written_in_lines() -> None:
    theory = load(EXAMPLES / "maxwell.theory.toml")
    letters = mathml.Setter(theory.vectors, partial=True)
    own = theory.results["momentum"].formula
    lines = re.findall(r"<mtr>.*?</mtr>", str(letters.formula(own, alone=True, most=90)))
    assert len(lines) == 3
    assert "=" not in plain(lines[0])
    assert plain(lines[1]).startswith("=\u03b5(")
    assert plain(lines[2]) == "\u2212\u2207u"
    whole = str(letters.formula(own, alone=True))
    assert "<mtr>" not in whole
    assert plain("".join(lines)) == plain(whole)
    # a short left side keeps the first line of the right one beside it
    sum_ = "S.x = " + " + ".join(["E.y*B.z/mu"] * 12)
    first, *_ = re.findall(r"<mtr>.*?</mtr>", str(letters.formula(theory.read(sum_), most=60)))
    assert plain(first).startswith("Sx=EyBz/\u03bc+")
    # a difference in brackets keeps them
    reader = Reader(dict.fromkeys("abc", "any"))
    formula = reader.read("a*b*c*a*b*c - (a - b) + c = a - (b + c)")
    assert plain(mathml.formula(formula, alone=True, most=12)) == plain(mathml.formula(formula))
