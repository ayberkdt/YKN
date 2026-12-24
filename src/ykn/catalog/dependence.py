"""What rests on what: the functions of a project that compute, and what each of them reaches.

A result of a function rests on every function that it calls (ADR-0044). :func:`dependence` reads
that from the source (:class:`ykn.catalog.calls.CallIndex`); nothing is run. It is about the public
functions, since those are what a claim can be made of: what a function reaches through private
helpers, classes and module-level values counts as reached by the function itself.

Left out is what neither computes nor rests on anything that does, such as reading a file.

A call on an object of unknown type is not settled by the source. It is followed when a single
method of the project has that name, and such a pair is marked (``by_name``): a reader has to know
that only the name suggests it. A name that the objects of Python or numpy have as well, such as
``update`` or ``copy``, suggests nothing and is not followed.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ykn.catalog.survey import Project, SurveyedFunction

__all__ = ["Dependence", "dependence"]

_FILE: Final = "close flush name open read readline readlines seek tell write writelines"
_ARRAY: Final = (
    "T all any argmax argmin argsort astype base choose clip compress conj conjugate copy cumprod "
    "cumsum data diagonal dot dtype dump fill flat flatten flags imag item max mean min nbytes "
    "ndim nonzero partition prod ptp put ravel real repeat reshape resize round searchsorted "
    "shape size sort squeeze std strides sum swapaxes take tobytes tofile tolist trace transpose "
    "var view"
)
_BUILTIN: Final = (dict, list, set, str, bytes, int, float, complex)
#: Names that say nothing about whose method is called.
_COMMON: Final = frozenset(
    [*(name for kind in _BUILTIN for name in dir(kind)), *_FILE.split(), *_ARRAY.split()]
)


@dataclass(frozen=True)
class Dependence:
    """The functions by import name, and for each what it rests on directly."""

    functions: Mapping[str, SurveyedFunction]
    rests_on: Mapping[str, tuple[str, ...]]
    by_name: frozenset[tuple[str, str]] = frozenset()  # the pairs that only a name suggests
    left_out: int = 0  # the functions that compute nothing and rest on nothing that does

    def used_by(self) -> dict[str, list[str]]:
        """For each function the ones that rest on it directly."""
        found: dict[str, list[str]] = {name: [] for name in self.functions}
        for name, below in self.rests_on.items():
            for other in below:
                found[other].append(name)
        return found

    def around(self, names: Collection[str]) -> Dependence:
        """The part with ``names``, everything that they rest on and everything on them."""
        kept = {
            *_reached(names, self.rests_on),
            *_reached(names, self.used_by()),
        }
        return self._only(kept)

    def _only(self, kept: Collection[str]) -> Dependence:
        return replace(
            self,
            functions={name: f for name, f in self.functions.items() if name in kept},
            rests_on={
                name: tuple(other for other in below if other in kept)
                for name, below in self.rests_on.items()
                if name in kept
            },
        )


def _last(name: str) -> str:
    return name.rpartition(".")[2]


def _reached(starts: Iterable[str], links: Mapping[str, Iterable[str]]) -> set[str]:
    seen: set[str] = set()
    stack = list(starts)
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(links.get(name, ()))
    return seen


def _called(project: Project, name: str) -> list[tuple[str, bool]]:
    """What the code of ``name`` calls, and whether the source says so.

    A method that goes by its name alone is followed when a single one of the project has the
    name and the name says something.
    """
    called = project.index.callees(name)
    namesakes = Counter(_last(callee) for callee, certain in called if not certain)
    return [
        (callee, certain)
        for callee, certain in called
        if certain or (namesakes[_last(callee)] == 1 and _last(callee) not in _COMMON)
    ]


def dependence(project: Project, keep: Collection[str] = ()) -> Dependence:
    """What the public functions of ``project`` rest on.

    Those of ``keep`` are never left out, not even when their module is private.
    """
    listed = [*project.functions, *(f for f in project.inner if f.symbol in keep)]
    public = {f.symbol: f for f in sorted(listed, key=lambda f: f.symbol)}
    calls: dict[str, list[tuple[str, bool]]] = {}

    def below(start: str, guess: bool) -> set[str]:
        """The public functions that ``start`` calls, itself or through code that is not one."""
        found: set[str] = set()
        seen, stack = {start}, [start]
        while stack:
            at = stack.pop()
            if at not in calls:
                calls[at] = _called(project, at)
            for callee, certain in calls[at]:
                if callee not in seen and (certain or guess):
                    seen.add(callee)
                    (found.add if callee in public else stack.append)(callee)
        return found

    every = {name: below(name, True) for name in public}
    whole = Dependence(
        public,
        {name: tuple(sorted(found)) for name, found in every.items()},
        frozenset((n, other) for n, found in every.items() for other in found - below(n, False)),
    )
    computing = {name for name, f in public.items() if f.numeric} | (set(keep) & public.keys())
    kept = _reached(computing, whole.used_by())
    return replace(whole._only(kept), left_out=len(public) - len(kept))
