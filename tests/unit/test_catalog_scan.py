"""The static scanner (ROADMAP P2.2, SSS-PRV-004).

The first part is ported from prototypes/test_prototypes.py, where it ran
against prototypes/scan.py through the same ``scan_source`` interface. The
rest covers what P2 adds: the ``ykn`` imports, configured decorator modules,
``__all__``, overload stubs, conditional definitions and the digests.
"""

from __future__ import annotations

import ast

import pytest

from ykn.catalog.scan import (
    ScanSettings,
    ast_digest,
    normalized_text_digest,
    scan_module,
    scan_source,
)

# --- ported from prototypes/test_prototypes.py ---------------------------------------------

FIXTURE = """
raise RuntimeError("importing this module must never happen")
from ._scimeta import source as src, scientific_method
import scimeta as sm

@scientific_method("example.uq.linear_covariance", operation="uq.covariance.propagate")
@src("REF-JCGM-100-2008", where=None)
def propagate_covariance(jacobian, covariance):
    return jacobian @ covariance @ jacobian.T

@src(KEY, where="eq. 1")
def dynamic(x):
    return x

@sm.infrastructure("formats a report; no scientific computation")
def render(x):
    return str(x)

def unclassified(x):
    return x

def _private(x):
    return x

class Model:
    @src("REF-B", where="sec. 3", review="locator_checked")
    def density(self, a):
        return a
    def __repr__(self):
        return "Model"
"""


def test_scanner_extracts_literals_without_executing_the_module() -> None:
    records = {r["symbol"]: r for r in scan_source(FIXTURE, "pkg/mod.py")}
    assert set(records) == {
        "propagate_covariance",
        "dynamic",
        "render",
        "unclassified",
        "Model.density",
    }
    assert [d["decorator"] for d in records["propagate_covariance"]["declarations"]] == [
        "scientific_method",
        "source",
    ]
    assert records["dynamic"]["code"] == "SE3002"
    assert records["unclassified"]["code"] == "SE3003"
    assert records["Model.density"]["declarations"][0]["kwargs"]["review"] == "locator_checked"
    assert scan_source("def broken(:\n", "bad.py")[0]["code"] == "SE3001"
    assert scan_source("x = 1\n" + "#" * 2_000_001, "huge.py")[0]["code"] == "SE3004"


REBOUND = """
from scimeta import source, scientific_method
import scimeta as sm

def source(*a, **k):
    return lambda f: f

sm = object()

@source("REF-X", where="eq. 1")
def a(): ...

@sm.source("REF-X", where="eq. 1")
def b(): ...

@scientific_method("example.a.b", operation="x.y")
def c(): ...

class K:
    scientific_method = staticmethod(lambda *a, **k: (lambda f: f))

    @scientific_method("example.a.c", operation="x.y")
    def d(self): ...

def helper():
    source = 1  # a local in a function body rebinds nothing at module scope
    return source
"""


def test_scanner_does_not_trust_rebound_decorator_names() -> None:
    records = {r["symbol"]: r for r in scan_source(REBOUND, "m.py")}
    for symbol in ("a", "b", "K.d"):
        assert records[symbol]["status"] == "unsupported", symbol
        assert records[symbol]["code"] == "SE3002"
        assert records[symbol]["declarations"] == []
    assert records["c"]["status"] == "extracted"
    assert records["c"]["declarations"][0]["decorator"] == "scientific_method"


@pytest.mark.parametrize(
    "rebind",
    [
        "def g():\n    global source\n    source = print",
        "def g():\n    source = 1\n    def h():\n        nonlocal source\n        source = print",
    ],
)
def test_a_global_or_nonlocal_statement_makes_the_name_untrusted(rebind: str) -> None:
    # nonlocal names a function's local here, not the import: untrusted all the same,
    # since the scanner does not resolve scopes
    text = f"from scimeta import source\n{rebind}\n@source('REF-X', where='eq. 1')\ndef f(): ...\n"
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert (record["status"], record["code"]) == ("unsupported", "SE3002")


def test_the_words_global_and_nonlocal_outside_code_rebind_nothing() -> None:
    text = (
        "from scimeta import source\n# global source\nNOTE = 'nonlocal source'\n"
        "@source('REF-X', where='eq. 1')\ndef f(): ...\n"
    )
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert record["status"] == "extracted"


