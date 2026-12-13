"""The bound certificate format and its independent checker (ROADMAP P6.2, gate G6).

The worked example of provenance/06_quantitative.md is produced by
:mod:`ykn.experimental.bounds` and re-verified by
:mod:`ykn.experimental.certificate`, which must not import the producer.
Every negative test of the design (missing local bound, negative constant,
stale scope, missing edge, unit mismatch, branch crossing, correlated
cancellation, overflow, binary float, cycle, optimistic claim) and further
tampering, rounding, domain, version and schema cases are rejected, or
reported ``unknown`` or ``heuristic``, each with a specific SE6xxx code.

The negative cases start from a base certificate that cites synthetic
``formal_proof`` evidence for both proofs, so the base is ``certified`` and
each verdict comes from the injected defect alone. A proof record counts only
when its revision is the digest of the checked-in Lean proof; these tests
substitute synthetic digests for both (``proof_revisions`` fixture), since no
Lean proof of the checker exists. The shipped example remains ``heuristic``
because it cites neither proof.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import random
import subprocess
import sys
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn._core.enums import EvidenceKind
from ykn._core.errors import DIAGNOSTIC_CODES
from ykn.experimental import certificate as checker
from ykn.experimental.bounds import compute_bounds, make_certificate
from ykn.experimental.certificate import (
    CertificateReport,
    check_certificate,
    check_certificate_text,
    graph_digest,
    structure_problems,
)

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
EXAMPLES = ROOT / "schemas" / "examples"
jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _validator(name: str) -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


CERT_SCHEMA = _validator("bound_certificate.schema.json")
REPORT_SCHEMA = _validator("certificate_report.schema.json")

REV = {name: "sha256:" + digit * 64 for name, digit in (("x", "1"), ("y", "2"), ("z", "3"))}
EV_X, EV_Y, EV_Z = "EV-0000000000000001", "EV-0000000000000002", "EV-0000000000000003"
EV_PROOF_R, EV_PROOF_C = "EV-00000000000000f1", "EV-00000000000000f2"
EV_BRANCH = "EV-00000000000000b1"
#: Synthetic digests standing in for checked-in Lean proofs of the two parts.
PROOF_REV = {"recurrence": "sha256:" + "e" * 64, "checker": "sha256:" + "f" * 64}


@pytest.fixture(autouse=True)
def proof_revisions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checker, "PROOF_REVISIONS", dict(PROOF_REV))


def _evidence(evidence_id: str, revision: str | None, **changes: Any) -> dict[str, Any]:
    entry = {
        "evidence_id": evidence_id,
        "kind": "analytic_derivation",
        "outcome": "pass",
        "subject_revision": revision,
        "scope": {
            "a": {"quantity": {"interval": ["-1", "11"], "unit": "m"}},
            "b": {"quantity": {"interval": ["-1", "101"], "unit": "m"}},
        },
    }
    entry.update(changes)
    return entry


def _edge(value: object, evidence_id: str) -> dict[str, Any]:
    return {"value": value, "unit": {"output": "m", "input": "m"}, "evidence": [evidence_id]}


def _operation(name: str, eps: object, edges: dict[str, object], ev: str) -> dict[str, Any]:
    return {
        "id": name,
        "role": "operation",
        "unit": "m",
        "norm": "abs",
        "method": {"method_id": f"example.bounds.{name}_op", "revision": REV[name]},
        "inputs": list(edges),
        "eps": {"value": eps, "evidence": [ev]},
        "lipschitz": {parent: _edge(value, ev) for parent, value in edges.items()},
        "branches": {"status": "none", "evidence": []},
    }


def worked_spec() -> dict[str, Any]:
    """``x = 2a``, ``y = 0.1 b``, ``z = x + y`` (provenance/06_quantitative.md)."""
    return {
        "target": {"claim_id": "example.bounds.linear_sum#z_error", "node": "z"},
        "norm": "abs",
        "arithmetic": {"mode": "rational"},
        "domain": {
            "a": {"quantity": {"interval": ["0", "10"], "unit": "m"}},
            "b": {"quantity": {"interval": ["0", "100"], "unit": "m"}},
        },
        "nodes": [
            {"id": "a", "role": "input", "unit": "m", "norm": "abs",
             "error": {"value": "0.001", "evidence": []}},
            {"id": "b", "role": "input", "unit": "m", "norm": "abs",
             "error": {"value": "0.01", "evidence": []}},
            _operation("x", "0.001", {"a": "2"}, EV_X),
            _operation("y", "0.010", {"b": "0.1"}, EV_Y),
            _operation("z", "0.00005", {"x": "1", "y": "1"}, EV_Z),
        ],
        "evidence": [_evidence(EV_X, REV["x"]), _evidence(EV_Y, REV["y"]),
                     _evidence(EV_Z, REV["z"])],
    }  # fmt: skip


def proved(spec: dict[str, Any]) -> dict[str, Any]:
    """The same spec citing synthetic formal_proof evidence for both proofs."""
    spec = copy.deepcopy(spec)
    universal = {"a": {"any": True}, "b": {"any": True}}
    for ev, part in ((EV_PROOF_R, "recurrence"), (EV_PROOF_C, "checker")):
        spec["evidence"].append(
            _evidence(ev, PROOF_REV[part], kind="formal_proof", scope=universal)
        )
    spec["proof"] = {
        "recurrence": {"status": "proved", "evidence": [EV_PROOF_R]},
        "checker": {"status": "proved", "evidence": [EV_PROOF_C]},
    }
    return spec


BASE = make_certificate(proved(worked_spec()))


def _report_is_valid(report: CertificateReport) -> None:
    errors = list(REPORT_SCHEMA.iter_errors(report.as_dict()))
    assert errors == [], [e.message for e in errors]


# --- independence ---------------------------------------------------------------------------


def _ykn_imports(path: Path) -> set[str]:
    module = ".".join(path.relative_to(SRC).with_suffix("").parts)
    package = module.rsplit(".", 1)[0] if path.name != "__init__.py" else module
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - (node.level - 1)]
                target = ".".join([*base, node.module] if node.module else base)
                found.add(target)
                found |= {f"{target}.{a.name}" for a in node.names}
            else:
                assert node.module is not None
                found.add(node.module)
                found |= {f"{node.module}.{a.name}" for a in node.names}
    return {name for name in found if name.split(".")[0] == "ykn"}


def _module_path(name: str) -> Path | None:
    base = SRC.joinpath(*name.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def test_checker_import_graph_never_reaches_the_producer() -> None:
    """Transitive closure of ``ykn`` imports of the checker, read with ``ast``."""
    seen: set[str] = set()
    todo = ["ykn.experimental.certificate"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        path = _module_path(name)
        if path is None:
            continue
        # Importing a submodule runs every package __init__ above it.
        parts = name.split(".")
        todo.extend(".".join(parts[:i]) for i in range(1, len(parts)))
        todo.extend(_ykn_imports(path))
    assert "ykn.experimental.bounds" not in seen
    modules = {n for n in seen if _module_path(n) is not None}
    # ``citations`` enters only through the root package, which re-exports the decorators.
    layers = {n.split(".")[1] for n in modules if "." in n}
    assert layers <= {"_core", "citations", "experimental"}, layers


def test_importing_the_checker_does_not_load_the_producer() -> None:
    code = (
        "import sys; import ykn.experimental.certificate; "
        "assert 'ykn.experimental.bounds' not in sys.modules, sorted(sys.modules)"
    )
    env_path = str(SRC)
    result = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {env_path!r}); {code}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_the_producer_does_not_import_the_checker() -> None:
    path = SRC / "ykn" / "experimental" / "bounds.py"
    assert "ykn.experimental.certificate" not in _ykn_imports(path)


# --- the worked example ---------------------------------------------------------------------


def test_the_shipped_example_is_the_producer_output_and_is_heuristic() -> None:
    example = loads_strict((EXAMPLES / "bound_certificate.example.json").read_text("utf-8"))
    note = example.pop("x_note")
    assert "synthetic" in note
    assert "pending" in note
    assert example == make_certificate(worked_spec())
    report = check_certificate_text((EXAMPLES / "bound_certificate.example.json").read_bytes())
    assert report.status == "heuristic"
    assert report.estimate_kind == "heuristic"
    assert report.bounds == {"a": "0.001", "b": "0.01", "x": "0.003", "y": "0.011", "z": "0.01405"}
    assert report.target_bound == "0.01405"
    assert [(f.code, f.path) for f in report.findings] == [
        ("SE6015", "$.proof.recurrence"),
        ("SE6015", "$.proof.checker"),
    ]
    stored = loads_strict((EXAMPLES / "certificate_report.example.json").read_text("utf-8"))
    assert stored == report.as_dict()
    _report_is_valid(report)


def test_every_precondition_of_the_bound_is_explicit() -> None:
    report = check_certificate(BASE)
    assert report.status == "certified"
    assert report.estimate_kind == "deterministic_certified"
    listed = {(p.name, p.subject): p for p in report.preconditions}
    expected = {
        ("H1", "graph"),
        ("units_and_norm", "graph"),
        ("arithmetic", "bounds"),
        ("input_error", "a"),
        ("input_error", "b"),
        ("recurrence_proof", "certificate"),
        ("checker_proof", "certificate"),
        ("triangle_inequality", "abs"),
        ("domain_product_or_convex", "z"),  # the only operation with two parents
    }
    for node in BASE["nodes"]:
        if node["role"] == "operation":
            expected |= {("H2", node["id"]), ("H4.branches", node["id"])}
            expected |= {("H3", f"{node['id']}<-{parent}") for parent in node["lipschitz"]}
    assert set(listed) == expected
    assert listed[("triangle_inequality", "abs")].status == "checked"
    assert listed[("domain_product_or_convex", "z")].status == "assumed"
    assert listed[("H2", "x")].evidence == (EV_X,)
    assert listed[("input_error", "a")].status == "assumed"
    assert listed[("H4.branches", "z")].status == "assumed"
    assert listed[("recurrence_proof", "certificate")].status == "established"
    _report_is_valid(report)


def test_the_checker_recomputes_the_prototype_values_exactly() -> None:
    prototype = compute_bounds(
        {
            "a": {"error": "0.001"},
            "b": {"error": "0.01"},
            "x": {"eps": "0.001", "parents": {"a": 2}},
            "y": {"eps": "0.010", "parents": {"b": "0.1"}},
            "z": {"eps": "0.00005", "parents": {"x": 1, "y": 1}},
        }
    )
    report = check_certificate(BASE)
    assert {k: Fraction(v) for k, v in report.bounds.items() if v} == prototype


def test_a_larger_claim_is_still_a_valid_upper_bound() -> None:
    cert = copy.deepcopy(BASE)
    cert["bounds"]["z"] = "1"
    assert check_certificate(cert).status == "certified"


# --- negative tests -------------------------------------------------------------------------

Mutation = Callable[[dict[str, Any]], None]


def _mut(fn: Mutation, *, refresh: bool = False) -> Callable[[], dict[str, Any]]:
    """Apply ``fn`` to a copy of BASE; ``refresh`` recomputes the graph digest."""

    def build() -> dict[str, Any]:
        cert = copy.deepcopy(BASE)
        fn(cert)
        if refresh:
            cert["graph_digest"] = graph_digest(cert["nodes"])
        return cert

    return build


def _spec_case(change: Callable[[dict[str, Any]], None]) -> Callable[[], dict[str, Any]]:
    """Produce a new certificate from a changed spec (the producer writes the claims)."""

    def build() -> dict[str, Any]:
        spec = proved(worked_spec())
        change(spec)
        return make_certificate(spec)

    return build


def _node(cert: dict[str, Any], name: str) -> dict[str, Any]:
    return next(n for n in cert["nodes"] if n["id"] == name)


def _find(target: Any, part: str) -> Any:
    if part.startswith("@"):
        return next(n for n in target if n["id"] == part[1:])
    return target[part]


def _set(path: str, value: object, *, refresh: bool = False) -> Callable[[], dict[str, Any]]:
    def fn(cert: dict[str, Any]) -> None:
        *head, last = path.split("/")
        target: Any = cert
        for part in head:
            target = _find(target, part)
        target[last] = value

    return _mut(fn, refresh=refresh)


def _drop(path: str, *, refresh: bool = False) -> Callable[[], dict[str, Any]]:
    def fn(cert: dict[str, Any]) -> None:
        *head, last = path.split("/")
        target: Any = cert
        for part in head:
            target = _find(target, part)
        del target[last]

    return _mut(fn, refresh=refresh)


def _outward(claim_z: str) -> Callable[[], dict[str, Any]]:
    def build() -> dict[str, Any]:
        spec = proved(worked_spec())
        spec["arithmetic"] = {"mode": "outward", "decimal_places": 4}
        cert = make_certificate(spec)
        assert cert["bounds"]["z"] == "0.0141"  # 0.01405 rounded up
        cert["bounds"]["z"] = claim_z
        return cert

    return build


def _cancellation(lipschitz_y: str, claim_z: str) -> Callable[[], dict[str, Any]]:
    """``x = a``, ``y = -a``, ``z = x + y``: the ideal z is 0, but the errors do not cancel."""

    def build() -> dict[str, Any]:
        spec = proved(worked_spec())
        spec["nodes"][3] = _operation("y", "0.001", {"a": lipschitz_y}, EV_Y)
        spec["nodes"][2] = _operation("x", "0.001", {"a": "1"}, EV_X)
        if lipschitz_y.startswith("-"):
            cert = make_certificate(proved(worked_spec()))
            cert["nodes"][3] = spec["nodes"][3]
            cert["nodes"][2] = spec["nodes"][2]
        else:
            cert = make_certificate(spec)
            assert cert["bounds"]["z"] == "0.00405"  # worst case: errors add up
        cert["bounds"]["z"] = claim_z
        cert["graph_digest"] = graph_digest(cert["nodes"])
        return cert

    return build


def _chain(length: int, constant: str) -> Callable[[], dict[str, Any]]:
    """A chain of ``length`` operations, each multiplying the error by ``constant``."""

    def build() -> dict[str, Any]:
        cert = copy.deepcopy(BASE)
        nodes = cert["nodes"][:2]
        previous = "a"
        for i in range(length):
            name = f"c{i}"
            node = _operation("x", "1", {previous: constant}, EV_X)
            node["id"] = name
            nodes.append(node)
            previous = name
        cert["nodes"] = nodes
        cert["target"]["node"] = previous
        cert["bounds"] = {n["id"]: None for n in nodes}
        cert["bounds"].update({"a": "0.001", "b": "0.01"})
        cert["graph_digest"] = graph_digest(nodes)
        return cert

    return build


def _with_evidence(**changes: Any) -> Callable[[], dict[str, Any]]:
    def fn(cert: dict[str, Any]) -> None:
        entry = next(e for e in cert["evidence"] if e["evidence_id"] == EV_X)
        entry.update(changes)

    return _mut(fn)


def _points_only() -> dict[str, Any]:
    cert = copy.deepcopy(BASE)
    cert["domain"]["a"] = {"interval": ["0", "10"]}
    for entry in cert["evidence"][:3]:
        entry["scope"]["a"] = {"interval": ["-1", "11"]}
    cert["evidence"][0]["scope"]["a"] = {"points": ["0", "5", "10"]}
    return cert


def _branch(status: str, *, outcome: str = "pass", kind: str = "analytic_derivation"):  # type: ignore[no-untyped-def]
    def fn(cert: dict[str, Any]) -> None:
        refs = [EV_BRANCH] if status == "covered" else []
        _node(cert, "z")["branches"] = {"status": status, "evidence": refs}
        cert["evidence"].append(_evidence(EV_BRANCH, REV["z"], outcome=outcome, kind=kind))

    return _mut(fn, refresh=True)


def _proof_evidence(evidence_id: str, **changes: Any) -> Callable[[], dict[str, Any]]:
    def fn(cert: dict[str, Any]) -> None:
        next(e for e in cert["evidence"] if e["evidence_id"] == evidence_id).update(changes)

    return _mut(fn)


def _input_evidence(**changes: Any) -> Callable[[], dict[str, Any]]:
    """Input ``a`` cites a passing analytic entry, changed by ``changes``."""

    def fn(cert: dict[str, Any]) -> None:
        _node(cert, "a")["error"]["evidence"] = ["EV-00000000000000e1"]
        cert["evidence"].append(_evidence("EV-00000000000000e1", None, **changes))

    return _mut(fn, refresh=True)


def _relative_norm(spec: dict[str, Any]) -> None:
    # A relative error |x^ - x| / |x| is not a norm of the difference: the
    # triangle inequality the recurrence rests on does not hold for it.
    spec["norm"] = "relative"
    for node in spec["nodes"]:
        node["norm"] = "relative"


def _text(text: str) -> Callable[[], str]:
    return lambda: text


def _base_text_with(old: str, new: str) -> Callable[[], str]:
    def build() -> str:
        text = json.dumps(BASE)
        assert old in text
        return text.replace(old, new, 1)

    return build


#: label -> (certificate builder, expected status, expected code)
NEGATIVE: dict[str, tuple[Callable[[], Any], str, str]] = {
    # tampering
    "tampered eps, digest not updated": (_set("nodes/@x/eps/value", "0.002"), "rejected", "SE6013"),
    "tampered eps, digest updated": (
        _set("nodes/@x/eps/value", "0.002", refresh=True),
        "rejected",
        "SE6004",
    ),
    "tampered Lipschitz constant": (
        _set("nodes/@y/lipschitz/b/value", "0.2", refresh=True),
        "rejected",
        "SE6004",
    ),
    "tampered input error": (
        _set("nodes/@b/error/value", "0.02", refresh=True),
        "rejected",
        "SE6004",
    ),
    "optimistic target claim": (_set("bounds/z", "0.014"), "rejected", "SE6004"),
    "optimistic intermediate claim": (_set("bounds/x", "0.0029"), "rejected", "SE6004"),
    "tampered digest": (_set("graph_digest", "sha256:" + "0" * 64), "rejected", "SE6013"),
    # rounding
    "outward claim rounded down": (_outward("0.0140"), "rejected", "SE6005"),
    "outward claim far below": (_outward("0.01"), "rejected", "SE6004"),
    "outward claim with too many places": (_outward("0.01405"), "rejected", "SE6001"),
    "outward claim as a ratio": (_outward("1/50"), "rejected", "SE6001"),
    # the design's negative tests (provenance/06_quantitative.md, "P6 olumsuz testleri")
    "node whose local bound was removed": (
        _drop("nodes/@x/eps", refresh=True),
        "rejected",
        "SE6008",
    ),
    "negative Lipschitz constant (string)": (
        _set("nodes/@x/lipschitz/a/value", "-2", refresh=True),
        "rejected",
        "SE6007",
    ),
    "negative Lipschitz constant (integer)": (
        _set("nodes/@x/lipschitz/a/value", -2, refresh=True),
        "rejected",
        "SE6007",
    ),
    "negative local bound": (
        _set("nodes/@z/eps/value", "-0.1", refresh=True),
        "rejected",
        "SE6007",
    ),
    "negative input error": (
        _set("nodes/@a/error/value", "-0.001", refresh=True),
        "rejected",
        "SE6007",
    ),
    "stale scope (evidence of an older revision)": (
        _with_evidence(subject_revision="sha256:" + "9" * 64),
        "heuristic",
        "SE6011",
    ),
    "missing edge (input without a Lipschitz constant)": (
        _set("nodes/@z/inputs", ["x", "y", "a"], refresh=True),
        "rejected",
        "SE6008",
    ),
    "edge that is not an input": (
        _set("nodes/@z/inputs", ["x"], refresh=True),
        "rejected",
        "SE6008",
    ),
    "unit mismatch on an edge input": (
        _set("nodes/@x/lipschitz/a/unit", {"output": "m", "input": "s"}, refresh=True),
        "rejected",
        "SE6010",
    ),
    "unit mismatch on an edge output": (
        _set("nodes/@x/lipschitz/a/unit", {"output": "km", "input": "m"}, refresh=True),
        "rejected",
        "SE6010",
    ),
    "norm mismatch": (_set("nodes/@y/norm", "l2", refresh=True), "rejected", "SE6010"),
    "domain unit differs from the input unit": (
        _set("domain/a", {"quantity": {"interval": ["0", "10"], "unit": "km"}}),
        "rejected",
        "SE6010",
    ),
    "branch crossing": (_branch("crossing"), "unknown", "SE6012"),
    "uncertain branch": (_branch("uncertain"), "unknown", "SE6012"),
    "uncertain branch claimed as covered (inconclusive evidence)": (
        _branch("covered", outcome="inconclusive"),
        "unknown",
        "SE6012",
    ),
    "branch claimed covered by a test only": (
        _branch("covered", kind="code_test"),
        "unknown",
        "SE6012",
    ),
    "correlated cancellation claimed": (_cancellation("1", "0.002"), "rejected", "SE6004"),
    "cancellation through a negative constant": (
        _cancellation("-1", "0.002"),
        "rejected",
        "SE6007",
    ),
    "interval overflow": (_chain(60, "1" + "0" * 30), "unknown", "SE6002"),
    "binary float local bound": (_set("nodes/@x/eps/value", 0.001), "rejected", "SE6006"),
    "binary float claimed bound": (_set("bounds/z", 0.5), "rejected", "SE6006"),
    "binary float in the domain": (_set("domain/a", {"interval": [0, 10.5]}), "rejected", "SE6006"),
    "binary float in an evidence scope": (
        _with_evidence(scope={"a": {"points": [0.5]}}),
        "rejected",
        "SE6006",
    ),
    "cycle": (
        _mut(
            lambda c: (
                _node(c, "x")["inputs"].append("z"),
                _node(c, "x")["lipschitz"].__setitem__("z", _edge("1", EV_X)),
            ),
            refresh=True,
        ),
        "rejected",
        "SE6009",
    ),
    "dangling parent": (
        _mut(
            lambda c: (
                _node(c, "z")["inputs"].append("w"),
                _node(c, "z")["lipschitz"].__setitem__("w", _edge("1", EV_Z)),
            ),
            refresh=True,
        ),
        "rejected",
        "SE6008",
    ),
    # graph and claims
    "node without a claimed bound": (_drop("bounds/y"), "rejected", "SE6008"),
    "claimed bound for no node": (_set("bounds/w", "1"), "rejected", "SE6008"),
    "target not in the graph": (_set("target/node", "w"), "rejected", "SE6008"),
    "duplicate node id": (
        _mut(lambda c: c["nodes"].append(copy.deepcopy(c["nodes"][0])), refresh=True),
        "rejected",
        "SE6001",
    ),
    "evidence reference not in the certificate": (
        _set("nodes/@x/eps/evidence", ["EV-00000000000000ee"], refresh=True),
        "rejected",
        "SE6001",
    ),
    "duplicate evidence id": (
        _mut(lambda c: c["evidence"].append(copy.deepcopy(c["evidence"][0]))),
        "rejected",
        "SE6001",
    ),
    # versions, kinds, schema
    "unknown schema version": (_set("schema_version", "2.0"), "rejected", "SE6003"),
    "unknown checker version": (_set("checker_version", "9"), "rejected", "SE6003"),
    "probabilistic estimate kind": (_set("estimate_kind", "probabilistic"), "rejected", "SE6014"),
    "empirical estimate kind": (_set("estimate_kind", "empirical"), "rejected", "SE6014"),
    "root-sum-square combination": (_set("combination", "rss"), "rejected", "SE6014"),
    "missing domain (precondition not explicit)": (_drop("domain"), "rejected", "SE6001"),
    "missing branch status (precondition not explicit)": (
        _drop("nodes/@z/branches", refresh=True),
        "rejected",
        "SE6001",
    ),
    "missing norm": (_drop("norm"), "rejected", "SE6001"),
    "missing evidence list on a local bound": (
        _drop("nodes/@x/eps/evidence", refresh=True),
        "rejected",
        "SE6001",
    ),
    "covered branch without evidence": (
        _set("nodes/@z/branches", {"status": "covered", "evidence": []}, refresh=True),
        "rejected",
        "SE6001",
    ),
    "unknown top-level field": (_set("verified", True), "rejected", "SE6001"),
    "unknown node field": (_set("nodes/@x/note", "x", refresh=True), "rejected", "SE6001"),
    "boolean value": (_set("nodes/@x/eps/value", True, refresh=True), "rejected", "SE6001"),
    "exponent literal": (_set("nodes/@x/eps/value", "1e-3", refresh=True), "rejected", "SE6001"),
    "zero denominator": (_set("nodes/@x/eps/value", "1/0", refresh=True), "rejected", "SE6001"),
    "overlong literal": (_set("bounds/z", "1" * 101), "rejected", "SE6001"),
    "unknown evidence kind": (_with_evidence(kind="hunch"), "rejected", "SE6001"),
    "unordered domain interval": (
        _set("domain/a", {"interval": ["10", "0"]}),
        "rejected",
        "SE6001",
    ),
    "version range in a scope": (
        _with_evidence(scope={"numpy": {"version_range": ["1", "2"]}}),
        "rejected",
        "SE6001",
    ),
    "unknown branch status": (
        _set("nodes/@z/branches", {"status": "maybe", "evidence": []}, refresh=True),
        "rejected",
        "SE6001",
    ),
    "not an object": (lambda: ["certificate"], "rejected", "SE6001"),
    "duplicate JSON key": (
        _base_text_with('"norm": "abs"', '"norm": "abs", "norm": "abs"'),
        "rejected",
        "SE1002",
    ),
    "NaN in JSON text": (_base_text_with('"0.001"', "NaN"), "rejected", "SE1002"),
    "not JSON": (_text("{certificate"), "rejected", "SE6001"),
    "oversized text": (_text(" " * (checker.MAX_BYTES + 1)), "rejected", "SE1003"),
    # evidence that does not back a value: heuristic
    "evidence that failed": (_with_evidence(outcome="fail"), "heuristic", "SE6011"),
    "evidence not run": (_with_evidence(outcome="not_run"), "heuristic", "SE6011"),
    "empirical evidence (code test)": (_with_evidence(kind="code_test"), "heuristic", "SE6011"),
    "empirical evidence (benchmark)": (_with_evidence(kind="benchmark"), "heuristic", "SE6011"),
    "no evidence cited": (_set("nodes/@x/eps/evidence", [], refresh=True), "heuristic", "SE6011"),
    "domain not covered (computed input leaves the scope)": (
        _with_evidence(scope={"a": {"quantity": {"interval": ["0", "10"], "unit": "m"}}}),
        "heuristic",
        "SE6011",
    ),
    "domain not covered (scope narrower)": (
        _with_evidence(scope={"a": {"quantity": {"interval": ["0", "5"], "unit": "m"}}}),
        "heuristic",
        "SE6011",
    ),
    "tested points never cover a continuous domain": (_points_only, "heuristic", "SE6011"),
    "input error backed by failed evidence": (
        _mut(
            lambda c: (
                _node(c, "a")["error"].__setitem__("evidence", ["EV-00000000000000a0"]),
                c["evidence"].append(_evidence("EV-00000000000000a0", None, outcome="fail")),
            ),
            refresh=True,
        ),
        "heuristic",
        "SE6011",
    ),
    "proof record of another revision than the Lean proof": (
        _proof_evidence(EV_PROOF_R, subject_revision="sha256:" + "0" * 64),
        "heuristic",
        "SE6015",
    ),
    "proof record without a revision": (
        _proof_evidence(EV_PROOF_C, subject_revision=None),
        "heuristic",
        "SE6015",
    ),
    "proof record whose scope excludes the domain": (
        _proof_evidence(
            EV_PROOF_R,
            scope={"a": {"quantity": {"interval": ["0", "1"], "unit": "m"}}, "b": {"any": True}},
        ),
        "heuristic",
        "SE6015",
    ),
    "proof record with an arbitrary scope (coverage undecided)": (
        _proof_evidence(EV_PROOF_R, scope={"nonsense": {"set": ["x"]}}),
        "unknown",
        "SE6012",
    ),
    "input error backed by out-of-scope evidence": (
        _input_evidence(
            scope={
                "a": {"quantity": {"interval": ["500", "501"], "unit": "m"}},
                "b": {"any": True},
            }
        ),
        "heuristic",
        "SE6011",
    ),
    "input error backed by evidence of an unrelated dimension": (
        _input_evidence(scope={"a": {"interval": ["500", "501"]}}),
        "unknown",
        "SE6012",
    ),
    "norm without the triangle inequality (relative error)": (
        _spec_case(_relative_norm),
        "unknown",
        "SE6016",
    ),
    "proof claimed without formal_proof evidence": (
        _set("proof/recurrence", {"status": "proved", "evidence": []}),
        "heuristic",
        "SE6015",
    ),
    "proof claimed with a code test": (
        _set("proof/checker", {"status": "proved", "evidence": [EV_X]}),
        "heuristic",
        "SE6015",
    ),
    "recurrence proof pending": (
        _set("proof/recurrence", {"status": "pending", "evidence": []}),
        "heuristic",
        "SE6015",
    ),
    # undecidable preconditions: unknown, never certified
    "evidence of unknown revision": (_with_evidence(subject_revision=None), "unknown", "SE6012"),
    "method of unknown revision": (
        _set("nodes/@x/method/revision", None, refresh=True),
        "unknown",
        "SE6012",
    ),
    "scope in another unit (no conversion)": (
        _with_evidence(scope={"a": {"quantity": {"interval": ["-1", "11"], "unit": "km"}}}),
        "unknown",
        "SE6012",
    ),
    "scope on a dimension the domain does not state": (
        _with_evidence(scope={"temperature": {"interval": ["0", "400"]}}),
        "unknown",
        "SE6012",
    ),
    "evidence silent on a domain dimension": (
        _with_evidence(scope={"a": {"quantity": {"interval": ["-1", "11"], "unit": "m"}}}),
        "unknown",
        "SE6012",
    ),
    "unitless interval against a quantity domain": (
        _with_evidence(scope={"a": {"interval": ["-1", "11"]}}),
        "unknown",
        "SE6012",
    ),
    "unknown local bound": (
        _spec_case(lambda s: s["nodes"][2]["eps"].__setitem__("value", None)),
        "unknown",
        "SE6002",
    ),
    "unbounded Lipschitz constant": (
        _spec_case(lambda s: s["nodes"][3]["lipschitz"]["b"].__setitem__("value", "unbounded")),
        "unknown",
        "SE6002",
    ),
    "unbounded input error (domain undecided too)": (
        _spec_case(lambda s: s["nodes"][0]["error"].__setitem__("value", "unbounded")),
        "unknown",
        "SE6002",
    ),
    "claimed unbounded for a finite bound": (_set("bounds/z", "unbounded"), "unknown", "SE6002"),
    "claimed unknown for a finite bound": (_set("bounds/x", None), "unknown", "SE6002"),
}


def _optimistic_for_unbounded() -> dict[str, Any]:
    spec = proved(worked_spec())
    spec["nodes"][3]["eps"]["value"] = "unbounded"
    cert = make_certificate(spec)
    assert cert["bounds"]["y"] == "unbounded"
    assert cert["bounds"]["z"] == "unbounded"
    cert["bounds"]["z"] = "1000"
    return cert


NEGATIVE["finite claim for an unbounded bound"] = (_optimistic_for_unbounded, "rejected", "SE6004")


def _run(builder: Callable[[], Any]) -> CertificateReport:
    built = builder()
    if isinstance(built, str):
        return check_certificate_text(built)
    return check_certificate(built)


def test_the_base_of_the_negative_tests_is_certified() -> None:
    report = check_certificate(BASE)
    assert report.status == "certified", report.findings
    assert report.findings == ()


@pytest.mark.parametrize("label", sorted(NEGATIVE))
def test_negative_case_is_not_certified_and_names_its_code(label: str) -> None:
    builder, status, code = NEGATIVE[label]
    report = _run(builder)
    assert report.status != "certified"
    assert report.status == status, [str(f) for f in report.findings]
    assert code in report.codes, [str(f) for f in report.findings]
    _report_is_valid(report)
    if status == "rejected":
        assert report.bounds == {}
        assert report.target_bound is None
        assert report.estimate_kind is None
    elif status == "unknown":
        assert report.estimate_kind is None


def test_every_certificate_code_is_exercised_by_a_negative_case() -> None:
    produced = set()
    for builder, _, _ in NEGATIVE.values():
        produced |= _run(builder).codes
    family = {code for code in DIAGNOSTIC_CODES if code.startswith("SE6")}
    assert family <= produced, sorted(family - produced)


def test_unknown_dominates_heuristic_and_rejected_dominates_unknown() -> None:
    cert = NEGATIVE["evidence that failed"][0]()
    _node(cert, "z")["branches"] = {"status": "crossing", "evidence": []}
    cert["graph_digest"] = graph_digest(cert["nodes"])
    assert check_certificate(cert).status == "unknown"
    cert["bounds"]["z"] = "0.001"
    assert check_certificate(cert).status == "rejected"


def test_input_error_backed_by_applicable_evidence_is_established() -> None:
    cert = _input_evidence(
        scope={"a": {"quantity": {"interval": ["-1", "11"], "unit": "m"}}, "b": {"any": True}}
    )()
    report = check_certificate(cert)
    assert report.status == "certified", report.findings
    listed = {(p.name, p.subject): p for p in report.preconditions}
    assert listed[("input_error", "a")].status == "established"
    assert listed[("input_error", "a")].evidence == ("EV-00000000000000e1",)


def test_a_branch_free_operation_is_an_explicit_assumption() -> None:
    """Audit A2: ``branches: none`` is the certificate's own statement, listed as assumed."""
    report = check_certificate(BASE)
    assert report.status == "certified"
    branch_free = [p for p in report.preconditions if p.name == "H4.branches"]
    assert [(p.subject, p.status, p.evidence) for p in branch_free] == [
        ("x", "assumed", ()),
        ("y", "assumed", ()),
        ("z", "assumed", ()),
    ]
    assert any("assumed" in item and "branch" in item for item in checker.LIMITATIONS)


