"""Which files of a project are its source, and what their modules are called."""

from __future__ import annotations

from pathlib import Path

import pytest

from ykn._core.config import load_config
from ykn.catalog.build import collect_inputs, guess_roots, import_root, module_of
from ykn.catalog.calls import CallIndex

ORBIT = "from mylib.units import KM\n\n\ndef period(a):\n    return a * KM\n"


def _project(root: Path, files: dict[str, str], roots: list[str] | None = None) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if roots is not None:
        (root / "pyproject.toml").write_text(f"[tool.ykn]\nroots = {roots!r}\n", encoding="utf-8")
    return root


def _modules(root: Path) -> dict[str, str | None]:
    inputs = collect_inputs(load_config(cwd=root))
    assert inputs.diagnostics == ()
    return {str(source.path): module_of(source)[0] for source in inputs.sources}


@pytest.mark.parametrize("above", ["", "lib/"])
def test_a_root_that_is_a_package_keeps_its_name(tmp_path: Path, above: str) -> None:
    files = {
        f"{above}mylib/__init__.py": "",
        f"{above}mylib/orbit.py": ORBIT,
        f"{above}mylib/units.py": "KM = 1000.0\n",
        f"{above}mylib/deep/__init__.py": "",
        f"{above}mylib/deep/kepler.py": "def solve(m):\n    return m\n",
    }
    root = _project(tmp_path, files, [f"{above}mylib"])
    assert _modules(root) == {
        f"{above}mylib/__init__.py": "mylib",
        f"{above}mylib/orbit.py": "mylib.orbit",
        f"{above}mylib/units.py": "mylib.units",
        f"{above}mylib/deep/__init__.py": "mylib.deep",
        f"{above}mylib/deep/kepler.py": "mylib.deep.kepler",
    }
    assert import_root(root, f"{above}mylib") == (above.rstrip("/") or ".")
    assert import_root(root, f"{above}mylib/deep") == (above.rstrip("/") or ".")
    # the names are the ones that the code imports, so its calls can be followed
    index = CallIndex(collect_inputs(load_config(cwd=root)).sources)
    closure = index.closure("mylib.orbit.period")
    assert [member.symbol for member in closure.members] == ["mylib.units.KM"]
    assert closure.complete


def test_the_tests_of_a_package_are_no_source(tmp_path: Path) -> None:
    files = dict.fromkeys(
        (
            "src/mylib/__init__.py",
            "src/mylib/orbit.py",
            "src/mylib/tests/__init__.py",
            "src/mylib/tests/test_orbit.py",
            "src/mylib/tests/helpers.py",
            "src/mylib/deep/test/orbit_test.py",
            "src/mylib/test/statistics.py",  # a package that is called so, and has no test
            "src/mylib/test_functions.py",  # nor is this one, in a root that somebody named
        ),
        "",
    )
    root = _project(tmp_path, files, ["src"])
    assert set(_modules(root)) == {
        "src/mylib/__init__.py",
        "src/mylib/orbit.py",
        "src/mylib/test/statistics.py",
        "src/mylib/test_functions.py",
    }


def test_a_directory_on_the_import_path_names_nothing(tmp_path: Path) -> None:
    root = _project(tmp_path, {"src/mylib/orbit.py": "", "src/tool.py": ""}, ["src"])
    assert _modules(root) == {"src/mylib/orbit.py": "mylib.orbit", "src/tool.py": "tool"}
    assert import_root(root, "src") == "src"
    (root / "__init__.py").write_text("", encoding="utf-8")
    assert import_root(root, ".") == "."  # there is nothing above the project


ASIDE = {
    "tests/test_orbit.py": "def test_period():\n    pass\n",
    "test_quick.py": "def test_it():\n    pass\n",
    "mylib/tests/helpers.py": "def helper():\n    pass\n",
    "mylib/orbit_test.py": "def test_it():\n    pass\n",
    "conftest.py": "def pytest_configure():\n    pass\n",
    "build/lib/mylib/orbit.py": ORBIT,
    "node_modules/tool/gyp.py": "x = 1\n",
    "mylib.egg-info/odd.py": "x = 1\n",
    "my_env/lib/site.py": "x = 1\n",
    "my_env/pyvenv.cfg": "home = /usr\n",
    ".hidden/x.py": "x = 1\n",
}


def test_a_whole_project_is_not_all_source(tmp_path: Path) -> None:
    root = _project(tmp_path, {"mylib/orbit.py": ORBIT, "run.py": "x = 1\n", **ASIDE}, ["."])
    assert _modules(root) == {"mylib/orbit.py": "mylib.orbit", "run.py": "run"}


def test_a_named_root_leaves_out_an_environment_and_tests(tmp_path: Path) -> None:
    root = _project(tmp_path, {f"src/{name}": text for name, text in ASIDE.items()}, ["src"])
    assert set(_modules(root)) == {
        f"src/{name}" for name in ASIDE if not name.startswith((".hidden", "my_env", "tests/"))
    }


@pytest.mark.parametrize(
    ("files", "roots"),
    [
        ({"src/mylib/orbit.py": "", "mylib/__init__.py": ""}, ["src"]),
        ({"src/fast.c": "", "mylib/__init__.py": ""}, ["mylib"]),  # no Python in src
        ({"mylib/__init__.py": "", "other/__init__.py": ""}, ["mylib", "other"]),
        ({"mylib/orbit.py": "", "run.py": ""}, ["."]),  # no package
        ({"tests/__init__.py": "", "build/__init__.py": "", "a-b/__init__.py": ""}, ["."]),
        ({"tests/__init__.py": "", "mylib/__init__.py": ""}, ["mylib"]),
        ({"src/readme.txt": ""}, ["src"]),  # no code yet: it will be there
        ({"src/readme.txt": "", "run.py": "", "notes.txt": ""}, ["."]),
    ],
)
def test_the_roots_of_a_project_that_names_none(
    tmp_path: Path, files: dict[str, str], roots: list[str]
) -> None:
    assert guess_roots(_project(tmp_path, files)) == roots
