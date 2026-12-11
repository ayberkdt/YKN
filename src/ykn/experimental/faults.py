"""A synthetic injected-fault set and its evaluation (experimental; ROADMAP P7.1, P7.2).

Experimental: no stability promise. Everything here is synthetic: no real
project, no real test suite, no real costs. It exists to measure the impact
algorithm and the plan builder against baselines on a known truth, as the P7
acceptance asks; it is not evidence about any real project (that is P8).

A *world* is generated from a seed. It has references, equations, proof
assumptions, datasets, libraries and methods (each with one implementation
file); methods call earlier methods, and some calls are taken only in a
branch that the recorded trace did not take. Each method asserts an
implementation claim (tested) and possibly a second claim: either a
mathematical one (a code test or an analytic derivation that rests on an
equation and an assumption, not on the code) or a numerical one (an
independent numerical test and an equation-to-code review). Recorded runs
produce outputs from top-level methods.

The *true* dependencies are written down first. The *declared* graph handed
to the tool is derived from them: every call is declared (static view;
branch-only calls as ``certain: false``), but some methods and outputs also
have *hidden* dependencies (a dataset read through configuration, a library
loaded dynamically, an untraced callback) that the declared graph lacks.
Three variants differ only there:

``complete``
    no hidden dependencies; every node is complete.
``flagged``
    hidden dependencies exist and the nodes that have them are marked
    ``dependencies_complete: false`` (the tool's soundness assumption holds).
``unflagged``
    the same hidden dependencies, but nothing is marked (the assumption is
    broken; a negative result, reported separately).

Faults are change events of seven types (code, source, data, schema,
environment, branch, unit) plus harmless ones (a comment-only edit with an
unchanged AST digest, a behaviour-preserving refactor, a correction of a
reference nobody cites). Some breaking faults carry a deliberately wrong
exclusion, so the certified and development profiles can be told apart.

Ground truth is computed from the true dependencies alone, by its own
reachability walk, never by the impact module (the labels are independent of
the tool and of any test suite): a result is *affected* when it is reachable
from the changed node; it is *critical* when the fault is breaking and the
result is affected. The revalidation a critical result needs is ``review``
for a source fault and ``rerun`` otherwise. A method *misses* a critical
result when it does not give it that revalidation (``full_suite`` counts as
a re-run; a full suite reviews nothing).

Selection methods compared:

``full_suite``          every result re-run, nothing reviewed;
``file_heuristic``      tests whose files include the changed file;
``static_reverse``      reverse reachability over the declared graph,
                        incompleteness ignored (unknown taken as unaffected);
``dynamic_trace``       the same over observed edges only (uncertain edges dropped);
``ykn_development``     the impact algorithm, exclusions honoured;
``ykn_certified``       the impact algorithm, certified profile.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from ykn.experimental.events import ChangeEvent, Exclusion
from ykn.experimental.graph import DependencyGraph, load_graph
from ykn.experimental.impact import analyze_impact, needs_revalidation
from ykn.experimental.plan import Action, build_plan, parse_actions

__all__ = [
    "FAULT_TYPES",
    "METHODS",
    "VARIANTS",
    "Fault",
    "World",
    "evaluate",
    "faults_for",
    "make_world",
]

VARIANTS: Final = ("complete", "flagged", "unflagged")
FAULT_TYPES: Final = (
    "code",
    "source",
    "data",
    "schema",
    "environment",
    "branch",
    "unit",
    "harmless",
)
METHODS: Final = (
    "full_suite",
    "file_heuristic",
    "static_reverse",
    "dynamic_trace",
    "ykn_development",
    "ykn_certified",
)
_PER_TYPE: Final = 6
_LOCKFILE: Final = "requirements.lock"
_REFERENCES_FILE: Final = "bibliography/references.json"


@dataclass
class World:
    """One generated world: the declared graph, the true edges and the actions."""

    seed: int
    variant: str
    graph_document: dict[str, Any]
    true_edges: dict[str, set[str]]
    observed: set[tuple[str, str]]
    actions_document: dict[str, Any]
    files: dict[str, str]
    callees_by_branch: list[str]
    datasets_used: list[str]
    unused_references: list[str]
    graph: DependencyGraph = field(init=False)
    actions: dict[str, Action] = field(init=False)

    def __post_init__(self) -> None:
        self.graph = load_graph(self.graph_document)
        self.actions = parse_actions(self.actions_document)

    def true_reach(self, start: str) -> set[str]:
        """Ground truth: every node reachable from ``start`` over the true edges."""
        seen, stack = {start}, [start]
        while stack:
            for target in self.true_edges.get(stack.pop(), ()):
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        return seen


@dataclass(frozen=True)
class Fault:
    """An injected fault: the event, its type, whether it breaks anything, its truth."""

    type: str
    event: ChangeEvent
    breaking: bool
    changed_file: str | None
    affected: frozenset[str]
    critical: frozenset[str]
    need: str


class _Gen:
    def __init__(self, seed: int, variant: str) -> None:
        self.rng = random.Random(seed)
        self.variant = variant
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[tuple[str, str], bool] = {}
        self.hidden: set[tuple[str, str]] = set()
        self.observed: set[tuple[str, str]] = set()
        self.files: dict[str, str] = {}
        self.truth_extra: set[tuple[str, str]] = set()

    def node(self, node_id: str, **attributes: Any) -> str:
        self.nodes[node_id] = {
            "id": node_id,
            "kind": node_id.split(":", 1)[0],
            "dependencies_complete": True,
            **attributes,
        }
        return node_id

    def edge(
        self, source: str, target: str, *, certain: bool = True, observed: bool = True
    ) -> None:
        self.edges[(source, target)] = certain
        if certain and observed:
            self.observed.add((source, target))

    def hide(self, source: str, target: str) -> None:
        """A true dependency the declared graph lacks."""
        self.hidden.add((source, target))
        if self.variant == "flagged":
            self.nodes[target]["dependencies_complete"] = False


def make_world(seed: int, variant: str = "flagged", *, methods: int = 16) -> World:
    """Generate one world (deterministic in ``seed``, ``variant`` and ``methods``)."""
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {list(VARIANTS)}")
    g = _Gen(seed, variant)
    rng = g.rng
    refs = [g.node(f"reference:REF-S{i}") for i in range(6)]
    unused = [g.node(f"reference:REF-UNUSED{i}") for i in range(2)]
    equations = []
    for i, ref in enumerate(refs[:4]):
        eq = g.node(f"equation:{ref.split(':', 1)[1]}/eq{i}")
        g.edge(ref, eq)
        equations.append(eq)
    assumptions = [g.node(f"assumption:syn.a{i}") for i in range(3)]
    datasets = [g.node(f"dataset:syn_data_{i}") for i in range(3)]
    libraries = [g.node(f"dependency:lib{c}") for c in "abc"]
    method_ids = [f"method:syn.m{i:02d}" for i in range(methods)]
    branch_callees: set[str] = set()
    datasets_used: set[str] = set()
    tests: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []

    def claim(node_id: str, requirement: Mapping[str, Any], bound: bool = False) -> str:
        attributes: dict[str, Any] = {"requirement": dict(requirement)}
        if bound:
            attributes["bound"] = True
        return g.node(node_id, **attributes)

    def evidence(node_id: str, kind: str) -> str:
        return g.node(node_id, evidence_kind=kind, outcome="pass", applicability="applicable")

    counter = 0

    def ev_id() -> str:
        nonlocal counter
        counter += 1
        return f"evidence:EV-{seed:04x}{counter:012x}"

    for i, method in enumerate(method_ids):
        g.node(method)
        name = method.split(":", 1)[1]
        impl = g.node(f"implementation:{name}.impl", file=f"src/syn/m{i:02d}.py")
        g.files[impl] = f"src/syn/m{i:02d}.py"
        g.edge(impl, method)
        for ref in rng.sample(refs, rng.randint(1, 2)):
            g.edge(ref, method)
        cited: str | None = rng.choice(equations) if rng.random() < 0.5 else None
        if cited is not None:
            g.edge(cited, method)
        g.edge(rng.choice(libraries), method)
        if rng.random() < 0.3:
            data = rng.choice(datasets)
            g.edge(data, method)
            datasets_used.add(data)
        for callee in rng.sample(method_ids[:i], min(i, rng.randint(0, 2))):
            branch = rng.random() < 0.3
            g.edge(callee, method, certain=not branch, observed=not branch)
            if branch:
                branch_callees.add(callee)
        if variant != "complete" and rng.random() < 0.15:
            hidden = rng.choice(datasets + libraries)
            if hidden in datasets:
                datasets_used.add(hidden)
            g.hide(hidden, method)
        # implementation claim: one code test resting on the code
        c_impl = claim(f"claim:{name}#implementation", {"kind": "code_test"})
        e_test = evidence(ev_id(), "code_test")
        g.edge(method, e_test)
        g.edge(e_test, c_impl)
        g.edge(method, c_impl)
        tests.append(
            {
                "id": f"test:tests/test_m{i:02d}.py::test_implementation",
                "covers": [c_impl],
                "files": [g.files[impl]],
                "cpu": rng.randint(200, 8000),
            }
        )
        reviews.append({"id": f"review:{c_impl}", "covers": [c_impl], "human": rng.randint(15, 60)})
        roll = rng.random()
        if roll < 0.35:
            # mathematical claim: any of a code test or an analytic derivation
            c_math = claim(
                f"claim:{name}#identity",
                {"any_of": [{"kind": "code_test"}, {"kind": "analytic_derivation"}]},
            )
            e_code = evidence(ev_id(), "code_test")
            e_deriv = evidence(ev_id(), "analytic_derivation")
            g.edge(method, e_code)
            g.edge(e_code, c_math)
            g.edge(e_deriv, c_math)
            g.edge(method, c_math)
            a = rng.choice(assumptions)
            g.edge(a, e_deriv)
            if cited is not None:
                g.edge(cited, e_deriv)
            # truth: the proposition rests on its mathematics, not on the code
            g.truth_extra.add((a, c_math))
            if cited is not None:
                g.truth_extra.add((cited, c_math))
            tests.append(
                {
                    "id": f"test:tests/test_m{i:02d}.py::test_identity",
                    "covers": [c_math],
                    "files": [g.files[impl]],
                    "cpu": rng.randint(200, 4000),
                }
            )
            reviews.append(
                {"id": f"review:{c_math}", "covers": [c_math], "human": rng.randint(30, 120)}
            )
        elif roll < 0.7:
            c_num = claim(
                f"claim:{name}#accuracy",
                {
                    "all_of": [
                        {"kind": "independent_numerical_test"},
                        {"kind": "equation_to_code_review"},
                    ]
                },
                bound=rng.random() < 0.3,
            )
            e_num = evidence(ev_id(), "independent_numerical_test")
            e_rev = evidence(ev_id(), "equation_to_code_review")
            g.edge(method, e_num)
            g.edge(method, e_rev)
            g.edge(e_num, c_num)
            g.edge(e_rev, c_num)
            g.edge(method, c_num)
            if cited is not None:
                g.edge(cited, e_rev)
            tests.append(
                {
                    "id": f"test:tests/test_m{i:02d}.py::test_accuracy",
                    "covers": [c_num],
                    "files": [g.files[impl]],
                    "cpu": rng.randint(1000, 15000),
                }
            )
            reviews.append(
                {"id": f"review:{c_num}", "covers": [c_num], "human": rng.randint(20, 90)}
            )

    # integration tests: one run exercises several implementation claims at once,
    # cheaper than their unit tests together (a set-cover choice for the planner)
    impl_claims = sorted(n for n in g.nodes if n.endswith("#implementation"))
    for k in range(4):
        covered = rng.sample(impl_claims, min(len(impl_claims), rng.randint(3, 6)))
        unit_cost = sum(t["cpu"] for t in tests if t["covers"][0] in covered)
        tests.append(
            {
                "id": f"test:tests/test_integration.py::test_scenario_{k}",
                "covers": sorted(covered),
                "files": ["tests/test_integration.py"],
                "cpu": max(1, unit_cost * rng.randint(55, 95) // 100),
            }
        )

    # recorded runs: outputs of top-level methods
    top = method_ids[-6:]
    for k, method in enumerate(rng.sample(top, 4)):
        output = g.node(f"output:RUN-{seed:04d}{k:02d}/result")
        upstream = _declared_upstream(g, method, observed_only=True)
        for m in sorted(upstream):
            g.edge(m, output)
        g.edge(method, output)
        if variant != "complete" and rng.random() < 0.25:
            # an untraced callback: the output truly rests on another method
            g.hide(rng.choice(method_ids[: len(method_ids) // 2]), output)
        index = method_ids.index(method)
        tests.append(
            {
                "id": f"test:regenerate RUN-{seed:04d}{k:02d}",
                "covers": [output],
                "files": [f"src/syn/m{index:02d}.py"],
                "cpu": rng.randint(20000, 60000),
            }
        )
        reviews.append({"id": f"review:{output}", "covers": [output], "human": rng.randint(10, 30)})

    actions: list[dict[str, Any]] = [
        {
            "action_id": "full_suite",
            "kind": "full_suite",
            "cost": {"cpu_ms": sum(t["cpu"] for t in tests), "human_min": 0},
            "covers": [],
            "requires": [],
            "files": [],
        }
    ]
    for t in tests:
        actions.append(
            {
                "action_id": t["id"],
                "kind": "test",
                "cost": {"cpu_ms": t["cpu"], "human_min": 0},
                "covers": [
                    {"node": n, "need": need}
                    for n in t["covers"]
                    for need in ("rerun", "new_evidence")
                ],
                "requires": [],
                "files": t["files"],
            }
        )
    for r in reviews:
        actions.append(
            {
                "action_id": r["id"],
                "kind": "review",
                "cost": {"cpu_ms": 0, "human_min": r["human"]},
                "covers": [{"node": n, "need": "review"} for n in r["covers"]],
                "requires": [],
                "files": [],
            }
        )
    document = {
        "schema_version": "1.0",
        "graph_complete": True,
        "nodes": [g.nodes[k] for k in sorted(g.nodes)],
        "edges": [
            {"from": s, "to": t, "relation": "depends", "certain": c}
            for (s, t), c in sorted(g.edges.items())
        ],
    }
    # Truth: the real dependencies between non-evidence nodes (evidence is the
    # tool's bookkeeping), the hidden ones included. A mathematical claim rests on
    # its mathematics (truth_extra), not on the method's code.
    true_edges: dict[str, set[str]] = {}
    for source, target in set(g.edges) | g.hidden | g.truth_extra:
        if source.startswith("evidence:") or target.startswith("evidence:"):
            continue
        if source.startswith("method:") and target.endswith("#identity"):
            continue
        true_edges.setdefault(source, set()).add(target)
    return World(
        seed=seed,
        variant=variant,
        graph_document=document,
        true_edges=true_edges,
        observed=g.observed,
        actions_document={"schema_version": "1.0", "actions": actions},
        files=g.files,
        callees_by_branch=sorted(branch_callees),
        datasets_used=sorted(datasets_used),
        unused_references=unused,
    )


def _declared_upstream(g: _Gen, node: str, *, observed_only: bool) -> set[str]:
    """Methods ``node`` rests on over (observed) declared call edges."""
    reverse: dict[str, list[str]] = {}
    for s, t in g.edges:
        if s.startswith("method:") and t.startswith("method:"):
            if observed_only and (s, t) not in g.observed:
                continue
            reverse.setdefault(t, []).append(s)
    seen: set[str] = set()
    stack = [node]
    while stack:
        for s in reverse.get(stack.pop(), []):
            if s not in seen:
                seen.add(s)
                stack.append(s)
    return seen


def _truth(
    world: World, event: ChangeEvent, breaking: bool
) -> tuple[frozenset[str], frozenset[str]]:
    if not event.effective or event.target is None:
        return frozenset(), frozenset()
    results = {
        n
        for n in world.true_reach(event.target)
        if n.split(":", 1)[0] in ("claim", "output", "note")
    }
    affected = frozenset(results)
    return affected, (affected if breaking else frozenset())


def faults_for(world: World, *, per_type: int = _PER_TYPE) -> list[Fault]:
    """The injected faults of a world (deterministic)."""
    rng = random.Random(world.seed * 7919 + VARIANTS.index(world.variant))
    nodes = sorted(world.graph.nodes)
    impls = [n for n in nodes if n.startswith("implementation:")]
    methods = [n for n in nodes if n.startswith("method:")]
    refs = [n for n in nodes if n.startswith("reference:") and n not in world.unused_references]
    libraries = [n for n in nodes if n.startswith("dependency:")]
    out: list[Fault] = []

    def add(
        kind: str,
        type_: str,
        target: str,
        breaking: bool,
        changed_file: str | None,
        *,
        same: bool = False,
        need: str = "rerun",
        reason: str = "",
    ) -> None:
        old = f"v{len(out)}"
        event = ChangeEvent(kind, target, old, old if same else f"{old}+1", reason or type_)
        if breaking and len(out) % 5 == 0:
            # a deliberately wrong exclusion: the excluded result does depend on the change
            truly = sorted(world.true_reach(target) & set(world.graph.results()))
            if truly:
                event = ChangeEvent(
                    kind,
                    target,
                    event.old,
                    event.new,
                    event.reason,
                    exclusions=(Exclusion(truly[0], "scope_disjoint", "injected wrong exclusion"),),
                )
        affected, critical = _truth(world, event, breaking)
        out.append(Fault(type_, event, breaking, changed_file, affected, critical, need))

    def file_of(method: str) -> str:
        return world.files[f"implementation:{method.split(':', 1)[1]}.impl"]

    for impl in rng.sample(impls, min(per_type, len(impls))):
        add("code_changed", "code", impl, True, world.files[impl])
    for ref in rng.sample(refs, min(per_type, len(refs))):
        kind = rng.choice(["reference_corrected", "reference_retracted"])
        add(kind, "source", ref, True, _REFERENCES_FILE, need="review")
    datasets = world.datasets_used or [n for n in nodes if n.startswith("dataset:")]
    for i in range(per_type):
        data = datasets[i % len(datasets)]
        add("data_changed", "data", data, True, f"data/{data.split(':', 1)[1]}.csv")
    for method in rng.sample(methods, min(per_type, len(methods))):
        add("contract_changed", "schema", method, True, file_of(method), reason="output schema")
    for i in range(per_type):
        add("dependency_changed", "environment", libraries[i % len(libraries)], True, _LOCKFILE)
    branch = world.callees_by_branch or methods
    for i in range(per_type):
        method = branch[i % len(branch)]
        impl = f"implementation:{method.split(':', 1)[1]}.impl"
        add("code_changed", "branch", impl, True, world.files[impl])
    for method in rng.sample(methods, min(per_type, len(methods))):
        add("contract_changed", "unit", method, True, file_of(method), reason="output unit")
    harmless_impls = rng.sample(impls, min(4, len(impls)))
    for impl in harmless_impls[:2]:
        add("code_changed", "harmless", impl, False, world.files[impl], same=True, reason="comment")
    for impl in harmless_impls[2:]:
        add("code_changed", "harmless", impl, False, world.files[impl], reason="refactor")
    for ref in world.unused_references:
        add("reference_corrected", "harmless", ref, False, _REFERENCES_FILE, need="review")
    return out


# --- selection methods ----------------------------------------------------------------------


def _need_of(event: ChangeEvent) -> str:
    return "review" if event.effect == "review" else "rerun"


def _select_reach(world: World, fault: Fault, *, certain_only: bool) -> dict[str, set[str]]:
    event = fault.event
    if not event.effective or event.target is None or event.target not in world.graph.nodes:
        return {}
    reached = world.graph.reach([event.target], certain_only=certain_only)
    need = _need_of(event)
    return {n: {need} for n in reached if world.graph.kind(n) in ("claim", "output", "note")}


def _select_file(world: World, fault: Fault) -> tuple[dict[str, set[str]], list[str]]:
    if not fault.event.effective or fault.changed_file is None:
        return {}, []
    chosen = sorted(
        a
        for a, action in world.actions.items()
        if action.kind == "test" and fault.changed_file in action.files
    )
    flagged: dict[str, set[str]] = {}
    for a in chosen:
        for node, need in world.actions[a].covers:
            if need == "rerun":
                flagged.setdefault(node, set()).add("rerun")
    return flagged, chosen


def _provides(needs: Iterable[str], need: str) -> bool:
    given = set(needs)
    if need == "rerun":
        return bool(given & {"rerun", "full_suite"})
    return need in given


def _report_for(flagged: Mapping[str, set[str]]) -> dict[str, Any]:
    """A minimal impact-report shape, so a baseline's selection can be planned the same way."""
    return {
        "results": [
            {"node": n, "status": "stale_evidence", "needs": sorted(needs)}
            for n, needs in sorted(flagged.items())
        ],
        "full_suite_required": False,
        "full_suite_reasons": [],
    }


