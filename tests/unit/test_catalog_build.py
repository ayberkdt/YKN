"""The catalog builder (ROADMAP P2.3, ADR-0003, SSS-PRV-004).

Determinism across operating systems is tested by simulation: the same files
given as Windows paths, in another order and with CRLF line ends must give
the same digest and the same bytes. No test imports the scanned code.
"""

from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import pytest

from ykn._core.config import ConfigError, load_config
from ykn._core.errors import SchemaError, StaleCatalog
from ykn.catalog.build import (
    GENERATOR,
    BuildResult,
    SourceFile,
    build_catalog,
    catalog_bytes,
    collect_inputs,
    freshness,
    load_catalog,
    module_name,
    posix_path,
    write_catalog,
)

LINEAR = """raise RuntimeError("importing this module must never happen")
from ykn import scientific_method, source


@scientific_method(
    "example.uq.linear_covariance",
    operation="uq.covariance.propagate",
    summary="Covariance of a linear map: A P A^T",
    inputs=[{"name": "covariance", "semantic": "covariance", "shape": ["n", "n"], "unit": None}],
    outputs=[{"name": "covariance", "semantic": "covariance", "shape": ["m", "m"], "unit": None}],
    conditions=[
        {"id": "A.finite_second_moments", "kind": "analytic",
         "description": "finite second moments", "checker": None},
    ],
    capabilities={"deterministic": True},
    limitations=[],
    required_claims=[],
)
@source("REF-JCGM-100-2008", where="eq. (13)", relation="implements")
def propagate_covariance(jacobian, covariance):
    return jacobian @ covariance @ jacobian.T


def helper(x):
    return x
"""
INIT = "from .uq import propagate_covariance\n__all__ = ['propagate_covariance']\n"
UQ_INIT = "from ._linear import propagate_covariance\n"
FILES = {
    "src/pkg/__init__.py": INIT,
    "src/pkg/uq/__init__.py": UQ_INIT,
    "src/pkg/uq/_linear.py": LINEAR,
}
SETTINGS = {"roots": ["src"], "decorator_modules": ["scimeta"], "sidecars": [], "references": []}


def _sources(files: dict[str, str], flavour: type = PurePosixPath, crlf: bool = False) -> list[Any]:
    out = []
    for rel, text in files.items():
        data = (text.replace("\n", "\r\n") if crlf else text).encode()
        out.append(SourceFile(flavour(*rel.split("/")), flavour("src"), data, len(data)))
    return out


def _build(files: dict[str, str] = FILES, **kwargs: Any) -> BuildResult:
    return build_catalog(_sources(files), settings=SETTINGS, **kwargs)


def _catalog(files: dict[str, str] = FILES, **kwargs: Any) -> dict[str, Any]:
    result = _build(files, **kwargs)
    assert result.catalog is not None, result.conflicts
    return result.catalog


# --- determinism ---------------------------------------------------------------------------


def test_the_digest_ignores_path_flavour_file_order_and_line_ends() -> None:
    reference = _catalog()
    windows = _sources(FILES, PureWindowsPath, crlf=True)
    random.Random(7).shuffle(windows)
    other = build_catalog(windows, settings=SETTINGS).catalog
    assert other is not None
    assert other["digest"] == reference["digest"]
    assert catalog_bytes(other) == catalog_bytes(reference)
    assert {i["path"] for i in reference["inputs"]} == set(FILES)


def test_two_builds_are_byte_identical_and_carry_no_time() -> None:
    first, second = _catalog(), _catalog()
    assert catalog_bytes(first) == catalog_bytes(second)
    text = catalog_bytes(first).decode()
    assert "built_at" not in text
    assert "time" not in first


def test_any_change_changes_the_digest() -> None:
    reference = _catalog()["digest"]
    edited = {**FILES, "src/pkg/uq/_linear.py": LINEAR.replace("eq. (13)", "eq. (14)")}
    assert _catalog(edited)["digest"] != reference
    other_settings = {**SETTINGS, "decorator_modules": ["meta"]}
    assert build_catalog(_sources(FILES), settings=other_settings).catalog["digest"] != reference  # type: ignore[index]


def test_posix_path_and_module_names() -> None:
    assert posix_path(PureWindowsPath("src\\pkg\\mod.py")) == "src/pkg/mod.py"
    assert posix_path("café.py") == "café.py"  # NFC
    assert module_name("pkg/uq/_linear.py") == ("pkg.uq._linear", False)
    assert module_name("pkg/__init__.py") == ("pkg", True)
    assert module_name("my-scripts/run.py") == (None, False)


# --- what the catalog holds ----------------------------------------------------------------


