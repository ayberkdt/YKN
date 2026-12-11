"""Exact worst-case error propagation on a DAG and a certificate producer (experimental).

Experimental: no stability promise (ROADMAP.md, section "Ilk surum ve ertelenenler").
See provenance/06_quantitative.md:

    B_v = eps_v + sum_{u in parents(v)} L_vu * B_u        (roots: B_r = E_r)

All arithmetic uses :class:`fractions.Fraction`, so the bound arithmetic
itself has no rounding error. Soundness of ``B_v`` as an error bound still
depends on the hypotheses H1-H4 of the document; this module only computes.

Two layers:

* :func:`compute_bounds` and :func:`check_claims` work on the small graph
  format of the prototype (``{"error": E}`` or ``{"eps": e, "parents": {u: L}}``).
  They are ported unchanged from ``prototypes/bounds.py`` (ROADMAP P6);
  ``check_claims`` was called ``check_certificate`` there.
* :func:`make_certificate` produces a certificate in the format of
  ``schemas/bound_certificate.schema.json``. The certificate is verified by
  :mod:`ykn.experimental.certificate`, which does not import this module.

No formal proof of the recurrence exists (P6.1 pending). A produced
certificate therefore records both proofs as ``pending`` unless the caller
cites ``formal_proof`` evidence, and the independent checker reports it as
``heuristic`` at best.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from fractions import Fraction
from typing import Any, Final

from ykn._core.canonical import digest
from ykn._core.errors import InvalidCertificate

__all__ = [
    "CERTIFICATE_SCHEMA_VERSION",
    "CHECKER_VERSION",
    "Graph",
    "check_claims",
    "compute_bounds",
    "make_certificate",
]

Graph = dict[str, dict[str, Any]]

#: The certificate schema version this producer writes.
CERTIFICATE_SCHEMA_VERSION: Final = "1.0"
#: The checker version produced certificates name.
CHECKER_VERSION: Final = "1"

_MAX_LITERAL: Final = 100
# Prototype input: optional sign, decimal with an optional short exponent, or a ratio.
_PROTOTYPE_NUMBER: Final = re.compile(
    r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]{1,3})?|[+-]?[0-9]+/[0-9]+"
)
# Certificate values: nonnegative decimal or ratio, no exponent.
_CERT_NUMBER: Final = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?|(0|[1-9][0-9]*)/[1-9][0-9]*")


# --- prototype layer ----------------------------------------------------------------------


def _fraction(name: str, value: Any) -> Fraction:
    if isinstance(value, float):
        raise TypeError(f"{name}: binary floats are not accepted; pass a string or Fraction")
    if isinstance(value, bool) or not isinstance(value, int | str | Fraction):
        raise TypeError(f"{name}: expected an int, a decimal or rational string, or a Fraction")
    if isinstance(value, str) and (
        len(value) > _MAX_LITERAL or _PROTOTYPE_NUMBER.fullmatch(value) is None
    ):
        raise ValueError(f"{name}: {value!r} is not a decimal or rational string")
    try:
        result = Fraction(value)
    except ZeroDivisionError:
        raise ValueError(f"{name}: zero denominator") from None
    if result < 0:
        raise ValueError(f"{name} must be nonnegative")
    return result


def _check_structure(graph: Any) -> None:
    """Reject malformed graphs (TypeError or ValueError) before any arithmetic or lookup."""
    if not isinstance(graph, dict):
        raise TypeError("a graph is a mapping from node name to node")
    for name, node in graph.items():
        if not isinstance(name, str) or not isinstance(node, dict):
            raise TypeError(f"{name!r}: a node is a mapping with a string name")
        if set(node) == {"error"}:
            continue
        if set(node) != {"eps", "parents"}:
            raise ValueError(f"{name}: a node is {{'error'}} or {{'eps', 'parents'}}")
        if not isinstance(node["parents"], dict):
            raise TypeError(f"{name}: 'parents' maps parent name to a Lipschitz constant")


def compute_bounds(graph: Graph) -> dict[str, Fraction]:
    """``graph[node]`` is ``{"error": E}`` for a root or ``{"eps": e, "parents": {u: L}}``."""
    _check_structure(graph)
    bounds: dict[str, Fraction] = {}
    pending = dict(graph)
    while pending:
        ready = [
            name
            for name, node in pending.items()
            if all(parent in bounds for parent in node.get("parents", {}))
        ]
        if not ready:
            unknown = {p for n in pending.values() for p in n.get("parents", {})} - set(graph)
            if unknown:
                raise ValueError(f"dangling parents: {sorted(unknown)}")
            raise ValueError(f"cycle among: {sorted(pending)}")
        for name in sorted(ready):
            node = pending.pop(name)
            if "error" in node:
                bounds[name] = _fraction(f"{name}.error", node["error"])
                continue
            total = _fraction(f"{name}.eps", node["eps"])
            for parent, lipschitz in node["parents"].items():
                total += _fraction(f"{name}.L[{parent}]", lipschitz) * bounds[parent]
            bounds[name] = total
    return bounds


def check_claims(graph: Graph, claimed: dict[str, Any]) -> list[str]:
    """Return a list of defects; an empty list means the arithmetic is accepted.

    Never raises on malformed input: every rejection is a defect string. This is
    the prototype's arithmetic check, not the independent certificate checker.
    """
    if not isinstance(claimed, dict):
        return ["claims: not a mapping"]
    try:
        computed = compute_bounds(graph)
    except (TypeError, ValueError) as exc:
        return [f"invalid graph: {exc}"]
    defects = []
    for name in sorted(set(computed) | set(claimed)):
        if name not in claimed:
            defects.append(f"{name}: no claimed bound")
        elif name not in computed:
            defects.append(f"{name}: not in graph")
        else:
            try:  # a claimed bound obeys the same input rules as the graph coefficients
                claim = _fraction(name, claimed[name])
            except (TypeError, ValueError):
                defects.append(f"{name}: invalid claimed bound")
                continue
            if claim < computed[name]:
                defects.append(f"{name}: claimed {claimed[name]} < required {computed[name]}")
    return defects


# --- certificate producer -----------------------------------------------------------------


def _value(path: str, value: Any) -> Fraction | str:
    """A certificate value: exact rational, ``"unbounded"`` or ``"unknown"`` (JSON null)."""
    if value is None:
        return "unknown"
    if value == "unbounded":
        return "unbounded"
    if isinstance(value, float):
        raise InvalidCertificate(f"{path}: binary float", code="SE6006")
    if isinstance(value, bool):
        raise InvalidCertificate(f"{path}: not a number")
    if isinstance(value, int):
        if value < 0:
            raise InvalidCertificate(f"{path}: negative", code="SE6007")
        return Fraction(value)
    if isinstance(value, str) and len(value) <= _MAX_LITERAL:
        if value.startswith("-"):
            raise InvalidCertificate(f"{path}: negative", code="SE6007")
        if _CERT_NUMBER.fullmatch(value):
            return Fraction(value)
    raise InvalidCertificate(f"{path}: {value!r} is not a decimal or ratio string")


def _times(a: Fraction | str, b: Fraction | str) -> Fraction | str:
    if "unknown" in (a, b):
        return "unknown"
    if "unbounded" in (a, b):
        return "unknown" if 0 in (a, b) else "unbounded"
    assert isinstance(a, Fraction)
    assert isinstance(b, Fraction)
    return a * b


def _plus(a: Fraction | str, b: Fraction | str) -> Fraction | str:
    if "unknown" in (a, b):
        return "unknown"
    if "unbounded" in (a, b):
        return "unbounded"
    assert isinstance(a, Fraction)
    assert isinstance(b, Fraction)
    return a + b


def _decimal(value: Fraction) -> str:
    """Exact decimal text when the expansion terminates, otherwise ``p/q``."""
    places = 0
    while (value * 10**places).denominator != 1:
        places += 1
        if places > 400:
            return f"{value.numerator}/{value.denominator}"
    if places == 0:
        return str(value.numerator)
    digits = str(value.numerator * 10**places // value.denominator).rjust(places + 1, "0")
    return f"{digits[:-places]}.{digits[-places:]}"


def _round_up(value: Fraction, places: int) -> str:
    scale = 10**places
    up = -((-value.numerator * scale) // value.denominator)
    if places == 0:
        return str(up)
    digits = str(up).rjust(places + 1, "0")
    return f"{digits[:-places]}.{digits[-places:]}"


def _propagate(nodes: list[dict[str, Any]]) -> dict[str, Fraction | str]:
    by_id = {node["id"]: node for node in nodes}
    if len(by_id) != len(nodes):
        raise InvalidCertificate("duplicate node id")
    bounds: dict[str, Fraction | str] = {}
    pending = dict(by_id)
    while pending:
        ready = sorted(
            name
            for name, node in pending.items()
            if all(p in bounds for p in (node.get("inputs") or []))
        )
        if not ready:
            missing = {p for n in pending.values() for p in n.get("inputs") or []} - set(by_id)
            if missing:
                raise InvalidCertificate(f"dangling parents {sorted(missing)}", code="SE6008")
            raise InvalidCertificate(f"cycle among {sorted(pending)}", code="SE6009")
        for name in ready:
            node = pending.pop(name)
            if node["role"] == "input":
                bounds[name] = _value(f"{name}.error", node["error"]["value"])
                continue
            total = _value(f"{name}.eps", node["eps"]["value"])
            for parent in node["inputs"]:
                if parent not in node["lipschitz"]:
                    raise InvalidCertificate(
                        f"{name}: no Lipschitz edge from {parent}", code="SE6008"
                    )
                constant = _value(f"{name}.L[{parent}]", node["lipschitz"][parent]["value"])
                total = _plus(total, _times(constant, bounds[parent]))
            bounds[name] = total
    return bounds


def make_certificate(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Build a certificate from ``spec`` and the exact recomputed bounds.

    ``spec`` holds ``target``, ``norm``, ``arithmetic``, ``domain``, ``nodes``,
    ``evidence`` and optionally ``proof`` (default: both proofs ``pending``),
    in the certificate format. The producer adds the versions, the estimate
    kind, the combination rule, the graph digest and the claimed bounds:
    exact in ``rational`` mode, rounded up to ``decimal_places`` in
    ``outward`` mode. Non-finite bounds are written ``"unbounded"`` or
    ``null`` (unknown), never as an optimistic finite value.

    Raises :class:`~ykn._core.errors.InvalidCertificate` on input it cannot
    compute; it does not validate evidence or preconditions (the checker does).
    """
    nodes = copy.deepcopy(list(spec["nodes"]))
    bounds = _propagate(nodes)
    arithmetic = dict(spec["arithmetic"])
    places = arithmetic.get("decimal_places") if arithmetic.get("mode") == "outward" else None
    claimed: dict[str, str | None] = {}
    for name, value in sorted(bounds.items()):
        if value == "unknown":
            claimed[name] = None
        elif isinstance(value, str):
            claimed[name] = value
        elif places is None:
            claimed[name] = _decimal(value)
        else:
            claimed[name] = _round_up(value, int(places))
    proof = copy.deepcopy(
        spec.get(
            "proof",
            {
                "recurrence": {"status": "pending", "evidence": []},
                "checker": {"status": "pending", "evidence": []},
            },
        )
    )
    return {
        "schema_version": CERTIFICATE_SCHEMA_VERSION,
        "checker_version": CHECKER_VERSION,
        "estimate_kind": "deterministic_certified",
        "target": dict(spec["target"]),
        "norm": spec["norm"],
        "combination": "worst_case_sum",
        "arithmetic": arithmetic,
        "domain": copy.deepcopy(dict(spec["domain"])),
        "nodes": nodes,
        "evidence": copy.deepcopy(list(spec["evidence"])),
        "graph_digest": digest({"nodes": nodes}),
        "bounds": claimed,
        "proof": proof,
    }
