"""Cross-project scope, shared note semantics and serialized prompt budgets."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from ykn_workspace import Workspace, WorkspaceError
from ykn_workspace.api import local_counter
from ykn_workspace.research import DEGRADE_ORDER

from ykn.memory import NoteStore

Doc = dict[str, Any]


def row(key: str, kind: str = "source", rev: int = 1, **extra: Any) -> Doc:
    return dict(id=key, rev=rev, kind=kind, text=key, locator="test.md", **extra)


def commit(db: Workspace, *rows: Doc) -> None:
    ids = db.stage(rows, dry_run=False)["proposals"]
    db.commit_proposals(list(ids), actor="reviewer", idempotency_key=next(iter(ids)))


def test_linked_projects_are_explicit_and_revision_pinned(tmp_path: Path) -> None:
    a = Workspace.open(tmp_path / "db", "library", create=True)
    b = Workspace.open(a.path, "consumer")
    commit(a, row("library.law"), row("other"))
    link = dict(target="library.law@1", relation="uses", project="library")
    for n, edge in enumerate(
        [
            dict(target="library.law@1", relation="uses"),
            dict(link, project="wrong"),
            dict(link, relation="supports"),
        ]
    ):
        with pytest.raises(WorkspaceError):
            commit(b, row(f"wrong{n}", "evidence", links=[edge]))
    commit(b, row("consumer.method", "method", links=[link]))
    assert b.explain("consumer.method")["gaps"] == ["missing:library.law@1"]
    assert b.ask("consumer.method", exact=True)["coverage"] == "partial"
    with pytest.raises(WorkspaceError):
        b.explain("library.law", include_projects=["library"])
    pack = b.ask("consumer.method", exact=True, include_projects=["library"])
    assert pack["coverage"] == "complete"
    assert pack["loaded_records"] == 2
    assert [r["project"] for r in pack["items"]] == ["consumer", "library"]
    assert pack["items"][0]["links"] == [link]
    assert not a.impact("library.law")["affected"]
    assert a.impact("library.law", include_projects=["consumer"])["affected"] == [
        "consumer.method@1"
    ]
    assert not a.impact("library.law", as_of_seq=1, include_projects=["consumer"])["affected"]
    commit(a, row("library.law", rev=2))
    report = b.explain("consumer.method", include_projects=["library"])
    assert report["stale"] == ["library.law@1"]
    assert not b.explain("consumer.method", include_projects=["library"], as_of_seq=2)["stale"]
    archive = tmp_path / "copy.zip"
    b.export(archive)
    copy = Workspace.restore(archive, tmp_path / "copy", "consumer")
    assert copy.explain("consumer.method", include_projects=["library"]) == report


def test_context_reads_only_required_objects_and_current_seeds(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    commit(
        db,
        row("focus"),
        row("dep", "task", links=[{"relation": "uses", "target": "focus@1"}]),
        *[row(f"other{i}") for i in range(1000)],
    )
    assert db.explain("focus")["loaded_records"] == 1
    assert db.ask("focus", exact=True)["loaded_records"] == 1
    assert db.resume()["loaded_records"] == 2
    # An unrelated corrupted record is found by doctor, not deserialized on this read.
    with sqlite3.connect(db.path / "memory.sqlite3") as conn:
        conn.execute(
            "UPDATE proposals SET body='{}' WHERE pid="
            "(SELECT pid FROM revisions WHERE entity='other1')"
        )
    assert db.explain("focus")["closure"] == ["focus@1"]
    assert not db.doctor()["ok"]


def test_sdk_note_roundtrip_and_defects(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path / "db", create=True)
    folder = tmp_path / "notes"
    folder.mkdir()
    headers = [
        dict(id="example.law", rev=1, kind="axiom", statement="Given", basis="assumption"),
        dict(
            id="example.derived", rev=1, kind="result", statement="Result", uses=["example.law@1"]
        ),
    ]

    def save(h: Doc) -> None:
        path = folder / f"{h['id']}@{h['rev']}.md"
        path.write_text("---\n" + json.dumps(h) + "\n---\nbody", encoding="utf8")

    for h in headers:
        save(h)
    ids = db.ingest([folder], dry_run=False)["proposals"]
    db.commit_proposals(list(ids), actor="user", idempotency_key="one")
    assert db.note_store().footprint("example.derived") == NoteStore(headers).footprint(
        "example.derived"
    )
    assert not db.explain("example.derived")["stale"]
    new = dict(headers[0], rev=2, statement="Updated")
    save(new)
    ids = db.ingest([folder / "example.law@2.md"], dry_run=False)["proposals"]
    db.commit_proposals(list(ids), actor="user", idempotency_key="two")
    assert db.note_store().standing("example.derived") == NoteStore([*headers, new]).standing(
        "example.derived"
    )
    assert db.note_store(as_of_seq=1).standing("example.derived")[0] == "grounded"
    assert db.explain("example.derived")["stale"] == ["example.law@1"]
    save(dict(headers[0], id="example.invalid", uses=["example.law@1"]))
    with pytest.raises(WorkspaceError, match="axiom"):
        db.ingest([folder], dry_run=False)
    assert not db.proposals()


def test_exact_tokenizer_counts_links_metadata_and_utf8(tmp_path: Path) -> None:
    from tokenizers import Tokenizer, models, pre_tokenizers

    tok = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.enable_truncation(max_length=1)
    file = tmp_path / "tokenizer.json"
    tok.save(str(file))
    counter = local_counter(file)
    db = Workspace.open(tmp_path / "db", create=True)
    commit(
        db,
        row("root", "task", links=[{"relation": "uses", "target": "dep@1"}]),
        {**row("dep"), "text": "Ölçüm 🌍 " * 200},
    )
    whole = db.ask("root", exact=True, token_counter=counter, max_tokens=5000)
    tok.no_truncation()
    actual = len(tok.encode(whole["prompt"], add_special_tokens=False).ids)
    assert whole["token_count"] == actual
    assert "token_estimate" not in whole
    assert json.loads(whole["prompt"])["items"] == whole["items"]
    short = db.ask("root", exact=True, token_counter=counter, max_tokens=actual - 1)
    assert short["coverage"] == "partial"
    assert short["omitted"] == ["dep@1"]
    assert short["token_count"] == counter(short["prompt"]) < actual
    assert db.resume(token_counter=len, max_tokens=1000)["token_count"] <= 1000
    with pytest.raises(WorkspaceError, match="metadata"):
        db.ask("root", exact=True, token_counter=counter, max_tokens=1)


@pytest.mark.parametrize(
    ("valid", "outcome", "expected"),
    [(True, "pass", "supported"), (True, "fail", "contradicted"), (False, "pass", "unsupported")],
)
def test_scientific_receipts(tmp_path: Path, valid: bool, outcome: str, expected: str) -> None:
    db = Workspace.open(tmp_path, create=True)
    scope = {"fixture": {"set": ["synthetic"]}}
    subject = "sha256:" + "1" * 64
    meta = dict(
        kind="convergence_study",
        subject_revision=subject,
        scope=scope,
        outcome=outcome,
        executed_at="2026-12-12T00:00:00Z",
        oracle={"kind": "none"},
        applicability="applicable",
    )
    doc = dict(
        schema="ykn-study-artifact/1",
        claim_id="claim",
        claim_pin="claim@1",
        **meta,
        protocol="synthetic receipt format",
        checks=[
            dict(criterion="fixture", observed="synthetic", passed=valid and outcome == "pass")
        ],
    )
    tag = db.put(json.dumps(doc).encode())
    commit(
        db,
        row(
            "claim",
            "claim",
            meta={
                "scope": scope,
                "subject_revision": subject,
                "requirement": {"kind": "convergence_study"},
            },
        ),
        row(
            "receipt",
            "evidence",
            meta=meta,
            artifact=tag,
            links=[
                dict(relation="supports" if outcome == "pass" else "challenges", target="claim@1")
            ],
        ),
    )
    assert db.explain("claim")["decision"]["status"] == expected
    assert db.explain("claim", policy="release")["decision"]["status"] != "supported"


@pytest.mark.parametrize("fault", ["axioms", "exit_code", "source", "claim_pin", "scope", "stdout"])
def test_invalid_lean_receipt_fails_closed(tmp_path: Path, fault: str) -> None:
    import hashlib

    db = Workspace.open(tmp_path, create=True)
    source = "theorem example_fixture : True := by trivial"
    theorem = "example_fixture"
    version = "leanprover/lean4:v4.33.1"
    scope = {"theorem": {"set": [theorem]}, "toolchain": {"set": [version]}}
    subject = "sha256:" + hashlib.sha256(source.encode()).hexdigest()
    meta = dict(
        kind="formal_proof",
        subject_revision=subject,
        scope=scope,
        outcome="pass",
        executed_at="2026-12-12T00:00:00Z",
        oracle={"kind": "none"},
        applicability="applicable",
    )
    doc = dict(
        schema="ykn-lean-artifact/1",
        claim_id="c",
        claim_pin="c@1",
        **meta,
        source=source,
        axioms=[],
        exit_code=0,
        theorem=theorem,
        toolchain=version,
        stdout=f"'{theorem}' does not depend on any axioms",
    )
    doc[fault] = {
        "axioms": ["sorryAx"],
        "exit_code": 1,
        "source": source + " -- edited",
        "claim_pin": "c@2",
        "scope": {},
        "stdout": "unrelated",
    }[fault]
    artifact = db.put(json.dumps(doc).encode())
    commit(
        db,
        row(
            "c",
            "claim",
            meta={
                "scope": scope,
                "subject_revision": subject,
                "requirement": {"kind": "formal_proof"},
            },
        ),
        row(
            "e",
            "evidence",
            meta=meta,
            artifact=artifact,
            links=[dict(relation="supports", target="c@1")],
        ),
    )
    explanation = db.explain("c")
    assert explanation["decision"]["status"] == "unsupported"
    assert explanation["evidence"][0]["applicability"] == "incomplete"


def test_cross_project_dependencies_cannot_grant_implicit_support(tmp_path: Path) -> None:
    from hashlib import sha256

    db = Workspace.open(tmp_path, "lib", create=True)
    other = Workspace.open(tmp_path, "consumer")
    commit(db, row("basis"))
    scope = {"case": {"set": ["test"]}}
    subject = "sha256:" + sha256(b"synthetic-test").hexdigest()
    meta = dict(
        kind="benchmark",
        subject_revision=subject,
        scope=scope,
        outcome="pass",
        executed_at="2026-12-12T00:00:00Z",
        oracle={"kind": "none"},
        applicability="applicable",
    )
    doc = dict(
        schema="ykn-study-artifact/1",
        claim_id="c",
        claim_pin="c@1",
        **meta,
        protocol="schema test",
        checks=[dict(criterion="fixture", observed="fixture", passed=True)],
    )
    artifact = other.put(json.dumps(doc).encode())
    commit(
        other,
        row(
            "c",
            "claim",
            meta={
                "scope": scope,
                "subject_revision": subject,
                "requirement": {"kind": "benchmark"},
            },
            links=[dict(relation="uses", target="basis@1", project="lib")],
        ),
        row(
            "e",
            "evidence",
            meta=meta,
            artifact=artifact,
            links=[dict(relation="supports", target="c@1")],
        ),
    )
    assert other.explain("c")["decision"]["status"] == "unsupported"
    assert other.explain("c", include_projects=["lib"])["decision"]["status"] == "supported"
    commit(db, row("basis", rev=2))
    assert other.explain("c", include_projects=["lib"])["decision"]["status"] == "unsupported"
    assert (
        other.explain("c", include_projects=["lib"], as_of_seq=2)["decision"]["status"]
        == "supported"
    )


def contract(
    key: str,
    *,
    inputs: tuple[Doc, ...] = (),
    outputs: tuple[Doc, ...] = (),
    operation: str = "test",
    rev: int = 1,
) -> Doc:
    spec = dict(
        method_id=key,
        inputs=inputs,
        outputs=outputs,
        operation=operation,
        citations=[dict(reference_id="REF", locator="eq. 1")],
    )
    return row(key, "method", rev, meta={"contract": spec})


def test_discovery_is_scoped_and_never_creates_support(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, "lib", create=True)
    peer = Workspace.open(tmp_path, "other")
    port = dict(name="x", semantic="position", shape=[3], unit="m", frame="ECI")
    commit(db, contract("lib.producer", outputs=(port,)))
    commit(peer, contract("other.consumer", inputs=(dict(port, frame=None),)))
    assert not db.discover()["items"]
    opts = dict(include_projects=["other"])
    result = db.discover("lib.producer", **opts)
    assert result["items"] == [
        dict(
            from_project="lib",
            to_project="other",
            to="other.consumer@1",
            relation="output_to_input",
            status="review_required",
            basis_truncated=False,
            basis=[dict(semantic="position", output="x", input="x", unknown=["frame"])],
            **{"from": "lib.producer@1"},
        )
    ]
    assert not db.proposals()
    ids = list(db.discover(stage=True, **opts)["proposals"])
    assert ids == list(db.discover(stage=True, **opts)["proposals"])
    assert len(ids) == 1
    commit(peer, contract("other.consumer", inputs=(port,), rev=2))
    with pytest.raises(WorkspaceError, match="stale"):
        db.commit_proposals(ids, actor="test", idempotency_key="old")
    assert db.discover(as_of_seq=result["snapshot"], **opts) == result
    with pytest.raises(WorkspaceError, match="read-only"):
        db.discover(stage=True, as_of_seq=result["snapshot"])
    current = list(db.discover(stage=True, **opts)["proposals"])
    db.commit_proposals(current, actor="test", idempotency_key="new")
    assert not db.impact("lib.producer")["affected"]
    assert not peer.impact("other.consumer", include_projects=["lib"])["affected"]


def test_discovery_uses_dimensions_and_canonical_pairs(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    port = dict(name="v", semantic="velocity", unit="m/s", frame="ECI", shape=[3])
    commit(
        db,
        contract("a", outputs=(port,)),
        contract("b", outputs=(port,)),
        contract("c", outputs=(port,), operation="different"),
        contract(
            "d",
            inputs=(
                dict(port, unit="km/s"),
                dict(port, frame="ECEF"),
                dict(port, shape=[2]),
                dict(port, semantic="other"),
            ),
        ),
    )
    assert not db.discover("d")["items"]
    items = db.discover("a")["items"]
    assert [i["relation"] for i in items] == [
        "alternative_method",
        "shared_basis",
        "shared_quantity",
        "shared_basis",
    ]
    assert db.discover("b")["items"][:2] == items[:2]
    short = db.discover(limit=1)
    assert short["truncated"]
    assert short["items"] == items[:1]


def test_research_conditions_keep_scope_and_budget(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    src = db.put(b'def model(x):\n    """See [EQ-SAMPLE-01]."""\n    raise AssertionError\n')

    def method(key: str, cap: int, rev: int = 1) -> Doc:
        item = contract(key, rev=rev)
        item["artifact"] = src
        item["meta"]["contract"].update(
            implementations=[dict(symbol="lib.model", backend="python")],
            conditions=[
                dict(id="A.distribution", description="Gaussian", kind="analytic"),
                dict(id="C.dimension", description="in bounds", kind="executable"),
            ],
            x_controls={
                "A.distribution": dict(field="distribution", one_of=["gaussian"]),
                "C.dimension": dict(field="dimension", by="degree", integer_ranges={"3": [1, cap]}),
            },
        )
        return item

    commit(db, method("a", 4), method("b", 3))
    pack = db.research(["b", "a", "b"], facts={"degree": 3, "dimension": 4}, token_counter=len)
    assert pack["token_count"] == len(pack["prompt"])
    assert pack["prompt"].count("A.distribution") == 1
    assert "unreviewed" not in pack["prompt"]
    assert "EQ-SAMPLE" not in pack["prompt"]
    checks = pack["items"][0]["conditions"]
    assert checks["all"][0]["fact_check"] == "unknown"
    assert checks["a@1"][0]["fact_check"] == "matches"
    assert checks["b@1"][0]["fact_check"] == "conflict"
    cut = db.research(
        ["a", "b"],
        facts={"degree": 3, "dimension": 4},
        token_counter=len,
        max_tokens=pack["token_count"] - 1,
    )
    assert cut["coverage"] == "partial"
    assert cut["omitted"] == [] and cut["degraded"]
    assert cut["items"][0]["conditions"]["a@1"][0]["fact_check"] == "matches"
    tiny = db.research(
        ["a", "b"], facts={"degree": 3, "dimension": 4}, token_counter=len, max_tokens=200
    )
    assert tiny["coverage"] == "partial"
    assert not tiny["items"] and tiny["omitted"] == ["methods"]
    commit(db, method("a", 9, rev=2))
    detail = db.research(["a"], facets=["equations"], as_of_seq=pack["snapshot"])
    assert "a@1" in detail["prompt"]
    assert "unresolved EQ-SAMPLE-01" in detail["gaps"]
    assert (
        db.research(["a"], facts={"degree": 3, "dimension": True})["items"][0]["conditions"]["all"][
            1
        ]["fact_check"]
        == "conflict"
    )
    with pytest.raises(WorkspaceError):
        db.research(["a"], facets=["typo"])
    with pytest.raises(WorkspaceError):
        db.research(["missing"])


def _heavy_methods(db: Workspace) -> None:
    doc = "x" * 4000
    src = db.put(f'def model(x):\n    """{doc}"""\n    raise AssertionError\n'.encode())
    rows = []
    for key in ("a", "b"):
        item = contract(key)
        item["artifact"] = src
        item["meta"]["contract"].update(
            implementations=[dict(symbol="lib.model", backend="python")],
            summary="s" * 300,
            limitations=["l" * 300],
            conditions=[dict(id="C.dimension", description="in bounds", kind="executable")],
        )
        rows.append(item)
    commit(db, *rows)


FACETS_HEAVY = ["conditions", "documentation", "capabilities"]


def test_research_degrades_optional_fields_before_dropping_comparison(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    _heavy_methods(db)
    full = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=1_000_000)
    assert "degraded" not in full
    assert full["omitted"] == []
    assert "x" * 4000 in full["prompt"]
    budget = full["token_count"] - 1000
    cut = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=budget)
    assert cut["omitted"] == []
    assert cut["coverage"] == "partial"
    assert cut["token_count"] <= budget
    assert cut["degraded"][0] == "docstring"
    assert "x" * 4000 not in cut["prompt"]
    assert any(g.startswith("degraded: docstring") for g in cut["gaps"])
    bundle = cut["items"][0]
    assert bundle["degraded"] == cut["degraded"]
    assert [m["key"] for m in bundle["methods"]] == ["a@1", "b@1"]
    assert all(m["operation"] == "test" and "api" in m for m in bundle["methods"])
    assert bundle["conditions"]["all"][0]["id"] == "C.dimension"
    assert bundle["rule"]


def test_research_degrades_in_fixed_order_and_keeps_conditions(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    _heavy_methods(db)
    full = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=1_000_000)
    minimal = None
    for budget in range(full["token_count"], 0, -20):
        try:
            pack = db.research(
                ["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=budget
            )
        except WorkspaceError:
            break
        if pack["omitted"]:
            break
        minimal = pack
    assert minimal is not None
    assert "summary_capabilities" in minimal["degraded"]
    order = [name for name, _, _ in DEGRADE_ORDER]
    ranks = [order.index(d) for d in minimal["degraded"]]
    assert ranks == sorted(ranks)
    assert minimal["items"][0]["conditions"]["all"][0]["id"] == "C.dimension"
    assert "s" * 300 not in minimal["prompt"]
    # limitations go after every non-scientific field, and their loss is named item by item
    assert order.index("limitations") > order.index("ports")
    if "limitations" in minimal["degraded"]:
        assert minimal["loss"]["limitations"] == ["a@1: " + "l" * 300, "b@1: " + "l" * 300]
        assert any("limitations" in e["facets"] for e in minimal["expand"])


def test_research_names_lost_science_and_how_to_get_it_back(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    _heavy_methods(db)
    full = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=1_000_000)
    assert "loss" not in full
    assert "expand" not in full
    # the largest budget at which the limitations no longer fit but the comparison does
    cut = None
    for budget in range(full["token_count"], 0, -25):
        pack = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=budget)
        if "limitations" in pack.get("degraded", []):
            cut = pack
            break
    assert cut is not None
    assert cut["omitted"] == []
    assert cut["loss"] == {"limitations": ["a@1: " + "l" * 300, "b@1: " + "l" * 300]}
    assert "scientific content lost: 1 limitations" not in cut["gaps"]
    assert "scientific content lost: 2 limitations" in cut["gaps"]
    assert cut["items"][0]["conditions"]["all"][0]["id"] == "C.dimension"
    requests = {tuple(e["keys"]): e for e in cut["expand"]}
    assert set(requests) == {("a",), ("b",)}
    assert all(e["as_of_seq"] == cut["snapshot"] for e in cut["expand"])
    assert "limitations" in requests[("a",)]["facets"]
    # following a request brings the limitation back, one method at a time, at the same snapshot
    again = db.research(
        **{**{"max_tokens": budget, "token_counter": len}, **_call(requests[("a",)])}
    )
    assert "l" * 300 in again["prompt"]
    assert "loss" not in again


def _call(request: Doc) -> Doc:
    return {"keys": request["keys"], "facets": request["facets"], "as_of_seq": request["as_of_seq"]}


def test_research_keeps_equation_ids_after_their_text_is_cut(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    src = db.put(b'def model(x):\n    """Uses EQ-HEAT-01."""\n    raise AssertionError\n')
    item = contract("a")
    item["artifact"] = src
    item["meta"]["contract"].update(
        implementations=[dict(symbol="lib.model", backend="python")],
        conditions=[dict(id="C.dimension", description="in bounds", kind="executable")],
    )
    commit(db, item)
    registry = {"EQ-HEAT-01": {"text": "u_t = k u_xx " + "z" * 2000}}
    full = db.research(
        ["a"],
        facets=["equations", "conditions"],
        registry=registry,
        token_counter=len,
        max_tokens=1_000_000,
    )
    assert "z" * 2000 in full["prompt"]
    cut = db.research(
        ["a"],
        facets=["equations", "conditions"],
        registry=registry,
        token_counter=len,
        max_tokens=len(full["prompt"]) - 1500,
    )
    assert "equation_text" in cut["degraded"]
    assert "z" * 2000 not in cut["prompt"]
    assert "EQ-HEAT-01" in cut["prompt"]
    assert "loss" not in cut
    assert cut["expand"][0]["facets"] == ["equations"]


def test_research_omits_comparison_when_minimal_bundle_exceeds_budget(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    _heavy_methods(db)
    pack = db.research(["a", "b"], facets=FACETS_HEAVY, token_counter=len, max_tokens=400)
    assert pack["items"] == []
    assert pack["omitted"] == ["methods"]
    assert pack["coverage"] == "partial"
    assert "degraded" not in pack


def test_research_notes_include_attempts_for_exact_goal(tmp_path: Path) -> None:
    db = Workspace.open(tmp_path, create=True)
    method = contract("m")
    method["meta"]["contract"]["x_notes"] = ["demo.q@1"]
    question = dict(id="demo.q", kind="question", rev=1, statement="why")
    trial = dict(
        id="demo.test", kind="attempt", rev=1, statement="failed", goal="demo.q@1", outcome="fail"
    )
    commit(
        db,
        method,
        dict(id="note:demo.q", kind="question", text="why", rev=1, locator="notes", meta=question),
        dict(
            id="note:demo.test",
            kind="attempt",
            text="failed",
            rev=1,
            locator="notes",
            meta=trial,
            links=[dict(relation="goal", target="note:demo.q@1")],
        ),
    )
    report = db.research(["m"], facets=["notes"])
    assert report["items"][0]["notes"]["demo.test@1"]["outcome"] == "fail"
    assert "demo.test@1" not in db.research(["m"], facets=["ports"])["prompt"]
