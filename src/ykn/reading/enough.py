"""With which arguments a function returns something that asks for one of several (ADR-0055).

``h(Te=None, q=None)`` raises an error unless one of the two is given, and a function that solves
for any of five quantities wants the other four. A formula in its docstring has to hold each time.
So the smallest sets of arguments are looked for with which such a function returns something.
With more of them than that they can contradict each other, and then no formula holds.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Final

from ykn._core.text import in_words

__all__ = ["in_which_calls", "smallest_sets"]

#: How many sets are looked for, and with how many the function is tried.
_MOST_SETS: Final = 12
_MOST_TRIED: Final = 80


def smallest_sets(
    names: Sequence[str], returns: Callable[[tuple[str, ...]], bool]
) -> list[tuple[str, ...]]:
    """The sets of names with which ``returns`` is true, and with none of them less.

    One such set is found by leaving out one name after the other, the first ones first. Another
    one lacks at least one name of it, so each of them is left out in turn. A function can refuse
    to be given all of them; then it is asked with all but one, and with a single one.
    """
    known: dict[tuple[str, ...], bool] = {}

    def fits(some: Iterable[str]) -> bool:
        key = tuple(name for name in names if name in {*some})
        if key not in known:
            known[key] = bool(key) and len(known) < _MOST_TRIED and returns(key)
        return known[key]

    found: dict[tuple[str, ...], None] = {}
    waiting = [frozenset[str]()]
    if not fits(names):  # it refuses to be given all of them
        waiting = [frozenset({name}) for name in names]
        waiting += [frozenset(names) - {name} for name in names]
    seen = {*waiting}
    while waiting and len(found) < _MOST_SETS:
        without = waiting.pop(0)
        some = [name for name in names if name not in without]
        if not fits(some):
            continue
        for name in tuple(some):
            if fits({*some} - {name}):
                some.remove(name)
        found[tuple(some)] = None
        for name in some:
            if (more := without | {name}) not in seen:
                seen.add(more)
                waiting.append(more)
    return list(found)


def in_which_calls(sets: Sequence[Sequence[str]], names: Sequence[str]) -> str:
    """``with q given``, ``where P1 or P2 is left out``: these sets of the names, in words."""
    left = [[name for name in names if name not in one] for one in sets]
    if len(names) > 2 and all(len(own) == 1 for own in left):
        return f"where {in_words([name for (name,) in left], 'or')} is left out"
    if len(sets) > 3:
        return f"with {len(sets)} other sets of arguments"
    return f"with {' or with '.join(map(in_words, sets))} given"