def test_methods_symbols_and_exports() -> None:
    catalog = _catalog()
    [method] = catalog["methods"]
    assert method["method_id"] == "example.uq.linear_covariance"
    assert method["complete"] is True
    assert method["missing"] == []
    assert method["defaulted"] == ["revision", "lifecycle"]
    assert method["symbol"] == "pkg.uq._linear.propagate_covariance"
    assert method["location"] == "src/pkg/uq/_linear.py:20"  # the def line
    assert method["exports"] == [
        "pkg.propagate_covariance",
        "pkg.uq._linear.propagate_covariance",
        "pkg.uq.propagate_covariance",
    ]
    [implementation] = method["spec"]["implementations"]
    assert implementation["symbol"] == "pkg.uq._linear.propagate_covariance"
    assert implementation["source_digest"].startswith("sha256:")
    [citation] = method["spec"]["citations"]
    assert (citation["locator"], citation["review"]) == ("eq. (13)", "pending")
    statuses = {s["symbol"]: s["status"] for s in catalog["symbols"]}
    assert statuses["pkg.uq._linear.helper"] == "unclassified"
    assert catalog["summary"] == {"methods": 1, "symbols": {"extracted": 1, "unclassified": 1}}


def test_an_incomplete_declaration_lists_what_is_missing() -> None:
    text = (
        "from ykn import scientific_method\n"
        "@scientific_method('example.a.b', operation='x.y')\ndef f(): ...\n"
    )
    [method] = _catalog({"src/m.py": text})["methods"]
    assert method["complete"] is False
    assert method["missing"] == ["inputs", "outputs", "conditions", "required_claims"]
    assert "conditions" not in method["spec"]


def test_a_method_declared_twice_stops_the_build() -> None:
    text = (
        "from ykn import scientific_method\n"
        "@scientific_method('example.a.b', operation='x.y')\ndef f(): ...\n"
    )
    result = _build({"src/a.py": text, "src/b.py": text})
    assert result.catalog is None
    assert [d.code for d in result.conflicts] == ["SE3005"]


def test_sidecar_and_decorator_merge() -> None:
    text = (
        "from ykn import scientific_method\n"
        "@scientific_method('example.a.b', operation='x.y')\ndef f(): ...\n"
    )
    sidecar = {
        "schema_version": "1.0",
        "method_id": "example.a.b",
        "operation": "x.y",
        "inputs": [],
        "outputs": [{"name": "y", "semantic": "value", "shape": []}],
        "conditions": [],
        "required_claims": [],
        "citations": [
            {"reference_id": "REF-A", "locator": "eq. 1", "review": "pending", "relation": "adapts"}
        ],
    }
    merged = _catalog({"src/m.py": text}, sidecars=[("science/m.method.json", sidecar, "x")])
    [method] = merged["methods"]
    assert method["origin"] == ["decorator", "sidecar"]
    assert method["complete"] is True, (method["missing"], method["problems"])
    conflicting = {**sidecar, "operation": "x.z"}
    result = _build({"src/m.py": text}, sidecars=[("science/m.method.json", conflicting, "x")])
    assert result.catalog is None
    assert [d.code for d in result.conflicts] == ["SE3005"]


def test_a_conflicting_citation_stops_the_build() -> None:
    sidecar = {
        "method_id": "example.uq.linear_covariance",
        "citations": [
            {
                "reference_id": "REF-JCGM-100-2008",
                "locator": "eq. (13)",
                "review": "pending",
                "relation": "approximates",
            }
        ],
    }
    result = _build(sidecars=[("science/x.method.json", sidecar, "x")])
    assert result.catalog is None
    assert "SE2002" in {d.code for d in result.conflicts}


def test_undefined_references_are_reported_when_a_store_is_configured() -> None:
    assert _build().diagnostics == ()
    result = _build(references={"REF-OTHER": "refs.json"})
    assert [d.code for d in result.diagnostics] == ["SE2001"]


def test_floats_in_a_sidecar_are_a_problem() -> None:
    sidecar = {"method_id": "example.a.c", "operation": "x.y", "x_tolerance": 0.5}
    [method] = _catalog({}, sidecars=[("s.method.json", sidecar, "x")])["methods"]
    assert method["complete"] is False
    assert any("SE-CJ1" in p for p in method["problems"])


HIDDEN = """__all__ = ["shown"]


def shown(a):
    return other(a)


def other(a):
    return 2 * a


def _own(a):
    return 3 * a


class _Rule:
    def weight(self, a):
        return 4 * a
"""


