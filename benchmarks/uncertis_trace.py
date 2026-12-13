"""Uncertis pilot of the execution trace (ROADMAP P4.2, G4) and impact analysis (P7.1).

    python benchmarks/uncertis_trace.py [--uncertis PATH] [--work DIR] [--catalog full|subset]
                                        [--repeats K] [--edits all|none]
                                        [--dependencies listed|both] [--output FILE]

The workflow is Uncertis's own accuracy check of the orbital cubature
(``tests/test_aerospace_orbit_uncertainty.py``,
``test_mean_error_after_long_propagation``): nominal state, gradient of the
semi-major axis, a 41-line-point directional reference, its Cholesky factor,
the 150-point orbital rule, the 137-point positive degree-seven rule, a
61-line-point check of the reference and three Mahalanobis errors. It runs
twice, plainly (:func:`plain_workflow`) and with every step written through
``ScientificSession`` (:func:`traced_workflow`); the outputs must agree bit
for bit, or the script exits with 1.

The Uncertis tree is only read: it is copied to WORK (a new temporary
directory unless given) and everything runs on the copy. ``--catalog full``
builds the catalog with ``ykn.catalog.build`` over every source root;
``subset`` builds it from the three source files of the Uncertis manifest
only (fast, for tests).

Impact pilot (``--edits all``): the single-function edits of :data:`EDITS`
are applied one at a time to a second copy. Ground truth comes from
re-execution, never from the detector: the workflow is rerun in a fresh
interpreter (an output is affected when any bit changed) and the registered
tests of the claims (``science/ykn/cases.json``) are rerun (a claim is
affected when its test outcome changed). YKN's verdict is
``analyze_impact`` on a graph built from the catalog, the evidence log and
the traced run, for change events derived two ways:

``revision``
    every method whose subject revision changed (the stale-evidence rule);
``symbol``
    one ``code_changed`` event naming the edited function, with its old and
    new AST digest (a comment-only edit is then not effective).

With ``--dependencies both`` two more variants run on the same ground truth.
They drop the hand-written ``x_dependency_files`` of every method (from the
catalog entries built from the copied contracts, in memory) and use the
static call closure of ``ykn.catalog.calls`` instead, built from the source
roots of each copy:

``static_revision``
    every method whose subject revision, computed with the static closure
    and without the listed files, changed;
``static_symbol``
    the ``symbol`` event on a graph whose helper functions are nodes with
    ``calls`` edges (``GraphBuilder.add_catalog(..., calls=...)``).
``dynamic_symbol``
    ``static_symbol``, then an output flag is dropped when a second traced run
    with ``observe_code`` shows the edited function never started while the
    output was computed (``ykn.tracing.lineage.change_effect`` gives
    ``shown_unaffected``). That needs a complete record and an edit confined to
    the body: an edit to decorators, defaults or the signature stays flagged.
    Claims keep the ``static_symbol`` flags (their tests are not traced).

Independent measurement (``--edit-file``, ADR-0012): the edits are read from
a JSON file that someone other than the implementer wrote and committed
before the run; the report records the file's commit and digest and compares
``static_revision.flagged.outputs`` with the ADR-0012 thresholds (miss rate at
most 10 %, false alarm rate at most 50 %). Ground truth still comes from
re-execution, never from the file.

A result is *flagged* when its status needs revalidation (not ``unaffected``
or ``supported``) and *reached* when some event reaches it over graph edges.
Timings depend on the machine; report them with the machine and Python
version, never as general claims.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import difflib
import hashlib
import importlib.util
import inspect
import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.dont_write_bytecode = True

from ykn._core.config import load_config  # noqa: E402
from ykn.catalog.build import Catalog, SourceFile, build_catalog, collect_inputs  # noqa: E402
from ykn.catalog.calls import CallIndex  # noqa: E402
from ykn.catalog.scan import ast_digest  # noqa: E402
from ykn.evidence.store import EvidenceLog, derive_states  # noqa: E402
from ykn.evidence.subject import subject_revision  # noqa: E402
from ykn.experimental.confirm import confirm_impact, parse_junit  # noqa: E402
from ykn.experimental.events import ChangeEvent  # noqa: E402
from ykn.experimental.graph import GraphBuilder  # noqa: E402
from ykn.experimental.impact import analyze_impact, needs_revalidation  # noqa: E402
from ykn.tracing import ScientificSession, structure  # noqa: E402
from ykn.tracing.compare import compare_runs  # noqa: E402
from ykn.tracing.lineage import change_effect  # noqa: E402

RUN_ID = "RUN-0000000000000a11"
ORACLE = "tests/test_aerospace_orbit_uncertainty.py"
ORBIT = "src/uncertis/engineering/aerospace/orbit_uncertainty.py"
DIRECTIONAL = "src/uncertis/measurement/estimation/directional_cubature.py"
POSITIVE = "src/uncertis/measurement/estimation/positive_cubature.py"
SMOOTHER = "src/uncertis/measurement/estimation/unscented_smoother.py"
DENSE = "src/uncertis/numerics/linalg/dense.py"
COPY_DIRS = ("src", "tests", "science", "formal", "docs", ".science")
COPY_FILES = ("pyproject.toml", "LICENSE")
EVIDENCE_DIR = ".science/uncertis-pilot/evidence"
PILOT_METHODS = (
    "pilot.orbit.nominal_state",
    "pilot.linalg.cholesky_semidefinite",
    "pilot.metric.mahalanobis",
)


@dataclass(frozen=True)
class Edit:
    """One single-function edit of the Uncertis copy (``old`` must occur exactly once)."""

    edit_id: str
    path: str
    symbol: str
    old: str
    new: str
    note: str


EDITS: tuple[Edit, ...] = (
    Edit(
        "E01",
        ORBIT,
        "uncertis.engineering.aerospace.orbit_uncertainty.semi_major_axis_gradient",
        "speed2 = math.fsum(c * c for c in v_vec)",
        "speed2 = sum(c * c for c in v_vec)",
        "refactor: plain sum instead of compensated summation of v.v",
    ),
    Edit(
        "E02",
        ORBIT,
        "uncertis.engineering.aerospace.orbit_uncertainty.orbital_cubature_transform",
        "line_points: int = 15,",
        "line_points: int = 17,",
        "tuning: default Gauss-Hermite line points 15 -> 17",
    ),
    Edit(
        "E03",
        DIRECTIONAL,
        "uncertis.measurement.estimation.directional_cubature._gauss_hermite",
        "if abs(step) < 1e-14 * max(1.0, abs(z)):",
        "if abs(step) < 1e-12 * max(1.0, abs(z)):",
        "tolerance: looser Newton stop for Gauss-Hermite nodes (private helper)",
    ),
    Edit(
        "E04",
        DIRECTIONAL,
        "uncertis.measurement.estimation.directional_cubature._complement_basis",
        "sign = -1.0 if u[0] < 0.0 else 1.0",
        "sign = 1.0 if u[0] > 0.0 else -1.0",
        "convention: sign of a zero first entry in the Householder basis (private helper)",
    ),
    Edit(
        "E05",
        DIRECTIONAL,
        "uncertis.measurement.estimation.directional_cubature._place",
        "mean[i] + math.fsum(factor[i][j] * xi[j] for j in range(i + 1))",
        "mean[i] + sum(factor[i][j] * xi[j] for j in range(i + 1))",
        "refactor: plain sum when placing directional points (private helper)",
    ),
    Edit(
        "E06",
        POSITIVE,
        "uncertis.measurement.estimation.positive_cubature._rule7_stored",
        "weights.append(total / len(unit))",
        "weights.append(total * (1.0 / len(unit)))",
        "refactor: multiply by a reciprocal in the stored degree-seven rule (private helper)",
    ),
    Edit(
        "E07",
        POSITIVE,
        "uncertis.measurement.estimation.positive_cubature.positive_cubature_transform",
        "Propagate ``N(mean, covariance)`` through ``f`` with a positive rule.",
        "Propagate ``N(mean, covariance)`` through ``f`` with a positive-weight rule.",
        "docstring only: wording of the summary line",
    ),
    Edit(
        "E08",
        SMOOTHER,
        "uncertis.measurement.estimation.unscented_smoother._moments",
        "cov[i][j] += w * dy[i] * dy[j]",
        "cov[i][j] += w * (dy[i] * dy[j])",
        "refactor: reassociate the covariance outer-product update (shared helper)",
    ),
    Edit(
        "E09",
        DENSE,
        "uncertis.numerics.linalg.dense.cholesky_semidefinite",
        "                current.append(remainder / other[column])\n"
        "            elif abs(remainder) > threshold:",
        "                current.append(remainder * (1.0 / other[column]))\n"
        "            elif abs(remainder) > threshold:",
        "optimisation: multiply by the reciprocal pivot in the Cholesky factor",
    ),
    Edit(
        "E10",
        ORACLE,
        "tests.test_aerospace_orbit_uncertainty.kepler_propagate",
        "if abs(step) < 1e-15 * max(1.0, abs(e_diff)):",
        "if abs(step) < 1e-12 * max(1.0, abs(e_diff)):",
        "tolerance: looser Kepler-equation stop in the propagator the workflow uses",
    ),
    Edit(
        "E11",
        ORBIT,
        "uncertis.engineering.aerospace.orbit_uncertainty.semi_major_axis_gradient",
        "    a = 1.0 / inverse_a\n",
        "    # vis-viva: a = 1 / (2 / r - v.v / mu)\n    a = 1.0 / inverse_a\n",
        "comment only (control: nothing should change)",
    ),
)


# --- the workflow ---------------------------------------------------------------------


def load_uncertis(root: Path) -> SimpleNamespace:
    """The Uncertis functions and the oracle helpers of its orbit test, from ``root``."""
    sys.path.insert(0, str(root / "src"))
    from uncertis.engineering.aerospace import (
        orbital_cubature_transform,
        semi_major_axis_gradient,
    )
    from uncertis.measurement import (
        directional_cubature_transform,
        positive_cubature_transform,
    )
    from uncertis.numerics.linalg import cholesky_semidefinite

    spec = importlib.util.spec_from_file_location("uncertis_pilot_oracle", root / ORACLE)
    assert spec is not None
    assert spec.loader is not None
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    return SimpleNamespace(
        orbital_cubature_transform=orbital_cubature_transform,
        semi_major_axis_gradient=semi_major_axis_gradient,
        directional_cubature_transform=directional_cubature_transform,
        positive_cubature_transform=positive_cubature_transform,
        cholesky_semidefinite=cholesky_semidefinite,
        nominal_state=oracle.nominal_state,
        kepler_propagate=oracle.kepler_propagate,
        PERIOD=oracle.PERIOD,
    )


def mahalanobis(moments: Any, reference: Any, factor: Any) -> float:
    """``sqrt(d' S^-1 d)`` with ``d`` the mean gap and ``S = L L'`` (as in the Uncertis test)."""
    d = [a - b for a, b in zip(moments.mean, reference.mean, strict=True)]
    z: list[float] = []
    for i in range(len(d)):
        z.append((d[i] - sum(factor[i][j] * z[j] for j in range(i))) / factor[i][i])
    return math.sqrt(sum(c * c for c in z))


# The two workflows below are compared line by line (usability cost); keep
# them free of docstrings and comments so the diff counts code only.
def plain_workflow(u: SimpleNamespace) -> dict[str, Any]:
    state = u.nominal_state()
    cov = [[0.0] * 6 for _ in range(6)]
    for i in range(3):
        cov[i][i] = 1.0
        cov[i + 3][i + 3] = 1e-6

    def propagate(x: Any) -> Any:
        return u.kepler_propagate(x, 100.0 * u.PERIOD)

    gradient = u.semi_major_axis_gradient(state[:3], state[3:])
    reference = u.directional_cubature_transform(propagate, state, cov, gradient, 41, 5)
    factor = u.cholesky_semidefinite(reference.covariance)
    directional = u.orbital_cubature_transform(propagate, state, cov)
    isotropic = u.positive_cubature_transform(propagate, state, cov, 7)
    larger = u.directional_cubature_transform(propagate, state, cov, gradient, 61, 7)
    results = {
        "directional": directional,
        "isotropic": isotropic,
        "reference": reference,
        "larger": larger,
    }
    for name, moments in (
        ("error_directional", directional),
        ("error_isotropic", isotropic),
        ("error_larger", larger),
    ):
        results[name] = mahalanobis(moments, reference, factor)
    return results


#: Modules whose functions the dynamic variant records (the oracle module is loaded
#: under this name by :func:`load_uncertis`).
OBSERVED_MODULES = ("uncertis", "uncertis_pilot_oracle")


def _workflow_operations(s: ScientificSession, u: SimpleNamespace) -> dict[str, Any]:
    """The operations of the traced workflow; returns the output handles by name."""
    state = s.apply("pilot.orbit.nominal_state", u.nominal_state)
    cov = [[0.0] * 6 for _ in range(6)]
    for i in range(3):
        cov[i][i] = 1.0
        cov[i + 3][i + 3] = 1e-6
    cov = s.input(cov, semantic="orbit.cartesian.covariance")

    def propagate(x: Any) -> Any:
        return u.kepler_propagate(x, 100.0 * u.PERIOD)

    prop = s.input(propagate, semantic="orbit.state_map")
    gradient = s.apply(
        "uncertis.semi_major_axis_gradient",
        lambda x: u.semi_major_axis_gradient(x[:3], x[3:]),
        inputs=(state,),
    )
    reference = s.apply(
        "uncertis.directional_cubature_transform",
        u.directional_cubature_transform,
        inputs=(prop, state, cov, gradient),
        params={"line_points": 41, "complement_degree": 5},
    )
    factor = s.apply(
        "pilot.linalg.cholesky_semidefinite",
        lambda r: u.cholesky_semidefinite(r.covariance),
        inputs=(reference,),
    )
    directional = s.apply(
        "uncertis.orbital_cubature_transform",
        u.orbital_cubature_transform,
        inputs=(prop, state, cov),
    )
    isotropic = s.apply(
        "uncertis.positive_cubature_transform",
        u.positive_cubature_transform,
        inputs=(prop, state, cov),
        params={"degree": 7},
    )
    larger = s.apply(
        "uncertis.directional_cubature_transform",
        u.directional_cubature_transform,
        inputs=(prop, state, cov, gradient),
        params={"line_points": 61, "complement_degree": 7},
    )
    results = {
        "directional": directional,
        "isotropic": isotropic,
        "reference": reference,
        "larger": larger,
    }
    for name, moments in (
        ("error_directional", directional),
        ("error_isotropic", isotropic),
        ("error_larger", larger),
    ):
        results[name] = s.apply(
            "pilot.metric.mahalanobis", mahalanobis, inputs=(moments, reference, factor)
        )
    return results


def traced_workflow(
    u: SimpleNamespace, catalog: Catalog, observe_code: tuple[str, ...] = ()
) -> tuple[ScientificSession, dict[str, Any]]:
    extra: dict[str, Any] = {"observe_code": observe_code} if observe_code else {}
    with ScientificSession(catalog, run_id=RUN_ID, clock=lambda: None, **extra) as s:
        results = _workflow_operations(s, u)
        for name, handle in results.items():
            s.output(name, handle)
    return s, {name: handle.value for name, handle in results.items()}


def observed_only(root: Path, mode: str) -> int:
    """Run the traced workflow with ``observe_code``, opening the session before Uncertis
    is imported, so import-time code and every cache fill are seen; print the run
    document and the encoded outputs (used in a fresh interpreter by :func:`run_observed`).
    """
    document = full_catalog(root) if mode == "full" else subset_catalog(root)
    catalog = Catalog(document, "<built from the Uncertis copy>")
    with ScientificSession(
        catalog, run_id=RUN_ID, clock=lambda: None, observe_code=OBSERVED_MODULES
    ) as s:
        u = load_uncertis(root)
        results = _workflow_operations(s, u)
        for name, handle in results.items():
            s.output(name, handle)
    outputs = {name: encode(handle.value) for name, handle in results.items()}
    print(json.dumps({"document": s.document(), "outputs": outputs}, sort_keys=True))
    return 0


def run_observed(root: Path, mode: str) -> dict[str, Any]:
    """:func:`observed_only` in a fresh interpreter (Uncertis not imported before)."""
    script = str(Path(__file__).resolve())
    done = subprocess.run(
        [sys.executable, "-B", script, "--observed-only", str(root), "--catalog", mode],
        capture_output=True,
        text=True,
        env=_env(root),
        check=False,
        timeout=900,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip().splitlines()[-1])
    result: dict[str, Any] = json.loads(done.stdout)
    return result


# --- encoding and comparison --------------------------------------------------------------


def encode(value: Any) -> Any:
    """JSON form keeping every bit: floats as ``float.hex``."""
    if isinstance(value, float):
        return value.hex()
    if value is None or isinstance(value, bool | int | str):
        return value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: encode(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, list | tuple):
        return [encode(item) for item in value]
    raise TypeError(f"cannot encode {type(value).__name__}")


def _floats(value: Any) -> list[float]:
    if isinstance(value, str):
        return [float.fromhex(value)]
    if isinstance(value, dict):
        return [x for key in sorted(value) for x in _floats(value[key])]
    if isinstance(value, list):
        return [x for item in value for x in _floats(item)]
    return []


def largest_relative_change(old: Any, new: Any) -> float | None:
    """Largest ``|new - old| / max(|old|, 1e-300)`` over the floats, or None if shapes differ."""
    a, b = _floats(old), _floats(new)
    if len(a) != len(b):
        return None
    return max((abs(y - x) / max(abs(x), 1e-300) for x, y in zip(a, b, strict=True)), default=0.0)


def text_digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


# --- usability cost -------------------------------------------------------------------


def _code_lines(fn: Callable[..., Any]) -> list[str]:
    lines = inspect.getsource(fn).splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def _statements(fn: Callable[..., Any]) -> int:
    tree = ast.parse(inspect.getsource(fn))
    return sum(isinstance(node, ast.stmt) for node in ast.walk(tree)) - 1  # minus the def


def _session_calls(fn: Callable[..., Any]) -> dict[str, int]:
    tree = ast.parse(inspect.getsource(fn))
    counts = {"apply": 0, "input": 0, "output": 0}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "s"
            and node.func.attr in counts
        ):
            counts[node.func.attr] += 1
    return counts


def usability() -> dict[str, Any]:
    """Plain against traced code; the traced workflow is the session shell and its body."""
    parts = (traced_workflow, _workflow_operations)
    plain = _code_lines(plain_workflow)
    traced = [line for part in parts for line in _code_lines(part)]
    matcher = difflib.SequenceMatcher(None, plain, traced, autojunk=False)
    kept = sum(block.size for block in matcher.get_matching_blocks())
    calls: dict[str, int] = {}
    for part in parts:
        for name, count in _session_calls(part).items():
            calls[name] = calls.get(name, 0) + count
    return {
        "measure": "non-blank, non-comment physical lines after ruff format; difflib match",
        "plain_lines": len(plain),
        "traced_lines": len(traced),
        "lines_kept": kept,
        "traced_lines_new_or_changed": len(traced) - kept,
        "plain_lines_removed_or_changed": len(plain) - kept,
        "plain_statements": _statements(plain_workflow),
        "traced_statements": sum(_statements(part) for part in parts),
        "session_calls_in_source": calls,
        "adapter_lambdas": sum(
            isinstance(n, ast.Lambda)
            for part in parts
            for n in ast.walk(ast.parse(inspect.getsource(part)))
        ),
    }


# --- staging and catalogs ---------------------------------------------------------------


def find_uncertis(explicit: str | None) -> Path | None:
    """The Uncertis tree: explicit, ``YKN_UNCERTIS_ROOT``, or ``.venv/uncertis`` of the repo."""
    candidates = [explicit, os.environ.get("YKN_UNCERTIS_ROOT"), str(ROOT / ".venv" / "uncertis")]
    if ROOT.parent.name == "worktrees" and ROOT.parent.parent.name == ".claude":
        candidates.append(str(ROOT.parents[2] / ".venv" / "uncertis"))
    for item in candidates:
        if item and (Path(item) / ORBIT).is_file() and (Path(item) / ORACLE).is_file():
            return Path(item).resolve()
    return None


def stage(source: Path, dest: Path) -> None:
    """Copy what the pilot reads; bytecode, caches and the stored catalog stay behind."""
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache", "catalog.json")
    for name in COPY_DIRS:
        if (source / name).is_dir():
            shutil.copytree(source / name, dest / name, ignore=ignore)
    for name in COPY_FILES:
        shutil.copy2(source / name, dest / name)


def file_digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def full_catalog(root: Path) -> dict[str, Any]:
    config = load_config(cwd=root)
    inputs = collect_inputs(config)
    if inputs.io_failed:
        raise RuntimeError("some Uncertis sources could not be read")
    result = build_catalog(
        inputs.sources,
        settings=inputs.settings,
        sidecars=inputs.sidecars,
        references=inputs.references,
        reference_digests=inputs.reference_digests,
        diagnostics=inputs.diagnostics,
    )
    if result.catalog is None:
        raise RuntimeError(f"{len(result.conflicts)} conflicting declarations")
    return result.catalog


def subset_catalog(root: Path) -> dict[str, Any]:
    """The catalog of the manifest's source files only (sidecars and settings as configured)."""
    manifest = json.loads((root / "science/ykn/manifest.json").read_text(encoding="utf-8"))
    config = load_config(cwd=root)
    inputs = collect_inputs(config, roots=["science"])  # sidecars; its sources are discarded
    sources = [
        SourceFile(rel, "src", (root / rel).read_bytes(), (root / rel).stat().st_size)
        for rel in manifest["source_files"]
    ]
    result = build_catalog(
        sources,
        settings=inputs.settings,
        sidecars=inputs.sidecars,
        references=inputs.references,
        reference_digests=inputs.reference_digests,
    )
    if result.catalog is None:
        raise RuntimeError(f"{len(result.conflicts)} conflicting declarations")
    return result.catalog


def revisions_of(
    catalog: Mapping[str, Any], root: Path, calls: CallIndex | None = None
) -> dict[str, str | None]:
    return {m["method_id"]: subject_revision(m, root=root, calls=calls) for m in catalog["methods"]}


def call_index(root: Path) -> CallIndex:
    """The static call index of the source roots of ``root`` (as ``static_index`` builds it)."""
    inputs = collect_inputs(load_config(cwd=root))
    if inputs.io_failed:
        raise RuntimeError("some Uncertis sources could not be read")
    return CallIndex(inputs.sources, decorator_modules=inputs.settings["decorator_modules"])


def without_listed(catalog: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of the catalog without any hand-written ``x_dependency_files``."""
    document = json.loads(json.dumps(catalog))
    for entry in document["methods"]:
        entry["spec"].pop("x_dependency_files", None)
    return document


ADR_0012: dict[str, Any] = {
    "variant": "static_revision.flagged.outputs",
    "max_miss_rate": 0.10,
    "max_false_alarm_rate": 0.50,
}
EDIT_FIELDS = ("edit_id", "path", "symbol", "old", "new", "note")


def load_edits(path: Path) -> tuple[Edit, ...]:
    """Edits of an ``--edit-file``: ``{"author": str, "edits": [{edit_id, path, ...}]}``."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("author"), str) or not data["author"]:
        raise ValueError(f"{path}: an object with a non-empty 'author' and 'edits'")
    if set(data) != {"author", "edits"}:
        raise ValueError(f"{path}: only the fields 'author' and 'edits' (remove the instructions)")
    rows = data.get("edits")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path}: 'edits' is a non-empty list")
    edits: list[Edit] = []
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != set(EDIT_FIELDS):
            raise ValueError(
                f"{path}: edit {number} has exactly the fields {', '.join(EDIT_FIELDS)}"
            )
        if not all(isinstance(row[key], str) and row[key] for key in EDIT_FIELDS):
            raise ValueError(f"{path}: edit {number}: every field is a non-empty string")
        if row["old"] == row["new"]:
            raise ValueError(f"{path}: edit {number}: 'old' and 'new' are the same")
        edits.append(Edit(**{key: row[key] for key in EDIT_FIELDS}))
    ids = [e.edit_id for e in edits]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: edit ids repeat")
    return tuple(edits)


def preregistration(path: Path) -> dict[str, Any]:
    """The commit that holds ``path`` unchanged; refuses an uncommitted or modified file."""
    root = Path(__file__).resolve().parents[1]
    rel = path.resolve().relative_to(root).as_posix()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    commit = git("log", "-1", "--format=%H", "--", rel)
    if not commit or git("status", "--porcelain", "--", rel):
        raise ValueError(f"{rel}: commit the edit file before the run (ADR-0012)")
    return {
        "path": rel,
        "commit": commit,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def adr_0012_verdict(totals: Mapping[str, Mapping[str, int]]) -> dict[str, Any]:
    """Compare the static, list-free path with the ADR-0012 thresholds."""
    row = totals.get(ADR_0012["variant"])
    if row is None:
        return {**ADR_0012, "verdict": "not measured (run with --dependencies both)"}
    affected, unaffected = row["tp"] + row["fn"], row["fp"] + row["tn"]
    miss = row["fn"] / affected if affected else None
    alarm = row["fp"] / unaffected if unaffected else None
    if miss is None or alarm is None:
        verdict = "undecided: the edits produced no affected or no unaffected output"
    elif miss <= ADR_0012["max_miss_rate"] and alarm <= ADR_0012["max_false_alarm_rate"]:
        verdict = "meets ADR-0012"
    else:
        verdict = "fails ADR-0012"
    return {
        **ADR_0012,
        "counts": dict(row),
        "miss_rate": miss,
        "false_alarm_rate": alarm,
        "verdict": verdict,
    }


def closure_facts(catalog: Mapping[str, Any], calls: CallIndex) -> dict[str, Any]:
    """Per method: size, certainty and unresolved reasons of each implementation's closure."""
    out: dict[str, Any] = {}
    edited = {e.symbol for e in EDITS}
    for entry in catalog["methods"]:
        for item in entry["spec"].get("implementations") or []:
            closure = calls.closure(item["symbol"])
            out[entry["method_id"]] = {
                "symbol": item["symbol"],
                "found": closure.found,
                "complete": closure.complete,
                "truncated": closure.truncated,
                "members": len(closure.members),
                "uncertain_members": sum(not m.certain for m in closure.members),
                "edited_symbols_in_closure": sorted(
                    s for s in edited if s in closure.digests() or s == item["symbol"]
                ),
                "unresolved": [f"{u.symbol}: {u.reason}" for u in closure.unresolved],
            }
    return out


def annotated(catalog: Mapping[str, Any]) -> Catalog:
    """A hypothetical catalog: every method declared pure, the pilot helpers added."""
    document = json.loads(json.dumps(catalog))
    for entry in document["methods"]:
        entry["spec"]["capabilities"] = {**entry["spec"].get("capabilities", {}), "pure": True}
    for method_id in PILOT_METHODS:
        document["methods"].append(
            {
                "method_id": method_id,
                "spec": {"capabilities": {"pure": True}, "citations": [], "implementations": []},
            }
        )
    return Catalog(document, "<annotated in memory>")


# --- trace and lineage ---------------------------------------------------------------------


def hidden_calls(u: SimpleNamespace, catalog: Mapping[str, Any]) -> dict[str, list[str]]:
    """Catalogued methods each catalogued method calls inside itself during the plain workflow.

    Measured with ``sys.setprofile`` (only here, never by YKN): a call to a
    catalogued implementation is attributed to the outermost catalogued
    frame below it. Top-level steps map to their nested methods.
    """
    codes: dict[Any, str] = {}
    for entry in catalog["methods"]:
        for item in entry["spec"].get("implementations") or []:
            module_name, _, name = item["symbol"].rpartition(".")
            fn = inspect.unwrap(getattr(importlib.import_module(module_name), name))
            codes[fn.__code__] = entry["method_id"]
    nested: dict[str, set[str]] = {}

    def profile(frame: Any, event: str, arg: Any) -> None:
        if event != "call" or frame.f_code not in codes:
            return
        method = codes[frame.f_code]
        outer = None
        back = frame.f_back
        while back is not None:
            outer = codes.get(back.f_code, outer)
            back = back.f_back
        if outer is None or outer == method:
            nested.setdefault(method, set())
        else:
            nested.setdefault(outer, set()).add(method)

    sys.setprofile(profile)
    try:
        plain_workflow(u)
    finally:
        sys.setprofile(None)
    return {k: sorted(v) for k, v in sorted(nested.items())}


def missed_methods(
    lineage: Mapping[str, Any], calls: Mapping[str, list[str]]
) -> dict[str, list[str]]:
    """Per output: catalogued methods that ran inside its operations but are not in the report."""
    out = {}
    for name, row in lineage.items():
        if not isinstance(row, Mapping):
            continue
        listed = set(row["methods"]) | set(row["possible_methods"])
        ran = {m for method in row["methods"] for m in calls.get(method, [])}
        out[name] = sorted(ran - listed)
    return out


def lineage_summary(session: ScientificSession, outputs: Iterable[str]) -> dict[str, Any]:
    document = session.document()
    summary: dict[str, Any] = {}
    for name in [*outputs, None]:
        report = session.report(name) if name is not None else session.report(scope="executed")
        summary[name or "executed"] = {
            "trace_complete": report["trace_complete"],
            "reasons": report["reasons"],
            "methods": report["methods"],
            "known_sources": report["known_sources"],
            "possible_methods": report["possible_methods"],
            "possible_sources": report["possible_sources"],
            "operations": len(report["operations"]),
            "structure": structure(document, name),
        }
    return summary


def trace_facts(session: ScientificSession) -> dict[str, Any]:
    events = session.document()["events"]
    kinds: dict[str, int] = {}
    for event in events:
        kinds[event["kind"]] = kinds.get(event["kind"], 0) + 1
    ops = [e for e in events if e["kind"] == "operation"]
    status: dict[str, int] = {}
    for op in ops:
        status[op["catalog_status"]] = status.get(op["catalog_status"], 0) + 1
    return {
        "run_id": session.run_id,
        "events_by_kind": dict(sorted(kinds.items())),
        "operations": len(ops),
        "distinct_methods": len({op["method_id"] for op in ops}),
        "implementation_links": sum(op["implementation"] is not None for op in ops),
        "catalog_status_counts": dict(sorted(status.items())),
        "boundaries": [
            {"boundary": e["boundary"], "detail": e["detail"]}
            for e in events
            if e["kind"] == "boundary"
        ],
        "output_digests_recorded": sum(
            item["digest"] is not None for op in ops for item in op["outputs"]
        ),
    }


def overhead(u: SimpleNamespace, catalog: Catalog, repeats: int) -> dict[str, Any]:
    names = list(plain_workflow(u))
    traced_workflow(u, catalog)  # warm both (Uncertis caches its rules)
    times: dict[str, list[float]] = {"plain": [], "traced": [], "traced_with_lineage": []}
    for _ in range(repeats):
        begin = time.perf_counter()
        plain_workflow(u)
        times["plain"].append(time.perf_counter() - begin)
        begin = time.perf_counter()
        traced_workflow(u, catalog)
        times["traced"].append(time.perf_counter() - begin)
        begin = time.perf_counter()
        session, _ = traced_workflow(u, catalog)
        for name in names:
            session.report(name)
        session.report(scope="executed")
        times["traced_with_lineage"].append(time.perf_counter() - begin)
    out: dict[str, Any] = {"repeats": repeats, "order": "plain, traced, traced+lineage per repeat"}
    for mode, values in times.items():
        out[mode] = {
            "median_s": round(statistics.median(values), 6),
            "min_s": round(min(values), 6),
            "max_s": round(max(values), 6),
        }
    base = statistics.median(times["plain"])
    for mode in ("traced", "traced_with_lineage"):
        extra = statistics.median(times[mode]) - base
        out[mode]["median_overhead_s"] = round(extra, 6)
        out[mode]["median_overhead_pct"] = round(100.0 * extra / base, 3)
    return out


# --- ground truth by re-execution ------------------------------------------------------------


def _env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([str(root / "src"), str(root)])
    return env


def run_plain(root: Path) -> dict[str, Any]:
    """The encoded outputs of the plain workflow on ``root``, in a fresh interpreter."""
    done = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--plain-only", str(root)],
        capture_output=True,
        text=True,
        env=_env(root),
        check=False,
        timeout=900,
    )
    if done.returncode != 0:
        return {"error": (done.stderr or done.stdout).strip().splitlines()[-1:]}
    return {"outputs": json.loads(done.stdout)}


def _case_path(root: Path, case: str) -> str:
    classname, _, test = case.partition("::")
    parts = classname.split(".")
    for size in range(len(parts), 0, -1):
        filename = "/".join(parts[:size]) + ".py"
        if (root / filename).is_file():
            return "::".join((filename, *parts[size:], test))
    raise ValueError(f"no test file for {case}")


def claim_cases(root: Path) -> dict[str, list[str]]:
    records = json.loads((root / "science/ykn/cases.json").read_text(encoding="utf-8"))
    return {r["claim_id"]: list(r["cases"]) for r in records}


def run_cases(root: Path, cases: list[str], junit: Path) -> dict[str, Any]:
    """Outcome of each registered case (``passed``, ``failed``, ``skipped``, ``not_run``)."""
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-p",
        "no:randomly",
        "-o",
        "addopts=",
        "--rootdir",
        str(root),
        "-c",
        str(root / "pyproject.toml"),
        "--junitxml",
        str(junit),
        *[_case_path(root, c) for c in cases],
    ]
    done = subprocess.run(
        command, cwd=root, capture_output=True, text=True, env=_env(root), check=False, timeout=1800
    )
    outcomes = dict.fromkeys(cases, "not_run")
    product: dict[str, str] = {}
    if junit.is_file():
        product = parse_junit(junit.read_bytes())  # what ``revalidate confirm`` reads
        for case in ET.parse(junit).getroot().iter("testcase"):
            key = f"{case.get('classname')}::{case.get('name')}"
            if key not in outcomes:
                continue
            tags = {child.tag for child in case}
            if tags & {"failure", "error"}:
                outcomes[key] = "failed"
            elif "skipped" in tags:
                outcomes[key] = "skipped"
            else:
                outcomes[key] = "passed"
        junit.unlink()
    return {"exit_code": done.returncode, "outcomes": outcomes, "junit": product}


