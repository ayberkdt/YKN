"""The offline citation check: links of M0 sidecars against the store (ROADMAP P1.3)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn._core.config import ConfigError, load_config
from ykn.citations.check import Outcome, check_citations, validate_citation

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "citations"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURE, target)
    return target


def sidecar(project: Path, name: str, method_id: str, citations: list[dict[str, Any]]) -> None:
    body = {"schema_version": "1.0", "method_id": method_id, "citations": citations}
    (project / "science" / f"{name}.method.json").write_text(json.dumps(body), encoding="utf-8")


def link(reference_id: str, locator: str | None = "eq. 1", **extra: Any) -> dict[str, Any]:
    review = "pending" if locator is None else "locator_checked"
    return {
        "reference_id": reference_id,
        "locator": locator,
        "review": review,
        "relation": "implements",
        **extra,
    }


def found(project: Path, policy: str | None = None) -> list[tuple[str, str]]:
    report = check_citations(load_config(cwd=project), policy=policy)
    return [(d.code, d.severity) for d in report.diagnostics]


def test_the_fixture_passes_under_development_with_one_warning(project: Path) -> None:
    report = check_citations(load_config(cwd=project))
    assert [(d.code, d.severity, d.subject) for d in report.diagnostics] == [
        ("SE2003", "warning", "example.uq.linear_covariance")
    ]
    assert report.outcome is Outcome.OK
    assert len(report.store.references) == 2
    assert report.sidecar_files == ("science/linear_covariance.method.json",)


def test_release_makes_a_link_without_locator_an_error(project: Path) -> None:
    report = check_citations(load_config(cwd=project), policy="release")
    assert [(d.code, d.severity) for d in report.diagnostics] == [("SE2003", "error")]
    assert report.outcome is Outcome.POLICY_VIOLATION


def test_an_undefined_key_is_se2001(project: Path) -> None:
    sidecar(project, "b", "example.uq.other", [link("REF-NOT-DEFINED")])
    assert ("SE2001", "error") in found(project)


def test_an_alias_is_not_a_reference_id(project: Path) -> None:
    sidecar(project, "b", "example.uq.other", [link("smith2016software")])
    report = check_citations(load_config(cwd=project))
    (said,) = [d.message for d in report.diagnostics if d.code == "SE1001"]
    # what an id looks like, and no pattern that a reader has to decode
    assert "'smith2016software' is not 'REF-' and capital letters or digits, such as" in said


def test_conflicting_links_are_se2002_and_identical_ones_idempotent(project: Path) -> None:
    sidecar(
        project,
        "b",
        "example.uq.other",
        [
            link("REF-JCGM-100-2008"),
            link("REF-JCGM-100-2008"),
        ],
    )
    assert ("SE2002", "error") not in found(project)
    sidecar(
        project,
        "b",
        "example.uq.other",
        [
            link("REF-JCGM-100-2008"),
            link("REF-JCGM-100-2008", relation="adapts"),
        ],
    )
    assert ("SE2002", "error") in found(project)


def test_a_duplicate_method_id_is_se3005(project: Path) -> None:
    sidecar(project, "copy", "example.uq.linear_covariance", [])
    assert ("SE3005", "error") in found(project)


def test_a_stored_conflict_is_se2004_by_policy(project: Path) -> None:
    path = project / "bibliography" / "references.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    records[0]["bibliographic_check"]["status"] = "conflict"
    path.write_text(json.dumps(records), encoding="utf-8")
    assert ("SE2004", "warning") in found(project)
    assert ("SE2004", "error") in found(project, "release")


def test_duplicate_and_conflicting_records_reach_the_report(project: Path) -> None:
    path = project / "bibliography" / "references.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps([*records, records[1]]), encoding="utf-8")
    assert ("SE2005", "error") in found(project)
    changed = dict(records[1], year=2009)
    path.write_text(json.dumps([*records, changed]), encoding="utf-8")
    assert ("SE2006", "error") in found(project)


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("[]", "is a JSON object"),
        ('{"method_id": "Bad"}', "method_id"),
        ('{"method_id": "example.a.b", "citations": {}}', "citations must be a list"),
        ('{"method_id": "example.a.b", "citations": [{"reference_id": "REF-A"}]}', "missing"),
    ],
)
def test_malformed_sidecars_are_schema_errors(project: Path, body: str, fragment: str) -> None:
    (project / "science" / "bad.method.json").write_text(body, encoding="utf-8")
    report = check_citations(load_config(cwd=project))
    bad = [d for d in report.diagnostics if d.code == "SE1001"]
    assert bad
    assert any(fragment in d.message for d in bad)
    assert report.outcome is Outcome.SCHEMA_ERROR


@pytest.mark.usefixtures("symlink_support")
def test_sidecar_links_out_of_the_project_are_not_followed(project: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.method.json"
    outside.write_text('{"method_id": "example.a.b", "citations": []}', encoding="utf-8")
    (project / "science" / "link.method.json").symlink_to(outside)
    assert ("SE1003", "error") in found(project)


def test_an_unknown_policy_is_refused(project: Path) -> None:
    with pytest.raises(ConfigError):
        check_citations(load_config(cwd=project), policy="strict")


@pytest.mark.parametrize(
    "item",
    [
        {
            "reference_id": "REF-A",
            "locator": None,
            "review": "equation_read",
            "relation": "implements",
        },
        {"reference_id": "REF-A", "locator": "", "review": "pending", "relation": "implements"},
        {"reference_id": "REF-A", "locator": "eq. 1", "review": "read", "relation": "implements"},
        {"reference_id": "REF-A", "locator": "eq. 1", "review": "pending", "relation": "proves"},
        {
            "reference_id": "REF-A",
            "locator": "eq. 1",
            "review": "pending",
            "relation": "implements",
            "reviewer_independence": "peer",
        },
        {
            "reference_id": "REF-A",
            "locator": "eq. 1",
            "review": "pending",
            "relation": "implements",
            "x": 1,
        },
    ],
)
def test_malformed_citations_are_rejected(item: dict[str, Any]) -> None:
    assert validate_citation(item) != []


CITATION_SCHEMA = json.loads((ROOT / "schemas" / "method.schema.json").read_text(encoding="utf-8"))[
    "properties"
]["citations"]["items"]


@pytest.mark.parametrize(
    "item",
    [
        link("REF-A"),
        link("REF-A", None),
        link("REF-A", reviewer_independence="self", equation_id=None, note="n"),
        link("REF-A", equation_id="x" * 121),
        link("REF-A", note="x" * 501),
        link("REF-A", locator="x" * 201),
        {"reference_id": "REF-A", "locator": "eq. 1", "review": "pending"},
        "not an object",
    ],
)
def test_citation_validation_agrees_with_the_method_schema(item: object) -> None:
    import jsonschema

    schema_ok = not list(jsonschema.Draft202012Validator(CITATION_SCHEMA).iter_errors(item))
    assert schema_ok == (validate_citation(item) == [])
