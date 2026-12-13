"""observe_code: which project functions ran while an operation was computed (P4.2).

The modules under observation are written to ``tmp_path`` and imported under a
unique name, so every test has code objects of its own and a prefix of its own.
"""

from __future__ import annotations

import itertools
import multiprocessing
import os
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ykn.catalog.build import Catalog
from ykn.tracing import ScientificSession
from ykn.tracing import session as session_module
from ykn.tracing.events import run_schema_problems
from ykn.tracing.lineage import change_effect, executed_functions

RUN = "RUN-00000000000000cc"
# Without sys.monitoring (Python 3.11) nothing is seen between operations, so a run
# record is never complete and these tests would only show "undetermined".
NEEDS_MONITORING = pytest.mark.skipif(
    not hasattr(sys, "monitoring"), reason="sys.monitoring is Python 3.12+"
)
_COUNTER = itertools.count()

SOURCE = """
def leaf(x):
    return x + 1


def helper(x):
    return leaf(x) * 2


def other(x):
    return -x


def unused(x):
    return x


def make_adder(n):
    def add(x):
        return x + n
    return add


class Box:
    def scale(self, x):
        return x * 3


def gen(x):
    yield x
    yield leaf(x)
"""


def pure_catalog() -> Catalog:
    entries = [
        {
            "method_id": f"t.x.{name}",
            "spec": {
                "capabilities": {"pure": True},
                "citations": [],
                "implementations": [],
            },
        }
        for name in ("a", "b", "c", "outer", "inner")
    ]
    return Catalog({"digest": "sha256:" + "a" * 64, "methods": entries}, "<memory>")


