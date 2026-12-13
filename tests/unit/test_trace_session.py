"""ScientificSession and ValueHandle against hand-written expected graphs (P4.1).

Each case of the P4 acceptance list in provenance/05_tracing.md records a
small computation and compares the recorded graph with a graph written out
by hand: unused call, a method used only in a branch condition, a shared
dependency, a multi-output gate, in-place update and aliasing, generator
state, an opaque callback, repeated and re-entrant calls, an exception,
thread and task isolation, a handle of another session, serialization and
replay, a truncated trace and redaction (cycle rejection is in
``test_trace_events.py``). Every recorded run and report is also checked
against its JSON schema, the hand-written validator and the graph rules.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from ykn._core.errors import IncompleteTrace, SchemaError
from ykn.catalog.build import Catalog
from ykn.tracing import (
    ScientificSession,
    TraceStateError,
    ValueHandle,
    current_session,
    load_run,
)
from ykn.tracing.events import graph_problems, report_schema_problems, run_schema_problems
from ykn.tracing.runs import run_bytes

ROOT = Path(__file__).resolve().parents[2]
jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _validator(name: str) -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


RUN_SCHEMA = _validator("trace_run.schema.json")
REPORT_SCHEMA = _validator("lineage_report.schema.json")
RUN_A = "RUN-00000000000000aa"
RUN_B = "RUN-00000000000000bb"


def method(method_id: str, *, pure: bool = True, refs: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "method_id": method_id,
        "spec": {
            "capabilities": {"pure": pure},
            "citations": [{"reference_id": r, "locator": None} for r in refs],
            "implementations": [],
        },
    }


def catalog(*entries: dict[str, Any]) -> Catalog:
    return Catalog({"digest": "sha256:" + "a" * 64, "methods": list(entries)}, "<memory>")


#: Every method of these tests is declared pure unless a test says otherwise.
PURE = catalog(
    *(
        method(f"t.m.{name}", refs=(f"REF-{name.upper()}",))
        for name in ("f", "g", "h", "check", "a", "b", "log", "split", "fact", "draw", "cb")
    )
)


def session(cat: Catalog | None = PURE, run_id: str = RUN_A, **kw: Any) -> ScientificSession:
    return ScientificSession(cat, run_id=run_id, clock=lambda: None, **kw)


def checked(doc: dict[str, Any]) -> dict[str, Any]:
    """``doc`` after the schema (both validators) and the graph rules accept it."""
    assert list(RUN_SCHEMA.iter_errors(doc)) == []
    assert run_schema_problems(doc) == []
    assert graph_problems(doc) == []
    return doc


def report(s: ScientificSession, output: str | None = None, scope: str = "output_lineage") -> Any:
    found = s.report(output, scope=scope)
    assert list(REPORT_SCHEMA.iter_errors(found)) == []
    assert report_schema_problems(found) == []
    return found


def shape(doc: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The recorded graph in a compact form that expected graphs are written in."""
    out: list[tuple[Any, ...]] = []
    for e in checked(doc)["events"]:
        if e["kind"] == "input":
            out.append(("in", e["value"]["value_id"], tuple(e["control"]), e["parent"]))
        elif e["kind"] == "operation":
            outputs = tuple((o["value_id"], tuple(o["depends_on"])) for o in e["outputs"])
            out.append(
                (
                    "op",
                    e["event_id"],
                    e["method_id"],
                    e["status"],
                    tuple(e["inputs"]),
                    tuple(e["control"]),
                    tuple(e["implicit_reads"]),
                    outputs,
                    e["parent"],
                )
            )
        elif e["kind"] == "boundary":
            out.append(("bd", e["boundary"], tuple(e["values"]), e["operation"], e["parent"]))
        else:
            out.append(("out", e["name"], e["value_id"]))
    return out


def ident(x: Any) -> Any:
    return x


def add(x: Any, y: Any) -> Any:
    return x + y


# --- opt-in, off by default ----------------------------------------------------------------


def test_tracing_is_off_until_a_session_is_entered() -> None:
    assert current_session() is None
    s = session()
    assert current_session() is None
    with pytest.raises(TraceStateError):
        s.input(1)
    tracer, profiler = sys.gettrace(), sys.getprofile()
    with s:
        assert current_session() is s
        # No interpreter hook is installed: only explicit calls are recorded.
        assert sys.gettrace() is tracer
        assert sys.getprofile() is profiler
        s.input(1)
    assert current_session() is None
    with pytest.raises(TraceStateError):
        s.input(2)
    with pytest.raises(TraceStateError), s:
        pass


def test_handle_is_immutable_and_has_no_truth_value() -> None:
    with session() as s:
        h = s.input([1, 2], semantic="buffer")
        with pytest.raises(AttributeError):
            h.value_id = "TV-000009"  # type: ignore[misc]
        with pytest.raises(TypeError, match="no truth value"):
            bool(h)
        with pytest.raises(TypeError):
            json.dumps(h)
        import pickle

        with pytest.raises(TypeError):
            pickle.dumps(h)
        assert "[1, 2]" not in repr(h)
        assert len({h, h}) == 1


