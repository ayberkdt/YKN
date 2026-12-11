"""The metadata-only decorators (ROADMAP P1.2, provenance/01_citations.md).

The first block is the decorator part of the former executable specification
(``prototypes/scimeta_shim.py`` and its tests), ported unchanged in intent.
The second block is the support matrix: one test per row of the table in the
docstring of :mod:`ykn.citations.scimeta`.
"""

from __future__ import annotations

import ast
import asyncio
import functools
import importlib
import inspect
import sys
import threading
import typing
from pathlib import Path
from typing import Any

import pytest

import ykn
from ykn._core.enums import Relation, Review
from ykn.citations import scimeta
from ykn.citations.scimeta import infrastructure, metadata_of, scientific_method, source

ROOT = Path(__file__).resolve().parents[2]


def _method(meta: dict[str, Any] | None) -> dict[str, Any]:
    assert meta is not None
    method = meta["method"]
    assert isinstance(method, dict)
    return method


# --- the executable specification, ported -------------------------------------------


def test_decorators_return_the_same_callable_and_keep_the_signature() -> None:
    def kernel(jacobian: object, covariance: object, *, check: bool = True) -> object:
        return jacobian

    before = inspect.signature(kernel)
    decorated = scientific_method(
        "example.uq.linear_covariance", operation="uq.covariance.propagate"
    )(source("REF-JCGM-100-2008", where=None)(kernel))
    assert decorated is kernel
    assert inspect.signature(decorated) == before
    assert _method(metadata_of(kernel))["method_id"] == "example.uq.linear_covariance"


def test_root_package_exports_the_same_decorators() -> None:
    @ykn.scientific_method("example.a.b", operation="x.y")
    @ykn.source("REF-A", where="eq. 1")
    def f() -> None: ...

    @ykn.infrastructure("formats output")
    def g() -> None: ...

    assert _method(metadata_of(f))["method_id"] == "example.a.b"
    meta = metadata_of(g)
    assert meta is not None
    assert meta["infrastructure"] == "formats output"


def test_source_order_does_not_change_metadata_and_duplicates_are_idempotent() -> None:
    def a() -> None: ...
    def b() -> None: ...

    one = source("REF-A", where="eq. 1", review="equation_read")
    two = source("REF-B", where="sec. 2")
    one(two(a))
    two(one(one(b)))
    assert metadata_of(a) == metadata_of(b)
    meta = metadata_of(a)
    assert meta is not None
    assert [link["reference_id"] for link in meta["sources"]] == ["REF-A", "REF-B"]


def test_links_without_and_with_a_locator_sort_deterministically() -> None:
    def a() -> None: ...
    def b() -> None: ...

    x = source("REF-A", where=None)
    y = source("REF-A", where="eq. 2")
    x(y(a))
    y(x(b))
    meta = metadata_of(a)
    assert meta == metadata_of(b)
    assert meta is not None
    assert [link["where"] for link in meta["sources"]] == [None, "eq. 2"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"reference_id": " ", "where": "eq. 1"},
        {"reference_id": "REF-A", "where": ""},
        {"reference_id": "REF-A", "where": "eq. 1", "review": "read"},
        {"reference_id": "REF-A", "where": "eq. 1", "relation": "proves"},
        {"reference_id": "REF-A", "where": None, "review": "equation_read"},
    ],
)
def test_invalid_links_are_rejected(kwargs: dict[str, object]) -> None:
    reference_id = kwargs.pop("reference_id")
    with pytest.raises(ValueError, match=r"nonempty|invalid|only be 'pending'"):
        source(reference_id, **kwargs)  # type: ignore[arg-type]


def test_conflicts_are_errors() -> None:
    def f() -> None: ...

    source("REF-A", where="eq. 1", review="pending")(f)
    with pytest.raises(ValueError, match="SE2002: conflicting"):
        source("REF-A", where="eq. 1", review="equation_read")(f)
    scientific_method("example.a.b", operation="x.y")(f)
    with pytest.raises(ValueError, match="exactly one"):
        scientific_method("example.a.c", operation="x.y")(f)
    with pytest.raises(ValueError, match="cannot be exempted"):
        infrastructure("serializes metadata")(f)


