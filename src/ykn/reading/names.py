"""Names of the code, found by what a formula calls them (ADR-0055).

A paper has ``\\Delta P``, ``\\epsilon`` and ``D_i`` where the code has ``dP``, ``eps`` and ``Di``.
Those are the same names in another spelling. ``Re_D`` for ``Re`` is not: it says more, and
:func:`related` tells as much.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Final

__all__ = ["VECTOR", "Names", "Thing", "has_word", "is_applied", "related"]

#: What the name of an arrow or of a bold letter ends with. Without it the length is meant.
VECTOR: Final = "_vec"

#: What a name of a formula stands for: a step of the code, an input that the code does not look
#: at, a number that is set, or several of them.
Thing = int | str | Fraction | tuple["Thing", ...]

_SHORT: Final = {
    "epsilon": "eps",
    "lambda": "lam",
    "lmbda": "lam",
    "lambd": "lam",
    "infinity": "inf",
}
_GREEK: Final = frozenset(
    {"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa"}
    | {"lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi"}
    | {"omega"}
)
#: Words before what they were applied to: ``log_prior``, ``sqrt_n``.
_APPLIED: Final = frozenset(
    {"log", "log2", "log10", "ln", "exp", "sqrt", "cos", "sin", "tan", "half", "inv", "inverse"}
    | {"reciprocal", "square", "squared", "twice"}
)
_PARTS: Final = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")
#: How code writes a difference: ``dP``, ``delta_p``, ``dt``. ``dp`` is the diameter of a particle.
_CHANGE: Final = re.compile(r"[Dd]elta_?(?=[A-Za-z])|d(?=[A-Z]|[tvxyz](?![a-z]))")


def _forms(name: str) -> tuple[str, str, str, str]:
    """A name as it is, without what separates its parts, with short words, without capitals."""
    change = "Δ" if _CHANGE.match(name) else ""
    rest = _CHANGE.sub("", name, count=1) if change else name
    parts = [_SHORT.get(part.lower(), part) for part in _PARTS.findall(rest)]
    plain = re.sub(r"[^A-Za-z0-9]", "", name)
    return name, plain, change + "".join(parts), change + "".join(parts).lower()


def related(name: str, own: str) -> bool:
    """Whether one of two names only says more than the other: ``Re_D`` and ``Re``.

    ``L`` and ``log_likelihood`` are not: one of them is the logarithm of the other.
    """
    if is_applied(own) and not name.lower().startswith(own.partition("_")[0].lower()):
        return False
    one, two = _forms(name)[2].lstrip("Δ"), _forms(own)[2].lstrip("Δ")
    begins = one.startswith(two) or two.startswith(one)
    return bool(one and two) and (begins or _shortened(name, own))


def _shortened(name: str, own: str) -> bool:
    """Whether one of two names has a Greek letter as its initial: ``tau_rho`` and ``tRho``."""
    parts = [[part.lower() for part in _PARTS.findall(each)] for each in (name, own)]
    if len(parts[0]) != len(parts[1]):
        return False
    pairs = [(a, b) for a, b in zip(*parts, strict=True) if a != b]
    alike = any(a == b and len(a) > 1 for a, b in zip(*parts, strict=True))
    return alike and all(a in _GREEK and b == a[0] for a, b in map(_longer_first, pairs))


def _longer_first(pair: tuple[str, str]) -> tuple[str, str]:
    one, two = sorted(pair, key=len, reverse=True)
    return one, two


def is_applied(own: str) -> bool:
    """Whether a name says that a function was applied to something: ``log_prior``."""
    first, mark, rest = own.partition("_")
    return bool(mark and rest) and first.lower() in _APPLIED


def has_word(name: str, own: str) -> bool:
    """Whether a name of the code has what another one begins with as a word: ``first_mu``."""
    return name.partition("_")[0] in own.split("_")


class Names:
    """Names of the code, to be found by what a formula calls them.

    ``sources`` has the name that the source uses where that is another one: what is assigned
    twice is ``x`` there both times, and ``x`` and ``x_2`` here. ``symbols`` are what the
    docstring calls some of them; they count where nothing has the name itself.
    """

    def __init__(
        self,
        things: Mapping[str, Thing],
        sources: Mapping[str, str] | None = None,
        symbols: Mapping[str, str] | None = None,
    ) -> None:
        self.things = things
        self.sources = sources or {}
        self.symbols = {s: own for s, own in (symbols or {}).items() if own in things}
        self._found: dict[str, list[str]] = {}
        self._by: list[dict[str, list[str]]] = [{}, {}, {}, {}]
        for name in things:
            for level, form in enumerate(_forms((sources or {}).get(name, name))):
                self._by[level].setdefault(form, []).append(name)
        for symbol, own in self.symbols.items():
            for level, form in enumerate(_forms(symbol)[:3]):
                self._by[level].setdefault(form, [own])

    def find(self, name: str) -> list[str]:
        """The names that are meant, by the strictest rule under which there are any."""
        if name not in self._found:
            self._found[name] = self._find(name)
        return self._found[name]

    def _find(self, name: str) -> list[str]:
        for level, form in enumerate(_forms(name.removesuffix(VECTOR))):
            # T and t are two things as long as nobody says that they are one
            if form and (level < 3 or len(form) > 1):
                found = self._by[level].get(form)
                if found:
                    return found
        label = name.rpartition("_")[2]  # D_{NPS} is the nominal pipe size, whatever its letter
        return [label] if len(label) > 2 and label.isupper() and label in self.things else []