def test_doc_example_initial_energy_excludes_the_propagator() -> None:
    cat = catalog(
        method("example.orbit.propagate", refs=("REF-PROP",)),
        method("example.orbit.specific_energy", refs=("REF-ENERGY",)),
    )
    with session(cat) as s:
        x0 = s.input([7000, 0, 0], semantic="orbit.state.eci")
        model = s.input({"mu": 398600}, semantic="gravity.model")
        x_final = s.apply("example.orbit.propagate", lambda x, m: x, inputs=(x0, model))
        energy = s.apply("example.orbit.specific_energy", lambda x: -x[0], inputs=(x0,))
        s.output("final_state", x_final)
        s.output("initial_energy", energy)
    found = report(s, "initial_energy")
    assert found["trace_complete"] is True
    assert found["methods"] == ["example.orbit.specific_energy"]
    assert found["known_sources"] == ["REF-ENERGY"]
    assert [i["value_id"] for i in found["inputs"]] == ["TV-000001"]
    assert report(s, "final_state")["methods"] == ["example.orbit.propagate"]


# --- the acceptance cases -------------------------------------------------------------------


def test_unused_call() -> None:
    with session() as s:
        a = s.input(1)
        b = s.input(2)
        y = s.apply("t.m.f", ident, inputs=(a,))
        s.apply("t.m.g", ident, inputs=(b,))  # never used
        s.output("y", y)
    assert shape(s.document()) == [
        ("in", "TV-000001", (), None),
        ("in", "TV-000002", (), None),
        (
            "op",
            "TE-000002",
            "t.m.f",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000003", ("TV-000001",)),),
            None,
        ),
        (
            "op",
            "TE-000003",
            "t.m.g",
            "ok",
            ("TV-000002",),
            (),
            (),
            (("TV-000004", ("TV-000002",)),),
            None,
        ),
        ("out", "y", "TV-000003"),
    ]
    assert report(s, "y")["methods"] == ["t.m.f"]
    assert report(s, scope="executed")["methods"] == ["t.m.f", "t.m.g"]


def test_method_used_only_in_a_branch_condition() -> None:
    with session() as s:
        x = s.input(5)
        flag = s.apply("t.m.check", lambda v: v > 0, inputs=(x,))
        with s.branch(flag) as taken:
            y = (
                s.apply("t.m.a", ident, inputs=(x,))
                if taken
                else s.apply("t.m.b", ident, inputs=(x,))
            )
        s.output("y", y)
    assert shape(s.document()) == [
        ("in", "TV-000001", (), None),
        (
            "op",
            "TE-000001",
            "t.m.check",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000002", ("TV-000001",)),),
            None,
        ),
        (
            "op",
            "TE-000002",
            "t.m.a",
            "ok",
            ("TV-000001",),
            ("TV-000002",),
            (),
            (("TV-000003", ("TV-000001",)),),
            None,
        ),
        ("bd", "unrecorded_read", ("TV-000002",), None, None),
        ("out", "y", "TV-000003"),
    ]
    found = report(s, "y")
    # The condition's method is in the lineage through the control edge only.
    assert found["methods"] == ["t.m.a", "t.m.check"]
    assert found["trace_complete"] is True  # the branch value is in the lineage


def test_shared_dependency() -> None:
    with session() as s:
        a = s.input(1)
        b = s.apply("t.m.f", ident, inputs=(a,))
        c = s.apply("t.m.g", ident, inputs=(a,))
        d = s.apply("t.m.h", add, inputs=(b, c))
        s.output("b", b)
        s.output("d", d)
    assert shape(s.document())[3] == (
        "op",
        "TE-000003",
        "t.m.h",
        "ok",
        ("TV-000002", "TV-000003"),
        (),
        (),
        (("TV-000004", ("TV-000002", "TV-000003")),),
        None,
    )
    assert report(s, "d")["methods"] == ["t.m.f", "t.m.g", "t.m.h"]
    assert report(s, "d")["values"] == ["TV-000001", "TV-000002", "TV-000003", "TV-000004"]
    assert report(s, "b")["methods"] == ["t.m.f"]


def test_multi_output_gate_with_and_without_a_mapping() -> None:
    with session() as s:
        x = s.input(4)
        y = s.input(9)
        lo, hi = s.apply(
            "t.m.split",
            lambda p, q: (p, q),
            inputs=(x, y),
            outputs=("lo", "hi"),
            depends={"lo": [0]},
            semantic={"lo": "number.low"},
        )
        u, _v = s.apply("t.m.split", lambda p, q: (p, q), inputs=(x, y), outputs=("u", "v"))
        w = s.apply("t.m.f", ident, inputs=(y,))
        lo2 = s.apply("t.m.g", add, inputs=(lo, w))
        s.output("lo", lo)
        s.output("hi", hi)
        s.output("u", u)
        s.output("lo2", lo2)
    ops = [e for e in shape(s.document()) if e[0] == "op"]
    assert ops[0][7] == (("TV-000003", ("TV-000001",)), ("TV-000004", ("TV-000001", "TV-000002")))
    assert ops[1][7] == (
        ("TV-000005", ("TV-000001", "TV-000002")),
        ("TV-000006", ("TV-000001", "TV-000002")),
    )
    assert report(s, "lo")["values"] == ["TV-000001", "TV-000003"]
    assert report(s, "hi")["values"] == ["TV-000001", "TV-000002", "TV-000004"]
    assert report(s, "u")["values"] == ["TV-000001", "TV-000002", "TV-000005"]
    assert report(s, "lo2")["methods"] == ["t.m.f", "t.m.g", "t.m.split"]
    assert s.document()["events"][2]["outputs"][0]["semantic"] == "number.low"