# --- impact -----------------------------------------------------------------------------------


def function_digest(path: Path, qualified: str) -> str | None:
    """AST digest of a top-level function as the scanner records it (decorators removed)."""
    name = qualified.rsplit(".", 1)[-1]
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            bare = ast.FunctionDef(
                name=node.name,
                args=node.args,
                body=node.body,
                decorator_list=[],
                returns=node.returns,
            )
            return ast_digest(bare)
    return None


def definition_digest(path: Path, qualified: str) -> str | None:
    """Digest of everything of a top-level function except its body.

    Decorators, defaults and annotations run when the module is imported, so a
    change there can matter even if the body never runs.
    """
    name = qualified.rsplit(".", 1)[-1]
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            shell = ast.FunctionDef(
                name=node.name,
                args=node.args,
                body=[ast.Pass()],
                decorator_list=node.decorator_list,
                returns=node.returns,
            )
            return ast_digest(shell)
    return None


def observed_name(edit: Edit) -> str:
    """The ``module.qualname`` an ``observe_code`` record uses for the edited function."""
    if edit.path == ORACLE:
        return "uncertis_pilot_oracle." + edit.symbol.rsplit(".", 1)[-1]
    return edit.symbol


def apply_edit(root: Path, edit: Edit) -> bytes:
    """Apply ``edit`` in place; return the original bytes for the restore."""
    path = root / edit.path
    original = path.read_bytes()
    old, new = edit.old.encode("utf-8"), edit.new.encode("utf-8")
    if b"\r\n" in original:  # some Uncertis files use CRLF line ends
        old, new = old.replace(b"\n", b"\r\n"), new.replace(b"\n", b"\r\n")
    if original.count(old) != 1:
        raise ValueError(f"{edit.edit_id}: the old text occurs {original.count(old)} times")
    path.write_bytes(original.replace(old, new))
    return original


