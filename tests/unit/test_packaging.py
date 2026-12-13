"""Packaging metadata in pyproject.toml (SSS-PKG-001/003, ADR-0001/0005/0006)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# PEP 440 public version, canonical form (no local part).
PEP440 = re.compile(
    r"^([1-9][0-9]*!)?(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*"
    r"((a|b|rc)(0|[1-9][0-9]*))?(\.post(0|[1-9][0-9]*))?(\.dev(0|[1-9][0-9]*))?$"
)


def _pyproject() -> dict[str, Any]:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)


def test_project_metadata() -> None:
    project = _pyproject()["project"]
    assert project["name"] == "ykn"
    assert PEP440.fullmatch(project["version"])
    assert project["license"] == "BSD-3-Clause"
    assert project["license-files"] == ["LICENSE"]
    assert (ROOT / "LICENSE").is_file()
    assert project["requires-python"] == ">=3.11"
    assert project["dependencies"] == []
    assert project["scripts"] == {"ykn": "ykn.cli:main"}
    assert project["entry-points"] == {
        "pytest11": {"ykn.evidence.pytest_plugin": "ykn.evidence.pytest_plugin"}
    }
    # ADR-0013: one optional extra; the base install has no dependency.
    assert project["optional-dependencies"] == {"solver": ["z3-solver>=5.5"]}


def test_build_backend_is_setuptools_with_spdx_support() -> None:
    build = _pyproject()["build-system"]
    assert build == {
        "requires": ["setuptools>=77.0.3"],
        "build-backend": "setuptools.build_meta",
    }


def test_python_classifiers_match_requires_python_floor() -> None:
    classifiers = _pyproject()["project"]["classifiers"]
    versions = [c.rsplit(" ", 1)[1] for c in classifiers if re.search(r":: 3\.\d+$", c)]
    assert versions[0] == "3.11"


def test_dev_group_matches_requirements_dev() -> None:
    group = _pyproject()["dependency-groups"]["dev"]
    lines = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
    requirements = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    assert group == requirements


def test_package_data_and_layout() -> None:
    setuptools = _pyproject()["tool"]["setuptools"]
    assert setuptools["packages"]["find"]["where"] == ["src"]
    assert "py.typed" in setuptools["package-data"]["ykn"]
    assert any(p.startswith("resources/") for p in setuptools["package-data"]["ykn"])
    assert (ROOT / "src" / "ykn" / "py.typed").is_file()
    assert not (ROOT / "ykn").exists()


def test_tools_configuration() -> None:
    tool = _pyproject()["tool"]
    pytest_opts = tool["pytest"]["ini_options"]
    assert pytest_opts["pythonpath"] == ["src"]
    assert pytest_opts["testpaths"] == ["tests"]  # prototypes/ removed in P6.2
    assert tool["mypy"]["strict"] is True
    assert tool["ruff"]["target-version"] == "py311"