class Box:
    """A mutable object without a fingerprint."""

    def __init__(self) -> None:
        self.items: list[int] = []


def test_in_place_update_and_alias() -> None:
    def push(buf: list[int]) -> int:
        buf.append(3)
        return len(buf)

    with session() as s:
        buf = s.input([1, 2], semantic="buffer")
        n = s.apply("t.m.f", push, inputs=(buf,))
        same = s.apply("t.m.g", ident, inputs=(buf,))  # watched by its fingerprint: no alias
        box = s.input(Box())
        boxed = s.apply("t.m.g", ident, inputs=(box,))  # unwatched shared object: alias
        frozen = s.input((1, 2))
        s.apply("t.m.h", ident, inputs=(frozen,))  # a shared immutable is not an alias
        later = s.apply("t.m.f", push, inputs=(buf,))  # updates buf after n was computed
        for name, h in (("n", n), ("same", same), ("boxed", boxed), ("later", later)):
            s.output(name, h)
    assert [e for e in shape(s.document()) if e[0] != "out"] == [
        ("in", "TV-000001", (), None),
        (
            "op",
            "TE-000001",
            "t.m.f",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000002", ("TV-000001",)),),
            None,
        ),
        ("bd", "in_place_update", ("TV-000001",), "TE-000001", None),
        (
            "op",
            "TE-000003",
            "t.m.g",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000003", ("TV-000001",)),),
            None,
        ),
        ("in", "TV-000004", (), None),
        (
            "op",
            "TE-000005",
            "t.m.g",
            "ok",
            ("TV-000004",),
            (),
            (),
            (("TV-000005", ("TV-000004",)),),
            None,
        ),
        ("bd", "alias", ("TV-000004", "TV-000005"), "TE-000005", None),
        ("in", "TV-000006", (), None),
        (
            "op",
            "TE-000008",
            "t.m.h",
            "ok",
            ("TV-000006",),
            (),
            (),
            (("TV-000007", ("TV-000006",)),),
            None,
        ),
        (
            "op",
            "TE-000009",
            "t.m.f",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000008", ("TV-000001",)),),
            None,
        ),
        ("bd", "in_place_update", ("TV-000001",), "TE-000009", None),
        # "same" is the very list TE-000009 updated: seen when it is declared an output.
        ("bd", "in_place_update", ("TV-000003",), None, None),
    ]
    assert report(s, "n")["reasons"] == ["in_place_update"]  # its own operation updated buf
    assert report(s, "same")["reasons"] == ["in_place_update"]
    assert report(s, "boxed")["reasons"] == ["alias"]
    assert report(s, "later")["reasons"] == ["in_place_update"]


def _bump(box: Box) -> int:
    box.items.append(100)  # an in-place update no fingerprint can see
    return 0


def test_unfingerprinted_input_updated_by_another_operation_is_incomplete() -> None:
    """Audit L1: a declared-pure method updates an input that has no fingerprint."""
    with session() as s:
        box = s.input(Box())
        s.apply("t.m.a", _bump, inputs=(box,))
        y = s.apply("t.m.b", lambda b: len(b.items), inputs=(box,))
        s.output("y", y)
    assert [e for e in shape(s.document()) if e[0] == "bd"] == [
        ("bd", "unfingerprinted_input", ("TV-000001",), "TE-000001", None),
        ("bd", "unfingerprinted_input", ("TV-000001",), "TE-000003", None),
    ]
    found = report(s, "y")
    assert found["trace_complete"] is False
    assert found["reasons"] == ["unfingerprinted_input"]
    assert found["methods"] == ["t.m.b"]
    assert found["possible_methods"] == ["t.m.a"]  # the update is not dropped silently
    assert found["possible_sources"] == ["REF-A"]


def test_containment_alias_is_a_boundary() -> None:
    """Audit L2: the object is shared through a container, not as the output itself."""
    with session() as s:
        box = s.input(Box())
        wrapped = s.apply("t.m.a", lambda b: [b], inputs=(box,))
        s.apply("t.m.f", _bump, inputs=(box,))  # also updates wrapped[0]
        y = s.apply("t.m.b", lambda items: len(items[0].items), inputs=(wrapped,))
        s.output("y", y)
    assert [e for e in shape(s.document()) if e[0] == "bd"] == [
        ("bd", "alias", ("TV-000001", "TV-000002"), "TE-000001", None),
        ("bd", "unfingerprinted_input", ("TV-000001",), "TE-000003", None),
        ("bd", "unfingerprinted_input", ("TV-000002",), "TE-000005", None),
    ]
    found = report(s, "y")
    assert found["trace_complete"] is False
    assert found["reasons"] == ["alias", "unfingerprinted_input"]
    assert found["possible_methods"] == ["t.m.f"]