@pytest.fixture
def mod(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """A fresh module ``ykn_xdemo_N`` with a few functions, importable and prefixed."""
    name = f"ykn_xdemo_{next(_COUNTER)}"
    (tmp_path / f"{name}.py").write_text(textwrap.dedent(SOURCE), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    module = importlib.import_module(name)
    # Out of sys.modules again, as if first imported inside the session: a matching
    # module that is already loaded makes executed_outside incomplete (see
    # test_a_module_imported_before_the_session_makes_the_record_incomplete).
    monkeypatch.delitem(sys.modules, name)
    return module


def prefix(module: ModuleType) -> str:
    return module.__name__


def new_session(*prefixes: str, **kw: Any) -> ScientificSession:
    return ScientificSession(
        pure_catalog(), run_id=RUN, clock=lambda: None, observe_code=prefixes, **kw
    )


def operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {e["method_id"]: e for e in doc["events"] if e["kind"] == "operation"}


def checked(s: ScientificSession) -> dict[str, Any]:
    doc = s.document()
    assert run_schema_problems(doc) == []
    return doc


# --- recording -------------------------------------------------------------------


def test_function_names_are_module_and_qualname(mod: ModuleType) -> None:
    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", lambda v: mod.make_adder(2)(mod.Box().scale(v)), (x,)))
    ex = operations(checked(s))["t.x.a"]["executed"]
    n = prefix(mod)
    assert ex == {
        "functions": sorted([f"{n}.make_adder", f"{n}.make_adder.<locals>.add", f"{n}.Box.scale"]),
        "complete": True,
    }


def test_nested_operations_are_recorded_in_both_frames(mod: ModuleType) -> None:
    def inner(v: Any) -> Any:
        return mod.leaf(v)

    with new_session(prefix(mod)) as s:
        x = s.input(1)

        def outer(v: Any) -> Any:
            mod.other(v)
            return s.apply("t.x.inner", inner, (s.input(v),)).value

        s.output("y", s.apply("t.x.outer", outer, (x,)))
    ops = operations(checked(s))
    n = prefix(mod)
    assert ops["t.x.inner"]["executed"]["functions"] == [f"{n}.leaf"]
    assert ops["t.x.outer"]["executed"]["functions"] == sorted([f"{n}.leaf", f"{n}.other"])


def test_a_helper_in_two_sibling_operations_is_recorded_in_both(mod: ModuleType) -> None:
    with new_session(prefix(mod)) as s:
        x = s.input(1)
        a = s.apply("t.x.a", mod.helper, (x,))
        b = s.apply("t.x.b", mod.helper, (a,))
        c = s.apply("t.x.c", mod.other, (b,))
        s.output("y", c)
    ops = operations(checked(s))
    n = prefix(mod)
    both = sorted([f"{n}.helper", f"{n}.leaf"])
    assert ops["t.x.a"]["executed"]["functions"] == both
    assert ops["t.x.b"]["executed"]["functions"] == both
    assert ops["t.x.c"]["executed"]["functions"] == [f"{n}.other"]


def test_a_generator_started_outside_and_resumed_inside_is_recorded(mod: ModuleType) -> None:
    with new_session(prefix(mod)) as s:
        g = mod.gen(1)
        first = next(g)  # starts outside the operation
        x = s.input(first)
        s.output("y", s.apply("t.x.a", lambda v: next(g) + v, (x,)))
    ops = operations(checked(s))
    n = prefix(mod)
    assert f"{n}.leaf" in ops["t.x.a"]["executed"]["functions"]
    assert f"{n}.gen" in ops["t.x.a"]["executed"]["functions"]


def test_modules_that_do_not_match_are_not_recorded(mod: ModuleType) -> None:
    other = prefix(mod) + "x"  # shares the text prefix but is not a submodule
    with new_session(other) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    doc = checked(s)
    assert operations(doc)["t.x.a"]["executed"] == {"functions": [], "complete": True}
    assert doc["executed_outside"]["functions"] == []


def test_prefix_matches_the_package_and_its_submodules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"ykn_xpkg_{next(_COUNTER)}"
    pkg = tmp_path / name
    pkg.mkdir()
    (pkg / "__init__.py").write_text("def top():\n    return 1\n", encoding="utf-8")
    (pkg / "sub.py").write_text("def deep():\n    return 2\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    top = importlib.import_module(name)
    sub = importlib.import_module(f"{name}.sub")
    monkeypatch.setitem(sys.modules, name, top)
    monkeypatch.setitem(sys.modules, f"{name}.sub", sub)
    with new_session(name) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", lambda v: top.top() + sub.deep() + v, (x,)))
    assert operations(checked(s))["t.x.a"]["executed"]["functions"] == [
        f"{name}.sub.deep",
        f"{name}.top",
    ]


def test_observe_code_needs_no_catalog_and_combines_with_observe_calls(mod: ModuleType) -> None:
    with ScientificSession(None, run_id=RUN, clock=lambda: None, observe_code=[prefix(mod)]) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    assert "executed" in operations(checked(s))["t.x.a"]
    entry = {
        "method_id": "t.x.leaf",
        "spec": {
            "capabilities": {"pure": True},
            "citations": [{"reference_id": "REF-LEAF", "locator": None}],
            "implementations": [
                {"symbol": f"{prefix(mod)}.leaf", "backend": "python", "source_digest": None}
            ],
        },
    }
    cat = Catalog({"digest": "sha256:" + "a" * 64, "methods": [entry]}, "<memory>")
    for _ in range(2):  # the second operation must see the catalog method again
        with ScientificSession(
            cat, run_id=RUN, clock=lambda: None, observe_calls=True, observe_code=[prefix(mod)]
        ) as s:
            x = s.input(1)
            s.apply("t.x.leaf", mod.other, (x,))
            a = s.apply("t.x.a", mod.helper, (x,))
            b = s.apply("t.x.b", mod.helper, (a,))
            s.output("y", b)
        ops = operations(checked(s))
        assert [o["method_id"] for o in ops["t.x.a"]["observed"]] == ["t.x.leaf"]
        assert [o["method_id"] for o in ops["t.x.b"]["observed"]] == ["t.x.leaf"]


def test_nothing_is_written_without_observe_code(mod: ModuleType) -> None:
    with ScientificSession(pure_catalog(), run_id=RUN, clock=lambda: None) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    doc = checked(s)
    assert "executed" not in operations(doc)["t.x.a"]
    assert "executed_outside" not in doc


@pytest.mark.parametrize(
    ("value", "error"),
    [
        ("ykn", TypeError),
        (5, TypeError),
        ([1], TypeError),
        ([""], ValueError),
        ([f"m{i}" for i in range(33)], ValueError),
    ],
)
def test_observe_code_is_validated(value: Any, error: type[Exception]) -> None:
    with pytest.raises(error):
        ScientificSession(None, observe_code=value)


def test_thirty_two_prefixes_are_accepted() -> None:
    ScientificSession(None, observe_code=[f"m{i}" for i in range(32)])


# --- functions outside any operation --------------------------------------------------


@NEEDS_MONITORING
def test_functions_started_outside_operations_are_listed(mod: ModuleType) -> None:
    with new_session(prefix(mod)) as s:
        mod.unused(0)
        x = s.input(mod.leaf(1))
        y = s.apply("t.x.a", mod.other, (x,))
        s.output("y", y)
        mod.unused(1)
    doc = checked(s)
    n = prefix(mod)
    assert doc["executed_outside"] == {
        "functions": sorted([f"{n}.unused", f"{n}.leaf"]),
        "complete": True,
    }
    assert operations(doc)["t.x.a"]["executed"]["functions"] == [f"{n}.other"]


# --- the profile-hook fallback ---------------------------------------------------------


def test_profile_fallback_records_the_current_thread(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)
    previous = sys.getprofile()
    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    assert sys.getprofile() is previous
    doc = checked(s)
    n = prefix(mod)
    ex = operations(doc)["t.x.a"]["executed"]
    assert ex["functions"] == sorted([f"{n}.helper", f"{n}.leaf"])
    if threading.active_count() == 1:
        assert ex["complete"] is True
    # Code between operations cannot be seen by a hook that only exists inside them.
    assert doc["executed_outside"]["complete"] is False


def test_profile_fallback_is_incomplete_while_another_thread_is_alive(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)
    stop = threading.Event()
    worker = threading.Thread(target=stop.wait)
    worker.start()
    try:
        with new_session(prefix(mod)) as s:
            x = s.input(1)
            s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    finally:
        stop.set()
        worker.join()
    assert operations(checked(s))["t.x.a"]["executed"]["complete"] is False


def test_profile_fallback_is_incomplete_when_a_thread_starts_during_the_operation(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)
    stop = threading.Event()
    box: list[threading.Thread] = []

    def body(v: Any) -> Any:
        t = threading.Thread(target=stop.wait)
        t.start()
        box.append(t)
        return mod.leaf(v)

    try:
        with new_session(prefix(mod)) as s:
            x = s.input(1)
            s.output("y", s.apply("t.x.a", body, (x,)))
    finally:
        stop.set()
        box[0].join()
    assert operations(checked(s))["t.x.a"]["executed"]["complete"] is False


def test_a_displaced_profile_hook_makes_the_record_incomplete(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)

    def body(v: Any) -> Any:
        sys.setprofile(None)  # something else takes the hook over
        return mod.leaf(v)

    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", body, (x,)))
    assert operations(checked(s))["t.x.a"]["executed"]["complete"] is False


@pytest.mark.skipif(not hasattr(sys, "monitoring"), reason="sys.monitoring is Python 3.12+")
def test_other_threads_started_by_an_operation_are_attributed_to_it(mod: ModuleType) -> None:
    def body(v: Any) -> Any:
        t = threading.Thread(target=mod.leaf, args=(v,))
        t.start()
        t.join()
        return v

    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", body, (x,)))
    ex = operations(checked(s))["t.x.a"]["executed"]
    assert ex == {"functions": [f"{prefix(mod)}.leaf"], "complete": True}


@pytest.mark.skipif(not hasattr(sys, "monitoring"), reason="sys.monitoring is Python 3.12+")
def test_taken_ids_fall_back_and_the_id_is_released(mod: ModuleType) -> None:
    monitoring = sys.monitoring
    free = [tool for tool in (3, 4) if monitoring.get_tool(tool) is None]
    with new_session(prefix(mod)) as s:
        assert any(monitoring.get_tool(t) is not None for t in free)
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    assert all(monitoring.get_tool(tool) is None for tool in free)
    for tool in free:
        monitoring.use_tool_id(tool, "someone else")
    try:
        with new_session(prefix(mod)) as s2:
            x = s2.input(1)
            s2.output("y", s2.apply("t.x.a", mod.helper, (x,)))
    finally:
        for tool in free:
            monitoring.free_tool_id(tool)
    doc = checked(s2)
    assert operations(doc)["t.x.a"]["executed"]["functions"] == sorted(
        [f"{prefix(mod)}.helper", f"{prefix(mod)}.leaf"]
    )
    assert doc["executed_outside"]["complete"] is False


def test_no_observer_available_is_incomplete(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)
    monkeypatch.delattr(sys, "setprofile")
    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))
    assert operations(checked(s))["t.x.a"]["executed"] == {"functions": [], "complete": False}


# --- limits -----------------------------------------------------------------------------


def test_truncation_at_4096_names_is_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "_MAX_EXECUTED", 4096)  # the real cap is 65536
    name = f"ykn_xbig_{next(_COUNTER)}"
    lines = [f"def f{i}():\n    return {i}\n" for i in range(4100)]
    lines.append("def run():\n" + "".join(f"    f{i}()\n" for i in range(4100)))
    (tmp_path / f"{name}.py").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    big = importlib.import_module(name)
    monkeypatch.setitem(sys.modules, name, big)
    with new_session(name) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", lambda v: big.run() or v, (x,)))
    ex = operations(checked(s))["t.x.a"]["executed"]
    assert len(ex["functions"]) == 4096
    assert ex["complete"] is False


