"""What another package has under a name is not known, and no way is chosen for it (V-187).

Until this was found ``ykn read`` took ``if other.DEBUG:`` for true and ``other.MODE == "fast"``
for false, and said so to nobody.
"""

from __future__ import annotations

import sys
import types

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.function import read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable

UNKNOWN = {
    "flag": "DEBUG",
    "no_flag": "DEBUG",
    "in_one_line": "DEBUG",
    "flag_and_sign": "DEBUG",
    "as_bool": "DEBUG",
    "any_of": "DEBUG",
    "mode": "MODE",
    "not_mode": "MODE",
    "by_match": "MODE",
    "nothing": "OPTION",
    "two_of_them": "OPTION",
    "the_same_object": "OPTION",
    "level": "LEVEL",
    "scaled": "SCALE",
}


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


@pytest.mark.parametrize(("name", "what"), UNKNOWN.items())
def test_what_another_package_has_is_not_guessed(sources: Sources, name: str, what: str) -> None:
    with pytest.raises(Unreadable, match=rf"the value of elsewhere\.{what} is not known"):
        read(sources.index, f"samples.flags.{name}")


def test_whether_it_can_be_called_is_not_guessed(sources: Sources) -> None:
    with pytest.raises(Unreadable, match="whether it can be called is not known"):
        read(sources.index, "samples.flags.can_be_called")


@pytest.mark.parametrize(
    ("name", "says"),
    {
        # the same name is the same thing, whatever it is
        "by_default": "3*x",
        # functions and types are no False and no None, and each is another one
        "of_numpy": "4*x",
        "of_a_class": "4*x",
        "of_truth": "3*x",
    }.items(),
)
def test_a_name_of_a_known_kind_is_read(sources: Sources, name: str, says: str) -> None:
    (way,) = read(sources.index, f"samples.flags.{name}").ways
    assert [result.formula for result in way.results] == [says]


@pytest.mark.parametrize("name", [*UNKNOWN, "can_be_called"])
def test_in_part_every_way_is_there_that_python_can_take(
    sources: Sources, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """The function is run with values of every kind; one of the ways gives what comes out."""
    np = pytest.importorskip("numpy")
    found = read(sources.index, f"samples.flags.{name}", partly=True)
    formulas = {result.formula for way in found.returning() for result in way.results}
    path = ROOT / "src" / "samples" / "flags.py"
    code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
    seen = set()
    for value in (None, False, True, 0, 5, "fast", "slow", abs):
        other = types.ModuleType("elsewhere")
        vars(other).update(dict.fromkeys(("DEBUG", "MODE", "OPTION", "LEVEL", "thing"), value))
        vars(other).update(FAST="fast", SCALE=2.5, DataFrame=dict)
        monkeypatch.setitem(sys.modules, "elsewhere", other)
        names: dict[str, object] = {"np": np}
        exec(code, names)  # a file of this repository
        try:
            seen.add(names[name](7.0))  # type: ignore[operator]
        except TypeError:  # None > 3
            assert name == "level"
    assert seen <= {21.0, 28.0} if name != "scaled" else seen == {17.5}
    expected = {21.0: "3*x", 28.0: "4*x", 17.5: "x*«elsewhere.SCALE»"}
    assert {expected[value] for value in seen} <= formulas
    if name not in ("scaled",):
        assert formulas == {"3*x", "4*x"}