def test_watched_value_inside_an_unwatched_output_is_an_alias() -> None:
    def hold(items: list[int]) -> Box:
        holder = Box()
        holder.items = items  # the output holds the input list itself
        return holder

    with session() as s:
        buf = s.input([1, 2])
        held = s.apply("t.m.a", hold, inputs=(buf,))
        s.output("held", held)
    assert [e for e in shape(s.document()) if e[0] == "bd"] == [
        ("bd", "alias", ("TV-000001", "TV-000002"), "TE-000001", None),
    ]
    assert report(s, "held")["reasons"] == ["alias"]


def test_fingerprinted_values_and_containers_keep_a_complete_trace() -> None:
    with session() as s:
        nums = s.input([1.0, 2.0, 3.0])
        table = s.input({"a": [1, 2], "b": ("x", 2.5)})
        pair = s.apply("t.m.f", lambda v, t: {"v": v, "t": t}, inputs=(nums, table))
        total = s.apply("t.m.g", lambda p: sum(p["v"]) + len(p["t"]), inputs=(pair,))
        s.output("total", total)
    assert [e for e in shape(s.document()) if e[0] == "bd"] == []
    found = report(s, "total")
    assert found["trace_complete"] is True
    assert found["assumptions"] == [
        {"kind": "declared_pure", "method_id": "t.m.f"},
        {"kind": "declared_pure", "method_id": "t.m.g"},
    ]


_HIDDEN: dict[str, int] = {"k": 0}


def test_purity_declarations_are_listed_as_assumptions() -> None:
    """Audit L4: global state behind a purity declaration cannot be seen; it is assumed."""

    def set_hidden(x: int) -> int:
        _HIDDEN["k"] = x
        return x

    with session() as s:
        a = s.input(5)
        b = s.input(1)
        s.apply("t.m.a", set_hidden, inputs=(a,))
        y = s.apply("t.m.b", lambda v: _HIDDEN["k"] + v, inputs=(b,))
        s.output("y", y)
    found = report(s, "y")
    # Complete only under the stated assumption: t.m.b is pure as its declaration says.
    assert found["trace_complete"] is True
    assert found["assumptions"] == [{"kind": "declared_pure", "method_id": "t.m.b"}]
    assert report(s, scope="executed")["assumptions"] == []
    with session(catalog(method("t.m.a"), method("t.m.b", pure=False)), run_id=RUN_B) as s2:
        a = s2.input(5)
        s2.apply("t.m.a", set_hidden, inputs=(a,))
        s2.output("y", s2.apply("t.m.b", lambda v: _HIDDEN["k"] + v, inputs=(a,)))
    found = report(s2, "y")
    assert found["reasons"] == ["purity_undeclared"]
    assert found["assumptions"] == []  # nothing is assumed of an undeclared method


def test_update_between_operations_is_seen_at_the_next_use() -> None:
    with session() as s:
        buf = s.input([1])
        buf.value.append(2)  # unrecorded Python changes the value
        y = s.apply("t.m.f", len, inputs=(buf,))
        s.output("y", y)
    assert [e for e in shape(s.document()) if e[0] == "bd"] == [
        ("bd", "unrecorded_read", ("TV-000001",), None, None),
        ("bd", "in_place_update", ("TV-000001",), None, None),
    ]
    assert report(s, "y")["reasons"] == ["in_place_update"]


def test_generator_state_hidden_versus_threaded() -> None:
    with session() as s:
        rng = s.input(random.Random(7), semantic="rng")
        x = s.apply("t.m.draw", lambda r: r.random(), inputs=(rng,))  # advances rng in place
        state = s.input(random.Random(7).getstate(), semantic="rng.state")

        def draw(st: Any) -> tuple[float, Any]:
            r = random.Random()
            r.setstate(st)
            return r.random(), r.getstate()

        y, _state = s.apply("t.m.draw", draw, inputs=(state,), outputs=("y", "state"))
        s.output("x", x)
        s.output("y", y)
    assert ("bd", "in_place_update", ("TV-000001",), "TE-000001", None) in shape(s.document())
    assert report(s, "x")["reasons"] == ["in_place_update"]
    assert report(s, "y")["trace_complete"] is True
    assert y.value == x.value  # same seed, same draw: equal values, no edge between them
    assert "TV-000002" not in report(s, "y")["values"]


def test_opaque_callback_and_declared_opaque_operation() -> None:
    def apply_cb(v: int, cb: Any) -> int:
        return int(cb(v))

    with session() as s:
        x = s.input(3)
        y = s.apply("t.m.cb", apply_cb, inputs=(x,), params={"cb": lambda v: v * 2})
        z = s.apply(
            "t.m.f", ident, inputs=(x,), opaque=True, unknown_dependencies=["native kernel"]
        )
        fn = s.input(abs)
        w = s.apply("t.m.g", lambda f, v: f(v), inputs=(fn, x))
        s.output("y", y)
        s.output("z", z)
        s.output("w", w)
    doc = s.document()
    assert [e for e in shape(doc) if e[0] == "bd"] == [
        ("bd", "opaque_call", (), "TE-000001", None),
        ("bd", "opaque_call", ("TV-000004",), "TE-000005", None),
    ]
    assert doc["events"][1]["params"]["digest"] is None  # a callable has no fingerprint
    assert report(s, "y")["reasons"] == ["opaque_call"]
    assert report(s, "z")["unknown_dependencies"] == ["t.m.f: native kernel"]
    assert report(s, "w")["reasons"] == ["opaque_call"]


