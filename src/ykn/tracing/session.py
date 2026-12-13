"""Opt-in scientific session: explicit operations over immutable value handles (P4.1).

Specification: provenance/05_tracing.md. Tracing is off unless a session is
opened; nothing here wraps functions or records ordinary Python, and the
interpreter is hooked only with ``observe_calls=True`` (below). A
computation is recorded only as far as it is written through the session::

    with ScientificSession(catalog) as s:
        x0 = s.input(initial_state, semantic="orbit.state.eci")
        x_final = s.apply("example.orbit.propagate", propagate, inputs=(x0,))
        energy = s.apply("example.orbit.specific_energy", energy_fn, inputs=(x0,))
        s.output("final_state", x_final)
        s.output("initial_energy", energy)
    report = s.report(output="initial_energy")

Rules the session keeps:

* A data dependency arises only from a handle passed in ``inputs`` (or read
  inside the operation through :attr:`ValueHandle.value`, recorded as an
  implicit read). Equal scalars and ``id(obj)`` never create one.
* ``params`` are constants: recorded by name and digest, never as edges. A
  handle in ``params`` is refused. A callable among the parameters or inputs
  is an untraced callback and is recorded as an ``opaque_call`` boundary.
* A multi-output operation may declare, per output, which inputs it depends
  on (``depends``); undeclared, every output depends on every input.
* Control dependencies are explicit: ``control=`` on one call, or a
  ``with s.branch(handle) as value:`` block for every event inside it.
* Reading :attr:`ValueHandle.value` outside any recorded operation hands the
  value to unrecorded Python. The first such read is recorded as an
  ``unrecorded_read`` boundary; a branch value is treated the same way when
  its block ends. ``bool(handle)`` raises, so ``if handle:`` cannot slip by.
* In-place updates are seen when the value has a fingerprint
  (:mod:`ykn.tracing.fingerprint`): an input changed by an operation, or
  changed between operations, is recorded as an ``in_place_update``
  boundary. An input of an operation that has no fingerprint (an object
  the encoder cannot read, or a container holding one) is recorded as an
  ``unfingerprinted_input`` boundary, since an update of it cannot be
  seen. An output that shares a mutable object with an input (the input
  itself, or an object reached through containers and attributes; a
  bounded search, :func:`ykn.tracing.fingerprint.mutable_parts`), when
  either value has no fingerprint (or mutation checks are off), is
  recorded as an ``alias`` boundary: an update through one handle could
  then go unseen. Other hidden effects (views, global state, hidden file
  or network reads, randomness) are recorded with
  :meth:`ScientificSession.boundary`; an effect nothing records (a
  declared-pure method that writes global state) is outside the trace, and
  the lineage report lists each purity declaration it relies on as an
  assumption.
* An operation whose method the catalog does not declare pure
  (``capabilities.pure: true``, SSS-API-003) may read hidden state; the
  lineage of any output that rests on it is labelled incomplete.
* Raw values are stored only on request (``store_raw``); a ``sensitive``
  value keeps neither raw value nor digest.
* The session context, the stack of running operations and the branch
  stack are :mod:`contextvars` values, isolated per thread and per asyncio
  task. A handle of another session raises ``SE5002``.
* Events are numbered in the order they end; an operation's nested events
  (recursive or re-entrant calls) come before it and name it as ``parent``.
  Every call is its own event, so the graph stays acyclic.
* ``observe_calls=True`` (needs a catalog) installs a profile hook on the
  current thread while each operation runs and records, as the operation's
  ``observed`` list, every catalog method whose implementation symbol
  (``module.qualname``) was called inside it without going through the
  session, with that method's citations. The lineage report counts them as
  methods and known sources of the operation's outputs. Calls in other
  threads, in C code or through native callbacks are not seen; observation
  does not make a trace complete, it only names the hidden library calls.
* A run that ends with an exception or an interrupt is recorded with that
  status; one that reaches ``max_events`` is marked ``truncated`` and stops
  recording (an output declared after that raises ``SE5001``).
"""

from __future__ import annotations

import json
import math
import re
import secrets
import sys
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Final

from ykn._core.errors import IncompleteTrace, SchemaError
from ykn._core.identifiers import IdKind, is_valid
from ykn.catalog.build import Catalog
from ykn.tracing.events import (
    BOUNDARY_KINDS,
    CHECKS,
    MAX_SEQ,
    SCHEMA_VERSION,
    event_id,
    value_id,
)
from ykn.tracing.fingerprint import fingerprint, is_immutable, mutable_parts, type_name
from ykn.tracing.lineage import lineage_report
from ykn.tracing.runs import save_run

__all__ = [
    "DEFAULT_MAX_EVENTS",
    "PRODUCER",
    "ScientificSession",
    "TraceStateError",
    "ValueHandle",
    "current_session",
]

#: Default largest number of events of one run.
DEFAULT_MAX_EVENTS: Final = 100_000
#: The ``producer`` of every run document written by this module.
PRODUCER: Final = "ykn-tracing/1"

