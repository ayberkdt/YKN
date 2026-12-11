"""Revalidation plan builder: greedy, exact and the full suite (experimental; ROADMAP P7.2).

Experimental: no stability promise.

Requirements ``R`` come from an impact report: one requirement per result
that needs revalidation and per kind of revalidation it needs (``rerun``,
``review``, ``new_evidence``, ``full_suite``). Actions ``J`` (tests, reviews,
new certificates, the full suite) come from an actions document
(``schemas/revalidation_actions.schema.json``) with a cost and the
requirements each can produce evidence for (the coverage matrix ``A_rj``:
"can produce evidence", not "will pass"). An action may require others
(``z_j <= z_k``). provenance/07_revalidation.md states the problem:

    min sum_j c_j z_j  subject to  sum_j A_rj z_j >= 1 for every r,  z_j <= z_k,  z_j in {0, 1}

Costs. CPU milliseconds and human minutes have no common unit, so they are
reported separately and compared lexicographically: human minutes first,
then CPU milliseconds. Both are integers (no binary floats, SE-CJ1).

Strategies (``plan_strategy`` in the data model):

``greedy``
    The baseline: repeatedly take the action with the lowest cost per newly
    covered requirement (human minutes, then CPU milliseconds), prerequisites
    included in its cost.
``exact``
    Branch and bound over the candidate actions, seeded with the greedy plan.
    It runs only below an explicit size limit (``max_exact_actions``
    candidates, ``max_expansions`` search nodes); above it the plan is the
    greedy one and ``exact.optimal`` is ``null`` with the reason.
``full_suite``
    The mandatory full suite alone: what a release runs whatever the plan.

The full suite is always available. It covers every ``rerun`` and
``full_suite`` requirement and nothing else (it reviews no source). It is
forced into the plan when the impact report says it is required (an
``unknown`` result, a changed node outside the graph, an incomplete graph),
when ``mandatory_full_suite`` is set (a release: SSS-REL-003), and as the
fallback whenever a requirement has no action that can support it. A plan
is a candidate: nothing runs here, and :func:`assess_execution` turns the
outcomes of the actions that did run into a verdict that is ``green`` only
when every requirement is supported by a passing action (gate G7).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Final

from ykn._core.canonical import digest
from ykn._core.enums import Outcome, PlanStrategy, RevalidationVerdict
from ykn._core.errors import SchemaError
from ykn.experimental.events import NODE_ID
from ykn.experimental.impact import NEEDS, needs_revalidation

__all__ = [
    "ACTIONS_SCHEMA_VERSION",
    "ACTION_KINDS",
    "MAX_EXACT_ACTIONS",
    "MAX_EXPANSIONS",
    "PLAN_SCHEMA_VERSION",
    "Action",
    "Requirement",
    "actions_problems",
    "assess_execution",
    "build_plan",
    "parse_actions",
    "requirements_from_report",
]

ACTIONS_SCHEMA_VERSION: Final = "1.0"
PLAN_SCHEMA_VERSION: Final = "1.0"
ACTION_KINDS: Final = ("test", "review", "certificate", "full_suite")
#: Largest number of candidate actions the exact search accepts.
MAX_EXACT_ACTIONS: Final = 40
#: Largest number of search nodes the exact search visits.
MAX_EXPANSIONS: Final = 200_000
MAX_ACTIONS: Final = 5000
_FULL_SUITE_NEEDS: Final = frozenset({"rerun", "full_suite"})
_ACTION_FIELDS: Final = frozenset({"action_id", "kind", "cost", "covers", "requires", "files"})
_LIMITATIONS: Final = (
    "experimental: no stability promise",
    "a plan is a candidate: coverage means an action can produce evidence, not that it will pass",
    "costs are the given estimates; CPU and human cost are compared lexicographically "
    "(human minutes first)",
    "a target such as B_Q <= tau_Q is never added: running tests does not tighten a bound",
)

Cost = tuple[int, int]  # (human_min, cpu_ms)


@dataclass(frozen=True, slots=True)
class Requirement:
    """One revalidation a result needs."""

    node: str
    need: str

    @property
    def id(self) -> str:
        return f"{self.need}:{self.node}"


@dataclass(frozen=True, slots=True)
class Action:
    """A revalidation action with its cost, coverage and prerequisites."""

    action_id: str
    kind: str
    cpu_ms: int
    human_min: int
    covers: frozenset[tuple[str, str]]
    requires: tuple[str, ...]
    files: tuple[str, ...]

    @property
    def cost(self) -> Cost:
        return (self.human_min, self.cpu_ms)

    def can_cover(self, requirement: Requirement) -> bool:
        if self.kind == "full_suite":
            return requirement.need in _FULL_SUITE_NEEDS
        return (requirement.node, requirement.need) in self.covers


def _nonneg_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10**12


def actions_problems(document: object) -> list[str]:
    """Every way ``document`` fails the actions schema or its cross-field rules."""
    out: list[str] = []
    if not isinstance(document, Mapping):
        return ["$: must be an object"]
    extra = sorted(set(document) - {"schema_version", "actions"})
    if extra:
        out.append(f"$: unknown field(s) {extra}")
    if document.get("schema_version") != ACTIONS_SCHEMA_VERSION:
        out.append(f"$.schema_version: must be {ACTIONS_SCHEMA_VERSION!r}")
    actions = document.get("actions")
    if not isinstance(actions, list) or len(actions) > MAX_ACTIONS:
        return [*out, f"$.actions: must be an array of at most {MAX_ACTIONS} actions"]
    ids: list[str] = []
    suites = 0
    for i, item in enumerate(actions):
        path = f"$.actions[{i}]"
        if not isinstance(item, Mapping):
            out.append(f"{path}: must be an object")
            continue
        extra = sorted(set(item) - _ACTION_FIELDS)
        missing = sorted(_ACTION_FIELDS - set(item))
        if extra:
            out.append(f"{path}: unknown field(s) {extra}")
        if missing:
            out.append(f"{path}: missing field(s) {missing}")
        action_id = item.get("action_id")
        if isinstance(action_id, str) and 0 < len(action_id) <= 300:
            ids.append(action_id)
        elif "action_id" in item:
            out.append(f"{path}.action_id: must be a string of 1 to 300 characters")
        kind = item.get("kind")
        if "kind" in item and kind not in ACTION_KINDS:
            out.append(f"{path}.kind: must be one of {list(ACTION_KINDS)}")
        suites += kind == "full_suite"
        cost = item.get("cost")
        if "cost" in item and (
            not isinstance(cost, Mapping)
            or set(cost) != {"cpu_ms", "human_min"}
            or not all(_nonneg_int(cost[k]) for k in cost)
        ):
            out.append(f"{path}.cost: must be {{cpu_ms, human_min}} with integers >= 0")
        covers = item.get("covers")
        if "covers" in item:
            if not isinstance(covers, list) or len(covers) > 1000:
                out.append(f"{path}.covers: must be an array of at most 1000 items")
            else:
                for j, cover in enumerate(covers):
                    ok = (
                        isinstance(cover, Mapping)
                        and set(cover) == {"node", "need"}
                        and isinstance(cover["node"], str)
                        and NODE_ID.fullmatch(cover["node"]) is not None
                        and cover["need"] in NEEDS
                    )
                    if not ok:
                        out.append(f"{path}.covers[{j}]: must be {{node, need}} with a known need")
            if kind == "full_suite" and covers:
                out.append(
                    f"{path}.covers: the full suite covers every rerun implicitly; list none"
                )
        for name in ("requires", "files"):
            value = item.get(name)
            if name in item and (
                not isinstance(value, list)
                or len(value) > 1000
                or not all(isinstance(v, str) and 0 < len(v) <= 300 for v in value)
            ):
                out.append(f"{path}.{name}: must be an array of strings")
    if suites != 1:
        out.append(f"$.actions: exactly one full_suite action is required, found {suites}")
    if len(set(ids)) != len(ids):
        out.append("$.actions: duplicate action_id")
    known = set(ids)
    graph: dict[str, list[str]] = {}
    for item in actions:
        if isinstance(item, Mapping) and isinstance(item.get("action_id"), str):
            requires = item.get("requires")
            deps = [r for r in requires if isinstance(r, str)] if isinstance(requires, list) else []
            for dep in deps:
                if dep not in known:
                    out.append(f"$.actions: {item['action_id']} requires unknown action {dep!r}")
            graph[item["action_id"]] = [d for d in deps if d in known]
    if _has_cycle(graph):
        out.append("$.actions: the requires relation has a cycle")
    return out


def _has_cycle(graph: Mapping[str, Sequence[str]]) -> bool:
    state: dict[str, int] = {}
    for start in sorted(graph):
        if state.get(start):
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        while stack:
            node, i = stack.pop()
            if i == 0:
                if state.get(node) == 1:
                    return True
                if state.get(node) == 2:
                    continue
                state[node] = 1
            deps = graph.get(node, [])
            if i < len(deps):
                stack.append((node, i + 1))
                dep = deps[i]
                if state.get(dep) == 1:
                    return True
                if not state.get(dep):
                    stack.append((dep, 0))
            else:
                state[node] = 2
    return False


def parse_actions(document: object) -> dict[str, Action]:
    """``action_id -> Action`` of a valid document; :class:`SchemaError` otherwise."""
    problems = actions_problems(document)
    if problems:
        raise SchemaError("; ".join(problems)[:2000])
    assert isinstance(document, Mapping)
    return {
        item["action_id"]: Action(
            action_id=item["action_id"],
            kind=item["kind"],
            cpu_ms=item["cost"]["cpu_ms"],
            human_min=item["cost"]["human_min"],
            covers=frozenset((c["node"], c["need"]) for c in item["covers"]),
            requires=tuple(item["requires"]),
            files=tuple(item["files"]),
        )
        for item in document["actions"]
    }


def requirements_from_report(report: Mapping[str, Any]) -> list[Requirement]:
    """One requirement per result needing revalidation and per need, sorted."""
    found = {
        Requirement(result["node"], need)
        for result in report["results"]
        if needs_revalidation(result)
        for need in result["needs"]
    }
    return sorted(found, key=lambda r: (r.node, NEEDS.index(r.need)))


def _add(a: Cost, b: Cost) -> Cost:
    return (a[0] + b[0], a[1] + b[1])


class _Planner:
    def __init__(
        self,
        requirements: Sequence[Requirement],
        actions: Mapping[str, Action],
        forced: Iterable[str],
    ) -> None:
        self.actions = actions
        self.requirements = list(requirements)
        self.cover: dict[str, frozenset[int]] = {
            a: frozenset(i for i, r in enumerate(self.requirements) if action.can_cover(r))
            for a, action in sorted(actions.items())
        }
        self.closures: dict[str, frozenset[str]] = {a: self._closure(a) for a in actions}
        self.forced: set[str] = set()
        for a in forced:
            self.forced |= self.closures[a]
        self.supported = frozenset().union(*self.cover.values()) if self.cover else frozenset()

    def _closure(self, start: str) -> frozenset[str]:
        seen, stack = {start}, [start]
        while stack:
            for dep in self.actions[stack.pop()].requires:
                if dep not in seen:
                    seen.add(dep)
                    stack.append(dep)
        return frozenset(seen)

    def cost(self, selected: Iterable[str]) -> Cost:
        total: Cost = (0, 0)
        for a in selected:
            total = _add(total, self.actions[a].cost)
        return total

    def covered(self, selected: Iterable[str]) -> frozenset[int]:
        out: set[int] = set()
        for a in selected:
            out |= self.cover[a]
        return frozenset(out)

    def greedy(self) -> set[str]:
        selected = set(self.forced)
        covered = set(self.covered(selected))
        target = set(self.supported)
        while not target <= covered:
            best: tuple[Fraction, Fraction, str] | None = None
            for a in sorted(self.actions):
                if a in selected:
                    continue
                gain = len(self.cover[a] - covered)
                if gain == 0:
                    continue
                human, cpu = self.cost(self.closures[a] - selected)
                key = (Fraction(human, gain), Fraction(cpu, gain), a)
                if best is None or key < best:
                    best = key
            assert best is not None
            add = self.closures[best[2]] - selected
            selected |= add
            covered |= self.covered(add)
        return selected

    def exact(
        self, incumbent: set[str], max_actions: int, max_expansions: int
    ) -> tuple[set[str], bool | None, str | None, int, int]:
        """(selection, optimal, reason, candidates, expansions)."""
        base_covered = self.covered(self.forced)
        remaining = self.supported - base_covered
        candidates = sorted(a for a in self.actions if self.cover[a] & remaining)
        if len(candidates) > max_actions:
            return (
                incumbent,
                None,
                f"size limit: {len(candidates)} candidate actions > {max_actions}",
                len(candidates),
                0,
            )
        covering = {
            r: sorted(
                (a for a in candidates if r in self.cover[a]),
                key=lambda a: (self.cost(self.closures[a]), a),
            )
            for r in remaining
        }
        best_cost = self.cost(incumbent)
        best = set(incumbent)
        expansions = 0
        aborted = False

        def search(selected: frozenset[str], covered: frozenset[int], cost: Cost) -> None:
            nonlocal best_cost, best, expansions, aborted
            if aborted:
                return
            expansions += 1
            if expansions > max_expansions:
                aborted = True
                return
            if cost >= best_cost:
                return
            open_ = remaining - covered
            if not open_:
                best_cost, best = cost, set(selected)
                return
            pick = min(open_, key=lambda r: (len(covering[r]), r))
            for a in covering[pick]:
                add = self.closures[a] - selected
                search(selected | add, covered | self.covered(add), _add(cost, self.cost(add)))

        search(frozenset(self.forced), base_covered, self.cost(self.forced))
        if aborted:
            return (
                incumbent,
                None,
                f"search budget: more than {max_expansions} nodes",
                len(candidates),
                expansions - 1,
            )
        return best, True, None, len(candidates), expansions


def build_plan(
    report: Mapping[str, Any],
    actions: Mapping[str, Action],
    *,
    strategy: str = PlanStrategy.GREEDY.value,
    mandatory_full_suite: bool = False,
    max_exact_actions: int = MAX_EXACT_ACTIONS,
    max_expansions: int = MAX_EXPANSIONS,
) -> dict[str, Any]:
    """The revalidation plan (``schemas/revalidation_plan.schema.json``) for an impact report."""
    if strategy not in {s.value for s in PlanStrategy}:
        raise ValueError(f"strategy must be one of {[s.value for s in PlanStrategy]}")
    suite = next(a for a in sorted(actions) if actions[a].kind == "full_suite")
    requirements = requirements_from_report(report)
    reasons: list[str] = []
    if mandatory_full_suite:
        reasons.append("mandatory full suite (release; SSS-REL-003)")
    if report["full_suite_required"]:
        reasons += [f"impact: {r}" for r in report["full_suite_reasons"]]
    if strategy == PlanStrategy.FULL_SUITE:
        reasons.append("strategy full_suite")
    forced = [suite] if reasons else []
    planner = _Planner(requirements, actions, forced)
    exact: dict[str, Any] = {
        "attempted": False,
        "optimal": None,
        "reason": None,
        "candidates": 0,
        "expansions": 0,
    }
    if strategy == PlanStrategy.FULL_SUITE:
        selected = set(planner.forced)
    else:
        selected = planner.greedy()
        if strategy == PlanStrategy.EXACT:
            selected, optimal, why, candidates, expansions = planner.exact(
                selected, max_exact_actions, max_expansions
            )
            exact = {
                "attempted": True,
                "optimal": optimal,
                "reason": why,
                "candidates": candidates,
                "expansions": expansions,
            }
    uncovered = [r for i, r in enumerate(requirements) if i not in planner.covered(selected)]
    unsupported = [r for i, r in enumerate(requirements) if i not in planner.supported]
    if unsupported and suite not in selected:
        reasons.append(
            f"fallback: {len(unsupported)} requirement(s) have no action that can support them"
        )
        selected |= planner.closures[suite]
        uncovered = [r for i, r in enumerate(requirements) if i not in planner.covered(selected)]
    human, cpu = planner.cost(selected)
    covered_ids = {r.id for r in uncovered}
    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "experimental": True,
        "strategy": strategy,
        "impact_digest": digest(report),
        "requirements": [
            {
                "id": r.id,
                "node": r.node,
                "need": r.need,
                "covered_by": sorted(a for a in selected if actions[a].can_cover(r)),
            }
            for r in requirements
        ],
        "selected": sorted(selected),
        "cost": {"cpu_ms": cpu, "human_min": human},
        "covered": not covered_ids,
        "uncovered": [r.id for r in uncovered],
        "full_suite_action": suite,
        "full_suite_included": suite in selected,
        "full_suite_reasons": reasons,
        "exact": exact,
        "limitations": list(_LIMITATIONS),
    }


def assess_execution(plan: Mapping[str, Any], outcomes: Mapping[str, str]) -> dict[str, Any]:
    """The verdict after the selected actions ran (gate G7).

    ``outcomes`` maps action ids to an ``outcome`` value. The verdict is
    ``red`` when a selected action failed, ``green`` only when the plan covers
    every requirement and every selected action passed, and ``unknown``
    otherwise: an uncovered requirement (no support), or a selected action
    that did not run or was inconclusive. An outcome for an action not in the
    plan is ignored with a reason. Passing tests never turn an unsupported
    requirement green.
    """
    allowed = {o.value for o in Outcome}
    selected = list(plan["selected"])
    reasons: list[str] = []
    actions = []
    for action_id in selected:
        outcome = outcomes.get(action_id, "not_run")
        if outcome not in allowed:
            raise ValueError(f"unknown outcome {outcome!r} for {action_id}")
        actions.append({"action_id": action_id, "outcome": outcome})
    extra = sorted(set(outcomes) - set(selected))
    if extra:
        reasons.append(f"outcomes for actions not in the plan are ignored: {extra}")
    passed = {a["action_id"] for a in actions if a["outcome"] == "pass"}
    failed = sorted(a["action_id"] for a in actions if a["outcome"] == "fail")
    requirements = [
        {"id": r["id"], "satisfied": bool(set(r["covered_by"]) & passed)}
        for r in plan["requirements"]
    ]
    if failed:
        verdict = RevalidationVerdict.RED.value
        reasons.append(f"failed: {failed}")
    else:
        verdict = RevalidationVerdict.GREEN.value
        if not plan["covered"]:
            verdict = RevalidationVerdict.UNKNOWN.value
            reasons.append(
                f"{len(plan['uncovered'])} requirement(s) have no supporting action; "
                "passing tests do not support them"
            )
        unmet = [r["id"] for r in requirements if not r["satisfied"]]
        if unmet:
            verdict = RevalidationVerdict.UNKNOWN.value
            reasons.append(f"{len(unmet)} requirement(s) not supported by a passing action")
        not_passed = sorted(a["action_id"] for a in actions if a["outcome"] != "pass")
        if not_passed:
            verdict = RevalidationVerdict.UNKNOWN.value
            reasons.append(f"did not pass: {not_passed}")
    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "experimental": True,
        "verdict": verdict,
        "plan_digest": digest(plan),
        "actions": actions,
        "requirements": requirements,
        "reasons": reasons,
    }