def score(flags: Mapping[str, bool], truth: Mapping[str, bool | None]) -> dict[str, Any]:
    out: dict[str, Any] = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
    out.update({"misses": [], "false_alarms": [], "no_ground_truth": []})
    for node, flagged in sorted(flags.items()):
        actual = truth.get(node)
        if actual is None:
            out["no_ground_truth"].append(node)
        elif actual and flagged:
            out["tp"] += 1
        elif actual:
            out["fn"] += 1
            out["misses"].append(node)
        elif flagged:
            out["fp"] += 1
            out["false_alarms"].append(node)
        else:
            out["tn"] += 1
    return out


def impact_pilot(
    source: Path,
    base: Path,
    work: Path,
    catalog: Mapping[str, Any],
    document: Mapping[str, Any],
    in_process: Mapping[str, Any],
    static: bool = False,
    dynamic: Mapping[str, Any] | None = None,
    catalog_mode: str = "subset",
) -> dict[str, Any]:
    started = time.perf_counter()
    for edit in EDITS:  # fail before minutes of re-execution, not in the middle
        (base / edit.path).write_bytes(apply_edit(base, edit))
    builder = GraphBuilder()
    revisions = builder.add_catalog(catalog["methods"], root=base)
    contents = EvidenceLog(base, EVIDENCE_DIR).read()
    states, problems = derive_states(contents.events)
    records = [s.evidence for s in states.values() if s.status == "active" and s.evidence]
    builder.add_evidence(records, revisions)
    output_nodes = builder.add_run(document)
    graph = builder.build()
    graphs = {"revision": graph, "symbol": graph}
    static_facts: dict[str, Any] | None = None
    if static:
        begin = time.perf_counter()
        base_calls = call_index(base)
        static_builder = GraphBuilder()
        static_revisions = static_builder.add_catalog(
            without_listed(catalog)["methods"], root=base, calls=base_calls
        )
        static_builder.add_evidence(records, static_revisions)
        static_builder.add_run(document)
        static_graph = static_builder.build()
        graphs.update(static_revision=static_graph, static_symbol=static_graph)
        if dynamic is not None:
            graphs["dynamic_symbol"] = static_graph
        static_facts = {
            "index_and_graph_s": round(time.perf_counter() - begin, 3),
            "graph": {
                "nodes": len(static_graph.nodes),
                "edges": len(static_graph.document["edges"]),
                "calls_edges": sum(
                    e["relation"] == "calls" for e in static_graph.document["edges"]
                ),
                "uncertain_calls_edges": sum(
                    e["relation"] == "calls" and not e["certain"]
                    for e in static_graph.document["edges"]
                ),
                "incomplete_nodes": sum(
                    not n["dependencies_complete"] for n in static_graph.nodes.values()
                ),
            },
            "closures": closure_facts(catalog, base_calls),
        }
        subset_static_base = revisions_of(without_listed(subset_catalog(base)), base, base_calls)
        static_facts["subset_revisions_match_graph"] = subset_static_base == static_revisions
    applicability: dict[str, int] = {}
    for node in graph.nodes.values():
        if node["kind"] == "evidence":
            key = str(node["applicability"])
            applicability[key] = applicability.get(key, 0) + 1
    subset_base = revisions_of(subset_catalog(base), base)
    cases = claim_cases(base)
    all_cases = sorted({c for listed in cases.values() for c in listed})
    baseline_plain = run_plain(base)
    baseline_cases = run_cases(base, all_cases, work / "junit-base.xml")
    claims = [n for n in graph.results() if graph.kind(n) == "claim"]
    edited_root = work / "edited"
    stage(source, edited_root)
    rows = []
    for edit in EDITS:
        before = function_digest(edited_root / edit.path, edit.symbol)
        shell_before = definition_digest(edited_root / edit.path, edit.symbol)
        original = apply_edit(edited_root, edit)
        try:
            after = function_digest(edited_root / edit.path, edit.symbol)
            body_only = definition_digest(edited_root / edit.path, edit.symbol) == shell_before
            plain = run_plain(edited_root)
            rerun: dict[str, Any] = {"error": None, "seconds": None, "comparison": None}
            if dynamic is not None:  # the traced re-run behind ``dynamic_symbol_rerun``
                begin = time.perf_counter()
                try:
                    after_run = run_observed(edited_root, catalog_mode)
                    rerun["comparison"] = compare_runs(dynamic, after_run["document"])
                except (RuntimeError, subprocess.TimeoutExpired) as exc:
                    rerun["error"] = str(exc)[:300]
                rerun["seconds"] = round(time.perf_counter() - begin, 3)
            outcome = run_cases(edited_root, all_cases, work / f"junit-{edit.edit_id}.xml")
            edited_catalog = subset_catalog(edited_root)
            now = revisions_of(edited_catalog, edited_root)
            if static:
                static_now = revisions_of(
                    without_listed(edited_catalog), edited_root, call_index(edited_root)
                )
        finally:
            (edited_root / edit.path).write_bytes(original)
        truth: dict[str, bool | None] = {}
        magnitude: dict[str, float | None] = {}
        for node in output_nodes:
            name = node.rsplit("/", 1)[-1]
            if "outputs" not in plain:
                truth[node], magnitude[node] = True, None
                continue
            old, new = baseline_plain["outputs"][name], plain["outputs"][name]
            truth[node] = old != new
            magnitude[node] = largest_relative_change(old, new)
        for claim in claims:
            listed = cases.get(claim.split(":", 1)[1], [])
            pairs = [(baseline_cases["outcomes"][c], outcome["outcomes"][c]) for c in listed]
            if not pairs or any("skipped" in p or "not_run" in p for p in pairs):
                truth[claim] = None
            else:
                truth[claim] = any(a != b for a, b in pairs)
        events = {
            "revision": [
                ChangeEvent(
                    "code_changed",
                    f"method:{method_id}",
                    subset_base[method_id],
                    now[method_id],
                    f"{edit.edit_id}: subject revision changed",
                )
                for method_id in sorted(now)
                if now[method_id] != subset_base[method_id]
            ],
            "symbol": [
                ChangeEvent(
                    "code_changed",
                    f"implementation:{edit.symbol}",
                    before,
                    after,
                    f"{edit.edit_id}: {edit.note}",
                )
            ],
        }
        if static:
            events["static_revision"] = [
                ChangeEvent(
                    "code_changed",
                    f"method:{method_id}",
                    subset_static_base[method_id],
                    static_now[method_id],
                    f"{edit.edit_id}: subject revision with the static closure changed",
                )
                for method_id in sorted(static_now)
                if static_now[method_id] != subset_static_base[method_id]
            ]
            events["static_symbol"] = events["symbol"]
            if dynamic is not None:
                events["dynamic_symbol"] = events["symbol"]
        verdicts = {}
        flags_of: dict[str, dict[str, bool]] = {}
        for variant, listed_events in events.items():
            graph = graphs[variant]
            report = analyze_impact(graph, listed_events)
            results = {r["node"]: r for r in report["results"]}
            flagged = {n: needs_revalidation(r) for n, r in results.items()}
            reached = {n: bool(r["events"]) for n, r in results.items()}
            effects: dict[str, str] = {}
            if variant == "dynamic_symbol" and dynamic is not None:
                for node in output_nodes:
                    effects[node] = change_effect(
                        dynamic,
                        node.rsplit("/", 1)[-1],
                        observed_name(edit),
                        body_only=body_only,
                    )
                    if effects[node] == "shown_unaffected":
                        flagged[node] = reached[node] = False
            flags_of[variant] = dict(flagged)
            verdicts[variant] = {
                "events": [{"target": e.target, "effective": e.effective} for e in listed_events],
                "target_in_graph": [e.target in graph.nodes for e in listed_events],
                "status": {n: r["status"] for n, r in sorted(results.items())},
                "dynamic_effect": dict(sorted(effects.items())),
                "flagged": {
                    "outputs": score({n: flagged[n] for n in output_nodes}, truth),
                    "claims": score({n: flagged[n] for n in claims}, truth),
                },
                "reached": {
                    "outputs": score({n: reached[n] for n in output_nodes}, truth),
                    "claims": score({n: reached[n] for n in claims}, truth),
                },
            }
        agreement: dict[str, int] = {}
        if rerun["comparison"] is not None and "dynamic_symbol" in flags_of:
            digest_outcome = {
                f"output:{dynamic['run_id']}/{r['output']}": r["outcome"]
                for r in rerun["comparison"]["outputs"]
            }
            for node in output_nodes:
                found = digest_outcome.get(node, "undetermined")
                key = f"digest_{found}/value_{'changed' if truth[node] else 'unchanged'}"
                agreement[key] = agreement.get(key, 0) + 1
            # the product command's logic: ``revalidate confirm`` with runs and JUnit files
            predicted = {
                "results": [
                    {"node": n, "status": "stale_evidence" if flag else "unaffected"}
                    for n, flag in flags_of["dynamic_symbol"].items()
                ]
            }
            found_confirm = confirm_impact(
                predicted,
                rerun["comparison"],
                cases={c.split(":", 1)[1]: cases.get(c.split(":", 1)[1], []) for c in claims},
                tests_before=baseline_cases["junit"],
                tests_after=outcome["junit"],
            )
            confirmed = dict(flags_of["dynamic_symbol"])
            for row in [*found_confirm["outputs"], *found_confirm["claims"]]:
                if row["verdict"] == "cleared":
                    confirmed[row["node"]] = False
            cell = {
                "outputs": score({n: confirmed[n] for n in output_nodes}, truth),
                "claims": score({n: confirmed[n] for n in claims}, truth),
            }
            verdicts["dynamic_symbol_rerun"] = {
                "events": verdicts["dynamic_symbol"]["events"],
                "rerun_seconds": rerun["seconds"],
                "digest_vs_value": dict(sorted(agreement.items())),
                "confirm_counts": found_confirm["counts"],
                "untouched": len(found_confirm["untouched"]),
                "flagged": cell,
                "reached": cell,
            }
        rows.append(
            {
                "edit": dataclasses.asdict(edit),
                "rerun_error_traced": rerun["error"],
                "function_ast_changed": before != after,
                "body_only": body_only,
                "rerun_error": plain.get("error"),
                "pytest_exit_code": outcome["exit_code"],
                "case_outcomes": outcome["outcomes"],
                "outputs_changed": sorted(n for n in output_nodes if truth[n]),
                "largest_relative_change": magnitude,
                "claims_outcome_changed": sorted(c for c in claims if truth.get(c)),
                "claims_without_ground_truth": sorted(c for c in claims if truth.get(c) is None),
                "variants": verdicts,
            }
        )
    graph = graphs["revision"]
    totals: dict[str, Any] = {}
    for variant in dict.fromkeys(v for row in rows for v in row["variants"]):
        for mode in ("flagged", "reached"):
            for kind in ("outputs", "claims"):
                agg = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
                for row in rows:
                    if variant not in row["variants"]:
                        continue
                    cell = row["variants"][variant][mode][kind]
                    for key in agg:
                        agg[key] += cell[key]
                totals[f"{variant}.{mode}.{kind}"] = agg
    return {
        "graph": {
            "nodes": len(graph.nodes),
            "edges": len(graph.document["edges"]),
            "graph_complete": graph.complete,
            "results": len(graph.results()),
            "outputs": output_nodes,
            "claims": claims,
            "evidence_records": len(records),
            "evidence_log_problems": len(problems) + len(contents.diagnostics),
            "evidence_applicability": dict(sorted(applicability.items())),
            "incomplete_nodes": sum(not n["dependencies_complete"] for n in graph.nodes.values()),
        },
        "subset_revisions_match_graph": subset_base == revisions,
        "static": static_facts,
        "baseline": {
            "plain_rerun_ok": "outputs" in baseline_plain,
            "plain_rerun_equals_in_process": baseline_plain.get("outputs") == in_process,
            "pytest_exit_code": baseline_cases["exit_code"],
            "case_outcomes": baseline_cases["outcomes"],
        },
        "ground_truth": {
            "outputs": "changed when any bit of the re-executed output differs",
            "claims": "changed when a registered test outcome differs; skipped -> none",
        },
        "edits": rows,
        "totals": totals,
        "wall_s": round(time.perf_counter() - started, 3),
    }


