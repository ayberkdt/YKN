"""The public functions of a project as their source writes them (ADR-0043)."""

from __future__ import annotations

import pytest

from ykn.catalog.build import SourceFile
from ykn.catalog.signatures import Function, functions, matching

ORBIT = b'''
from functools import cached_property


def period(a, mu=398600.4418, *, model: "str | None" = None):
    """Orbital period.

    More about it.
    """


def place(t, x0, /, v0=(0, 0), *rest, scale=1 / 3, **more): ...


def _hidden(x): ...


async def fetch(url): ...


def period(a, mu=1): ...


class Orbit:
    def __init__(self, a): ...

    def speed(self, r, /, mu=MU): ...

    def _inner(self): ...

    @property
    def size(self): ...

    @cached_property
    def shape(self): ...

    @classmethod
    def circular(cls, a): ...

    @staticmethod
    def kepler(mean, e): ...


class _Private:
    def go(self, x): ...
'''


@pytest.mark.parametrize(
    ("body", "valued"),
    [
        ("return a * 2", True),
        ("return a, 'km'", True),
        ("if a:\n        return None\n    return a", True),
        ("return a['km']", True),
        ("return a.format(2)", True),  # nobody knows what a is
        ("return float(f'{a:.3f}')", True),
        ("return a % 2", True),
        ("return a if a else 0", True),
        ("print(a)", False),
        ("yield a", False),
        ("yield from a", False),
        ("yield a\n    return a", False),
        ("return", False),
        ("return 'far'", False),
        ("if a:\n        return a\n    return 'none'", False),
        ("return f'{a:.3f}'[:4]", False),
        ("return '%g km' % a", False),
        ("return a + ' km'", False),
        ("return str(a).replace('.', ',')", False),
        ("return ', '.join(a)", False),
        ("return a if a else repr(a)", False),
        ("def inner():\n        return a\n    inner()", False),
        ("f = lambda: (yield a)\n    return a", True),
        ("def inner():\n        return 'a'\n    return len(inner())", True),
    ],
)
def test_whether_a_function_gives_something_to_compare(body: str, valued: bool) -> None:
    source = f"def f(a):\n    {body}\n".encode()
    assert [f.valued for f in _listed(("src/m.py", "src", source))] == [valued]


@pytest.mark.parametrize(
    ("says", "valued"), [("str", False), ("'str'", False), ("float", True), ("list[str]", True)]
)
def test_what_a_function_says_that_it_returns(says: str, valued: bool) -> None:
    source = f"def f(a) -> {says}:\n    return a\n".encode()
    assert [f.valued for f in _listed(("src/m.py", "src", source))] == [valued]


def _listed(*files: tuple[str, str, bytes | None]) -> list[Function]:
    return list(functions(SourceFile(path, root, data) for path, root, data in files))


LISTED = _listed(
    ("src/mylib/orbit.py", "src", ORBIT),
    ("src/mylib/moon/orbit.py", "src", b"def period(a): ...\ndef tide(a): ...\n"),
    ("src/mylib/broken.py", "src", b"def f(:\n"),
    ("src/mylib/large.py", "src", None),
    ("src/mylib/not-a-module.py", "src", b"def f(): ...\n"),
)


def test_what_the_source_says_of_each_function() -> None:
    found = {f.symbol: f for f in LISTED}
    assert list(found) == [
        "mylib.orbit.place",
        "mylib.orbit.fetch",
        "mylib.orbit.period",
        "mylib.orbit.Orbit.speed",
        "mylib.orbit.Orbit.size",
        "mylib.orbit.Orbit.shape",
        "mylib.orbit.Orbit.circular",
        "mylib.orbit.Orbit.kepler",
        "mylib.moon.orbit.period",
        "mylib.moon.orbit.tide",
    ]
    last = found["mylib.orbit.period"]  # the second definition is the one that is imported
    line = ORBIT.split(b"\n").index(b"def period(a, mu=1): ...") + 1
    assert (last.signature, last.summary, last.line) == ("period(a, mu=1)", None, line)
    assert found["mylib.orbit.place"].signature == "place(t, x0, v0=(0, 0), scale=1 / 3)"
    by_place = [p.name for p in found["mylib.orbit.place"].parameters if p.positional_only]
    assert by_place == ["t", "x0"]
    assert found["mylib.orbit.fetch"].awaited
    speed = found["mylib.orbit.Orbit.speed"]
    assert (speed.signature, speed.bound, speed.module) == (
        "Orbit.speed(r, mu=MU)",
        True,
        "mylib.orbit",
    )
    assert speed.parameters[0].positional_only
    assert [f.name for f in LISTED if f.attribute] == ["Orbit.size", "Orbit.shape"]
    circular, kepler = found["mylib.orbit.Orbit.circular"], found["mylib.orbit.Orbit.kepler"]
    assert (circular.signature, circular.bound) == ("Orbit.circular(a)", False)
    assert (kepler.signature, kepler.bound) == ("Orbit.kepler(mean, e)", False)


def test_the_first_line_of_a_docstring_and_annotations() -> None:
    (only,) = _listed(("a.py", ".", ORBIT.partition(b"def place")[0]))
    assert (only.symbol, only.summary, only.path) == ("a.period", "Orbital period.", "a.py")
    assert only.parameters[2].annotation == "'str | None'"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("tide", ["mylib.moon.orbit.tide"]),
        ("period", ["mylib.orbit.period", "mylib.moon.orbit.period"]),
        ("moon.orbit.period", ["mylib.moon.orbit.period"]),
        ("orbit.period", ["mylib.orbit.period", "mylib.moon.orbit.period"]),
        ("mylib.orbit.period", ["mylib.orbit.period"]),  # though it ends no other one here
        ("Orbit.speed", ["mylib.orbit.Orbit.speed"]),
        ("src/mylib/orbit.py:period", ["mylib.orbit.period"]),
        ("./src/mylib/orbit.py:Orbit.speed", ["mylib.orbit.Orbit.speed"]),
        ("src\\mylib\\moon\\orbit.py", ["mylib.moon.orbit.period", "mylib.moon.orbit.tide"]),
        ("riod", []),
        ("orbit.py:period", []),
        ("", []),
    ],
)
def test_the_functions_that_a_text_can_mean(text: str, found: list[str]) -> None:
    assert [f.symbol for f in matching(LISTED, text)] == found


def test_an_import_name_means_itself_even_where_it_ends_another() -> None:
    listed = _listed(
        ("orbit.py", ".", b"def f(a): ...\n"), ("lib/orbit.py", ".", b"def f(a): ...\n")
    )
    assert [f.symbol for f in matching(listed, "orbit.f")] == ["orbit.f"]
    assert [f.symbol for f in matching(listed, "f")] == ["orbit.f", "lib.orbit.f"]
