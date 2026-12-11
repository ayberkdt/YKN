"""Context bundles (ROADMAP M3, memory/03_store_and_retrieval.md).

Acceptance: when the mandatory basis does not fit the budget the bundle is
``partial``; the same input gives the same bundle.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import canonical_bytes
from ykn.memory import bundle as bundle_module
from ykn.memory import load_store
from ykn.memory.bundle import (
    BUDGET_UNIT,
    ESTIMATOR,
    MAX_BUDGET,
    BundleError,
    build_bundle,
    bundle_store,
    check_bundle,
    estimate_tokens,
    git_head,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."
DIGEST = "sha256:" + "0" * 64

EXTRA: list[dict[str, Any]] = [
    {"id": P + "obs_coverage", "kind": "observation", "rev": 1,
     "statement": "Synthetic: coverage 0.91 at n = 8 in a made-up table."},
    {"id": P + "try_interval", "kind": "attempt", "rev": 1, "goal": P + "normal_interval@1",
     "outcome": "fail", "uses": [P + "obs_coverage@1"],
     "statement": "Synthetic: the interval under-covered at n = 8."},
    {"id": P + "try_variance", "kind": "attempt", "rev": 1, "goal": P + "mean_variance@1",
     "outcome": "pass", "statement": "Synthetic: the variance formula was rederived."},
    {"id": P + "interval_ok", "kind": "question", "rev": 1, "uses": [P + "normal_interval@1"],
     "statement": "Is the interval good enough for the report?"},
    {"id": P + "t_interval", "kind": "conjecture", "rev": 1, "uses": [P + "normal_interval@1"],
     "statement": "A t interval covers better for small n."},
    {"id": P + "use_interval", "kind": "result", "rev": 1, "uses": [P + "normal_interval@1"],
     "statement": "The report quotes the interval."},
    {"id": P + "ci_report", "kind": "decision", "rev": 1, "uses": [P + "interval_ok@1"],
     "statement": "Report the interval with a caveat."},
]  # fmt: skip

BASIS = [
    P + "normal_interval@1",
    P + "mean_unbiased@1",
    P + "mean_variance@1",
    P + "iid_sample@1",
    P + "sample_mean@1",
]


def write_note(store: Path, header: dict[str, Any], body: str = "") -> None:
    path = store / f"{header['id']}@{header['rev']}.md"
    path.write_text(f"---\n{json.dumps(header, indent=1)}\n---\n{body}", encoding="utf-8")


@pytest.fixture
def store(tmp_path: Path) -> Path:
    target = tmp_path / "notes"
    shutil.copytree(EXAMPLE, target)
    for header in EXTRA:
        write_note(target, header, "Synthetic test note.\n")
    return target


def make(store: Path, target: str = P + "normal_interval", budget: int = 10_000, **kw: Any) -> Any:
    _, result = bundle_store(store, target, budget, **kw)
    assert result is not None
    assert check_bundle(result) == []
    return result


def pins(rows: list[dict[str, Any]]) -> list[str]:
    return [f"{r['id']}@{r['rev']}" for r in rows]


# --- order and content ----------------------------------------------------------------------


def test_basis_first_then_optional_context_in_priority_order(store: Path) -> None:
    result = make(store, question="interval")
    assert result["scope"] == "complete"
    assert result["omitted"] == []
    assert result["closure"] == BASIS
    roles = [(r["role"], r["id"].removeprefix(P)) for r in result["items"]]
    assert roles[:5] == [
        ("target", "normal_interval"),
        ("basis", "mean_unbiased"),
        ("basis", "mean_variance"),
        ("basis", "iid_sample"),
        ("basis", "sample_mean"),
    ]
    assert roles[5:11] == [
        ("attempt", "try_interval"),  # goal is the target
        ("attempt", "try_variance"),  # goal is a member of the closure
        ("observation", "obs_coverage"),  # pinned by a related attempt
        ("question", "interval_ok"),
        ("question", "t_interval"),  # a conjecture is an open question too
        ("dependent", "use_interval"),  # direct before indirect
    ]
    assert roles[11] == ("dependent", "ci_report")
    assert all(role == "candidate" for role, _ in roles[12:])
    assert ("candidate", "interval_small_n") in roles  # found by search only
    assert len({r["id"] for r in result["items"]}) == len(result["items"])


def test_items_carry_id_rev_standing_gaps_and_path(store: Path) -> None:
    result = make(store)
    target = result["items"][0]
    assert target["gaps"] == [
        "Normality of m is assumed for the n in use; no convergence rate is shown."
    ]
    assert (target["standing"], target["current_rev"], target["path"]) == (
        "incomplete",
        1,
        P + "normal_interval@1.md",
    )
    assert result["target"]["standing"] == "incomplete"
    assert result["target"]["reasons"][0].endswith("no convergence rate is shown.")
    assert "body" not in target
    for item in result["items"]:
        measured = {k: v for k, v in item.items() if k != "est_tokens"}
        assert item["est_tokens"] == -(-len(canonical_bytes(measured)) // 4)
    assert result["budget"]["unit"] == BUDGET_UNIT == "estimated_tokens"
    assert result["budget"]["estimator"] == ESTIMATOR == "ceil(utf8_bytes/4)"


def test_body_option_adds_bodies_and_their_size(store: Path) -> None:
    plain, with_body = make(store), make(store, body=True)
    assert with_body["items"][0]["body"].startswith("\nThe gap is recorded")
    assert with_body["items"][0]["est_tokens"] > plain["items"][0]["est_tokens"]
    assert with_body["options"] == {"body": True, "candidates": 10}


def test_pinned_revisions_are_kept_and_staleness_is_shown(store: Path) -> None:
    header = json.loads(
        (store / f"{P}iid_sample@1.md").read_text(encoding="utf-8").split("---\n")[1]
    )
    write_note(store, {**header, "rev": 2, "statement": "Revised assumption."})
    result = make(store)
    assert result["closure"] == BASIS  # @1 as pinned, not the new @2
    axiom = next(r for r in result["items"] if r["id"] == P + "iid_sample")
    assert (axiom["rev"], axiom["current_rev"], axiom["standing"]) == (1, 2, "grounded")
    assert result["target"]["standing"] == "stale"
    old = make(store, P + "iid_sample", rev=1)
    assert (old["target"]["rev"], old["target"]["current_rev"]) == (1, 2)


def test_candidates_are_bounded_and_never_repeat_present_notes(store: Path) -> None:
    none = make(store, question="interval", candidates=0)
    assert not [r for r in none["items"] if r["role"] == "candidate"]
    few = make(store, question="mean", candidates=2)
    present = make(store)
    assert len(few["items"]) <= len(present["items"]) + 2


# --- the budget and partial bundles ----------------------------------------------------------


def expected_selection(full: dict[str, Any], budget: int) -> tuple[list[str], list[str], str]:
    """Reference model: prefix rule on the basis, greedy skip on optional context."""
    order = full["items"]
    basis = [r for r in order if r["role"] in ("target", "basis")]
    optional = [r for r in order if r["role"] not in ("target", "basis")]
    taken, left, used, partial = [], [], 0, False
    for row in basis:
        if not partial and used + row["est_tokens"] <= budget:
            taken.append(row)
            used += row["est_tokens"]
        else:
            partial = True
            left.append(row)
    for row in optional:
        if not partial and used + row["est_tokens"] <= budget:
            taken.append(row)
            used += row["est_tokens"]
        else:
            left.append(row)
    return pins(taken), pins(left), "partial" if partial else "complete"


def test_every_budget_matches_the_reference_selection(store: Path) -> None:
    full = make(store, question="interval")
    total = sum(r["est_tokens"] for r in full["items"])
    required = full["budget"]["basis_required"]
    budgets = sorted({0, 1, required - 1, required, required + 1, total - 1, total, total + 1}
                     | set(range(0, total + 40, 37)))  # fmt: skip
    for budget in budgets:
        result = make(store, budget=budget, question="interval")
        taken, left, scope = expected_selection(full, budget)
        assert (pins(result["items"]), pins(result["omitted"]), result["scope"]) == (
            taken,
            left,
            scope,
        ), budget
        assert result["budget"]["used"] <= budget
        assert result["budget"]["basis_required"] == required


def test_partial_when_the_basis_does_not_fit(store: Path) -> None:
    full = make(store)
    sizes = {f"{r['id']}@{r['rev']}": r["est_tokens"] for r in full["items"]}
    budget = sizes[BASIS[0]] + sizes[BASIS[1]]
    result = make(store, budget=budget)
    assert result["scope"] == "partial"
    assert pins(result["items"]) == BASIS[:2]
    basis_left = [r for r in result["omitted"] if r["role"] == "basis"]
    assert pins(basis_left) == BASIS[2:]
    assert {r["reason"] for r in basis_left} == {"budget"}
    optional_left = [r for r in result["omitted"] if r["role"] not in ("target", "basis")]
    assert optional_left
    assert {r["reason"] for r in optional_left} == {"basis_partial"}


def test_the_basis_is_a_prefix_even_when_a_later_item_would_fit(store: Path) -> None:
    sizes = [r["est_tokens"] for r in make(store)["items"][:5]]
    later = min(sizes[3:])
    assert sizes[2] > later, "precondition: the third basis item is larger than a later one"
    result = make(store, budget=sizes[0] + sizes[1] + later)
    assert pins(result["items"]) == BASIS[:2]  # the smaller later item does not jump the queue
    assert result["scope"] == "partial"


def test_budget_zero_lists_everything_as_omitted(store: Path) -> None:
    result = make(store, budget=0)
    assert result["items"] == []
    assert result["scope"] == "partial"
    assert pins(result["omitted"])[:5] == BASIS
    assert result["omitted"][0]["role"] == "target"
    assert result["budget"]["used"] == 0
    assert result["budget"]["basis_required"] == sum(r["est_tokens"] for r in result["omitted"][:5])


def test_exact_basis_budget_is_complete_and_one_less_is_partial(store: Path) -> None:
    required = make(store)["budget"]["basis_required"]
    exact = make(store, budget=required)
    assert exact["scope"] == "complete"
    assert pins(exact["items"]) == BASIS
    assert {r["reason"] for r in exact["omitted"]} == {"budget"}
    short = make(store, budget=required - 1)
    assert short["scope"] == "partial"
    assert pins(short["items"]) == BASIS[:4]


def test_a_note_without_dependencies_is_its_own_basis(store: Path) -> None:
    result = make(store, P + "sample_mean")
    assert result["closure"] == [P + "sample_mean@1"]
    assert result["items"][0]["role"] == "target"
    roles = {r["role"] for r in result["items"][1:]}
    assert roles <= {"dependent", "question"}


# --- determinism ------------------------------------------------------------------------------


def test_same_input_same_bytes(store: Path) -> None:
    first = canonical_bytes(make(store, question="interval", body=True))
    second = canonical_bytes(make(store, question="interval", body=True))
    assert first == second


def test_file_creation_order_does_not_matter(tmp_path: Path, store: Path) -> None:
    other = tmp_path / "other" / "notes"
    other.mkdir(parents=True)
    for path in sorted(store.glob("*.md"), reverse=True):
        (other / path.name).write_bytes(path.read_bytes())
    a = make(store, question="interval")
    b = make(other, question="interval")
    assert canonical_bytes(a) == canonical_bytes(b)


def test_the_index_is_never_read(store: Path) -> None:
    from ykn.memory import build_index

    before = canonical_bytes(make(store, question="interval"))
    build_index(store)
    with_index = canonical_bytes(make(store, question="interval"))
    shutil.rmtree(store / ".ykn")
    build_index(store)
    rebuilt = canonical_bytes(make(store, question="interval"))
    assert before == with_index == rebuilt


def test_a_changed_note_changes_the_digest(store: Path) -> None:
    a = make(store)
    path = store / f"{P}sample_mean@1.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nMore body.\n", encoding="utf-8")
    b = make(store)
    assert a["source"]["store_digest"] != b["source"]["store_digest"]
    assert a["digest"] != b["digest"]
    assert a["items"] == b["items"]  # bodies are not included by default


# --- errors -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "kind"),
    [
        ({"budget": -1}, "bad_budget"),
        ({"budget": MAX_BUDGET + 1}, "bad_budget"),
        ({"budget": True}, "bad_budget"),
        ({"question": ""}, "bad_query"),
        ({"question": "x" * 2001}, "bad_query"),
        ({"question": "!!! ???"}, "bad_query"),
        ({"candidates": 26}, "bad_query"),
        ({"target": P + "nothing"}, "unknown_note"),
        ({"rev": 9}, "unknown_note"),
    ],
)
def test_bad_requests_raise_bundle_error(store: Path, kwargs: dict[str, Any], kind: str) -> None:
    loaded = load_store(store)
    args: dict[str, Any] = {"target": P + "normal_interval", "budget": 100, "store_digest": DIGEST}
    args.update(kwargs)
    with pytest.raises(BundleError) as caught:
        build_bundle(loaded, **args)
    assert caught.value.kind == kind


def test_files_changing_during_the_build_are_refused(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = iter([{"a.md": "sha256:" + "1" * 64}, {"a.md": "sha256:" + "2" * 64}])
    monkeypatch.setattr(bundle_module, "file_digests", lambda _root: next(calls))
    with pytest.raises(BundleError) as caught:
        bundle_store(store, P + "normal_interval", 100)
    assert (caught.value.kind, caught.value.incomplete) == ("store_changed", True)


def test_a_store_with_defects_gives_no_bundle(store: Path) -> None:
    (store / f"{P}sample_mean@1.md").write_text("no header\n", encoding="utf-8")
    loaded, result = bundle_store(store, P + "normal_interval", 100)
    assert result is None
    assert loaded.defects


def test_estimate_rounds_up() -> None:
    assert [estimate_tokens(n) for n in (0, 1, 4, 5, 8, 9)] == [0, 1, 1, 2, 2, 3]


# --- the hand-written check ------------------------------------------------------------------


def tampered(result: dict[str, Any], change: Any) -> list[str]:
    copy = json.loads(json.dumps(result))
    change(copy)
    return check_bundle(copy)


def test_check_bundle_catches_tampering(store: Path) -> None:
    result = make(store, budget=300, question="interval")

    def set_scope(b: dict[str, Any]) -> None:
        b["scope"] = "partial" if b["scope"] == "complete" else "complete"

    def bump(b: dict[str, Any]) -> None:
        b["items"][0]["est_tokens"] += 1

    def drop_basis(b: dict[str, Any]) -> None:
        b["items"].pop(1)

    def statement(b: dict[str, Any]) -> None:
        b["items"][0]["statement"] = "changed"

    def extra(b: dict[str, Any]) -> None:
        b["verified"] = True

    def used(b: dict[str, Any]) -> None:
        b["budget"]["used"] += 1

    for change in (set_scope, bump, drop_basis, statement, extra, used):
        assert tampered(result, change), change.__name__
    assert check_bundle([]) == ["bundle: not an object"]


# --- Git HEAD without git ---------------------------------------------------------------------


SHA = "0123456789abcdef0123456789abcdef01234567"


def test_git_head_reads_a_loose_ref(tmp_path: Path) -> None:
    git = tmp_path / "repo" / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "refs" / "heads" / "main").write_text(SHA + "\n", encoding="utf-8")
    notes = tmp_path / "repo" / "deep" / "notes"
    notes.mkdir(parents=True)
    assert git_head(notes) == SHA


def test_git_head_reads_packed_refs_detached_heads_and_gitdir_files(tmp_path: Path) -> None:
    git = tmp_path / "packed" / ".git"
    git.mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "packed-refs").write_text(f"# pack-refs\n{SHA} refs/heads/main\n", encoding="utf-8")
    assert git_head(git.parent) == SHA

    detached = tmp_path / "detached" / ".git"
    detached.mkdir(parents=True)
    (detached / "HEAD").write_text(SHA + "\n", encoding="utf-8")
    assert git_head(detached.parent) == SHA

    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {detached}\n", encoding="utf-8")
    assert git_head(worktree) == SHA


def test_git_head_is_none_without_a_usable_repository(tmp_path: Path) -> None:
    unborn = tmp_path / "unborn" / ".git"
    unborn.mkdir(parents=True)
    (unborn / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert git_head(unborn.parent) is None
    escape = tmp_path / "escape" / ".git"
    escape.mkdir(parents=True)
    (escape / "HEAD").write_text("ref: refs/../../HEAD\n", encoding="utf-8")
    assert git_head(escape.parent) is None
    garbage = tmp_path / "garbage" / ".git"
    garbage.mkdir(parents=True)
    (garbage / "HEAD").write_bytes(b"\xff\xfe")
    assert git_head(garbage.parent) is None


def test_the_commit_is_recorded_in_the_bundle(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(EXAMPLE, repo / "notes")
    git = repo / ".git"
    git.mkdir()
    (git / "HEAD").write_text(SHA + "\n", encoding="utf-8")
    result = make(repo / "notes")
    assert result["source"] == {
        "store_digest": result["source"]["store_digest"],
        "commit": SHA,
        "commit_check": "pending",
    }
