"""pytest plugin: evidence records from real test runs (ROADMAP P3.4, SSS-TST-008).

Enable it with ``-p ykn.evidence.pytest_plugin`` (no installation needed when
``src`` is on the path) or through the ``pytest11`` entry point
``ykn.evidence`` of an installed ``ykn``. It does nothing until asked:

* the ``ykn_claim`` marker maps a test to a claim::

      @pytest.mark.ykn_claim(
          "pkg.mod.method#claim",
          kind="code_test",                      # an evidence kind (default)
          scope={"n": {"points": [1, 10, 100]}},  # the values the test ran (default: those it
                                                 # observes, see below); never a range
          oracle={"kind": "hand_derivation", "revision": "notes-v2"},  # default kind none
      )

  An ``independent_numerical_test`` also states what its oracle shares with the tested
  code, or the audit does not take it as independent (``SE4017``, ADR-0023)::

      oracle={"kind": "independent_implementation", "revision": "scipy 1.17",
              "shared_dependencies": ["lapack dpotrf"]}   # [] when they share nothing

  A malformed marker is a test error (raised during setup), never a silent
  record. A ``...`` in a marker means that it is not written yet: the test is skipped and
  nothing is recorded (``ykn verification compile`` writes such skeletons, ADR-0031).

* ``--ykn-evidence`` (optionally ``=DIR``; default the ``evidence`` setting of
  ``[tool.ykn]`` or ``.science/evidence``) turns recording on. For every
  marked test and every claim marker it writes, after the teardown phase,

  1. a run artifact (:data:`ykn.evidence.runs.ARTIFACT_SCHEMA`): node id,
     claim, kind, scope, oracle, the raw outcome of each phase, the evidence
     outcome derived from them, the subject revision, the test module (its
     project-relative path and the SHA-256 of its bytes at collection, so
     that editing the test makes the record stale), the Git commit and work
     tree state, the environment and the time; stored content-addressed, and
  2. a ``created`` event with the evidence record that points at the artifact
     by URI and SHA-256 digest.

  ``--ykn-config PATH`` names the ``pyproject.toml`` (default: the one in the
  pytest root directory).

The subject revision is computed from the static catalog of the project,
built in memory at session start (nothing is imported for it). A claim whose
method is not in the catalog, or has no subject revision (an implementation
without a source digest), gets no record: such a record could never be
applicable. The terminal summary lists what was written and what was not.

Trust: a record is ``ci_attested`` only when the environment variable ``CI``
is set to a true value (as CI services do) **and** an attestation key is
available in ``YKN_ATTESTATION_KEY`` (optionally named by
``YKN_ATTESTATION_KEY_ID``); the record then carries an HMAC-SHA256
``attestation`` over its fields and its artifact digest
(:mod:`ykn.evidence.attestation`). Without the key, or outside CI, the record
is ``self_declared`` and the terminal summary says why. The code shows that
someone holding the key wrote the record; it does not show that the test is
right, and it does not protect against a stolen key or a malicious CI job
(provenance/04_evidence.md, "Güven düzeyleri").

Declared and observed scope (ADR-0015). A marker's ``scope`` is what the test
says it ran. A test may also report what it did run::

    from ykn.evidence.pytest_plugin import observe

    for n in (1, 10, 100):
        observe("n", n)
        ...

A listed (``points`` or ``set``) dimension that the test observed is narrowed
in the record to the declared values it observed; one with none observed is
dropped, so the record says nothing (``unknown``) about it. A scope is never
widened: an observed value that was not declared is only reported. The
artifact keeps ``declared_scope``, ``observed`` and the differences.

A marker without a ``scope`` leaves it to the test: the record holds the values that the test
observed (ADR-0041). A float is written as a decimal string, ``0.1`` as ``"0.1"``, in a marker
and when it is observed (ADR-0042).

``observe`` reports one dimension at a time, so it cannot say which values ran
together. When two observed dimensions each took several values, the record
would claim every combination; those dimensions are dropped instead (the
check lists them under ``unpaired``). A test that runs some combinations
reports each with ``observe_scenario``::

    for dimension, sigma in ((3, 1), (6, 3)):
        observe_scenario(dimension=dimension, sigma=sigma)
        ...

When the reported combinations are all the combinations of their values, one
record holds them; otherwise each combination gets its own record, so a loop
records what a parametrized test would. Both do nothing when no record is
being made.

Verification and validation studies (ADR-0018, ADR-0019, ADR-0020). A test that measures a
convergence, a coverage or an agreement with measurements reports the raw numbers,
and the audit recomputes the verdict from them
(:mod:`ykn.evidence.order`) instead of trusting the test's own assertion::

    from ykn.evidence.pytest_plugin import observe_coverage, observe_grids, observe_order

    # code verification against an exact or manufactured solution (MES, MMS)
    observe_order([(h, error(h)) for h in (0.1, 0.05, 0.025)], formal_order=2, tolerance=0.1)
    # solution verification on three grids, no exact solution (Richardson, GCI)
    observe_grids([(h, value(h)) for h in (0.4, 0.2, 0.1)], formal_order=2, tolerance=0.1,
                  error_bound=0.01)
    # a UQ method in a manufactured universe (MMU): predicted interval and truth per trial
    observe_coverage(trials, nominal=0.95, confidence=0.95, max_width=0.05)
    # solution verification on four or more grids (least-squares GCI, scattered data)
    observe_lsq_grids([(h, value(h)) for h in hs], formal_order=2, error_bound=0.01)
    # validation against measurements (ASME V&V 20 comparison; area metric)
    observe_validation(simulation=s, measured=d, u_num=un, u_input=ui, u_measured=ud,
                       required=0.5, independence="declared", confidence=0.95,
                       error_distribution="normal")
    observe_area(model_samples, measurements, max_area=0.2)
    # any other study kind (ykn.evidence.reliability), its fields as keyword arguments
    observe_study("metamorphic", relation="rotating the frame rotates the orbit",
                  cases=[{"expected": e, "observed": o} for e, o in pairs], tolerance=1e-9)
    observe_study("nees", statistic="nees", samples=samples, confidence=0.95)
    # search a box for an input where the margin is negative (ADR-0024)
    falsify(lambda e, n: 1e-9 - error(e, n), statement="the error stays below 1e-9",
            box={"e": [0.0, 0.9], "n": {"integer": [8, 64]}}, trials=300, directed=100,
            max_failure_rate=0.01, confidence=0.95)
    # show it in the whole box from points, given how fast the margin can change (ADR-0035);
    # the marker's kind is certified_numeric_bound and its scope states the range, in the
    # unit of the box: {"altitude": {"quantity": {"interval": [100, 900], "unit": "km"}}}
    cover(lambda altitude: 1e-9 - error(altitude), statement="the error stays below 1e-9",
          box={"altitude": [100, 900]}, slopes={"altitude": 4e-12},
          slope_basis="notes, eq. 7", evaluation_error=1e-15)
    # show it in the whole box from the source: the function computes this formula, and the
    # rounding of floats stays below the error (ADR-0052); the function is read, not run
    prove_formula(period, "2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000], "mu": 398600.4418},
                  relative_error=1e-14)

At the end of the run the recorder writes one manifest (ADR-0037, :mod:`ykn.evidence.manifests`):
every marked test that was collected and what became of it, the tests that ``-k`` or ``-m`` left
out, the test files it saw whole, and those that failed or were skipped as a whole. The audit
reports a claim whose tests have no verdict on the current code.

Each writes its numbers, floats as decimal strings, to the run artifact under
``study`` and checks at once what the audit will read (``ValueError`` when the
numbers cannot be judged, or when the test's marker is not a kind and oracle the
study can back: ``ykn.evidence.order.fits``). One study per test.

The plugin does not import pytest: it only defines hook functions, so the
``evidence`` layer stays standard-library only.
"""