@dataclass
class _Tally:
    faults: int = 0
    tp: int = 0
    fp: int = 0
    fn: int = 0
    critical: int = 0
    critical_missed: int = 0
    faults_with_critical_miss: int = 0
    cpu_ms: int = 0
    human_min: int = 0
    plans_covered: int | None = 0
    full_suite_forced: int = 0
    by_type: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        precision = None if self.tp + self.fp == 0 else round(self.tp / (self.tp + self.fp), 4)
        recall = None if self.tp + self.fn == 0 else round(self.tp / (self.tp + self.fn), 4)
        return {
            "faults": self.faults,
            "true_positive": self.tp,
            "false_positive_unnecessary": self.fp,
            "false_negative": self.fn,
            "precision": precision,
            "recall": recall,
            "critical_results": self.critical,
            "critical_missed": self.critical_missed,
            "faults_with_critical_miss": self.faults_with_critical_miss,
            "critical_missed_by_type": dict(sorted(self.by_type.items())),
            "plan_cpu_ms": self.cpu_ms,
            "plan_human_min": self.human_min,
            "plans_covered": self.plans_covered,
            "full_suite_forced": self.full_suite_forced,
        }


def _score(
    tally: _Tally,
    fault: Fault,
    flagged: Mapping[str, Iterable[str]],
) -> None:
    flagged_set = set(flagged)
    tally.faults += 1
    tally.tp += len(flagged_set & fault.affected)
    tally.fp += len(flagged_set - fault.affected)
    tally.fn += len(fault.affected - flagged_set)
    tally.critical += len(fault.critical)
    missed = [r for r in fault.critical if not _provides(flagged.get(r, ()), fault.need)]
    tally.critical_missed += len(missed)
    if missed:
        tally.faults_with_critical_miss += 1
        tally.by_type[fault.type] = tally.by_type.get(fault.type, 0) + len(missed)


