"""What the docstrings of a project call the arguments of its functions (ADR-0055).

A paper writes ``\\epsilon`` for what the code calls ``voidage``. In a function that computes its
formula this shows by itself: with that name the two are the same number at every input. In one
that has a slip nothing shows, so the name stays strange and nobody hears of the slip. Here the
one learns from the others: what a letter turned out to be in at least two functions, it is taken
for in a third that has the same argument, unless a second one of its arguments fits as well.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Final

from ykn.reading.docs import Documented
from ykn.reading.tried import HOLDS

__all__ = ["Customs"]

#: In how many functions a letter has to have had a meaning.
_ENOUGH: Final = 2


@dataclass(slots=True)
class Customs:
    """Letters of formulas, with the arguments that they turned out to be and how often."""

    seen: dict[str, Counter[str]] = field(default_factory=dict)

    def learn(self, found: Documented) -> None:
        """Take over what the names of a formula turned out to be, if the function computes it."""
        if found.verdict in HOLDS:
            for name, own in found.learnt:
                self.seen.setdefault(name, Counter())[own] += 1

    def for_names(
        self, names: Collection[str], arguments: Collection[str]
    ) -> Mapping[str, tuple[str, int]]:
        """Which arguments of a function are meant by names, and in how many others they were."""
        out: dict[str, tuple[str, int]] = {}
        for name in names:
            meant = {
                own: count
                for own, count in self.seen.get(name, {}).items()
                if own in arguments and count >= _ENOUGH
            }
            if len(meant) == 1 and name not in arguments:
                (out[name],) = meant.items()
        return out