def test_a_name_over_300_characters_is_cut_and_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = f"ykn_xlong_{next(_COUNTER)}"
    long = "f" * 320
    (tmp_path / f"{name}.py").write_text(f"def {long}():\n    return 1\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    module = importlib.import_module(name)
    monkeypatch.setitem(sys.modules, name, module)
    with new_session(name) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", lambda v: getattr(module, long)() + v, (x,)))
    ex = operations(checked(s))["t.x.a"]["executed"]
    assert ex["complete"] is False
    assert all(len(f) <= 300 for f in ex["functions"])


@NEEDS_MONITORING
def test_outside_list_truncates_at_4096(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_module, "_MAX_EXECUTED", 4096)  # the real cap is 65536
    name = f"ykn_xbig_{next(_COUNTER)}"
    lines = [f"def f{i}():\n    return {i}\n" for i in range(4100)]
    lines.append("def run():\n" + "".join(f"    f{i}()\n" for i in range(4100)))
    (tmp_path / f"{name}.py").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    big = importlib.import_module(name)
    monkeypatch.setitem(sys.modules, name, big)
    with new_session(name) as s:
        big.run()
    doc = checked(s)
    assert len(doc["executed_outside"]["functions"]) == 4096
    assert doc["executed_outside"]["complete"] is False


# --- child processes ----------------------------------------------------------------------


def test_subprocess_makes_the_record_incomplete(mod: ModuleType) -> None:
    def body(v: Any) -> Any:
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        return mod.leaf(v)

    with new_session(prefix(mod)) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", body, (x,)))
    ex = operations(checked(s))["t.x.a"]["executed"]
    assert ex["complete"] is False
    assert ex["functions"] == [f"{prefix(mod)}.leaf"]


def test_a_child_process_marks_every_running_frame_and_only_those(mod: ModuleType) -> None:
    def spawn(v: Any) -> Any:
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        return v

    with new_session(prefix(mod)) as s:
        x = s.input(1)
        a = s.apply("t.x.a", mod.helper, (x,))  # ended before the process started
        b = s.apply("t.x.b", lambda v: s.apply("t.x.inner", spawn, (s.input(v),)).value, (a,))
        c = s.apply("t.x.c", mod.other, (b,))  # started after it
        s.output("y", c)
    ops = operations(checked(s))
    assert ops["t.x.a"]["executed"]["complete"] is True
    assert ops["t.x.b"]["executed"]["complete"] is False
    assert ops["t.x.inner"]["executed"]["complete"] is False
    assert ops["t.x.c"]["executed"]["complete"] is True


def test_multiprocessing_start_makes_the_record_incomplete() -> None:
    ctx = multiprocessing.get_context("spawn")

    def body(v: Any) -> Any:
        proc = ctx.Process(target=time.sleep, args=(0,))
        proc.start()
        proc.join(60)
        assert proc.exitcode == 0
        return v

    with new_session("ykn_nothing_matches") as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", body, (x,)))
    assert operations(checked(s))["t.x.a"]["executed"]["complete"] is False


def test_multiprocessing_without_an_audit_event_is_still_seen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On POSIX, spawn and forkserver start the child with no audit event (CI, 2026-12-13)."""
    monkeypatch.setattr(session_module, "_PROCESS_EVENTS", frozenset())
    ctx = multiprocessing.get_context("spawn")

    def body(v: Any) -> Any:
        proc = ctx.Process(target=time.sleep, args=(0,))
        proc.start()
        proc.join(60)
        assert proc.exitcode == 0
        return v

    with new_session("ykn_nothing_matches") as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", body, (x,)))
    doc = checked(s)
    assert operations(doc)["t.x.a"]["executed"]["complete"] is False
    assert doc["executed_outside"]["complete"] is False


def test_without_monitoring_the_run_record_is_never_complete(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The profile hook only exists inside operations (Python 3.11 and a taken tool id)."""
    monkeypatch.setattr(ScientificSession, "_monitoring", lambda self: False)
    doc = traced_run(mod, outside=True)  # unused() runs between operations
    assert executed_functions(doc, "y")[1] is False
    assert change_effect(doc, "y", f"{prefix(mod)}.unused", body_only=True) == "undetermined"
    assert doc["executed_outside"] == {"functions": [], "complete": False}


def test_a_process_started_outside_operations_makes_executed_outside_incomplete() -> None:
    with new_session("ykn_nothing_matches") as s:
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        x = s.input(1)
        s.output("y", s.apply("t.x.a", lambda v: v, (x,)))
    doc = checked(s)
    assert operations(doc)["t.x.a"]["executed"]["complete"] is True
    assert doc["executed_outside"]["complete"] is False


@pytest.mark.parametrize(
    "launch",
    [
        pytest.param(lambda: os.system(f'"{sys.executable}" -c pass'), id="os.system"),
        pytest.param(
            lambda: os.spawnl(os.P_WAIT, sys.executable, sys.executable, "-c", "pass"),
            id="os.spawn",
        ),
        pytest.param(lambda: os.popen(f'"{sys.executable}" -c pass').close(), id="os.popen"),
    ],
)
def test_other_launchers_make_the_record_incomplete(launch: Callable[[], object]) -> None:
    with new_session("ykn_nothing_matches") as s:
        x = s.input(1)

        def body(v: Any) -> Any:
            launch()
            return v

        s.output("y", s.apply("t.x.a", body, (x,)))
    assert operations(checked(s))["t.x.a"]["executed"]["complete"] is False


def test_the_audit_hook_ignores_other_events_and_never_raises() -> None:
    session_module._audit("open", ("x",))
    session_module._audit("subprocess.Popen", ())  # nothing running: a no-op
    frame = session_module._Frame("RUN-x", set())
    session_module._audit("some.other.event", ())
    assert frame.child_process is False


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="_winapi is Windows only")
def test_winapi_createprocess_is_audited() -> None:
    events: list[str] = []

    def hook(event: str, args: tuple[Any, ...]) -> None:
        if event in session_module._PROCESS_EVENTS:
            events.append(event)

    # An audit hook cannot be removed: this one only appends to a list while the test runs.
    sys.addaudithook(hook)
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert "_winapi.CreateProcess" in events
    assert "subprocess.Popen" in events