def evaluate(
    seeds: Sequence[int] = (1, 2, 3, 4, 5),
    variants: Sequence[str] = VARIANTS,
    *,
    methods: int = 16,
    per_type: int = _PER_TYPE,
) -> dict[str, Any]:
    """Run every selection method on every fault of every world; counts only, no timings."""
    out: dict[str, Any] = {
        "synthetic": True,
        "seeds": list(seeds),
        "methods_per_world": methods,
        "faults_per_type": per_type,
        "variants": {},
    }
    for variant in variants:
        tallies = {m: _Tally() for m in METHODS}
        # not planned: the full suite and the file heuristic are fixed selections
        tallies["full_suite"].plans_covered = None
        tallies["file_heuristic"].plans_covered = None
        plan_tallies = {s: _Tally() for s in ("greedy", "exact")}
        exact_stats = {"attempted": 0, "optimal": 0, "fallback": 0, "greedy_worse": 0}
        fault_counts: dict[str, int] = {}
        wrong_exclusions = 0
        for seed in seeds:
            world = make_world(seed, variant, methods=methods)
            suite = next(a for a, act in world.actions.items() if act.kind == "full_suite")
            suite_cpu = world.actions[suite].cpu_ms
            for fault in faults_for(world, per_type=per_type):
                fault_counts[fault.type] = fault_counts.get(fault.type, 0) + 1
                wrong_exclusions += bool(fault.event.exclusions)
                # full suite: every result re-run, nothing reviewed
                every = (
                    {n: {"rerun"} for n in world.graph.results()} if fault.event.effective else {}
                )
                _score(tallies["full_suite"], fault, every)
                if fault.event.effective:
                    tallies["full_suite"].cpu_ms += suite_cpu
                flagged, chosen = _select_file(world, fault)
                _score(tallies["file_heuristic"], fault, flagged)
                tallies["file_heuristic"].cpu_ms += sum(world.actions[a].cpu_ms for a in chosen)
                for name, certain_only in (("static_reverse", False), ("dynamic_trace", True)):
                    selection = _select_reach(world, fault, certain_only=certain_only)
                    _score(tallies[name], fault, selection)
                    plan = build_plan(_report_for(selection), world.actions)
                    tallies[name].cpu_ms += plan["cost"]["cpu_ms"]
                    tallies[name].human_min += plan["cost"]["human_min"]
                    tallies[name].plans_covered = (tallies[name].plans_covered or 0) + plan[
                        "covered"
                    ]
                for name, certified in (("ykn_development", False), ("ykn_certified", True)):
                    report = analyze_impact(world.graph, [fault.event], certified=certified)
                    needs = {
                        r["node"]: r["needs"] for r in report["results"] if needs_revalidation(r)
                    }
                    _score(tallies[name], fault, needs)
                    plan = build_plan(report, world.actions, strategy="greedy")
                    tallies[name].cpu_ms += plan["cost"]["cpu_ms"]
                    tallies[name].human_min += plan["cost"]["human_min"]
                    tallies[name].plans_covered = (tallies[name].plans_covered or 0) + plan[
                        "covered"
                    ]
                    tallies[name].full_suite_forced += plan["full_suite_included"]
                    if certified:
                        greedy = plan
                        exact = build_plan(report, world.actions, strategy="exact")
                        for key, chosen_plan in (("greedy", greedy), ("exact", exact)):
                            t = plan_tallies[key]
                            t.faults += 1
                            t.cpu_ms += chosen_plan["cost"]["cpu_ms"]
                            t.human_min += chosen_plan["cost"]["human_min"]
                            t.plans_covered = (t.plans_covered or 0) + chosen_plan["covered"]
                            t.full_suite_forced += chosen_plan["full_suite_included"]
                        exact_stats["attempted"] += 1
                        if exact["exact"]["optimal"] is True:
                            exact_stats["optimal"] += 1
                        else:
                            exact_stats["fallback"] += 1
                        g_cost = (greedy["cost"]["human_min"], greedy["cost"]["cpu_ms"])
                        e_cost = (exact["cost"]["human_min"], exact["cost"]["cpu_ms"])
                        exact_stats["greedy_worse"] += e_cost < g_cost
        out["variants"][variant] = {
            "faults_by_type": dict(sorted(fault_counts.items())),
            "faults_with_wrong_exclusion": wrong_exclusions,
            "selection": {m: tallies[m].as_dict() for m in METHODS},
            "plans_ykn_certified": {
                k: {
                    "cpu_ms": t.cpu_ms,
                    "human_min": t.human_min,
                    "plans_covered": t.plans_covered,
                    "full_suite_forced": t.full_suite_forced,
                }
                for k, t in plan_tallies.items()
            },
            "exact_search": exact_stats,
        }
    return out
