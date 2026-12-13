"""The Python/Rust boundary maps a Rust panic to a coded WorkspaceError.

Expected mapping (native/crates/service/src/lib.rs, ``guarded``): a panic inside
``request`` or ``put`` is caught with ``catch_unwind`` and returned as
``{"ok": false, "code": 6, "error": "internal_panic: <message>"}``, which the
Python layer raises as ``WorkspaceError(6, ...)``. Without the guard the panic
would reach pyo3 as ``PanicException``, a ``BaseException`` that
``except Exception`` does not catch.

A panic cannot be triggered through the public functions, so the test needs a
wheel built with ``--features panic-test`` (``_native._panic_for_test``). It is
skipped when the native module is missing or was built without that feature;
the Rust unit test ``a_panic_becomes_a_coded_error_reply`` covers ``guarded``
itself in ``cargo test``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, cast

import pytest

pytest.importorskip("ykn_workspace._native", reason="native module is not importable")

from ykn_workspace import WorkspaceError, _native
from ykn_workspace.api import _decode

PANIC_CODE = 6


def test_ordinary_errors_are_workspace_errors_not_panics(tmp_path: Any) -> None:
    reply = _native.request(str(tmp_path), "{")
    with pytest.raises(WorkspaceError) as caught:
        _decode(reply)
    assert caught.value.code == 2
    assert isinstance(caught.value, Exception)


def test_a_rust_panic_is_a_coded_workspace_error() -> None:
    hook = cast("Callable[[], str] | None", getattr(_native, "_panic_for_test", None))
    if hook is None:
        pytest.skip("native module was built without --features panic-test")
    reply = hook()
    assert json.loads(reply)["code"] == PANIC_CODE
    with pytest.raises(WorkspaceError) as caught:
        _decode(reply)
    assert caught.value.code == PANIC_CODE
    assert "internal_panic" in str(caught.value)
    assert isinstance(caught.value, Exception)  # not a BaseException-only PanicException