from __future__ import annotations

import math
import numbers
import os
import platform
import secrets
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

from ykn._core.canonical import canonical_bytes
from ykn._core.config import ConfigError, ProjectConfig, load_config
from ykn._core.enums import EvidenceKind
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn.catalog.build import collect_inputs
from ykn.evidence.attestation import key_from_environ, sign
from ykn.evidence.cover import MAX_POINTS, refinement
from ykn.evidence.falsification import candidates, read_search
from ykn.evidence.loaded import Loaded
from ykn.evidence.manifests import NO_SELECTION, write_run
from ykn.evidence.marks import MARKER
from ykn.evidence.order import check_study, encode, fits, other_function, scope_misfit
from ykn.evidence.records import (
    ORACLE_KINDS,
    TESTED_KINDS,
    Evidence,
    ranged_dimensions,
    validate_evidence,
)
from ykn.evidence.runs import ARTIFACT_SCHEMA, map_outcome
from ykn.evidence.scope import number, plain, validate_scope, written
from ykn.evidence.store import DEFAULT_EVIDENCE_DIR, EvidenceLog
from ykn.evidence.subject import (
    Digests,
    code_of,
    file_digests,
    implementations,
    static_index,
    subject_revision,
)
from ykn.evidence.worktree import work_tree_state

if TYPE_CHECKING:
    from ykn.reading.project import Sources

__all__ = [
    "MARKER",
    "MarkerError",
    "NotShown",
    "NotWritten",
    "Recorder",
    "cover",
    "falsify",
    "narrow_scope",
    "narrow_scopes",
    "observe",
    "observe_area",
    "observe_coverage",
    "observe_grids",
    "observe_lsq_grids",
    "observe_order",
    "observe_scenario",
    "observe_study",
    "observe_validation",
    "parse_marker",
    "prove_formula",
]

#: Options under which pytest passes over a file, or its marks, without a word.
_BLINDING: Final = ("lf", "noconftest")
_KINDS: Final = frozenset(k.value for k in EvidenceKind)
_TRUE: Final = frozenset({"1", "true", "yes", "on"})
_PLUGIN_NAME: Final = "ykn-evidence-recorder"


class MarkerError(ValueError):
    """A ``ykn_claim`` marker that cannot be turned into a record."""


class NotShown(AssertionError):
    """A test could not show its claim, and found nothing against it either."""


class NotWritten(MarkerError):
    """A ``ykn_claim`` marker that still holds a ``...``: its test is skipped."""


@dataclass(frozen=True)
class ClaimMark:
    """One ``ykn_claim`` marker, validated."""

    claim_id: str
    kind: str
    scope: Mapping[str, Any]
    oracle: Mapping[str, Any]


def _blanks(value: Any, where: str) -> list[str]:
    """The places in a marker argument that hold ``...``."""
    if value is Ellipsis:
        return [where]
    if isinstance(value, Mapping):
        return [b for k, v in value.items() for b in _blanks(v, f"{where}.{k}")]
    if isinstance(value, list | tuple):
        return [b for i, v in enumerate(value) for b in _blanks(v, f"{where}[{i}]")]
    return []


