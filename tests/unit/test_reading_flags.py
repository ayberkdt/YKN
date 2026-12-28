"""What another package has under a name is not known, and no way is chosen for it (V-187).

Until this was found ``ykn read`` took ``if other.DEBUG:`` for true and ``other.MODE == "fast"``
for false, and said so to nobody.
"""

from __future__ import annotations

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