def test_allowed_norms_satisfy_the_triangle_inequality() -> None:
    assert frozenset({"abs", "l1", "l2", "linf"}) == checker.TRIANGLE_NORMS
    for norm in sorted(checker.TRIANGLE_NORMS):

        def change(spec: dict[str, Any], norm: str = norm) -> None:
            spec["norm"] = norm
            for node in spec["nodes"]:
                node["norm"] = norm

        assert check_certificate(_spec_case(change)()).status == "certified", norm


def test_without_a_checked_in_checker_proof_nothing_is_certified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lean = (ROOT / "formal" / "Recurrence.lean").read_bytes().replace(b"\r\n", b"\n")
    recurrence = "sha256:" + hashlib.sha256(lean).hexdigest()
    monkeypatch.undo()  # the shipped digests, not the synthetic ones
    assert {"recurrence": recurrence, "checker": None} == checker.PROOF_REVISIONS
    report = check_certificate(BASE)
    assert report.status == "heuristic"
    assert [(f.code, f.path) for f in report.findings] == [
        ("SE6015", "$.proof.recurrence"),
        ("SE6015", "$.proof.checker"),
    ]
    cert = copy.deepcopy(BASE)
    next(e for e in cert["evidence"] if e["evidence_id"] == EV_PROOF_R)["subject_revision"] = (
        recurrence
    )
    report = check_certificate(cert)
    assert [(f.code, f.path) for f in report.findings] == [("SE6015", "$.proof.checker")]
    explicit = check_certificate(BASE, proof_revisions=PROOF_REV)
    assert explicit.status == "certified"