# --- release ---------------------------------------------------------------------------------


@pytest.mark.skipif(not hasattr(sys, "monitoring"), reason="sys.monitoring is Python 3.12+")
def test_the_tool_id_is_released_at_the_end_and_after_an_error(mod: ModuleType) -> None:
    monitoring = sys.monitoring
    before = [monitoring.get_tool(t) for t in range(6)]
    s = new_session(prefix(mod))

    def failing_run() -> None:
        with s:
            x = s.input(1)

            def bad(v: Any) -> Any:
                mod.leaf(v)
                raise RuntimeError("boom")

            s.apply("t.x.a", bad, (x,))

    with pytest.raises(RuntimeError, match="boom"):
        failing_run()
    assert [monitoring.get_tool(t) for t in range(6)] == before
    op = operations(checked(s))["t.x.a"]
    assert op["status"] == "error"
    assert op["executed"]["functions"] == [f"{prefix(mod)}.leaf"]
    assert session_module._CODE_FRAMES == ()
    assert s not in session_module._CODE_SESSIONS


# --- lineage: executed_functions and change_effect ---------------------------------------------


def traced_run(mod: ModuleType, *, outside: bool = False) -> dict[str, Any]:
    with new_session(prefix(mod)) as s:
        if outside:
            mod.unused(0)
        x = s.input(1)
        a = s.apply("t.x.a", mod.helper, (x,))
        b = s.apply("t.x.b", mod.other, (x,))  # not part of the lineage of y
        s.output("y", a)
        s.output("z", b)
    return checked(s)