@pytest.mark.parametrize("name", ["shown", "other", "_own", "_Rule.weight"])
def test_a_declaration_can_name_a_function_that_is_not_public(name: str) -> None:
    """Nobody has to say anything of such a function; who does has it read all the same."""
    symbol = f"p.m.{name}"
    sidecar = {"method_id": "p.m.it", "implementations": [{"symbol": symbol}]}
    catalog = _catalog({"src/p/m.py": HIDDEN}, sidecars=[("it.method.json", sidecar, "x")])
    (method,) = catalog["methods"]
    assert method["problems"] == []
    (code,) = [s for s in catalog["symbols"] if s["symbol"] == symbol]
    assert (code["status"], code["code"]) == ("extracted", None)
    (made,) = method["spec"]["implementations"]
    assert made == {"symbol": symbol, "backend": "python", "source_digest": code["digest"]["ast"]}
    line = HIDDEN.split("\n").index(f"def {name}(a):") + 1 if "." not in name else 17
    assert (code["line"], method["location"]) == (line, f"src/p/m.py:{line}")
    # the other ones stay out of the catalog
    others = {s["symbol"] for s in catalog["symbols"]} - {symbol}
    assert others == {"p.m.shown"} - {symbol}
    # the revision is the one that the same code has when it is public
    public = HIDDEN.replace('__all__ = ["shown"]', "__all__ = names()").replace("_Rule", "Rule")
    listed = _catalog({"src/p/m.py": public})["symbols"]
    same = [s for s in listed if s["symbol"] == symbol.replace("_Rule", "Rule")]
    assert [s["digest"] for s in same] == ([code["digest"]] if name != "_own" else [])


@pytest.mark.parametrize("symbol", ["p.m.gone", "q.other", "p.m._Rule", "p", ""])
def test_a_declaration_of_nothing_says_what_is_missing(symbol: str) -> None:
    sidecar = {"method_id": "p.m.it", "implementations": [{"symbol": symbol}]}
    catalog = _catalog({"src/p/m.py": HIDDEN}, sidecars=[("it.method.json", sidecar, "x")])
    (method,) = catalog["methods"]
    assert f"no function {symbol} in the source roots" in method["problems"]
    assert not any("backend" in problem for problem in method["problems"])
    # what a person states all the same is taken as it is: the code may be somewhere else
    sidecar["implementations"] = [{"symbol": "far.f", "backend": "c", "source_digest": None}]
    (method,) = _catalog({}, sidecars=[("it.method.json", sidecar, "x")])["methods"]
    assert method["problems"] == []
    sidecar["implementations"] = [{"symbol": "far.f", "backend": "c"}]
    (method,) = _catalog({}, sidecars=[("it.method.json", sidecar, "x")])["methods"]
    assert method["problems"] == ["no function far.f in the source roots"]


def test_a_file_that_cannot_be_read_has_no_symbol() -> None:
    (entry,) = _catalog({"src/p/bad.py": "def f(:\n"})["symbols"]
    assert (entry["symbol"], entry["module"], entry["code"]) == (None, "p.bad", "SE3001")


def test_a_malformed_implementation_is_a_problem_and_no_crash() -> None:
    sidecar = {"method_id": "p.m.it", "implementations": ["p.m.shown", {"symbol": 3}, {}]}
    catalog = _catalog({"src/p/m.py": HIDDEN}, sidecars=[("it.method.json", sidecar, "x")])
    (method,) = catalog["methods"]
    said = " ".join(method["problems"])
    assert all(f"implementations[{i}]" in said for i in range(3))


def test_an_export_cycle_is_unresolved() -> None:
    files = {
        "src/p/__init__.py": "from .a import g\n",
        "src/p/a.py": "from . import g\n",
    }
    catalog = _catalog(files)
    assert catalog["unresolved_exports"]


# --- reading a project from disk -----------------------------------------------------------


def _project(tmp_path: Path, extra: str = "") -> Path:
    (tmp_path / "pyproject.toml").write_text(
        f'[tool.ykn]\nroots = ["src"]\n{extra}', encoding="utf-8"
    )
    for rel, text in FILES.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_collect_and_build_from_disk(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "src/.hidden").mkdir()
    (root / "src/.hidden/x.py").write_text("def f(): ...\n", encoding="utf-8")
    (root / "src/pkg/__pycache__").mkdir()
    (root / "src/ns").mkdir()  # a namespace package: no __init__.py
    (root / "src/ns/tool.py").write_text("def run(): ...\n", encoding="utf-8")
    config = load_config(root / "pyproject.toml")
    inputs = collect_inputs(config)
    assert inputs.io_failed is False
    assert sorted(posix_path(s.path) for s in inputs.sources) == sorted([*FILES, "src/ns/tool.py"])
    result = build_catalog(
        inputs.sources,
        settings=inputs.settings,
        sidecars=inputs.sidecars,
        references=inputs.references,
        reference_digests=inputs.reference_digests,
        diagnostics=inputs.diagnostics,
    )
    assert result.catalog is not None
    symbols = {s["symbol"] for s in result.catalog["symbols"]}
    assert "ns.tool.run" in symbols
    # Without the extra module, the tree on disk gives the digest of the same files in memory.
    (root / "src/ns/tool.py").unlink()
    again = collect_inputs(config)
    assert build_catalog(again.sources, settings=again.settings).catalog == _catalog()