def test_infrastructure_cannot_become_a_method_or_carry_sources() -> None:
    def f() -> None: ...

    infrastructure("formats output")(f)
    infrastructure("formats output")(f)  # the same reason again is idempotent
    with pytest.raises(ValueError, match="exactly one infrastructure reason"):
        infrastructure("another reason")(f)
    with pytest.raises(ValueError, match="cannot carry sources"):
        source("REF-A", where="eq. 1")(f)
    with pytest.raises(ValueError, match="cannot be a scientific method"):
        scientific_method("example.a.b", operation="x.y")(f)
    with pytest.raises(ValueError, match="nonempty"):
        infrastructure("  ")


def test_objects_without_attribute_storage_get_a_clear_error() -> None:
    with pytest.raises(TypeError, match="sidecar manifest"):
        source("REF-A", where="eq. 1")(len)


def test_metadata_cannot_be_mutated_through_returned_or_passed_objects() -> None:
    conditions = ["C.finite"]

    @scientific_method("example.a.b", operation="x.y", conditions=conditions)
    @source("REF-X", where="eq. 1")
    def f() -> None: ...

    conditions.append("C.injected")
    view = metadata_of(f)
    assert view is not None
    view["method"]["operation"] = "tampered"
    view["method"]["conditions"].append("C.tampered")
    again = metadata_of(f)
    assert again is not None
    assert again["method"] == {
        "method_id": "example.a.b",
        "operation": "x.y",
        "conditions": ["C.finite"],
    }


def test_the_attached_metadata_is_read_only() -> None:
    @scientific_method("example.a.b", operation="x.y", conditions=["C.finite"])
    @source("REF-X", where="eq. 1")
    def f() -> None: ...

    raw = f._scimeta  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        raw["method"] = None
    with pytest.raises(TypeError):
        raw["method"]["operation"] = "tampered"
    with pytest.raises(TypeError):
        raw["sources"][0]["review"] = "mapping_reviewed"
    assert isinstance(raw["method"]["conditions"], tuple)


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ({"tolerance": 1e-12}, "decimal values as strings"),
        ({"bad": {1: "x"}}, "keys must be strings"),
        ({"bad": object()}, "unsupported metadata value"),
    ],
)
def test_method_spec_is_json_like_without_floats(spec: dict[str, Any], message: str) -> None:
    with pytest.raises(TypeError, match=message):
        scientific_method("example.a.b", operation="x.y", **spec)


def test_metadata_of_an_undecorated_object_is_none() -> None:
    def f() -> None: ...

    assert metadata_of(f) is None
    assert metadata_of(len) is None
    assert metadata_of(property()) is None


def test_shim_enums_match_the_data_model() -> None:
    assert {r.value for r in Review} == scimeta.REVIEW_STATUSES
    assert {r.value for r in Relation} == scimeta.RELATIONS


def test_shim_is_a_self_contained_single_file() -> None:
    """Mode M1 copies this one file: it may import only the standard library."""
    path = ROOT / "src" / "ykn" / "citations" / "scimeta.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import in the shim"
            assert node.module is not None
            imported.add(node.module.split(".")[0])
    assert imported - {"__future__"} <= set(sys.stdlib_module_names)
    assert "ykn" not in imported


# --- the support matrix ----------------------------------------------------------------


@pytest.mark.parametrize("order", ["above", "below"])
@pytest.mark.parametrize("kind", [staticmethod, classmethod])
def test_staticmethod_and_classmethod_in_either_order(kind: type, order: str) -> None:
    def body(*args: object) -> int:
        return len(args)

    decorate = scientific_method("example.a.b", operation="x.y")
    if order == "above":
        descriptor = kind(body)
        assert decorate(descriptor) is descriptor
    else:
        assert decorate(body) is body
        descriptor = kind(body)
    holder = type("Holder", (), {"m": descriptor})
    assert holder.__dict__["m"] is descriptor
    assert _method(metadata_of(holder.m))["method_id"] == "example.a.b"
    assert _method(metadata_of(descriptor))["method_id"] == "example.a.b"
    assert metadata_of(holder.m) == metadata_of(body)
    expected = 0 if kind is staticmethod else 1
    assert holder.m() == expected
    assert holder().m() == expected


