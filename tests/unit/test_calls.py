"""The static call closure (``ykn.catalog.calls``) and its use in revisions and the graph."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ConfigError, load_config
from ykn.catalog.build import SourceFile, collect_inputs
from ykn.catalog.calls import MAX_CANDIDATES, CallIndex
from ykn.evidence.subject import closure_notes, static_index, subject_revision
from ykn.experimental.graph import GraphBuilder


def index(files: dict[str, str], **limits: int) -> CallIndex:
    sources = [
        SourceFile(f"src/{rel}", "src", text.encode("utf-8"), len(text))
        for rel, text in files.items()
    ]
    return CallIndex(sources, **limits)


PACKAGE = {
    "pkg/__init__.py": "from .core import helper as exported\n",
    "pkg/core.py": (
        "import math\n"
        "\n"
        "def _inner(x):\n"
        "    return math.fsum([x, x])\n"
        "\n"
        "def helper(x):\n"
        "    return _inner(x)\n"
        "\n"
        "def unused():\n"
        "    return 0\n"
    ),
    "pkg/api.py": (
        "from . import core\n"
        "from .core import helper as h\n"
        "import pkg.core as pc\n"
        "from pkg import exported\n"
        "\n"
        "def run(x):\n"
        "    return h(x) + core.helper(x) + pc.helper(x) + exported(x)\n"
    ),
}


def test_relative_imports_aliases_and_reexports_are_followed() -> None:
    closure = index(PACKAGE).closure("pkg.api.run")
    assert closure.found
    assert closure.complete, closure.reasons()
    assert sorted(closure.digests()) == ["pkg.core._inner", "pkg.core.helper"]
    assert all(m.certain and m.kind == "function" for m in closure.members)
    assert ("pkg.api.run", "pkg.core.helper", True) in closure.calls
    assert ("pkg.core.helper", "pkg.core._inner", True) in closure.calls
    assert {m.path for m in closure.members} == {"src/pkg/core.py"}


METHODS = {
    "pkg/__init__.py": "",
    "pkg/base.py": (
        "def _tidy(x):\n"
        "    return x\n"
        "\n"
        "class Base:\n"
        "    def finish(self, x):\n"
        "        return _tidy(x)\n"
    ),
    "pkg/model.py": (
        "from .base import Base\n"
        "\n"
        "def _seed():\n"
        "    return 1\n"
        "\n"
        "class Model(Base):\n"
        "    def __init__(self):\n"
        "        self.state = _seed()\n"
        "\n"
        "    def step(self, x):\n"
        "        return self.finish(self._advance(x))\n"
        "\n"
        "    def _advance(self, x):\n"
        "        return super().finish(x)\n"
        "\n"
        "    @classmethod\n"
        "    def build(cls):\n"
        "        return cls()\n"
        "\n"
        "    @staticmethod\n"
        "    def scale(x):\n"
        "        return 2 * x\n"
        "\n"
        "def run(x):\n"
        "    return Model().step(Model.scale(x))\n"
    ),
}


def test_methods_constructors_bases_and_super_are_followed() -> None:
    calls = index(METHODS)
    closure = calls.closure("pkg.model.run")
    assert closure.complete, closure.reasons()
    kinds = {m.symbol: m.kind for m in closure.members}
    assert kinds == {
        "pkg.base.Base": "class",
        "pkg.base.Base.finish": "method",
        "pkg.base._tidy": "function",
        "pkg.model.Model": "class",
        "pkg.model.Model.__init__": "method",
        "pkg.model.Model._advance": "method",
        "pkg.model.Model.scale": "method",
        "pkg.model.Model.step": "method",
        "pkg.model._seed": "function",
    }
    build = calls.closure("pkg.model.Model.build")
    assert "pkg.model.Model.__init__" in build.digests()


def test_cycles_terminate_and_a_function_is_not_its_own_member() -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from .b import pong\n\ndef ping(n):\n    return ping(n - 1) + pong(n)\n",
        "pkg/b.py": "def pong(n):\n    from .a import ping\n    return ping(n - 1)\n",
    }
    closure = index(files).closure("pkg.a.ping")
    assert closure.complete, closure.reasons()
    assert sorted(closure.digests()) == ["pkg.b.pong"]
    assert ("pkg.b.pong", "pkg.a.ping", True) in closure.calls


def test_depth_and_member_limits_truncate_deterministically() -> None:
    chain = "\n".join(f"def f{i}():\n    return f{i + 1}()\n" for i in range(10))
    files = {"pkg/__init__.py": "", "pkg/chain.py": chain + "\ndef f10():\n    return 0\n"}
    deep = index(files, max_depth=3).closure("pkg.chain.f0")
    assert deep.truncated
    assert not deep.complete
    assert sorted(deep.digests()) == ["pkg.chain.f1", "pkg.chain.f2", "pkg.chain.f3"]
    assert any("truncated" in reason for reason in deep.reasons())
    wide = index(files, max_members=2).closure("pkg.chain.f0")
    assert wide.truncated
    assert len(wide.members) == 2
    assert wide == index(files, max_members=2).closure("pkg.chain.f0")
    assert not index(files).closure("pkg.chain.f0").truncated


DYNAMIC = {
    "pkg/__init__.py": "",
    "pkg/dyn.py": (
        "TABLE = {'a': abs}\n"
        "\n"
        "def apply(f, x):\n"
        "    return f(x)\n"
        "\n"
        "def lookup(obj, name):\n"
        "    return getattr(obj, name)()\n"
        "\n"
        "def local(x):\n"
        "    g = x.pick()\n"
        "    return g(x)\n"
        "\n"
        "def unknown(x):\n"
        "    return mystery(x)\n"
        "\n"
        "def table(k, x):\n"
        "    return TABLE[k](x)\n"
        "\n"
        "def evaluated(src):\n"
        "    return eval(src)\n"
    ),
}


@pytest.mark.parametrize(
    ("symbol", "reason"),
    [
        ("pkg.dyn.apply", "call through parameter f"),
        ("pkg.dyn.lookup", "getattr with a computed name"),
        ("pkg.dyn.local", "call through local name g"),
        ("pkg.dyn.unknown", "unknown name mystery in pkg.dyn"),
        ("pkg.dyn.evaluated", "dynamic lookup with eval()"),
    ],
)
def test_unresolvable_calls_are_recorded_never_dropped(symbol: str, reason: str) -> None:
    closure = index(DYNAMIC).closure(symbol)
    assert closure.found
    assert not closure.complete
    assert any(u.symbol == symbol and reason in u.reason for u in closure.unresolved), (
        closure.reasons()
    )


def test_a_dispatch_table_is_a_member_and_its_call_is_resolved() -> None:
    closure = index(DYNAMIC).closure("pkg.dyn.table")
    assert closure.complete, closure.reasons()
    assert [m.kind for m in closure.members] == ["global"]


def test_star_imports_resolve_project_names_and_external_ones_stay_external() -> None:
    files = {
        **PACKAGE,
        "pkg/star.py": (
            "from os.path import *\n"
            "from .core import *\n"
            "\n"
            "def run(p):\n"
            "    return helper(join(p, 'x'))\n"
        ),
    }
    closure = index(files).closure("pkg.star.run")
    assert closure.complete, closure.reasons()
    assert sorted(closure.digests()) == ["pkg.core._inner", "pkg.core.helper"]


def test_an_unknown_symbol_is_not_found() -> None:
    closure = index(PACKAGE).closure("pkg.core.missing")
    assert not closure.found
    assert not closure.complete
    assert closure.unresolved[0].reason == "symbol not found in the source roots"


def test_calls_on_objects_of_unknown_type_become_uncertain_candidates() -> None:
    one = {
        "pkg/__init__.py": "",
        "pkg/rule.py": "class Rule:\n    def points(self):\n        return [1]\n",
        "pkg/use.py": "def total(rule):\n    return sum(rule.points())\n",
    }
    closure = index(one).closure("pkg.use.total")
    assert closure.complete, closure.reasons()
    assert [(m.symbol, m.certain) for m in closure.members] == [("pkg.rule.Rule.points", False)]
    assert ("pkg.use.total", "pkg.rule.Rule.points", False) in closure.calls
    many = {
        "pkg/__init__.py": "",
        "pkg/use.py": "def total(rule):\n    return sum(rule.points())\n",
    }
    for i in range(MAX_CANDIDATES + 1):
        many[f"pkg/r{i}.py"] = f"class R{i}:\n    def points(self):\n        return [{i}]\n"
    crowded = index(many).closure("pkg.use.total")
    assert crowded.members == ()
    assert "matches 9 project methods" in crowded.unresolved[0].reason


def test_methods_of_builtin_values_are_not_candidates() -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/cache.py": "class Cache:\n    def get(self, k):\n        return k\n",
        "pkg/use.py": (
            "TABLE = {1: 2}\n"
            "\n"
            "def lookup(k, other):\n"
            "    merged = {}\n"
            "    seen = set()\n"
            "    seen.add(k)\n"
            "    return merged.get(k, TABLE.get(k))\n"
            "\n"
            "def unknown(k, other):\n"
            "    merged = {}\n"
            "    merged = other\n"
            "    return merged.get(k)\n"
        ),
    }
    calls = index(files)
    plain = calls.closure("pkg.use.lookup")
    assert plain.complete, plain.reasons()
    assert sorted(plain.digests()) == ["pkg.use.TABLE"]
    rebound = calls.closure("pkg.use.unknown")
    assert [(m.symbol, m.certain) for m in rebound.members] == [("pkg.cache.Cache.get", False)]


def test_decorator_shims_are_external_and_project_decorators_are_members() -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/_scimeta.py": "def scientific_method(*a, **k):\n    return lambda f: f\n",
        "pkg/wrap.py": "def logged(f):\n    return f\n",
        "pkg/m.py": (
            "from functools import cache\n"
            "from ._scimeta import scientific_method\n"
            "from .wrap import logged\n"
            "\n"
            "@scientific_method('pkg.m.f')\n"
            "@cache\n"
            "def f(x):\n"
            "    return g(x)\n"
            "\n"
            "@logged\n"
            "def g(x):\n"
            "    return x\n"
        ),
    }
    closure = index(files).closure("pkg.m.f")
    assert closure.complete, closure.reasons()
    assert sorted(closure.digests()) == ["pkg.m.g", "pkg.wrap.logged"]


def test_layout_and_comments_do_not_change_the_digest_a_body_edit_does() -> None:
    base = index(PACKAGE).closure("pkg.api.run").digests()
    relaid = dict(PACKAGE)
    relaid["pkg/core.py"] = PACKAGE["pkg/core.py"].replace(
        "def _inner(x):\n    return math.fsum([x, x])\n",
        "def _inner(x):  # doubled\n\n    return math.fsum(\n        [x, x]\n    )\n",
    )
    assert index(relaid).closure("pkg.api.run").digests() == base
    edited = dict(PACKAGE)
    edited["pkg/core.py"] = PACKAGE["pkg/core.py"].replace("fsum([x, x])", "fsum([x, x, 0.0])")
    changed = index(edited).closure("pkg.api.run").digests()
    assert changed["pkg.core._inner"] != base["pkg.core._inner"]
    assert changed["pkg.core.helper"] == base["pkg.core.helper"]
    unrelated = dict(PACKAGE)
    unrelated["pkg/core.py"] = PACKAGE["pkg/core.py"].replace("return 0", "return 1")
    assert index(unrelated).closure("pkg.api.run").digests() == base


def entry(symbol: str = "pkg.api.run", **extra: Any) -> dict[str, Any]:
    implementation = {"symbol": symbol, "backend": "python", "source_digest": "sha256:" + "0" * 64}
    return {
        "method_id": "pkg.run",
        "spec": {"revision": 1, "implementations": [implementation], **extra},
    }


def test_a_helper_edit_changes_the_subject_revision_only_with_the_index(tmp_path: Path) -> None:
    edited = dict(PACKAGE)
    edited["pkg/core.py"] = PACKAGE["pkg/core.py"].replace("fsum([x, x])", "fsum([x, x, 0.0])")
    before = subject_revision(entry(), calls=index(PACKAGE))
    after = subject_revision(entry(), calls=index(edited))
    assert before is not None
    assert after is not None
    assert before != after
    assert subject_revision(entry()) == subject_revision(entry())
    assert subject_revision(entry()) != before  # turning the key on changes every revision
    # Listed files and the closure are combined.
    (tmp_path / "data.txt").write_bytes(b"one")
    listed = entry(x_dependency_files=["data.txt"])
    both = subject_revision(listed, root=tmp_path, calls=index(PACKAGE))
    (tmp_path / "data.txt").write_bytes(b"two")
    assert subject_revision(listed, root=tmp_path, calls=index(PACKAGE)) != both
    assert subject_revision(listed, root=tmp_path, calls=index(edited)) not in {both, None}


def test_closure_notes_name_the_unresolved_calls() -> None:
    calls = index(DYNAMIC)
    notes = closure_notes(entry("pkg.dyn.apply"), calls)
    assert len(notes) == 1
    assert "call through parameter f" in notes[0]
    assert closure_notes(entry("pkg.dyn.table"), calls) == []


def test_the_configuration_key_gates_the_index(tmp_path: Path) -> None:
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    for rel, text in PACKAGE.items():
        (tmp_path / "src" / rel).write_text(text, encoding="utf-8")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    config = load_config(cwd=tmp_path)
    assert config.static_dependencies is False
    assert static_index(config, collect_inputs(config)) is None
    pyproject.write_text('[tool.ykn]\nroots = ["src"]\nstatic-dependencies = true\n', "utf-8")
    config = load_config(cwd=tmp_path)
    calls = static_index(config, collect_inputs(config))
    assert calls is not None
    assert subject_revision(entry(), calls=calls) == subject_revision(entry(), calls=index(PACKAGE))
    pyproject.write_text('[tool.ykn]\nstatic-dependencies = "yes"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="expected true or false"):
        load_config(cwd=tmp_path)


def test_the_graph_links_helpers_to_their_callers() -> None:
    calls = index({**PACKAGE, **{"pkg/dyn.py": DYNAMIC["pkg/dyn.py"]}})
    builder = GraphBuilder()
    revisions = builder.add_catalog(
        [entry(), {**entry("pkg.dyn.apply"), "method_id": "pkg.apply"}],
        assume_complete=True,
        calls=calls,
    )
    assert revisions["pkg.run"] == subject_revision(entry(), calls=calls)
    graph = builder.build()
    helper, inner = "implementation:pkg.core.helper", "implementation:pkg.core._inner"
    assert ("implementation:pkg.api.run", True) in graph.dependents[helper]
    assert (helper, True) in graph.dependents[inner]
    assert graph.nodes["method:pkg.run"]["dependencies_complete"] is True
    assert graph.nodes["method:pkg.apply"]["dependencies_complete"] is False
    assert graph.nodes["implementation:pkg.dyn.apply"]["dependencies_complete"] is False
    assert "method:pkg.run" in graph.reach([inner])
    # Without the index nothing links a helper to the method.
    plain = GraphBuilder()
    plain.add_catalog([entry()], assume_complete=True)
    assert inner not in plain.build().nodes