@pytest.mark.usefixtures("symlink_support")
def test_symbolic_links_are_not_followed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "evil.py").write_text("def f(): ...\n", encoding="utf-8")
    (root / "src/link").symlink_to(outside, target_is_directory=True)
    (root / "src/pkg/alias.py").symlink_to(outside / "evil.py")
    inputs = collect_inputs(load_config(root / "pyproject.toml"))
    paths = {posix_path(s.path) for s in inputs.sources}
    assert paths == set(FILES)
    assert sorted(d.path for d in inputs.diagnostics if d.code == "SE1003") == [
        "src/link",
        "src/pkg/alias.py",
    ]


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux keeps any bytes as a name")
def test_a_name_that_is_not_utf8_is_reported_and_left_out(tmp_path: Path) -> None:
    root = _project(tmp_path)
    source = os.fsencode(root / "src")
    os.mkdir(source + b"/d\xff")
    for name in (b"/caf\xe9.py", b"/d\xff/x.py", b"/caf\xe9.txt"):
        with open(source + name, "wb") as file:
            file.write(b"def f(): ...\n")
    inputs = collect_inputs(load_config(root / "pyproject.toml"))
    assert {posix_path(s.path) for s in inputs.sources} == set(FILES)
    assert sorted((d.code, d.severity, d.path, d.message) for d in inputs.diagnostics) == [
        ("SE1003", "error", r"src/caf\udce9.py", "path is not UTF-8"),
        ("SE1003", "error", r"src/d\udcff/x.py", "path is not UTF-8"),
    ]


@pytest.mark.parametrize(
    ("roots", "message"),
    [(["../src"], "may not leave"), (["src", "src/pkg"], "overlap"), (["missing"], "not a dir")],
)
def test_bad_roots_are_configuration_errors(tmp_path: Path, roots: list[str], message: str) -> None:
    config = load_config(_project(tmp_path) / "pyproject.toml")
    with pytest.raises(ConfigError, match=message):
        collect_inputs(config, roots=roots)


def test_write_load_and_tamper(tmp_path: Path) -> None:
    catalog = _catalog()
    path = tmp_path / ".science" / "catalog.json"
    write_catalog(catalog, path)
    loaded = load_catalog(path)
    assert loaded.digest == catalog["digest"]
    assert loaded.method("example.uq.linear_covariance") is not None
    assert loaded.method("example.none") is None
    assert [p.name for p in path.parent.iterdir()] == ["catalog.json"]  # no temp file left

    document = json.loads(path.read_text(encoding="utf-8"))
    document["methods"][0]["symbol"] = "pkg.other"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(StaleCatalog) as caught:
        load_catalog(path)
    assert caught.value.code == "SE3006"

    document = {**catalog, "generator": "ykn-catalog/0"}
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(StaleCatalog, match=GENERATOR):
        load_catalog(path)

    for garbage in ("{", "[]", '{"schema_version": "9"}', "￾"):
        path.write_text(garbage, encoding="utf-8")
        with pytest.raises(SchemaError):
            load_catalog(path)


def test_freshness_names_what_changed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    config = load_config(root / "pyproject.toml")
    inputs = collect_inputs(config)
    built = build_catalog(inputs.sources, settings=inputs.settings).catalog
    assert built is not None
    write_catalog(built, root / "catalog.json")
    catalog = load_catalog(root / "catalog.json")
    assert freshness(catalog, collect_inputs(config)) == []
    (root / "src/pkg/uq/_linear.py").write_text(LINEAR + "\n# edit\n", encoding="utf-8")
    (root / "src/pkg/new.py").write_text("X = 1\n", encoding="utf-8")
    changes = freshness(catalog, collect_inputs(config))
    assert changes == [
        "1 input file(s) added: src/pkg/new.py",
        "1 input file(s) changed: src/pkg/uq/_linear.py",
    ]
    # CRLF alone is not a change.
    (root / "src/pkg/new.py").unlink()
    (root / "src/pkg/uq/_linear.py").write_bytes(LINEAR.replace("\n", "\r\n").encode())
    assert freshness(catalog, collect_inputs(config)) == []