def test_repeated_and_reentrant_calls() -> None:
    with session() as s:

        def fact(k: int) -> int:
            if k <= 1:
                return 1
            inner = s.apply("t.m.fact", fact, inputs=(s.input(k - 1),))
            return k * int(inner.value)

        n = s.input(3)
        r = s.apply("t.m.fact", fact, inputs=(n,))
        again = s.apply("t.m.fact", fact, inputs=(s.input(1),))
        s.output("r", r)
        s.output("again", again)
    assert shape(s.document()) == [
        ("in", "TV-000001", (), None),
        ("in", "TV-000002", (), "TE-000005"),
        ("in", "TV-000003", (), "TE-000004"),
        (
            "op",
            "TE-000003",
            "t.m.fact",
            "ok",
            ("TV-000003",),
            (),
            (),
            (("TV-000004", ("TV-000003",)),),
            "TE-000004",
        ),
        (
            "op",
            "TE-000004",
            "t.m.fact",
            "ok",
            ("TV-000002",),
            (),
            ("TV-000004",),
            (("TV-000005", ("TV-000002",)),),
            "TE-000005",
        ),
        (
            "op",
            "TE-000005",
            "t.m.fact",
            "ok",
            ("TV-000001",),
            (),
            ("TV-000005",),
            (("TV-000006", ("TV-000001",)),),
            None,
        ),
        ("in", "TV-000007", (), None),
        (
            "op",
            "TE-000007",
            "t.m.fact",
            "ok",
            ("TV-000007",),
            (),
            (),
            (("TV-000008", ("TV-000007",)),),
            None,
        ),
        ("out", "r", "TV-000006"),
        ("out", "again", "TV-000008"),
    ]
    assert r.value == 6
    assert report(s, "r")["operations"] == ["TE-000003", "TE-000004", "TE-000005"]
    assert report(s, "again")["operations"] == ["TE-000007"]


def test_exception_in_an_operation_and_in_the_run() -> None:
    def boom(v: int) -> int:
        raise ValueError("bad input")

    s = session()

    def run() -> None:
        with s:
            x = s.input(1)
            s.output("y", s.apply("t.m.f", ident, inputs=(x,)))
            s.apply("t.m.g", boom, inputs=(x,))

    with pytest.raises(ValueError, match="bad input"):
        run()
    doc = s.document()
    assert doc["status"] == "error"
    assert shape(doc)[3] == ("op", "TE-000003", "t.m.g", "error", ("TV-000001",), (), (), (), None)
    assert doc["events"][3]["error"] == {"type": "ValueError"}
    assert "bad input" not in run_bytes(doc).decode()  # messages may hold data; not stored
    found = report(s, "y")
    assert found["trace_complete"] is False
    assert found["reasons"] == ["run_error"]


def test_interrupt_is_recorded_with_its_own_label() -> None:
    def stop(v: int) -> int:
        raise KeyboardInterrupt

    s = session()

    def run() -> None:
        with s:
            x = s.input(1)
            s.output("x", x)
            s.apply("t.m.f", stop, inputs=(x,))

    with pytest.raises(KeyboardInterrupt):
        run()
    doc = checked(s.document())
    assert doc["status"] == "interrupted"
    assert doc["events"][2]["status"] == "interrupted"
    assert report(s, "x")["reasons"] == ["run_interrupted"]


def test_thread_isolation() -> None:
    barrier = threading.Barrier(2)
    docs: dict[str, dict[str, Any]] = {}
    seen: dict[str, Any] = {}

    def work(run_id: str, value: int) -> None:
        with session(run_id=run_id) as s:
            barrier.wait()
            x = s.input(value)
            barrier.wait()
            y = s.apply("t.m.f", ident, inputs=(x,))
            seen[run_id] = current_session() is s
            s.output("y", y)
        docs[run_id] = s.document()

    threads = [threading.Thread(target=work, args=(r, v)) for r, v in ((RUN_A, 1), (RUN_B, 2))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    expected = [
        ("in", "TV-000001", (), None),
        (
            "op",
            "TE-000001",
            "t.m.f",
            "ok",
            ("TV-000001",),
            (),
            (),
            (("TV-000002", ("TV-000001",)),),
            None,
        ),
        ("out", "y", "TV-000002"),
    ]
    assert shape(docs[RUN_A]) == expected
    assert shape(docs[RUN_B]) == expected
    assert seen == {RUN_A: True, RUN_B: True}


def test_a_new_thread_does_not_inherit_the_session() -> None:
    found: list[Any] = []
    with session():
        t = threading.Thread(target=lambda: found.append(current_session()))
        t.start()
        t.join()
    assert found == [None]


def test_task_isolation() -> None:
    async def work(run_id: str, value: int) -> tuple[bool, dict[str, Any]]:
        with session(run_id=run_id) as s:
            x = s.input(value)
            await asyncio.sleep(0)
            y = s.apply("t.m.f", ident, inputs=(x,))
            await asyncio.sleep(0)
            mine = current_session() is s
            s.output("y", y)
        return mine, s.document()

    async def main() -> list[tuple[bool, dict[str, Any]]]:
        return list(await asyncio.gather(work(RUN_A, 1), work(RUN_B, 2)))

    results = asyncio.run(main())
    assert [mine for mine, _ in results] == [True, True]
    assert shape(results[0][1]) == shape(results[1][1])
    assert (
        results[0][1]["events"][0]["value"]["digest"]
        != results[1][1]["events"][0]["value"]["digest"]
    )


def test_handle_of_another_session_is_refused() -> None:
    with session(run_id=RUN_A) as first:
        x = first.input(1)
    with session(run_id=RUN_B) as second:
        with pytest.raises(IncompleteTrace) as caught:
            second.apply("t.m.f", ident, inputs=(x,))
        assert caught.value.code == "SE5002"
        with pytest.raises(IncompleteTrace, match="SE5002"):
            second.output("x", x)
        with pytest.raises(IncompleteTrace, match="SE5002"), second.branch(x):
            pass
        own = second.input(2)
        with pytest.raises(TypeError, match="ValueHandle"):
            second.apply("t.m.f", ident, inputs=(2,))  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="pass it in inputs"):
            second.apply("t.m.f", ident, params={"x": own})
    assert checked(second.document())["events"][0]["value"]["value_id"] == "TV-000001"