def parse_marker(args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> ClaimMark:
    """Validate the arguments of one ``ykn_claim`` marker (module notes)."""
    blank = [b for name, value in kwargs.items() for b in _blanks(value, name)]
    if blank or Ellipsis in args:
        raise NotWritten(f"{MARKER}: not written yet: {', '.join(blank) or 'the claim_id'}")
    if len(args) != 1 or not isinstance(args[0], str):
        raise MarkerError(f"{MARKER} takes exactly one positional argument, the claim_id")
    unknown = set(kwargs) - {"kind", "scope", "oracle"}
    if unknown:
        raise MarkerError(f"{MARKER}: unknown keyword arguments {sorted(unknown)}")
    kind = kwargs.get("kind", "code_test")
    if kind not in _KINDS:
        raise MarkerError(f"{MARKER}: kind {kind!r} is not an evidence kind")
    scope = kwargs.get("scope") or {}
    oracle = kwargs.get("oracle") or {"kind": "none", "revision": None}
    if not isinstance(scope, Mapping):
        raise MarkerError(f"{MARKER}: scope must be a mapping")
    scope = plain(scope)
    try:
        validate_scope(scope)
    except ValueError as exc:
        raise MarkerError(f"{MARKER}: invalid scope: {exc}") from None
    ranged = ranged_dimensions(scope)
    if kind in TESTED_KINDS and ranged:
        raise MarkerError(
            f"{MARKER}: a test ({kind}) covers the values it ran, not a range; "
            f"scope {ranged} uses interval or quantity (write points or set, or show the range "
            "with a certified_numeric_bound; provenance/04_evidence.md, SSS-PRV-006)"
        )
    if not isinstance(oracle, Mapping) or set(oracle) - {"kind", "revision", "shared_dependencies"}:
        raise MarkerError(f"{MARKER}: oracle is a mapping with kind, revision, shared_dependencies")
    oracle = {"kind": oracle.get("kind"), "revision": oracle.get("revision"), **oracle}
    if oracle["kind"] not in ORACLE_KINDS:
        raise MarkerError(f"{MARKER}: oracle kind {oracle['kind']!r} is not one of {ORACLE_KINDS}")
    # Validate the whole record shape now, so a bad claim_id or scope fails the test.
    probe = {
        "schema_version": "1.0",
        "evidence_id": "EV-0000000000000000",
        "claim_id": args[0],
        "kind": kind,
        "outcome": "not_run",
        "subject_revision": None,
        "scope": dict(scope),
        "oracle": dict(oracle),
        "artifact_uri": None,
        "artifact_digest": None,
        "trust": "self_declared",
        "producer": None,
        "reviewer": None,
        "executed_at": None,
    }
    problems = [p for p in validate_evidence(probe) if p.path != "$.evidence_id"]
    if problems:
        shown = "; ".join(str(p) for p in problems[:3])
        raise MarkerError(f"{MARKER}: {shown}")
    return ClaimMark(args[0], kind, dict(scope), dict(oracle))


def _refuse(error: MarkerError) -> None:
    """Skip the test when its marker is not written yet, else raise the error of its setup."""
    if isinstance(error, NotWritten):
        sys.modules["pytest"].skip(str(error))
    raise error


def _marks(item: Any) -> list[ClaimMark]:
    return [parse_marker(tuple(m.args), dict(m.kwargs)) for m in item.iter_markers(name=MARKER)]


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class _Test:
    marks: list[ClaimMark]
    error: MarkerError | None = None
    phases: dict[str, dict[str, Any]] = field(default_factory=dict)
    test_file: dict[str, str] | None = None
    test_file_problem: str | None = None
    observed: dict[str, list[Any]] = field(default_factory=dict)
    scenarios: list[dict[str, Any]] = field(default_factory=list)
    study: dict[str, Any] | None = None
    #: The test ended with :class:`NotShown`.
    not_shown: bool = False
    #: The scope that the study showed, for a marker without one.
    shown: dict[str, Any] = field(default_factory=dict)
    #: For each claim, the functions that it is about.
    code: dict[str, list[str]] = field(default_factory=dict)
    #: For each mark, its records and their artifacts; ``None`` until the test has ended.
    records: list[dict[str, str]] | None = None


# A session can run inside of a test of another one, so each of these is a pile: the last entry
# counts, and a session takes its own away when it ends.

#: The test being recorded, while its phases run (``observe`` writes to it).
_RUNNING: list[_Test | None] = []
#: The project that is recorded, for each session that records.
_PROJECT: list[ProjectConfig] = []
#: The sources that were read, for each session, by the root of their project.
_READ: list[dict[Path, Sources]] = []


def _running() -> _Test | None:
    return _RUNNING[-1] if _RUNNING else None


def _seen(who: str, name: str, value: Any) -> str | int:
    """An observed value as a record writes it; a number of another library is a number too."""
    if isinstance(value, bool):
        return "true" if value else "false"  # a scope holds text and numbers
    if isinstance(value, str):
        return str(value)
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real) and math.isfinite(value):
        kept: str | int = written(float(value))
        return kept
    kind = f"{value!r}" if isinstance(value, numbers.Real) else type(value).__name__
    raise ValueError(
        f"{who}: {name} is a text or a finite number, not {kind}; give an array or an object "
        "a name, and observe that"
    )


def observe(name: str, value: Any) -> None:
    """Report that the running test ran ``name`` at ``value`` (see the module docstring).

    A value is a text, a finite number or a boolean. Does nothing when no evidence record is
    being made.
    """
    if not isinstance(name, str) or not name:
        raise ValueError("observe: name must be a nonempty string")
    value = _seen("observe", name, value)
    if (test := _running()) is None:
        return
    seen = test.observed.setdefault(name, [])
    if value not in seen:
        seen.append(value)


def observe_scenario(**values: Any) -> None:
    """Report that the running test ran these values together (one scenario).

    A value is a text, a finite number or a boolean. Does nothing when no evidence record is
    being made.
    """
    if not values:
        raise ValueError("observe_scenario: give at least one name=value")
    values = {name: _seen("observe_scenario", name, value) for name, value in values.items()}
    if (test := _running()) is None:
        return
    seen = test.scenarios
    if values not in seen:
        seen.append(values)


def _study(study: dict[str, Any]) -> None:
    """Check a study as the audit will read it and keep it for the running test's artifact."""
    encoded = encode(study)
    found = check_study(encoded, _sources)
    if found["verdict"] == "invalid":
        raise ValueError(f"{study['kind']} study: {'; '.join(found['reasons'])}")
    _keep(encoded, found)


def _keep(study: dict[str, Any], found: Mapping[str, Any]) -> None:
    """Keep a study, and what was found for it, when it fits the claims of the running test."""
    if (test := _running()) is None:
        return
    test.shown = _shown_scope(study["kind"], found["values"])
    for mark in test.marks:
        misfit = fits(study["kind"], mark.kind, _oracle(mark, study)["kind"])
        if misfit is None and mark.scope:
            misfit = scope_misfit(found, mark.scope)
        if misfit is None:
            misfit = other_function(found, test.code.get(mark.claim_id, ()))
        if misfit is not None:
            raise ValueError(f"{study['kind']} study in a test tagged {mark.kind}: {misfit}")
    if test.study is not None:
        raise ValueError("a test reports one verification study")
    test.study = study


