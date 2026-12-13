"""Trusted condition checkers and the assessment of a contract (ROADMAP P2.4).

A contract names a checker by an identifier such as ``covariance.psd``. The
identifier is looked up in a :class:`CheckerRegistry` built from trusted code;
it is never imported, evaluated or resolved as an attribute path, so catalog
metadata carries declarations only (SSS-PRV-003). An identifier that is not on
the allow-list is refused with :class:`CheckerNotAllowed`; :func:`assess`
reports such a condition as ``unknown`` and never runs anything for it.

Three modes decide which executable conditions run (provenance/02_contracts.md):
``off`` (default; metadata only), ``boundary`` (cheap checkers) and ``audit``
(every allowed checker). Non-executable conditions (analytic, empirical,
intended use) are never run: without an assertion they are ``unknown``.

The two built-in checkers are deliberately small and use the standard library
only. ``covariance.psd`` is a floating-point test within a tolerance, not a
proof of positive semidefiniteness. Its tolerance ``tol`` is relative to the
matrix scale ``s`` (the largest absolute entry): asymmetry up to ``tol * s``
and a pivot down to ``-tol * s`` are accepted. A caller may give ``tol``
(default ``1e-12``) up to :data:`MAX_PSD_TOLERANCE` (``1e-6``); a larger,
negative or non-numeric tolerance is refused and the condition is
``unknown`` with the reason, since with a tolerance near 1 a negative
definite matrix would pass.

A malformed input summary (not a mapping) leaves a condition ``unknown``;
an exception of any kind inside a checker does too. Assessment never raises
on bad input data.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from ykn._core.enums import Check, ConditionKind
from ykn.contracts.logic import ConditionResult, all_of
from ykn.contracts.spec import Condition, MethodSpec

__all__ = [
    "COSTS",
    "DEFAULT_PSD_TOLERANCE",
    "DEFAULT_REGISTRY",
    "MAX_PSD_TOLERANCE",
    "MODES",
    "Checker",
    "CheckerNotAllowed",
    "CheckerRegistry",
    "assess",
    "parse_assertion",
    "require_capability",
]

#: The assessment modes, cheapest first.
MODES: Final = ("off", "boundary", "audit")
#: Cost classes of a checker; ``boundary`` runs only ``cheap`` ones.
COSTS: Final = ("cheap", "expensive")
#: Largest matrix the built-in ``covariance.psd`` checker accepts.
MAX_MATRIX: Final = 512
#: Default tolerance of ``covariance.psd``, relative to the largest absolute entry.
DEFAULT_PSD_TOLERANCE: Final = 1e-12
#: Largest relative tolerance ``covariance.psd`` accepts from a caller.
MAX_PSD_TOLERANCE: Final = 1e-6

_CHECKER_ID: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+")

#: What a checker returns: the check, its reason and an optional safe summary.
Outcome = tuple[Check, str, str | None]
#: A checker body: the contract, the condition and the input summaries.
CheckerFunction = Callable[[MethodSpec, Condition, Mapping[str, Mapping[str, Any]]], Outcome]


class CheckerNotAllowed(ValueError):
    """A contract names a checker that is not on the allow-list."""


@dataclass(frozen=True, slots=True)
class Checker:
    """One allowed checker: identifier, cost class, description and body."""

    checker_id: str
    cost: str
    description: str
    run: CheckerFunction

    def __post_init__(self) -> None:
        if not isinstance(self.checker_id, str) or not _CHECKER_ID.fullmatch(self.checker_id):
            raise ValueError(f"invalid checker id {self.checker_id!r}")
        if self.cost not in COSTS:
            raise ValueError(f"cost must be one of {list(COSTS)}")
        if not callable(self.run):
            raise TypeError("run must be callable")


class CheckerRegistry:
    """An immutable allow-list of checkers, keyed by identifier."""

    def __init__(self, checkers: Iterable[Checker] = ()) -> None:
        table: dict[str, Checker] = {}
        for checker in checkers:
            if not isinstance(checker, Checker):
                raise TypeError(f"expected a Checker, not {checker!r}")
            if checker.checker_id in table:
                raise ValueError(f"checker {checker.checker_id!r} registered twice")
            table[checker.checker_id] = checker
        self._table: Mapping[str, Checker] = MappingProxyType(dict(sorted(table.items())))

    def __contains__(self, checker_id: object) -> bool:
        return isinstance(checker_id, str) and checker_id in self._table

    def ids(self) -> tuple[str, ...]:
        return tuple(self._table)

    def get(self, checker_id: object) -> Checker:
        """The allowed checker ``checker_id``; anything else raises :class:`CheckerNotAllowed`.

        The lookup is a plain dictionary access: the identifier is never
        imported, evaluated or used as an attribute path.
        """
        if not isinstance(checker_id, str) or checker_id not in self._table:
            raise CheckerNotAllowed(f"checker {checker_id!r} is not on the allow-list")
        return self._table[checker_id]

    def with_checkers(self, *checkers: Checker) -> CheckerRegistry:
        """A new registry with ``checkers`` added (trusted code only)."""
        return CheckerRegistry([*self._table.values(), *checkers])


# --- built-in checkers ------------------------------------------------------------------


def _shape_compatible(
    spec: MethodSpec, condition: Condition, inputs: Mapping[str, Mapping[str, Any]]
) -> Outcome:
    """Concrete input shapes bind the declared axes consistently."""
    if not isinstance(inputs, Mapping):
        return Check.UNKNOWN, "the input summaries are not a mapping", None
    bound: dict[str, int] = {}
    unknown: list[str] = []
    for port in spec.inputs:
        summary = inputs.get(port.name, {})
        if not isinstance(summary, Mapping):
            return Check.UNKNOWN, f"{port.name}: the input summary is not a mapping", None
        given = summary.get("shape")
        if given is None:
            unknown.append(port.name)
            continue
        if not isinstance(given, list | tuple) or not all(
            isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in given
        ):
            return Check.FAIL, f"{port.name}: shape is not a list of sizes", None
        if len(given) != len(port.shape):
            return (
                Check.FAIL,
                f"{port.name}: {len(given)} axes given, {len(port.shape)} declared",
                None,
            )
        for axis, size in zip(port.shape, given, strict=True):
            if isinstance(axis, int):
                if axis != size:
                    return Check.FAIL, f"{port.name}: axis of size {axis} given {size}", None
            elif bound.setdefault(axis, size) != size:
                return (
                    Check.FAIL,
                    f"{port.name}: axis {axis!r} is {size} here but {bound[axis]} elsewhere",
                    None,
                )
    observed = ", ".join(f"{k}={v}" for k, v in sorted(bound.items())) or None
    if unknown:
        return Check.UNKNOWN, f"shape not given for {', '.join(unknown)}", observed
    return Check.PASS, "every declared axis binds consistently", observed


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise TypeError(f"not a number: {value!r}")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"not a finite number: {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"not a finite number: {value!r}")
    return number


def _tolerance(value: object) -> tuple[float | None, str]:
    """The relative tolerance a caller gave, or ``None`` and why it is refused."""
    try:
        tol = _number(value)
    except (TypeError, ValueError) as exc:
        return None, f"tolerance refused: {exc}"
    if tol < 0:
        return None, f"tolerance refused: {value!r} is negative"
    if tol > MAX_PSD_TOLERANCE:
        return None, (
            f"tolerance refused: {value!r} exceeds {MAX_PSD_TOLERANCE!r} of the matrix scale; "
            "a larger one would let a matrix with a negative eigenvalue pass"
        )
    return tol, ""


def _psd(matrix: Sequence[Sequence[float]], tol: float) -> tuple[Check, str]:
    """Symmetric positive semidefinite within ``tol`` times the largest absolute entry."""
    n = len(matrix)
    work = [list(row) for row in matrix]
    scale = max(abs(x) for row in work for x in row)
    limit = tol * scale
    for i in range(n):
        for j in range(i + 1, n):
            if abs(work[i][j] - work[j][i]) > limit:
                return Check.FAIL, f"not symmetric at ({i}, {j})"
            work[i][j] = work[j][i] = (work[i][j] + work[j][i]) / 2
    for k in range(n):
        pivot = work[k][k]
        if not math.isfinite(pivot):
            return Check.UNKNOWN, f"elimination overflowed at pivot {k}"
        if pivot < -limit:
            return Check.FAIL, f"negative pivot {pivot!r} at {k}"
        if pivot <= limit:
            if any(abs(work[i][k]) > limit for i in range(k + 1, n)):
                return Check.FAIL, f"zero pivot with a nonzero column at {k}"
            continue
        for i in range(k + 1, n):
            factor = work[i][k] / pivot
            for j in range(k + 1, n):
                work[i][j] -= factor * work[k][j]
    return (
        Check.PASS,
        f"symmetric and positive semidefinite within tolerance {tol!r} of the matrix scale",
    )


def _covariance_psd(
    spec: MethodSpec, condition: Condition, inputs: Mapping[str, Mapping[str, Any]]
) -> Outcome:
    """Every covariance input is symmetric and positive semidefinite within a tolerance."""
    ports = [p for p in spec.inputs if p.semantic.split(".")[0] == "covariance"]
    if not ports:
        return Check.UNKNOWN, "the contract declares no covariance input", None
    if not isinstance(inputs, Mapping):
        return Check.UNKNOWN, "the input summaries are not a mapping", None
    results: list[Check] = []
    reasons: list[str] = []
    for port in ports:
        summary = inputs.get(port.name, {})
        if not isinstance(summary, Mapping):
            results.append(Check.UNKNOWN)
            reasons.append(f"{port.name}: the input summary is not a mapping")
            continue
        value = summary.get("value")
        if value is None:
            results.append(Check.UNKNOWN)
            reasons.append(f"{port.name}: no value given")
            continue
        tol, refused = _tolerance(summary.get("tolerance", DEFAULT_PSD_TOLERANCE))
        if tol is None:
            results.append(Check.UNKNOWN)
            reasons.append(f"{port.name}: {refused}")
            continue
        try:
            if not isinstance(value, list | tuple) or not 0 < len(value) <= MAX_MATRIX:
                raise ValueError(f"expected a square matrix of at most {MAX_MATRIX} rows")
            rows = [[_number(x) for x in row] for row in value]
            if any(len(row) != len(rows) for row in rows):
                raise ValueError("the matrix is not square")
        except (TypeError, ValueError) as exc:
            results.append(Check.FAIL)
            reasons.append(f"{port.name}: {exc}")
            continue
        check, why = _psd(rows, tol)
        results.append(check)
        reasons.append(f"{port.name}: {why}")
    return all_of(results), "; ".join(reasons), None


DEFAULT_REGISTRY: Final = CheckerRegistry(
    [
        Checker(
            "shape.compatible",
            "cheap",
            "concrete input shapes bind the declared shape axes consistently",
            _shape_compatible,
        ),
        Checker(
            "covariance.psd",
            "expensive",
            "covariance inputs are symmetric positive semidefinite within a tolerance",
            _covariance_psd,
        ),
    ]
)


# --- assessment ------------------------------------------------------------------------

_NOT_RUN: Final = {
    ConditionKind.ANALYTIC: "analytic: needs a proof or derivation; none is recorded",
    ConditionKind.EMPIRICAL: "empirical: data can contradict it but not prove it; not asserted",
    ConditionKind.INTENDED_USE: "intended use: needs human review; not asserted",
}


def parse_assertion(condition_id: str, value: object) -> ConditionResult:
    """Turn a caller's assertion (``"pass"`` or ``{"check": ..., "reason": ...}``) into a result.

    An unknown value raises ``ValueError``; ``not_applicable`` without a reason
    is refused by :class:`ConditionResult`.
    """
    reason = ""
    if isinstance(value, Mapping):
        if set(value) - {"check", "reason"}:
            raise ValueError(f"{condition_id}: an assertion has only check and reason")
        reason = value.get("reason", "")
        value = value.get("check")
        if not isinstance(reason, str):
            raise TypeError(f"{condition_id}: reason must be a string")
    if not isinstance(value, str) or value not in {c.value for c in Check}:
        raise ValueError(f"{condition_id}: {value!r} is not one of {[c.value for c in Check]}")
    check = Check(value)
    if check is Check.NOT_APPLICABLE and not reason.strip():
        raise ValueError(f"{condition_id}: not_applicable needs the explicit rule and its reason")
    return ConditionResult(condition_id, check, reason or f"asserted {check.value}")


def assess(
    spec: MethodSpec,
    *,
    inputs: Mapping[str, Mapping[str, Any]] | None = None,
    assertions: Mapping[str, object] | None = None,
    mode: str = "off",
    registry: CheckerRegistry = DEFAULT_REGISTRY,
) -> tuple[ConditionResult, ...]:
    """The value of every condition of ``spec``, in declaration order.

    ``assertions`` are what the caller already knows (``{"A.x": "pass"}``).
    A checker that ran decides together with an assertion: both must agree for
    ``pass``, so an assertion never turns a failed check into a pass. An
    assertion for a condition the contract does not declare is a ``ValueError``.
    Raw input data is never returned; ``observed`` is a short summary.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {list(MODES)}")
    given = dict(assertions or {})
    declared = {c.id for c in spec.conditions}
    extra = sorted(set(given) - declared)
    if extra:
        raise ValueError(f"assertions for conditions {spec.method_id} does not declare: {extra}")
    data = inputs or {}
    results: list[ConditionResult] = []
    for condition in spec.conditions:
        asserted = (
            parse_assertion(condition.id, given[condition.id]) if condition.id in given else None
        )
        ran: ConditionResult | None = None
        if condition.executable:
            ran = _run(condition, spec, data, mode, registry)
        elif asserted is None:
            results.append(ConditionResult(condition.id, Check.UNKNOWN, _NOT_RUN[condition.kind]))
            continue
        if asserted is None:
            assert ran is not None
            results.append(ran)
        elif ran is None or ran.check is Check.UNKNOWN:
            results.append(asserted)
        else:
            check = all_of([ran.check, asserted.check])
            reason = ran.reason
            if check is not ran.check or asserted.check is not ran.check:
                reason = f"{ran.reason}; asserted {asserted.check.value}"
            results.append(ConditionResult(condition.id, check, reason, ran.observed))
    return tuple(results)


