"""The optional z3 solver for condition constraints (ADR-0013).

Installed with ``pip install 'ykn[solver]'``. :func:`z3_solver` returns
``None`` when z3 is not installed; z3 is imported on the first check, never
by importing this module.
The unsat core z3 reports is a conflicting subset, not necessarily a minimal
one. A variable declared ``integer`` (ADR-0014) is an integer for z3.
Each check stops after :data:`TIMEOUT_MS` and then answers ``unknown``.
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Sequence
from fractions import Fraction
from typing import Any, Final

from ykn.catalog.constraints import Atom, Solver

__all__ = ["TIMEOUT_MS", "z3_solver"]

#: Most milliseconds one check may take.
TIMEOUT_MS: Final = 5000


def _real(z3: Any, number: int | float) -> Any:
    value = Fraction(number)
    return z3.RealVal(f"{value.numerator}/{value.denominator}")


def z3_solver() -> Solver | None:
    """A :data:`ykn.catalog.constraints.Solver` backed by z3, or ``None``."""
    try:
        if importlib.util.find_spec("z3") is None:
            return None
    except (ImportError, ValueError):
        return None

    def solve(atoms: Sequence[Atom]) -> tuple[str, list[int]]:
        z3: Any = importlib.import_module("z3")
        solver = z3.Solver()
        solver.set("timeout", TIMEOUT_MS)
        variables: dict[str, Any] = {}
        for index, atom in enumerate(atoms):
            left = z3.Sum(
                [
                    _real(z3, coefficient)
                    * variables.setdefault(
                        name, z3.Int(name) if name in atom.integers else z3.Real(name)
                    )
                    for name, coefficient in atom.constraint.terms
                ]
            )
            right = _real(z3, atom.constraint.value)
            relation = {
                "<": left < right,
                "<=": left <= right,
                "==": left == right,
                ">=": left >= right,
                ">": left > right,
            }[atom.constraint.op]
            solver.assert_and_track(relation, z3.Bool(f"atom#{index}"))
        answer = solver.check()
        if answer == z3.sat:
            return "sat", []
        if answer == z3.unsat:
            core = [int(str(b).removeprefix("atom#")) for b in solver.unsat_core()]
            return "unsat", sorted(core)
        return "unknown", []

    return solve