def test_serialization_and_replay(tmp_path: Path) -> None:
    def record(run_id: str) -> ScientificSession:
        with session(run_id=run_id, persist_to=tmp_path) as s:
            x = s.input([1, 2, 3], semantic="vector")
            y = s.apply("t.m.f", sum, inputs=(x,))
            s.apply("t.m.g", len, inputs=(x,))
            s.output("y", y)
        return s

    s = record(RUN_A)
    assert s.saved_path == tmp_path / f"{RUN_A}.json"
    loaded = load_run(s.saved_path)
    assert loaded == s.document()
    from ykn.tracing import lineage_report

    assert lineage_report(loaded, "y") == s.report("y")
    assert lineage_report(loaded, None, scope="executed") == s.report(scope="executed")
    # The same computation with the same run id and clock gives the same bytes.
    first = s.saved_path.read_bytes()
    record(RUN_A)
    assert s.saved_path.read_bytes() == first
    assert [p.name for p in tmp_path.iterdir()] == [f"{RUN_A}.json"]  # no temporary file left


def test_a_damaged_run_file_is_refused(tmp_path: Path) -> None:
    with session(persist_to=tmp_path) as s:
        s.output("x", s.input(1))
    path = s.saved_path
    assert path is not None
    document = json.loads(path.read_text())
    document["events"][1]["value_id"] = "TV-000042"
    path.write_text(json.dumps(document))
    with pytest.raises(SchemaError, match="dangling edge"):
        load_run(path)
    path.write_text('{"a": 1, "a": 2}')
    with pytest.raises(SchemaError) as caught:
        load_run(path)
    assert caught.value.code == "SE1002"


def test_truncated_trace() -> None:
    with session(max_events=4) as s:
        a = s.input(1)
        b = s.input(2)
        y = s.apply("t.m.f", ident, inputs=(a,))
        s.output("y", y)
        c = s.input(3)  # the fifth event: not recorded
        z = s.apply("t.m.g", add, inputs=(b, c))  # not recorded, still computed
        with pytest.raises(IncompleteTrace, match="truncated"):
            s.output("z", z)
    doc = checked(s.document())
    assert doc["truncated"] is True
    assert len(doc["events"]) == 4
    assert z.value == 5
    found = report(s, "y")
    assert found["reasons"] == ["trace_truncated"]
    assert found["methods"] == ["t.m.f"]


def test_operation_open_at_truncation_still_ends_recorded() -> None:
    with session(max_events=3) as s:
        x = s.input(1)

        def body(v: int) -> int:
            s.input(v)  # nested event: fills the limit
            s.input(v + 1)  # refused: the trace is now truncated
            return v

        y = s.apply("t.m.f", body, inputs=(x,))
    doc = checked(s.document())
    assert doc["truncated"] is True
    assert [e["kind"] for e in doc["events"]] == ["input", "input", "operation"]
    assert y.value == 1


def test_redaction() -> None:
    secret = "patient-4711"
    with session() as s:
        plain = s.input(secret)
        hidden = s.input(secret, sensitive=True)
        s.input({"tol": 1.5}, store_raw=True)
        with pytest.raises(TypeError, match="cannot be stored as JSON"):
            s.input(object(), store_raw=True)
        y = s.apply("t.m.f", ident, inputs=(hidden,), sensitive=True)
        s.output("y", y)
    doc = s.document()
    text = run_bytes(checked(doc)).decode()
    assert secret not in text  # no raw value unless asked for
    values = [e["value"] for e in doc["events"] if e["kind"] == "input"]
    assert values[0]["digest"] is not None
    assert values[0]["raw"] is None
    assert values[1]["digest"] is None
    assert values[1]["sensitive"] is True
    assert values[2]["raw"] == {"json": {"tol": 1.5}}
    assert doc["events"][3]["outputs"][0]["digest"] is None
    assert plain.digest == values[0]["digest"]


# --- completeness: what lies outside the recorded scope ---------------------------------------


