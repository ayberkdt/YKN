"""Theories: assumptions with names, results that are derived from them, and what each one needs.

Experimental (ADR-0045 to 0047). A theory is a TOML file (:mod:`ykn.theory.document`). Whether a
result follows from its assumptions is decided by an identity between polynomials that is found by
one part of this package (:mod:`~ykn.theory.search`) and multiplied out by another
(:mod:`~ykn.theory.proofs`). From there the package asks further: which assumptions a result needs
and what happens without them (:mod:`~ykn.theory.needs`), what else follows and what is missing
(:mod:`~ykn.theory.laws`), what stays constant (:mod:`~ykn.theory.conserved`), what the units
allow (:mod:`~ykn.theory.units`), how wrong a result can be when its assumptions are
(:mod:`~ykn.theory.bounds`), and what Lean says about it (:mod:`~ykn.theory.lean`).

Everything is exact and needs only the standard library.
"""

from ykn.theory.document import Theory, load, loads
from ykn.theory.needs import Decider, Frontier, corrections, frontier
from ykn.theory.search import Answer, derive, derive_result

__all__ = [
    "Answer",
    "Decider",
    "Frontier",
    "Theory",
    "corrections",
    "derive",
    "derive_result",
    "frontier",
    "load",
    "loads",
]