def test_plain_methods_keep_their_binding() -> None:
    class Model:
        @scientific_method("example.a.b", operation="x.y")
        @source("REF-A", where="eq. 1")
        def run(self, x: int) -> int:
            return x + 1

    model = Model()
    assert model.run(1) == 2
    assert _method(metadata_of(model.run))["method_id"] == "example.a.b"
    assert inspect.signature(Model.run) == inspect.signature(Model.__dict__["run"])


def test_property_above_attaches_to_the_getter() -> None:
    def getter(self: object) -> int:
        return 7

    prop = property(getter)
    assert scientific_method("example.a.b", operation="x.y")(prop) is prop
    holder = type("Holder", (), {"value": prop})
    assert holder().value == 7
    assert metadata_of(prop) == metadata_of(getter)
    assert _method(metadata_of(holder.__dict__["value"]))["method_id"] == "example.a.b"


def test_property_below_is_seen_through_the_property() -> None:
    class Holder:
        @property
        @scientific_method("example.a.b", operation="x.y")
        def value(self) -> int:
            return 7

    assert Holder().value == 7
    assert _method(metadata_of(Holder.__dict__["value"]))["method_id"] == "example.a.b"


def test_a_property_without_a_getter_is_a_clear_error() -> None:
    with pytest.raises(TypeError, match="without a getter"):
        scientific_method("example.a.b", operation="x.y")(property())


@pytest.mark.parametrize("kind", ["async", "generator", "async_generator"])
def test_async_and_generator_functions_keep_their_nature(kind: str) -> None:
    async def coroutine() -> int:
        return 1

    def generator() -> typing.Iterator[int]:
        yield 1

    async def async_generator() -> typing.AsyncIterator[int]:
        yield 1

    target: Any = {"async": coroutine, "generator": generator, "async_generator": async_generator}[
        kind
    ]
    predicates = (
        inspect.iscoroutinefunction,
        inspect.isgeneratorfunction,
        inspect.isasyncgenfunction,
    )
    before = [p(target) for p in predicates]
    assert scientific_method("example.a.b", operation="x.y")(target) is target
    assert [p(target) for p in predicates] == before
    if kind == "async":
        assert asyncio.run(target()) == 1
    elif kind == "generator":
        assert list(target()) == [1]
    assert metadata_of(target) is not None


def test_classes_carry_their_own_metadata_and_subclasses_do_not_inherit_it() -> None:
    @scientific_method("example.a.base", operation="x.y")
    class Base:
        pass

    class Child(Base):
        pass

    assert _method(metadata_of(Base))["method_id"] == "example.a.base"
    assert metadata_of(Child) is None
    # A subclass may declare its own method without colliding with the base.
    assert scientific_method("example.a.child", operation="x.y")(Child) is Child
    assert _method(metadata_of(Child))["method_id"] == "example.a.child"
    assert _method(metadata_of(Base))["method_id"] == "example.a.base"


def test_callable_instances_and_partials_carry_their_own_metadata() -> None:
    class Kernel:
        def __call__(self, x: int) -> int:
            return x

    def f(x: int, y: int) -> int:
        return x + y

    kernel = Kernel()
    assert source("REF-A", where="eq. 1")(kernel) is kernel
    assert metadata_of(kernel) is not None
    assert metadata_of(Kernel) is None
    bound = functools.partial(f, 1)
    assert source("REF-A", where="eq. 1")(bound) is bound
    assert bound(2) == 3
    assert metadata_of(bound) is not None
    assert metadata_of(f) is None


def test_instances_without_attribute_storage_get_the_sidecar_hint() -> None:
    class Slotted:
        __slots__ = ()

        def __call__(self) -> None: ...

    with pytest.raises(TypeError, match="sidecar manifest"):
        source("REF-A", where="eq. 1")(Slotted())


def test_an_overload_stub_is_rejected_and_the_implementation_accepted() -> None:
    @typing.overload
    def area(x: int) -> int: ...
    @typing.overload
    def area(x: str) -> str: ...
    def area(x: object) -> object:
        return x

    stub = typing.get_overloads(area)[0]
    with pytest.raises(TypeError, match="@overload stub"):
        scientific_method("example.a.b", operation="x.y")(stub)
    assert scientific_method("example.a.b", operation="x.y")(area) is area