def _run(
    condition: Condition,
    spec: MethodSpec,
    data: Mapping[str, Mapping[str, Any]],
    mode: str,
    registry: CheckerRegistry,
) -> ConditionResult:
    try:
        checker = registry.get(condition.checker)
    except CheckerNotAllowed as exc:
        return ConditionResult(condition.id, Check.UNKNOWN, f"refused: {exc}; not run")
    if mode == "off" or (mode == "boundary" and checker.cost != "cheap"):
        return ConditionResult(
            condition.id, Check.UNKNOWN, f"{checker.checker_id} not run in mode {mode!r}"
        )
    try:
        check, reason, observed = checker.run(spec, condition, data)
    except Exception as exc:  # any failure of a checker leaves the condition undecided
        return ConditionResult(
            condition.id,
            Check.UNKNOWN,
            f"{checker.checker_id} failed: {type(exc).__name__}: {exc}"[:500],
        )
    if check is Check.NOT_APPLICABLE and not reason.strip():
        return ConditionResult(condition.id, Check.UNKNOWN, "not_applicable without a reason")
    return ConditionResult(condition.id, check, reason, observed)


def require_capability(spec: MethodSpec, name: str, expected: bool | int | str) -> Check:
    """Match one ``require`` entry against the declared ``capabilities`` only.

    An undeclared capability is ``unknown`` (never inferred from a name); a
    declared value equal in type and value is ``pass``; anything else ``fail``.
    """
    value = spec.capability(name)
    if value is None:
        return Check.UNKNOWN
    same_type = type(value) is type(expected)
    return Check.PASS if same_type and value == expected else Check.FAIL