@NEEDS_MONITORING
def test_executed_functions_is_the_union_over_the_run(mod: ModuleType) -> None:
    """Every operation counts, not only the lineage: operations may share state."""
    doc = traced_run(mod)
    n = prefix(mod)
    functions, complete = executed_functions(doc, "y")
    assert functions == frozenset({f"{n}.helper", f"{n}.leaf", f"{n}.other"})
    assert complete is True
    assert executed_functions(doc, "z") == (functions, True)


@NEEDS_MONITORING
def test_executed_outside_joins_every_output(mod: ModuleType) -> None:
    doc = traced_run(mod, outside=True)
    functions, complete = executed_functions(doc, "z")
    assert f"{prefix(mod)}.unused" in functions
    assert complete is True


@NEEDS_MONITORING
def test_completeness_needs_every_part(mod: ModuleType) -> None:
    import copy

    base = traced_run(mod)
    assert executed_functions(base, "y")[1] is True

    def variant(edit: Callable[[dict[str, Any]], None]) -> bool:
        doc = copy.deepcopy(base)
        edit(doc)
        return executed_functions(doc, "y")[1]

    def op(doc: dict[str, Any], method: str) -> dict[str, Any]:
        return operations(doc)[method]

    assert variant(lambda d: op(d, "t.x.a")["executed"].update(complete=False)) is False
    assert variant(lambda d: op(d, "t.x.a").pop("executed")) is False
    assert variant(lambda d: d["executed_outside"].update(complete=False)) is False
    assert variant(lambda d: d.pop("executed_outside")) is False
    # An operation outside the lineage counts too (shared caches, module state).
    assert variant(lambda d: op(d, "t.x.b")["executed"].update(complete=False)) is False


