"""Conservative impact analysis (experimental; ROADMAP P7.1).

Experimental: no stability promise.

Given a dependency graph (:mod:`ykn.experimental.graph`) and change events
(:mod:`ykn.experimental.events`), find every result (claim, output, note) a
change may affect, following provenance/07_revalidation.md:

1. Walk the reverse dependencies of each changed node, uncertain edges
   included. A node whose own dependency list is incomplete, and everything
   resting on it, may depend on the change through an edge nobody recorded:
   such a result is never ``unaffected``. A changed node that is not in the
   graph, or a graph not known to be complete, makes every result uncertain.
2. A candidate is dropped only by an exclusion that names its justification
   (scope disjointness or an irrelevant dependency). The certified profile
   ignores exclusions, because nothing here can check a justification.
3. The requirement of each claim is re-evaluated under the new applicability
   with :func:`ykn.evidence.support.claim_status`: reached evidence turns
   ``stale`` (or is dropped, for a revocation or corruption), evidence resting
   on an incomplete node turns ``unknown``. Conflicting findings are kept; an
   independent alternative record can keep a claim ``supported``, and the
   result names it.
4. A claim resting on a quantitative bound gets ``bound_effect: unknown``
   when reached: a new bound needs a new valid certificate, and the effect
   of the change is unknown, not zero.
5. Every result gets one of the seven ``impact`` values with its reasons and
   the revalidation it needs (``rerun``, ``review``, ``new_evidence``,
   ``full_suite``). The earlier support stays in the report as
   ``support_before``; nothing is overwritten.

Over-approximation is the intent: an unnecessary re-run costs less than a
missed effect. ``unaffected`` and ``supported`` are the two "no recomputation
needed" answers; under the certified profile neither is given to a result
that is uncertain, whatever an exclusion says.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from ykn._core.canonical import digest
from ykn._core.enums import ChangeKind, Impact
from ykn.evidence.support import claim_status
from ykn.experimental.events import ChangeEvent
from ykn.experimental.graph import DependencyGraph

__all__ = [
    "IMPACT_SCHEMA_VERSION",
    "NEEDS",
    "NO_RECOMPUTATION",
    "analyze_impact",
    "needs_revalidation",
]

IMPACT_SCHEMA_VERSION: Final = "1.0"
#: Kinds of revalidation a result may need, in report order.
NEEDS: Final = ("rerun", "review", "new_evidence", "full_suite")
#: The two statuses that mean "no recomputation needed".
NO_RECOMPUTATION: Final = frozenset({Impact.UNAFFECTED.value, Impact.SUPPORTED.value})
#: Evidence kinds a test run can produce again; the others need a person.
_RERUN_KINDS: Final = frozenset(
    {
        "code_test",
        "independent_numerical_test",
        "convergence_study",
        "benchmark",
        "certified_numeric_bound",
        "experimental_validation",
    }
)
#: Effect of an event -> what an uncertain result needs.
_UNKNOWN_NEEDS: Final = {
    "invalidate": "full_suite",
    "remove": "review",
    "review": "review",
    "policy": "review",
}
_LIMITATIONS: Final = (
    "experimental: no stability promise",
    "the result is a candidate set within the given graph; a dependency that is "
    "neither recorded nor marked incomplete cannot be seen",
    "scope containment is not re-evaluated: a scope change re-checks every reached record",
    "an exclusion's justification is not verified",
    "a quantitative bound is never recomputed here; a reached bound is unknown",
)


def needs_revalidation(result: Mapping[str, Any]) -> bool:
    """True unless the result's status is ``unaffected`` or ``supported``."""
    return result["status"] not in NO_RECOMPUTATION


def _ordered(needs: set[str]) -> list[str]:
    return [n for n in NEEDS if n in needs]


