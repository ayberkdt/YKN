"""Can the quantitative constraints of a set of conditions hold together? (ADR-0013, ADR-0014)

A condition may declare linear constraints over named variables (``n >= 30``,
``sigma > 0``, ``2*a - b <= 1``) and, in its ``variables``, the quantity each
name stands for (ADR-0014): ``{"n": {"quantity": "stats.sample_size", "unit":
"1", "domain": "integer"}}``. :func:`check_conditions` answers for the
constraints of the conditions a composition rests on:

- ``sat``: some values satisfy every constraint. Not evidence.
- ``unsat``: no values do; ``conflict`` names a subset of constraints that
  cannot hold together. The combination needs review; it is not declared
  false, because a constraint is a declaration, not a fact.
- ``unknown``: not decided. Among the reasons: the only conflict found joins
  two conditions through a variable name that neither declares as a quantity
  (``possible_conflict``; the conflict holds only if the names mean the same
  quantity), one quantity is declared with two units or two domains
  (``problems``), or several variables and no solver.
- ``none``: no constraint was declared.

Identity. A declared variable is its ``quantity``: two conditions that declare
``n`` and ``dim`` as ``uq.dimension`` constrain one quantity, and two that
declare ``n`` as different quantities constrain two. An undeclared name is
compared by name, but a conflict that needs it across conditions is only
possible, never ``unsat``. A condition id declared twice (two methods, two
definitions) contributes the constraints of every definition; none is dropped.

Constraints over one variable each are decided here, exactly, with rational
arithmetic: the tightest lower bound of each variable is compared with its
tightest upper bound (over the integers when the variable is declared
``integer``), and the conflict is those two constraints. A constraint over
several variables needs a solver passed in by the caller (the optional
``ykn[solver]`` extra, :mod:`ykn.adapters.solver`); without one the answer is
``unknown`` unless the one-variable constraints already conflict.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Final

from ykn.contracts.spec import Condition, Constraint

__all__ = [
    "MAX_ATOMS",
    "Atom",
    "Resolved",
    "Solver",
    "check",
    "check_conditions",
    "collect",
    "resolve",
]

#: Most constraints :func:`check` considers in one call.
MAX_ATOMS: Final = 1024

#: Prefix of a variable resolved to a declared quantity, and of an undeclared name.
_QUANTITY: Final = "q:"
_NAME: Final = "v:"


@dataclass(frozen=True, slots=True)
class Atom:
    """One constraint of one condition.

    ``constraint`` is over resolved variable identities when the atom comes
    from :func:`resolve` (``written`` keeps the constraint as declared);
    ``integers`` lists the identities that range over the integers.
    """

    condition_id: str
    constraint: Constraint
    integers: frozenset[str] = frozenset()
    written: Constraint | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "constraint": str(self.written or self.constraint),
        }


@dataclass(frozen=True, slots=True)
class Resolved:
    """The atoms of a set of conditions, with what their variable names mean.

    ``atoms`` keep an undeclared name inside its condition id; ``loose``
    joins an undeclared name with every use of the name (with the quantity
    when the name is declared as exactly one quantity elsewhere), as if the
    names meant one quantity. ``shared_names`` maps an undeclared name to the
    condition ids that use the name (only names used by more than one);
    ``problems`` lists quantities declared with two units or two domains.
    """

    atoms: tuple[Atom, ...]
    loose: tuple[Atom, ...] = ()
    shared_names: dict[str, list[str]] = field(default_factory=dict)
    problems: tuple[str, ...] = ()


#: A solver takes the atoms and returns ``("sat" | "unsat" | "unknown", core)``
#: where ``core`` lists the indices of a conflicting subset when unsat.
Solver = Callable[[Sequence[Atom]], tuple[str, list[int]]]


def resolve(conditions: Iterable[Condition]) -> Resolved:
    """The constraints of ``conditions`` over resolved variable identities.

    Each distinct definition counts once; two different definitions of one
    condition id both count.
    """
    distinct: list[Condition] = []
    for condition in conditions:
        if condition not in distinct:
            distinct.append(condition)
    bare: dict[str, set[str]] = {}
    users: dict[str, set[str]] = {}
    named: dict[str, set[str]] = {}
    units: dict[str, set[str]] = {}
    domains: dict[str, set[str]] = {}
    for condition in distinct:
        declared = dict(condition.variables)
        for constraint in condition.constraints:
            for name, _ in constraint.terms:
                users.setdefault(name, set()).add(condition.id)
                variable = declared.get(name)
                if variable is None:
                    bare.setdefault(name, set()).add(condition.id)
                    continue
                named.setdefault(name, set()).add(variable.quantity)
                if variable.unit is not None:
                    units.setdefault(variable.quantity, set()).add(variable.unit)
                domains.setdefault(variable.quantity, set()).add(variable.domain)
    strict: list[Atom] = []
    loose: list[Atom] = []
    for condition in distinct:
        declared = dict(condition.variables)
        for constraint in condition.constraints:
            for out, scoped in ((strict, True), (loose, False)):
                terms = []
                integers = set()
                for name, coefficient in constraint.terms:
                    variable = declared.get(name)
                    if variable is not None:
                        key = _QUANTITY + variable.quantity
                        if variable.domain == "integer":
                            integers.add(key)
                    elif scoped:
                        key = f"{_NAME}{condition.id}:{name}"
                    elif len(named.get(name, ())) == 1:
                        key = _QUANTITY + next(iter(named[name]))
                    else:
                        key = _NAME + name
                    terms.append((key, coefficient))
                written = Constraint(tuple(sorted(terms)), constraint.op, constraint.value)
                out.append(Atom(condition.id, written, frozenset(integers), constraint))
    problems = [
        f"quantity {q} is declared with units {', '.join(sorted(u))}"
        for q, u in sorted(units.items())
        if len(u) > 1
    ] + [
        f"quantity {q} is declared over the reals and over the integers"
        for q, d in sorted(domains.items())
        if len(d) > 1
    ]
    shared = {n: sorted(users[n]) for n in sorted(bare) if len(users[n]) > 1}
    return Resolved(tuple(strict), tuple(loose), shared, tuple(problems))


def collect(conditions: Iterable[Condition]) -> list[Atom]:
    """The atoms of :func:`resolve`, without the identity report."""
    return list(resolve(conditions).atoms)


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
        whole = name in atom.integers
        if op in (">", ">=", "=="):
            bound = (value, op == ">", index)
            if whole:  # an integer above v is at least floor(v) + 1; at least v, ceil(v)
                bound = (
                    Fraction(math.floor(value) + 1 if op == ">" else math.ceil(value)),
                    False,
                    index,
                )
            low[name] = _tighter_low(low.get(name), bound)
        if op in ("<", "<=", "=="):
            bound = (value, op == "<", index)
            if whole:
                bound = (
                    Fraction(math.ceil(value) - 1 if op == "<" else math.floor(value)),
                    False,
                    index,
                )
            high[name] = _tighter_high(high.get(name), bound)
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


def check_conditions(
    conditions: Iterable[Condition], solver: Solver | None = None
) -> dict[str, Any]:
    """:func:`check` over the resolved constraints of ``conditions`` (ADR-0014).

    ``unsat`` only when the constraints conflict with every undeclared name
    kept inside its condition. When they conflict only once undeclared names
    are read as one quantity, the answer is ``unknown`` with
    ``possible_conflict``. A quantity declared with two units or two domains
    makes the answer ``unknown`` with ``problems``. ``shared_names`` lists the
    undeclared names used by more than one condition.
    """
    resolved = resolve(conditions)
    found = check(resolved.atoms, solver)
    found["shared_names"] = resolved.shared_names
    found["problems"] = list(resolved.problems)
    found["possible_conflict"] = []
    if resolved.problems and found["status"] != "none":
        found.update(status="unknown", conflict=[], note="; ".join(resolved.problems))
        return found
    if found["status"] == "unsat" or not resolved.shared_names:
        return found
    loose = check(resolved.loose, solver)
    if loose["status"] == "unsat":
        found.update(
            status="unknown",
            possible_conflict=loose["conflict"],
            conflict=[],
            note="the constraints conflict only if "
            + ", ".join(resolved.shared_names)
            + " in different conditions mean one quantity; no condition declares it "
            "(declare variables, ADR-0014)",
        )
    return found
