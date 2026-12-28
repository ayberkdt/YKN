"""Formulas in plain sentences, as somebody writes them who does not think of ``ykn`` (V-190).

The functions in ``samples/words`` were written to find out what is not understood. ``right`` has
code that computes what its docstring says, ``wrong`` the same docstrings over code with one
mistake, and ``misleading`` right code under sentences that speak of something else as well.
"""

from __future__ import annotations

import ast
import importlib.util
import inspect
from pathlib import Path
from types import ModuleType

import pytest
from tests.unit.test_reading_functions import ROOT

from ykn._core.config import ProjectConfig
from ykn.reading.docs import of_function
from ykn.reading.project import Sources

WORDS = ROOT / "src" / "samples" / "words"
HOLDS = {"same", "near", "units"}
#: Right ones of which that is not seen, with the reason.
NOT_SEEN = {
    "rms_named": "N is no name of the code",
    "correlation": "cov(x, y) is a function that nobody knows",
    "great_circle": "phi_1 is p1 in the code, and nothing says so",
}
#: Wrong ones that are only not compared.
NOT_NOTICED = {
    "push_for_a_body": "the body could be one of a certain kind",
    "ideal_gas": "T is on neither side what the code gives",
    "stagnation_temperature": "T0/T is known only to who knows T",
    "stagnation_pressure": "p0/p likewise",
}


def functions(kind: str) -> list[str]:
    tree = ast.parse((WORDS / f"{kind}.py").read_text(encoding="utf-8"))
    out = [node.name for node in tree.body if isinstance(node, ast.FunctionDef)]
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            own = [part.name for part in node.body if isinstance(part, ast.FunctionDef)]
            out += [f"{node.name}.{name}" for name in own if name != "__init__"]
    return out


@pytest.fixture(scope="module")
def sources() -> Sources:
    return Sources.of(ProjectConfig(root=ROOT))


def verdict(sources: Sources, kind: str, name: str) -> str:
    found = of_function(sources.index, f"samples.words.{kind}.{name}")
    return "no formula" if found is None else found.verdict


@pytest.mark.parametrize("name", functions("right"))
def test_what_is_right_is_seen(sources: Sources, name: str) -> None:
    said = verdict(sources, "right", name)
    assert (said in HOLDS) is (name not in NOT_SEEN)
    assert said != "differs"


@pytest.mark.parametrize("name", functions("wrong"))
def test_what_is_wrong_is_noticed(sources: Sources, name: str) -> None:
    """At some inputs a wrong density can be as small as the right one."""
    said = verdict(sources, "wrong", name)
    assert said not in HOLDS
    assert (said in ("differs", "partly")) is (name not in NOT_NOTICED)


@pytest.mark.parametrize("name", functions("misleading"))
def test_nobody_is_blamed_for_another_quantity(sources: Sources, name: str) -> None:
    assert verdict(sources, "misleading", name) != "differs"


def _loaded(kind: str) -> ModuleType:
    path: Path = WORDS / f"{kind}.py"
    spec = importlib.util.spec_from_file_location(f"words_{kind}", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_mistakes_are_mistakes() -> None:
    """What the right function gives is not what the wrong one of the same name gives."""
    pytest.importorskip("numpy")
    right, wrong = _loaded("right"), _loaded("wrong")
    both = [name for name in functions("wrong") if "." not in name and hasattr(right, name)]
    assert len(both) > 15
    for name in both:
        one, two = getattr(right, name), getattr(wrong, name)
        needed = [p for p in inspect.signature(one).parameters.values() if p.default is p.empty]
        given = [0.31 + 0.17 * k for k in range(len(needed))]
        assert one(*given) != two(*given), name