@NEEDS_MONITORING
def test_the_record_does_not_depend_on_lineage_completeness(mod: ModuleType) -> None:
    with ScientificSession(None, run_id=RUN, clock=lambda: None, observe_code=[prefix(mod)]) as s:
        x = s.input(1)
        s.output("y", s.apply("t.x.a", mod.helper, (x,)))  # no catalog: purity unknown
    functions, complete = executed_functions(checked(s), "y")
    assert complete is True
    assert f"{prefix(mod)}.helper" in functions


def test_a_module_imported_before_the_session_makes_the_record_incomplete(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, mod.__name__, mod)
    doc = traced_run(mod)
    assert doc["executed_outside"]["complete"] is False
    assert change_effect(doc, "y", f"{prefix(mod)}.unused", body_only=True) == "undetermined"


CACHED = """
import functools


@functools.cache
def table(n):
    return [k * k for k in range(n)]


def fill(n):
    return len(table(n))


def read(n):
    return sum(table(n))
"""


@NEEDS_MONITORING
def test_a_cache_filled_in_another_operation_is_not_shown_unaffected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``read`` gets ``table``'s value from a cache that ``fill`` filled: no start of ``table``."""
    name = f"ykn_xcache_{next(_COUNTER)}"
    (tmp_path / f"{name}.py").write_text(textwrap.dedent(CACHED), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib

    with new_session(name) as s:
        module = importlib.import_module(name)  # imported inside: import-time code is seen
        monkeypatch.setitem(sys.modules, name, module)
        x = s.input(5)
        filled = s.apply("t.x.a", module.fill, (x,))
        total = s.apply("t.x.b", module.read, (x,))
        s.output("filled", filled)
        s.output("total", total)
    doc = checked(s)
    assert operations(doc)["t.x.b"]["executed"]["functions"] == [f"{name}.read"]
    assert doc["executed_outside"]["complete"] is True
    # The lineage of "total" never started table, yet its value came from table.
    assert change_effect(doc, "total", f"{name}.table", body_only=True) == "possibly_affected"


@NEEDS_MONITORING
def test_change_effect_has_three_outcomes(mod: ModuleType) -> None:
    doc = traced_run(mod)
    n = prefix(mod)
    assert change_effect(doc, "y", f"{n}.leaf", body_only=True) == "possibly_affected"
    assert change_effect(doc, "y", f"{n}.leaf", body_only=False) == "possibly_affected"
    assert change_effect(doc, "y", f"{n}.unused", body_only=True) == "shown_unaffected"
    assert change_effect(doc, "y", f"{n}.unused", body_only=False) == "undetermined"
    incomplete = traced_run(mod)
    operations(incomplete)["t.x.a"]["executed"]["complete"] = False
    assert change_effect(incomplete, "y", f"{n}.unused", body_only=True) == "undetermined"
    assert change_effect(incomplete, "y", f"{n}.leaf", body_only=True) == "possibly_affected"


@NEEDS_MONITORING
def test_change_effect_counts_functions_nested_in_the_symbol(mod: ModuleType) -> None:
    with new_session(prefix(mod)) as s:
        add = mod.make_adder(1)  # created outside; only its closure runs inside
        x = s.input(1)
        s.output("y", s.apply("t.x.a", add, (x,)))
    doc = checked(s)
    n = prefix(mod)
    assert operations(doc)["t.x.a"]["executed"]["functions"] == [f"{n}.make_adder.<locals>.add"]
    assert f"{n}.make_adder" in doc["executed_outside"]["functions"]
    doc["executed_outside"]["functions"] = []  # as if the closure had been made before the run
    assert change_effect(doc, "y", f"{n}.make_adder", body_only=True) == "possibly_affected"
    assert change_effect(doc, "y", f"{n}.make", body_only=True) == "shown_unaffected"
    assert change_effect(doc, "y", f"{n}.Box", body_only=True) == "shown_unaffected"
