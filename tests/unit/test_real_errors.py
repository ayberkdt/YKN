"""The scripts of the trial with real mistakes: what counts as a corrected formula and as right."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[2] / "benchmarks" / "real_errors"
sys.path.insert(0, str(HERE))

import edits  # noqa: E402
import outcome  # noqa: E402
import port  # noqa: E402


def _function(source: str) -> edits.Function:
    return edits.functions(ast.parse(source))["f"]


@pytest.mark.parametrize(
    ("before", "after", "pairs"),
    [
        ("def f(a):\n    return a**2", "def f(a):\n    return a**3", [("a ** 2", "a ** 3")]),
        ("def f(a):\n    b = a\n    return b", "def f(a):\n    c = a\n    return c", []),
        ("def f(a):\n    return a", "def f(a, b=1):\n    return a + b", []),
        ("def f(a):\n    return a", "def f(a):\n    a = 2*a\n    return a", []),
        ('def f(a):\n    "x"\n    return a', 'def f(a):\n    "y"\n    return a', []),
        (
            "def f(a):\n    a += 1\n    return a",
            "def f(a):\n    a -= 1\n    return a",
            [("a += 1", "a -= 1")],
        ),
        (
            "def f(a):\n    if a > 1:\n        a = 1\n    return a",
            "def f(a):\n    if a >= 1:\n        a = 1\n    return a",
            [("a > 1", "a >= 1")],
        ),
        ("def f(a):\n    raise E('a')", "def f(a):\n    raise E('b')", []),
    ],
)
def test_only_a_change_of_expressions_is_a_candidate(
    before: str, after: str, pairs: list[tuple[str, str]]
) -> None:
    found = edits.changed(_function(before), _function(after))
    assert [(ast.unparse(x), ast.unparse(y)) for x, y in found] == pairs


@pytest.mark.parametrize(
    ("path", "own"),
    [
        ("pkg/flow.py", True),
        ("src/pkg/flow.py", True),
        ("pkg/tests/test_flow.py", False),
        ("docs/conf.py", False),
        ("pkg/test_flow.py", False),
        ("setup.py", False),
        ("pkg/flow.pyx", False),
    ],
)
def test_tests_and_documents_are_not_the_package(path: str, own: bool) -> None:
    assert edits.own_code(path) is own


def _commit(repository: Path, text: str, message: str) -> None:
    (repository / "flow.py").write_text(text, encoding="utf-8")
    author = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    for command in (["add", "flow.py"], [*author, "commit", "-qm", message]):
        subprocess.run(["git", "-C", str(repository), *command], check=True, capture_output=True)


def test_a_mistake_is_put_back_into_the_newest_version_and_nothing_else(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    first = (
        '"""Flow."""\n\n\ndef f(d, v):\n    """Area times speed: q = pi d^2 v"""\n'
        "    return 3.14159*d**2*v\n"
    )
    second = first.replace("pi d^2 v", "pi d^2/4 v").replace("d**2*v", "d**2/4*v")
    _commit(tmp_path, first, "Flow through a pipe")
    _commit(tmp_path, second, "Fix the area: it was that of a square\x01 meter too much")
    _commit(tmp_path, second + "\n\ndef g(x):\n    return x\n", "Add g")
    found = list(edits.mine(tmp_path))
    assert [(e.function, e.before, e.after) for e in found] == [
        ("f", ("3.14159 * d ** 2 * v",), ("3.14159 * d ** 2 / 4 * v",))
    ]
    blobs = edits.Blobs(tmp_path)
    try:
        ported = port.port(tmp_path, blobs, found[0])
    finally:
        blobs.close()
    assert ported.now == second + "\n\ndef g(x):\n    return x\n"
    assert ported.wrong == first + "\n\ndef g(x):\n    return x\n"


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (1.0, 1.0 + 1e-9, True),
        (1.0, 1.0 + 1e-5, False),
        ([1e9, 1e-9], [1e9, 0.0], True),
        ([1.0, 2.0], [1.0], False),
        ({"re": 1.0, "im": 2.0}, {"re": 1.0, "im": -2.0}, False),
        ("nan", "nan", True),
        ([2.0], 2.0, True),
        ({"raised": "ValueError"}, 1.0, False),
    ],
)
def test_the_same_numbers(a: object, b: object, same: bool) -> None:
    assert outcome.agree(a, b) is same


@pytest.mark.parametrize(
    ("value", "yes"),
    [
        (1.5, True),
        (True, False),
        ([1.0, [2.0, "nan"]], False),
        ({"raised": "ValueError"}, False),
        ([1.0, None], True),
        ("text", False),
    ],
)
def test_what_counts_as_an_answer_in_numbers(value: object, yes: bool) -> None:
    assert outcome.numbers(value) is yes


def test_an_error_for_some_inputs_does_not_undo_a_correction() -> None:
    import score

    item = {"mistake": True, "apart": 4, "outputs": [1.0] * 8}
    broken = {"raised": "ValueError"}
    assert score.judged(item, [1.0, 1.0, broken, broken, 1.0, 1.0, 1.0, 1.0])
    assert not score.judged(item, [1.0, broken, broken, broken, 1.0, 1.0, 1.0, 1.0])
    assert not score.judged(item, [1.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0, 1.0])
    assert not score.judged(item, [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 3.0])


def _package(tmp_path: Path, **files: str) -> Path:
    for name, text in files.items():
        file = tmp_path / (name.replace("__", "/") + ".py")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return tmp_path


def test_a_function_is_taken_out_with_what_it_uses(tmp_path: Path) -> None:
    import single

    tree = _package(
        tmp_path,
        pkg__constants="G = 9.81\nTWO_G = 2*G\nUNUSED = open('x')\n",
        pkg__flow=(
            "import math\nimport os\nfrom .constants import TWO_G\n\n\n"
            "def head(v):\n    return v**2/TWO_G\n\n\n"
            "def other():\n    return os.getcwd()\n\n\n"
            "def f(v: Speed, d) -> float:\n    '''Loss'''\n    return head(v)*math.pi*d\n"
        ),
    )
    text = single.alone(single.Package(tree), "pkg/flow.py", "f")
    assert text == (
        "from __future__ import annotations\n\nimport math\n\nG = 9.81\nTWO_G = 2*G\n\n\n"
        "def head(v):\n    return v**2/TWO_G\n\n\n"
        "def f(v: Speed, d) -> float:\n    '''Loss'''\n    return head(v)*math.pi*d\n"
    )
    names: dict[str, object] = {}
    exec(compile(text, "f.py", "exec"), names)
    assert callable(names["f"])


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("import os\n\ndef f(x):\n    return os.getpid()*x\n", "it needs another package"),
        ("def f(x):\n    return len(open(x).read())\n", "it uses open"),
        ("import numpy as np\n\ndef f(x):\n    return np.load(x)\n", "it uses load"),
        ("class A:\n    pass\n\ndef f(x):\n    return A()*x\n", "it needs a class"),
        ("def f(x):\n    return y*x\n", "a name cannot be followed"),
        ("@cached\ndef f(x):\n    return x\n", "it has a decorator"),
        ("k = 1\nk = 2\n\ndef f(x):\n    return k*x\n", "a name is defined twice"),
        (
            "n = 0\n\ndef f(x):\n    global n\n    n = x\n    return n\n",
            "the function keeps a state",
        ),
        ("def f(x):\n    return ().__class__.__bases__\n", "it uses __bases__"),
    ],
)
def test_what_reaches_beyond_numbers_is_left_out(tmp_path: Path, text: str, why: str) -> None:
    import single

    tree = _package(tmp_path, pkg__a=text)
    with pytest.raises(single.NotAlone, match=f"^{why}$"):
        single.alone(single.Package(tree), "pkg/a.py", "f")


def test_the_ends_of_lines_do_not_matter(tmp_path: Path) -> None:
    import single

    (tmp_path / "a.py").write_bytes(b"K = 2\r\n\r\ndef f(x):\r\n    return K*x\r\n")
    text = single.alone(single.Package(tmp_path), "a.py", "f")
    assert text == ("from __future__ import annotations\n\nK = 2\n\n\ndef f(x):\n    return K*x\n")


def test_an_argument_may_have_the_name_of_something_forbidden(tmp_path: Path) -> None:
    import single

    tree = _package(tmp_path, pkg__a="@njit(cache=True)\ndef f(input):\n    return 2*input\n")
    text = single.alone(single.Package(tree), "pkg/a.py", "f")
    assert text.endswith("def f(input):\n    return 2*input\n")
    assert "njit" not in text


def test_every_slip_changes_a_few_characters_and_never_the_docstring() -> None:
    import random

    import slips

    source = (
        "def f(rho, v, d):\n"
        '    """Re = 2 rho*v*d/3"""\n'
        "    if v < 0.25:  # a - b\n"
        "        return -math.sin(d) / (rho  # why + not\n"
        "                               - 12)\n"
        "    return rho*v**2 + 1.5e-3\n"
    )
    function = _function(source)
    found = list(slips.draw(function, source, random.Random(1)))
    kinds = {slip.kind for slip, _ in found}
    assert kinds == {"operation", "order", "name", "sign", "number", "comparison", "function"}
    for slip, text in found:
        assert source[slip.start : slip.end] == slip.old
        assert text != source
        assert '"""Re = 2 rho*v*d/3"""' in text
        assert "# a - b" in text
        assert "# why + not" in text
    changes = {(slip.old, slip.new) for slip, _ in found}
    assert {("<", ">"), ("sin", "cos"), ("12", "13"), ("2", "1"), ("0.25", "0.52")} <= changes
    assert ("rho", "v") in changes
    assert [slip for slip, _ in slips.draw(function, source, random.Random(1))] == [
        slip for slip, _ in found
    ]


def test_a_mistake_against_the_docstring_counts_as_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    import history

    monkeypatch.setattr(history, "linted", lambda file, name: set())
    right = (
        '"""Pipes."""\n\nimport math\n\n\n'
        "def area(d):\n"
        '    """Area of a pipe.\n\n    .. math:: A = \\\\pi d^2/4\n    """\n'
        "    return math.pi*d**2/4\n\n\n"
        "def _speed(q, d):\n"
        '    """Speed: v = 4*q/(pi*d^2)"""\n'
        "    return q/area(d)\n\n\n"
        "def plain(d):\n    return 2*d\n"
    )
    wrong = right.replace("d**2/4\n\n\ndef _speed", "d**2/2\n\n\ndef _speed")
    other = right.replace("return q/area(d)", "return 2*q/area(d)")
    third = right.replace("return 2*d", "return 3*d")
    tree = tmp_path / "tree" / "pkg"
    tree.mkdir(parents=True)
    (tree / "__init__.py").write_text("", encoding="utf-8")
    (tree / "flow.py").write_text(right, encoding="utf-8")
    cases = []
    for number, (name, text) in enumerate((("area", wrong), ("_speed", other), ("plain", third))):
        (tmp_path / f"{number}.now.py").write_text(right, encoding="utf-8")
        (tmp_path / f"{number}.wrong.py").write_text(text, encoding="utf-8")
        cases.append({"number": number, "function": name, "today": "pkg/flow.py"})
    (tmp_path / "cases.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    rows = history.package(tmp_path)
    assert [(r["function"], r["wrong"], r["now"], r["readable"]) for r in rows] == [
        ("area", "differs", "same", True),
        ("_speed", "differs", "same", True),
        ("plain", "no formula", "no formula", True),
    ]


def test_a_mistake_that_contradicts_itself_counts_as_asked_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    import history

    monkeypatch.setattr(history, "linted", lambda file, name: set())
    right = (
        "import numpy as np\n\n\n"
        "def rates(rxn1, rxn2, T):\n"
        "    rate1 = rxn1.rate(T)\n    rate2 = rxn2.rate(T)\n    return rate1, rate2\n\n\n"
        "def power(pitch, tsr):\n    return tsr**3 - pitch\n\n\n"
        "def table(tsr, pitch):\n    return np.array(power(pitch, tsr))\n"
    )
    changes = {
        "rates": right.replace("rxn2.rate(T)", "rxn1.rate(T)"),
        "table": right.replace("power(pitch, tsr))", "power(tsr, pitch))"),
        "power": right.replace("tsr**3 - pitch", "tsr**2 - pitch"),
    }
    tree = tmp_path / "tree" / "pkg"
    tree.mkdir(parents=True)
    (tree / "__init__.py").write_text("", encoding="utf-8")
    (tree / "wind.py").write_text(right, encoding="utf-8")
    cases = []
    for number, (name, text) in enumerate(changes.items()):
        (tmp_path / f"{number}.now.py").write_text(right, encoding="utf-8")
        (tmp_path / f"{number}.wrong.py").write_text(text, encoding="utf-8")
        cases.append({"number": number, "function": name, "today": "pkg/wind.py"})
    (tmp_path / "cases.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    rows = history.package(tmp_path)
    assert [(r["function"], r["slips"], r["slips_since"]) for r in rows] == [
        ("rates", ["left-over"], []),
        ("table", ["swapped"], []),
        ("power", [], []),
    ]


def test_a_line_is_marked_in_what_is_shown_of_its_function() -> None:
    import questions

    long = "".join(f"    x{n} = {n}\n" for n in range(200))
    source = f'A = 1\n\n\n@njit\ndef f(a,\n      b):\n    """Two."""\n{long}    return a - a\n'
    said = questions.shown(source, 100).splitlines()
    assert said[:5] == ["   @njit", "   def f(a,", "         b):", '       """Two."""', "   ..."]
    assert [line for line in said if line.startswith(">>")] == [">>     x92 = 92"]
    assert said[5].endswith("x47 = 47")
    assert said[-1] == "   ..."
    assert questions.shown(source, 208).splitlines()[-1] == ">>     return a - a"
    assert questions.shown(source, 1).splitlines()[0] == ">> A = 1"
    # where a name gets its value, and the same question further up
    chain = "".join(f"    elif kind == {n}:\n        y = {n}\n" for n in range(1, 200))
    source = f"def f(kind):\n    if kind == 0:\n        y = 0\n{chain}    return y\n"
    source = source.replace("elif kind == 190:", "elif kind == 0:")
    said = questions.shown(source, 382).split("\n")
    assert said[:4] == ["   def f(kind):", "       if kind == 0:", "   ...", said[3]]
    assert ">>     elif kind == 0:" in said
    said = questions.shown(source, 402).split("\n")
    assert said[2:5] == ["           y = 0", "   ...", "           y = 1"]
    # a form feed ends no line of Python
    assert ">> b = 2" in questions.shown("a = 1\n\x0c\nb = 2\n", 3).split("\n")


def test_what_was_not_drawn_says_nothing_about_the_shares(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    import shares

    rows = [
        {"package": "p", "number": n, "linter": [], "slips": ["crossed"] * (n > 7)}
        for n in range(10)
    ]
    keys = {str(n): ["p", n, "f", "added" if n > 7 else "drawn"] for n in range(10)}
    letters = {str(n): "A" if n in (0, 8) else "B" for n in range(10)}
    names = ("history", "labels", "keys")
    for name, own in zip(names, (rows, letters, keys), strict=True):
        (tmp_path / f"{name}.json").write_text(json.dumps(own), encoding="utf-8")
    files = [str(tmp_path / f"{name}.json") for name in names]
    monkeypatch.setattr(sys, "argv", ["shares.py", *files])
    shares.main()
    said = capsys.readouterr().out
    assert "a wrong computation was corrected: 1 of 8, 12.5%" in said
    assert "asked about by ykn slips, among all: 2 {'A': 1, 'B': 1}" in said
    assert "  asked about by ykn slips: 0 of 1, 0.0%" in said


def test_two_versions_are_compared_on_what_both_have_finished(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    import today

    def one(**verdicts: str) -> dict[str, list[dict[str, str]]]:
        return {"functions": [{"symbol": s, "verdict": v} for s, v in verdicts.items()]}

    before = {"p": one(f="unread", g="same"), "q": {"failed": "too slow"}, "r": one(h="open")}
    after = {"p": one(f="same", g="same", k="open"), "q": one(m="same"), "r": one(h="partly")}
    for name, own in (("before", before), ("after", after)):
        (tmp_path / f"{name}.json").write_text(json.dumps(own), encoding="utf-8")
    today.compare(tmp_path / "before.json", tmp_path / "after.json")
    said = capsys.readouterr().out
    assert said.startswith("2 packages that both have finished\n4 functions with a formula\n")
    assert "earlier version: 1 of 4, 25.0%" in said
    assert "later one: 3 of 4, 75.0%" in said
    assert "more: 50.0 points" in said


def test_a_later_list_leaves_out_all_that_an_earlier_one_names(tmp_path: Path) -> None:
    import json

    import frame

    earlier = {"repositories": [{"repository": "a/b"}], "left_out": {"c/d": "fewer than 50 stars"}}
    (tmp_path / "frame.json").write_text(json.dumps(earlier), encoding="utf-8")
    assert frame.named(tmp_path / "frame.json") == ["a/b", "c/d"]


@pytest.mark.parametrize(
    ("count", "of", "low", "high"),
    [
        (0, 57, 0.0, 0.0627),
        (5, 50, 0.0333, 0.2181),
        (50, 50, 0.9289, 1.0),
        (150, 3000, 0.0425, 0.0584),
    ],
)
def test_the_exact_interval_of_a_share(count: int, of: int, low: float, high: float) -> None:
    import shares

    assert shares.interval(count, of) == pytest.approx((low, high), abs=1e-4)
