"""The words and formulas of the page for people (ADR-0030).

A formula may look different on the page and must not mean anything else. The test of that builds
random formulas as code writes them, reads the typeset form back with a small reader written here
and compares the values.
"""

# ruff: noqa: RUF001 (the signs of typeset formulas)
from __future__ import annotations

import html
import random
import re
from fractions import Fraction
from typing import Any

import pytest

from ykn._core.enums import EvidenceKind
from ykn.reporting import page_style
from ykn.reporting.markup import Html, code, join, raw, tag
from ykn.reporting.wording import (
    KINDS,
    as_written,
    asked,
    begun,
    either,
    kind,
    nth,
    places,
    region,
    shows,
    some,
    typeset,
    value,
    where,
)

NB, THIN = "\u00a0", "\u202f"


# --- markup ------------------------------------------------------------------------------------


def test_text_becomes_no_markup_and_hides_nothing() -> None:
    assert raw("<b> & \"x\" 'y'") == "&lt;b&gt; &amp; \"x\" 'y'"
    assert raw("a\x1b[31mb\u202ec\ud800") == r"a\x1b[31mb\u202ec\ud800"
    assert raw(Html("<b>")) == "<b>"
    assert join(["<", Html("<i/>")], " & ") == "&lt; & <i/>"
    assert tag("p", "<", None, code(">"), class_='a"b', id=None) == (
        '<p class="a&quot;b">&lt;<code>&gt;</code></p>'
    )
    assert isinstance(tag("p"), Html)


# --- formulas ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("written", "drawn"),
    [
        ("|error| <= (b - a)^3 / (12 n^2) max |f''|", "|error| ≤ (b_−_a)^3 / (12_n^2) max |f″|"),
        ("x >= 0, y != 1 and 1<=n<=3", "x ≥ 0, y ≠ 1 and 1≤n≤3"),
        ("to within 1e-12.", "to within 10^−12."),
        ("1.0e-6, 1e06 and 2.5e+3 m/s^2", "10^−6, 10^6 and 2.5 × 10^3_m/s^2"),
        ("0.5 * da + 0.2 m", "0.5 × da + 0.2_m"),
        ("dr - 0.5*da <= 0.2", "dr_−_0.5_da ≤ 0.2"),
        ("the bound 2*(n - 1)", "the bound 2_(n_−_1)"),
        ("m^-2 and x' = -y, f(-2)", "m^−2 and x′ = −y, f(−2)"),
        ("h ** 2 + 2**-3", "h^2 + 2^−3"),
        ("10 +/- 0.5 %", "10 ± 0.5_%"),
        ("gamma - 1, 4 - pi and max - min", "gamma_−_1, 4_−_pi and max - min"),
        # An exponent that is not whole stays as it is written: x to the power of 0.5 is not x^0 .5.
        ("x^0.5, 2^(n-1), 2^k and x**1.5", None),
        ("a product 2*a*b and x**k", None),
        # A number and its factor, or its power of ten, are no divisor of two parts.
        ("1 / 2*x, 1/2*x, 9.37 / 4e3 and 1/4e-3", None),
        ("1/n^-2*x", "1/n^−2*x"),
        ("x / 1e3 and 1e-3*x", "x / 10^3 and 10^−3*x"),
        ("1e3^2, 1e3 ** 2 and 2e3**2", "1e3^2, 1e3^2 and 2e3^2"),
        # No formulas: words, dates, names, ranges, options, code.
        ("the first case - see below", None),
        (
            "2024-12-24, A-1, pkg-2.x, run --all, <= is a sign",
            "2024-12-24, A-1, pkg-2.x, run --all, ≤ is a sign",
        ),
        ("version 1.2e3x, 0x1e5, case_1e5", None),
        ("from 0 to 3 of the 4 and 5 in all", None),
        ("message 'n fails: P' and mode 'a'", None),  # closing quotes, no derivatives
        ("Student's t and don't", None),
        ("a <=> b, x => y, a <== b", None),
    ],
)
def test_a_formula_is_set_as_people_write_it(written: str, drawn: str | None) -> None:
    shown = re.sub(r"<sup>(.*?)</sup>", r"^\1", typeset(written)).replace(NB, "_")
    assert html.unescape(shown) == (written if drawn is None else drawn)
    rows = as_written(written)
    assert rows == ([] if drawn is None else [("As written", written)])


def test_a_space_that_does_not_break_is_no_change() -> None:
    assert typeset("at 180 K") == f"at 180{NB}K"
    assert as_written("at 180 K") == []


