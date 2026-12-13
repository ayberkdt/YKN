"""Can the quantitative constraints of a set of conditions hold together? (ADR-0013)

A condition may declare linear constraints over named real variables
(``n >= 30``, ``sigma > 0``, ``2*a - b <= 1``). Two methods that name the same
variable mean the same quantity. :func:`check` answers for the constraints of
the conditions a composition rests on:

- ``sat``: some real values satisfy every constraint. Not evidence.
- ``unsat``: no real values do; ``conflict`` names a subset of constraints
  that cannot hold together. The combination needs review; it is not
  declared false, because a constraint is a declaration, not a fact.
- ``unknown``: not decided.
- ``none``: no constraint was declared.

Constraints over one variable each are decided here, exactly, with rational
arithmetic: the tightest lower bound of each variable is compared with its
tightest upper bound, and the conflict is those two constraints. A constraint
over several variables needs a solver passed in by the caller (the optional
``ykn[solver]`` extra, :mod:`ykn.adapters.solver`); without one the answer is
``unknown`` unless the one-variable constraints already conflict. Variables are
real: a conflict that exists only over integers (``n > 3`` and ``n < 4``) is
not found.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Final

from ykn.contracts.spec import Condition, Constraint

__all__ = [
    "MAX_ATOMS",
    "Atom",
    "Solver",
    "check",
    "collect",
]

#: Most constraints :func:`check` considers in one call.
MAX_ATOMS: Final = 1024


@dataclass(frozen=True, slots=True)
class Atom:
    """One constraint of one condition."""

    condition_id: str
    constraint: Constraint

    def to_dict(self) -> dict[str, Any]:
        return {"condition_id": self.condition_id, "constraint": str(self.constraint)}


#: A solver takes the atoms and returns ``("sat" | "unsat" | "unknown", core)``
#: where ``core`` lists the indices of a conflicting subset when unsat.
Solver = Callable[[Sequence[Atom]], tuple[str, list[int]]]


def collect(conditions: Iterable[Condition]) -> list[Atom]:
    """The constraints of ``conditions``, once per condition id."""
    seen: set[str] = set()
    atoms: list[Atom] = []
    for condition in conditions:
        if condition.id in seen:
            continue
        seen.add(condition.id)
        atoms += [Atom(condition.id, c) for c in condition.constraints]
    return atoms


_Bound = tuple[Fraction, bool, int]  # value, strict, atom index


def _tighter_low(a: _Bound | None, b: _Bound) -> _Bound:
    if a is None or b[0] > a[0] or (b[0] == a[0] and b[1] and not a[1]):
        return b
    return a


def _tighter_high(a: _Bound | None, b: _Bound) -> _Bound:
    if a is None or b[0] < a[0] or (b[0] == a[0] and b[1] and not a[1]):
        return b
    return a


_FLIP: Final = {"<": ">", "<=": ">=", "==": "==", ">=": "<=", ">": "<"}


def _intervals(atoms: Sequence[Atom]) -> list[int] | None:
    """A conflicting pair among one-variable atoms, or ``None`` if none conflict."""
    low: dict[str, _Bound] = {}
    high: dict[str, _Bound] = {}
    for index, atom in enumerate(atoms):
        terms = atom.constraint.terms
        if len(terms) != 1:
            continue
        name, coefficient = terms[0]
        value = Fraction(atom.constraint.value) / Fraction(coefficient)
        op = atom.constraint.op if coefficient > 0 else _FLIP[atom.constraint.op]
        if op in (">", ">=", "=="):
            low[name] = _tighter_low(low.get(name), (value, op == ">", index))
        if op in ("<", "<=", "=="):
            high[name] = _tighter_high(high.get(name), (value, op == "<", index))
    for name in sorted(set(low) & set(high)):
        (lo, lo_strict, i), (hi, hi_strict, j) = low[name], high[name]
        if lo > hi or (lo == hi and (lo_strict or hi_strict)):
            return sorted({i, j})
    return None


def check(atoms: Sequence[Atom], solver: Solver | None = None) -> dict[str, Any]:
    """Decide whether ``atoms`` can hold together; see the module docstring."""
    if not atoms:
        return {"status": "none", "decided_by": None, "conflict": [], "constraints": 0}
    if len(atoms) > MAX_ATOMS:
        return {
            "status": "unknown",
            "decided_by": None,
            "conflict": [],
            "constraints": len(atoms),
            "note": f"more than {MAX_ATOMS} constraints; not checked",
        }
    out: dict[str, Any] = {"constraints": len(atoms)}
    pair = _intervals(atoms)
    if pair is not None:
        return {
            **out,
            "status": "unsat",
            "decided_by": "intervals",
            "conflict": [atoms[i].to_dict() for i in pair],
        }
    if all(len(a.constraint.terms) == 1 for a in atoms):
        return {**out, "status": "sat", "decided_by": "intervals", "conflict": []}
    if solver is None:
        return {
            **out,
            "status": "unknown",
            "decided_by": None,
            "conflict": [],
            "note": "constraints over several variables need a solver: pip install 'ykn[solver]'",
        }
    status, core = solver(atoms)
    if status not in ("sat", "unsat", "unknown"):
        status, core = "unknown", []
    return {
        **out,
        "status": status,
        "decided_by": "z3",
        "conflict": [atoms[i].to_dict() for i in sorted(set(core)) if 0 <= i < len(atoms)]
        if status == "unsat"
        else [],
    }