# --- main -------------------------------------------------------------------------------------


def plain_only(root: Path) -> int:
    u = load_uncertis(root)
    print(json.dumps({k: encode(v) for k, v in plain_workflow(u).items()}, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--uncertis", help="Uncertis tree (read only)")
    parser.add_argument("--work", help="empty or missing directory for the copies")
    parser.add_argument("--catalog", choices=("full", "subset"), default="full")
    parser.add_argument("--repeats", type=int, default=21)
    parser.add_argument("--edits", choices=("all", "none"), default="all")
    parser.add_argument(
        "--dependencies",
        choices=("listed", "both"),
        default="listed",
        help="both: also the static call closure instead of the listed files",
    )
    parser.add_argument("--output", help="also write the JSON report here")
    parser.add_argument(
        "--edit-file",
        help="committed JSON edits written by someone other than the implementer (ADR-0012)",
    )
    parser.add_argument("--plain-only", help=argparse.SUPPRESS)
    parser.add_argument("--observed-only", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.plain_only:
        return plain_only(Path(args.plain_only))
    if args.observed_only:
        return observed_only(Path(args.observed_only), args.catalog)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    registered: dict[str, Any] | None = None
    if args.edit_file:
        global EDITS
        try:
            EDITS = load_edits(Path(args.edit_file))
            registered = preregistration(Path(args.edit_file))
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
    source = find_uncertis(args.uncertis)
    if source is None:
        print("Uncertis tree not found (--uncertis or YKN_UNCERTIS_ROOT)", file=sys.stderr)
        return 2
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="ykn-uncertis-trace-"))
    if work.exists() and any(work.iterdir()):
        parser.error(f"--work must be empty or missing: {work}")
    base = work / "base"
    stage(source, base)
    pyproject = tomllib.loads((base / "pyproject.toml").read_text(encoding="utf-8"))
    begin = time.perf_counter()
    document = full_catalog(base) if args.catalog == "full" else subset_catalog(base)
    build_s = time.perf_counter() - begin
    stored = source / ".science/uncertis-pilot/catalog.json"
    stored_digest = (
        json.loads(stored.read_text(encoding="utf-8"))["digest"] if stored.is_file() else None
    )
    catalog = Catalog(document, "<built from the Uncertis copy>")

    u = load_uncertis(base)
    plain = {k: encode(v) for k, v in plain_workflow(u).items()}
    session, values = traced_workflow(u, catalog)
    traced = {k: encode(v) for k, v in values.items()}
    identical = {name: plain[name] == traced[name] for name in plain}
    observed_run: dict[str, Any] | None = None
    if args.dependencies == "both":
        observed_run = run_observed(base, args.catalog)
        identical.update(
            {
                f"{name} (observe_code)": plain[name] == observed_run["outputs"][name]
                for name in plain
            }
        )
    annotated_session, _ = traced_workflow(u, annotated(document))
    names = list(plain)
    report: dict[str, Any] = {
        "schema": "ykn-uncertis-trace-pilot/1",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "command": (
            f"python benchmarks/uncertis_trace.py --catalog {args.catalog} "
            f"--repeats {args.repeats} --edits {args.edits} --dependencies {args.dependencies}"
        ),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "uncertis": {
            "version": pyproject["project"]["version"],
            "file_digests": {
                rel: file_digest(source / rel)
                for rel in sorted({e.path for e in EDITS} | {"science/ykn/contracts.json"})
            },
            "catalog": {
                "mode": args.catalog,
                "builder": "ykn.catalog.build.build_catalog",
                "digest": document["digest"],
                "methods": [m["method_id"] for m in document["methods"]],
                "build_s": round(build_s, 3),
                "same_digest_as_stored_catalog": document["digest"] == stored_digest,
            },
        },
        "workflow": {
            "source": f"{ORACLE}::OrbitalCubatureTests::test_mean_error_after_long_propagation",
            "outputs": names,
        },
        "bit_identity": {
            "identical": all(identical.values()),
            "outputs": identical,
            "plain_digest": text_digest(plain),
            "traced_digest": text_digest(traced),
        },
        "usability": usability(),
        "trace": trace_facts(session),
        "lineage": {
            "recorded_catalog": lineage_summary(session, names),
            "annotated_catalog": {
                "note": "hypothetical: every method declared pure, pilot helpers catalogued",
                **lineage_summary(annotated_session, names),
            },
        },
        "overhead": overhead(u, catalog, args.repeats),
        "impact": None,
    }
    calls = hidden_calls(u, document)
    report["hidden_calls"] = {
        "measure": "sys.setprofile over one plain run; catalogued callee per catalogued caller",
        "calls": calls,
        "missing_from_lineage": {
            "recorded_catalog": missed_methods(report["lineage"]["recorded_catalog"], calls),
            "annotated_catalog": missed_methods(report["lineage"]["annotated_catalog"], calls),
        },
    }
    if args.edits == "all":
        report["impact"] = impact_pilot(
            source,
            base,
            work,
            document,
            session.document(),
            plain,
            static=args.dependencies == "both",
            dynamic=None if observed_run is None else observed_run["document"],
            catalog_mode=args.catalog,
        )
        if registered is not None:
            report["preregistration"] = registered
            report["adr_0012"] = adr_0012_verdict(report["impact"]["totals"])
    text = json.dumps(report, indent=1, sort_keys=False)
    print(text)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    return 0 if report["bit_identity"]["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
