"""What rests on what, read from the source of a project (ADR-0044)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ykn.catalog.dependence import Dependence, dependence
from ykn.catalog.survey import read_project

ORBIT = '''
import math

from mylib._impl import scaled
from mylib.io import read


def period(a, mu):
    """T"""
    return 2 * math.pi * math.sqrt(a**3 / mu)


def _rate(a, mu):
    return 2 * math.pi / period(a, mu)


def anomaly(t, a, mu):
    return _rate(a, mu) * t + 0 * t


class Orbit:
    def __init__(self, a):
        self.t = period(a, 1.0)

    def speed(self, r):
        return math.sqrt(2 / r - 1 / self.t)


def simulate(path):
    return Orbit(read(path))


def report(path):
    return simulate(path), scaled(1.0)


def table():
    return [anomaly(1, 2, 3), period(2, 3)]
'''
FILES = {
    "src/mylib/__init__.py": "",
    "src/mylib/orbit.py": ORBIT,
    "src/mylib/io.py": "def read(path):\n    return open(path).read()\n",
    "src/mylib/_impl.py": "def scaled(x):\n    return x * 2 + x * 3 - x\n",
}


def _read(root: Path, files: dict[str, str], keep: tuple[str, ...] = ()) -> Dependence:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return dependence(read_project(root), keep)


def _short(found: Dependence) -> dict[str, list[str]]:
    return {
        name.removeprefix("mylib."): [other.removeprefix("mylib.") for other in below]
        for name, below in found.rests_on.items()
    }


def test_private_code_and_classes_are_passed_through(tmp_path: Path) -> None:
    found = _read(tmp_path, FILES)
    assert _short(found) == {
        "orbit.period": [],
        "orbit.anomaly": ["orbit.period"],  # through _rate
        "orbit.Orbit.speed": [],
        "orbit.simulate": ["orbit.period"],  # through the class that it makes
        "orbit.report": ["orbit.simulate"],
        "orbit.table": ["orbit.anomaly", "orbit.period"],
    }
    assert found.left_out == 1  # read computes nothing and rests on nothing that does
    assert found.used_by()["mylib.orbit.period"] == [
        "mylib.orbit.anomaly",
        "mylib.orbit.simulate",
        "mylib.orbit.table",
    ]


def test_what_has_a_claim_is_never_left_out(tmp_path: Path) -> None:
    found = _read(tmp_path, FILES, keep=("mylib.io.read", "mylib._impl.scaled", "mylib.gone.f"))
    assert _short(found)["io.read"] == []
    assert _short(found)["_impl.scaled"] == []
    assert _short(found)["orbit.report"] == ["_impl.scaled", "orbit.simulate"]
    assert _short(found)["orbit.simulate"] == ["io.read", "orbit.period"]
    assert "mylib.gone.f" not in found.functions
    assert found.left_out == 0


RULES = """
def solve(rule):
    return rule.weight(1) + rule.scale(2) * 3 / 4


class Gauss:
    def weight(self, n):
        return n * 2 + n * 3 - 1

    def scale(self, n):
        return n * 2 + n * 3 - 1
"""


def test_a_method_that_only_its_name_suggests(tmp_path: Path) -> None:
    files = {"src/mylib/__init__.py": "", "src/mylib/rules.py": RULES}
    found = _read(tmp_path, files)
    weight, scale = "mylib.rules.Gauss.weight", "mylib.rules.Gauss.scale"
    assert found.rests_on["mylib.rules.solve"] == (scale, weight)
    assert found.by_name == {("mylib.rules.solve", weight), ("mylib.rules.solve", scale)}
    # with two of the name it is not known which one is meant, and none is drawn
    more = (
        f"{RULES}\n\nclass Lobatto:\n    def weight(self, n):\n        return n * 2 + n * 3 - 1\n"
    )
    found = _read(tmp_path, {**files, "src/mylib/rules.py": more})
    assert found.rests_on["mylib.rules.solve"] == (scale,)
    # a function of the same name that is called as such takes nothing away
    named = "def weight(n):\n    return n * 5 + n * 3 - 1\n\n\n"
    named += RULES.replace(" 3 / 4", " weight(3)")
    found = _read(tmp_path, {**files, "src/mylib/rules.py": named})
    assert found.rests_on["mylib.rules.solve"] == (scale, weight, "mylib.rules.weight")


def test_a_way_that_is_certain_counts_whatever_a_name_suggests(tmp_path: Path) -> None:
    """Both lead through ``_mid``: the first by the name of a method, the second does not."""
    code = """
def area(n):
    return n * 2 + n * 3 - 1


def _mid(n):
    return area(n)


class _Rule:
    def integrate(self, n):
        return _mid(n)


def both(rule, n):
    return {} * 2 + n * 3 - 1
"""
    calls = ("rule.integrate(n) + _mid(n)", "_mid(n) + rule.integrate(n)", "rule.integrate(n)")
    for call in calls:
        files = {"src/mylib/__init__.py": "", "src/mylib/rules.py": code.format(call)}
        found = _read(tmp_path, files)
        assert _short(found)["rules.both"] == ["rules.area"], call
        guessed = call == calls[2]
        assert bool(found.by_name) is guessed, call


@pytest.mark.parametrize(
    ("name", "left"),
    [
        ("mylib.orbit.anomaly", {"anomaly", "period", "table"}),
        ("mylib.orbit.report", {"report", "simulate", "period"}),
        ("mylib.orbit.Orbit.speed", {"Orbit.speed"}),
    ],
)
def test_the_part_around_a_function(tmp_path: Path, name: str, left: set[str]) -> None:
    part = _read(tmp_path, FILES).around([name])
    assert {found.removeprefix("mylib.orbit.") for found in part.functions} == left
    assert part.functions.keys() == part.rests_on.keys()
    assert all(other in part.functions for below in part.rests_on.values() for other in below)


def test_functions_that_call_each_other(tmp_path: Path) -> None:
    text = (
        "def even(n):\n    return n * 1 + 0 * n - 0 if n < 1 else odd(n - 1)\n\n\n"
        "def odd(n):\n    return even(n - 1)\n\n\n"
        "def fall(n):\n    return n * fall(n - 1) + 1 - 1\n"
    )
    found = _read(tmp_path, {"src/mylib/__init__.py": "", "src/mylib/parity.py": text})
    assert _short(found) == {
        "parity.even": ["parity.odd"],
        "parity.fall": [],  # that it calls itself says nothing about what it rests on
        "parity.odd": ["parity.even"],
    }


def test_the_tests_of_a_package_are_no_functions_of_it(tmp_path: Path) -> None:
    check = (
        "from mylib.orbit import period\n\n\ndef test_it():\n    assert period(1, 1) * 2 + 1 > 3\n"
    )
    found = _read(tmp_path, {**FILES, "src/mylib/tests/test_orbit.py": check, "tests.py": check})
    assert {name.split(".")[1] for name in found.functions} == {"orbit"}
    assert found.functions["mylib.orbit.period"].tested
    assert not found.functions["mylib.orbit.anomaly"].tested