_SEMANTIC: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){0,7}")
_OUTPUT_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_PARAM_NAME: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
_REFERENCE_ID: Final = re.compile(r"REF-[A-Z0-9]+(-[A-Z0-9]+)*")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_RUN_ID: Final = re.compile(r"RUN-[0-9a-f]{16}")
#: Boundary kinds only the session itself records.
_AUTOMATIC: Final = ("unrecorded_read", "unfingerprinted_input")


class TraceStateError(RuntimeError):
    """The session is used outside its ``with`` block or after it ended."""


class _Frame:
    """A running operation: what its body may read and the events nested in it."""

    __slots__ = ("children", "declared", "implicit", "observed", "session_id")

    def __init__(self, session_id: str, declared: set[str]) -> None:
        self.session_id = session_id
        self.declared = declared  # value ids passed as inputs or control
        self.implicit: list[str] = []
        # Nested events and whether each also names this operation (a boundary).
        self.children: list[tuple[dict[str, Any], bool]] = []
        # Catalog methods whose implementation ran inside (observe_calls only).
        self.observed: dict[str, None] = {}


_SESSION: ContextVar[ScientificSession | None] = ContextVar("ykn_trace_session", default=None)
_FRAMES: ContextVar[tuple[_Frame, ...]] = ContextVar("ykn_trace_frames", default=())
_CONTROL: ContextVar[tuple[tuple[str, str], ...]] = ContextVar("ykn_trace_control", default=())


def current_session() -> ScientificSession | None:
    """The session open in this thread or task, or ``None`` (tracing off)."""
    return _SESSION.get()


class ValueHandle:
    """An immutable reference to a value recorded in one session.

    The handle carries the ``value_id``, the semantic tag and the recorded
    digest; its ``repr`` never shows the value. Handles compare by session
    and ``value_id``, never by the values they hold.
    """

    __slots__ = (
        "_fingerprint",
        "_session",
        "_value",
        "digest",
        "semantic",
        "session_id",
        "value_id",
    )

    _fingerprint: str | None
    _session: ScientificSession
    _value: Any
    digest: str | None
    semantic: str | None
    session_id: str
    value_id: str

    def __init__(
        self,
        session: ScientificSession,
        vid: str,
        value: Any,
        semantic: str | None,
        digest: str | None,
        fp: str | None,
    ) -> None:
        set_ = object.__setattr__
        set_(self, "_session", session)
        set_(self, "_value", value)
        set_(self, "_fingerprint", fp)
        set_(self, "value_id", vid)
        set_(self, "semantic", semantic)
        set_(self, "digest", digest)
        set_(self, "session_id", session.run_id)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a ValueHandle is immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a ValueHandle is immutable")

    @property
    def value(self) -> Any:
        """The value. Read outside a recorded operation, it is an ``unrecorded_read``."""
        return self._session._read(self)

    def __repr__(self) -> str:
        return f"ValueHandle({self.value_id}, semantic={self.semantic!r}, run={self.session_id})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ValueHandle):
            return NotImplemented
        return (self.session_id, self.value_id) == (other.session_id, other.value_id)

    def __hash__(self) -> int:
        return hash((self.session_id, self.value_id))

    def __bool__(self) -> bool:
        raise TypeError(
            "a ValueHandle has no truth value; branch with 'with session.branch(handle)'"
        )

    def __reduce_ex__(self, protocol: object) -> Any:
        raise TypeError("a ValueHandle belongs to one session and is not serialized")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _json_raw(value: Any, depth: int = 0) -> Any:
    """``value`` as JSON data for an explicitly requested raw record, or ``TypeError``."""
    if depth > 64:
        raise TypeError("raw value nested too deeply")
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TypeError("a raw value cannot hold NaN or infinity")
        return value
    if isinstance(value, list | tuple):
        return [_json_raw(item, depth + 1) for item in value]
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return {key: _json_raw(item, depth + 1) for key, item in value.items()}
    raise TypeError(f"a raw value of type {type_name(value)} cannot be stored as JSON")


def _check_semantic(semantic: object) -> str | None:
    if semantic is None:
        return None
    if not isinstance(semantic, str) or len(semantic) > 128 or not _SEMANTIC.fullmatch(semantic):
        raise ValueError(
            f"semantic must be a dotted lower-case tag such as 'orbit.state.eci': {semantic!r}"
        )
    return semantic