def test_local_names_in_function_bodies_do_not_shadow() -> None:
    text = (
        "from scimeta import source\n"
        "def helper():\n    source = 1\n    return source\n"
        "@source('REF-X', where='eq. 1')\ndef f(): ...\n"
    )
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert record["status"] == "extracted"


@pytest.mark.parametrize(
    "tamper",
    [
        "sm.source = print",
        "del sm.source",
        "setattr(sm, 'source', print)",
        "vars(sm)['source'] = print",
        "sm.__dict__['source'] = print",
        "patch(sm)",
        "other = sm",
        "def g():\n    sm.source = print",
    ],
)
def test_scanner_does_not_trust_a_module_alias_that_escapes(tamper: str) -> None:
    text = f"import scimeta as sm\n{tamper}\n@sm.source('REF-X', where='eq. 1')\ndef f(): ...\n"
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert (record["status"], record["code"], record["declarations"]) == (
        "unsupported",
        "SE3002",
        [],
    )


def test_plain_attribute_use_of_a_module_alias_stays_trusted() -> None:
    text = (
        "import scimeta as sm\nV = sm.PROTOCOL_VERSION\n"
        "@sm.source('REF-X', where='eq. 1')\ndef f(): ...\n"
    )
    record = next(r for r in scan_source(text, "m.py") if r["symbol"] == "f")
    assert record["status"] == "extracted"


# --- P2 additions ----------------------------------------------------------------------------

DEFAULT = ScanSettings.from_modules(["_scimeta"])


def _records(text: str, settings: ScanSettings = DEFAULT) -> dict[str, dict[str, object]]:
    return {str(r["symbol"]): r for r in scan_module(text, "m.py", settings=settings).records}


@pytest.mark.parametrize(
    "header",
    [
        "from ykn import source",
        "from ykn.citations.scimeta import source",
        "from ykn import source as cite\nsource = cite",
        "import ykn\nsource = ykn.source",
    ],
)
def test_the_ykn_decorators_are_recognised(header: str) -> None:
    text = f"{header}\n@source('REF-X', where='eq. 1')\ndef f(): ...\n"
    record = _records(text)["f"]
    if "source = " in header:
        # A decorator reached through an assignment is not followed.
        assert record["status"] in {"unclassified", "unsupported"}
    else:
        assert record["status"] == "extracted", record
        assert record["declarations"][0]["args"] == ["REF-X"]  # type: ignore[index]


def test_the_ykn_package_attribute_form() -> None:
    text = "import ykn\n@ykn.source('REF-X', where='eq. 1')\ndef f(): ...\n"
    assert _records(text)["f"]["status"] == "extracted"


def test_configured_decorator_modules_only() -> None:
    text = "from mylab.meta import source\n@source('REF-X', where=None)\ndef f(): ...\n"
    assert _records(text)["f"]["status"] == "unclassified"
    custom = ScanSettings.from_modules(["mylab.meta"])
    assert _records(text, custom)["f"]["status"] == "extracted"
    with pytest.raises(ValueError, match="module name"):
        ScanSettings.from_modules(["_"])


def test_a_package_relative_module_alias() -> None:
    text = "from . import _scimeta as sm\n@sm.source('REF-X', where=None)\ndef f(): ...\n"
    assert _records(text)["f"]["status"] == "extracted"


def test_a_module_that_raises_on_import_is_indexed() -> None:
    text = (
        "raise SystemExit('never import me')\n"
        "from ykn import scientific_method\n"
        "@scientific_method('example.a.b', operation='x.y')\ndef f(): ...\n"
    )
    assert _records(text)["f"]["status"] == "extracted"


def test_a_constant_record_reference_is_unsupported() -> None:
    text = (
        "from ykn import source\nJCGM_EQ_13 = dict(reference_id='REF-X')\n"
        "@source(JCGM_EQ_13)\ndef f(): ...\n"
    )
    record = _records(text)["f"]
    assert (record["status"], record["code"]) == ("unsupported", "SE3002")
    assert "JCGM_EQ_13" in str(record["message"])


@pytest.mark.parametrize(
    "argument",
    [
        *("0.5", "f(1)", "*args", "**kw", "[1, 0.5]", "{1: 'a'}", "-1.0", "1 + 1", "x.y"),
        *(r"'\ud800'", r"['a \udfff']", r"{'\ud800': 1}"),  # no JSON file in UTF-8 can hold these
    ],
)
def test_non_literal_arguments_are_unsupported(argument: str) -> None:
    text = f"from ykn import source\n@source('REF-X', where={argument})\ndef f(): ...\n"
    if argument.startswith("*"):
        text = f"from ykn import source\n@source({argument})\ndef f(): ...\n"
    assert _records(text)["f"]["code"] == "SE3002"


