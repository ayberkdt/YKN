"""The conditions of a way in few words say what the comparisons say, for every number."""

from __future__ import annotations

import random
from collections.abc import Sequence
from fractions import Fraction

import pytest

from ykn.reading.when import Bound, in_few_words

SIGNS = {
    "<": lambda x, y: x < y,
    "<=": lambda x, y: x <= y,
    ">": lambda x, y: x > y,
    ">=": lambda x, y: x >= y,
    "=": lambda x, y: x == y,
    "!=": lambda x, y: x != y,
}


def conditions(*texts: str) -> list[tuple[str, Bound | None]]:
    out: list[tuple[str, Bound | None]] = []
    for text in texts:
        inside, sign, number = text.split()
        known = number.lstrip("-").replace(".", "").isdigit()
        out.append((text, Bound(inside, sign, Fraction(number), number) if known else None))
    return out


def true(said: str, x: Fraction) -> bool:
    """Whether a text such as ``0 < x <= 2 and x != 1`` holds, by Python's own comparisons."""
    for part in filter(None, said.split(" and ")):
        words = part.split()
        values = [x if word == "x" else Fraction(word) for word in words[::2]]
        pairs = zip(values, words[1::2], values[1:], strict=False)
        if not all(SIGNS[sign](a, b) for a, sign, b in pairs):
            return False
    return True


@pytest.mark.parametrize(
    ("met", "said"),
    [
        (["x < 1"], "x < 1"),
        (["x >= 1", "x < 2"], "1 <= x < 2"),
        (["x != 1", "x >= 1", "x != 2", "x < 2"], "1 < x < 2"),
        (["x != 1", "x >= 1", "x = 3"], "x = 3"),
        (["x > 0", "x != 0.5", "x < 1"], "0 < x < 1 and x != 0.5"),
        (["x != 7", "x < 1"], "x < 1"),
        (["x >= 2", "x <= 2"], "x = 2"),
        (["x > 0", "x > 1", "x >= 0.5"], "x > 1"),
        (["x < 0", "y > 1", "x < -1", "z < y"], "x < -1 and y > 1 and z < y"),
        # nothing goes this way: then the comparisons stay what they are
        (["x < 0", "x > 1"], "x < 0 and x > 1"),
        (["x = 2", "x < 1"], "x = 2 and x < 1"),
        (["x >= 1", "x <= 1", "x != 1"], "x >= 1 and x <= 1 and x != 1"),
        ([], ""),
    ],
)
def test_a_range_is_written_once(met: Sequence[str], said: str) -> None:
    assert in_few_words(conditions(*met)) == said


@pytest.mark.parametrize("seed", range(20))
def test_the_few_words_hold_for_the_same_numbers(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(200):
        numbers = [Fraction(n, 2) for n in range(-3, 4)]
        met = [f"x {rng.choice([*SIGNS])} {float(rng.choice(numbers))}" for _ in range(6)]
        met = met[: rng.randint(1, 6)]
        said = in_few_words(conditions(*met))
        for quarter in range(-9, 10):
            x = Fraction(quarter, 4)
            assert true(said, x) == all(true(text, x) for text in met), (met, said, x)
        assert len(said) <= len(" and ".join(met))