def _formula(rng: random.Random, depth: int) -> str:
    """A formula as code writes it."""
    if depth == 0:
        return rng.choice(
            [
                str(rng.randint(0, 30)),
                f"{rng.randint(0, 9)}.{rng.randint(0, 99)}",
                f"{rng.randint(1, 9)}e{rng.choice(['', '-', '+', '-0'])}{rng.randint(1, 6)}",
                rng.choice(["x", "y", "da", "r0", "eps", "gamma"]),
                f"{rng.randint(2, 9)}*{rng.choice(['x', 'da', '(y + 1)'])}",
            ]
        )
    left, right = _formula(rng, depth - 1), _formula(rng, depth - 1)
    form = rng.randrange(8)
    if form == 0:
        power = rng.choice(["^2", "^3", "^-1", " ** 2", "**3", "**-2"])
        return f"({left}){power}"
    if form == 1:
        return f"(-{rng.choice(['x', '2', 'gamma'])} + {right})"
    if form == 2:  # without spaces and parentheses
        return f"{left}{rng.choice('+-*/')}{right}"
    return f"({left} {rng.choice(['+', '-', '*', '/'])} {right})"


def _beside(text: str) -> str:
    """A number and the factor beside it: people take that product first, 1 / 2 x is 1 / (2 x)."""
    while found := re.search(rf"([\d.]+){NB}(?:[A-Za-z]\w*|(?=\())", text):
        end = found.end()
        depth = 0
        while text[end : end + 1] == "(" or depth:
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        product = text[found.start() : end].replace(NB, "*", 1)
        text = f"{text[: found.start()]}({product}){text[end:]}"
    return text


#: What stands on the page, as Python reads it.
_READ = (
    (r"<sup>(.*?)</sup>", r"**(\1)"),
    ("\N{MINUS SIGN}", "-"),
    ("\N{MULTIPLICATION SIGN}", "*"),
    (NB, " "),
    (r"\^(-?\d+)", r"**(\1)"),
    (r"(?<![\w.])(\d+(?:\.\d+)?(?:e[-+]?\d+)?)", r"F('\1')"),
)


def _value(text: str) -> Fraction | None:
    names = {"x": 3, "y": -2, "da": "0.7", "r0": 11, "eps": "0.001", "gamma": "1.4"}
    known = {name: Fraction(number) for name, number in names.items()}
    try:
        return Fraction(eval(text, {"F": Fraction, "__builtins__": {}}, known))  # own text
    except ZeroDivisionError:
        return None


def test_the_typeset_formula_has_the_same_value() -> None:
    rng = random.Random(24)
    changed = 0
    for _ in range(3000):
        written = _formula(rng, rng.randint(0, 3))
        pattern, instead = _READ[-1]
        plain = re.sub(pattern, instead, written.replace("^", "**"))
        shown = typeset(written)
        read = _beside(shown)
        for pattern, instead in _READ:
            read = re.sub(pattern, instead, read)
        assert _value(read) == _value(plain), (written, shown, read)
        changed += shown != written
    assert changed > 1500


# --- words -------------------------------------------------------------------------------------


def test_every_kind_of_evidence_has_words() -> None:
    assert set(KINDS) == {str(k) for k in EvidenceKind}
    assert kind("code_test") == "a test"
    assert kind("new_kind") == "new_kind"
    assert shows("code_test", 1) == "a test shows it"
    assert shows("code_test", 3) == "3 tests show it"
    assert shows("reference_existence", 1) == "a check that the reference exists found it"
    assert shows("independent_numerical_test", 2) == "2 independent calculations agree"
    assert shows("new_kind", 1) == "new_kind shows it"
    assert shows("new_kind", 2) == "2 records of new_kind show it"


def test_numbers_and_lists() -> None:
    assert [value(v) for v in (True, "10000", 1234, 12345, -84000.0, 0.5, 85143.4, 1e300)] == [
        "True",
        "10000",
        "1234",
        f"12{THIN}345",
        f"-84{THIN}000",
        "0.5",
        f"85{THIN}143.4",
        "1e+300",
    ]
    assert [either(v) for v in ([], ["a"], ["a", "b"], ["a", "b", "c"])] == [
        "",
        "a",
        "a or b",
        "a, b or c",
    ]
    assert some(["a", "b", "c"]) == "a; b; c"
    assert some(["a", "b", "c", "d", "e"]) == "a; b; c; and 2 more"
    assert [nth(i) for i in (0, 8, 9)] == ["the first claim", "the ninth claim", "claim 10"]
    assert (begun("a test"), begun("")) == ("A test", "")