def test_literal_displays_are_json_values() -> None:
    text = (
        "from ykn import scientific_method\n"
        "@scientific_method('example.a.b', operation='x.y', inputs=[{'name': 'x', "
        "'semantic': 'v', 'shape': ('n', 3), 'unit': None, 'mutated': False}], revision=-2)\n"
        "def f(): ...\n"
    )
    declaration = _records(text)["f"]["declarations"][0]  # type: ignore[index]
    assert declaration["kwargs"]["inputs"][0]["shape"] == ["n", 3]
    assert declaration["kwargs"]["revision"] == -2


def test_overload_stubs_and_conditional_definitions() -> None:
    text = (
        "import typing\nfrom typing import overload\nfrom ykn import source\n"
        "@overload\ndef f(x: int) -> int: ...\n"
        "@typing.overload\n@source('REF-X', where=None)\ndef f(x: str) -> str: ...\n"
        "def f(x): return x\n"
        "if True:\n    @source('REF-X', where=None)\n    def g(): ...\n"
        "@source('REF-X', where=None)\ndef h(): ...\n"
        "h = 1\n"
    )
    records = scan_module(text, "m.py", settings=DEFAULT).records
    by_line = {r["line"]: r for r in records}
    stub = next(r for r in records if r["symbol"] == "f" and r["status"] == "unsupported")
    assert "overload" in stub["message"]
    assert next(r for r in records if r["symbol"] == "g")["status"] == "unsupported"
    assert next(r for r in records if r["symbol"] == "h")["status"] == "unsupported"
    assert all(r["code"] == "SE3002" for r in by_line.values() if r["status"] == "unsupported")


def test_a_conditional_import_is_untrusted() -> None:
    text = (
        "try:\n    from ykn import source\nexcept ImportError:\n"
        "    def source(*a, **k): return lambda f: f\n"
        "@source('REF-X', where=None)\ndef f(): ...\n"
    )
    assert _records(text)["f"]["status"] == "unsupported"


def test_dunder_all_decides_what_is_public() -> None:
    text = "__all__ = ['listed']\ndef listed(): ...\ndef hidden(): ...\n"
    scan = scan_module(text, "m.py", settings=DEFAULT)
    assert (scan.all_status, scan.all_names) == ("literal", ("listed",))
    assert [r["symbol"] for r in scan.records] == ["listed"]
    dynamic = scan_module("__all__ = names()\ndef a(): ...\n", "m.py", settings=DEFAULT)
    assert dynamic.all_status == "dynamic"
    assert [r["symbol"] for r in dynamic.records] == ["a"]


def test_reexports_and_star_imports_are_listed() -> None:
    text = "from ._linear import propagate as public\nfrom .other import *\nimport os\n"
    scan = scan_module(text, "pkg/__init__.py", settings=DEFAULT)
    assert scan.reexports == (("public", "_linear", "propagate", 1),)
    assert scan.star_imports == (("other", 1),)


def test_digests_ignore_line_endings_and_decorators() -> None:
    lf = "from ykn import source\n@source('REF-X', where=None)\ndef f(x):\n    return x\n"
    crlf = lf.replace("\n", "\r\n")
    a = _records(lf)["f"]["digest"]
    b = _records(crlf)["f"]["digest"]
    assert a == b
    assert normalized_text_digest(lf.encode()) == normalized_text_digest(crlf.encode())
    redecorated = "from ykn import source\n@source('REF-Y', where=None)\ndef f(x):\n    return x\n"
    # Both digests cover the function from its def line: the decorators are metadata.
    assert _records(redecorated)["f"]["digest"] == a
    commented = lf.replace("return x", "return x  # same code")
    d = _records(commented)["f"]["digest"]
    assert d["ast"] == a["ast"]  # type: ignore[index]
    assert d["raw"] != a["raw"]  # type: ignore[index]
    changed = lf.replace("return x", "return -x")
    assert _records(changed)["f"]["digest"]["ast"] != a["ast"]  # type: ignore[index]


def test_ast_digest_skips_positions_and_comments() -> None:
    first = ast.parse("def f(x):\n    return x  # comment\n").body[0]
    second = ast.parse("\n\ndef f(x):\n\n    return x\n").body[0]
    assert ast_digest(first) == ast_digest(second)
