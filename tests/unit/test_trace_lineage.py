"""Gate G4: call-level trace versus output lineage on constructed runs (P4.2).

ROADMAP G4: "in the branching and unused-call cases the difference between
the call-level trace and the output lineage is measured; out-of-scope
Python gives ``incomplete``". The counts below are deterministic structural
counts of the recorded graphs (operations, distinct methods, values), not
timings; VERIFICATION.md quotes them. The subset claim (lineage within the
baseline) is checked only inside the explicit-graph assumptions.
"""

from __future__ import annotations

from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.tracing import LineageError, ScientificSession, lineage_report, structure

RUN = "RUN-000000000000004a"


def _catalog(*names: str) -> Catalog:
    methods = [
        {
            "method_id": f"g4.m.{n}",
            "spec": {
                "capabilities": {"pure": True},
                "citations": [{"reference_id": f"REF-{n.upper()}", "locator": None}],
                "implementations": [],
            },
        }
        for n in names
    ]
    return Catalog({"digest": "sha256:" + "b" * 64, "methods": methods}, "<memory>")


CAT = _catalog("load", "check", "fast", "slow", "log", "plot", "fit", "norm", "unused")


def ident(x: Any) -> Any:
    return x


def unused_call_run() -> dict[str, Any]:
    """Two inputs; the output rests on one call, three other calls are never used."""
    with ScientificSession(CAT, run_id=RUN, clock=lambda: None) as s:
        a = s.input(1, semantic="data.a")
        b = s.input(2, semantic="data.b")
        fit = s.apply("g4.m.fit", ident, inputs=(a,))
        s.apply("g4.m.log", ident, inputs=(a,))
        s.apply("g4.m.plot", ident, inputs=(b,))
        s.apply("g4.m.unused", ident, inputs=(b,))
        s.output("fit", fit)
    return s.document()


def branching_run(value: int) -> dict[str, Any]:
    """A condition selects one of two methods; a logging call runs either way."""
    with ScientificSession(CAT, run_id=RUN, clock=lambda: None) as s:
        x = s.input(value, semantic="data.x")
        flag = s.apply("g4.m.check", lambda v: v > 0, inputs=(x,))
        s.apply("g4.m.log", ident, inputs=(x,))
        with s.branch(flag) as positive:
            if positive:
                y = s.apply("g4.m.fast", ident, inputs=(x,))
            else:
                y = s.apply("g4.m.slow", ident, inputs=(x,))
        s.output("y", y)
    return s.document()


def test_g4_unused_call_counts() -> None:
    doc = unused_call_run()
    baseline = structure(doc, None)
    lineage = structure(doc, "fit")
    assert baseline == {"operations": 4, "methods": 4, "values": 6}
    assert lineage == {"operations": 1, "methods": 1, "values": 2}
    executed = lineage_report(doc, None, scope="executed")
    found = lineage_report(doc, "fit")
    assert found["trace_complete"]
    assert executed["trace_complete"]
    assert executed["known_sources"] == ["REF-FIT", "REF-LOG", "REF-PLOT", "REF-UNUSED"]
    assert found["known_sources"] == ["REF-FIT"]
    # Three methods (and their sources) cited by the call-level trace are not in the lineage.
    assert set(executed["methods"]) - set(found["methods"]) == {
        "g4.m.log",
        "g4.m.plot",
        "g4.m.unused",
    }


@pytest.mark.parametrize(("value", "taken"), [(5, "g4.m.fast"), (-5, "g4.m.slow")])
def test_g4_branching_counts(value: int, taken: str) -> None:
    doc = branching_run(value)
    baseline = structure(doc, None)
    lineage = structure(doc, "y")
    assert baseline == {"operations": 3, "methods": 3, "values": 4}
    assert lineage == {"operations": 2, "methods": 2, "values": 3}
    found = lineage_report(doc, "y")
    executed = lineage_report(doc, None, scope="executed")
    # The condition's method is kept (control edge), the log call is dropped, and the
    # branch not taken never ran: it is in neither set.
    assert found["methods"] == sorted(["g4.m.check", taken])
    assert executed["methods"] == sorted(["g4.m.check", "g4.m.log", taken])
    assert found["trace_complete"] is True
    # The branch value escapes to Python when the block ends; no recorded event follows.
    assert executed["reasons"] == ["unrecorded_flow"]


def test_g4_lineage_is_within_the_baseline_on_every_output() -> None:
    for doc, outputs in ((unused_call_run(), ["fit"]), (branching_run(1), ["y"])):
        executed = lineage_report(doc, None, scope="executed")
        for name in outputs:
            found = lineage_report(doc, name)
            assert set(found["methods"]) <= set(executed["methods"])
            assert set(found["operations"]) <= set(executed["operations"])
            assert set(found["values"]) <= set(executed["values"])


def test_g4_out_of_scope_python_gives_incomplete() -> None:
    with ScientificSession(CAT, run_id=RUN, clock=lambda: None) as s:
        x = s.input(5, semantic="data.x")
        flag = s.apply("g4.m.check", lambda v: v > 0, inputs=(x,))
        if flag.value:  # the condition is evaluated by unrecorded Python
            y = s.apply("g4.m.fast", ident, inputs=(x,))
        else:
            y = s.apply("g4.m.slow", ident, inputs=(x,))
        s.output("y", y)
    doc = s.document()
    found = lineage_report(doc, "y")
    assert structure(doc, "y") == {"operations": 1, "methods": 1, "values": 2}
    assert found["trace_complete"] is False
    assert found["reasons"] == ["unrecorded_flow"]
    assert found["methods"] == ["g4.m.fast"]
    assert found["possible_methods"] == ["g4.m.check"]
    assert found["possible_sources"] == ["REF-CHECK"]
    assert found["diagnostics"][0]["code"] == "SE5001"


def test_a_boundary_after_the_lineage_and_its_gate_changes_nothing() -> None:
    def push(buf: list[int]) -> int:
        buf.append(1)
        return len(buf)

    with ScientificSession(CAT, run_id=RUN, clock=lambda: None) as s:
        buf = s.input([0])
        n = s.apply("g4.m.norm", len, inputs=(buf,))
        s.output("n", n)
        s.apply("g4.m.log", push, inputs=(buf,))  # updates buf after n and its gate
    found = lineage_report(s.document(), "n")
    assert found["trace_complete"] is True


def test_walk_is_linear_on_a_long_chain() -> None:
    with ScientificSession(CAT, run_id=RUN, clock=lambda: None) as s:
        h = s.input(0)
        for _ in range(2000):
            h = s.apply("g4.m.norm", lambda v: v + 1, inputs=(h,))
        s.output("end", h)
    doc = s.document()
    assert structure(doc, "end") == {"operations": 2000, "methods": 1, "values": 2001}
    assert h.value == 2000


def test_unknown_output_or_scope_is_refused() -> None:
    doc = unused_call_run()
    with pytest.raises(LineageError, match="no output"):
        lineage_report(doc, "nope")
    with pytest.raises(LineageError, match="scope"):
        lineage_report(doc, "fit", scope="declared")
    with pytest.raises(LineageError):
        lineage_report(doc, "fit", scope="executed")
    with pytest.raises(LineageError):
        lineage_report(doc, None)
    with pytest.raises(LineageError):
        structure(doc, "nope")