class _Analysis:
    def __init__(
        self, graph: DependencyGraph, events: Sequence[ChangeEvent], certified: bool
    ) -> None:
        self.graph = graph
        self.events = list(events)
        self.certified = certified
        self.limitations: list[str] = list(_LIMITATIONS)
        self.global_unknown: list[str] = []
        self.reach: dict[int, dict[str, bool]] = {}
        self.policy: list[int] = []
        self.effective = [i for i, e in enumerate(self.events) if e.effective]
        for i in self.effective:
            self._walk(i, self.events[i])
        if self.effective and not graph.complete:
            self.global_unknown.append(
                "graph_complete is false: any result may rest on an undeclared dependency"
            )
        if not self.effective:
            self.uncertain: set[str] = set()
        elif self.global_unknown:
            self.uncertain = set(graph.nodes)
        else:
            self.uncertain = graph.incomplete_reach()
        self.unknown_needs = {_UNKNOWN_NEEDS[self.events[i].effect] for i in self.effective}

    def _walk(self, index: int, event: ChangeEvent) -> None:
        if event.kind == ChangeKind.POLICY_CHANGED:
            self.policy.append(index)
            return
        assert event.target is not None
        if event.target not in self.graph.nodes:
            self.global_unknown.append(
                f"event {index}: {event.target} is not in the graph; what rests on it is unknown"
            )
            return
        blocked: frozenset[str] = frozenset()
        if event.exclusions:
            if self.certified:
                self.limitations.append(
                    f"event {index}: {len(event.exclusions)} exclusion(s) ignored "
                    "(certified profile)"
                )
            else:
                blocked = frozenset(x.node for x in event.exclusions) - {event.target}
        self.reach[index] = self.graph.reach([event.target], blocked=blocked)

    def reached_by(self, node: str) -> list[int]:
        found = [i for i, nodes in self.reach.items() if node in nodes]
        if self.graph.kind(node) == "claim":
            found += self.policy
        return sorted(found)

    def possible(self, node: str, events: list[int]) -> bool:
        flags = [self.reach[i][node] for i in events if i in self.reach and node in self.reach[i]]
        return bool(flags) and all(flags)

    def effects(self, events: list[int]) -> set[str]:
        return {self.events[i].effect for i in events}

    # --- evidence ----------------------------------------------------------------

    def evidence_after(self, node: str) -> tuple[str | None, str | None]:
        """(applicability after the change or None when the record no longer counts, why)."""
        base = str(self.graph.nodes[node]["applicability"])
        events = [i for i in self.reach if node in self.reach[i]]
        for i in events:
            event = self.events[i]
            if event.effect == "remove" and event.target == node:
                return None, f"{event.kind} (event {i})"
        for i in events:
            event = self.events[i]
            kind = self.graph.nodes[node]["evidence_kind"]
            if event.effect == "invalidate" or (
                event.kind == ChangeKind.EQUATION_CORRECTED and kind == "equation_to_code_review"
            ):
                return "stale", f"stale after {event.kind} of {event.target} (event {i})"
        if node in self.uncertain and base == "applicable":
            return "unknown", "rests on a node with incomplete dependencies"
        return base, None

    @staticmethod
    def _item(node: Mapping[str, Any], applicability: str) -> dict[str, Any]:
        return {
            "kind": node["evidence_kind"],
            "outcome": node["outcome"],
            "applicability": applicability,
            "disputed": bool(node.get("disputed", False)),
        }

    # --- results -----------------------------------------------------------------

    def claim(self, node_id: str) -> dict[str, Any]:
        node = self.graph.nodes[node_id]
        requirement = node["requirement"]
        before_items, after_items, restored = [], [], []
        stale_kinds: set[str] = set()
        notes: list[str] = []
        for ev in self.graph.evidence_of(node_id):
            ev_node = self.graph.nodes[ev]
            base = str(ev_node["applicability"])
            before_items.append(self._item(ev_node, base))
            after, why = self.evidence_after(ev)
            if after is None:
                notes.append(f"{ev} no longer counts: {why}")
                continue
            after_items.append(self._item(ev_node, after))
            restored.append(self._item(ev_node, base))
            if after != base:
                notes.append(f"{ev}: {why}")
                if after == "stale":
                    stale_kinds.add(str(ev_node["evidence_kind"]))
        before, _ = claim_status(requirement, before_items)
        after, missing = claim_status(requirement, after_items)
        events = self.reached_by(node_id)
        uncertain = node_id in self.uncertain
        result = self._base(node_id, events)
        result["support_before"] = before
        result["support_after"] = after
        if node.get("bound") and events:
            result["bound_effect"] = "unknown"
            notes.append("rests on a quantitative bound: a new bound needs a new valid certificate")
        if not events and not uncertain:
            result["status"] = Impact.UNAFFECTED.value
            return result
        effects = self.effects(events)
        needs: set[str] = set()
        reasons = list(notes)
        review = bool(effects & {"review", "policy"})
        if review:
            needs.add("review")
            reasons += [
                f"{self.events[i].kind} of {self.events[i].target or 'the policy'} (event {i})"
                for i in events
                if self.events[i].effect in ("review", "policy")
            ]
        for kind in sorted(stale_kinds):
            needs.add("rerun" if kind in _RERUN_KINDS else "review")
        if after == "contradicted":
            status = Impact.VIOLATED.value
            needs.add("review")
            reasons.append("an applicable failing record contradicts the claim")
        elif after == "unsupported":
            again, _ = claim_status(requirement, restored)
            if again in ("supported", "review_required"):
                if stale_kinds:
                    status = Impact.STALE_EVIDENCE.value
                else:
                    status = Impact.UNKNOWN.value
                    needs |= self.unknown_needs
            else:
                status = Impact.UNSUPPORTED.value
                needs.add("new_evidence")
            reasons += [f"unmet: {m}" for m in missing]
        elif after == "review_required":
            status = Impact.REVIEW_REQUIRED.value
            needs.add("review")
        elif review:
            status = Impact.REVIEW_REQUIRED.value
        elif uncertain:
            status = Impact.UNKNOWN.value
            needs |= self.unknown_needs
            reasons.append("rests on a node with incomplete dependencies; independence not shown")
        else:
            status = Impact.SUPPORTED.value
            kept = sorted(
                ev
                for ev in self.graph.evidence_of(node_id)
                if self.evidence_after(ev)[0] == "applicable"
            )
            reasons.append(
                "still supported by records the change does not reach: " + ", ".join(kept)
            )
        if uncertain and status != Impact.UNKNOWN.value:
            reasons.append("also rests on a node with incomplete dependencies")
        result["status"] = status
        result["needs"] = [] if status == Impact.SUPPORTED.value else _ordered(needs)
        result["reasons"] = reasons
        return result

    def other(self, node_id: str) -> dict[str, Any]:
        events = self.reached_by(node_id)
        uncertain = node_id in self.uncertain
        result = self._base(node_id, events)
        if not events and not uncertain:
            result["status"] = Impact.UNAFFECTED.value
            return result
        effects = self.effects(events)
        needs: set[str] = set()
        reasons = [f"{self.events[i].kind} of {self.events[i].target} (event {i})" for i in events]
        status = Impact.UNKNOWN.value
        if "invalidate" in effects:
            status = Impact.STALE_EVIDENCE.value
            needs.add("rerun")
        if effects & {"review", "remove"}:
            needs.add("review")
            if "invalidate" not in effects:
                status = Impact.REVIEW_REQUIRED.value
        if not events:
            status = Impact.UNKNOWN.value
            needs |= self.unknown_needs
            reasons.append("rests on a node with incomplete dependencies; independence not shown")
        elif uncertain:
            reasons.append("also rests on a node with incomplete dependencies")
        result["status"] = status
        result["needs"] = _ordered(needs)
        result["reasons"] = reasons
        return result

    def _base(self, node_id: str, events: list[int]) -> dict[str, Any]:
        return {
            "node": node_id,
            "kind": self.graph.kind(node_id),
            "status": Impact.UNAFFECTED.value,
            "needs": [],
            "events": events,
            "possible": self.possible(node_id, events),
            "support_before": None,
            "support_after": None,
            "bound_effect": None,
            "reasons": [],
        }

    def report(self) -> dict[str, Any]:
        results = [
            self.claim(n) if self.graph.kind(n) == "claim" else self.other(n)
            for n in self.graph.results()
        ]
        counts = {status.value: 0 for status in Impact}
        for result in results:
            counts[result["status"]] += 1
        # The full suite is required when some result needs it: an uncertain
        # result after a change that invalidates evidence. A review-only change
        # makes uncertain results need a review, which no test run gives.
        suite = [r for r in results if "full_suite" in r["needs"]]
        reasons: list[str] = []
        if suite:
            reasons = list(self.global_unknown) or [
                f"{len(suite)} result(s) rest on nodes with incomplete dependencies"
            ]
        events = []
        for i, event in enumerate(self.events):
            item = event.to_dict()
            item.update(
                {
                    "index": i,
                    "effect": event.effect,
                    "effective": event.effective,
                    "in_graph": event.target is None or event.target in self.graph.nodes,
                }
            )
            events.append(item)
        return {
            "schema_version": IMPACT_SCHEMA_VERSION,
            "experimental": True,
            "certified_profile": self.certified,
            "graph_digest": self.graph.digest,
            "events_digest": digest([e.to_dict() for e in self.events]),
            "graph_complete": self.graph.complete,
            "events": events,
            "results": results,
            "counts": counts,
            "full_suite_required": bool(reasons),
            "full_suite_reasons": reasons,
            "limitations": self.limitations,
        }


def analyze_impact(
    graph: DependencyGraph, events: Sequence[ChangeEvent], *, certified: bool = False
) -> dict[str, Any]:
    """The impact report (``schemas/impact_report.schema.json``) of ``events`` on ``graph``.

    The same graph and events give the same report. ``certified`` selects the
    certified profile: exclusions are ignored, so a result can be
    ``unaffected`` only when no recorded or possible path reaches it and
    nothing it rests on has incomplete dependencies.
    """
    return _Analysis(graph, events, certified).report()