class ScientificSession:
    """A recorded run of explicit operations (module notes).

    ``catalog`` (a :class:`ykn.catalog.build.Catalog`, optional) links each
    operation to its method: purity declaration, citations and, when the
    function's ``module.qualname`` is one of the method's implementation
    symbols, that implementation. ``clock`` returns the timestamps written
    (``None`` for none); ``run_id`` (``RUN-`` and 16 hexadecimal digits) is
    random unless given. ``persist_to`` names a runs directory the run is
    written to, atomically, when the block ends.
    """

    def __init__(
        self,
        catalog: Catalog | None = None,
        *,
        label: str | None = None,
        run_id: str | None = None,
        clock: Callable[[], str | None] | None = None,
        persist_to: str | Path | None = None,
        max_events: int = DEFAULT_MAX_EVENTS,
        check_mutation: bool = True,
        store_raw: bool = False,
        observe_calls: bool = False,
    ) -> None:
        if catalog is not None and not isinstance(catalog, Catalog):
            raise TypeError("catalog must be a ykn.catalog.build.Catalog or None")
        if run_id is None:
            run_id = "RUN-" + secrets.token_hex(8)
        if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
            raise ValueError(f"run_id must be 'RUN-' and 16 hexadecimal digits: {run_id!r}")
        if label is not None and (not isinstance(label, str) or len(label) > 200):
            raise ValueError("label must be a string of at most 200 characters")
        if not isinstance(max_events, int) or not 1 <= max_events <= MAX_SEQ:
            raise ValueError(f"max_events must be an integer from 1 to {MAX_SEQ}")
        self.run_id: str = run_id
        self.label = label
        self._catalog = catalog
        self._clock: Callable[[], str | None] = _utc_now if clock is None else clock
        self._persist_to = None if persist_to is None else Path(persist_to)
        self._max_events = max_events
        self._check_mutation = bool(check_mutation)
        self._store_raw = bool(store_raw)
        self._observe: dict[str, str] = {}
        self._observe_names: frozenset[str] = frozenset()
        self._monitor: int | None = None
        if observe_calls:
            if catalog is None:
                raise ValueError("observe_calls needs a catalog to recognise methods")
            for entry in catalog.methods():
                found = entry.get("spec")
                spec: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
                for item in spec.get("implementations") or []:
                    symbol = item.get("symbol") if isinstance(item, Mapping) else None
                    if isinstance(symbol, str):
                        self._observe.setdefault(symbol, str(entry.get("method_id")))
            self._observe_names = frozenset(s.rpartition(".")[2] for s in self._observe)
        self._lock = threading.RLock()
        self._events: list[dict[str, Any]] = []
        self._open_ops = 0
        self._values = 0
        self._truncated = False
        self._escaped: set[str] = set()
        self._recorded: set[str] = set()  # value ids whose generating event is stored
        self._status = "new"
        self._started_at: str | None = None
        self._ended_at: str | None = None
        self._token: Token[ScientificSession | None] | None = None
        self.saved_path: Path | None = None

    # --- lifecycle ---------------------------------------------------------------------

    def __enter__(self) -> ScientificSession:
        if self._status != "new":
            raise TraceStateError("a session is entered once; open a new one")
        self._status = "open"
        self._started_at = self._clock()
        self._token = _SESSION.set(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        with self._lock:
            if exc is None:
                self._status = "completed"
            elif isinstance(exc, Exception):
                self._status = "error"
            else:
                self._status = "interrupted"
            self._ended_at = self._clock()
        self._release_monitor()
        if self._token is not None:
            # Exited from another context: leave that context alone.
            with suppress(ValueError):
                _SESSION.reset(self._token)
            self._token = None
        if self._persist_to is not None:
            self.saved_path = save_run(self.document(), self._persist_to)

    @property
    def status(self) -> str:
        """``new``, ``open``, ``completed``, ``error`` or ``interrupted``."""
        return self._status

    @property
    def truncated(self) -> bool:
        return self._truncated

    def _require_open(self) -> None:
        if self._status != "open":
            raise TraceStateError(f"the session is {self._status}; record inside its 'with' block")

    # --- recording primitives ----------------------------------------------------------------

    def _frame(self) -> _Frame | None:
        for frame in reversed(_FRAMES.get()):
            if frame.session_id == self.run_id:
                return frame
        return None

    def _branch_control(self) -> list[str]:
        return [vid for sid, vid in _CONTROL.get() if sid == self.run_id]

    def _own(self, handle: object, what: str) -> ValueHandle:
        if not isinstance(handle, ValueHandle):
            raise TypeError(f"{what} must be a ValueHandle, not {type_name(handle)}")
        if handle._session is not self:
            raise IncompleteTrace(
                f"{handle.value_id} belongs to run {handle.session_id}, not {self.run_id}",
                code="SE5002",
            )
        return handle

    def _new_value_id(self) -> str:
        with self._lock:
            self._values += 1
            return value_id(self._values)

    def _append(self, event: dict[str, Any], *, completion: bool = False) -> bool:
        """Number and store ``event``; ``False`` when the run is truncated."""
        with self._lock:
            if completion:
                self._open_ops -= 1
            elif self._truncated or len(self._events) + self._open_ops >= self._max_events:
                self._truncated = True
                return False
            if event["kind"] == "operation":
                # A value read inside the body after truncation was never recorded.
                event["implicit_reads"] = [
                    v for v in event["implicit_reads"] if v in self._recorded
                ]
                self._recorded.update(item["value_id"] for item in event["outputs"])
            elif event["kind"] == "input":
                self._recorded.add(event["value"]["value_id"])
            seq = len(self._events)
            event["seq"] = seq
            event["event_id"] = event_id(seq)
            self._events.append(event)
        return True

    def _admit_operation(self) -> bool:
        with self._lock:
            if self._truncated or len(self._events) + self._open_ops + 1 > self._max_events:
                self._truncated = True
                return False
            self._open_ops += 1
            return True

    def _event(self, kind: str, *, names_operation: bool = False, **fields: Any) -> dict[str, Any]:
        frame = self._frame()
        event: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "kind": kind,
            "seq": -1,
            "event_id": "",
            "parent": None,
            **fields,
        }
        if frame is not None:
            frame.children.append((event, names_operation))  # the parent id comes at its end
        return event

    def _value_record(
        self, value: Any, semantic: str | None, sensitive: bool, store_raw: bool | None
    ) -> tuple[dict[str, Any], str | None]:
        fp = fingerprint(value)
        raw = None
        if (self._store_raw if store_raw is None else store_raw) and not sensitive:
            raw = {"json": _json_raw(value)}
        record = {
            "value_id": self._new_value_id(),
            "semantic": semantic,
            "type": type_name(value),
            "digest": None if sensitive else fp,
            "sensitive": bool(sensitive),
            "raw": raw,
        }
        return record, fp

    def _boundary(
        self, kind: str, values: Sequence[str], detail: str, operation: str | None = None
    ) -> None:
        event = self._event(
            "boundary",
            boundary=kind,
            values=list(dict.fromkeys(values)),
            operation=operation,
            detail=detail[:300],
        )
        self._append(event)

    def _read(self, handle: ValueHandle) -> Any:
        if self._status != "open":
            return handle._value  # the run has ended: later reads change nothing recorded
        frame = self._frame()
        if frame is not None:
            if handle.value_id not in frame.declared and handle.value_id not in frame.implicit:
                frame.implicit.append(handle.value_id)
            return handle._value
        self._escape(handle, "read by Python outside any recorded operation")
        return handle._value

    def _escape(self, handle: ValueHandle, detail: str) -> None:
        with self._lock:
            if handle.value_id in self._escaped:
                return
            self._escaped.add(handle.value_id)
        self._boundary("unrecorded_read", [handle.value_id], f"{handle.value_id} {detail}")

    def _refresh(self, handle: ValueHandle, now: str | None, detail: str, op: str | None) -> None:
        """Record an in-place update when the fingerprint of ``handle`` changed."""
        if handle._fingerprint is not None and now != handle._fingerprint:
            object.__setattr__(handle, "_fingerprint", now)
            self._boundary("in_place_update", [handle.value_id], f"{handle.value_id} {detail}", op)

    # --- public recording API -------------------------------------------------------------------

    def input(
        self,
        value: Any,
        *,
        semantic: str | None = None,
        sensitive: bool = False,
        store_raw: bool | None = None,
    ) -> ValueHandle:
        """Record ``value`` as an input of the run and return its handle."""
        self._require_open()
        if isinstance(value, ValueHandle):
            raise TypeError("the value is already a handle; pass it to apply() directly")
        semantic = _check_semantic(semantic)
        record, fp = self._value_record(value, semantic, sensitive, store_raw)
        control = list(dict.fromkeys(self._branch_control()))
        self._append(self._event("input", control=control, value=record))
        return ValueHandle(self, record["value_id"], value, semantic, record["digest"], fp)

    def apply(
        self,
        method_id: str,
        fn: Callable[..., Any],
        inputs: Sequence[ValueHandle] = (),
        *,
        params: Mapping[str, Any] | None = None,
        outputs: Sequence[str] | None = None,
        depends: Mapping[str, Sequence[int]] | None = None,
        semantic: str | Mapping[str, str] | None = None,
        control: Sequence[ValueHandle] = (),
        checks: Mapping[str, str] | None = None,
        opaque: bool = False,
        unknown_dependencies: Sequence[str] = (),
        sensitive: bool = False,
        store_raw: bool | None = None,
    ) -> Any:
        """Run ``fn(*input values, **params)`` as one recorded operation of ``method_id``.

        Returns one handle, or a tuple of handles when ``outputs`` names
        several outputs (``fn`` then returns a sequence of that length).
        """
        self._require_open()
        plan = self._plan(
            method_id,
            fn,
            inputs,
            params,
            outputs,
            depends,
            semantic,
            control,
            checks,
            unknown_dependencies,
        )
        if not isinstance(opaque, bool):
            raise TypeError("opaque must be a bool")
        plan["opaque"] = opaque
        handles: list[ValueHandle] = plan["inputs"]
        kwargs: dict[str, Any] = plan["params"]
        admitted = self._admit_operation()
        own_control = list(
            dict.fromkeys([h.value_id for h in plan["control"]] + self._branch_control())
        )
        plan["own_control"] = own_control
        if self._check_mutation:
            for handle in handles:
                self._refresh(
                    handle,
                    fingerprint(handle._value),
                    "changed outside any recorded operation",
                    None,
                )
        before = [h._fingerprint for h in handles]
        frame = _Frame(self.run_id, {h.value_id for h in handles} | set(own_control))
        started = self._clock()
        token = _FRAMES.set((*_FRAMES.get(), frame))
        hooked = bool(self._observe) and not self._monitoring()
        previous = sys.getprofile() if hooked else None
        if hooked:
            sys.setprofile(self._profiler(frame, previous))
        try:
            result = fn(*[h._value for h in handles], **kwargs)
        except BaseException as exc:
            if hooked:
                sys.setprofile(previous)
            _FRAMES.reset(token)
            status = "error" if isinstance(exc, Exception) else "interrupted"
            self._finish(plan, frame, admitted, status, type(exc).__qualname__, started, [], [])
            raise
        if hooked:
            sys.setprofile(previous)
        _FRAMES.reset(token)
        names: list[str | None] = list(plan["outputs"]) if plan["outputs"] is not None else [None]
        if plan["outputs"] is not None:
            if not isinstance(result, tuple | list) or len(result) != len(names):
                self._finish(plan, frame, admitted, "error", "TypeError", started, [], [])
                raise TypeError(
                    f"{method_id}: expected a sequence of {len(names)} outputs from the function"
                )
            values = list(result)
        else:
            values = [result]
        records: list[dict[str, Any]] = []
        out_handles: list[ValueHandle] = []
        all_inputs = [h.value_id for h in handles]
        for name, value in zip(names, values, strict=True):
            sem = plan["semantic"].get(name) if name is not None else plan["semantic"].get("")
            record, fp = self._value_record(value, sem, sensitive, store_raw)
            if name is not None and name in plan["depends"]:
                deps = list(dict.fromkeys(all_inputs[i] for i in plan["depends"][name]))
            else:
                deps = list(dict.fromkeys(all_inputs))
            records.append({**record, "name": name, "depends_on": deps})
            out_handles.append(
                ValueHandle(self, record["value_id"], value, sem, record["digest"], fp)
            )
        op_id = self._finish(plan, frame, admitted, "ok", None, started, records, values)
        if self._check_mutation:
            for handle, prior in zip(handles, before, strict=True):
                now = fingerprint(handle._value)
                if prior is not None and now != prior:
                    object.__setattr__(handle, "_fingerprint", prior)
                    self._refresh(handle, now, f"updated in place by {method_id}", op_id)
        aliased = self._aliases(method_id, handles, out_handles, values, op_id)
        seen: set[str] = set()
        for handle in handles:
            vid = handle.value_id
            if vid in seen or vid in aliased or handle._fingerprint is not None:
                continue
            seen.add(vid)
            if callable(handle._value) or is_immutable(handle._value):
                continue  # a callable is an opaque_call; an immutable value cannot change
            self._boundary(
                "unfingerprinted_input",
                [vid],
                f"{vid} ({type_name(handle._value)}) has no fingerprint: an in-place update "
                f"by {method_id} or through a shared reference cannot be seen",
                op_id,
            )
        return tuple(out_handles) if plan["outputs"] is not None else out_handles[0]

    def _aliases(
        self,
        method_id: str,
        handles: Sequence[ValueHandle],
        out_handles: Sequence[ValueHandle],
        values: Sequence[Any],
        op_id: str | None,
    ) -> set[str]:
        """Record an ``alias`` boundary for each output sharing a mutable object with an input.

        A pair whose two values both have fingerprints that are checked needs
        no alias event: a later in-place update through either handle is seen
        at the next use. Otherwise the output may be the input object itself
        or hold it (or a part of it) inside a container or an attribute; the
        search is bounded (:func:`ykn.tracing.fingerprint.mutable_parts`) and
        a search that stops early counts as a possible alias. Returns the
        input value ids named by an alias boundary.
        """
        aliased: set[str] = set()
        parts: dict[str, tuple[set[int], bool]] = {}
        for out_handle, value in zip(out_handles, values, strict=True):
            if is_immutable(value):
                continue
            out_parts: tuple[set[int], bool] | None = None
            for handle in handles:
                watched = (
                    self._check_mutation
                    and handle._fingerprint is not None
                    and out_handle._fingerprint is not None
                )
                if watched or is_immutable(handle._value):
                    continue
                if value is handle._value:
                    detail = f"is the same object as {handle.value_id}"
                else:
                    if out_parts is None:
                        out_parts = mutable_parts(value)
                    if handle.value_id not in parts:
                        parts[handle.value_id] = mutable_parts(handle._value)
                    out_set, out_all = out_parts
                    in_set, in_all = parts[handle.value_id]
                    if not out_set.isdisjoint(in_set):
                        detail = f"holds a mutable object of {handle.value_id}"
                    elif (out_all and not out_set) or (in_all and not in_set):
                        continue  # one side holds no mutable object at all
                    elif out_all and in_all:
                        continue
                    else:
                        detail = (
                            f"may hold a mutable object of {handle.value_id} "
                            "(the search for shared objects reached its limit)"
                        )
                aliased.add(handle.value_id)
                self._boundary(
                    "alias",
                    [handle.value_id, out_handle.value_id],
                    f"{out_handle.value_id} {detail} ({method_id})",
                    op_id,
                )
        return aliased

    def _plan(
        self,
        method_id: str,
        fn: Callable[..., Any],
        inputs: Sequence[ValueHandle],
        params: Mapping[str, Any] | None,
        outputs: Sequence[str] | None,
        depends: Mapping[str, Sequence[int]] | None,
        semantic: str | Mapping[str, str] | None,
        control: Sequence[ValueHandle],
        checks: Mapping[str, str] | None,
        unknown_dependencies: Sequence[str],
    ) -> dict[str, Any]:
        """Validate every argument of :meth:`apply` before anything runs."""
        if (
            not isinstance(method_id, str)
            or len(method_id) > 128
            or not is_valid(IdKind.METHOD_ID, method_id)
        ):
            raise SchemaError(f"invalid method_id: {method_id!r}")
        if not callable(fn):
            raise TypeError("fn must be callable")
        if isinstance(inputs, ValueHandle) or not isinstance(inputs, Sequence):
            raise TypeError("inputs must be a sequence of ValueHandle")
        handles = [self._own(h, "every input") for h in inputs]
        if len(handles) > 256:
            raise ValueError("at most 256 inputs")
        if isinstance(control, ValueHandle) or not isinstance(control, Sequence):
            raise TypeError("control must be a sequence of ValueHandle")
        control_handles = [self._own(h, "every control value") for h in control]
        kwargs: dict[str, Any] = {}
        if params is not None:
            if not isinstance(params, Mapping):
                raise TypeError("params must be a mapping of names to constants")
            if len(params) > 64:
                raise ValueError("at most 64 params")
            for name, value in params.items():
                if not isinstance(name, str) or not _PARAM_NAME.fullmatch(name):
                    raise ValueError(f"invalid parameter name {name!r}")
                if isinstance(value, ValueHandle):
                    raise TypeError(f"param {name!r} is a handle; pass it in inputs")
                kwargs[name] = value
        names: list[str] | None = None
        if outputs is not None:
            if isinstance(outputs, str) or not isinstance(outputs, Sequence):
                raise TypeError("outputs must be a sequence of output names")
            names = list(outputs)
            if not 1 <= len(names) <= 64 or len(set(names)) != len(names):
                raise ValueError("outputs must name 1 to 64 distinct outputs")
            for name in names:
                if not isinstance(name, str) or not _OUTPUT_NAME.fullmatch(name):
                    raise ValueError(f"invalid output name {name!r}")
        mapping: dict[str, list[int]] = {}
        if depends is not None:
            if names is None:
                raise ValueError("depends needs named outputs")
            for name, indices in depends.items():
                if name not in names:
                    raise ValueError(f"depends names an unknown output {name!r}")
                if isinstance(indices, str | bytes) or not isinstance(indices, Sequence):
                    raise TypeError("depends maps an output to a sequence of input indices")
                for index in indices:
                    if not isinstance(index, int) or isinstance(index, bool):
                        raise TypeError("input indices are integers")
                    if not 0 <= index < len(handles):
                        raise ValueError(f"input index {index} out of range for {name!r}")
                mapping[name] = list(indices)
        sem: dict[str, str | None] = {}
        if isinstance(semantic, Mapping):
            if names is None:
                raise ValueError("a semantic mapping needs named outputs")
            for name, tag in semantic.items():
                if name not in names:
                    raise ValueError(f"semantic names an unknown output {name!r}")
                sem[name] = _check_semantic(tag)
        elif semantic is not None:
            one = _check_semantic(semantic)
            for name in names or [""]:
                sem[name] = one
        checked: dict[str, str] = {}
        for cid, result in (checks or {}).items():
            if not is_valid(IdKind.CONDITION_ID, cid) or len(cid) > 128:
                raise ValueError(f"invalid condition id {cid!r}")
            if result not in CHECKS:
                raise ValueError(f"check result must be one of {list(CHECKS)}, not {result!r}")
            checked[cid] = result
        unknown = list(unknown_dependencies)
        if len(unknown) > 32 or not all(isinstance(u, str) and 0 < len(u) <= 200 for u in unknown):
            raise ValueError("unknown_dependencies: at most 32 strings of 1 to 200 characters")
        return {
            "method_id": method_id,
            "fn": fn,
            "inputs": handles,
            "control": control_handles,
            "params": kwargs,
            "outputs": names,
            "depends": mapping,
            "semantic": sem,
            "checks": checked,
            "unknown": unknown,
        }

    def _monitoring(self) -> bool:
        """Observe through ``sys.monitoring`` (Python 3.12+); ``False`` to use a profile hook.

        A ``PY_START`` callback names the started function; a code object that
        is not a catalog implementation is disabled at its first call, so the
        steady cost is one callback per call of a catalogued function. The
        tool id is held from the first operation until the session ends.
        """
        if self._monitor is not None:
            return True
        monitoring = getattr(sys, "monitoring", None)
        if monitoring is None:
            return False
        for tool in (3, 4):
            try:
                monitoring.use_tool_id(tool, "ykn-observe")
            except ValueError:
                continue
            break
        else:
            return False  # both free ids taken: fall back to a profile hook
        symbols, names, run_id = self._observe, self._observe_names, self.run_id
        disable = monitoring.DISABLE

        def started(code: Any, offset: int) -> Any:
            if code.co_name not in names:
                return disable
            module = sys._getframe(1).f_globals.get("__name__", "")
            method = symbols.get(f"{module}.{code.co_qualname}")
            if method is None:
                return disable
            for running in _FRAMES.get():
                if running.session_id == run_id:
                    running.observed.setdefault(method, None)
            return None

        monitoring.restart_events()  # code disabled by an earlier session is seen again
        monitoring.register_callback(tool, monitoring.events.PY_START, started)
        monitoring.set_events(tool, monitoring.events.PY_START)
        self._monitor = tool
        return True

    def _release_monitor(self) -> None:
        monitoring = getattr(sys, "monitoring", None)
        if self._monitor is None or monitoring is None:
            return
        monitoring.set_events(self._monitor, 0)
        monitoring.register_callback(self._monitor, monitoring.events.PY_START, None)
        monitoring.free_tool_id(self._monitor)
        self._monitor = None

    def _profiler(self, frame: _Frame, previous: Any) -> Callable[[Any, str, Any], None]:
        """A profile hook that notes catalog implementations called inside one operation.

        Only Python functions on the current thread are seen; a call made in
        another thread, in C code or through a native callback is not.
        """
        symbols = self._observe
        seen = frame.observed

        def hook(py_frame: Any, event: str, arg: Any) -> None:
            if event == "call":
                code = py_frame.f_code
                name = getattr(code, "co_qualname", code.co_name)
                method = symbols.get(f"{py_frame.f_globals.get('__name__', '')}.{name}")
                if method is not None:
                    seen.setdefault(method, None)
            if previous is not None:
                previous(py_frame, event, arg)

        return hook

    def _observed(self, method_id: str, frame: _Frame) -> list[dict[str, Any]]:
        recorded = {
            child.get("method_id") for child, _ in frame.children if child["kind"] == "operation"
        }
        out: list[dict[str, Any]] = []
        for other in sorted(frame.observed):
            if other == method_id or other in recorded or len(out) == 64:
                continue
            out.append(
                {
                    "method_id": other[:200],
                    "citations": self._catalog_link(other, None)["citations"],
                }
            )
        return out

    def _catalog_link(self, method_id: str, fn: Callable[..., Any] | None) -> dict[str, Any]:
        if self._catalog is None:
            return {"catalog_status": "no_catalog", "implementation": None, "citations": []}
        entry = self._catalog.method(method_id)
        if entry is None:
            return {"catalog_status": "not_in_catalog", "implementation": None, "citations": []}
        found = entry.get("spec")
        spec: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
        capabilities = spec.get("capabilities")
        pure = isinstance(capabilities, Mapping) and capabilities.get("pure") is True
        symbol = f"{getattr(fn, '__module__', '')}.{getattr(fn, '__qualname__', '')}"
        implementation = None
        for item in spec.get("implementations") or []:
            if isinstance(item, Mapping) and item.get("symbol") == symbol:
                digest = item.get("source_digest")
                backend = item.get("backend")
                implementation = {
                    "symbol": symbol[:300],
                    "backend": backend[:64] if isinstance(backend, str) else None,
                    "source_digest": digest
                    if isinstance(digest, str) and _DIGEST.fullmatch(digest)
                    else None,
                }
                break
        citations = []
        for item in spec.get("citations") or []:
            if not isinstance(item, Mapping):
                continue
            ref = item.get("reference_id")
            loc = item.get("locator")
            if isinstance(ref, str) and len(ref) <= 120 and _REFERENCE_ID.fullmatch(ref):
                citations.append(
                    {"reference_id": ref, "locator": loc[:200] if isinstance(loc, str) else None}
                )
        return {
            "catalog_status": "declared_pure" if pure else "purity_undeclared",
            "implementation": implementation,
            "citations": citations[:64],
        }

    def _finish(
        self,
        plan: Mapping[str, Any],
        frame: _Frame,
        admitted: bool,
        status: str,
        error: str | None,
        started: str | None,
        records: list[dict[str, Any]],
        values: list[Any],
    ) -> str | None:
        """Store the operation event and its automatic boundaries; return its id."""
        handles: list[ValueHandle] = plan["inputs"]
        kwargs: Mapping[str, Any] = plan["params"]
        own_control: list[str] = plan["own_control"]
        event: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "kind": "operation",
            "seq": -1,
            "event_id": "",
            "parent": None,
            "method_id": plan["method_id"],
            **self._catalog_link(plan["method_id"], plan["fn"]),
            "status": status,
            "inputs": [h.value_id for h in handles],
            "control": own_control,
            "implicit_reads": list(frame.implicit),
            "params": {
                "names": sorted(kwargs),
                "digest": fingerprint(dict(kwargs)) if kwargs else None,
            },
            "checks": dict(plan["checks"]),
            "opaque": bool(plan["unknown"]) or bool(plan.get("opaque")),
            "unknown_dependencies": list(plan["unknown"]),
            "outputs": records,
            **({"observed": self._observed(plan["method_id"], frame)} if self._observe else {}),
            "error": None if error is None else {"type": error[:200]},
            "started_at": started,
            "ended_at": self._clock(),
        }
        outer = self._frame()  # the frame of this operation is already popped
        if outer is not None:
            outer.children.append((event, False))
        if not admitted:
            return None
        self._append(event, completion=True)
        for child, names_operation in frame.children:
            child["parent"] = event["event_id"]
            if names_operation:
                child["operation"] = event["event_id"]
        op_id: str = event["event_id"]
        for name, value in sorted(kwargs.items()):
            if callable(value):
                self._boundary(
                    "opaque_call",
                    [],
                    f"parameter {name!r} of {plan['method_id']} is an untraced callable",
                    op_id,
                )
        for handle in handles:
            if callable(handle._value):
                self._boundary(
                    "opaque_call",
                    [handle.value_id],
                    f"input {handle.value_id} of {plan['method_id']} is an untraced callable",
                    op_id,
                )
        return op_id

    def output(self, name: str, handle: ValueHandle) -> None:
        """Declare ``handle`` as the run's output ``name`` (an output gate)."""
        self._require_open()
        if not isinstance(name, str) or not _OUTPUT_NAME.fullmatch(name):
            raise ValueError(f"invalid output name {name!r}")
        handle = self._own(handle, "the output")
        if self._check_mutation:
            self._refresh(
                handle, fingerprint(handle._value), "changed before it was declared an output", None
            )
        with self._lock:
            taken = any(e["kind"] == "output" and e["name"] == name for e in self._events)
        if taken:
            raise ValueError(f"output {name!r} is already declared")
        if not self._append(self._event("output", name=name, value_id=handle.value_id)):
            raise IncompleteTrace(
                f"the trace was truncated at {self._max_events} events; "
                f"output {name!r} is not recorded"
            )

    def boundary(self, kind: str, *, values: Sequence[ValueHandle] = (), detail: str) -> None:
        """Record an explicit boundary event (provenance/05_tracing.md).

        ``kind`` is one of ``view``, ``alias``, ``global_state``,
        ``hidden_file_read``, ``network_read``, ``randomness``,
        ``opaque_call`` or ``in_place_update`` (``unrecorded_read`` and
        ``unfingerprinted_input`` are recorded by the session itself). Inside an operation the
        boundary belongs to that operation.
        """
        self._require_open()
        if kind not in BOUNDARY_KINDS or kind in _AUTOMATIC:
            allowed = [k for k in BOUNDARY_KINDS if k not in _AUTOMATIC]
            raise ValueError(f"boundary kind must be one of {allowed}, not {kind!r}")
        if not isinstance(detail, str) or not 0 < len(detail) <= 300:
            raise ValueError("detail must be a string of 1 to 300 characters")
        ids = [self._own(h, "every boundary value").value_id for h in values]
        event = self._event(
            "boundary",
            names_operation=True,
            boundary=kind,
            values=list(dict.fromkeys(ids)),
            operation=None,
            detail=detail,
        )
        self._append(event)

    def read(self, handle: ValueHandle) -> Any:
        """The value of ``handle`` (same as :attr:`ValueHandle.value`)."""
        return self._own(handle, "the handle").value

    @contextmanager
    def branch(self, handle: ValueHandle) -> Iterator[Any]:
        """A block whose events control-depend on ``handle``; yields its value.

        When the block ends outside any operation, the value is still in
        Python's hands, so it counts as an ``unrecorded_read`` from then on.
        """
        self._require_open()
        handle = self._own(handle, "the branch value")
        frame = self._frame()
        if (
            frame is not None
            and handle.value_id not in frame.declared
            and handle.value_id not in frame.implicit
        ):
            frame.implicit.append(handle.value_id)
        token = _CONTROL.set((*_CONTROL.get(), (self.run_id, handle.value_id)))
        try:
            yield handle._value
        finally:
            _CONTROL.reset(token)
            if frame is None and self._status == "open":
                self._escape(handle, "stays available to Python after its branch block")

    # --- results ------------------------------------------------------------------------------

    def document(self) -> dict[str, Any]:
        """The run document (``schemas/trace_run.schema.json``), a deep copy."""
        with self._lock:
            events = json.loads(json.dumps(self._events, allow_nan=False))
            status = "open" if self._status in ("new", "open") else self._status
            return {
                "schema_version": SCHEMA_VERSION,
                "run_id": self.run_id,
                "label": self.label,
                "status": status,
                "truncated": self._truncated,
                "producer": PRODUCER,
                "catalog_digest": None if self._catalog is None else self._catalog.digest,
                "started_at": self._started_at,
                "ended_at": self._ended_at,
                "events": events,
                "limitations": [
                    "only operations written through the session are recorded; "
                    "ordinary Python between them is not traced"
                ],
            }

    def report(
        self, output: str | None = None, *, scope: str = "output_lineage", strict: bool = False
    ) -> dict[str, Any]:
        """The lineage report of ``output`` (or, with ``scope='executed'``, of the run)."""
        report = lineage_report(self.document(), output, scope=scope)
        if strict and not report["trace_complete"]:
            raise IncompleteTrace(
                f"lineage of {output or 'the run'} is incomplete: {', '.join(report['reasons'])}"
            )
        return report

    def save(self, runs_dir: str | Path) -> Path:
        """Write the run document to ``runs_dir`` atomically and return the path."""
        return save_run(self.document(), Path(runs_dir))