@pytest.mark.parametrize(
    ("scope", "said"),
    [
        ({}, ""),
        ({"n": {"set": [8]}}, "n = 8"),
        ({"n": {"points": [8, 64]}, "f": {"set": ["sin", "exp"]}}, "f = sin or exp, n = 8 or 64"),
        ({"n": {"set": [*range(6)]}}, "n = 0, 1, 2, 3, 4 or 5"),
        ({"n": {"set": [*range(7)]}}, "n = 0, 1, 2, 3, 4 or 2 more"),
        ({"x": {"interval": [0.0, 1]}}, "x from 0 to 1"),
        ({"x": {"interval": [2, 2]}}, "x = 2"),
        (
            {"h": {"quantity": {"interval": [0, 84000], "unit": "m"}}},
            f"h from 0 to 84{THIN}000{NB}m",
        ),
        ({"h": {"quantity": {"interval": [5, 5], "unit": "m"}}}, f"h = 5{NB}m"),
        ({"seed": {"any": True}}, "any seed"),
        ({"numpy": {"version_range": ["2.0", "3.0"]}}, "numpy from version 2.0 to below 3.0"),
        ({"numpy": {"version_range": ["2.0", None]}}, "numpy from version 2.0"),
    ],
)
def test_a_scope_in_words(scope: dict[str, Any], said: str) -> None:
    assert where(scope) == said


@pytest.mark.parametrize(
    ("found", "said"),
    [
        ({}, "every case"),
        ({"x": {"interval": [10, 50], "closed": [True, True]}}, "x from 10 to 50"),
        ({"x": {"interval": [10, 50], "closed": [True, False]}}, "x from 10 to below 50"),
        ({"x": {"interval": [10, 50], "closed": [False, True]}}, "x above 10 to 50"),
        ({"x": {"interval": [10, 50], "closed": [False, False]}}, "x between 10 and 50"),
        ({"x": {"open_interval": [10, 50]}}, "x between 10 and 50"),
        ({"x": {"any": True}, "n": {"set": 3}}, "n = 3, any x"),
        ({"v": {"versions_from": "1.2", "below": "2"}}, "v from version 1.2 to below 2"),
        ({"v": {"versions_from": "1.2", "below": None}}, "v from version 1.2"),
    ],
)
def test_a_region_in_words(found: dict[str, Any], said: str) -> None:
    assert region(found) == said


def _span(*ends: float) -> dict[str, Any]:
    return {"x": {"interval": list(ends)}}


def test_ranges_of_one_quantity_are_named_once_and_in_order() -> None:
    assert places([_span(150, 200), _span(10, 50)]) == "x from 10 to 50 and from 150 to 200"
    assert places([_span(9, 10), _span(1, 2), _span(1, 2), _span(5, 6)]) == (
        "x from 1 to 2, from 5 to 6 and from 9 to 10"
    )
    many = [_span(n, n + 1) for n in (7, 1, 3, 5)]
    assert places(many) == "x from 1 to 2; from 3 to 4; from 5 to 6; and 1 more"
    assert places([_span(1, 2)]) == "x from 1 to 2"
    # values and scopes of several quantities are listed as they are
    assert places([{"n": {"set": [8]}}, {"n": {"set": [64]}}]) == "n = 8; n = 64"
    assert places([_span(1, 2), {"x": {"points": [3]}}]) == "x from 1 to 2; x = 3"
    two = [{**_span(5, 6), "n": {"set": [1]}}, {**_span(1, 2), "n": {"set": [2]}}]
    assert places(two) == "n = 1, x from 5 to 6; n = 2, x from 1 to 2"


def test_what_a_claim_asks_for() -> None:
    test, bench, proof = ({"kind": k} for k in ("code_test", "benchmark", "formal_proof"))
    assert asked(test) == "a test"
    assert asked({"any_of": [test]}) == "a test"
    assert asked({"all_of": [proof, {"any_of": [test, bench]}]}) == (
        "a machine-checked proof and (a test or a benchmark)"
    )
    assert asked({"any_of": [{"all_of": [test]}, bench]}) == "a test or a benchmark"


# --- colours -----------------------------------------------------------------------------------


def _luminance(colour: str) -> float:
    digits = colour.lstrip("#")
    digits = "".join(d * 2 for d in digits) if len(digits) == 3 else digits
    parts = [int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one: str, other: str) -> float:
    """The contrast ratio of WCAG 2.2."""
    light, dark = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_the_words_of_every_state_can_be_read_in_light_and_dark() -> None:
    modes = re.findall(r":root \{([^}]*--paper[^}]*)\}", page_style.STYLE)
    assert len(modes) == 2
    for tokens in modes:
        colours = dict(re.findall(r"--(\w+): (#[0-9a-f]{3,6})", tokens))
        for name in ("ink", "soft", "shown", "hole", "fails", "given"):
            assert _contrast(colours[name], colours["paper"]) >= 4.5, name
        assert _contrast(colours["shown"], colours["wash"]) >= 4.5
        assert _contrast(colours["line"], colours["paper"]) >= 3  # a line that has to be followed
    # and no state is told by its colour alone
    outlines = {drawn.partition("/>")[0] for drawn in page_style.MARKS.values()}
    assert len(outlines) == len(page_style.MARKS)
