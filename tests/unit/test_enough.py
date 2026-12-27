"""With which arguments a function returns something that asks for one of several (ADR-0055)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ykn.reading.enough import in_which_calls, smallest_sets


@pytest.mark.parametrize(
    ("names", "returns", "sets"),
    [
        # one of the two, and it does not mind both
        ("ab", lambda s: bool(s), [("b",), ("a",)]),
        # one of the two, and not both
        ("ab", lambda s: len(s) == 1, [("b",), ("a",)]),
        # exactly one of three
        ("abc", lambda s: len(s) == 1, [("a",), ("b",), ("c",)]),
        # all but one of five, and never all of them
        ("abcde", lambda s: len(s) == 4, [tuple("abcde".replace(x, "")) for x in "abcde"]),
        # a has to be there, and b or c
        ("abc", lambda s: "a" in s and len(s) > 1, [("a", "c"), ("a", "b")]),
        # nothing helps
        ("abc", lambda s: False, []),
        # d is an option that counts for nothing
        ("dab", lambda s: "a" in s or "b" in s, [("b",), ("a",)]),
    ],
)
def test_the_smallest_sets(
    names: str, returns: Callable[[tuple[str, ...]], bool], sets: list[tuple[str, ...]]
) -> None:
    found = smallest_sets(list(names), returns)
    assert sorted(found) == sorted(sets)
    for one in found:
        assert returns(one)
        assert not any(returns(tuple(n for n in one if n != left)) for left in one if len(one) > 1)


def test_it_does_not_ask_without_end() -> None:
    asked: list[tuple[str, ...]] = []

    def returns(some: tuple[str, ...]) -> bool:
        asked.append(some)
        return len(some) >= 7

    found = smallest_sets([f"x{k}" for k in range(14)], returns)
    assert len(asked) <= 80
    assert all(len(one) == 7 for one in found[:2])


def test_calls_in_words() -> None:
    assert in_which_calls([["q"]], ["q", "Te"]) == "with q given"
    assert in_which_calls([["q"], ["Te"]], ["q", "Te"]) == "with q or with Te given"
    assert in_which_calls([["A", "V"]], ["Q", "A", "V"]) == "where Q is left out"
    said = in_which_calls([["Q", "V"], ["Q", "A"]], ["Q", "A", "V"])
    assert said == "where A or V is left out"
    assert in_which_calls([["a"]] * 5, ["a", "b"]) == "with 5 other sets of arguments"
