"""The shared diagnostic record."""

from __future__ import annotations

import pytest

from ykn._core.diagnostics import Diagnostic, sort_diagnostics


def test_a_diagnostic_renders_and_serializes() -> None:
    d = Diagnostic("SE2001", "error", "science/a.method.json", "example.a.b", "undefined REF-X")
    assert str(d) == "science/a.method.json: error SE2001 [example.a.b]: undefined REF-X"
    assert d.as_dict()["severity"] == "error"


@pytest.mark.parametrize(("code", "severity"), [("SE9999", "error"), ("SE2001", "fatal")])
def test_unknown_codes_and_severities_are_refused(code: str, severity: str) -> None:
    with pytest.raises(TypeError):
        Diagnostic(code, severity, "x", None, "m")


def test_sorting_is_deterministic() -> None:
    a = Diagnostic("SE2003", "warning", "b.json", None, "m")
    b = Diagnostic("SE2001", "error", "a.json", "s", "m")
    c = Diagnostic("SE1001", "error", "b.json", None, "m")
    assert sort_diagnostics([a, b, c]) == [b, c, a]