def test_a_covered_branch_with_applicable_evidence_stays_certified() -> None:
    report = check_certificate(_branch("covered")())
    assert report.status == "certified", report.findings
    branches = next(p for p in report.preconditions if p.name == "H4.branches" and p.subject == "z")
    assert branches.status == "established"


def test_a_value_backed_by_one_applicable_entry_of_several_is_established() -> None:
    def fn(cert: dict[str, Any]) -> None:
        cert["evidence"].append(_evidence("EV-00000000000000aa", REV["x"], outcome="fail"))
        _node(cert, "x")["eps"]["evidence"] = ["EV-00000000000000aa", EV_X]

    assert check_certificate(_mut(fn, refresh=True)()).status == "certified"


def test_the_checker_never_raises_on_arbitrary_mutations() -> None:
    """Random type and value substitutions anywhere in the certificate."""
    rng = random.Random(20261211)
    replacements: list[object] = [None, True, 0.5, -1, "", "x", [], {}, "1/3", "-1", 10**400]

    def paths(value: Any, prefix: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        out = [prefix] if prefix else []
        if isinstance(value, dict):
            for k, v in value.items():
                out += paths(v, (*prefix, k))
        elif isinstance(value, list):
            for i, v in enumerate(value):
                out += paths(v, (*prefix, i))
        return out

    all_paths = paths(BASE)
    for _ in range(400):
        cert = copy.deepcopy(BASE)
        path = rng.choice(all_paths)
        target: Any = cert
        for part in path[:-1]:
            target = target[part]
        target[path[-1]] = rng.choice(replacements)
        report = check_certificate(cert)
        assert report.status in {"certified", "heuristic", "unknown", "rejected"}
        _report_is_valid(report)


# --- random graphs: producer and checker agree ------------------------------------------------


def _random_spec(rng: random.Random, size: int) -> dict[str, Any]:
    spec = proved(worked_spec())
    nodes = spec["nodes"][:2]
    names = ["a", "b"]
    for i in range(size):
        name = f"n{i}"
        parents = rng.sample(names, k=rng.randint(1, min(3, len(names))))
        constant = {p: f"{rng.randint(0, 30)}/{rng.randint(1, 9)}" for p in parents}
        node = _operation("x", f"{rng.randint(0, 999)}/{rng.randint(1, 999)}", constant, EV_X)
        node["id"] = name
        nodes.append(node)
        names.append(name)
    spec["nodes"] = nodes
    spec["target"]["node"] = names[-1]
    return spec


@pytest.mark.parametrize("seed", range(25))
def test_random_graphs_are_certified_and_any_lowered_claim_is_rejected(seed: int) -> None:
    rng = random.Random(seed)
    spec = _random_spec(rng, rng.randint(1, 30))
    for arithmetic in ({"mode": "rational"}, {"mode": "outward", "decimal_places": 6}):
        spec["arithmetic"] = arithmetic
        cert = make_certificate(spec)
        report = check_certificate(cert)
        assert report.status == "certified", report.findings
        name = rng.choice(sorted(cert["bounds"]))
        claimed = Fraction(cert["bounds"][name])
        if claimed == 0:
            continue
        lowered = copy.deepcopy(cert)
        if arithmetic["mode"] == "rational":
            low = claimed * Fraction(999_999, 1_000_000)
            lowered["bounds"][name] = f"{low.numerator}/{low.denominator}"
        else:
            # Round down to six decimals by hand: Fraction.__format__ takes a
            # format spec only from Python 3.12, and the package supports 3.11.
            micros = math.floor((claimed - Fraction(1, 10**6)) * 10**6)
            sign, whole = ("-" if micros < 0 else ""), abs(micros)
            lowered["bounds"][name] = f"{sign}{whole // 10**6}.{whole % 10**6:06d}"
        report = check_certificate(lowered)
        assert report.status == "rejected"
        assert report.codes & {"SE6004", "SE6005"}


# --- schema and hand-written structure check agree --------------------------------------------

VALID = ["bound_certificate.example.json"]
INVALID = [
    "bound_certificate.float_value.invalid.json",
    "bound_certificate.unknown_version.invalid.json",
    "bound_certificate.missing_branches.invalid.json",
]


def _load(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def _agree(document: Any) -> tuple[bool, bool]:
    return not list(CERT_SCHEMA.iter_errors(document)), not structure_problems(document)


@pytest.mark.parametrize("name", VALID)
def test_valid_examples_pass_both_checks(name: str) -> None:
    assert _agree(_load(name)) == (True, True)


@pytest.mark.parametrize("name", INVALID)
def test_invalid_examples_fail_both_checks(name: str) -> None:
    assert _agree(_load(name)) == (False, False)


def test_every_certificate_example_is_covered() -> None:
    names = {p.name for p in EXAMPLES.glob("*.json")}
    ours = {n for n in names if n.startswith(("bound_certificate", "certificate_report"))}
    assert ours == {*VALID, *INVALID, "certificate_report.example.json"}


#: Mutations whose builder yields a document (not JSON text).
STRUCTURAL = sorted(
    label
    for label, (builder, status, code) in NEGATIVE.items()
    if code in {"SE6001", "SE6003", "SE6006", "SE6007", "SE6014"}
    and label
    not in {
        # Rules the schema cannot express; the hand-written check is stricter there.
        "duplicate node id",
        "evidence reference not in the certificate",
        "duplicate evidence id",
        "outward claim with too many places",
        "outward claim as a ratio",
        "unordered domain interval",
        "cancellation through a negative constant",
        "not JSON",
    }
    and not isinstance(builder(), str)
)


@pytest.mark.parametrize("label", STRUCTURAL)
def test_schema_and_hand_check_reject_the_same_structural_mutations(label: str) -> None:
    assert _agree(NEGATIVE[label][0]()) == (False, False)


def test_mutations_the_schema_accepts_are_accepted_by_the_hand_check_too() -> None:
    accepted = (
        "tampered eps, digest updated",
        "branch crossing",
        "stale scope (evidence of an older revision)",
    )
    for label in accepted:
        assert _agree(NEGATIVE[label][0]()) == (True, True), label


def test_the_hand_check_is_stricter_where_the_schema_cannot_say() -> None:
    integral_float = copy.deepcopy(BASE)
    integral_float["bounds"]["z"] = 1.0  # JSON Schema counts 1.0 as an integer
    assert _agree(integral_float) == (True, False)
    unordered = NEGATIVE["unordered domain interval"][0]()
    assert _agree(unordered) == (True, False)


def test_the_certificate_schema_evidence_kinds_are_the_data_model_kinds() -> None:
    schema = json.loads((ROOT / "schemas" / "bound_certificate.schema.json").read_text("utf-8"))
    kinds = schema["$defs"]["evidence"]["properties"]["kind"]["enum"]
    assert kinds == [k.value for k in EvidenceKind]
    assert set(kinds) >= checker.BACKING_KINDS


def test_status_enum_of_the_report_schema_is_the_data_model_enum() -> None:
    from ykn._core.enums import CertificateStatus

    schema = json.loads((ROOT / "schemas" / "certificate_report.schema.json").read_text("utf-8"))
    assert schema["properties"]["status"]["enum"] == [s.value for s in CertificateStatus]
