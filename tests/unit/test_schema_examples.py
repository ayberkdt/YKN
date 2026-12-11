"""Schema tests ported from ``prototypes/test_prototypes.py`` (removed in P6.2).

Every schema under ``schemas/`` must itself be a valid Draft 2020-12 schema;
four examples validate, and inconsistent evidence and method records are
rejected. Later phases test their own schemas next to their code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict

ROOT = Path(__file__).resolve().parents[2]
jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _validator(name: str) -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(
        schema, registry=registry, format_checker=jsonschema.FormatChecker()
    )


def _example(name: str) -> Any:
    return loads_strict((ROOT / "schemas" / "examples" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("schema", "example"),
    [
        ("method.schema.json", "method.example.json"),
        ("evidence.schema.json", "evidence.not_run.example.json"),
        ("reference.schema.json", "reference.example.json"),
        ("find_response.schema.json", "find_response.example.json"),
    ],
)
def test_examples_validate(schema: str, example: str) -> None:
    errors = list(_validator(schema).iter_errors(_example(example)))
    assert errors == [], [e.message for e in errors]


def test_a_pass_without_artifact_is_rejected_by_the_schema() -> None:
    document = _example("evidence.pass_without_artifact.invalid.json")
    errors = list(_validator("evidence.schema.json").iter_errors(document))
    assert len(errors) >= 3


def test_method_schema_rejects_inconsistent_records() -> None:
    validator = _validator("method.schema.json")
    base = _example("method.example.json")
    reviewed_without_locator = json.loads(json.dumps(base))
    reviewed_without_locator["citations"][0]["review"] = "equation_read"
    assert list(validator.iter_errors(reviewed_without_locator))
    executable_without_checker = json.loads(json.dumps(base))
    executable_without_checker["conditions"][0]["checker"] = None
    assert list(validator.iter_errors(executable_without_checker))
    verified_flag = {**base, "verified": True}
    assert list(validator.iter_errors(verified_flag))