def test_undeclared_purity_makes_the_lineage_incomplete() -> None:
    """The doc's caveat: energy_fn may read global state that propagate changed."""
    state: dict[str, int] = {"k": 1}

    def propagate(x: int) -> int:
        state["k"] += 1
        return x

    cat = catalog(
        method("example.orbit.propagate", pure=False, refs=("REF-PROP",)),
        method("example.orbit.specific_energy", pure=False, refs=("REF-ENERGY",)),
    )
    with session(cat) as s:
        x0 = s.input(7)
        s.output("final", s.apply("example.orbit.propagate", propagate, inputs=(x0,)))
        energy = s.apply("example.orbit.specific_energy", lambda x: x * state["k"], inputs=(x0,))
        s.output("energy", energy)
    found = report(s, "energy")
    assert found["trace_complete"] is False
    assert found["reasons"] == ["purity_undeclared"]
    assert found["known_sources"] == ["REF-ENERGY"]
    assert found["possible_methods"] == ["example.orbit.propagate"]
    assert found["possible_sources"] == ["REF-PROP"]
    assert found["diagnostics"][0]["code"] == "SE5001"
    with pytest.raises(IncompleteTrace) as caught:
        s.report("energy", strict=True)
    assert caught.value.code == "SE5001"


def test_methods_outside_the_catalog_or_without_one() -> None:
    with session(catalog(method("t.m.f"))) as s:
        x = s.input(1)
        s.output("y", s.apply("t.m.unknown", ident, inputs=(x,)))
    assert report(s, "y")["reasons"] == ["not_in_catalog"]
    with session(None, run_id=RUN_B) as s2:
        s2.output("y", s2.apply("t.m.f", ident, inputs=(s2.input(1),)))
    assert report(s2, "y")["reasons"] == ["no_catalog"]
    assert s2.document()["catalog_digest"] is None


def test_unrecorded_python_flow_is_labelled_incomplete() -> None:
    with session() as s:
        x = s.input(2)
        y = s.apply("t.m.f", lambda v: v * 10, inputs=(x,))
        s.output("early", s.apply("t.m.g", ident, inputs=(x,)))
        raw = y.value  # handed to unrecorded Python
        z = s.input(raw + 1)  # derived from y, but no edge says so
        s.output("z", z)
    found = report(s, "z")
    assert found["reasons"] == ["unrecorded_flow"]
    assert found["methods"] == []
    assert found["possible_methods"] == ["t.m.f"]
    # An output whose lineage was recorded before the read is unaffected.
    assert report(s, "early")["trace_complete"] is True
    assert report(s, scope="executed")["reasons"] == ["unrecorded_flow"]


def test_handle_read_inside_an_operation_is_an_implicit_edge() -> None:
    with session() as s:
        scale = s.input(3)
        x = s.input(2)
        y = s.apply("t.m.f", lambda v: v * scale.value, inputs=(x,))
        s.output("y", y)
    assert shape(s.document())[2][6] == ("TV-000001",)
    found = report(s, "y")
    assert found["trace_complete"] is True
    assert found["values"] == ["TV-000001", "TV-000002", "TV-000003"]


def test_explicit_boundaries() -> None:
    with session() as s:
        x = s.input(1)
        y = s.apply("t.m.f", ident, inputs=(x,))
        s.boundary("hidden_file_read", values=[y], detail="reads a cache file")
        z = s.apply("t.m.g", ident, inputs=(x,))

        def body(v: int) -> int:
            s.boundary("randomness", detail="draws from the global generator")
            return v

        w = s.apply("t.m.h", body, inputs=(x,))
        with pytest.raises(ValueError, match="boundary kind"):
            s.boundary("unrecorded_read", detail="reserved")
        for name, h in (("y", y), ("z", z), ("w", w)):
            s.output(name, h)
    assert ("bd", "randomness", (), "TE-000005", "TE-000005") in shape(s.document())
    assert report(s, "y")["reasons"] == ["hidden_file_read"]
    assert report(s, "z")["trace_complete"] is True
    assert report(s, "w")["reasons"] == ["randomness"]


def test_argument_validation_happens_before_the_call() -> None:
    calls: list[int] = []

    def fn(v: int) -> int:
        calls.append(v)
        return v

    with session() as s:
        x = s.input(1)
        for kwargs in (
            {"outputs": ["a", "a"]},
            {"outputs": ["a"], "depends": {"b": [0]}},
            {"outputs": ["a"], "depends": {"a": [3]}},
            {"checks": {"C.x": "passed"}},
            {"semantic": "Not A Tag"},
            {"params": {"9": 1}},
        ):
            with pytest.raises((ValueError, TypeError)):
                s.apply("t.m.f", fn, inputs=(x,), **kwargs)
        with pytest.raises(SchemaError):
            s.apply("not-a-method", fn, inputs=(x,))
        with pytest.raises(TypeError, match="outputs"):
            s.apply("t.m.f", fn, inputs=(x,), outputs=["a", "b"])
        s.output("x", x)
        with pytest.raises(ValueError, match="already declared"):
            s.output("x", x)
    assert calls == [1]  # only the call with a wrong number of outputs ran
    assert checked(s.document())["events"][1]["status"] == "error"


def test_value_handle_type_is_exported() -> None:
    with session() as s:
        assert isinstance(s.input(1), ValueHandle)


# --- observe_calls: hidden catalog calls inside an operation are named ------------

MOD = __name__


def helper_rule(x: float) -> float:
    return 2 * x


def helper_unlisted(x: float) -> float:
    return x + 1


