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
    _commit(tmp_path, second, "Fix the area: it was that of a square meter too much")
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