MODULE = """
from ykn import scientific_method, source


@scientific_method("example.reload.f", operation="x.y")
@source("REF-A", where="eq. 1")
def f():
    return 1
"""


def test_module_reload_gives_fresh_metadata_without_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "ykn_reload_probe.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    module = importlib.import_module("ykn_reload_probe")
    first = module.f
    reloaded = importlib.reload(module)
    assert reloaded.f is not first
    assert metadata_of(reloaded.f) == metadata_of(first)
    sys.modules.pop("ykn_reload_probe", None)


def test_concurrent_imports_do_not_interact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"ykn_thread_probe_{i}" for i in range(8)]
    for name in names:
        (tmp_path / f"{name}.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    errors: list[BaseException] = []
    barrier = threading.Barrier(len(names) * 2)

    def load(name: str) -> None:
        try:
            barrier.wait()
            importlib.import_module(name)
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    # Two threads per module: the import lock runs each module body once.
    threads = [threading.Thread(target=load, args=(n,)) for n in names for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    metas = [metadata_of(sys.modules[name].f) for name in names]
    assert all(meta == metas[0] for meta in metas)
    meta = metas[0]
    assert meta is not None
    assert len(meta["sources"]) == 1
    for name in names:
        sys.modules.pop(name, None)


# --- identifier grammar and instance metadata (regression) --------------------------


def test_inline_patterns_equal_the_data_model_patterns() -> None:
    from ykn._core.identifiers import PATTERNS, IdKind

    assert PATTERNS[IdKind.METHOD_ID] == scimeta.METHOD_ID_PATTERN
    assert PATTERNS[IdKind.OPERATION] == scimeta.OPERATION_PATTERN
    assert PATTERNS[IdKind.REFERENCE_ID] == scimeta.REFERENCE_ID_PATTERN


@pytest.mark.parametrize(
    "value",
    [
        "REF-X\n",
        " REF-X",
        "REF-X ",
        "ref-x",
        "REF-",
        "REF--X",
        "X-REF-1",
        "",
    ],
)
def test_source_rejects_reference_ids_outside_the_grammar(value: str) -> None:
    with pytest.raises(ValueError, match="SE1001"):
        source(value, where=None)


@pytest.mark.parametrize(
    "field",
    ["method_id", "operation"],
)
@pytest.mark.parametrize(
    "value",
    [
        "example.uq.linear\n",
        " example.uq.linear",
        "example.uq.linear ",
        "example",
        "Example.uq",
        "example..uq",
        "a.b.c.d.e.f.g",
        "",
    ],
)
def test_scientific_method_rejects_identifiers_outside_the_grammar(field: str, value: str) -> None:
    args = {"method_id": "example.uq.linear", "operation": "uq.covariance.propagate"}
    args[field] = value
    with pytest.raises(ValueError, match="SE1001"):
        scientific_method(args["method_id"], operation=args["operation"])


def test_valid_identifiers_are_kept_unchanged() -> None:
    @source("REF-SMITH-2020", where=None)
    @scientific_method("a.b", operation="c.d.e.f.g.h")
    def f() -> None:
        pass

    meta = metadata_of(f)
    assert meta is not None
    assert meta["sources"][0]["reference_id"] == "REF-SMITH-2020"
    assert _method(meta)["method_id"] == "a.b"
    assert _method(meta)["operation"] == "c.d.e.f.g.h"


def test_an_instance_of_a_marked_class_does_not_inherit_its_metadata() -> None:
    @scientific_method("example.uq.model", operation="uq.model.fit")
    class Model:
        pass

    instance = Model()
    assert metadata_of(Model) is not None
    assert metadata_of(instance) is None

    # Decorating the instance starts from empty metadata, not the class's:
    # otherwise the second method_id would be refused as a duplicate.
    scientific_method("example.uq.instance", operation="uq.model.fit")(instance)
    assert _method(metadata_of(instance))["method_id"] == "example.uq.instance"
    assert _method(metadata_of(Model))["method_id"] == "example.uq.model"


def test_a_slotted_instance_of_a_marked_class_reports_no_metadata() -> None:
    @infrastructure("container")
    class Slotted:
        __slots__ = ()

    assert metadata_of(Slotted) is not None
    assert metadata_of(Slotted()) is None
