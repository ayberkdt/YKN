"""Exact worst-case error propagation on a DAG. See provenance/06_quantitative.md.

    B_v = eps_v + sum_{u in parents(v)} L_vu * B_u        (roots: B_r = E_r)

All arithmetic uses ``fractions.Fraction``, so the bound arithmetic itself
has no rounding error. Soundness of B_v as an error bound still depends on
the hypotheses H1-H4 of the document; this module only checks arithmetic
and structure. A certificate whose claimed bound is smaller than the
recomputed one is rejected.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

Graph = dict[str, dict[str, Any]]


def _fraction(name: str, value: Any) -> Fraction:
    if isinstance(value, float):
        raise TypeError(f"{name}: binary floats are not accepted; pass a string or Fraction")
    if isinstance(value, bool) or not isinstance(value, (int, str, Fraction)):
        raise TypeError(f"{name}: expected an int, a decimal or rational string, or a Fraction")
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
    """``graph[node]`` is {"error": E} for a root or {"eps": e, "parents": {u: L}}."""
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


def check_certificate(graph: Graph, claimed: dict[str, Any]) -> list[str]:
    """Return a list of defects; an empty list means the arithmetic is accepted.

    Never raises on malformed input: every rejection is a defect string.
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