def _shown_scope(kind: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """What a formula study was shown for, as the scope of a record (ADR-0052)."""
    if kind != "formula":
        return {}
    from ykn.evidence.formula import shown_scope  # loaded already, by the study

    return shown_scope(values)


def _oracle(mark: ClaimMark, study: Mapping[str, Any] | None) -> dict[str, Any]:
    """The oracle of a record. A formula study compares with no other source: it is a proof."""
    if study is None or study["kind"] != "formula" or mark.oracle["kind"] != "none":
        return dict(mark.oracle)
    return {**mark.oracle, "kind": "certified_bound", "revision": "ykn formula study"}


def observe_order(
    levels: Sequence[tuple[float, float]], *, formal_order: float, tolerance: float
) -> None:
    """Report ``(h, error)`` against an exact or manufactured solution (module docstring)."""
    _study(
        {
            "kind": "order",
            "formal_order": formal_order,
            "tolerance": tolerance,
            "levels": [{"h": h, "error": e} for h, e in levels],
        }
    )


def observe_grids(
    levels: Sequence[tuple[float, float]],
    *,
    formal_order: float,
    tolerance: float,
    error_bound: float,
) -> None:
    """Report ``(h, value)`` of one quantity on three grids (module docstring)."""
    _study(
        {
            "kind": "grid",
            "formal_order": formal_order,
            "tolerance": tolerance,
            "error_bound": error_bound,
            "levels": [{"h": h, "value": v} for h, v in levels],
        }
    )


def observe_coverage(
    trials: Sequence[tuple[float, float, float]],
    *,
    nominal: float,
    confidence: float,
    max_width: float,
) -> None:
    """Report ``(lower, upper, truth)`` per manufactured experiment (module docstring)."""
    _study(
        {
            "kind": "coverage",
            "nominal": nominal,
            "confidence": confidence,
            "max_width": max_width,
            "trials": [{"lower": lo, "upper": hi, "truth": t} for lo, hi, t in trials],
        }
    )


def observe_lsq_grids(
    levels: Sequence[tuple[float, float]], *, formal_order: float, error_bound: float
) -> None:
    """Report ``(h, value)`` of one quantity on four or more grids (module docstring)."""
    _study(
        {
            "kind": "lsq_grid",
            "formal_order": formal_order,
            "error_bound": error_bound,
            "levels": [{"h": h, "value": v} for h, v in levels],
        }
    )


def observe_validation(
    *,
    simulation: float,
    measured: float,
    u_num: float,
    u_input: float,
    u_measured: float,
    required: float,
    independence: str | None = None,
    correlations: Mapping[str, float] | None = None,
    confidence: float | None = None,
    error_distribution: str | None = None,
    degrees_of_freedom: Mapping[str, int] | None = None,
) -> None:
    """Report a simulation result, its measurement and the standard uncertainties.

    The root-sum-square validation uncertainty needs independent errors: pass
    ``independence="declared"`` when the study asserts that, or ``correlations`` (keys
    ``"u_num,u_input"``, ``"u_num,u_measured"``, ``"u_input,u_measured"``; ADR-0021). It is
    one standard deviation of the combined error: ``confidence``, such as 0.95, with
    ``error_distribution`` (``"normal"``, ``"unimodal"`` or ``"any"``) says how often the
    model error lies within ``required``. ``degrees_of_freedom``, such as
    ``{"u_measured": 4}`` for five repeated measurements, widens the normal interval for
    uncertainties estimated from few observations (ADR-0038). A study silent on independence
    or on confidence is ``conditional`` (``SE4016``).
    """
    study: dict[str, Any] = {
        "kind": "validation",
        "simulation": simulation,
        "measured": measured,
        "u_num": u_num,
        "u_input": u_input,
        "u_measured": u_measured,
        "required": required,
    }
    if independence is not None:
        study["independence"] = independence
    if correlations is not None:
        study["correlations"] = dict(correlations)
    if confidence is not None:
        study["confidence"] = confidence
    if error_distribution is not None:
        study["error_distribution"] = error_distribution
    if degrees_of_freedom is not None:
        study["degrees_of_freedom"] = dict(degrees_of_freedom)
    _study(study)


def observe_area(
    predictions: Sequence[float], measurements: Sequence[float], *, max_area: float
) -> None:
    """Report the model's realizations and the measurements of one quantity."""
    _study(
        {
            "kind": "area",
            "predictions": list(predictions),
            "measurements": list(measurements),
            "max_area": max_area,
        }
    )


def observe_study(kind: str, **fields: Any) -> None:
    """Report a study of any kind by its fields (ADR-0020; :mod:`ykn.evidence.reliability`).

    Tuples become lists; the audit reads exactly what :func:`check_study` reads here.
    """
    if "kind" in fields:
        raise ValueError("pass the study kind as the first argument, not as a field")
    _study({"kind": kind, **fields})


def falsify(
    margin: Callable[..., Any],
    *,
    statement: str,
    box: Mapping[str, Any],
    trials: int,
    max_failure_rate: float,
    confidence: float,
    directed: int = 0,
    seed: int | None = None,
) -> dict[str, Any]:
    """Search ``box`` for an input at which ``margin(**input)`` is negative (ADR-0024).

    ``margin`` returns how far the property is from failing: ``tolerance - error``, say. The
    search is reported as a ``falsification`` study (:mod:`ykn.evidence.falsification`), so
    the audit draws the same inputs again. A failing input raises :class:`AssertionError`
    after the whole budget was spent: the failures seen also say how rare they are. Without
    one the computed values are returned. A margin that is not finite is a failure, plus
    infinity excepted.
    """
    __tracebackhide__ = True
    study: dict[str, Any] = {
        "kind": "falsification",
        "statement": statement,
        "box": dict(box),
        "trials": trials,
        "directed": directed,
        "max_failure_rate": max_failure_rate,
        "confidence": confidence,
    }
    if seed is not None:
        study["seed"] = seed
    plan = read_search(encode(study))
    search = candidates(plan.box, plan.seed, plan.trials, plan.directed)
    margins: list[float | None] = []
    point = next(search)
    test = _running()
    stated = {name for mark in (test.marks if test else ()) for name in mark.scope}
    for name in sorted(stated & point.keys()):
        # the test ran drawn values, not the listed ones: the record must not claim those
        observe(name, point[name] if isinstance(point[name], int) else repr(point[name]))
    while True:
        found = float(margin(**point))
        if found == math.inf:
            found = sys.float_info.max
        margins.append(found if math.isfinite(found) else None)
        try:
            point = search.send(margins[-1])
        except StopIteration:
            break
    study["margins"] = margins
    _study(study)
    judged = check_study(encode(study))
    if any(m is None or m < 0.0 for m in margins):
        raise AssertionError(judged["reasons"][0])
    values: dict[str, Any] = judged["values"]
    return values


def cover(
    margin: Callable[..., Any],
    *,
    statement: str,
    box: Mapping[str, Any],
    slopes: Mapping[str, float],
    slope_basis: str,
    evaluation_error: float,
    max_points: int = 1000,
) -> dict[str, Any]:
    """Show that ``margin(**input)`` is not negative anywhere in ``box`` (ADR-0035).

    ``margin`` returns how far the property is from failing, as for :func:`falsify`. In every
    dimension ``slopes`` bounds how fast it can change, ``slope_basis`` says where that bound
    comes from and ``evaluation_error`` bounds the error of a computed margin. The points are
    chosen where they are needed (:func:`ykn.evidence.cover.refinement`) and reported as a
    ``cover`` study, whose covering the audit decides again. A margin below
    ``-evaluation_error``, or one that is not finite, raises :class:`AssertionError`.

    Returns the computed values. When ``max_points`` did not suffice, ``covered`` in them is
    not true and the audit does not count the record: that is no failure of the property, so do
    not assert it.
    """
    __tracebackhide__ = True
    if not 1 <= max_points <= MAX_POINTS:
        raise ValueError(f"max_points must be 1 to {MAX_POINTS}")
    study: dict[str, Any] = {
        "kind": "cover",
        "statement": statement,
        "box": dict(box),
        "slopes": dict(slopes),
        "slope_basis": slope_basis,
        "evaluation_error": evaluation_error,
        "points": [],
    }
    search = refinement(box, slopes, evaluation_error)
    point = next(search)
    while len(study["points"]) < max_points:
        found = float(margin(**point))
        failed = math.isnan(found) or found < -evaluation_error
        # an infinite margin contradicts every slope: the study refuses it as no number
        study["points"].append({"at": point, "margin": found if found > -math.inf else None})
        if failed or found == math.inf:
            break  # one counterexample settles it
        try:
            point = search.send(found)
        except StopIteration:
            break
    _study(study)
    judged = check_study(encode(study))
    values: dict[str, Any] = judged["values"]
    if values["counterexamples"]:
        raise AssertionError(judged["reasons"][0])
    return values


def prove_formula(
    function: Callable[..., Any] | str,
    formula: str,
    *,
    box: Mapping[str, Any],
    relative_error: float | None = None,
    absolute_error: float | None = None,
    where: Sequence[str] = (),
    part: str | None = None,
    given: Mapping[str, Any] | None = None,
    shapes: Mapping[str, int | Sequence[int]] | None = None,
    accept: Sequence[str] = (),
) -> dict[str, Any]:
    """Show from its source that ``function`` computes ``formula`` in all of ``box`` (ADR-0052).

    ``box`` gives every input a number or ``[low, high]``, and ``given`` sets an argument that
    chooses something: ``{"units": "m"}``, ``{"degree": 3}``. ``shapes`` says how long an array is,
    and ``box`` then speaks of each of its numbers: ``shapes={"r": 3}`` with ``"r[0]"``, ``"r[1]"``
    and ``"r[2]"``. The function is not run: its source is read as a formula, compared with the one
    given in exact algebra, and the rounding of floats is bounded. ``accept`` names what is taken
    for granted: ``c_library`` for the accuracy of functions like ``sin``, ``reading`` for what the
    reader could not check, ``where`` for facts that the box does not imply: they are part of what
    the claim says. Returns the computed values. An input at which the formula is wrong raises
    :class:`AssertionError`, and :class:`NotShown` says why the statement is not shown otherwise.
    The audit proves it again.
    """
    __tracebackhide__ = True  # pytest shows the line of the test and the reason
    name = function if isinstance(function, str) else _import_name(function)
    # given={"e": 0.1} says of a number what box={"e": 0.1} says; a record has no floats
    given = dict(given or {})
    box = {**box, **{n: given.pop(n) for n in [*given] if isinstance(given[n], float)}}
    study: dict[str, Any] = {
        "kind": "formula",
        "function": name,
        "formula": formula,
        "box": {n: list(v) if isinstance(v, list | tuple) else v for n, v in box.items()},
    }
    for key, value in (
        ("relative_error", relative_error),
        ("absolute_error", absolute_error),
        ("where", list(where)),
        ("part", part),
        ("given", given),
        ("shapes", {n: list(v) if isinstance(v, tuple) else v for n, v in (shapes or {}).items()}),
        ("accept", list(accept)),
    ):
        if value not in (None, [], {}):
            study[key] = value
    encoded = encode(study)
    judged = check_study(encoded, _sources)
    if judged["verdict"] == "invalid":
        raise ValueError(f"formula study: {'; '.join(judged['reasons'])}")
    _keep(encoded, judged)
    values: dict[str, Any] = judged["values"]
    if judged["verdict"] != "verified":
        refuted = bool(values.get("counterexamples"))
        error = AssertionError if refuted else NotShown
        raise error(f"{name}: {'; '.join(judged['reasons'])}")
    return values


def _import_name(function: Callable[..., Any]) -> str:
    whole = getattr(function, "__wrapped__", function)
    names = getattr(whole, "__module__", None), getattr(whole, "__qualname__", None)
    if None in names:
        raise ValueError("prove_formula takes a function of the project, or its import name")
    return ".".join(map(str, names))


def _sources() -> Sources:
    """The source of the project that is recorded, or of the one that the tests run in."""
    from ykn.reading.project import Sources  # a session without such a study does not need it

    project = _PROJECT[-1] if _PROJECT else load_config()
    root = project.root.resolve()
    read: dict[Path, Sources] = _READ[-1] if _READ else {}  # outside of a session files change
    if root not in read:
        read[root] = Sources.of(project)
    return read[root]


def _ran(
    observed: Mapping[str, list[Any]], scenarios: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The scope that lists every observed value: what a marker without one leaves to the test."""
    values: dict[str, list[Any]] = {name: list(seen) for name, seen in observed.items()}
    for scenario in scenarios:
        for name, value in scenario.items():
            values.setdefault(name, []).append(value)
    return {
        name: {
            "points" if all(number(v) is not None for v in seen) else "set": list(
                dict.fromkeys(seen)
            )
        }
        for name, seen in values.items()
    }


def _listed(constraint: Any) -> str | None:
    kind = next(iter(constraint)) if isinstance(constraint, Mapping) and constraint else None
    return kind if kind in ("points", "set") else None


def narrow_scopes(
    declared: Mapping[str, Any],
    observed: Mapping[str, list[Any]],
    scenarios: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """``(record scopes, check)``: the declared scope narrowed to what the test ran.

    ``observed`` holds the values :func:`observe` reported one dimension at a
    time, ``scenarios`` the combinations :func:`observe_scenario` reported.
    Only listed dimensions (``points``, ``set``) change, and nothing is ever
    added. Several-valued dimensions whose pairing is not known are dropped
    (``unpaired``); combinations that are not all the combinations of their
    values give one scope each.
    """
    values: dict[str, list[Any]] = {}
    for name, seen in observed.items():
        values.setdefault(name, []).extend(v for v in seen if v not in values.get(name, []))
    for scenario in scenarios:
        for name, value in scenario.items():
            row = values.setdefault(name, [])
            if value not in row:
                row.append(value)
    scope: dict[str, Any] = {}
    kept: dict[str, list[Any]] = {}
    not_observed: dict[str, list[Any]] = {}
    not_declared: dict[str, list[Any]] = {}
    for name, constraint in declared.items():
        kind = _listed(constraint)
        if kind is None or name not in values:
            scope[name] = constraint
            continue
        listed = list(constraint[kind])
        seen = values[name]
        missed = [v for v in listed if v not in seen]
        extra = [v for v in seen if v not in listed]
        if missed:
            not_observed[name] = missed
        if extra:
            not_declared[name] = extra
        kept[name] = [v for v in listed if v in seen]
        if kept[name]:
            scope[name] = {kind: kept[name]}
    joint = sorted({n for s in scenarios for n in s if n in kept})
    several = sorted(n for n, k in kept.items() if n not in joint and len(k) > 1)
    unpaired = several if (scenarios and joint) or len(several) > 1 else []
    for name in unpaired:
        scope.pop(name, None)  # which values ran together is not known: say nothing
    check: dict[str, Any] = {
        "not_observed": not_observed,
        "not_declared": not_declared,
        "undeclared_dimensions": sorted(set(values) - set(declared)),
    }
    if unpaired:
        check["unpaired"] = unpaired
    if not joint:
        return [scope], check
    combos: list[dict[str, Any]] = []
    for scenario in scenarios:
        combo = {n: scenario[n] for n in joint if n in scenario}
        if all(v in kept[n] for n, v in combo.items()) and combo and combo not in combos:
            combos.append(combo)
    base = {n: c for n, c in scope.items() if n not in joint}
    if not combos:
        return [base], check
    full = all(set(c) == set(joint) for c in combos)
    product = 1
    for name in joint:
        product *= len({c[name] for c in combos if name in c})
    if full and product == len(combos):
        merged = {
            n: {_listed(declared[n]): [v for v in kept[n] if any(c[n] == v for c in combos)]}
            for n in joint
        }
        return [{**base, **merged}], check
    check["records_per_scenario"] = len(combos)
    return [
        {**base, **{n: {_listed(declared[n]): [v]} for n, v in combo.items()}} for combo in combos
    ], check


def narrow_scope(
    declared: Mapping[str, Any], observed: Mapping[str, list[Any]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(record scope, check)``: :func:`narrow_scopes` without combinations."""
    scopes, check = narrow_scopes(declared, observed)
    return scopes[0], check


def _test_file(
    root: Path, item: Any, known: Digests | None = None
) -> tuple[dict[str, str] | None, str | None]:
    """The project-relative path and digest of the module of ``item``, or why not."""
    where = getattr(item, "path", None) or getattr(item, "fspath", None)
    if where is None:
        return None, "the test has no file"
    path = Path(str(where))
    try:
        relative = path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return None, f"the test file {path} is outside the project root"
    digests = file_digests(root, [relative], known)
    if digests is None:
        return None, f"the test file {relative} cannot be read as a plain project file"
    return {"path": relative, "digest": digests[relative]}, None


def _skip_reason(report: Any) -> str | None:
    """What a skipped test said, as one line of at most 200 characters."""
    found = getattr(report, "longrepr", None)
    if report.outcome != "skipped" or not isinstance(found, tuple) or len(found) != 3:
        return None
    return " ".join(str(found[2]).removeprefix("Skipped: ").split())[:200] or None


def _selection(config: Any) -> dict[str, Any]:
    """What the run was asked for: ``targets`` is empty when it is the whole test suite."""
    root = Path(str(config.rootpath)).resolve()
    start = Path(str(config.invocation_params.dir)).resolve()

    def shown(target: object, base: Path = start) -> str:
        path, mark, rest = str(target).partition("::")
        where = Path(base, path).resolve()
        inside = where == root or root in where.parents
        return (where.relative_to(root).as_posix() if inside else where.name) + mark + rest

    # without arguments pytest collects ``testpaths``, or the directory it was started in
    source = getattr(getattr(config, "args_source", None), "name", "ARGS")
    targets = [] if source == "TESTPATHS" else [shown(target) for target in config.args]
    suite = {shown(path, root) for path in config.getini("testpaths")} or {"."}
    if "." in targets or suite <= set(targets):
        targets = []
    options = [f"--ignore {shown(path)}" for path in config.getoption("ignore", None) or ()]
    options += [f"--ignore-glob {shown(p)}" for p in config.getoption("ignore_glob", None) or ()]
    options += [f"--{name}" for name in _BLINDING if config.getoption(name, False)]
    return {
        "targets": targets,
        "keyword": str(config.getoption("keyword", None) or ""),
        "markers": str(config.getoption("markexpr", None) or ""),
        "options": options,
    }


class Recorder:
    """Collects phase reports of marked tests and writes their evidence."""

    def __init__(
        self,
        project: ProjectConfig,
        directory: str,
        *,
        environ: Mapping[str, str],
        rootpath: Path | None = None,
        selection: Mapping[str, Any] = NO_SELECTION,
    ) -> None:
        self.project = project
        self.log = EvidenceLog(project.root, directory)
        self.session = secrets.token_hex(16)
        self.selection = selection
        root = project.root.resolve()
        start = root if rootpath is None else rootpath.resolve()
        inside = start == root or root in start.parents
        self.rootdir = start.relative_to(root).as_posix() if inside else None
        self.read: Digests = {}  # the test files as they were collected, each read once
        self.collected: dict[str, str] = {}
        self.not_collected: dict[str, str | None] = {}
        self.deselected: dict[str, list[ClaimMark]] = {}
        self.manifest: str | None = None
        self.tests: dict[str, _Test] = {}
        self.around = list(_RUNNING)  # the test of another session that this one runs in
        self.written: list[str] = []
        self.skipped: list[str] = []
        self.failed: list[str] = []
        self.narrowed: list[str] = []
        in_ci = environ.get("CI", "").strip().lower() in _TRUE
        key, no_key = key_from_environ(environ)
        self.key = key if in_ci else None
        self.trust = "ci_attested" if self.key is not None else "self_declared"
        if not in_ci:
            self.attestation_note = "records are self_declared: CI is not set"
        elif key is None:
            self.attestation_note = f"records are self_declared: CI is set but {no_key}"
        else:
            shown = f" (key id {key.key_id})" if key.key_id else ""
            self.attestation_note = f"records are ci_attested and signed with HMAC-SHA256{shown}"
        self.producer = "ykn.evidence.pytest_plugin"
        self.revisions: dict[str, str | None] = {}
        self.functions: dict[str, list[str]] = {}
        self.catalog_problem: str | None = None
        inputs = collect_inputs(project)
        self.loaded = Loaded(project.root, inputs.sources)
        built = inputs.build()
        if built.catalog is None:
            self.catalog_problem = "the catalog has conflicting declarations; nothing is recorded"
        else:
            calls = static_index(project, inputs)
            methods = {entry["method_id"]: entry for entry in built.catalog["methods"]}
            self.functions = {name: implementations(entry) for name, entry in methods.items()}
            self.code_of: Callable[[str], tuple[str, ...]] = cache(
                lambda method_id: code_of(methods[method_id], calls)
            )
            read: Digests = {}
            for entry in built.catalog["methods"]:
                self.revisions[entry["method_id"]] = subject_revision(
                    entry, root=project.root, calls=calls, known=read
                )
        state = work_tree_state(project.root)
        self.work_tree = {
            "status": state.status,
            "head": state.head,
            "reasons": list(state.reasons),
        }

    # --- hooks (registered on the plugin manager) ------------------------------------

    def pytest_collection_modifyitems(self, items: list[Any]) -> None:
        # Markers are read at collection, so a test skipped before setup is still recorded.
        for item in items:
            if any(True for _ in item.iter_markers(name=MARKER)):
                try:
                    test = _Test(_marks(item))
                except MarkerError as exc:
                    test = _Test([], exc)
                for mark in test.marks:
                    method_id = mark.claim_id.partition("#")[0]
                    test.code[mark.claim_id] = self.functions.get(method_id, [])
                test.test_file, test.test_file_problem = _test_file(
                    self.project.root, item, self.read
                )
                self.tests[item.nodeid] = test

    def pytest_deselected(self, items: Sequence[Any]) -> None:
        for item in items:
            self.tests.pop(item.nodeid, None)
            try:
                marks = _marks(item)
            except MarkerError:
                continue  # it names no claim that could miss it
            if marks:
                self.deselected[item.nodeid] = marks

    def pytest_collectreport(self, report: Any) -> None:
        file, inner, _ = str(report.nodeid).partition("::")
        if report.outcome == "failed":
            self.not_collected[file or "."] = None
        elif report.outcome == "skipped":  # importorskip, or a skip outside any test
            self.not_collected.setdefault(file or ".", _skip_reason(report) or "no reason given")
        elif self.rootdir is not None and not inner and self._asked_whole(file):
            place = (PurePosixPath(self.rootdir) / file).as_posix()
            found = file_digests(self.project.root, [place], self.read)
            if found is not None:  # a directory is a collector too
                self.collected[file] = found[place]

    def _asked_whole(self, file: str) -> bool:
        """Whether every test of this file was asked for."""
        asked = self.selection["targets"]
        if any(f"--{name}" in self.selection["options"] for name in _BLINDING):
            return False
        return not any("::" in target for target in asked) or any(
            target == file or file.startswith(f"{target}/") for target in asked
        )

    def pytest_runtest_setup(self, item: Any) -> None:
        test = self.tests.get(item.nodeid)
        _RUNNING[:] = [*self.around, test]
        if test is not None and test.error is not None:  # nothing is recorded for it
            if isinstance(test.error, NotWritten):
                self.skipped.append(f"{item.nodeid}: {test.error}")
            _refuse(test.error)

    def pytest_runtest_makereport(self, item: Any, call: Any) -> None:
        """Remember that a test ended without a verdict; pytest makes its report as ever."""
        test = self.tests.get(item.nodeid)
        error = None if call.excinfo is None else call.excinfo.value
        if test is not None and call.when == "call" and isinstance(error, NotShown):
            test.not_shown = True

    def pytest_runtest_logreport(self, report: Any) -> None:
        if report.when == "teardown":
            _RUNNING[:] = self.around
        test = self.tests.get(report.nodeid)
        if test is None:
            return
        phase: dict[str, Any] = {"outcome": report.outcome}
        if (reason := _skip_reason(report)) is not None:
            phase["reason"] = reason
        if getattr(report, "wasxfail", None) is not None and report.when == "call":
            phase["xfailed" if report.outcome == "skipped" else "xpassed"] = True
        if test.not_shown and report.when == "call":
            phase["not_shown"] = True
        test.phases[report.when] = phase
        if report.when == "teardown":
            self._write(report.nodeid, test)

    def pytest_sessionfinish(self) -> None:
        _RUNNING[:] = self.around  # also when the run was interrupted
        rows = []
        for nodeid, test in self.tests.items():
            outcome, reason = map_outcome(test.phases), "the run ended before this test did"
            if test.records is None:
                outcome = "not_run"
            else:
                said = [p["reason"] for p in test.phases.values() if "reason" in p]
                reason = said[0] if said else ""
            records = test.records or [{} for _ in test.marks]
            for mark, ids in zip(test.marks, records, strict=True):
                rows.append(self._row(nodeid, mark, outcome, reason or None, ids))
        for nodeid, marks in self.deselected.items():
            rows += [self._row(nodeid, mark, "deselected", None, {}) for mark in marks]
        if self.catalog_problem is not None or not (rows or self.not_collected):
            return
        document = {
            "session": self.session,
            "finished_at": _now(),
            "rootdir": self.rootdir,
            "selection": dict(self.selection),
            "collected": {
                file: held
                for file, held in self.collected.items()
                if file not in self.not_collected
            },
            "not_collected": self.not_collected,
            "tests": sorted(rows, key=lambda r: (r["test"], r["claim_id"], r["kind"])),
        }
        try:
            run_id = write_run(self.log, document, self.key)
        except (OSError, ValueError) as exc:
            self.failed.append(f"the run manifest: {exc}")
            return
        silent = sum(r["outcome"] not in ("pass", "fail") for r in rows)
        self.manifest = f"{run_id}: {len(rows)} marked test(s), {silent} without a verdict"
        if self.not_collected:
            self.manifest += f", {len(self.not_collected)} file(s) not collected"

    def _row(
        self,
        nodeid: str,
        mark: ClaimMark,
        outcome: str,
        reason: str | None,
        records: Mapping[str, str],
    ) -> dict[str, Any]:
        return {
            "test": nodeid,
            "claim_id": mark.claim_id,
            "kind": mark.kind,
            "subject_revision": self.revisions.get(mark.claim_id.partition("#")[0]),
            "outcome": outcome,
            "reason": reason,
            "records": dict(records),
        }

    def pytest_terminal_summary(self, terminalreporter: Any, config: Any) -> None:
        problems = [] if self.catalog_problem is None else [self.catalog_problem]
        lines = [f"not recorded: {line}" for line in self.skipped]
        lines += [f"could not record: {line}" for line in self.failed]
        if not config.getoption("--ykn-quiet"):
            where = self.log._relative(self.log.directory)
            said = [f"{len(self.written)} evidence record(s) written to {where}"]
            said += [f"run manifest {self.manifest}"] if self.manifest is not None else []
            said += [f"scope narrowed to the observed values: {line}" for line in self.narrowed]
            lines = [*said, self.attestation_note, *lines]
        if problems or lines:
            terminalreporter.section("ykn evidence")
        for line in [*problems, *lines]:
            terminalreporter.write_line(line)

    # --- writing ---------------------------------------------------------------------

    def _write(self, nodeid: str, test: _Test) -> None:
        test.records = [{} for _ in test.marks]
        if self.catalog_problem is not None:
            return
        outcome = map_outcome(test.phases)
        if test.test_file is None:
            for mark in test.marks:
                self.skipped.append(f"{nodeid} -> {mark.claim_id}: {test.test_file_problem}")
            return
        for mark, made in zip(test.marks, test.records, strict=True):
            method_id = mark.claim_id.partition("#")[0]
            revision = self.revisions.get(method_id)
            if revision is None:
                why = (
                    "not in the catalog"
                    if method_id not in self.revisions
                    else "no subject revision"
                )
                self.skipped.append(f"{nodeid} -> {mark.claim_id}: method {why}")
                continue
            if (copy := self.loaded.other_copy(self.code_of(method_id))) is not None:
                self.skipped.append(
                    f"{nodeid} -> {mark.claim_id}: the test ran an installed copy, {copy}; run "
                    "'ykn test', or install the project with 'pip install -e .'"
                )
                continue
            scopes = [dict(mark.scope or test.shown)]
            oracle = _oracle(mark, test.study)
            check: dict[str, Any] | None = None
            if test.observed or test.scenarios:
                declared = mark.scope or test.shown or _ran(test.observed, test.scenarios)
                scopes, check = narrow_scopes(declared, test.observed, test.scenarios)
                if mark.scope and scopes != [dict(mark.scope)]:
                    many = f" ({len(scopes)} records, one per scenario)" if len(scopes) > 1 else ""
                    self.narrowed.append(f"{nodeid} -> {mark.claim_id}{many}")
            for scope in scopes:
                executed_at = _now()
                artifact: dict[str, Any] = {
                    "schema": ARTIFACT_SCHEMA,
                    "session": self.session,
                    "nodeid": nodeid,
                    "claim_id": mark.claim_id,
                    "kind": mark.kind,
                    "scope": scope,
                    "oracle": oracle,
                    "phases": test.phases,
                    "outcome": outcome,
                    "subject_revision": revision,
                    "test_file": dict(test.test_file),
                    "work_tree": self.work_tree,
                    "environment": {
                        "python": platform.python_version(),
                        "implementation": platform.python_implementation(),
                        "platform": sys.platform,
                        "pytest": str(getattr(sys.modules.get("pytest"), "__version__", "unknown")),
                    },
                    "executed_at": executed_at,
                }
                if check is not None:
                    artifact["declared_scope"] = dict(mark.scope)
                    artifact["observed"] = {k: list(v) for k, v in test.observed.items()}
                    if test.scenarios:
                        artifact["observed_scenarios"] = [dict(s) for s in test.scenarios]
                    artifact["scope_check"] = check
                if test.study is not None:
                    artifact["study"] = test.study
                try:
                    uri, digest = self.log.write_artifact(canonical_bytes(artifact))
                    fields: dict[str, Any] = {
                        "claim_id": mark.claim_id,
                        "kind": mark.kind,
                        "outcome": outcome,
                        "subject_revision": revision,
                        "scope": scope,
                        "oracle": oracle,
                        "artifact_uri": uri,
                        "artifact_digest": digest,
                        "trust": self.trust,
                        "producer": self.producer,
                        "reviewer": None,
                        "executed_at": executed_at,
                        "limitations": [
                            f"produced by the ykn pytest plugin; {self.attestation_note}"
                        ],
                    }
                    evidence = Evidence.create(**fields)
                    if self.key is not None:
                        attestation = sign(evidence.to_dict(), self.key)
                        evidence = Evidence.create(**fields, attestation=attestation)
                    self.log.record(
                        evidence,
                        reason=f"pytest run of {nodeid}",
                        source=self.producer,
                        at=executed_at,
                    )
                except (OSError, SchemaError, EvidenceMismatch, ValueError) as exc:
                    self.failed.append(f"{nodeid} -> {mark.claim_id}: {exc}")
                    break
                self.written.append(evidence.evidence_id)
                made[evidence.evidence_id] = digest


# --- module-level hooks -----------------------------------------------------------------


def _usage_error(message: str) -> Exception:
    # pytest is loaded whenever its hooks run; its UsageError ends the run cleanly.
    error = getattr(sys.modules.get("pytest"), "UsageError", RuntimeError)
    return error(message)


def pytest_addoption(parser: Any) -> None:
    group = parser.getgroup("ykn", "ykn evidence records")
    group.addoption(
        "--ykn-evidence",
        action="store",
        nargs="?",
        const="",
        default=None,
        metavar="DIR",
        help="record evidence for tests marked ykn_claim (DIR defaults to [tool.ykn] evidence "
        f"or {DEFAULT_EVIDENCE_DIR})",
    )
    group.addoption(
        "--ykn-config",
        action="store",
        default=None,
        metavar="PATH",
        help="the pyproject.toml with [tool.ykn] (default: the one in the pytest root directory)",
    )
    group.addoption(
        "--ykn-quiet",
        action="store_true",
        help="report only what could not be recorded ('ykn test' says itself what is shown)",
    )


def pytest_configure(config: Any) -> None:
    config.addinivalue_line(
        "markers",
        f"{MARKER}(claim_id, *, kind='code_test', scope=None, oracle=None): "
        "map this test to a claim; with --ykn-evidence its run becomes an evidence record",
    )
    _READ.append({})
    directory = config.getoption("--ykn-evidence")
    if directory is None:
        return
    given = config.getoption("--ykn-config")
    root = Path(str(config.rootpath))
    try:
        project = load_config(Path(given) if given else None, cwd=root)
    except (ConfigError, OSError) as exc:
        raise _usage_error(f"ykn: {exc}") from None
    chosen = directory or project.evidence or DEFAULT_EVIDENCE_DIR
    if directory:
        target = Path(directory) if Path(directory).is_absolute() else project.root / directory
        if target.is_file() or (target.is_dir() and any(target.rglob("*.py"))):
            # "--ykn-evidence tests" takes "tests" as the evidence directory, not a test path
            raise _usage_error(
                f"ykn: --ykn-evidence would write records into {directory}, which holds "
                "Python code; put the option after the test paths, or use "
                "--ykn-evidence=DIR with an evidence directory"
            )
    try:
        recorder = Recorder(
            project, chosen, environ=os.environ, rootpath=root, selection=_selection(config)
        )
    except ConfigError as exc:
        raise _usage_error(f"ykn: {exc}") from None
    config.pluginmanager.register(recorder, _PLUGIN_NAME)
    _PROJECT.append(project)


def pytest_unconfigure(config: Any) -> None:
    """A session that ends leaves nothing to the one it ran in, or to the next one."""
    if _READ:
        _READ.pop()
    if config.pluginmanager.get_plugin(_PLUGIN_NAME) is not None:
        _PROJECT.pop()


def pytest_runtest_setup(item: Any) -> None:
    """Validate the markers of every test, recording or not (a malformed one is an error)."""
    if item.config.pluginmanager.get_plugin(_PLUGIN_NAME) is None:
        try:
            _marks(item)
        except MarkerError as exc:
            _refuse(exc)
