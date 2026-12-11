"""``schemas/bundle.schema.json`` and its examples against the hand-written check.

The schema is the published contract of ``ykn bundle --json``; the package
keeps its own check (:func:`ykn.memory.check_bundle`), which also recomputes
what a schema cannot (estimates, sums, closure order, digest). Both must
accept the accepted examples and reject the rejected one.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from ykn._core.canonical import loads_strict
from ykn._core.enums import BundleRole, BundleScope
from ykn.cli import main
from ykn.memory import check_bundle

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "schemas"
EXAMPLES = SCHEMAS / "examples"
SCHEMA = json.loads((SCHEMAS / "bundle.schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def load(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def schema_errors(document: Any) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(document)]


@pytest.mark.parametrize("name", ["bundle.example.json", "bundle.partial.example.json"])
def test_accepted_examples_pass_both_checks(name: str) -> None:
    document = load(name)
    assert schema_errors(document) == []
    assert check_bundle(document["bundle"]) == []


def test_the_examples_show_both_scopes() -> None:
    assert load("bundle.example.json")["bundle"]["scope"] == "complete"
    partial = load("bundle.partial.example.json")["bundle"]
    assert partial["scope"] == "partial"
    assert any(row["role"] == "basis" for row in partial["omitted"])


def test_partial_without_an_omitted_basis_is_rejected_by_both() -> None:
    document = load("bundle.partial_without_omission.invalid.json")
    assert schema_errors(document)
    problems = check_bundle(document["bundle"])
    assert "scope: partial exactly when part of the basis is omitted" in problems


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["bundle"].__setitem__("verified", True),
        lambda d: d["bundle"]["budget"].__setitem__("unit", "tokens"),
        lambda d: d["bundle"]["items"][0].__setitem__("role", "evidence"),
        lambda d: d["bundle"]["items"][0].__setitem__("support", "supported"),
        lambda d: d["bundle"]["source"].__setitem__("commit", "HEAD"),
        lambda d: d["bundle"].__setitem__("scope", "truncated"),
        lambda d: d["bundle"]["omitted"].append(
            {"role": "basis", "id": "example.stats.x", "rev": 1, "est_tokens": 1,
             "reason": "budget"}
        ),  # an omitted basis in a complete bundle
    ],
)  # fmt: skip
def test_schema_and_check_reject_altered_bundles(change: Any) -> None:
    document = load("bundle.example.json")
    change(document)
    assert schema_errors(document)
    assert check_bundle(document["bundle"])


def test_schema_enums_match_the_core_enums() -> None:
    bundle = SCHEMA["$defs"]["bundle"]["properties"]
    assert bundle["scope"]["enum"] == [s.value for s in BundleScope]
    assert SCHEMA["$defs"]["role"]["enum"] == [r.value for r in BundleRole]


@pytest.mark.parametrize("budget", ["0", "120", "250", "353", "10000"])
def test_real_cli_output_passes_both_checks(
    budget: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "notes"
    shutil.copytree(ROOT / "examples" / "notes", store)
    argv = ["bundle", "example.stats.normal_interval", "--budget", budget, "--store", str(store)]
    assert main([*argv, "--question", "interval", "--body", "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert schema_errors(document) == []
    assert check_bundle(document["bundle"]) == []