class Scaler:
    def scale(self, x: float) -> float:
        return helper_rule(x)


def outer(x: float) -> float:
    return helper_unlisted(helper_rule(x))


def outer_method(x: float) -> float:
    return Scaler().scale(x)


def outer_thread(x: float) -> float:
    out: list[float] = []
    worker = threading.Thread(target=lambda: out.append(helper_rule(x)))
    worker.start()
    worker.join()
    return out[0]


def observed_entry(method_id: str, symbol: str, ref: str) -> dict[str, Any]:
    return {
        "method_id": method_id,
        "spec": {
            "capabilities": {"pure": True},
            "citations": [{"reference_id": ref, "locator": "eq. 3"}],
            "implementations": [{"symbol": symbol, "backend": "python", "source_digest": None}],
        },
    }


CAT: Catalog = catalog(
    observed_entry("t.obs.outer", f"{MOD}.outer", "REF-OUTER"),
    observed_entry("t.obs.rule", f"{MOD}.helper_rule", "REF-RULE"),
    observed_entry("t.obs.box", f"{MOD}.Scaler.scale", "REF-BOX"),
    observed_entry("t.obs.method", f"{MOD}.outer_method", "REF-METHOD"),
    observed_entry("t.obs.thread", f"{MOD}.outer_thread", "REF-THREAD"),
)


def observed_run(fn: Any, method_id: str, observe: bool = True) -> tuple[dict[str, Any], Any]:
    with ScientificSession(CAT, run_id=RUN_A, clock=lambda: None, observe_calls=observe) as s:
        x = s.input(3.0)
        y = s.apply(method_id, fn, inputs=(x,))
        s.output("y", y)
    return checked(s.document()), report(s, "y")


def test_a_hidden_catalog_call_is_named_with_its_citations() -> None:
    doc, found = observed_run(outer, "t.obs.outer")
    op = next(e for e in doc["events"] if e["kind"] == "operation")
    assert op["observed"] == [
        {"method_id": "t.obs.rule", "citations": [{"reference_id": "REF-RULE", "locator": "eq. 3"}]}
    ]
    assert found["methods"] == ["t.obs.outer", "t.obs.rule"]
    assert found["known_sources"] == ["REF-OUTER", "REF-RULE"]
    assert ["REF-RULE", "t.obs.rule", "eq. 3"] in [
        [c["reference_id"], c["method_id"], c["locator"]] for c in found["citations"]
    ]


def test_without_observation_nothing_changes() -> None:
    doc, found = observed_run(outer, "t.obs.outer", observe=False)
    op = next(e for e in doc["events"] if e["kind"] == "operation")
    assert "observed" not in op
    assert found["methods"] == ["t.obs.outer"]


def test_methods_are_matched_by_qualname_and_nested_calls_are_followed() -> None:
    _, found = observed_run(outer_method, "t.obs.method")
    assert found["methods"] == ["t.obs.box", "t.obs.method", "t.obs.rule"]


def test_other_threads_are_not_observed() -> None:
    _, found = observed_run(outer_thread, "t.obs.thread")
    assert found["methods"] == ["t.obs.thread"]


def test_a_method_recorded_through_the_session_is_not_also_observed() -> None:
    with ScientificSession(CAT, run_id=RUN_A, clock=lambda: None, observe_calls=True) as s:
        x = s.input(3.0)

        def body(v: float) -> float:
            return s.apply("t.obs.rule", helper_rule, inputs=(s.input(v),)).value

        y = s.apply("t.obs.outer", body, inputs=(x,))
        s.output("y", y)
    doc = checked(s.document())
    outer_op = next(e for e in doc["events"] if e.get("method_id") == "t.obs.outer")
    assert outer_op["observed"] == []


def test_the_previous_profiler_is_restored_and_still_called() -> None:
    calls: list[str] = []

    def mine(frame: Any, event: str, arg: Any) -> None:
        if event == "call" and frame.f_code.co_name == "helper_unlisted":
            calls.append(event)

    sys.setprofile(mine)
    try:
        observed_run(outer, "t.obs.outer")
        assert sys.getprofile() is mine
    finally:
        sys.setprofile(None)
    assert calls == ["call"]


def test_observation_needs_a_catalog() -> None:
    with pytest.raises(ValueError, match="catalog"):
        ScientificSession(None, observe_calls=True)


def test_the_profile_hook_fallback_gives_the_same_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "monitoring", raising=False)
    _, found = observed_run(outer_method, "t.obs.method")
    assert found["methods"] == ["t.obs.box", "t.obs.method", "t.obs.rule"]


@pytest.mark.skipif(not hasattr(sys, "monitoring"), reason="sys.monitoring is Python 3.12+")
def test_taken_monitoring_ids_fall_back_and_ids_are_released() -> None:
    monitoring = sys.monitoring
    free = [tool for tool in (3, 4) if monitoring.get_tool(tool) is None]
    for tool in free:
        monitoring.use_tool_id(tool, "someone else")
    try:
        _, found = observed_run(outer, "t.obs.outer")
        assert found["methods"] == ["t.obs.outer", "t.obs.rule"]
    finally:
        for tool in free:
            monitoring.free_tool_id(tool)
    observed_run(outer, "t.obs.outer")
    assert all(monitoring.get_tool(tool) is None for tool in free)
